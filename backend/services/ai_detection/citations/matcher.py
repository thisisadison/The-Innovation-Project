"""Compare a looked-up record with the reference as written, and decide Verified / Unverified / Mismatch.

The rule that matters most: **a genuine reference must never come out Mismatch.** So comparisons are made against
the *raw* reference text (not a parsed title, which may be wrong), hyphenation and spacing are ignored, and Mismatch
needs several independent signals to disagree at once. Anything in between is Unverified, which the UI shows neutrally.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from backend.services.ai_detection.citations.extract import Reference, ascii_fold
from backend.services.ai_detection.citations.lookup import Work

VERIFIED = "verified"
UNVERIFIED = "unverified"
MISMATCH = "mismatch"

_STOP = {
    "the", "and", "for", "with", "from", "that", "this", "into", "using", "based", "between", "among", "through",
    "after", "before", "during", "under", "over", "via", "which", "where", "when", "their", "these", "those", "its",
    "are", "was", "were", "has", "have", "not", "but", "can", "our", "new", "towards", "toward", "about", "than",
}
# Work types whose own title often differs from what a reference cites (the book or proceedings it is part of)
PART_TYPES = {"book-chapter", "book-section", "book-part", "proceedings-article", "reference-entry", "component",
              "posted-content", "other", "paratext", "peer-review"}
BOOK_TYPES = {"book", "monograph", "edited-book", "reference-book", "book-set", "book-series", "proceedings", "book-chapter",
              "book-section", "book-part", "dissertation", "report", "standard", "dataset"}


def normalise(text: str) -> str:
    return ascii_fold(unicodedata.normalize("NFKC", text or "")).lower()


def squash(text: str) -> str:
    """Lowercase alphanumerics only: immune to hyphenation ("Mas-tering"), spacing and punctuation."""
    return re.sub(r"[^a-z0-9]", "", normalise(text))


def title_tokens(text: str) -> list[str]:
    toks = [t for t in re.findall(r"[a-z0-9]+", normalise(text)) if t not in _STOP]
    long = [t for t in toks if len(t) >= 4]
    return long if len(long) >= 3 else [t for t in toks if len(t) >= 3]


def coverage(title: str | None, raw: str) -> tuple[float, int]:
    """Share of the record title's significant words that appear in the raw reference (and how many words)."""
    toks = title_tokens(title or "")
    if not toks:
        return 0.0, 0
    hay = squash(raw)
    return sum(1 for t in toks if t in hay) / len(toks), len(toks)


def reverse_coverage(ref_title: str | None, work_title: str | None) -> float:
    toks = title_tokens(ref_title or "")
    if not toks or not work_title:
        return 0.0
    hay = squash(work_title)
    return sum(1 for t in toks if t in hay) / len(toks)


def author_hit(work: Work, raw: str) -> bool:
    words = set(re.findall(r"[a-z]+", normalise(raw)))
    hay = squash(raw)
    for name in work.authors[:6]:
        n = normalise(name)
        parts = [p for p in re.findall(r"[a-z]+", n) if len(p) >= 2]
        if not parts:
            continue
        last = parts[-1]
        if last in words or (len(last) >= 5 and last in hay) or (len(parts) > 1 and "".join(parts) in hay):
            return True
    return False


def year_agrees(work: Work, ref: Reference) -> bool | None:
    """True/False when both sides have a year (±1 for online-first vs print), None when either is missing."""
    if not work.year or not ref.years:
        return None
    return any(abs(y - work.year) <= 1 for y in ref.years)


@dataclass
class Comparison:
    title_cov: float
    title_words: int
    container_cov: float
    author: bool
    year: bool | None

    def as_dict(self) -> dict[str, Any]:
        return {"title_cov": round(self.title_cov, 2), "container_cov": round(self.container_cov, 2),
                "author": self.author, "year": self.year}


def compare(ref: Reference, work: Work) -> Comparison:
    tcov, n = coverage(work.title, ref.raw_text)
    ccov = coverage(work.container, ref.raw_text)[0] if work.container else 0.0
    return Comparison(tcov, n, ccov, author_hit(work, ref.raw_text), year_agrees(work, ref))


def agrees(c: Comparison) -> bool:
    """Enough agreement to call the record the cited work."""
    return c.title_cov >= 0.75 or (c.title_cov >= 0.4 and (c.author or c.year is True)) or (c.author and c.year is True)


def _ref_has_substance(ref: Reference) -> bool:
    """A reference with almost no text besides its DOI can't contradict anything."""
    stripped = re.sub(r"\S*10\.\d{4,9}/\S+|https?://\S+", " ", ref.raw_text)
    return len(title_tokens(stripped)) >= 6


def judge_doi_record(ref: Reference, work: Work) -> tuple[str, str, Comparison]:
    """The cited DOI resolved to ``work``: does the reference describe it?"""
    c = compare(ref, work)
    part = (work.type or "") in PART_TYPES
    if agrees(c) or (part and c.container_cov >= 0.6):
        return VERIFIED, f"DOI resolves to the cited work ({work.source})", c
    clearly_different = (
        c.title_cov < 0.25
        and c.title_words >= 3
        and not c.author  # (years are not used: a ±1 year coincidence is common and proves nothing)
        and not part
        and _ref_has_substance(ref)
        and not ref.non_english
    )
    if clearly_different:
        who = ", ".join(work.authors[:2]) or "unknown authors"
        return MISMATCH, f"DOI resolves to a different work: “{(work.title or '')[:140]}” ({who}, {work.year or 'n.d.'})", c
    return UNVERIFIED, "DOI resolves, but the reference only partly matches its record", c


def judge_search_hit(ref: Reference, work: Work) -> tuple[str, str, Comparison]:
    """A title search returned ``work`` for a reference without a usable DOI."""
    c = compare(ref, work)
    if c.title_words >= 3 and (
        (c.title_cov >= 0.8 and (c.author or c.year is True)) or (c.title_cov >= 0.6 and c.author and c.year is True)
    ):
        return VERIFIED, f"Found by title ({work.source})", c
    rev = reverse_coverage(ref.title, work.title)
    same_title_other_people = (
        c.title_cov >= 0.9
        and rev >= 0.85
        and c.title_words >= 6
        and not c.author
        and c.year is False
        and bool(work.authors)
        and not ref.looks_like_book
        and (work.type or "") not in BOOK_TYPES
        and not ref.non_english
    )
    if same_title_other_people:
        who = ", ".join(work.authors[:2])
        return MISMATCH, f"This title exists, but by different authors and year ({who}, {work.year})", c
    return UNVERIFIED, "No confident match found", c
