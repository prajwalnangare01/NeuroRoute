"""Application configuration loaded exclusively from backend environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT_DIR / ".env"


class Settings(BaseSettings):
    """Typed backend configuration. Secrets are never exposed to the frontend."""

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE) if ENV_FILE.exists() else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "NeuroRoute API"
    app_version: str = "1.0.0"
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    cors_origins_raw: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        alias="CORS_ORIGINS",
    )

    # Supabase PostgreSQL connection string
    database_url: str = Field(default="", alias="DATABASE_URL")

    # Google Gemini API (the only external AI provider)
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_analyzer_model: str = Field(
        default="gemini-3.5-flash-lite",
        alias="GEMINI_ANALYZER_MODEL",
    )
    gemini_timeout_seconds: float = Field(default=20.0, alias="GEMINI_TIMEOUT_SECONDS")
    gemini_max_retries: int = Field(default=2, alias="GEMINI_MAX_RETRIES")

    # Safety & Demo Mode
    max_query_chars: int = Field(default=12000, alias="MAX_QUERY_CHARS")
    demo_mode_enabled: bool = Field(default=True, alias="DEMO_MODE_ENABLED")

    @property
    def cors_origins(self) -> List[str]:
        """Parse comma-separated CORS origins cleanly."""
        return [o.strip() for o in self.cors_origins_raw.split(",") if o.strip()]

    @property
    def is_database_configured(self) -> bool:
        """Return True when a PostgreSQL DATABASE_URL is provided."""
        url = self.database_url.strip()
        return url.startswith("postgresql")

    @property
    def is_gemini_configured(self) -> bool:
        """Return True when GEMINI_API_KEY is present."""
        return bool(self.gemini_api_key.strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
