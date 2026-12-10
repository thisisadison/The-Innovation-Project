"""Stage 6 whole-system test set: 50 unseen papers with edge cases, plus 100 papers for the queue soak.

    python -I scripts/ai_detection/build_stage6_set.py

Everything lands in data/ai_detection/stage6/ (gitignored); raw downloads stay in raw/, test files in files/.
Downloaded content is untrusted: archives are extracted with tarfile's "data" filter, and zip members are read by name
without extracting paths.

Sources (all public, open access, never committed):
  * PMC Open Access, AWS open-data bucket ``pmc-oa-opendata`` (CC BY / CC0 only; PDFs checked against their MD5):
      - soak/: 100 research papers from the stage 5 *test* split (unseen by fitting and calibration)
      - files/: 28 of those, plus reviews, editorials, letters and Spanish/Portuguese articles (2015-2021; type
        confirmed from the article XML, not just the search filter)
      - one supplementary PDF, via the Europe PMC supplementary-files API
  * arXiv (export API + e-print source, 3 s between requests): maths-heavy LaTeX with an external .bib, LaTeX with
    an inline bibliography, and one maths-heavy PDF
  * Made locally: a scanned (image-only) PDF, a truncated PDF, a very short text, plain-text papers, an empty file.
The manifest (manifest.jsonl) records each file's kind and what a correct outcome looks like.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import random
import re
import sys
import tarfile
import time
import urllib.parse
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_eval_set import split_of  # noqa: E402

OUT = ROOT / "data" / "ai_detection" / "stage6"
BUCKET = "https://pmc-oa-opendata.s3.amazonaws.com"
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
UA = {"User-Agent": "innovation-ai-detection-test/0.1"}
BASE_FILTER = '"open access"[filter] AND ("cc by license"[filter] OR "cc0 license"[filter]) AND 2015:2021[pdat]'
OK_LICENCES = {"CC BY", "CC0"}


def get(url: str, timeout: int = 60, tries: int = 3) -> bytes:
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return r.read()
        except Exception:  # noqa: BLE001 - network: retry, then give up
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))
    raise RuntimeError("unreachable")


# ---------------------------------------------------------------------------------------------------------- PMC
def pmc_latest(pmcid: str) -> str | None:
    """Latest version prefix in the bucket, e.g. 'PMC7824055.1'."""
    xml = get(f"{BUCKET}/?list-type=2&prefix={pmcid}.&max-keys=50").decode()
    versions = sorted({int(v) for v in re.findall(rf"<Key>{pmcid}\.(\d+)/", xml)})
    return f"{pmcid}.{versions[-1]}" if versions else None


def pmc_fetch(pmcid: str, dest: Path, want_types: set[str] | None = None, max_year: int = 2021) -> dict | None:
    """Download one article PDF (MD5-checked) if it is OA, CC BY/CC0, <= max_year and of a wanted article type."""
    ver = pmc_latest(pmcid)
    if not ver:
        return None
    meta = json.loads(get(f"{BUCKET}/{ver}/{ver}.json"))
    if not meta.get("is_pmc_openaccess") or meta.get("license_code") not in OK_LICENCES or meta.get("is_retracted"):
        return None
    years = [int(y) for y in re.findall(r"\b(19\d\d|20\d\d)\b", meta.get("citation", ""))]
    if not years or min(years) > max_year or not meta.get("pdf_url"):
        return None
    xml_head = get(f"{BUCKET}/{ver}/{ver}.xml").decode("utf-8", "replace")
    m = re.search(r"<article\b[^>]*>", xml_head)
    tag = m.group(0) if m else ""
    atype = (re.search(r'article-type="([^"]+)"', tag) or [None, ""])[1]
    lang = (re.search(r'xml:lang="([^"]+)"', tag) or [None, "en"])[1]
    if want_types and atype not in want_types:
        return None
    pdf = get(f"{BUCKET}/{ver}/{ver}.pdf", timeout=120)
    md5 = re.search(r"md5=([0-9a-f]{32})", meta["pdf_url"])
    if md5 and hashlib.md5(pdf).hexdigest() != md5.group(1):
        print(f"  {pmcid}: MD5 mismatch, skipped")
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(pdf)
    supp = re.findall(r'<supplementary-material\b[^>]*xlink:href="([^"]+\.pdf)"', xml_head, flags=re.I)
    return {"pmcid": pmcid, "version": ver, "doi": meta.get("doi"), "title": meta.get("title"),
            "licence": meta["license_code"], "article_type": atype, "lang": lang, "year": min(years),
            "supplement_pdfs": supp, "bytes": len(pdf)}


def esearch(term: str, retmax: int = 200) -> list[str]:
    q = urllib.parse.urlencode({"db": "pmc", "term": term, "retmax": retmax, "tool": "innovation-ai-detection"})
    xml = get(f"{EUTILS}?{q}").decode()
    time.sleep(0.4)
    return [f"PMC{i}" for i in re.findall(r"<Id>(\d+)</Id>", xml)]


def europepmc_supplement(pmcid: str, wanted: list[str]) -> bytes | None:
    data = get(f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/supplementaryFiles", timeout=120)
    if not data.startswith(b"PK"):
        return None
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".pdf") and not n.endswith("/")]
        names.sort(key=lambda n: (Path(n).name not in wanted, n))
        for n in names:
            if z.getinfo(n).file_size < 40 * 1024 * 1024:
                return z.read(n)
    return None


# -------------------------------------------------------------------------------------------------------- arXiv
def arxiv_ids(category: str, n: int) -> list[str]:
    q = urllib.parse.urlencode({"search_query": f"cat:{category} AND submittedDate:[201901010000 TO 202112312359]",
                                "start": 0, "max_results": n, "sortBy": "submittedDate", "sortOrder": "ascending"})
    xml = get(f"https://export.arxiv.org/api/query?{q}").decode()
    time.sleep(3)
    return re.findall(r"<id>https?://arxiv\.org/abs/([^<v]+)v\d+</id>", xml)


def arxiv_source(aid: str, workdir: Path) -> Path | None:
    """Download and safely extract an e-print; return the main .tex (the one with \\documentclass)."""
    data = get(f"https://arxiv.org/e-print/{aid}", timeout=120)
    time.sleep(3)
    d = workdir / aid.replace("/", "_")
    d.mkdir(parents=True, exist_ok=True)
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as t:
            t.extractall(d, filter="data")
    except tarfile.ReadError:
        import gzip

        try:
            (d / "main.tex").write_bytes(gzip.decompress(data))
        except OSError:
            return None
    mains = [p for p in d.rglob("*.tex") if "\\documentclass" in p.read_text(encoding="utf-8", errors="replace")]
    return max(mains, key=lambda p: p.stat().st_size) if mains else None


# ------------------------------------------------------------------------------------------------- local edge cases
def rasterise(src: Path, dest: Path, dpi: int = 150) -> None:
    import pymupdf

    with pymupdf.open(src) as doc, pymupdf.open() as out:
        for page in doc:
            pix = page.get_pixmap(dpi=dpi)
            p = out.new_page(width=page.rect.width, height=page.rect.height)
            p.insert_image(p.rect, pixmap=pix)
        out.save(dest)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--soak", type=int, default=100)
    ap.add_argument("--seed", type=int, default=6)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    files, soak, raw = OUT / "files", OUT / "soak", OUT / "raw"
    for d in (files, soak, raw):
        d.mkdir(parents=True, exist_ok=True)
    manifest: list[dict] = []

    def add(path: Path, kind: str, expect: str, **meta) -> None:
        manifest.append({"file": path.name, "kind": kind, "expect": expect, **meta})

    # 1. Unseen PMC research papers (stage 5 test split), stratified by discipline
    papers = [json.loads(line) for line in
              (ROOT / "data/ai_detection/datasets/pmc_baseline/papers.jsonl").read_text(encoding="utf-8").splitlines()]
    by_disc: dict[str, list[dict]] = defaultdict(list)
    for p in papers:
        if split_of(p["pmcid"], [("fit", 0.5), ("calib", 0.25), ("test", 0.25)]) == "test":
            by_disc[p["discipline"]].append(p)
    for v in by_disc.values():
        rng.shuffle(v)
    picked: list[tuple[dict, dict]] = []
    while len(picked) < args.soak and any(by_disc.values()):
        for disc in sorted(by_disc):
            if by_disc[disc] and len(picked) < args.soak:
                p = by_disc[disc].pop()
                dest = soak / f"{p['pmcid']}.pdf"
                try:
                    meta = dest.exists() and {"pmcid": p["pmcid"], "supplement_pdfs": []} or pmc_fetch(p["pmcid"], dest)
                except Exception as exc:  # noqa: BLE001
                    print(f"  {p['pmcid']}: {exc}")
                    meta = None
                if meta:
                    picked.append((p, meta))
        print(f"soak: {len(picked)}/{args.soak}", flush=True)
    for p, meta in picked[:28]:
        dest = files / f"{p['pmcid']}.pdf"
        dest.write_bytes((soak / dest.name).read_bytes())
        add(dest, "research", "scored; expected Low (pre-2022 human paper)", pmcid=p["pmcid"], discipline=p["discipline"],
            non_native=p["non_native"], source="PMC OA (test split)")

    # 2. Other article types and languages
    wanted = [
        ("review", {"review-article"}, 'review[pt]', 4, "scored; expected Low (human review, genre not calibrated)"),
        ("editorial", {"editorial", "article-commentary"}, '(editorial[pt] OR comment[pt])', 3,
         "scored or short-section warnings; expected Low"),
        ("letter", {"letter", "correspondence", "brief-report"}, 'letter[pt]', 2,
         "short: few sections scored, clear short-text warnings"),
        ("non_english", None, '(spanish[la] OR portuguese[la])', 2,
         "warning that the text is not English (scores unreliable)"),
    ]
    for kind, types, term, n, expect in wanted:
        ids = esearch(f"{BASE_FILTER} AND {term}")
        rng.shuffle(ids)
        got = 0
        for pmcid in ids:
            if got >= n:
                break
            dest = files / f"{kind}_{pmcid}.pdf"
            try:
                meta = pmc_fetch(pmcid, dest, want_types=types)
            except Exception as exc:  # noqa: BLE001
                print(f"  {pmcid}: {exc}")
                continue
            if not meta or (kind == "non_english" and meta["lang"] in ("en", "")):
                dest.unlink(missing_ok=True)
                continue
            add(dest, kind, expect, pmcid=pmcid, article_type=meta["article_type"], lang=meta["lang"],
                year=meta["year"], source="PMC OA")
            got += 1
        print(f"{kind}: {got}/{n}", flush=True)

    # 3. A supplementary PDF uploaded by mistake
    for p, meta in picked[28:] + picked[:28]:
        try:
            m = meta if meta.get("supplement_pdfs") else pmc_fetch(p["pmcid"], raw / "tmp.pdf")
        except Exception:  # noqa: BLE001
            continue
        if not m or not m.get("supplement_pdfs"):
            continue
        try:
            pdf = europepmc_supplement(p["pmcid"], [Path(s).name for s in m["supplement_pdfs"]])
        except Exception as exc:  # noqa: BLE001
            print(f"  supplement {p['pmcid']}: {exc}")
            continue
        if pdf and pdf.startswith(b"%PDF"):
            dest = files / f"supplement_{p['pmcid']}.pdf"
            dest.write_bytes(pdf)
            add(dest, "supplement", "little or no IMRaD prose: clear 'too little prose' / no-sections messages",
                pmcid=p["pmcid"], source="Europe PMC supplementary files")
            break
    (raw / "tmp.pdf").unlink(missing_ok=True)

    # 4. arXiv: maths-heavy LaTeX (external .bib and inline bibliography) and one maths-heavy PDF
    need = {"latex_bib": 2, "latex_inline": 1}
    for cat in ("math.AP", "math.PR", "hep-th", "math.CO"):
        if not any(need.values()):
            break
        for aid in arxiv_ids(cat, 12):
            if not any(need.values()):
                break
            try:
                main_tex = arxiv_source(aid, raw / "arxiv")
            except Exception as exc:  # noqa: BLE001
                print(f"  arXiv {aid}: {exc}")
                continue
            if not main_tex:
                continue
            tex = main_tex.read_text(encoding="utf-8", errors="replace")
            kind = ("latex_bib" if re.search(r"\\bibliography\{", tex) else
                    "latex_inline" if "\\begin{thebibliography}" in tex else None)
            if kind and need[kind] > 0:
                dest = files / f"{kind}_{aid.replace('/', '_')}.tex"
                dest.write_text(tex, encoding="utf-8")
                expect = ("scored; references missing (external .bib not uploaded) with a clear warning"
                          if kind == "latex_bib" else "scored; references extracted from thebibliography")
                add(dest, kind, expect, arxiv=aid, category=cat, source="arXiv e-print")
                need[kind] -= 1
    math_id = next((m["arxiv"] for m in manifest if m["kind"] == "latex_bib"), None)
    if math_id:
        dest = files / f"math_pdf_{math_id.replace('/', '_')}.pdf"
        data = get(f"https://arxiv.org/pdf/{math_id}", timeout=120)
        if data.startswith(b"%PDF"):
            dest.write_bytes(data)
            add(dest, "math_pdf", "scored; equations stripped, no crash", arxiv=math_id, source="arXiv PDF")

    # 5. Made locally
    base = files / f"{picked[0][0]['pmcid']}.pdf"
    rasterise(base, files / "scanned_copy.pdf")
    add(files / "scanned_copy.pdf", "scanned", "clear message: no text layer (scanned), nothing scored",
        derived_from=base.name)
    data = base.read_bytes()
    (files / "truncated.pdf").write_bytes(data[: len(data) // 3])
    add(files / "truncated.pdf", "truncated", "fails with a clear 'could not read this PDF' message",
        derived_from=base.name)
    tp = picked[1][0]
    abstract = next((s["text"] for s in tp["sections"] if s["type"] == "abstract"), "")
    (files / "short.txt").write_text(" ".join(abstract.split()[:120]), encoding="utf-8")
    add(files / "short.txt", "short_text", "scored at most one chunk; short-text warning", derived_from=tp["pmcid"])
    for p, _ in picked[2:4]:
        heads = {"abstract": "Abstract", "introduction": "Introduction", "methods": "Methods", "results": "Results",
                 "discussion": "Discussion", "conclusion": "Conclusions"}
        body = "\n\n".join(f"{heads[s['type']]}\n\n{s['text']}" for s in p["sections"] if s["type"] in heads)
        dest = files / f"text_{p['pmcid']}.txt"
        dest.write_text(f"{p.get('title', '')}\n\n{body}", encoding="utf-8")
        add(dest, "plain_text", "scored; expected Low", pmcid=p["pmcid"])
    (files / "empty.txt").write_text("", encoding="utf-8")
    add(files / "empty.txt", "empty", "rejected at upload: 400 'Uploaded file is empty.'")

    (OUT / "manifest.jsonl").write_text("\n".join(json.dumps(m) for m in manifest) + "\n", encoding="utf-8")
    (OUT / "soak.txt").write_text("\n".join(f"{p['pmcid']}.pdf" for p, _ in picked) + "\n", encoding="utf-8")
    kinds = defaultdict(int)
    for m in manifest:
        kinds[m["kind"]] += 1
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file()) / 1e6
    print(f"\n{len(manifest)} test files, {len(picked)} soak papers, {size:.0f} MB -> {OUT}\n{dict(kinds)}")


if __name__ == "__main__":
    main()
