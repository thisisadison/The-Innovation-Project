"""Build the configured detectors. Model detectors are imported lazily so the dashboard runs without ML packages."""

from __future__ import annotations

import importlib.util
import threading

from backend.services.ai_detection.detectors.base import Detector, UnavailableDetector
from backend.services.ai_detection.detectors.stylometry import StylometryDetector
from backend.services.ai_detection.settings import AIDetectionSettings

_lock = threading.Lock()
_cache: dict[tuple, list[Detector]] = {}


def _missing(*modules: str) -> list[str]:
    return [m for m in modules if importlib.util.find_spec(m) is None]


def _build(name: str, settings: AIDetectionSettings) -> Detector:
    if name == "stylometry":
        return StylometryDetector()
    if name in ("encoder", "binoculars"):
        backend = settings.encoder_backend if name == "encoder" else settings.binoculars_backend
        if backend == "local":
            missing = _missing("torch", "transformers")
            if missing:
                return UnavailableDetector(name, f"missing packages: {', '.join(missing)} (pip install -r requirements-ai.txt)")
        return UnavailableDetector(name, "not implemented yet (milestone 2)")
    return UnavailableDetector(name, f"unknown detector '{name}'")


def get_detectors(settings: AIDetectionSettings) -> list[Detector]:
    """Detectors are built once per settings and kept warm (models stay loaded between analyses)."""
    key = (settings.profile, settings.detectors, settings.encoder_model, settings.encoder_backend,
           settings.binoculars_observer, settings.binoculars_performer, settings.binoculars_backend)
    with _lock:
        if key not in _cache:
            _cache[key] = [_build(name, settings) for name in settings.detectors]
        return _cache[key]
