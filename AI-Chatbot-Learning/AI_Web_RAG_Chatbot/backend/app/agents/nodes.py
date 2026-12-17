import asyncio
import json
import re
from typing import Any, Dict, List, Tuple

from langchain_core.documents import Document
from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.state import RAGAgentState
from app.core.config import settings
from app.rag.generation import (
    build_chitchat_messages,
    build_messages,
    build_refusal_messages,
    extract_text_content,
    get_llm,
)
from app.rag.retriever import retrieve_relevant_docs


async def _classify_intent(query: str) -> str:
    """Classify strictly into CHITCHAT (pure greetings/thanks) vs DOCUMENT_QUERY."""
    llm = get_llm(temperature=0.0)
    messages = [
        SystemMessage(
            content=(
                "Classify the user's message into either 'CHITCHAT' or 'DOCUMENT_QUERY'.\n"
                "- Reply 'CHITCHAT' ONLY for pure greetings, farewells, thanks, or polite pleasantries "
                "in any language (e.g., 'hi', 'hello', 'hey', 'good morning', 'kaise ho', 'kya haal hai', "
                "'thanks', 'shukriya', 'bye', 'who are you').\n"
                "- Reply 'DOCUMENT_QUERY' for EVERYTHING else — including factual questions, general knowledge "
                "(e.g., 'who is the pm of india', 'capital of france', 'what is python'), document/image queries, "
                "definitions, numbers, summaries, or instructions.\n"
                "Reply with ONLY 'CHITCHAT' or 'DOCUMENT_QUERY'."
            )
        ),
        HumanMessage(content=query),
    ]
    res = await llm.ainvoke(messages)
    verdict = extract_text_content(res.content).strip().upper()
    return "CHITCHAT" if verdict.startswith("CHITCHAT") else "DOCUMENT_QUERY"


def _parse_selected_indices(raw_verdict: str, total_chunks: int) -> List[int]:
    text = raw_verdict.strip()
    if not text or text.upper() == "NONE":
        return []
    match = re.search(r"\[[\d,\s]*\]", text)
    if match:
        try:
            parsed = json.loads(match.group(0))
            return [
                int(idx)
                for idx in dict.fromkeys(parsed)
                if isinstance(idx, int) and 0 <= idx < total_chunks
            ]
        except Exception:
            pass
    nums = [int(n) for n in re.findall(r"\b\d+\b", text)]
    return [idx for idx in dict.fromkeys(nums) if 0 <= idx < total_chunks]


async def _select_relevant_chunks(
    query: str,
    candidates: List[Tuple[Document, float]],
) -> List[Tuple[Document, float]]:
    """Use Gemini at temperature 0 to keep ONLY chunks that directly answer or provide evidence for the query."""
    if not candidates:
        return []

    formatted_candidates = "\n\n".join(
        f"[{idx}] {doc.page_content[:1200]}"
        for idx, (doc, _) in enumerate(candidates)
    )

    llm = get_llm(temperature=0.0)
    grader_messages = [
        SystemMessage(
            content=(
                "You are a strict per-chunk relevance filter for a Document RAG system.\n"
                "Given a User Question and numbered Candidate Chunks from uploaded documents/images/URLs, "
                "select ONLY the chunk indices that actually contain facts, data, or evidence needed to answer the question.\n"
                "STRICT RULES:\n"
                "1. Reject a chunk if it only shares an incidental keyword (e.g., mentioning 'India' in an address "
                "does NOT answer 'Who is the PM of India?').\n"
                "2. Accept semantic matches when the chunk genuinely answers the question (e.g., CV skills for 'my skills', "
                "invoice totals for 'amount due', image OCR text for questions about an uploaded image).\n"
                "3. Return ONLY a JSON array of matching 0-based integer indices (e.g., [0, 2]), or [] if none are relevant."
            )
        ),
        HumanMessage(
            content=(
                f"User Question: {query}\n\n"
                f"Candidate Chunks:\n{formatted_candidates}"
            )
        ),
    ]
    res = await llm.ainvoke(grader_messages)
    selected = _parse_selected_indices(extract_text_content(res.content), len(candidates))
    return [candidates[idx] for idx in selected[: settings.TOP_K_RESULTS]]


def _format_source_label(doc: Document) -> str:
    meta = doc.metadata or {}
    source_type = meta.get("source_type", "document")
    if source_type == "url":
        return str(meta.get("title") or meta.get("source") or "Web Page")
    src_name = str(meta.get("source", "Document"))
    page = meta.get("page")
    sheet = meta.get("sheet")
    if page:
        unit = "Slide" if source_type == "pptx" else "Page"
        return f"{src_name} ({unit} {page})"
    if sheet:
        return f"{src_name} (Sheet {sheet})"
    return src_name


async def retrieve_docs_node(state: RAGAgentState) -> Dict[str, Any]:
    """Classify intent, run hybrid retrieval, and keep only verified relevant chunks."""
    intent = await _classify_intent(state["query"])
    if intent == "CHITCHAT":
        return {"intent": "CHITCHAT", "doc_context": "", "sources": []}

    q_lower = state["query"].lower()
    personal_doc_hints = (
        "my ", "resume", "cv", "document", "pdf", "file", "uploaded",
        "image", "photo", "screenshot", "slide", "sheet", "excel", "table",
    )
    threshold = 0.15 if any(hint in q_lower for hint in personal_doc_hints) else 0.25

    candidates = await asyncio.to_thread(
        retrieve_relevant_docs,
        state["query"],
        k=8,
        score_threshold=threshold,
    )
    if not candidates:
        return {"intent": "DOCUMENT_QUERY", "doc_context": "", "sources": []}

    verified_hits = await _select_relevant_chunks(state["query"], candidates)
    if not verified_hits:
        return {"intent": "DOCUMENT_QUERY", "doc_context": "", "sources": []}

    context_blocks: List[str] = []
    sources: List[Dict[str, Any]] = []
    seen_sources = set()

    for doc, score in verified_hits:
        label = _format_source_label(doc)
        context_blocks.append(f"[Document: {label}]\n{doc.page_content}")

        if label not in seen_sources:
            seen_sources.add(label)
            source_type = doc.metadata.get("source_type", "document")
            source_entry: Dict[str, Any] = {
                "title": label,
                "source_type": source_type,
                "score": round(float(score), 3),
            }
            if source_type == "url" and doc.metadata.get("source"):
                source_entry["url"] = doc.metadata["source"]
            sources.append(source_entry)

    return {
        "intent": "DOCUMENT_QUERY",
        "doc_context": "\n\n---\n\n".join(context_blocks),
        "sources": sources,
    }


async def generate_answer_node(state: RAGAgentState) -> Dict[str, Any]:
    """Generate a strict document-grounded answer, polite greeting, or out-of-scope refusal."""
    llm = get_llm(temperature=0.0)
    intent = state.get("intent", "DOCUMENT_QUERY")
    doc_context = state.get("doc_context", "").strip()

    if intent == "CHITCHAT":
        messages = build_chitchat_messages(
            query=state["query"],
            chat_history=state.get("chat_history", []),
        )
    elif not doc_context:
        messages = build_refusal_messages(state["query"])
    else:
        messages = build_messages(
            query=state["query"],
            context=doc_context,
            chat_history=state.get("chat_history", []),
        )

    response = await llm.ainvoke(messages)
    return {"answer": extract_text_content(response.content)}
