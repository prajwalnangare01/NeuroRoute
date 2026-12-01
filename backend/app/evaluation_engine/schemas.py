"""Pydantic request and response schemas for evaluation, history, and overview analytics."""

from datetime import datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from app.gemini_service.schemas import QueryAnalysisResult
from app.scoring_engine.schemas import MathematicalRankingResult, ScoringWeights


class EvaluateQueryRequest(BaseModel):
    query_text: str = Field(min_length=1, max_length=12000)
    document_excerpt: str = Field(default="", max_length=12000)
    priority_mode: Literal["best_overall", "best_quality", "fastest_response", "lowest_cost"] = (
        "best_overall"
    )
    use_demo_sample: bool = False
    idempotency_key: Optional[str] = Field(default=None, max_length=100)


class RecalculateRequest(BaseModel):
    priority_mode: Literal["best_overall", "best_quality", "fastest_response", "lowest_cost"] = (
        "best_overall"
    )
    custom_weights: Optional[ScoringWeights] = None
    complexity_adjustment_enabled: bool = True


class RouteStepOut(BaseModel):
    step_order: int
    step_key: str
    step_label: str
    status: str
    duration_ms: Optional[float] = None
    details: Dict = Field(default_factory=dict)


class EvaluationResponseOut(BaseModel):
    evaluation_uid: str
    query_text: str
    priority_mode: str
    analyzer_source: str  # gemini | demo_sample
    analyzer_model: Optional[str] = None
    is_sample_data: bool
    estimate_disclaimer: str
    gemini_latency_ms: Optional[float] = None
    gemini_input_tokens: Optional[int] = None
    gemini_output_tokens: Optional[int] = None
    unsupported_model_ids_filtered: List[str] = Field(default_factory=list)
    query_analysis: QueryAnalysisResult
    ranking: MathematicalRankingResult
    route_steps: List[RouteStepOut]
    created_at: datetime


class EvaluationSummaryOut(BaseModel):
    evaluation_uid: str
    query_text: str
    category: str
    subcategory: str
    difficulty: str
    complexity_score: float
    priority_mode: str
    analyzer_source: str
    is_sample_data: bool
    recommended_model_id: Optional[str] = None
    recommended_score: Optional[float] = None
    gemini_latency_ms: Optional[float] = None
    created_at: datetime


class HistoryListOut(BaseModel):
    total: int
    items: List[EvaluationSummaryOut]


class DistributionItem(BaseModel):
    label: str
    count: int


class OverviewAnalyticsOut(BaseModel):
    total_evaluations: int
    live_evaluations: int
    sample_evaluations: int
    avg_gemini_latency_ms: Optional[float] = None
    catalogue_total_models: int
    catalogue_enabled_models: int
    category_distribution: List[DistributionItem]
    recommended_model_distribution: List[DistributionItem]
    difficulty_distribution: List[DistributionItem]
    recent_evaluations: List[EvaluationSummaryOut]
