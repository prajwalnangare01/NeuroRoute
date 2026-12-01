"""Business logic for the Model Catalogue and Scoring Settings."""

from typing import List, Optional

from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.database.models import ModelCatalogueEntry, ScoringConfig
from app.model_registry.schemas import (
    ModelCatalogueOut,
    ReferencePricingOut,
    ScoringConfigOut,
    SettingsOut,
    SettingsUpdate,
)


def list_catalogue_models(
    db: Session,
    provider_name: Optional[str] = None,
    only_enabled: bool = False,
) -> List[ModelCatalogueOut]:
    """Return reference models from the catalogue (no external API calls)."""
    query = db.query(ModelCatalogueEntry).options(joinedload(ModelCatalogueEntry.capabilities))
    if provider_name:
        query = query.filter(ModelCatalogueEntry.provider_name.ilike(provider_name))
    if only_enabled:
        query = query.filter(ModelCatalogueEntry.is_enabled.is_(True))

    entries = query.order_by(ModelCatalogueEntry.provider_name, ModelCatalogueEntry.display_name).all()
    results: List[ModelCatalogueOut] = []

    for entry in entries:
        caps = sorted([c.capability for c in entry.capabilities if c.supported])
        has_pricing = (
            entry.input_cost_per_1m_usd is not None and entry.output_cost_per_1m_usd is not None
        )
        results.append(
            ModelCatalogueOut(
                id=entry.id,
                model_id=entry.model_id,
                display_name=entry.display_name,
                provider_name=entry.provider_name,
                family=entry.family,
                context_window=entry.context_window,
                max_output_tokens=entry.max_output_tokens,
                supported_modalities=list(entry.supported_modalities or []),
                capabilities=caps,
                reference_pricing=ReferencePricingOut(
                    input_cost_per_1m_usd=entry.input_cost_per_1m_usd,
                    output_cost_per_1m_usd=entry.output_cost_per_1m_usd,
                    pricing_source=entry.pricing_source,
                    pricing_updated_at=entry.pricing_updated_at,
                    pricing_available=has_pricing,
                ),
                reference_notes=entry.reference_notes,
                is_enabled=entry.is_enabled,
            )
        )
    return results


def get_settings_payload(db: Session) -> SettingsOut:
    """Return current Gemini config, scoring weights, and model catalogue."""
    settings = get_settings()
    scoring_rows = db.query(ScoringConfig).order_by(ScoringConfig.priority_name).all()
    default_cfg = next((s for s in scoring_rows if s.is_default), None)
    default_priority = default_cfg.priority_name if default_cfg else "best_overall"

    return SettingsOut(
        default_priority=default_priority,
        gemini_analyzer_model=settings.gemini_analyzer_model,
        gemini_configured=settings.is_gemini_configured,
        demo_mode_enabled=settings.demo_mode_enabled,
        scoring_configs=[
            ScoringConfigOut(
                priority_name=s.priority_name,
                weight_suitability=s.weight_suitability,
                weight_latency=s.weight_latency,
                weight_cost=s.weight_cost,
                complexity_adjustment_enabled=s.complexity_adjustment_enabled,
                is_default=s.is_default,
                description=s.description,
            )
            for s in scoring_rows
        ],
        models=list_catalogue_models(db),
    )


def update_settings_payload(db: Session, payload: SettingsUpdate) -> SettingsOut:
    """Validate and persist updates to scoring weights, default priority, pricing, and model flags."""
    if payload.default_priority is not None:
        target = (
            db.query(ScoringConfig)
            .filter(ScoringConfig.priority_name == payload.default_priority)
            .first()
        )
        if target is None:
            raise ValueError(f"Unknown priority profile: {payload.default_priority}")
        db.query(ScoringConfig).update({ScoringConfig.is_default: False})
        target.is_default = True

    if payload.scoring_weights:
        for sw in payload.scoring_weights:
            row = (
                db.query(ScoringConfig)
                .filter(ScoringConfig.priority_name == sw.priority_name)
                .first()
            )
            if row is None:
                raise ValueError(f"Unknown scoring profile: {sw.priority_name}")
            row.weight_suitability = sw.weight_suitability
            row.weight_latency = sw.weight_latency
            row.weight_cost = sw.weight_cost
            if sw.complexity_adjustment_enabled is not None:
                row.complexity_adjustment_enabled = sw.complexity_adjustment_enabled

    if payload.pricing_updates:
        for pu in payload.pricing_updates:
            entry = (
                db.query(ModelCatalogueEntry)
                .filter(ModelCatalogueEntry.model_id == pu.model_id)
                .first()
            )
            if entry is None:
                raise ValueError(f"Unknown model_id for pricing update: {pu.model_id}")
            if pu.input_cost_per_1m_usd is not None:
                entry.input_cost_per_1m_usd = pu.input_cost_per_1m_usd
            if pu.output_cost_per_1m_usd is not None:
                entry.output_cost_per_1m_usd = pu.output_cost_per_1m_usd
            if pu.pricing_source is not None:
                entry.pricing_source = pu.pricing_source
            if pu.pricing_updated_at is not None:
                entry.pricing_updated_at = pu.pricing_updated_at

    if payload.model_toggles:
        for mt in payload.model_toggles:
            entry = (
                db.query(ModelCatalogueEntry)
                .filter(ModelCatalogueEntry.model_id == mt.model_id)
                .first()
            )
            if entry is None:
                raise ValueError(f"Unknown model_id: {mt.model_id}")
            entry.is_enabled = mt.is_enabled

    db.commit()
    return get_settings_payload(db)
