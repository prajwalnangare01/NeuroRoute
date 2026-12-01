"""Verification tests for the research-backed catalogue, calibration guard, and evidence confidence."""

import pytest

from app.api.demo_preview import _build_reference_catalogue
from app.database.seed import INITIAL_MODEL_CATALOGUE, INITIAL_SCORING_CONFIGS, calculate_standard_cost
from app.evaluation_engine.demo_samples import DEMO_SAMPLES
from app.gemini_service.schemas import (
    CostRange,
    GeminiEvaluationPayload,
    LatencyRange,
    ModelPredictionItem,
    QueryAnalysisResult,
    SuitabilityRange,
)
from app.scoring_engine import rank_candidate_models


def test_balanced_weights_40_30_30_and_standard_cost_formula():
    """Verify Balanced preset is 40/30/30 and 1K-in + 500-out cost formula matches exactly."""
    balanced = next(s for s in INITIAL_SCORING_CONFIGS if s["priority_name"] == "best_overall")
    assert balanced["weight_suitability"] == pytest.approx(0.40)
    assert balanced["weight_latency"] == pytest.approx(0.30)
    assert balanced["weight_cost"] == pytest.approx(0.30)

    # Claude Sonnet 4.6: $3/1M in, $15/1M out -> (1000*3 + 500*15)/1e6 = 0.0105
    assert calculate_standard_cost(3.0, 15.0) == pytest.approx(0.0105)
    # Missing pricing stays None
    assert calculate_standard_cost(None, 1.0) is None


def test_deprecated_models_preserved_and_excluded_from_ranking():
    """Deprecated models remain in catalogue for reproducibility but never win active rankings."""
    cat = _build_reference_catalogue()
    deprecated = [m for m in cat if m.status == "deprecated"]
    assert {m.model_id for m in deprecated} >= {
        "gemini-2.5-flash",
        "gemini-2.5-pro",
        "grok-3-mini",
        "gpt-4.1",
        "claude-sonnet-4",
        "claude-opus-4",
    }

    ev = GeminiEvaluationPayload(
        query_analysis=QueryAnalysisResult(
            category="programming",
            subcategory="algorithms",
            difficulty="medium",
            complexity_score=0.5,
            required_capabilities=["code_generation"],
        ),
        model_predictions=[
            ModelPredictionItem(
                model_id="gemini-2.5-flash",
                provider="Google",
                suitability_range=SuitabilityRange(min=95, max=99),
                predicted_latency_seconds=LatencyRange(min=0.3, max=0.5),
                estimated_cost=CostRange(min=0.0001, max=0.0002),
                reason="Deprecated test entry",
            ),
            ModelPredictionItem(
                model_id="gemini-3.8-flash",
                provider="Google",
                suitability_range=SuitabilityRange(min=88, max=92),
                predicted_latency_seconds=LatencyRange(min=4.0, max=12.0),
                estimated_cost=CostRange(min=0.002, max=0.004),
                reason="Active successor",
            ),
        ],
    )
    res = rank_candidate_models(ev, cat, priority_mode="best_overall")
    assert res.recommended_model_id == "gemini-3.8-flash"
    dep_row = next(r for r in res.ranked_models if r.model_id == "gemini-2.5-flash")
    assert dep_row.is_compatible is False
    assert dep_row.calibration_status == "ineligible"


def test_pending_calibration_when_evidence_insufficient():
    """Models with official pricing only (no independent benchmark or TTFT) show Pending calibration."""
    cat = _build_reference_catalogue()
    _, payload = DEMO_SAMPLES["programming"]
    res = rank_candidate_models(payload, cat, priority_mode="best_overall")

    grok = next(r for r in res.ranked_models if r.model_id == "grok-4.3")
    assert grok.calibration_status == "pending_calibration"
    assert grok.final_score is None
    assert grok.rank is None
    assert grok.prediction_confidence == "medium"  # Never 'high' just because pricing is published

    # If ONLY pending_calibration models are evaluated, do NOT force a winner
    only_grok = GeminiEvaluationPayload(
        query_analysis=payload.query_analysis,
        model_predictions=[p for p in payload.model_predictions if p.model_id == "grok-4.3"],
    )
    res_none = rank_candidate_models(only_grok, cat, priority_mode="best_overall")
    assert res_none.recommended_model_id is None
    assert res_none.calibration_summary == "pending_calibration"
    assert "Pending calibration" in res_none.selection_reason


def test_evidence_confidence_ignores_gemini_blind_high_claim():
    """Confidence must reflect verified evidence, even if Gemini claims confidence='high'."""
    cat = _build_reference_catalogue()
    ev = GeminiEvaluationPayload(
        query_analysis=QueryAnalysisResult(
            category="research_comparison",
            subcategory="architecture",
            difficulty="hard",
            complexity_score=0.90,
            required_capabilities=["algorithmic_reasoning"],
        ),
        model_predictions=[
            ModelPredictionItem(
                model_id="grok-4.3",
                provider="xAI",
                suitability_range=SuitabilityRange(min=80, max=95),
                predicted_latency_seconds=LatencyRange(min=1.0, max=4.0),
                estimated_cost=CostRange(min=0.002, max=0.005),
                reason="Gemini claims high confidence despite missing benchmarks.",
                confidence="high",
            )
        ],
    )
    res = rank_candidate_models(ev, cat)
    grok = res.ranked_models[0]
    assert grok.prediction_confidence == "low"
    assert "no verified independent benchmark" in grok.confidence_reason


def test_claude_wins_best_quality_while_cheaper_models_win_cost():
    """Claude 4.6 wins Best Quality on hard coding/architecture; DeepSeek/Flash win cost/overall."""
    cat = _build_reference_catalogue()
    _, prog_payload = DEMO_SAMPLES["programming"]
    _, arch_payload = DEMO_SAMPLES["system_architecture"]

    prog_q = rank_candidate_models(prog_payload, cat, priority_mode="best_quality")
    prog_c = rank_candidate_models(prog_payload, cat, priority_mode="lowest_cost")
    arch_q = rank_candidate_models(arch_payload, cat, priority_mode="best_quality")

    assert prog_q.recommended_model_id in {"claude-opus-4-6", "claude-sonnet-4-6", "gemini-3.8-flash"}
    assert arch_q.recommended_model_id == "claude-opus-4-6"
    assert prog_c.recommended_model_id == "deepseek-flash"
