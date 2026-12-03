"""Pure-Python + NumPy TF-IDF cosine-similarity Retrieval-Augmented Generation (RAG) store."""

from dataclasses import dataclass
import math
import re
import time
from typing import Dict, List, Optional, Tuple

import numpy as np


@dataclass
class KnowledgeChunk:
    chunk_id: str
    doc_title: str
    category: str
    text: str


@dataclass
class RetrievedChunk:
    chunk_id: str
    doc_title: str
    category: str
    text: str
    similarity_score: float


@dataclass
class RetrievalResult:
    chunks: List[RetrievedChunk]
    duration_ms: float
    total_corpus_chunks: int


DEFAULT_KNOWLEDGE_CORPUS: List[Dict[str, str]] = [
    {
        "chunk_id": "kb_dist_01",
        "doc_title": "Distributed Systems & Idempotent Webhooks Guide",
        "category": "system_architecture",
        "text": (
            "Idempotent webhook processors prevent duplicate state transitions using a unique "
            "idempotency key stored in a transactional outbox or database unique constraint. "
            "For out-of-order delivery across microservices, pair monotonic event sequence numbers "
            "with optimistic locking (version column) and a dead-letter retry queue. Under network "
            "partitions (CAP theorem), achieving strict exactly-once ledger updates across two "
            "independent services requires either a two-phase commit coordinator or an asynchronous "
            "saga with compensating transactions; race conditions still occur if lock TTLs expire "
            "before downstream commits complete."
        ),
    },
    {
        "chunk_id": "kb_algo_01",
        "doc_title": "String Algorithms Reference — Longest Palindromic Substring",
        "category": "programming",
        "text": (
            "The Longest Palindromic Substring problem can be solved in O(n^2) time and O(1) extra "
            "space using Expand-Around-Center (iterating over all 2n-1 centers for odd and even "
            "lengths), or in O(n^2) time and O(n^2) space via dynamic programming dp[i][j]. "
            "Manacher's algorithm achieves O(n) worst-case time and O(n) space by exploiting palindrome "
            "symmetry around the rightmost boundary."
        ),
    },
    {
        "chunk_id": "kb_fin_01",
        "doc_title": "Quarterly Financial & QoQ Analysis Policy",
        "category": "document_analysis",
        "text": (
            "Quarter-over-Quarter (QoQ) growth rate is calculated as ((Current_Q - Previous_Q) / "
            "Previous_Q) * 100. An inflection point occurs where the growth rate transitions from "
            "negative contraction to positive expansion (or vice versa). Financial extraction pipelines "
            "must preserve currency units, verify arithmetic sums independently, and report rounding precision."
        ),
    },
    {
        "chunk_id": "kb_api_01",
        "doc_title": "REST vs GraphQL Architecture Reference",
        "category": "writing",
        "text": (
            "REST APIs use resource-oriented HTTP endpoints with native HTTP caching, simple status codes, "
            "and predictable server-side rate limiting, though clients may experience over-fetching or "
            "under-fetching. GraphQL exposes a single strongly-typed schema endpoint where clients specify "
            "exact fields, eliminating over-fetching across nested relations at the cost of complex "
            "query-depth limiting and harder HTTP edge caching."
        ),
    },
    {
        "chunk_id": "kb_neuroroute_01",
        "doc_title": "NeuroRoute Inference Optimization Architecture Spec",
        "category": "ai_architecture",
        "text": (
            "NeuroRoute implements a 6-stage self-optimizing inference pipeline: Input Processing, "
            "Complexity Estimation, Dynamic Model/Tool Graph Generation, Execution across tiered models "
            "and tools, Post-Execution Confidence Verification, and Automatic Escalation or Early Termination. "
            "Simple queries bypass RAG and verification to reduce latency and token cost, while high-risk "
            "queries invoke grounding, deterministic tools, and a secondary verifier."
        ),
    },
]


class LocalRAGRetriever:
    """In-memory TF-IDF vector retriever requiring zero external vector database services."""

    def __init__(self, initial_docs: Optional[List[Dict[str, str]]] = None) -> None:
        self._chunks: List[KnowledgeChunk] = []
        for item in initial_docs or DEFAULT_KNOWLEDGE_CORPUS:
            self.add_document(
                chunk_id=item["chunk_id"],
                doc_title=item["doc_title"],
                category=item.get("category", "general"),
                text=item["text"],
            )

    @staticmethod
    def _tokenize(text: str) -> List[str]:
        return re.findall(r"[a-z0-9_]+", text.lower())

    def add_document(self, chunk_id: str, doc_title: str, category: str, text: str) -> None:
        cleaned = text.strip()
        if not cleaned:
            return
        # Chunk long documents into ~600-char overlapping segments
        if len(cleaned) <= 700:
            self._chunks = [c for c in self._chunks if c.chunk_id != chunk_id]
            self._chunks.append(
                KnowledgeChunk(
                    chunk_id=chunk_id,
                    doc_title=doc_title,
                    category=category,
                    text=cleaned,
                )
            )
            return

        step = 500
        size = 650
        for idx, start in enumerate(range(0, len(cleaned), step)):
            part = cleaned[start : start + size]
            cid = f"{chunk_id}_p{idx + 1}"
            self._chunks = [c for c in self._chunks if c.chunk_id != cid]
            self._chunks.append(
                KnowledgeChunk(chunk_id=cid, doc_title=doc_title, category=category, text=part)
            )

    def list_chunks(self) -> List[KnowledgeChunk]:
        return list(self._chunks)

    def retrieve(
        self,
        query_text: str,
        top_k: int = 2,
        min_similarity: float = 0.05,
        extra_context_text: str = "",
    ) -> RetrievalResult:
        """Compute TF-IDF vectors and return top-k cosine-similar chunks with real timing."""
        started = time.perf_counter()

        working_chunks = list(self._chunks)
        if extra_context_text.strip():
            working_chunks.append(
                KnowledgeChunk(
                    chunk_id="user_attached_doc",
                    doc_title="User Attached Document Excerpt",
                    category="user_context",
                    text=extra_context_text.strip(),
                )
            )

        if not working_chunks:
            elapsed = round((time.perf_counter() - started) * 1000.0, 2)
            return RetrievalResult(chunks=[], duration_ms=elapsed, total_corpus_chunks=0)

        doc_tokens = [self._tokenize(f"{c.doc_title} {c.text}") for c in working_chunks]
        query_tokens = self._tokenize(query_text)
        if not query_tokens:
            elapsed = round((time.perf_counter() - started) * 1000.0, 2)
            return RetrievalResult(
                chunks=[], duration_ms=elapsed, total_corpus_chunks=len(working_chunks)
            )

        vocab: Dict[str, int] = {}
        for toks in doc_tokens + [query_tokens]:
            for t in toks:
                if t not in vocab:
                    vocab[t] = len(vocab)

        n_docs = len(working_chunks)
        df = np.zeros(len(vocab), dtype=float)
        for toks in doc_tokens:
            for t in set(toks):
                df[vocab[t]] += 1.0
        idf = np.log((1.0 + n_docs) / (1.0 + df)) + 1.0

        def to_vec(toks: List[str]) -> np.ndarray:
            tf = np.zeros(len(vocab), dtype=float)
            for t in toks:
                tf[vocab[t]] += 1.0
            if len(toks) > 0:
                tf = tf / len(toks)
            vec = tf * idf
            norm = float(np.linalg.norm(vec))
            return vec / norm if norm > 0 else vec

        q_vec = to_vec(query_tokens)
        scored: List[Tuple[float, KnowledgeChunk]] = []
        for chunk, toks in zip(working_chunks, doc_tokens):
            d_vec = to_vec(toks)
            sim = float(np.dot(q_vec, d_vec))
            if not math.isnan(sim) and sim >= min_similarity:
                scored.append((round(sim, 4), chunk))

        scored.sort(key=lambda x: x[0], reverse=True)
        top = [
            RetrievedChunk(
                chunk_id=c.chunk_id,
                doc_title=c.doc_title,
                category=c.category,
                text=c.text,
                similarity_score=sim,
            )
            for sim, c in scored[:top_k]
        ]
        elapsed = round((time.perf_counter() - started) * 1000.0, 2)
        return RetrievalResult(
            chunks=top,
            duration_ms=elapsed,
            total_corpus_chunks=len(working_chunks),
        )


_GLOBAL_RETRIEVER = LocalRAGRetriever()


def get_rag_retriever() -> LocalRAGRetriever:
    """Return shared in-memory RAG retriever."""
    return _GLOBAL_RETRIEVER
