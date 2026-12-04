from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.database.models import PromptCacheEntry
from app.database.seed import seed_initial_data
from app.database.session import Base, SessionLocal, get_engine, init_db, reset_engine
from app.inference_engine.pipeline import AdaptiveInferencePipeline
from app.inference_engine.prompt_cache import PromptCacheService
from app.main import create_app
from app.providers.base import BaseModelExecutor, ProviderExecutionResult, calculate_cost_usd
from app.providers.registry import ProviderRegistry


def _setup_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    seed_initial_data(db)
    return db


class _CountingExecutor(BaseModelExecutor):
    def __init__(self, provider_name: str, response_text: str) -> None:
        self.provider_name = provider_name
        self.response_text = response_text
        self.calls = 0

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
        on_token=None,
    ) -> ProviderExecutionResult:
        self.calls += 1
        cost = calculate_cost_usd(80, 30, input_cost_per_1m_usd, output_cost_per_1m_usd)
        return ProviderExecutionResult(
            text=self.response_text,
            model_id=model_id,
            provider=self.provider_name,
            input_tokens=80,
            output_tokens=30,
            latency_ms=45,
            cost_usd=cost,
        )


def test_exact_and_semantic_prompt_cache_fast_path():
    async def _run():
        db = _setup_db()
        cache = PromptCacheService()
        groq_exec = _CountingExecutor(
            "groq",
            "The capital of Japan is Tokyo, which is in Japan Standard Time (JST, UTC+9).",
        )
        google_exec = _CountingExecutor(
            "google",
            "The capital of Japan is Tokyo, located in the JST (UTC+9) time zone.",
        )
        registry = ProviderRegistry(executors={"groq": groq_exec, "google": google_exec})
        pipeline = AdaptiveInferencePipeline(
            registry=registry,
            settings=Settings(database_url=""),
            prompt_cache=cache,
        )

        try:
            # 1. Cold miss -> runs model and stores in PostgreSQL/SQLite cache
            first = await pipeline.run(
                db=db,
                query="What is the capital of Japan and what time zone is it in?",
            )
            db.commit()
            assert first.trace.cache_hit is False
            assert (groq_exec.calls + google_exec.calls) == 1
            assert db.query(PromptCacheEntry).count() == 1

            calls_after_first = groq_exec.calls + google_exec.calls

            # 2. Exact repeat -> < 15 ms, $0.00 cost, zero LLM calls, Cache Hit DAG node
            exact_hit = await pipeline.run(
                db=db,
                query="  what is the capital of japan and what time zone is it in  ",
            )
            assert exact_hit.trace.cache_hit is True
            assert exact_hit.trace.cache_match_type == "exact"
            assert exact_hit.trace.cache_similarity == 1.0
            assert exact_hit.trace.total_cost_usd == 0.0
            assert exact_hit.trace.total_input_tokens == 0
            assert exact_hit.trace.total_output_tokens == 0
            assert exact_hit.trace.total_latency_ms < 15
            assert (groq_exec.calls + google_exec.calls) == calls_after_first

            cache_node = next(n for n in exact_hit.trace.graph_nodes if n.id == "cache")
            assert cache_node.status == "cached"
            fast_edge = next(e for e in exact_hit.trace.graph_edges if e.id == "e-cache-out")
            assert fast_edge.active is True
            model_node = next(n for n in exact_hit.trace.graph_nodes if n.id == "primary_model")
            assert model_node.status == "pruned"

            # 3. Near-identical semantic phrasing -> semantic cache hit, $0.00 cost
            sem_hit = await pipeline.run(
                db=db,
                query="Tell me Japan capital and time zone please",
            )
            assert sem_hit.trace.cache_hit is True
            assert sem_hit.trace.cache_match_type == "semantic"
            assert sem_hit.trace.cache_similarity >= 0.80
            assert sem_hit.trace.total_cost_usd == 0.0
            assert sem_hit.trace.total_latency_ms < 15
            assert (groq_exec.calls + google_exec.calls) == calls_after_first

            # 4. Different entity -> must NOT hit cache
            miss_france = await pipeline.run(
                db=db,
                query="What is the capital of France and what time zone is it in?",
            )
            assert miss_france.trace.cache_hit is False
            assert (groq_exec.calls + google_exec.calls) > calls_after_first
        finally:
            db.close()

    asyncio.run(_run())


def test_numeric_and_negation_guards_prevent_false_cache_hits():
    async def _run():
        db = _setup_db()
        cache = PromptCacheService()
        groq_exec = _CountingExecutor("groq", "15% of 240 is 36.")
        google_exec = _CountingExecutor("google", "15% of 240 equals 36.")
        registry = ProviderRegistry(executors={"groq": groq_exec, "google": google_exec})
        pipeline = AdaptiveInferencePipeline(
            registry=registry,
            settings=Settings(database_url=""),
            prompt_cache=cache,
        )

        try:
            await pipeline.run(db=db, query="Calculate 15% of 240")
            db.commit()
            calls_after_first = groq_exec.calls + google_exec.calls

            # Different number must bypass cache
            diff_num = await pipeline.run(db=db, query="Calculate 25% of 240")
            assert diff_num.trace.cache_hit is False
            assert (groq_exec.calls + google_exec.calls) > calls_after_first

            # Negation polarity guard
            await pipeline.run(db=db, query="Is recursion good for tree traversal?")
            db.commit()
            calls_before_neg = groq_exec.calls + google_exec.calls
            neg_query = await pipeline.run(db=db, query="Is recursion not good for tree traversal?")
            assert neg_query.trace.cache_hit is False
            assert (groq_exec.calls + google_exec.calls) > calls_before_neg
        finally:
            db.close()

    asyncio.run(_run())


def test_knowledge_upload_invalidates_rag_cache_and_settings_clears_cache(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        db_file = Path(tmp) / "test_cache.db"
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
            db.add(
                PromptCacheEntry(
                    cache_uid="rag001",
                    query_hash="h1",
                    normalized_query="sla uptime target",
                    original_query="What is the SLA uptime target?",
                    token_signature=["sla", "uptime", "target"],
                    scope_key="auto",
                    requires_rag=True,
                    answer_text="99.9%",
                    model_id="allam-2-7b",
                    model_name="ALLaM 2 7B",
                    provider="groq",
                    tier="small",
                    complexity_score=0.35,
                    complexity_difficulty="moderate",
                    query_category="knowledge_qa",
                    confidence_score=0.92,
                )
            )
            db.add(
                PromptCacheEntry(
                    cache_uid="gen001",
                    query_hash="h2",
                    normalized_query="capital of japan",
                    original_query="Capital of Japan?",
                    token_signature=["capital", "japan"],
                    scope_key="auto",
                    requires_rag=False,
                    answer_text="Tokyo",
                    model_id="allam-2-7b",
                    model_name="ALLaM 2 7B",
                    provider="groq",
                    tier="small",
                    complexity_score=0.14,
                    complexity_difficulty="easy",
                    query_category="general",
                    confidence_score=0.95,
                )
            )
            db.commit()
        finally:
            db.close()

        client = TestClient(create_app())
        settings_before = client.get("/api/settings").json()
        assert settings_before["cache_stats"]["entry_count"] == 2

        # Uploading a KB document invalidates RAG cache entries but preserves non-RAG entries
        up = client.post(
            "/api/knowledge/upload",
            files={"file": ("sla_v2.txt", b"Updated uptime target is 99.99%.", "text/plain")},
        )
        assert up.status_code == 200
        settings_after_upload = client.get("/api/settings").json()
        assert settings_after_upload["cache_stats"]["entry_count"] == 1

        # Clear cache endpoint removes remaining entries
        cleared = client.delete("/api/settings/cache")
        assert cleared.status_code == 200
        assert cleared.json()["cleared"] == 1
        assert client.get("/api/health").json()["cache_entry_count"] == 0

        client.close()
        get_engine().dispose()
