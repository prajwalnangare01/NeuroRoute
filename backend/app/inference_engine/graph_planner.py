from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from app.inference_engine.schemas import (
    ComplexityAnalysis,
    ExecutionPlan,
    GraphEdge,
    GraphNode,
    ModelScoreBreakdown,
)
from app.providers.base import calculate_cost_usd
from app.providers.registry import ProviderRegistry
from app.database.models import ModelSpec, ScoringPolicy


def _normalize_metrics(
    values: Dict[str, float],
    *,
    higher_is_better: bool,
) -> Dict[str, float]:
    """Min-max normalize values cleanly with zero-division protection."""
    if not values:
        return {}
    vmin = min(values.values())
    vmax = max(values.values())
    if abs(vmax - vmin) < 1e-12:
        return {k: 1.0 for k in values}
    out: Dict[str, float] = {}
    for k, val in values.items():
        norm = (val - vmin) / (vmax - vmin)
        out[k] = round(norm if higher_is_better else (1.0 - norm), 4)
    return out


def _effective_weights(policy: Optional[ScoringPolicy], difficulty: str) -> Dict[str, float]:
    priority_name = policy.priority_name if policy is not None else "balanced"
    if policy is not None:
        w_cap = float(policy.weight_capability)
        w_lat = float(policy.weight_latency)
        w_cost = float(policy.weight_cost)
    else:
        w_cap, w_lat, w_cost = 0.40, 0.30, 0.30

    # Priority alignment adapts smoothly by query difficulty (unless user locked quality-first)
    if difficulty == "high_risk" and w_cap < 0.60:
        w_cap, w_lat, w_cost = 0.65, 0.20, 0.15
    elif difficulty == "easy" and priority_name == "balanced":
        w_cap, w_lat, w_cost = 0.15, 0.45, 0.40

    total = max(1e-9, w_cap + w_lat + w_cost)
    return {
        "capability": round(w_cap / total, 4),
        "latency": round(w_lat / total, 4),
        "cost": round(w_cost / total, 4),
    }


def _difficulty_capability_floor(difficulty: str) -> float:
    if difficulty == "high_risk":
        return 82.0
    if difficulty == "moderate":
        return 72.0
    return 55.0


def build_execution_plan(
    *,
    complexity: ComplexityAnalysis,
    models: List[ModelSpec],
    registry: ProviderRegistry,
    policy: Optional[ScoringPolicy] = None,
    confidence_threshold_override: Optional[float] = None,
    default_budget_usd: float = 0.02,
    budget_override_usd: Optional[float] = None,
    estimated_input_tokens: int = 320,
    downgrade_cheap: bool = False,
    enforce_budget: bool = True,
    require_configured_provider: bool = True,
    model_override: Optional[str] = None,
) -> ExecutionPlan:
    """Dynamically determine model selection, tools, RAG, verifier, budget, and DAG topology."""
    override_id = (model_override or "").strip() or None
    override_spec: Optional[ModelSpec] = None
    if override_id is not None:
        override_spec = next((m for m in models if m.model_id == override_id), None)
        if override_spec is None:
            raise ValueError(f"Selected model '{override_id}' was not found in the model registry.")
        if not override_spec.is_enabled:
            raise ValueError(f"Selected model '{override_spec.display_name}' is disabled in Settings.")
        if complexity.requires_vision and not override_spec.supports_vision:
            raise ValueError(f"Selected model '{override_spec.display_name}' does not support image attachments.")
        if complexity.requires_audio and not override_spec.supports_audio:
            raise ValueError(f"Selected model '{override_spec.display_name}' does not support audio attachments.")

    priority_name = policy.priority_name if policy is not None else "balanced"
    threshold = (
        float(confidence_threshold_override)
        if confidence_threshold_override is not None
        else (float(policy.confidence_threshold) if policy is not None else 0.75)
    )
    user_budget_usd = float(
        budget_override_usd
        if budget_override_usd is not None
        else (getattr(policy, "max_budget_per_query_usd", None) or default_budget_usd)
    )
    user_budget_usd = max(0.0001, user_budget_usd)

    if complexity.difficulty == "easy":
        base_max_tokens = 256
        budget_usd = min(user_budget_usd, 0.002)
        stopping_rule = "early_stop_if_confident"
    elif complexity.difficulty == "moderate":
        base_max_tokens = 640
        budget_usd = min(user_budget_usd, 0.008)
        stopping_rule = "escalate_if_confidence_below_threshold"
    else:
        base_max_tokens = 420
        budget_usd = user_budget_usd
        stopping_rule = "verify_and_escalate_on_uncertainty"

    if override_spec is not None:
        base_max_tokens = max(base_max_tokens, 1024)
        stopping_rule = "manual_model_selected"
    elif downgrade_cheap:
        base_max_tokens = min(base_max_tokens, 320)
        stopping_rule = "fast_budget_downgrade"

    weights = _effective_weights(policy, complexity.difficulty)
    cap_floor = _difficulty_capability_floor(complexity.difficulty)

    eligible_specs: List[ModelSpec] = []
    breakdowns: List[ModelScoreBreakdown] = []
    budget_pruned = False

    def _projected_cost(spec: ModelSpec, out_tokens: int) -> float:
        return calculate_cost_usd(
            estimated_input_tokens,
            out_tokens,
            float(spec.input_cost_per_1m_usd),
            float(spec.output_cost_per_1m_usd),
        )

    for spec in models:
        configured = registry.is_provider_configured(spec.provider)
        is_manual_target = override_spec is not None and spec.model_id == override_spec.model_id
        ineligible_reason: Optional[str] = None
        est_cost = _projected_cost(spec, base_max_tokens)
        model_ctx = int(getattr(spec, "context_window", 32768) or 32768)
        total_needed_tokens = estimated_input_tokens + base_max_tokens

        if not spec.is_enabled:
            ineligible_reason = "Model disabled in settings"
        elif complexity.requires_vision and not spec.supports_vision:
            ineligible_reason = "Does not support vision input"
        elif complexity.requires_audio and not spec.supports_audio:
            ineligible_reason = "Does not support audio input"
        elif not is_manual_target and total_needed_tokens > model_ctx:
            ineligible_reason = f"Estimated {total_needed_tokens} tokens exceeds {model_ctx:,} token context window"
        elif not is_manual_target and downgrade_cheap and spec.tier == "large":
            ineligible_reason = "Downgraded from large tier by user approval choice"
        elif not is_manual_target and complexity.difficulty == "high_risk" and not spec.supports_reasoning:
            ineligible_reason = "High-risk task requires reasoning-capable tier"
        elif not is_manual_target and spec.capability_score < cap_floor:
            ineligible_reason = f"Capability {spec.capability_score:.0f} below {complexity.difficulty} floor ({cap_floor:.0f})"
        elif enforce_budget and not is_manual_target and est_cost > budget_usd:
            ineligible_reason = f"Projected cost ${est_cost:.5f} exceeds query budget (${budget_usd:.4f})"
            budget_pruned = True
        elif require_configured_provider and not configured:
            ineligible_reason = f"Provider '{spec.provider}' API key not configured"

        if ineligible_reason is None:
            eligible_specs.append(spec)
        else:
            breakdowns.append(
                ModelScoreBreakdown(
                    model_id=spec.model_id,
                    display_name=spec.display_name,
                    provider=spec.provider,
                    tier=spec.tier,
                    eligible=False,
                    ineligible_reason=ineligible_reason,
                    api_configured=configured,
                )
            )

    max_tokens = base_max_tokens
    # Relax capability floor while still enforcing hard budget fit before falling back further
    if not eligible_specs:
        relaxed_within_budget = [
            s
            for s in models
            if s.is_enabled
            and (not complexity.requires_vision or s.supports_vision)
            and (not complexity.requires_audio or s.supports_audio)
            and (estimated_input_tokens + base_max_tokens) <= int(getattr(s, "context_window", 32768) or 32768)
            and _projected_cost(s, base_max_tokens) <= budget_usd
            and (not require_configured_provider or registry.is_provider_configured(s.provider))
        ]
        if relaxed_within_budget:
            eligible_specs = relaxed_within_budget
            breakdowns = [b for b in breakdowns if b.model_id not in {r.model_id for r in relaxed_within_budget}]
            budget_pruned = True
        else:
            relaxed = [
                s
                for s in models
                if s.is_enabled
                and (not complexity.requires_vision or s.supports_vision)
                and (not complexity.requires_audio or s.supports_audio)
                and (not require_configured_provider or registry.is_provider_configured(s.provider))
            ]
            ctx_safe_relaxed = [
                s
                for s in relaxed
                if (estimated_input_tokens + 128) <= int(getattr(s, "context_window", 32768) or 32768)
            ]
            if ctx_safe_relaxed:
                relaxed = ctx_safe_relaxed
            if relaxed:
                # Pick lowest-cost models first and trim output token cap to respect tight budgets
                relaxed.sort(key=lambda s: _projected_cost(s, 128))
                within_compressed = [s for s in relaxed if _projected_cost(s, 128) <= budget_usd]
                eligible_specs = within_compressed or [relaxed[0]]
                max_tokens = min(base_max_tokens, 160)
                budget_pruned = True
                breakdowns = [b for b in breakdowns if b.model_id not in {r.model_id for r in eligible_specs}]
            elif require_configured_provider:
                # Allow planning with unconfigured models so caller sees exact missing API key
                return build_execution_plan(
                    complexity=complexity,
                    models=models,
                    registry=registry,
                    policy=policy,
                    confidence_threshold_override=confidence_threshold_override,
                    default_budget_usd=default_budget_usd,
                    budget_override_usd=budget_override_usd,
                    estimated_input_tokens=estimated_input_tokens,
                    downgrade_cheap=downgrade_cheap,
                    enforce_budget=enforce_budget,
                    require_configured_provider=False,
                    model_override=override_id,
                )

    cap_map = {
        s.model_id: max(10.0, min(100.0, float(s.capability_score) + float(getattr(s, "adaptive_score_offset", 0.0) or 0.0)))
        for s in eligible_specs
    }
    lat_map = {s.model_id: float(max(1, s.typical_ttft_ms)) for s in eligible_specs}
    cost_map = {
        s.model_id: calculate_cost_usd(1000, 500, s.input_cost_per_1m_usd, s.output_cost_per_1m_usd)
        for s in eligible_specs
    }

    cap_norm = _normalize_metrics(cap_map, higher_is_better=True)
    lat_norm = _normalize_metrics(lat_map, higher_is_better=False)
    cost_norm = _normalize_metrics(cost_map, higher_is_better=False)

    scored_eligible: List[Tuple[float, ModelSpec, ModelScoreBreakdown]] = []
    for spec in eligible_specs:
        mid = spec.model_id
        c_n = cap_norm[mid]
        l_n = lat_norm[mid]
        p_n = cost_norm[mid]
        composite = round(
            weights["capability"] * c_n + weights["latency"] * l_n + weights["cost"] * p_n,
            4,
        )
        bd = ModelScoreBreakdown(
            model_id=mid,
            display_name=spec.display_name,
            provider=spec.provider,
            tier=spec.tier,
            capability_norm=c_n,
            latency_norm=l_n,
            cost_norm=p_n,
            composite_score=composite,
            eligible=True,
            api_configured=registry.is_provider_configured(spec.provider),
            adaptive_offset=round(float(getattr(spec, "adaptive_score_offset", 0.0) or 0.0), 2),
        )
        scored_eligible.append((composite, spec, bd))

    scored_eligible.sort(key=lambda item: (item[0], item[1].capability_score), reverse=True)
    primary_spec = override_spec if override_spec is not None else scored_eligible[0][1]
    all_breakdowns = [item[2] for item in scored_eligible] + breakdowns

    # Choose verifier / escalation model (skipped when user explicitly pinned a model)
    primary_est_cost = _projected_cost(primary_spec, max_tokens)
    if override_spec is not None:
        verifier_spec = None
    else:
        verifier_pool = [
            s
            for s in models
            if s.is_enabled
            and s.model_id != primary_spec.model_id
            and (not downgrade_cheap or s.tier != "large")
            and (not complexity.requires_vision or s.supports_vision)
            and (not complexity.requires_audio or s.supports_audio)
            and (not require_configured_provider or registry.is_provider_configured(s.provider))
        ]
        if enforce_budget:
            affordable_verifiers = [
                s for s in verifier_pool if (primary_est_cost + _projected_cost(s, 400)) <= budget_usd
            ]
            if verifier_pool and not affordable_verifiers:
                budget_pruned = True
        else:
            affordable_verifiers = list(verifier_pool)
        affordable_verifiers.sort(
            key=lambda s: (
                1 if s.capability_score >= 85 else 0,
                -float(s.typical_ttft_ms),
                s.capability_score,
            ),
            reverse=True,
        )
        verifier_spec = affordable_verifiers[0] if affordable_verifiers else None

    tools_to_invoke: List[str] = []
    if complexity.requires_math_tool:
        tools_to_invoke.append("math_solver")
    if complexity.requires_code_tool:
        tools_to_invoke.append("code_validator")
    if complexity.requires_web_tool and not downgrade_cheap:
        tools_to_invoke.append("web_lookup")

    verify_planned = bool(
        override_spec is None
        and not downgrade_cheap
        and complexity.requires_verification
        and verifier_spec is not None
    )
    projected_total_usd = round(
        primary_est_cost + (_projected_cost(verifier_spec, 400) if (verify_planned and verifier_spec is not None) else 0.0),
        6,
    )

    # Build dynamic execution DAG nodes & edges
    nodes: List[GraphNode] = [
        GraphNode(id="input", label="User Input", kind="input", status="executed", detail=complexity.query_category),
        GraphNode(
            id="cache",
            label="Prompt Cache",
            kind="cache",
            status="pruned",
            detail="Cache Miss — running adaptive route",
        ),
        GraphNode(
            id="estimator",
            label="Complexity Estimator",
            kind="estimator",
            status="executed",
            detail=f"{complexity.difficulty} ({complexity.score:.2f})",
        ),
        GraphNode(
            id="rag",
            label="RAG Retriever",
            kind="rag",
            status="planned" if complexity.requires_rag else "pruned",
            detail="BM25 Knowledge + Docs" if complexity.requires_rag else "Skipped (not needed)",
        ),
        GraphNode(
            id="tools",
            label="Deterministic Tools",
            kind="tool",
            status="planned" if tools_to_invoke else "pruned",
            detail=", ".join(tools_to_invoke) if tools_to_invoke else "No math/code tools needed",
        ),
        GraphNode(
            id="primary_model",
            label=primary_spec.display_name,
            kind="model",
            status="planned",
            detail=f"{primary_spec.provider} ({primary_spec.tier})",
        ),
        GraphNode(
            id="confidence",
            label="Confidence Gate",
            kind="confidence",
            status="planned",
            detail=f"Threshold >= {threshold:.2f}",
        ),
        GraphNode(
            id="verifier",
            label=verifier_spec.display_name if verifier_spec else "Verifier Model",
            kind="verifier",
            status="planned" if verify_planned else "pruned",
            detail=(
                f"Multi-model verification ({verifier_spec.provider})"
                if verify_planned
                else ("Skipped to stay within query budget" if budget_pruned else "Only runs on low confidence or high-risk")
            ),
        ),
        GraphNode(id="output", label="Verified Output", kind="output", status="planned", detail="Final response + telemetry"),
    ]

    edges: List[GraphEdge] = [
        GraphEdge(id="e-in-cache", source="input", target="cache", active=True),
        GraphEdge(id="e-cache-est", source="cache", target="estimator", active=True),
        GraphEdge(id="e-cache-out", source="cache", target="output", label="Cache Fast Path", active=False),
        GraphEdge(id="e-est-rag", source="estimator", target="rag", active=complexity.requires_rag),
        GraphEdge(id="e-est-tools", source="estimator", target="tools", active=bool(tools_to_invoke)),
        GraphEdge(id="e-rag-model", source="rag", target="primary_model", active=complexity.requires_rag),
        GraphEdge(id="e-tools-model", source="tools", target="primary_model", active=bool(tools_to_invoke)),
        GraphEdge(
            id="e-est-model",
            source="estimator",
            target="primary_model",
            active=(not complexity.requires_rag and not tools_to_invoke),
        ),
        GraphEdge(id="e-model-conf", source="primary_model", target="confidence", active=True),
        GraphEdge(
            id="e-conf-ver",
            source="confidence",
            target="verifier",
            label="Verify / Escalate",
            active=verify_planned,
        ),
        GraphEdge(
            id="e-conf-out",
            source="confidence",
            target="output",
            label="Early Stop",
            active=not verify_planned,
        ),
        GraphEdge(
            id="e-ver-out",
            source="verifier",
            target="output",
            active=verify_planned,
        ),
    ]

    allocated_budget = budget_usd if enforce_budget else max(budget_usd, round(projected_total_usd * 2.0, 6))

    return ExecutionPlan(
        selected_model_id=primary_spec.model_id,
        selected_model_name=primary_spec.display_name,
        selected_provider=primary_spec.provider,
        selected_tier=primary_spec.tier,
        use_rag=complexity.requires_rag,
        use_vision=complexity.requires_vision,
        use_audio=complexity.requires_audio,
        tools_to_invoke=tools_to_invoke,
        verify_with_second_model=verify_planned,
        verifier_model_id=verifier_spec.model_id if verifier_spec else None,
        verifier_model_name=verifier_spec.display_name if verifier_spec else None,
        verifier_provider=verifier_spec.provider if verifier_spec else None,
        allocated_max_tokens=max_tokens,
        allocated_budget_usd=round(allocated_budget, 6),
        estimated_cost_usd=projected_total_usd,
        budget_constrained=budget_pruned,
        stopping_rule=stopping_rule,
        confidence_threshold=threshold,
        ranking_priority="manual" if override_spec is not None else priority_name,
        manual_model_override=override_spec.model_id if override_spec is not None else None,
        weights=weights,
        scored_candidates=all_breakdowns,
        nodes=nodes,
        edges=edges,
    )


def evaluate_approval_requirement(
    *,
    approval_mode: str,
    approved: bool,
    downgrade_cheap: bool,
    planned_models: List[Tuple[str, str, str]],
    tools: List[str],
    verify_with_second_model: bool,
    estimated_cost_usd: float,
    budget_cap_usd: float,
    models: List[ModelSpec],
    mode: str = "standard",
) -> Optional[Dict[str, Any]]:
    """Ask permission only when Ask First mode is active AND suggested model cost exceeds user budget."""
    if approval_mode != "ask_expensive" or approved or downgrade_cheap:
        return None
    if estimated_cost_usd <= budget_cap_usd:
        return None

    primary_id, primary_name, primary_tier = planned_models[0]
    cheaper_candidates = sorted(
        [m for m in models if m.is_enabled and m.tier in ("small", "medium")],
        key=lambda m: (float(m.input_cost_per_1m_usd) + float(m.output_cost_per_1m_usd), float(m.typical_ttft_ms)),
    )
    downgrade_name = cheaper_candidates[0].display_name if cheaper_candidates else None

    cost_label = f"~${estimated_cost_usd:.4f}" if estimated_cost_usd >= 0.0001 else "<$0.0001"
    cap_label = f"${budget_cap_usd:.4f}"
    headline = f"Needs higher model ({cost_label}) • Above your {cap_label} budget"
    explanation = (
        f"Your {cap_label} budget can't cover {primary_name} ({cost_label}). "
        f"Run the higher model anyway, or stay within budget?"
    )
    reasons = [
        f"Suggested {primary_name} costs {cost_label}, which is above your {cap_label} per-query budget."
    ]

    return {
        "headline": headline,
        "explanation": explanation,
        "summary": explanation,
        "reasons": reasons,
        "planned_model_id": primary_id,
        "planned_model_name": primary_name,
        "planned_tier": primary_tier,
        "tools": sorted(set(tools)),
        "estimated_cost_usd": round(float(estimated_cost_usd), 6),
        "budget_cap_usd": round(float(budget_cap_usd), 6),
        "mode": mode,
        "can_downgrade": bool(downgrade_name and downgrade_name != primary_name),
        "downgrade_model_name": downgrade_name,
    }
