"""Priority weight presets and complexity-based weight adjustment."""

from typing import Dict

from app.scoring_engine.schemas import ScoringWeights

DEFAULT_PRIORITY_WEIGHTS: Dict[str, ScoringWeights] = {
    "best_overall": ScoringWeights(suitability=0.50, latency=0.25, cost=0.25),
    "best_quality": ScoringWeights(suitability=0.85, latency=0.08, cost=0.07),
    "fastest_response": ScoringWeights(suitability=0.30, latency=0.55, cost=0.15),
    "lowest_cost": ScoringWeights(suitability=0.30, latency=0.15, cost=0.55),
}


def adjust_weights_for_complexity(
    base_weights: ScoringWeights,
    complexity_score: float,
    priority_mode: str,
    enabled: bool = True,
) -> ScoringWeights:
    """Dynamically shift up to +/- 0.10 weight toward suitability as query complexity rises."""
    if not enabled:
        return base_weights

    clamped_complexity = max(0.0, min(1.0, complexity_score))
    delta = (clamped_complexity - 0.5) * 0.20  # range: [-0.10, +0.10]

    # Do not reduce suitability weight on simple queries when user explicitly asks for best_quality
    if priority_mode == "best_quality" and delta < 0:
        delta = 0.0

    w_s = base_weights.suitability + delta
    # Split opposite shift proportionally across latency and cost
    lc_sum = base_weights.latency + base_weights.cost
    if lc_sum > 0:
        w_l = base_weights.latency - delta * (base_weights.latency / lc_sum)
        w_c = base_weights.cost - delta * (base_weights.cost / lc_sum)
    else:
        w_l = base_weights.latency
        w_c = base_weights.cost

    # Clamp negative values safely and re-normalize to sum strictly to 1.0
    w_s = max(0.0, w_s)
    w_l = max(0.0, w_l)
    w_c = max(0.0, w_c)
    total = w_s + w_l + w_c
    if total <= 0:
        return base_weights

    w_s_r = round(w_s / total, 4)
    w_l_r = round(w_l / total, 4)
    w_c_r = round(1.0 - w_s_r - w_l_r, 4)

    return ScoringWeights(suitability=w_s_r, latency=w_l_r, cost=w_c_r)
