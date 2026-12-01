"""Overview dashboard analytics endpoint."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.evaluation_engine import get_overview_analytics
from app.evaluation_engine.schemas import OverviewAnalyticsOut

router = APIRouter(prefix="/api", tags=["analytics"])


@router.get("/analytics/overview", response_model=OverviewAnalyticsOut)
def get_overview(db: Session = Depends(get_db)) -> OverviewAnalyticsOut:
    """Return aggregated metrics for the Overview Dashboard from real persisted records."""
    try:
        return get_overview_analytics(db=db)
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail=f"Supabase unavailable: {exc.__class__.__name__}")
