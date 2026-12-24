"""Second model: was a flagged passage written by AI, or is it human text polished by AI?

It only sees passages the detectors have already flagged, so it can never flag one itself. When it is unsure it says
so (type ``None``), and when its model folder is missing every flagged passage simply stays "likely AI".
"""

from __future__ import annotations

import logging
import threading

from backend.services.ai_detection.detectors.registry import _missing
from backend.services.ai_detection.runners.base import ModelRunner
from backend.services.ai_detection.settings import DEFAULT_MAX_TOKENS, AIDetectionSettings

log = logging.getLogger(__name__)

WRITTEN = "written"
POLISHED = "polished"

# Score limits per model: at or below the first is "polished", at or above the second is "written", in between is
# unsure. Set on validation passages only (scripts/ai_detection/eval_type.py limits).
TYPE_LIMITS: dict[str, tuple[float, float]] = {"ai-type-sci-v1-modernbert": (0.066, 0.568)}

_lock = threading.Lock()
_cache: dict[tuple, "AiTypeClassifier | str"] = {}


class AiTypeClassifier:
    def __init__(self, runner: ModelRunner, polished_max: float, written_min: float) -> None:
        self.runner = runner
        self.polished_max = polished_max
        self.written_min = written_min

    @property
    def version(self) -> str:
        return self.runner.version()

    def classify(self, texts: list[str]) -> list[tuple[float, str | None]]:
        """(score, type) per text; the score is the model's leaning towards "written", 0-1."""
        out = []
        for o in self.runner.run(texts) if texts else []:
            p = o["p_ai"]  # LocalEncoderRunner's name for the probability of the chosen label, here "written"
            kind = POLISHED if p <= self.polished_max else WRITTEN if p >= self.written_min else None
            out.append((round(p, 4), kind))
        return out


def _build(settings: AIDetectionSettings) -> AiTypeClassifier | str:
    if not settings.type_model:
        return "switched off (AI_TYPE_MODEL)"
    limits = TYPE_LIMITS.get(settings.type_model.replace("\\", "/").rstrip("/").split("/")[-1])
    if limits is None:
        return f"no score limits for {settings.type_model}"
    if missing := _missing("torch", "transformers"):
        return f"missing packages: {', '.join(missing)}"
    from backend.services.ai_detection.runners.local import LocalEncoderRunner, missing_local_model

    if reason := missing_local_model(settings.type_model):
        return reason
    runner = LocalEncoderRunner(settings.type_model, device=settings.device, threads=settings.torch_threads,
                                batch_size=settings.batch_size, max_tokens=settings.max_tokens or DEFAULT_MAX_TOKENS, ai_label=WRITTEN)
    return AiTypeClassifier(runner, *limits)


def get_type_classifier(settings: AIDetectionSettings) -> AiTypeClassifier | str:
    """The classifier, or why there is none. Built once per configuration; weights load on first use."""
    key = (settings.type_model, settings.device)
    with _lock:
        if key not in _cache:
            _cache[key] = _build(settings)
        return _cache[key]
