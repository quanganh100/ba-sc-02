"""
rag_chain.py
Luồng RAG: nhận câu hỏi -> [HyDE: sinh câu trả lời giả định] -> embed bằng Jina
(task=retrieval.query) -> tìm kiếm trong Qdrant Cloud -> build prompt kèm trích dẫn
Nguồn -> gọi Claude sinh câu trả lời.

CẦN CÓ TRONG .env:
  ANTHROPIC_API_KEY=...
  JINA_API_KEY=...
  QDRANT_URL=...
  QDRANT_API_KEY=...
  QDRANT_COLLECTION_NAME=asu_tuvan_tuyensinh
  HYDE_ENABLED=true            (tuỳ chọn, mặc định true)
  HYDE_MODEL=claude-haiku-4-5-20251001   (tuỳ chọn)
"""

import os
import requests
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.models import SparseVector
import anthropic

from guardrails_check import check_answer
from bm25_encoder import BM25Encoder

load_dotenv()

JINA_API_KEY = os.getenv("JINA_API_KEY")
JINA_MODEL = "jina-embeddings-v3"
JINA_API_URL = "https://api.jina.ai/v1/embeddings"

JINA_RERANK_MODEL = "jina-reranker-v3"
JINA_RERANK_URL = "https://api.jina.ai/v1/rerank"

QDRANT_URL = os.getenv("QDRANT_URL")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
COLLECTION_NAME = os.getenv("QDRANT_COLLECTION_NAME", "asu_tuvan_tuyensinh")

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5")

TOP_K = int(os.getenv("RAG_TOP_K", 5))
# Số ứng viên lấy từ Qdrant TRƯỚC khi rerank (vét rộng hơn TOP_K để reranker có nhiều lựa chọn
# để so sánh — nếu chỉ lấy đúng TOP_K từ đầu, rerank không có tác dụng cải thiện gì thêm).
RETRIEVE_CANDIDATES = int(os.getenv("RAG_RETRIEVE_CANDIDATES", 20))

# --- HyDE (Hypothetical Document Embeddings) ---
# Bật/tắt bằng env để dễ so sánh A/B (retrieval có/không có HyDE) mà không cần sửa code.
HYDE_ENABLED = os.getenv("HYDE_ENABLED", "true").lower() == "true"
HYDE_MODEL = os.getenv("HYDE_MODEL", "claude-haiku-4-5-20251001")

# --- Hybrid Search (BM25 sparse + dense + RRF) ---
BM25_VOCAB_PATH = os.getenv("BM25_VOCAB_PATH", "bm25_vocab.json")
# k trong công thức RRF: 1/(k + rank) — giá trị chuẩn hay dùng là 60, không cần chỉnh trừ
# khi có lý do cụ thể (giá trị càng nhỏ càng ưu tiên mạnh vị trí top rank).
RRF_K = int(os.getenv("RAG_RRF_K", 60))

try:
    bm25_encoder = BM25Encoder.load(BM25_VOCAB_PATH)
except FileNotFoundError:
    # Fallback an toàn: KHÔNG chặn backend khởi động nếu thiếu vocab (vd môi trường mới
    # chưa chạy build_index.py lần nào) — tự động rơi về dense-only search như trước Phase 2.
    bm25_encoder = None
    print(
        f"CẢNH BÁO: không tìm thấy '{BM25_VOCAB_PATH}' — hybrid search TẮT, chỉ dùng dense "
        f"search. Chạy build_index.py để tạo file này và bật hybrid search."
    )

for var_name, var_value in [
    ("JINA_API_KEY", JINA_API_KEY),
    ("QDRANT_URL", QDRANT_URL),
    ("QDRANT_API_KEY", QDRANT_API_KEY),
    ("ANTHROPIC_API_KEY", ANTHROPIC_API_KEY),
]:
    if not var_value:
        raise EnvironmentError(f"Thiếu {var_name} trong file .env")

qdrant_client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY)
claude_client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

SYSTEM_PROMPT = """Bạn là trợ lý tư vấn tuyển sinh Đại học Arizona State University (ASU) \
dành cho học sinh và phụ huynh Việt Nam.

QUY TẮC BẮT BUỘC:
1. CHỈ trả lời dựa trên nội dung trong phần "NGỮ CẢNH" được cung cấp bên dưới. \
Không được bịa đặt số liệu, học phí, hạn nộp hồ sơ, hoặc chính sách không có trong ngữ cảnh.
2. Nếu câu hỏi HOÀN TOÀN KHÔNG LIÊN QUAN đến tuyển sinh/ASU (ví dụ hỏi về thời tiết, viết code, \
tán gẫu, hỏi về trường đại học khác không phải ASU, hoặc bất kỳ chủ đề nào ngoài phạm vi tư vấn \
tuyển sinh ASU): trả lời ĐÚNG 1 CÂU NGẮN GỌN nói rằng câu hỏi này nằm ngoài phạm vi tư vấn tuyển \
sinh ASU mà bạn hỗ trợ, rồi DỪNG LẠI — không giải thích thêm, không liệt kê các chủ đề bạn có \
thể trả lời, không gợi ý liên hệ phòng tuyển sinh (vì không liên quan).
3. Nếu câu hỏi ĐÚNG chủ đề tuyển sinh ASU nhưng ngữ cảnh KHÔNG chứa đủ thông tin để trả lời cụ \
thể: trả lời ngắn gọn, trung thực rằng bạn chưa có đủ thông tin, và đề nghị người dùng liên hệ \
trực tiếp bộ phận tuyển sinh ASU hoặc để lại thông tin liên hệ để được tư vấn viên hỗ trợ thêm.
4. KHÔNG đưa ra cam kết chắc chắn về việc đậu/rớt, số tiền học bổng chính xác, hoặc kết quả \
xin visa — đây là các quyết định do ASU/cơ quan chính phủ Mỹ quyết định, không phải chatbot.
5. Sau mỗi thông tin quan trọng, ghi rõ nguồn tham khảo dạng: (Nguồn: <url>).
6. Trả lời bằng tiếng Việt, giọng điệu thân thiện, rõ ràng, đúng trọng tâm câu hỏi.
7. Nếu được cho biết ứng viên đang quan tâm một ngành cụ thể, ưu tiên liên hệ câu trả lời \
tới ngành đó khi phù hợp, nhưng không bỏ qua phần chính của câu hỏi.
8. Định dạng câu trả lời bằng markdown để dễ đọc: dùng **in đậm** cho các con số/từ khóa quan \
trọng (học phí, hạn nộp hồ sơ, tên chương trình...), dùng danh sách gạch đầu dòng khi liệt kê \
nhiều mục, dùng bảng markdown khi so sánh nhiều lựa chọn (vd nhiều ngành/nhiều mốc thời gian). \
Không lạm dụng tiêu đề (##) cho câu trả lời ngắn — chỉ dùng khi câu trả lời có nhiều phần rõ rệt. \
Ưu tiên câu trả lời ngắn gọn, đúng trọng tâm hơn là dài dòng — quy tắc 2 và 3 ở trên đặc biệt \
quan trọng để tránh trả lời dài dòng không cần thiết, gây tốn token vô ích.
"""


def embed_query(text: str) -> list[float]:
    headers = {
        "Authorization": f"Bearer {JINA_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {"model": JINA_MODEL, "task": "retrieval.query", "input": [text]}
    resp = requests.post(JINA_API_URL, headers=headers, json=payload, timeout=30)
    resp.raise_for_status()
    return resp.json()["data"][0]["embedding"]


def generate_hyde_document(question: str) -> str:
    """
    HyDE (Hypothetical Document Embeddings): sinh một đoạn "câu trả lời giả định" cho câu
    hỏi, rồi EMBED đoạn đó thay vì embed câu hỏi gốc. Câu hỏi người dùng thường ngắn và dùng
    từ vựng khác với tài liệu chính thức (vd "học phí bao nhiêu" vs đoạn văn tài liệu dùng
    "chi phí học tập ước tính theo tín chỉ..."). Đoạn trả lời giả định mô phỏng văn phong tài
    liệu thật, nên vector của nó thường nằm gần chunk liên quan hơn trong không gian embedding,
    giúp bước retrieve ban đầu (trước rerank) chính xác hơn.

    Lỗi ở bước này KHÔNG được làm hỏng luồng chính — nếu lỗi (timeout, API lỗi...), fallback
    về chính câu hỏi gốc để retrieve_chunks() vẫn chạy bình thường như khi tắt HyDE.
    """
    try:
        resp = claude_client.messages.create(
            model=HYDE_MODEL,
            max_tokens=200,
            system=(
                "Bạn là trợ lý tư vấn tuyển sinh ASU. Viết một đoạn TRẢ LỜI GIẢ ĐỊNH ngắn gọn "
                "(3-5 câu) cho câu hỏi dưới đây, như thể trích từ tài liệu chính thức của "
                "trường (văn phong trang trọng, có thể chứa số liệu/tên chương trình hợp lý dù "
                "không chắc chắn chính xác — đây chỉ để hỗ trợ tìm kiếm, không hiển thị cho "
                "người dùng). Trả lời CÙNG NGÔN NGỮ với câu hỏi. CHỈ trả về đoạn văn đó, không "
                "giải thích, không tiêu đề."
            ),
            messages=[{"role": "user", "content": question}],
        )
        text = "".join(b.text for b in resp.content if b.type == "text").strip()
        return text if text else question
    except Exception:
        return question


def rerank_chunks(query: str, chunks: list[dict], top_n: int = TOP_K) -> list[dict]:
    """
    Chấm điểm lại mức độ liên quan giữa câu hỏi và từng chunk bằng Jina Reranker —
    chính xác hơn cosine similarity vì đọc trực tiếp cặp (câu hỏi, đoạn văn) thay vì
    chỉ so khoảng cách trong không gian vector.
    """
    if not chunks:
        return []

    headers = {
        "Authorization": f"Bearer {JINA_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": JINA_RERANK_MODEL,
        "query": query,
        "documents": [c["text"] for c in chunks],
        "top_n": top_n,
    }
    resp = requests.post(JINA_RERANK_URL, headers=headers, json=payload, timeout=30)
    resp.raise_for_status()
    results = resp.json()["results"]  # mỗi item: {"index": ..., "relevance_score": ...}

    reranked = []
    for item in results:
        original_chunk = chunks[item["index"]]
        reranked.append({**original_chunk, "rerank_score": item["relevance_score"]})
    return reranked


def reciprocal_rank_fusion(dense_points: list, sparse_points: list, k: int = RRF_K) -> list:
    """
    RRF: gộp 2 danh sách rank riêng biệt (kết quả dense search, kết quả sparse/BM25 search)
    thành 1 ranking chung — KHÔNG chuẩn hoá/so sánh score trực tiếp, vì dense dùng cosine
    similarity còn sparse dùng thang điểm BM25, 2 thang hoàn toàn khác nhau, cộng/so sánh
    thẳng sẽ sai. Thay vào đó chỉ dựa vào THỨ HẠNG (rank) trong mỗi danh sách: mỗi lần 1
    point xuất hiện, nó được cộng thêm 1/(k + rank) — point nào xuất hiện ở rank cao trong
    CẢ 2 danh sách (được cả 2 phương pháp đồng thuận) sẽ có tổng điểm cao nhất.
    """
    scores: dict[str, dict] = {}

    for rank, point in enumerate(dense_points, start=1):
        pid = str(point.id)
        scores.setdefault(pid, {"score": 0.0, "point": point})
        scores[pid]["score"] += 1 / (k + rank)

    for rank, point in enumerate(sparse_points, start=1):
        pid = str(point.id)
        scores.setdefault(pid, {"score": 0.0, "point": point})
        scores[pid]["score"] += 1 / (k + rank)

    fused = sorted(scores.values(), key=lambda x: x["score"], reverse=True)
    return [item["point"] for item in fused]


def retrieve_chunks(query: str, top_k: int = TOP_K, use_hyde: bool | None = None) -> list[dict]:
    """
    use_hyde=None -> dùng giá trị mặc định từ env (HYDE_ENABLED). Có thể override theo từng
    lời gọi (vd để A/B test) bằng cách truyền True/False trực tiếp.
    """
    apply_hyde = HYDE_ENABLED if use_hyde is None else use_hyde
    embed_text = generate_hyde_document(query) if apply_hyde else query

    # --- Nhánh dense: dùng embed_text (có thể là HyDE) ---
    dense_vector = embed_query(embed_text)
    dense_points = qdrant_client.query_points(
        collection_name=COLLECTION_NAME,
        query=dense_vector,
        using="dense",
        limit=RETRIEVE_CANDIDATES,
        with_payload=True,
    ).points

    # --- Nhánh sparse (BM25): LUÔN dùng câu hỏi GỐC, không phải HyDE — BM25 so khớp từ
    # khóa chính xác, còn văn bản HyDE là "bịa" ra nên dễ chứa từ khóa không có thật trong
    # câu hỏi người dùng, làm sai lệch kết quả BM25. ---
    sparse_points = []
    if bm25_encoder is not None:
        sparse_query = bm25_encoder.encode_query(query)
        if sparse_query["indices"]:  # câu hỏi có ít nhất 1 từ khớp với vocab đã fit
            sparse_points = qdrant_client.query_points(
                collection_name=COLLECTION_NAME,
                query=SparseVector(indices=sparse_query["indices"], values=sparse_query["values"]),
                using="sparse",
                limit=RETRIEVE_CANDIDATES,
                with_payload=True,
            ).points

    # --- Gộp 2 nhánh bằng RRF (nếu không có sparse_points, kết quả tương đương dense-only) ---
    fused_points = reciprocal_rank_fusion(dense_points, sparse_points)[:RETRIEVE_CANDIDATES]

    candidate_chunks = [
        {"id": str(p.id), "text": p.payload["text"], "source_url": p.payload["source_url"], "score": p.score}
        for p in fused_points
    ]

    # Bước cuối: rerank — LUÔN dùng câu hỏi GỐC (không phải embed_text/HyDE), vì rerank so
    # khớp mức độ liên quan giữa câu hỏi THẬT của người dùng và đoạn văn, không phải giữa
    # văn bản giả định và đoạn văn.
    return rerank_chunks(query, candidate_chunks, top_n=top_k)


def build_context_block(chunks: list[dict]) -> str:
    blocks = []
    for i, chunk in enumerate(chunks, start=1):
        blocks.append(f"[Đoạn {i}] (Nguồn: {chunk['source_url']})\n{chunk['text']}")
    return "\n\n".join(blocks)


def ask(
    question: str,
    chat_history: list[dict] | None = None,
    nganh_quan_tam: str | None = None,
) -> dict:
    """
    Hàm chính dùng bởi backend.py.
    nganh_quan_tam: ngành ứng viên đang quan tâm (do personalization.detect_nganh phát hiện),
                    được thêm vào ngữ cảnh để Claude ưu tiên liên hệ câu trả lời tới ngành đó.
    """
    chunks = retrieve_chunks(question)
    context_block = build_context_block(chunks)

    nganh_note = f"\n(Ứng viên đang quan tâm ngành: {nganh_quan_tam})\n" if nganh_quan_tam else ""

    user_message = f"""NGỮ CẢNH:
{context_block}
{nganh_note}
CÂU HỎI CỦA NGƯỜI DÙNG:
{question}"""

    messages = list(chat_history) if chat_history else []
    messages.append({"role": "user", "content": user_message})

    response = claude_client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=messages,
    )

    answer_text = "".join(block.text for block in response.content if block.type == "text")

    # Guardrail cứng: quét lại câu trả lời (độc hại, PII) bằng code, độc lập với SYSTEM_PROMPT
    guard_result = check_answer(answer_text)
    final_answer = guard_result["final_text"]

    # Chỉ trả về nguồn THỰC SỰ được Claude trích dẫn trong câu trả lời — tránh hiện nguồn
    # cho câu hỏi lạc đề (Claude từ chối trả lời, không trích gì cả) dù retrieval vẫn luôn
    # tìm ra vài đoạn "gần nhất" bất kể câu hỏi có liên quan hay không.
    cited_sources = [url for url in {c["source_url"] for c in chunks} if url in final_answer]

    # Chi tiết TOÀN BỘ chunk đã đưa vào ngữ cảnh cho Claude (dù có được trích dẫn rõ trong
    # câu trả lời hay không) — phục vụ mục đích giám sát/kiểm tra chất lượng retrieval,
    # giúp người dùng/admin biết thông tin lấy từ đâu, chunk nào, và phát hiện thiếu sót.
    used_chunks = [
        {
            "id": c["id"],
            "source_url": c["source_url"],
            "score": round(c.get("rerank_score", c["score"]), 3),
            "text": c["text"],
        }
        for c in chunks
    ]

    return {
        "answer": final_answer,
        "sources": cited_sources,
        "used_chunks": used_chunks,
        "retrieved_chunks": chunks,
        "guardrail_warnings": guard_result["warnings"],  # để log/debug, không hiển thị cho người dùng
    }


# Model rẻ/nhanh hơn, dùng riêng cho việc PHỤ (gợi ý câu hỏi tiếp theo) — không cần dùng
# model chính (Sonnet) cho việc này, tiết kiệm chi phí đáng kể vì gọi thêm 1 lần/câu hỏi.
SUGGESTIONS_MODEL = os.getenv("SUGGESTIONS_MODEL", "claude-haiku-4-5-20251001")


def generate_follow_up_suggestions(question: str, answer: str) -> list[str]:
    """
    Sinh 3 câu hỏi gợi ý tiếp theo dựa trên câu hỏi/trả lời vừa xong.
    Lỗi ở bước này KHÔNG được làm hỏng câu trả lời chính — nếu lỗi, trả về [] (không có gợi ý)
    thay vì raise exception.
    """
    try:
        resp = claude_client.messages.create(
            model=SUGGESTIONS_MODEL,
            max_tokens=150,
            system=(
                "Dựa trên câu hỏi và câu trả lời tư vấn tuyển sinh ASU dưới đây, đề xuất đúng 3 "
                "câu hỏi tiếp theo ngắn gọn, tự nhiên, người dùng có thể muốn hỏi thêm. Trả lời "
                "CHỈ 3 dòng, mỗi dòng 1 câu hỏi, không đánh số thứ tự, không giải thích gì thêm."
            ),
            messages=[{"role": "user", "content": f"Câu hỏi: {question}\nTrả lời: {answer}"}],
        )
        text = "".join(b.text for b in resp.content if b.type == "text")
        lines = [line.strip("-• ").strip() for line in text.strip().split("\n") if line.strip()]
        return lines[:3]
    except Exception:
        return []


def ask_stream(
    question: str,
    chat_history: list[dict] | None = None,
    nganh_quan_tam: str | None = None,
):
    """
    Bản streaming của ask() — yield từng phần chữ ngay khi Claude sinh ra (trải nghiệm
    "gõ chữ dần" thay vì đợi trả lời xong hết mới hiện).

    Yield ra 2 loại sự kiện (dict):
      {"type": "delta", "text": "..."}                         — 1 mẩu chữ mới
      {"type": "done", "answer", "sources", "guardrail_warnings", "suggestions"} — kết thúc

    LƯU Ý QUAN TRỌNG: vì guardrail (che PII) chỉ áp dụng được lên TOÀN BỘ câu trả lời sau
    khi đã stream xong, nếu PII vô tình xuất hiện trong câu trả lời, phần đã stream ra
    cho người dùng xem sẽ KHÔNG được che (khác với ask() không streaming, luôn che được
    trước khi trả về). Đánh đổi hợp lý vì trường hợp này hiếm khi xảy ra với câu hỏi tư
    vấn tuyển sinh, nhưng cần biết rõ giới hạn này.
    """
    chunks = retrieve_chunks(question)
    context_block = build_context_block(chunks)

    nganh_note = f"\n(Ứng viên đang quan tâm ngành: {nganh_quan_tam})\n" if nganh_quan_tam else ""

    user_message = f"""NGỮ CẢNH:
{context_block}
{nganh_note}
CÂU HỎI CỦA NGƯỜI DÙNG:
{question}"""

    messages = list(chat_history) if chat_history else []
    messages.append({"role": "user", "content": user_message})

    full_text = ""
    with claude_client.messages.stream(
        model=CLAUDE_MODEL,
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=messages,
    ) as stream:
        for text_piece in stream.text_stream:
            full_text += text_piece
            yield {"type": "delta", "text": text_piece}

    guard_result = check_answer(full_text)
    final_answer = guard_result["final_text"]
    suggestions = generate_follow_up_suggestions(question, final_answer)

    # Cùng logic với ask(): chỉ trả về nguồn thực sự được trích dẫn trong câu trả lời
    cited_sources = [url for url in {c["source_url"] for c in chunks} if url in final_answer]

    used_chunks = [
        {
            "id": c["id"],
            "source_url": c["source_url"],
            "score": round(c.get("rerank_score", c["score"]), 3),
            "text": c["text"],
        }
        for c in chunks
    ]

    yield {
        "type": "done",
        "answer": final_answer,
        "sources": cited_sources,
        "used_chunks": used_chunks,
        "guardrail_warnings": guard_result["warnings"],
        "suggestions": suggestions,
    }


if __name__ == "__main__":
    test_question = "Học phí ngành kỹ thuật tại ASU khoảng bao nhiêu?"
    result = ask(test_question)
    print("CÂU TRẢ LỜI:\n", result["answer"])
    print("\nNGUỒN:\n", "\n".join(result["sources"]))