from __future__ import annotations

import inspect
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database.models import KnowledgeDocument, ModelSpec, ScoringPolicy
from app.inference_engine.complexity_estimator import estimate_complexity
from app.inference_engine.confidence_checker import evaluate_confidence
from app.inference_engine.graph_planner import build_execution_plan
from app.inference_engine.schemas import (
    ConfidenceReport,
    ExecutionPlan,
    ExecutionStepRecord,
    GraphEdge,
    GraphNode,
    RouteTrace,
)
from app.providers.base import AttachmentPayload, ProviderConfigError, ProviderExecutionError
from app.providers.registry import ProviderRegistry, get_provider_registry
from app.rag_engine.retriever import RagRetriever, RetrievedChunk
from app.tools.code_tool import CodeCheckResult, run_code_validator
from app.tools.file_parser import ParsedAttachment
from app.tools.math_tool import MathToolResult, run_math_solver
from app.tools.web_tool import WebLookupResult, run_web_lookup


@dataclass
class PipelineOutput:
    """Final output returned by AdaptiveInferencePipeline.run()."""

    answer_text: str
    trace: RouteTrace


class AdaptiveInferencePipeline:
    """Executes Input -> Complexity -> Graph Plan -> Tools/RAG -> Model -> Confidence -> Escalation."""

    def __init__(
        self,
        *,
        registry: Optional[ProviderRegistry] = None,
        retriever: Optional[RagRetriever] = None,
        settings: Optional[Settings] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.registry = registry or get_provider_registry()
        self.retriever = retriever or RagRetriever()

    def _build_augmented_prompt(
        self,
        *,
        query: str,
        history: List[Dict[str, str]],
        rag_chunks: List[RetrievedChunk],
        math_res: MathToolResult,
        code_res: CodeCheckResult,
        web_res: WebLookupResult,
        attachments: List[ParsedAttachment],
    ) -> str:
        sections: List[str] = []

        if history:
            recent = history[-6:]
            convo_lines = [f"{item['role'].upper()}: {item['content'][:600]}" for item in recent]
            sections.append("CONVERSATION CONTEXT:\n" + "\n".join(convo_lines))

        if rag_chunks:
            chunk_lines = [
                f"[Source: {c.source_name} | chunk #{c.chunk_index} | score={c.score}]\n{c.text}"
                for c in rag_chunks
            ]
            sections.append("RETRIEVED KNOWLEDGE & DOCUMENT EXCERPTS:\n" + "\n\n".join(chunk_lines))

        tool_notes: List[str] = []
        if math_res.invoked:
            tool_notes.append(f"- Math Solver Tool ({math_res.status}): {math_res.result_text}")
        if code_res.invoked:
            tool_notes.append(f"- Code Validator Tool ({code_res.status}, {code_res.language}): {code_res.summary}")
        if web_res.invoked and web_res.status == "ok":
            tool_notes.append(f"- Live Web Lookup ({web_res.title or web_res.search_query}): {web_res.summary}")
        if tool_notes:
            sections.append("DETERMINISTIC TOOL & EXTERNAL KNOWLEDGE OUTPUTS:\n" + "\n".join(tool_notes))

        media_notes = [
            f"- Attached {item.modality}: {item.filename} ({item.content_type})"
            for item in attachments
            if item.modality in ("image", "audio")
        ]
        if media_notes:
            sections.append("ATTACHED MULTIMODAL MEDIA:\n" + "\n".join(media_notes))

        sections.append(f"USER REQUEST:\n{query}")
        return "\n\n".join(sections)

    def _update_dag_after_execution(
        self,
        *,
        plan: ExecutionPlan,
        rag_latency_ms: int,
        rag_chunks: List[RetrievedChunk],
        tools_latency_ms: int,
        tools_ran: List[str],
        primary_latency_ms: int,
        primary_cost_usd: float,
        initial_conf: ConfidenceReport,
        escalated: bool,
        verifier_latency_ms: int,
        verifier_cost_usd: float,
        early_stopped: bool,
    ) -> Tuple[List[GraphNode], List[GraphEdge]]:
        nodes = [node.model_copy(deep=True) for node in plan.nodes]
        edges = [edge.model_copy(deep=True) for edge in plan.edges]

        for node in nodes:
            if node.id == "rag":
                node.status = "executed" if plan.use_rag else "pruned"
                node.latency_ms = rag_latency_ms
                if plan.use_rag:
                    node.detail = f"{len(rag_chunks)} relevant chunk(s) retrieved"
            elif node.id == "tools":
                node.status = "executed" if tools_ran else "pruned"
                node.latency_ms = tools_latency_ms
                if tools_ran:
                    node.detail = ", ".join(tools_ran)
            elif node.id == "primary_model":
                node.status = "executed"
                node.latency_ms = primary_latency_ms
                node.cost_usd = primary_cost_usd
            elif node.id == "confidence":
                node.status = "executed"
                node.detail = f"Score {initial_conf.score:.2f} (threshold {initial_conf.threshold:.2f})"
            elif node.id == "verifier":
                if escalated:
                    node.status = "escalated"
                    node.latency_ms = verifier_latency_ms
                    node.cost_usd = verifier_cost_usd
                    node.detail = f"Escalated from {plan.selected_model_name}"
                else:
                    node.status = "pruned"
                    if plan.manual_model_override:
                        node.detail = "Skipped: manual model selected"
                    else:
                        node.detail = "Pruned after high confidence" if early_stopped else "No verifier triggered"
            elif node.id == "output":
                node.status = "executed"
                node.detail = "Verified final answer" if escalated else "Early-stopped optimal output"

        for edge in edges:
            if edge.id == "e-conf-ver":
                edge.active = escalated
            elif edge.id == "e-ver-out":
                edge.active = escalated
            elif edge.id == "e-conf-out":
                edge.active = not escalated

        return nodes, edges

    async def run(
        self,
        *,
        db: Session,
        query: str,
        attachments: Optional[List[ParsedAttachment]] = None,
        history: Optional[List[Dict[str, str]]] = None,
        priority_override: Optional[str] = None,
        model_override: Optional[str] = None,
        confidence_threshold_override: Optional[float] = None,
        on_event: Optional[Callable[[Dict[str, Any]], Awaitable[None]]] = None,
    ) -> PipelineOutput:
        pipeline_start = time.perf_counter()
        parsed_items = attachments or []
        steps: List[ExecutionStepRecord] = []

        async def _emit(payload: Dict[str, Any]) -> None:
            if on_event is not None:
                await on_event(payload)

        # Stage 1 & 2: Complexity estimation
        est_start = time.perf_counter()
        has_kb = db.query(KnowledgeDocument.id).first() is not None
        complexity = estimate_complexity(query, parsed_items, has_knowledge_base_docs=has_kb)
        est_ms = max(1, int(round((time.perf_counter() - est_start) * 1000)))
        steps.append(
            ExecutionStepRecord(
                step_name="Complexity Estimator",
                component_type="estimator",
                status="ok",
                latency_ms=est_ms,
                detail=f"Difficulty={complexity.difficulty} ({complexity.score:.2f}); category={complexity.query_category}",
            )
        )
        await _emit({
            "type": "stage",
            "stage": "estimator",
            "status": "done",
            "label": f"Complexity: {complexity.difficulty} ({complexity.score:.2f}) • {complexity.query_category}",
        })

        # Load models & policy
        models = db.query(ModelSpec).all()
        if priority_override:
            policy = db.query(ScoringPolicy).filter(ScoringPolicy.priority_name == priority_override).first()
        else:
            policy = db.query(ScoringPolicy).filter(ScoringPolicy.is_default.is_(True)).first()

        # Stage 3: Model/Tool Graph Generation
        plan = build_execution_plan(
            complexity=complexity,
            models=models,
            registry=self.registry,
            policy=policy,
            confidence_threshold_override=confidence_threshold_override,
            default_budget_usd=self.settings.default_execution_budget_usd,
            model_override=model_override,
        )

        model_lookup: Dict[str, ModelSpec] = {m.model_id: m for m in models}
        primary_spec = model_lookup[plan.selected_model_id]

        # Ensure provider key exists cleanly before running model calls
        if not self.registry.is_provider_configured(primary_spec.provider):
            raise ProviderConfigError(
                f"Selected model '{primary_spec.display_name}' ({primary_spec.provider}) cannot run because "
                f"no API key is configured for '{primary_spec.provider}'. Add GEMINI_API_KEY and/or GROQ_API_KEY in backend/.env."
            )

        # Stage 4a: Optional RAG Retrieval
        rag_chunks: List[RetrievedChunk] = []
        rag_latency_ms = 0
        if plan.use_rag:
            await _emit({"type": "stage", "stage": "rag", "status": "running", "label": "Searching Knowledge Base & documents (BM25)..."})
            inline_docs = [
                (item.filename, item.extracted_text)
                for item in parsed_items
                if item.modality == "document" and item.extracted_text
            ]
            rag_res = self.retriever.retrieve(query=query, db=db, inline_documents=inline_docs, top_k=4)
            rag_chunks = rag_res.chunks
            rag_latency_ms = rag_res.latency_ms
            steps.append(
                ExecutionStepRecord(
                    step_name="BM25 RAG Retriever",
                    component_type="rag",
                    status="ok",
                    latency_ms=rag_latency_ms,
                    detail=f"Retrieved {len(rag_chunks)} chunks from {rag_res.total_corpus_chunks} total corpus chunks",
                )
            )
            await _emit({"type": "stage", "stage": "rag", "status": "done", "label": f"BM25 RAG: {len(rag_chunks)} chunk(s) ({rag_latency_ms}ms)"})
        else:
            steps.append(
                ExecutionStepRecord(
                    step_name="BM25 RAG Retriever",
                    component_type="rag",
                    status="pruned",
                    latency_ms=0,
                    detail="Pruned: query does not require document or KB retrieval",
                )
            )

        # Stage 4b: Optional Deterministic & External Tools
        math_res = MathToolResult()
        code_res = CodeCheckResult()
        web_res = WebLookupResult()
        tools_ran: List[str] = []
        tools_latency_ms = 0

        if "math_solver" in plan.tools_to_invoke:
            math_res = run_math_solver(query)
            if math_res.invoked:
                tools_ran.append("math_solver")
                tools_latency_ms += math_res.latency_ms
                steps.append(
                    ExecutionStepRecord(
                        step_name="Deterministic Math Solver",
                        component_type="tool",
                        status="ok" if math_res.status == "ok" else "error",
                        latency_ms=math_res.latency_ms,
                        detail=math_res.result_text,
                    )
                )

        if "code_validator" in plan.tools_to_invoke:
            code_res = run_code_validator(query)
            if code_res.invoked:
                tools_ran.append("code_validator")
                tools_latency_ms += code_res.latency_ms
                steps.append(
                    ExecutionStepRecord(
                        step_name="Code & JSON Static Validator",
                        component_type="tool",
                        status="ok" if code_res.status == "ok" else "error",
                        latency_ms=code_res.latency_ms,
                        detail=code_res.summary,
                    )
                )

        if "web_lookup" in plan.tools_to_invoke:
            await _emit({"type": "stage", "stage": "tools", "status": "running", "label": "Running live Wikipedia lookup tool..."})
            web_res = await run_web_lookup(query)
            if web_res.invoked:
                tools_ran.append("web_lookup")
                tools_latency_ms += web_res.latency_ms
                steps.append(
                    ExecutionStepRecord(
                        step_name="Live Wikipedia Lookup",
                        component_type="tool",
                        status="ok" if web_res.status == "ok" else "error",
                        latency_ms=web_res.latency_ms,
                        detail=f"{web_res.title or web_res.search_query}: {web_res.summary[:160]}",
                    )
                )

        if tools_ran:
            await _emit({"type": "stage", "stage": "tools", "status": "done", "label": f"Tools ran: {', '.join(tools_ran)} ({tools_latency_ms}ms)"})

        # Prepare attachments for multimodal executors
        provider_attachments = [
            AttachmentPayload(
                filename=item.filename,
                content_type=item.content_type,
                raw_bytes=item.raw_bytes,
                extracted_text=item.extracted_text,
            )
            for item in parsed_items
        ]

        # Stage 5: Execute Primary Model
        augmented_prompt = self._build_augmented_prompt(
            query=query,
            history=history or [],
            rag_chunks=rag_chunks,
            math_res=math_res,
            code_res=code_res,
            web_res=web_res,
            attachments=parsed_items,
        )
        concise_hint = " Be concise, accurate, and direct." if complexity.difficulty in ("easy", "high_risk") else ""
        system_prompt = (
            "You are NeuroRoute, an accurate AI assistant. "
            "Use any retrieved knowledge excerpts, web summaries, or deterministic tool outputs verbatim when relevant. "
            f"If information is uncertain or absent from provided excerpts, state that clearly rather than guessing.{concise_hint}"
        )

        candidate_ids = (
            [plan.selected_model_id]
            if plan.manual_model_override
            else [plan.selected_model_id]
            + [
                c.model_id
                for c in plan.scored_candidates
                if c.eligible and c.api_configured and c.model_id != plan.selected_model_id
            ]
        )

        async def _emit_token(delta: str) -> None:
            await _emit({"type": "token", "delta": delta})

        stream_primary_tokens = (on_event is not None) and (not plan.verify_with_second_model)

        primary_result = None
        last_exec_error: Optional[ProviderExecutionError] = None
        for cid in candidate_ids:
            spec = model_lookup[cid]
            await _emit({
                "type": "stage",
                "stage": "model",
                "status": "running",
                "label": f"Running {spec.display_name} ({spec.provider}/{spec.tier})...",
            })
            try:
                executor = self.registry.get(spec.provider)
                exec_kwargs: Dict[str, Any] = {
                    "model_id": spec.model_id,
                    "prompt": augmented_prompt,
                    "system_prompt": system_prompt,
                    "max_output_tokens": plan.allocated_max_tokens,
                    "temperature": 0.2,
                    "attachments": provider_attachments,
                    "input_cost_per_1m_usd": spec.input_cost_per_1m_usd,
                    "output_cost_per_1m_usd": spec.output_cost_per_1m_usd,
                }
                if stream_primary_tokens and "on_token" in inspect.signature(executor.execute).parameters:
                    exec_kwargs["on_token"] = _emit_token
                primary_result = await executor.execute(**exec_kwargs)
                primary_spec = spec
                break
            except ProviderExecutionError as exc:
                last_exec_error = exc
                if not exc.retryable:
                    raise
                steps.append(
                    ExecutionStepRecord(
                        step_name=f"Primary Retry Fallback ({spec.display_name})",
                        component_type="model",
                        status="error",
                        detail=f"Transient provider error ({exc}); failing over to next eligible model",
                    )
                )
        if primary_result is None:
            raise last_exec_error or ProviderExecutionError("All eligible model candidates failed.")

        steps.append(
            ExecutionStepRecord(
                step_name=f"Primary Model ({primary_spec.display_name})",
                component_type="model",
                status="ok",
                latency_ms=primary_result.latency_ms,
                tokens_in=primary_result.input_tokens,
                tokens_out=primary_result.output_tokens,
                cost_usd=primary_result.cost_usd,
                detail=f"Tier={primary_spec.tier}; provider={primary_spec.provider}",
            )
        )
        await _emit({
            "type": "stage",
            "stage": "model",
            "status": "done",
            "label": f"{primary_spec.display_name} finished ({primary_result.latency_ms}ms)",
        })

        # Stage 6: Confidence Evaluation
        initial_conf = evaluate_confidence(
            query=query,
            answer_text=primary_result.text,
            complexity=complexity,
            threshold=plan.confidence_threshold,
            finish_reason=primary_result.finish_reason,
            rag_chunks=rag_chunks,
            math_result=math_res,
            code_result=code_res,
            web_result=web_res,
            tier_used=primary_spec.tier,
            is_verified=False,
        )
        steps.append(
            ExecutionStepRecord(
                step_name="Confidence Gate",
                component_type="confidence",
                status="ok",
                latency_ms=1,
                detail=f"Score={initial_conf.score:.2f} vs threshold {plan.confidence_threshold:.2f} ({'; '.join(initial_conf.reasons[:2])})",
            )
        )

        # Stage 7: Escalation / Multi-Model Verification or Early Termination
        final_text = primary_result.text
        final_spec = primary_spec
        final_conf = initial_conf
        escalated = False
        escalated_from_model: Optional[str] = None
        verifier_latency_ms = 0
        verifier_cost_usd = 0.0
        total_in = primary_result.input_tokens
        total_out = primary_result.output_tokens
        total_cost = primary_result.cost_usd

        needs_second_model = (
            not plan.manual_model_override
            and (initial_conf.should_escalate or plan.verify_with_second_model)
            and plan.verifier_model_id is not None
        )

        if needs_second_model and plan.verifier_model_id in model_lookup:
            verifier_spec = model_lookup[plan.verifier_model_id]
            budget_headroom = (plan.allocated_budget_usd - total_cost) > 0
            if self.registry.is_provider_configured(verifier_spec.provider) and budget_headroom:
                await _emit({
                    "type": "stage",
                    "stage": "verifier",
                    "status": "running",
                    "label": f"Escalating to {verifier_spec.display_name} for cross-model verification...",
                })
                if stream_primary_tokens:
                    await _emit({"type": "token_reset"})

                verify_prompt = (
                    f"{augmented_prompt}\n\n"
                    f"INITIAL DRAFT FROM {primary_spec.display_name}:\n{primary_result.text}\n\n"
                    "VERIFICATION TASK: Review the initial draft critically against the request, "
                    "retrieved excerpts, and deterministic tool outputs. Fix any inaccuracies and return a crisp, "
                    "complete verified final answer (~150-250 words)."
                )
                try:
                    verifier_executor = self.registry.get(verifier_spec.provider)
                    ver_kwargs: Dict[str, Any] = {
                        "model_id": verifier_spec.model_id,
                        "prompt": verify_prompt,
                        "system_prompt": system_prompt,
                        "max_output_tokens": 560,
                        "temperature": 0.15,
                        "attachments": provider_attachments,
                        "input_cost_per_1m_usd": verifier_spec.input_cost_per_1m_usd,
                        "output_cost_per_1m_usd": verifier_spec.output_cost_per_1m_usd,
                    }
                    if on_event is not None and "on_token" in inspect.signature(verifier_executor.execute).parameters:
                        ver_kwargs["on_token"] = _emit_token
                    verifier_res = await verifier_executor.execute(**ver_kwargs)
                    escalated = True
                    escalated_from_model = primary_spec.display_name
                    verifier_latency_ms = verifier_res.latency_ms
                    verifier_cost_usd = verifier_res.cost_usd
                    total_in += verifier_res.input_tokens
                    total_out += verifier_res.output_tokens
                    total_cost = round(total_cost + verifier_res.cost_usd, 8)
                    final_text = verifier_res.text
                    final_spec = verifier_spec

                    final_conf = evaluate_confidence(
                        query=query,
                        answer_text=final_text,
                        complexity=complexity,
                        threshold=plan.confidence_threshold,
                        finish_reason=verifier_res.finish_reason,
                        rag_chunks=rag_chunks,
                        math_result=math_res,
                        code_result=code_res,
                        web_result=web_res,
                        tier_used=verifier_spec.tier,
                        is_verified=True,
                    )
                    steps.append(
                        ExecutionStepRecord(
                            step_name=f"Verifier / Escalation ({verifier_spec.display_name})",
                            component_type="verifier",
                            status="escalated",
                            latency_ms=verifier_res.latency_ms,
                            tokens_in=verifier_res.input_tokens,
                            tokens_out=verifier_res.output_tokens,
                            cost_usd=verifier_res.cost_usd,
                            detail=f"Escalated from {primary_spec.display_name} -> {verifier_spec.display_name}; new confidence {final_conf.score:.2f}",
                        )
                    )
                    await _emit({
                        "type": "stage",
                        "stage": "verifier",
                        "status": "done",
                        "label": f"Verified by {verifier_spec.display_name} • Confidence {(final_conf.score * 100):.0f}%",
                    })
                except (ProviderExecutionError, ProviderConfigError) as exc:
                    steps.append(
                        ExecutionStepRecord(
                            step_name=f"Verifier Fallback ({verifier_spec.display_name})",
                            component_type="verifier",
                            status="error",
                            detail=f"Escalation skipped due to provider error: {exc}",
                        )
                    )

        early_stopped = (not escalated) and initial_conf.early_stopped

        # Self-optimization telemetry update (automatically adjusts future routing score offsets)
        primary_spec.total_runs = (primary_spec.total_runs or 0) + 1
        if escalated and initial_conf.should_escalate:
            primary_spec.escalation_count = (primary_spec.escalation_count or 0) + 1
            primary_spec.adaptive_score_offset = max(
                -10.0, min(10.0, round((primary_spec.adaptive_score_offset or 0.0) - 0.30, 2))
            )
        elif early_stopped:
            primary_spec.adaptive_score_offset = max(
                -10.0, min(10.0, round((primary_spec.adaptive_score_offset or 0.0) + 0.15, 2))
            )
        db.add(primary_spec)

        if not escalated:
            await _emit({
                "type": "stage",
                "stage": "confidence",
                "status": "done",
                "label": f"Confidence {(final_conf.score * 100):.0f}% • Early Stopped",
            })
            steps.append(
                ExecutionStepRecord(
                    step_name="Termination Gate",
                    component_type="verifier",
                    status="pruned",
                    latency_ms=0,
                    detail=(
                        "Manual model selected; escalation bypassed"
                        if plan.manual_model_override
                        else "Early stop: primary response confidence exceeded threshold"
                    ),
                )
            )

        wall_clock_ms = max(1, int(round((time.perf_counter() - pipeline_start) * 1000)))
        component_latency_sum = (
            est_ms + rag_latency_ms + tools_latency_ms + primary_result.latency_ms + verifier_latency_ms
        )
        total_latency_ms = max(wall_clock_ms, component_latency_sum)
        graph_nodes, graph_edges = self._update_dag_after_execution(
            plan=plan,
            rag_latency_ms=rag_latency_ms,
            rag_chunks=rag_chunks,
            tools_latency_ms=tools_latency_ms,
            tools_ran=tools_ran,
            primary_latency_ms=primary_result.latency_ms,
            primary_cost_usd=primary_result.cost_usd,
            initial_conf=initial_conf,
            escalated=escalated,
            verifier_latency_ms=verifier_latency_ms,
            verifier_cost_usd=verifier_cost_usd,
            early_stopped=early_stopped,
        )

        trace = RouteTrace(
            complexity=complexity,
            plan=plan,
            initial_confidence=initial_conf,
            final_confidence=final_conf,
            steps=steps,
            rag_chunks_used=[
                {
                    "source_name": c.source_name,
                    "chunk_index": c.chunk_index,
                    "score": c.score,
                    "origin": c.origin,
                    "snippet": c.text[:220],
                }
                for c in rag_chunks
            ],
            escalated=escalated,
            escalated_from_model=escalated_from_model,
            final_model_id=final_spec.model_id,
            final_model_name=final_spec.display_name,
            final_provider=final_spec.provider,
            final_tier=final_spec.tier,
            early_stopped=early_stopped,
            ttft_ms=primary_result.ttft_ms or primary_result.latency_ms,
            total_latency_ms=total_latency_ms,
            total_input_tokens=total_in,
            total_output_tokens=total_out,
            total_cost_usd=total_cost,
            graph_nodes=graph_nodes,
            graph_edges=graph_edges,
        )
        return PipelineOutput(answer_text=final_text, trace=trace)
