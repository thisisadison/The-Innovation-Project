"""Stage 4 gate: false Mismatches on genuine references, and catch rate on planted bad ones.

    python scripts/ai_detection/eval_citations.py --genuine 200

Genuine references are real reference strings *as the authors wrote them*: the "unstructured" text that publishers
deposit with CrossRef, from journal articles (2016-2022) on topics across The Innovation's scope. Each comes with the
DOI CrossRef matched it to, which is the ground truth. Half keep their DOI in the text, half have it removed (to test
title search). Planted bad references are made from the genuine ones:
  * swapped DOI     - the text of one reference with another reference's DOI          (expect Mismatch)
  * fabricated DOI  - the publisher's DOI prefix with a random, unregistered suffix   (expect Mismatch)
  * wrong authors   - first-author surname replaced and the year moved by 7, no DOI   (expect Mismatch)
Results and every non-matching case are written to data/ai_detection/eval/citations/. Lookups are cached in
data/ai_detection/eval/citations/cache.db, so a re-run only queries what changed.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import random
import re
import sys
import time
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.db.database import init_db  # noqa: E402
from backend.services.ai_detection.citations.checker import check_references  # noqa: E402
from backend.services.ai_detection.citations.extract import DOI_RE, _author_block_end, parse_reference  # noqa: E402
from backend.services.ai_detection.citations.lookup import USER_AGENT, LookupFailed, requests_get  # noqa: E402
from backend.services.ai_detection.settings import load_settings  # noqa: E402

TOPICS = [
    "soil microbial community", "climate change ecology", "plant phenology drought", "gut microbiome",
    "cancer immunotherapy", "single-cell sequencing", "catalysis materials", "groundwater hydrology",
    "earthquake seismology", "neuroscience memory", "air pollution health", "ocean carbon cycle",
]
SURNAMES = ["Abernathy", "Lindqvist", "Okonkwo", "Ferreira", "Nakamura", "Kowalczyk", "Haddad", "Thorsen",
            "Valdivia", "Brennan", "Szabo", "Mbeki", "Castellanos", "Yilmaz", "Lockhart", "Petrov"]


def fetch_genuine(n: int, seed: int, out_dir: Path) -> list[dict]:
    cache = out_dir / "genuine_pool.json"
    if cache.exists():
        pool = json.loads(cache.read_text(encoding="utf-8"))
    else:
        pool = []
        headers = {"User-Agent": USER_AGENT}
        for topic in TOPICS:
            params = {"query": topic, "rows": 20, "select": "DOI,reference",
                      "filter": "has-references:true,type:journal-article,from-pub-date:2016,until-pub-date:2022"}
            try:
                status, body = requests_get("https://api.crossref.org/works", params, headers, 60)
            except LookupFailed:
                time.sleep(5)
                try:
                    status, body = requests_get("https://api.crossref.org/works", params, headers, 60)
                except LookupFailed as exc:
                    print(f"  {topic}: skipped ({exc})")
                    continue
            if status != 200:
                print(f"  {topic}: HTTP {status}")
                continue
            for item in body["message"]["items"]:
                for r in item.get("reference") or []:
                    text = (r.get("unstructured") or "").strip()
                    doi = (r.get("DOI") or "").lower()
                    if doi and 60 <= len(text) <= 600 and re.search(r"(19|20)\d{2}", text):
                        pool.append({"text": re.sub(r"\s+", " ", text), "doi": doi, "source": item["DOI"].lower(),
                                     "first_author": r.get("author"), "year": r.get("year"), "topic": topic})
            print(f"  {topic}: pool {len(pool)}")
            time.sleep(1.0)
        cache.write_text(json.dumps(pool, ensure_ascii=False), encoding="utf-8")
    rng = random.Random(seed)
    seen, picked = set(), []
    rng.shuffle(pool)
    for p in pool:  # one reference per cited DOI, at most 8 per source paper
        if p["doi"] in seen or sum(1 for q in picked if q["source"] == p["source"]) >= 8:
            continue
        seen.add(p["doi"])
        picked.append(p)
        if len(picked) >= n:
            break
    return picked


def strip_doi(text: str) -> str:
    t = re.sub(r"(?:https?://(?:dx\.)?doi\.org/|doi:\s*|DOI\s*)?10\.\d{4,9}/\S+", "", text, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", t).strip(" .,;") + "."


def build_cases(genuine: list[dict], seed: int) -> list[dict]:
    rng = random.Random(seed)
    cases = []
    for i, g in enumerate(genuine):
        has_doi = bool(DOI_RE.search(g["text"]))
        if has_doi and i % 2:
            cases.append({"kind": "genuine-doi-removed", "expect": "not_mismatch", "text": strip_doi(g["text"]), "truth": g["doi"]})
        elif has_doi:
            cases.append({"kind": "genuine-with-doi", "expect": "not_mismatch", "text": g["text"], "truth": g["doi"]})
        else:
            cases.append({"kind": "genuine-no-doi", "expect": "not_mismatch", "text": g["text"], "truth": g["doi"]})
    k = len(genuine) // 2
    for g in rng.sample(genuine, k):  # swapped DOI: another reference's DOI from a different paper
        others = [o for o in genuine if o["source"] != g["source"] and o["doi"] != g["doi"]
                  and SequenceMatcher(None, o["text"].lower(), g["text"].lower()).ratio() < 0.5]  # not the same work
        other = rng.choice(others)
        cases.append({"kind": "swapped-doi", "expect": "mismatch", "text": f"{strip_doi(g['text'])} https://doi.org/{other['doi']}",
                      "truth": g["doi"]})
    for g in rng.sample(genuine, k):  # fabricated DOI under the real publisher prefix
        prefix = g["doi"].split("/")[0]
        fake = f"{prefix}/{rng.choice(['j.', 's', 'a', ''])}{rng.randrange(10**7, 10**8)}x{rng.randrange(100, 999)}"
        cases.append({"kind": "fabricated-doi", "expect": "mismatch", "text": f"{strip_doi(g['text'])} doi:{fake}", "truth": None})
    made = 0
    for g in rng.sample(genuine, len(genuine)):  # same title, invented authors and a different year
        text = strip_doi(g["text"])
        parsed = parse_reference(0, text)
        end = _author_block_end(text)
        year = parsed.years[0] if parsed.years else None
        if not year or not parsed.title or end < 5 or parsed.title not in text[end:]:
            continue
        a, b = rng.sample(SURNAMES, 2)
        new_year = str(year - 7)
        rest = text[end:].replace(str(year), new_year)
        new = f"{a}, {rng.choice('ABCDEFGHJKLMNPRST')}., and {b}, {rng.choice('ABCDEFGHJKLMNPRST')}. ({new_year}). {rest}"
        cases.append({"kind": "wrong-authors-year", "expect": "mismatch", "text": new, "truth": g["doi"]})
        made += 1
        if made >= k:
            break
    return cases


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--genuine", type=int, default=200)
    ap.add_argument("--seed", type=int, default=3)
    ap.add_argument("--out-dir", type=Path, default=PROJECT_ROOT / "data" / "ai_detection" / "eval" / "citations")
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    db = args.out_dir / "cache.db"
    init_db(db)

    print("collecting genuine references from CrossRef ...")
    genuine = fetch_genuine(args.genuine, args.seed, args.out_dir)
    cases = build_cases(genuine, args.seed)
    print(f"{len(genuine)} genuine references -> {len(cases)} cases {dict(Counter(c['kind'] for c in cases))}")

    settings = dataclasses.replace(load_settings(), citation_lookups=True, citation_contact_email="",
                                   citation_max_refs=10_000, citation_workers=3)
    refs = [parse_reference(i, c["text"]) for i, c in enumerate(cases)]
    t0 = time.perf_counter()
    results = check_references(refs, settings, db_path=db, http_get=requests_get)
    print(f"checked in {time.perf_counter() - t0:.0f}s")

    table: dict[str, Counter] = {}
    problems = []
    for case, res in zip(cases, results):
        table.setdefault(case["kind"], Counter())[res["status"]] += 1
        wrong = (case["expect"] == "mismatch") != (res["status"] == "mismatch")
        if wrong or (case["expect"] == "not_mismatch" and res["status"] == "verified" and res.get("matched")
                     and res["matched"].get("doi") and case["truth"] and res["matched"]["doi"] != case["truth"]):
            problems.append({**case, "status": res["status"], "reason": res["reason"], "matched": res.get("matched")})

    print(f"\n{'case':<22}{'n':>5}{'verified':>10}{'unverified':>12}{'mismatch':>10}")
    for kind, cnt in table.items():
        n = sum(cnt.values())
        print(f"{kind:<22}{n:>5}{cnt['verified']:>10}{cnt['unverified']:>12}{cnt['mismatch']:>10}")
    genuine_n = sum(sum(c.values()) for k, c in table.items() if k.startswith("genuine"))
    false_mm = sum(c["mismatch"] for k, c in table.items() if k.startswith("genuine"))
    print(f"\nfalse Mismatches on genuine references: {false_mm}/{genuine_n}")
    for kind in ("swapped-doi", "fabricated-doi", "wrong-authors-year"):
        if kind in table:
            n = sum(table[kind].values())
            print(f"{kind:<20} caught {table[kind]['mismatch']}/{n} ({table[kind]['mismatch'] / n:.0%})")
    report = {"table": {k: dict(v) for k, v in table.items()}, "false_mismatches": false_mm, "genuine": genuine_n,
              "problems": problems}
    (args.out_dir / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"details: {args.out_dir / 'report.json'} ({len(problems)} cases to inspect)")


if __name__ == "__main__":
    main()
