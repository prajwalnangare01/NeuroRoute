from __future__ import annotations

import asyncio
import math
import weakref
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import httpx


_LOOP_CLIENTS: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, httpx.AsyncClient]" = (
    weakref.WeakKeyDictionary()
)


def get_pooled_async_client(timeout_seconds: float = 30.0) -> httpx.AsyncClient:
    """Return a keep-alive pooled httpx.AsyncClient bound safely to the current running event loop."""
    loop = asyncio.get_running_loop()
    client = _LOOP_CLIENTS.get(loop)
    if client is None or client.is_closed:
        client = httpx.AsyncClient(
            timeout=timeout_seconds,
            limits=httpx.Limits(max_keepalive_connections=20, max_connections=50, keepalive_expiry=60.0),
        )
        _LOOP_CLIENTS[loop] = client
    return client


class ProviderConfigError(RuntimeError):
    """Raised when a required provider API key or configuration is missing."""


class ProviderExecutionError(RuntimeError):
    """Raised when an external AI provider call fails or returns invalid output."""

    def __init__(self, message: str, status_code: Optional[int] = None, retryable: bool = False) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


@dataclass
class AttachmentPayload:
    """In-memory normalized user upload attached to a chat request."""

    filename: str
    content_type: str
    raw_bytes: bytes
    extracted_text: str = ""

    @property
    def is_image(self) -> bool:
        return self.content_type.startswith("image/")

    @property
    def is_audio(self) -> bool:
        return self.content_type.startswith("audio/")


@dataclass
class ProviderExecutionResult:
    """Standardized response and telemetry returned by every model executor."""

    text: str
    model_id: str
    provider: str
    input_tokens: int
    output_tokens: int
    latency_ms: int
    cost_usd: float
    ttft_ms: Optional[int] = None
    finish_reason: str = "stop"
    token_source: str = "api_usage"
    raw_metadata: Dict[str, Any] = field(default_factory=dict)


def estimate_token_count(text: str) -> int:
    """Conservative token count approximation (~4 chars per token) when usage metadata is absent."""
    cleaned = text or ""
    if not cleaned:
        return 0
    return max(1, math.ceil(len(cleaned) / 4))


def calculate_cost_usd(
    input_tokens: int,
    output_tokens: int,
    input_cost_per_1m_usd: float,
    output_cost_per_1m_usd: float,
) -> float:
    """Calculate USD cost using official per-1M token pricing."""
    safe_in = max(0, int(input_tokens))
    safe_out = max(0, int(output_tokens))
    cost = (safe_in * float(input_cost_per_1m_usd) + safe_out * float(output_cost_per_1m_usd)) / 1_000_000.0
    return round(cost, 8)


class BaseModelExecutor(ABC):
    """Common interface implemented by every LLM inference provider adapter."""

    provider_name: str = ""

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True when the provider has a non-empty API key configured."""

    @abstractmethod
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
        """Execute inference against the provider API and capture tokens, latency, and cost."""
