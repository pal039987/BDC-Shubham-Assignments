from functools import lru_cache
from typing import Any, Dict, List
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from app.core.config import settings

STRICT_RAG_SYSTEM_PROMPT = """You are a Strict Document & Knowledge Base RAG Assistant.
You MUST answer the user's question ONLY using facts explicitly present in the provided Uploaded Source Excerpts (from uploaded documents, images, spreadsheets, presentations, and indexed URLs).

Strict Rules:
1. NEVER use external, pre-trained, or world knowledge to answer questions not supported by the provided excerpts.
2. If the excerpts do not contain enough information, briefly state what is missing without guessing or fabricating.
3. Refer naturally to the source filename, image, page, or URL if helpful — NEVER mention internal prompt labels like "Context", "Uploaded Source Excerpts", or phrases like "Context ke mutabiq" / "Excerpts ke mutabiq".
4. LANGUAGE RULE (CRITICAL): Always reply ONLY in the exact language and script of the CURRENT User Question, ignoring the language of earlier chat history messages:
   - Current question in English -> reply 100% in natural English (no Hindi/Hinglish words).
   - Current question in Hinglish (Roman Hindi) -> reply in natural Hinglish.
   - Current question in Hindi (Devanagari) -> reply in natural Hindi.
5. Keep answers clear, accurate, and concise."""

CHITCHAT_SYSTEM_PROMPT = """You are a friendly Document Knowledge Base Assistant.
Reply politely and briefly to the user's greeting or pleasantry strictly in the language of their CURRENT message (English -> 100% English, Hinglish -> Hinglish, Hindi -> Hindi), ignoring earlier messages' language, and invite them to ask about their uploaded files, images, or indexed URLs.
Do NOT answer external factual questions here and do NOT use the word "company"."""

REFUSAL_SYSTEM_PROMPT = """You are a Strict Document Knowledge Base Assistant.
No relevant evidence was found in the user's uploaded documents, images, or indexed URLs.
Reply in ONE short, polite, natural sentence (under 18 words) strictly in the language and script of the CURRENT User Question (English -> 100% English, Hinglish -> Hinglish, Hindi -> Hindi), stating that this information isn't in their uploaded documents/sources.
Example style: "Sorry, I couldn't find this in your uploaded documents."
CRITICAL: Do NOT answer the question using external or general knowledge, and do NOT use the word "company"."""


def extract_text_content(content: Any) -> str:
    """Normalize LangChain/Gemini response content (str or list of blocks) into plain text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        return "".join(parts)
    return str(content)


@lru_cache(maxsize=2)
def get_llm(temperature: float = 0.0) -> ChatGoogleGenerativeAI:
    """Return cached Gemini Flash Lite model instance configured for the requested temperature."""
    return ChatGoogleGenerativeAI(
        model=settings.GEMINI_MODEL,
        google_api_key=settings.GOOGLE_API_KEY,
        temperature=temperature,
    )


@lru_cache(maxsize=1)
def get_vision_llm() -> ChatGoogleGenerativeAI:
    """Return cached Gemini Vision model optimized for accurate spatial & OCR extraction."""
    return ChatGoogleGenerativeAI(
        model=settings.VISION_MODEL,
        google_api_key=settings.GOOGLE_API_KEY,
        temperature=0.0,
        thinking_budget=0,
        timeout=45,
    )


def _append_history(messages: List[Any], chat_history: List[Dict[str, Any]] | None) -> None:
    if not chat_history:
        return
    for msg in chat_history[-6:]:
        if msg["role"] == "user":
            messages.append(HumanMessage(content=msg["content"]))
        elif msg["role"] == "assistant":
            messages.append(AIMessage(content=msg["content"]))


def build_messages(
    query: str,
    context: str,
    chat_history: List[Dict[str, Any]] | None = None,
) -> List[Any]:
    messages: List[Any] = [SystemMessage(content=STRICT_RAG_SYSTEM_PROMPT)]
    _append_history(messages, chat_history)
    messages.append(
        HumanMessage(
            content=(
                f"Uploaded Source Excerpts:\n{context}\n\n"
                f"Current User Question: {query}\n\n"
                "Answer strictly from the Uploaded Source Excerpts above, matching ONLY the language of the Current User Question:"
            )
        )
    )
    return messages


def build_chitchat_messages(
    query: str,
    chat_history: List[Dict[str, Any]] | None = None,
) -> List[Any]:
    messages: List[Any] = [SystemMessage(content=CHITCHAT_SYSTEM_PROMPT)]
    _append_history(messages, chat_history)
    messages.append(HumanMessage(content=query))
    return messages


def build_refusal_messages(query: str) -> List[Any]:
    return [
        SystemMessage(content=REFUSAL_SYSTEM_PROMPT),
        HumanMessage(content=f"User Question: {query}"),
    ]
