"""Independent ranking, tie-breaking, and human-readable explanation builder."""

from typing import Dict, List, Optional, Tuple

from app.gemini_service.schemas import GeminiEvaluationPayload
from app.model_registry.schemas import ModelCatalogueOut
from app.scoring_engine.compatibility import check_model_compatibility
from app.scoring_engine.normalizer import (
    normalize_costs,
    normalize_latencies,
    normalize_suitability,
)
from app.scoring_engine.schemas import (
    MathematicalRankingResult,
    RankedModelBreakdown,
    ScoringWeights,
)
from app.scoring_engine.weights import (
    DEFAULT_PRIORITY_WEIGHTS,
    adjust_weights_for_complexity,
)


def _compute_weighted_score(
    norm_s: Optional[float],
    norm_l: Optional[float],
    norm_c: Optional[float],
    weights: ScoringWeights,
) -> Tuple[Optional[float], Dict[str, float], Dict[str, float]]:
    """Compute final score using only available metrics, re-normalizing weights transparently."""
    available: Dict[str, Tuple[float, float]] = {}
    if norm_s is not None:
        available["suitability"] = (norm_s, weights.suitability)
    if norm_l is not None:
        available["latency"] = (norm_l, weights.latency)
    if norm_c is not None:
        available["cost"] = (norm_c, weights.cost)

    if not available:
        return None, {}, {}

    active_weight_sum = sum(w for _, w in available.values())
    if active_weight_sum <= 0:
        # Equal fallback if active weights were zero
        equal_w = round(1.0 / len(available), 4)
        eff_weights = {k: equal_w for k in available}
    else:
        eff_weights = {k: round(w / active_weight_sum, 4) for k, (_, w) in available.items()}

    contributions = {
        k: round(score * eff_weights[k], 2) for k, (score, _) in available.items()
    }
    final_score = round(sum(contributions.values()), 2)
    return final_score, eff_weights, contributions


def rank_candidate_models(
    evaluation: GeminiEvaluationPayload,
    catalogue_models: List[ModelCatalogueOut],
    priority_mode: str = "best_overall",
    custom_weights: Optional[ScoringWeights] = None,
    complexity_adjustment_enabled: bool = True,
) -> MathematicalRankingResult:
    """Independently score and rank candidate models from Gemini's predicted ranges."""
    base_weights = custom_weights or DEFAULT_PRIORITY_WEIGHTS.get(
        priority_mode, DEFAULT_PRIORITY_WEIGHTS["best_overall"]
    )
    adjusted_weights = adjust_weights_for_complexity(
        base_weights=base_weights,
        complexity_score=evaluation.query_analysis.complexity_score,
        priority_mode=priority_mode,
        enabled=complexity_adjustment_enabled,
    )

    catalogue_by_id = {m.model_id: m for m in catalogue_models}
    predictions = evaluation.model_predictions

    # First assess compatibility for each prediction
    compat_map = {}
    for pred in predictions:
        cat_entry = catalogue_by_id.get(pred.model_id)
        if cat_entry is None:
            continue
        compat_map[pred.model_id] = (cat_entry, check_model_compatibility(cat_entry, evaluation.query_analysis))

    # Normalize latency & cost across compatible predictions (falling back to all if none compatible)
    eligible_preds = [
        p for p in predictions if p.model_id in compat_map and compat_map[p.model_id][1].is_compatible
    ]
    norm_pool = eligible_preds if eligible_preds else [p for p in predictions if p.model_id in compat_map]

    pool_lat_scores = normalize_latencies([p.predicted_latency_seconds for p in norm_pool])
    pool_cost_scores = normalize_costs([p.estimated_cost for p in norm_pool])
    lat_by_id = {p.model_id: score for p, score in zip(norm_pool, pool_lat_scores)}
    cost_by_id = {p.model_id: score for p, score in zip(norm_pool, pool_cost_scores)}

    req_count = len(evaluation.query_analysis.required_capabilities)
    breakdowns: List[RankedModelBreakdown] = []

    for pred in predictions:
        if pred.model_id not in compat_map:
            continue
        cat_entry, compat = compat_map[pred.model_id]

        missing_fields: List[str] = []
        if pred.suitability_range is None:
            missing_fields.append("suitability_range")
        if pred.predicted_latency_seconds is None:
            missing_fields.append("predicted_latency_seconds")
        if pred.estimated_cost is None:
            missing_fields.append("estimated_cost")

        norm_s = normalize_suitability(
            pred.suitability_range,
            matched_count=len(compat.matched_capabilities),
            required_count=req_count,
        )
        norm_l = lat_by_id.get(pred.model_id)
        norm_c = cost_by_id.get(pred.model_id)

        final_score, eff_weights, contributions = _compute_weighted_score(
            norm_s=norm_s,
            norm_l=norm_l,
            norm_c=norm_c,
            weights=adjusted_weights,
        )

        breakdowns.append(
            RankedModelBreakdown(
                model_id=pred.model_id,
                display_name=cat_entry.display_name,
                provider_name=cat_entry.provider_name,
                is_compatible=compat.is_compatible,
                compatibility_reason=compat.reason,
                matched_capabilities=compat.matched_capabilities,
                missing_capabilities=compat.missing_capabilities,
                suitability_min=pred.suitability_range.min if pred.suitability_range else None,
                suitability_max=pred.suitability_range.max if pred.suitability_range else None,
                predicted_latency_min_s=(
                    pred.predicted_latency_seconds.min if pred.predicted_latency_seconds else None
                ),
                predicted_latency_max_s=(
                    pred.predicted_latency_seconds.max if pred.predicted_latency_seconds else None
                ),
                estimated_cost_min=pred.estimated_cost.min if pred.estimated_cost else None,
                estimated_cost_max=pred.estimated_cost.max if pred.estimated_cost else None,
                currency=pred.estimated_cost.currency if pred.estimated_cost else "USD",
                prediction_reason=pred.reason,
                prediction_confidence=pred.confidence,
                missing_fields=missing_fields,
                normalized_suitability=norm_s,
                normalized_latency=norm_l,
                normalized_cost=norm_c,
                effective_weights=eff_weights,
                weighted_contributions=contributions,
                final_score=final_score if compat.is_compatible else None,
                rank=None,
            )
        )

    # Sort eligible models deterministically
    eligible = [b for b in breakdowns if b.is_compatible and b.final_score is not None]
    ineligible = [b for b in breakdowns if not (b.is_compatible and b.final_score is not None)]

    def sort_key(item: RankedModelBreakdown):
        lat_mid = (
            (item.predicted_latency_min_s + item.predicted_latency_max_s) / 2.0
            if item.predicted_latency_min_s is not None and item.predicted_latency_max_s is not None
            else float("inf")
        )
        return (
            -(item.final_score or -1.0),
            len(item.missing_fields),
            -(item.normalized_suitability or -1.0),
            lat_mid,
            item.model_id,
        )

    eligible.sort(key=sort_key)

    tie_breaker_applied = False
    if len(eligible) >= 2 and eligible[0].final_score == eligible[1].final_score:
        tie_breaker_applied = True

    for idx, item in enumerate(eligible, start=1):
        item.rank = idx

    ordered = eligible + ineligible

    winner = eligible[0] if eligible else None
    if winner:
        parts = []
        if winner.normalized_suitability is not None:
            parts.append(f"Suitability {winner.normalized_suitability}/100")
        if winner.normalized_latency is not None:
            parts.append(f"Latency {winner.normalized_latency}/100")
        if winner.normalized_cost is not None:
            parts.append(f"Cost {winner.normalized_cost}/100")
        tie_note = " Deterministic tie-breaker applied." if tie_breaker_applied else ""
        selection_reason = (
            f"{winner.display_name} ({winner.provider_name}) ranked #1 under '{priority_mode}' "
            f"with Final Score {winner.final_score}/100 ({', '.join(parts)})."
            f"{tie_note} Based on Gemini predictions, not live cross-model execution."
        )
    else:
        selection_reason = (
            "No compatible candidate model satisfied all query requirements and scoring inputs."
        )

    formula_summary = (
        f"Final Score = ({adjusted_weights.suitability:.2f} x Suitability) + "
        f"({adjusted_weights.latency:.2f} x Latency) + "
        f"({adjusted_weights.cost:.2f} x Cost)"
    )

    return MathematicalRankingResult(
        priority_mode=priority_mode,
        complexity_score=evaluation.query_analysis.complexity_score,
        base_weights=base_weights,
        adjusted_weights=adjusted_weights,
        complexity_adjustment_applied=complexity_adjustment_enabled,
        formula_summary=formula_summary,
        recommended_model_id=winner.model_id if winner else None,
        recommended_score=winner.final_score if winner else None,
        selection_reason=selection_reason,
        tie_breaker_applied=tie_breaker_applied,
        ranked_models=ordered,
    )
