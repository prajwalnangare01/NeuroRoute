"""Query evaluation history endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.evaluation_engine import get_evaluation_detail, list_evaluation_history
from app.evaluation_engine.schemas import EvaluationResponseOut, HistoryListOut

router = APIRouter(prefix="/api", tags=["history"])


@router.get("/history", response_model=HistoryListOut)
def get_history(
    q: Optional[str] = Query(default=None, description="Search query text"),
    category: Optional[str] = Query(default=None),
    difficulty: Optional[str] = Query(default=None),
    data_type: str = Query(default="all", pattern="^(all|live|sample)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> HistoryListOut:
    """List persisted query evaluations with search and filter support."""
    try:
        return list_evaluation_history(
            db=db,
            search=q,
            category=category,
            difficulty=difficulty,
            data_type=data_type,
            limit=limit,
            offset=offset,
        )
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail=f"Supabase unavailable: {exc.__class__.__name__}")


@router.get("/history/{evaluation_uid}", response_model=EvaluationResponseOut)
def get_history_detail(
    evaluation_uid: str,
    db: Session = Depends(get_db),
) -> EvaluationResponseOut:
    """Fetch complete details, mathematical breakdown, and route trace for an evaluation."""
    try:
        return get_evaluation_detail(db=db, evaluation_uid=evaluation_uid)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail=f"Supabase unavailable: {exc.__class__.__name__}")
