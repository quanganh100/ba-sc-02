"""
lead_extractor.py
Trích xuất thông tin liên hệ (SĐT, email) từ tin nhắn ứng viên bằng regex —
đơn giản, nhanh, không tốn thêm lời gọi LLM. Nếu sau này cần chính xác hơn với
các cách viết số điện thoại/email không chuẩn, có thể nâng cấp lên LLM extraction.
"""
import re

PHONE_PATTERN = re.compile(r"(0|\+84)(\s?\d){9}")
EMAIL_PATTERN = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")

NAME_PATTERN = re.compile(r"(?:tên (?:em|tôi|mình) là|em tên|mình tên)\s+([A-ZÀ-Ỹ][a-zà-ỹ]+(?:\s+[A-ZÀ-Ỹ][a-zà-ỹ]+){0,3})", re.IGNORECASE)

# Câu hỏi/tin nhắn mang dấu hiệu ứng viên muốn gặp người thật
HANDOFF_KEYWORDS = [
    "gặp người thật", "nói chuyện với nhân viên", "tư vấn trực tiếp",
    "gọi điện cho em", "liên hệ trực tiếp", "cần hỗ trợ gấp",
]


def extract_contact(text: str) -> dict:
    phone_match = PHONE_PATTERN.search(text.replace("-", "").replace(".", ""))
    email_match = EMAIL_PATTERN.search(text)
    name_match = NAME_PATTERN.search(text)
    return {
        "contact": phone_match.group(0) if phone_match else (email_match.group(0) if email_match else None),
        "name": name_match.group(1) if name_match else None,
    }


def wants_human_handoff(text: str) -> bool:
    lowered = text.lower()
    return any(kw in lowered for kw in HANDOFF_KEYWORDS)
