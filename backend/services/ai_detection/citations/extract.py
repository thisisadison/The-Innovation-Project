"""Split a References section into entries and pull out the fields the lookups need.

PDF text arrives in awkward pieces: a hanging-indent reference list often comes out as one block for an entry's first
line and another for the rest, numbered lists can be run together into one paragraph, and DOIs get broken at line
ends ("10. 1016/..." or "s00442-\\n004-..."). This module puts entries back together and parses each one only as far
as the matcher needs (DOI, arXiv id, years, a title guess, author surnames, and whether it looks like a book or a
non-English source). It never needs a perfect parse: the matcher compares a looked-up record against the *raw*
reference text, so a bad title guess costs recall (an Unverified), not a false Mismatch.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s\"<>{}]+", re.IGNORECASE)
# "arXiv:2303.08774", and links: "arxiv.org/abs/2303.08774", ".../pdf/2303.08774v2", which PDFs often break with spaces
ARXIV_RE = re.compile(
    r"arxiv(?:\s?\.\s?org\s?/\s?(?:abs|pdf)\s?/\s?|[:\s]*(?:abs/)?)(\d{4}\.\d{4,5})(?:v\d+)?", re.IGNORECASE
)
YEAR_RE = re.compile(r"(?<!\d)((?:19|20)\d{2})(?:[a-z])?(?!\d)")
_BRACKET_NUM_RE = re.compile(r"\[\d{1,3}\]\s*")
_DOTTED_NUM_RE = re.compile(r"(?:^|(?<=[.\s]))(\d{1,3})\.\s+(?=[A-ZÀ-ɏ])")
_LEADING_MARKER_RE = re.compile(r"^\s*(?:\[\d{1,3}\]|\d{1,3}\.)\s+")

_PARTICLE = r"(?:(?:van|von|de|der|den|del|della|da|di|du|la|le|ten|ter|el|al|bin|dos|das)\s)*"
_UP = "A-ZÀ-ÞĀĂĄĆČĎĐĒĘĚĞĪŁŃŇŌŐŒŘŚŞŠŢŤŪŮŰŹŻŽ"
_NAME = rf"[{_UP}][\w'’\-]+"
_AUTHOR_START_RE = re.compile(
    rf"^{_PARTICLE}{_NAME}(?:[ \-]{_NAME})?,?\s(?:[A-ZÀ-Þ]\.|[A-ZÀ-Þ]{{1,3}}[,.\s]|[A-ZÀ-Þ][a-z]+[,\s])"  # Smith, J. / Smith JA, / Smith, John
)
_ORG_START_RE = re.compile(r"^[A-ZÀ-Þ][\w&\-]*(?:\s[A-Za-z&][\w&\-]*){0,6}(?:\.\s|\s\((?:19|20)\d{2})")
_INITIALS_FIRST_RE = re.compile(r"^(?:[A-ZÀ-Þ]\.\s?){1,3}\s?" + _NAME)  # IEEE style: "A. Smith, ..."

_BOOK_HINTS = re.compile(
    r"\b(?:press(?!,\s[A-Z]\.)|publishers?|publishing|edition|ed\.|eds\.|editors?|isbn|in:\s|in\s[A-Z][\w.]*\s(?:\(eds?\.?\)|ed\.)|"
    r"proceedings|proc\.|conference|symposium|workshop|thesis|dissertation|report|handbook|chapter|pp\.\s*\d|"
    r"springer|elsevier|wiley|routledge|cambridge university|oxford university|crc|academic press)\b",
    re.IGNORECASE,
)
_ARXIV_HINT = re.compile(r"\barxiv\b|\bpreprint\b|biorxiv|medrxiv|ssrn|research square", re.IGNORECASE)


@dataclass
class Reference:
    position: int
    raw_text: str
    doi: str | None
    doi_candidates: list[str] = field(default_factory=list)  # most likely first; repairs of line-broken DOIs
    arxiv_id: str | None = None
    years: list[int] = field(default_factory=list)
    title: str | None = None
    surnames: list[str] = field(default_factory=list)
    looks_like_book: bool = False
    looks_like_preprint: bool = False
    non_english: bool = False
    has_url: bool = False


# ---------------------------------------------------------------------------------------------------------------
# DOIs
# ---------------------------------------------------------------------------------------------------------------

def clean_doi(raw: str) -> str:
    doi = raw.strip().rstrip(".,;:)]}>'\"")
    # Unbalanced trailing ")" is punctuation; balanced parentheses can be part of a DOI.
    while doi.endswith(")") and doi.count("(") < doi.count(")"):
        doi = doi[:-1]
    return doi.lower()


def _squash_doi_breaks(text: str) -> str:
    text = re.sub(r"\b10\.\s+(\d{4,9}/)", r"10.\1", text)  # "10. 1016/..."
    return re.sub(r"(10\.\d{4,9}/)\s+", r"\1", text)  # "10.1093/ nar/..."


def doi_candidates(text: str) -> list[str]:
    """DOIs in ``text``, each followed by a repaired version when it looks cut by a line break."""
    squashed = _squash_doi_breaks(text)
    out: list[str] = []
    for m in DOI_RE.finditer(squashed):
        base = clean_doi(m.group(0))
        raw = m.group(0)
        tail = squashed[m.end():]
        joined = None
        nxt = re.match(r"\s+([^\s\"<>{}]+)", tail)
        if nxt:
            piece = nxt.group(1)
            if (raw.endswith(("-", "/", "_")) and re.match(r"[0-9a-z(]", piece)) or (
                raw.endswith(".") and re.match(r"\d", piece)
            ):
                joined = clean_doi(raw + piece)
        # "...31012.(in spanish)" with the space lost: also try the DOI without a trailing word in parentheses
        trimmed = re.sub(r"\.?\([a-z][a-z\s]*\)?$", "", base)
        for d in ([joined] if joined else []) + [base] + ([trimmed] if trimmed != base else []):
            if d and d not in out and "/" in d and len(d.split("/", 1)[1]) >= 2:
                out.append(d)
    return out


def find_doi(text: str) -> str | None:
    cands = doi_candidates(text)
    return cands[0] if cands else None


# ---------------------------------------------------------------------------------------------------------------
# Splitting
# ---------------------------------------------------------------------------------------------------------------

def _split_paragraph(para: str) -> list[tuple[str, bool]]:
    """Split run-together numbered entries. Returns (text, started_with_number_marker)."""
    if len(_BRACKET_NUM_RE.findall(para)) >= 2:
        head, *rest = _BRACKET_NUM_RE.split(para)
        return ([(head.strip(), False)] if head.strip() else []) + [(p.strip(), True) for p in rest if p.strip()]
    starts = [m.start() for m in _DOTTED_NUM_RE.finditer(para)]
    if len(starts) >= 2:
        bounds = starts + [len(para)]
        head = para[: starts[0]].strip()
        parts = [re.sub(r"^\d{1,3}\.\s+", "", para[bounds[i]: bounds[i + 1]].strip()) for i in range(len(starts))]
        return ([(head, False)] if head else []) + [(p, True) for p in parts]
    marked = bool(_LEADING_MARKER_RE.match(para))
    return [(_LEADING_MARKER_RE.sub("", para).strip(), marked)]


def _is_complete(entry: str) -> bool:
    return bool(YEAR_RE.search(entry) or DOI_RE.search(entry) or re.search(r"n\.d\.|in press|https?://", entry, re.I))


def _ends_entry(entry: str) -> bool:
    e = entry.rstrip()
    if not e or e.endswith((",", ";", ":", "-", "&", "–")) or re.search(r"\b(?:and|et|In|in|of|the)$", e):
        return False
    return e.endswith((".", ")", "]")) or bool(re.search(r"\d$", e)) or bool(DOI_RE.search(e.split()[-1]))


def _starts_entry(piece: str) -> bool:
    return bool(_AUTHOR_START_RE.match(piece) or _ORG_START_RE.match(piece) or _INITIALS_FIRST_RE.match(piece))


_SEQ_RES = (
    re.compile(r"\[(\d{1,3})\]\s*"),                                # [1] [2] [3]
    re.compile(r"(?:^|(?<=[\s.]))(\d{1,3})\.\s+(?=[A-ZÀ-ɏ]|(?:de|da|di|do|dos|du|del|der|van|von|le|la)\s)"),  # 1. Smith
)
# Running headers/footers inside a reference list, e.g. "234 | EL-DEEP et al." or "Smith et al. | 12"
_RUNNING_HEAD_RE = re.compile(r"^(?:\d{1,4}\s*\|.{0,60}|.{0,60}\|\s*\d{1,4})$")
# Start of an author-year entry: "Surname, I." / "Surname-Name, I. I.," / "van Surname, I."
_APA_START_RE = re.compile(
    r"(?:(?:van|von|de|da|del|der|di|le|la)\s)?[A-ZÀ-ɏ][^\s,().;:]{1,30}(?:[\s-][A-ZÀ-ɏ][^\s,().;:]{1,30})?,\s(?:[A-ZÀ-ɏ]\.[\s-]?){1,4}"
)
_YEAR_PAREN_RE = re.compile(r"\((?:19|20)\d\d[a-z]?[),]")


def _join_stream(paragraphs: list[str]) -> str:
    out = ""
    for p in (p.strip() for p in paragraphs):
        if not p or _RUNNING_HEAD_RE.match(p):
            continue
        if out:
            hyphen_break = out.endswith("-") and p[:1].islower() and not DOI_RE.search(out.split()[-1])
            out += ("" if hyphen_break else " ") + p
        else:
            out = p
    return out


def _split_sequential(paragraphs: list[str]) -> list[str] | None:
    """Split a numbered list wherever its markers fall, even mid-line.

    Two-column PDFs often break blocks inside an entry and start the next entry mid-line ("...2006. [3] W. P.
    Goldman"), which defeats paragraph-based splitting. Markers only count when they run 1, 2, 3, ... in order, so a
    stray "[12]" or "3. " inside an entry is not mistaken for a new one.
    """
    stream = _join_stream(paragraphs)
    for rx in _SEQ_RES:
        cuts: list[tuple[int, int]] = []
        expected: int | None = None
        for m in rx.finditer(stream):
            n = int(m.group(1))
            if expected is None:
                if n not in (0, 1):
                    continue
                expected = n
            if expected <= n <= expected + 2:  # tolerate up to two missed markers
                cuts.append((m.start(), m.end()))
                expected = n + 1
        if len(cuts) >= 3:
            head = stream[: cuts[0][0]].strip()
            ends = [c[0] for c in cuts[1:]] + [len(stream)]
            entries = [stream[c[1]: e].strip() for c, e in zip(cuts, ends)]
            return ([head] if head else []) + [e for e in entries if e]
    return None


def _split_author_year(paragraphs: list[str]) -> list[str]:
    """Author-year list whose entries start mid-line: cut before "Surname, I." where a full stop or a DOI ends the
    previous entry and a bracketed year follows within 300 characters."""
    stream = _join_stream(paragraphs)
    cuts = [0]
    for m in _APA_START_RE.finditer(stream):
        i = m.start()
        if i == 0 or i - cuts[-1] < 40:
            continue
        before = stream[:i].rstrip()
        prev_word = before.split()[-1] if before.split() else ""
        if not (before.endswith(".") or DOI_RE.search(prev_word) or re.search(r"\d$", before)):
            continue
        if not _YEAR_PAREN_RE.search(stream, m.end(), m.end() + 300):
            continue
        cuts.append(i)
    return [stream[a:b].strip() for a, b in zip(cuts, cuts[1:] + [len(stream)]) if stream[a:b].strip()]


_BARE_NUMBER_RE = re.compile(r"^(\d{1,3})\s+(?=[A-ZÀ-ɏ])")


def _split_bare_numbered(paragraphs: list[str]) -> list[str] | None:
    """Lists numbered "1 Smith J, ..." (no dot or bracket): a paragraph starting with the next number in sequence
    starts an entry; any other paragraph continues the previous one. Only at paragraph starts, where a bare number
    cannot be a volume or page number."""
    entries: list[str] = []
    expected: int | None = None
    starts = 0
    for para in (p.strip() for p in paragraphs):
        if not para or _RUNNING_HEAD_RE.match(para):
            continue
        m = _BARE_NUMBER_RE.match(para)
        n = int(m.group(1)) if m else None
        if n is not None and (n in (0, 1) if expected is None else expected <= n <= expected + 2):
            entries.append(para[m.end():])
            expected = n + 1
            starts += 1
        elif entries:
            entries[-1] = _join_stream([entries[-1], para])
        else:
            entries.append(para)
    return entries if starts >= 3 else None


def merge_entries(paragraphs: list[str]) -> list[str]:
    seq = _split_sequential(paragraphs) or _split_bare_numbered(paragraphs)
    if seq is not None:
        return seq
    entries = _merge_by_paragraph(paragraphs)
    years = len(_YEAR_PAREN_RE.findall(_join_stream(paragraphs)))
    if years >= 5 and len(entries) < 0.6 * years:
        alt = _split_author_year(paragraphs)
        if len(alt) > len(entries):
            return alt
    return entries


def _merge_by_paragraph(paragraphs: list[str]) -> list[str]:
    pieces: list[tuple[str, bool]] = []
    for para in paragraphs:
        pieces.extend(_split_paragraph(para.strip()))
    numbered = sum(m for _, m in pieces) >= 2
    entries: list[str] = []
    for text, marked in pieces:
        if not text:
            continue
        if not entries:
            entries.append(text)
            continue
        prev = entries[-1]
        if numbered:
            new = marked
        else:
            new = (
                not text[0].islower()
                and _is_complete(prev)
                and _ends_entry(prev)
                and _starts_entry(text)
            )
        if new:
            entries.append(text)
        else:
            joiner = "" if prev.endswith("-") and text[:1].islower() and not DOI_RE.search(prev.split()[-1]) else " "
            entries[-1] = prev + joiner + text
    return entries


# ---------------------------------------------------------------------------------------------------------------
# Field parsing
# ---------------------------------------------------------------------------------------------------------------

def ascii_fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")


def _non_english(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    non_latin = sum(1 for c in letters if ord(c) > 0x024F)  # CJK, Cyrillic, Arabic, ...
    return non_latin / len(letters) > 0.2


_INIT = rf"[{_UP}][a-z]?\.(?:\s?-?[{_UP}a-z][a-z]?\.)*"
_SEP = r"(?:,\s*(?:and\s+|&\s*)?|\s+(?:and|&)\s+|\s+)"
_AUTHOR_UNITS = [
    re.compile(rf"{_PARTICLE}{_NAME}(?:[ \-]{_NAME})?,\s{_INIT}"),                       # Smith, J. A.
    re.compile(rf"{_PARTICLE}{_NAME}(?:[ \-]{_NAME})?\s[A-ZÀ-Þ]{{1,3}}(?=[,.]|\s+and\b)"),  # Smith JA
    re.compile(rf"{_INIT}\s?{_PARTICLE}{_NAME}(?:[ \-]{_NAME})?"),                       # J. A. Smith
    re.compile(rf"{_NAME}\s{_PARTICLE}{_NAME}(?=,\s{_PARTICLE}{_NAME}(?:[ \-]{_NAME})?,\s{_INIT})"),  # Łukasz Kaiser, (mid-list)
]
_ORG_UNIT = re.compile(r"[A-ZÀ-Þ][\w&\-]*(?:[ \-][A-Z][\w&\-]*){0,5}(?=,\s)")           # "DeepSeek-AI," / "OpenAI,"


def _author_block_end(text: str) -> int:
    """Index where the author list most likely ends (start of the title)."""
    m = re.search(r"\(\s*(?:19|20)\d{2}[a-z]?\s*\)\.?", text)  # APA / Cell: Authors (2019). Title.
    if m and m.start() < 400:
        return m.end()
    # Walk consecutive author units from the start: "Smith, J., Lee, K. A., and Wu, C. Title..."
    pos, units = 0, 0
    sep = re.compile(_SEP)
    while pos < len(text) and units < 2000:
        if units:
            ms = sep.match(text, pos)
            if not ms:
                break
            nxt = ms.end()
        else:
            nxt = pos
        mu = next((u.match(text, nxt) for u in _AUTHOR_UNITS if u.match(text, nxt)), None)
        if mu is None and units == 0:
            mu = _ORG_UNIT.match(text, nxt)
        if mu is None:
            ea = re.match(r"(?:,\s*)?(?:and\s+)?et\s+al\.?", text[pos:])
            if ea:
                pos += ea.end()
            break
        pos, units = mu.end(), units + 1
    if units:
        tail = re.match(r"[\s.,:]*(?:\(?(?:19|20)\d{2}[a-z]?\)?[.,:]?\s*)?", text[pos:])
        return pos + (tail.end() if tail else 0)
    m = re.search(r"\bet al\.,?", text)
    if m and m.start() < 400:
        return m.end()
    # Fallback: the first ". " that is not after an initial ("J. " / "A.B. ")
    for m in re.finditer(r"\.\s+(?=[A-Z0-9\"“])", text):
        before = text[: m.start()]
        last = before.split()[-1] if before.split() else ""
        if re.fullmatch(r"(?:[A-ZÀ-Þ]\.?-?){1,3}|[A-ZÀ-Þ][a-z]?", last.rstrip(".,")):
            continue
        return m.end()
    return 0


def guess_title(text: str) -> str | None:
    quoted = re.search(r"[\"“]([^\"”]{15,300})[\"”]", text)
    if quoted:
        return quoted.group(1).strip(" ,.")
    start = _author_block_end(text)
    rest = text[start:].strip()
    if not rest:
        return None
    m = re.match(r"(.{5,300}?[^A-Z\s])[.?!](?:\s|$)", rest)  # up to the next sentence end, not after an initial
    title = (m.group(1) if m else rest[:300]).strip(" ,.")
    if len(title.split()) < 3 or DOI_RE.search(title) or title.lower().startswith(("http", "doi")):
        return None
    return title


def guess_surnames(text: str, limit: int = 6) -> list[str]:
    end = _author_block_end(text) or min(len(text), 200)
    block = ascii_fold(text[:end])
    names: list[str] = []
    for m in re.finditer(r"\b([A-Z][a-z][A-Za-z'\-]+)(?=,?\s(?:[A-Z]\.|[A-Z]{1,3}\b))", block):  # Smith, J. / Smith JA
        names.append(m.group(1))
    for m in re.finditer(r"(?:[A-Z]\.\s?){1,3}\s?([A-Z][a-z][A-Za-z'\-]+)", block):  # J. Smith
        names.append(m.group(1))
    seen: list[str] = []
    for n in names:
        if n.lower() not in {s.lower() for s in seen} and n.lower() not in {"and", "the", "et"}:
            seen.append(n)
    return seen[:limit]


def parse_reference(position: int, text: str) -> Reference:
    cands = doi_candidates(text)
    arxiv = ARXIV_RE.search(text)
    no_ids = ARXIV_RE.sub(" ", DOI_RE.sub(" ", _squash_doi_breaks(text)))
    no_ids = re.sub(r"https?://\S+|accessed:?\s*\S+|\d{4}\.\d{4,5}", " ", no_ids, flags=re.IGNORECASE)
    years = sorted({int(y) for y in YEAR_RE.findall(no_ids) if 1900 <= int(y) <= 2100})
    return Reference(
        position=position,
        raw_text=text,
        doi=cands[0] if cands else None,
        doi_candidates=cands,
        arxiv_id=arxiv.group(1) if arxiv else None,
        years=years,
        title=guess_title(text),
        surnames=guess_surnames(text),
        looks_like_book=bool(_BOOK_HINTS.search(text)) and not cands,
        looks_like_preprint=bool(_ARXIV_HINT.search(text)),
        non_english=_non_english(text),
        has_url=bool(re.search(r"https?://|www\.", text)),
    )


_SPACING_DIACRITICS = {"¨": "̈", "´": "́", "`": "̀", "ˆ": "̂", "˜": "̃", "ˇ": "̌",
                       "¸": "̧", "˚": "̊"}


def fix_spacing_diacritics(text: str) -> str:
    """LaTeX PDFs often extract "Küttler" as "K¨uttler": put the accent back on its letter."""
    return re.sub(
        r"([¨´`ˆ˜ˇ¸˚])\s?([A-Za-z])",
        lambda m: unicodedata.normalize("NFC", m.group(2) + _SPACING_DIACRITICS[m.group(1)]),
        text,
    )


def _looks_like_reference(entry: str) -> bool:
    """Drop appendix prose that follows the reference list without a recognised heading."""
    if DOI_RE.search(entry) or ARXIV_RE.search(entry):
        return True
    return _is_complete(entry[-400:]) or (len(entry) < 600 and _is_complete(entry))


def split_references(paragraphs: list[str]) -> list[Reference]:
    refs = []
    for entry in merge_entries([fix_spacing_diacritics(p) for p in paragraphs]):
        entry = re.sub(r"\s+", " ", entry).strip()
        if len(entry) < 15 or not _looks_like_reference(entry):
            continue
        refs.append(parse_reference(len(refs), entry))
    return refs
