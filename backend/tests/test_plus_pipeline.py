from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.database.seed import seed_initial_data
from app.database.session import Base, SessionLocal, get_engine, init_db, reset_engine
from app.inference_engine.decomposer import decompose_query
from app.inference_engine.plus_pipeline import NeuroRoutePlusPipeline
from app.main import create_app
from app.providers.base import BaseModelExecutor, ProviderExecutionResult, calculate_cost_usd
from app.providers.registry import ProviderRegistry


class _FakePlusExecutor(BaseModelExecutor):
    def __init__(self, provider_name: str) -> None:
        self.provider_name = provider_name

    def is_configured(self) -> bool:
        return True

    async def execute(
        self,
        *,
        model_id: str,
        prompt: str,
        system_prompt: str = "",
        max_output_tokens: int = 1024,
        temperature: float = 0.2,
        attachments=None,
        input_cost_per_1m_usd: float = 0.0,
        output_cost_per_1m_usd: float = 0.0,
    ) -> ProviderExecutionResult:
        # Decomposer prompt
        if "task decomposer" in system_prompt.lower():
            payload = {
                "is_multi_part": True,
                "needs_synthesis": True,
                "subtasks": [
                    {
                        "title": "CSS Heading Color Red",
                        "instruction": "Write CSS to make h1 red.",
                        "difficulty": "easy",
                    },
                    {
                        "title": "React 404 Page Component",
                        "instruction": "Design and verify a production fault-tolerant React 404 page with error handling.",
                        "difficulty": "high_risk",
                    },
                ],
            }
            text = json.dumps(payload)
            delay_ms = 65
        elif "synthesizer" in system_prompt.lower():
            text = "```css\nh1 { color: red; }\n```\n\n```jsx\nexport function NotFoundPage() { return <div>404</div>; }\n```"
            delay_ms = 140
        elif "css" in prompt.lower() and "404" not in prompt.lower():
            text = "Use CSS: `h1 { color: #dc2626; }` to turn the heading red."
            delay_ms = 90
        else:
            text = "Complete responsive React 404 NotFoundPage component with accessible Back to Home navigation and error boundary fallback."
            delay_ms = 240

        await asyncio.sleep(0.02)
        return ProviderExecutionResult(
            text=text,
            model_id=model_id,
            provider=self.provider_name,
            input_tokens=60,
            output_tokens=30,
            latency_ms=delay_ms,
            ttft_ms=max(20, delay_ms // 2),
            cost_usd=calculate_cost_usd(60, 30, input_cost_per_1m_usd, output_cost_per_1m_usd),
        )


def test_decomposer_atomic_vs_multipart():
    async def _run():
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=engine)
        Session = sessionmaker(bind=engine)
        db = Session()
        try:
            seed_initial_data(db)
            from app.database.models import ModelSpec

            models = db.query(ModelSpec).all()
            reg = ProviderRegistry(executors={"groq": _FakePlusExecutor("groq")})

            atomic = await decompose_query(query="What is 2 + 2?", models=models, registry=reg)
            assert atomic.is_multi_part is False

            multi = await decompose_query(
                query="Change heading color to red in CSS AND build a complete responsive React 404 page",
                models=models,
                registry=reg,
            )
            assert multi.is_multi_part is True
            assert len(multi.subtasks) == 2
            assert multi.needs_synthesis is False

            multi_synth = await decompose_query(
                query="Change heading color to red in CSS AND combine with a complete responsive React 404 page",
                models=models,
                registry=reg,
            )
            assert multi_synth.is_multi_part is True
            assert multi_synth.needs_synthesis is True
        finally:
            db.close()

    asyncio.run(_run())


def test_neuroroute_plus_parallel_heterogeneous_execution():
    async def _run():
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=engine)
        Session = sessionmaker(bind=engine)
        db = Session()
        try:
            seed_initial_data(db)
            reg = ProviderRegistry(
                executors={
                    "groq": _FakePlusExecutor("groq"),
                    "google": _FakePlusExecutor("google"),
                }
            )
            events = []

            async def on_evt(e):
                events.append(e)

            pipe = NeuroRoutePlusPipeline(registry=reg, settings=Settings(database_url=""))
            out = await pipe.run(
                db=db,
                query="Change heading color to red in CSS AND build a complete responsive React 404 page",
                on_event=on_evt,
            )
            trace = out.trace
            assert trace.mode == "plus"
            assert len(trace.branches) == 2
            assert trace.branches[0]["tier"] == "small"
            assert trace.branches[1]["tier"] in ("medium", "large")
            assert trace.parallel_time_saved_ms >= 0
            assert any(n.id == "decomposer" for n in trace.graph_nodes)
            assert any(n.id == "synthesizer" for n in trace.graph_nodes)
            assert any(e.get("stage") == "decomposer" for e in events)
            assert "NotFoundPage" in out.answer_text
        finally:
            db.close()

    asyncio.run(_run())


def test_chat_stream_mode_plus_endpoint(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        db_file = Path(tmp) / "test_plus.db"
        monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
        monkeypatch.setenv("GROQ_API_KEY", "fake-groq-key")
        monkeypatch.setenv("GEMINI_API_KEY", "")
        monkeypatch.setenv("OPENAI_API_KEY", "")
        get_settings.cache_clear()
        reset_engine()
        init_db()
        db = SessionLocal()
        try:
            seed_initial_data(db)
        finally:
            db.close()

        monkeypatch.setattr(
            "app.inference_engine.plus_pipeline.get_provider_registry",
            lambda: ProviderRegistry(executors={"groq": _FakePlusExecutor("groq")}),
        )

        client = TestClient(create_app())
        try:
            resp = client.post(
                "/api/chat/stream",
                data={
                    "query": "Change heading to red CSS AND build a complete responsive 404 page",
                    "mode": "plus",
                },
            )
            assert resp.status_code == 200
            assert '"type": "complete"' in resp.text
            assert '"mode": "plus"' in resp.text
            assert '"branches"' in resp.text
        finally:
            client.close()
            get_engine().dispose()
