# Dockerfile cho backend FastAPI (đặt file này tại thư mục backend/, ngang hàng với backend.py)
FROM python:3.11-slim

WORKDIR /app

# curl cần cho healthcheck khai báo trong docker-compose.yml
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Cài dependency trước để tận dụng Docker layer cache (đỡ phải rebuild lại khi chỉ sửa code)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Cài validator Guardrails Hub (ToxicLanguage, DetectPII) dùng trong guardrails_check.py.
# Token chỉ cần lúc build (để tải validator), không được ghi vào ENV của image.
ARG GUARDRAILS_TOKEN
RUN guardrails configure --disable-metrics --enable-remote-inferencing --token "${GUARDRAILS_TOKEN}" \
    && guardrails hub install hub://guardrails/toxic_language \
    && guardrails hub install hub://guardrails/detect_pii

# Copy toàn bộ code backend (backend.py, rag_chain.py, build_index.py, db.py,
# personalization.py, lead_extractor.py, data/...)
COPY . .

EXPOSE 8000

# Nếu bạn dùng --reload khi dev, KHÔNG dùng --reload trong production image
CMD ["uvicorn", "backend:app", "--host", "0.0.0.0", "--port", "8000"]
