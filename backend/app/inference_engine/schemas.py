from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class ComplexityAnalysis(BaseModel):
    """Output of Stage 2: deterministic + semantic complexity estimation."""

    score: float = Field(ge=0.0, le=1.0)
    difficulty: Literal["easy", "moderate", "high_risk"]
    query_category: str
    requires_rag: bool = False
    requires_vision: bool = False
    requires_audio: bool = False
    requires_math_tool: bool = False
    requires_code_tool: bool = False
    requires_web_tool: bool = False
    requires_verification: bool = False
    reasons: List[str] = Field(default_factory=list)


class ModelScoreBreakdown(BaseModel):
    """Normalized mathematical scoring breakdown per candidate model."""

    model_id: str
    display_name: str
    provider: str
    tier: str
    capability_norm: Optional[float] = None
    latency_norm: Optional[float] = None
    cost_norm: Optional[float] = None
    composite_score: Optional[float] = None
    eligible: bool = True
    ineligible_reason: Optional[str] = None
    api_configured: bool = False
    adaptive_offset: float = 0.0


class GraphNode(BaseModel):
    """Node inside the dynamic execution DAG rendered by @xyflow/react."""

    id: str
    label: str
    kind: str  # "input" | "cache" | "estimator" | "rag" | "tool" | "model" | "confidence" | "verifier" | "output"
    status: Literal["executed", "pruned", "escalated", "failed", "planned", "cached"] = "planned"
    latency_ms: int = 0
    cost_usd: float = 0.0
    detail: str = ""


class GraphEdge(BaseModel):
    """Directed edge between execution DAG nodes."""

    id: str
    source: str
    target: str
    label: str = ""
    active: bool = True


class ExecutionPlan(BaseModel):
    """All 7 dynamic routing decisions planned for the current input."""

    selected_model_id: str
    selected_model_name: str
    selected_provider: str
    selected_tier: str
    use_rag: bool = False
    use_vision: bool = False
    use_audio: bool = False
    tools_to_invoke: List[str] = Field(default_factory=list)
    verify_with_second_model: bool = False
    verifier_model_id: Optional[str] = None
    verifier_model_name: Optional[str] = None
    verifier_provider: Optional[str] = None
    allocated_max_tokens: int = 1024
    allocated_budget_usd: float = 0.01
    estimated_cost_usd: float = 0.0
    budget_constrained: bool = False
    stopping_rule: str = "early_stop_if_confident"
    confidence_threshold: float = 0.75
    ranking_priority: str = "balanced"
    manual_model_override: Optional[str] = None
    weights: Dict[str, float] = Field(default_factory=dict)
    scored_candidates: List[ModelScoreBreakdown] = Field(default_factory=list)
    nodes: List[GraphNode] = Field(default_factory=list)
    edges: List[GraphEdge] = Field(default_factory=list)


class ConfidenceReport(BaseModel):
    """Calibrated confidence assessment of an execution output."""

    score: float = Field(ge=0.0, le=1.0)
    threshold: float = Field(ge=0.0, le=1.0)
    passed: bool
    should_escalate: bool
    early_stopped: bool
    reasons: List[str] = Field(default_factory=list)
    signals: Dict[str, Any] = Field(default_factory=dict)


class ExecutionStepRecord(BaseModel):
    """Audit step log entry for every component executed during inference."""

    step_name: str
    component_type: str
    status: Literal["ok", "pruned", "escalated", "error", "cached"]
    latency_ms: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    detail: str = ""


class RouteTrace(BaseModel):
    """Complete telemetry trace returned alongside every assistant message."""

    complexity: ComplexityAnalysis
    plan: ExecutionPlan
    initial_confidence: ConfidenceReport
    final_confidence: ConfidenceReport
    steps: List[ExecutionStepRecord] = Field(default_factory=list)
    rag_chunks_used: List[Dict[str, Any]] = Field(default_factory=list)
    cache_hit: bool = False
    cache_match_type: Optional[Literal["exact", "semantic"]] = None
    cache_similarity: Optional[float] = None
    cache_entry_uid: Optional[str] = None
    escalated: bool = False
    escalated_from_model: Optional[str] = None
    final_model_id: str
    final_model_name: str
    final_provider: str
    final_tier: str
    early_stopped: bool = False
    mode: str = "standard"  # "standard" | "plus"
    parallel_time_saved_ms: int = 0
    branches: List[Dict[str, Any]] = Field(default_factory=list)
    ttft_ms: Optional[int] = None
    total_latency_ms: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_cost_usd: float = 0.0
    graph_nodes: List[GraphNode] = Field(default_factory=list)
    graph_edges: List[GraphEdge] = Field(default_factory=list)


class ApprovalRequiredError(Exception):
    """Raised before executing expensive models or external tools when ask_expensive mode is active."""

    def __init__(self, details: Dict[str, Any]) -> None:
        self.details = details
        super().__init__(details.get("summary", "Human approval required before execution."))
