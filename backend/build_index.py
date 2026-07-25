"""
test_chunking.py
So sánh 3 cách chia nhỏ tài liệu (chunking) khác nhau, cùng hỏi 1 bộ câu hỏi,
in ra đoạn văn liên quan nhất mỗi cách tìm được để so sánh chất lượng retrieval.

Dùng chung logic chunking với build_index.py (import từ chunking.py) — đảm bảo
kết quả so sánh ở đây phản ánh đúng những gì build_index.py sẽ thực sự tạo ra.

Dùng Qdrant ":memory:" (local, tạm thời, KHÔNG đụng vào collection thật trên Qdrant Cloud)
để test không ảnh hưởng dữ liệu production.

Chạy: python test_chunking.py
"""
import os
import glob
import requests
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct

from chunking import chunk_text

load_dotenv()

JINA_API_KEY = os.getenv("JINA_API_KEY")
JINA_MODEL = "jina-embeddings-v3"
JINA_EMBED_DIM = 1024
JINA_API_URL = "https://api.jina.ai/v1/embeddings"

DATA_DIR = os.getenv("DATA_DIR", "./data")

STRATEGIES = {
    "A - Đoạn ngắn, không chồng lấp (200/0)": {"chunk_size": 200, "chunk_overlap": 0},
    "B - Đoạn vừa, có chồng lấp (500/80) [mặc định]": {"chunk_size": 500, "chunk_overlap": 80},
    "C - Đoạn dài, chồng lấp nhiều (1000/200)": {"chunk_size": 1000, "chunk_overlap": 200},
}

TEST_QUESTIONS = [
    "Học phí ngành kỹ thuật tại ASU khoảng bao nhiêu?",
    "Học bổng New American University Scholarship cần điều kiện gì?",
    "Hạn nộp hồ sơ ưu tiên và hạn thường của ASU là khi nào?",
]


def embed_texts(texts: list[str], task: str) -> list[list[float]]:
    headers = {"Authorization": f"Bearer {JINA_API_KEY}", "Content-Type": "application/json"}
    payload = {"model": JINA_MODEL, "task": task, "input": texts}
    resp = requests.post(JINA_API_URL, headers=headers, json=payload, timeout=60)
    resp.raise_for_status()
    data = sorted(resp.json()["data"], key=lambda x: x["index"])
    return [item["embedding"] for item in data]


def load_all_documents(data_dir: str) -> list[str]:
    texts = []
    for path in glob.glob(os.path.join(data_dir, "**", "*.md"), recursive=True):
        with open(path, "r", encoding="utf-8") as f:
            texts.append(f.read())
    return texts


def build_and_query(chunk_size: int, chunk_overlap: int, documents: list[str], collection_name: str):
    client = QdrantClient(":memory:")  # local tạm thời, không đụng Cloud

    all_chunks = []
    for doc in documents:
        all_chunks.extend(chunk_text(doc, chunk_size=chunk_size, chunk_overlap=chunk_overlap))

    client.create_collection(
        collection_name=collection_name,
        vectors_config=VectorParams(size=JINA_EMBED_DIM, distance=Distance.COSINE),
    )

    BATCH = 32
    for i in range(0, len(all_chunks), BATCH):
        batch = all_chunks[i:i + BATCH]
        vectors = embed_texts(batch, task="retrieval.passage")
        points = [
            PointStruct(id=i + j, vector=vectors[j], payload={"text": batch[j]})
            for j in range(len(batch))
        ]
        client.upsert(collection_name=collection_name, points=points)

    return client, len(all_chunks)


def main():
    if not JINA_API_KEY:
        raise RuntimeError("Chưa có JINA_API_KEY trong .env")

    documents = load_all_documents(DATA_DIR)
    print(f"Đã đọc {len(documents)} file từ '{DATA_DIR}'.\n")

    for name, params in STRATEGIES.items():
        print(f"\n{'=' * 70}\nChiến lược: {name}")
        collection_name = f"test_{abs(hash(name))}"
        client, n_chunks = build_and_query(
            params["chunk_size"], params["chunk_overlap"], documents, collection_name
        )
        print(f"Tổng số chunk tạo ra: {n_chunks}")

        for q in TEST_QUESTIONS:
            print(f"\n  Câu hỏi: {q}")
            query_vector = embed_texts([q], task="retrieval.query")[0]
            results = client.query_points(
                collection_name=collection_name, query=query_vector, limit=1, with_payload=True
            ).points
            top = results[0]
            preview = top.payload["text"].replace("\n", " ")[:180]
            print(f"  Top-1 kết quả (score={top.score:.3f}): {preview}...")


if __name__ == "__main__":
    main()