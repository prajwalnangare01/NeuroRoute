"""Curated, clearly-labelled sample evaluations aligned with the verified active catalogue."""

from typing import Dict, Tuple

from app.gemini_service.schemas import (
    CostRange,
    GeminiEvaluationPayload,
    LatencyRange,
    ModelPredictionItem,
    QueryAnalysisResult,
    SuitabilityRange,
)

DEMO_SAMPLES: Dict[str, Tuple[str, GeminiEvaluationPayload]] = {
    "general_knowledge": (
        "What is recursion in computer science, and when should iteration be preferred instead?",
        GeminiEvaluationPayload(
            query_analysis=QueryAnalysisResult(
                category="education",
                subcategory="computer_science_concepts",
                difficulty="easy",
                complexity_score=0.25,
                required_capabilities=["general_knowledge", "education"],
                reasoning_requirements="conceptual_explanation",
                input_modality="text",
                expected_output_type="educational_explanation",
                confidence_or_uncertainty=(
                    "DEMO SAMPLE: Query-specific estimates paired with verified official pricing & AA evidence."
                ),
            ),
            model_predictions=[
                ModelPredictionItem(
                    model_id="gpt-4.1-nano",
                    provider="OpenAI",
                    suitability_range=SuitabilityRange(min=84, max=90),
                    predicted_latency_seconds=LatencyRange(min=0.7, max=1.3),
                    estimated_cost=CostRange(min=0.0002, max=0.0005),
                    reason="Ultra-low cost ($0.10/$0.40 per 1M) & fast 1.02s TTFT for introductory CS Q&A.",
                    confidence="medium",
                ),
                ModelPredictionItem(
                    model_id="deepseek-flash",
                    provider="DeepSeek",
                    suitability_range=SuitabilityRange(min=86, max=92),
                    predicted_latency_seconds=LatencyRange(min=0.8, max=1.4),
                    estimated_cost=CostRange(min=0.0006, max=0.0012),
                    reason="Strong cost-to-capability ratio in non-reasoning mode (0.89s TTFT).",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="gemini-3.5-flash-lite",
                    provider="Google",
                    suitability_range=SuitabilityRange(min=85, max=90),
                    predicted_latency_seconds=LatencyRange(min=2.0, max=4.8),
                    estimated_cost=CostRange(min=0.0010, max=0.0022),
                    reason="High-throughput Google Flash-Lite option ($0.30/$2.50 per 1M).",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="claude-sonnet-4-6",
                    provider="Anthropic",
                    suitability_range=SuitabilityRange(min=93, max=97),
                    predicted_latency_seconds=LatencyRange(min=1.8, max=3.5),
                    estimated_cost=CostRange(min=0.0070, max=0.0150),
                    reason="Crisp pedagogy, though higher cost ($3/$15 per 1M) is unnecessary for basic Q&A.",
                    confidence="high",
                ),
            ],
        ),
    ),
    "summarization": (
        "Summarize the main advantages and trade-offs of REST APIs versus GraphQL in 4 concise bullet points.",
        GeminiEvaluationPayload(
            query_analysis=QueryAnalysisResult(
                category="writing",
                subcategory="technical_comparison_summary",
                difficulty="easy",
                complexity_score=0.32,
                required_capabilities=["general_knowledge", "summarization", "writing"],
                reasoning_requirements="concise_structured_summary",
                input_modality="text",
                expected_output_type="bullet_summary",
                confidence_or_uncertainty=(
                    "DEMO SAMPLE: Query-specific estimates paired with verified official pricing & AA evidence."
                ),
            ),
            model_predictions=[
                ModelPredictionItem(
                    model_id="deepseek-flash",
                    provider="DeepSeek",
                    suitability_range=SuitabilityRange(min=87, max=92),
                    predicted_latency_seconds=LatencyRange(min=0.8, max=1.4),
                    estimated_cost=CostRange(min=0.0006, max=0.0012),
                    reason="Fast non-reasoning summary at $0.30/$1.20 per 1M.",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="gpt-4.1-nano",
                    provider="OpenAI",
                    suitability_range=SuitabilityRange(min=83, max=89),
                    predicted_latency_seconds=LatencyRange(min=0.8, max=1.4),
                    estimated_cost=CostRange(min=0.0002, max=0.0004),
                    reason="Lowest token price ($0.10/$0.40 per 1M) for short bullet summaries.",
                    confidence="medium",
                ),
                ModelPredictionItem(
                    model_id="gemini-3.5-flash-lite",
                    provider="Google",
                    suitability_range=SuitabilityRange(min=86, max=91),
                    predicted_latency_seconds=LatencyRange(min=2.0, max=4.7),
                    estimated_cost=CostRange(min=0.0010, max=0.0020),
                    reason="Consistent structured formatting ($0.30/$2.50 per 1M).",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="llama-3.3-70b-versatile",
                    provider="Meta (hosted by Groq)",
                    suitability_range=SuitabilityRange(min=84, max=90),
                    predicted_latency_seconds=LatencyRange(min=0.4, max=1.5),
                    estimated_cost=CostRange(min=0.0007, max=0.0013),
                    reason="Groq-hosted sub-second TTFT at $0.59/$0.79 per 1M.",
                    confidence="medium",
                ),
            ],
        ),
    ),
    "programming": (
        "Write a Java program to find the longest palindromic substring and explain its time complexity.",
        GeminiEvaluationPayload(
            query_analysis=QueryAnalysisResult(
                category="programming",
                subcategory="algorithmic_problem_solving",
                difficulty="medium",
                complexity_score=0.68,
                required_capabilities=["code_generation", "algorithmic_reasoning"],
                reasoning_requirements="dynamic_programming_or_expand_center",
                input_modality="text",
                expected_output_type="code_and_complexity_analysis",
                confidence_or_uncertainty=(
                    "DEMO SAMPLE: Query-specific estimates paired with verified official pricing & AA evidence."
                ),
            ),
            model_predictions=[
                ModelPredictionItem(
                    model_id="claude-sonnet-4-6",
                    provider="Anthropic",
                    suitability_range=SuitabilityRange(min=93, max=97),
                    predicted_latency_seconds=LatencyRange(min=2.0, max=4.0),
                    estimated_cost=CostRange(min=0.0080, max=0.0160),
                    reason="Top-ranked agentic/coding performance (AA Index 51), higher token cost ($3/$15 per 1M).",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="claude-opus-4-6",
                    provider="Anthropic",
                    suitability_range=SuitabilityRange(min=95, max=99),
                    predicted_latency_seconds=LatencyRange(min=3.0, max=6.5),
                    estimated_cost=CostRange(min=0.0130, max=0.0250),
                    reason="Highest Anthropic reasoning score (AA Index 53) at premium cost ($5/$25 per 1M).",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="gemini-3.8-flash",
                    provider="Google",
                    suitability_range=SuitabilityRange(min=91, max=95),
                    predicted_latency_seconds=LatencyRange(min=4.0, max=13.0),
                    estimated_cost=CostRange(min=0.0020, max=0.0040),
                    reason="Strong AA Intelligence Index (59 high effort) at intro $0.75/$3.75 per 1M.",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="deepseek-flash",
                    provider="DeepSeek",
                    suitability_range=SuitabilityRange(min=74, max=80),
                    predicted_latency_seconds=LatencyRange(min=0.8, max=1.5),
                    estimated_cost=CostRange(min=0.0007, max=0.0014),
                    reason="Very fast non-reasoning TTFT (0.89s) and low cost ($0.30/$1.20 per 1M); lower depth than max-reasoning models.",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="gpt-6.2-sol",
                    provider="OpenAI",
                    suitability_range=SuitabilityRange(min=92, max=96),
                    predicted_latency_seconds=LatencyRange(min=10.0, max=60.0),
                    estimated_cost=CostRange(min=0.0050, max=0.0110),
                    reason="Strong reasoning (AA Index 57 max effort), though max-effort TTFT is slow.",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="grok-4.3",
                    provider="xAI",
                    suitability_range=SuitabilityRange(min=82, max=88),
                    predicted_latency_seconds=LatencyRange(min=1.5, max=3.5),
                    estimated_cost=CostRange(min=0.0020, max=0.0040),
                    reason="Official docs verified ($1.25/$2.50 per 1M); independent AA score & TTFT unavailable.",
                    confidence="low",
                ),
            ],
        ),
    ),
    "mathematics": (
        "Solve the system of linear equations 3x + 2y - z = 1, 2x - 2y + 4z = -2, -x + 0.5y - z = 0 step by step.",
        GeminiEvaluationPayload(
            query_analysis=QueryAnalysisResult(
                category="mathematics",
                subcategory="linear_algebra",
                difficulty="medium",
                complexity_score=0.62,
                required_capabilities=["mathematical_reasoning", "logical_reasoning"],
                reasoning_requirements="multi_step_symbolic_verification",
                input_modality="text",
                expected_output_type="step_by_step_proof",
                confidence_or_uncertainty=(
                    "DEMO SAMPLE: Query-specific estimates paired with verified official pricing & AA evidence."
                ),
            ),
            model_predictions=[
                ModelPredictionItem(
                    model_id="gemini-3.8-flash",
                    provider="Google",
                    suitability_range=SuitabilityRange(min=91, max=96),
                    predicted_latency_seconds=LatencyRange(min=5.0, max=13.3),
                    estimated_cost=CostRange(min=0.0020, max=0.0040),
                    reason="High Intelligence Index (59 high effort) at competitive Google pricing.",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="claude-opus-4-6",
                    provider="Anthropic",
                    suitability_range=SuitabilityRange(min=95, max=98),
                    predicted_latency_seconds=LatencyRange(min=8.0, max=40.0),
                    estimated_cost=CostRange(min=0.0140, max=0.0250),
                    reason="Top symbolic rigor (AA Index 53), at $5/$25 per 1M.",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="deepseek-flash",
                    provider="DeepSeek",
                    suitability_range=SuitabilityRange(min=83, max=89),
                    predicted_latency_seconds=LatencyRange(min=0.8, max=1.5),
                    estimated_cost=CostRange(min=0.0007, max=0.0014),
                    reason="Very low cost ($0.30/$1.20) & fast TTFT in non-reasoning mode.",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="gemini-3.5-flash-lite",
                    provider="Google",
                    suitability_range=SuitabilityRange(min=72, max=78),
                    predicted_latency_seconds=LatencyRange(min=2.5, max=4.8),
                    estimated_cost=CostRange(min=0.0011, max=0.0022),
                    reason="Low cost ($0.30/$2.50), lower AA Index (12) for multi-step math.",
                    confidence="high",
                ),
            ],
        ),
    ),
    "document_analysis": (
        "Analyze the quarterly revenue figures ($1.24M Q1, $1.18M Q2, $1.41M Q3, $1.62M Q4), compute QoQ percentage changes, identify the inflection point, and output a structured JSON summary.",
        GeminiEvaluationPayload(
            query_analysis=QueryAnalysisResult(
                category="document_analysis",
                subcategory="financial_extraction_and_math",
                difficulty="hard",
                complexity_score=0.78,
                required_capabilities=[
                    "document_analysis",
                    "structured_extraction",
                    "mathematical_reasoning",
                ],
                reasoning_requirements="numerical_computation_plus_schema_output",
                input_modality="text",
                expected_output_type="structured_json_and_analysis",
                confidence_or_uncertainty=(
                    "DEMO SAMPLE: Query-specific estimates paired with verified official pricing & AA evidence."
                ),
            ),
            model_predictions=[
                ModelPredictionItem(
                    model_id="claude-sonnet-4-6",
                    provider="Anthropic",
                    suitability_range=SuitabilityRange(min=93, max=97),
                    predicted_latency_seconds=LatencyRange(min=3.0, max=12.0),
                    estimated_cost=CostRange(min=0.0090, max=0.0170),
                    reason="Strong GDPval-AA real-world work accuracy & strict JSON extraction ($3/$15 per 1M).",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="gemini-3.8-flash",
                    provider="Google",
                    suitability_range=SuitabilityRange(min=90, max=95),
                    predicted_latency_seconds=LatencyRange(min=5.0, max=13.3),
                    estimated_cost=CostRange(min=0.0022, max=0.0042),
                    reason="Strong multimodal/document comprehension (AA Index 59) at $0.75/$3.75 per 1M.",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="deepseek-flash",
                    provider="DeepSeek",
                    suitability_range=SuitabilityRange(min=84, max=90),
                    predicted_latency_seconds=LatencyRange(min=0.8, max=1.5),
                    estimated_cost=CostRange(min=0.0007, max=0.0014),
                    reason="Low-cost extraction ($0.30/$1.20) & fast non-reasoning TTFT.",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="gemini-3.5-flash-lite",
                    provider="Google",
                    suitability_range=SuitabilityRange(min=74, max=80),
                    predicted_latency_seconds=LatencyRange(min=2.5, max=4.8),
                    estimated_cost=CostRange(min=0.0012, max=0.0024),
                    reason="Fast budget option, lower capability index (12) on multi-step financial math.",
                    confidence="high",
                ),
            ],
        ),
    ),
    "system_architecture": (
        "Design an idempotent webhook processor handling out-of-order delivery, network partitions, and exactly-once ledger updates across two distributed microservices, and prove where race conditions could still occur.",
        GeminiEvaluationPayload(
            query_analysis=QueryAnalysisResult(
                category="research_comparison",
                subcategory="distributed_systems_formal_reasoning",
                difficulty="hard",
                complexity_score=0.94,
                required_capabilities=[
                    "algorithmic_reasoning",
                    "logical_reasoning",
                    "research_comparison",
                ],
                reasoning_requirements="adversarial_concurrency_and_failure_proofs",
                input_modality="text",
                expected_output_type="architecture_spec_and_failure_proof",
                confidence_or_uncertainty=(
                    "DEMO SAMPLE: Expert-tier distributed systems prompt; thinking-mode TTFT is substantially higher than non-reasoning TTFT."
                ),
            ),
            model_predictions=[
                ModelPredictionItem(
                    model_id="claude-opus-4-6",
                    provider="Anthropic",
                    suitability_range=SuitabilityRange(min=96, max=99),
                    predicted_latency_seconds=LatencyRange(min=20.0, max=80.0),
                    estimated_cost=CostRange(min=0.0150, max=0.0300),
                    reason="Highest Anthropic reasoning score (AA Index 53) for formal concurrency proofs ($5/$25 per 1M).",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="claude-sonnet-4-6",
                    provider="Anthropic",
                    suitability_range=SuitabilityRange(min=93, max=97),
                    predicted_latency_seconds=LatencyRange(min=15.0, max=50.0),
                    estimated_cost=CostRange(min=0.0090, max=0.0180),
                    reason="Strong systems architecture synthesis (AA Index 51) at $3/$15 per 1M.",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="gpt-6.2-sol",
                    provider="OpenAI",
                    suitability_range=SuitabilityRange(min=94, max=98),
                    predicted_latency_seconds=LatencyRange(min=40.0, max=107.0),
                    estimated_cost=CostRange(min=0.0060, max=0.0130),
                    reason="Strong strategic & engineering reasoning (AA Index 57 max effort), long TTFT.",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="gemini-3.8-flash",
                    provider="Google",
                    suitability_range=SuitabilityRange(min=90, max=95),
                    predicted_latency_seconds=LatencyRange(min=8.0, max=13.3),
                    estimated_cost=CostRange(min=0.0022, max=0.0045),
                    reason="High Intelligence Index (59) at lower cost ($0.75/$3.75 intro).",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="deepseek-flash",
                    provider="DeepSeek",
                    suitability_range=SuitabilityRange(min=80, max=88),
                    predicted_latency_seconds=LatencyRange(min=0.8, max=1.5),
                    estimated_cost=CostRange(min=0.0008, max=0.0016),
                    reason="Ultra-low cost ($0.30/$1.20) & fast non-reasoning TTFT, shallower formal proofs without thinking mode.",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="grok-4.3",
                    provider="xAI",
                    suitability_range=SuitabilityRange(min=82, max=88),
                    predicted_latency_seconds=LatencyRange(min=2.0, max=5.0),
                    estimated_cost=CostRange(min=0.0022, max=0.0045),
                    reason="Official specs verified ($1.25/$2.50); independent AA benchmark & TTFT pending calibration.",
                    confidence="low",
                ),
            ],
        ),
    ),
}


def pick_demo_sample_for_query(query_text: str) -> Tuple[str, GeminiEvaluationPayload]:
    """Select the closest clearly-labelled sample payload based on query keywords."""
    lower = query_text.lower()
    if any(k in lower for k in ["distributed", "microservice", "race condition", "partition", "idempotent", "ledger"]):
        key = "system_architecture"
    elif any(k in lower for k in ["quarterly", "revenue", "qoq", "financial", "document", "extract", "json summary"]):
        key = "document_analysis"
    elif any(k in lower for k in ["java", "python", "code", "algorithm", "bug", "palindrome", "function"]):
        key = "programming"
    elif any(k in lower for k in ["solve", "equation", "matrix", "integral", "math", "linear"]):
        key = "mathematics"
    elif any(k in lower for k in ["summarize", "rest", "graphql", "trade-off", "bullet"]):
        key = "summarization"
    else:
        key = "general_knowledge"

    _, template = DEMO_SAMPLES[key]
    return key, template
