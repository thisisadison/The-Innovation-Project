"""Every scored chunk of every PMC baseline paper, for section- and paper-level calibration.

    python scripts/ai_detection/build_section_set.py
    python -u scripts/ai_detection/run_eval.py --dev data/ai_detection/devsets/pmc_sections_v1.jsonl \
        --systems stylometry,fakespot --batch 8 --no-report

The pipeline bands a *section* by the word-weighted mean of its chunk scores and an *article* by its highest section
band, so thresholds have to be set on whole sections of whole papers, not on single chunks (eval_v1 holds one random
chunk per section). Splits are the same as eval_v1 (by PMC id), so test papers stay unseen.

Chunks already scored in eval_v1 are copied into this set's score caches (matched by text), so they are not rescored.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_eval_set import DS, chunks_of, split_of  # noqa: E402

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.services.ai_detection.sections import SCORED_TYPES  # noqa: E402
from backend.services.ai_detection.textutils import word_count  # noqa: E402

PMC_PLAN = [("fit", 0.5), ("calib", 0.25), ("test", 0.25)]
SEED_SYSTEMS = ("stylometry", "fakespot")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path,
                    default=PROJECT_ROOT / "data" / "ai_detection" / "devsets" / "pmc_sections_v1.jsonl")
    ap.add_argument("--seed-from", type=Path,
                    default=PROJECT_ROOT / "data" / "ai_detection" / "devsets" / "eval_v1.jsonl")
    args = ap.parse_args()

    rows: list[dict] = []
    for line in (DS / "pmc_baseline" / "papers.jsonl").read_text(encoding="utf-8").splitlines():
        p = json.loads(line)
        split = split_of(p["pmcid"], PMC_PLAN)
        for si, sec in enumerate(p["sections"]):
            if sec["type"] not in SCORED_TYPES:
                continue
            for ci, text in enumerate(chunks_of(sec["text"])):
                rows.append({
                    "id": f"sec:{p['pmcid']}:{si}:{ci}", "source": "pmc", "label": 0, "generator": "human",
                    "group": p["pmcid"], "paper": p["pmcid"], "section_key": f"{p['pmcid']}:{si}",
                    "section_type": sec["type"], "split": split, "discipline": p["discipline"],
                    "non_native": p["non_native"], "words": word_count(text), "text": text,
                })
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{len(rows)} chunks, {len({r['section_key'] for r in rows})} sections, "
          f"{len({r['paper'] for r in rows})} papers -> {args.out}")
    print(Counter(r["split"] for r in rows))

    # Reuse eval_v1 scores for identical chunk texts.
    by_text: dict[str, list[str]] = {}
    for r in rows:
        by_text.setdefault(r["text"], []).append(r["id"])
    old_ids: dict[str, str] = {}
    for line in args.seed_from.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["source"] == "pmc" and r["text"] in by_text:
            old_ids[r["id"]] = r["text"]
    src_dir = PROJECT_ROOT / "data" / "ai_detection" / "eval" / args.seed_from.stem
    dst_dir = PROJECT_ROOT / "data" / "ai_detection" / "eval" / args.out.stem
    dst_dir.mkdir(parents=True, exist_ok=True)
    for system in SEED_SYSTEMS:
        src, dst = src_dir / f"{system}.jsonl", dst_dir / f"{system}.jsonl"
        if not src.exists() or dst.exists():
            continue
        n = 0
        with dst.open("w", encoding="utf-8") as fh:
            for line in src.read_text(encoding="utf-8").splitlines():
                c = json.loads(line)
                text = old_ids.get(c["id"])
                if text is None:
                    continue
                for new_id in by_text[text]:
                    fh.write(json.dumps(c | {"id": new_id}) + "\n")
                    n += 1
        print(f"seeded {n} {system} scores from {src}")


if __name__ == "__main__":
    main()
