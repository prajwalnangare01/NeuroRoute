"""Business logic for the Verified Model Catalogue and Scoring Settings."""

from typing import List, Optional

from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.database.models import ModelCatalogueEntry, ScoringConfig
from app.database.seed import calculate_standard_cost
from app.model_registry.schemas import (
    BenchmarkEvidenceOut,
    CompatibilityDetailsOut,
    ModelCatalogueOut,
    ReferencePricingOut,
    ScoringConfigOut,
    SettingsOut,
    SettingsUpdate,
    TTFTEvidenceOut,
)


def entry_to_catalogue_out(entry: ModelCatalogueEntry) -> ModelCatalogueOut:
    """Convert an ORM ModelCatalogueEntry into a provenance-rich schema."""
    caps = sorted([c.capability for c in entry.capabilities if c.supported])
    has_pricing = (
        entry.input_cost_per_1m_usd is not None and entry.output_cost_per_1m_usd is not None
    )
    calc_cost = getattr(entry, "calculated_standard_cost_usd", None)
    if calc_cost is None and has_pricing:
        calc_cost = calculate_standard_cost(
            entry.input_cost_per_1m_usd, entry.output_cost_per_1m_usd
        )

    has_benchmark = (
        getattr(entry, "benchmark_score", None) is not None
        or (
            getattr(entry, "benchmark_score_min", None) is not None
            and getattr(entry, "benchmark_score_max", None) is not None
        )
    )
    has_ttft = (
        getattr(entry, "ttft_seconds", None) is not None
        or (
            getattr(entry, "ttft_min_seconds", None) is not None
            and getattr(entry, "ttft_max_seconds", None) is not None
        )
    )

    return ModelCatalogueOut(
        id=entry.id,
        model_id=entry.model_id,
        display_name=entry.display_name,
        provider_name=entry.provider_name,
        family=entry.family,
        status=getattr(entry, "status", "active") or "active",
        replacement_model_id=getattr(entry, "replacement_model_id", None),
        context_window=entry.context_window,
        max_output_tokens=entry.max_output_tokens,
        supported_modalities=list(entry.supported_modalities or []),
        capabilities=caps,
        compatibility=CompatibilityDetailsOut(
            supports_text_in=getattr(entry, "supports_text_in", True),
            supports_text_out=getattr(entry, "supports_text_out", True),
            supports_image_in=getattr(entry, "supports_image_in", False),
            supports_audio_in=getattr(entry, "supports_audio_in", False),
            supports_audio_out=getattr(entry, "supports_audio_out", False),
            supports_video_in=getattr(entry, "supports_video_in", False),
            supports_coding=getattr(entry, "supports_coding", True),
            supports_reasoning=getattr(entry, "supports_reasoning", True),
            compatibility_source_url=getattr(entry, "compatibility_source_url", None),
            compatibility_verified_at=getattr(entry, "compatibility_verified_at", None),
        ),
        reference_pricing=ReferencePricingOut(
            input_cost_per_1m_usd=entry.input_cost_per_1m_usd,
            output_cost_per_1m_usd=entry.output_cost_per_1m_usd,
            currency=getattr(entry, "pricing_currency", "USD") or "USD",
            caching_pricing_notes=getattr(entry, "caching_pricing_notes", None),
            long_context_pricing_notes=getattr(entry, "long_context_pricing_notes", None),
            calculated_standard_cost_usd=calc_cost,
            pricing_url=getattr(entry, "pricing_url", None),
            pricing_source=entry.pricing_source,
            pricing_updated_at=entry.pricing_updated_at,
            pricing_available=has_pricing,
        ),
        benchmark_evidence=BenchmarkEvidenceOut(
            benchmark_name=getattr(entry, "benchmark_name", None),
            benchmark_score=getattr(entry, "benchmark_score", None),
            benchmark_score_min=getattr(entry, "benchmark_score_min", None),
            benchmark_score_max=getattr(entry, "benchmark_score_max", None),
            benchmark_methodology=getattr(entry, "benchmark_methodology", None),
            benchmark_source_url=getattr(entry, "benchmark_source_url", None),
            benchmark_verified_at=getattr(entry, "benchmark_verified_at", None),
            benchmark_available=has_benchmark,
        ),
        ttft_evidence=TTFTEvidenceOut(
            ttft_seconds=getattr(entry, "ttft_seconds", None),
            ttft_min_seconds=getattr(entry, "ttft_min_seconds", None),
            ttft_max_seconds=getattr(entry, "ttft_max_seconds", None),
            ttft_conditions=getattr(entry, "ttft_conditions", None),
            ttft_reasoning_effort=getattr(entry, "ttft_reasoning_effort", None),
            ttft_source_url=getattr(entry, "ttft_source_url", None),
            ttft_verified_at=getattr(entry, "ttft_verified_at", None),
            ttft_available=has_ttft,
        ),
        data_provenance=getattr(entry, "data_provenance", "verified_official_and_independent")
        or "verified_official_and_independent",
        reference_notes=entry.reference_notes,
        is_enabled=entry.is_enabled,
    )


def list_catalogue_models(
    db: Session,
    provider_name: Optional[str] = None,
    only_enabled: bool = False,
) -> List[ModelCatalogueOut]:
    """Return reference models from the catalogue (including deprecated ones unless filtered)."""
    query = db.query(ModelCatalogueEntry).options(joinedload(ModelCatalogueEntry.capabilities))
    if provider_name:
        query = query.filter(ModelCatalogueEntry.provider_name.ilike(provider_name))
    if only_enabled:
        query = query.filter(
            ModelCatalogueEntry.is_enabled.is_(True),
            ModelCatalogueEntry.status == "active",
        )

    entries = query.order_by(
        ModelCatalogueEntry.status,
        ModelCatalogueEntry.provider_name,
        ModelCatalogueEntry.display_name,
    ).all()
    return [entry_to_catalogue_out(entry) for entry in entries]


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
            entry.calculated_standard_cost_usd = calculate_standard_cost(
                entry.input_cost_per_1m_usd, entry.output_cost_per_1m_usd
            )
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
