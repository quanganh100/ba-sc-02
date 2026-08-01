"""
bm25_encoder.py
Bộ mã hoá sparse vector BM25 thuần Python — KHÔNG dùng thư viện có compiled extension
(vd fastembed/onnxruntime) để tránh lặp lại lỗi "Application Control blocked" đã gặp
trước đây với guardrails-ai/xxhash trên máy Windows.

Cách hoạt động (kiểu "asymmetric" mà Qdrant khuyến nghị cho sparse hybrid search):
  - Phía TÀI LIỆU (encode_document): mỗi token được gán trọng số BM25 đầy đủ
    (idf * độ bão hoà theo term frequency + chuẩn hoá độ dài văn bản).
  - Phía CÂU HỎI (encode_query): mỗi token khác nhau trong câu hỏi chỉ cần gán 1.0
    (indicator) — không cần tính lại idf/tf ở phía query, vì điểm cuối cùng là dot
    product giữa 2 vector, và toàn bộ trọng số BM25 đã nằm ở phía document rồi.

QUAN TRỌNG: vocab + idf + avgdl được fit DUY NHẤT 1 LẦN trên toàn bộ corpus khi
build_index.py chạy, rồi lưu ra file JSON để rag_chain.py load lại dùng cho
encode_query() ở mỗi câu hỏi. Bắt buộc dùng CHUNG 1 bộ vocab giữa lúc index và lúc
query — nếu vocab lệch nhau, sparse vector 2 bên sẽ không tương thích.
"""
import json
import math
import re
from collections import Counter

TOKEN_PATTERN = re.compile(r"\w+", re.UNICODE)

# Tham số chuẩn BM25 (giống mặc định Elasticsearch/Lucene)
K1 = 1.5
B = 0.75


def tokenize(text: str) -> list[str]:
    return TOKEN_PATTERN.findall(text.lower())


class BM25Encoder:
    def __init__(self):
        self.vocab: dict[str, int] = {}    # token -> id (chỉ số chiều trong sparse vector)
        self.idf: dict[int, float] = {}    # id -> idf
        self.avgdl: float = 0.0
        self.k1 = K1
        self.b = B

    def fit(self, documents: list[str]):
        """Gọi 1 lần duy nhất lúc build_index, trên toàn bộ text các chunk."""
        tokenized_docs = [tokenize(doc) for doc in documents]
        n_docs = len(tokenized_docs)

        df = Counter()
        for tokens in tokenized_docs:
            for token in set(tokens):
                df[token] += 1

        self.vocab = {token: i for i, token in enumerate(df.keys())}
        self.idf = {
            self.vocab[token]: math.log(1 + (n_docs - freq + 0.5) / (freq + 0.5))
            for token, freq in df.items()
        }
        self.avgdl = sum(len(tokens) for tokens in tokenized_docs) / max(n_docs, 1)

    def encode_document(self, text: str) -> dict:
        """Trả về {"indices": [...], "values": [...]} — đúng format sparse vector Qdrant."""
        tokens = tokenize(text)
        tf = Counter(tokens)
        doc_len = len(tokens)

        indices, values = [], []
        for token, freq in tf.items():
            if token not in self.vocab:
                continue  # từ chưa từng thấy lúc fit — bỏ qua phía document
            term_id = self.vocab[token]
            idf = self.idf[term_id]
            norm = 1 - self.b + self.b * (doc_len / self.avgdl if self.avgdl else 1)
            weight = idf * (freq * (self.k1 + 1)) / (freq + self.k1 * norm)
            indices.append(term_id)
            values.append(weight)

        return {"indices": indices, "values": values}

    def encode_query(self, text: str) -> dict:
        """Query dùng indicator weight = 1.0 cho mỗi token khác nhau có mặt trong vocab
        đã fit. Token hoàn toàn lạ (chưa từng thấy trong KB) không thể so khớp, bỏ qua."""
        tokens = set(tokenize(text))
        indices = [self.vocab[t] for t in tokens if t in self.vocab]
        values = [1.0] * len(indices)
        return {"indices": indices, "values": values}

    def save(self, path: str):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(
                {"vocab": self.vocab, "idf": self.idf, "avgdl": self.avgdl, "k1": self.k1, "b": self.b},
                f, ensure_ascii=False,
            )

    @classmethod
    def load(cls, path: str) -> "BM25Encoder":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        encoder = cls()
        encoder.vocab = data["vocab"]
        encoder.idf = {int(k): v for k, v in data["idf"].items()}
        encoder.avgdl = data["avgdl"]
        encoder.k1 = data["k1"]
        encoder.b = data["b"]
        return encoder
