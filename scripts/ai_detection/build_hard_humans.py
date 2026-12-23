"""Human passages that a trained detector wrongly scores as AI, added to its training set (detector v3, run R4).

    .venv-train/Scripts/python scripts/ai_detection/build_hard_humans.py pool
    AI_DEVICE=cuda .venv-train/Scripts/python scripts/ai_detection/run_eval.py \\
        --dev data/ai_detection/train/hard_pool.jsonl --systems sci-r3 --batch 16 --no-report
    .venv-train/Scripts/python scripts/ai_detection/build_hard_humans.py add --system sci-r3     # -> train/v3_general_hard

pool  human passages that no training set uses: 2019-21 arXiv papers (SnapJudge, slop; their train splits) and the
      biomedical papers set aside for training (the "fit" split). A detector rarely misjudges text it was trained on, so
      its mistakes have to be looked for in text it has not seen.
add   the TOP share of each source with the highest AI scores, at most PER_PAPER from one paper. The validation
      passages stay the same, so that the training runs can be compared.

Never included: papers of the final test, of the development and calibration sets, or of the validation set; any passage
that shares half or more of its 8-word runs with a test or development passage.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_train_set_v2 as v2  # noqa: E402
from build_exam_v3 import DEV, EXAM, papers_used, read, runs  # noqa: E402
from build_train_set import MIN_WORDS, PROBE_GATE, is_val, pmc_human, probe  # noqa: E402
from build_train_set_v3 import shares_text, text_key  # noqa: E402

from backend.services.ai_detection.textutils import word_count  # noqa: E402

TRAIN = v2.AI / "train"
POOL = TRAIN / "hard_pool.jsonl"
BASE = "v3_general"
TESTS = (EXAM, EXAM.with_name("exam_v3_pmc.jsonl"), DEV / "arxiv_v1.jsonl", DEV / "arxiv_calib_v1.jsonl",
         DEV / "eval_v3.jsonl", DEV / "bench_v1.jsonl")
TOP = 0.10
PER_PAPER = 3


def candidates(reserved: set[str]) -> list[dict]:
    rows = [{**r, "id": r["id"].replace("train:", "hard:pmc:", 1)} for r in pmc_human()]
    for r in v2.table(v2.RAW / "snapjudge" / "train.parquet"):
        if r["label"] == 0 and r["register"] != "proof" and v2.arxiv_key(r["arxiv_id"]) not in reserved:
            rows.append(v2.row("snapjudge", r["id"], 0, "human", "", v2.arxiv_key(r["arxiv_id"]), "body", r["text"]))
    for r in v2.table(v2.RAW / "slop" / "train.parquet"):
        if (r["dataset_id"] == "arxiv" and r["sample_id"].split("#")[1] == "human"
                and v2.arxiv_key(r["doc_id"]) not in reserved):
            rows.append(v2.row("slop", r["sample_id"], 0, "human", "", v2.arxiv_key(r["doc_id"]), "abstract", r["text"]))
    return rows


def pool() -> None:
    reserved = v2.reserved_papers() | papers_used()
    seen = {text_key(r["text"]) for n in ("train", "val") for r in read(TRAIN / BASE / f"{n}.jsonl")}
    tested: set[int] = set()
    test_papers: set[str] = set()
    for path in TESTS:
        for r in read(path):
            tested |= runs(r["text"])
            test_papers |= {str(r.get("paper") or ""), str(r.get("group") or "")}
    rows = candidates(reserved)
    random.Random(12).shuffle(rows)
    keep = []
    for r in rows:
        k = text_key(r["text"])
        if (k in seen or is_val(r["group"]) or r["group"] in test_papers or word_count(r["text"]) < MIN_WORDS
                or shares_text(r, tested)):
            continue
        seen.add(k)
        keep.append(r)
    assert len({r["id"] for r in keep}) == len(keep)
    POOL.write_text("".join(json.dumps(r) + "\n" for r in keep), encoding="utf-8")
    print(f"{len(keep)} of {len(rows)} human passages are unused -> {POOL}")
    print(dict(Counter(r["source"] for r in keep)), "papers", len({r["group"] for r in keep}))


def add(system: str) -> None:
    score = {r["id"]: r["score"] for r in read(v2.AI / "eval" / POOL.stem / f"{system}.jsonl")}
    rows = read(POOL)
    missing = sum(score.get(r["id"]) is None for r in rows)
    if missing > len(rows) * 0.01:
        raise SystemExit(f"{missing} of {len(rows)} pool passages have no score by {system}: run run_eval.py first")
    by_source = defaultdict(list)
    for r in rows:
        if score.get(r["id"]) is not None:
            by_source[r["source"]].append(r)
    hard = []
    for source, part in sorted(by_source.items()):
        part.sort(key=lambda r: -score[r["id"]])
        per_paper: Counter = Counter()
        picked = []
        for r in part[: round(len(part) * TOP)]:
            per_paper[r["group"]] += 1
            if per_paper[r["group"]] <= PER_PAPER:
                picked.append(r)
        hard += picked
        print(f"{source}: {len(picked)} of {len(part)}; lowest score taken {score[picked[-1]['id']]:.3f}, "
              f"median of all {score[part[len(part) // 2]['id']]:.3f}")
    train, val = (read(TRAIN / BASE / f"{n}.jsonl") for n in ("train", "val"))
    assert not {r["id"] for r in hard} & {r["id"] for r in train + val}
    train += [{**r, "weight": 1.0} for r in hard]
    random.Random(13).shuffle(train)
    out = TRAIN / f"{BASE}_hard"
    out.mkdir(exist_ok=True)
    for name, part in (("train", train), ("val", val)):
        (out / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in part), encoding="utf-8")
    print(f"train {len(train)} (hard human passages {len(hard)})  val {len(val)}  -> {out}")
    auc, report = probe(train, val)
    (out / "probe.txt").write_text(report + "\n", encoding="utf-8")
    print(report)
    print("PROBE PASSED" if auc <= PROBE_GATE else "PROBE FAILED: surface cues separate the classes; fix the data first")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("part", choices=["pool", "add"])
    ap.add_argument("--system", default="sci-r3", help="The detector whose mistakes are added")
    args = ap.parse_args()
    pool() if args.part == "pool" else add(args.system)


if __name__ == "__main__":
    main()
