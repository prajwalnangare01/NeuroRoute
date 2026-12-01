"""Step 3 tests: Independent mathematical scoring, normalization, compatibility, and tie-breaking."""

import pytest

from app.gemini_service.schemas import (
    CostRange,
    GeminiEvaluationPayload,
    LatencyRange,
    ModelPredictionItem,
    QueryAnalysisResult,
    SuitabilityRange,
)
from app.model_registry.schemas import CompatibilityDetailsOut, ModelCatalogueOut, ReferencePricingOut
from app.scoring_engine import ScoringWeights, rank_candidate_models
from app.scoring_engine.normalizer import normalize_costs, normalize_latencies
from app.scoring_engine.weights import adjust_weights_for_complexity


def _catalogue() -> list[ModelCatalogueOut]:
    return [
        ModelCatalogueOut(
            id=1,
            model_id="fast-cheap-text",
            display_name="Fast Cheap Text",
            provider_name="Provider A",
            family="Fast",
            supported_modalities=["text"],
            capabilities=["general_knowledge", "code_generation", "summarization"],
            compatibility=CompatibilityDetailsOut(supports_image_in=False),
            reference_pricing=ReferencePricingOut(pricing_available=True),
            is_enabled=True,
        ),
        ModelCatalogueOut(
            id=2,
            model_id="balanced-multimodal",
            display_name="Balanced Multimodal",
            provider_name="Provider B",
            family="Balanced",
            supported_modalities=["text", "image"],
            capabilities=[
                "general_knowledge",
                "code_generation",
                "algorithmic_reasoning",
                "multimodal_image",
            ],
            compatibility=CompatibilityDetailsOut(supports_image_in=True),
            reference_pricing=ReferencePricingOut(pricing_available=True),
            is_enabled=True,
        ),
        ModelCatalogueOut(
            id=3,
            model_id="quality-flagship",
            display_name="Quality Flagship",
            provider_name="Provider C",
            family="Flagship",
            supported_modalities=["text", "image"],
            capabilities=[
                "general_knowledge",
                "code_generation",
                "algorithmic_reasoning",
                "multimodal_image",
            ],
            compatibility=CompatibilityDetailsOut(supports_image_in=True),
            reference_pricing=ReferencePricingOut(pricing_available=True),
            is_enabled=True,
        ),
    ]


def _three_model_eval(
    complexity: float = 0.5,
    modality: str = "text",
    caps: list[str] | None = None,
) -> GeminiEvaluationPayload:
    return GeminiEvaluationPayload(
        query_analysis=QueryAnalysisResult(
            category="programming",
            subcategory="algorithms",
            difficulty="medium",
            complexity_score=complexity,
            required_capabilities=caps or ["code_generation"],
            reasoning_requirements="algorithmic",
            input_modality=modality,
            expected_output_type="code",
        ),
        model_predictions=[
            ModelPredictionItem(
                model_id="fast-cheap-text",
                provider="Provider A",
                suitability_range=SuitabilityRange(min=70, max=74),  # mid = 72
                predicted_latency_seconds=LatencyRange(min=0.8, max=1.2),  # mid = 1.0s
                estimated_cost=CostRange(min=0.0005, max=0.0015),  # mid = 0.001
                reason="Very fast and low cost.",
                confidence="high",
            ),
            ModelPredictionItem(
                model_id="balanced-multimodal",
                provider="Provider B",
                suitability_range=SuitabilityRange(min=82, max=88),  # mid = 85
                predicted_latency_seconds=LatencyRange(min=1.5, max=2.5),  # mid = 2.0s
                estimated_cost=CostRange(min=0.0015, max=0.0025),  # mid = 0.002
                reason="Solid mid-tier balance.",
                confidence="high",
            ),
            ModelPredictionItem(
                model_id="quality-flagship",
                provider="Provider C",
                suitability_range=SuitabilityRange(min=94, max=98),  # mid = 96
                predicted_latency_seconds=LatencyRange(min=3.0, max=5.0),  # mid = 4.0s
                estimated_cost=CostRange(min=0.008, max=0.012),  # mid = 0.010
                reason="Highest predicted coding quality.",
                confidence="medium",
            ),
        ],
    )


def test_exact_hand_calculated_scores():
    """Verify exact normalization and 40/30/30 Balanced weighted sum against manual calculation."""
    # complexity=0.5 means complexity adjustment delta is 0 -> exact base weights (0.40, 0.30, 0.30)
    result = rank_candidate_models(
        evaluation=_three_model_eval(complexity=0.5),
        catalogue_models=_catalogue(),
        priority_mode="best_overall",  # 0.40 suit, 0.30 lat, 0.30 cost
        complexity_adjustment_enabled=True,
    )
    by_id = {m.model_id: m for m in result.ranked_models}

    # fast-cheap-text: suit=72, lat=100, cost=100 -> 0.40*72 + 0.30*100 + 0.30*100 = 88.8
    assert by_id["fast-cheap-text"].normalized_suitability == pytest.approx(72.0)
    assert by_id["fast-cheap-text"].normalized_latency == pytest.approx(100.0)
    assert by_id["fast-cheap-text"].normalized_cost == pytest.approx(100.0)
    assert by_id["fast-cheap-text"].final_score == pytest.approx(88.8)

    # balanced-multimodal: suit=85, lat=50, cost=50 -> 0.40*85 + 0.30*50 + 0.30*50 = 64.0
    assert by_id["balanced-multimodal"].final_score == pytest.approx(64.0)

    # quality-flagship: suit=96, lat=25, cost=10 -> 0.40*96 + 0.30*25 + 0.30*10 = 48.9
    assert by_id["quality-flagship"].final_score == pytest.approx(48.9)


def test_priority_changes_winning_model():
    """Same predictions must yield different winners under best_quality vs fastest_response/lowest_cost."""
    ev = _three_model_eval(complexity=0.5)
    # Give fast-cheap-text realistic moderate suitability (53) vs quality-flagship (96)
    ev.model_predictions[0].suitability_range = SuitabilityRange(min=50, max=56)
    cat = _catalogue()

    q_res = rank_candidate_models(ev, cat, priority_mode="best_quality", complexity_adjustment_enabled=False)
    f_res = rank_candidate_models(ev, cat, priority_mode="fastest_response", complexity_adjustment_enabled=False)
    c_res = rank_candidate_models(ev, cat, priority_mode="lowest_cost", complexity_adjustment_enabled=False)

    assert q_res.recommended_model_id == "quality-flagship"
    assert f_res.recommended_model_id == "fast-cheap-text"
    assert c_res.recommended_model_id == "fast-cheap-text"


def test_complexity_adjustment_preserves_sum_one():
    """High complexity increases suitability weight while keeping sum strictly 1.0."""
    base = ScoringWeights(suitability=0.50, latency=0.25, cost=0.25)
    high = adjust_weights_for_complexity(base, complexity_score=1.0, priority_mode="best_overall", enabled=True)
    low = adjust_weights_for_complexity(base, complexity_score=0.0, priority_mode="best_overall", enabled=True)

    assert high.suitability > base.suitability
    assert low.suitability < base.suitability
    assert high.suitability + high.latency + high.cost == pytest.approx(1.0)
    assert low.suitability + low.latency + low.cost == pytest.approx(1.0)


def test_incompatible_modality_model_cannot_win():
    """Text-only fast/cheap model must be disqualified on an image query."""
    ev = _three_model_eval(modality="image", caps=["multimodal_image"])
    res = rank_candidate_models(ev, _catalogue(), priority_mode="lowest_cost")

    by_id = {m.model_id: m for m in res.ranked_models}
    assert by_id["fast-cheap-text"].is_compatible is False
    assert by_id["fast-cheap-text"].final_score is None
    assert by_id["fast-cheap-text"].rank is None
    assert res.recommended_model_id == "balanced-multimodal"


def test_missing_data_never_fabricates_scores():
    """Missing cost or latency remains None and is listed in missing_fields without NaN."""
    ev = GeminiEvaluationPayload(
        query_analysis=QueryAnalysisResult(
            category="general_knowledge",
            subcategory="qa",
            difficulty="easy",
            complexity_score=0.2,
            required_capabilities=["general_knowledge"],
        ),
        model_predictions=[
            ModelPredictionItem(
                model_id="fast-cheap-text",
                provider="Provider A",
                suitability_range=SuitabilityRange(min=80, max=90),
                predicted_latency_seconds=None,
                estimated_cost=None,
                reason="Missing latency and cost predictions.",
            ),
            ModelPredictionItem(
                model_id="balanced-multimodal",
                provider="Provider B",
                suitability_range=SuitabilityRange(min=80, max=90),
                predicted_latency_seconds=LatencyRange(min=1.0, max=2.0),
                estimated_cost=CostRange(min=0.001, max=0.002),
                reason="Complete predictions.",
            ),
        ],
    )
    res = rank_candidate_models(ev, _catalogue(), priority_mode="best_overall")
    by_id = {m.model_id: m for m in res.ranked_models}

    assert by_id["fast-cheap-text"].normalized_latency is None
    assert by_id["fast-cheap-text"].normalized_cost is None
    assert "latency_or_ttft" in by_id["fast-cheap-text"].missing_fields
    assert "independent_benchmark" in by_id["fast-cheap-text"].missing_fields
    assert by_id["fast-cheap-text"].final_score == pytest.approx(85.0)


def test_zero_cost_and_equal_latency_safe():
    """Zero-cost models and tied latencies must normalize cleanly without division by zero."""
    lats = normalize_latencies([LatencyRange(min=1.0, max=2.0), LatencyRange(min=1.0, max=2.0)])
    assert lats == [100.0, 100.0]

    costs = normalize_costs([CostRange(min=0.0, max=0.0), CostRange(min=0.01, max=0.02)])
    assert costs[0] == 100.0
    assert 0.0 < costs[1] < 100.0


def test_deterministic_tie_breaker():
    """Equal final scores trigger deterministic tie-breaking and flag tie_breaker_applied."""
    ev = GeminiEvaluationPayload(
        query_analysis=QueryAnalysisResult(
            category="general_knowledge",
            subcategory="qa",
            difficulty="easy",
            complexity_score=0.5,
            required_capabilities=["general_knowledge"],
        ),
        model_predictions=[
            ModelPredictionItem(
                model_id="quality-flagship",
                provider="Provider C",
                suitability_range=SuitabilityRange(min=85, max=85),
                predicted_latency_seconds=LatencyRange(min=1.0, max=1.0),
                estimated_cost=CostRange(min=0.001, max=0.001),
                reason="Tied score model C.",
            ),
            ModelPredictionItem(
                model_id="balanced-multimodal",
                provider="Provider B",
                suitability_range=SuitabilityRange(min=85, max=85),
                predicted_latency_seconds=LatencyRange(min=1.0, max=1.0),
                estimated_cost=CostRange(min=0.001, max=0.001),
                reason="Tied score model B.",
            ),
        ],
    )
    res = rank_candidate_models(ev, _catalogue(), priority_mode="best_overall")
    assert res.tie_breaker_applied is True
    assert res.recommended_model_id == "balanced-multimodal"  # Alphabetical tie-breaker
