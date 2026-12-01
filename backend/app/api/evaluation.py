"""Query evaluation and mathematical re-ranking endpoints."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.evaluation_engine import (
    recalculate_evaluation_scores,
    run_query_evaluation,
    seed_demo_evaluations,
)
from app.evaluation_engine.schemas import (
    EvaluateQueryRequest,
    EvaluationResponseOut,
    RecalculateRequest,
)
from app.gemini_service import (
    GeminiConfigError,
    GeminiMalformedResponseError,
    GeminiQuotaError,
    GeminiServiceError,
    GeminiTimeoutError,
)
from app.scoring_engine.schemas import MathematicalRankingResult

router = APIRouter(prefix="/api", tags=["evaluation"])


@router.post("/evaluate", response_model=EvaluationResponseOut)
def evaluate_query(
    payload: EvaluateQueryRequest,
    db: Session = Depends(get_db),
) -> EvaluationResponseOut:
    """Analyze a query with Gemini (or Demo Sample), rank models mathematically, and persist."""
    try:
        return run_query_evaluation(db=db, req=payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except GeminiConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except GeminiQuotaError as exc:
        raise HTTPException(status_code=429, detail=str(exc))
    except GeminiTimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc))
    except (GeminiMalformedResponseError, GeminiServiceError) as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail=f"Supabase unavailable: {exc.__class__.__name__}")


@router.post("/evaluate/{evaluation_uid}/recalculate", response_model=MathematicalRankingResult)
def recalculate_ranking(
    evaluation_uid: str,
    payload: RecalculateRequest,
    db: Session = Depends(get_db),
) -> MathematicalRankingResult:
    """Re-run the mathematical engine on stored predictions with different weights or priority."""
    try:
        return recalculate_evaluation_scores(db=db, evaluation_uid=evaluation_uid, req=payload)
    except ValueError as exc:
        msg = str(exc)
        status_code = 404 if "not found" in msg.lower() else 422
        raise HTTPException(status_code=status_code, detail=msg)
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail=f"Supabase unavailable: {exc.__class__.__name__}")


@router.post("/demo/seed", response_model=List[EvaluationResponseOut])
def seed_demo_data(db: Session = Depends(get_db)) -> List[EvaluationResponseOut]:
    """Populate clearly-labelled sample evaluations so judges can explore without spending quota."""
    try:
        return seed_demo_evaluations(db=db)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail=f"Supabase unavailable: {exc.__class__.__name__}")
