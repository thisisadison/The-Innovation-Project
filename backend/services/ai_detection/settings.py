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

# Our own classifier: ModernBERT-large fine-tuned on scientific manuscripts (scripts/ai_detection/train_classifier.py). It
# replaced v2 on 24 December 2026 after passing the final test in docs/ai-detection/EVALUATION.md.
# Its ~1.6 GB folder, models/<this name>/, is not in git and not on the Hugging Face hub: copy it to each machine.
# NON-COMMERCIAL USE ONLY: part of its training data (SnapJudge) is CC BY-NC-SA 4.0. v1 (ai-detector-sci-v1-modernbert with
# baseline pmc-20261215) does not use that data.
# To go back to v2, set AI_ENCODER_MODEL=ai-detector-sci-v2-modernbert: its own cut-offs, rule and token limit then apply.
OWN_ENCODER = "ai-detector-sci-v3-full-modernbert"
# Tokens a classifier reads of each passage. The cut-offs only hold for the limit they were set with.
DEFAULT_MAX_TOKENS = 512
ENCODER_MAX_TOKENS = {OWN_ENCODER: 768}
# Second model: says whether a passage the detectors flagged was written by AI or is human text polished by AI. Same base,
# same licence limits, same hand-copied folder. AI_TYPE_MODEL=off switches it off; without it passages read "likely AI".
OWN_TYPE_MODEL = "ai-type-sci-v1-modernbert"

# Presets. "laptop" targets a CPU-only machine (e.g. Lenovo V14 G6, Ryzen, no CUDA, 32 GB) with a ~6 GB model footprint;
# "laptop-large" uses the bigger Binoculars pair on the same machine when it has 32 GB RAM.
PROFILES: dict[str, dict[str, str]] = {
    "laptop": {
        "AI_DEVICE": "cpu",
        # Binoculars (0.5B pair) is off by default: on the stage 5 evaluation set it scored AUROC 0.50 alone and did
        # not improve the fused score (0.979 with vs 0.981 without), while costing ~90% of the runtime per paper.
        # Enable it with AI_DETECTORS=stylometry,encoder,binoculars (the calibrated fusion then ignores it).
        "AI_DETECTORS": "stylometry,encoder",
        "AI_ENCODER_MODEL": OWN_ENCODER,
        # int8 measured on a Ryzen laptop: 3.7 s vs 6.4 s per 8k-word paper but +0.5 GB RAM; Binoculars dominates the
        # time (~89 s), so the float32 encoder is the better trade.
        "AI_ENCODER_INT8": "0",
        "AI_BINOCULARS_OBSERVER": "Qwen/Qwen2.5-0.5B",
        "AI_BINOCULARS_PERFORMER": "Qwen/Qwen2.5-0.5B-Instruct",
        "AI_BINOCULARS_BATCH_SIZE": "1",  # logits over a 152k vocabulary are large; one chunk at a time on CPU
        # float32, not bfloat16: on a Ryzen without native bf16, bf16 was ~6x slower (20 s vs 3.6 s per chunk) for
        # near-identical ratios; it only saved 2 GB.
        "AI_DTYPE": "float32",
        "AI_BATCH_SIZE": "4",
    },
    # Same CPU-only laptop with 32 GB RAM: the 1.5B Binoculars pair (~12 GB in float32). Stronger signal, ~3x slower.
    "laptop-large": {
        "AI_DEVICE": "cpu",
        "AI_DETECTORS": "stylometry,encoder,binoculars",
        "AI_ENCODER_MODEL": OWN_ENCODER,
        "AI_ENCODER_INT8": "1",
        "AI_BINOCULARS_OBSERVER": "Qwen/Qwen2.5-1.5B",
        "AI_BINOCULARS_PERFORMER": "Qwen/Qwen2.5-1.5B-Instruct",
        "AI_BINOCULARS_BATCH_SIZE": "1",
        "AI_DTYPE": "float32",
        "AI_BATCH_SIZE": "4",
    },
    # PC with an NVIDIA card (needs a CUDA build of PyTorch): the same detectors as "laptop", so the same results, faster.
    "pc-gpu": {
        "AI_DEVICE": "cuda",
        "AI_DETECTORS": "stylometry,encoder",
        "AI_ENCODER_MODEL": OWN_ENCODER,
        "AI_ENCODER_INT8": "0",
        "AI_BINOCULARS_OBSERVER": "Qwen/Qwen2.5-0.5B",
        "AI_BINOCULARS_PERFORMER": "Qwen/Qwen2.5-0.5B-Instruct",
        "AI_BINOCULARS_BATCH_SIZE": "1",
        "AI_DTYPE": "float32",
        "AI_BATCH_SIZE": "16",
    },
    "cloud-gpu": {
        "AI_DEVICE": "cuda",
        "AI_DETECTORS": "stylometry,encoder,binoculars",
        "AI_ENCODER_MODEL": OWN_ENCODER,
        "AI_ENCODER_INT8": "0",
        "AI_BINOCULARS_OBSERVER": "tiiuae/falcon-7b",
        "AI_BINOCULARS_PERFORMER": "tiiuae/falcon-7b-instruct",
        "AI_BINOCULARS_BATCH_SIZE": "8",
        "AI_DTYPE": "bfloat16",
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
    encoder_int8: bool = False
    encoder_ai_label: str = ""  # override when the classifier's labels don't say which class is "AI"
    type_model: str = ""  # local only; "" = do not tell AI-written from AI-polished
    binoculars_observer: str = ""
    binoculars_performer: str = ""
    binoculars_backend: str = "local"
    binoculars_url: str = ""
    binoculars_batch_size: int = 1
    # Provisional mapping of the Binoculars ratio to 0-1, replaced by values fitted on the baseline in stage 5.
    # 0.90 is the paper's Falcon-7B threshold; small Qwen pairs give higher ratios (human ~1.02-1.05,
    # AI ~0.90-1.00 on our two samples), so the provisional centre sits between them.
    binoculars_center: float = 0.97
    binoculars_scale: float = 0.04
    dtype: str = "float32"
    max_tokens: int = 0  # AI_MAX_TOKENS; 0 = each model's own limit (ENCODER_MAX_TOKENS, else 512)
    remote_api_key: str = ""
    remote_timeout: float = 120.0

    # Parsing
    grobid_url: str = ""

    # Chunking (words)
    chunk_target_words: int = 300
    chunk_max_words: int = 400
    chunk_min_words: int = 50

    # Bands used until a calibrated baseline exists (scores are 0-1, higher = more AI-like)
    default_moderate: float = 0.60
    default_elevated: float = 0.80
    # Judge whole papers by their Elevated passages as well as by section averages (scoring/aggregate.py PAPER_RULES).
    # On since 21 December 2026; what it gains and costs: docs/ai-detection/EVALUATION.md, "Paper rule".
    paper_rule: bool = True

    # Citations: raise the citation flag at this many "mismatch" references
    citation_mismatch_flag: int = 2
    citation_lookups: bool = True  # look references up in CrossRef / OpenAlex / Semantic Scholar
    citation_sources: tuple[str, ...] = ("crossref", "openalex", "semanticscholar")
    citation_contact_email: str = ""  # optional CrossRef/OpenAlex "polite pool" contact; sent only if set
    openalex_api_key: str = ""
    semantic_scholar_api_key: str = ""
    citation_max_refs: int = 200
    citation_workers: int = 4
    citation_timeout: float = 20.0

    # Storage & retention
    storage_dir: Path = PROJECT_ROOT / "data" / "ai_detection"
    max_upload_mb: int = 50
    retention_days: int = 0  # 0 = keep manuscript text forever; N = purge text (keep scores) after N days

    detector_weights: dict[str, float] = field(default_factory=dict)

    @property
    def encoder_max_tokens(self) -> int:
        name = self.encoder_model.replace("\\", "/").rstrip("/").split("/")[-1]
        return self.max_tokens or ENCODER_MAX_TOKENS.get(name, DEFAULT_MAX_TOKENS)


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

    type_model = _get("AI_TYPE_MODEL", preset, OWN_TYPE_MODEL)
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
        type_model="" if type_model.lower() in ("off", "none", "0") else type_model,
        binoculars_observer=_get("AI_BINOCULARS_OBSERVER", preset),
        binoculars_performer=_get("AI_BINOCULARS_PERFORMER", preset),
        binoculars_backend=_get("AI_BINOCULARS_BACKEND", preset, "local"),
        binoculars_url=_get("AI_BINOCULARS_URL", preset),
        encoder_int8=_get("AI_ENCODER_INT8", preset, "0").lower() in ("1", "true", "yes"),
        encoder_ai_label=_get("AI_ENCODER_AI_LABEL", preset),
        binoculars_batch_size=int(_get("AI_BINOCULARS_BATCH_SIZE", preset, "1")),
        binoculars_center=float(_get("AI_BINOCULARS_CENTER", preset, "0.97")),
        binoculars_scale=float(_get("AI_BINOCULARS_SCALE", preset, "0.04")),
        dtype=_get("AI_DTYPE", preset, "float32"),
        max_tokens=int(_get("AI_MAX_TOKENS", preset, "0")),
        remote_api_key=_get("AI_INFERENCE_API_KEY", preset),
        remote_timeout=float(_get("AI_REMOTE_TIMEOUT", preset, "120")),
        grobid_url=_get("GROBID_URL", preset),
        chunk_target_words=int(_get("AI_CHUNK_TARGET_WORDS", preset, "300")),
        chunk_max_words=int(_get("AI_CHUNK_MAX_WORDS", preset, "400")),
        chunk_min_words=int(_get("AI_CHUNK_MIN_WORDS", preset, "50")),
        paper_rule=_get("AI_PAPER_RULE", preset, "1").lower() in ("1", "true", "yes"),
        citation_mismatch_flag=int(_get("AI_CITATION_MISMATCH_FLAG", preset, "2")),
        citation_lookups=_get("AI_CITATION_LOOKUPS", preset, "1").lower() in ("1", "true", "yes"),
        citation_sources=_csv(_get("AI_CITATION_SOURCES", preset, "crossref,openalex,semanticscholar")),
        citation_contact_email=_get("AI_CONTACT_EMAIL", preset),
        openalex_api_key=os.getenv("OPENALEX_API_KEY", "").strip(),
        semantic_scholar_api_key=os.getenv("S2_API_KEY", "").strip(),
        citation_max_refs=int(_get("AI_CITATION_MAX_REFS", preset, "200")),
        citation_workers=int(_get("AI_CITATION_WORKERS", preset, "4")),
        citation_timeout=float(_get("AI_CITATION_TIMEOUT", preset, "20")),
        storage_dir=Path(_get("AI_STORAGE_DIR", preset, str(PROJECT_ROOT / "data" / "ai_detection"))),
        max_upload_mb=int(_get("AI_MAX_UPLOAD_MB", preset, "50")),
        retention_days=int(_get("AI_RETENTION_DAYS", preset, "0")),
        detector_weights=weights,
    )


@lru_cache(maxsize=1)
def get_ai_settings() -> AIDetectionSettings:
    return load_settings()
