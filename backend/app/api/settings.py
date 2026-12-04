from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.meta_cache import get_metadata_cache
from app.database.models import ModelSpec, PromptCacheEntry, ScoringPolicy
from app.database.session import get_db
from app.inference_engine.prompt_cache import get_prompt_cache
from app.providers.registry import get_provider_registry

router = APIRouter(prefix="/api/settings", tags=["settings"])


class ModelToggleRequest(BaseModel):
    is_enabled: bool


class PolicyUpdateRequest(BaseModel):
    priority_name: str = Field(..., min_length=2, max_length=32)
    weight_capability: float = Field(ge=0.0, le=1.0)
    weight_latency: float = Field(ge=0.0, le=1.0)
    weight_cost: float = Field(ge=0.0, le=1.0)
    confidence_threshold: float = Field(ge=0.3, le=0.98)


@router.get("")
def get_system_settings(db: Session = Depends(get_db)) -> dict:
    cfg = get_settings()
    registry = get_provider_registry()
    models = db.query(ModelSpec).order_by(ModelSpec.capability_score.desc()).all()
    policies = db.query(ScoringPolicy).order_by(ScoringPolicy.id.asc()).all()
    cache_entries = db.query(PromptCacheEntry).all()
    cache_hits = sum(int(e.hit_count or 0) for e in cache_entries)

    return {
        "database_backend": cfg.database_backend,
        "connected_providers": registry.configured_status(),
        "cache_stats": {
            "entry_count": len(cache_entries),
            "total_hits": cache_hits,
        },
        "models": [
            {
                "model_id": m.model_id,
                "display_name": m.display_name,
                "provider": m.provider,
                "tier": m.tier,
                "supports_vision": m.supports_vision,
                "supports_audio": m.supports_audio,
                "supports_coding": m.supports_coding,
                "supports_reasoning": m.supports_reasoning,
                "input_cost_per_1m_usd": m.input_cost_per_1m_usd,
                "output_cost_per_1m_usd": m.output_cost_per_1m_usd,
                "typical_ttft_ms": m.typical_ttft_ms,
                "capability_score": m.capability_score,
                "is_enabled": m.is_enabled,
                "api_configured": registry.is_provider_configured(m.provider),
                "total_runs": m.total_runs or 0,
                "escalation_count": m.escalation_count or 0,
                "positive_feedback_count": m.positive_feedback_count or 0,
                "negative_feedback_count": m.negative_feedback_count or 0,
                "adaptive_score_offset": round(float(m.adaptive_score_offset or 0.0), 2),
            }
            for m in models
        ],
        "policies": [
            {
                "priority_name": p.priority_name,
                "weight_capability": p.weight_capability,
                "weight_latency": p.weight_latency,
                "weight_cost": p.weight_cost,
                "confidence_threshold": p.confidence_threshold,
                "is_default": p.is_default,
            }
            for p in policies
        ],
    }


@router.patch("/models/{model_id}")
def toggle_model(model_id: str, body: ModelToggleRequest, db: Session = Depends(get_db)) -> dict:
    model = db.query(ModelSpec).filter(ModelSpec.model_id == model_id).first()
    if model is None:
        raise HTTPException(status_code=404, detail=f"Model '{model_id}' not found.")
    model.is_enabled = body.is_enabled
    db.commit()
    get_metadata_cache().invalidate(db)
    db.refresh(model)
    return {"model_id": model.model_id, "is_enabled": model.is_enabled}


@router.put("/policy")
def update_policy(body: PolicyUpdateRequest, db: Session = Depends(get_db)) -> dict:
    weight_sum = body.weight_capability + body.weight_latency + body.weight_cost
    if weight_sum <= 0:
        raise HTTPException(status_code=400, detail="Scoring weights must sum to a positive value.")

    w_cap = round(body.weight_capability / weight_sum, 4)
    w_lat = round(body.weight_latency / weight_sum, 4)
    w_cost = round(1.0 - w_cap - w_lat, 4)

    db.query(ScoringPolicy).update({ScoringPolicy.is_default: False})
    policy = db.query(ScoringPolicy).filter(ScoringPolicy.priority_name == body.priority_name).first()
    if policy is None:
        policy = ScoringPolicy(
            priority_name=body.priority_name,
            weight_capability=w_cap,
            weight_latency=w_lat,
            weight_cost=w_cost,
            confidence_threshold=body.confidence_threshold,
            is_default=True,
        )
        db.add(policy)
    else:
        policy.weight_capability = w_cap
        policy.weight_latency = w_lat
        policy.weight_cost = w_cost
        policy.confidence_threshold = body.confidence_threshold
        policy.is_default = True

    db.commit()
    get_metadata_cache().invalidate(db)
    db.refresh(policy)
    return {
        "policy": {
            "priority_name": policy.priority_name,
            "weight_capability": policy.weight_capability,
            "weight_latency": policy.weight_latency,
            "weight_cost": policy.weight_cost,
            "confidence_threshold": policy.confidence_threshold,
            "is_default": policy.is_default,
        }
    }


@router.delete("/cache")
def clear_prompt_cache(db: Session = Depends(get_db)) -> dict:
    cleared = get_prompt_cache().clear_all(db)
    db.commit()
    return {"cleared": cleared}
