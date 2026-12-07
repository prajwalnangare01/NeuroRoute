from __future__ import annotations

import math
import re
import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.database.models import KnowledgeChunk, KnowledgeDocument

_KB_CACHE_LOCK = threading.Lock()
_KB_CHUNK_CACHE: Dict[int, List[Tuple[str, str, int, str, str]]] = {}


def warm_kb_cache(db: Session) -> List[Tuple[str, str, int, str, str]]:
    """Load Knowledge Base chunks into memory per database engine to eliminate remote DB latency."""
    bkey = id(db.get_bind())
    rows = (
        db.query(KnowledgeChunk, KnowledgeDocument)
        .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id)
        .all()
    )
    kb_items: List[Tuple[str, str, int, str, str]] = [
        (
            doc_row.filename,
            doc_row.doc_uid,
            chunk_row.chunk_index,
            chunk_row.text_content,
            "knowledge_base",
        )
        for chunk_row, doc_row in rows
    ]
    with _KB_CACHE_LOCK:
        _KB_CHUNK_CACHE[bkey] = kb_items
    return kb_items


def invalidate_kb_cache(db: Optional[Session] = None) -> None:
    """Clear cached Knowledge Base chunks after document upload or deletion."""
    with _KB_CACHE_LOCK:
        if db is None:
            _KB_CHUNK_CACHE.clear()
        else:
            _KB_CHUNK_CACHE.pop(id(db.get_bind()), None)

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "have", "has",
    "had", "will", "would", "could", "should", "can", "into", "about", "what", "when", "where",
    "which", "who", "whom", "whose", "why", "how", "not", "but", "you", "your", "our", "their",
    "they", "them", "its", "it's", "is", "in", "on", "at", "to", "of", "by", "as", "an", "or",
}


@dataclass
class RetrievedChunk:
    """Single document chunk returned by the BM25/TF-IDF RAG retriever."""

    source_name: str
    document_uid: str
    chunk_index: int
    score: float
    text: str
    origin: str  # "knowledge_base" | "chat_attachment"


@dataclass
class RagSearchResult:
    """Aggregated retrieval result and telemetry."""

    chunks: List[RetrievedChunk] = field(default_factory=list)
    total_corpus_chunks: int = 0
    latency_ms: int = 0
    invoked: bool = False
    top_score: float = 0.0
    retrieval_confidence: str = "none"  # "high" | "low" | "none"


def tokenize_text(text: str) -> List[str]:
    """Extract normalized alphanumeric tokens while filtering common stopwords."""
    raw = re.findall(r"[a-zA-Z0-9_]{2,}", (text or "").lower())
    return [tok for tok in raw if tok not in _STOPWORDS]


def chunk_text(text: str, chunk_size: int = 550, overlap: int = 80) -> List[str]:
    """Split document text into overlapping chunks respecting paragraph/whitespace boundaries."""
    cleaned = re.sub(r"\r\n?", "\n", (text or "")).strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: List[str] = []
    start = 0
    n = len(cleaned)
    while start < n:
        end = min(n, start + chunk_size)
        if end < n:
            split_at = cleaned.rfind("\n", start + chunk_size // 2, end)
            if split_at == -1:
                split_at = cleaned.rfind(" ", start + chunk_size // 2, end)
            if split_at > start:
                end = split_at
        snippet = cleaned[start:end].strip()
        if snippet:
            chunks.append(snippet)
        if end >= n:
            break
        start = max(start + 1, end - overlap)
    return chunks


class RagRetriever:
    """Hybrid BM25 retriever across persisted Knowledge Base chunks and uploaded chat documents."""

    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b

    def _score_bm25(
        self,
        query_tokens: List[str],
        corpus: List[Tuple[str, str, int, str, str]],
        top_k: int,
    ) -> List[RetrievedChunk]:
        if not query_tokens or not corpus:
            return []

        tokenized_docs = [tokenize_text(item[3]) for item in corpus]
        num_docs = len(corpus)
        avg_dl = sum(len(doc) for doc in tokenized_docs) / max(1, num_docs)

        df: Counter[str] = Counter()
        for doc_tokens in tokenized_docs:
            for term in set(doc_tokens):
                df[term] += 1

        query_counts = Counter(query_tokens)
        scored: List[RetrievedChunk] = []

        for idx, (source_name, doc_uid, chunk_index, text, origin) in enumerate(corpus):
            doc_tokens = tokenized_docs[idx]
            if not doc_tokens:
                continue
            tf = Counter(doc_tokens)
            dl = len(doc_tokens)
            score = 0.0
            for term, q_freq in query_counts.items():
                freq = tf.get(term, 0)
                if freq <= 0:
                    continue
                n_qi = df.get(term, 0)
                idf = math.log(1.0 + (num_docs - n_qi + 0.5) / (n_qi + 0.5))
                denom = freq + self.k1 * (1.0 - self.b + self.b * (dl / max(1.0, avg_dl)))
                score += q_freq * idf * ((freq * (self.k1 + 1.0)) / max(1e-9, denom))

            # Boost directly attached files slightly so user attachments prioritize cleanly
            if origin == "chat_attachment" and score > 0:
                score *= 1.25
            elif origin == "chat_attachment" and len(corpus) <= 8:
                # Even if wording differs slightly from small inline attachment, include top snippet
                score = 0.05

            if score > 0:
                scored.append(
                    RetrievedChunk(
                        source_name=source_name,
                        document_uid=doc_uid,
                        chunk_index=chunk_index,
                        score=round(score, 4),
                        text=text,
                        origin=origin,
                    )
                )

        scored.sort(key=lambda item: item.score, reverse=True)
        return scored[:top_k]

    def retrieve(
        self,
        *,
        query: str,
        db: Optional[Session] = None,
        inline_documents: Optional[Iterable[Tuple[str, str]]] = None,
        top_k: int = 4,
    ) -> RagSearchResult:
        """Retrieve the highest-scoring chunks from DB Knowledge Base and/or chat attachments."""
        started = time.perf_counter()
        corpus: List[Tuple[str, str, int, str, str]] = []

        for idx_doc, (filename, full_text) in enumerate(inline_documents or []):
            for c_idx, chunk in enumerate(chunk_text(full_text)):
                corpus.append((filename, f"upload-{idx_doc}", c_idx, chunk, "chat_attachment"))

        if db is not None:
            bkey = id(db.get_bind())
            with _KB_CACHE_LOCK:
                kb_items = _KB_CHUNK_CACHE.get(bkey)
            if kb_items is None:
                kb_items = warm_kb_cache(db)
            corpus.extend(kb_items)

        query_tokens = tokenize_text(query)
        chunks = self._score_bm25(query_tokens, corpus, top_k=top_k)

        # If inline documents were attached and query tokens didn't overlap literally (e.g., "summarize this file"),
        # fall back to returning leading chunks of the attached file so grounding never fails.
        if not chunks and inline_documents:
            fallback: List[RetrievedChunk] = []
            for source_name, doc_uid, c_idx, text, origin in corpus:
                if origin == "chat_attachment":
                    fallback.append(
                        RetrievedChunk(
                            source_name=source_name,
                            document_uid=doc_uid,
                            chunk_index=c_idx,
                            score=0.5,
                            text=text,
                            origin=origin,
                        )
                    )
                if len(fallback) >= top_k:
                    break
            chunks = fallback

        top_score = round(max((c.score for c in chunks), default=0.0), 4)
        if not chunks:
            retrieval_confidence = "none"
        elif top_score >= 0.8 or any(c.origin == "chat_attachment" and c.score >= 0.5 for c in chunks):
            retrieval_confidence = "high"
        else:
            retrieval_confidence = "low"

        latency_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
        return RagSearchResult(
            chunks=chunks,
            total_corpus_chunks=len(corpus),
            latency_ms=latency_ms,
            invoked=True,
            top_score=top_score,
            retrieval_confidence=retrieval_confidence,
        )
