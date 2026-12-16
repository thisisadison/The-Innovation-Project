"""Calibration set for our own encoder: data/ai_detection/devsets/eval_v3.jsonl (same row format as eval_v2).

The encoder was trained on the *fit* papers (build_train_set.py), so it is over-confident on them and neither the
fusion nor the thresholds may use them. Here:
  fit   human: one chunk per section of the *calib* papers (eval_v2's calib rows)
        AI:    data/ai_detection/gen/calib/*.jsonl, passages written from those same calib papers
  test  eval_v2's test rows, plus the AI passages of bench_v1 (8 local models, 2 of them never trained on; RAID;
        ChatGPT / Claude)
No test paper, and no ChatGPT / Claude passage, is used to fit anything.

    .venv/Scripts/python scripts/ai_detection/build_calib_set.py
    .venv-train/Scripts/python scripts/ai_detection/run_eval.py --dev data/ai_detection/devsets/eval_v3.jsonl \\
        --systems stylometry,sci-v2 --no-report                                       (AI_DEVICE=cuda)
    .venv-train/Scripts/python scripts/ai_detection/run_eval.py --dev data/ai_detection/devsets/pmc_sections_v2.jsonl \\
        --systems sci-v2 --splits calib,test --no-report
    .venv/Scripts/python scripts/ai_detection/fit_calibration.py --encoder sci-v2 --dev .../eval_v3.jsonl \\
        --sections .../pmc_sections_v2.jsonl --cal-splits calib
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.services.ai_detection.textutils import word_count  # noqa: E402
from generate_ai_set import is_degenerate, tidy  # noqa: E402

AI = PROJECT_ROOT / "data" / "ai_detection"
MIN_WORDS = 60


def read(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def main() -> None:
    rows = []
    for r in read(AI / "devsets" / "eval_v2.jsonl"):
        if r["source"] == "pmc" and r["split"] == "calib":
            rows.append({**r, "split": "fit"})
        elif r["split"] == "test":
            rows.append(r)
    for path in sorted((AI / "gen" / "calib").glob("*.jsonl")):
        for r in read(path):
            text = tidy(r["text"])
            if word_count(text) < MIN_WORDS or is_degenerate(text):
                continue
            rows.append({"id": f"gen-calib:{r['model']}:{r['id']}", "source": "gen", "group": r["paper"], "split": "fit",
                         "label": 1, "generator": r["model"], "mode": r["task"], "section_type": r["section_type"],
                         "discipline": r["discipline"], "non_native": r["non_native"], "text": text,
                         "words": word_count(text), "bino": False})
    for r in read(AI / "devsets" / "bench_v1.jsonl"):
        if r["label"] == 1 and r["source"] in ("gen", "raid", "frontier"):
            rows.append({**r, "split": "test", "mode": r.get("task") or r.get("attack") or "",
                         "section_type": r.get("section_type") or "abstract", "bino": False})

    fit_papers = {r["group"] for r in rows if r["split"] == "fit"}
    test_papers = {r["group"] for r in rows if r["split"] == "test"}
    assert not fit_papers & test_papers, "a paper is in both splits"
    assert len({r["id"] for r in rows}) == len(rows), "duplicate ids"
    out = AI / "devsets" / "eval_v3.jsonl"
    with out.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{len(rows)} rows -> {out}")
    print(dict(Counter((r["source"], r["split"], r["label"]) for r in rows)))


if __name__ == "__main__":
    main()
