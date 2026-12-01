"""Orchestration service connecting Gemini evaluation, mathematical ranking, and Supabase persistence."""

from collections import Counter
import time
from typing import Dict, List, Optional
import uuid

import httpx
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.database.models import (
    EvaluationRouteStep,
    ModelCatalogueEntry,
    ModelPrediction,
    QueryEvaluation,
    ScoringConfig,
)
from app.evaluation_engine.demo_samples import DEMO_SAMPLES, pick_demo_sample_for_query
from app.evaluation_engine.schemas import (
    DistributionItem,
    EvaluateQueryRequest,
    EvaluationResponseOut,
    EvaluationSummaryOut,
    HistoryListOut,
    OverviewAnalyticsOut,
    RecalculateRequest,
    RouteStepOut,
)
from app.gemini_service import evaluate_query_with_gemini
from app.gemini_service.schemas import (
    CostRange,
    GeminiEvaluationPayload,
    LatencyRange,
    ModelPredictionItem,
    QueryAnalysisResult,
    SuitabilityRange,
)
from app.model_registry.service import list_catalogue_models
from app.scoring_engine import MathematicalRankingResult, ScoringWeights, rank_candidate_models
from app.scoring_engine.schemas import RankedModelBreakdown

LIVE_DISCLAIMER = (
    "Suitability, latency, and cost ranges are Gemini predictions, not guaranteed or live-executed measurements."
)
DEMO_DISCLAIMER = (
    "SAMPLE DEMO DATA — Pre-recorded predictions for zero-quota exploration, ranked live by NeuroRoute's math engine."
)


def _load_scoring_weights(db: Session, priority_mode: str) -> tuple[Optional[ScoringWeights], bool]:
    row = db.query(ScoringConfig).filter(ScoringConfig.priority_name == priority_mode).first()
    if row is None:
        return None, True
    weights = ScoringWeights(
        suitability=row.weight_suitability,
        latency=row.weight_latency,
        cost=row.weight_cost,
    )
    return weights, row.complexity_adjustment_enabled


def _to_evaluation_response(
    record: QueryEvaluation,
    ranking: MathematicalRankingResult,
    unsupported_filtered: Optional[List[str]] = None,
    steps_override: Optional[List[EvaluationRouteStep]] = None,
) -> EvaluationResponseOut:
    query_analysis = QueryAnalysisResult(
        category=record.category,
        subcategory=record.subcategory,
        difficulty=record.difficulty,
        complexity_score=record.complexity_score,
        required_capabilities=list(record.required_capabilities or []),
        reasoning_requirements=record.reasoning_requirements or "standard",
        input_modality=record.raw_gemini_json.get("query_analysis", {}).get("input_modality", "text"),
        expected_output_type=record.raw_gemini_json.get("query_analysis", {}).get(
            "expected_output_type", "text"
        ),
        confidence_or_uncertainty=record.confidence_or_uncertainty
        or "Predictions are estimates, not live measurements.",
    )
    raw_steps = steps_override if steps_override is not None else list(record.route_steps)
    steps = [
        RouteStepOut(
            step_order=s.step_order,
            step_key=s.step_key,
            step_label=s.step_label,
            status=s.status,
            duration_ms=s.duration_ms,
            details=dict(s.details or {}),
        )
        for s in sorted(raw_steps, key=lambda x: x.step_order)
    ]
    return EvaluationResponseOut(
        evaluation_uid=record.evaluation_uid,
        query_text=record.query_text,
        priority_mode=record.priority_mode,
        analyzer_source=record.analyzer_source,
        analyzer_model=record.analyzer_model,
        is_sample_data=record.is_sample_data,
        estimate_disclaimer=DEMO_DISCLAIMER if record.is_sample_data else LIVE_DISCLAIMER,
        gemini_latency_ms=record.gemini_latency_ms,
        gemini_input_tokens=record.gemini_input_tokens,
        gemini_output_tokens=record.gemini_output_tokens,
        unsupported_model_ids_filtered=unsupported_filtered or [],
        query_analysis=query_analysis,
        ranking=ranking,
        route_steps=steps,
        created_at=record.created_at,
    )


def _ranking_from_persisted_record(
    db: Session,
    record: QueryEvaluation,
) -> MathematicalRankingResult:
    """Reconstruct MathematicalRankingResult from stored DB prediction rows."""
    base_weights, complexity_enabled = _load_scoring_weights(db, record.priority_mode)
    if base_weights is None:
        base_weights = ScoringWeights(suitability=0.50, latency=0.25, cost=0.25)

    catalogue = list_catalogue_models(db)
    by_id = {m.model_id: m for m in catalogue}

    # Reconstruct adjusted weights from stored predictions if available
    first_weights = next(
        (p.weights_used for p in record.predictions if p.weights_used), None
    )
    if first_weights and {"suitability", "latency", "cost"}.issubset(first_weights.keys()):
        adjusted_weights = ScoringWeights(**first_weights)
    else:
        adjusted_weights = base_weights

    ranked: List[RankedModelBreakdown] = []
    for p in record.predictions:
        cat = by_id.get(p.model_id)
        ranked.append(
            RankedModelBreakdown(
                model_id=p.model_id,
                display_name=cat.display_name if cat else p.model_id,
                provider_name=p.provider_name,
                is_compatible=p.is_compatible,
                compatibility_reason=(
                    "Compatible with query requirements."
                    if p.is_compatible
                    else "Incompatible with query requirements."
                ),
                matched_capabilities=list(record.required_capabilities or []) if p.is_compatible else [],
                missing_capabilities=[] if p.is_compatible else list(record.required_capabilities or []),
                suitability_min=p.suitability_min,
                suitability_max=p.suitability_max,
                predicted_latency_min_s=p.predicted_latency_min_s,
                predicted_latency_max_s=p.predicted_latency_max_s,
                estimated_cost_min=p.estimated_cost_min,
                estimated_cost_max=p.estimated_cost_max,
                currency=p.currency,
                prediction_reason=p.prediction_reason or "",
                prediction_confidence=p.prediction_confidence or "medium",
                missing_fields=list(p.missing_fields or []),
                normalized_suitability=p.normalized_suitability,
                normalized_latency=p.normalized_latency,
                normalized_cost=p.normalized_cost,
                effective_weights=dict(p.weights_used or {}),
                weighted_contributions=dict(p.weighted_contributions or {}),
                final_score=p.final_score,
                rank=p.rank,
            )
        )

    return MathematicalRankingResult(
        priority_mode=record.priority_mode,
        complexity_score=record.complexity_score,
        base_weights=base_weights,
        adjusted_weights=adjusted_weights,
        complexity_adjustment_applied=complexity_enabled,
        formula_summary=(
            f"Final Score = ({adjusted_weights.suitability:.2f} x Suitability) + "
            f"({adjusted_weights.latency:.2f} x Latency) + "
            f"({adjusted_weights.cost:.2f} x Cost)"
        ),
        recommended_model_id=record.recommended_model_id,
        recommended_score=record.recommended_score,
        selection_reason=record.recommendation_reason or "",
        tie_breaker_applied=False,
        ranked_models=ranked,
    )


def run_query_evaluation(
    db: Session,
    req: EvaluateQueryRequest,
    http_client: Optional[httpx.Client] = None,
) -> EvaluationResponseOut:
    """Evaluate a query with Gemini (or Demo Sample), rank mathematically, and persist."""
    settings = get_settings()
    cleaned_query = req.query_text.strip()
    if not cleaned_query:
        raise ValueError("Query text cannot be empty.")

    if req.idempotency_key:
        existing = (
            db.query(QueryEvaluation)
            .options(joinedload(QueryEvaluation.predictions), joinedload(QueryEvaluation.route_steps))
            .filter(QueryEvaluation.idempotency_key == req.idempotency_key)
            .first()
        )
        if existing is not None:
            return _to_evaluation_response(existing, _ranking_from_persisted_record(db, existing))

    t0 = time.perf_counter()
    catalogue = list_catalogue_models(db, only_enabled=True)
    if not catalogue:
        raise ValueError("No enabled models exist in the Model Catalogue.")
    step1_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    unsupported_filtered: List[str] = []
    if req.use_demo_sample:
        if not settings.demo_mode_enabled:
            raise ValueError("Demo Mode is disabled on the backend.")
        sample_key, payload = pick_demo_sample_for_query(cleaned_query)
        analyzer_source = "demo_sample"
        analyzer_model = f"demo_sample:{sample_key}"
        is_sample_data = True
        gemini_latency_ms = None
        gemini_in_tokens = None
        gemini_out_tokens = None
        raw_json = payload.model_dump()
    else:
        gem_res = evaluate_query_with_gemini(
            query_text=cleaned_query,
            catalogue_models=catalogue,
            document_excerpt=req.document_excerpt,
            http_client=http_client,
        )
        payload = gem_res.payload
        analyzer_source = "gemini"
        analyzer_model = gem_res.analyzer_model
        is_sample_data = False
        gemini_latency_ms = gem_res.gemini_latency_ms
        gemini_in_tokens = gem_res.input_tokens
        gemini_out_tokens = gem_res.output_tokens
        unsupported_filtered = gem_res.unsupported_model_ids
        raw_json = gem_res.raw_json

    math_t0 = time.perf_counter()
    base_weights, complexity_enabled = _load_scoring_weights(db, req.priority_mode)
    ranking = rank_candidate_models(
        evaluation=payload,
        catalogue_models=catalogue,
        priority_mode=req.priority_mode,
        custom_weights=base_weights,
        complexity_adjustment_enabled=complexity_enabled,
    )
    math_ms = round((time.perf_counter() - math_t0) * 1000.0, 2)

    eval_uid = f"eval_{uuid.uuid4().hex[:12]}"
    qa = payload.query_analysis
    record = QueryEvaluation(
        evaluation_uid=eval_uid,
        idempotency_key=req.idempotency_key,
        query_text=cleaned_query,
        priority_mode=req.priority_mode,
        analyzer_source=analyzer_source,
        analyzer_model=analyzer_model,
        is_sample_data=is_sample_data,
        category=qa.category,
        subcategory=qa.subcategory,
        difficulty=qa.difficulty,
        complexity_score=qa.complexity_score,
        required_capabilities=qa.required_capabilities,
        reasoning_requirements=qa.reasoning_requirements,
        confidence_or_uncertainty=qa.confidence_or_uncertainty,
        gemini_latency_ms=gemini_latency_ms,
        gemini_input_tokens=gemini_in_tokens,
        gemini_output_tokens=gemini_out_tokens,
        raw_gemini_json=raw_json,
        recommended_model_id=ranking.recommended_model_id,
        recommended_score=ranking.recommended_score,
        recommendation_reason=ranking.selection_reason,
    )
    db.add(record)
    db.flush()

    for item in ranking.ranked_models:
        db.add(
            ModelPrediction(
                query_evaluation_id=record.id,
                model_id=item.model_id,
                provider_name=item.provider_name,
                suitability_min=item.suitability_min,
                suitability_max=item.suitability_max,
                predicted_latency_min_s=item.predicted_latency_min_s,
                predicted_latency_max_s=item.predicted_latency_max_s,
                estimated_cost_min=item.estimated_cost_min,
                estimated_cost_max=item.estimated_cost_max,
                currency=item.currency,
                prediction_reason=item.prediction_reason,
                prediction_confidence=item.prediction_confidence,
                is_compatible=item.is_compatible,
                missing_fields=item.missing_fields,
                normalized_suitability=item.normalized_suitability,
                normalized_latency=item.normalized_latency,
                normalized_cost=item.normalized_cost,
                weights_used=item.effective_weights,
                weighted_contributions=item.weighted_contributions,
                final_score=item.final_score,
                rank=item.rank,
            )
        )

    steps = [
        EvaluationRouteStep(
            query_evaluation_id=record.id,
            step_order=1,
            step_key="user_query",
            step_label="User Query & Catalogue Load",
            status="completed",
            duration_ms=step1_ms,
            details={
                "query_length_chars": len(cleaned_query),
                "catalogue_models_loaded": len(catalogue),
                "priority_mode": req.priority_mode,
            },
        ),
        EvaluationRouteStep(
            query_evaluation_id=record.id,
            step_order=2,
            step_key="gemini_analysis",
            step_label="Gemini Structured Evaluation" if not is_sample_data else "Demo Sample Evaluation",
            status="completed",
            duration_ms=gemini_latency_ms,
            details={
                "analyzer_source": analyzer_source,
                "analyzer_model": analyzer_model,
                "category": qa.category,
                "difficulty": qa.difficulty,
                "complexity_score": qa.complexity_score,
                "predictions_received": len(payload.model_predictions),
                "unsupported_filtered": unsupported_filtered,
            },
        ),
        EvaluationRouteStep(
            query_evaluation_id=record.id,
            step_order=3,
            step_key="mathematical_engine",
            step_label="Mathematical Normalization & Weighting",
            status="completed",
            duration_ms=math_ms,
            details={
                "formula": ranking.formula_summary,
                "base_weights": ranking.base_weights.model_dump(),
                "adjusted_weights": ranking.adjusted_weights.model_dump(),
                "complexity_adjustment_applied": ranking.complexity_adjustment_applied,
            },
        ),
        EvaluationRouteStep(
            query_evaluation_id=record.id,
            step_order=4,
            step_key="model_ranking",
            step_label="Deterministic Model Ranking",
            status="completed",
            duration_ms=0.1,
            details={
                "eligible_models": sum(1 for r in ranking.ranked_models if r.is_compatible),
                "ineligible_models": sum(1 for r in ranking.ranked_models if not r.is_compatible),
                "tie_breaker_applied": ranking.tie_breaker_applied,
            },
        ),
        EvaluationRouteStep(
            query_evaluation_id=record.id,
            step_order=5,
            step_key="recommendation",
            step_label="Final Model Recommendation",
            status="completed",
            duration_ms=0.0,
            details={
                "recommended_model_id": ranking.recommended_model_id,
                "recommended_score": ranking.recommended_score,
                "external_model_executed": False,
                "note": "Recommendation only; no external LLM APIs were called.",
            },
        ),
    ]
    for st in steps:
        db.add(st)

    db.commit()
    db.refresh(record)
    return _to_evaluation_response(
        record,
        ranking,
        unsupported_filtered=unsupported_filtered,
        steps_override=steps,
    )


def recalculate_evaluation_scores(
    db: Session,
    evaluation_uid: str,
    req: RecalculateRequest,
) -> MathematicalRankingResult:
    """Re-run the mathematical engine on a stored evaluation with new weights or priority."""
    record = (
        db.query(QueryEvaluation)
        .options(joinedload(QueryEvaluation.predictions))
        .filter(QueryEvaluation.evaluation_uid == evaluation_uid)
        .first()
    )
    if record is None:
        raise ValueError(f"Evaluation '{evaluation_uid}' not found.")

    catalogue = list_catalogue_models(db)
    preds: List[ModelPredictionItem] = []
    for p in record.predictions:
        preds.append(
            ModelPredictionItem(
                model_id=p.model_id,
                provider=p.provider_name,
                suitability_range=(
                    SuitabilityRange(min=p.suitability_min, max=p.suitability_max)
                    if p.suitability_min is not None and p.suitability_max is not None
                    else None
                ),
                predicted_latency_seconds=(
                    LatencyRange(min=p.predicted_latency_min_s, max=p.predicted_latency_max_s)
                    if p.predicted_latency_min_s is not None and p.predicted_latency_max_s is not None
                    else None
                ),
                estimated_cost=(
                    CostRange(min=p.estimated_cost_min, max=p.estimated_cost_max, currency=p.currency)
                    if p.estimated_cost_min is not None and p.estimated_cost_max is not None
                    else None
                ),
                reason=p.prediction_reason or "Stored prediction",
                confidence=p.prediction_confidence or "medium",
            )
        )

    payload = GeminiEvaluationPayload(
        query_analysis=QueryAnalysisResult(
            category=record.category,
            subcategory=record.subcategory,
            difficulty=record.difficulty,
            complexity_score=record.complexity_score,
            required_capabilities=list(record.required_capabilities or ["general_knowledge"]),
            reasoning_requirements=record.reasoning_requirements or "standard",
            input_modality=record.raw_gemini_json.get("query_analysis", {}).get("input_modality", "text"),
            expected_output_type=record.raw_gemini_json.get("query_analysis", {}).get(
                "expected_output_type", "text"
            ),
        ),
        model_predictions=preds,
    )

    base_weights = req.custom_weights
    if base_weights is None:
        base_weights, _ = _load_scoring_weights(db, req.priority_mode)

    return rank_candidate_models(
        evaluation=payload,
        catalogue_models=catalogue,
        priority_mode=req.priority_mode,
        custom_weights=base_weights,
        complexity_adjustment_enabled=req.complexity_adjustment_enabled,
    )


def list_evaluation_history(
    db: Session,
    search: Optional[str] = None,
    category: Optional[str] = None,
    difficulty: Optional[str] = None,
    data_type: str = "all",
    limit: int = 50,
    offset: int = 0,
) -> HistoryListOut:
    """List persisted query evaluations with optional filtering."""
    query = db.query(QueryEvaluation)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.filter(QueryEvaluation.query_text.ilike(pattern))
    if category and category != "all":
        query = query.filter(QueryEvaluation.category == category)
    if difficulty and difficulty != "all":
        query = query.filter(QueryEvaluation.difficulty == difficulty.lower())
    if data_type == "live":
        query = query.filter(QueryEvaluation.is_sample_data.is_(False))
    elif data_type == "sample":
        query = query.filter(QueryEvaluation.is_sample_data.is_(True))

    total = query.count()
    rows = (
        query.order_by(QueryEvaluation.created_at.desc(), QueryEvaluation.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    items = [
        EvaluationSummaryOut(
            evaluation_uid=r.evaluation_uid,
            query_text=r.query_text,
            category=r.category,
            subcategory=r.subcategory,
            difficulty=r.difficulty,
            complexity_score=r.complexity_score,
            priority_mode=r.priority_mode,
            analyzer_source=r.analyzer_source,
            is_sample_data=r.is_sample_data,
            recommended_model_id=r.recommended_model_id,
            recommended_score=r.recommended_score,
            gemini_latency_ms=r.gemini_latency_ms,
            created_at=r.created_at,
        )
        for r in rows
    ]
    return HistoryListOut(total=total, items=items)


def get_evaluation_detail(db: Session, evaluation_uid: str) -> EvaluationResponseOut:
    """Fetch complete stored evaluation, ranking breakdown, and 5-stage route trace."""
    record = (
        db.query(QueryEvaluation)
        .options(joinedload(QueryEvaluation.predictions), joinedload(QueryEvaluation.route_steps))
        .filter(QueryEvaluation.evaluation_uid == evaluation_uid)
        .first()
    )
    if record is None:
        raise ValueError(f"Evaluation '{evaluation_uid}' not found.")
    ranking = _ranking_from_persisted_record(db, record)
    return _to_evaluation_response(record, ranking)


def get_overview_analytics(db: Session) -> OverviewAnalyticsOut:
    """Compute real database metrics for Overview Dashboard (never hardcoded)."""
    all_rows = db.query(QueryEvaluation).order_by(QueryEvaluation.created_at.desc()).all()
    total = len(all_rows)
    live_rows = [r for r in all_rows if not r.is_sample_data]
    sample_rows = [r for r in all_rows if r.is_sample_data]

    live_latencies = [r.gemini_latency_ms for r in live_rows if r.gemini_latency_ms is not None]
    avg_lat = round(sum(live_latencies) / len(live_latencies), 2) if live_latencies else None

    cat_counts = Counter(r.category for r in all_rows)
    model_counts = Counter(r.recommended_model_id for r in all_rows if r.recommended_model_id)
    diff_counts = Counter(r.difficulty for r in all_rows)

    cat_total = db.query(func.count(ModelCatalogueEntry.id)).scalar() or 0
    cat_enabled = (
        db.query(func.count(ModelCatalogueEntry.id))
        .filter(ModelCatalogueEntry.is_enabled.is_(True))
        .scalar()
        or 0
    )

    recent = [
        EvaluationSummaryOut(
            evaluation_uid=r.evaluation_uid,
            query_text=r.query_text,
            category=r.category,
            subcategory=r.subcategory,
            difficulty=r.difficulty,
            complexity_score=r.complexity_score,
            priority_mode=r.priority_mode,
            analyzer_source=r.analyzer_source,
            is_sample_data=r.is_sample_data,
            recommended_model_id=r.recommended_model_id,
            recommended_score=r.recommended_score,
            gemini_latency_ms=r.gemini_latency_ms,
            created_at=r.created_at,
        )
        for r in all_rows[:10]
    ]

    return OverviewAnalyticsOut(
        total_evaluations=total,
        live_evaluations=len(live_rows),
        sample_evaluations=len(sample_rows),
        avg_gemini_latency_ms=avg_lat,
        catalogue_total_models=int(cat_total),
        catalogue_enabled_models=int(cat_enabled),
        category_distribution=[
            DistributionItem(label=k, count=v) for k, v in cat_counts.most_common()
        ],
        recommended_model_distribution=[
            DistributionItem(label=k, count=v) for k, v in model_counts.most_common()
        ],
        difficulty_distribution=[
            DistributionItem(label=k, count=v) for k, v in diff_counts.most_common()
        ],
        recent_evaluations=recent,
    )


def seed_demo_evaluations(db: Session) -> List[EvaluationResponseOut]:
    """Idempotently populate clearly-labelled sample evaluations for zero-quota exploration."""
    created: List[EvaluationResponseOut] = []
    for key, (sample_query, _) in DEMO_SAMPLES.items():
        idem_key = f"demo_seed_{key}"
        res = run_query_evaluation(
            db=db,
            req=EvaluateQueryRequest(
                query_text=sample_query,
                priority_mode="best_overall",
                use_demo_sample=True,
                idempotency_key=idem_key,
            ),
        )
        created.append(res)
    return created
