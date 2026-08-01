# Dockerfile cho backend FastAPI (đặt file này tại thư mục backend/, ngang hàng với backend.py)
FROM python:3.11-slim

WORKDIR /app

# curl cần cho healthcheck khai báo trong docker-compose.yml
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Cài dependency trước để tận dụng Docker layer cache (đỡ phải rebuild lại khi chỉ sửa code)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy toàn bộ code backend (backend.py, rag_chain.py, build_index.py, db.py,
# personalization.py, lead_extractor.py, data/...)
COPY . .

EXPOSE 8000

# Nếu bạn dùng --reload khi dev, KHÔNG dùng --reload trong production image
CMD ["uvicorn", "backend:app", "--host", "0.0.0.0", "--port", "8000"]
