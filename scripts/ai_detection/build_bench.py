"""Build bench_v1: the known-origin benchmark for the new classifier (step 1 of the plan; never used for training).

    python scripts/ai_detection/build_bench.py
    python -u scripts/ai_detection/run_eval.py --dev data/ai_detection/devsets/bench_v1.jsonl --systems stylometry,fakespot

Human side
  pmc         every scored chunk of every PMC *test* paper (from pmc_sections_v2), so section and paper bands can be
              rebuilt; non-native authors are flagged.
  raid-human  RAID arXiv abstracts from the benchmark fifth of RAID source papers (no attack).
AI side (one passage per row)
  gen         test-split generations from data/ai_detection/gen/test/*.jsonl. ``held_out`` marks models never used
              for training (HELD_OUT), so recall on seen and unseen generators can be compared.
  raid        GPT-4, ChatGPT and Mistral-chat abstracts from the benchmark fifth, plain and with the paraphrase and
              synonym attacks.
  frontier    text you make yourself in the free ChatGPT / Claude / Gemini web apps, saved as
              data/ai_detection/devsets/frontier/<provider>/*.txt (one passage per file). Test only, never training.
  probe       data/ai_detection/devsets/probes/*.txt (out of scope, kept as reference cases).

The stage 6 PDFs are benchmarked separately through the real PDF path (run_stage6.py e2e).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.services.ai_detection.textutils import word_count  # noqa: E402
from generate_ai_set import is_degenerate, tidy  # noqa: E402

AI = PROJECT_ROOT / "data" / "ai_detection"
HELD_OUT = {"Mistral-7B-Instruct-v0.3", "Yi-1.5-9B-Chat"}  # generated for the benchmark only
RAID_MODELS = ("gpt4", "chatgpt", "mistral-chat")  # mistral rows are also kept out of training (held-out family)
RAID_ATTACKS = ("none", "paraphrase", "synonym")
RAID_PER_CELL = 120
MIN_WORDS = 60


def raid_split(source_id: str) -> str:
    """One fifth of RAID source papers is benchmark-only; training uses the rest. Shared with the training builder."""
    return "bench" if int(hashlib.sha1(source_id.encode()).hexdigest(), 16) % 5 == 0 else "train"


def human_rows() -> list[dict]:
    rows = []
    for line in (AI / "devsets" / "pmc_sections_v2.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["split"] == "test":
            rows.append({**r, "id": f"bench:{r['id']}", "source": "pmc"})
    return rows


def gen_rows() -> list[dict]:
    rows = []
    for path in sorted((AI / "gen" / "test").glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                g = json.loads(line)
            except json.JSONDecodeError:
                continue
            text = tidy(g["text"])
            if word_count(text) < MIN_WORDS or is_degenerate(text):
                continue
            rows.append({
                "id": f"bench:gen:{g['model']}:{g['id']}", "source": "gen", "label": 1, "generator": g["model"],
                "held_out": g["model"] in HELD_OUT, "task": g["task"], "group": g["paper"], "paper": g["paper"],
                "section_type": g["section_type"], "discipline": g["discipline"], "non_native": g["non_native"],
                "split": "test", "words": word_count(text), "text": text,
            })
    return rows


def raid_rows() -> list[dict]:
    import pandas as pd  # pyarrow lives in .venv-train

    d = pd.read_parquet(AI / "datasets" / "raid" / "abstracts.parquet",
                        columns=["id", "source_id", "model", "attack", "generation"])
    d = d[d["source_id"].map(raid_split) == "bench"]
    rows = []
    cells = [("human", "none")] + [(m, a) for m in RAID_MODELS for a in RAID_ATTACKS]
    for model, attack in cells:
        sub = d[(d["model"] == model) & (d["attack"] == attack)]
        sub = sub.sample(n=min(RAID_PER_CELL, len(sub)), random_state=1)
        for r in sub.itertuples():
            text = " ".join(r.generation.split())
            if word_count(text) < MIN_WORDS:
                continue
            rows.append({
                "id": f"bench:raid:{r.id}", "source": "raid", "label": int(model != "human"),
                "generator": "human" if model == "human" else f"raid-{model}", "attack": attack,
                "held_out": model.startswith("mistral"), "group": r.source_id, "section_type": "abstract",
                "split": "test", "words": word_count(text), "text": text,
            })
    return rows


def file_rows(folder: Path, source: str) -> list[dict]:
    """Frontier passages are <provider>/<NN>.txt answering prompt NN of PROMPTS.md (index in prompts.jsonl)."""
    index = {}
    if (folder / "prompts.jsonl").exists():
        for line in (folder / "prompts.jsonl").read_text(encoding="utf-8").splitlines():
            m = json.loads(line)
            index[m["n"]] = m
    rows = []
    for path in sorted(folder.rglob("*.txt")):
        if path.name == "models.txt":
            continue
        text = path.read_text(encoding="utf-8").strip()
        if word_count(text) < MIN_WORDS:
            continue
        meta = index.get(path.stem, {})
        gen = path.parent.name if source == "frontier" else "probe"
        rows.append({
            "id": f"bench:{source}:{path.relative_to(folder).as_posix()}", "source": source, "label": 1,
            "generator": f"{source}-{gen}" if source == "frontier" else path.stem, "held_out": True,
            "task": meta.get("task"), "section_type": meta.get("section_type"),
            "group": meta.get("paper", path.stem), "paper": meta.get("paper"),
            "split": "test", "words": word_count(text), "text": text,
        })
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=AI / "devsets" / "bench_v1.jsonl")
    ap.add_argument("--no-raid", action="store_true", help="Skip RAID (needs pandas + pyarrow)")
    args = ap.parse_args()

    rows = human_rows() + gen_rows()
    if not args.no_raid:
        rows += raid_rows()
    rows += file_rows(AI / "devsets" / "frontier", "frontier") + file_rows(AI / "devsets" / "probes", "probe")
    random.Random(0).shuffle(rows)
    with args.out.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"{len(rows)} rows -> {args.out}")
    print("by source/label:", dict(Counter((r["source"], r["label"]) for r in rows)))
    print("AI by generator:", dict(sorted(Counter(r["generator"] for r in rows if r["label"] == 1).items())))
    print("human test papers:", len({r["paper"] for r in rows if r["source"] == "pmc"}))


if __name__ == "__main__":
    main()
