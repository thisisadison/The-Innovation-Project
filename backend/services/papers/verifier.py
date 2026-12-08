"""Check that a downloaded PDF is actually the paper we wanted (not a policy page, supplement, erratum, ...)."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

try:
    from pypdf import PdfReader
except ImportError:  # pragma: no cover
    PdfReader = None  # type: ignore[assignment]

logging.getLogger("pypdf").setLevel(logging.ERROR)

# Verdicts, from best to worst
OK = "OK"                  # DOI found in the PDF, or most of the title is
CHECK = "CHECK"            # plausible but weak evidence: open it and look
UNREADABLE = "UNREADABLE"  # no extractable text (scanned image PDF): open it and look
WRONG = "WRONG"            # clearly a different document

_STOPWORDS = {
    "with", "from", "that", "this", "their", "these", "those", "into", "using", "based", "between",
    "among", "through", "after", "before", "during", "under", "over", "via", "which", "where", "when",
    "study", "analysis", "effect", "effects", "role", "case", "new", "novel", "toward", "towards",
}
_NOTICE_WORDS = ("erratum", "corrigendum", "correction to", "correction:", "retraction", "expression of concern")


@dataclass
class Verification:
    verdict: str
    reason: str
    pages: int | None = None
    title_score: float | None = None


def _title_tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w for w in words if len(w) >= 4 and w not in _STOPWORDS}


def _squash(text: str) -> str:
    """Lowercase and drop all whitespace/hyphenation so DOIs split across lines still match."""
    return re.sub(r"[\s­‐‑-]+", "", text.lower())


def extract_text(path: Path, max_pages: int = 3) -> tuple[str, int | None]:
    if PdfReader is None:
        raise RuntimeError("pypdf is not installed: run `pip install -r requirements.txt`")
    reader = PdfReader(str(path), strict=False)
    pages = len(reader.pages)
    chunks: list[str] = []
    meta = reader.metadata or {}
    for key in ("/Title", "/Subject"):
        if meta.get(key):
            chunks.append(str(meta.get(key)))
    for page in reader.pages[:max_pages]:
        try:
            chunks.append(page.extract_text() or "")
        except Exception:
            continue
    return "\n".join(chunks), pages


def verify_pdf(path: Path | str, doi: str, title: str | None) -> Verification:
    path = Path(path)
    try:
        text, pages = extract_text(path)
    except Exception as exc:
        return Verification(UNREADABLE, f"could not parse PDF ({str(exc)[:80]})")

    if len(text.strip()) < 200:
        return Verification(UNREADABLE, "no extractable text (scanned?) - open and check by eye", pages)

    doi_found = bool(doi) and _squash(doi) in _squash(text)

    score: float | None = None
    want = _title_tokens(title or "")
    if want:
        have = _title_tokens(text)
        score = len(want & have) / len(want)

    head = text[:1500].lower()
    is_notice = any(w in head for w in _NOTICE_WORDS)
    if pages is not None and pages <= 2 and is_notice:
        return Verification(WRONG, "looks like an erratum/correction notice, not the article", pages, score)

    if doi_found and (score is None or score >= 0.3):
        if pages is not None and pages <= 1:
            return Verification(CHECK, "DOI found but only 1 page - may be an abstract/notice", pages, score)
        return Verification(OK, "DOI found in PDF", pages, score)
    if score is not None and score >= 0.7:
        return Verification(OK, f"title match {score:.0%}", pages, score)
    if score is not None and score >= 0.45 or doi_found:
        return Verification(CHECK, f"weak match (title {0 if score is None else score:.0%}, DOI {'yes' if doi_found else 'no'})", pages, score)
    if score is None:
        return Verification(CHECK, "no title to compare and DOI not found", pages, score)
    return Verification(WRONG, f"DOI not found and title match only {score:.0%}", pages, score)
