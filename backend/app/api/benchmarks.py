from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.benchmark_engine.runner import run_benchmark_suite
from app.database.models import BenchmarkResult, BenchmarkRun
from app.database.session import get_db
from app.providers.base import ProviderConfigError

router = APIRouter(prefix="/api/benchmarks", tags=["benchmarks"])


class BenchmarkRunRequest(BaseModel):
    mode: str = "auto"  # "auto" | "live" | "simulated_offline"


def _serialize_result(row: BenchmarkResult) -> dict:
    return {
        "case_id": row.case_id,
        "difficulty": row.difficulty,
        "prompt": row.prompt,
        "pipeline": row.pipeline,
        "model_used": row.model_used,
        "components_executed": row.components_executed,
        "escalated": row.escalated,
        "latency_ms": row.latency_ms,
        "tokens_total": row.tokens_total,
        "cost_usd": row.cost_usd,
        "confidence_score": row.confidence_score,
        "passed": row.passed,
    }


def _serialize_run(run: BenchmarkRun, include_results: bool = True) -> dict:
    payload = {
        "run_uid": run.run_uid,
        "mode": run.mode,
        "total_cases": run.total_cases,
        "summary": run.summary,
        "created_at": run.created_at.isoformat() if run.created_at else None,
    }
    if include_results:
        payload["results"] = [_serialize_result(r) for r in run.results]
    return payload


@router.get("")
def list_benchmarks(db: Session = Depends(get_db)) -> dict:
    runs = db.query(BenchmarkRun).order_by(BenchmarkRun.id.desc()).limit(10).all()
    latest = _serialize_run(runs[0], include_results=True) if runs else None
    return {
        "latest": latest,
        "history": [_serialize_run(r, include_results=False) for r in runs],
    }


@router.get("/{run_uid}")
def get_benchmark(run_uid: str, db: Session = Depends(get_db)) -> dict:
    run = db.query(BenchmarkRun).filter(BenchmarkRun.run_uid == run_uid).first()
    if run is None:
        raise HTTPException(status_code=404, detail="Benchmark run not found.")
    return {"run": _serialize_run(run, include_results=True)}


@router.post("/run")
async def trigger_benchmark(body: BenchmarkRunRequest, db: Session = Depends(get_db)):
    if body.mode not in ("auto", "live", "simulated_offline"):
        raise HTTPException(status_code=400, detail="Invalid benchmark mode. Use 'auto', 'live', or 'simulated_offline'.")
    try:
        run = await run_benchmark_suite(db=db, requested_mode=body.mode)
    except ProviderConfigError as exc:
        return JSONResponse(status_code=400, content={"error_code": "provider_not_configured", "detail": str(exc)})
    return {"run": _serialize_run(run, include_results=True)}
