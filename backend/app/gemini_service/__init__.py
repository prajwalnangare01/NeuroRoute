"""Google Gemini evaluation service (the sole external AI API in NeuroRoute)."""

from app.gemini_service.client import (
    GeminiConfigError,
    GeminiEvaluationResult,
    GeminiMalformedResponseError,
    GeminiQuotaError,
    GeminiServiceError,
    GeminiTimeoutError,
    evaluate_query_with_gemini,
)
from app.gemini_service.schemas import (
    CostRange,
    GeminiEvaluationPayload,
    LatencyRange,
    ModelPredictionItem,
    QueryAnalysisResult,
    SuitabilityRange,
)

__all__ = [
    "CostRange",
    "GeminiConfigError",
    "GeminiEvaluationPayload",
    "GeminiEvaluationResult",
    "GeminiMalformedResponseError",
    "GeminiQuotaError",
    "GeminiServiceError",
    "GeminiTimeoutError",
    "LatencyRange",
    "ModelPredictionItem",
    "QueryAnalysisResult",
    "SuitabilityRange",
    "evaluate_query_with_gemini",
]
