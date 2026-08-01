"""
build_index.py
Script ingestion THẬT — đọc toàn bộ tài liệu .md trong DATA_DIR, chunk, tính dense
vector (Jina) + sparse vector (BM25 thuần Python), rồi upsert vào Qdrant Cloud.

KHÁC với test_chunking.py: file này ghi vào COLLECTION_NAME thật trên Qdrant Cloud
(không phải ":memory:"), và LUÔN dùng chiến lược chunking mặc định (500/80) đã chọn
sau khi so sánh bằng test_chunking.py — không phải nơi để thử nghiệm chunking nữa.

IDEMPOTENT: mỗi chunk có ID xác định (uuid5 từ đường dẫn file + chỉ số chunk trong file
đó), nên chạy lại nhiều lần khi cập nhật tài liệu chỉ UPSERT đè lên point cũ tương ứng,
không tạo point trùng lặp mới. Nếu 1 file bị xoá khỏi DATA_DIR, các chunk cũ của file đó
sẽ vẫn còn tồn tại trong Qdrant (script này không tự xoá point mồ côi) — nếu cần dọn hẳn,
xoá toàn bộ collection và chạy lại từ đầu.

BREAKING CHANGE SO VỚI BẢN CŨ: collection cũ dùng 1 vector không tên. Để hỗ trợ hybrid
search (Phase 2), script này XOÁ và TẠO LẠI collection với 2 named vector: "dense" (Jina)
và "sparse" (BM25). Sau khi chạy xong, rag_chain.py PHẢI được cập nhật để query theo đúng
named vector này — nếu chưa cập nhật, chatbot sẽ lỗi khi tìm kiếm.

Chạy: python build_index.py
"""
import os
import glob
import uuid
import requests
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance, VectorParams, SparseVectorParams, PointStruct, SparseVector,
)

from chunking import chunk_text
from bm25_encoder import BM25Encoder

load_dotenv()

JINA_API_KEY = os.getenv("JINA_API_KEY")
JINA_MODEL = "jina-embeddings-v3"
JINA_EMBED_DIM = 1024
JINA_API_URL = "https://api.jina.ai/v1/embeddings"

QDRANT_URL = os.getenv("QDRANT_URL")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
COLLECTION_NAME = os.getenv("QDRANT_COLLECTION_NAME", "asu_tuvan_tuyensinh")

DATA_DIR = os.getenv("DATA_DIR", "./data")
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", 500))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", 80))

BM25_VOCAB_PATH = os.getenv("BM25_VOCAB_PATH", "bm25_vocab.json")

# Namespace cố định để tạo UUID xác định (deterministic) từ (file_path, chunk_index).
# KHÔNG được đổi giá trị này sau khi đã chạy production — nếu đổi, toàn bộ point ID sẽ
# tính ra khác đi, mất tính idempotent (chạy lại sẽ tạo point mới thay vì update).
ID_NAMESPACE = uuid.UUID("f47ac10b-58cc-4372-a567-0e02b2c3d479")


def embed_texts(texts: list[str], task: str) -> list[list[float]]:
    headers = {"Authorization": f"Bearer {JINA_API_KEY}", "Content-Type": "application/json"}
    payload = {"model": JINA_MODEL, "task": task, "input": texts}
    resp = requests.post(JINA_API_URL, headers=headers, json=payload, timeout=60)
    resp.raise_for_status()
    data = sorted(resp.json()["data"], key=lambda x: x["index"])
    return [item["embedding"] for item in data]


def parse_front_matter(raw_text: str) -> tuple[str | None, str]:
    """
    Tài liệu KB có dòng đầu tiên dạng 'Nguồn: <url>', theo sau là nội dung markdown.
    Trả về (source_url, nội_dung_không_kèm_dòng_nguồn). Nếu file KHÔNG có dòng 'Nguồn:'
    ở đầu, trả về (None, raw_text nguyên vẹn) để lỗi lộ rõ ở bước load_documents(), thay
    vì âm thầm gán source_url=None vào payload (dễ bị bỏ sót khi review dữ liệu).
    """
    first_line, _, rest = raw_text.partition("\n")
    if first_line.strip().lower().startswith("nguồn:"):
        source_url = first_line.split(":", 1)[1].strip()
        return source_url, rest.lstrip("\n")
    return None, raw_text


def load_documents(data_dir: str) -> list[dict]:
    """Trả về list[{"file_path", "source_url", "content"}]. Bỏ qua và cảnh báo với
    file thiếu dòng 'Nguồn:' ở đầu."""
    docs = []
    for path in sorted(glob.glob(os.path.join(data_dir, "**", "*.md"), recursive=True)):
        with open(path, "r", encoding="utf-8") as f:
            raw_text = f.read()
        source_url, content = parse_front_matter(raw_text)
        if source_url is None:
            print(f"  CẢNH BÁO: '{path}' không có dòng 'Nguồn: <url>' ở đầu file — bỏ qua.")
            continue
        docs.append({"file_path": path, "source_url": source_url, "content": content})
    return docs


def build_all_chunks(docs: list[dict]) -> list[dict]:
    """Trả về list[{"file_path", "source_url", "chunk_index", "text", "point_id"}]."""
    all_chunks = []
    for doc in docs:
        pieces = chunk_text(doc["content"], chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
        for i, text in enumerate(pieces):
            point_id = str(uuid.uuid5(ID_NAMESPACE, f"{doc['file_path']}::{i}"))
            all_chunks.append({
                "file_path": doc["file_path"],
                "source_url": doc["source_url"],
                "chunk_index": i,
                "text": text,
                "point_id": point_id,
            })
    return all_chunks


def recreate_collection(client: QdrantClient):
    if client.collection_exists(COLLECTION_NAME):
        client.delete_collection(COLLECTION_NAME)
    client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config={"dense": VectorParams(size=JINA_EMBED_DIM, distance=Distance.COSINE)},
        sparse_vectors_config={"sparse": SparseVectorParams()},
    )


def main():
    for var_name, var_value in [
        ("JINA_API_KEY", JINA_API_KEY), ("QDRANT_URL", QDRANT_URL), ("QDRANT_API_KEY", QDRANT_API_KEY),
    ]:
        if not var_value:
            raise EnvironmentError(f"Thiếu {var_name} trong .env")

    client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY)

    print(f"Đang đọc tài liệu từ '{DATA_DIR}'...")
    docs = load_documents(DATA_DIR)
    print(f"Đã đọc {len(docs)} file hợp lệ.")

    print("Đang chunk...")
    all_chunks = build_all_chunks(docs)
    print(f"Tổng số chunk: {len(all_chunks)}")

    print("Đang fit BM25 encoder trên toàn bộ corpus...")
    encoder = BM25Encoder()
    encoder.fit([c["text"] for c in all_chunks])
    encoder.save(BM25_VOCAB_PATH)
    print(f"Đã lưu vocab BM25 vào '{BM25_VOCAB_PATH}' ({len(encoder.vocab)} từ) — "
          f"rag_chain.py cần load lại file này để encode câu hỏi lúc query.")

    print(f"Đang tạo lại collection '{COLLECTION_NAME}' (named vectors: dense + sparse)...")
    recreate_collection(client)

    print("Đang embed + upsert...")
    BATCH = 32
    for i in range(0, len(all_chunks), BATCH):
        batch = all_chunks[i:i + BATCH]
        dense_vectors = embed_texts([c["text"] for c in batch], task="retrieval.passage")

        points = []
        for chunk, dense_vec in zip(batch, dense_vectors):
            sparse = encoder.encode_document(chunk["text"])
            points.append(PointStruct(
                id=chunk["point_id"],
                vector={
                    "dense": dense_vec,
                    "sparse": SparseVector(indices=sparse["indices"], values=sparse["values"]),
                },
                payload={
                    "text": chunk["text"],
                    "source_url": chunk["source_url"],
                    "file_path": chunk["file_path"],
                    "chunk_index": chunk["chunk_index"],
                },
            ))
        client.upsert(collection_name=COLLECTION_NAME, points=points)
        print(f"  Đã upsert {min(i + BATCH, len(all_chunks))}/{len(all_chunks)} chunk...")

    print("Hoàn tất.")


if __name__ == "__main__":
    main()
