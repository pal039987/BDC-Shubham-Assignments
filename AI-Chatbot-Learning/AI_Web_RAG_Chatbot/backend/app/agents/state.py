from typing import Any, Dict, List, TypedDict


class RAGAgentState(TypedDict):
    query: str
    chat_history: List[Dict[str, Any]]
    intent: str
    doc_context: str
    sources: List[Dict[str, Any]]
    answer: str
