from __future__ import annotations

import uuid
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from app.benchmark_engine.dataset import BENCHMARK_CASES, BenchmarkCase
from app.config import Settings, get_settings
from app.database.models import BenchmarkResult, BenchmarkRun, ModelSpec, ScoringPolicy
from app.inference_engine.complexity_estimator import estimate_complexity
from app.inference_engine.confidence_checker import evaluate_confidence
from app.inference_engine.graph_planner import build_execution_plan
from app.inference_engine.pipeline import AdaptiveInferencePipeline
from app.providers.base import BaseModelExecutor, ProviderConfigError, ProviderExecutionResult, calculate_cost_usd
from app.providers.registry import ProviderRegistry, get_provider_registry
from app.rag_engine.retriever import RagRetriever
from app.tools.code_tool import run_code_validator
from app.tools.math_tool import run_math_solver


class _OfflineReferenceExecutor(BaseModelExecutor):
    """Transparent deterministic offline reference executor used ONLY in simulated_offline mode."""

    def __init__(self, provider_name: str, models_by_id: Dict[str, ModelSpec]) -> None:
        self.provider_name = provider_name
        self.models_by_id = models_by_id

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
        spec = self.models_by_id.get(model_id)
        ttft = spec.typical_ttft_ms if spec else 450
        tier = spec.tier if spec else "medium"
        prompt_lower = prompt.lower()

        if "capital of japan" in prompt_lower:
            text = "The capital of Japan is Tokyo."
            in_tok, out_tok = 28, 12
        elif "15%" in prompt_lower and "240" in prompt_lower:
            text = "15% of 240 equals 36 (verified using deterministic math solver: (15 / 100) * 240 = 36)."
            in_tok, out_tok = 42, 24
        elif "sla" in prompt_lower or "refund" in prompt_lower:
            text = (
                "According to the NeuroRoute documentation, the Pro tier includes a 99.9% uptime SLA "
                "and a 14-day refund window if service availability targets are missed."
            )
            in_tok, out_tok = 240, 44
        elif "json" in prompt_lower:
            text = (
                "The JSON payload is syntactically valid and parses cleanly with top-level keys `service` "
                "(string) and `tiers` (array containing small, medium, large)."
            )
            in_tok, out_tok = 115, 38
        elif "security architecture" in prompt_lower:
            if tier == "small":
                text = "I am not sure of every production control needed; use basic access keys."
                in_tok, out_tok = 160, 18
            else:
                text = (
                    "A fault-tolerant multi-tenant RAG architecture enforces tenant-scoped access control on every vector/BM25 "
                    "lookup, per-tenant token and request rate limiting at the API gateway, encrypted secrets isolation, "
                    "and immutable audit trails capturing retrieved document IDs, confidence checks, and escalations."
                )
                in_tok, out_tok = 310, 96
        else:
            text = (
                "Adaptive model cascading routes simple requests to low-latency small tiers, reducing average cost and tail latency, "
                "while speculative decoding accelerates single-model token generation. Automatic escalation activates when calibrated "
                "confidence drops below threshold, routing to a stronger verifier model to catch uncertainty or factual gaps."
            )
            in_tok, out_tok = 290, 92

        scale_tokens = 1.0 if tier == "small" else (1.4 if tier == "medium" else 2.2)
        adj_in = int(round(in_tok * scale_tokens))
        adj_out = int(round(out_tok * scale_tokens))
        latency_ms = int(round(ttft + adj_out * (1.2 if tier == "small" else 5.5 if tier == "medium" else 11.0)))
        cost_usd = calculate_cost_usd(adj_in, adj_out, input_cost_per_1m_usd, output_cost_per_1m_usd)

        return ProviderExecutionResult(
            text=text,
            model_id=model_id,
            provider=self.provider_name,
            input_tokens=adj_in,
            output_tokens=adj_out,
            latency_ms=latency_ms,
            cost_usd=cost_usd,
            finish_reason="stop",
            token_source="simulated_offline",
        )


def _passes_case(case: BenchmarkCase, answer_text: str) -> bool:
    lower = (answer_text or "").lower()
    return all(kw.lower() in lower for kw in case.expected_keywords)


async def _run_fixed_heavy_case(
    *,
    case: BenchmarkCase,
    db: Session,
    models: List[ModelSpec],
    registry: ProviderRegistry,
    retriever: RagRetriever,
) -> dict:
    """Fixed Heavy Pipeline: ALWAYS runs RAG + Tools + Strongest configured model + Second-model verification."""
    configured_models = [
        m for m in models if m.is_enabled and registry.is_provider_configured(m.provider)
    ]
    if not configured_models:
        raise ProviderConfigError("No configured model providers available for fixed pipeline.")
    configured_models.sort(key=lambda m: m.capability_score, reverse=True)
    heavy = configured_models[0]
    verifier = configured_models[1] if len(configured_models) > 1 else heavy

    rag_res = retriever.retrieve(query=case.prompt, db=db, top_k=4)
    math_res = run_math_solver(case.prompt)
    code_res = run_code_validator(case.prompt)

    prompt_parts = []
    if rag_res.chunks:
        prompt_parts.append("KNOWLEDGE:\n" + "\n".join(c.text for c in rag_res.chunks))
    if math_res.invoked:
        prompt_parts.append(f"MATH: {math_res.result_text}")
    if code_res.invoked:
        prompt_parts.append(f"CODE: {code_res.summary}")
    prompt_parts.append(f"REQUEST:\n{case.prompt}")
    full_prompt = "\n\n".join(prompt_parts)

    exec1 = registry.get(heavy.provider)
    res1 = await exec1.execute(
        model_id=heavy.model_id,
        prompt=full_prompt,
        max_output_tokens=1536,
        input_cost_per_1m_usd=heavy.input_cost_per_1m_usd,
        output_cost_per_1m_usd=heavy.output_cost_per_1m_usd,
    )
    exec2 = registry.get(verifier.provider)
    res2 = await exec2.execute(
        model_id=verifier.model_id,
        prompt=f"{full_prompt}\n\nVERIFY DRAFT:\n{res1.text}",
        max_output_tokens=1536,
        input_cost_per_1m_usd=verifier.input_cost_per_1m_usd,
        output_cost_per_1m_usd=verifier.output_cost_per_1m_usd,
    )

    total_latency = rag_res.latency_ms + math_res.latency_ms + code_res.latency_ms + res1.latency_ms + res2.latency_ms
    total_tokens = res1.input_tokens + res1.output_tokens + res2.input_tokens + res2.output_tokens
    total_cost = round(res1.cost_usd + res2.cost_usd, 8)
    complexity = estimate_complexity(case.prompt, has_knowledge_base_docs=True)
    conf = evaluate_confidence(
        query=case.prompt,
        answer_text=res2.text,
        complexity=complexity,
        rag_chunks=rag_res.chunks,
        math_result=math_res,
        code_result=code_res,
        tier_used=verifier.tier,
    )
    return {
        "pipeline": "fixed_heavy",
        "model_used": f"{heavy.display_name} -> {verifier.display_name}",
        "components_executed": 5,
        "escalated": False,
        "latency_ms": total_latency,
        "tokens_total": total_tokens,
        "cost_usd": total_cost,
        "confidence_score": conf.score,
        "passed": _passes_case(case, res2.text),
    }


async def run_benchmark_suite(
    *,
    db: Session,
    requested_mode: str = "auto",
    settings: Optional[Settings] = None,
    registry: Optional[ProviderRegistry] = None,
) -> BenchmarkRun:
    """Execute Fixed Heavy Pipeline vs Adaptive NeuroRoute across the standard test suite."""
    cfg = settings or get_settings()
    live_registry = registry or get_provider_registry()
    any_live = any(live_registry.configured_status().values())

    if requested_mode == "live":
        if not any_live:
            raise ProviderConfigError(
                "Live benchmark requires at least one configured API key (GEMINI_API_KEY, GROQ_API_KEY, or OPENAI_API_KEY)."
            )
        mode = "live"
        active_registry = live_registry
    elif requested_mode == "simulated_offline" or (requested_mode == "auto" and not any_live):
        mode = "simulated_offline"
        models_map = {m.model_id: m for m in db.query(ModelSpec).all()}
        active_registry = ProviderRegistry(
            executors={
                "google": _OfflineReferenceExecutor("google", models_map),
                "groq": _OfflineReferenceExecutor("groq", models_map),
                "openai": _OfflineReferenceExecutor("openai", models_map),
            }
        )
    else:
        mode = "live"
        active_registry = live_registry

    models = db.query(ModelSpec).all()
    retriever = RagRetriever()
    adaptive_pipeline = AdaptiveInferencePipeline(registry=active_registry, retriever=retriever, settings=cfg)

    fixed_rows: List[dict] = []
    adaptive_rows: List[dict] = []

    for case in BENCHMARK_CASES:
        fixed_metrics = await _run_fixed_heavy_case(
            case=case,
            db=db,
            models=models,
            registry=active_registry,
            retriever=retriever,
        )
        fixed_rows.append({"case": case, **fixed_metrics})

        adaptive_out = await adaptive_pipeline.run(db=db, query=case.prompt)
        trace = adaptive_out.trace
        executed_components = sum(1 for step in trace.steps if step.status in ("ok", "escalated"))
        adaptive_rows.append(
            {
                "case": case,
                "pipeline": "adaptive_neuroroute",
                "model_used": trace.final_model_name,
                "components_executed": executed_components,
                "escalated": trace.escalated,
                "early_stopped": trace.early_stopped,
                "latency_ms": trace.total_latency_ms,
                "tokens_total": trace.total_input_tokens + trace.total_output_tokens,
                "cost_usd": trace.total_cost_usd,
                "confidence_score": trace.final_confidence.score,
                "passed": _passes_case(case, adaptive_out.answer_text),
            }
        )

    n = max(1, len(BENCHMARK_CASES))
    avg_lat_fixed = round(sum(r["latency_ms"] for r in fixed_rows) / n, 1)
    avg_lat_adapt = round(sum(r["latency_ms"] for r in adaptive_rows) / n, 1)
    tot_cost_fixed = round(sum(r["cost_usd"] for r in fixed_rows), 8)
    tot_cost_adapt = round(sum(r["cost_usd"] for r in adaptive_rows), 8)
    avg_tok_fixed = round(sum(r["tokens_total"] for r in fixed_rows) / n, 1)
    avg_tok_adapt = round(sum(r["tokens_total"] for r in adaptive_rows) / n, 1)

    lat_reduction = round(((avg_lat_fixed - avg_lat_adapt) / max(1.0, avg_lat_fixed)) * 100.0, 1)
    cost_reduction = round(((tot_cost_fixed - tot_cost_adapt) / max(1e-9, tot_cost_fixed)) * 100.0, 1)
    tok_reduction = round(((avg_tok_fixed - avg_tok_adapt) / max(1.0, avg_tok_fixed)) * 100.0, 1)

    summary = {
        "mode": mode,
        "cases_count": len(BENCHMARK_CASES),
        "avg_latency_fixed_ms": avg_lat_fixed,
        "avg_latency_adaptive_ms": avg_lat_adapt,
        "latency_reduction_pct": lat_reduction,
        "total_cost_fixed_usd": tot_cost_fixed,
        "total_cost_adaptive_usd": tot_cost_adapt,
        "cost_reduction_pct": cost_reduction,
        "avg_tokens_fixed": avg_tok_fixed,
        "avg_tokens_adaptive": avg_tok_adapt,
        "token_reduction_pct": tok_reduction,
        "fixed_pass_rate": round(sum(1 for r in fixed_rows if r["passed"]) / n, 3),
        "adaptive_pass_rate": round(sum(1 for r in adaptive_rows if r["passed"]) / n, 3),
        "escalation_rate": round(sum(1 for r in adaptive_rows if r["escalated"]) / n, 3),
        "early_stop_rate": round(sum(1 for r in adaptive_rows if r["early_stopped"]) / n, 3),
    }

    run_row = BenchmarkRun(
        run_uid=uuid.uuid4().hex[:12],
        mode=mode,
        total_cases=len(BENCHMARK_CASES),
        summary=summary,
    )
    db.add(run_row)
    db.flush()

    for row in fixed_rows + adaptive_rows:
        case = row["case"]
        db.add(
            BenchmarkResult(
                run_id=run_row.id,
                case_id=case.case_id,
                difficulty=case.difficulty,
                prompt=case.prompt,
                pipeline=row["pipeline"],
                model_used=row["model_used"],
                components_executed=row["components_executed"],
                escalated=row["escalated"],
                latency_ms=row["latency_ms"],
                tokens_total=row["tokens_total"],
                cost_usd=row["cost_usd"],
                confidence_score=row["confidence_score"],
                passed=row["passed"],
            )
        )

    db.commit()
    db.refresh(run_row)
    return run_row
