"""Curated, clearly-labelled sample evaluations for zero-quota Demo Mode."""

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
                    "DEMO SAMPLE: Pre-recorded structured estimate for zero-quota demonstration."
                ),
            ),
            model_predictions=[
                ModelPredictionItem(
                    model_id="gemini-2.5-flash",
                    provider="Google",
                    suitability_range=SuitabilityRange(min=84, max=90),
                    predicted_latency_seconds=LatencyRange(min=1.1, max=2.2),
                    estimated_cost=CostRange(min=0.0004, max=0.0010),
                    reason="Strong algorithmic code generation at low estimated latency and cost.",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="gemini-2.5-pro",
                    provider="Google",
                    suitability_range=SuitabilityRange(min=91, max=96),
                    predicted_latency_seconds=LatencyRange(min=2.5, max=4.8),
                    estimated_cost=CostRange(min=0.0040, max=0.0110),
                    reason="High algorithmic reasoning accuracy and thorough edge-case handling.",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="gpt-4.1",
                    provider="OpenAI",
                    suitability_range=SuitabilityRange(min=92, max=97),
                    predicted_latency_seconds=LatencyRange(min=2.2, max=4.4),
                    estimated_cost=CostRange(min=0.0045, max=0.0105),
                    reason="Strong code synthesis and structured complexity explanation.",
                    confidence="medium",
                ),
                ModelPredictionItem(
                    model_id="claude-sonnet-4",
                    provider="Anthropic",
                    suitability_range=SuitabilityRange(min=92, max=97),
                    predicted_latency_seconds=LatencyRange(min=2.4, max=4.6),
                    estimated_cost=CostRange(min=0.0060, max=0.0140),
                    reason="Clear, well-structured Java implementations and reasoning.",
                    confidence="medium",
                ),
                ModelPredictionItem(
                    model_id="grok-3-mini",
                    provider="xAI",
                    suitability_range=SuitabilityRange(min=80, max=86),
                    predicted_latency_seconds=LatencyRange(min=1.3, max=2.6),
                    estimated_cost=CostRange(min=0.0006, max=0.0014),
                    reason="Compact reasoning model suited for standard interview algorithms.",
                    confidence="medium",
                ),
                ModelPredictionItem(
                    model_id="llama-3.3-70b",
                    provider="Meta (Open Weights)",
                    suitability_range=SuitabilityRange(min=78, max=85),
                    predicted_latency_seconds=LatencyRange(min=1.4, max=3.0),
                    estimated_cost=None,
                    reason="Capable open-weights coding model; hosting cost depends on provider.",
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
                    "DEMO SAMPLE: Pre-recorded structured estimate for zero-quota demonstration."
                ),
            ),
            model_predictions=[
                ModelPredictionItem(
                    model_id="gemini-2.5-pro",
                    provider="Google",
                    suitability_range=SuitabilityRange(min=92, max=97),
                    predicted_latency_seconds=LatencyRange(min=2.2, max=4.0),
                    estimated_cost=CostRange(min=0.0035, max=0.0090),
                    reason="High reliability on multi-step Gaussian elimination.",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="gemini-2.5-flash",
                    provider="Google",
                    suitability_range=SuitabilityRange(min=83, max=89),
                    predicted_latency_seconds=LatencyRange(min=0.9, max=1.8),
                    estimated_cost=CostRange(min=0.0003, max=0.0008),
                    reason="Fast symbolic steps with low estimated token cost.",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="grok-3-mini",
                    provider="xAI",
                    suitability_range=SuitabilityRange(min=85, max=91),
                    predicted_latency_seconds=LatencyRange(min=1.2, max=2.3),
                    estimated_cost=CostRange(min=0.0005, max=0.0012),
                    reason="Reasoning-tuned compact model suited for algebraic checks.",
                    confidence="medium",
                ),
                ModelPredictionItem(
                    model_id="gpt-4.1",
                    provider="OpenAI",
                    suitability_range=SuitabilityRange(min=90, max=95),
                    predicted_latency_seconds=LatencyRange(min=2.0, max=3.8),
                    estimated_cost=CostRange(min=0.0038, max=0.0085),
                    reason="Strong mathematical verification and clear formatting.",
                    confidence="medium",
                ),
            ],
        ),
    ),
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
                    "DEMO SAMPLE: Pre-recorded structured estimate for zero-quota demonstration."
                ),
            ),
            model_predictions=[
                ModelPredictionItem(
                    model_id="gpt-4o-mini",
                    provider="OpenAI",
                    suitability_range=SuitabilityRange(min=86, max=92),
                    predicted_latency_seconds=LatencyRange(min=0.7, max=1.4),
                    estimated_cost=CostRange(min=0.0002, max=0.0006),
                    reason="Fast, low-cost model well-suited for foundational CS explanations.",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="gemini-2.5-flash",
                    provider="Google",
                    suitability_range=SuitabilityRange(min=88, max=93),
                    predicted_latency_seconds=LatencyRange(min=0.8, max=1.5),
                    estimated_cost=CostRange(min=0.0002, max=0.0006),
                    reason="Clear educational structure with low predicted latency.",
                    confidence="high",
                ),
                ModelPredictionItem(
                    model_id="claude-sonnet-4",
                    provider="Anthropic",
                    suitability_range=SuitabilityRange(min=90, max=95),
                    predicted_latency_seconds=LatencyRange(min=1.8, max=3.2),
                    estimated_cost=CostRange(min=0.0030, max=0.0070),
                    reason="High clarity explanations, though costlier for simple queries.",
                    confidence="medium",
                ),
            ],
        ),
    ),
}


def pick_demo_sample_for_query(query_text: str) -> Tuple[str, GeminiEvaluationPayload]:
    """Select the closest clearly-labelled sample payload based on query keywords."""
    lower = query_text.lower()
    if any(k in lower for k in ["java", "python", "code", "algorithm", "bug", "sql", "function", "palindrome"]):
        key = "programming"
    elif any(k in lower for k in ["solve", "equation", "matrix", "integral", "math", "calculate", "probability"]):
        key = "mathematics"
    else:
        key = "general_knowledge"

    _, template = DEMO_SAMPLES[key]
    return key, template
