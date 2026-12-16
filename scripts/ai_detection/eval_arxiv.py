"""General-research test set (arXiv and other fields) and a like-for-like comparison of two detector versions.

    .venv-train/Scripts/python scripts/ai_detection/eval_arxiv.py build
    .venv-train/Scripts/python scripts/ai_detection/run_eval.py --dev data/ai_detection/devsets/arxiv_v1.jsonl \\
        --systems sci-v1,sci-v2 --no-report                                             (AI_DEVICE=cuda)
    .venv/Scripts/python scripts/ai_detection/eval_arxiv.py report --a sci-v1:pmc-20261215 --b sci-v2:pmc-20261216

Rows (none from a paper in train/v2, see build_train_set_v2.py):
  snapjudge  test split: arXiv paragraphs, human / written / polished by AI. Includes Claude Sonnet 5 (held out).
  slop       test + validation splits: arXiv abstracts with their field; mirrors, rewrites and round-trip translations.
  hape       HAP-E-2 academic passages (never used in training): Claude Haiku 4.5, GPT-5 mini, GPT-4o.
  llmtrace   test split: English paper abstracts.
Each passage is treated as a one-chunk section and judged with that version's own packaged cut-offs.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from backend.config import PROJECT_ROOT  # noqa: E402

AI = PROJECT_ROOT / "data" / "ai_detection"
RAW = AI / "raw_v2"
SET = AI / "devsets" / "arxiv_v1.jsonl"
CALIB = AI / "devsets" / "arxiv_calib_v1.jsonl"  # human paragraphs for fit_calibration.py --body-humans
MIN_WORDS = 80
PHYSICS = ("astro-ph", "cond-mat", "gr-qc", "hep", "nucl", "quant-ph", "physics", "nlin", "math-ph")
FIELDS = {"cs": "computer science", "math": "maths", "eess": "electrical engineering", "stat": "statistics",
          "q-bio": "quantitative biology", "q-fin": "economics/finance", "econ": "economics/finance"}


def field(domain: str) -> str:
    cat = domain.split("/")[-1].split(".")[0]
    return "physics/astronomy" if cat.startswith(PHYSICS) else FIELDS.get(cat, cat)


def build() -> None:
    from build_train_set_v2 import MIN_CHANGED, changed, table

    rng = random.Random(31)
    cells: dict[tuple, list[dict]] = defaultdict(list)

    def add(source: str, rid: str, kind: str, model: str, section: str, fld: str, paper: str, text: str) -> None:
        text = " ".join(text.split())
        if len(text.split()) >= MIN_WORDS:
            cells[(source, kind, model)].append({
                "id": f"{source}:{rid}", "source": source, "group": paper, "split": "test", "kind": kind,
                "label": 0 if kind in ("human", "translated") else 1, "generator": model, "mode": kind,
                "section_type": section, "discipline": fld, "non_native": None, "text": text,
                "words": len(text.split()), "bino": False})

    originals, seen = defaultdict(list), set()
    snap = [r for r in table(RAW / "snapjudge" / "test.parquet") if r["register"] != "proof"]
    for r in snap:
        if r["label"] == 0:
            originals[r["arxiv_id"]].append(r["text"])
    for r in snap:
        key = (r["arxiv_id"], r["label"], r["model"])
        if key in seen:
            continue
        seen.add(key)
        kind = ("human", "polished", "written")[r["label"]]
        if kind == "polished" and (not originals[r["arxiv_id"]] or
                                   min(changed(o, r["text"]) for o in originals[r["arxiv_id"]]) < MIN_CHANGED):
            continue
        add("snapjudge", r["id"], kind, r["model"], "body", "arXiv, mostly maths", r["arxiv_id"], r["text"])
    for split in ("validation", "test"):
        for r in table(RAW / "slop" / f"{split}.parquet"):
            if r["dataset_id"] != "arxiv":
                continue
            kind = {"human": "human", "mirror": "written", "rewrite": "polished", "pivot": "translated"}[
                r["sample_id"].split("#")[1]]
            if kind == "polished" and r["words_changed"] < MIN_CHANGED:
                continue
            add("slop", r["sample_id"], kind, r["model"] or "human", "abstract", field(r["domain"]), r["doc_id"],
                r["text"])
    for name in ("chunk_2", "claude-haiku-4-5-20251001", "gpt-5-mini-2025-08-07", "gpt-4o-2024-08-06"):
        for r in table(RAW / "hape" / f"{name}.parquet"):
            if str(r["doc_id"]).startswith("acad") and r["text"]:
                add("hape", str(r["doc_id"]), "human" if name == "chunk_2" else "written",
                    "human" if name == "chunk_2" else name, "body", "mixed academic", str(r["doc_id"]).split("@")[0],
                    " ".join(r["text"].split()[:380]))
    for line in (RAW / "llmtrace_abstracts_en.jsonl").read_text(encoding="utf-8").split("\n"):
        r = json.loads(line) if line else {"_split": ""}
        if r["_split"] == "test.jsonl" and r["prompt_type"] != "delete":
            human = r["label"] == "human"
            add("llmtrace", f"{r['topic_id']}:{r['model']}:{r['prompt_type']}", "human" if human else "written",
                "human" if human else r["model"], "abstract", "mixed abstracts", r["topic_id"], r["text"])

    rows, ids = [], set()
    for (_, kind, _), part in sorted(cells.items()):
        cap = 3200 if kind == "human" else 150 if kind == "translated" else 400
        for r in part if len(part) <= cap else rng.sample(part, cap):
            if r["id"] not in ids:
                ids.add(r["id"])
                rows.append(r)
    SET.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    print(f"{len(rows)} rows -> {SET}")
    for key, part in sorted(cells.items()):
        print("  ", key, len(part))


def build_calib() -> None:
    """Human SnapJudge paragraphs (test + validation splits), one per paper, from papers whose human text is neither in
    train/v2 nor in the test set above. For about half of them an AI version is in the test set; using only the others
    gives similar cut-offs (0.90 / 0.95 instead of 0.86 / 0.97)."""
    from build_train_set_v2 import arxiv_key, table

    read = lambda p: [json.loads(x) for x in p.read_text(encoding="utf-8").split("\n") if x]  # noqa: E731
    tested = {r["group"] for r in read(SET) if r["source"] == "snapjudge" and r["kind"] == "human"}
    train = {r["group"] for n in ("train", "val") for r in read(AI / "train" / "v2" / f"{n}.jsonl")}
    out: dict[str, dict] = {}
    for split in ("test", "validation"):
        for r in table(RAW / "snapjudge" / f"{split}.parquet"):
            text, paper = " ".join(r["text"].split()), arxiv_key(r["arxiv_id"])
            if (r["register"] == "proof" or r["label"] != 0 or r["arxiv_id"] in tested or paper in train
                    or paper in out or len(text.split()) < MIN_WORDS):
                continue
            out[paper] = {"id": f"arxivcal:{r['id']}", "source": "snapjudge", "group": r["arxiv_id"], "split": "calib",
                          "kind": "human", "label": 0, "generator": "human", "mode": "human", "section_type": "body",
                          "discipline": "arXiv, mostly maths", "non_native": None, "text": text,
                          "words": len(text.split()), "bino": False}
    CALIB.write_text("".join(json.dumps(r) + "\n" for r in out.values()), encoding="utf-8")
    print(f"{len(out)} human passages -> {CALIB}")


def flags(system: str, version: str) -> dict[str, dict[str, bool]]:
    """{row id: {level: flagged}} with that version's fusion and cut-offs."""
    from backend.services.ai_detection.scoring.fusion import FusionModel
    from fit_calibration import EVAL_DIR, load, thr

    b = json.loads((PROJECT_ROOT / "backend" / "services" / "ai_detection" / "baselines" / f"{version}.json")
                   .read_text(encoding="utf-8"))
    th = {lv: {r["section_type"]: r["thresholds"][lv] for r in b["rows"]} for lv in ("moderate", "elevated")}
    fusion = next(r["stats"]["fusion"] for r in b["rows"] if r["stats"].get("fusion"))
    model = FusionModel.from_dict(fusion)
    out = {}
    for r in load(SET, EVAL_DIR / SET.stem, system):
        s = model.predict(r["raw"])
        if s is not None:
            out[r["id"]] = {lv: s >= thr(th[lv], r["section_type"]) for lv in th}
    return out


def report(a: str, b: str) -> None:
    rows = [json.loads(x) for x in SET.read_text(encoding="utf-8").split("\n") if x]
    fa, fb = flags(*a.split(":")), flags(*b.split(":"))
    rows = [r for r in rows if r["id"] in fa and r["id"] in fb]
    print(f"Share at Moderate or higher (Elevated).  A = {a}   B = {b}\n")

    def table(title: str, key, keep) -> None:
        cells = defaultdict(list)
        for r in rows:
            if keep(r):
                cells[key(r)].append(r["id"])
        print(f"== {title}")
        for k, ids in sorted(cells.items()):
            def pct(f: dict, lv: str) -> str:
                return f"{100 * sum(f[i][lv] for i in ids) / len(ids):5.1f}%"
            print(f"  {k:<48} n={len(ids):<5} A {pct(fa, 'moderate')} ({pct(fa, 'elevated')})   "
                  f"B {pct(fb, 'moderate')} ({pct(fb, 'elevated')})")
        print()

    table("human, by source (false flags)", lambda r: r["source"], lambda r: r["kind"] == "human")
    table("human, by field (false flags)", lambda r: r["discipline"], lambda r: r["kind"] == "human")
    table("AI-written, by field", lambda r: r["discipline"], lambda r: r["kind"] == "written")
    table("AI-written, by model", lambda r: f"{r['source']} | {r['generator']}", lambda r: r["kind"] == "written")
    table("AI-polished, by model", lambda r: f"{r['source']} | {r['generator']}", lambda r: r["kind"] == "polished")
    table("human text translated there and back by AI", lambda r: r["source"], lambda r: r["kind"] == "translated")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=("build", "report"))
    ap.add_argument("--a", default="sci-v1:pmc-20261215", help="system:baseline version")
    ap.add_argument("--b", default="sci-v2:pmc-20261216")
    args = ap.parse_args()
    if args.mode == "build":
        build()
        build_calib()
    else:
        report(args.a, args.b)


if __name__ == "__main__":
    main()
