"""Training set v2: v1 plus arXiv text from current commercial models, so that it covers general research papers.

    .venv-train/Scripts/python scripts/ai_detection/build_train_set_v2.py
    .venv-train/Scripts/python -u scripts/ai_detection/train_classifier.py --data data/ai_detection/train/v2 \\
        --base models/base/ModernBERT-base --out models/ai-detector-sci-v2-modernbert

Why: v1 is PMC papers (two thirds life sciences) and open models only; the v1 encoder misses most Claude and GPT-5 text.

Sources, downloaded to data/ai_detection/raw_v2/ (only their own *train* splits are used here):
  snapjudge  Benson555/SnapJudge, CC BY-NC-SA 4.0 (non-commercial use only). Prose paragraphs of 2019-21 arXiv papers,
             re-written in context or polished by 23 models; text extracted from PDFs. Maths proofs are left out. One
             copy per passage (most appear in two page layouts).
  slop       VoightKampffLabs/slop-detect-dataset-v6, CC BY 4.0 (arXiv part). 2020-21 abstracts, written from a summary
             ("mirror") or reworded ("rewrite"). Round-trip translations are left out: human ideas, part-AI wording.
  llmtrace   iitolstykh/LLMTrace_classification, Apache 2.0. English paper abstracts by o3, GPT-4.1 and Gemini 2.5.

Rules
  * An edited human text counts as AI only if about 30% or more of its words changed (MIN_CHANGED).
  * HELD_OUT_V2 (the Claude Sonnet models) never appear: they show whether the detector learned Claude in general.
  * Papers in the SnapJudge and slop test/validation splits are excluded from every arXiv source.
  * Balance and shortcut probe as in build_train_set.py, with each source its own family.
"""

from __future__ import annotations

import difflib
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_train_set import MIN_WORDS, PROBE_GATE, balance, is_val, probe  # noqa: E402

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.services.ai_detection.textutils import normalize_whitespace, word_count  # noqa: E402

AI = PROJECT_ROOT / "data" / "ai_detection"
RAW = AI / "raw_v2"
OUT = AI / "train" / "v2"
HELD_OUT_V2 = ("sonnet",)
MIN_CHANGED = 0.30
COMMERCIAL = ("claude", "gpt-4", "gpt-5", "gpt-6", "o4", "o3", "gemini")
SNAP_OPEN_CAP = 250        # per open model and kind: v1 already covers open models well
SNAP_POLISH_CAP = 2500     # per commercial model
SLOP_CAP = {"Qwen/Qwen3.8-27B": 500, "google/gemma-4-31B-it": 300, "google/gemma-4-26B-A4B-it": 300,
            "gpt-4o-mini": 200, "google/gemini-2.5-flash-lite": 200}
SLOP_CAP_DEFAULT = 1500    # per model and kind
LLMTRACE_CAP = {"o3-2025-04-16": 900, "gpt-4.1-2025-04-14": 300, "gemini-2.5-flash": 300}


def held_out(model: str) -> bool:
    return any(h in model.lower() for h in HELD_OUT_V2)


def changed(original: str, edited: str) -> float:
    return 1 - difflib.SequenceMatcher(None, original.split(), edited.split(), autojunk=False).ratio()


def arxiv_key(paper: str) -> str:
    return "arxiv:" + re.sub(r"v\d+$", "", paper.removeprefix("arxiv:"))


def table(path: Path) -> list[dict]:
    import pyarrow.parquet as pq

    return pq.ParquetFile(path).read().to_pylist()


def reserved_papers() -> set[str]:
    """arXiv papers kept for testing."""
    import pyarrow.parquet as pq

    out = set()
    for split in ("validation", "test"):
        out |= {arxiv_key(x) for x in pq.read_table(RAW / "snapjudge" / f"{split}.parquet",
                                                    columns=["arxiv_id"])["arxiv_id"].to_pylist()}
        t = pq.read_table(RAW / "slop" / f"{split}.parquet", columns=["doc_id", "dataset_id"]).to_pylist()
        out |= {arxiv_key(r["doc_id"]) for r in t if r["dataset_id"] == "arxiv"}
    return out


def row(source: str, rid: str, label: int, model: str, task: str, paper: str, section: str, text: str) -> dict:
    return {"id": f"train2:{source}:{rid}", "label": label, "source": source, "generator": model, "task": task,
            "group": paper, "section_type": section, "text": normalize_whitespace(text)}


def capped(rows: list[dict], cap, rng: random.Random) -> list[dict]:
    """At most cap(model, task) rows per (model, task)."""
    cells = defaultdict(list)
    for r in rows:
        cells[(r["generator"], r["task"])].append(r)
    out = []
    for (model, task), part in cells.items():
        n = cap(model, task)
        out += part if len(part) <= n else rng.sample(part, n)
    return out


def snapjudge(reserved: set[str], rng: random.Random) -> list[dict]:
    copies = defaultdict(list)
    for r in table(RAW / "snapjudge" / "train.parquet"):
        if r["register"] != "proof" and arxiv_key(r["arxiv_id"]) not in reserved:
            copies[(r["arxiv_id"], r["label"], r["model"])].append(r)
    rows = [rng.choice(v) for v in copies.values()]
    originals = defaultdict(list)
    for r in rows:
        if r["label"] == 0:
            originals[r["arxiv_id"]].append(r["text"])
    human, ai = [], []
    for r in rows:
        paper = arxiv_key(r["arxiv_id"])
        if r["label"] == 0:
            human.append(row("snapjudge", r["id"], 0, "human", "", paper, "body", r["text"]))
        elif not held_out(r["model"]):
            ai.append(row("snapjudge", r["id"], 1, r["model"], "polish" if r["label"] == 1 else "generate", paper,
                          "body", r["text"]))
            ai[-1]["_raw"] = (r["arxiv_id"], r["text"])

    def cap(model: str, task: str) -> int:
        if any(model.lower().startswith(c) for c in COMMERCIAL):
            return SNAP_POLISH_CAP if task == "polish" else 10**9
        return SNAP_OPEN_CAP

    out = []
    for r in capped(ai, cap, rng):
        pid, raw = r.pop("_raw")
        if r["task"] == "polish":
            if not originals[pid] or min(changed(o, raw) for o in originals[pid]) < MIN_CHANGED:
                continue
        out.append(r)
    return human + out


def slop(reserved: set[str], rng: random.Random) -> list[dict]:
    human, ai = [], []
    for r in table(RAW / "slop" / "train.parquet"):
        if r["dataset_id"] != "arxiv" or arxiv_key(r["doc_id"]) in reserved:
            continue
        kind = r["sample_id"].split("#")[1]
        paper = arxiv_key(r["doc_id"])
        if kind == "human":
            human.append(row("slop", r["sample_id"], 0, "human", "", paper, "abstract", r["text"]))
        elif held_out(r["model"]) or kind == "pivot" or (kind == "rewrite" and r["words_changed"] < MIN_CHANGED):
            continue
        else:
            ai.append(row("slop", r["sample_id"], 1, r["model"], kind, paper, "abstract", r["text"]))
    return human + capped(ai, lambda m, t: SLOP_CAP.get(m, SLOP_CAP_DEFAULT), rng)


def llmtrace(rng: random.Random) -> list[dict]:
    human, ai = [], []
    for line in (RAW / "llmtrace_abstracts_en.jsonl").read_text(encoding="utf-8").split("\n"):  # not splitlines(): U+2028
        if not line:
            continue
        r = json.loads(line)
        if r["_split"] != "train.jsonl":
            continue
        rid = f"{r['topic_id']}:{r['model']}:{r['prompt_type']}"
        if r["label"] == "human":
            human.append(row("llmtrace", rid, 0, "human", "", f"llmtrace:{r['topic_id']}", "abstract", r["text"]))
        elif r["model"] in LLMTRACE_CAP and r["prompt_type"] != "delete":  # "delete" = a summary, not an abstract
            ai.append(row("llmtrace", rid, 1, r["model"], "abstract", f"llmtrace:{r['topic_id']}", "abstract", r["text"]))
    return human + capped(ai, lambda m, t: LLMTRACE_CAP[m], rng)


def balance_by_source(rows: list[dict]) -> list[dict]:
    out = []
    for source in sorted({r["source"] for r in rows}):
        out += balance([r for r in rows if r["source"] == source])
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = random.Random(21)
    reserved = reserved_papers()
    new = snapjudge(reserved, rng) + slop(reserved, rng) + llmtrace(rng)
    seen, rows = set(), []
    for r in new:  # exact repeats across the sources
        key = re.sub(r"\W+", "", r["text"].lower())[:300]
        if word_count(r["text"]) >= MIN_WORDS and key not in seen:
            seen.add(key)
            rows.append(r)
    new = balance_by_source(rows)
    v1 = [json.loads(x) for n in ("train", "val")
          for x in (AI / "train" / "v1" / f"{n}.jsonl").read_text(encoding="utf-8").splitlines()]
    rows = v1 + new
    rng.shuffle(rows)
    train = [r for r in rows if not is_val(r["group"])]
    val = [r for r in rows if is_val(r["group"])]
    assert not {r["group"] for r in train} & reserved, "a test paper is in training"
    for name, part in (("train", train), ("val", val)):
        with (OUT / f"{name}.jsonl").open("w", encoding="utf-8") as fh:
            for r in part:
                fh.write(json.dumps(r) + "\n")
    print(f"train {len(train)}  val {len(val)}  -> {OUT}")
    print("by source (human, AI):", {s: tuple(sum(1 for r in train if r["source"] == s and r["label"] == y) for y in (0, 1))
                                     for s in sorted({r["source"] for r in train})})
    for s in ("snapjudge", "slop", "llmtrace"):
        print(s, Counter((r["generator"], r["task"]) for r in train if r["source"] == s and r["label"] == 1).most_common())
    auc, report = probe(train, val)
    (OUT / "probe.txt").write_text(report + "\n", encoding="utf-8")
    print(report)
    print("PROBE PASSED" if auc <= PROBE_GATE else "PROBE FAILED: surface cues separate the classes; fix the data first")


if __name__ == "__main__":
    main()
