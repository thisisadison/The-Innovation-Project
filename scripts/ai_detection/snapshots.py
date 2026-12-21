"""Regression snapshots: stored scorecards for 10 fixed open-access papers.

    python -I scripts/ai_detection/snapshots.py fetch     # download the 10 pinned PDFs (MD5-checked)
    python scripts/ai_detection/snapshots.py record       # re-record after an intended change; explain it in the commit
    pytest tests/test_ai_detection_snapshots.py           # compare (skips if the PDFs or the encoder are missing)

The snapshots (tests/fixtures/ai_detection/snapshots/*.json) hold numbers only: section types, word counts, chunk
counts, scores, bands and the reference count, plus the pinned source (PMC id, version, MD5). The PDFs are PMC Open Access
papers from the PMC open-data bucket and live in data/ai_detection/snapshots/ (gitignored).
Scoring uses the packaged baseline, the encoder + stylometry detectors and no citation lookups (network-free).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SNAP_DIR = ROOT / "tests" / "fixtures" / "ai_detection" / "snapshots"
PDF_DIR = ROOT / "data" / "ai_detection" / "snapshots"
BUCKET = "https://pmc-oa-opendata.s3.amazonaws.com"
TOLERANCE = {"score": 0.02, "words": 0.02}

# name -> (PMC version, why it is in the set). MD5s are recorded in each snapshot on first `record`.
PAPERS = {
    "wiley_bar_headings": ("PMC7840208.1", "Wiley: '1 | INTRODUCTION' headings, author-year refs broken mid-line"),
    "springer_two_column": ("PMC9005395.1", "Springer: numbered refs split mid-line, zero-width spaces in DOIs"),
    "hindawi_bracket_refs": ("PMC8635943.1", "Hindawi: [n] references across column breaks"),
    "plos_numbered": ("PMC7906347.1", "PLOS: long numbered list, a lowercase-particle author"),
    "research_a": ("PMC7118083.1", "research article, Methods last"),
    "research_b": ("PMC8668096.1", "research article, 90 DOI references"),
    "review_no_imrad": ("PMC12806876.1", "long review without IMRaD headings (body rescued from early back matter)"),
    "editorial": ("PMC4359352.1", "editorial without headings"),
    "letter": ("PMC12026396.1", "short letter"),
    "portuguese": ("PMC10316955.1", "Portuguese article with an English abstract (body not scored)"),
}


def pdf_path(name: str) -> Path:
    return PDF_DIR / f"{name}.pdf"


def fetch() -> None:
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    for name, (ver, _) in PAPERS.items():
        dest = pdf_path(name)
        snap = SNAP_DIR / f"{name}.json"
        want = json.loads(snap.read_text(encoding="utf-8"))["source"]["md5"] if snap.exists() else None
        if dest.exists() and (want is None or hashlib.md5(dest.read_bytes()).hexdigest() == want):
            print(f"  {name}: present")
            continue
        req = urllib.request.Request(f"{BUCKET}/{ver}/{ver}.pdf", headers={"User-Agent": "innovation-ai-detection-test/0.1"})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        got = hashlib.md5(data).hexdigest()
        if want and got != want:
            raise SystemExit(f"{name}: MD5 {got} does not match the pinned {want}")
        dest.write_bytes(data)
        print(f"  {name}: {len(data) // 1024} KB")


def scorecard(path: Path) -> dict:
    """Score one PDF the way the snapshot test does; returns the comparable numbers."""
    os.environ["AI_CITATION_LOOKUPS"] = "0"
    os.environ.setdefault("AI_DETECTORS", "stylometry,encoder")
    os.environ.setdefault("AI_TYPE_MODEL", "off")  # as in the tests: it changes no score or band
    from backend.services.ai_detection.pipeline import analyze_document, packaged_baseline
    from backend.services.ai_detection.settings import load_settings

    settings = load_settings()
    out = analyze_document(path, "pdf", settings=settings, baseline=packaged_baseline())
    s = out.summary
    return {
        "overall_band": s["overall_band"],
        "reference_count": s["reference_count"],
        "baseline_version": s["baseline_version"],
        "detector_versions": s["detector_versions"],
        "sections": [
            {"type": x["section_type"], "words": x["word_count"], "scored": x["scored"],
             "chunks": sum(1 for c in x["chunks"] if c["scored"]), "score": x.get("score"), "band": x.get("band")}
            for x in out.sections
        ],
    }


def record() -> None:
    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    for name, (ver, why) in PAPERS.items():
        path = pdf_path(name)
        if not path.exists():
            raise SystemExit(f"{path} missing: run `python -I scripts/ai_detection/snapshots.py fetch` first")
        card = scorecard(path)
        snap = {"name": name, "why": why, "tolerance": TOLERANCE,
                "source": {"pmc_version": ver, "url": f"{BUCKET}/{ver}/{ver}.pdf",
                           "md5": hashlib.md5(path.read_bytes()).hexdigest(), "licence": "PMC Open Access subset; PDF not stored in the repo"},
                **card}
        (SNAP_DIR / f"{name}.json").write_text(json.dumps(snap, indent=1) + "\n", encoding="utf-8")
        print(f"  {name}: {card['overall_band']}, {len(card['sections'])} sections, {card['reference_count']} refs")


def compare(snap: dict, card: dict) -> list[str]:
    """Differences beyond tolerance, as readable messages (empty = match)."""
    tol = snap.get("tolerance", TOLERANCE)
    problems = []
    if card["reference_count"] != snap["reference_count"]:
        problems.append(f"reference count {snap['reference_count']} -> {card['reference_count']}")
    old_types = [s["type"] for s in snap["sections"]]
    new_types = [s["type"] for s in card["sections"]]
    if old_types != new_types:
        return problems + [f"sections {old_types} -> {new_types}"]
    near_threshold = False
    for old, new in zip(snap["sections"], card["sections"]):
        where = f"{old['type']}"
        if abs(new["words"] - old["words"]) > max(5, tol["words"] * old["words"]):
            problems.append(f"{where}: words {old['words']} -> {new['words']}")
        if old["scored"] != new["scored"] or old["chunks"] != new["chunks"]:
            problems.append(f"{where}: scored/chunks {old['scored']}/{old['chunks']} -> {new['scored']}/{new['chunks']}")
            continue
        if old["score"] is not None and new["score"] is not None:
            d = abs(new["score"] - old["score"])
            if d > tol["score"]:
                problems.append(f"{where}: score {old['score']} -> {new['score']}")
            elif old["band"] != new["band"]:
                near_threshold = True  # a within-tolerance move across a threshold is not a regression
    if card["overall_band"] != snap["overall_band"] and not near_threshold:
        problems.append(f"overall band {snap['overall_band']} -> {card['overall_band']}")
    return problems


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["fetch", "record"])
    args = ap.parse_args()
    sys.path.insert(0, str(ROOT))
    (fetch if args.action == "fetch" else record)()


if __name__ == "__main__":
    main()
