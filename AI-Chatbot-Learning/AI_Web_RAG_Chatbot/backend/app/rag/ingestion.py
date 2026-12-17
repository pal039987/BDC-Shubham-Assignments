import base64
import csv
import json
from io import BytesIO
from pathlib import Path
from typing import List
from urllib.parse import urlparse

import httpx
import openpyxl
import pymupdf
import xlrd
from bs4 import BeautifulSoup
from docx2txt import process as extract_docx_text
from langchain_core.documents import Document
from langchain_core.messages import HumanMessage
from PIL import Image, ImageOps
from pptx import Presentation

from app.rag.chunking import split_documents
from app.rag.generation import extract_text_content, get_llm, get_vision_llm
from app.rag.retriever import get_vectorstore

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
SUPPORTED_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".pptx",
    ".xlsx",
    ".xls",
    ".csv",
    ".txt",
    ".md",
    ".json",
    ".html",
    ".htm",
    *IMAGE_EXTENSIONS,
}
MIN_PDF_TEXT_CHARS = 40


def _prepare_image_data_url(image_bytes: bytes) -> str:
    """Normalize orientation, composite transparency on white, resize, and encode as compact JPEG data URL."""
    with Image.open(BytesIO(image_bytes)) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "P"):
            rgba = img.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.getchannel("A"))
            img = bg
        elif img.mode != "RGB":
            img = img.convert("RGB")
        img.thumbnail((1536, 1536), Image.Resampling.LANCZOS)
        out = BytesIO()
        img.save(out, format="JPEG", quality=90, optimize=True)
    b64 = base64.b64encode(out.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def _extract_visual_content(image_bytes: bytes, label: str) -> str:
    """Use Gemini Vision with explicit anatomical orientation mapping to index people, animals, objects, and text."""
    data_url = _prepare_image_data_url(image_bytes)
    prompt = (
        f"Analyze this image ({label}) thoroughly for a visual & document search index.\n"
        "Step 1 — Character Orientation & Left/Right Mapping (DO THIS FIRST whenever people/characters appear):\n"
        "For each prominent person/character, determine:\n"
        "  a) Frame placement (left, center, or right side of the image)\n"
        "  b) Torso/chest direction (facing toward the viewer, 3/4 right, 3/4 left, or away from viewer)\n"
        "  c) Anatomical arm mapping using the mirror rule: when you can see a character's FRONT/CHEST "
        "(facing viewer or 3/4 view), the arm closer to the LEFT side of the image is the character's RIGHT arm/hand, "
        "and the arm closer to the RIGHT side of the image is the character's LEFT arm/hand. "
        "(Only when you see their BACK is viewer-left their left side.)\n"
        "  Write explicitly: 'Viewer-left arm = character's right hand (...); Viewer-right arm = character's left arm (...)'.\n\n"
        "Step 2 — Complete Scene Description (stay 100% consistent with Step 1's right/left mapping):\n"
        "- People/characters: appearance, clothing, colors, facial expressions, clear actions/motion cues "
        "(e.g., throwing, catching, reading, riding), and what each right/left hand holds or does.\n"
        "- Animals: species, breed/type, colors, exact count, body direction vs head gaze, and actions.\n"
        "- Objects & Setting: items, colors, materials, exact counts, foreground, mid-ground, background, lighting, and weather.\n\n"
        "Step 3 — Visible Text, Tables & Charts:\n"
        "Transcribe ALL visible text verbatim, format any tables cleanly in Markdown, and note chart/diagram values or stamps. "
        "If there is no text in the image, state 'Visible Text: None'.\n"
        "Output clear structured plain text only; NEVER guess or invent details not clearly visible."
    )
    msg = HumanMessage(
        content=[
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": data_url}},
        ]
    )
    try:
        res = get_vision_llm().invoke([msg])
    except Exception:
        res = get_llm(temperature=0.0).invoke([msg])
    return extract_text_content(res.content).strip()


def _load_pdf(path: Path, filename: str, doc_id: str) -> List[Document]:
    docs: List[Document] = []
    with pymupdf.open(str(path)) as pdf:
        for page_num, page in enumerate(pdf, start=1):
            text = (page.get_text("text") or "").strip()
            if len(text) < MIN_PDF_TEXT_CHARS:
                # Fallback to Gemini Vision OCR for scanned/image-only PDF pages
                pix = page.get_pixmap(dpi=180)
                vision_text = _extract_visual_content(
                    pix.tobytes("png"),
                    label=f"{filename} - Page {page_num}",
                )
                if vision_text:
                    text = f"{text}\n\n{vision_text}".strip() if text else vision_text
            if text:
                docs.append(
                    Document(
                        page_content=text,
                        metadata={
                            "source": filename,
                            "doc_id": doc_id,
                            "source_type": "pdf",
                            "page": page_num,
                        },
                    )
                )
    return docs


def _load_pptx(path: Path, filename: str, doc_id: str) -> List[Document]:
    prs = Presentation(str(path))
    docs: List[Document] = []

    for slide_num, slide in enumerate(prs.slides, start=1):
        parts: List[str] = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                txt = "\n".join(
                    p.text.strip() for p in shape.text_frame.paragraphs if p.text.strip()
                )
                if txt:
                    parts.append(txt)
            if shape.has_table:
                for row in shape.table.rows:
                    cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                    if any(cells):
                        parts.append(" | ".join(cells))

        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                parts.append(f"Speaker Notes: {notes}")

        slide_text = "\n".join(parts).strip()
        if slide_text:
            docs.append(
                Document(
                    page_content=slide_text,
                    metadata={
                        "source": filename,
                        "doc_id": doc_id,
                        "source_type": "pptx",
                        "page": slide_num,
                    },
                )
            )
    return docs


def _rows_to_structured_text(rows: List[List[str]], sheet_name: str | None = None) -> str:
    clean_rows = [
        [str(cell).strip() if cell is not None else "" for cell in row]
        for row in rows
    ]
    clean_rows = [row for row in clean_rows if any(row)]
    if not clean_rows:
        return ""

    headers = clean_rows[0]
    has_header = len(clean_rows) > 1 and any(headers)
    lines: List[str] = []
    if sheet_name:
        lines.append(f"Sheet: {sheet_name}")

    if has_header:
        lines.append("Columns: " + " | ".join(h or f"Col{i+1}" for i, h in enumerate(headers)))
        for row in clean_rows[1:]:
            pairs = [
                f"{headers[i] if i < len(headers) and headers[i] else f'Col{i+1}'}: {val}"
                for i, val in enumerate(row)
                if val
            ]
            if pairs:
                lines.append(" | ".join(pairs))
    else:
        for row in clean_rows:
            lines.append(" | ".join(val for val in row if val))

    return "\n".join(lines).strip()


def _load_xlsx(path: Path, filename: str, doc_id: str) -> List[Document]:
    wb = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
    docs: List[Document] = []
    try:
        for sheet_name in wb.sheetnames:
            sheet = wb[sheet_name]
            rows = [list(row) for row in sheet.iter_rows(values_only=True)]
            text = _rows_to_structured_text(rows, sheet_name=sheet_name)
            if text:
                docs.append(
                    Document(
                        page_content=text,
                        metadata={
                            "source": filename,
                            "doc_id": doc_id,
                            "source_type": "xlsx",
                            "sheet": sheet_name,
                        },
                    )
                )
    finally:
        wb.close()
    return docs


def _load_xls(path: Path, filename: str, doc_id: str) -> List[Document]:
    wb = xlrd.open_workbook(str(path))
    docs: List[Document] = []
    for sheet in wb.sheets():
        rows = [sheet.row_values(r) for r in range(sheet.nrows)]
        text = _rows_to_structured_text(rows, sheet_name=sheet.name)
        if text:
            docs.append(
                Document(
                    page_content=text,
                    metadata={
                        "source": filename,
                        "doc_id": doc_id,
                        "source_type": "xls",
                        "sheet": sheet.name,
                    },
                )
            )
    return docs


def _load_csv(path: Path, filename: str, doc_id: str) -> List[Document]:
    raw_text = path.read_text(encoding="utf-8", errors="ignore")
    rows = list(csv.reader(raw_text.splitlines()))
    text = _rows_to_structured_text(rows)
    if not text:
        return []
    return [
        Document(
            page_content=text,
            metadata={
                "source": filename,
                "doc_id": doc_id,
                "source_type": "csv",
            },
        )
    ]


def _load_json(path: Path, filename: str, doc_id: str) -> List[Document]:
    raw = path.read_text(encoding="utf-8", errors="ignore").strip()
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        text = json.dumps(parsed, indent=2, ensure_ascii=False)
    except json.JSONDecodeError:
        text = raw
    return [
        Document(
            page_content=text,
            metadata={
                "source": filename,
                "doc_id": doc_id,
                "source_type": "json",
            },
        )
    ]


def _load_html_file(path: Path, filename: str, doc_id: str) -> List[Document]:
    raw_html = path.read_text(encoding="utf-8", errors="ignore")
    soup = BeautifulSoup(raw_html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    lines = [line.strip() for line in soup.get_text(separator="\n").splitlines() if line.strip()]
    text = "\n".join(lines)
    if not text:
        return []
    return [
        Document(
            page_content=text,
            metadata={
                "source": filename,
                "doc_id": doc_id,
                "source_type": "html",
            },
        )
    ]


def _load_image(path: Path, filename: str, doc_id: str, ext: str) -> List[Document]:
    extracted = _extract_visual_content(path.read_bytes(), label=filename)
    if not extracted:
        return []
    return [
        Document(
            page_content=extracted,
            metadata={
                "source": filename,
                "doc_id": doc_id,
                "source_type": ext.lstrip("."),
            },
        )
    ]


def load_file_documents(file_path: str, filename: str, doc_id: str) -> List[Document]:
    """Extract text and visual content from supported documents and images into LangChain Documents."""
    path = Path(file_path)
    ext = path.suffix.lower()

    if ext == ".pdf":
        return _load_pdf(path, filename, doc_id)
    if ext == ".docx":
        text = (extract_docx_text(str(path)) or "").strip()
        return (
            [
                Document(
                    page_content=text,
                    metadata={"source": filename, "doc_id": doc_id, "source_type": "docx"},
                )
            ]
            if text
            else []
        )
    if ext == ".pptx":
        return _load_pptx(path, filename, doc_id)
    if ext == ".xlsx":
        return _load_xlsx(path, filename, doc_id)
    if ext == ".xls":
        return _load_xls(path, filename, doc_id)
    if ext == ".csv":
        return _load_csv(path, filename, doc_id)
    if ext == ".json":
        return _load_json(path, filename, doc_id)
    if ext in {".html", ".htm"}:
        return _load_html_file(path, filename, doc_id)
    if ext in {".txt", ".md"}:
        text = path.read_text(encoding="utf-8", errors="ignore").strip()
        return (
            [
                Document(
                    page_content=text,
                    metadata={
                        "source": filename,
                        "doc_id": doc_id,
                        "source_type": ext.lstrip("."),
                    },
                )
            ]
            if text
            else []
        )
    if ext in IMAGE_EXTENSIONS:
        return _load_image(path, filename, doc_id, ext)

    raise ValueError(
        f"Unsupported file format: {ext or 'unknown'}. "
        f"Supported formats: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
    )


async def load_url_documents(url: str, doc_id: str) -> List[Document]:
    """Fetch a webpage and extract clean readable text into a LangChain Document."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Please provide a valid http:// or https:// URL.")

    try:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            response = await client.get(
                url.strip(),
                headers={"User-Agent": "Mozilla/5.0 (compatible; DocumentRAGBot/1.0)"},
            )
            response.raise_for_status()
    except httpx.HTTPError as exc:
        raise ValueError(f"Failed to fetch URL: {exc}") from exc

    soup = BeautifulSoup(response.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
        tag.decompose()

    title = (soup.title.string or "").strip() if soup.title and soup.title.string else ""
    title = title or url.strip()
    lines = [line.strip() for line in soup.get_text(separator="\n").splitlines() if line.strip()]
    clean_text = "\n".join(lines)

    if not clean_text:
        return []

    return [
        Document(
            page_content=clean_text,
            metadata={
                "source": url.strip(),
                "title": title,
                "doc_id": doc_id,
                "source_type": "url",
            },
        )
    ]


def ingest_documents(raw_docs: List[Document]) -> int:
    """Chunk documents and store their embeddings in ChromaDB. Returns chunk count."""
    if not raw_docs:
        return 0
    chunks = split_documents(raw_docs)
    if not chunks:
        return 0
    vectorstore = get_vectorstore()
    vectorstore.add_documents(chunks)
    return len(chunks)
