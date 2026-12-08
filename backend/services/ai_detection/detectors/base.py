"""Common detector interface. Every signal (neural or statistical) scores a list of chunk texts."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class DetectorResult:
    """``score`` is 0-1, higher = more AI-like (None if this chunk could not be scored)."""

    score: float | None
    features: dict[str, float] = field(default_factory=dict)


@dataclass
class DetectorContext:
    section_type: str
    discipline: str | None = None
    baseline_stats: dict[str, Any] | None = None  # per-feature {"mean": .., "sd": ..} for this section/discipline


class Detector(ABC):
    name: str = "base"
    version: str = "0"
    description: str = ""

    def availability(self) -> tuple[bool, str]:
        """(available, reason). Must be cheap: never load models here."""
        return True, "ok"

    @abstractmethod
    def score(self, texts: list[str], ctx: DetectorContext) -> list[DetectorResult]:
        ...


class UnavailableDetector(Detector):
    """Placeholder for a configured detector that cannot run (missing package, model or endpoint)."""

    def __init__(self, name: str, reason: str, version: str = "-") -> None:
        self.name = name
        self.version = version
        self._reason = reason

    def availability(self) -> tuple[bool, str]:
        return False, self._reason

    def score(self, texts: list[str], ctx: DetectorContext) -> list[DetectorResult]:
        return [DetectorResult(None) for _ in texts]
