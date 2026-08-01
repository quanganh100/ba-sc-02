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
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'student',
                reset_token TEXT,
                reset_token_expires_at TEXT,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS chat_feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                rating INTEGER NOT NULL,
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


def delete_session_history(session_id: str):
    """Xoá toàn bộ lịch sử chat của 1 session — dùng cho tính năng 'Xoá cuộc trò chuyện'."""
    with get_conn() as conn:
        conn.execute("DELETE FROM chat_logs WHERE session_id = ?", (session_id,))


# ---- Users (auth) ----

def create_user(name: str, email: str, password_hash: str, role: str = "student") -> dict:
    with get_conn() as conn:
        cursor = conn.execute(
            """INSERT INTO users (name, email, password_hash, role, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (name, email, password_hash, role, datetime.now().isoformat()),
        )
        user_id = cursor.lastrowid
    return get_user_by_id(user_id)


def get_user_by_email(email: str) -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        return dict(row) if row else None


def get_user_by_id(user_id: int) -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def update_user_name(user_id: int, name: str) -> dict:
    with get_conn() as conn:
        conn.execute("UPDATE users SET name = ? WHERE id = ?", (name, user_id))
    return get_user_by_id(user_id)


def update_user_password(user_id: int, password_hash: str):
    with get_conn() as conn:
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id))


def set_reset_token(user_id: int, token: str, expires_at: str):
    with get_conn() as conn:
        conn.execute(
            "UPDATE users SET reset_token = ?, reset_token_expires_at = ? WHERE id = ?",
            (token, expires_at, user_id),
        )


def get_user_by_reset_token(token: str) -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE reset_token = ?", (token,)).fetchone()
        return dict(row) if row else None


def clear_reset_token(user_id: int):
    with get_conn() as conn:
        conn.execute(
            "UPDATE users SET reset_token = NULL, reset_token_expires_at = NULL WHERE id = ?",
            (user_id,),
        )


# ---- Feedback (thumbs up/down) ----

def save_feedback(session_id: str, question: str, answer: str, rating: int):
    """rating: 1 (thumbs up) hoặc -1 (thumbs down)."""
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO chat_feedback (session_id, question, answer, rating, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (session_id, question, answer, rating, datetime.now().isoformat()),
        )


def get_feedback_stats():
    with get_conn() as conn:
        total = conn.execute("SELECT COUNT(*) AS c FROM chat_feedback").fetchone()["c"]
        up = conn.execute("SELECT COUNT(*) AS c FROM chat_feedback WHERE rating = 1").fetchone()["c"]
        down = conn.execute("SELECT COUNT(*) AS c FROM chat_feedback WHERE rating = -1").fetchone()["c"]
        worst = conn.execute(
            "SELECT question, answer, created_at FROM chat_feedback WHERE rating = -1 ORDER BY created_at DESC LIMIT 20"
        ).fetchall()
        return {
            "tong_so_feedback": total,
            "so_thich": up,
            "so_khong_thich": down,
            "cau_tra_loi_bi_danh_gia_kem": [dict(row) for row in worst],
        }
