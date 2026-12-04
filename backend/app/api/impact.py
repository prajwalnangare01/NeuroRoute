from __future__ import annotations

from collections import defaultdict
import threading
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.database.meta_cache import ModelSnapshot, get_metadata_cache
from app.database.models import ChatMessage
from app.database.session import get_db
from app.providers.base import calculate_cost_usd

router = APIRouter(prefix="/api/impact", tags=["impact"])

_DEFAULT_BASELINE_IN_USD = 0.50
_DEFAULT_BASELINE_OUT_USD = 1.50
_DEFAULT_BASELINE_TTFT_MS = 480.0
_BASELINE_MS_PER_OUT_TOKEN = 14.0

_impact_cache_lock = threading.Lock()
_impact_cache: Dict[int, Dict[str, Any]] = {}


def invalidate_impact_cache(db: Session) -> None:
    bkey = id(db.get_bind())
    with _impact_cache_lock:
        _impact_cache.pop(bkey, None)


def _pick_baseline_model(models: List[ModelSnapshot]) -> Tuple[str, str, float, float, float]:
    """Select the highest-capability enabled model as the transparent always-large baseline."""
    enabled = [m for m in models if m.is_enabled] or models
    if not enabled:
        return (
            "GPT-OSS 120B",
            "openai/gpt-oss-120b",
            _DEFAULT_BASELINE_IN_USD,
            _DEFAULT_BASELINE_OUT_USD,
            _DEFAULT_BASELINE_TTFT_MS,
        )
    strongest = max(enabled, key=lambda m: (float(m.capability_score or 0.0), float(m.output_cost_per_1m_usd or 0.0)))
    return (
        strongest.display_name,
        strongest.model_id,
        float(strongest.input_cost_per_1m_usd or _DEFAULT_BASELINE_IN_USD),
        float(strongest.output_cost_per_1m_usd or _DEFAULT_BASELINE_OUT_USD),
        float(strongest.typical_ttft_ms or _DEFAULT_BASELINE_TTFT_MS),
    )


def _estimate_tokens_from_chars(char_len: int, floor: int = 24) -> int:
    # Rough 4 chars/token estimate for $0 cache hits where provider token usage was bypassed
    return max(floor, int(round((char_len or 0) / 4.0)))


def _compute_usage_impact(db: Session) -> Dict[str, Any]:
    """Compute cumulative live telemetry and counterfactual savings in 2 lightweight queries."""
    models, _, _ = get_metadata_cache().get_bundle(db)
    baseline_name, baseline_id, base_in_usd, base_out_usd, base_ttft_ms = _pick_baseline_model(models)

    counts_row = db.execute(
        text(
            "SELECT "
            "(SELECT COUNT(*) FROM chat_sessions), "
            "(SELECT COUNT(*) FROM prompt_cache_entries), "
            "(SELECT COALESCE(SUM(hit_count), 0) FROM prompt_cache_entries)"
        )
    ).first()
    total_sessions = int(counts_row[0] or 0) if counts_row else 0
    cache_entry_count = int(counts_row[1] or 0) if counts_row else 0
    total_cache_reuses = int(counts_row[2] or 0) if counts_row else 0

    rows = (
        db.query(
            ChatMessage.id,
            ChatMessage.session_id,
            ChatMessage.role,
            ChatMessage.model_used,
            ChatMessage.provider_used,
            ChatMessage.tier_used,
            ChatMessage.escalated,
            ChatMessage.early_stopped,
            ChatMessage.latency_ms,
            ChatMessage.input_tokens,
            ChatMessage.output_tokens,
            ChatMessage.cost_usd,
            ChatMessage.confidence_score,
            ChatMessage.user_feedback,
            ChatMessage.created_at,
            func.substr(ChatMessage.content, 1, 95).label("snippet"),
            func.length(ChatMessage.content).label("char_len"),
        )
        .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
        .all()
    )

    last_user_by_session: Dict[int, Tuple[str, int]] = {}
    assistant_rows = []
    prompt_by_msg_id: Dict[int, Tuple[str, int]] = {}
    for row in rows:
        if row.role == "user":
            last_user_by_session[row.session_id] = (row.snippet or "", int(row.char_len or 0))
        elif row.role == "assistant":
            assistant_rows.append(row)
            prompt_by_msg_id[row.id] = last_user_by_session.get(row.session_id, ("", 0))

    actual_cost_usd = 0.0
    baseline_cost_usd = 0.0
    actual_latency_ms = 0.0
    baseline_latency_ms = 0.0
    total_in_tokens = 0
    total_out_tokens = 0
    cache_hits = 0
    early_stopped_count = 0
    escalated_count = 0
    plus_parallel_count = 0
    fast_tier_offload_count = 0
    confidence_sum = 0.0
    confidence_count = 0
    pos_feedback = 0
    neg_feedback = 0

    tier_buckets: Dict[str, Dict[str, Any]] = {
        "cache": {"key": "cache", "label": "Prompt Cache ($0)", "count": 0, "actual_cost_usd": 0.0, "latency_sum_ms": 0.0},
        "small": {"key": "small", "label": "Small Tier", "count": 0, "actual_cost_usd": 0.0, "latency_sum_ms": 0.0},
        "medium": {"key": "medium", "label": "Medium Tier", "count": 0, "actual_cost_usd": 0.0, "latency_sum_ms": 0.0},
        "large": {"key": "large", "label": "Large Tier", "count": 0, "actual_cost_usd": 0.0, "latency_sum_ms": 0.0},
    }
    model_stats: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"model_name": "", "provider": "", "tier": "", "runs": 0, "actual_cost_usd": 0.0, "latency_sum_ms": 0.0, "tokens_total": 0}
    )

    timeline_rows: List[Dict[str, Any]] = []
    recent_rows: List[Dict[str, Any]] = []
    running_cost_saved = 0.0
    running_time_saved_ms = 0.0

    for idx, row in enumerate(assistant_rows, start=1):
        tier = (row.tier_used or "medium").lower()
        provider = (row.provider_used or "unknown").lower()
        cost = float(row.cost_usd or 0.0)
        latency = float(row.latency_ms or 0.0)
        in_tok = int(row.input_tokens or 0)
        out_tok = int(row.output_tokens or 0)

        cache_hit = in_tok == 0 and out_tok == 0 and cost == 0.0
        plus_used = tier == "parallel" or provider == "multi"

        prompt_snippet, prompt_chars = prompt_by_msg_id.get(row.id, ("", 0))
        est_in_for_base = in_tok if in_tok > 0 else _estimate_tokens_from_chars(prompt_chars, floor=20)
        est_out_for_base = out_tok if out_tok > 0 else _estimate_tokens_from_chars(int(row.char_len or 0), floor=28)

        turn_base_cost = calculate_cost_usd(est_in_for_base, est_out_for_base, base_in_usd, base_out_usd)
        turn_base_cost = max(cost, turn_base_cost)

        if not cache_hit and tier == "large" and not plus_used:
            turn_base_latency = latency
        else:
            turn_base_latency = max(latency, base_ttft_ms + est_out_for_base * _BASELINE_MS_PER_OUT_TOKEN)

        turn_cost_saved = max(0.0, turn_base_cost - cost)
        turn_time_saved = max(0.0, turn_base_latency - latency)

        actual_cost_usd += cost
        baseline_cost_usd += turn_base_cost
        actual_latency_ms += latency
        baseline_latency_ms += turn_base_latency
        total_in_tokens += in_tok
        total_out_tokens += out_tok
        running_cost_saved += turn_cost_saved
        running_time_saved_ms += turn_time_saved

        if cache_hit:
            cache_hits += 1
        if row.early_stopped:
            early_stopped_count += 1
        if row.escalated:
            escalated_count += 1
        if plus_used:
            plus_parallel_count += 1
        if cache_hit or tier in ("small", "medium"):
            fast_tier_offload_count += 1

        if row.confidence_score is not None:
            confidence_sum += float(row.confidence_score)
            confidence_count += 1
        if row.user_feedback == 1:
            pos_feedback += 1
        elif row.user_feedback == -1:
            neg_feedback += 1

        bucket_key = "cache" if cache_hit else (tier if tier in tier_buckets else "medium")
        tier_buckets[bucket_key]["count"] += 1
        tier_buckets[bucket_key]["actual_cost_usd"] += cost
        tier_buckets[bucket_key]["latency_sum_ms"] += latency

        m_label = row.model_used or "Unknown"
        ms = model_stats[m_label]
        ms["model_name"] = m_label
        ms["provider"] = row.provider_used or "unknown"
        ms["tier"] = "cache" if cache_hit else tier
        ms["runs"] += 1
        ms["actual_cost_usd"] += cost
        ms["latency_sum_ms"] += latency
        ms["tokens_total"] += in_tok + out_tok

        timeline_rows.append(
            {
                "turn": f"#{idx}",
                "actual_cost_usd": round(cost, 6),
                "baseline_cost_usd": round(turn_base_cost, 6),
                "cumulative_cost_saved_usd": round(running_cost_saved, 6),
                "actual_latency_ms": round(latency, 1),
                "baseline_latency_ms": round(turn_base_latency, 1),
                "cumulative_time_saved_s": round(running_time_saved_ms / 1000.0, 2),
            }
        )

        cleaned = prompt_snippet.strip().replace("\n", " ")
        if len(cleaned) > 90:
            cleaned = cleaned[:87] + "..."
        recent_rows.append(
            {
                "message_id": row.id,
                "query_preview": cleaned or "(attachment / empty prompt)",
                "model_used": m_label,
                "provider_used": row.provider_used or "unknown",
                "tier_used": "cache" if cache_hit else tier,
                "cache_hit": cache_hit,
                "plus_used": plus_used,
                "early_stopped": bool(row.early_stopped),
                "escalated": bool(row.escalated),
                "actual_cost_usd": round(cost, 6),
                "baseline_cost_usd": round(turn_base_cost, 6),
                "cost_saved_usd": round(turn_cost_saved, 6),
                "actual_latency_ms": round(latency, 1),
                "time_saved_ms": round(turn_time_saved, 1),
                "tokens_total": in_tok + out_tok,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
        )

    total_queries = len(assistant_rows)
    cost_saved_usd = max(0.0, baseline_cost_usd - actual_cost_usd)
    time_saved_ms = max(0.0, baseline_latency_ms - actual_latency_ms)

    cost_saved_pct = round((cost_saved_usd / baseline_cost_usd) * 100.0, 1) if baseline_cost_usd > 0 else 0.0
    time_saved_pct = round((time_saved_ms / baseline_latency_ms) * 100.0, 1) if baseline_latency_ms > 0 else 0.0

    tier_breakdown = [
        {
            "key": b["key"],
            "label": b["label"],
            "count": b["count"],
            "share_pct": round((b["count"] / total_queries) * 100.0, 1) if total_queries else 0.0,
            "actual_cost_usd": round(b["actual_cost_usd"], 6),
            "avg_latency_ms": round(b["latency_sum_ms"] / b["count"], 1) if b["count"] else 0.0,
        }
        for b in tier_buckets.values()
    ]

    model_breakdown = sorted(
        [
            {
                "model_name": v["model_name"],
                "provider": v["provider"],
                "tier": v["tier"],
                "runs": v["runs"],
                "actual_cost_usd": round(v["actual_cost_usd"], 6),
                "avg_latency_ms": round(v["latency_sum_ms"] / v["runs"], 1) if v["runs"] else 0.0,
                "tokens_total": v["tokens_total"],
            }
            for v in model_stats.values()
        ],
        key=lambda item: item["runs"],
        reverse=True,
    )

    return {
        "totals": {
            "total_queries": total_queries,
            "total_sessions": total_sessions,
            "actual_cost_usd": round(actual_cost_usd, 6),
            "estimated_baseline_cost_usd": round(baseline_cost_usd, 6),
            "estimated_cost_saved_usd": round(cost_saved_usd, 6),
            "cost_saved_pct": cost_saved_pct,
            "actual_latency_ms": round(actual_latency_ms, 1),
            "avg_latency_ms": round(actual_latency_ms / total_queries, 1) if total_queries else 0.0,
            "estimated_baseline_latency_ms": round(baseline_latency_ms, 1),
            "estimated_time_saved_ms": round(time_saved_ms, 1),
            "time_saved_pct": time_saved_pct,
            "total_input_tokens": total_in_tokens,
            "total_output_tokens": total_out_tokens,
            "total_tokens": total_in_tokens + total_out_tokens,
            "cache_hits": cache_hits,
            "cache_entry_count": cache_entry_count,
            "total_cache_reuses": total_cache_reuses,
            "early_stopped_count": early_stopped_count,
            "early_stop_rate_pct": round((early_stopped_count / total_queries) * 100.0, 1) if total_queries else 0.0,
            "escalated_count": escalated_count,
            "escalation_rate_pct": round((escalated_count / total_queries) * 100.0, 1) if total_queries else 0.0,
            "plus_parallel_count": plus_parallel_count,
            "fast_tier_offload_pct": round((fast_tier_offload_count / total_queries) * 100.0, 1) if total_queries else 0.0,
            "avg_confidence_pct": round((confidence_sum / confidence_count) * 100.0, 1) if confidence_count else 0.0,
            "positive_feedback": pos_feedback,
            "negative_feedback": neg_feedback,
        },
        "tier_breakdown": tier_breakdown,
        "model_breakdown": model_breakdown,
        "timeline": timeline_rows[-24:],
        "recent_queries": list(reversed(recent_rows[-12:])),
        "methodology": {
            "baseline_model_name": baseline_name,
            "baseline_model_id": baseline_id,
            "baseline_input_cost_per_1m": base_in_usd,
            "baseline_output_cost_per_1m": base_out_usd,
            "baseline_ttft_ms": base_ttft_ms,
            "cost_note": (
                f"Estimated baseline prices actual recorded tokens (or character-estimated tokens on $0 cache hits) "
                f"at {baseline_name} rates (${base_in_usd:.2f}/1M in, ${base_out_usd:.2f}/1M out)."
            ),
            "latency_note": (
                f"Estimated time baseline compares actual wall-clock latency against {baseline_name} "
                f"TTFT ({base_ttft_ms:.0f} ms) + ~{_BASELINE_MS_PER_OUT_TOKEN:.0f} ms per output token "
                f"(0 ms saved when a non-cached single-large-tier call ran directly)."
            ),
            "scope_note": "Aggregated across active saved chat sessions (deleting a session removes its turns from this ledger).",
        },
    }


@router.get("")
def get_usage_impact(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Return cumulative live telemetry and transparent counterfactual savings across chat history."""
    bkey = id(db.get_bind())
    with _impact_cache_lock:
        cached = _impact_cache.get(bkey)
    if cached is not None:
        return cached
    payload = _compute_usage_impact(db)
    with _impact_cache_lock:
        _impact_cache[bkey] = payload
    return payload
