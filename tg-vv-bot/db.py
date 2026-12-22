import sqlite3
import time
from config import DB_PATH


def _conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    with _conn() as c:
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                phone       TEXT PRIMARY KEY,
                session_str TEXT NOT NULL,
                linked_at   INTEGER
            )
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS links (
                user_id TEXT PRIMARY KEY,
                phone   TEXT NOT NULL
            )
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT
            )
            """
        )


def put_session(phone: str, session_str: str):
    with _conn() as c:
        c.execute(
            """
            INSERT INTO sessions (phone, session_str, linked_at)
            VALUES (?, ?, ?)
            ON CONFLICT(phone) DO UPDATE SET
                session_str=excluded.session_str,
                linked_at=excluded.linked_at
            """,
            (phone, session_str, int(time.time())),
        )


def get_session_by_phone(phone: str):
    with _conn() as c:
        return c.execute(
            "SELECT * FROM sessions WHERE phone = ?", (phone,)
        ).fetchone()


def del_session(phone: str):
    with _conn() as c:
        c.execute("DELETE FROM sessions WHERE phone = ?", (phone,))


def all_sessions():
    with _conn() as c:
        return c.execute("SELECT * FROM sessions").fetchall()


def put_link(user_id: str, phone: str):
    with _conn() as c:
        c.execute(
            """
            INSERT INTO links (user_id, phone) VALUES (?, ?)
            ON CONFLICT(user_id) DO UPDATE SET phone=excluded.phone
            """,
            (str(user_id), phone),
        )


def get_link(user_id: str):
    with _conn() as c:
        return c.execute(
            "SELECT * FROM links WHERE user_id = ?", (str(user_id),)
        ).fetchone()


def del_link(user_id: str):
    with _conn() as c:
        c.execute("DELETE FROM links WHERE user_id = ?", (str(user_id),))


def get_setting(key: str, default=None):
    with _conn() as c:
        row = c.execute(
            "SELECT value FROM settings WHERE key = ?", (key,)
        ).fetchone()
        return row["value"] if row else default


def set_setting(key: str, value: str):
    with _conn() as c:
        c.execute(
            """
            INSERT INTO settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value
            """,
            (key, str(value)),
        )
