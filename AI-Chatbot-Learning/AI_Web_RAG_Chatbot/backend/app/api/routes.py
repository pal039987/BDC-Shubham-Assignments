import json
import uuid
from typing import Optional
from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel, Field, field_validator
from sse_starlette.sse import EventSourceResponse

from app.core.config import settings
from app.database.chat_history import delete_session, get_session_messages, list_sessions
from app.services.chat_service import run_chat_turn, stream_chat_turn
from app.services.document_service import (
    list_documents,
    process_uploaded_file,
    process_url,
    remove_document,
)

router = APIRouter()


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1)
    session_id: Optional[str] = None
    use_web_search: bool = False

    @field_validator("query")
    @classmethod
    def query_must_not_be_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Query must not be empty.")
        return stripped


class URLIngestRequest(BaseModel):
    url: str = Field(..., min_length=5)

    @field_validator("url")
    @classmethod
    def url_must_not_be_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("URL must not be empty.")
        return stripped


@router.get("/health")
async def health_check():
    return {
        "status": "ok",
        "service": "Strict Document & Visual RAG",
        "model": settings.GEMINI_MODEL,
    }


@router.post("/chat")
async def chat_endpoint(payload: ChatRequest):
    session_id = payload.session_id or str(uuid.uuid4())
    try:
        return await run_chat_turn(
            session_id=session_id,
            query=payload.query,
            use_web_search=payload.use_web_search,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/chat/stream")
async def chat_stream_endpoint(payload: ChatRequest):
    """SSE streaming endpoint returning status updates, final answer, and sources."""
    session_id = payload.session_id or str(uuid.uuid4())

    async def event_generator():
        try:
            async for item in stream_chat_turn(
                session_id=session_id,
                query=payload.query,
                use_web_search=payload.use_web_search,
            ):
                yield {
                    "event": item["event"],
                    "data": json.dumps(item["data"]),
                }
            yield {"event": "done", "data": "[DONE]"}
        except Exception as exc:
            yield {"event": "error", "data": json.dumps({"detail": str(exc)})}

    return EventSourceResponse(event_generator())


@router.get("/sessions")
async def get_sessions():
    return {"sessions": await list_sessions()}


@router.get("/sessions/{session_id}/messages")
async def get_messages(session_id: str):
    return {"session_id": session_id, "messages": await get_session_messages(session_id, limit=100)}


@router.delete("/sessions/{session_id}")
async def remove_session(session_id: str):
    await delete_session(session_id)
    return {"status": "deleted", "session_id": session_id}


@router.post("/documents/upload")
async def upload_document(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required.")
    try:
        content = await file.read()
        doc = await process_uploaded_file(content, file.filename)
        return {"status": "ingested", "document": doc}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/documents/url")
async def ingest_url(payload: URLIngestRequest):
    try:
        doc = await process_url(payload.url)
        return {"status": "ingested", "document": doc}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/documents")
async def get_documents():
    return {"documents": await list_documents()}


@router.delete("/documents/{doc_id}")
async def delete_document(doc_id: str):
    await remove_document(doc_id)
    return {"status": "deleted", "doc_id": doc_id}
