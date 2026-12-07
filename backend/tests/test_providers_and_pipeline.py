from __future__ import annotations

import asyncio
import json
import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.database.models import KnowledgeDocument, ModelSpec
from app.database.seed import seed_initial_data
from app.database.session import Base
from app.inference_engine.complexity_estimator import estimate_complexity
from app.inference_engine.graph_planner import build_execution_plan
from app.inference_engine.pipeline import AdaptiveInferencePipeline
from app.providers.base import AttachmentPayload, BaseModelExecutor, ProviderExecutionResult, calculate_cost_usd
from app.providers.gemini_executor import GeminiExecutor
from app.providers.openai_compat_executor import OpenAICompatibleExecutor
from app.providers.registry import ProviderRegistry
from app.tools.file_parser import ParsedAttachment


def _setup_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    seed_initial_data(db)
    return db


def test_gemini_and_groq_executors_mock_http():
    async def _run():
        def gemini_handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode())
            parts = body["contents"][0]["parts"]
            assert any("inlineData" in p for p in parts)
            return httpx.Response(
                200,
                json={
                    "candidates": [{"content": {"parts": [{"text": "Image shows an architecture diagram."}]}, "finishReason": "STOP"}],
                    "usageMetadata": {"promptTokenCount": 120, "candidatesTokenCount": 15},
                },
            )

        gemini = GeminiExecutor(api_key="test-gem-key", transport=httpx.MockTransport(gemini_handler))
        res = await gemini.execute(
            model_id="gemini-3.5-flash-lite",
            prompt="Describe this image",
            attachments=[AttachmentPayload(filename="arch.png", content_type="image/png", raw_bytes=b"pngbytes")],
            input_cost_per_1m_usd=0.075,
            output_cost_per_1m_usd=0.30,
        )
        assert "architecture diagram" in res.text
        assert res.input_tokens == 120
        assert res.output_tokens == 15
        assert res.cost_usd == calculate_cost_usd(120, 15, 0.075, 0.30)

        def groq_handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": "Tokyo"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 20, "completion_tokens": 3},
                },
            )

        groq = OpenAICompatibleExecutor(
            provider_name="groq",
            api_key="test-groq-key",
            base_url="https://api.groq.com/openai/v1",
            transport=httpx.MockTransport(groq_handler),
        )
        g_res = await groq.execute(model_id="allam-2-7b", prompt="Capital of Japan?")
        assert g_res.text == "Tokyo"
        assert g_res.provider == "groq"

    asyncio.run(_run())


def test_complexity_and_dynamic_planner_routing():
    db = _setup_db()
    try:
        models = db.query(ModelSpec).all()
        registry = ProviderRegistry(
            executors={
                "google": GeminiExecutor(api_key="g-key"),
                "groq": OpenAICompatibleExecutor(provider_name="groq", api_key="q-key", base_url="https://api.groq.com/openai/v1"),
                "openai": OpenAICompatibleExecutor(provider_name="openai", api_key="", base_url="https://api.openai.com/v1"),
            }
        )

        # Easy prompt -> small tier model
        easy_comp = estimate_complexity("What is the capital of France?", has_knowledge_base_docs=True)
        assert easy_comp.difficulty == "easy"
        easy_plan = build_execution_plan(complexity=easy_comp, models=models, registry=registry)
        assert easy_plan.selected_tier == "small"
        assert easy_plan.verify_with_second_model is False

        # Image upload -> forces vision-capable model (Google Gemini, NOT Groq text-only)
        img_comp = estimate_complexity(
            "What is in this screenshot?",
            attachments=[ParsedAttachment("screen.png", "image/png", "image", b"123", "", 0)],
            has_knowledge_base_docs=True,
        )
        assert img_comp.requires_vision is True
        img_plan = build_execution_plan(complexity=img_comp, models=models, registry=registry)
        assert img_plan.selected_provider == "google"

        # High-risk prompt -> large/strong model + second-model verification
        hr_comp = estimate_complexity(
            "Design and verify a production security audit architecture with strict compliance and fault-tolerant failover.",
            has_knowledge_base_docs=True,
        )
        assert hr_comp.difficulty == "high_risk"
        hr_plan = build_execution_plan(complexity=hr_comp, models=models, registry=registry)
        assert hr_plan.verify_with_second_model is True
        assert hr_plan.verifier_model_id is not None
    finally:
        db.close()


class _FakeExecutor(BaseModelExecutor):
    def __init__(self, provider_name: str, scripted_responses: dict) -> None:
        self.provider_name = provider_name
        self.scripted_responses = scripted_responses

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
        text = self.scripted_responses.get(model_id, "Verified complete answer with 99.9% uptime SLA and 14-day refund.")
        cost = calculate_cost_usd(50, 25, input_cost_per_1m_usd, output_cost_per_1m_usd)
        return ProviderExecutionResult(
            text=text,
            model_id=model_id,
            provider=self.provider_name,
            input_tokens=50,
            output_tokens=25,
            latency_ms=42,
            cost_usd=cost,
        )


def test_pipeline_early_stop_and_automatic_escalation():
    async def _run():
        db = _setup_db()
        try:
            # 1. Easy prompt -> confident response -> early stop without escalation
            registry_easy = ProviderRegistry(
                executors={
                    "groq": _FakeExecutor("groq", {"allam-2-7b": "The capital of France is Paris."}),
                    "google": _FakeExecutor("google", {}),
                }
            )
            pipeline_easy = AdaptiveInferencePipeline(registry=registry_easy, settings=Settings(database_url=""))
            out_easy = await pipeline_easy.run(db=db, query="What is the capital of France?")
            assert "Paris" in out_easy.answer_text
            assert out_easy.trace.escalated is False
            assert out_easy.trace.early_stopped is True

            # 2. Hedging low-confidence draft on small model -> automatic escalation to stronger verifier!
            registry_esc = ProviderRegistry(
                executors={
                    "groq": _FakeExecutor(
                        "groq",
                        {
                            "allam-2-7b": "I am not sure and cannot verify this answer.",
                            "qwen/qwen3.8-27b": "Verified: Madrid is the capital of Spain.",
                            "openai/gpt-oss-120b": "Verified: Madrid is the capital of Spain.",
                        },
                    ),
                    "google": _FakeExecutor(
                        "google",
                        {
                            "gemini-3.5-flash-lite": "I am not sure.",
                            "gemini-3.5-flash": "Verified: Madrid is the capital city of Spain.",
                        },
                    ),
                }
            )
            pipeline_esc = AdaptiveInferencePipeline(registry=registry_esc, settings=Settings(database_url=""))
            out_esc = await pipeline_esc.run(db=db, query="What is the capital of Spain?")
            assert out_esc.trace.escalated is True
            assert out_esc.trace.escalated_from_model is not None
            assert "Madrid" in out_esc.answer_text

            # 3. Manual model_override pins the selected model and does not escalate away from it
            out_manual = await pipeline_esc.run(
                db=db,
                query="What is the capital of Spain?",
                model_override="gemini-3.5-flash",
            )
            assert out_manual.trace.final_model_id == "gemini-3.5-flash"
            assert out_manual.trace.plan.manual_model_override == "gemini-3.5-flash"
            assert out_manual.trace.plan.ranking_priority == "manual"
            assert out_manual.trace.escalated is False
            assert "Madrid" in out_manual.answer_text
        finally:
            db.close()

    asyncio.run(_run())


def test_context_window_rag_confidence_quality_rollback_and_history_compaction():
    from app.database.meta_cache import MetadataCache
    from app.database.models import ScoringPolicy
    from app.inference_engine.complexity_estimator import estimate_complexity
    from app.inference_engine.confidence_checker import evaluate_confidence
    from app.inference_engine.graph_planner import build_execution_plan
    from app.inference_engine.pipeline import format_history_context
    from app.rag_engine.retriever import RagRetriever

    db = _setup_db()
    try:
        models = db.query(ModelSpec).all()
        policy = db.query(ScoringPolicy).filter(ScoringPolicy.is_default.is_(True)).first()
        registry = ProviderRegistry(
            executors={
                "groq": OpenAICompatibleExecutor(
                    provider_name="groq", api_key="q-key", base_url="https://api.groq.com/openai/v1"
                ),
            }
        )

        # 1. Context-window filter excludes 8192-context ALLaM 2 7B when prompt + output > 8192 tokens
        comp_easy = estimate_complexity("Summarize this long document.")
        large_ctx_plan = build_execution_plan(
            complexity=comp_easy,
            models=models,
            registry=registry,
            policy=policy,
            budget_override_usd=0.02,
            estimated_input_tokens=10000,
        )
        assert large_ctx_plan.selected_model_id != "allam-2-7b"
        small_entry = next(c for c in large_ctx_plan.scored_candidates if c.model_id == "allam-2-7b")
        assert small_entry.eligible is False
        assert "context window" in (small_entry.ineligible_reason or "").lower()

        # 2. RAG retrieval-confidence check & honest abstention
        retriever = RagRetriever()
        low_match = retriever.retrieve(
            query="What is the quantum encryption key rotation policy?",
            db=db,
            top_k=3,
        )
        assert low_match.retrieval_confidence == "low"

        no_match = retriever.retrieve(
            query="What is the underwater basket weaving championship schedule?",
            db=db,
            top_k=3,
        )
        assert no_match.retrieval_confidence == "none"
        assert no_match.top_score == 0.0

        comp_rag = estimate_complexity(
            "According to the document, what is the encryption key policy?",
            has_knowledge_base_docs=True,
        )
        abstain_conf = evaluate_confidence(
            query="According to the document, what is the encryption key policy?",
            answer_text=(
                "I searched the uploaded documents and knowledge base, and the provided documents do not contain "
                "any information about an encryption key rotation policy."
            ),
            complexity=comp_rag,
            threshold=0.75,
            rag_chunks=[],
            tier_used="medium",
        )
        assert abstain_conf.signals.get("rag_abstained") is True
        assert abstain_conf.should_escalate is False

        # 3. Quality-gate rollback strips positive adaptive boost if escalation rate >= 35%
        cache = MetadataCache()
        cache.warm(db)
        target_id = "allam-2-7b"
        for _ in range(3):
            cache.record_model_telemetry(db, target_id, escalated=False, early_stopped=True)
        cache.record_model_telemetry(db, target_id, escalated=True, early_stopped=False)
        cache.record_model_telemetry(db, target_id, escalated=True, early_stopped=False)
        db.commit()
        updated_row = db.query(ModelSpec).filter(ModelSpec.model_id == target_id).first()
        assert updated_row.total_runs == 5
        assert updated_row.escalation_count == 2
        assert updated_row.adaptive_score_offset == -0.35

        # 4. Long-chat history compaction compacts older turns while keeping recent 4 in full
        history = [
            {"role": "user" if i % 2 == 0 else "assistant", "content": f"Turn {i} detailed discussion content"}
            for i in range(8)
        ]
        compacted = format_history_context(history, recent_turns=4)
        assert compacted is not None
        assert "EARLIER CONVERSATION SUMMARY (4 earlier messages compacted)" in compacted
        assert "Turn 7 detailed discussion content" in compacted
    finally:
        db.close()


def test_corner_cases_followup_scanned_pdf_plus_rag_seq_dep_and_math_filter():
    import io
    from pypdf import PdfWriter
    from app.inference_engine.complexity_estimator import estimate_complexity
    from app.inference_engine.decomposer import decompose_query
    from app.inference_engine.plus_pipeline import _PreparedBranch
    from app.tools.file_parser import parse_uploaded_file
    from app.tools.math_tool import run_math_solver

    # 1. Follow-up inherits RAG and moderate difficulty from prior turn
    followup_comp = estimate_complexity(
        "Now add section 2 details",
        has_knowledge_base_docs=True,
        history=[{"role": "user", "content": "According to the Apex Cloud SLA policy documentation, what is the uptime target?"}],
    )
    assert followup_comp.requires_rag is True
    assert followup_comp.difficulty != "easy"

    # 2. Scanned / image-only PDF emits extraction warning
    buf = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(buf)
    scanned = parse_uploaded_file("scan.pdf", "application/pdf", buf.getvalue())
    assert scanned.page_count == 1
    assert scanned.char_count == 0
    assert "scanned or image-only PDF" in scanned.extraction_warning

    # 3. _PreparedBranch carries RAG confidence metadata for Plus abstention note
    assert "rag_invoked" in _PreparedBranch.__dataclass_fields__
    assert "rag_confidence" in _PreparedBranch.__dataclass_fields__

    # 4. Sequential dependency keeps dependent multi-part prompt on single cohesive path
    dec = asyncio.run(
        decompose_query(
            query="Design a SQL user schema AND then test it using that exact schema.",
            models=[],
            registry=ProviderRegistry(),
        )
    )
    assert dec.is_multi_part is False
    assert "Sequential dependency" in dec.reason

    # 5. Math solver ignores version/HTTP ranges while keeping real math
    assert run_math_solver("Compare Python 3.12 vs 3.14 and HTTP 429-500 codes").invoked is False
    assert run_math_solver("Calculate 15% of 240").numeric_value == 36.0
