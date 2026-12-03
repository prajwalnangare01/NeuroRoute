"""Application configuration loaded from backend environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Dict, List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT_DIR / ".env"


class Settings(BaseSettings):
    """Typed backend settings. API keys never leave the backend."""

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE) if ENV_FILE.exists() else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "NeuroRoute"
    app_version: str = "2.0.0"
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    cors_origins_raw: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        alias="CORS_ORIGINS",
    )

    # Supabase PostgreSQL in production; local SQLite fallback when unset in dev
    database_url: str = Field(default="", alias="DATABASE_URL")

    # Google Gemini (Free tier via Google AI Studio)
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_fast_model: str = Field(default="gemini-3.5-flash-lite", alias="GEMINI_FAST_MODEL")
    gemini_strong_model: str = Field(default="gemini-3.5-flash", alias="GEMINI_STRONG_MODEL")

    # Groq Cloud (Free tier — fast open-weights models verified on Groq)
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    groq_small_model: str = Field(default="allam-2-7b", alias="GROQ_SMALL_MODEL")
    groq_medium_model: str = Field(default="qwen/qwen3.8-27b", alias="GROQ_MEDIUM_MODEL")
    groq_large_model: str = Field(default="openai/gpt-oss-120b", alias="GROQ_LARGE_MODEL")

    # Optional OpenAI provider
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o-mini", alias="OPENAI_MODEL")

    # Inference & Safety Limits
    provider_timeout_seconds: float = Field(default=30.0, alias="PROVIDER_TIMEOUT_SECONDS")
    max_query_chars: int = Field(default=20000, alias="MAX_QUERY_CHARS")
    max_upload_bytes: int = Field(default=5_242_880, alias="MAX_UPLOAD_BYTES")
    confidence_escalation_threshold: float = Field(
        default=0.75, alias="CONFIDENCE_ESCALATION_THRESHOLD"
    )
    default_execution_budget_usd: float = Field(
        default=0.02, alias="DEFAULT_EXECUTION_BUDGET_USD"
    )

    @property
    def effective_database_url(self) -> str:
        url = self.database_url.strip()
        if url:
            return url
        return f"sqlite:///{(ROOT_DIR / 'backend' / 'neuroroute_local.db').as_posix()}"

    @property
    def database_backend(self) -> str:
        url = self.effective_database_url
        if url.startswith("postgresql"):
            return "supabase_postgresql"
        if url.startswith("sqlite"):
            return "local_sqlite"
        return "other"

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.cors_origins_raw.split(",") if o.strip()]

    @property
    def connected_providers(self) -> Dict[str, bool]:
        return {
            "google": bool(self.gemini_api_key.strip()),
            "groq": bool(self.groq_api_key.strip()),
            "openai": bool(self.openai_api_key.strip()),
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
