from __future__ import annotations

import re
from typing import Dict, List, Optional

from app.inference_engine.schemas import ComplexityAnalysis
from app.tools.file_parser import ParsedAttachment
from app.tools.math_tool import _extract_math_expression

_HIGH_RISK_KEYWORDS = (
    "architecture",
    "security",
    "audit",
    "vulnerability",
    "exploit",
    "legal",
    "contract",
    "medical",
    "clinical",
    "financial",
    "portfolio",
    "distributed",
    "consensus",
    "theorem",
    "proof",
    "verify",
    "verification",
    "tradeoff",
    "trade-off",
    "production",
    "compliance",
    "migration",
    "scale",
    "fault-tolerant",
    "optimize",
    "benchmark",
    "compare",
    "step by step",
    "step-by-step",
    "critical",
    "high-risk",
)

_MODERATE_KEYWORDS = (
    "explain",
    "how does",
    "summarize",
    "summary",
    "analyze",
    "analyse",
    "design",
    "implement",
    "write a function",
    "difference between",
    "refactor",
    "debug",
    "troubleshoot",
    "recommend",
)

_RAG_KEYWORDS = (
    "document",
    "doc",
    "pdf",
    "file",
    "attached",
    "attachment",
    "knowledge base",
    "policy",
    "refund",
    "sla",
    "uptime",
    "pricing",
    "neuroroute",
    "specification",
    "handbook",
    "manual",
    "according to",
    "from the text",
    "quote",
    "cite",
)

_CODE_KEYWORDS = (
    "```",
    "python",
    "javascript",
    "typescript",
    "react",
    "jsx",
    "tsx",
    "dockerfile",
    "component",
    "json",
    "syntax",
    "ast",
    "def ",
    "class ",
    "function ",
    "import ",
    "regex",
    "sql",
    "bug",
    "stack trace",
    "exception",
)

_WEB_KEYWORDS = (
    "wikipedia",
    "look up",
    "lookup",
    "search for",
    "latest",
    "population of",
    "ceo of",
    "who invented",
    "who founded",
    "when was",
    "headquarters of",
    "current president",
    "current prime minister",
)


_FOLLOWUP_RE = re.compile(
    r"\b(?:it|that|this|above|previous|more|shorter|simpler|add|also|section|page|part|elaborate|expand|now)\b",
    re.IGNORECASE,
)


def estimate_complexity(
    query: str,
    attachments: Optional[List[ParsedAttachment]] = None,
    has_knowledge_base_docs: bool = False,
    history: Optional[List[Dict[str, str]]] = None,
) -> ComplexityAnalysis:
    """Analyze prompt complexity, modality needs, tool triggers, and verification risk."""
    text = (query or "").strip()
    lower = text.lower()
    items = attachments or []

    requires_vision = any(a.modality == "image" for a in items)
    requires_audio = any(a.modality == "audio" for a in items)
    has_doc_upload = any(a.modality == "document" for a in items)

    rag_hits = [kw for kw in _RAG_KEYWORDS if kw in lower]
    requires_rag = has_doc_upload or (has_knowledge_base_docs and len(rag_hits) > 0)

    has_math_expr = _extract_math_expression(text) is not None or bool(
        re.search(r"\b(?:sqrt|sin|cos|tan|log|log10|factorial|calculate|compute|solve)\b", lower)
    )
    requires_math_tool = has_math_expr

    code_hits = [kw for kw in _CODE_KEYWORDS if kw in lower]
    requires_code_tool = len(code_hits) > 0

    web_hits = [kw for kw in _WEB_KEYWORDS if kw in lower]
    requires_web_tool = bool(web_hits) and not requires_rag and not has_doc_upload and not requires_code_tool

    high_risk_hits = [kw for kw in _HIGH_RISK_KEYWORDS if kw in lower]
    moderate_hits = [kw for kw in _MODERATE_KEYWORDS if kw in lower]

    score = 0.14
    reasons: List[str] = []

    char_len = len(text)
    word_count = len(text.split())
    if char_len > 600 or word_count > 100:
        score += 0.25
        reasons.append(f"Long prompt ({word_count} words)")
    elif char_len > 180 or word_count > 30:
        score += 0.14
        reasons.append(f"Moderate prompt length ({word_count} words)")
    else:
        reasons.append(f"Concise prompt ({word_count} words)")

    # Multi-part questions (multiple question marks, numbered lists, conjunctions)
    question_marks = text.count("?")
    numbered_items = len(re.findall(r"(?:^|\n)\s*(?:\d+[\.\)]|-|\*)\s+", text))
    if question_marks >= 2 or numbered_items >= 2:
        score += 0.18
        reasons.append("Multi-part requirements detected")

    if requires_vision:
        score += 0.22
        reasons.append("Image attachment requires multimodal vision")
    if requires_audio:
        score += 0.24
        reasons.append("Audio attachment requires multimodal audio processing")
    if has_doc_upload:
        score += 0.18
        reasons.append("Uploaded document requires RAG grounding")
    elif requires_rag:
        score += 0.16
        reasons.append(f"Knowledge retrieval triggered ({', '.join(rag_hits[:3])})")

    if requires_math_tool:
        score += 0.12
        reasons.append("Deterministic math solver triggered")
    if requires_code_tool:
        score += 0.18
        reasons.append("Coding / syntax validation cues detected")
    if requires_web_tool:
        score += 0.16
        reasons.append(f"External Wikipedia/web lookup triggered ({web_hits[0]})")

    if high_risk_hits:
        boost = min(0.38, 0.18 + 0.08 * (len(high_risk_hits) - 1))
        score += boost
        reasons.append(f"High-stakes / deep reasoning cues: {', '.join(high_risk_hits[:3])}")
    elif moderate_hits:
        score += 0.14
        reasons.append(f"Analytical request cues: {', '.join(moderate_hits[:2])}")

    # Inherit prior-turn complexity / RAG context for short follow-up prompts
    if history and (word_count <= 14 or _FOLLOWUP_RE.search(text)):
        prior_users = [
            (m.get("content") or "").strip()
            for m in history
            if m.get("role") == "user" and (m.get("content") or "").strip()
        ]
        if prior_users:
            prior = estimate_complexity(
                prior_users[-1],
                attachments=None,
                has_knowledge_base_docs=has_knowledge_base_docs,
                history=None,
            )
            if prior.requires_rag and not requires_rag:
                requires_rag = True
                score = max(score, 0.42)
                reasons.append("Inherited document/KB retrieval context from prior turn")
            if prior.difficulty in ("moderate", "high_risk") and score < 0.42:
                score = 0.42
                reasons.append(f"Follow-up inherits {prior.difficulty} context from prior turn")

    score = round(min(1.0, max(0.05, score)), 3)

    if score >= 0.68 or len(high_risk_hits) >= 2:
        difficulty = "high_risk"
    elif score >= 0.35 or requires_rag or requires_vision or requires_audio or requires_code_tool or requires_web_tool:
        difficulty = "moderate"
    else:
        difficulty = "easy"

    if requires_vision or requires_audio:
        query_category = "multimodal"
    elif requires_code_tool:
        query_category = "coding"
    elif requires_math_tool and not requires_rag:
        query_category = "math"
    elif requires_rag:
        query_category = "knowledge_qa"
    elif requires_web_tool:
        query_category = "web_lookup"
    elif difficulty == "high_risk":
        query_category = "high_stakes_reasoning"
    else:
        query_category = "general"

    requires_verification = difficulty == "high_risk" or len(high_risk_hits) >= 1 and score >= 0.60

    return ComplexityAnalysis(
        score=score,
        difficulty=difficulty,
        query_category=query_category,
        requires_rag=requires_rag,
        requires_vision=requires_vision,
        requires_audio=requires_audio,
        requires_math_tool=requires_math_tool,
        requires_code_tool=requires_code_tool,
        requires_web_tool=requires_web_tool,
        requires_verification=requires_verification,
        reasons=reasons,
    )
