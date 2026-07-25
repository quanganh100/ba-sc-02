"""
db.py
Quản lý SQLite database lưu thông tin ứng viên (lead) và lịch sử hội thoại.

Bảng leads lưu đủ thông tin để phòng tuyển sinh trả lời được câu hỏi kiểu:
"Hôm nay có bao nhiêu ứng viên hỏi về ngành CNTT?" -> cần cột nganh_quan_tam + created_at
"Ai cần liên hệ gấp?" -> cần cột needs_human
"""
import os
import sqlite3
from datetime import datetime
from contextlib import contextmanager

# Mặc định "leads.db" (chạy local, không Docker). Khi chạy trong Docker, đặt
# DB_PATH=/app/db_data/leads.db trong .env và mount volume /app/db_data để dữ liệu
# không mất khi container bị xóa/rebuild.
DB_PATH = os.getenv("DB_PATH", "leads.db")
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True) if os.path.dirname(DB_PATH) else None


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                name TEXT,
                contact TEXT,
                nganh_quan_tam TEXT,
                last_question TEXT,
                needs_human INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS chat_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)


def save_lead(session_id: str, name: str = None, contact: str = None,
              nganh_quan_tam: str = None, last_question: str = None,
              needs_human: bool = False):
    """Lưu lead mới, hoặc cập nhật lead đã tồn tại cho cùng session_id."""
    with get_conn() as conn:
        existing = conn.execute(
            "SELECT id FROM leads WHERE session_id = ?", (session_id,)
        ).fetchone()
        if existing:
            conn.execute(
                """UPDATE leads SET
                    name = COALESCE(?, name),
                    contact = COALESCE(?, contact),
                    nganh_quan_tam = COALESCE(?, nganh_quan_tam),
                    last_question = COALESCE(?, last_question),
                    needs_human = ?
                   WHERE session_id = ?""",
                (name, contact, nganh_quan_tam, last_question, int(needs_human), session_id),
            )
        else:
            conn.execute(
                """INSERT INTO leads
                   (session_id, name, contact, nganh_quan_tam, last_question, needs_human, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (session_id, name, contact, nganh_quan_tam, last_question,
                 int(needs_human), datetime.now().isoformat()),
            )


def log_chat(session_id: str, question: str, answer: str):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO chat_logs (session_id, question, answer, created_at) VALUES (?, ?, ?, ?)",
            (session_id, question, answer, datetime.now().isoformat()),
        )


def get_leads():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM leads ORDER BY created_at DESC").fetchall()
        return [dict(row) for row in rows]


def get_session_history(session_id: str):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT question, answer, created_at FROM chat_logs WHERE session_id = ? ORDER BY created_at",
            (session_id,),
        ).fetchall()
        return [dict(row) for row in rows]
