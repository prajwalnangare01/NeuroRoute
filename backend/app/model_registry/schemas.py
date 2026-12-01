"""Pydantic schemas for the Verified Model Catalogue, Evidence Metadata, and Settings."""

from typing import List, Optional

from pydantic import BaseModel, Field, model_validator


class ReferencePricingOut(BaseModel):
    input_cost_per_1m_usd: Optional[float] = None
    output_cost_per_1m_usd: Optional[float] = None
    currency: str = "USD"
    caching_pricing_notes: Optional[str] = None
    long_context_pricing_notes: Optional[str] = None
    calculated_standard_cost_usd: Optional[float] = None  # 1,000 in + 500 out comparison cost
    pricing_url: Optional[str] = None
    pricing_source: Optional[str] = None
    pricing_updated_at: Optional[str] = None
    pricing_available: bool = False


class BenchmarkEvidenceOut(BaseModel):
    benchmark_name: Optional[str] = None
    benchmark_score: Optional[float] = None
    benchmark_score_min: Optional[float] = None
    benchmark_score_max: Optional[float] = None
    benchmark_methodology: Optional[str] = None
    benchmark_source_url: Optional[str] = None
    benchmark_verified_at: Optional[str] = None
    benchmark_available: bool = False


class TTFTEvidenceOut(BaseModel):
    ttft_seconds: Optional[float] = None
    ttft_min_seconds: Optional[float] = None
    ttft_max_seconds: Optional[float] = None
    ttft_conditions: Optional[str] = None
    ttft_reasoning_effort: Optional[str] = None
    ttft_source_url: Optional[str] = None
    ttft_verified_at: Optional[str] = None
    ttft_available: bool = False


class CompatibilityDetailsOut(BaseModel):
    supports_text_in: bool = True
    supports_text_out: bool = True
    supports_image_in: bool = False
    supports_audio_in: bool = False
    supports_audio_out: bool = False
    supports_video_in: bool = False
    supports_coding: bool = True
    supports_reasoning: bool = True
    compatibility_source_url: Optional[str] = None
    compatibility_verified_at: Optional[str] = None


class ModelCatalogueOut(BaseModel):
    id: int
    model_id: str
    display_name: str
    provider_name: str
    family: str
    status: str = "active"  # active | deprecated
    replacement_model_id: Optional[str] = None
    context_window: Optional[int] = None
    max_output_tokens: Optional[int] = None
    supported_modalities: List[str]
    capabilities: List[str]
    compatibility: CompatibilityDetailsOut = Field(default_factory=CompatibilityDetailsOut)
    reference_pricing: ReferencePricingOut
    benchmark_evidence: BenchmarkEvidenceOut = Field(default_factory=BenchmarkEvidenceOut)
    ttft_evidence: TTFTEvidenceOut = Field(default_factory=TTFTEvidenceOut)
    data_provenance: str = "verified_official_and_independent"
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
