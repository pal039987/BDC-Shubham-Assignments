import asyncio
import uuid
from pathlib import Path
from typing import Any, Dict, List
import aiosqlite
from app.core.config import settings
from app.rag.ingestion import ingest_documents, load_file_documents, load_url_documents
from app.rag.retriever import delete_document_vectors


async def process_uploaded_file(file_bytes: bytes, filename: str) -> Dict[str, Any]:
    """Save uploaded file, extract text, store embeddings in ChromaDB, and record in SQLite."""
    doc_id = str(uuid.uuid4())
    safe_name = Path(filename).name
    saved_path = Path(settings.UPLOAD_DIR) / f"{doc_id}_{safe_name}"
    saved_path.write_bytes(file_bytes)

    try:
        raw_docs = await asyncio.to_thread(load_file_documents, str(saved_path), safe_name, doc_id)
        chunk_count = await asyncio.to_thread(ingest_documents, raw_docs)
    except Exception:
        saved_path.unlink(missing_ok=True)
        raise

    if chunk_count == 0:
        saved_path.unlink(missing_ok=True)
        raise ValueError("No readable text could be extracted from the uploaded file.")

    source_type = Path(safe_name).suffix.lower().lstrip(".") or "file"
    async with aiosqlite.connect(settings.SQLITE_DB_PATH) as db:
        await db.execute(
            "INSERT INTO documents (id, filename, source_type, chunk_count) VALUES (?, ?, ?, ?)",
            (doc_id, safe_name, source_type, chunk_count),
        )
        await db.commit()

    return {
        "id": doc_id,
        "filename": safe_name,
        "source_type": source_type,
        "chunk_count": chunk_count,
    }


async def process_url(url: str) -> Dict[str, Any]:
    """Scrape URL, store embeddings in ChromaDB, and record in SQLite."""
    doc_id = str(uuid.uuid4())
    raw_docs = await load_url_documents(url, doc_id)
    chunk_count = await asyncio.to_thread(ingest_documents, raw_docs)

    if chunk_count == 0:
        raise ValueError("No readable content could be extracted from the URL.")

    display_name = raw_docs[0].metadata.get("title") or url
    async with aiosqlite.connect(settings.SQLITE_DB_PATH) as db:
        await db.execute(
            "INSERT INTO documents (id, filename, source_type, chunk_count) VALUES (?, ?, ?, ?)",
            (doc_id, display_name, "url", chunk_count),
        )
        await db.commit()

    return {
        "id": doc_id,
        "filename": display_name,
        "url": url,
        "source_type": "url",
        "chunk_count": chunk_count,
    }


async def list_documents() -> List[Dict[str, Any]]:
    async with aiosqlite.connect(settings.SQLITE_DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT id, filename, source_type, chunk_count, created_at FROM documents ORDER BY created_at DESC, rowid DESC"
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def remove_document(doc_id: str) -> None:
    await asyncio.to_thread(delete_document_vectors, doc_id)
    for file_path in Path(settings.UPLOAD_DIR).glob(f"{doc_id}_*"):
        file_path.unlink(missing_ok=True)
    async with aiosqlite.connect(settings.SQLITE_DB_PATH) as db:
        await db.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        await db.commit()
