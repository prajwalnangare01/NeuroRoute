"""Validation and sanitization for raw Gemini JSON responses."""

from dataclasses import dataclass
import json
import re
from typing import Any, Dict, List, Set

from pydantic import ValidationError

from app.gemini_service.schemas import GeminiEvaluationPayload, ModelPredictionItem


class GeminiMalformedResponseError(Exception):
    """Raised when Gemini returns invalid JSON or fails schema validation."""


@dataclass
class ValidatedGeminiResponse:
    """Validated evaluation payload alongside any filtered unsupported model IDs."""

    payload: GeminiEvaluationPayload
    unsupported_model_ids: List[str]
    raw_json: Dict[str, Any]


def _strip_json_fences(raw_text: str) -> str:
    """Remove optional Markdown ```json ... ``` wrappers if Gemini emits them."""
    cleaned = raw_text.strip()
    fence_match = re.match(r"^```(?:json)?\s*\n?(.*?)\n?```$", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()
    return cleaned


def parse_and_validate_gemini_response(
    raw_text: str,
    allowed_model_ids: Set[str],
) -> ValidatedGeminiResponse:
    """Parse JSON text, validate ranges with Pydantic, and filter unsupported model IDs."""
    if not raw_text or not raw_text.strip():
        raise GeminiMalformedResponseError("Gemini returned an empty response body.")

    cleaned = _strip_json_fences(raw_text)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise GeminiMalformedResponseError(f"Gemini returned invalid JSON: {exc.msg}") from exc

    if not isinstance(parsed, dict):
        raise GeminiMalformedResponseError("Gemini response root must be a JSON object.")

    try:
        validated = GeminiEvaluationPayload.model_validate(parsed)
    except ValidationError as exc:
        raise GeminiMalformedResponseError(
            f"Gemini JSON failed schema validation: {exc.errors()[0]['msg']}"
        ) from exc

    supported_predictions: List[ModelPredictionItem] = []
    unsupported_ids: List[str] = []
    seen_ids: Set[str] = set()

    for pred in validated.model_predictions:
        if pred.model_id not in allowed_model_ids:
            unsupported_ids.append(pred.model_id)
            continue
        if pred.model_id in seen_ids:
            continue
        seen_ids.add(pred.model_id)
        supported_predictions.append(pred)

    if not supported_predictions:
        raise GeminiMalformedResponseError(
            "Gemini did not return any predictions matching enabled models in the NeuroRoute catalogue."
        )

    final_payload = GeminiEvaluationPayload(
        query_analysis=validated.query_analysis,
        model_predictions=supported_predictions,
    )
    return ValidatedGeminiResponse(
        payload=final_payload,
        unsupported_model_ids=unsupported_ids,
        raw_json=parsed,
    )
