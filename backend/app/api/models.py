"""Model catalogue endpoint (reference specifications only; no external model calls)."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.model_registry.schemas import ModelCatalogueOut
from app.model_registry.service import list_catalogue_models

router = APIRouter(prefix="/api", tags=["models"])


@router.get("/models", response_model=List[ModelCatalogueOut])
def get_models(
    provider: Optional[str] = Query(default=None, description="Filter by provider name"),
    only_enabled: bool = Query(default=False, description="Only return enabled catalogue models"),
    db: Session = Depends(get_db),
) -> List[ModelCatalogueOut]:
    """List reference models, capabilities, modalities, and public reference pricing."""
    try:
        return list_catalogue_models(db, provider_name=provider, only_enabled=only_enabled)
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail=f"Supabase unavailable: {exc.__class__.__name__}")
