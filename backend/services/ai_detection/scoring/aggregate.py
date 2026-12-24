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


@dataclass(frozen=True)
class PaperRule:
    """When a whole paper counts as Moderate. A section's score is an average, which hides a few AI passages in a long
    section, and lets one borderline section flag a paper in which no passage stands out."""

    version: str
    min_elevated: int  # this many Elevated passages ...
    min_share: float  # ... holding this share of the scored words flag the paper, whatever the section averages say
    min_passages: int = 5  # shorter texts keep the highest section band: the rule was set on whole papers


# Per detector: set on the 681 calibration papers (33 flagged, 4.8%), tested on papers not used for it
# (scripts/ai_detection/evaluate.py paper). A detector without an entry uses the highest section band.
PAPER_RULES: dict[str, PaperRule] = {
    "ai-detector-sci-v2-modernbert": PaperRule("paper-rule-v1", min_elevated=2, min_share=0.08),
    "ai-detector-sci-v3-full-modernbert": PaperRule("paper-rule-v2", min_elevated=2, min_share=0.08),  # 22 flagged, 3.2%
}


def paper_band(section_bands: list[str | None], passages: list[tuple[str | None, int]], rule: PaperRule | None) -> str | None:
    """The paper's band from its section bands and its scored passages (band, words). Elevated is always the highest
    section band; the rule only decides between Low and Moderate."""
    band = max_band(section_bands)
    passages = [(b, w) for b, w in passages if b]
    if rule is None or band in (None, BAND_ELEVATED) or len(passages) < rule.min_passages:
        return band
    elevated = [w for b, w in passages if b == BAND_ELEVATED]
    if band == BAND_MODERATE and elevated:
        return BAND_MODERATE
    share = sum(elevated) / max(1, sum(w for _, w in passages))
    return BAND_MODERATE if len(elevated) >= rule.min_elevated and share >= rule.min_share else BAND_LOW
