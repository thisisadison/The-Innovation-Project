"""Build the stage 5 human baseline from PubMed Central's commercial-use Open Access subset.

    python scripts/ai_detection/build_pmc_baseline.py --per-discipline 300

Papers are research articles published 2015-2021 (well before ChatGPT, Nov 2022) under CC BY or CC0, fetched as JATS
XML through NCBI E-utilities (no API key; ~3 requests/second). Only extracted section text is kept, one JSON line
per paper in data/ai_detection/datasets/pmc_baseline/papers.jsonl (gitignored):

    {pmcid, discipline, year, journal, license, countries, non_native, sections: [{type, heading, text}]}

``non_native`` is a proxy for authors writing in a second language: True when every affiliation country is outside
the majority-English-speaking countries, False when all are inside, None when mixed or unknown. It is coarse (an
affiliation is not a first language), which the evaluation report states.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.services.ai_detection.sections import classify_heading  # noqa: E402

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
TOOL = "innovation-ai-detection"
BASE_FILTER = '"open access"[filter] AND ("cc by license"[filter] OR "cc0 license"[filter]) AND 2015:2021[pdat]'
# The Innovation publishes across life, medical, earth/environmental, materials and physical sciences.
DISCIPLINES = {
    "life_sciences": '("cell biology"[mesh] OR "molecular biology"[mesh] OR genomics[mesh] OR "gene expression"[mesh])',
    "medicine": '("clinical trial"[ptyp] OR cohort studies[mesh] OR neoplasms[mesh] OR "cardiovascular diseases"[mesh])',
    "neuroscience": '(neurosciences[mesh] OR brain[mesh] OR neurons[mesh])',
    "microbiology_immunology": '(microbiota[mesh] OR bacteria[mesh] OR immunity[mesh] OR viruses[mesh])',
    "ecology_environment": '(ecology[mesh] OR "climate change"[mesh] OR "environmental monitoring"[mesh] OR biodiversity[mesh])',
    "earth_sciences": '(geology[mesh] OR "earth sciences"[mesh] OR hydrology[mesh] OR "soil"[mesh] OR oceans and seas[mesh])',
    "agriculture_plants": '(plants[mesh] OR "crops, agricultural"[mesh] OR agriculture[mesh])',
    "materials_chemistry": '(nanostructures[mesh] OR catalysis[mesh] OR "chemistry techniques, synthetic"[mesh] OR polymers[mesh])',
    "physics_engineering": '(physics[mesh] OR "electric power supplies"[mesh] OR "equipment design"[mesh] OR optics and photonics[mesh])',
}
ENGLISH_MAJORITY = {
    "usa", "united states", "united states of america", "u.s.a", "uk", "united kingdom", "england",
    "scotland", "wales", "northern ireland", "great britain", "canada", "australia", "new zealand", "ireland",
}
SKIP_TAGS = {"table-wrap", "fig", "disp-formula", "inline-formula", "table", "graphic", "media", "supplementary-material",
             "fn-group", "ref-list", "tex-math", "mml:math", "{http://www.w3.org/1998/Math/MathML}math"}


def _get(path: str, params: dict, retries: int = 4) -> bytes:
    import requests

    for attempt in range(retries):
        try:
            r = requests.get(f"{EUTILS}/{path}", params={**params, "tool": TOOL}, timeout=90)
            if r.status_code == 200:
                return r.content
            if r.status_code not in (429, 500, 502, 503):
                r.raise_for_status()
        except requests.RequestException:
            if attempt == retries - 1:
                raise
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"E-utilities {path} kept failing")


def _text(el: ET.Element) -> str:
    """Paragraph text without tables, figures and formulas (citation markers like [12] are kept, as in PDFs)."""
    parts: list[str] = []

    def walk(e: ET.Element) -> None:
        if e.tag in SKIP_TAGS:
            if e.tail:
                parts.append(e.tail)
            return
        if e.text:
            parts.append(e.text)
        for c in e:
            walk(c)
        if e.tail:
            parts.append(e.tail)

    if el.text:
        parts.append(el.text)
    for c in el:
        walk(c)
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def _sec_paragraphs(sec: ET.Element) -> list[str]:
    paras = []
    for p in sec.iter("p"):
        t = _text(p)
        if len(t.split()) >= 8:
            paras.append(t)
    return paras


def parse_article(xml_article: ET.Element) -> dict | None:
    if xml_article.get("article-type") != "research-article":
        return None
    meta = xml_article.find("./front/article-meta")
    if meta is None:
        return None
    pmcid = next((i.text for i in meta.findall("article-id") if i.get("pub-id-type") in ("pmc", "pmcid")), None)
    years = [int(d.findtext("year")) for d in meta.findall("pub-date") if (d.findtext("year") or "").isdigit()]
    year = min(years) if years else None
    if not year or year > 2021:
        return None
    sections = []
    abstract = next((a for a in meta.findall("abstract") if a.get("abstract-type") in (None, "", "structured")), None)
    if abstract is not None:
        text = " ".join(_text(p) for p in abstract.iter("p"))
        if len(text.split()) >= 60:
            sections.append({"type": "abstract", "heading": "Abstract", "text": text})
    body = xml_article.find("./body")
    if body is None:
        return None
    for sec in body.findall("./sec"):
        heading = re.sub(r"\s+", " ", "".join((sec.find("title").itertext() if sec.find("title") is not None else ""))).strip()
        kind = classify_heading(heading) if heading else None
        if kind is None and sec.get("sec-type"):
            kind = classify_heading(sec.get("sec-type").replace("|", " and ").replace("-", " "))
        if kind is None:
            continue
        paras = _sec_paragraphs(sec)
        if paras and not (kind == "abstract" and any(x["type"] == "abstract" for x in sections)):
            sections.append({"type": kind, "heading": heading, "text": "\n\n".join(paras)})
    types = {s["type"] for s in sections}
    if "introduction" not in types or not types & {"methods", "results", "discussion"}:
        return None  # not an IMRaD research paper
    countries = []
    for aff in xml_article.iter("aff"):
        c = aff.findtext(".//country") or ""
        if not c:
            text = "".join(aff.itertext()).strip().rstrip(".")
            if "@" in text:
                continue
            tail = re.split(r"[,;]", text)
            c = tail[-1] if tail else ""
        c = re.sub(r"\s+", " ", c.lower()).strip(" .")
        if not c or re.search(r"[a-z]\.[a-z]", c) or re.search(r"\d", c) or len(c) > 40:
            continue  # e-mail addresses, domains, postcodes, whole addresses
        english = any(re.search(r"\b" + re.escape(e) + r"\b", c) for e in ENGLISH_MAJORITY)
        countries.append("english:" + c if english else c)
    flags = {c.startswith("english:") for c in countries}
    non_native = None if not countries or len(flags) > 1 else (not flags.pop())
    countries = [c.removeprefix("english:") for c in countries]
    lic = xml_article.find(".//license")
    license_url = (lic.get("{http://www.w3.org/1999/xlink}href") if lic is not None else None) or ""
    return {
        "pmcid": f"PMC{pmcid}" if pmcid and not str(pmcid).startswith("PMC") else pmcid,
        "year": year,
        "journal": xml_article.findtext(".//journal-title"),
        "license": license_url,
        "countries": sorted(set(countries)),
        "non_native": non_native,
        "sections": sections,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--per-discipline", type=int, default=300, help="Target papers per discipline")
    ap.add_argument("--seed", type=int, default=5)
    ap.add_argument("--out", type=Path, default=PROJECT_ROOT / "data" / "ai_detection" / "datasets" / "pmc_baseline" / "papers.jsonl")
    ap.add_argument("--exclude", type=Path, nargs="*", default=[], help="papers.jsonl files whose papers must not be taken again")
    args = ap.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)

    done = set()
    if args.out.exists():
        for line in args.out.read_text(encoding="utf-8").splitlines():
            done.add(json.loads(line)["pmcid"])
    for path in args.exclude:
        done |= {json.loads(line)["pmcid"] for line in path.read_text(encoding="utf-8").splitlines()}
    counts: Counter = Counter()
    for line in (args.out.read_text(encoding="utf-8").splitlines() if args.out.exists() else []):
        counts[json.loads(line)["discipline"]] += 1

    with args.out.open("a", encoding="utf-8") as fh:
        for disc, query in DISCIPLINES.items():
            if counts[disc] >= args.per_discipline:
                continue
            term = f"{BASE_FILTER} AND {query}"
            res = json.loads(_get("esearch.fcgi", {"db": "pmc", "term": term, "retmax": 0, "retmode": "json"}))
            total = int(res["esearchresult"]["count"])
            # Random pages across the whole result set, not just the top of the relevance ranking
            ids: list[str] = []
            for start in rng.sample(range(0, max(1, min(total, 9000) - 200), 200), k=min(6, max(1, min(total, 9000) // 200))):
                time.sleep(0.4)
                r = json.loads(_get("esearch.fcgi", {"db": "pmc", "term": term, "retmax": 200, "retstart": start, "retmode": "json"}))
                ids.extend(r["esearchresult"]["idlist"])
            rng.shuffle(ids)
            print(f"{disc}: {total} matches, {len(ids)} candidates", flush=True)
            for i in range(0, len(ids), 40):
                if counts[disc] >= args.per_discipline:
                    break
                batch = [x for x in ids[i : i + 40] if f"PMC{x}" not in done]
                if not batch:
                    continue
                time.sleep(0.4)
                xml = _get("efetch.fcgi", {"db": "pmc", "id": ",".join(batch)})
                try:
                    root = ET.fromstring(xml)
                except ET.ParseError:
                    continue
                for art in root.findall("article"):
                    rec = parse_article(art)
                    if not rec or rec["pmcid"] in done:
                        continue
                    rec["discipline"] = disc
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    done.add(rec["pmcid"])
                    counts[disc] += 1
                    if counts[disc] >= args.per_discipline:
                        break
                fh.flush()
                print(f"  {disc}: {counts[disc]}/{args.per_discipline}", flush=True)
    print(f"total papers: {sum(counts.values())} {dict(counts)}")


if __name__ == "__main__":
    main()
