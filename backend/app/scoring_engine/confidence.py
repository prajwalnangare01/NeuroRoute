"""Evidence-derived confidence calculation (never copied blindly from Gemini)."""

from datetime import date
from typing import Optional, Tuple

from app.gemini_service.schemas import ModelPredictionItem, QueryAnalysisResult
from app.model_registry.schemas import ModelCatalogueOut


def _is_recent_iso_date(date_str: Optional[str], max_age_days: int = 180) -> bool:
    if not date_str:
        return False
    try:
        parsed = date.fromisoformat(date_str[:10])
        return abs((date.today() - parsed).days) <= max_age_days
    except ValueError:
        return False


def compute_evidence_confidence(
    model: ModelCatalogueOut,
    prediction: ModelPredictionItem,
    query_analysis: QueryAnalysisResult,
    is_compatible: bool,
) -> Tuple[str, int, str]:
    """
    Compute confidence ('high' | 'medium' | 'low', score 0-100, and reason)
    strictly from factual evidence completeness, freshness, compatibility, and range width.
    """
    score = 0
    positives = []
    gaps = []

    if model.benchmark_evidence.benchmark_available:
        score += 25
        positives.append("independent benchmark verified")
    else:
        gaps.append("no verified independent benchmark")

    if model.ttft_evidence.ttft_available:
        score += 20
        positives.append("TTFT latency measured")
    else:
        gaps.append("no independent TTFT measurement")

    if model.reference_pricing.pricing_available:
        score += 20
        positives.append("official API pricing verified")
    else:
        gaps.append("official pricing unavailable")

    if is_compatible and model.compatibility.compatibility_source_url:
        score += 15
        positives.append("compatibility documented")
    elif is_compatible:
        score += 8
        gaps.append("compatibility source URL missing")
    else:
        gaps.append("failed compatibility check")

    fresh = any(
        [
            _is_recent_iso_date(model.pricing_updated_at if hasattr(model, "pricing_updated_at") else model.reference_pricing.pricing_updated_at),
            _is_recent_iso_date(model.benchmark_evidence.benchmark_verified_at),
            _is_recent_iso_date(model.ttft_evidence.ttft_verified_at),
        ]
    )
    if fresh:
        score += 10
    else:
        gaps.append("verification date older than 180 days or missing")

    # Gemini prediction range tightness & query ambiguity check
    if prediction.suitability_range is not None:
        width = prediction.suitability_range.max - prediction.suitability_range.min
        if width <= 12:
            score += 10
        elif width <= 25:
            score += 5
        else:
            gaps.append(f"wide suitability estimate spread ({width:.0f} pts)")
    else:
        gaps.append("suitability range missing")

    if query_analysis.complexity_score >= 0.85 and not model.benchmark_evidence.benchmark_available:
        score = max(0, score - 10)
        gaps.append("high-complexity prompt without benchmark calibration")

    if score >= 80 and is_compatible:
        level = "high"
    elif score >= 50 and is_compatible:
        level = "medium"
    else:
        level = "low"

    pos_text = ", ".join(positives) if positives else "limited evidence"
    gap_text = f" Gaps: {', '.join(gaps)}." if gaps else ""
    reason = f"Evidence score {score}/100 ({pos_text}).{gap_text}"
    return level, score, reason
