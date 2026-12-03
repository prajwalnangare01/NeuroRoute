from __future__ import annotations

import base64
import json
import time
from typing import Any, Awaitable, Callable, Dict, List, Optional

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


class OpenAICompatibleExecutor(BaseModelExecutor):
    """Executor for OpenAI-compatible Chat Completions providers (Groq Cloud, OpenAI)."""

    def __init__(
        self,
        *,
        provider_name: str,
        api_key: str,
        base_url: str,
        timeout_seconds: float = 30.0,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        self.provider_name = provider_name
        self.api_key = (api_key or "").strip()
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.transport = transport

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _build_messages(
        self,
        prompt: str,
        system_prompt: str,
        attachments: Optional[List[AttachmentPayload]],
    ) -> List[Dict[str, Any]]:
        messages: List[Dict[str, Any]] = []
        if system_prompt.strip():
            messages.append({"role": "system", "content": system_prompt.strip()})

        image_items = [item for item in (attachments or []) if item.is_image and item.raw_bytes]
        if image_items:
            content_parts: List[Dict[str, Any]] = [{"type": "text", "text": prompt}]
            for item in image_items:
                b64 = base64.b64encode(item.raw_bytes).decode("ascii")
                content_parts.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{item.content_type};base64,{b64}"},
                    }
                )
            messages.append({"role": "user", "content": content_parts})
        else:
            messages.append({"role": "user", "content": prompt})
        return messages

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
        on_token: Optional[Callable[[str], Awaitable[None]]] = None,
    ) -> ProviderExecutionResult:
        if not self.is_configured():
            raise ProviderConfigError(f"{self.provider_name.upper()}_API_KEY is not configured.")

        url = f"{self.base_url}/chat/completions"
        payload: Dict[str, Any] = {
            "model": model_id,
            "messages": self._build_messages(prompt, system_prompt, attachments),
            "max_tokens": max_output_tokens,
            "temperature": temperature,
        }
        if "gpt-oss" in model_id.lower():
            payload["reasoning_effort"] = "low"

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        started = time.perf_counter()

        # Use SSE streaming when running on the live pooled client to measure real TTFT + completion latency
        if self.transport is None:
            stream_payload = {
                **payload,
                "stream": True,
                "stream_options": {"include_usage": True},
            }
            client = get_pooled_async_client(self.timeout_seconds)
            text_parts: List[str] = []
            ttft_ms: Optional[int] = None
            finish_reason = "stop"
            usage: Dict[str, Any] = {}
            try:
                async with client.stream("POST", url, json=stream_payload, headers=headers) as response:
                    if response.status_code >= 400:
                        err_body = (await response.aread()).decode("utf-8", errors="replace")[:400]
                        retryable = response.status_code in (429, 500, 502, 503, 504)
                        raise ProviderExecutionError(
                            f"{self.provider_name} API returned HTTP {response.status_code} for {model_id}: {err_body}",
                            status_code=response.status_code,
                            retryable=retryable,
                        )
                    async for line in response.aiter_lines():
                        if not line.startswith("data: ") or line == "data: [DONE]":
                            continue
                        chunk = json.loads(line[6:])
                        if chunk.get("usage"):
                            usage = chunk["usage"]
                        elif isinstance(chunk.get("x_groq"), dict) and chunk["x_groq"].get("usage"):
                            usage = chunk["x_groq"]["usage"]
                        choices = chunk.get("choices") or []
                        if choices:
                            ch0 = choices[0]
                            if ch0.get("finish_reason"):
                                finish_reason = str(ch0["finish_reason"]).lower()
                            delta = ch0.get("delta") or {}
                            piece = delta.get("content") or ""
                            if (piece or delta.get("reasoning")) and ttft_ms is None:
                                ttft_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
                            if piece:
                                text_parts.append(piece)
                                if on_token is not None:
                                    await on_token(piece)
            except httpx.TimeoutException as exc:
                raise ProviderExecutionError(
                    f"{self.provider_name} request timed out after {self.timeout_seconds}s.",
                    retryable=True,
                ) from exc
            except httpx.HTTPError as exc:
                raise ProviderExecutionError(f"{self.provider_name} transport error: {exc}", retryable=True) from exc

            latency_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
            text = "".join(text_parts).strip()
            if not text:
                raise ProviderExecutionError(
                    f"{self.provider_name} returned empty content for model {model_id}.",
                    retryable=True,
                )
        else:
            try:
                async with httpx.AsyncClient(timeout=self.timeout_seconds, transport=self.transport) as client:
                    response = await client.post(url, json=payload, headers=headers)
            except httpx.TimeoutException as exc:
                raise ProviderExecutionError(
                    f"{self.provider_name} request timed out after {self.timeout_seconds}s.",
                    retryable=True,
                ) from exc
            except httpx.HTTPError as exc:
                raise ProviderExecutionError(f"{self.provider_name} transport error: {exc}", retryable=True) from exc

            latency_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
            ttft_ms = latency_ms
            if response.status_code >= 400:
                detail = response.text[:400]
                retryable = response.status_code in (429, 500, 502, 503, 504)
                raise ProviderExecutionError(
                    f"{self.provider_name} API returned HTTP {response.status_code} for {model_id}: {detail}",
                    status_code=response.status_code,
                    retryable=retryable,
                )

            data = response.json()
            choices = data.get("choices") or []
            if not choices:
                raise ProviderExecutionError(f"{self.provider_name} returned no choices for model {model_id}.")

            first_choice = choices[0]
            message = first_choice.get("message") or {}
            text = str(message.get("content") or "").strip()
            if not text:
                raise ProviderExecutionError(
                    f"{self.provider_name} returned empty content for model {model_id}.",
                    retryable=True,
                )
            finish_reason = str(first_choice.get("finish_reason") or "stop").lower()
            usage = data.get("usage") or {}

        if "prompt_tokens" in usage or "completion_tokens" in usage:
            input_tokens = int(usage.get("prompt_tokens") or estimate_token_count(system_prompt + prompt))
            output_tokens = int(usage.get("completion_tokens") or estimate_token_count(text))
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
            ttft_ms=ttft_ms,
            cost_usd=cost_usd,
            finish_reason=finish_reason,
            token_source=token_source,
            raw_metadata={"usage": usage},
        )
