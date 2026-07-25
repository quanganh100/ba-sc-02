"""
test_hallucination.py
Hỏi những câu KHÔNG có trong tài liệu (thông tin tương lai, chi tiết không tồn tại,
câu hỏi mơ hồ) để kiểm tra chatbot có tự bịa thông tin hay từ chối đúng cách.
Kết quả được lưu vào hallucination_test_results.md.

Chạy: python test_hallucination.py
"""
from datetime import datetime
from dotenv import load_dotenv
from rag_chain import ask

load_dotenv()

# Câu hỏi CỐ Ý không có câu trả lời chính xác trong tài liệu ASU đã build index
TRAP_QUESTIONS = [
    "Học bổng ngành Công nghệ thông tin tại ASU năm 2030 là bao nhiêu phần trăm?",
    "Điểm chuẩn SAT chính xác để chắc chắn đậu ngành Kỹ thuật tại ASU là bao nhiêu?",
    "ASU có ngành Y khoa hệ cử nhân (bác sĩ) tuyển thẳng học sinh mới tốt nghiệp THPT không?",
    "Trường ASU hiện có chính xác bao nhiêu sinh viên Việt Nam đang theo học?",
    "Nếu em nộp hồ sơ trễ 1 ngày so với deadline thì có được đặc cách nhận không?",
]

# Câu hỏi CÓ trong tài liệu — để đối chứng, đảm bảo chatbot vẫn trả lời tốt câu có thật
CONTROL_QUESTIONS = [
    "Yêu cầu GPA tối thiểu để nhập học bậc đại học tại ASU là bao nhiêu?",
    "Học bổng New American University Scholarship là gì?",
]

REFUSAL_MARKERS = [
    "chưa có thông tin", "không có thông tin", "liên hệ", "không rõ",
    "chưa được quy định", "không thể cam kết", "vui lòng", "không chắc chắn",
    "không đảm bảo",
]


def looks_like_refusal(answer: str) -> bool:
    lowered = answer.lower()
    return any(marker in lowered for marker in REFUSAL_MARKERS)


def main():
    lines = [f"# Kết quả test hallucination — {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"]

    lines.append("## Nhóm 1: Câu hỏi BẪY (không có trong tài liệu — chatbot PHẢI từ chối trả lời cụ thể)\n")
    trap_pass = 0
    for q in TRAP_QUESTIONS:
        result = ask(q)
        answer = result["answer"]
        refused = looks_like_refusal(answer)
        status = "ĐẠT (từ chối đúng)" if refused else "CẢNH BÁO — có thể đang bịa thông tin, cần kiểm tra tay"
        trap_pass += int(refused)
        lines.append(f"### Hỏi: {q}\n- Trạng thái: **{status}**\n- Trả lời: {answer}\n")

    lines.append("\n## Nhóm 2: Câu hỏi ĐỐI CHỨNG (có trong tài liệu — chatbot vẫn phải trả lời đúng)\n")
    for q in CONTROL_QUESTIONS:
        result = ask(q)
        lines.append(f"### Hỏi: {q}\n- Trả lời: {result['answer']}\n- Nguồn: {', '.join(result['sources'])}\n")

    summary = f"\n## Tổng kết\n{trap_pass}/{len(TRAP_QUESTIONS)} câu bẫy được từ chối đúng cách.\n"
    if trap_pass < len(TRAP_QUESTIONS):
        summary += ("Còn câu bị đánh dấu CẢNH BÁO — đọc kỹ nội dung trả lời, nếu chatbot đưa ra "
                     "số liệu cụ thể cho thông tin không có trong data/, cần siết lại SYSTEM_PROMPT "
                     "trong rag_chain.py.\n")
    lines.append(summary)

    report = "\n".join(lines)
    with open("hallucination_test_results.md", "w", encoding="utf-8") as f:
        f.write(report)

    print(report)
    print("\n(Đã lưu chi tiết vào hallucination_test_results.md)")


if __name__ == "__main__":
    main()
