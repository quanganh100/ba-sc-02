"""
rag_chain.py
Luồng RAG: nhận câu hỏi -> embed bằng Jina (task=retrieval.query) -> tìm kiếm
trong Qdrant Cloud -> build prompt kèm trích dẫn Nguồn -> gọi Claude sinh câu trả lời.

CẦN CÓ TRONG .env:
  ANTHROPIC_API_KEY=...
  JINA_API_KEY=...
  QDRANT_URL=...
  QDRANT_API_KEY=...
  QDRANT_COLLECTION_NAME=asu_tuvan_tuyensinh
"""

import os
import requests
from dotenv import load_dotenv
from qdrant_client import QdrantClient
import anthropic

from guardrails_check import check_answer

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
2. Nếu ngữ cảnh KHÔNG chứa thông tin để trả lời, hãy trả lời trung thực rằng bạn chưa có \
đủ thông tin, và đề nghị người dùng liên hệ trực tiếp bộ phận tuyển sinh ASU hoặc để lại \
thông tin liên hệ để được tư vấn viên hỗ trợ thêm.
3. KHÔNG đưa ra cam kết chắc chắn về việc đậu/rớt, số tiền học bổng chính xác, hoặc kết quả \
xin visa — đây là các quyết định do ASU/cơ quan chính phủ Mỹ quyết định, không phải chatbot.
4. Sau mỗi thông tin quan trọng, ghi rõ nguồn tham khảo dạng: (Nguồn: <url>).
5. Trả lời bằng tiếng Việt, giọng điệu thân thiện, rõ ràng, đúng trọng tâm câu hỏi.
6. Nếu được cho biết ứng viên đang quan tâm một ngành cụ thể, ưu tiên liên hệ câu trả lời \
tới ngành đó khi phù hợp, nhưng không bỏ qua phần chính của câu hỏi.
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


def retrieve_chunks(query: str, top_k: int = TOP_K) -> list[dict]:
    query_vector = embed_query(query)

    # Bước 1: vét rộng — lấy nhiều ứng viên hơn số cần dùng cuối cùng
    candidates = qdrant_client.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,
        limit=RETRIEVE_CANDIDATES,
        with_payload=True,
    ).points

    candidate_chunks = [
        {"text": p.payload["text"], "source_url": p.payload["source_url"], "score": p.score}
        for p in candidates
    ]

    # Bước 2: rerank — chấm điểm lại chính xác hơn, chỉ giữ top_k tốt nhất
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

    return {
        "answer": final_answer,
        "sources": list({c["source_url"] for c in chunks}),
        "retrieved_chunks": chunks,
        "guardrail_warnings": guard_result["warnings"],  # để log/debug, không hiển thị cho người dùng
    }


if __name__ == "__main__":
    test_question = "Học phí ngành kỹ thuật tại ASU khoảng bao nhiêu?"
    result = ask(test_question)
    print("CÂU TRẢ LỜI:\n", result["answer"])
    print("\nNGUỒN:\n", "\n".join(result["sources"]))