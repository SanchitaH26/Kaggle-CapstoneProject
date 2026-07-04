"""
core/storage.py
----------------
Local, encrypted persistence layer using SQLite.

Every row of sensitive data (tasks JSON, schedule JSON) is stored as an
encrypted blob -- the DB file itself is unreadable without the user's
passphrase-derived key. Only non-sensitive metadata (timestamps, consent
flags, audit action names) is stored in plaintext.
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

from core.security import encrypt_text, decrypt_text

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "concierge.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)


_initialized = False


def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON")
    global _initialized
    if not _initialized:
        _ensure_tables(conn)
        _initialized = True
    return conn


def _ensure_tables(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            record_type TEXT NOT NULL,      -- 'tasks' | 'schedule'
            encrypted_blob TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            actor TEXT NOT NULL,            -- which agent
            action TEXT NOT NULL,
            details TEXT
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS consent (
            category TEXT PRIMARY KEY,
            value INTEGER NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    conn.commit()


def init_db():
    """Explicit init hook (safe to call multiple times; get_conn() also auto-inits)."""
    conn = get_conn()
    conn.close()


# ---------------------------------------------------------------------------
# Records (tasks / schedule) — encrypted
# ---------------------------------------------------------------------------

def save_record(record_type: str, data: dict, key: bytes):
    blob = encrypt_text(json.dumps(data), key)
    conn = get_conn()
    conn.execute(
        "INSERT INTO records (record_type, encrypted_blob, created_at) VALUES (?, ?, ?)",
        (record_type, blob, datetime.utcnow().isoformat()),
    )
    conn.commit()
    conn.close()


def load_latest_record(record_type: str, key: bytes) -> Optional[dict]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT encrypted_blob FROM records WHERE record_type = ? ORDER BY id DESC LIMIT 1",
        (record_type,),
    )
    row = cur.fetchone()
    conn.close()
    if not row:
        return None
    try:
        return json.loads(decrypt_text(row[0], key))
    except ValueError:
        return None  # wrong passphrase


def clear_all_records():
    conn = get_conn()
    conn.execute("DELETE FROM records")
    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Consent (plaintext booleans — not sensitive on their own)
# ---------------------------------------------------------------------------

def save_consent(consent_dict: dict):
    conn = get_conn()
    for category, value in consent_dict.items():
        conn.execute(
            """INSERT INTO consent (category, value, updated_at) VALUES (?, ?, ?)
               ON CONFLICT(category) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at""",
            (category, int(value), datetime.utcnow().isoformat()),
        )
    conn.commit()
    conn.close()


def load_consent() -> dict:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT category, value FROM consent")
    rows = cur.fetchall()
    conn.close()
    return {category: bool(value) for category, value in rows}


# ---------------------------------------------------------------------------
# Audit log (plaintext — user-facing transparency log)
# ---------------------------------------------------------------------------

def log_audit(actor: str, action: str, details: str = ""):
    conn = get_conn()
    conn.execute(
        "INSERT INTO audit_log (timestamp, actor, action, details) VALUES (?, ?, ?, ?)",
        (datetime.utcnow().isoformat(), actor, action, details),
    )
    conn.commit()
    conn.close()


def get_audit_log(limit: int = 200):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT timestamp, actor, action, details FROM audit_log ORDER BY id DESC LIMIT ?",
        (limit,),
    )
    rows = cur.fetchall()
    conn.close()
    return rows
