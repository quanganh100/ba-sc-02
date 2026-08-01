"""
auth.py
Xử lý mật khẩu (hash/verify) và JWT token cho hệ thống đăng nhập.

QUAN TRỌNG — lý do chọn thư viện:
- Hash mật khẩu dùng hashlib.pbkdf2_hmac (có sẵn trong Python, KHÔNG cần cài thêm gì,
  không có compiled C extension) — tránh lặp lại lỗi "Application Control blocked"
  đã gặp với xxhash (dependency ẩn của guardrails-ai).
- JWT dùng PyJWT với thuật toán HS256 — thư viện thuần Python, không có binary native.

CẦN CÓ TRONG .env:
  JWT_SECRET_KEY=...     (chuỗi bí mật bất kỳ, càng dài càng khó đoán)
  ADMIN_EMAILS=email1@example.com,email2@example.com   (tùy chọn — email nào nằm trong
                          danh sách này sẽ tự động được gán role="admin" khi đăng ký)
"""
import os
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Header, HTTPException

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
if not JWT_SECRET_KEY:
    raise EnvironmentError(
        "Thiếu JWT_SECRET_KEY trong .env — tạo 1 chuỗi bí mật bất kỳ, "
        "ví dụ chạy: python -c \"import secrets; print(secrets.token_hex(32))\""
    )

JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = int(os.getenv("JWT_EXPIRE_HOURS", 24 * 7))  # mặc định hết hạn sau 7 ngày

ADMIN_EMAILS = {
    e.strip().lower() for e in os.getenv("ADMIN_EMAILS", "").split(",") if e.strip()
}

PBKDF2_ITERATIONS = 100_000


# ---- Hash mật khẩu ----

def hash_password(password: str) -> str:
    """Trả về chuỗi dạng 'salt_hex$hash_hex' để lưu vào cột password_hash."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), PBKDF2_ITERATIONS)
    return f"{salt}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, digest_hex = stored_hash.split("$")
    except ValueError:
        return False
    new_digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), PBKDF2_ITERATIONS)
    return hmac.compare_digest(new_digest.hex(), digest_hex)


def determine_role(email: str) -> str:
    """Email nằm trong ADMIN_EMAILS (cấu hình qua .env) sẽ được gán role admin khi đăng ký."""
    return "admin" if email.strip().lower() in ADMIN_EMAILS else "student"


# ---- JWT ----

def create_access_token(user_id: int) -> str:
    payload = {
        "sub": str(user_id),
        "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRE_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> int:
    """Trả về user_id nếu token hợp lệ, raise HTTPException 401 nếu không."""
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        return int(payload["sub"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Token không hợp lệ.")


# ---- FastAPI dependency: lấy user hiện tại từ header Authorization ----

def get_user_id_from_header(authorization: str = Header(default=None)) -> int:
    """Dùng làm Depends() trong các endpoint BẮT BUỘC đăng nhập."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Thiếu hoặc sai định dạng token xác thực.")
    token = authorization.removeprefix("Bearer ").strip()
    return decode_access_token(token)


def get_optional_user_id_from_header(authorization: str = Header(default=None)) -> int | None:
    """
    Dùng cho endpoint hỗ trợ CẢ khách lẫn tài khoản đã đăng nhập (vd xoá lịch sử chat).
    - Không có header Authorization -> trả về None (coi như khách).
    - Có header nhưng token sai/hết hạn -> vẫn raise 401 (không âm thầm coi là khách,
      tránh trường hợp gửi token rác cố tình để né việc xác thực).
    """
    if not authorization:
        return None
    return get_user_id_from_header(authorization)


def require_admin(user: dict):
    """Gọi trong endpoint cần quyền admin — raise 403 nếu không phải admin."""
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Chỉ quản trị viên mới có quyền truy cập.")


def public_user(user: dict) -> dict:
    """Loại bỏ password_hash và các cột nhạy cảm trước khi trả về frontend."""
    return {
        "id": user["id"],
        "name": user["name"],
        "email": user["email"],
        "role": user["role"],
    }
