from functools import lru_cache
from langgraph.graph import END, START, StateGraph
from app.agents.nodes import generate_answer_node, retrieve_docs_node
from app.agents.state import RAGAgentState


@lru_cache(maxsize=1)
def get_rag_graph():
    """Compile and cache the LangGraph strict Document RAG workflow."""
    workflow = StateGraph(RAGAgentState)

    workflow.add_node("retrieve_docs", retrieve_docs_node)
    workflow.add_node("generate", generate_answer_node)

    workflow.add_edge(START, "retrieve_docs")
    workflow.add_edge("retrieve_docs", "generate")
    workflow.add_edge("generate", END)

    return workflow.compile()
