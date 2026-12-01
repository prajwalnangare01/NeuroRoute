"""HTTP client for Google Gemini structured query evaluation."""

from dataclasses import dataclass
import time
from typing import Any, Dict, List, Optional

import httpx

from app.config import get_settings
from app.gemini_service.prompt_builder import (
    GEMINI_RESPONSE_SCHEMA,
    build_gemini_evaluation_prompt,
)
from app.gemini_service.schemas import GeminiEvaluationPayload
from app.gemini_service.validator import (
    GeminiMalformedResponseError,
    parse_and_validate_gemini_response,
)
from app.model_registry.schemas import ModelCatalogueOut

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


class GeminiServiceError(Exception):
    """Base error for Google Gemini API failures."""


class GeminiConfigError(GeminiServiceError):
    """Raised when GEMINI_API_KEY is missing or request parameters are invalid."""


class GeminiTimeoutError(GeminiServiceError):
    """Raised when Gemini API calls exceed timeout after retries."""


class GeminiQuotaError(GeminiServiceError):
    """Raised when Gemini API returns rate limit or quota exhaustion (HTTP 429)."""


@dataclass
class GeminiEvaluationResult:
    """Validated Gemini output plus telemetry from the analyzer call."""

    payload: GeminiEvaluationPayload
    analyzer_model: str
    gemini_latency_ms: float
    input_tokens: Optional[int]
    output_tokens: Optional[int]
    unsupported_model_ids: List[str]
    raw_json: Dict[str, Any]


def _extract_gemini_text(response_json: Dict[str, Any]) -> str:
    """Extract candidate text from Gemini generateContent JSON payload."""
    candidates = response_json.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        prompt_feedback = response_json.get("promptFeedback", {})
        block_reason = prompt_feedback.get("blockReason")
        if block_reason:
            raise GeminiMalformedResponseError(
                f"Gemini blocked or returned no candidates (reason: {block_reason})."
            )
        raise GeminiMalformedResponseError("Gemini response contained no candidates.")

    first = candidates[0]
    parts = first.get("content", {}).get("parts", [])
    text_chunks = [p.get("text", "") for p in parts if isinstance(p, dict) and p.get("text")]
    return "\n".join(text_chunks).strip()


def evaluate_query_with_gemini(
    query_text: str,
    catalogue_models: List[ModelCatalogueOut],
    document_excerpt: str = "",
    http_client: Optional[httpx.Client] = None,
) -> GeminiEvaluationResult:
    """Send query + model catalogue to Gemini and return validated evaluation & predictions."""
    settings = get_settings()

    if not query_text or not query_text.strip():
        raise ValueError("Query text cannot be empty.")
    if len(query_text) > settings.max_query_chars:
        raise ValueError(
            f"Query length ({len(query_text)} chars) exceeds maximum allowed ({settings.max_query_chars})."
        )
    if not settings.is_gemini_configured:
        raise GeminiConfigError(
            "GEMINI_API_KEY is not configured. Add it to .env or enable Demo Mode to explore sample evaluations."
        )

    enabled_models = [m for m in catalogue_models if m.is_enabled]
    if not enabled_models:
        raise GeminiConfigError("No enabled models exist in the NeuroRoute catalogue.")

    allowed_ids = {m.model_id for m in enabled_models}
    prompt = build_gemini_evaluation_prompt(
        query_text=query_text,
        catalogue_models=enabled_models,
        document_excerpt=document_excerpt,
    )

    model_name = settings.gemini_analyzer_model.strip()
    url = f"{GEMINI_BASE_URL}/models/{model_name}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": settings.gemini_api_key.strip(),
    }
    request_body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
            "responseSchema": GEMINI_RESPONSE_SCHEMA,
        },
    }

    max_attempts = max(1, settings.gemini_max_retries + 1)
    timeout = httpx.Timeout(settings.gemini_timeout_seconds)
    last_error: Optional[Exception] = None

    own_client = http_client is None
    client = http_client or httpx.Client(timeout=timeout)
    try:
        for attempt in range(max_attempts):
            started = time.perf_counter()
            try:
                resp = client.post(url, headers=headers, json=request_body, timeout=timeout)
                elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
            except httpx.TimeoutException as exc:
                last_error = GeminiTimeoutError(
                    f"Gemini API request timed out after {settings.gemini_timeout_seconds}s."
                )
                if attempt < max_attempts - 1:
                    continue
                raise last_error from exc
            except httpx.RequestError as exc:
                last_error = GeminiServiceError(f"Network error calling Gemini API: {exc}")
                if attempt < max_attempts - 1:
                    continue
                raise last_error from exc

            if resp.status_code == 429:
                raise GeminiQuotaError(
                    "Gemini API free-tier rate limit or quota exceeded (HTTP 429). "
                    "Wait briefly or use Demo Mode."
                )

            if resp.status_code >= 500:
                last_error = GeminiServiceError(
                    f"Gemini API returned server error HTTP {resp.status_code}."
                )
                if attempt < max_attempts - 1:
                    continue
                raise last_error

            if resp.status_code >= 400:
                detail = resp.text[:300]
                if "RESOURCE_EXHAUSTED" in detail or "quota" in detail.lower():
                    raise GeminiQuotaError(
                        "Gemini API quota exhausted. Wait for quota reset or use Demo Mode."
                    )
                raise GeminiServiceError(f"Gemini API error HTTP {resp.status_code}: {detail}")

            try:
                resp_json = resp.json()
            except ValueError as exc:
                raise GeminiMalformedResponseError("Gemini HTTP response was not valid JSON.") from exc

            raw_text = _extract_gemini_text(resp_json)
            validated = parse_and_validate_gemini_response(raw_text, allowed_model_ids=allowed_ids)

            usage = resp_json.get("usageMetadata", {})
            return GeminiEvaluationResult(
                payload=validated.payload,
                analyzer_model=model_name,
                gemini_latency_ms=elapsed_ms,
                input_tokens=usage.get("promptTokenCount"),
                output_tokens=usage.get("candidatesTokenCount"),
                unsupported_model_ids=validated.unsupported_model_ids,
                raw_json=validated.raw_json,
            )
    finally:
        if own_client:
            client.close()

    raise last_error or GeminiServiceError("Gemini evaluation failed.")
