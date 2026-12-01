"""Pydantic schemas validating Gemini's structured query analysis and range predictions."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


class SuitabilityRange(BaseModel):
    """Predicted suitability range on a 0-100 scale (estimate only, not guaranteed accuracy)."""

    min: float = Field(ge=0.0, le=100.0)
    max: float = Field(ge=0.0, le=100.0)

    @model_validator(mode="after")
    def validate_bounds(self) -> "SuitabilityRange":
        if self.min > self.max:
            raise ValueError(f"suitability_range.min ({self.min}) cannot exceed max ({self.max}).")
        return self

    @property
    def midpoint(self) -> float:
        return (self.min + self.max) / 2.0


class LatencyRange(BaseModel):
    """Predicted response latency range in seconds (estimate only)."""

    min: float = Field(gt=0.0)
    max: float = Field(gt=0.0)

    @model_validator(mode="after")
    def validate_bounds(self) -> "LatencyRange":
        if self.min > self.max:
            raise ValueError(
                f"predicted_latency_seconds.min ({self.min}) cannot exceed max ({self.max})."
            )
        return self

    @property
    def midpoint(self) -> float:
        return (self.min + self.max) / 2.0


class CostRange(BaseModel):
    """Estimated cost range in USD (estimate only)."""

    min: float = Field(ge=0.0)
    max: float = Field(ge=0.0)
    currency: str = Field(default="USD", min_length=1, max_length=10)

    @model_validator(mode="after")
    def validate_bounds(self) -> "CostRange":
        if self.min > self.max:
            raise ValueError(f"estimated_cost.min ({self.min}) cannot exceed max ({self.max}).")
        return self

    @property
    def midpoint(self) -> float:
        return (self.min + self.max) / 2.0


class QueryAnalysisResult(BaseModel):
    """Structured query classification returned by Gemini."""

    category: str = Field(min_length=1, max_length=80)
    subcategory: str = Field(min_length=1, max_length=100)
    difficulty: Literal["easy", "medium", "hard"]
    complexity_score: float = Field(ge=0.0, le=1.0)
    required_capabilities: List[str] = Field(min_length=1)
    reasoning_requirements: str = Field(default="standard", min_length=1, max_length=120)
    input_modality: str = Field(default="text", min_length=1, max_length=40)
    expected_output_type: str = Field(default="text", min_length=1, max_length=60)
    confidence_or_uncertainty: str = Field(
        default="Predictions are AI estimates based on prompt characteristics and reference specs."
    )

    @field_validator("difficulty", mode="before")
    @classmethod
    def normalize_difficulty(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("required_capabilities", mode="after")
    @classmethod
    def normalize_capabilities(cls, values: List[str]) -> List[str]:
        cleaned = [v.strip().lower() for v in values if isinstance(v, str) and v.strip()]
        if not cleaned:
            raise ValueError("required_capabilities must contain at least one non-empty capability.")
        return cleaned


class ModelPredictionItem(BaseModel):
    """Predicted model evaluation returned by Gemini (nullable ranges allow safe missing-data handling)."""

    model_id: str = Field(min_length=1, max_length=120)
    provider: str = Field(min_length=1, max_length=80)
    suitability_range: Optional[SuitabilityRange] = None
    predicted_latency_seconds: Optional[LatencyRange] = None
    estimated_cost: Optional[CostRange] = None
    reason: str = Field(min_length=1)
    confidence: Literal["low", "medium", "high"] = "medium"

    @field_validator("confidence", mode="before")
    @classmethod
    def normalize_confidence(cls, value: Optional[str]) -> str:
        if isinstance(value, str) and value.strip().lower() in {"low", "medium", "high"}:
            return value.strip().lower()
        return "medium"


class GeminiEvaluationPayload(BaseModel):
    """Top-level structured JSON payload expected from Gemini."""

    query_analysis: QueryAnalysisResult
    model_predictions: List[ModelPredictionItem] = Field(min_length=1)
