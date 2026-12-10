"""Assemble the stage 5 evaluation set: one JSON line per chunk, with paper-level splits.

    python scripts/ai_detection/build_eval_set.py

Sources (all under data/ai_detection/datasets/, gitignored):
  * pmc_baseline   - human, PMC Open Access 2015-2021, real IMRaD sections (build_pmc_baseline.py). One randomly
                     chosen scored chunk per section per paper. Splits: fit 50% / calibrate 25% / test 25% by paper.
  * ai_polish_clean- MGT-Academic (arXiv:2412.17242, MIT): human arXiv/wiki text polished by an "expert paper editor"
                     prompt with GPT-4o-mini, GPT-3.5, Llama-3.1-70B, Mixtral-8x7B, Moonshot (Kimi). Plus human
                     arXiv-Biology / wiki-Medicine texts from the same dataset as same-style negatives.
                     Splits: fit 60% / test 40% by text.
  * ai_ga          - AI-GA (MIT): GPT-3 generated vs original abstracts. Splits: fit 60% / test 40% by title.
  * apt_eval       - APT-Eval (ACL 2025, MIT): paper abstracts polished by GPT-4o, DeepSeek-V3, Llama 3.x/2 at graded
                     degrees, plus their human originals. **Test only** (polished texts can't be tied to their
                     originals, so they never enter fitting).
Every text is whitespace-normalised and cut with the pipeline's own chunker, so evaluation sees what production sees.
A random ~``--bino-share`` of chunks is marked ``bino`` for the (slow) Binoculars scoring subset.
"""

from __future__ import annotations

import argparse
import csv
import glob
import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.services.ai_detection.chunker import chunk_section  # noqa: E402
from backend.services.ai_detection.sections import SCORED_TYPES  # noqa: E402
from backend.services.ai_detection.textutils import word_count  # noqa: E402

DS = PROJECT_ROOT / "data" / "ai_detection" / "datasets"


def norm(text: str) -> str:
    return re.sub(r"[ \t]+", " ", re.sub(r"\r", "", text or "")).strip()


def split_of(group: str, plan: list[tuple[str, float]]) -> str:
    h = int(hashlib.sha256(group.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    acc = 0.0
    for name, share in plan:
        acc += share
        if h <= acc:
            return name
    return plan[-1][0]


def chunks_of(text: str) -> list[str]:
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()] or [text]
    return [c.text for c in chunk_section(paras) if c.scored]


def first_chunk(text: str) -> str | None:
    cs = chunks_of(norm(text))
    return cs[0] if cs else None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--per-gen-subject", type=int, default=110, help="AI_Polish texts per generator and subject")
    ap.add_argument("--ai-ga", type=int, default=600, help="AI-GA texts per class")
    ap.add_argument("--bino-share", type=float, default=0.2)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--out", type=Path, default=PROJECT_ROOT / "data" / "ai_detection" / "devsets" / "eval_v1.jsonl")
    args = ap.parse_args()
    rng = random.Random(args.seed)
    rows: list[dict] = []

    def add(**r) -> None:
        r["words"] = word_count(r["text"])
        r["id"] = f"{r['source']}:{len(rows)}"
        rows.append(r)

    # --- human: PMC ------------------------------------------------------------------------------------------
    pmc_plan = [("fit", 0.5), ("calib", 0.25), ("test", 0.25)]
    for line in (DS / "pmc_baseline" / "papers.jsonl").read_text(encoding="utf-8").splitlines():
        p = json.loads(line)
        split = split_of(p["pmcid"], pmc_plan)
        seen = set()
        for sec in p["sections"]:
            if sec["type"] not in SCORED_TYPES or sec["type"] in seen:
                continue
            cs = chunks_of(sec["text"])
            if not cs:
                continue
            seen.add(sec["type"])
            add(source="pmc", group=p["pmcid"], split=split, label=0, generator="human", mode="human",
                section_type=sec["type"], discipline=p["discipline"], non_native=p["non_native"], text=rng.choice(cs))

    # --- AI_Polish_clean -------------------------------------------------------------------------------------
    ai_plan = [("fit", 0.6), ("test", 0.4)]
    for path in sorted(glob.glob(str(DS / "ai_polish_clean" / "*_task3.json"))):
        name = Path(path).stem  # e.g. gpt-4omini_Biology_task3
        gen, subject = name.rsplit("_", 2)[0], name.rsplit("_", 2)[1]
        items = json.loads(Path(path).read_text(encoding="utf-8"))
        rng.shuffle(items)
        n = 0
        for it in items:
            ch = first_chunk(it.get("text", ""))
            if not ch:
                continue
            group = f"polish:{gen}:{subject}:{it.get('id')}"
            add(source="ai_polish", group=group, split=split_of(group, ai_plan), label=1, generator=gen, mode="polished",
                section_type="body", discipline=subject.lower(), non_native=None, text=ch)
            n += 1
            if n >= args.per_gen_subject:
                break
    for fname, subject, k in (("Human_Biology_arxiv.json", "biology", 500), ("Human_Medicine_wiki.json", "medicine", 150),
                              ("Human_Chemistry_wiki.json", "chemistry", 100)):
        items = json.loads((DS / "ai_polish_clean" / fname).read_text(encoding="utf-8"))
        rng.shuffle(items)
        n = 0
        for i, it in enumerate(items):
            ch = first_chunk(it.get("text", ""))
            if not ch:
                continue
            group = f"polish-human:{subject}:{i}"
            add(source="ai_polish_human", group=group, split=split_of(group, ai_plan), label=0, generator="human",
                mode="human", section_type="body", discipline=subject, non_native=None, text=ch)
            n += 1
            if n >= k:
                break

    # --- AI-GA -----------------------------------------------------------------------------------------------
    csv.field_size_limit(10**8)
    ga = list(csv.DictReader((DS / "ai_ga" / "test.csv").open(encoding="utf-8")))
    rng.shuffle(ga)
    per = Counter()
    for r in ga:
        lab = int(r["label"])
        if per[lab] >= args.ai_ga:
            continue
        ch = first_chunk(r["abstract"])
        if not ch:
            continue
        group = f"aiga:{r['title'][:120]}"
        add(source="ai_ga", group=group, split=split_of(group, ai_plan), label=lab,
            generator="gpt-3" if lab else "human", mode="generated" if lab else "human", section_type="abstract",
            discipline=None, non_native=None, text=ch)
        per[lab] += 1

    # --- APT-Eval (test only) --------------------------------------------------------------------------------
    for fname in ("original.csv", "merged_apt_eval_dataset.csv"):
        for r in csv.DictReader((DS / "apt_eval" / fname).open(encoding="utf-8")):
            if r["domain"] != "paper_abstract":
                continue
            ch = first_chunk(r["generation"])
            if not ch:
                continue
            human = r["polish_type"] == "pure-hwt"
            degree = r["polishing_degree"] or (f"{float(r['polishing_percent']):g}%" if r["polishing_percent"] else "")
            add(source="apt_eval", group=f"apt:{r['id']}", split="test", label=0 if human else 1,
                generator="human" if human else r["polisher"], mode="human" if human else "polished",
                polish_type=r["polish_type"], polish_degree=degree, section_type="abstract", discipline=None,
                non_native=None, text=ch)

    for r in rows:
        r["bino"] = rng.random() < args.bino_share
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{len(rows)} chunks -> {args.out}")
    print(Counter((r["source"], r["label"], r["split"]) for r in rows))
    print("binoculars subset:", sum(r["bino"] for r in rows))


if __name__ == "__main__":
    main()
