"""Download the generator models used by generate_ai_set.py into models/gen/ (gitignored), resuming on failure.

    python scripts/ai_detection/download_generators.py            # all
    python scripts/ai_detection/download_generators.py Qwen3-8B   # some

Hugging Face connections from some networks hang without erroring, so each file read times out after
HF_HUB_DOWNLOAD_TIMEOUT seconds and the whole snapshot is retried; finished and partial files are reused.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "60")
os.environ.setdefault("HF_HUB_ETAG_TIMEOUT", "30")

from huggingface_hub import hf_hub_download, snapshot_download  # noqa: E402

ROOT = Path(__file__).resolve().parents[2] / "models" / "gen"
SAFETENSORS = ["*.json", "model*.safetensors", "*.model", "tokenizer*", "*.txt", "*.tiktoken", "*.jinja"]
# name -> (repo, single GGUF file or None for a transformers snapshot)
GENERATORS = {
    "Qwen3-8B": ("Qwen/Qwen3-8B", None),
    "granite-3.3-8b-instruct": ("ibm-granite/granite-3.3-8b-instruct", None),
    "Phi-4-mini-instruct": ("microsoft/Phi-4-mini-instruct", None),
    "OLMo-2-1124-7B-Instruct": ("allenai/OLMo-2-1124-7B-Instruct", None),
    "Mistral-7B-Instruct-v0.3": ("mistralai/Mistral-7B-Instruct-v0.3", None),
    "Yi-1.5-9B-Chat": ("01-ai/Yi-1.5-9B-Chat", None),
    "gpt-oss-20b": ("ggml-org/gpt-oss-20b-GGUF", "gpt-oss-20b-MXFP4.gguf"),
    "Qwen3-30B-A3B-Instruct-2507": ("unsloth/Qwen3-30B-A3B-Instruct-2507-GGUF", "Qwen3-30B-A3B-Instruct-2507-Q4_K_M.gguf"),
}


def fetch(name: str) -> None:
    repo, gguf = GENERATORS[name]
    dest = ROOT / name
    for attempt in range(1, 31):
        t = time.time()
        try:
            if gguf:
                hf_hub_download(repo, gguf, local_dir=dest)
            else:
                snapshot_download(repo, local_dir=dest, allow_patterns=SAFETENSORS,
                                  ignore_patterns=["consolidated*", "original/*"], max_workers=4)
            print(f"{name}: done in {time.time() - t:.0f}s (attempt {attempt})", flush=True)
            return
        except Exception as exc:  # timeouts and dropped connections: resume
            print(f"{name}: attempt {attempt} failed after {time.time() - t:.0f}s ({type(exc).__name__}: "
                  f"{str(exc)[:120]}); retrying", flush=True)
            time.sleep(min(60, 5 * attempt))
    raise SystemExit(f"{name}: gave up after 30 attempts")


if __name__ == "__main__":
    for n in sys.argv[1:] or list(GENERATORS):
        fetch(n)
    print("ALL DONE", flush=True)
