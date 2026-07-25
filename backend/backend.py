"""
backend.py
API cho chatbot tuyển sinh:
- POST /chat    : ứng viên gửi câu hỏi, nhận câu trả lời (kèm trích dẫn), tự động lưu lead
                   nếu phát hiện thông tin liên hệ trong tin nhắn.
- POST /leads   : dùng cho form thu thập lead chủ động trên frontend (tên/SĐT/email),
                   khác với việc tự động phát hiện lead qua nội dung chat.
- GET  /leads   : phòng tuyển sinh xem danh sách lead đã thu thập.
- GET  /leads/stats : thống kê nhanh theo ngành quan tâm.
- GET  /health  : kiểm tra server sống.

Chạy: uvicorn backend:app --reload
Xem docs tự động tại: http://127.0.0.1:8000/docs
"""
import uuid
from collections import Counter
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import db
from rag_chain import ask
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


class LeadRequest(BaseModel):
    session_id: str | None = None  # nếu không có (form gửi độc lập, chưa từng chat), backend tự tạo
    name: str
    contact: str  # SĐT hoặc email, hoặc cả 2 nối chuỗi


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    # 1. Cá nhân hoá: dùng ngành đã biết từ session trước, hoặc đoán từ câu hỏi hiện tại
    nganh = _session_nganh_cache.get(req.session_id) or detect_nganh(req.question)
    if nganh:
        _session_nganh_cache[req.session_id] = nganh

    # 2. Sinh câu trả lời qua RAG chain (rag_chain.ask trả về dict: answer, sources, retrieved_chunks)
    result = ask(req.question, nganh_quan_tam=nganh)
    answer = result["answer"]
    sources = result["sources"]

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

    return ChatResponse(answer=answer, nganh_quan_tam=nganh, needs_human=needs_human, sources=sources)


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


@app.get("/leads")
def leads():
    return db.get_leads()


@app.get("/leads/stats")
def leads_stats():
    all_leads = db.get_leads()
    nganh_counts = Counter(l["nganh_quan_tam"] for l in all_leads if l["nganh_quan_tam"])
    return {
        "tong_so_lead": len(all_leads),
        "so_lead_co_lien_he": sum(1 for l in all_leads if l["contact"]),
        "so_lead_can_ho_tro_gap": sum(1 for l in all_leads if l["needs_human"]),
        "theo_nganh": dict(nganh_counts),
    }
