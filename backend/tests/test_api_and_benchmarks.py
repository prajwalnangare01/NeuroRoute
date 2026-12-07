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

        # Verify /api/impact aggregates cumulative cost, latency, and tier offload accurately
        impact_res = client.get("/api/impact")
        assert impact_res.status_code == 200
        impact = impact_res.json()
        assert impact["totals"]["total_queries"] == 2
        assert impact["totals"]["early_stopped_count"] == 2
        assert impact["totals"]["fast_tier_offload_pct"] == 100.0
        assert impact["totals"]["estimated_cost_saved_usd"] > 0
        assert impact["totals"]["estimated_time_saved_ms"] > 0
        assert len(impact["recent_queries"]) == 2
        assert len(impact["timeline"]) == 2
        assert impact["methodology"]["baseline_model_name"]

        client.close()
        get_engine().dispose()


def test_usage_impact_empty_and_cache_hit(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        client = _make_test_client(monkeypatch, Path(tmp))

        empty_res = client.get("/api/impact")
        assert empty_res.status_code == 200
        empty_data = empty_res.json()
        assert empty_data["totals"]["total_queries"] == 0
        assert empty_data["totals"]["estimated_cost_saved_usd"] == 0.0
        assert empty_data["totals"]["estimated_time_saved_ms"] == 0.0

        async def fake_cache_run(self, **kwargs):
            comp = ComplexityAnalysis(score=0.15, difficulty="easy", query_category="general", reasons=["Cache hit"])
            plan = ExecutionPlan(
                selected_model_id="allam-2-7b",
                selected_model_name="ALLaM 2 7B",
                selected_provider="groq",
                selected_tier="small",
            )
            conf = ConfidenceReport(score=0.95, threshold=0.75, passed=True, should_escalate=False, early_stopped=True, reasons=["Cached"])
            trace = RouteTrace(
                complexity=comp,
                plan=plan,
                initial_confidence=conf,
                final_confidence=conf,
                final_model_id="allam-2-7b",
                final_model_name="ALLaM 2 7B",
                final_provider="groq",
                final_tier="small",
                cache_hit=True,
                early_stopped=True,
                total_latency_ms=2,
                total_input_tokens=0,
                total_output_tokens=0,
                total_cost_usd=0.0,
            )
            return PipelineOutput(
                answer_text="Paris is the capital of France and a major European cultural center.",
                trace=trace,
            )

        monkeypatch.setattr(AdaptiveInferencePipeline, "run", fake_cache_run)
        res = client.post("/api/chat/send", data={"query": "What is the capital of France?"})
        assert res.status_code == 200

        impact = client.get("/api/impact").json()
        assert impact["totals"]["total_queries"] == 1
        assert impact["totals"]["cache_hits"] == 1
        assert impact["totals"]["actual_cost_usd"] == 0.0
        assert impact["totals"]["estimated_cost_saved_usd"] > 0
        assert impact["totals"]["estimated_time_saved_ms"] > 0
        assert impact["tier_breakdown"][0]["key"] == "cache"
        assert impact["tier_breakdown"][0]["count"] == 1

        client.close()
        get_engine().dispose()


def test_budget_aware_planner_and_human_approval_gate(monkeypatch):
    from app.database.meta_cache import get_metadata_cache
    from app.inference_engine.complexity_estimator import estimate_complexity
    from app.inference_engine.graph_planner import build_execution_plan
    from app.providers.base import ProviderExecutionResult
    from app.providers.registry import ProviderRegistry, get_provider_registry

    with tempfile.TemporaryDirectory() as tmp:
        client = _make_test_client(monkeypatch, Path(tmp))
        monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
        get_settings.cache_clear()

        # 1. Tighten query budget to $0.0001 and verify planner constrains high-risk model choice within budget
        ctrl_res = client.put(
            "/api/settings/controls",
            json={"max_budget_per_query_usd": 0.0001, "approval_mode": "ask_expensive"},
        )
        assert ctrl_res.status_code == 200
        assert ctrl_res.json()["execution_controls"]["max_budget_per_query_usd"] == 0.0001
        assert ctrl_res.json()["execution_controls"]["approval_mode"] == "ask_expensive"

        settings_data = client.get("/api/settings").json()
        assert settings_data["execution_controls"]["approval_mode"] == "ask_expensive"

        db = SessionLocal()
        try:
            models, policy, _ = get_metadata_cache().get_bundle(db)
            comp = estimate_complexity(
                "Design and audit a fault-tolerant security architecture for compliance in production."
            )
            tight_plan = build_execution_plan(
                complexity=comp,
                models=models,
                registry=get_provider_registry(),
                policy=policy,
                estimated_input_tokens=300,
            )
            assert tight_plan.allocated_budget_usd == 0.0001
            assert tight_plan.selected_model_id != "openai/gpt-oss-120b"
            assert tight_plan.budget_constrained is True
            assert tight_plan.verify_with_second_model is False
        finally:
            db.close()

        # 2. When user budget ($0.02) covers suggested model cost (~$0.0009), ask_expensive runs AUTOMATICALLY
        client.put(
            "/api/settings/controls",
            json={"max_budget_per_query_usd": 0.02, "approval_mode": "ask_expensive"},
        )

        called = {"count": 0}

        try:
            class FakeGroqExecutor:
                async def execute(self, **kwargs):
                    called["count"] += 1
                    return ProviderExecutionResult(
                        text=(
                            "Verified production security architecture including API gateway rate limiting, "
                            "short-lived JWT rotation, tenant-isolated vector namespaces, encrypted secrets storage, "
                            "immutable audit trails, and strict egress filtering across microservices."
                        ),
                        model_id=kwargs["model_id"],
                        provider="groq",
                        latency_ms=42,
                        ttft_ms=15,
                        input_tokens=180,
                        output_tokens=45,
                        cost_usd=0.00015,
                        finish_reason="stop",
                    )

            monkeypatch.setattr(ProviderRegistry, "get", lambda self, provider: FakeGroqExecutor())

            covered_res = client.post(
                "/api/chat/send",
                data={"query": "Design and verify a fault-tolerant production security architecture with audit trails."},
            )
            assert covered_res.status_code == 200
            covered_body = covered_res.json()
            assert covered_body.get("status") != "approval_required"
            assert covered_body["assistant_message"]["route_trace"]["plan"]["selected_tier"] == "large"
            assert called["count"] >= 1

            # 3. When user budget ($0.0005) is lower than suggested model cost (~$0.0009) under ask_expensive,
            #    NeuroRoute pauses BEFORE executing model and lets user Stay in Budget or Run Higher Model.
            client.put(
                "/api/settings/controls",
                json={"max_budget_per_query_usd": 0.0005, "approval_mode": "ask_expensive"},
            )
            count_before_pause = called["count"]
            sessions_before = len(client.get("/api/chat/sessions").json()["sessions"])

            paused_query = "Design and verify a fault-tolerant multi-region disaster recovery architecture with audit trails."
            paused = client.post(
                "/api/chat/send",
                data={"query": paused_query},
            )
            assert paused.status_code == 200
            paused_body = paused.json()
            assert paused_body["status"] == "approval_required"
            assert paused_body["approval"]["planned_tier"] == "large"
            assert paused_body["approval"]["can_downgrade"] is True
            assert paused_body["approval"]["estimated_cost_usd"] > 0.0005
            assert paused_body["approval"]["budget_cap_usd"] == 0.0005
            assert called["count"] == count_before_pause
            assert len(client.get("/api/chat/sessions").json()["sessions"]) == sessions_before

            # Stream endpoint also yields approval_required SSE event cleanly without calling provider
            paused_stream = client.post(
                "/api/chat/stream",
                data={"query": paused_query},
            )
            assert paused_stream.status_code == 200
            assert '"type": "approval_required"' in paused_stream.text
            assert called["count"] == count_before_pause

            # Stay in Budget executes non-large tier cleanly within budget
            downgraded = client.post(
                "/api/chat/send",
                data={
                    "query": paused_query,
                    "approved": "true",
                    "downgrade_cheap": "true",
                },
            )
            assert downgraded.status_code == 200
            downgraded_body = downgraded.json()
            assert downgraded_body.get("status") != "approval_required"
            assert downgraded_body["assistant_message"]["tier_used"] != "large"
            assert called["count"] == count_before_pause + 1

            # Run Higher Model (approved=true without downgrade_cheap) overrides budget cap to run large tier
            override_query = "Audit and verify a zero-trust cryptographic key rotation architecture with immutable logs."
            count_before_override = called["count"]
            overridden = client.post(
                "/api/chat/send",
                data={
                    "query": override_query,
                    "approved": "true",
                },
            )
            assert overridden.status_code == 200
            overridden_body = overridden.json()
            assert overridden_body.get("status") != "approval_required"
            assert overridden_body["assistant_message"]["route_trace"]["plan"]["selected_tier"] == "large"
            assert called["count"] > count_before_override
        finally:
            client.close()
            get_engine().dispose()


def test_chat_attachments_persist_and_serve_safely(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        client = _make_test_client(monkeypatch, Path(tmp))
        try:
            async def fake_run(self, **kwargs):
                comp = ComplexityAnalysis(score=0.22, difficulty="easy", query_category="general", reasons=["Simple"])
                plan = ExecutionPlan(
                    selected_model_id="gemini-3.5-flash-lite",
                    selected_model_name="Gemini 3.5 Flash Lite",
                    selected_provider="google",
                    selected_tier="small",
                )
                conf = ConfidenceReport(score=0.92, threshold=0.75, passed=True, should_escalate=False, early_stopped=True, reasons=["OK"])
                trace = RouteTrace(
                    complexity=comp,
                    plan=plan,
                    initial_confidence=conf,
                    final_confidence=conf,
                    final_model_id="gemini-3.5-flash-lite",
                    final_model_name="Gemini 3.5 Flash Lite",
                    final_provider="google",
                    final_tier="small",
                    early_stopped=True,
                    total_latency_ms=80,
                    total_input_tokens=20,
                    total_output_tokens=10,
                    total_cost_usd=0.000002,
                    graph_nodes=[GraphNode(id="input", label="Input", kind="input", status="executed")],
                    graph_edges=[GraphEdge(id="e1", source="input", target="output", active=True)],
                )
                return PipelineOutput(answer_text="Looked at your image and HTML file.", trace=trace)

            monkeypatch.setattr(AdaptiveInferencePipeline, "run", fake_run)

            png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            html_bytes = b"<html><body><script>alert(1)</script></body></html>"

            res = client.post(
                "/api/chat/send",
                data={"query": "Inspect these files"},
                files=[
                    ("files", ("diagram.png", png_bytes, "image/png")),
                    ("files", ("notes.html", html_bytes, "text/html")),
                ],
            )
            assert res.status_code == 200
            body = res.json()
            sess_uid = body["session"]["session_uid"]
            attachments = body["user_message"]["attachments"]
            assert len(attachments) == 2

            img_meta = attachments[0]
            assert img_meta["attachment_uid"]
            assert img_meta["url"] == f"/api/chat/attachments/{img_meta['attachment_uid']}"
            assert img_meta["size_bytes"] == len(png_bytes)

            # Image serves inline with exact bytes
            img_fetch = client.get(img_meta["url"])
            assert img_fetch.status_code == 200
            assert img_fetch.content == png_bytes
            assert img_fetch.headers["content-type"].startswith("image/png")
            assert "inline" in img_fetch.headers.get("content-disposition", "")
            assert img_fetch.headers.get("x-content-type-options") == "nosniff"

            # Potentially active HTML serves safely as text/plain inline
            html_meta = attachments[1]
            html_fetch = client.get(html_meta["url"])
            assert html_fetch.status_code == 200
            assert html_fetch.content == html_bytes
            assert html_fetch.headers["content-type"].startswith("text/plain")

            # Deleting session cascades and removes attachment bytes
            del_res = client.delete(f"/api/chat/sessions/{sess_uid}")
            assert del_res.status_code == 200
            assert client.get(img_meta["url"]).status_code == 404
        finally:
            client.close()
            get_engine().dispose()


def test_conversation_title_generated_once_on_first_turn(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        client = _make_test_client(monkeypatch, Path(tmp))
        try:
            async def fake_run(self, **kwargs):
                comp = ComplexityAnalysis(score=0.25, difficulty="easy", query_category="general", reasons=["Simple"])
                plan = ExecutionPlan(
                    selected_model_id="gemini-3.5-flash-lite",
                    selected_model_name="Gemini 3.5 Flash Lite",
                    selected_provider="google",
                    selected_tier="small",
                )
                conf = ConfidenceReport(score=0.90, threshold=0.75, passed=True, should_escalate=False, early_stopped=True, reasons=["OK"])
                trace = RouteTrace(
                    complexity=comp,
                    plan=plan,
                    initial_confidence=conf,
                    final_confidence=conf,
                    final_model_id="gemini-3.5-flash-lite",
                    final_model_name="Gemini 3.5 Flash Lite",
                    final_provider="google",
                    final_tier="small",
                    early_stopped=True,
                    total_latency_ms=70,
                    total_input_tokens=20,
                    total_output_tokens=15,
                    total_cost_usd=0.000002,
                    graph_nodes=[GraphNode(id="input", label="Input", kind="input", status="executed")],
                    graph_edges=[GraphEdge(id="e1", source="input", target="output", active=True)],
                )
                return PipelineOutput(
                    answer_text="Kubernetes ingress routes external HTTP/HTTPS traffic to internal cluster services.",
                    trace=trace,
                )

            monkeypatch.setattr(AdaptiveInferencePipeline, "run", fake_run)

            # First turn generates descriptive topic title rather than copying raw conversational filler
            first = client.post(
                "/api/chat/send",
                data={"query": "Hey can you please explain how Kubernetes ingress works?"},
            )
            assert first.status_code == 200
            first_sess = first.json()["session"]
            sess_uid = first_sess["session_uid"]
            initial_title = first_sess["title"]
            assert initial_title != "New Chat"
            assert not initial_title.lower().startswith("hey can you")
            assert "Kubernetes Ingress" in initial_title

            # Follow-up turn preserves original conversation title without regenerating
            title_calls = {"count": 0}
            import app.api.chat as chat_api

            async def spy_title(**kwargs):
                title_calls["count"] += 1
                return "Should Never Overwrite Title"

            monkeypatch.setattr(chat_api, "generate_conversation_title", spy_title)

            second = client.post(
                "/api/chat/send",
                data={"query": "Can you also show a YAML example?", "session_uid": sess_uid},
            )
            assert second.status_code == 200
            assert second.json()["session"]["title"] == initial_title
            assert title_calls["count"] == 0
        finally:
            client.close()
            get_engine().dispose()
