"""Small, dependency-free text helpers: words, sentences, cleanup."""

from __future__ import annotations

import re

_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'\-]*[A-Za-z]|[A-Za-z]")

# Abbreviations common in scientific prose that end with a period but do not end a sentence.
_ABBREVIATIONS = (
    "et al", "e.g", "i.e", "fig", "figs", "eq", "eqs", "ref", "refs", "no", "vol", "vs", "approx", "ca", "cf",
    "dr", "prof", "mr", "mrs", "ms", "st", "sec", "tab", "suppl", "resp", "incl", "etc", "al", "jan", "feb", "mar",
    "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec", "inc", "ltd", "co", "corp", "min", "max",
)
_ABBR_RE = re.compile(r"\b(" + "|".join(re.escape(a) for a in _ABBREVIATIONS) + r")\.", re.IGNORECASE)
_PLACEHOLDER = "․"  # ONE DOT LEADER: stands in for protected periods while splitting

_SENT_SPLIT_RE = re.compile(r"(?<=[.!?])[\"')\]]*\s+(?=[\"'(\[]?[A-Z0-9])")


def words(text: str) -> list[str]:
    return _WORD_RE.findall(text)


def word_count(text: str) -> int:
    return len(words(text))


def sentences(text: str) -> list[str]:
    """Split prose into sentences, protecting abbreviations, initials and decimals."""
    t = re.sub(r"\s+", " ", text).strip()
    if not t:
        return []
    t = _ABBR_RE.sub(lambda m: m.group(1) + _PLACEHOLDER, t)
    t = re.sub(r"(?<=\d)\.(?=\d)", _PLACEHOLDER, t)            # 3.14
    t = re.sub(r"\b([A-Z])\.(?=\s?[A-Z])", r"\1" + _PLACEHOLDER, t)  # J. K. Smith
    parts = _SENT_SPLIT_RE.split(t)
    return [p.replace(_PLACEHOLDER, ".").strip() for p in parts if p.strip()]


def normalize_whitespace(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace(" ", " ")
    text = re.sub(r"[ \t\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def dehyphenate(text: str) -> str:
    """Join words broken across lines by a hyphen ("analy-\\nsis" -> "analysis")."""
    return re.sub(r"([a-z])-\n([a-z])", r"\1\2", text)


def unwrap_paragraphs(text: str) -> str:
    """Join hard-wrapped lines inside paragraphs; paragraphs are separated by blank lines."""
    paras = [re.sub(r"\s*\n\s*", " ", p).strip() for p in re.split(r"\n\s*\n", text)]
    return "\n\n".join(p for p in paras if p)
