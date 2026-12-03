from __future__ import annotations

import base64
import time
from typing import Any, Dict, List, Optional

import httpx

from app.providers.base import (
    AttachmentPayload,
    BaseModelExecutor,
    ProviderConfigError,
    ProviderExecutionError,
    ProviderExecutionResult,
    calculate_cost_usd,
    estimate_token_count,
    get_pooled_async_client,
)


class GeminiExecutor(BaseModelExecutor):
    """Google Gemini REST API executor with multimodal image and audio support."""

    provider_name = "google"

    def __init__(
        self,
        api_key: str,
        timeout_seconds: float = 30.0,
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.timeout_seconds = timeout_seconds
        self.base_url = base_url.rstrip("/")
        self.transport = transport

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _build_payload(
        self,
        prompt: str,
        system_prompt: str,
        max_output_tokens: int,
        temperature: float,
        attachments: Optional[List[AttachmentPayload]],
    ) -> Dict[str, Any]:
        parts: List[Dict[str, Any]] = []
        for item in attachments or []:
            if (item.is_image or item.is_audio) and item.raw_bytes:
                parts.append(
                    {
                        "inlineData": {
                            "mimeType": item.content_type,
                            "data": base64.b64encode(item.raw_bytes).decode("ascii"),
                        }
                    }
                )
        parts.append({"text": prompt})

        payload: Dict[str, Any] = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_output_tokens,
            },
        }
        if system_prompt.strip():
            payload["systemInstruction"] = {"parts": [{"text": system_prompt.strip()}]}
        return payload

    async def execute(
        self,
        *,
        model_id: str,
        prompt: str,
        system_prompt: str = "",
        max_output_tokens: int = 1024,
        temperature: float = 0.2,
        attachments: Optional[List[AttachmentPayload]] = None,
        input_cost_per_1m_usd: float = 0.0,
        output_cost_per_1m_usd: float = 0.0,
    ) -> ProviderExecutionResult:
        if not self.is_configured():
            raise ProviderConfigError("GEMINI_API_KEY is not configured in backend/.env or environment.")

        url = f"{self.base_url}/models/{model_id}:generateContent"
        payload = self._build_payload(prompt, system_prompt, max_output_tokens, temperature, attachments)
        started = time.perf_counter()

        try:
            if self.transport is None:
                client = get_pooled_async_client(self.timeout_seconds)
                response = await client.post(
                    url,
                    params={"key": self.api_key},
                    json=payload,
                    headers={"Content-Type": "application/json"},
                )
            else:
                async with httpx.AsyncClient(timeout=self.timeout_seconds, transport=self.transport) as client:
                    response = await client.post(
                        url,
                        params={"key": self.api_key},
                        json=payload,
                        headers={"Content-Type": "application/json"},
                    )
        except httpx.TimeoutException as exc:
            raise ProviderExecutionError(f"Gemini request timed out after {self.timeout_seconds}s.", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise ProviderExecutionError(f"Gemini transport error: {exc}", retryable=True) from exc

        latency_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
        if response.status_code >= 400:
            detail = response.text[:400]
            retryable = response.status_code in (429, 500, 502, 503, 504)
            raise ProviderExecutionError(
                f"Gemini API returned HTTP {response.status_code} for {model_id}: {detail}",
                status_code=response.status_code,
                retryable=retryable,
            )

        data = response.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise ProviderExecutionError(f"Gemini returned no candidates for model {model_id}.")

        first_candidate = candidates[0]
        parts = ((first_candidate.get("content") or {}).get("parts")) or []
        text = "\n".join(part.get("text", "") for part in parts if isinstance(part, dict) and part.get("text")).strip()
        if not text:
            raise ProviderExecutionError(f"Gemini returned empty text for model {model_id}.")

        usage = data.get("usageMetadata") or {}
        if "promptTokenCount" in usage or "candidatesTokenCount" in usage:
            input_tokens = int(usage.get("promptTokenCount") or estimate_token_count(system_prompt + prompt))
            output_tokens = int(usage.get("candidatesTokenCount") or estimate_token_count(text))
            token_source = "api_usage"
        else:
            input_tokens = estimate_token_count(system_prompt + "\n" + prompt)
            output_tokens = estimate_token_count(text)
            token_source = "estimated"

        cost_usd = calculate_cost_usd(input_tokens, output_tokens, input_cost_per_1m_usd, output_cost_per_1m_usd)
        return ProviderExecutionResult(
            text=text,
            model_id=model_id,
            provider=self.provider_name,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
            cost_usd=cost_usd,
            finish_reason=str(first_candidate.get("finishReason") or "STOP").lower(),
            token_source=token_source,
            raw_metadata={"usage": usage},
        )
