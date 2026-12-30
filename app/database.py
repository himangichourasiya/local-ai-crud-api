import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from app.config import get_settings


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ensure_parent_dir(db_path: str) -> None:
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with Row access and automatic commit/rollback."""
    db_path = get_settings().database_path
    _ensure_parent_dir(db_path)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create application tables if they do not exist."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                tags TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS qa_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                model TEXT NOT NULL,
                used_notes_context INTEGER NOT NULL DEFAULT 0,
                source_note_ids TEXT NOT NULL DEFAULT '[]',
                response_time_ms INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )


def check_db_health() -> bool:
    """Return True if SQLite accepts a basic query."""
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1").fetchone()
        return True
    except sqlite3.Error:
        return False


def _row_to_note(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "content": row["content"],
        "tags": json.loads(row["tags"] or "[]"),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _row_to_qa(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "question": row["question"],
        "answer": row["answer"],
        "model": row["model"],
        "used_notes_context": bool(row["used_notes_context"]),
        "source_note_ids": json.loads(row["source_note_ids"] or "[]"),
        "response_time_ms": row["response_time_ms"],
        "created_at": row["created_at"],
    }


# --- Notes CRUD ---

def create_note(title: str, content: str, tags: list[str]) -> dict[str, Any]:
    now = _utc_now()
    clean_tags = sorted({t.strip().lower() for t in tags if t.strip()})
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO notes (title, content, tags, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (title.strip(), content.strip(), json.dumps(clean_tags), now, now),
        )
        row = conn.execute("SELECT * FROM notes WHERE id = ?", (cur.lastrowid,)).fetchone()
        return _row_to_note(row)


def list_notes(
    search: Optional[str] = None,
    tag: Optional[str] = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    clauses: list[str] = []
    params: list[Any] = []

    if search and search.strip():
        like_term = f"%{search.strip()}%"
        clauses.append("(title LIKE ? OR content LIKE ?)")
        params.extend([like_term, like_term])

    if tag and tag.strip():
        tag_pattern = f'%"{tag.strip().lower()}"%'
        clauses.append("tags LIKE ?")
        params.append(tag_pattern)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    with get_connection() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM notes {where_sql}",
            params,
        ).fetchone()["cnt"]
        rows = conn.execute(
            f"""
            SELECT * FROM notes
            {where_sql}
            ORDER BY updated_at DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()
    return [_row_to_note(r) for r in rows], total


def get_note(note_id: int) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    return _row_to_note(row) if row else None


def update_note(
    note_id: int,
    title: Optional[str] = None,
    content: Optional[str] = None,
    tags: Optional[list[str]] = None,
) -> Optional[dict[str, Any]]:
    existing = get_note(note_id)
    if not existing:
        return None

    new_title = title.strip() if title is not None else existing["title"]
    new_content = content.strip() if content is not None else existing["content"]
    if tags is not None:
        new_tags = sorted({t.strip().lower() for t in tags if t.strip()})
    else:
        new_tags = existing["tags"]
    now = _utc_now()

    with get_connection() as conn:
        conn.execute(
            """
            UPDATE notes
            SET title = ?, content = ?, tags = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_title, new_content, json.dumps(new_tags), now, note_id),
        )
        row = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    return _row_to_note(row)


def delete_note(note_id: int) -> bool:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
    return cur.rowcount > 0


def find_relevant_notes(question: str, limit: int = 3) -> list[dict[str, Any]]:
    """Lightweight keyword search across notes for optional AI context."""
    stopwords = {
        "the", "and", "for", "with", "that", "this", "from", "what", "when",
        "where", "which", "who", "how", "why", "about", "into", "your", "have",
        "does", "are", "was", "were", "can", "could", "should", "would",
    }
    tokens = [
        tok for tok in re.findall(r"[a-zA-Z0-9]{3,}", question.lower())
        if tok not in stopwords
    ]
    if not tokens:
        notes, _ = list_notes(limit=limit, offset=0)
        return notes

    unique_tokens = list(dict.fromkeys(tokens))[:8]
    score_parts = []
    params: list[Any] = []
    for tok in unique_tokens:
        like_term = f"%{tok}%"
        score_parts.append(
            "(CASE WHEN LOWER(title) LIKE ? THEN 2 ELSE 0 END + "
            "CASE WHEN LOWER(content) LIKE ? THEN 1 ELSE 0 END)"
        )
        params.extend([like_term, like_term])

    score_expr = " + ".join(score_parts)
    with get_connection() as conn:
        rows = conn.execute(
            f"""
            SELECT *, ({score_expr}) AS relevance
            FROM notes
            WHERE ({score_expr}) > 0
            ORDER BY relevance DESC, updated_at DESC
            LIMIT ?
            """,
            [*params, *params, limit],
        ).fetchall()
    return [_row_to_note(r) for r in rows]


# --- AI Q&A History CRUD ---

def create_qa_record(
    question: str,
    answer: str,
    model: str,
    used_notes_context: bool,
    source_note_ids: list[int],
    response_time_ms: int,
) -> dict[str, Any]:
    now = _utc_now()
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO qa_history (
                question, answer, model, used_notes_context,
                source_note_ids, response_time_ms, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                question.strip(),
                answer.strip(),
                model,
                1 if used_notes_context else 0,
                json.dumps(source_note_ids),
                response_time_ms,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM qa_history WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _row_to_qa(row)


def list_qa_history(
    search: Optional[str] = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    clauses: list[str] = []
    params: list[Any] = []
    if search and search.strip():
        like_term = f"%{search.strip()}%"
        clauses.append("(question LIKE ? OR answer LIKE ?)")
        params.extend([like_term, like_term])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_connection() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM qa_history {where_sql}",
            params,
        ).fetchone()["cnt"]
        rows = conn.execute(
            f"""
            SELECT * FROM qa_history
            {where_sql}
            ORDER BY created_at DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()
    return [_row_to_qa(r) for r in rows], total


def get_qa_record(qa_id: int) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM qa_history WHERE id = ?", (qa_id,)).fetchone()
    return _row_to_qa(row) if row else None


def delete_qa_record(qa_id: int) -> bool:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM qa_history WHERE id = ?", (qa_id,))
    return cur.rowcount > 0
