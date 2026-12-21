"""The final test for detector v3: passages and papers that nothing has been trained, calibrated or tested on. Scored once.

    .venv-train/Scripts/python scripts/ai_detection/build_exam_v3.py passages   # reserved arXiv passages, all kinds of AI
    .venv-train/Scripts/python scripts/ai_detection/build_exam_v3.py papers     # new human biomedical papers, whole AI papers

Output in data/ai_detection/devsets/ (same row format as arxiv_v1 and pmc_sections_v2):
  exam_v3.jsonl          SnapJudge and slop-detect validation/test passages that no earlier set used. SnapJudge often holds a
                         passage twice, in two page layouts: a second copy of a passage we tested on is not new, so rows
                         are left out by (paper, kind, model) as well as by text and by shared 8-word runs.
                         Plus 200 Claude Sonnet passages held back from the training splits (v2 never trained on Sonnet).
  exam_v3_pmc.jsonl      ~700 new human biomedical papers (build_pmc_baseline.py --exclude), all sections
  exam_v3_scislop.jsonl  Whole AI-written papers and their human partners, from yerim0210/Scientific_Slop (CC BY 4.0).
                         For information only: the AI models are not named, and the human papers are recent (some were
                         chosen with another detector).
New human arXiv PDFs are kept apart: eval_arxiv_papers.py --dir data/ai_detection/arxiv_papers_v3.

papers_used() lists every arXiv paper in the exam, for the training-set builder to leave out.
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

from build_eval_set import chunks_of  # noqa: E402
from build_train_set_v2 import MIN_CHANGED, RAW, arxiv_key, changed, table  # noqa: E402
from eval_arxiv import field  # noqa: E402

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.services.ai_detection.sections import SCORED_TYPES, classify_heading  # noqa: E402
from backend.services.ai_detection.textutils import word_count  # noqa: E402

AI = PROJECT_ROOT / "data" / "ai_detection"
DEV = AI / "devsets"
SRC = AI / "exam_v3"
EXAM, EXAM_PMC, EXAM_SCISLOP = (DEV / f"{n}.jsonl" for n in ("exam_v3", "exam_v3_pmc", "exam_v3_scislop"))
CAP_AI, CAP_HUMAN = 400, 3200  # per source, kind and model, as in arxiv_v1
MIN_WORDS = 50       # the shortest passage the dashboard scores; arxiv_v1 has 80, so report 50-79 words apart
SONNET_HELD = {"Claude Sonnet 5": 150, "claude-sonnet-5-5": 50}  # moved from training to the exam; v2 never saw Sonnet


def read(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").split("\n") if x.strip()]


def write(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def runs(text: str) -> set[int]:
    """A fixed eighth of all runs of 8 words, to find texts that share sentences."""
    w = re.findall(r"[a-z0-9]+", text.lower())
    return {h for i in range(len(w) - 7) if (h := hash(tuple(w[i:i + 8]))) % 8 == 0}


def earlier_sets() -> list[Path]:
    """Everything used before: training, cut-offs, tests, and the December update for Sonnet."""
    return [AI / "train" / "v2" / "train.jsonl", AI / "train" / "v2" / "val.jsonl", DEV / "arxiv_v1.jsonl",
            DEV / "arxiv_calib_v1.jsonl", DEV / "eval_v3.jsonl", DEV / "bench_v1.jsonl",
            AI / "new_models" / "sonnet_train.jsonl", AI / "new_models" / "sonnet_test.jsonl"]


def papers_used() -> set[str]:
    out = {arxiv_key(r["group"]) for r in read(EXAM)}
    return out | {f"arxiv:{r['id']}" for r in read(AI / "arxiv_papers_v3" / "papers.jsonl")}


def passages() -> None:
    rng = random.Random(53)
    kinds = ("human", "polished", "written")
    tested_ids = {r["id"] for p in earlier_sets() for r in read(p) if r.get("id")}
    snap = [(split, r) for split in ("validation", "test") for r in table(RAW / "snapjudge" / f"{split}.parquet")
            if r["register"] != "proof"]
    # (paper, kind, model) of every SnapJudge passage used before, whichever copy it was
    tested = {(arxiv_key(r["arxiv_id"]), r["label"], r["model"]) for _, r in snap if f"snapjudge:{r['id']}" in tested_ids}
    # arxiv_calib_v1 and the Sonnet sets carry the paper only: their human paragraphs count as used for that paper
    tested |= {(arxiv_key(r["group"]), 0, "human") for r in read(DEV / "arxiv_calib_v1.jsonl")}
    originals = defaultdict(list)  # from every split: a paper's human paragraph may sit in another split than its polished one
    for r in [r for _, r in snap] + table(RAW / "snapjudge" / "train.parquet"):
        if r["label"] == 0:
            originals[r["arxiv_id"]].append(r["text"])

    cells: dict[tuple, list[dict]] = defaultdict(list)
    dropped: Counter = Counter()

    def add(source, rid, kind, model, section, fld, paper, text) -> None:
        text = " ".join(text.split())
        if len(text.split()) < MIN_WORDS:
            dropped[f"{source}: under {MIN_WORDS} words"] += 1
            return
        cells[(source, kind, model)].append({
            "id": f"{source}:{rid}", "source": source, "group": paper, "split": "test", "kind": kind,
            "label": int(kind != "human"), "generator": model, "mode": kind, "section_type": section, "discipline": fld,
            "non_native": None, "text": text, "words": len(text.split()), "bino": False})

    rng.shuffle(snap)  # either page layout may be the copy that is kept
    for _, r in snap:
        model = "human" if r["label"] == 0 else r["model"]
        key = (arxiv_key(r["arxiv_id"]), r["label"], model)
        if key in tested:
            dropped["snapjudge: passage or another copy of it used before"] += 1
            continue
        kind = kinds[r["label"]]
        if kind == "polished" and (not originals[r["arxiv_id"]] or
                                   min(changed(o, r["text"]) for o in originals[r["arxiv_id"]]) < MIN_CHANGED):
            dropped["snapjudge: polished, too little changed"] += 1
            continue
        tested.add(key)
        add("snapjudge", r["id"], kind, model, "body", "arXiv, mostly maths", r["arxiv_id"], r["text"])
    for split in ("validation", "test"):
        for r in table(RAW / "slop" / f"{split}.parquet"):
            kind = {"human": "human", "mirror": "written", "rewrite": "polished"}.get(r["sample_id"].split("#")[1])
            if r["dataset_id"] != "arxiv" or kind is None:
                continue
            if f"slop:{r['sample_id']}" in tested_ids:
                dropped["slop: used before"] += 1
            elif kind == "polished" and r["words_changed"] < MIN_CHANGED:
                dropped["slop: polished, too little changed"] += 1
            else:
                add("slop", r["sample_id"], kind, r["model"] or "human", "abstract", field(r["domain"]), r["doc_id"], r["text"])

    held = []
    v2_papers = {arxiv_key(r["group"]) for n in ("train", "val") for r in read(AI / "train" / "v2" / f"{n}.jsonl")
                 if r["source"] in ("snapjudge", "slop")}
    sonnet = read(AI / "new_models" / "sonnet_train.jsonl")
    for model, n in SONNET_HELD.items():
        part = [r for r in sonnet if r["generator"] == model and len(r["text"].split()) >= 80]
        part = sorted(part, key=lambda r: (arxiv_key(r["group"]) in v2_papers, rng.random()))[:n]  # papers new to v2 first
        for r in part:
            kind = "polished" if r["task"] == "rewrite" else "written"
            held.append({"id": f"held:{r['id']}", "source": r["source"], "group": r["group"], "split": "test", "kind": kind, "label": 1,
                         "generator": model, "mode": kind, "section_type": r["section_type"], "discipline": "arXiv",
                         "non_native": None, "text": r["text"], "words": len(r["text"].split()), "bino": False})
        print(f"{model}: {len(part)} held back, {sum(arxiv_key(r['group']) in v2_papers for r in part)} from papers v2 trained on")
    old_runs: set[int] = set()
    for path in earlier_sets():
        for r in read(path):
            old_runs |= runs(r["text"])
    rows = []
    for (source, kind, model), part in sorted(cells.items()):
        new = []
        for r in part:
            mine = runs(r["text"])
            # A polished text shares wording with its original, which may be a test passage: only near-copies count.
            if mine and len(mine & old_runs) / len(mine) >= 0.5:
                dropped[f"{source}: {kind}, half or more of its text used before"] += 1
            else:
                new.append(r)
        cap = CAP_HUMAN if kind == "human" else CAP_AI
        rows += new if len(new) <= cap else rng.sample(new, cap)
    rows += held
    ids = {r["id"] for r in rows}
    assert len(ids) == len(rows) and not ids & tested_ids
    write(EXAM, rows)
    print(f"{len(rows)} rows, {len({r['group'] for r in rows})} papers -> {EXAM}")
    short = Counter((r["source"], r["kind"], r["generator"]) for r in rows if r["words"] < 80)
    for k, v in sorted(Counter((r["source"], r["kind"], r["generator"]) for r in rows).items()):
        print(f"  {v:>5}  of which under 80 words {short[k]:>4}   {' | '.join(k)}")
    print("left out:", dict(dropped.most_common()))


_NOTICE = re.compile(r"^\s*(?:WARNING:\s*)?This paper was (?:fully |entirely )?(?:generated|written|produced) by [^\n]*$", re.I | re.M)


def clean(text: str) -> str:
    """The dataset's placeholders and LaTeX leftovers, for AI and human papers alike."""
    text = _NOTICE.sub("", text)
    text = re.sub(r"\[CITE\](?:\s*,?\s*\[CITE\])*", "[1]", text)
    text = re.sub(r"\[REF\]", "2", text)
    text = re.sub(r"\[MATH\]", "x", text)
    text = re.sub(r"\\([%&_#$])", r"\1", text)
    return text.replace("``", '"').replace("''", '"').replace("---", "\u2014").replace("--", "\u2013").replace("~", " ")


def paper_rows(paper: str, sections: list[tuple[str, str]], **extra) -> list[dict]:
    out = []
    for si, (kind, text) in enumerate(sections):
        for ci, chunk in enumerate(chunks_of(text)):
            out.append({"id": f"sec:{paper}:{si}:{ci}", "group": paper, "paper": paper, "section_key": f"{paper}:{si}",
                        "section_type": kind, "split": "test", "words": word_count(chunk), "text": chunk, **extra})
    return out


def papers() -> None:
    import pyarrow.parquet as pq

    old = {json.loads(x)["pmcid"] for x in (AI / "datasets" / "pmc_baseline" / "papers.jsonl").read_text(encoding="utf-8").splitlines()}
    rows, n = [], 0
    for p in read(SRC / "pmc_papers.jsonl"):
        assert p["pmcid"] not in old, p["pmcid"]
        n += 1
        rows += paper_rows(p["pmcid"], [(s["type"], s["text"]) for s in p["sections"] if s["type"] in SCORED_TYPES],
                           source="pmc", label=0, generator="human", discipline=p["discipline"], non_native=p["non_native"])
    write(EXAM_PMC, rows)
    print(f"{n} human biomedical papers, {len(rows)} passages -> {EXAM_PMC}")

    rows, seen = [], Counter()
    for p in pq.read_table(SRC / "scislop" / "data" / "papers.parquet").to_pylist():
        parts = re.split(r"^#{1,2} +(.+)$", clean(p["body_txt"]), flags=re.M)
        sections, kind = [("abstract", parts[0])], "body"
        for heading, text in zip(parts[1::2], parts[2::2]):
            found = classify_heading(heading.strip())
            kind = found if found in SCORED_TYPES else "body"
            sections.append((kind, text))
        mine = paper_rows(p["paper_id"], sections, source=p["source"], label=p["label"], discipline="mostly computer science",
                          generator="AI system" if p["label"] else "human", non_native=None)
        seen[(p["source"], "AI" if p["label"] else "human", bool(mine))] += 1
        rows += mine
    write(EXAM_SCISLOP, rows)
    print(f"{len({r['paper'] for r in rows})} whole papers, {len(rows)} passages -> {EXAM_SCISLOP}", dict(seen))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("part", choices=("passages", "papers"))
    {"passages": passages, "papers": papers}[ap.parse_args().part]()


if __name__ == "__main__":
    main()
