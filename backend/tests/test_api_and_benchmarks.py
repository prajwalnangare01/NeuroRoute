from __future__ import annotations

import tempfile
from pathlib import Path
from fastapi.testclient import TestClient

from app.config import get_settings
from app.database.seed import seed_initial_data
from app.database.session import SessionLocal, get_engine, init_db, reset_engine
from app.inference_engine.pipeline import AdaptiveInferencePipeline, PipelineOutput
from app.inference_engine.schemas import ComplexityAnalysis, ConfidenceReport, ExecutionPlan, GraphEdge, GraphNode, RouteTrace
from app.main import create_app


def _make_test_client(monkeypatch, tmp_path: Path) -> TestClient:
    db_file = tmp_path / "test_api.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    get_settings.cache_clear()
    reset_engine()
    init_db()
    db = SessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()
    app = create_app()
    return TestClient(app)


def test_health_knowledge_settings_and_offline_benchmarks(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        client = _make_test_client(monkeypatch, Path(tmp))

        health = client.get("/api/health")
        assert health.status_code == 200
        h_data = health.json()
        assert h_data["status"] == "ok"
        assert h_data["knowledge_doc_count"] >= 2
        assert h_data["enabled_model_count"] >= 4

        # Upload & delete custom knowledge document
        upload = client.post(
            "/api/knowledge/upload",
            files={"file": ("hackathon_rules.txt", b"NeuroRoute supports dynamic RAG, math tools, and escalation.", "text/plain")},
        )
        assert upload.status_code == 200
        doc_uid = upload.json()["document"]["doc_uid"]

        listed = client.get("/api/knowledge").json()["documents"]
        assert any(d["doc_uid"] == doc_uid for d in listed)

        deleted = client.delete(f"/api/knowledge/{doc_uid}")
        assert deleted.status_code == 200

        # Settings policy update
        policy_res = client.put(
            "/api/settings/policy",
            json={
                "priority_name": "balanced",
                "weight_capability": 0.4,
                "weight_latency": 0.3,
                "weight_cost": 0.3,
                "confidence_threshold": 0.78,
            },
        )
        assert policy_res.status_code == 200
        assert policy_res.json()["policy"]["confidence_threshold"] == 0.78

        # Live benchmark rejects cleanly when no API keys configured
        live_fail = client.post("/api/benchmarks/run", json={"mode": "live"})
        assert live_fail.status_code == 400
        assert live_fail.json()["error_code"] == "provider_not_configured"

        # Offline simulation runs cleanly and records measurable latency/cost improvement
        bench = client.post("/api/benchmarks/run", json={"mode": "simulated_offline"})
        assert bench.status_code == 200
        summary = bench.json()["run"]["summary"]
        assert summary["mode"] == "simulated_offline"
        assert summary["latency_reduction_pct"] > 0
        assert summary["cost_reduction_pct"] > 0
        client.close()
        get_engine().dispose()


def test_chat_send_persists_session_and_model_attribution(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        client = _make_test_client(monkeypatch, Path(tmp))

        # Without keys, chat/send returns helpful provider_not_configured JSON 400
        unconfigured = client.post("/api/chat/send", data={"query": "Hello!"})
        assert unconfigured.status_code == 400
        assert unconfigured.json()["error_code"] == "provider_not_configured"

        # Mock AdaptiveInferencePipeline.run to verify full chat persistence & route_trace serialization
        async def fake_run(self, **kwargs):
            on_event = kwargs.get("on_event")
            if on_event is not None:
                await on_event({"type": "stage", "stage": "estimator", "status": "done", "label": "Complexity: easy"})
                await on_event({"type": "token", "delta": "Hello!"})
            comp = ComplexityAnalysis(score=0.18, difficulty="easy", query_category="general", reasons=["Concise prompt"])
            plan = ExecutionPlan(
                selected_model_id="allam-2-7b",
                selected_model_name="ALLaM 2 7B",
                selected_provider="groq",
                selected_tier="small",
            )
            conf = ConfidenceReport(score=0.91, threshold=0.75, passed=True, should_escalate=False, early_stopped=True, reasons=["Direct answer"])
            trace = RouteTrace(
                complexity=comp,
                plan=plan,
                initial_confidence=conf,
                final_confidence=conf,
                final_model_id="allam-2-7b",
                final_model_name="ALLaM 2 7B",
                final_provider="groq",
                final_tier="small",
                early_stopped=True,
                total_latency_ms=135,
                total_input_tokens=30,
                total_output_tokens=14,
                total_cost_usd=0.0000035,
                graph_nodes=[GraphNode(id="input", label="Input", kind="input", status="executed")],
                graph_edges=[GraphEdge(id="e1", source="input", target="output", active=True)],
            )
            return PipelineOutput(answer_text="Hello! How can I help you today?", trace=trace)

        monkeypatch.setattr(AdaptiveInferencePipeline, "run", fake_run)

        chat_res = client.post(
            "/api/chat/send",
            data={"query": "Say hi and test file attachment"},
            files={"files": ("hello.txt", b"Sample attached text", "text/plain")},
        )
        assert chat_res.status_code == 200
        body = chat_res.json()
        assert body["assistant_message"]["model_used"] == "ALLaM 2 7B"
        assert body["assistant_message"]["provider_used"] == "groq"
        assert body["assistant_message"]["latency_ms"] == 135
        assert body["user_message"]["attachments"][0]["filename"] == "hello.txt"

        # Verify self-optimization 👍/👎 feedback updates ModelSpec.adaptive_score_offset
        msg_id = body["assistant_message"]["id"]
        fb_up = client.post(f"/api/chat/messages/{msg_id}/feedback", json={"rating": 1})
        assert fb_up.status_code == 200
        assert fb_up.json()["adaptive_offset"] == 1.5

        fb_down = client.post(f"/api/chat/messages/{msg_id}/feedback", json={"rating": -1})
        assert fb_down.status_code == 200
        assert fb_down.json()["adaptive_offset"] == -2.0

        # Verify SSE streaming endpoint emits stage, token, and complete frames cleanly
        stream_res = client.post("/api/chat/stream", data={"query": "Stream hi"})
        assert stream_res.status_code == 200
        assert "text/event-stream" in stream_res.headers["content-type"]
        assert '"type": "stage"' in stream_res.text
        assert '"type": "token"' in stream_res.text
        assert '"type": "complete"' in stream_res.text

        sess_uid = body["session"]["session_uid"]
        sess_detail = client.get(f"/api/chat/sessions/{sess_uid}")
        assert sess_detail.status_code == 200
        assert len(sess_detail.json()["session"]["messages"]) == 2
        client.close()
        get_engine().dispose()
