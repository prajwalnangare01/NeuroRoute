"""Health check endpoint reporting Supabase PostgreSQL and Gemini configuration status."""

from fastapi import APIRouter

from app.config import get_settings
from app.database.session import check_database_health
from app.model_registry.schemas import HealthOut

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthOut)
def health_check() -> HealthOut:
    """Return service health, Supabase DB connectivity, and Gemini config flags (never secrets)."""
    settings = get_settings()
    db_ok, db_err = check_database_health()

    return HealthOut(
        status="ok" if db_ok else "degraded",
        service=settings.app_name,
        version=settings.app_version,
        database_configured=settings.is_database_configured,
        database_connected=db_ok,
        database_backend="supabase_postgresql",
        database_error=db_err,
        gemini_configured=settings.is_gemini_configured,
        gemini_analyzer_model=settings.gemini_analyzer_model,
        demo_mode_enabled=settings.demo_mode_enabled,
    )
