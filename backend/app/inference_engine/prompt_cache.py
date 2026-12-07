from __future__ import annotations

import hashlib
import math
import re
import threading
import time
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Literal, Optional, Sequence, Set, Tuple

from sqlalchemy.orm import Session

from app.database.models import PromptCacheEntry
from app.inference_engine.schemas import ComplexityAnalysis
from app.rag_engine.retriever import tokenize_text
from app.tools.file_parser import ParsedAttachment

_FILLER_TOKENS = {
    "please",
    "kindly",
    "tell",
    "give",
    "explain",
    "briefly",
    "short",
    "quick",
    "describe",
    "summarize",
    "help",
    "me",
    "my",
    "us",
    "we",
}

_NEGATION_TOKENS = {
    "no",
    "not",
    "never",
    "without",
    "except",
    "neither",
    "nor",
    "dont",
    "doesnt",
    "didnt",
    "isnt",
    "arent",
    "wasnt",
    "werent",
    "cant",
    "cannot",
    "wont",
    "shouldnt",
}

_FOLLOWUP_PRONOUNS = {"it", "this", "that", "these", "those", "them", "they", "above", "previous"}


@dataclass
class CachedEntrySnapshot:
    cache_uid: str
    query_hash: str
    normalized_query: str
    original_query: str
    token_signature: Tuple[str, ...]
    scope_key: str
    requires_rag: bool
    answer_text: str
    model_id: str
    model_name: str
    provider: str
    tier: str
    complexity_score: float
    complexity_difficulty: str
    query_category: str
    confidence_score: float
    hit_count: int


@dataclass
class CacheHitResult:
    entry: CachedEntrySnapshot
    match_type: Literal["exact", "semantic"]
    similarity: float
    latency_ms: int


def normalize_query(text: str) -> str:
    """Normalize prompt whitespace, casing, and trailing punctuation for exact hashing."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip().lower())
    cleaned = cleaned.rstrip("?!. ")
    return cleaned


def compute_query_hash(normalized: str) -> str:
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _stem_token(tok: str) -> str:
    if len(tok) > 5 and tok.endswith("ies"):
        return tok[:-3] + "y"
    if len(tok) > 4 and tok.endswith("s") and not tok.endswith("ss"):
        return tok[:-1]
    return tok


def extract_content_tokens(text: str) -> List[str]:
    """Extract normalized, lightly stemmed content tokens for semantic prompt similarity."""
    raw = tokenize_text(text)
    out: List[str] = []
    for tok in raw:
        if tok in _FILLER_TOKENS:
            continue
        out.append(_stem_token(tok))
    return out


def _extract_numbers(text: str) -> Tuple[str, ...]:
    return tuple(re.findall(r"\d+(?:\.\d+)?", text or ""))


def _extract_negations(text: str) -> Set[str]:
    cleaned = re.sub(r"'", "", (text or "").lower())
    words = set(re.findall(r"[a-z]+", cleaned))
    return words & _NEGATION_TOKENS


def _char_trigram_cosine(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    pad_a = f" {a} "
    pad_b = f" {b} "
    grams_a = Counter(pad_a[i : i + 3] for i in range(max(0, len(pad_a) - 2)))
    grams_b = Counter(pad_b[i : i + 3] for i in range(max(0, len(pad_b) - 2)))
    if not grams_a or not grams_b:
        return 0.0
    common = set(grams_a.keys()) & set(grams_b.keys())
    dot = sum(grams_a[g] * grams_b[g] for g in common)
    norm_a = math.sqrt(sum(v * v for v in grams_a.values()))
    norm_b = math.sqrt(sum(v * v for v in grams_b.values()))
    if norm_a <= 0 or norm_b <= 0:
        return 0.0
    return dot / (norm_a * norm_b)


def compute_semantic_similarity(
    query_norm: str,
    query_tokens: Sequence[str],
    cand_norm: str,
    cand_tokens: Sequence[str],
) -> float:
    """Fast, safe semantic similarity with numeric & negation exactness guards."""
    if not query_norm or not cand_norm:
        return 0.0
    if query_norm == cand_norm:
        return 1.0

    # Guard 1: numeric values must match so "15% of 240" never hits "20% of 240"
    if _extract_numbers(query_norm) != _extract_numbers(cand_norm):
        return 0.0

    # Guard 2: negation polarity must match
    if _extract_negations(query_norm) != _extract_negations(cand_norm):
        return 0.0

    set_q = set(query_tokens)
    set_c = set(cand_tokens)
    if len(set_q) < 2 or len(set_c) < 2:
        return 0.0

    intersection = len(set_q & set_c)
    if intersection == 0:
        return 0.0

    union = len(set_q | set_c)
    jaccard = intersection / union
    containment = intersection / min(len(set_q), len(set_c))
    if jaccard < 0.62:
        return 0.0

    content_str_q = " ".join(sorted(set_q))
    content_str_c = " ".join(sorted(set_c))
    char_cos = _char_trigram_cosine(content_str_q, content_str_c)
    if char_cos < 0.60:
        return 0.0

    return round(0.55 * jaccard + 0.25 * containment + 0.20 * char_cos, 4)


def build_scope_key(model_override: Optional[str]) -> str:
    cleaned = (model_override or "").strip()
    return f"model:{cleaned}" if cleaned else "auto"


def is_cacheable_request(
    *,
    query: str,
    attachments: Sequence[ParsedAttachment],
    history: Sequence[Dict[str, str]],
    complexity: ComplexityAnalysis,
) -> bool:
    """Return True if request is safe to serve from or store in the prompt cache."""
    if attachments:
        return False
    if complexity.requires_web_tool:
        return False
    if len((query or "").strip()) < 4:
        return False
    if history:
        words = re.findall(r"[a-zA-Z]+", (query or "").lower())
        if len(words) <= 6 and any(w in _FOLLOWUP_PRONOUNS for w in words):
            return False
    return True


def _to_snapshot(row: PromptCacheEntry) -> CachedEntrySnapshot:
    return CachedEntrySnapshot(
        cache_uid=row.cache_uid,
        query_hash=row.query_hash,
        normalized_query=row.normalized_query,
        original_query=row.original_query,
        token_signature=tuple(row.token_signature or []),
        scope_key=row.scope_key,
        requires_rag=bool(row.requires_rag),
        answer_text=row.answer_text,
        model_id=row.model_id,
        model_name=row.model_name,
        provider=row.provider,
        tier=row.tier,
        complexity_score=float(row.complexity_score),
        complexity_difficulty=row.complexity_difficulty,
        query_category=row.query_category,
        confidence_score=float(row.confidence_score),
        hit_count=int(row.hit_count or 0),
    )


class PromptCacheService:
    """Two-tier prompt cache: < 2ms in-memory L1 mirror backed by PostgreSQL/SQLite L2."""

    SIMILARITY_THRESHOLD = 0.80
    MAX_L1_ENTRIES_PER_BIND = 300

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._l1_by_bind: Dict[int, List[CachedEntrySnapshot]] = {}
        self._warmed_binds: Set[int] = set()

    def _bind_key(self, db: Session) -> int:
        bind = db.get_bind()
        return id(bind)

    def _warm_l1_if_needed(self, db: Session) -> List[CachedEntrySnapshot]:
        bkey = self._bind_key(db)
        with self._lock:
            if bkey in self._warmed_binds:
                return list(self._l1_by_bind.get(bkey, []))

        rows = (
            db.query(PromptCacheEntry)
            .order_by(PromptCacheEntry.last_hit_at.desc(), PromptCacheEntry.id.desc())
            .limit(self.MAX_L1_ENTRIES_PER_BIND)
            .all()
        )
        snapshots = [_to_snapshot(r) for r in rows]
        with self._lock:
            self._l1_by_bind[bkey] = snapshots
            self._warmed_binds.add(bkey)
            return list(snapshots)

    def lookup(
        self,
        *,
        db: Session,
        query: str,
        scope_key: str,
    ) -> Optional[CacheHitResult]:
        started = time.perf_counter()
        norm = normalize_query(query)
        if not norm:
            return None
        qhash = compute_query_hash(norm)
        qtokens = extract_content_tokens(norm)

        candidates = self._warm_l1_if_needed(db)
        scoped = [c for c in candidates if c.scope_key == scope_key]

        # 1. Exact hash fast path
        for cand in scoped:
            if cand.query_hash == qhash:
                elapsed_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
                self._record_hit_l1(cand.cache_uid)
                return CacheHitResult(
                    entry=cand,
                    match_type="exact",
                    similarity=1.0,
                    latency_ms=elapsed_ms,
                )

        # 2. Semantic similarity fast path
        best_cand: Optional[CachedEntrySnapshot] = None
        best_sim = 0.0
        for cand in scoped:
            sim = compute_semantic_similarity(norm, qtokens, cand.normalized_query, cand.token_signature)
            if sim >= self.SIMILARITY_THRESHOLD and sim > best_sim:
                best_sim = sim
                best_cand = cand

        if best_cand is not None:
            elapsed_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
            self._record_hit_l1(best_cand.cache_uid)
            return CacheHitResult(
                entry=best_cand,
                match_type="semantic",
                similarity=best_sim,
                latency_ms=elapsed_ms,
            )

        return None

    def warm(self, db: Session) -> int:
        return len(self._warm_l1_if_needed(db))

    def _record_hit_l1(self, cache_uid: str) -> None:
        with self._lock:
            for bucket in self._l1_by_bind.values():
                for item in bucket:
                    if item.cache_uid == cache_uid:
                        item.hit_count += 1
                        break

    def flush_hit_db(self, db: Session, cache_uid: str) -> None:
        db.query(PromptCacheEntry).filter(PromptCacheEntry.cache_uid == cache_uid).update(
            {
                PromptCacheEntry.hit_count: PromptCacheEntry.hit_count + 1,
                PromptCacheEntry.last_hit_at: datetime.now(timezone.utc),
            },
            synchronize_session=False,
        )

    def store(
        self,
        *,
        db: Session,
        query: str,
        scope_key: str,
        requires_rag: bool,
        answer_text: str,
        model_id: str,
        model_name: str,
        provider: str,
        tier: str,
        complexity: ComplexityAnalysis,
        confidence_score: float,
    ) -> Optional[CachedEntrySnapshot]:
        norm = normalize_query(query)
        if not norm or not (answer_text or "").strip():
            return None
        qhash = compute_query_hash(norm)
        tokens = extract_content_tokens(norm)

        existing = (
            db.query(PromptCacheEntry)
            .filter(PromptCacheEntry.scope_key == scope_key, PromptCacheEntry.query_hash == qhash)
            .first()
        )
        if existing is not None:
            existing.answer_text = answer_text
            existing.model_id = model_id
            existing.model_name = model_name
            existing.provider = provider
            existing.tier = tier
            existing.confidence_score = confidence_score
            existing.requires_rag = requires_rag
            db.add(existing)
            db.flush()
            snap = _to_snapshot(existing)
        else:
            row = PromptCacheEntry(
                cache_uid=uuid.uuid4().hex[:12],
                query_hash=qhash,
                normalized_query=norm,
                original_query=query.strip(),
                token_signature=tokens,
                scope_key=scope_key,
                requires_rag=requires_rag,
                answer_text=answer_text,
                model_id=model_id,
                model_name=model_name,
                provider=provider,
                tier=tier,
                complexity_score=complexity.score,
                complexity_difficulty=complexity.difficulty,
                query_category=complexity.query_category,
                confidence_score=confidence_score,
                hit_count=0,
            )
            db.add(row)
            db.flush()
            snap = _to_snapshot(row)

        bkey = self._bind_key(db)
        with self._lock:
            bucket = self._l1_by_bind.setdefault(bkey, [])
            bucket[:] = [c for c in bucket if c.cache_uid != snap.cache_uid]
            bucket.insert(0, snap)
            if len(bucket) > self.MAX_L1_ENTRIES_PER_BIND:
                del bucket[self.MAX_L1_ENTRIES_PER_BIND :]
            self._warmed_binds.add(bkey)
        return snap

    def invalidate_rag(self, db: Session) -> int:
        deleted = db.query(PromptCacheEntry).filter(PromptCacheEntry.requires_rag.is_(True)).delete(
            synchronize_session=False
        )
        bkey = self._bind_key(db)
        with self._lock:
            if bkey in self._l1_by_bind:
                self._l1_by_bind[bkey] = [c for c in self._l1_by_bind[bkey] if not c.requires_rag]
        return int(deleted or 0)

    def invalidate_entry(self, db: Session, cache_uid: str) -> int:
        deleted = db.query(PromptCacheEntry).filter(PromptCacheEntry.cache_uid == cache_uid).delete(
            synchronize_session=False
        )
        bkey = self._bind_key(db)
        with self._lock:
            if bkey in self._l1_by_bind:
                self._l1_by_bind[bkey] = [c for c in self._l1_by_bind[bkey] if c.cache_uid != cache_uid]
        return int(deleted or 0)

    def clear_all(self, db: Session) -> int:
        deleted = db.query(PromptCacheEntry).delete(synchronize_session=False)
        bkey = self._bind_key(db)
        with self._lock:
            self._l1_by_bind[bkey] = []
            self._warmed_binds.add(bkey)
        return int(deleted or 0)


_shared_prompt_cache = PromptCacheService()


def get_prompt_cache() -> PromptCacheService:
    return _shared_prompt_cache
