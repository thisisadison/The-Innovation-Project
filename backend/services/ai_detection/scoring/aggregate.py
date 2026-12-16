"""Fuse detector scores per chunk, roll up to sections and the article, and assign risk bands.

Milestone 1 fusion is a weighted mean of the available detectors' 0-1 scores. Milestone 4 replaces it with a
logistic regression fitted on the baseline + AI sets, and replaces the default thresholds with per-section
thresholds fixed at <=5% (Moderate) and <=1% (Elevated) false-positive rate.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

BAND_LOW = "low"
BAND_MODERATE = "moderate"
BAND_ELEVATED = "elevated"
_BAND_ORDER = {None: -1, BAND_LOW: 0, BAND_MODERATE: 1, BAND_ELEVATED: 2}


@dataclass(frozen=True)
class Thresholds:
    moderate: float
    elevated: float
    calibrated: bool = False

    def band(self, score: float | None) -> str | None:
        if score is None:
            return None
        if score >= self.elevated:
            return BAND_ELEVATED
        if score >= self.moderate:
            return BAND_MODERATE
        return BAND_LOW

    def ai_score(self, score: float | None) -> int | None:
        """The score editors see, 0-100, on the same scale in every section: 50 is this section's Moderate cut-off and
        80 its Elevated one. Raw cut-offs run from 0.36 to 0.89 (Moderate) by section, so raw scores cannot be
        compared across sections. It is not a probability."""
        if score is None:
            return None
        if score >= self.elevated:
            return min(100, int(80 + 20 * (score - self.elevated) / max(1 - self.elevated, 1e-9) + 1e-9))
        if score >= self.moderate:
            return min(79, int(50 + 30 * (score - self.moderate) / max(self.elevated - self.moderate, 1e-9) + 1e-9))
        return max(0, min(49, int(50 * score / max(self.moderate, 1e-9))))


def fuse(detector_scores: dict[str, float | None], weights: dict[str, float]) -> float | None:
    """Weighted mean of the detectors that produced a score for this chunk."""
    num = den = 0.0
    for name, score in detector_scores.items():
        if score is None:
            continue
        w = weights.get(name, 1.0)
        num += w * score
        den += w
    return round(num / den, 4) if den else None


def weighted_mean(values: list[float], weights: list[float]) -> float | None:
    total = sum(weights)
    if not values or total <= 0:
        return None
    return sum(v * w for v, w in zip(values, weights)) / total


def bootstrap_ci(
    values: list[float], weights: list[float], *, n_boot: int = 400, alpha: float = 0.1, seed: int = 13
) -> tuple[float | None, float | None]:
    """Percentile bootstrap over chunks for the word-weighted mean (90% interval by default)."""
    if len(values) < 2:
        return None, None
    rng = random.Random(seed)
    idx = list(range(len(values)))
    stats = []
    for _ in range(n_boot):
        sample = [rng.choice(idx) for _ in idx]
        m = weighted_mean([values[i] for i in sample], [weights[i] for i in sample])
        if m is not None:
            stats.append(m)
    stats.sort()
    lo = stats[int(alpha / 2 * len(stats))]
    hi = stats[min(len(stats) - 1, int((1 - alpha / 2) * len(stats)))]
    return round(lo, 4), round(hi, 4)


def max_band(bands: list[str | None]) -> str | None:
    return max(bands, key=lambda b: _BAND_ORDER[b], default=None)
