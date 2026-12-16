"""Download the generator models used by generate_ai_set.py into models/gen/ (gitignored), resuming on failure.

    python scripts/ai_detection/download_generators.py            # all
    python scripts/ai_detection/download_generators.py Qwen3-8B   # some

Hugging Face transfers from this network can hang without erroring, so GGUF files are fetched with curl (resume,
stall timeout, retries) and checked against the SHA-256 the hub publishes.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "60")
os.environ.setdefault("HF_HUB_ETAG_TIMEOUT", "30")

from huggingface_hub import HfApi, snapshot_download  # noqa: E402

ROOT = Path(__file__).resolve().parents[2] / "models" / "gen"
SAFETENSORS = ["*.json", "model*.safetensors", "*.model", "tokenizer*", "*.txt", "*.tiktoken", "*.jinja"]
# name -> (repo, single GGUF file or None for a transformers snapshot)
GENERATORS = {  # 4-bit GGUF builds run by llama.cpp (transformers + bitsandbytes managed only ~25 tok/s on the 3070)
    "Qwen3-8B": ("Qwen/Qwen3-8B-GGUF", "Qwen3-8B-Q4_K_M.gguf"),
    "gpt-oss-20b": ("ggml-org/gpt-oss-20b-GGUF", "gpt-oss-20b-MXFP4.gguf"),
    "Qwen3-30B-A3B-Instruct-2507": ("unsloth/Qwen3-30B-A3B-Instruct-2507-GGUF", "Qwen3-30B-A3B-Instruct-2507-Q4_K_M.gguf"),
    "granite-3.3-8b-instruct": ("ibm-granite/granite-3.3-8b-instruct-GGUF", "granite-3.3-8b-instruct-Q4_K_M.gguf"),
    "Phi-4-mini-instruct": ("bartowski/microsoft_Phi-4-mini-instruct-GGUF", "microsoft_Phi-4-mini-instruct-Q4_K_M.gguf"),
    "OLMo-2-1124-7B-Instruct": ("allenai/OLMo-2-1124-7B-Instruct-GGUF", "olmo-2-1124-7B-instruct-Q4_K_M.gguf"),
    "Mistral-7B-Instruct-v0.3": ("bartowski/Mistral-7B-Instruct-v0.3-GGUF", "Mistral-7B-Instruct-v0.3-Q4_K_M.gguf"),
    "Yi-1.5-9B-Chat": ("bartowski/Yi-1.5-9B-Chat-GGUF", "Yi-1.5-9B-Chat-Q4_K_M.gguf"),
}


def fetch(name: str) -> None:
    repo, gguf = GENERATORS[name]
    dest = ROOT / name
    dest.mkdir(parents=True, exist_ok=True)
    if not gguf:
        snapshot_download(repo, local_dir=dest, allow_patterns=SAFETENSORS,
                          ignore_patterns=["consolidated*", "original/*"], max_workers=4)
        return
    # One large file: curl resumes (-C -), drops a connection slower than 100 kB/s for 60 s, and is retried.
    # (The hub client's Xet transfer can hang without timing out.) Checked against the hub's SHA-256.
    info = HfApi().model_info(repo, files_metadata=True)
    meta = next(s for s in info.siblings if s.rfilename == gguf)
    want, size = meta.lfs.sha256, meta.size
    out = dest / gguf
    if out.exists() and out.stat().st_size == size and _sha256(out) == want:
        print(f"{name}: already complete", flush=True)
        return
    url = f"https://huggingface.co/{repo}/resolve/main/{gguf}"
    for attempt in range(1, 61):
        t = time.time()
        subprocess.run(["curl", "-sL", "-C", "-", "--speed-limit", "100000", "--speed-time", "60",
                        "--connect-timeout", "30", "-o", str(out), url], check=False)
        got = out.stat().st_size if out.exists() else 0
        print(f"{name}: attempt {attempt}: {got / 1e9:.2f} / {size / 1e9:.2f} GB ({time.time() - t:.0f}s)", flush=True)
        if got >= size:
            break
        time.sleep(5)
    if _sha256(out) != want:
        out.unlink()
        raise SystemExit(f"{name}: SHA-256 mismatch; file deleted")
    print(f"{name}: done, SHA-256 verified", flush=True)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 24), b""):
            h.update(block)
    return h.hexdigest()


if __name__ == "__main__":
    for n in sys.argv[1:] or list(GENERATORS):
        fetch(n)
    print("ALL DONE", flush=True)
