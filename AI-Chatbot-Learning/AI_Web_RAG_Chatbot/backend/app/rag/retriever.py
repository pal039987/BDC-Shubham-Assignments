import json
import math
import re
from collections import Counter
from typing import Dict, List, Tuple

from langchain_chroma import Chroma
from langchain_core.documents import Document

from app.core.config import settings
from app.rag.embeddings import get_embeddings

COLLECTION_NAME = "web_rag_collection"

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have",
    "he", "in", "is", "it", "its", "of", "on", "or", "that", "the", "to", "was",
    "were", "will", "with", "what", "when", "where", "which", "who", "whom", "whose",
    "why", "how", "can", "could", "should", "would", "do", "does", "did", "this",
    "these", "those", "there", "their", "them", "they", "you", "your", "me", "my",
    "i", "we", "our", "us", "about", "into", "over", "under", "kya", "hai", "hain",
    "ka", "ki", "ke", "ko", "se", "me", "mein", "par", "aur", "ya", "ye", "wo",
}


def _tokenize(text: str) -> List[str]:
    return [tok for tok in re.findall(r"[a-z0-9]+", text.lower()) if tok not in _STOPWORDS]


def _doc_key(text: str, metadata: Dict | None) -> str:
    return f"{text}::{json.dumps(metadata or {}, sort_keys=True)}"


def _bm25_scores(query: str, docs: List[str], k1: float = 1.5, b: float = 0.75) -> List[float]:
    query_terms = _tokenize(query)
    if not query_terms or not docs:
        return [0.0] * len(docs)

    tokenized_docs = [_tokenize(d) for d in docs]
    n_docs = len(tokenized_docs)
    avg_dl = sum(len(d) for d in tokenized_docs) / max(1, n_docs)

    df: Counter[str] = Counter()
    for tokens in tokenized_docs:
        for term in set(tokens):
            df[term] += 1

    scores: List[float] = []
    for tokens in tokenized_docs:
        dl = len(tokens)
        if dl == 0:
            scores.append(0.0)
            continue
        tf = Counter(tokens)
        score = 0.0
        for term in query_terms:
            freq = tf.get(term, 0)
            if freq == 0:
                continue
            idf = math.log((n_docs - df[term] + 0.5) / (df[term] + 0.5) + 1.0)
            denom = freq + k1 * (1.0 - b + b * (dl / max(1.0, avg_dl)))
            score += idf * ((freq * (k1 + 1.0)) / denom)
        scores.append(score)
    return scores


def get_vectorstore() -> Chroma:
    """Return persistent ChromaDB vector store."""
    return Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=get_embeddings(),
        persist_directory=settings.CHROMA_PERSIST_DIR,
    )


def retrieve_relevant_docs(
    query: str,
    k: int | None = None,
    score_threshold: float = 0.25,
) -> List[Tuple[Document, float]]:
    """
    Hybrid retrieval combining Chroma semantic similarity and BM25 keyword scoring via RRF.
    Returns up to k candidate (Document, relevance_score) pairs for downstream chunk verification.
    """
    vectorstore = get_vectorstore()
    doc_count = vectorstore._collection.count()
    if doc_count == 0:
        return []

    candidate_limit = min(max(k or settings.TOP_K_RESULTS, 8), doc_count)
    semantic_hits = vectorstore.similarity_search_with_relevance_scores(query, k=candidate_limit)

    raw = vectorstore._collection.get(include=["documents", "metadatas"])
    all_texts: List[str] = raw.get("documents") or []
    all_metas: List[Dict] = raw.get("metadatas") or [{} for _ in all_texts]

    bm25 = _bm25_scores(query, all_texts)
    bm25_ranked = sorted(
        [(idx, score) for idx, score in enumerate(bm25) if score > 0.0],
        key=lambda item: item[1],
        reverse=True,
    )[:candidate_limit]

    rrf_scores: Dict[str, float] = {}
    doc_map: Dict[str, Document] = {}
    semantic_score_map: Dict[str, float] = {}

    for rank, (doc, sim_score) in enumerate(semantic_hits, start=1):
        key = _doc_key(doc.page_content, doc.metadata)
        doc_map[key] = doc
        semantic_score_map[key] = float(sim_score)
        if sim_score >= score_threshold:
            rrf_scores[key] = rrf_scores.get(key, 0.0) + 1.0 / (60.0 + rank)

    for rank, (idx, kw_score) in enumerate(bm25_ranked, start=1):
        text = all_texts[idx]
        meta = all_metas[idx] if idx < len(all_metas) else {}
        doc = Document(page_content=text, metadata=meta or {})
        key = _doc_key(text, meta)
        doc_map.setdefault(key, doc)
        # Require meaningful keyword match if semantic similarity didn't already qualify
        if kw_score >= 0.8 or key in rrf_scores:
            rrf_scores[key] = rrf_scores.get(key, 0.0) + 1.0 / (60.0 + rank)

    # Fallback: keep top semantic hits >= score_threshold even if RRF keys were empty
    if not rrf_scores:
        filtered = [(doc, float(score)) for doc, score in semantic_hits if score >= score_threshold]
        return filtered[: (k or settings.TOP_K_RESULTS)]

    max_rrf = max(rrf_scores.values()) or 1.0
    ranked_keys = sorted(rrf_scores.keys(), key=lambda key: rrf_scores[key], reverse=True)

    output: List[Tuple[Document, float]] = []
    final_k = k or settings.TOP_K_RESULTS
    for key in ranked_keys[:final_k]:
        # Report semantic score when present, otherwise normalized hybrid score
        display_score = semantic_score_map.get(key, round(rrf_scores[key] / max_rrf, 3))
        output.append((doc_map[key], float(display_score)))
    return output


def delete_document_vectors(doc_id: str) -> None:
    """Delete all vector chunks belonging to a specific doc_id."""
    vectorstore = get_vectorstore()
    vectorstore._collection.delete(where={"doc_id": doc_id})
