from __future__ import annotations

import asyncio
import inspect
import re
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, List, Optional

from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database.meta_cache import ModelSnapshot, get_metadata_cache
from app.inference_engine.complexity_estimator import estimate_complexity
from app.inference_engine.confidence_checker import evaluate_confidence
from app.inference_engine.decomposer import SubtaskSpec, _looks_potentially_multi_part, decompose_query
from app.inference_engine.graph_planner import build_execution_plan, evaluate_approval_requirement
from app.inference_engine.pipeline import AdaptiveInferencePipeline, PipelineOutput, format_history_context
from app.inference_engine.prompt_cache import (
    PromptCacheService,
    build_scope_key,
    get_prompt_cache,
    is_cacheable_request,
)
from app.inference_engine.schemas import (
    ApprovalRequiredError,
    ComplexityAnalysis,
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

_MEDIA_REF_RE = re.compile(
    r"\b(?:image|img|photo|picture|screenshot|diagram|chart|audio|voice|recording|clip|attached|look at|see|hear|transcribe)\b",
    re.IGNORECASE,
)


@dataclass
class _PreparedBranch:
    subtask: SubtaskSpec
    complexity: ComplexityAnalysis
    plan: ExecutionPlan
    primary_spec: ModelSnapshot
    rag_chunks: List[RetrievedChunk]
    rag_latency_ms: int
    math_res: MathToolResult
    code_res: CodeCheckResult
    attachments: List[ParsedAttachment]
    rag_invoked: bool = False
    rag_confidence: str = "none"
    rag_total_chunks: int = 0


@dataclass
class _CompletedBranch:
    prepared: _PreparedBranch
    final_spec: ModelSnapshot
    answer_text: str
    latency_ms: int
    ttft_ms: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    confidence_score: float
    escalated: bool
    escalated_from_model: Optional[str]
    tools_ran: List[str]
    web_res: WebLookupResult


class NeuroRoutePlusPipeline:
    """Multi-branch parallel heterogeneous execution engine for NeuroRoute Plus (Beta)."""

    def __init__(
        self,
        *,
        registry: Optional[ProviderRegistry] = None,
        retriever: Optional[RagRetriever] = None,
        prompt_cache: Optional[PromptCacheService] = None,
        settings: Optional[Settings] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.registry = registry or get_provider_registry()
        self.retriever = retriever or RagRetriever()
        self.prompt_cache = prompt_cache or get_prompt_cache()

    async def _execute_branch(
        self,
        *,
        branch: _PreparedBranch,
        models_by_id: Dict[str, ModelSnapshot],
        history: List[Dict[str, str]],
        emit: Callable[[Dict[str, Any]], Awaitable[None]],
    ) -> _CompletedBranch:
        started = time.perf_counter()
        sub = branch.subtask
        spec = branch.primary_spec

        await emit({
            "type": "stage",
            "stage": sub.branch_id,
            "status": "running",
            "label": f"{sub.title} → {spec.display_name} ({spec.tier})",
        })

        web_res = WebLookupResult()
        tools_ran: List[str] = []
        tools_ms = 0
        if branch.math_res.invoked:
            tools_ran.append("math_solver")
            tools_ms += branch.math_res.latency_ms
        if branch.code_res.invoked:
            tools_ran.append("code_validator")
            tools_ms += branch.code_res.latency_ms
        if "web_lookup" in branch.plan.tools_to_invoke:
            web_res = await run_web_lookup(sub.instruction)
            if web_res.invoked:
                tools_ran.append("web_lookup")
                tools_ms += web_res.latency_ms

        sections: List[str] = []
        if history:
            history_block = format_history_context(history, recent_turns=4, max_chars_per_turn=320)
            if history_block:
                sections.append(history_block)
        if branch.rag_chunks:
            prefix = "RETRIEVED KNOWLEDGE"
            if branch.rag_confidence == "low":
                prefix += " (LOW MATCH CONFIDENCE — quote only facts explicitly supported below)"
            sections.append(
                f"{prefix}:\n"
                + "\n\n".join(f"[{c.source_name}] {c.text}" for c in branch.rag_chunks)
            )
        elif branch.rag_invoked:
            sections.append(
                f"DOCUMENT SEARCH NOTE:\nKnowledge base / uploaded document search checked {branch.rag_total_chunks} "
                "chunk(s) and found NO matching passages. Do NOT guess or invent document details; clearly inform "
                "the user that the provided documents do not contain this information."
            )
        extraction_warnings = [
            f"- {item.extraction_warning}"
            for item in branch.attachments
            if getattr(item, "extraction_warning", "")
        ]
        if extraction_warnings:
            sections.append("FILE EXTRACTION WARNINGS:\n" + "\n".join(extraction_warnings))
        tool_notes: List[str] = []
        if branch.math_res.invoked:
            tool_notes.append(f"- Math Solver ({branch.math_res.status}): {branch.math_res.result_text}")
        if branch.code_res.invoked:
            tool_notes.append(f"- Code Validator ({branch.code_res.status}): {branch.code_res.summary}")
        if web_res.invoked and web_res.status == "ok":
            tool_notes.append(f"- Live Web Lookup ({web_res.title}): {web_res.summary}")
        if tool_notes:
            sections.append("TOOL OUTPUTS:\n" + "\n".join(tool_notes))

        branch_media = [
            AttachmentPayload(
                filename=item.filename,
                content_type=item.content_type,
                raw_bytes=item.raw_bytes,
                extracted_text=item.extracted_text,
            )
            for item in branch.attachments
        ]
        if branch.attachments:
            media_note = [f"- Attached {a.modality}: {a.filename}" for a in branch.attachments if a.modality in ("image", "audio")]
            if media_note:
                sections.append("ATTACHED MEDIA:\n" + "\n".join(media_note))

        sections.append(f"FOCUSED SUB-TASK ({sub.title}):\n{sub.instruction}")
        branch_prompt = "\n\n".join(sections)

        system_prompt = (
            "You are executing one specialized branch inside NeuroRoute Plus. "
            "Solve ONLY your focused sub-task concisely, accurately, and directly without lengthy preamble."
        )

        # Compact token budgets keep parallel latency strictly low
        branch_max_tokens = 180 if spec.tier == "small" else (380 if spec.tier == "medium" else 440)

        candidate_ids = [spec.model_id] + [
            c.model_id
            for c in branch.plan.scored_candidates
            if c.eligible and c.api_configured and c.model_id != spec.model_id
        ]
        res = None
        final_spec = spec
        last_err: Optional[ProviderExecutionError] = None
        for cid in candidate_ids:
            cand = models_by_id[cid]
            try:
                res = await self.registry.get(cand.provider).execute(
                    model_id=cand.model_id,
                    prompt=branch_prompt,
                    system_prompt=system_prompt,
                    max_output_tokens=branch_max_tokens,
                    temperature=0.2,
                    attachments=branch_media,
                    input_cost_per_1m_usd=cand.input_cost_per_1m_usd,
                    output_cost_per_1m_usd=cand.output_cost_per_1m_usd,
                )
                final_spec = cand
                break
            except ProviderExecutionError as exc:
                last_err = exc
                if not exc.retryable:
                    raise
        if res is None:
            raise last_err or ProviderExecutionError(f"Branch {sub.branch_id} failed.")

        in_tok = res.input_tokens
        out_tok = res.output_tokens
        cost = res.cost_usd
        text = res.text
        ttft = res.ttft_ms or res.latency_ms
        escalated = False
        escalated_from: Optional[str] = None

        conf = evaluate_confidence(
            query=sub.instruction,
            answer_text=text,
            complexity=branch.complexity,
            threshold=branch.plan.confidence_threshold,
            finish_reason=res.finish_reason,
            rag_chunks=branch.rag_chunks,
            math_result=branch.math_res,
            code_result=branch.code_res,
            web_result=web_res,
            tier_used=final_spec.tier,
        )

        # Auto-escalate weak individual branch cleanly if needed
        if conf.should_escalate and branch.plan.verifier_model_id and branch.plan.verifier_model_id in models_by_id:
            ver_spec = models_by_id[branch.plan.verifier_model_id]
            if self.registry.is_provider_configured(ver_spec.provider):
                try:
                    ver_res = await self.registry.get(ver_spec.provider).execute(
                        model_id=ver_spec.model_id,
                        prompt=f"{branch_prompt}\n\nINITIAL DRAFT:\n{text}\n\nVerify and return the improved concise answer.",
                        system_prompt=system_prompt,
                        max_output_tokens=440,
                        temperature=0.15,
                        attachments=branch_media,
                        input_cost_per_1m_usd=ver_spec.input_cost_per_1m_usd,
                        output_cost_per_1m_usd=ver_spec.output_cost_per_1m_usd,
                    )
                    escalated = True
                    escalated_from = final_spec.display_name
                    final_spec = ver_spec
                    text = ver_res.text
                    in_tok += ver_res.input_tokens
                    out_tok += ver_res.output_tokens
                    cost = round(cost + ver_res.cost_usd, 8)
                    conf = evaluate_confidence(
                        query=sub.instruction,
                        answer_text=text,
                        complexity=branch.complexity,
                        threshold=branch.plan.confidence_threshold,
                        finish_reason=ver_res.finish_reason,
                        rag_chunks=branch.rag_chunks,
                        math_result=branch.math_res,
                        code_result=branch.code_res,
                        web_result=web_res,
                        tier_used=ver_spec.tier,
                        is_verified=True,
                    )
                except (ProviderExecutionError, ProviderConfigError):
                    pass

        total_branch_ms = max(
            1,
            int(round((time.perf_counter() - started) * 1000)),
            branch.rag_latency_ms + tools_ms + res.latency_ms,
        )
        await emit({
            "type": "stage",
            "stage": sub.branch_id,
            "status": "done",
            "label": f"{sub.title} ✓ {final_spec.display_name} ({total_branch_ms}ms)",
        })

        return _CompletedBranch(
            prepared=branch,
            final_spec=final_spec,
            answer_text=text,
            latency_ms=total_branch_ms,
            ttft_ms=ttft,
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_usd=cost,
            confidence_score=conf.score,
            escalated=escalated,
            escalated_from_model=escalated_from,
            tools_ran=tools_ran,
            web_res=web_res,
        )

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

        async def _emit(payload: Dict[str, Any]) -> None:
            if on_event is not None:
                await on_event(payload)

        # Atomic / manually pinned requests jump straight into single-path pipeline with zero DB overhead
        if (model_override or "").strip() or not _looks_potentially_multi_part(query):
            std = AdaptiveInferencePipeline(
                registry=self.registry,
                retriever=self.retriever,
                prompt_cache=self.prompt_cache,
                settings=self.settings,
            )
            out = await std.run(
                db=db,
                query=query,
                attachments=parsed_items,
                history=history,
                priority_override=priority_override,
                model_override=model_override,
                confidence_threshold_override=confidence_threshold_override,
                budget_override_usd=budget_override_usd,
                approved=approved,
                downgrade_cheap=downgrade_cheap,
                on_event=on_event,
            )
            out.trace.mode = "plus"
            return out

        # Stage 0: Check Prompt Cache cleanly even for repeated multi-part Plus prompts
        scope_key = build_scope_key(model_override) + ":plus"
        models, policy, has_kb = get_metadata_cache().get_bundle(db, priority_override=priority_override)
        overall_complexity = estimate_complexity(query, parsed_items, has_knowledge_base_docs=has_kb)
        cacheable = is_cacheable_request(
            query=query,
            attachments=parsed_items,
            history=history or [],
            complexity=overall_complexity,
        )
        if cacheable:
            hit = self.prompt_cache.lookup(db=db, query=query, scope_key=scope_key)
            if hit is not None:
                fast_ms = max(1, int(round((time.perf_counter() - pipeline_start) * 1000)))
                std = AdaptiveInferencePipeline(
                    registry=self.registry,
                    retriever=self.retriever,
                    prompt_cache=self.prompt_cache,
                    settings=self.settings,
                )
                out = std._build_cache_hit_output(
                    hit=hit,
                    complexity=overall_complexity,
                    scope_key=scope_key,
                    fast_latency_ms=fast_ms,
                )
                out.trace.mode = "plus"
                await _emit({
                    "type": "stage",
                    "stage": "cache",
                    "status": "done",
                    "label": f"Cache Hit ({hit.match_type} {int(round(hit.similarity * 100))}%) • {fast_ms}ms • $0.00",
                })
                await _emit({"type": "token", "delta": out.answer_text})
                self.prompt_cache.flush_hit_db(db, hit.entry.cache_uid)
                return out

        models_by_id: Dict[str, ModelSnapshot] = {m.model_id: m for m in models}

        await _emit({
            "type": "stage",
            "stage": "decomposer",
            "status": "running",
            "label": "Decomposing prompt into parallel sub-tasks...",
        })
        decomp = await decompose_query(
            query=query,
            models=models,
            registry=self.registry,
            has_attachments=bool(parsed_items),
        )

        # Atomic fallback if decomposer concludes it's a single cohesive task
        if not decomp.is_multi_part or len(decomp.subtasks) < 2:
            await _emit({
                "type": "stage",
                "stage": "decomposer",
                "status": "done",
                "label": f"Atomic request ({decomp.latency_ms}ms) → Single fast path",
            })
            std = AdaptiveInferencePipeline(
                registry=self.registry,
                retriever=self.retriever,
                prompt_cache=self.prompt_cache,
                settings=self.settings,
            )
            out = await std.run(
                db=db,
                query=query,
                attachments=parsed_items,
                history=history,
                priority_override=priority_override,
                model_override=model_override,
                confidence_threshold_override=confidence_threshold_override,
                budget_override_usd=budget_override_usd,
                approved=approved,
                downgrade_cheap=downgrade_cheap,
                on_event=on_event,
            )
            out.trace.mode = "plus"
            return out

        await _emit({
            "type": "stage",
            "stage": "decomposer",
            "status": "done",
            "label": f"Split into {len(decomp.subtasks)} parallel branches ({decomp.latency_ms}ms)",
        })

        user_budget_usd = float(
            budget_override_usd
            if budget_override_usd is not None
            else (getattr(policy, "max_budget_per_query_usd", None) or self.settings.default_execution_budget_usd)
        )
        per_branch_budget = max(0.0001, user_budget_usd / max(1, len(decomp.subtasks)))

        # Prepare each branch's complexity and ideal vs budget-enforced plan before approval & async fan-out
        prepared_meta = []
        for idx, sub in enumerate(decomp.subtasks):
            # Only pass image/audio attachments to branches referencing media (or branch 0 if none mention explicitly)
            has_media_items = any(a.modality in ("image", "audio") for a in parsed_items)
            if has_media_items:
                explicit_media_hit = bool(_MEDIA_REF_RE.search(sub.instruction))
                if explicit_media_hit:
                    branch_att = parsed_items
                else:
                    branch_att = [a for a in parsed_items if a.modality == "document"]
            else:
                branch_att = parsed_items

            comp = estimate_complexity(sub.instruction, branch_att, has_knowledge_base_docs=has_kb)
            if sub.difficulty_hint == "easy" and not comp.requires_rag and not comp.requires_vision:
                comp.difficulty = "easy"
                comp.score = min(comp.score, 0.24)
            elif sub.difficulty_hint == "moderate" and comp.difficulty == "easy":
                comp.difficulty = "moderate"
                comp.score = max(comp.score, 0.42)
            elif sub.difficulty_hint == "high_risk" and comp.difficulty != "high_risk":
                comp.difficulty = "high_risk"
                comp.score = max(comp.score, 0.72)

            ideal_plan = build_execution_plan(
                complexity=comp,
                models=models,
                registry=self.registry,
                policy=policy,
                confidence_threshold_override=confidence_threshold_override,
                default_budget_usd=self.settings.default_execution_budget_usd,
                budget_override_usd=per_branch_budget,
                estimated_input_tokens=max(80, len(sub.instruction) // 4 + 80),
                downgrade_cheap=False,
                enforce_budget=False,
            )
            prepared_meta.append((sub, branch_att, comp, ideal_plan))

        ideal_total_cost = sum(item[3].estimated_cost_usd for item in prepared_meta)
        approval_mode = str(getattr(policy, "approval_mode", "auto") or "auto")
        if not approved and not downgrade_cheap:
            approval_details = evaluate_approval_requirement(
                approval_mode=approval_mode,
                approved=approved,
                downgrade_cheap=downgrade_cheap,
                planned_models=[
                    (item[3].selected_model_id, item[3].selected_model_name, item[3].selected_tier)
                    for item in prepared_meta
                ],
                tools=[t for item in prepared_meta for t in item[3].tools_to_invoke],
                verify_with_second_model=any(item[3].verify_with_second_model for item in prepared_meta),
                estimated_cost_usd=ideal_total_cost,
                budget_cap_usd=user_budget_usd,
                models=models,
                mode="plus",
            )
            if approval_details is not None:
                raise ApprovalRequiredError(approval_details)

        prepared_branches: List[_PreparedBranch] = []
        inline_docs = [
            (item.filename, item.extracted_text)
            for item in parsed_items
            if item.modality == "document" and item.extracted_text
        ]
        all_rag_chunks: List[RetrievedChunk] = []

        use_ideal_plans = (approved and not downgrade_cheap) or (
            not downgrade_cheap and ideal_total_cost <= user_budget_usd
        )
        for sub, branch_att, comp, ideal_plan in prepared_meta:
            if use_ideal_plans:
                plan = ideal_plan
                if ideal_total_cost <= user_budget_usd:
                    plan.allocated_budget_usd = round(per_branch_budget, 6)
            else:
                plan = build_execution_plan(
                    complexity=comp,
                    models=models,
                    registry=self.registry,
                    policy=policy,
                    confidence_threshold_override=confidence_threshold_override,
                    default_budget_usd=self.settings.default_execution_budget_usd,
                    budget_override_usd=per_branch_budget,
                    estimated_input_tokens=max(80, len(sub.instruction) // 4 + 80),
                    downgrade_cheap=downgrade_cheap,
                    enforce_budget=True,
                )

            primary_spec = models_by_id[plan.selected_model_id]
            if not self.registry.is_provider_configured(primary_spec.provider):
                raise ProviderConfigError(
                    f"Selected model '{primary_spec.display_name}' ({primary_spec.provider}) requires an API key in backend/.env."
                )

            rag_chunks: List[RetrievedChunk] = []
            rag_latency_ms = 0
            rag_invoked = False
            rag_confidence = "none"
            rag_total_chunks = 0
            if plan.use_rag:
                rag_res = self.retriever.retrieve(
                    query=sub.instruction, db=db, inline_documents=inline_docs, top_k=3
                )
                rag_chunks = rag_res.chunks
                rag_latency_ms = rag_res.latency_ms
                rag_invoked = rag_res.invoked
                rag_confidence = rag_res.retrieval_confidence
                rag_total_chunks = rag_res.total_corpus_chunks
                all_rag_chunks.extend(rag_chunks)

            math_res = run_math_solver(sub.instruction) if "math_solver" in plan.tools_to_invoke else MathToolResult()
            code_res = run_code_validator(sub.instruction) if "code_validator" in plan.tools_to_invoke else CodeCheckResult()

            prepared_branches.append(
                _PreparedBranch(
                    subtask=sub,
                    complexity=comp,
                    plan=plan,
                    primary_spec=primary_spec,
                    rag_chunks=rag_chunks,
                    rag_latency_ms=rag_latency_ms,
                    math_res=math_res,
                    code_res=code_res,
                    attachments=branch_att,
                    rag_invoked=rag_invoked,
                    rag_confidence=rag_confidence,
                    rag_total_chunks=rag_total_chunks,
                )
            )

        # Stage 2: Execute all specialized model branches IN PARALLEL with graceful partial fault tolerance
        fanout_start = time.perf_counter()
        raw_results = await asyncio.gather(
            *[
                self._execute_branch(
                    branch=b,
                    models_by_id=models_by_id,
                    history=history or [],
                    emit=_emit,
                )
                for b in prepared_branches
            ],
            return_exceptions=True,
        )
        completed_branches: List[_CompletedBranch] = []
        failed_errors: List[str] = []
        for idx, item in enumerate(raw_results):
            if isinstance(item, Exception):
                failed_errors.append(f"{prepared_branches[idx].subtask.title}: {item}")
            else:
                completed_branches.append(item)

        if not completed_branches:
            raise ProviderExecutionError(f"All parallel branches failed: {'; '.join(failed_errors)}")

        parallel_wall_ms = max(1, int(round((time.perf_counter() - fanout_start) * 1000)))
        sequential_sum_ms = sum(b.latency_ms for b in completed_branches)
        parallel_time_saved_ms = max(0, sequential_sum_ms - parallel_wall_ms)

        # Stage 3: Smart Hybrid Merge (Zero-hop stitch by default; LLM synthesis only when explicitly requested)
        synth_latency_ms = 0
        synth_in = 0
        synth_out = 0
        synth_cost = 0.0
        synth_model_name = "Zero-Hop Section Stitch"

        async def _emit_token(delta: str) -> None:
            await _emit({"type": "token", "delta": delta})

        synth_candidates = [
            m
            for m in models
            if m.is_enabled and m.tier == "medium" and self.registry.is_provider_configured(m.provider)
        ] or [
            m for m in models if m.is_enabled and self.registry.is_provider_configured(m.provider)
        ]
        synth_candidates.sort(
            key=lambda m: (0 if m.provider in ("groq", "google") else 1, float(m.typical_ttft_ms))
        )
        synth_spec = synth_candidates[0] if synth_candidates else None

        branch_spend = sum(b.cost_usd for b in completed_branches)
        synth_allowed = (approved and not downgrade_cheap) or (
            (user_budget_usd - branch_spend) > 0.0001 and not downgrade_cheap
        )

        if decomp.needs_synthesis and len(completed_branches) >= 2 and synth_spec is not None and synth_allowed:
            await _emit({
                "type": "stage",
                "stage": "synthesizer",
                "status": "running",
                "label": f"Synthesizing {len(completed_branches)} branches via {synth_spec.display_name}...",
            })
            branch_blocks = "\n\n".join(
                f"--- BRANCH {idx + 1}: {b.prepared.subtask.title} ({b.final_spec.display_name}) ---\n{b.answer_text}"
                for idx, b in enumerate(completed_branches)
            )
            synth_prompt = (
                f"ORIGINAL REQUEST:\n{query}\n\n"
                f"BRANCH OUTPUTS:\n{branch_blocks}\n\n"
                "Merge cleanly into ONE concise unified answer without losing code or numbers."
            )
            synth_exec = self.registry.get(synth_spec.provider)
            exec_kwargs: Dict[str, Any] = {
                "model_id": synth_spec.model_id,
                "prompt": synth_prompt,
                "system_prompt": "You are NeuroRoute Plus Synthesizer. Combine outputs concisely.",
                "max_output_tokens": 700,
                "temperature": 0.15,
                "input_cost_per_1m_usd": synth_spec.input_cost_per_1m_usd,
                "output_cost_per_1m_usd": synth_spec.output_cost_per_1m_usd,
            }
            if on_event is not None and "on_token" in inspect.signature(synth_exec.execute).parameters:
                exec_kwargs["on_token"] = _emit_token
            try:
                synth_res = await synth_exec.execute(**exec_kwargs)
                final_answer = synth_res.text
                synth_latency_ms = synth_res.latency_ms
                synth_in = synth_res.input_tokens
                synth_out = synth_res.output_tokens
                synth_cost = synth_res.cost_usd
                synth_model_name = synth_spec.display_name
                await _emit({
                    "type": "stage",
                    "stage": "synthesizer",
                    "status": "done",
                    "label": f"Synthesized cleanly ({synth_latency_ms}ms)",
                })
            except (ProviderExecutionError, ProviderConfigError):
                final_answer = "\n\n".join(
                    f"### {idx + 1}. {b.prepared.subtask.title} *({b.final_spec.display_name})*\n{b.answer_text}"
                    for idx, b in enumerate(completed_branches)
                )
        else:
            final_answer = "\n\n".join(
                f"### {idx + 1}. {b.prepared.subtask.title} *({b.final_spec.display_name})*\n{b.answer_text}"
                for idx, b in enumerate(completed_branches)
            )
            if failed_errors:
                final_answer += f"\n\n*(Note: 1 branch skipped due to provider limit: {failed_errors[0]})*"
            if on_event is not None:
                await _emit_token(final_answer)
            await _emit({
                "type": "stage",
                "stage": "synthesizer",
                "status": "done",
                "label": "Zero-hop clean merge (+0ms)",
            })

        # Self-optimization telemetry update via meta_cache (safe sequential updates on main session)
        for b in completed_branches:
            get_metadata_cache().record_model_telemetry(
                db,
                b.prepared.primary_spec.model_id,
                escalated=b.escalated,
                early_stopped=not b.escalated,
            )

        avg_conf = round(sum(b.confidence_score for b in completed_branches) / len(completed_branches), 3)
        conf_report = evaluate_confidence(
            query=query,
            answer_text=final_answer,
            complexity=overall_complexity,
            threshold=prepared_branches[0].plan.confidence_threshold,
            rag_chunks=all_rag_chunks,
            tier_used="large" if any(b.final_spec.tier == "large" for b in completed_branches) else "medium",
            is_verified=decomp.needs_synthesis or any(b.escalated for b in completed_branches),
        )
        conf_report.score = round(max(conf_report.score, avg_conf), 3)
        conf_report.passed = conf_report.score >= conf_report.threshold

        total_in = synth_in + sum(b.input_tokens for b in completed_branches)
        total_out = synth_out + sum(b.output_tokens for b in completed_branches)
        total_cost = round(synth_cost + sum(b.cost_usd for b in completed_branches), 8)
        total_latency_ms = max(
            1,
            int(round((time.perf_counter() - pipeline_start) * 1000)),
            decomp.latency_ms + parallel_wall_ms + synth_latency_ms,
        )

        collab_models: List[str] = []
        for b in completed_branches:
            if b.final_spec.display_name not in collab_models:
                collab_models.append(b.final_spec.display_name)
        lead_branch = max(
            completed_branches,
            key=lambda b: (2 if b.final_spec.tier == "large" else (1 if b.final_spec.tier == "medium" else 0), b.latency_ms),
        )

        # Store high-confidence clean multi-part Plus output in PromptCache for <5ms repeat hits
        if cacheable and conf_report.passed and not any(b.escalated for b in completed_branches):
            self.prompt_cache.store(
                db=db,
                query=query,
                scope_key=scope_key,
                requires_rag=bool(all_rag_chunks),
                answer_text=final_answer,
                model_id=lead_branch.final_spec.model_id,
                model_name=f"NeuroRoute Plus ({' + '.join(collab_models)})",
                provider="multi" if len(collab_models) > 1 else lead_branch.final_spec.provider,
                tier="parallel",
                complexity=overall_complexity,
                confidence_score=conf_report.score,
            )

        steps: List[ExecutionStepRecord] = [
            ExecutionStepRecord(
                step_name=f"Task Decomposer ({decomp.model_used})",
                component_type="estimator",
                status="ok",
                latency_ms=decomp.latency_ms,
                detail=f"{decomp.reason}; synthesis={'required' if decomp.needs_synthesis else 'zero-hop'}",
            )
        ]
        for idx, b in enumerate(completed_branches):
            tool_note = f" + tools[{','.join(b.tools_ran)}]" if b.tools_ran else ""
            rag_note = f" + RAG[{len(b.prepared.rag_chunks)}]" if b.prepared.rag_chunks else ""
            steps.append(
                ExecutionStepRecord(
                    step_name=f"Branch {idx + 1}: {b.prepared.subtask.title} ({b.final_spec.display_name})",
                    component_type="model",
                    status="escalated" if b.escalated else "ok",
                    latency_ms=b.latency_ms,
                    tokens_in=b.input_tokens,
                    tokens_out=b.output_tokens,
                    cost_usd=b.cost_usd,
                    detail=f"Tier={b.final_spec.tier}{rag_note}{tool_note}; conf={b.confidence_score:.2f}",
                )
            )
        steps.append(
            ExecutionStepRecord(
                step_name=f"Synthesizer ({synth_model_name})",
                component_type="verifier",
                status="ok",
                latency_ms=synth_latency_ms,
                tokens_in=synth_in,
                tokens_out=synth_out,
                cost_usd=synth_cost,
                detail=f"Saved ~{parallel_time_saved_ms}ms via parallel branch execution",
            )
        )

        nodes: List[GraphNode] = [
            GraphNode(id="input", label="User Input", kind="input", status="executed", detail="Multi-part prompt"),
            GraphNode(
                id="decomposer",
                label="Task Decomposer",
                kind="estimator",
                status="executed",
                latency_ms=decomp.latency_ms,
                detail=f"{len(completed_branches)} parallel branches",
            ),
        ]
        edges: List[GraphEdge] = [GraphEdge(id="e-in-dec", source="input", target="decomposer", active=True)]

        for b in completed_branches:
            bid = b.prepared.subtask.branch_id
            nodes.append(
                GraphNode(
                    id=bid,
                    label=b.final_spec.display_name,
                    kind="model",
                    status="escalated" if b.escalated else "executed",
                    latency_ms=b.latency_ms,
                    cost_usd=b.cost_usd,
                    detail=f"{b.prepared.subtask.title} ({b.final_spec.tier})",
                )
            )
            edges.append(GraphEdge(id=f"e-dec-{bid}", source="decomposer", target=bid, label=b.final_spec.tier, active=True))
            edges.append(GraphEdge(id=f"e-{bid}-synth", source=bid, target="synthesizer", active=True))

        nodes.extend([
            GraphNode(
                id="synthesizer",
                label=synth_model_name,
                kind="verifier",
                status="executed",
                latency_ms=synth_latency_ms,
                cost_usd=synth_cost,
                detail=f"Saved {parallel_time_saved_ms}ms parallel",
            ),
            GraphNode(
                id="confidence",
                label="Confidence Gate",
                kind="confidence",
                status="executed",
                detail=f"Score {conf_report.score:.2f} (threshold {conf_report.threshold:.2f})",
            ),
            GraphNode(id="output", label="Merged Output", kind="output", status="executed", detail="NeuroRoute Plus"),
        ])
        edges.extend([
            GraphEdge(id="e-synth-conf", source="synthesizer", target="confidence", active=True),
            GraphEdge(id="e-conf-out", source="confidence", target="output", active=True),
        ])

        branch_dicts = [
            {
                "branch_id": b.prepared.subtask.branch_id,
                "title": b.prepared.subtask.title,
                "difficulty": b.prepared.complexity.difficulty,
                "model_name": b.final_spec.display_name,
                "model_id": b.final_spec.model_id,
                "provider": b.final_spec.provider,
                "tier": b.final_spec.tier,
                "latency_ms": b.latency_ms,
                "cost_usd": b.cost_usd,
                "confidence": b.confidence_score,
                "rag_chunks": len(b.prepared.rag_chunks),
                "tools": b.tools_ran,
                "escalated": b.escalated,
            }
            for b in completed_branches
        ]

        trace = RouteTrace(
            complexity=overall_complexity,
            plan=lead_branch.prepared.plan,
            initial_confidence=conf_report,
            final_confidence=conf_report,
            steps=steps,
            rag_chunks_used=[
                {
                    "source_name": c.source_name,
                    "chunk_index": c.chunk_index,
                    "score": c.score,
                    "origin": c.origin,
                    "snippet": c.text[:220],
                }
                for c in all_rag_chunks[:6]
            ],
            escalated=any(b.escalated for b in completed_branches),
            escalated_from_model=next((b.escalated_from_model for b in completed_branches if b.escalated), None),
            final_model_id=lead_branch.final_spec.model_id,
            final_model_name=f"NeuroRoute Plus ({' + '.join(collab_models)})",
            final_provider="multi" if len(collab_models) > 1 else lead_branch.final_spec.provider,
            final_tier="parallel",
            early_stopped=not any(b.escalated for b in completed_branches),
            mode="plus",
            parallel_time_saved_ms=parallel_time_saved_ms,
            branches=branch_dicts,
            ttft_ms=min(b.ttft_ms for b in completed_branches),
            total_latency_ms=total_latency_ms,
            total_input_tokens=total_in,
            total_output_tokens=total_out,
            total_cost_usd=total_cost,
            graph_nodes=nodes,
            graph_edges=edges,
        )
        return PipelineOutput(answer_text=final_answer, trace=trace)
