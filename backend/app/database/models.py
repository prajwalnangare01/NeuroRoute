"""SQLAlchemy ORM models for NeuroRoute (Gemini evaluation & mathematical ranking)."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class ModelCatalogueEntry(Base):
    """Provider-independent AI model reference metadata used for evaluation & comparison."""

    __tablename__ = "model_catalogue"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_id: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(150), nullable=False)
    provider_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    family: Mapped[str] = mapped_column(String(80), nullable=False)
    context_window: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    max_output_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    supported_modalities: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)

    # Public reference pricing (nullable when unavailable; never fabricated)
    input_cost_per_1m_usd: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    output_cost_per_1m_usd: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pricing_source: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    pricing_updated_at: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    reference_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    capabilities: Mapped[List["ModelCapability"]] = relationship(
        "ModelCapability", back_populates="model", cascade="all, delete-orphan"
    )


class ModelCapability(Base):
    """Capability tags attached to each model in the reference catalogue."""

    __tablename__ = "model_capabilities"
    __table_args__ = (UniqueConstraint("catalogue_entry_id", "capability", name="uq_catalogue_capability"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    catalogue_entry_id: Mapped[int] = mapped_column(
        ForeignKey("model_catalogue.id", ondelete="CASCADE"), nullable=False
    )
    capability: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    supported: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    model: Mapped["ModelCatalogueEntry"] = relationship("ModelCatalogueEntry", back_populates="capabilities")


class ScoringConfig(Base):
    """Configurable priority weight profiles summing to 1.0 for the mathematical engine."""

    __tablename__ = "scoring_configurations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    priority_name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    weight_suitability: Mapped[float] = mapped_column(Float, nullable=False)
    weight_latency: Mapped[float] = mapped_column(Float, nullable=False)
    weight_cost: Mapped[float] = mapped_column(Float, nullable=False)
    complexity_adjustment_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class QueryEvaluation(Base):
    """Persisted query evaluation containing Gemini's analysis and NeuroRoute's top recommendation."""

    __tablename__ = "query_evaluations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evaluation_uid: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(100), unique=True, nullable=True)
    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    priority_mode: Mapped[str] = mapped_column(String(50), default="best_overall", nullable=False)

    # Evaluation source ('gemini' for live API calls, 'demo_sample' for sample data)
    analyzer_source: Mapped[str] = mapped_column(String(40), nullable=False)
    analyzer_model: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    is_sample_data: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)

    # Gemini query_analysis structured fields
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    subcategory: Mapped[str] = mapped_column(String(100), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(30), nullable=False)
    complexity_score: Mapped[float] = mapped_column(Float, nullable=False)
    required_capabilities: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    reasoning_requirements: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    confidence_or_uncertainty: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Gemini API telemetry (actual call to Gemini analyzer only)
    gemini_latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    gemini_input_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    gemini_output_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    raw_gemini_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    # Final mathematical recommendation (no external model execution)
    recommended_model_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    recommended_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    recommendation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    predictions: Mapped[List["ModelPrediction"]] = relationship(
        "ModelPrediction", back_populates="evaluation", cascade="all, delete-orphan", order_by="ModelPrediction.rank"
    )
    route_steps: Mapped[List["EvaluationRouteStep"]] = relationship(
        "EvaluationRouteStep",
        back_populates="evaluation",
        cascade="all, delete-orphan",
        order_by="EvaluationRouteStep.step_order",
    )


class ModelPrediction(Base):
    """Predicted suitability/latency/cost ranges from Gemini + independent mathematical scores."""

    __tablename__ = "model_predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    query_evaluation_id: Mapped[int] = mapped_column(
        ForeignKey("query_evaluations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    provider_name: Mapped[str] = mapped_column(String(80), nullable=False)

    # Gemini predicted ranges (explicitly estimates, never actual measurements)
    suitability_min: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    suitability_max: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    predicted_latency_min_s: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    predicted_latency_max_s: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    estimated_cost_min: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    estimated_cost_max: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    prediction_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    prediction_confidence: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)

    # Mathematical Engine Outputs
    is_compatible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    missing_fields: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    normalized_suitability: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    normalized_latency: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    normalized_cost: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    weights_used: Mapped[Dict[str, float]] = mapped_column(JSON, default=dict, nullable=False)
    weighted_contributions: Mapped[Dict[str, float]] = mapped_column(JSON, default=dict, nullable=False)
    final_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rank: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    evaluation: Mapped["QueryEvaluation"] = relationship("QueryEvaluation", back_populates="predictions")


class EvaluationRouteStep(Base):
    """5-stage pipeline trace: User Query -> Gemini Analysis -> Math Engine -> Ranking -> Recommendation."""

    __tablename__ = "evaluation_route_steps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    query_evaluation_id: Mapped[int] = mapped_column(
        ForeignKey("query_evaluations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    step_key: Mapped[str] = mapped_column(String(60), nullable=False)
    step_label: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    duration_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    details: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    evaluation: Mapped["QueryEvaluation"] = relationship("QueryEvaluation", back_populates="route_steps")
