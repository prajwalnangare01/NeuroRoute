from __future__ import annotations

from typing import Dict, Optional

from app.config import Settings, get_settings
from app.providers.base import BaseModelExecutor, ProviderConfigError
from app.providers.gemini_executor import GeminiExecutor
from app.providers.openai_compat_executor import OpenAICompatibleExecutor


class ProviderRegistry:
    """Registry resolving provider names ('google', 'groq', 'openai') to live executors."""

    def __init__(self, executors: Optional[Dict[str, BaseModelExecutor]] = None) -> None:
        self._executors: Dict[str, BaseModelExecutor] = executors or {}

    @classmethod
    def from_settings(cls, settings: Optional[Settings] = None) -> "ProviderRegistry":
        cfg = settings or get_settings()
        return cls(
            executors={
                "google": GeminiExecutor(
                    api_key=cfg.gemini_api_key,
                    timeout_seconds=cfg.provider_timeout_seconds,
                ),
                "groq": OpenAICompatibleExecutor(
                    provider_name="groq",
                    api_key=cfg.groq_api_key,
                    base_url="https://api.groq.com/openai/v1",
                    timeout_seconds=cfg.provider_timeout_seconds,
                ),
                "openai": OpenAICompatibleExecutor(
                    provider_name="openai",
                    api_key=cfg.openai_api_key,
                    base_url="https://api.openai.com/v1",
                    timeout_seconds=cfg.provider_timeout_seconds,
                ),
            }
        )

    def get(self, provider: str) -> BaseModelExecutor:
        key = (provider or "").strip().lower()
        if key not in self._executors:
            raise ProviderConfigError(f"Unsupported provider '{provider}'.")
        return self._executors[key]

    def is_provider_configured(self, provider: str) -> bool:
        key = (provider or "").strip().lower()
        executor = self._executors.get(key)
        return bool(executor and executor.is_configured())

    def configured_status(self) -> Dict[str, bool]:
        return {name: exec_.is_configured() for name, exec_ in self._executors.items()}


def get_provider_registry() -> ProviderRegistry:
    """Build a fresh ProviderRegistry from current settings."""
    return ProviderRegistry.from_settings(get_settings())
