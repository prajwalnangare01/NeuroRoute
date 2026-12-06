"""In-memory per-engine metadata cache eliminating redundant remote PostgreSQL round-trips on chat hot paths."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.database.models import KnowledgeDocument, ModelSpec, ScoringPolicy


@dataclass
class ModelSnapshot:
    """Lightweight detached read-only copy of ModelSpec for zero-latency planning."""

    model_id: str
    display_name: str
    provider: str
    tier: str
    supports_vision: bool
    supports_audio: bool
    supports_coding: bool
    supports_reasoning: bool
    input_cost_per_1m_usd: float
    output_cost_per_1m_usd: float
    typical_ttft_ms: float
    capability_score: float
    is_enabled: bool
    total_runs: int
    escalation_count: int
    positive_feedback_count: int
    negative_feedback_count: int
    adaptive_score_offset: float
    context_window: int = 32768


@dataclass
class PolicySnapshot:
    """Lightweight detached copy of ScoringPolicy."""

    priority_name: str
    weight_capability: float
    weight_latency: float
    weight_cost: float
    confidence_threshold: float
    max_budget_per_query_usd: float
    approval_mode: str
    is_default: bool


class MetadataCache:
    """Thread-safe cache keyed by SQLAlchemy Engine id(bind), invalidated explicitly on mutations."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._models: Dict[int, List[ModelSnapshot]] = {}
        self._policies: Dict[int, List[PolicySnapshot]] = {}
        self._has_kb: Dict[int, bool] = {}

    def _bkey(self, db: Session) -> int:
        return id(db.get_bind())

    def warm(self, db: Session) -> None:
        bkey = self._bkey(db)
        models = [
            ModelSnapshot(
                model_id=m.model_id,
                display_name=m.display_name,
                provider=m.provider,
                tier=m.tier,
                supports_vision=bool(m.supports_vision),
                supports_audio=bool(m.supports_audio),
                supports_coding=bool(m.supports_coding),
                supports_reasoning=bool(m.supports_reasoning),
                context_window=int(getattr(m, "context_window", 32768) or 32768),
                input_cost_per_1m_usd=float(m.input_cost_per_1m_usd),
                output_cost_per_1m_usd=float(m.output_cost_per_1m_usd),
                typical_ttft_ms=float(m.typical_ttft_ms),
                capability_score=float(m.capability_score),
                is_enabled=bool(m.is_enabled),
                total_runs=int(m.total_runs or 0),
                escalation_count=int(m.escalation_count or 0),
                positive_feedback_count=int(m.positive_feedback_count or 0),
                negative_feedback_count=int(m.negative_feedback_count or 0),
                adaptive_score_offset=float(m.adaptive_score_offset or 0.0),
            )
            for m in db.query(ModelSpec).all()
        ]
        policies = [
            PolicySnapshot(
                priority_name=p.priority_name,
                weight_capability=float(p.weight_capability),
                weight_latency=float(p.weight_latency),
                weight_cost=float(p.weight_cost),
                confidence_threshold=float(p.confidence_threshold),
                max_budget_per_query_usd=float(getattr(p, "max_budget_per_query_usd", 0.02) or 0.02),
                approval_mode=str(getattr(p, "approval_mode", "auto") or "auto"),
                is_default=bool(p.is_default),
            )
            for p in db.query(ScoringPolicy).order_by(ScoringPolicy.id.asc()).all()
        ]
        has_kb = db.query(KnowledgeDocument.id).first() is not None

        with self._lock:
            self._models[bkey] = models
            self._policies[bkey] = policies
            self._has_kb[bkey] = has_kb

    def get_bundle(
        self, db: Session, priority_override: Optional[str] = None
    ) -> Tuple[List[ModelSnapshot], Optional[PolicySnapshot], bool]:
        bkey = self._bkey(db)
        with self._lock:
            cached = bkey in self._models and bkey in self._policies and bkey in self._has_kb
        if not cached:
            self.warm(db)

        with self._lock:
            models = list(self._models.get(bkey, []))
            policies = list(self._policies.get(bkey, []))
            has_kb = bool(self._has_kb.get(bkey, False))

        policy: Optional[PolicySnapshot] = None
        if priority_override:
            policy = next((p for p in policies if p.priority_name == priority_override), None)
        else:
            policy = next((p for p in policies if p.is_default), None)
        return models, policy, has_kb

    def get_settings_bundle(
        self, db: Session
    ) -> Tuple[List[ModelSnapshot], List[PolicySnapshot]]:
        """Return cached models (sorted by capability desc) and policies for /api/settings."""
        bkey = self._bkey(db)
        with self._lock:
            cached = bkey in self._models and bkey in self._policies
        if not cached:
            self.warm(db)

        with self._lock:
            models = sorted(
                self._models.get(bkey, []),
                key=lambda m: m.capability_score,
                reverse=True,
            )
            policies = list(self._policies.get(bkey, []))
        return models, policies

    def record_model_telemetry(
        self,
        db: Session,
        model_id: str,
        *,
        escalated: bool,
        early_stopped: bool,
    ) -> None:
        """Update DB via direct single-statement UPDATE and sync in-memory snapshot immediately."""
        bkey = self._bkey(db)
        row = db.query(ModelSpec).filter(ModelSpec.model_id == model_id).first()
        if row is None:
            return
        row.total_runs = (row.total_runs or 0) + 1
        current_offset = float(row.adaptive_score_offset or 0.0)
        if escalated:
            row.escalation_count = (row.escalation_count or 0) + 1
            esc_rate = row.escalation_count / max(1, row.total_runs)
            if row.total_runs >= 5 and esc_rate >= 0.35 and current_offset > 0.0:
                # Quality-gate rollback: strip any positive boost if escalation rate crosses 35%
                row.adaptive_score_offset = -0.35
            else:
                row.adaptive_score_offset = max(
                    -10.0, min(10.0, round(current_offset - 0.30, 2))
                )
        elif early_stopped:
            esc_rate = (row.escalation_count or 0) / max(1, row.total_runs)
            if not (row.total_runs >= 5 and esc_rate >= 0.45):
                row.adaptive_score_offset = max(
                    -10.0, min(10.0, round(current_offset + 0.15, 2))
                )
        new_runs = int(row.total_runs)
        new_esc = int(row.escalation_count or 0)
        new_offset = float(row.adaptive_score_offset or 0.0)

        with self._lock:
            for snap in self._models.get(bkey, []):
                if snap.model_id == model_id:
                    snap.total_runs = new_runs
                    snap.escalation_count = new_esc
                    snap.adaptive_score_offset = new_offset
                    break

    def invalidate(self, db: Optional[Session] = None) -> None:
        with self._lock:
            if db is None:
                self._models.clear()
                self._policies.clear()
                self._has_kb.clear()
            else:
                bkey = self._bkey(db)
                self._models.pop(bkey, None)
                self._policies.pop(bkey, None)
                self._has_kb.pop(bkey, None)


_META_CACHE = MetadataCache()


def get_metadata_cache() -> MetadataCache:
    return _META_CACHE
