"""SQLite persistence layer for Jarvis notes, reminders, clipboard, and history."""

from __future__ import annotations

import sqlite3
import threading
import time
from typing import Any

from .config import ensure_data_dir

DB_PATH = ensure_data_dir() / "jarvis.db"
_lock = threading.Lock()


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _lock, _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message TEXT NOT NULL,
                due_at REAL NOT NULL,
                created_at REAL NOT NULL,
                triggered INTEGER NOT NULL DEFAULT 0,
                done INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                text TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'local',
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS clipboard (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL,
                created_at REAL NOT NULL
            );
            """
        )


# --- Notes ---
def add_note(content: str, title: str = "") -> dict[str, Any]:
    now = time.time()
    title = title.strip() or (content.strip()[:40] + ("..." if len(content.strip()) > 40 else ""))
    with _lock, _connect() as conn:
        cur = conn.execute(
            "INSERT INTO notes (title, content, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (title, content.strip(), now, now),
        )
        note_id = cur.lastrowid
    return {"id": note_id, "title": title, "content": content.strip(), "created_at": now, "updated_at": now}


def list_notes(search: str = "") -> list[dict[str, Any]]:
    with _lock, _connect() as conn:
        if search.strip():
            q = f"%{search.strip()}%"
            rows = conn.execute(
                "SELECT * FROM notes WHERE title LIKE ? OR content LIKE ? ORDER BY updated_at DESC LIMIT 100",
                (q, q),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM notes ORDER BY updated_at DESC LIMIT 100").fetchall()
    return [dict(r) for r in rows]


def delete_note(note_id: int) -> bool:
    with _lock, _connect() as conn:
        cur = conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        return cur.rowcount > 0


# --- Reminders & Timers ---
def add_reminder(message: str, due_at: float) -> dict[str, Any]:
    now = time.time()
    with _lock, _connect() as conn:
        cur = conn.execute(
            "INSERT INTO reminders (message, due_at, created_at, triggered, done) VALUES (?, ?, ?, 0, 0)",
            (message.strip(), due_at, now),
        )
        rid = cur.lastrowid
    return {
        "id": rid,
        "message": message.strip(),
        "due_at": due_at,
        "created_at": now,
        "triggered": 0,
        "done": 0,
    }


def list_reminders(include_done: bool = False) -> list[dict[str, Any]]:
    with _lock, _connect() as conn:
        if include_done:
            rows = conn.execute("SELECT * FROM reminders ORDER BY due_at ASC LIMIT 100").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM reminders WHERE done = 0 ORDER BY due_at ASC LIMIT 100"
            ).fetchall()
    return [dict(r) for r in rows]


def pop_due_reminders() -> list[dict[str, Any]]:
    now = time.time()
    with _lock, _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM reminders WHERE done = 0 AND triggered = 0 AND due_at <= ? ORDER BY due_at ASC",
            (now,),
        ).fetchall()
        ids = [r["id"] for r in rows]
        if ids:
            conn.executemany("UPDATE reminders SET triggered = 1 WHERE id = ?", [(i,) for i in ids])
    return [dict(r) for r in rows]


def mark_reminder_done(reminder_id: int) -> bool:
    with _lock, _connect() as conn:
        cur = conn.execute("UPDATE reminders SET done = 1, triggered = 1 WHERE id = ?", (reminder_id,))
        return cur.rowcount > 0


def delete_reminder(reminder_id: int) -> bool:
    with _lock, _connect() as conn:
        cur = conn.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
        return cur.rowcount > 0


# --- Conversation History ---
def add_history(role: str, text: str, source: str = "local") -> dict[str, Any]:
    now = time.time()
    with _lock, _connect() as conn:
        cur = conn.execute(
            "INSERT INTO history (role, text, source, created_at) VALUES (?, ?, ?, ?)",
            (role, text, source, now),
        )
        hid = cur.lastrowid
    return {"id": hid, "role": role, "text": text, "source": source, "created_at": now}


def list_history(limit: int = 80) -> list[dict[str, Any]]:
    with _lock, _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM (SELECT * FROM history ORDER BY id DESC LIMIT ?) ORDER BY id ASC",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def clear_history() -> None:
    with _lock, _connect() as conn:
        conn.execute("DELETE FROM history")


# --- Clipboard History ---
def add_clipboard(content: str) -> dict[str, Any] | None:
    text = content.strip()
    if not text:
        return None
    if len(text) > 10000:
        text = text[:10000]
    now = time.time()
    with _lock, _connect() as conn:
        last = conn.execute("SELECT content FROM clipboard ORDER BY id DESC LIMIT 1").fetchone()
        if last and last["content"] == text:
            return None
        cur = conn.execute("INSERT INTO clipboard (content, created_at) VALUES (?, ?)", (text, now))
        cid = cur.lastrowid
        # Keep only the latest 60 items
        conn.execute(
            "DELETE FROM clipboard WHERE id NOT IN (SELECT id FROM clipboard ORDER BY id DESC LIMIT 60)"
        )
    return {"id": cid, "content": text, "created_at": now}


def list_clipboard(limit: int = 30) -> list[dict[str, Any]]:
    with _lock, _connect() as conn:
        rows = conn.execute("SELECT * FROM clipboard ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def clear_clipboard() -> None:
    with _lock, _connect() as conn:
        conn.execute("DELETE FROM clipboard")
