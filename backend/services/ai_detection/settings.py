"""Settings for the AI detection engine.

A compute *profile* (``AI_PROFILE``) picks a preset of models, device and threads. Every preset value can still be
overridden by its own env var, so moving from the laptop to a cloud GPU host is a config change, not a code change.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from backend.config import PROJECT_ROOT  # importing this also loads `.env`

# Presets. "laptop" targets a CPU-only machine (e.g. Lenovo V14 G6, Ryzen, no CUDA) with a ~5 GB model budget.
PROFILES: dict[str, dict[str, str]] = {
    "laptop": {
        "AI_DEVICE": "cpu",
        "AI_DETECTORS": "stylometry,encoder,binoculars",
        "AI_ENCODER_MODEL": "",  # chosen in milestone 2 after benchmarking candidates
        "AI_BINOCULARS_OBSERVER": "Qwen/Qwen2.5-0.5B",
        "AI_BINOCULARS_PERFORMER": "Qwen/Qwen2.5-0.5B-Instruct",
        "AI_BATCH_SIZE": "4",
    },
    "cloud-gpu": {
        "AI_DEVICE": "cuda",
        "AI_DETECTORS": "stylometry,encoder,binoculars",
        "AI_ENCODER_MODEL": "",
        "AI_BINOCULARS_OBSERVER": "tiiuae/falcon-7b",
        "AI_BINOCULARS_PERFORMER": "tiiuae/falcon-7b-instruct",
        "AI_BATCH_SIZE": "16",
    },
}
DEFAULT_PROFILE = "laptop"


def _physical_cores() -> int:
    try:
        import psutil  # type: ignore[import-not-found]

        return psutil.cpu_count(logical=False) or 4
    except Exception:
        return max(1, (os.cpu_count() or 8) // 2)


def _get(name: str, preset: dict[str, str], default: str = "") -> str:
    raw = os.getenv(name)
    if raw is not None and raw.strip() != "":
        return raw.strip()
    return preset.get(name, default)


def _csv(raw: str) -> tuple[str, ...]:
    return tuple(tok.strip().lower() for tok in raw.split(",") if tok.strip())


@dataclass(frozen=True)
class AIDetectionSettings:
    profile: str = DEFAULT_PROFILE
    device: str = "cpu"
    torch_threads: int = 4
    batch_size: int = 4
    detectors: tuple[str, ...] = ("stylometry",)

    # Signal A models. Backend "local" runs in-process; "remote" calls an inference endpoint at *_url.
    encoder_model: str = ""
    encoder_backend: str = "local"
    encoder_url: str = ""
    binoculars_observer: str = ""
    binoculars_performer: str = ""
    binoculars_backend: str = "local"
    binoculars_url: str = ""

    # Parsing
    grobid_url: str = ""

    # Chunking (words)
    chunk_target_words: int = 300
    chunk_max_words: int = 400
    chunk_min_words: int = 50

    # Bands used until a calibrated baseline exists (scores are 0-1, higher = more AI-like)
    default_moderate: float = 0.60
    default_elevated: float = 0.80

    # Citations: raise the citation flag at this many "mismatch" references
    citation_mismatch_flag: int = 2

    # Storage & retention
    storage_dir: Path = PROJECT_ROOT / "data" / "ai_detection"
    max_upload_mb: int = 50
    retention_days: int = 0  # 0 = keep manuscript text forever; N = purge text (keep scores) after N days

    detector_weights: dict[str, float] = field(default_factory=dict)


def load_settings() -> AIDetectionSettings:
    profile = (os.getenv("AI_PROFILE") or DEFAULT_PROFILE).strip().lower()
    if profile not in PROFILES:
        raise ValueError(f"Unknown AI_PROFILE '{profile}'. Choose one of: {', '.join(PROFILES)}")
    preset = PROFILES[profile]

    weights: dict[str, float] = {}
    for item in _csv(os.getenv("AI_DETECTOR_WEIGHTS", "")):
        if "=" in item:
            name, _, val = item.partition("=")
            weights[name.strip()] = float(val)

    threads_raw = os.getenv("AI_TORCH_THREADS", "").strip()
    return AIDetectionSettings(
        profile=profile,
        device=_get("AI_DEVICE", preset, "cpu"),
        torch_threads=int(threads_raw) if threads_raw else _physical_cores(),
        batch_size=int(_get("AI_BATCH_SIZE", preset, "4")),
        detectors=_csv(_get("AI_DETECTORS", preset, "stylometry")),
        encoder_model=_get("AI_ENCODER_MODEL", preset),
        encoder_backend=_get("AI_ENCODER_BACKEND", preset, "local"),
        encoder_url=_get("AI_ENCODER_URL", preset),
        binoculars_observer=_get("AI_BINOCULARS_OBSERVER", preset),
        binoculars_performer=_get("AI_BINOCULARS_PERFORMER", preset),
        binoculars_backend=_get("AI_BINOCULARS_BACKEND", preset, "local"),
        binoculars_url=_get("AI_BINOCULARS_URL", preset),
        grobid_url=_get("GROBID_URL", preset),
        chunk_target_words=int(_get("AI_CHUNK_TARGET_WORDS", preset, "300")),
        chunk_max_words=int(_get("AI_CHUNK_MAX_WORDS", preset, "400")),
        chunk_min_words=int(_get("AI_CHUNK_MIN_WORDS", preset, "50")),
        citation_mismatch_flag=int(_get("AI_CITATION_MISMATCH_FLAG", preset, "2")),
        storage_dir=Path(_get("AI_STORAGE_DIR", preset, str(PROJECT_ROOT / "data" / "ai_detection"))),
        max_upload_mb=int(_get("AI_MAX_UPLOAD_MB", preset, "50")),
        retention_days=int(_get("AI_RETENTION_DAYS", preset, "0")),
        detector_weights=weights,
    )


@lru_cache(maxsize=1)
def get_ai_settings() -> AIDetectionSettings:
    return load_settings()
