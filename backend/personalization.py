"""
personalization.py
- detect_nganh(): đoán ngành ứng viên đang quan tâm từ câu hỏi, KHÔNG cần hỏi thẳng ngay từ đầu.
  Cách làm: khớp từ khoá. Nếu câu hỏi không nhắc ngành nào, trả về None — lúc đó rag_chain sẽ
  để LLM tự quyết định hỏi lại hay liệt kê tất cả ngành (xem SYSTEM_PROMPT).
- upcoming_deadline_reminder(): nhắc deadline sắp tới nếu câu hỏi liên quan đến hồ sơ/nhập học,
  dựa trên các mốc thời gian có trong tài liệu (data/thu_tuc_nhap_hoc.md).
"""
import re
from datetime import date

NGANH_KEYWORDS = {
    "Công nghệ thông tin": ["công nghệ thông tin", "cntt", "it", "lập trình", "phần mềm"],
    "Quản trị kinh doanh": ["quản trị kinh doanh", "qtkd", "kinh doanh", "quản trị"],
    "Ngôn ngữ Anh": ["ngôn ngữ anh", "tiếng anh", "ngoại ngữ"],
}

# Các mốc deadline lấy từ data/thu_tuc_nhap_hoc.md — khi cập nhật tài liệu thật, nhớ cập nhật cả đây
DEADLINES = [
    {"label": "hạn nộp hồ sơ xét học bạ đợt 1", "date": date(2026, 6, 15)},
    {"label": "hạn nộp hồ sơ xét học bạ đợt 2", "date": date(2026, 7, 15)},
]

DEADLINE_TRIGGER_KEYWORDS = ["hồ sơ", "nhập học", "đăng ký", "xét tuyển", "deadline", "hạn"]


def _contains_whole_word(text: str, keyword: str) -> bool:
    """
    So khớp NGUYÊN TỪ, không phải chuỗi con — tránh lỗi kiểu từ khóa "it" (ngắn, dễ đụng
    hàng) vô tình khớp vào giữa 1 từ khác không liên quan, ví dụ "tuition" chứa "it" nhưng
    không hề nhắc gì đến ngành CNTT. \b trong regex đảm bảo keyword phải đứng riêng biệt,
    có ranh giới từ ở 2 đầu, không nằm giữa các ký tự khác.
    """
    pattern = r"\b" + re.escape(keyword) + r"\b"
    return re.search(pattern, text, flags=re.IGNORECASE) is not None


def detect_nganh(text: str):
    lowered = text.lower()
    for nganh, keywords in NGANH_KEYWORDS.items():
        if any(_contains_whole_word(lowered, kw) for kw in keywords):
            return nganh
    return None


def upcoming_deadline_reminder(question: str, today: date = None) -> str | None:
    """Nếu câu hỏi liên quan đến hồ sơ/nhập học, và có deadline trong vòng 14 ngày tới
    (chưa qua), trả về câu nhắc nhở ngắn. Ngược lại trả về None."""
    lowered = question.lower()
    if not any(_contains_whole_word(lowered, kw) for kw in DEADLINE_TRIGGER_KEYWORDS):
        return None

    today = today or date.today()
    for d in DEADLINES:
        days_left = (d["date"] - today).days
        if 0 <= days_left <= 14:
            return f"Lưu ý: {d['label']} còn {days_left} ngày nữa ({d['date'].strftime('%d/%m/%Y')})."
    return None