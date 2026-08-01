"""
backend.py
API cho chatbot tuyển sinh:
- POST /chat    : ứng viên gửi câu hỏi, nhận câu trả lời (kèm trích dẫn), tự động lưu lead
                   nếu phát hiện thông tin liên hệ trong tin nhắn.
- POST /leads   : dùng cho form thu thập lead chủ động trên frontend (tên/SĐT/email),
                   khác với việc tự động phát hiện lead qua nội dung chat.
- GET  /leads   : [ADMIN] phòng tuyển sinh xem danh sách lead đã thu thập.
- GET  /leads/stats : [ADMIN] thống kê nhanh theo ngành quan tâm.
- GET  /admin/documents        : [ADMIN] liệt kê tài liệu KB đã index, gom theo file.
- GET  /admin/documents/chunks : [ADMIN] xem toàn bộ chunk của 1 file cụ thể.
- GET  /chat/history : tải lại lịch sử chat của người dùng đang đăng nhập.
- GET  /health  : kiểm tra server sống.

Chạy: uvicorn backend:app --reload
Xem docs tự động tại: http://127.0.0.1:8000/docs
"""
import uuid
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
import secrets

import anthropic
import requests as requests_lib
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

import db
import auth
from rag_chain import ask, ask_stream, qdrant_client, COLLECTION_NAME
from lead_extractor import extract_contact, wants_human_handoff
from personalization import detect_nganh

app = FastAPI(title="DA2 - Trợ lý tư vấn tuyển sinh API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # ở production nên giới hạn lại đúng domain của frontend
    allow_methods=["*"],
    allow_headers=["*"],
)

db.init_db()

# Lưu tạm ngành quan tâm theo session trong bộ nhớ (đơn giản cho MVP).
_session_nganh_cache: dict[str, str] = {}


class ChatRequest(BaseModel):
    session_id: str
    question: str


class ChatResponse(BaseModel):
    answer: str
    nganh_quan_tam: str | None = None
    needs_human: bool = False
    sources: list[str] = []
    used_chunks: list[dict] = []


class LeadRequest(BaseModel):
    session_id: str | None = None  # nếu không có (form gửi độc lập, chưa từng chat), backend tự tạo
    name: str
    contact: str  # SĐT hoặc email, hoặc cả 2 nối chuỗi


class SignupRequest(BaseModel):
    name: str
    email: str
    password: str


class SigninRequest(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    role: str


class AuthResponse(BaseModel):
    user: UserOut
    token: str


class UpdateProfileRequest(BaseModel):
    name: str


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


class ForgotPasswordRequest(BaseModel):
    email: str


class ForgotPasswordResponse(BaseModel):
    success: bool
    reset_token: str | None = None  # CHỈ trả về ở chế độ demo (chưa nối email thật)


class ResetPasswordRequest(BaseModel):
    reset_token: str
    new_password: str


class FeedbackRequest(BaseModel):
    session_id: str
    question: str
    answer: str
    rating: int  # 1 = thích, -1 = không thích


def _classify_error(exc: Exception) -> tuple[str, str]:
    """
    Phân loại lỗi thành (error_type, thông_báo_tiếng_Việt) để frontend hiện đúng
    thông báo thay vì gộp chung 1 câu "không kết nối được" mơ hồ như trước.
    """
    if isinstance(exc, anthropic.RateLimitError):
        return "quota_exceeded", "Hệ thống AI tạm thời hết hạn mức sử dụng. Vui lòng thử lại sau ít phút."
    if isinstance(exc, anthropic.APIConnectionError):
        return "connection", "Không thể kết nối tới máy chủ AI. Vui lòng thử lại sau ít phút."
    if isinstance(exc, anthropic.AuthenticationError):
        return "system_error", "Lỗi cấu hình hệ thống (xác thực API). Vui lòng báo quản trị viên."
    if isinstance(exc, requests_lib.exceptions.HTTPError):
        status = exc.response.status_code if exc.response is not None else None
        if status == 429:
            return "quota_exceeded", "Hệ thống tạm thời hết hạn mức truy vấn dữ liệu. Vui lòng thử lại sau ít phút."
        if status == 401:
            return "system_error", "Lỗi cấu hình hệ thống (xác thực dịch vụ dữ liệu). Vui lòng báo quản trị viên."
    if isinstance(exc, requests_lib.exceptions.ConnectionError):
        return "connection", "Không thể kết nối tới dịch vụ dữ liệu. Vui lòng thử lại sau ít phút."
    return "system_error", "Đã có lỗi xảy ra ở hệ thống. Vui lòng thử lại sau."


@app.get("/health")
def health():
    return {"status": "ok"}


MAX_HISTORY_TURNS = 3  # số lượt hỏi-đáp gần nhất đưa vào ngữ cảnh — giới hạn để tránh tốn token vô ích


def _build_chat_history(session_id: str, max_turns: int = MAX_HISTORY_TURNS) -> list[dict]:
    """
    Lấy tối đa max_turns lượt hỏi-đáp GẦN NHẤT của session này từ DB, chuyển thành
    format messages Claude cần ([{"role": "user"/"assistant", "content": "..."}]).

    Đây là fix cho bug: trước đây /chat KHÔNG hề gọi hàm này, nên mỗi câu hỏi được xử lý
    hoàn toàn độc lập — Claude không "nhớ" được câu hỏi/trả lời trước đó trong cùng
    1 cuộc hội thoại (vd hỏi "thế còn học bổng?" sẽ không hiểu đang nói về ngành gì).
    """
    history_rows = db.get_session_history(session_id)[-max_turns:]
    messages = []
    for row in history_rows:
        messages.append({"role": "user", "content": row["question"]})
        messages.append({"role": "assistant", "content": row["answer"]})
    return messages


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    # 1. Cá nhân hoá: dùng ngành đã biết từ session trước, hoặc đoán từ câu hỏi hiện tại
    nganh = _session_nganh_cache.get(req.session_id) or detect_nganh(req.question)
    if nganh:
        _session_nganh_cache[req.session_id] = nganh

    # 2. Lấy lịch sử hội thoại gần nhất để Claude hiểu ngữ cảnh câu hỏi tiếp theo (vd "thế còn...")
    chat_history = _build_chat_history(req.session_id)

    # 3. Sinh câu trả lời qua RAG chain (rag_chain.ask trả về dict: answer, sources, retrieved_chunks)
    try:
        result = ask(req.question, chat_history=chat_history, nganh_quan_tam=nganh)
    except Exception as exc:
        error_type, message = _classify_error(exc)
        status_code = 429 if error_type == "quota_exceeded" else 503 if error_type == "connection" else 500
        raise HTTPException(status_code=status_code, detail=message)

    answer = result["answer"]
    sources = result["sources"]
    used_chunks = result["used_chunks"]

    # 3. Phát hiện lead: thông tin liên hệ hoặc yêu cầu gặp người thật
    contact_info = extract_contact(req.question)
    needs_human = wants_human_handoff(req.question)
    has_lead_signal = contact_info["contact"] or contact_info["name"] or nganh or needs_human

    if has_lead_signal:
        db.save_lead(
            session_id=req.session_id,
            name=contact_info["name"],
            contact=contact_info["contact"],
            nganh_quan_tam=nganh,
            last_question=req.question,
            needs_human=needs_human,
        )

    db.log_chat(req.session_id, req.question, answer)

    return ChatResponse(answer=answer, nganh_quan_tam=nganh, needs_human=needs_human, sources=sources, used_chunks=used_chunks)


@app.post("/chat/stream")
def chat_stream(req: ChatRequest):
    """
    Bản streaming của /chat — trả về Server-Sent Events (SSE), mỗi sự kiện 1 dòng
    dạng `data: {json}\\n\\n`. Frontend đọc dần và hiện chữ ngay khi nhận được, thay vì
    đợi toàn bộ câu trả lời xong mới hiện (giống trải nghiệm ChatGPT/Claude.ai thật).
    """
    nganh = _session_nganh_cache.get(req.session_id) or detect_nganh(req.question)
    if nganh:
        _session_nganh_cache[req.session_id] = nganh

    chat_history = _build_chat_history(req.session_id)

    def event_generator():
        try:
            for chunk in ask_stream(req.question, chat_history=chat_history, nganh_quan_tam=nganh):
                if chunk["type"] == "delta":
                    yield f"data: {json.dumps({'type': 'delta', 'text': chunk['text']}, ensure_ascii=False)}\n\n"
                else:  # chunk["type"] == "done"
                    final_answer = chunk["answer"]
                    sources = chunk["sources"]

                    contact_info = extract_contact(req.question)
                    needs_human = wants_human_handoff(req.question)
                    has_lead_signal = contact_info["contact"] or contact_info["name"] or nganh or needs_human

                    if has_lead_signal:
                        db.save_lead(
                            session_id=req.session_id,
                            name=contact_info["name"],
                            contact=contact_info["contact"],
                            nganh_quan_tam=nganh,
                            last_question=req.question,
                            needs_human=needs_human,
                        )
                    db.log_chat(req.session_id, req.question, final_answer)

                    done_payload = {
                        "type": "done",
                        "sources": sources,
                        "used_chunks": chunk.get("used_chunks", []),
                        "needs_human": needs_human,
                        "nganh_quan_tam": nganh,
                        "suggestions": chunk.get("suggestions", []),
                    }
                    yield f"data: {json.dumps(done_payload, ensure_ascii=False)}\n\n"
        except Exception as exc:
            # QUAN TRỌNG: vì response đã bắt đầu gửi (status 200), không thể đổi sang mã lỗi
            # HTTP nữa (vd 429/503) — nên gửi 1 sự kiện SSE riêng để frontend tự phân loại
            # và hiển thị đúng thông báo (mất kết nối / hết hạn mức / lỗi hệ thống).
            error_type, message = _classify_error(exc)
            error_payload = {"type": "error", "error_type": error_type, "message": message}
            yield f"data: {json.dumps(error_payload, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.post("/chat/feedback")
def submit_feedback(req: FeedbackRequest):
    """Ghi nhận đánh giá 👍/👎 cho 1 câu trả lời cụ thể — dữ liệu để cải thiện prompt sau này."""
    if req.rating not in (1, -1):
        raise HTTPException(status_code=400, detail="rating phải là 1 (thích) hoặc -1 (không thích).")
    db.save_feedback(req.session_id, req.question, req.answer, req.rating)
    return {"success": True}


@app.post("/leads")
def create_lead(req: LeadRequest):
    """
    Dùng cho form thu thập lead chủ động trên frontend (khác với việc tự động phát hiện
    lead qua nội dung chat trong /chat). Nếu người dùng gửi form mà chưa từng chat,
    backend tự sinh session_id mới cho bản ghi này.
    """
    session_id = req.session_id or f"lead-form-{uuid.uuid4()}"
    db.save_lead(
        session_id=session_id,
        name=req.name,
        contact=req.contact,
        nganh_quan_tam=_session_nganh_cache.get(session_id),
        last_question=None,
        needs_human=True,  # form chủ động luôn coi như cần tư vấn viên liên hệ lại
    )
    return {"success": True, "session_id": session_id}


def _get_current_user(user_id: int = Depends(auth.get_user_id_from_header)) -> dict:
    """Dependency dùng chung: giải mã token -> lấy user từ DB -> raise 401 nếu không còn tồn tại."""
    user = db.get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=401, detail="Tài khoản không còn tồn tại.")
    return user


@app.get("/leads")
def leads(current_user: dict = Depends(_get_current_user)):
    auth.require_admin(current_user)
    return db.get_leads()


@app.get("/leads/stats")
def leads_stats(current_user: dict = Depends(_get_current_user)):
    auth.require_admin(current_user)
    all_leads = db.get_leads()
    nganh_counts = Counter(l["nganh_quan_tam"] for l in all_leads if l["nganh_quan_tam"])
    return {
        "tong_so_lead": len(all_leads),
        "so_lead_co_lien_he": sum(1 for l in all_leads if l["contact"]),
        "so_lead_can_ho_tro_gap": sum(1 for l in all_leads if l["needs_human"]),
        "theo_nganh": dict(nganh_counts),
    }


# ---- Quản lý tài liệu (admin) ----
# Đọc trực tiếp payload các point trong Qdrant (không đọc lại file .md trên đĩa), vì đây
# chính là dữ liệu THẬT đang được dùng để trả lời — nếu ai đó sửa .md mà quên chạy lại
# build_index.py, trang này sẽ phản ánh đúng thực tế (bản cũ) thay vì gây hiểu lầm.

def _scroll_all_points() -> list[dict]:
    """Quét toàn bộ point trong collection (KB hiện tại ~41 file, vài trăm chunk — quét hết
    1 lần là đủ nhanh, không cần phân trang lộ ra ngoài API)."""
    points, offset = [], None
    while True:
        batch, offset = qdrant_client.scroll(
            collection_name=COLLECTION_NAME,
            limit=256,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        points.extend(batch)
        if offset is None:
            break
    return [p.payload for p in points]


@app.get("/admin/documents")
def list_documents(current_user: dict = Depends(_get_current_user)):
    """Liệt kê tài liệu trong KB, gom theo file_path — mỗi dòng là 1 file gốc, kèm
    source_url và số chunk đã được index từ file đó."""
    auth.require_admin(current_user)
    payloads = _scroll_all_points()

    grouped: dict[str, dict] = {}
    for p in payloads:
        file_path = p.get("file_path", "(không rõ)")
        entry = grouped.setdefault(file_path, {
            "file_path": file_path,
            "source_url": p.get("source_url"),
            "so_chunk": 0,
        })
        entry["so_chunk"] += 1

    return sorted(grouped.values(), key=lambda d: d["file_path"])


@app.get("/admin/documents/chunks")
def get_document_chunks(file_path: str, current_user: dict = Depends(_get_current_user)):
    """Xem toàn bộ chunk (nội dung + thứ tự) đã được index từ 1 file cụ thể — dùng
    file_path lấy từ /admin/documents. Query param thay vì path param vì file_path
    chứa dấu '/' (đường dẫn thư mục con trong DATA_DIR)."""
    auth.require_admin(current_user)
    payloads = _scroll_all_points()

    chunks = sorted(
        (p for p in payloads if p.get("file_path") == file_path),
        key=lambda p: p.get("chunk_index", 0),
    )
    if not chunks:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy chunk nào cho file_path='{file_path}'.")

    return {
        "file_path": file_path,
        "source_url": chunks[0].get("source_url"),
        "chunks": [{"chunk_index": c.get("chunk_index"), "text": c.get("text")} for c in chunks],
    }


# ---- Auth ----

@app.delete("/chat/history")
def delete_chat_history(
    session_id: str | None = None,
    user_id: int | None = Depends(auth.get_optional_user_id_from_header),
):
    """
    Xoá toàn bộ lịch sử chat của 1 phiên — dùng cho tính năng "Xoá cuộc trò chuyện".

    - Nếu có token đăng nhập hợp lệ: session_id LUÔN được suy từ token (user-{id}),
      bỏ qua tham số session_id nếu client gửi kèm — để tránh 1 user xoá nhầm/cố tình
      xoá lịch sử của người khác qua việc đoán session_id dạng "user-5".
    - Nếu KHÔNG có token (khách): dùng session_id do client cung cấp — an toàn vì
      session_id của khách là UUID ngẫu nhiên, gần như không thể đoán được.
    """
    if user_id is not None:
        target_session_id = f"user-{user_id}"
    elif session_id:
        target_session_id = session_id
    else:
        raise HTTPException(status_code=400, detail="Thiếu session_id.")

    db.delete_session_history(target_session_id)
    _session_nganh_cache.pop(target_session_id, None)
    return {"success": True}


@app.get("/chat/history")
def chat_history(current_user: dict = Depends(_get_current_user)):
    """
    Tải lại lịch sử chat của CHÍNH người dùng đang đăng nhập.
    QUAN TRỌNG: session_id được suy ra từ token (current_user["id"]), KHÔNG nhận
    session_id từ query param của client — vì session_id dạng "user-{id}" rất dễ đoán
    (số tăng dần), nếu tin theo tham số client gửi lên thì ai đăng nhập cũng đọc được
    lịch sử của người khác chỉ bằng cách đổi số trên URL.
    """
    session_id = f"user-{current_user['id']}"
    history = db.get_session_history(session_id)
    return {"session_id": session_id, "history": history}


@app.post("/auth/signup", response_model=AuthResponse)
def signup(req: SignupRequest):
    if db.get_user_by_email(req.email):
        raise HTTPException(status_code=400, detail="Email đã được đăng ký.")
    if len(req.password) < 6:
        raise HTTPException(status_code=400, detail="Mật khẩu cần tối thiểu 6 ký tự.")

    role = auth.determine_role(req.email)  # tự động gán admin nếu email nằm trong ADMIN_EMAILS
    password_hash = auth.hash_password(req.password)
    user = db.create_user(name=req.name, email=req.email, password_hash=password_hash, role=role)

    token = auth.create_access_token(user["id"])
    return AuthResponse(user=UserOut(**auth.public_user(user)), token=token)


@app.post("/auth/signin", response_model=AuthResponse)
def signin(req: SigninRequest):
    user = db.get_user_by_email(req.email)
    if not user or not auth.verify_password(req.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Email hoặc mật khẩu không đúng.")

    token = auth.create_access_token(user["id"])
    return AuthResponse(user=UserOut(**auth.public_user(user)), token=token)


@app.get("/auth/me", response_model=UserOut)
def me(current_user: dict = Depends(_get_current_user)):
    return UserOut(**auth.public_user(current_user))


@app.patch("/auth/profile", response_model=UserOut)
def update_profile(req: UpdateProfileRequest, current_user: dict = Depends(_get_current_user)):
    updated = db.update_user_name(current_user["id"], req.name)
    return UserOut(**auth.public_user(updated))


@app.post("/auth/change-password")
def change_password(req: ChangePasswordRequest, current_user: dict = Depends(_get_current_user)):
    if not auth.verify_password(req.old_password, current_user["password_hash"]):
        raise HTTPException(status_code=400, detail="Mật khẩu hiện tại không đúng.")
    if len(req.new_password) < 6:
        raise HTTPException(status_code=400, detail="Mật khẩu mới cần tối thiểu 6 ký tự.")

    db.update_user_password(current_user["id"], auth.hash_password(req.new_password))
    return {"success": True}


@app.post("/auth/forgot-password", response_model=ForgotPasswordResponse)
def forgot_password(req: ForgotPasswordRequest):
    user = db.get_user_by_email(req.email)
    # Không tiết lộ email có tồn tại hay không (tránh dò email người dùng) — luôn trả success=True
    if not user:
        return ForgotPasswordResponse(success=True)

    reset_token = secrets.token_urlsafe(32)
    expires_at = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    db.set_reset_token(user["id"], reset_token, expires_at)

    # DEMO ONLY: chưa nối dịch vụ gửi email thật, nên trả token trực tiếp trong response
    # để frontend hiển thị link luôn. KHÔNG làm vậy khi lên production — token phải chỉ
    # đến qua email, không bao giờ trả trong API response.
    return ForgotPasswordResponse(success=True, reset_token=reset_token)


@app.post("/auth/reset-password")
def reset_password(req: ResetPasswordRequest):
    user = db.get_user_by_reset_token(req.reset_token)
    if not user:
        raise HTTPException(status_code=400, detail="Mã đặt lại mật khẩu không hợp lệ.")

    expires_at = datetime.fromisoformat(user["reset_token_expires_at"])
    if datetime.now(timezone.utc) > expires_at:
        raise HTTPException(status_code=400, detail="Mã đặt lại mật khẩu đã hết hạn, vui lòng yêu cầu lại.")
    if len(req.new_password) < 6:
        raise HTTPException(status_code=400, detail="Mật khẩu mới cần tối thiểu 6 ký tự.")

    db.update_user_password(user["id"], auth.hash_password(req.new_password))
    db.clear_reset_token(user["id"])
    return {"success": True}