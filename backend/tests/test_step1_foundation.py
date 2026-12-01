"""Step 1 foundation tests: Gemini-only config, Supabase PostgreSQL enforcement, ORM metadata, seed integrity, and API routes."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.exc import OperationalError

from app.config import get_settings
from app.database.models import (
    EvaluationRouteStep,
    ModelCapability,
    ModelCatalogueEntry,
    ModelPrediction,
    QueryEvaluation,
    ScoringConfig,
)
from app.database.seed import INITIAL_MODEL_CATALOGUE, INITIAL_SCORING_CONFIGS
from app.database.session import Base, build_engine, get_db, reset_engine
from app.main import create_app


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch):
    """Create a FastAPI TestClient with empty env vars (safe degraded mode)."""
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()
    reset_engine()
    app = create_app()
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()
    reset_engine()
    get_settings.cache_clear()


def test_supabase_postgresql_only_enforcement():
    """Only PostgreSQL connection strings are accepted; empty or non-Postgres URLs are rejected."""
    with pytest.raises(RuntimeError, match="DATABASE_URL is not configured"):
        build_engine("")

    with pytest.raises(ValueError, match="Only Supabase PostgreSQL"):
        build_engine("sqlite:///./forbidden.db")


def test_orm_metadata_contains_required_tables():
    """Verify all expected Supabase PostgreSQL tables are registered on SQLAlchemy Base."""
    expected_tables = {
        "model_catalogue",
        "model_capabilities",
        "scoring_configurations",
        "query_evaluations",
        "model_predictions",
        "evaluation_route_steps",
    }
    assert expected_tables.issubset(set(Base.metadata.tables.keys()))
    assert ModelCatalogueEntry.__tablename__ == "model_catalogue"
    assert ModelCapability.__tablename__ == "model_capabilities"
    assert ScoringConfig.__tablename__ == "scoring_configurations"
    assert QueryEvaluation.__tablename__ == "query_evaluations"
    assert ModelPrediction.__tablename__ == "model_predictions"
    assert EvaluationRouteStep.__tablename__ == "evaluation_route_steps"


def test_seed_catalogue_and_scoring_weights_integrity():
    """Seed catalogue must have unique model IDs and scoring weights summing to 1.0."""
    model_ids = [m["model_id"] for m in INITIAL_MODEL_CATALOGUE]
    assert len(model_ids) == len(set(model_ids))

    # Verify unknown pricing is honestly represented as None rather than fabricated
    llama = next(m for m in INITIAL_MODEL_CATALOGUE if m["model_id"] == "llama-3.3-70b")
    assert llama["input_cost_per_1m_usd"] is None
    assert llama["output_cost_per_1m_usd"] is None

    defaults = [s for s in INITIAL_SCORING_CONFIGS if s["is_default"]]
    assert len(defaults) == 1
    for cfg in INITIAL_SCORING_CONFIGS:
        total = cfg["weight_suitability"] + cfg["weight_latency"] + cfg["weight_cost"]
        assert total == pytest.approx(1.0)


def test_health_endpoint_unconfigured_degraded(client: TestClient):
    """When DATABASE_URL and GEMINI_API_KEY are unset, /api/health reports degraded without crashing."""
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "degraded"
    assert data["database_configured"] is False
    assert data["database_connected"] is False
    assert data["database_backend"] == "supabase_postgresql"
    assert data["gemini_configured"] is False
    assert data["database_error"] == "DATABASE_URL is not configured"


def test_health_endpoint_connected_mocked(client: TestClient):
    """When DB connectivity succeeds, /api/health reports status ok."""
    with patch("app.api.health.check_database_health", return_value=(True, None)):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["database_connected"] is True


def test_models_endpoint_and_db_unavailable_503(client: TestClient):
    """/api/models returns 503 when DB is unconfigured and returns clean catalogue items when mocked."""
    resp_503 = client.get("/api/models")
    assert resp_503.status_code == 503

    fake_entry = SimpleNamespace(
        id=1,
        model_id="llama-3.3-70b",
        display_name="Llama 3.3 70B",
        provider_name="Meta (Open Weights)",
        family="Llama 3.3",
        context_window=131072,
        max_output_tokens=8192,
        supported_modalities=["text"],
        capabilities=[SimpleNamespace(capability="general_knowledge", supported=True)],
        input_cost_per_1m_usd=None,
        output_cost_per_1m_usd=None,
        pricing_source=None,
        pricing_updated_at=None,
        reference_notes="Reference only",
        is_enabled=True,
    )

    mock_db = MagicMock()
    query_chain = mock_db.query.return_value.options.return_value.order_by.return_value
    query_chain.all.return_value = [fake_entry]

    client.app.dependency_overrides[get_db] = lambda: mock_db
    resp_ok = client.get("/api/models")
    assert resp_ok.status_code == 200
    items = resp_ok.json()
    assert len(items) == 1
    assert items[0]["model_id"] == "llama-3.3-70b"
    assert items[0]["reference_pricing"]["pricing_available"] is False


def test_models_endpoint_handles_sqlalchemy_error(client: TestClient):
    """OperationalError from Supabase returns HTTP 503 cleanly."""
    mock_db = MagicMock()
    client.app.dependency_overrides[get_db] = lambda: mock_db
    with patch(
        "app.api.models.list_catalogue_models",
        side_effect=OperationalError("SELECT 1", {}, Exception("timeout")),
    ):
        resp = client.get("/api/models")
        assert resp.status_code == 503
        assert "Supabase unavailable" in resp.json()["detail"]


def test_settings_rejects_invalid_scoring_weights(client: TestClient):
    """Scoring weights that do not sum to 1.0 must fail Pydantic validation with HTTP 422."""
    mock_db = MagicMock()
    client.app.dependency_overrides[get_db] = lambda: mock_db

    invalid_payload = {
        "scoring_weights": [
            {
                "priority_name": "best_overall",
                "weight_suitability": 0.60,
                "weight_latency": 0.30,
                "weight_cost": 0.30,
            }
        ]
    }
    resp = client.put("/api/settings", json=invalid_payload)
    assert resp.status_code == 422
