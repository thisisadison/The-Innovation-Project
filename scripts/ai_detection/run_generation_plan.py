"""Run every generation job for classifier v1 in order, one model at a time on the GPU (resumable: rerun to continue).

    .venv-train/Scripts/python -u scripts/ai_detection/run_generation_plan.py > data/ai_detection/gen/plan.log 2>&1

Caps are totals per model and split, so a rerun only does what is missing. Measured on the RTX 3070 Laptop GPU
(passages per second): Qwen3-8B 0.7, Phi-4-mini 0.8, granite 0.5, OLMo-2 0.4 (4 slots), Mistral 0.6, Yi 0.4,
gpt-oss-20b 0.09 and Qwen3-30B-A3B 0.09 (MoE experts partly in system RAM).

Order: the four small training models first, then the test split for all eight (benchmark), then the two large
models' training share (the benchmark and shortcut probe can run on the CPU meanwhile), then a calib share.
Mistral-7B and Yi-1.5-9B are held out: test split only.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "generate_ai_set.py"
SMALL = ["Qwen3-8B", "granite-3.3-8b-instruct", "Phi-4-mini-instruct", "OLMo-2-1124-7B-Instruct"]
LARGE = ["gpt-oss-20b", "Qwen3-30B-A3B-Instruct-2507"]
HELD_OUT = ["Mistral-7B-Instruct-v0.3", "Yi-1.5-9B-Chat"]

PLAN = (
    [(m, "fit", f"{k}/4", 5000) for k, m in enumerate(SMALL)]
    + [(m, "test", "0/1", 250) for m in SMALL + HELD_OUT + LARGE]
    + [(m, "fit", "0/1", 1000) for m in LARGE]
    + [(m, "calib", "0/1", 150) for m in SMALL]
)


def main() -> None:
    for model, split, shard, limit in PLAN:
        t = time.time()
        print(f"=== {model} {split} shard {shard} cap {limit}", flush=True)
        rc = subprocess.run([sys.executable, "-u", str(SCRIPT), "--model", model, "--split", split,
                             "--shard", shard, "--limit", str(limit)]).returncode
        print(f"=== {model} {split}: exit {rc} after {(time.time() - t) / 60:.0f} min", flush=True)
    print("PLAN DONE", flush=True)


if __name__ == "__main__":
    main()
