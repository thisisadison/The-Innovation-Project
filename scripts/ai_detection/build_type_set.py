"""Training set for the second model: was AI text written from scratch, or is it human text polished by AI?

    .venv-train/Scripts/python scripts/ai_detection/build_type_set.py
    .venv-train/Scripts/python -u scripts/ai_detection/train_classifier.py --data data/ai_detection/train/type_v1 \\
        --base models/base/ModernBERT-base --out models/ai-type-sci-v1-modernbert --labels polished,written --select auroc

Rows are the AI rows of train/v2 (so its licences, held-out models and excluded test papers carry over):
  written  (1)  slop "mirror", SnapJudge "generate", our "generate", LLMTrace abstracts
  polished (0)  slop "rewrite", SnapJudge "polish", our "polish" and "humanise" (human text reworded by AI)
Left out: our "continue" (starts from human text but is new writing) and RAID (no polished counterpart).

Within each (source, section type, AI model, has a figure/table reference) cell the larger class is cut to 1.5x the
smaller, so neither the dataset nor the model that wrote a passage gives the answer away. Figure references are in the
cell because polished text keeps the original's (90% of our polished Results passages had one, 26% of the written). Same train/validation split by paper as v2, same shortcut
probe. LLMTrace has only written text, so its rows are balanced against nothing and capped at LLMTRACE_CAP.
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_train_set import _FIG, PROBE_GATE, probe  # noqa: E402

from backend.config import PROJECT_ROOT  # noqa: E402

TRAIN = PROJECT_ROOT / "data" / "ai_detection" / "train"
OUT = TRAIN / "type_v1"
WRITTEN = {("slop", "mirror"), ("snapjudge", "generate"), ("gen", "generate"), ("llmtrace", "abstract")}
POLISHED = {("slop", "rewrite"), ("snapjudge", "polish"), ("gen", "polish"), ("gen", "humanise")}
LLMTRACE_CAP = 300
RATIO = 1.5


def rows_of(name: str) -> list[dict]:
    out = []
    for line in (TRAIN / "v2" / f"{name}.jsonl").read_text(encoding="utf-8").split("\n"):
        if not line:
            continue
        r = json.loads(line)
        kind = (r["source"], r.get("task"))
        if r["label"] == 1 and (kind in WRITTEN or kind in POLISHED):
            out.append({**r, "label": int(kind in WRITTEN)})
    return out


def balance(rows: list[dict], rng: random.Random) -> list[dict]:
    cells: dict[tuple, list[list[dict]]] = defaultdict(lambda: [[], []])
    for r in rows:
        cells[(r["source"], r["section_type"], r["generator"], bool(_FIG.search(r["text"])))][r["label"]].append(r)
    out, single = [], []
    for (source, *_), (polished, written) in cells.items():
        if source == "llmtrace":
            single += written
            continue
        cap = int(RATIO * min(len(polished), len(written)))
        for part in (polished, written):
            out += part if len(part) <= cap else rng.sample(part, cap)
    return out + (single if len(single) <= LLMTRACE_CAP else rng.sample(single, LLMTRACE_CAP))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = random.Random(51)
    parts = {name: balance(rows_of(name), rng) for name in ("train", "val")}
    assert not {r["group"] for r in parts["train"]} & {r["group"] for r in parts["val"]}
    for name, rows in parts.items():
        rng.shuffle(rows)
        (OUT / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        print(name, len(rows), "polished/written:", tuple(sum(r["label"] == y for r in rows) for y in (0, 1)),
              dict(Counter((r["source"], r["task"]) for r in rows)))
    auc, report = probe(parts["train"], parts["val"])
    (OUT / "probe.txt").write_text(report + "\n", encoding="utf-8")
    print(report)
    print("PROBE PASSED" if auc <= PROBE_GATE else "PROBE FAILED: surface cues separate the classes; fix the data first")


if __name__ == "__main__":
    main()
