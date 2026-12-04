from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.meta_cache import get_metadata_cache
from app.database.session import check_database_health, get_db
from app.providers.registry import get_provider_registry

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    db_ok = True
    db_error = None
    doc_count = 0
    enabled_models = 0
    cache_count = 0
    controls = {"max_budget_per_query_usd": settings.default_execution_budget_usd, "approval_mode": "auto"}

    try:
        row = db.execute(
            text(
                "SELECT "
                "(SELECT COUNT(*) FROM knowledge_documents), "
                "(SELECT COUNT(*) FROM model_specs WHERE is_enabled = :enabled), "
                "(SELECT COUNT(*) FROM prompt_cache_entries)"
            ),
            {"enabled": True},
        ).first()
        if row is not None:
            doc_count, enabled_models, cache_count = int(row[0] or 0), int(row[1] or 0), int(row[2] or 0)
        _, active_pol, _ = get_metadata_cache().get_bundle(db)
        if active_pol is not None:
            controls = {
                "max_budget_per_query_usd": round(float(getattr(active_pol, "max_budget_per_query_usd", 0.02) or 0.02), 6),
                "approval_mode": str(getattr(active_pol, "approval_mode", "auto") or "auto"),
            }
    except Exception:
        db_ok, db_error = check_database_health()

    registry = get_provider_registry()
    return {
        "status": "ok" if db_ok else "degraded",
        "app_name": settings.app_name,
        "version": settings.app_version,
        "database_backend": settings.database_backend,
        "database_ok": db_ok,
        "database_error": db_error,
        "connected_providers": registry.configured_status(),
        "knowledge_doc_count": doc_count,
        "enabled_model_count": enabled_models,
        "cache_entry_count": cache_count,
        "execution_controls": controls,
    }
