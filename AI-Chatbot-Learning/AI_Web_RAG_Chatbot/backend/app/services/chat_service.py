from typing import Any, AsyncIterator, Dict, List
from app.agents.graph import get_rag_graph
from app.agents.state import RAGAgentState
from app.database.chat_history import (
    add_message,
    create_session,
    get_session_messages,
)


def _build_initial_state(
    query: str,
    history: List[Dict[str, Any]],
) -> RAGAgentState:
    return {
        "query": query,
        "chat_history": history,
        "intent": "DOCUMENT_QUERY",
        "doc_context": "",
        "sources": [],
        "answer": "",
    }


async def _prepare_turn(session_id: str, query: str) -> List[Dict[str, Any]]:
    await create_session(title=query[:60] or "New Chat", session_id=session_id)
    return await get_session_messages(session_id, limit=12)


async def _persist_turn(
    session_id: str,
    query: str,
    answer: str,
    sources: List[Dict[str, Any]],
) -> None:
    await add_message(session_id=session_id, role="user", content=query)
    await add_message(
        session_id=session_id,
        role="assistant",
        content=answer,
        sources=sources,
    )


async def run_chat_turn(
    session_id: str,
    query: str,
    use_web_search: bool = False,
) -> Dict[str, Any]:
    """Execute one strict Document RAG turn and persist messages to SQLite."""
    del use_web_search  # Pure strict RAG mode ignores external web search
    history = await _prepare_turn(session_id, query)

    graph = get_rag_graph()
    final_state = await graph.ainvoke(_build_initial_state(query, history))

    answer = final_state.get("answer", "")
    sources = final_state.get("sources", [])
    await _persist_turn(session_id, query, answer, sources)

    return {
        "session_id": session_id,
        "answer": answer,
        "sources": sources,
    }


async def stream_chat_turn(
    session_id: str,
    query: str,
    use_web_search: bool = False,
) -> AsyncIterator[Dict[str, Any]]:
    """Stream strict Document RAG progress events followed by the persisted final answer."""
    del use_web_search
    history = await _prepare_turn(session_id, query)
    state: Dict[str, Any] = dict(_build_initial_state(query, history))

    yield {"event": "status", "data": {"step": "Searching & verifying relevant documents..."}}

    graph = get_rag_graph()
    async for update in graph.astream(state, stream_mode="updates"):
        for node_name, node_output in update.items():
            if isinstance(node_output, dict):
                state.update(node_output)

            if node_name == "retrieve_docs":
                if state.get("intent") == "CHITCHAT":
                    yield {"event": "status", "data": {"step": "Preparing reply..."}}
                elif state.get("doc_context"):
                    yield {"event": "status", "data": {"step": "Drafting grounded answer from sources..."}}
                else:
                    yield {"event": "status", "data": {"step": "No matching documents found..."}}

    answer = state.get("answer", "")
    sources = state.get("sources", [])
    await _persist_turn(session_id, query, answer, sources)

    yield {
        "event": "message",
        "data": {
            "session_id": session_id,
            "answer": answer,
            "sources": sources,
        },
    }
