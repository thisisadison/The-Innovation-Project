"""Split a References section into entries and pull out DOIs.

Milestone 1 only extracts. Milestone 3 adds lookups (CrossRef / OpenAlex / Semantic Scholar) and the
Verified / Unverified / Mismatch matcher.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s\"<>{}]+", re.IGNORECASE)
_BRACKET_NUM_RE = re.compile(r"\[\d{1,3}\]\s*")
_DOTTED_NUM_RE = re.compile(r"(?:^|(?<=[.\s]))(\d{1,3})\.\s+(?=[A-ZÀ-ɏ])")


@dataclass
class Reference:
    position: int
    raw_text: str
    doi: str | None


def clean_doi(raw: str) -> str:
    doi = raw.strip().rstrip(".,;:)]}>'\"")
    # Unbalanced trailing ")" is punctuation; balanced parentheses can be part of a DOI.
    while doi.endswith(")") and doi.count("(") < doi.count(")"):
        doi = doi[:-1]
    return doi.lower()


def find_doi(text: str) -> str | None:
    squashed = re.sub(r"(10\.\d{4,9}/)\s+", r"\1", text)  # DOI broken after the slash by line wrapping
    m = DOI_RE.search(squashed)
    return clean_doi(m.group(0)) if m else None


def _split_paragraph(para: str) -> list[str]:
    if len(_BRACKET_NUM_RE.findall(para)) >= 2:
        parts = _BRACKET_NUM_RE.split(para)
        return [p.strip() for p in parts if p.strip()]
    starts = [m.start() for m in _DOTTED_NUM_RE.finditer(para)]
    if len(starts) >= 2:
        bounds = starts + [len(para)]
        head = para[: starts[0]].strip()
        parts = [para[bounds[i]: bounds[i + 1]].strip() for i in range(len(starts))]
        parts = [re.sub(r"^\d{1,3}\.\s+", "", p) for p in parts]
        return ([head] if head else []) + parts
    return [para.strip()]


def split_references(paragraphs: list[str]) -> list[Reference]:
    entries: list[str] = []
    for para in paragraphs:
        entries.extend(_split_paragraph(para))
    refs = []
    for entry in entries:
        entry = re.sub(r"^\[?\d{1,3}[\].]\s*", "", entry).strip()
        if len(entry) < 15:
            continue
        refs.append(Reference(len(refs), entry, find_doi(entry)))
    return refs
