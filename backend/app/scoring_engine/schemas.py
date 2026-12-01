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
    """Full mathematical breakdown for one candidate model (for explainability & UI)."""

    model_id: str
    display_name: str
    provider_name: str

    # Compatibility
    is_compatible: bool
    compatibility_reason: str
    matched_capabilities: List[str]
    missing_capabilities: List[str]

    # Gemini predicted ranges (kept explicitly separate from normalized math scores)
    suitability_min: Optional[float] = None
    suitability_max: Optional[float] = None
    predicted_latency_min_s: Optional[float] = None
    predicted_latency_max_s: Optional[float] = None
    estimated_cost_min: Optional[float] = None
    estimated_cost_max: Optional[float] = None
    currency: str = "USD"
    prediction_reason: str
    prediction_confidence: str

    # Mathematical Normalization (0-100, or None when metric is missing)
    missing_fields: List[str] = Field(default_factory=list)
    normalized_suitability: Optional[float] = None
    normalized_latency: Optional[float] = None
    normalized_cost: Optional[float] = None

    # Effective weights & weighted contributions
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
    selection_reason: str
    tie_breaker_applied: bool = False
    ranked_models: List[RankedModelBreakdown]
