"""
guardrails_check.py
Lớp guardrail BỔ SUNG dựa trên thư viện Guardrails AI (guardrails-ai), kiểm tra
CÂU TRẢ LỜI của Claude bằng code, sau khi đã sinh ra — độc lập với guardrail
"dặn dò" trong SYSTEM_PROMPT của rag_chain.py.

Khác biệt quan trọng:
- SYSTEM_PROMPT (rag_chain.py)  -> guardrail "mềm", dựa vào việc Claude tự giác nghe lời.
- guardrails_check.py (file này) -> guardrail "cứng", quét lại output bằng validator
  cụ thể, không phụ thuộc việc model có tuân thủ hay không.

CÀI ĐẶT (làm 1 LẦN, xem hướng dẫn chi tiết mình gửi kèm câu trả lời):
  pip install guardrails-ai
  guardrails configure
  guardrails hub install hub://guardrails/toxic_language
  guardrails hub install hub://guardrails/detect_pii
"""
from guardrails import Guard, OnFailAction
from guardrails.hub import ToxicLanguage, DetectPII

# Guard được khởi tạo 1 lần khi import module (không tạo lại mỗi câu hỏi — tốn thời gian).
_output_guard = Guard().use_many(
    ToxicLanguage(threshold=0.5, validation_method="sentence", on_fail=OnFailAction.FIX),
    DetectPII(pii_entities=["EMAIL_ADDRESS", "PHONE_NUMBER"], on_fail=OnFailAction.FIX),
)


def check_answer(answer_text: str) -> dict:
    """
    Chạy câu trả lời qua các validator (độc hại, PII).
    Trả về dict:
      - passed: bool — có vi phạm gì không (True = sạch hoặc đã tự sửa được)
      - final_text: text cuối cùng nên trả cho người dùng (đã sửa nếu cần)
      - warnings: list mô tả vi phạm phát hiện được, để log/debug (không hiển thị cho người dùng)
    """
    try:
        result = _output_guard.validate(answer_text)
        return {
            "passed": bool(result.validation_passed),
            "final_text": result.validated_output or answer_text,
            "warnings": [] if result.validation_passed else ["Có nội dung bị guardrail chỉnh sửa/lọc."],
        }
    except Exception as e:
        # QUAN TRỌNG: nếu bản thân Guard bị lỗi (vd hết hạn mức Guardrails Hub, mất mạng),
        # KHÔNG được chặn luôn câu trả lời gốc của Claude — thà trả lời chưa qua guard
        # còn hơn làm cả chatbot ngừng hoạt động vì 1 dịch vụ phụ trợ bị lỗi.
        return {"passed": True, "final_text": answer_text, "warnings": [f"Guard lỗi nội bộ (đã bỏ qua): {e}"]}
