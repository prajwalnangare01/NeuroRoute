from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import List, Optional, Sequence

from app.providers.base import ProviderConfigError, ProviderExecutionError
from app.providers.registry import ProviderRegistry


@dataclass
class SubtaskSpec:
    """Single decomposed unit of work routed independently in NeuroRoute Plus."""

    branch_id: str
    title: str
    instruction: str
    difficulty_hint: str = "moderate"  # easy | moderate | high_risk


@dataclass
class DecompositionResult:
    """Output of Stage 1 fast Task Decomposer for NeuroRoute Plus."""

    is_multi_part: bool
    needs_synthesis: bool = False
    subtasks: List[SubtaskSpec] = field(default_factory=list)
    latency_ms: int = 0
    model_used: str = "heuristic"
    reason: str = ""


_MULTI_PART_RE = re.compile(
    r"(?:\b(?:and\s+also|and\s+then|additionally|moreover|plus)\b|\bAND\b|;|\n\s*(?:\d+[\.\)]|[-*])\s+)",
)

_SYNTH_EXPLICIT_RE = re.compile(
    r"\b(?:combine|merge|integrate|unified|single\s+file|into\s+one)\b",
    re.IGNORECASE,
)

_SEQUENTIAL_DEP_RE = re.compile(
    r"\b(?:based\s+on\s+(?:that|it|step\s*1|the\s+above)|using\s+(?:that|its|the\s+above|those)|"
    r"for\s+that\s+exact|for\s+the\s+(?:schema|function|code)\s+above|then\s+(?:test|verify|use|explain)\s+it)\b",
    re.IGNORECASE,
)

_HIGH_RISK_WORDS = (
    "architecture", "security", "audit", "fault-tolerant", "production",
    "compliance", "distributed", "consensus", "verify", "safeguard",
)
_EASY_WORDS = ("color", "css", "heading", "rename", "font", "padding", "capital", "summarize", "summary", "2 sentences", "briefly")


def _looks_potentially_multi_part(query: str) -> bool:
    text = (query or "").strip()
    if len(text) < 28:
        return False
    if _MULTI_PART_RE.search(text):
        return True
    if text.count("?") >= 2:
        return True
    if " and " in text.lower() and len(text.split()) >= 9:
        return True
    if "```" in text and len(text.split()) >= 8:
        return True
    return False


def _infer_clause_difficulty(clause: str) -> str:
    lower = clause.lower()
    if any(w in lower for w in _HIGH_RISK_WORDS):
        return "high_risk"
    if len(clause.split()) <= 14 and any(w in lower for w in _EASY_WORDS):
        return "easy"
    if len(clause.split()) <= 9 and "```" not in clause and "react" not in lower and "dockerfile" not in lower:
        return "easy"
    return "moderate"


def _clean_title(clause: str, idx: int) -> str:
    words = re.sub(r"```.*?```", "", clause, flags=re.DOTALL).strip().split()
    snippet = " ".join(words[:5]).rstrip(".,:;!?")
    return snippet or f"Sub-task {idx + 1}"


def _extract_json_block(raw: str) -> Optional[dict]:
    cleaned = (raw or "").strip()
    fence_match = re.search(r"```(?:json)?\s*\n(.*?)```", cleaned, re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    brace_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if brace_match:
        cleaned = brace_match.group(0)
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def _heuristic_split(query: str) -> Optional[DecompositionResult]:
    """Sub-1ms deterministic splitter for explicit multi-clause prompts ('A AND B', ';', numbered lists)."""
    text = (query or "").strip()
    # Protect code fences before splitting on '; ' or commas
    fences: List[str] = []

    def _mask(match: re.Match) -> str:
        fences.append(match.group(0))
        return f"__CODE_BLOCK_{len(fences) - 1}__"

    masked = re.sub(r"```.*?```", _mask, text, flags=re.DOTALL)

    parts = [
        p.strip()
        for p in re.split(r"\s+\bAND\b\s+|;\s+|\s+\band\s+also\b\s+|\s+\band\s+then\b\s+", masked)
        if len(p.strip().split()) >= 3
    ]
    if len(parts) < 2:
        # Check numbered/bullet lines
        numbered = [
            re.sub(r"^\s*(?:\d+[\.\)]|[-*])\s+", "", line).strip()
            for line in masked.splitlines()
            if re.match(r"^\s*(?:\d+[\.\)]|[-*])\s+\S+", line)
        ]
        if len(numbered) >= 2:
            parts = numbered

    if len(parts) < 2:
        # Check comma-separated 3-action requests ("Look up X, calculate Y, and recommend Z")
        comma_and = re.split(r",\s+(?:and\s+)?|\s+and\s+", masked)
        if len(comma_and) == 3 and all(len(c.strip().split()) >= 3 for c in comma_and):
            parts = [c.strip() for c in comma_and]

    if len(parts) < 2:
        return None

    restored_parts: List[str] = []
    for p in parts[:3]:
        for idx, block in enumerate(fences):
            p = p.replace(f"__CODE_BLOCK_{idx}__", block)
        restored_parts.append(p)

    subtasks = [
        SubtaskSpec(
            branch_id=f"branch_{i + 1}",
            title=_clean_title(p, i),
            instruction=p,
            difficulty_hint=_infer_clause_difficulty(p),
        )
        for i, p in enumerate(restored_parts)
    ]
    needs_synth = bool(_SYNTH_EXPLICIT_RE.search(text))
    return DecompositionResult(
        is_multi_part=True,
        needs_synthesis=needs_synth,
        subtasks=subtasks,
        latency_ms=1,
        model_used="fast_heuristic_splitter",
        reason=f"Instant deterministic split into {len(subtasks)} explicit sub-tasks (0ms LLM overhead)",
    )


def _pick_fast_decomposer(models: Sequence[object], registry: ProviderRegistry) -> Optional[object]:
    candidates = [
        m
        for m in models
        if getattr(m, "is_enabled", True) and registry.is_provider_configured(getattr(m, "provider", ""))
    ]
    if not candidates:
        return None
    candidates.sort(
        key=lambda m: (
            0 if getattr(m, "tier", "") == "small" else (1 if getattr(m, "tier", "") == "medium" else 2),
            float(getattr(m, "typical_ttft_ms", 500.0)),
        )
    )
    return candidates[0]


async def decompose_query(
    *,
    query: str,
    models: Sequence[object],
    registry: ProviderRegistry,
    has_attachments: bool = False,
) -> DecompositionResult:
    """Analyze whether a prompt splits into 2-3 parallel sub-tasks with sub-ms deterministic fast path."""
    started = time.perf_counter()

    if _SEQUENTIAL_DEP_RE.search(query):
        return DecompositionResult(
            is_multi_part=False,
            subtasks=[SubtaskSpec(branch_id="branch_1", title="Single Task", instruction=query)],
            latency_ms=max(1, int(round((time.perf_counter() - started) * 1000))),
            model_used="heuristic_gate",
            reason="Sequential dependency detected — keeping single cohesive execution path",
        )

    if not _looks_potentially_multi_part(query):
        return DecompositionResult(
            is_multi_part=False,
            subtasks=[SubtaskSpec(branch_id="branch_1", title="Single Task", instruction=query)],
            latency_ms=max(1, int(round((time.perf_counter() - started) * 1000))),
            model_used="heuristic_gate",
            reason="Atomic query — fast single-path optimal",
        )

    # Instant 1ms split when the user wrote explicit AND / ; / numbered clauses (zero LLM hop & zero hallucinated 3rd branches)
    fast_split = _heuristic_split(query)
    if fast_split is not None:
        return fast_split

    fast_spec = _pick_fast_decomposer(models, registry)
    if fast_spec is None:
        return DecompositionResult(
            is_multi_part=False,
            subtasks=[SubtaskSpec(branch_id="branch_1", title="Single Task", instruction=query)],
            latency_ms=1,
            model_used="heuristic_gate",
            reason="No fast decomposer configured",
        )

    system_prompt = (
        "You are a strict task decomposer. Split ONLY if the prompt explicitly asks for 2 or 3 separate deliverables. "
        "NEVER invent extra tasks (such as testing, combining, reviewing, or deploying) that were not requested. "
        "Return ONLY JSON: "
        '{"is_multi_part": true/false, "needs_synthesis": false, '
        '"subtasks": [{"title": "2-4 words", "instruction": "sub-task", "difficulty": "easy|moderate|high_risk"}]}.'
    )
    user_prompt = f"USER REQUEST:\n{query}" + ("\n(Note: User attached media/files.)" if has_attachments else "")

    try:
        executor = registry.get(fast_spec.provider)
        res = await executor.execute(
            model_id=fast_spec.model_id,
            prompt=user_prompt,
            system_prompt=system_prompt,
            max_output_tokens=190,
            temperature=0.0,
            input_cost_per_1m_usd=fast_spec.input_cost_per_1m_usd,
            output_cost_per_1m_usd=fast_spec.output_cost_per_1m_usd,
        )
        latency_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
        parsed = _extract_json_block(res.text)
        if parsed and parsed.get("is_multi_part") and isinstance(parsed.get("subtasks"), list):
            raw_tasks = [t for t in parsed["subtasks"] if isinstance(t, dict) and str(t.get("instruction") or "").strip()]
            if len(raw_tasks) >= 2:
                subtasks = [
                    SubtaskSpec(
                        branch_id=f"branch_{idx + 1}",
                        title=str(item.get("title") or f"Sub-task {idx + 1}")[:45],
                        instruction=str(item["instruction"]).strip(),
                        difficulty_hint=str(item.get("difficulty") or "moderate")
                        if item.get("difficulty") in ("easy", "moderate", "high_risk")
                        else "moderate",
                    )
                    for idx, item in enumerate(raw_tasks[:3])
                ]
                return DecompositionResult(
                    is_multi_part=True,
                    needs_synthesis=bool(parsed.get("needs_synthesis", False) and _SYNTH_EXPLICIT_RE.search(query)),
                    subtasks=subtasks,
                    latency_ms=latency_ms,
                    model_used=fast_spec.display_name,
                    reason=f"Decomposed into {len(subtasks)} parallel sub-tasks",
                )
        return DecompositionResult(
            is_multi_part=False,
            subtasks=[SubtaskSpec(branch_id="branch_1", title="Single Task", instruction=query)],
            latency_ms=latency_ms,
            model_used=fast_spec.display_name,
            reason="Decomposer determined single cohesive task",
        )
    except (ProviderExecutionError, ProviderConfigError):
        return DecompositionResult(
            is_multi_part=False,
            subtasks=[SubtaskSpec(branch_id="branch_1", title="Single Task", instruction=query)],
            latency_ms=max(1, int(round((time.perf_counter() - started) * 1000))),
            model_used="heuristic_fallback",
            reason="Decomposer fell back to single-path execution",
        )
