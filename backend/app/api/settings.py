"""Settings endpoints for scoring weights, priorities, and model catalogue metadata."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.model_registry.schemas import SettingsOut, SettingsUpdate
from app.model_registry.service import get_settings_payload, update_settings_payload

router = APIRouter(prefix="/api", tags=["settings"])


@router.get("/settings", response_model=SettingsOut)
def get_settings_endpoint(db: Session = Depends(get_db)) -> SettingsOut:
    """Retrieve scoring profiles, Gemini analyzer model, and model catalogue settings."""
    try:
        return get_settings_payload(db)
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail=f"Supabase unavailable: {exc.__class__.__name__}")


@router.put("/settings", response_model=SettingsOut)
def update_settings_endpoint(
    payload: SettingsUpdate,
    db: Session = Depends(get_db),
) -> SettingsOut:
    """Update scoring weights, default priority, reference pricing, or catalogue flags."""
    try:
        return update_settings_payload(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail=f"Supabase unavailable: {exc.__class__.__name__}")
