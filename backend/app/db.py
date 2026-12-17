"""SQLite persistence for chat sessions and conversation history."""

import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import Any
from dotenv import load_dotenv

load_dotenv()


def _utc_now() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


# WHY: Ensuring the parent directory exists and enabling row_factory + foreign
# keys on every connection keeps SQLite safe across fresh installs and allows
# dictionary-style column access without an ORM.
def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    """Open and return a SQLite database connection.

    Ensures the parent directory exists and configures row factory
    for dict-like row access.
    """
    path = db_path or os.getenv("SQLITE_DB_PATH", "./data/chat_history.db")
    parent_dir = os.path.dirname(path)
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)

    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# WHY: Running CREATE TABLE IF NOT EXISTS at startup makes the backend
# self-initializing on first run without requiring a separate migration tool.
def init_db() -> None:
    """Initialize the SQLite database schema if it does not already exist.

    Creates tables for chat sessions and individual messages (including
    role, content, optional cited sources as JSON, and timestamps), and
    safely migrates older databases missing the sessions.title column.
    """
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                title TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(sessions)").fetchall()
        }
        if "title" not in columns:
            conn.execute("ALTER TABLE sessions ADD COLUMN title TEXT")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                sources TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
            )
            """
        )
        conn.commit()


# WHY: Using INSERT OR IGNORE lets the frontend supply any new session_id on
# POST /ask and automatically register it before saving messages.
def ensure_session(session_id: str, title: str | None = None) -> None:
    """Create a chat session row if it does not already exist."""
    now = _utc_now()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO sessions (id, title, created_at, updated_at)
            VALUES (?, ?, ?, ?)
            """,
            (session_id, title, now, now),
        )
        conn.commit()


# WHY: Storing sources as a JSON string in the messages table keeps the schema
# simple (two tables total) while preserving structured citations for the UI.
def save_message(
    session_id: str,
    role: str,
    content: str,
    sources: list[dict[str, Any]] | None = None,
) -> None:
    """Persist a single chat message ('user' or 'assistant') to SQLite.

    Optionally stores serialized source citations (filename, page, snippet)
    alongside assistant responses.
    """
    ensure_session(session_id)
    now = _utc_now()
    sources_json = json.dumps(sources) if sources is not None else None

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO messages (session_id, role, content, sources, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (session_id, role, content, sources_json, now),
        )
        if role == "user":
            candidate_title = " ".join(content.split())[:40]
            if candidate_title:
                conn.execute(
                    """
                    UPDATE sessions
                    SET title = ?
                    WHERE id = ? AND (title IS NULL OR title = '')
                    """,
                    (candidate_title, session_id),
                )
        conn.execute(
            "UPDATE sessions SET updated_at = ? WHERE id = ?",
            (now, session_id),
        )
        conn.commit()


# WHY: Ordering by id ASC returns messages in exact chronological order, and
# parsing the JSON sources column restores structured citations for the frontend.
def get_chat_history(session_id: str, limit: int = 50) -> list[dict[str, Any]]:
    """Fetch the most recent messages for a chat session in chronological order."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, session_id, role, content, sources, created_at
            FROM messages
            WHERE session_id = ?
            ORDER BY id ASC
            LIMIT ?
            """,
            (session_id, limit),
        ).fetchall()

    messages: list[dict[str, Any]] = []
    for row in rows:
        messages.append(
            {
                "id": row["id"],
                "session_id": row["session_id"],
                "role": row["role"],
                "content": row["content"],
                "sources": json.loads(row["sources"]) if row["sources"] else [],
                "created_at": row["created_at"],
            }
        )
    return messages


def list_sessions() -> list[dict[str, Any]]:
    """Return all saved chat sessions ordered by most recently updated."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, title, updated_at
            FROM sessions
            ORDER BY updated_at DESC
            """
        ).fetchall()

    return [
        {
            "id": row["id"],
            "title": row["title"] or "New Chat",
            "updated_at": row["updated_at"],
        }
        for row in rows
    ]


def rename_session(session_id: str, title: str) -> bool:
    """Update the title of an existing chat session."""
    with get_connection() as conn:
        cursor = conn.execute(
            "UPDATE sessions SET title = ? WHERE id = ?",
            (title, session_id),
        )
        conn.commit()
        return cursor.rowcount > 0


def delete_session(session_id: str) -> bool:
    """Delete a chat session and all of its associated messages from SQLite."""
    with get_connection() as conn:
        conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
        cursor = conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        conn.commit()
        return cursor.rowcount > 0
