from typing import List
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from app.core.config import settings


def _format_source_header(doc: Document) -> str:
    source = doc.metadata.get("source", "Document")
    page = doc.metadata.get("page")
    sheet = doc.metadata.get("sheet")
    source_type = doc.metadata.get("source_type", "")

    details = [str(source)]
    if page:
        unit = "Slide" if source_type == "pptx" else "Page"
        details.append(f"{unit} {page}")
    if sheet:
        details.append(f"Sheet {sheet}")
    return f"[Source: {' | '.join(details)}]"


def split_documents(documents: List[Document]) -> List[Document]:
    """Split loaded documents into overlapping chunks and preserve source context headers."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.CHUNK_SIZE,
        chunk_overlap=settings.CHUNK_OVERLAP,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = splitter.split_documents(documents)
    for chunk in chunks:
        header = _format_source_header(chunk)
        if not chunk.page_content.startswith("[Source:"):
            chunk.page_content = f"{header}\n{chunk.page_content}"
    return chunks
