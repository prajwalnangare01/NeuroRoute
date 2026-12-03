"""Adaptive AI inference pipeline implementing Input -> Complexity -> Graph -> Execution -> Confidence -> Escalation/Stop."""

from app.inference_pipeline.orchestrator import run_adaptive_inference

__all__ = ["run_adaptive_inference"]
