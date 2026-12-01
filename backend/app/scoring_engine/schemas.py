"""Typed input/output structures for the mathematical ranking engine."""

from typing import Dict, List, Optional

from pydantic import BaseModel, Field, model_validator


class ScoringWeights(BaseModel):
    """Normalized weight triple summing strictly to 1.0."""

    suitability: float = Field(ge=0.0, le=1.0)
    latency: float = Field(ge=0.0, le=1.0)
    cost: float = Field(ge=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_sum(self) -> "ScoringWeights":
        total = self.suitability + self.latency + self.cost
        if abs(total - 1.0) > 1e-4:
            raise ValueError(f"Weights must sum to 1.0 (got {total:.4f}).")
        return self


class RankedModelBreakdown(BaseModel):
    """Full mathematical breakdown separating factual catalogue evidence from Gemini predictions."""

    model_id: str
    display_name: str
    provider_name: str
    model_status: str = "active"

    # Compatibility & calibration
    is_compatible: bool
    compatibility_reason: str
    matched_capabilities: List[str]
    missing_capabilities: List[str]
    calibration_status: str = "calibrated"  # calibrated | pending_calibration | ineligible
    calibration_reason: Optional[str] = None

    # Factual Reference Evidence (preserved separately from Gemini predictions)
    factual_benchmark_name: Optional[str] = None
    factual_benchmark_score: Optional[float] = None
    factual_ttft_seconds: Optional[float] = None
    factual_ttft_reasoning_effort: Optional[str] = None
    factual_standard_cost_usd: Optional[float] = None
    comparability_note: Optional[str] = None

    # Gemini predicted ranges (explicitly estimates)
    suitability_min: Optional[float] = None
    suitability_max: Optional[float] = None
    predicted_latency_min_s: Optional[float] = None
    predicted_latency_max_s: Optional[float] = None
    estimated_cost_min: Optional[float] = None
    estimated_cost_max: Optional[float] = None
    currency: str = "USD"
    prediction_reason: str

    # Evidence-derived confidence (computed in Python, never blindly copied)
    prediction_confidence: str
    confidence_score: int = 0
    confidence_reason: str = ""

    # Mathematical Normalization (0-100, or None when unavailable / pending calibration)
    missing_fields: List[str] = Field(default_factory=list)
    normalized_suitability: Optional[float] = None
    normalized_latency: Optional[float] = None
    normalized_cost: Optional[float] = None

    effective_weights: Dict[str, float] = Field(default_factory=dict)
    weighted_contributions: Dict[str, float] = Field(default_factory=dict)
    final_score: Optional[float] = None
    rank: Optional[int] = None


class MathematicalRankingResult(BaseModel):
    """Complete output of NeuroRoute's mathematical engine."""

    priority_mode: str
    complexity_score: float
    base_weights: ScoringWeights
    adjusted_weights: ScoringWeights
    complexity_adjustment_applied: bool
    formula_summary: str
    recommended_model_id: Optional[str] = None
    recommended_score: Optional[float] = None
    calibration_summary: str = "calibrated"
    selection_reason: str
    tie_breaker_applied: bool = False
    ranked_models: List[RankedModelBreakdown]
