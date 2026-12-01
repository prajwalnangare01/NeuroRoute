"""Step 4 tests: Evaluation orchestration, Demo Mode, recalculation, history, analytics, and HTTP error mappings."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import pytest

from app.config import get_settings
from app.database.seed import INITIAL_MODEL_CATALOGUE, INITIAL_SCORING_CONFIGS
from app.database.session import get_db, reset_engine
from app.gemini_service import (
    GeminiConfigError,
    GeminiEvaluationResult,
    GeminiMalformedResponseError,
    GeminiQuotaError,
    GeminiTimeoutError,
)
from app.gemini_service.schemas import (
    CostRange,
    GeminiEvaluationPayload,
    LatencyRange,
    ModelPredictionItem,
    QueryAnalysisResult,
    SuitabilityRange,
)
from app.main import create_app
from app.model_registry.schemas import ModelCatalogueOut, ReferencePricingOut


def _mock_catalogue() -> list[ModelCatalogueOut]:
    items = []
    for idx, m in enumerate(INITIAL_MODEL_CATALOGUE, start=1):
        has_p = m["input_cost_per_1m_usd"] is not None and m["output_cost_per_1m_usd"] is not None
        items.append(
            ModelCatalogueOut(
                id=idx,
                model_id=m["model_id"],
                display_name=m["display_name"],
                provider_name=m["provider_name"],
                family=m["family"],
                context_window=m["context_window"],
                max_output_tokens=m["max_output_tokens"],
                supported_modalities=m["supported_modalities"],
                capabilities=m["capabilities"],
                reference_pricing=ReferencePricingOut(
                    input_cost_per_1m_usd=m["input_cost_per_1m_usd"],
                    output_cost_per_1m_usd=m["output_cost_per_1m_usd"],
                    pricing_source=m["pricing_source"],
                    pricing_updated_at=m["pricing_updated_at"],
                    pricing_available=has_p,
                ),
                reference_notes=m["reference_notes"],
                is_enabled=True,
            )
        )
    return items


@pytest.fixture()
def api_client(monkeypatch: pytest.MonkeyPatch):
    """FastAPI TestClient with mocked DB session (zero external DB dependencies)."""
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("DEMO_MODE_ENABLED", "true")
    get_settings.cache_clear()
    reset_engine()
    app = create_app()

    mock_db = MagicMock()
    # Ensure idempotency check & scoring config lookup return None cleanly by default
    mock_db.query.return_value.options.return_value.filter.return_value.first.return_value = None
    mock_db.query.return_value.filter.return_value.first.return_value = None

    def _assign_timestamps(obj):
        if not getattr(obj, "created_at", None):
            obj.created_at = datetime.now(timezone.utc)
        if not getattr(obj, "id", None):
            obj.id = 1
        if not hasattr(obj, "predictions") or obj.predictions is None:
            obj.predictions = []
        if not hasattr(obj, "route_steps") or obj.route_steps is None:
            obj.route_steps = []

    mock_db.add.side_effect = _assign_timestamps

    app.dependency_overrides[get_db] = lambda: mock_db
    with TestClient(app) as tc:
        yield tc, mock_db

    app.dependency_overrides.clear()
    reset_engine()
    get_settings.cache_clear()


def test_evaluate_rejects_empty_query_422(api_client):
    tc, _ = api_client
    resp = tc.post("/api/evaluate", json={"query_text": "   ", "use_demo_sample": True})
    assert resp.status_code == 422


def test_evaluate_demo_sample_end_to_end(api_client):
    """Demo sample runs real mathematical ranking, produces 5 route steps, and marks is_sample_data=True."""
    tc, _ = api_client
    with patch("app.evaluation_engine.service.list_catalogue_models", return_value=_mock_catalogue()):
        resp = tc.post(
            "/api/evaluate",
            json={
                "query_text": "Write a Java program to find the longest palindromic substring.",
                "priority_mode": "fastest_response",
                "use_demo_sample": True,
            },
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_sample_data"] is True
    assert data["analyzer_source"] == "demo_sample"
    assert "SAMPLE DEMO DATA" in data["estimate_disclaimer"]
    assert data["query_analysis"]["category"] == "programming"
    assert len(data["route_steps"]) == 5
    assert [s["step_key"] for s in data["route_steps"]] == [
        "user_query",
        "gemini_analysis",
        "mathematical_engine",
        "model_ranking",
        "recommendation",
    ]
    assert data["ranking"]["recommended_model_id"] == "gemini-2.5-flash"
    assert data["route_steps"][-1]["details"]["external_model_executed"] is False


def test_evaluate_demo_mode_disabled_rejected(api_client, monkeypatch: pytest.MonkeyPatch):
    tc, _ = api_client
    monkeypatch.setenv("DEMO_MODE_ENABLED", "false")
    get_settings.cache_clear()

    with patch("app.evaluation_engine.service.list_catalogue_models", return_value=_mock_catalogue()):
        resp = tc.post(
            "/api/evaluate",
            json={"query_text": "What is recursion?", "use_demo_sample": True},
        )
    assert resp.status_code == 422
    assert "Demo Mode is disabled" in resp.json()["detail"]


def test_evaluate_live_gemini_error_mappings(api_client):
    """Verify missing key (400), quota (429), timeout (504), and malformed JSON (502)."""
    tc, _ = api_client
    with patch("app.evaluation_engine.service.list_catalogue_models", return_value=_mock_catalogue()):
        with patch(
            "app.evaluation_engine.service.evaluate_query_with_gemini",
            side_effect=GeminiConfigError("GEMINI_API_KEY missing"),
        ):
            assert tc.post("/api/evaluate", json={"query_text": "Hello"}).status_code == 400

        with patch(
            "app.evaluation_engine.service.evaluate_query_with_gemini",
            side_effect=GeminiQuotaError("Quota exhausted"),
        ):
            assert tc.post("/api/evaluate", json={"query_text": "Hello"}).status_code == 429

        with patch(
            "app.evaluation_engine.service.evaluate_query_with_gemini",
            side_effect=GeminiTimeoutError("Timed out"),
        ):
            assert tc.post("/api/evaluate", json={"query_text": "Hello"}).status_code == 504

        with patch(
            "app.evaluation_engine.service.evaluate_query_with_gemini",
            side_effect=GeminiMalformedResponseError("Bad JSON"),
        ):
            assert tc.post("/api/evaluate", json={"query_text": "Hello"}).status_code == 502


def test_evaluate_live_gemini_success(api_client):
    """Live Gemini result is flagged is_sample_data=False and records Gemini telemetry."""
    tc, _ = api_client
    mock_result = GeminiEvaluationResult(
        payload=GeminiEvaluationPayload(
            query_analysis=QueryAnalysisResult(
                category="mathematics",
                subcategory="calculus",
                difficulty="medium",
                complexity_score=0.55,
                required_capabilities=["mathematical_reasoning"],
            ),
            model_predictions=[
                ModelPredictionItem(
                    model_id="gemini-2.5-pro",
                    provider="Google",
                    suitability_range=SuitabilityRange(min=93, max=97),
                    predicted_latency_seconds=LatencyRange(min=2.0, max=3.5),
                    estimated_cost=CostRange(min=0.003, max=0.007),
                    reason="Strong calculus accuracy.",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="gemini-2.5-flash",
                    provider="Google",
                    suitability_range=SuitabilityRange(min=72, max=78),
                    predicted_latency_seconds=LatencyRange(min=0.9, max=1.7),
                    estimated_cost=CostRange(min=0.0003, max=0.0007),
                    reason="Fast math solver.",
                    confidence="high",
                ),
            ],
        ),
        analyzer_model="gemini-2.5-flash",
        gemini_latency_ms=612.4,
        input_tokens=380,
        output_tokens=190,
        unsupported_model_ids=["legacy-model-x"],
        raw_json={"query_analysis": {"input_modality": "text", "expected_output_type": "proof"}},
    )

    with patch("app.evaluation_engine.service.list_catalogue_models", return_value=_mock_catalogue()):
        with patch(
            "app.evaluation_engine.service.evaluate_query_with_gemini",
            return_value=mock_result,
        ):
            resp = tc.post(
                "/api/evaluate",
                json={"query_text": "Integrate x * e^x dx", "priority_mode": "best_quality"},
            )

    assert resp.status_code == 200
    data = resp.json()
    assert data["is_sample_data"] is False
    assert data["analyzer_source"] == "gemini"
    assert data["gemini_latency_ms"] == pytest.approx(612.4)
    assert data["gemini_input_tokens"] == 380
    assert data["unsupported_model_ids_filtered"] == ["legacy-model-x"]
    assert data["ranking"]["recommended_model_id"] == "gemini-2.5-pro"


def test_recalculate_and_history_endpoints(api_client):
    """Recalculating with custom weights updates ranking without calling Gemini."""
    tc, mock_db = api_client
    stored_eval = SimpleNamespace(
        id=10,
        evaluation_uid="eval_abc123",
        query_text="Write Java binary search",
        priority_mode="best_overall",
        analyzer_source="demo_sample",
        analyzer_model="demo_sample:programming",
        is_sample_data=True,
        category="programming",
        subcategory="algorithms",
        difficulty="medium",
        complexity_score=0.5,
        required_capabilities=["code_generation"],
        reasoning_requirements="algorithmic",
        confidence_or_uncertainty="Demo sample",
        gemini_latency_ms=None,
        gemini_input_tokens=None,
        gemini_output_tokens=None,
        raw_gemini_json={"query_analysis": {"input_modality": "text", "expected_output_type": "code"}},
        recommended_model_id="gemini-2.5-flash",
        recommended_score=86.0,
        recommendation_reason="Sample reason",
        created_at=datetime.now(timezone.utc),
        predictions=[
            SimpleNamespace(
                model_id="gemini-2.5-flash",
                provider_name="Google",
                suitability_min=80.0,
                suitability_max=84.0,
                predicted_latency_min_s=0.8,
                predicted_latency_max_s=1.2,
                estimated_cost_min=0.0002,
                estimated_cost_max=0.0004,
                currency="USD",
                prediction_reason="Fast",
                prediction_confidence="high",
                is_compatible=True,
                missing_fields=[],
                normalized_suitability=82.0,
                normalized_latency=100.0,
                normalized_cost=100.0,
                weights_used={"suitability": 0.5, "latency": 0.25, "cost": 0.25},
                weighted_contributions={"suitability": 41.0, "latency": 25.0, "cost": 25.0},
                final_score=91.0,
                rank=1,
            ),
            SimpleNamespace(
                model_id="gemini-2.5-pro",
                provider_name="Google",
                suitability_min=94.0,
                suitability_max=98.0,
                predicted_latency_min_s=3.0,
                predicted_latency_max_s=5.0,
                estimated_cost_min=0.005,
                estimated_cost_max=0.010,
                currency="USD",
                prediction_reason="Accurate",
                prediction_confidence="high",
                is_compatible=True,
                missing_fields=[],
                normalized_suitability=96.0,
                normalized_latency=25.0,
                normalized_cost=4.0,
                weights_used={"suitability": 0.5, "latency": 0.25, "cost": 0.25},
                weighted_contributions={"suitability": 48.0, "latency": 6.25, "cost": 1.0},
                final_score=55.25,
                rank=2,
            ),
        ],
        route_steps=[],
    )
    mock_db.query.return_value.options.return_value.filter.return_value.first.return_value = stored_eval

    with patch("app.evaluation_engine.service.list_catalogue_models", return_value=_mock_catalogue()):
        recalc_resp = tc.post(
            "/api/evaluate/eval_abc123/recalculate",
            json={
                "priority_mode": "best_quality",
                "custom_weights": {"suitability": 0.90, "latency": 0.05, "cost": 0.05},
                "complexity_adjustment_enabled": False,
            },
        )
        detail_resp = tc.get("/api/history/eval_abc123")

    assert recalc_resp.status_code == 200
    assert recalc_resp.json()["recommended_model_id"] == "gemini-2.5-pro"
    assert detail_resp.status_code == 200
    assert detail_resp.json()["evaluation_uid"] == "eval_abc123"


def test_overview_analytics_empty_honest_zeros(api_client):
    """Overview endpoint returns honest 0 counts and null latency when no live evaluations exist."""
    tc, mock_db = api_client
    mock_db.query.return_value.order_by.return_value.all.return_value = []
    mock_db.query.return_value.scalar.return_value = len(INITIAL_MODEL_CATALOGUE)
    mock_db.query.return_value.filter.return_value.scalar.return_value = len(INITIAL_MODEL_CATALOGUE)

    resp = tc.get("/api/analytics/overview")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_evaluations"] == 0
    assert data["live_evaluations"] == 0
    assert data["avg_gemini_latency_ms"] is None
    assert data["catalogue_total_models"] == len(INITIAL_MODEL_CATALOGUE)
