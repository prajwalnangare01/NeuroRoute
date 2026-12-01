"""Zero-safe normalization formulas converting predicted ranges into 0-100 scores."""

from typing import List, Optional

import numpy as np

from app.gemini_service.schemas import CostRange, LatencyRange, SuitabilityRange


def normalize_suitability(
    suitability: Optional[SuitabilityRange],
    matched_count: int,
    required_count: int,
) -> Optional[float]:
    """Convert predicted suitability range [0, 100] using midpoint and capability coverage."""
    if suitability is None:
        return None
    midpoint = float(np.clip(suitability.midpoint, 0.0, 100.0))
    if required_count > 0 and matched_count < required_count:
        coverage_ratio = matched_count / required_count
        # Mild documented penalty (up to 25%) for partial capability matches
        midpoint = midpoint * (0.75 + 0.25 * coverage_ratio)
    return round(float(np.clip(midpoint, 0.0, 100.0)), 2)


def normalize_latencies(latencies: List[Optional[LatencyRange]]) -> List[Optional[float]]:
    """Normalize predicted latency midpoints (seconds) to 0-100 where lower latency = higher score."""
    midpoints: List[Optional[float]] = [
        r.midpoint if (r is not None and r.midpoint > 0) else None for r in latencies
    ]
    valid = [m for m in midpoints if m is not None]
    if not valid:
        return [None for _ in latencies]

    min_latency = float(np.min(valid))
    scores: List[Optional[float]] = []
    for m in midpoints:
        if m is None:
            scores.append(None)
        else:
            score = 100.0 * (min_latency / m)
            scores.append(round(float(np.clip(score, 0.0, 100.0)), 2))
    return scores


def normalize_costs(costs: List[Optional[CostRange]]) -> List[Optional[float]]:
    """Normalize estimated cost midpoints to 0-100 where lower cost = higher score."""
    midpoints: List[Optional[float]] = [
        r.midpoint if (r is not None and r.midpoint >= 0) else None for r in costs
    ]
    valid = [m for m in midpoints if m is not None]
    if not valid:
        return [None for _ in costs]

    positive = [m for m in valid if m > 0]
    if not positive:
        # All valid candidates are zero-cost
        return [100.0 if m is not None else None for m in midpoints]

    min_cost = float(np.min(valid))
    mean_positive = float(np.mean(positive))

    scores: List[Optional[float]] = []
    for m in midpoints:
        if m is None:
            scores.append(None)
        elif m == 0.0:
            scores.append(100.0)
        elif min_cost > 0.0:
            score = 100.0 * (min_cost / m)
            scores.append(round(float(np.clip(score, 0.0, 100.0)), 2))
        else:
            # Mix of $0 and >$0 candidates
            score = 100.0 / (1.0 + (m / mean_positive))
            scores.append(round(float(np.clip(score, 0.0, 100.0)), 2))
    return scores
