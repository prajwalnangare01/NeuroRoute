"""Stateless Demo Preview endpoints for exploring NeuroRoute UI before Supabase is configured."""

from collections import Counter
from datetime import datetime, timezone
import time
from typing import List

from fastapi import APIRouter, HTTPException

from app.config import get_settings
from app.database.seed import (
    INITIAL_MODEL_CATALOGUE,
    INITIAL_SCORING_CONFIGS,
    calculate_standard_cost,
)
from app.evaluation_engine.demo_samples import DEMO_SAMPLES, pick_demo_sample_for_query
from app.evaluation_engine.schemas import (
    DistributionItem,
    EvaluateQueryRequest,
    EvaluationResponseOut,
    EvaluationSummaryOut,
    OverviewAnalyticsOut,
    RecalculateRequest,
    RouteStepOut,
)
from app.gemini_service.schemas import QueryAnalysisResult
from app.model_registry.schemas import (
    BenchmarkEvidenceOut,
    CompatibilityDetailsOut,
    ModelCatalogueOut,
    ReferencePricingOut,
    TTFTEvidenceOut,
)
from app.scoring_engine import MathematicalRankingResult, ScoringWeights, rank_candidate_models
from app.scoring_engine.weights import DEFAULT_PRIORITY_WEIGHTS

router = APIRouter(prefix="/api/demo/preview", tags=["demo-preview"])


def _build_reference_catalogue() -> List[ModelCatalogueOut]:
    items: List[ModelCatalogueOut] = []
    for idx, m in enumerate(INITIAL_MODEL_CATALOGUE, start=1):
        has_p = m["input_cost_per_1m_usd"] is not None and m["output_cost_per_1m_usd"] is not None
        calc_cost = calculate_standard_cost(m["input_cost_per_1m_usd"], m["output_cost_per_1m_usd"])
        has_bench = (
            m.get("benchmark_score") is not None
            or (m.get("benchmark_score_min") is not None and m.get("benchmark_score_max") is not None)
        )
        has_ttft = (
            m.get("ttft_seconds") is not None
            or (m.get("ttft_min_seconds") is not None and m.get("ttft_max_seconds") is not None)
        )
        items.append(
            ModelCatalogueOut(
                id=idx,
                model_id=m["model_id"],
                display_name=m["display_name"],
                provider_name=m["provider_name"],
                family=m["family"],
                status=m.get("status", "active"),
                replacement_model_id=m.get("replacement_model_id"),
                context_window=m["context_window"],
                max_output_tokens=m["max_output_tokens"],
                supported_modalities=list(m["supported_modalities"]),
                capabilities=list(m["capabilities"]),
                compatibility=CompatibilityDetailsOut(
                    supports_text_in=m.get("supports_text_in", True),
                    supports_text_out=m.get("supports_text_out", True),
                    supports_image_in=m.get("supports_image_in", False),
                    supports_audio_in=m.get("supports_audio_in", False),
                    supports_audio_out=m.get("supports_audio_out", False),
                    supports_video_in=m.get("supports_video_in", False),
                    supports_coding=m.get("supports_coding", True),
                    supports_reasoning=m.get("supports_reasoning", True),
                    compatibility_source_url=m.get("compatibility_source_url"),
                    compatibility_verified_at=m.get("compatibility_verified_at"),
                ),
                reference_pricing=ReferencePricingOut(
                    input_cost_per_1m_usd=m["input_cost_per_1m_usd"],
                    output_cost_per_1m_usd=m["output_cost_per_1m_usd"],
                    currency=m.get("pricing_currency", "USD"),
                    caching_pricing_notes=m.get("caching_pricing_notes"),
                    long_context_pricing_notes=m.get("long_context_pricing_notes"),
                    calculated_standard_cost_usd=calc_cost,
                    pricing_url=m.get("pricing_url"),
                    pricing_source=m["pricing_source"],
                    pricing_updated_at=m["pricing_updated_at"],
                    pricing_available=has_p,
                ),
                benchmark_evidence=BenchmarkEvidenceOut(
                    benchmark_name=m.get("benchmark_name"),
                    benchmark_score=m.get("benchmark_score"),
                    benchmark_score_min=m.get("benchmark_score_min"),
                    benchmark_score_max=m.get("benchmark_score_max"),
                    benchmark_methodology=m.get("benchmark_methodology"),
                    benchmark_source_url=m.get("benchmark_source_url"),
                    benchmark_verified_at=m.get("benchmark_verified_at"),
                    benchmark_available=has_bench,
                ),
                ttft_evidence=TTFTEvidenceOut(
                    ttft_seconds=m.get("ttft_seconds"),
                    ttft_min_seconds=m.get("ttft_min_seconds"),
                    ttft_max_seconds=m.get("ttft_max_seconds"),
                    ttft_conditions=m.get("ttft_conditions"),
                    ttft_reasoning_effort=m.get("ttft_reasoning_effort"),
                    ttft_source_url=m.get("ttft_source_url"),
                    ttft_verified_at=m.get("ttft_verified_at"),
                    ttft_available=has_ttft,
                ),
                data_provenance=m.get("data_provenance", "verified_official_and_independent"),
                reference_notes=m["reference_notes"],
                is_enabled=m.get("is_enabled", True),
            )
        )
    return items


def _build_preview_evaluation(
    sample_key: str,
    query_text: str,
    priority_mode: str = "best_overall",
    custom_weights: ScoringWeights | None = None,
    complexity_enabled: bool = True,
) -> EvaluationResponseOut:
    _, payload = DEMO_SAMPLES[sample_key]
    catalogue = [m for m in _build_reference_catalogue() if m.status == "active" and m.is_enabled]
    t0 = time.perf_counter()
    ranking = rank_candidate_models(
        evaluation=payload,
        catalogue_models=catalogue,
        priority_mode=priority_mode,
        custom_weights=custom_weights or DEFAULT_PRIORITY_WEIGHTS.get(priority_mode),
        complexity_adjustment_enabled=complexity_enabled,
    )
    math_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    qa: QueryAnalysisResult = payload.query_analysis
    now = datetime.now(timezone.utc)

    steps = [
        RouteStepOut(
            step_order=1,
            step_key="user_query",
            step_label="User Query & Verified Catalogue Load",
            status="completed",
            duration_ms=0.2,
            details={"query_length_chars": len(query_text), "active_catalogue_models": len(catalogue)},
        ),
        RouteStepOut(
            step_order=2,
            step_key="gemini_analysis",
            step_label="Demo Sample Evaluation (Stateless Preview)",
            status="completed",
            duration_ms=None,
            details={
                "analyzer_source": "demo_sample",
                "sample_key": sample_key,
                "category": qa.category,
                "difficulty": qa.difficulty,
                "complexity_score": qa.complexity_score,
            },
        ),
        RouteStepOut(
            step_order=3,
            step_key="mathematical_engine",
            step_label="Mathematical Normalization, Calibration & Confidence",
            status="completed",
            duration_ms=math_ms,
            details={
                "formula": ranking.formula_summary,
                "adjusted_weights": ranking.adjusted_weights.model_dump(),
            },
        ),
        RouteStepOut(
            step_order=4,
            step_key="model_ranking",
            step_label="Deterministic Model Ranking",
            status="completed",
            duration_ms=0.1,
            details={
                "calibrated_models": sum(1 for r in ranking.ranked_models if r.calibration_status == "calibrated"),
                "pending_calibration_models": sum(
                    1 for r in ranking.ranked_models if r.calibration_status == "pending_calibration"
                ),
                "tie_breaker_applied": ranking.tie_breaker_applied,
            },
        ),
        RouteStepOut(
            step_order=5,
            step_key="recommendation",
            step_label="Final Model Recommendation",
            status="completed",
            duration_ms=0.0,
            details={
                "recommended_model_id": ranking.recommended_model_id,
                "recommended_score": ranking.recommended_score,
                "calibration_summary": ranking.calibration_summary,
                "external_model_executed": False,
                "persisted_to_supabase": False,
            },
        ),
    ]

    return EvaluationResponseOut(
        evaluation_uid=f"preview_{sample_key}",
        query_text=query_text,
        priority_mode=priority_mode,
        analyzer_source="demo_sample",
        analyzer_model=f"demo_sample:{sample_key}",
        is_sample_data=True,
        estimate_disclaimer=(
            "STATELESS DEMO PREVIEW — Verified official pricing & AA benchmarks paired with sample predictions. Connect Supabase DATABASE_URL to persist."
        ),
        gemini_latency_ms=None,
        gemini_input_tokens=None,
        gemini_output_tokens=None,
        unsupported_model_ids_filtered=[],
        query_analysis=qa,
        ranking=ranking,
        route_steps=steps,
        created_at=now,
    )


def _ensure_demo_enabled() -> None:
    if not get_settings().demo_mode_enabled:
        raise HTTPException(status_code=403, detail="Demo Mode is disabled.")


@router.get("/models", response_model=List[ModelCatalogueOut])
def preview_models() -> List[ModelCatalogueOut]:
    """Return full verified catalogue (active + deprecated) without DB connection."""
    _ensure_demo_enabled()
    return _build_reference_catalogue()


@router.get("/overview", response_model=OverviewAnalyticsOut)
def preview_overview() -> OverviewAnalyticsOut:
    """Return sample overview metrics derived from real Python math on DEMO_SAMPLES."""
    _ensure_demo_enabled()
    evals = [_build_preview_evaluation(k, q) for k, (q, _) in DEMO_SAMPLES.items()]
    active_count = sum(1 for m in INITIAL_MODEL_CATALOGUE if m.get("status") == "active")
    cat_counts = Counter(e.query_analysis.category for e in evals)
    model_counts = Counter(
        e.ranking.recommended_model_id for e in evals if e.ranking.recommended_model_id
    )
    diff_counts = Counter(e.query_analysis.difficulty for e in evals)
    recent = [
        EvaluationSummaryOut(
            evaluation_uid=e.evaluation_uid,
            query_text=e.query_text,
            category=e.query_analysis.category,
            subcategory=e.query_analysis.subcategory,
            difficulty=e.query_analysis.difficulty,
            complexity_score=e.query_analysis.complexity_score,
            priority_mode=e.priority_mode,
            analyzer_source=e.analyzer_source,
            is_sample_data=True,
            recommended_model_id=e.ranking.recommended_model_id,
            recommended_score=e.ranking.recommended_score,
            gemini_latency_ms=None,
            created_at=e.created_at,
        )
        for e in evals
    ]
    return OverviewAnalyticsOut(
        total_evaluations=len(evals),
        live_evaluations=0,
        sample_evaluations=len(evals),
        avg_gemini_latency_ms=None,
        catalogue_total_models=len(INITIAL_MODEL_CATALOGUE),
        catalogue_enabled_models=active_count,
        category_distribution=[DistributionItem(label=k, count=v) for k, v in cat_counts.most_common()],
        recommended_model_distribution=[
            DistributionItem(label=k, count=v) for k, v in model_counts.most_common()
        ],
        difficulty_distribution=[DistributionItem(label=k, count=v) for k, v in diff_counts.most_common()],
        recent_evaluations=recent,
    )


@router.get("/evaluations/{sample_uid}", response_model=EvaluationResponseOut)
def preview_evaluation_detail(sample_uid: str) -> EvaluationResponseOut:
    """Inspect one of the stateless demo preview evaluations."""
    _ensure_demo_enabled()
    key = sample_uid.replace("preview_", "")
    if key not in DEMO_SAMPLES:
        raise HTTPException(status_code=404, detail="Preview sample not found.")
    q, _ = DEMO_SAMPLES[key]
    return _build_preview_evaluation(key, q)


@router.post("/evaluate", response_model=EvaluationResponseOut)
def preview_evaluate(req: EvaluateQueryRequest) -> EvaluationResponseOut:
    """Run real Python math ranking on a demo sample without requiring Supabase."""
    _ensure_demo_enabled()
    cleaned = req.query_text.strip()
    if not cleaned:
        raise HTTPException(status_code=422, detail="Query text cannot be empty.")
    key, _ = pick_demo_sample_for_query(cleaned)
    return _build_preview_evaluation(key, cleaned, priority_mode=req.priority_mode)


@router.post("/evaluate/{sample_uid}/recalculate", response_model=MathematicalRankingResult)
def preview_recalculate(sample_uid: str, req: RecalculateRequest) -> MathematicalRankingResult:
    """Recalculate preview weights in real time via Python math engine."""
    _ensure_demo_enabled()
    key = sample_uid.replace("preview_", "")
    if key not in DEMO_SAMPLES:
        key = "programming"
    res = _build_preview_evaluation(
        key,
        DEMO_SAMPLES[key][0],
        priority_mode=req.priority_mode,
        custom_weights=req.custom_weights,
        complexity_enabled=req.complexity_adjustment_enabled,
    )
    return res.ranking


@router.get("/scoring-configs")
def preview_scoring_configs():
    """Return initial scoring weight presets."""
    _ensure_demo_enabled()
    return INITIAL_SCORING_CONFIGS
