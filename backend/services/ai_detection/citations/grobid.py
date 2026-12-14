"""Reference extraction with GROBID (optional; used when GROBID_URL is set and the input is a PDF).

GROBID parses a PDF's bibliography into structured TEI far more reliably than text heuristics. It is a separate
service (e.g. ``docker run -p 8070:8070 grobid/grobid:0.8.1``); the manuscript PDF is sent to *that* server, so
point GROBID_URL only at an instance you control. Any failure falls back to the text splitter.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Callable

from backend.services.ai_detection.citations.extract import (
    Reference, ascii_fold, clean_doi, doi_candidates, parse_reference,
)

TEI = {"tei": "http://www.tei-c.org/ns/1.0"}
# (url, pdf_bytes, data, timeout) -> TEI XML text
HttpPost = Callable[[str, bytes, dict[str, str], float], str]


def requests_post(url: str, pdf: bytes, data: dict[str, str], timeout: float) -> str:
    import requests

    r = requests.post(url, files={"input": ("manuscript.pdf", pdf, "application/pdf")}, data=data, timeout=timeout)
    r.raise_for_status()
    return r.text


def _text(el: ET.Element | None) -> str:
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip() if el is not None else ""


def parse_tei(tei: str) -> list[Reference]:
    root = ET.fromstring(tei)
    refs: list[Reference] = []
    for bs in root.iter("{http://www.tei-c.org/ns/1.0}biblStruct"):
        raw = _text(bs.find("tei:note[@type='raw_reference']", TEI))
        title = _text(bs.find("tei:analytic/tei:title", TEI)) or _text(bs.find("tei:monogr/tei:title", TEI))
        surnames = [ascii_fold(_text(s)) for s in bs.findall(".//tei:author/tei:persName/tei:surname", TEI)]
        when = bs.find(".//tei:monogr/tei:imprint/tei:date", TEI)
        year = None
        if when is not None:
            m = re.search(r"(19|20)\d{2}", when.get("when", "") or _text(when))
            year = int(m.group(0)) if m else None
        doi_el = bs.find(".//tei:idno[@type='DOI']", TEI)
        arxiv_el = bs.find(".//tei:idno[@type='arXiv']", TEI)
        if not raw:  # older GROBID or includeRawCitations=0: rebuild a reference string from the fields
            parts = [", ".join(surnames), f"({year})" if year else "", title,
                     _text(bs.find("tei:monogr/tei:title", TEI)) if bs.find("tei:analytic", TEI) is not None else ""]
            raw = ". ".join(p for p in parts if p)
            if doi_el is not None:
                raw += f". doi:{_text(doi_el)}"
        if len(raw) < 15:
            continue
        ref = parse_reference(len(refs), raw)
        # Prefer GROBID's structured fields over the text heuristics
        if doi_el is not None and _text(doi_el):
            doi = clean_doi(_text(doi_el))
            ref.doi = doi
            ref.doi_candidates = [doi] + [d for d in doi_candidates(raw) if d != doi]
        if arxiv_el is not None and _text(arxiv_el):
            ref.arxiv_id = re.sub(r"^arxiv:", "", _text(arxiv_el), flags=re.I).split("v")[0]
        if title:
            ref.title = title
        if surnames:
            ref.surnames = surnames[:6]
        if year and year not in ref.years:
            ref.years = sorted(set(ref.years) | {year})
        refs.append(ref)
    return refs


def extract_references_grobid(
    path: Path | str, grobid_url: str, *, timeout: float = 120.0, http_post: HttpPost | None = None
) -> list[Reference]:
    post = http_post or requests_post
    tei = post(
        grobid_url.rstrip("/") + "/api/processReferences",
        Path(path).read_bytes(),
        {"consolidateCitations": "0", "includeRawCitations": "1"},
        timeout,
    )
    return parse_tei(tei)
