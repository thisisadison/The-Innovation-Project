"""Training sets for detector v3: v2's, plus more text from the AI models v2 misses. Run build_exam_v3.py first.

    .venv-train/Scripts/python scripts/ai_detection/build_train_set_v3.py                      # -> train/v3
    .venv-train/Scripts/python scripts/ai_detection/build_train_set_v3.py --general            # -> train/v3_general
    .venv-train/Scripts/python scripts/ai_detection/build_train_set_v3.py --without "GPT-5.1"  # -> train/v3_without_gpt-5.1

What is added to train/v2 (which stays as it is on disk):
  * Claude Sonnet, held out of v2, except the 200 passages kept for the final test;
  * more written and polished text by Llama 3.3, Llama 4 Scout and gpt-oss-120b, and the rest of what GPT-6 luna polished;
  * human text of the same source, section type and length, in v2's proportion for that kind of text (balance);
  * --general: text on other subjects (news, blogs, forums, books; slop-detect) by models with almost no research text left,
    with as much human text from the same subjects. At most GENERAL_SHARE of all rows, and never in validation, so that
    the training runs are compared on the same validation passages.

Every row gets a "weight": WEAK_WEIGHT for text by the models v2 misses most, 1 otherwise. train_classifier.py uses it only with
--row-weights.

Never included: papers of the final test (build_exam_v3.papers_used) or of the older test sets; AI-translated human text; any
passage that shares half or more of its 8-word runs with a test passage.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_train_set_v2 as v2  # noqa: E402
from build_exam_v3 import DEV, EXAM, papers_used, read, runs  # noqa: E402
from build_train_set import MIN_WORDS, PROBE_GATE, is_val, probe  # noqa: E402

from backend.services.ai_detection.textutils import word_count  # noqa: E402

AI = v2.AI
ADD = {  # (source, model, task): at most this many extra passages
    ("snapjudge", "Claude Sonnet 5", "generate"): 10**9,
    ("slop", "claude-sonnet-5-5", "mirror"): 10**9,
    ("slop", "claude-sonnet-5-5", "rewrite"): 10**9,
    ("snapjudge", "Llama-4-Scout", "generate"): 1000,
    ("snapjudge", "Llama-4-Scout", "polish"): 400,
    ("snapjudge", "Llama-3.3-70B", "generate"): 1000,
    ("snapjudge", "Llama-3.3-70B", "polish"): 400,
    ("snapjudge", "gpt-oss-120b", "generate"): 600,
    ("snapjudge", "gpt-oss-120b", "polish"): 400,
    ("slop", "gpt-6-luna", "rewrite"): 10**9,
}
WEAK = [  # (model, task or "" for any) that count WEAK_WEIGHT times with --row-weights
    ("sonnet", ""), ("opus", ""), ("gpt-5.1", ""), ("gpt-5.6", ""), ("astra", ""), ("gpt-6.1", "rewrite"),
    ("gpt-6-luna", "rewrite"), ("llama-4", ""), ("llama-3.3", ""), ("haiku-5-5", "rewrite"), ("deepseek-flash", "rewrite"),
]
WEAK_WEIGHT = 2.0
GENERAL = {"claude-opus-5-5": 10**9, "claude-sonnet-5-5": 10**9, "gpt-6.1-sol": 10**9, "gpt-6.1-terra": 1000,
           "gpt-5-mini": 600, "gpt-6-luna": 600, "claude-haiku-5-5": 900, "deepseek-flash": 900}  # the last three: polished only
GENERAL_POLISHED_ONLY = ("gpt-6-luna", "claude-haiku-5-5", "deepseek-flash")
GENERAL_MIN_WORDS = 100
GENERAL_SHARE = 0.15


def weight(row: dict) -> float:
    g = row["generator"].lower()
    weak = row["label"] == 1 and any(m in g and task in ("", row.get("task")) for m, task in WEAK)
    return WEAK_WEIGHT if weak else 1.0


def text_key(text: str) -> str:
    return re.sub(r"\W+", "", text.lower())[:300]


def cell(r: dict) -> tuple:
    return r["source"], r["section_type"], min(word_count(r["text"]) // 60, 5)


def research(rng: random.Random, reserved: set[str]) -> tuple[list[dict], list[dict]]:
    """All usable (AI, human) rows of the two sources, without v2's caps; the caller takes what it needs."""
    v2.HELD_OUT_V2, v2.SNAP_OPEN_CAP, v2.SNAP_POLISH_CAP, v2.SLOP_CAP_DEFAULT = (), 10**9, 10**9, 10**9
    v2.SLOP_CAP = {}
    wanted = {m for _, m, _ in ADD}
    everything = v2.table

    def only_wanted(path: Path) -> list[dict]:  # comparing polished text with its original is slow: skip other models
        return [r for r in everything(path) if r["label"] == 0 or r["model"] in wanted or not r["model"]]

    v2.table = only_wanted
    try:
        rows = v2.snapjudge(reserved, rng) + v2.slop(reserved, rng)
    finally:
        v2.table = everything
    return [r for r in rows if r["label"] == 1], [r for r in rows if r["label"] == 0]


def general(rng: random.Random, room: int, bad: set[int]) -> list[dict]:
    ai, human = defaultdict(list), defaultdict(list)
    for r in v2.table(v2.RAW / "slop" / "train.parquet"):
        kind = r["sample_id"].split("#")[1]
        if r["dataset_id"] == "arxiv" or kind == "pivot" or len(r["text"].split()) < GENERAL_MIN_WORDS:
            continue
        row = v2.row("general", r["sample_id"], int(kind != "human"), r["model"] or "human", "" if kind == "human" else kind,
                     f"general:{r['doc_id']}", r["dataset_id"], r["text"])
        if kind == "human":
            human[cell(row)].append(row)
        elif r["model"] in GENERAL and (kind == "rewrite" or r["model"] not in GENERAL_POLISHED_ONLY) and (
                kind == "mirror" or r["words_changed"] >= v2.MIN_CHANGED):
            ai[r["model"]].append(row)
    picked = [r for m, part in ai.items() for r in (part if len(part) <= GENERAL[m] else rng.sample(part, GENERAL[m]))]
    if len(picked) > room // 2:
        picked = rng.sample(picked, room // 2)
    out = list(picked)
    for c, n in Counter(cell(r) for r in picked).items():
        out += human[c] if len(human[c]) <= n else rng.sample(human[c], n)
    return [r for r in out if not shares_text(r, bad)]


def shares_text(r: dict, bad: set[int]) -> bool:
    mine = runs(r["text"])
    return bool(mine) and len(mine & bad) / len(mine) >= 0.5


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--general", action="store_true", help="Add text on other subjects")
    ap.add_argument("--without", default="", help="Leave out this AI model (to test on a model the detector never saw)")
    args = ap.parse_args()
    out = AI / "train" / ("v3" + ("_general" if args.general else "")
                          + (f"_without_{args.without.lower().replace(' ', '-')}" if args.without else ""))
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(77)

    exam = papers_used()
    old = {n: read(AI / "train" / "v2" / f"{n}.jsonl") for n in ("train", "val")}
    n_old = sum(map(len, old.values()))
    base = [r for part in old.values() for r in part if v2.arxiv_key(r["group"]) not in exam]
    have_id, have_text = {r["id"] for r in base}, {text_key(r["text"]) for r in base}

    tested: set[int] = set()
    for path in (EXAM, DEV / "arxiv_v1.jsonl", DEV / "bench_v1.jsonl"):
        for r in read(path):
            tested |= runs(r["text"])

    def fresh(rows: list[dict]) -> list[dict]:
        keep = []
        for r in rows:
            k = text_key(r["text"])
            if (r["id"] in have_id or k in have_text or word_count(r["text"]) < MIN_WORDS or shares_text(r, tested)):
                continue
            have_text.add(k)
            keep.append(r)
        return keep

    ai, human = research(rng, v2.reserved_papers() | exam)
    rng.shuffle(ai)
    rng.shuffle(human)
    taken: Counter = Counter()
    new_ai = []
    for r in fresh(ai):
        key = (r["source"], r["generator"], r["task"])
        if taken[key] < ADD.get(key, 0):
            taken[key] += 1
            new_ai.append(r)
    # Human text to go with it: v2's human-to-AI ratio for the same source, section type and length.
    counts = Counter((cell(r), r["label"]) for r in base)
    pool = defaultdict(list)
    for r in fresh(human):
        pool[cell(r)].append(r)
    new_human, short = [], 0
    for c, n in Counter(cell(r) for r in new_ai).items():
        want = round(n * min(1.5, counts[(c, 0)] / max(counts[(c, 1)], 1)))
        new_human += pool[c][:want]
        short += max(0, want - len(pool[c]))
    rows = base + new_ai + new_human
    if args.general:
        rows += general(rng, int(len(rows) * GENERAL_SHARE / (1 - GENERAL_SHARE)), tested)
    if args.without:
        rows = [r for r in rows if r["generator"] != args.without]
    for r in rows:
        r["weight"] = weight(r)
    rng.shuffle(rows)
    train = [r for r in rows if not is_val(r["group"]) or r["source"] == "general"]
    val = [r for r in rows if is_val(r["group"]) and r["source"] != "general"]

    reserved = v2.reserved_papers() | exam
    assert not {v2.arxiv_key(r["group"]) for r in rows} & reserved, "a test paper is in training"
    added = [r["id"] for r in rows if r["id"] not in have_id]  # v2 itself reuses two ids for different LLMTrace texts
    assert len(set(added)) == len(added) and len(rows) - len(added) <= len(base), "the same passage twice"
    for name, part in (("train", train), ("val", val)):
        (out / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in part), encoding="utf-8")
    print(f"train {len(train)}  val {len(val)}  -> {out}")
    print(f"from v2: {len(base)} of {n_old} (the rest are from papers now in the final test); "
          f"new AI {len(new_ai)}, new human {len(new_human)}, human passages missing for the balance {short}")
    print("added:", {" | ".join(k): v for k, v in sorted(taken.items())})
    print("human, AI per source:", {s: tuple(sum(r["source"] == s and r["label"] == y for r in train) for y in (0, 1))
                                    for s in sorted({r["source"] for r in train})})
    print("rows that count double:", sum(r["weight"] > 1 for r in train))
    auc, report = probe(train, val)
    (out / "probe.txt").write_text(report + "\n", encoding="utf-8")
    print(report)
    print("PROBE PASSED" if auc <= PROBE_GATE else "PROBE FAILED: surface cues separate the classes; fix the data first")


if __name__ == "__main__":
    main()
