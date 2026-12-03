from __future__ import annotations

from dataclasses import dataclass, field
from typing import List


@dataclass(frozen=True)
class BenchmarkCase:
    """Standardized evaluation case comparing Fixed Heavy vs Adaptive NeuroRoute."""

    case_id: str
    difficulty: str  # "easy" | "moderate" | "high_risk"
    prompt: str
    expected_keywords: List[str] = field(default_factory=list)


BENCHMARK_CASES: List[BenchmarkCase] = [
    BenchmarkCase(
        case_id="easy-capital",
        difficulty="easy",
        prompt="What is the capital of Japan?",
        expected_keywords=["tokyo"],
    ),
    BenchmarkCase(
        case_id="easy-math",
        difficulty="easy",
        prompt="Calculate 15% of 240.",
        expected_keywords=["36"],
    ),
    BenchmarkCase(
        case_id="mod-rag-sla",
        difficulty="moderate",
        prompt="According to the Apex Cloud SLA policy documentation, what is the uptime target, P1 escalation SLA, and refund window?",
        expected_keywords=["99.9", "14"],
    ),
    BenchmarkCase(
        case_id="mod-code-json",
        difficulty="moderate",
        prompt='Validate this JSON payload and explain any structural issues: ```json\n{"service": "neuroroute", "tiers": ["small", "medium", "large"]}\n```',
        expected_keywords=["service", "tiers"],
    ),
    BenchmarkCase(
        case_id="high-security-arch",
        difficulty="high_risk",
        prompt=(
            "Design and verify a fault-tolerant production security architecture for multi-tenant RAG inference "
            "including strict access control, rate limiting, and audit trails."
        ),
        expected_keywords=["access", "audit", "rate"],
    ),
    BenchmarkCase(
        case_id="high-comparison",
        difficulty="high_risk",
        prompt=(
            "Compare speculative decoding versus adaptive model cascading for production inference cost and tail latency, "
            "and verify when automatic escalation prevents hallucination."
        ),
        expected_keywords=["latency", "cost", "escalation"],
    ),
]
