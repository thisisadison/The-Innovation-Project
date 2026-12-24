"""False flags on whole human papers from outside the life sciences: arXiv PDFs last revised before ChatGPT.

    .venv-train/Scripts/python scripts/ai_detection/eval_arxiv_papers.py download   # ~200 PDFs, one request per 3 s
    .venv-train/Scripts/python scripts/ai_detection/eval_arxiv_papers.py score      # both models, resumable (AI_DEVICE=cuda)
    .venv/Scripts/python scripts/ai_detection/eval_arxiv_papers.py report
    .venv/Scripts/python scripts/ai_detection/eval_arxiv_papers.py passages   # -> passages.jsonl, for run_eval.py: no scoring
    # a second set of papers, none of them in the first: add  --dir data/ai_detection/arxiv_papers_v3 --scale 1.5 --seed 97

Papers are drawn from random weeks of 2016-2021, by primary category. Excluded: papers in the v2 training set, papers
revised after 2022-05, withdrawn papers, and PDFs under 3 or over 60 pages. Each PDF goes through analyze_document as an
upload does, with citation lookups off. PDFs stay in data/ (not in git): their licences vary.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import random
import re
import sys
import time
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from backend.config import PROJECT_ROOT  # noqa: E402

AI = PROJECT_ROOT / "data" / "ai_detection"
DIR = AI / "arxiv_papers"
META = DIR / "papers.jsonl"
QUOTA = {  # field: (papers, arXiv query, primary-category pattern)
    "computer science": (35, "cat:cs.*", r"cs\."),
    "maths": (35, "cat:math.*", r"math\.(?!MP|ST)"),
    "physics/astronomy": (35, "(cat:cond-mat.* OR cat:astro-ph.* OR cat:physics.* OR cat:quant-ph OR cat:hep-ph)",
                          r"(cond-mat|astro-ph|physics|quant-ph|hep-|gr-qc|nucl-)"),
    "economics/finance": (30, "(cat:econ.* OR cat:q-fin.*)", r"(econ|q-fin)\."),
    "statistics": (25, "cat:stat.*", r"(stat\.|math\.ST)"),
    "electrical engineering": (25, "cat:eess.*", r"eess\."),
    "quantitative biology": (15, "cat:q-bio.*", r"q-bio\."),
}
LAST_REVISION = "2022-06"  # ChatGPT: 2022-11-30
VERSIONS = {"v1": ("ai-detector-sci-v1-modernbert", "pmc-20261215"),
            "v2": ("ai-detector-sci-v2-modernbert", "pmc-20261216")}


def download(scale: float = 1.0, seed: int = 41) -> None:
    import xml.etree.ElementTree as ET

    import pymupdf
    import requests

    ns = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
    http = requests.Session()
    http.headers["User-Agent"] = "research-text-evaluation/1.0"
    last = [0.0]

    def get(url: str, **params) -> requests.Response | None:
        for attempt in range(4):
            time.sleep(max(0.0, 3.1 - (time.time() - last[0])))
            last[0] = time.time()
            try:
                r = http.get(url, params=params or None, timeout=90)
                if r.status_code == 200:
                    return r
                print("  HTTP", r.status_code, url)
                if r.status_code in (403, 404):
                    return None
            except requests.RequestException as exc:
                print("  retry:", str(exc)[:100])
            time.sleep(15 * (attempt + 1))
        return None

    trained = {r["group"] for n in ("train", "val")
               for r in map(json.loads, (AI / "train" / "v2" / f"{n}.jsonl").open(encoding="utf-8"))}
    (DIR / "pdf").mkdir(parents=True, exist_ok=True)
    have = [json.loads(x) for x in META.read_text(encoding="utf-8").split("\n") if x] if META.exists() else []
    seen = {r["id"] for r in have}
    for other in AI.glob("arxiv_papers*/papers.jsonl"):  # never the same paper in two sets
        seen |= {json.loads(x)["id"] for x in other.read_text(encoding="utf-8").split("\n") if x}
    rng = random.Random(seed + len(have))
    with META.open("a", encoding="utf-8") as fh:
        for field, (quota, query, primary) in QUOTA.items():
            quota = round(quota * scale)
            n = sum(r["field"] == field for r in have)
            for _ in range(60):  # random weeks
                if n >= quota:
                    break
                day = date(2016, 1, 1) + timedelta(days=rng.randrange(6 * 365 - 10))
                r = get("https://export.arxiv.org/api/query", max_results=100,
                        search_query=f"{query} AND submittedDate:[{day:%Y%m%d}0000 TO {day + timedelta(6):%Y%m%d}2359]")
                entries = ET.fromstring(r.content).findall("a:entry", ns) if r else []
                rng.shuffle(entries)
                taken = 0
                for e in entries:
                    vid = e.findtext("a:id", "", ns).split("/abs/")[-1]
                    pid = re.sub(r"v\d+$", "", vid)
                    cat = e.find("x:primary_category", ns).get("term")
                    note = (e.findtext("x:comment", "", ns) + " " + e.findtext("a:summary", "", ns)).lower()
                    if (pid in seen or f"arxiv:{pid}" in trained or not re.match(primary, cat) or "withdrawn" in note
                            or "thesis" in note or e.findtext("a:updated", "", ns)[:7] >= LAST_REVISION):
                        continue
                    seen.add(pid)
                    pdf = get(f"https://export.arxiv.org/pdf/{vid}")
                    if pdf is None or not pdf.content.startswith(b"%PDF"):
                        continue
                    try:
                        pages = pymupdf.open(stream=pdf.content, filetype="pdf").page_count
                    except Exception:
                        continue
                    if not 3 <= pages <= 60:
                        continue
                    name = pid.replace("/", "_") + ".pdf"
                    (DIR / "pdf" / name).write_bytes(pdf.content)
                    fh.write(json.dumps({"id": pid, "version": vid, "field": field, "category": cat, "file": name,
                                         "updated": e.findtext("a:updated", "", ns)[:10], "pages": pages,
                                         "title": " ".join(e.findtext("a:title", "", ns).split())}) + "\n")
                    fh.flush()
                    n, taken = n + 1, taken + 1
                    if taken == 5 or n >= quota:  # at most 5 papers per week drawn
                        break
            print(f"{field}: {n}/{quota}", flush=True)


def score() -> None:
    from backend.services.ai_detection.pipeline import PACKAGED_BASELINES, Baseline, analyze_document
    from backend.services.ai_detection.settings import get_ai_settings

    papers = [json.loads(x) for x in META.read_text(encoding="utf-8").split("\n") if x]
    for name, (model, version) in VERSIONS.items():
        out = DIR / f"scores_{name}.jsonl"
        done = {json.loads(x)["id"] for x in out.read_text(encoding="utf-8").split("\n") if x} if out.exists() else set()
        b = json.loads((PACKAGED_BASELINES / f"{version}.json").read_text(encoding="utf-8"))
        baseline = Baseline(version=b["version"], rows=b["rows"])
        settings = dataclasses.replace(get_ai_settings(), citation_lookups=False, encoder_model=model)
        with out.open("a", encoding="utf-8") as fh:
            for i, p in enumerate(papers):
                if p["id"] in done:
                    continue
                try:
                    res = analyze_document(DIR / "pdf" / p["file"], "pdf", settings=settings, baseline=baseline)
                    rec = {"id": p["id"], "field": p["field"], "band": res.summary["overall_band"],
                           "score": res.summary["overall_score"], "calibrated": res.summary["calibrated"],
                           "sections": [{"type": s["section_type"], "heading": s["heading"], "words": s["word_count"],
                                         "score": s.get("score"), "band": s.get("band"), "text": s["text"]}
                                        for s in res.sections if s.get("scored")]}
                except Exception as exc:
                    rec = {"id": p["id"], "field": p["field"], "band": None, "error": str(exc)[:200], "sections": []}
                fh.write(json.dumps(rec) + "\n")
                fh.flush()
                if i % 25 == 0:
                    print(f"{name} {i}/{len(papers)}", flush=True)


def passages() -> None:
    """The passages the pipeline would score, in the row format of the development sets, so that several detectors can
    be run on them without reading the PDFs again. The same steps as analyze_document."""
    from backend.services.ai_detection.chunker import chunk_section
    from backend.services.ai_detection.ingest import extract
    from backend.services.ai_detection.sections import split_sections
    from backend.services.ai_detection.settings import get_ai_settings
    from backend.services.ai_detection.textutils import ENGLISH_MIN_SHARE, english_share

    s, rows, failed = get_ai_settings(), [], []
    papers = [json.loads(x) for x in META.read_text(encoding="utf-8").split("\n") if x]
    for p in papers:
        n = len(rows)
        try:
            doc = extract(DIR / "pdf" / p["file"], "pdf")
        except Exception as exc:
            failed.append(f"{p['id']}: {str(exc)[:80]}")
            continue
        for i, sec in enumerate(split_sections(doc.blocks, doc.headings)):
            share = english_share(sec.text)
            if not sec.scored_type or (share is not None and share < ENGLISH_MIN_SHARE):
                continue
            chunks = chunk_section(sec.paragraphs, target_words=s.chunk_target_words, max_words=s.chunk_max_words,
                                   min_words=s.chunk_min_words)
            for j, c in enumerate(c for c in chunks if c.scored):
                rows.append({"id": f"arxivpdf:{p['id']}:{i}:{j}", "source": "arxiv_pdf", "group": p["id"], "paper": p["id"],
                             "section_key": f"{p['id']}:{i}", "section_type": sec.section_type, "split": "test",
                             "kind": "human", "label": 0, "generator": "human", "discipline": p["field"],
                             "words": c.word_count, "text": c.text})
        if len(rows) == n:
            failed.append(f"{p['id']}: nothing to score")
    (DIR / "passages.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    print(f"{len({r['paper'] for r in rows})} of {len(papers)} papers, {len(rows)} passages -> {DIR / 'passages.jsonl'}")
    print("\n".join(failed))


def report() -> None:
    def interval(k: int, n: int) -> str:  # Wilson 95%
        p, z = k / n, 1.96
        mid, half = (p + z * z / (2 * n)), z * ((p * (1 - p) + z * z / (4 * n)) / n) ** 0.5
        return f"{max(0.0, 100 * (mid - half) / (1 + z * z / n)):.1f}-{100 * (mid + half) / (1 + z * z / n):.1f}%"

    for name in VERSIONS:
        rows = [json.loads(x) for x in (DIR / f"scores_{name}.jsonl").read_text(encoding="utf-8").split("\n") if x]
        ok = [r for r in rows if r["band"]]
        print(f"\n== {name}: {len(ok)} papers scored, {len(rows) - len(ok)} not scored, "
              f"{sum(not r['calibrated'] for r in ok)} uncalibrated")
        groups = defaultdict(list)
        for r in ok:
            groups[r["field"]].append(r)
        for field, g in list(groups.items()) + [("ALL", ok)]:
            m, e = sum(r["band"] != "low" for r in g), sum(r["band"] == "elevated" for r in g)
            print(f"  {field:<24} n={len(g):<4} Moderate+ {m:>3} = {m / len(g):5.1%} ({interval(m, len(g))})   "
                  f"Elevated {e:>3} = {e / len(g):5.1%} ({interval(e, len(g))})")
        secs = defaultdict(lambda: [0, 0, 0])
        for r in ok:
            for s in r["sections"]:
                c = secs[s["type"]]
                c[0] += 1
                c[1] += s["band"] != "low"
                c[2] += s["band"] == "elevated"
        print("  sections:", {t: f"{b}/{a} ({c} elevated)" for t, (a, b, c) in sorted(secs.items())})


def main() -> None:
    global DIR, META
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=("download", "score", "report", "passages"))
    ap.add_argument("--dir", type=Path, default=DIR, help="Folder of this set of papers")
    ap.add_argument("--scale", type=float, default=1.0, help="download: times the usual number of papers")
    ap.add_argument("--seed", type=int, default=41)
    args = ap.parse_args()
    DIR, META = args.dir, args.dir / "papers.jsonl"
    if args.mode == "download":
        download(args.scale, args.seed)
    else:
        {"score": score, "report": report, "passages": passages}[args.mode]()


if __name__ == "__main__":
    main()
