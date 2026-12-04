from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.models import KnowledgeDocument, ModelSpec, PromptCacheEntry
from app.database.session import check_database_health, get_db
from app.providers.registry import get_provider_registry

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    db_ok, db_error = check_database_health()
    registry = get_provider_registry()
    doc_count = db.query(KnowledgeDocument).count() if db_ok else 0
    enabled_models = db.query(ModelSpec).filter(ModelSpec.is_enabled.is_(True)).count() if db_ok else 0
    cache_count = db.query(PromptCacheEntry).count() if db_ok else 0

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
    }
