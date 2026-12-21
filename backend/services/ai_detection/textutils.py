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


# words() sees Latin letters only, and must stay so: the detectors were calibrated on it. Chinese, Japanese and Korean
# count per character; Cyrillic and Arabic per word.
_OTHER_SCRIPT_RE = re.compile(
    "[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff]|[\u0400-\u052f]+|[\u0600-\u06ff]+"
)


def text_size(text: str) -> int:
    """Length in words, whatever the script. For English it is ``word_count``."""
    return max(word_count(text), len(_OTHER_SCRIPT_RE.findall(text)))


def in_other_script(text: str) -> bool:
    """True when the text is mainly in a script without Latin letters."""
    return text_size(text) > word_count(text)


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
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # A soft hyphen at a line end marks a word broken across lines ("investi\u00ad\ngations"): rejoin it.
    text = re.sub("\u00ad[ \t]*\n[ \t]*", "", text)
    # Zero-width characters and soft hyphens (common in publisher PDFs, e.g. inside DOIs) carry no text.
    text = re.sub("[\u200b\u200c\u200d\u2060\ufeff\u00ad]", "", text)
    # No-break, em/en, thin and other typographic spaces are plain spaces.
    text = re.sub("[\u00a0\u2000-\u200a\u202f\u205f\u3000]", " ", text)
    text = re.sub(r"[ \t\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def dehyphenate(text: str) -> str:
    """Join words broken across lines by a hyphen ("analy-\\nsis" -> "analysis")."""
    return re.sub(r"([a-z])-\n([a-z])", r"\1\2", text)


# Typography that says how a file was typeset, not who wrote it. The calibration data confounds it with the label
# (PMC human text mostly has curly quotes and en dashes; the AI sets mostly straight ones), so detectors only ever see
# one canonical form. Em dashes are kept: they are a writing choice, not a typesetting one.
_SCORING_MAP = str.maketrans({
    "\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st",
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'", "\u2032": "'", "\u00b4": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"', "\u2033": '"',
    "\u2013": "-", "\u2010": "-", "\u2011": "-", "\u2212": "-",
})


def scoring_text(text: str) -> str:
    """Ligatures, quotes and hyphen-like dashes in one canonical form."""
    return text.translate(_SCORING_MAP)


# Bumped whenever what detectors see changes; a fusion fitted on another input version is refused (no version key
# in a fusion means input-v1: raw chunk text).
SCORING_INPUT_VERSION = "input-v2"
_SENTENCE_END_RE = re.compile(r"[.!?][\"')\]]*$")


def scoring_view(text: str) -> str:
    """The text as detectors see it (input-v2): canonical typography, and no half-sentence at either end.

    A passage that starts or ends mid-sentence (a chunk or column break) swings the encoder's score; the fragment
    is dropped when at least 50 words remain. The passage keeps its offsets for display; only the scored text changes.
    """
    ss = sentences(scoring_text(text))
    if len(ss) > 2 and ss[0][:1].islower() and word_count(" ".join(ss[1:])) >= 50:
        ss = ss[1:]
    if len(ss) > 2 and not _SENTENCE_END_RE.search(ss[-1]) and word_count(" ".join(ss[:-1])) >= 50:
        ss = ss[:-1]
    return " ".join(ss) or scoring_text(text)


_TERMINAL_RE = re.compile(r"[.!?:;][\"'\u2019\u201d)\]]*$")


def rejoin_split_paragraphs(paragraphs: list[str]) -> list[str]:
    """Rejoin paragraphs that PDF extraction split mid-sentence at a column or page break.

    A paragraph is continued by the next one when it does not end a sentence and either the next starts in lower
    case or it is itself too long to be a heading (25+ words). Headings and captions are left alone.
    """
    out: list[str] = []
    for para in paragraphs:
        if out and not _TERMINAL_RE.search(out[-1].rstrip()):
            prev = out[-1].rstrip()
            if prev.endswith("-") and para[:1].islower():
                out[-1] = prev[:-1] + para
                continue
            if para[:1].islower() or word_count(prev) >= 25:
                out[-1] = prev + " " + para
                continue
        out.append(para)
    return out


def unwrap_paragraphs(text: str) -> str:
    """Join hard-wrapped lines inside paragraphs; paragraphs are separated by blank lines."""
    paras = [re.sub(r"\s*\n\s*", " ", p).strip() for p in re.split(r"\n\s*\n", text)]
    return "\n\n".join(p for p in paras if p)


# Common English function words that are rare in other languages written in Latin script ("a", "as", "no" are
# left out: they are also Spanish/Portuguese words).
_EN_FUNCTION_WORDS = frozenset(
    "the of and to in is that for with by on are was were be this from at an which these have has or not been "
    "their it its we our between than more also such using used".split()
)
ENGLISH_MIN_SHARE = 0.05  # PMC English sections: median 0.30, 99.9% above 0.074; Spanish/Portuguese prose 0.00-0.01


def english_share(text: str) -> float | None:
    """Share of English function words among the words of ``text``; None under 30 words (too short to judge)."""
    if in_other_script(text):
        return 0.0
    words = re.findall(r"[a-zà-ÿ]+", text.lower())
    if len(words) < 30:
        return None
    return sum(w in _EN_FUNCTION_WORDS for w in words) / len(words)
