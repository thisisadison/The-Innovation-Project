"""In-process runners (torch + transformers). Models load lazily on first use and stay warm.

Only safetensors weights are loaded and ``trust_remote_code`` is never enabled, so downloaded model files cannot
execute code.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Any

from backend.config import PROJECT_ROOT
from backend.services.ai_detection.runners.base import ModelRunner

log = logging.getLogger(__name__)

_AI_LABEL_HINTS = ("ai", "fake", "machine", "generated", "chatgpt", "gpt", "llm", "synthetic", "artificial")
_HUMAN_LABEL_HINTS = ("human", "real", "original", "authentic")
_threads_set = False
_threads_lock = threading.Lock()


def _configure_torch(threads: int) -> None:
    global _threads_set
    import torch

    with _threads_lock:
        if not _threads_set and threads > 0:
            torch.set_num_threads(threads)
            _threads_set = True


LOCAL_MODELS_DIR = PROJECT_ROOT / "models"


def resolve_model_source(model_id: str) -> str:
    """Where to load ``model_id`` from: an explicit local folder, ``models/<name>/`` in the project if the weights
    have been placed there by hand, otherwise the Hugging Face hub id (downloaded and cached on first use)."""
    candidate = Path(model_id)
    if candidate.is_dir():
        return str(candidate)
    local = LOCAL_MODELS_DIR / model_id.rstrip("/").split("/")[-1]
    if (local / "config.json").is_file() and any(local.glob("*.safetensors")):
        return str(local)
    return model_id


def missing_local_model(model_id: str) -> str:
    """Why ``model_id`` cannot load, or ''. Our own models have no "owner/" prefix: they are not on the Hugging Face
    hub (and not in git), so their folder has to be copied into models/ on each machine."""
    if "/" in model_id.replace("\\", "/") or resolve_model_source(model_id) != model_id:
        return ""
    return (f"model folder {LOCAL_MODELS_DIR / model_id} not found: copy it from the machine it was trained on, "
            "or set AI_ENCODER_MODEL")


def _dtype(name: str):
    import torch

    return {"float32": torch.float32, "float16": torch.float16, "bfloat16": torch.bfloat16}.get(name, torch.float32)


def find_ai_label(id2label: dict[int, str], override: str = "") -> int:
    """Index of the 'AI-generated' class in a classifier's labels."""
    labels = {int(k): str(v) for k, v in id2label.items()}
    if override:
        for idx, name in labels.items():
            if name.lower() == override.lower() or str(idx) == override:
                return idx
        raise ValueError(f"AI label '{override}' not in model labels {labels}")
    for idx, name in labels.items():
        low = name.lower()
        if any(h == low or h in low.replace("-", " ").split() for h in _AI_LABEL_HINTS):
            return idx
    if len(labels) == 2:
        for idx, name in labels.items():
            if any(h in name.lower() for h in _HUMAN_LABEL_HINTS):
                return 1 - idx
    raise ValueError(f"Cannot tell which label means AI in {labels}; set AI_ENCODER_AI_LABEL")


class LocalEncoderRunner(ModelRunner):
    kind = "encoder"

    def __init__(
        self,
        model_id: str,
        *,
        device: str = "cpu",
        threads: int = 4,
        batch_size: int = 4,
        max_tokens: int = 512,
        int8: bool = False,
        ai_label: str = "",
    ) -> None:
        self.model_id = model_id
        self.device = device
        self.threads = threads
        self.batch_size = max(1, batch_size)
        self.max_tokens = max_tokens
        self.int8 = int8 and device == "cpu"
        self.ai_label = ai_label
        self._lock = threading.Lock()
        self._model = None
        self._tok = None
        self._ai_idx: int | None = None

    def info(self) -> dict[str, Any]:
        return {"kind": self.kind, "backend": "local", "model": self.model_id, "device": self.device,
                "int8": self.int8, "version": f"{self.model_id}{'@int8' if self.int8 else ''}"}

    def _load(self) -> None:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        _configure_torch(self.threads)
        source = resolve_model_source(self.model_id)
        log.info("loading encoder %s from %s", self.model_id, source)
        offline = Path(source).is_dir()  # a local folder needs no network at all
        tok = AutoTokenizer.from_pretrained(source, local_files_only=offline)
        # use_kernels=False: otherwise transformers contacts the hub for optional compiled kernels while loading.
        model = AutoModelForSequenceClassification.from_pretrained(
            source, use_safetensors=True, local_files_only=offline, use_kernels=False)
        model.eval()
        if self.int8:
            model = torch.ao.quantization.quantize_dynamic(model, {torch.nn.Linear}, dtype=torch.qint8)
        model.to(self.device)
        self._ai_idx = find_ai_label(model.config.id2label, self.ai_label)
        self._tok, self._model = tok, model

    def run(self, texts: list[str]) -> list[dict[str, float]]:
        import torch

        with self._lock:
            if self._model is None:
                self._load()
            out: list[dict[str, float]] = []
            for i in range(0, len(texts), self.batch_size):
                batch = texts[i: i + self.batch_size]
                enc = self._tok(batch, return_tensors="pt", padding=True, truncation=True, max_length=self.max_tokens)
                enc = {k: v.to(self.device) for k, v in enc.items()}
                with torch.inference_mode():
                    probs = torch.softmax(self._model(**enc).logits.float(), dim=-1)
                out.extend({"p_ai": round(float(p[self._ai_idx]), 6)} for p in probs)
            return out


class LocalBinocularsRunner(ModelRunner):
    """Binoculars (Hans et al., 2024): log-perplexity under the performer divided by the observer/performer
    cross-perplexity. Lower ratio = more machine-like."""

    kind = "binoculars"

    def __init__(
        self,
        observer_id: str,
        performer_id: str,
        *,
        device: str = "cpu",
        threads: int = 4,
        batch_size: int = 1,
        max_tokens: int = 512,
        dtype: str = "float32",
    ) -> None:
        self.observer_id = observer_id
        self.performer_id = performer_id
        self.device = device
        self.threads = threads
        self.batch_size = max(1, batch_size)
        self.max_tokens = max_tokens
        self.dtype = dtype
        self.token_block = 128
        self._lock = threading.Lock()
        self._observer = self._performer = self._tok = None

    def info(self) -> dict[str, Any]:
        return {"kind": self.kind, "backend": "local", "observer": self.observer_id, "performer": self.performer_id,
                "device": self.device, "dtype": self.dtype,
                "version": f"binoculars:{self.observer_id}|{self.performer_id}@{self.dtype}"}

    def _load(self) -> None:
        from transformers import AutoModelForCausalLM, AutoTokenizer

        _configure_torch(self.threads)
        log.info("loading binoculars pair %s / %s", self.observer_id, self.performer_id)
        observer_src = resolve_model_source(self.observer_id)
        performer_src = resolve_model_source(self.performer_id)
        log.info("binoculars sources: %s / %s", observer_src, performer_src)
        tok = AutoTokenizer.from_pretrained(observer_src)
        perf_tok = AutoTokenizer.from_pretrained(performer_src)
        if tok.get_vocab() != perf_tok.get_vocab():
            raise ValueError("Binoculars observer and performer must share a tokenizer")
        if tok.pad_token is None:
            tok.pad_token = tok.eos_token
        tok.padding_side = "right"
        kwargs = {"use_safetensors": True, "dtype": _dtype(self.dtype)}
        observer = AutoModelForCausalLM.from_pretrained(observer_src, **kwargs).eval().to(self.device)
        performer = AutoModelForCausalLM.from_pretrained(performer_src, **kwargs).eval().to(self.device)
        self._tok, self._observer, self._performer = tok, observer, performer

    def run(self, texts: list[str]) -> list[dict[str, float]]:
        import torch
        import torch.nn.functional as F

        with self._lock:
            if self._observer is None:
                self._load()
            out: list[dict[str, float]] = []
            for i in range(0, len(texts), self.batch_size):
                batch = texts[i: i + self.batch_size]
                enc = self._tok(batch, return_tensors="pt", padding=True, truncation=True,
                                max_length=self.max_tokens, return_token_type_ids=False)
                enc = {k: v.to(self.device) for k, v in enc.items()}
                with torch.inference_mode():
                    obs = self._observer(**enc).logits[:, :-1, :].float()
                    perf = self._performer(**enc).logits[:, :-1, :].float()
                    targets = enc["input_ids"][:, 1:]
                    mask = enc["attention_mask"][:, 1:].float()
                    denom = mask.sum(dim=1).clamp(min=1.0)
                    # log-perplexity of the text under the performer
                    ce = F.cross_entropy(perf.transpose(1, 2), targets, reduction="none")
                    ppl = (ce * mask).sum(dim=1) / denom
                    # cross-perplexity: observer's next-token distribution scored by the performer.
                    # Computed in token blocks: full softmax tensors over a ~152k vocabulary cost ~0.3 GB each.
                    x = torch.empty(targets.shape, dtype=torch.float32, device=targets.device)
                    for start in range(0, x.shape[1], self.token_block):
                        end = start + self.token_block
                        x[:, start:end] = -(
                            F.softmax(obs[:, start:end], dim=-1) * F.log_softmax(perf[:, start:end], dim=-1)
                        ).sum(dim=-1)
                    x_ppl = (x * mask).sum(dim=1) / denom
                    del obs, perf
                for p, xp in zip(ppl.tolist(), x_ppl.tolist()):
                    out.append({"ppl": round(p, 6), "x_ppl": round(xp, 6), "binoculars": round(p / xp, 6) if xp else 0.0})
            return out
