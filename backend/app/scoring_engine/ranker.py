"""Independent ranking, calibration checks, tie-breaking, and evidence-backed explanations."""

from typing import Dict, List, Optional, Tuple

from app.gemini_service.schemas import CostRange, GeminiEvaluationPayload, LatencyRange
from app.model_registry.schemas import ModelCatalogueOut
from app.scoring_engine.compatibility import check_model_compatibility
from app.scoring_engine.confidence import compute_evidence_confidence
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
    """Compute weighted score using only available metrics, scaling active weights proportionally."""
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
        equal_w = round(1.0 / len(available), 4)
        eff_weights = {k: equal_w for k in available}
    else:
        eff_weights = {k: round(w / active_weight_sum, 4) for k, (_, w) in available.items()}

    contributions = {
        k: round(score * eff_weights[k], 2) for k, (score, _) in available.items()
    }
    final_score = round(sum(contributions.values()), 2)
    return final_score, eff_weights, contributions


def _effective_latency_range(
    cat_entry: ModelCatalogueOut,
    pred_latency: Optional[LatencyRange],
) -> Optional[LatencyRange]:
    """Use verified TTFT when available, otherwise fall back to Gemini predicted latency range."""
    ttft = cat_entry.ttft_evidence
    if ttft.ttft_min_seconds is not None and ttft.ttft_max_seconds is not None and ttft.ttft_min_seconds > 0:
        return LatencyRange(min=ttft.ttft_min_seconds, max=ttft.ttft_max_seconds)
    if ttft.ttft_seconds is not None and ttft.ttft_seconds > 0:
        return LatencyRange(min=ttft.ttft_seconds, max=ttft.ttft_seconds)
    return pred_latency


def _effective_cost_range(
    cat_entry: ModelCatalogueOut,
    pred_cost: Optional[CostRange],
) -> Optional[CostRange]:
    """Use verified 1K-in/500-out official cost when available, otherwise Gemini's cost estimate."""
    std_cost = cat_entry.reference_pricing.calculated_standard_cost_usd
    if std_cost is not None and std_cost >= 0:
        return CostRange(min=std_cost, max=std_cost, currency=cat_entry.reference_pricing.currency)
    return pred_cost


def rank_candidate_models(
    evaluation: GeminiEvaluationPayload,
    catalogue_models: List[ModelCatalogueOut],
    priority_mode: str = "best_overall",
    custom_weights: Optional[ScoringWeights] = None,
    complexity_adjustment_enabled: bool = True,
) -> MathematicalRankingResult:
    """Independently score and rank candidates while enforcing calibration & comparability."""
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

    compat_map = {}
    for pred in predictions:
        cat_entry = catalogue_by_id.get(pred.model_id)
        if cat_entry is None:
            continue
        compat_map[pred.model_id] = (
            cat_entry,
            check_model_compatibility(cat_entry, evaluation.query_analysis),
        )

    # Identify calibrated pool (compatible + sufficient evidence)
    calibrated_preds = []
    calibration_notes = {}
    for p in predictions:
        if p.model_id not in compat_map:
            continue
        cat_entry, compat = compat_map[p.model_id]
        if not compat.is_compatible:
            calibration_notes[p.model_id] = ("ineligible", compat.reason)
            continue

        if cat_entry.data_provenance == "official_only_pending_benchmarks":
            calibration_notes[p.model_id] = (
                "pending_calibration",
                "Pending calibration: lacks independent benchmark and TTFT evidence for fair comparison.",
            )
            continue

        has_any_cost = (
            cat_entry.reference_pricing.calculated_standard_cost_usd is not None
            or p.estimated_cost is not None
        )
        has_any_lat = _effective_latency_range(cat_entry, p.predicted_latency_seconds) is not None
        if priority_mode == "lowest_cost" and not has_any_cost:
            calibration_notes[p.model_id] = (
                "pending_calibration",
                "Pending calibration: cost priority selected without verified or estimated cost data.",
            )
            continue
        if priority_mode == "fastest_response" and not has_any_lat:
            calibration_notes[p.model_id] = (
                "pending_calibration",
                "Pending calibration: latency priority selected without TTFT or latency estimate.",
            )
            continue

        calibration_notes[p.model_id] = ("calibrated", None)
        calibrated_preds.append(p)

    # Check whether the calibrated pool mixes non-reasoning and max/high-reasoning TTFTs
    efforts = {
        compat_map[p.model_id][0].ttft_evidence.ttft_reasoning_effort
        for p in calibrated_preds
        if compat_map[p.model_id][0].ttft_evidence.ttft_reasoning_effort
    }
    mixed_efforts = bool(
        ("none" in efforts or "default" in efforts)
        and any(e in efforts for e in ("high", "max", "max_adaptive"))
    )

    pool_lat_inputs = [
        _effective_latency_range(compat_map[p.model_id][0], p.predicted_latency_seconds)
        for p in calibrated_preds
    ]
    pool_cost_inputs = [
        _effective_cost_range(compat_map[p.model_id][0], p.estimated_cost)
        for p in calibrated_preds
    ]
    pool_lat_scores = normalize_latencies(pool_lat_inputs)
    pool_cost_scores = normalize_costs(pool_cost_inputs)
    lat_by_id = {p.model_id: score for p, score in zip(calibrated_preds, pool_lat_scores)}
    cost_by_id = {p.model_id: score for p, score in zip(calibrated_preds, pool_cost_scores)}

    req_count = len(evaluation.query_analysis.required_capabilities)
    breakdowns: List[RankedModelBreakdown] = []

    for pred in predictions:
        if pred.model_id not in compat_map:
            continue
        cat_entry, compat = compat_map[pred.model_id]
        cal_status, cal_reason = calibration_notes[pred.model_id]

        missing_fields: List[str] = []
        if pred.suitability_range is None:
            missing_fields.append("suitability_range")
        if pred.predicted_latency_seconds is None and not cat_entry.ttft_evidence.ttft_available:
            missing_fields.append("latency_or_ttft")
        if pred.estimated_cost is None and not cat_entry.reference_pricing.pricing_available:
            missing_fields.append("cost_or_pricing")
        if not cat_entry.benchmark_evidence.benchmark_available:
            missing_fields.append("independent_benchmark")

        conf_level, conf_score, conf_reason = compute_evidence_confidence(
            model=cat_entry,
            prediction=pred,
            query_analysis=evaluation.query_analysis,
            is_compatible=compat.is_compatible,
        )

        comp_note = None
        effort = cat_entry.ttft_evidence.ttft_reasoning_effort
        if mixed_efforts and effort in ("high", "max", "max_adaptive"):
            comp_note = (
                f"TTFT measured under '{effort}' reasoning effort (includes thinking time; "
                "not directly comparable to non-reasoning TTFT)."
            )
        elif mixed_efforts and effort in ("none", "default"):
            comp_note = f"TTFT measured under '{effort}' mode (no extended thinking delay)."

        if cal_status == "calibrated":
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
        else:
            norm_s = None
            norm_l = None
            norm_c = None
            final_score = None
            eff_weights = {}
            contributions = {}

        breakdowns.append(
            RankedModelBreakdown(
                model_id=pred.model_id,
                display_name=cat_entry.display_name,
                provider_name=cat_entry.provider_name,
                model_status=cat_entry.status,
                is_compatible=compat.is_compatible,
                compatibility_reason=compat.reason,
                matched_capabilities=compat.matched_capabilities,
                missing_capabilities=compat.missing_capabilities,
                calibration_status=cal_status,
                calibration_reason=cal_reason,
                factual_benchmark_name=cat_entry.benchmark_evidence.benchmark_name,
                factual_benchmark_score=cat_entry.benchmark_evidence.benchmark_score,
                factual_ttft_seconds=cat_entry.ttft_evidence.ttft_seconds,
                factual_ttft_reasoning_effort=effort,
                factual_standard_cost_usd=cat_entry.reference_pricing.calculated_standard_cost_usd,
                comparability_note=comp_note,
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
                prediction_confidence=conf_level,
                confidence_score=conf_score,
                confidence_reason=conf_reason,
                missing_fields=missing_fields,
                normalized_suitability=norm_s,
                normalized_latency=norm_l,
                normalized_cost=norm_c,
                effective_weights=eff_weights,
                weighted_contributions=contributions,
                final_score=final_score,
                rank=None,
            )
        )

    eligible = [
        b for b in breakdowns if b.calibration_status == "calibrated" and b.final_score is not None
    ]
    pending = [b for b in breakdowns if b.calibration_status == "pending_calibration"]
    ineligible = [b for b in breakdowns if b.calibration_status == "ineligible"]

    def sort_key(item: RankedModelBreakdown):
        lat_mid = (
            item.factual_ttft_seconds
            if item.factual_ttft_seconds is not None
            else (
                (item.predicted_latency_min_s + item.predicted_latency_max_s) / 2.0
                if item.predicted_latency_min_s is not None and item.predicted_latency_max_s is not None
                else float("inf")
            )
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
    if len(eligible) >= 2 and abs((eligible[0].final_score or 0) - (eligible[1].final_score or 0)) < 1e-6:
        tie_breaker_applied = True

    for idx, item in enumerate(eligible, start=1):
        item.rank = idx

    ordered = eligible + pending + ineligible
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
        cal_summary = "calibrated"
        selection_reason = (
            f"{winner.display_name} ({winner.provider_name}) ranked #1 under '{priority_mode}' "
            f"with Final Score {winner.final_score}/100 ({', '.join(parts)}). "
            f"Evidence confidence: {winner.prediction_confidence}.{tie_note}"
        )
    else:
        cal_summary = "pending_calibration"
        selection_reason = (
            "Pending calibration: insufficient comparable evidence across candidate models to force a winner."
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
        calibration_summary=cal_summary,
        selection_reason=selection_reason,
        tie_breaker_applied=tie_breaker_applied,
        ranked_models=ordered,
    )
