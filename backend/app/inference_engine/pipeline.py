from __future__ import annotations

import inspect
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database.meta_cache import get_metadata_cache
from app.database.models import KnowledgeDocument, ModelSpec, ScoringPolicy
from app.inference_engine.complexity_estimator import estimate_complexity
from app.inference_engine.confidence_checker import evaluate_confidence
from app.inference_engine.graph_planner import build_execution_plan, evaluate_approval_requirement
from app.inference_engine.prompt_cache import (
    CacheHitResult,
    PromptCacheService,
    build_scope_key,
    get_prompt_cache,
    is_cacheable_request,
)
from app.inference_engine.schemas import (
    ApprovalRequiredError,
    ConfidenceReport,
    ExecutionPlan,
    ExecutionStepRecord,
    GraphEdge,
    GraphNode,
    RouteTrace,
)
from app.providers.base import AttachmentPayload, ProviderConfigError, ProviderExecutionError
from app.providers.registry import ProviderRegistry, get_provider_registry
from app.rag_engine.retriever import RagRetriever, RagSearchResult, RetrievedChunk
from app.tools.code_tool import CodeCheckResult, run_code_validator
from app.tools.file_parser import ParsedAttachment
from app.tools.math_tool import MathToolResult, run_math_solver
from app.tools.web_tool import WebLookupResult, run_web_lookup


@dataclass
class PipelineOutput:
    """Final output returned by AdaptiveInferencePipeline.run()."""

    answer_text: str
    trace: RouteTrace


def format_history_context(
    history: List[Dict[str, str]],
    recent_turns: int = 4,
    max_chars_per_turn: int = 550,
) -> Optional[str]:
    """Keep recent turns in full and compact older turns into a concise bulleted summary."""
    if not history:
        return None
    blocks: List[str] = []
    if len(history) > recent_turns:
        older = history[:-recent_turns]
        sampled = older[-6:]
        summary_lines = [
            f"- {item.get('role', 'user').upper()}: {' '.join((item.get('content') or '').split())[:120]}"
            for item in sampled
        ]
        blocks.append(
            f"EARLIER CONVERSATION SUMMARY ({len(older)} earlier messages compacted):\n"
            + "\n".join(summary_lines)
        )
    recent = history[-recent_turns:]
    convo_lines = [
        f"{item.get('role', 'user').upper()}: {(item.get('content') or '')[:max_chars_per_turn]}"
        for item in recent
    ]
    blocks.append("RECENT CONVERSATION CONTEXT:\n" + "\n".join(convo_lines))
    return "\n\n".join(blocks)


class AdaptiveInferencePipeline:
    """Executes Input -> Complexity -> Graph Plan -> Tools/RAG -> Model -> Confidence -> Escalation."""

    def __init__(
        self,
        *,
        registry: Optional[ProviderRegistry] = None,
        retriever: Optional[RagRetriever] = None,
        settings: Optional[Settings] = None,
        prompt_cache: Optional[PromptCacheService] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.registry = registry or get_provider_registry()
        self.retriever = retriever or RagRetriever()
        self.prompt_cache = prompt_cache or get_prompt_cache()

    def _build_cache_hit_output(
        self,
        *,
        hit: CacheHitResult,
        complexity: ComplexityAnalysis,
        scope_key: str,
        fast_latency_ms: int,
    ) -> PipelineOutput:
        entry = hit.entry
        match_pct = int(round(hit.similarity * 100))
        match_desc = "Exact match (100%)" if hit.match_type == "exact" else f"Semantic match ({match_pct}%)"

        nodes = [
            GraphNode(id="input", label="User Input", kind="input", status="executed", detail=entry.query_category),
            GraphNode(
                id="cache",
                label="Cache Hit",
                kind="cache",
                status="cached",
                latency_ms=fast_latency_ms,
                cost_usd=0.0,
                detail=f"{match_desc} • $0.00",
            ),
            GraphNode(
                id="estimator",
                label="Complexity Estimator",
                kind="estimator",
                status="pruned",
                detail="Bypassed via Cache Hit",
            ),
            GraphNode(id="rag", label="RAG Retriever", kind="rag", status="pruned", detail="Bypassed via Cache Hit"),
            GraphNode(id="tools", label="Deterministic Tools", kind="tool", status="pruned", detail="Bypassed via Cache Hit"),
            GraphNode(
                id="primary_model",
                label=entry.model_name,
                kind="model",
                status="pruned",
                detail="Skipped ($0.00 saved)",
            ),
            GraphNode(id="confidence", label="Confidence Gate", kind="confidence", status="pruned", detail="Cached verified confidence"),
            GraphNode(id="verifier", label="Verifier Model", kind="verifier", status="pruned", detail="Bypassed via Cache Hit"),
            GraphNode(
                id="output",
                label="Cached Output",
                kind="output",
                status="executed",
                latency_ms=fast_latency_ms,
                cost_usd=0.0,
                detail=f"Served in {fast_latency_ms}ms ($0.00)",
            ),
        ]
        edges = [
            GraphEdge(id="e-in-cache", source="input", target="cache", active=True),
            GraphEdge(
                id="e-cache-out",
                source="cache",
                target="output",
                label=f"Fast Path ({fast_latency_ms}ms · $0.00)",
                active=True,
            ),
            GraphEdge(id="e-cache-est", source="cache", target="estimator", active=False),
            GraphEdge(id="e-est-rag", source="estimator", target="rag", active=False),
            GraphEdge(id="e-est-tools", source="estimator", target="tools", active=False),
            GraphEdge(id="e-rag-model", source="rag", target="primary_model", active=False),
            GraphEdge(id="e-tools-model", source="tools", target="primary_model", active=False),
            GraphEdge(id="e-est-model", source="estimator", target="primary_model", active=False),
            GraphEdge(id="e-model-conf", source="primary_model", target="confidence", active=False),
            GraphEdge(id="e-conf-ver", source="confidence", target="verifier", active=False),
            GraphEdge(id="e-conf-out", source="confidence", target="output", active=False),
            GraphEdge(id="e-ver-out", source="verifier", target="output", active=False),
        ]

        plan = ExecutionPlan(
            selected_model_id=entry.model_id,
            selected_model_name=entry.model_name,
            selected_provider=entry.provider,
            selected_tier=entry.tier,
            use_rag=False,
            use_vision=False,
            use_audio=False,
            tools_to_invoke=[],
            verify_with_second_model=False,
            allocated_max_tokens=0,
            allocated_budget_usd=0.0,
            stopping_rule="prompt_cache_fast_path",
            confidence_threshold=0.75,
            ranking_priority="cache_fast_path",
            manual_model_override=scope_key.replace("model:", "", 1) if scope_key.startswith("model:") else None,
            weights={},
            scored_candidates=[],
            nodes=nodes,
            edges=edges,
        )
        conf = ConfidenceReport(
            score=entry.confidence_score,
            threshold=0.75,
            passed=True,
            should_escalate=False,
            early_stopped=True,
            reasons=[f"Served from verified {hit.match_type} prompt cache ({match_pct}% match)"],
            signals={"cache_hit": True, "match_type": hit.match_type, "similarity": hit.similarity},
        )
        steps = [
            ExecutionStepRecord(
                step_name=f"Prompt Cache Fast Path ({hit.match_type.title()})",
                component_type="cache",
                status="cached",
                latency_ms=fast_latency_ms,
                tokens_in=0,
                tokens_out=0,
                cost_usd=0.0,
                detail=f"{match_desc}; bypassed LLM execution (originally verified by {entry.model_name})",
            )
        ]
        trace = RouteTrace(
            complexity=complexity,
            plan=plan,
            initial_confidence=conf,
            final_confidence=conf,
            steps=steps,
            rag_chunks_used=[],
            cache_hit=True,
            cache_match_type=hit.match_type,
            cache_similarity=hit.similarity,
            cache_entry_uid=entry.cache_uid,
            escalated=False,
            final_model_id=entry.model_id,
            final_model_name=entry.model_name,
            final_provider=entry.provider,
            final_tier=entry.tier,
            early_stopped=True,
            ttft_ms=fast_latency_ms,
            total_latency_ms=fast_latency_ms,
            total_input_tokens=0,
            total_output_tokens=0,
            total_cost_usd=0.0,
            graph_nodes=nodes,
            graph_edges=edges,
        )
        return PipelineOutput(answer_text=entry.answer_text, trace=trace)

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
        rag_invoked: bool = False,
        rag_confidence: str = "none",
        rag_total_chunks: int = 0,
    ) -> str:
        sections: List[str] = []

        if history:
            history_block = format_history_context(history, recent_turns=4, max_chars_per_turn=550)
            if history_block:
                sections.append(history_block)

        if rag_chunks:
            chunk_lines = [
                f"[Source: {c.source_name} | chunk #{c.chunk_index} | score={c.score}]\n{c.text}"
                for c in rag_chunks
            ]
            prefix = "RETRIEVED KNOWLEDGE & DOCUMENT EXCERPTS"
            if rag_confidence == "low":
                prefix += " (LOW MATCH CONFIDENCE — quote only facts explicitly supported below)"
            sections.append(f"{prefix}:\n" + "\n\n".join(chunk_lines))
        elif rag_invoked:
            sections.append(
                f"DOCUMENT SEARCH NOTE:\nKnowledge base / uploaded document search checked {rag_total_chunks} "
                "chunk(s) and found NO matching passages. Do NOT guess or invent document details; clearly inform "
                "the user that the provided documents do not contain this information."
            )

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

        extraction_warnings = [
            f"- {item.extraction_warning}"
            for item in attachments
            if getattr(item, "extraction_warning", "")
        ]
        if extraction_warnings:
            sections.append("FILE EXTRACTION WARNINGS:\n" + "\n".join(extraction_warnings))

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
        budget_override_usd: Optional[float] = None,
        approved: bool = False,
        downgrade_cheap: bool = False,
        on_event: Optional[Callable[[Dict[str, Any]], Awaitable[None]]] = None,
    ) -> PipelineOutput:
        pipeline_start = time.perf_counter()
        parsed_items = attachments or []
        steps: List[ExecutionStepRecord] = []

        async def _emit(payload: Dict[str, Any]) -> None:
            if on_event is not None:
                await on_event(payload)

        # Stage 0: Ultra-fast Exact / Semantic Prompt Cache Lookup (< 15ms, $0.00)
        complexity_pre = estimate_complexity(query, parsed_items, has_knowledge_base_docs=True)
        scope_key = build_scope_key(model_override)
        cacheable = is_cacheable_request(
            query=query,
            attachments=parsed_items,
            history=history or [],
            complexity=complexity_pre,
        )
        cache_miss_ms = 0
        if cacheable:
            cache_lookup_start = time.perf_counter()
            cache_hit = self.prompt_cache.lookup(db=db, query=query, scope_key=scope_key)
            if cache_hit is not None:
                fast_latency_ms = max(1, int(round((time.perf_counter() - pipeline_start) * 1000)))
                output = self._build_cache_hit_output(
                    hit=cache_hit,
                    complexity=complexity_pre,
                    scope_key=scope_key,
                    fast_latency_ms=fast_latency_ms,
                )
                match_pct = int(round(cache_hit.similarity * 100))
                await _emit({
                    "type": "stage",
                    "stage": "cache",
                    "status": "done",
                    "label": f"Cache Hit ({cache_hit.match_type} {match_pct}%) • {fast_latency_ms}ms • $0.00",
                })
                await _emit({"type": "token", "delta": output.answer_text})
                self.prompt_cache.flush_hit_db(db, cache_hit.entry.cache_uid)
                return output
            cache_miss_ms = max(1, int(round((time.perf_counter() - cache_lookup_start) * 1000)))
            steps.append(
                ExecutionStepRecord(
                    step_name="Prompt Cache Lookup",
                    component_type="cache",
                    status="pruned",
                    latency_ms=cache_miss_ms,
                    detail="Cache miss — continuing adaptive inference",
                )
            )
        else:
            steps.append(
                ExecutionStepRecord(
                    step_name="Prompt Cache Lookup",
                    component_type="cache",
                    status="pruned",
                    latency_ms=0,
                    detail="Cache bypassed (attachments, live web lookup, or follow-up turn)",
                )
            )

        # Stage 1 & 2: Complexity estimation (reads pre-warmed metadata cache for 0ms DB overhead)
        est_start = time.perf_counter()
        models, policy, has_kb = get_metadata_cache().get_bundle(db, priority_override=priority_override)
        complexity = estimate_complexity(
            query,
            parsed_items,
            has_knowledge_base_docs=has_kb,
            history=history,
        )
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

        # Stage 3: Model/Tool Graph Generation
        doc_chars = sum(len(item.extracted_text or "") for item in parsed_items if item.modality == "document")
        history_chars = sum(len(h.get("content", "")) for h in (history or [])[-6:])
        est_in_tokens = max(
            80,
            (len(query) + min(doc_chars, 6000) + min(history_chars, 3600)) // 4
            + (160 if complexity.requires_rag else 60),
        )
        user_budget_usd = max(
            0.0001,
            float(
                budget_override_usd
                if budget_override_usd is not None
                else (
                    getattr(policy, "max_budget_per_query_usd", None)
                    or self.settings.default_execution_budget_usd
                )
            ),
        )
        approval_mode = str(getattr(policy, "approval_mode", "auto") or "auto")

        if approved and not downgrade_cheap:
            plan = build_execution_plan(
                complexity=complexity,
                models=models,
                registry=self.registry,
                policy=policy,
                confidence_threshold_override=confidence_threshold_override,
                default_budget_usd=self.settings.default_execution_budget_usd,
                budget_override_usd=budget_override_usd,
                estimated_input_tokens=est_in_tokens,
                downgrade_cheap=False,
                model_override=model_override,
                enforce_budget=False,
            )
        elif downgrade_cheap:
            plan = build_execution_plan(
                complexity=complexity,
                models=models,
                registry=self.registry,
                policy=policy,
                confidence_threshold_override=confidence_threshold_override,
                default_budget_usd=self.settings.default_execution_budget_usd,
                budget_override_usd=budget_override_usd,
                estimated_input_tokens=est_in_tokens,
                downgrade_cheap=True,
                model_override=model_override,
                enforce_budget=True,
            )
        else:
            ideal_plan = build_execution_plan(
                complexity=complexity,
                models=models,
                registry=self.registry,
                policy=policy,
                confidence_threshold_override=confidence_threshold_override,
                default_budget_usd=self.settings.default_execution_budget_usd,
                budget_override_usd=budget_override_usd,
                estimated_input_tokens=est_in_tokens,
                downgrade_cheap=False,
                model_override=model_override,
                enforce_budget=False,
            )
            approval_details = evaluate_approval_requirement(
                approval_mode=approval_mode,
                approved=approved,
                downgrade_cheap=downgrade_cheap,
                planned_models=[
                    (ideal_plan.selected_model_id, ideal_plan.selected_model_name, ideal_plan.selected_tier)
                ],
                tools=ideal_plan.tools_to_invoke,
                verify_with_second_model=ideal_plan.verify_with_second_model,
                estimated_cost_usd=ideal_plan.estimated_cost_usd,
                budget_cap_usd=user_budget_usd,
                models=models,
                mode="standard",
            )
            if approval_details is not None:
                raise ApprovalRequiredError(approval_details)

            if ideal_plan.estimated_cost_usd <= user_budget_usd:
                plan = ideal_plan
                plan.allocated_budget_usd = round(user_budget_usd, 6)
            else:
                plan = build_execution_plan(
                    complexity=complexity,
                    models=models,
                    registry=self.registry,
                    policy=policy,
                    confidence_threshold_override=confidence_threshold_override,
                    default_budget_usd=self.settings.default_execution_budget_usd,
                    budget_override_usd=budget_override_usd,
                    estimated_input_tokens=est_in_tokens,
                    downgrade_cheap=False,
                    model_override=model_override,
                    enforce_budget=True,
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
        rag_res = RagSearchResult()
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
                    detail=(
                        f"Retrieved {len(rag_chunks)} chunks from {rag_res.total_corpus_chunks} corpus chunks "
                        f"(confidence={rag_res.retrieval_confidence}, top_score={rag_res.top_score:.2f})"
                    ),
                )
            )
            await _emit({
                "type": "stage",
                "stage": "rag",
                "status": "done",
                "label": f"BM25 RAG: {len(rag_chunks)} chunk(s) • {rag_res.retrieval_confidence} match ({rag_latency_ms}ms)",
            })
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
            rag_invoked=rag_res.invoked,
            rag_confidence=rag_res.retrieval_confidence,
            rag_total_chunks=rag_res.total_corpus_chunks,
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

        # Self-optimization telemetry update (single DB update + L1 sync)
        get_metadata_cache().record_model_telemetry(
            db,
            primary_spec.model_id,
            escalated=bool(escalated and initial_conf.should_escalate),
            early_stopped=early_stopped,
        )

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

        # Store high-confidence, non-escalated-pending answer in Exact/Semantic Prompt Cache
        cache_entry_uid: Optional[str] = None
        if (
            cacheable
            and final_conf.score >= max(0.75, plan.confidence_threshold)
            and not final_conf.should_escalate
            and (final_text or "").strip()
        ):
            stored = self.prompt_cache.store(
                db=db,
                query=query,
                scope_key=scope_key,
                requires_rag=complexity.requires_rag,
                answer_text=final_text,
                model_id=final_spec.model_id,
                model_name=final_spec.display_name,
                provider=final_spec.provider,
                tier=final_spec.tier,
                complexity=complexity,
                confidence_score=final_conf.score,
            )
            if stored is not None:
                cache_entry_uid = stored.cache_uid

        wall_clock_ms = max(1, int(round((time.perf_counter() - pipeline_start) * 1000)))
        component_latency_sum = (
            cache_miss_ms + est_ms + rag_latency_ms + tools_latency_ms + primary_result.latency_ms + verifier_latency_ms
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
            cache_hit=False,
            cache_entry_uid=cache_entry_uid,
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
