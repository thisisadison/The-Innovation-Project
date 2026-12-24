"""Build the configured detectors. Model packages are imported lazily so the dashboard runs without them."""

from __future__ import annotations

import importlib.util
import threading

from backend.services.ai_detection.detectors.base import Detector, UnavailableDetector
from backend.services.ai_detection.detectors.stylometry import StylometryDetector
from backend.services.ai_detection.runners.base import ModelRunner
from backend.services.ai_detection.settings import DEFAULT_MAX_TOKENS, AIDetectionSettings

_lock = threading.Lock()
_cache: dict[tuple, list[Detector]] = {}


def _missing(*modules: str) -> list[str]:
    return [m for m in modules if importlib.util.find_spec(m) is None]


def build_runner(kind: str, settings: AIDetectionSettings) -> ModelRunner | str:
    """A runner for ``kind``, or a string explaining why it can't run. Never loads model weights."""
    backend = settings.encoder_backend if kind == "encoder" else settings.binoculars_backend
    if backend == "remote":
        from backend.services.ai_detection.runners.remote import RemoteRunner

        url = settings.encoder_url if kind == "encoder" else settings.binoculars_url
        if not url:
            return f"backend is 'remote' but AI_{kind.upper()}_URL is not set"
        return RemoteRunner(kind, url, api_key=settings.remote_api_key, timeout=settings.remote_timeout)
    if backend != "local":
        return f"unknown backend '{backend}' (use local or remote)"

    missing = _missing("torch", "transformers")
    if missing:
        return f"missing packages: {', '.join(missing)} (pip install -r requirements-ai.txt)"
    from backend.services.ai_detection.runners.local import (
        LocalBinocularsRunner, LocalEncoderRunner, missing_local_model,
    )

    if kind == "encoder":
        if not settings.encoder_model:
            return "no model configured (AI_ENCODER_MODEL)"
        if reason := missing_local_model(settings.encoder_model):
            return reason
        return LocalEncoderRunner(
            settings.encoder_model, device=settings.device, threads=settings.torch_threads,
            batch_size=settings.batch_size, max_tokens=settings.encoder_max_tokens, int8=settings.encoder_int8,
            ai_label=settings.encoder_ai_label,
        )
    if not (settings.binoculars_observer and settings.binoculars_performer):
        return "no model pair configured (AI_BINOCULARS_OBSERVER / AI_BINOCULARS_PERFORMER)"
    return LocalBinocularsRunner(
        settings.binoculars_observer, settings.binoculars_performer, device=settings.device,
        threads=settings.torch_threads, batch_size=settings.binoculars_batch_size,
        max_tokens=settings.max_tokens or DEFAULT_MAX_TOKENS,
        dtype=settings.dtype,
    )


def _build(name: str, settings: AIDetectionSettings) -> Detector:
    if name == "stylometry":
        return StylometryDetector()
    if name in ("encoder", "binoculars"):
        from backend.services.ai_detection.detectors.neural import BinocularsDetector, EncoderDetector

        runner = build_runner(name, settings)
        if isinstance(runner, str):
            return UnavailableDetector(name, runner)
        if name == "encoder":
            return EncoderDetector(runner)
        return BinocularsDetector(runner, settings.binoculars_center, settings.binoculars_scale)
    return UnavailableDetector(name, f"unknown detector '{name}'")


def _key(settings: AIDetectionSettings) -> tuple:
    return (
        settings.profile, settings.detectors, settings.device, settings.dtype, settings.encoder_model,
        settings.encoder_backend, settings.encoder_url, settings.encoder_int8, settings.binoculars_observer,
        settings.binoculars_performer, settings.binoculars_backend, settings.binoculars_url,
        settings.binoculars_center, settings.binoculars_scale, settings.max_tokens,
    )


def get_detectors(settings: AIDetectionSettings) -> list[Detector]:
    """Detectors are built once per configuration and kept warm (models stay loaded between analyses)."""
    key = _key(settings)
    with _lock:
        if key not in _cache:
            _cache[key] = [_build(name, settings) for name in settings.detectors]
        return _cache[key]
