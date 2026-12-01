"""Pydantic schemas for the Model Catalogue, Scoring Settings, and Health endpoints."""

from typing import List, Optional

from pydantic import BaseModel, Field, model_validator


class ReferencePricingOut(BaseModel):
    input_cost_per_1m_usd: Optional[float] = None
    output_cost_per_1m_usd: Optional[float] = None
    pricing_source: Optional[str] = None
    pricing_updated_at: Optional[str] = None
    pricing_available: bool = False


class ModelCatalogueOut(BaseModel):
    id: int
    model_id: str
    display_name: str
    provider_name: str
    family: str
    context_window: Optional[int] = None
    max_output_tokens: Optional[int] = None
    supported_modalities: List[str]
    capabilities: List[str]
    reference_pricing: ReferencePricingOut
    reference_notes: Optional[str] = None
    is_enabled: bool


class ScoringConfigOut(BaseModel):
    priority_name: str
    weight_suitability: float
    weight_latency: float
    weight_cost: float
    complexity_adjustment_enabled: bool
    is_default: bool
    description: Optional[str] = None


class ScoringWeightUpdate(BaseModel):
    priority_name: str
    weight_suitability: float = Field(ge=0.0, le=1.0)
    weight_latency: float = Field(ge=0.0, le=1.0)
    weight_cost: float = Field(ge=0.0, le=1.0)
    complexity_adjustment_enabled: Optional[bool] = None

    @model_validator(mode="after")
    def weights_must_sum_to_one(self) -> "ScoringWeightUpdate":
        total = self.weight_suitability + self.weight_latency + self.weight_cost
        if abs(total - 1.0) > 1e-4:
            raise ValueError(f"Scoring weights must sum to 1.0 (got {total:.4f}).")
        return self


class ModelPricingUpdate(BaseModel):
    model_id: str
    input_cost_per_1m_usd: Optional[float] = Field(default=None, ge=0.0)
    output_cost_per_1m_usd: Optional[float] = Field(default=None, ge=0.0)
    pricing_source: Optional[str] = None
    pricing_updated_at: Optional[str] = None


class ModelToggleUpdate(BaseModel):
    model_id: str
    is_enabled: bool


class SettingsOut(BaseModel):
    default_priority: str
    gemini_analyzer_model: str
    gemini_configured: bool
    demo_mode_enabled: bool
    scoring_configs: List[ScoringConfigOut]
    models: List[ModelCatalogueOut]


class SettingsUpdate(BaseModel):
    default_priority: Optional[str] = None
    scoring_weights: Optional[List[ScoringWeightUpdate]] = None
    pricing_updates: Optional[List[ModelPricingUpdate]] = None
    model_toggles: Optional[List[ModelToggleUpdate]] = None


class HealthOut(BaseModel):
    status: str  # ok | degraded
    service: str
    version: str
    database_configured: bool
    database_connected: bool
    database_backend: str
    database_error: Optional[str] = None
    gemini_configured: bool
    gemini_analyzer_model: str
    demo_mode_enabled: bool
