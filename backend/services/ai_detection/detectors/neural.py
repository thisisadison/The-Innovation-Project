"""Signal A detectors. They turn a runner's raw numbers into a 0-1 'AI-likeness' score."""

from __future__ import annotations

import math

from backend.services.ai_detection.detectors.base import Detector, DetectorContext, DetectorResult
from backend.services.ai_detection.runners.base import ModelRunner


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-60.0, min(60.0, x))))


class EncoderDetector(Detector):
    """A1: a fine-tuned classifier's P(AI) per chunk."""

    name = "encoder"
    description = "Fine-tuned transformer classifier (probability the chunk is AI-generated)."

    def __init__(self, runner: ModelRunner) -> None:
        self.runner = runner

    @property
    def version(self) -> str:  # type: ignore[override]
        return self.runner.version()

    def score(self, texts: list[str], ctx: DetectorContext) -> list[DetectorResult]:
        if not texts:
            return []
        return [DetectorResult(round(o["p_ai"], 4), {"p_ai": o["p_ai"]}) for o in self.runner.run(texts)]


class BinocularsDetector(Detector):
    """A2: zero-shot Binoculars ratio. Lower ratio = more AI-like.

    Mapped to 0-1 with ``sigmoid((center - ratio) / scale)``. ``center`` is the ratio at which a chunk is equally
    likely human or AI for this model pair; until a baseline is fitted (stage 5) it is a provisional setting, and a
    fitted baseline can override it via ``baseline_stats = {"center": .., "scale": ..}``.
    """

    name = "binoculars"
    description = "Zero-shot Binoculars score (perplexity / cross-perplexity of an observer/performer LLM pair)."

    def __init__(self, runner: ModelRunner, center: float, scale: float) -> None:
        self.runner = runner
        self.center = center
        self.scale = scale

    @property
    def version(self) -> str:  # type: ignore[override]
        return self.runner.version()

    def score(self, texts: list[str], ctx: DetectorContext) -> list[DetectorResult]:
        if not texts:
            return []
        stats = ctx.baseline_stats or {}
        center = float(stats.get("center", self.center))
        scale = float(stats.get("scale", self.scale)) or self.scale
        results = []
        for o in self.runner.run(texts):
            ratio = o["binoculars"]
            results.append(DetectorResult(round(_sigmoid((center - ratio) / scale), 4), dict(o)))
        return results
