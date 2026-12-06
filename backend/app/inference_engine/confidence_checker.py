from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from app.inference_engine.schemas import ComplexityAnalysis, ConfidenceReport
from app.rag_engine.retriever import RetrievedChunk, tokenize_text
from app.tools.code_tool import CodeCheckResult
from app.tools.math_tool import MathToolResult
from app.tools.web_tool import WebLookupResult

_UNCERTAINTY_PHRASES = (
    "i am not sure",
    "i'm not sure",
    "i cannot verify",
    "i don't have enough information",
    "i do not have enough information",
    "unable to determine",
    "cannot answer",
    "as an ai",
    "might be incorrect",
    "may not be accurate",
    "i apologize, but i cannot",
)


def evaluate_confidence(
    *,
    query: str,
    answer_text: str,
    complexity: ComplexityAnalysis,
    threshold: float = 0.75,
    finish_reason: str = "stop",
    rag_chunks: Optional[List[RetrievedChunk]] = None,
    math_result: Optional[MathToolResult] = None,
    code_result: Optional[CodeCheckResult] = None,
    web_result: Optional[WebLookupResult] = None,
    tier_used: str = "small",
    is_verified: bool = False,
) -> ConfidenceReport:
    """Estimate answer confidence using objective grounding, tool agreement, and completeness signals."""
    text = (answer_text or "").strip()
    lower = text.lower()
    reasons: List[str] = []
    signals: Dict[str, Any] = {}

    if not text:
        return ConfidenceReport(
            score=0.0,
            threshold=threshold,
            passed=False,
            should_escalate=True,
            early_stopped=False,
            reasons=["Empty response returned by model"],
            signals={"empty": True},
        )

    score = 0.84 if tier_used == "large" else (0.80 if tier_used == "medium" else 0.77)
    word_count = len(text.split())
    signals["word_count"] = word_count
    signals["finish_reason"] = finish_reason

    # 1. Response completeness relative to query difficulty
    if complexity.difficulty in ("moderate", "high_risk") and word_count < 18:
        score -= 0.20
        reasons.append(f"Response is unusually short ({word_count} words) for a {complexity.difficulty} query")
    elif complexity.difficulty == "easy" and word_count >= 2:
        score += 0.05
        reasons.append("Concise direct response for simple query")

    # 2. Uncertainty / hedging penalties
    hedges = [phrase for phrase in _UNCERTAINTY_PHRASES if phrase in lower]
    signals["uncertainty_hits"] = hedges
    if hedges:
        penalty = min(0.35, 0.20 + 0.08 * (len(hedges) - 1))
        score -= penalty
        reasons.append(f"Hedging/uncertainty detected ({hedges[0]})")

    # 3. Truncation check
    if "length" in finish_reason.lower() or "max_tokens" in finish_reason.lower():
        score -= 0.18
        reasons.append("Output hit max token limit and may be truncated")

    # 4. Deterministic math tool verification
    if math_result and math_result.invoked and math_result.status == "ok" and math_result.numeric_value is not None:
        val_str = str(int(round(math_result.numeric_value))) if abs(math_result.numeric_value - round(math_result.numeric_value)) < 1e-6 else f"{math_result.numeric_value:.2f}"
        matched = val_str in text.replace(",", "")
        signals["math_verified"] = matched
        if matched:
            score += 0.10
            reasons.append("Matches deterministic math solver result")
        else:
            score -= 0.25
            reasons.append(f"Discrepancy vs deterministic math solver ({math_result.result_text})")

    # 5. Deterministic code tool grounding
    if code_result and code_result.invoked:
        signals["code_tool_status"] = code_result.status
        if code_result.status == "ok" and any(sym in text for sym in code_result.symbols):
            score += 0.06
            reasons.append("References validated code symbols")

    # 6. RAG grounding overlap
    chunks = rag_chunks or []
    if complexity.requires_rag:
        if not chunks:
            abstained = any(
                phrase in lower
                for phrase in ("do not contain", "not found in", "no matching", "not mentioned in", "not present in")
            )
            signals["rag_overlap"] = 0.0
            signals["rag_abstained"] = abstained
            if abstained:
                reasons.append("Model appropriately noted missing document evidence")
            else:
                score -= 0.14
                reasons.append("RAG was triggered but zero matching chunks were found")
        else:
            chunk_tokens = set()
            for ch in chunks:
                chunk_tokens.update(tokenize_text(ch.text))
            ans_tokens = set(tokenize_text(text))
            overlap = len(chunk_tokens & ans_tokens) / max(1, min(len(chunk_tokens), 25))
            signals["rag_overlap"] = round(overlap, 3)
            if overlap >= 0.20:
                score += 0.08
                reasons.append("Well-grounded in retrieved knowledge chunks")
            else:
                score -= 0.16
                reasons.append("Low overlap with retrieved knowledge chunks")

    # 7. External Wikipedia/Web lookup grounding
    if web_result and web_result.invoked and web_result.status == "ok" and web_result.summary:
        web_tokens = set(tokenize_text(web_result.summary))
        ans_tokens = set(tokenize_text(text))
        if len(web_tokens & ans_tokens) >= 2:
            score += 0.05
            reasons.append("Grounded in live Wikipedia lookup")

    # 8. Multi-model verification bonus (after independent second-model review succeeds cleanly)
    if is_verified and not hedges and "length" not in finish_reason.lower():
        score += 0.08
        reasons.append("Cross-verified across two models")

    # 9. High-risk queries on small model carry intrinsic calibration caution unless verified
    if complexity.difficulty == "high_risk" and tier_used == "small":
        score -= 0.14
        reasons.append("Small tier on high-risk query warrants verification")

    # Guardrail against non-ASCII gibberish or repeated character spam
    if re.search(r"(.)\1{12,}", text):
        score -= 0.30
        reasons.append("Repetitive character artifact detected")

    score = round(min(0.99, max(0.05, score)), 3)
    passed = score >= threshold
    should_escalate = not passed
    early_stopped = passed and complexity.difficulty != "high_risk"

    if not reasons:
        reasons.append("Response passed completeness and consistency checks")

    return ConfidenceReport(
        score=score,
        threshold=threshold,
        passed=passed,
        should_escalate=should_escalate,
        early_stopped=early_stopped,
        reasons=reasons,
        signals=signals,
    )
