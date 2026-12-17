import json
import uuid
from typing import Any, Dict, List, Optional
import aiosqlite
from app.core.config import settings


async def create_session(title: str = "New Chat", session_id: Optional[str] = None) -> Dict[str, Any]:
    sid = session_id or str(uuid.uuid4())
    async with aiosqlite.connect(settings.SQLITE_DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO sessions (id, title) VALUES (?, ?)",
            (sid, title[:80]),
        )
        await db.commit()
    return {"id": sid, "title": title[:80]}


async def list_sessions() -> List[Dict[str, Any]]:
    async with aiosqlite.connect(settings.SQLITE_DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT id, title, created_at FROM sessions ORDER BY created_at DESC, rowid DESC"
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def delete_session(session_id: str) -> None:
    async with aiosqlite.connect(settings.SQLITE_DB_PATH) as db:
        await db.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
        await db.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        await db.commit()


async def add_message(
    session_id: str,
    role: str,
    content: str,
    sources: Optional[List[Dict[str, Any]]] = None,
) -> None:
    sources_json = json.dumps(sources or [])
    async with aiosqlite.connect(settings.SQLITE_DB_PATH) as db:
        await db.execute(
            "INSERT INTO messages (session_id, role, content, sources) VALUES (?, ?, ?, ?)",
            (session_id, role, content, sources_json),
        )
        await db.commit()


async def get_session_messages(session_id: str, limit: int = 20) -> List[Dict[str, Any]]:
    async with aiosqlite.connect(settings.SQLITE_DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        # Fetch the most recent `limit` messages, then reverse into chronological order.
        cursor = await db.execute(
            """
            SELECT id, session_id, role, content, sources, created_at
            FROM messages
            WHERE session_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (session_id, limit),
        )
        rows = await cursor.fetchall()
        results = []
        for row in reversed(rows):
            item = dict(row)
            item["sources"] = json.loads(item["sources"] or "[]")
            results.append(item)
        return results
