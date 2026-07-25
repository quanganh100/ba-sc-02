"""
chunking.py
Logic chunking dùng CHUNG cho build_index.py và test_chunking.py — để 2 nơi
không bao giờ lệch nhau nữa.

Thuật toán: recursive character splitting (cùng ý tưởng với
LangChain's RecursiveCharacterTextSplitter, viết lại thuần Python, không kéo
thêm dependency).

Thứ tự ưu tiên cắt (separators): thử tách theo heading cấp 2 (##) trước, rồi
heading cấp 1 (#), rồi đoạn văn (\n\n), rồi dòng (\n), rồi khoảng trắng,
và CHỈ cắt cứng theo từng ký tự khi không còn lựa chọn nào khác — nhờ vậy
chunk hiếm khi bị cắt ngang giữa từ/câu/mục như cách cắt ký tự thô cũ.
"""

DEFAULT_SEPARATORS = ["\n## ", "\n# ", "\n\n", "\n", " ", ""]


def _split_by_separator(text: str, separator: str) -> list[str]:
    """Tách text theo separator, giữ lại separator ở đầu mỗi phần (trừ phần đầu tiên)
    để không mất thông tin cấu trúc (vd giữ lại '## ' của heading)."""
    if separator == "":
        return list(text)  # bất khả kháng: tách từng ký tự

    parts = text.split(separator)
    result = []
    for i, part in enumerate(parts):
        result.append(part if i == 0 else separator + part)
    return [p for p in result if p]


def _recursive_split(text: str, separators: list[str], chunk_size: int) -> list[str]:
    """Đệ quy: thử separator hiện tại; phần nào vẫn dài hơn chunk_size thì
    tiếp tục tách bằng separator tiếp theo (ưu tiên thấp hơn)."""
    if not separators:
        return [text]

    sep, *rest_separators = separators
    splits = _split_by_separator(text, sep)

    result = []
    for piece in splits:
        if len(piece) <= chunk_size:
            result.append(piece)
        else:
            result.extend(_recursive_split(piece, rest_separators, chunk_size))
    return result


def _merge_splits(splits: list[str], chunk_size: int, chunk_overlap: int) -> list[str]:
    """Gộp các mảnh nhỏ lại thành chunk gần sát chunk_size nhất có thể,
    có overlap giữa 2 chunk liên tiếp để không mất ngữ cảnh ở ranh giới."""
    chunks = []
    current = ""

    for piece in splits:
        if len(current) + len(piece) <= chunk_size:
            current += piece
        else:
            if current.strip():
                chunks.append(current.strip())
            # Chunk mới bắt đầu bằng phần đuôi (overlap) của chunk trước, để giữ ngữ cảnh
            tail = current[-chunk_overlap:] if chunk_overlap > 0 else ""
            current = tail + piece

    if current.strip():
        chunks.append(current.strip())

    return chunks


def chunk_text(
    text: str,
    chunk_size: int = 500,
    chunk_overlap: int = 80,
    separators: list[str] | None = None,
) -> list[str]:
    """
    Hàm chính dùng ở build_index.py và test_chunking.py.
    Tôn trọng cấu trúc markdown (heading, đoạn văn) trước khi cắt cứng theo ký tự.
    """
    separators = separators or DEFAULT_SEPARATORS
    atomic_pieces = _recursive_split(text, separators, chunk_size)
    return _merge_splits(atomic_pieces, chunk_size, chunk_overlap)
