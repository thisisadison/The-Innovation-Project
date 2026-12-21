"""Split extracted blocks into IMRaD sections and strip non-prose (captions, equations, boilerplate).

Section types that are scored:   abstract, introduction, literature_review, methods, results, discussion,
                                 conclusion, body (no headings found, or a paper's own heading such as "3. Search space")
Section types kept but not scored: front_matter, references, back_matter
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from backend.services.ai_detection.textutils import in_other_script, rejoin_split_paragraphs, text_size, word_count

SCORED_TYPES = (
    "abstract", "introduction", "literature_review", "methods", "results", "discussion", "conclusion", "body",
)

_HEADING_PATTERNS: list[tuple[str, str]] = [
    ("abstract", r"abstract|summary|public summary|graphical abstract|highlights|the bigger picture|in brief"),
    ("introduction", r"introduction|background|introduction and background|overview|motivation"),
    ("literature_review", r"literature review|related work|related works|previous work|prior work|state of the art"
                          r"|theoretical (?:background|framework)|review of (?:the )?literature"),
    ("methods", r"methods?|materials? and methods|methods and materials|materials & methods|methodology"
                r"|experimental(?: section| procedures?| methods?| details| design| setup)?|star\s?methods"
                r"|method details|experimental model and (?:study participant|subject) details"
                r"|quantification and statistical analysis|statistical analysis|study design|patients and methods"
                r"|data and methods|methods and data|materials|research design|computational (?:methods|details)"),
    ("results", r"results?|findings|results and discussions?|results and analysis|experimental results"),
    ("discussion", r"discussions?|general discussion|discussion and conclusions?"),
    ("conclusion", r"conclusions?|concluding remarks|summary and conclusions?|conclusions? and (?:outlook|perspectives?"
                   r"|future (?:work|directions))|outlook|perspectives?|future (?:directions|perspectives|work)"),
    ("references", r"references|bibliography|literature cited|works cited|references and notes|cited literature"
                   r"|refer[eê]ncias(?: bibliogr[aá]ficas)?|referencias(?: bibliogr[aá]ficas)?|bibliograf[ií]a"
                   r"|r[eé]f[eé]rences(?: bibliographiques)?|literatur(?:verzeichnis)?"),
    ("back_matter", r"acknowledge?ments?|funding(?: information| sources)?|author contributions?|contributions"
                    r"|declaration of (?:interests?|competing interests?)|declarations?|competing interests?"
                    r"|conflicts? of interests?|data availability(?: statement)?|code availability"
                    r"|data and code availability|supplemental information|supplementary (?:information|materials?|data)"
                    r"|ethics (?:statement|approval|declarations?)|abbreviations|appendix(?: [a-z0-9]+)?|lead contact"
                    r"|resource availability|materials availability|key resources table|keywords?|author information"
                    r"|additional information|inclusion and diversity|declaration of generative ai.*"),
]
_HEADING_RES = [(t, re.compile(rf"^(?:{p})$")) for t, p in _HEADING_PATTERNS]
# The same patterns without spaces, for letter-spaced headings ("R E F E R E N C E S", "AC K N OW L E D G M E N T S").
_SPACED_HEADING_RES = [(t, re.compile(rf"^(?:{p.replace(' ', '')})$")) for t, p in _HEADING_PATTERNS]
_LETTER_SPACED_RE = re.compile(r"^(?:[^\W\d_]{1,2} ){3,}[^\W\d_]{1,2}$")

# "2.", "2.1", "II)", "b." and the "1 | INTRODUCTION" style of some publishers (Wiley)
_NUMBERING_RE = re.compile(r"^(?:(?:\d+(?:\.\d+)*|[ivxlc]+|[a-h])(?:[.)]|\s*\|)?\s+)", re.IGNORECASE)
_INLINE_LEAD_RE = re.compile(r"^(abstract|summary|keywords?|key words)\s*[:.\-—–]\s*(.+)$", re.IGNORECASE | re.DOTALL)

_CAPTION_RE = re.compile(
    r"^(?:fig(?:ure)?s?|table|figura|tabla|tabela|f ?i ?g ?u ?r ?e|t ?a ?b ?l ?e|scheme|chart|box|video|movie|(?:supplementary|extended data) (?:fig(?:ure)?|table))"
    r"\.?\s*S?\d+", re.IGNORECASE,
)
_BOILERPLATE_RE = re.compile(
    r"^(?:received|accepted|revised|published(?: online)?|available online|\*?correspondence|e-?mail|https?://"
    r"|doi:|©|copyright|this is an open access article|citation:|article history|keywords?\b|key words\b"
    r"|the author\(s\)|licensed under|cell press|elsevier)",
    re.IGNORECASE,
)


@dataclass
class Section:
    position: int
    section_type: str
    heading: str | None
    paragraphs: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    own_heading: bool = False  # a body section under the paper's own numbered heading: never merged with its neighbour

    @property
    def text(self) -> str:
        return "\n\n".join(self.paragraphs)

    @property
    def scored_type(self) -> bool:
        return self.section_type in SCORED_TYPES

    @property
    def word_count(self) -> int:
        return word_count(self.text)


def classify_heading(line: str) -> str | None:
    """Return the section type if ``line`` looks like a top-level section heading."""
    s = line.strip()
    if not s or len(s) > 90 or s.endswith((",", ";")):
        return None
    norm = _NUMBERING_RE.sub("", s).strip().strip(":.").strip().lower()
    norm = re.sub(r"\s+", " ", norm)
    if _LETTER_SPACED_RE.match(norm):
        squeezed = norm.replace(" ", "")
        return next((t for t, rx in _SPACED_HEADING_RES if rx.match(squeezed)), None)
    if len(s.split()) > 10:
        return None
    for section_type, rx in _HEADING_RES:
        if rx.match(norm):
            return section_type
    return None


def _alpha_ratio(text: str) -> float:
    letters = sum(ch.isalpha() for ch in text)
    visible = sum(not ch.isspace() for ch in text)
    return letters / visible if visible else 0.0


def is_prose(block: str) -> bool:
    """False for captions, equations/table debris, boilerplate and stray subheadings."""
    s = block.strip()
    if not s:
        return False
    if _CAPTION_RE.match(s) or _BOILERPLATE_RE.match(s):
        return False
    if _alpha_ratio(s) < 0.6:
        return False
    if in_other_script(s):
        return text_size(s) >= 20 or bool(re.search(r"[.!?。！？]$", s))
    n = word_count(s)
    if n < 8 and not re.search(r"[.!?]$", s):
        return False  # subheading, label, author line
    return True


def _join_lines(block: str) -> str:
    return re.sub(r"\s*\n\s*", " ", block).strip()


ABSTRACT_MAX_WORDS = 500
_BODY_WARNING = "Section headings after the abstract were not recognised; this text is scored as body text."
_NUMBERED_HEADING_RE = re.compile(r"^\d{1,2}(?:\.\d{1,2})*\.?\s+\S")


def _looks_like_heading(lines: list[str]) -> bool:
    """A short title-like first line: alone in its block, or numbered ("2. Gut microbiota and ageing")."""
    first = lines[0].strip()
    words = first.split()
    if not words or len(words) > 12 or len(first) > 90 or first.endswith((".", ",", ";")):
        return False
    if not (first[0].isupper() or first[0].isdigit()) or _alpha_ratio(first) < 0.6:
        return False
    return len(lines) == 1 or bool(_NUMBERED_HEADING_RE.match(first))


# ---------------------------------------------------------------- numbered headings ("3. Search space", "III. METHOD")
_OUTLINE_RE = re.compile(r"^(?:(?P<roman>[IVX]{1,5})|(?P<arabic>\d{1,2}))(?P<dot>[.:]?)(?:\s+(?P<title>\S.*))?$")
_MATH_RE = re.compile(r"[=←→≤≥∈∑∫√±×∞⊤|{}\\]|\d{3,}|https?:")
_ROMAN = {"I": 1, "V": 5, "X": 10}
OUTLINE_MIN = 3  # headings needed before a numbered sequence is trusted
OUTLINE_LOOKAHEAD = 8  # in this many blocks after a heading ...
OUTLINE_MIN_WORDS = 40  # ... there must be this much running text (maths papers come out in short fragments)
OUTLINE_MAX_STEP = 2  # one heading may be missing from the sequence (lost in extraction)


def _roman(s: str) -> int:
    vals = [_ROMAN[c] for c in s]
    return sum(-v if i + 1 < len(vals) and vals[i + 1] > v else v for i, v in enumerate(vals))


def _outline_candidate(lines: list[str]) -> tuple[str, int, str, int] | None:
    """(style, number, title, lines used) if the block starts with "2. Title", or with "2" and the title on the next
    line."""
    m = _OUTLINE_RE.match(lines[0].strip())
    if not m:
        return None
    title, used = m["title"], 1
    if title is None:
        if len(lines) < 2:
            return None
        title, used = lines[1].strip(), 2
    if (not title[0].isupper() or len(title) > 90 or len(title.split()) > 14 or title.endswith((".", ",", ";"))
            or _MATH_RE.search(title) or _alpha_ratio(title) < 0.75 or not re.search(r"[^\W\d_]{3}", title)
            or _CAPTION_RE.match(title)):
        return None
    style = ("roman" if m["roman"] else "arabic") + m["dot"]
    return style, _roman(m["roman"]) if m["roman"] else int(m["arabic"]), title, used


def find_outline(blocks: list[str]) -> dict[int, tuple[str, int]]:
    """The paper's own numbered top-level headings: {block index: (heading, lines used)}.

    Numbers also start list items, affiliations, equations and algorithm steps, so one numbered line proves nothing.
    Trusted is only a sequence 1, 2, 3, ... in reading order, in one numbering style, with at least OUTLINE_MIN
    headings of which at least one is a standard one (Introduction, Conclusion, ...)."""
    split = [[ln for ln in b.split("\n") if ln.strip()] for b in blocks]
    refs = [i for i, lines in enumerate(split) if lines and classify_heading(lines[0]) == "references"]
    end = refs[-1] if refs else len(blocks)
    by_style: dict[str, list[tuple[int, int, str, int, int]]] = {}
    candidates = [_outline_candidate(lines) if lines else None for lines in split]

    def text_after(i: int, style: str, used: int) -> int:
        """Words of running text between this line and the next one numbered in the same style."""
        total = 0
        for j in range(i, min(i + 1 + OUTLINE_LOOKAHEAD, len(split))):
            following = candidates[j]
            if j > i and following and following[0] == style:
                break
            n = word_count(" ".join(split[j][used:] if j == i else split[j]))
            total += n if n >= 5 else 0
        return total

    for i, lines in enumerate(split[:end]):
        c = candidates[i]
        if c:
            style, number, title, used = c
            if not classify_heading(title) and text_after(i, style, used) < OUTLINE_MIN_WORDS:
                continue  # a table row ("6 Soybean"): no running text follows
            # a standard heading, or a title alone in its block, is the better candidate for its number
            weight = 10 if classify_heading(title) else 3 if len(lines) == used else 2
            by_style.setdefault(style, []).append((i, number, title, used, weight))
    best: tuple[int, list[tuple[int, int, str, int, int]]] = (0, [])
    for cands in by_style.values():
        chains: list[tuple[int, int | None]] = []  # best (weight, previous candidate) of a sequence ending here
        for k, (_, number, _, _, weight) in enumerate(cands):
            score, prev = (weight, None) if number <= OUTLINE_MAX_STEP else (0, None)
            for j in range(k):
                step = number - cands[j][1]
                if chains[j][0] and 1 <= step <= OUTLINE_MAX_STEP and chains[j][0] + weight - 2 * (step - 1) > score:
                    score, prev = chains[j][0] + weight - 2 * (step - 1), j
            chains.append((score, prev))
        k: int | None = max(range(len(cands)), key=lambda n: chains[n][0])
        total, chain = chains[k][0], []
        while k is not None:
            chain.append(cands[k])
            k = chains[k][1]
        if (total > best[0] and len(chain) >= OUTLINE_MIN
                and any(classify_heading(c[2]) for c in chain)):
            best = (total, chain[::-1])
    return {i: (" ".join(ln.strip() for ln in split[i][:used]), used) for i, _, _, used, _ in best[1]}


_ETHICS_RE = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?ethic", re.IGNORECASE)
BACK_MATTER_MAX_WORDS = 300
_APPENDIX_RE = re.compile(r"append|supplement|key resources|ethic|availab", re.IGNORECASE)
_KEYWORDS_HEADING_RE = re.compile(r"^(?:keywords?|key words)\b", re.IGNORECASE)


def _is_keyword_box(section: Section) -> bool:
    return (section.section_type == "back_matter" and bool(section.heading)
            and bool(_KEYWORDS_HEADING_RE.match(_NUMBERING_RE.sub("", section.heading.strip())))
            and len(section.paragraphs) >= 1)


def split_sections(blocks: list[str], headings: list[int] | None = None) -> list[Section]:
    """``headings``: blocks the extractor knows to be top-level headings (LaTeX); otherwise numbered headings are
    looked for in the text."""
    sections: list[Section] = [Section(0, "front_matter", None)]
    aside: list[Section] = []  # keyword boxes moved out of the reading order
    found_heading = False

    def start(section_type: str, heading: str | None) -> None:
        nonlocal found_heading
        found_heading = True
        sections.append(Section(len(sections), section_type, heading))

    outline = {i: (blocks[i].strip(), 1) for i in headings if blocks[i].strip()} if headings else find_outline(blocks)
    last_references = max((i for i, b in enumerate(blocks) if classify_heading(b.strip().split("\n")[0]) == "references"),
                          default=0)
    for index, block in enumerate(blocks):
        lines = [ln for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue
        if index in outline:
            heading, used = outline[index]
            lines = [heading, *lines[used:]]
            if classify_heading(heading) is None:  # "3. Search space": a section of its own
                start("body", heading)
                sections[-1].own_heading = True
                block = "\n".join(lines[1:])
                if is_prose(block):
                    sections[-1].paragraphs.append(_join_lines(block))
                continue
            block = "\n".join(lines)
        current = sections[-1]
        # A heading alone in its block, or on the first line of a block.
        heading_type = classify_heading(lines[0])
        if heading_type == "back_matter" and current.section_type in _BODY_TYPES and current.heading is not None and (
            not current.paragraphs or _ETHICS_RE.match(lines[0].strip())
        ):
            # "Materials and methods" / "Ethics statement" (PLOS): a subsection, not the end of the body.
            heading_type = None
            block = "\n".join(lines[1:])
            if not block.strip():
                continue
        elif heading_type:
            start(heading_type, lines[0].strip())
            rest = "\n".join(lines[1:])
            if not rest.strip():
                continue
            block = rest
        else:
            lead = _INLINE_LEAD_RE.match(_join_lines(block))
            if lead:  # "Abstract: We study..." / "Keywords: a; b"
                kind = classify_heading(lead.group(1)) or "abstract"
                start(kind, lead.group(1).strip())
                block = lead.group(2)
            elif _is_keyword_box(current) and is_prose(block) and word_count(_join_lines(block)) >= 20:
                # A first-page keyword box holds one short list; prose after it belongs to the text it interrupted.
                aside.append(sections.pop())
                if sections[-1].section_type == "abstract":
                    start("body", None)
                    sections[-1].warnings.append(_BODY_WARNING)

        current = sections[-1]
        if (current.section_type == "back_matter" and not heading_type and is_prose(block)
                and word_count(_join_lines(block)) >= 40 and current.word_count > BACK_MATTER_MAX_WORDS
                and not _APPENDIX_RE.search(current.heading or "") and index < last_references):
            # A first-page "Acknowledgments" or "Contributions" note does not run on: this is the paper again.
            start("body", None)
            sections[-1].warnings.append(_BODY_WARNING)
            current = sections[-1]
        if current.section_type == "abstract" and current.paragraphs and not heading_type:
            # An abstract does not run on: an unrecognised heading, or more than ABSTRACT_MAX_WORDS of prose, means
            # the body has started under headings we do not know (reviews, editorials, other languages).
            if _looks_like_heading(lines):
                start("body", lines[0].strip())
                sections[-1].warnings.append(_BODY_WARNING)
                block = "\n".join(lines[1:])
                if not block.strip():
                    continue
            elif is_prose(block) and current.word_count + word_count(_join_lines(block)) > ABSTRACT_MAX_WORDS:
                start("body", None)
                sections[-1].warnings.append(_BODY_WARNING)
            current = sections[-1]
        if current.section_type in ("references",):
            current.paragraphs.append(_join_lines(block))  # keep reference entries verbatim
        elif current.section_type in ("back_matter",):
            current.paragraphs.append(_join_lines(block))
        elif current.section_type == "front_matter":
            current.paragraphs.append(_join_lines(block))
        elif is_prose(block):
            current.paragraphs.append(_join_lines(block))

    if not found_heading:
        # Pasted text without headings: score everything that looks like prose as one body section.
        body = [p for p in sections[0].paragraphs if is_prose(p)]
        return _set_apart_other_scripts(
            [Section(0, "body", None, body, ["No section headings found; scored as one block."])])

    sections.extend(aside)
    _infer_abstract(sections)
    _rescue_body(sections)
    merged = _set_apart_other_scripts(_merge_adjacent(sections))
    # Keep empty named sections (shown as 'too little prose'); an inferred body under 50 words is only a stray
    # label between the abstract and the first heading, too short to score anyway.
    # An empty duplicate (a bare "Highlights" heading after the abstract) is dropped too.
    for s in merged:
        if s.section_type in SCORED_TYPES:  # reference entries and front/back matter stay as extracted
            s.paragraphs = rejoin_split_paragraphs(s.paragraphs)
    filled = {s.section_type for s in merged if s.paragraphs}
    return [s for s in merged
            if (text_size(s.text) >= 50 if s.section_type == "body" and not s.own_heading
                else s.paragraphs or (s.section_type in SCORED_TYPES and s.section_type not in filled))]


_BODY_TYPES = ("introduction", "literature_review", "methods", "results", "discussion", "conclusion", "body")
_RESCUE_SKIP_RE = re.compile(
    r"\b(?:funding|funded by|grant(?:s| no)|conflicts? of interest|competing interests?|the authors? declares?"
    r"|publisher'?s note|remains neutral|creative commons|open access|permits (?:unrestricted )?use|ethics committee"
    r"|data availability|author contributions?|acknowledg)", re.IGNORECASE,
)
_RESCUE_WARNING = "No recognised body headings; prose outside the abstract is scored as one body section."


def _rescue_body(sections: list[Section]) -> None:
    """Papers without IMRaD headings (editorials, reviews, other languages): their body would otherwise sit unscored
    in the front matter or in an early back-matter block (e.g. a first-page "Keywords" or "Funding" box)."""
    if any(s.section_type in _BODY_TYPES and s.paragraphs for s in sections):
        return
    end = next((i for i, s in enumerate(sections) if s.section_type == "references"), len(sections))
    picks = [(s, p) for s in sections[:end] if s.section_type in ("front_matter", "back_matter")
             for p in s.paragraphs if is_prose(p) and text_size(p) >= 40 and not _RESCUE_SKIP_RE.search(p)]
    if sum(text_size(p) for _, p in picks) < 150:
        return
    for s, p in picks:
        s.paragraphs.remove(p)
    at = next((i + 1 for i, s in enumerate(sections) if s.section_type == "abstract"), 1)
    sections.insert(at, Section(0, "body", None, [p for _, p in picks], [_RESCUE_WARNING]))


def _infer_abstract(sections: list[Section]) -> None:
    """If no Abstract heading was found, the longest prose paragraph in the front matter is probably the abstract."""
    if any(s.section_type == "abstract" for s in sections):
        return
    front = sections[0]
    candidates = [p for p in front.paragraphs if word_count(p) >= 80 and is_prose(p)]
    if not candidates:
        return
    best = max(candidates, key=word_count)
    front.paragraphs.remove(best)
    abstract = Section(0, "abstract", None, [best], ["Abstract inferred (no 'Abstract' heading found)."])
    sections.insert(1, abstract)


def _set_apart_other_scripts(sections: list[Section]) -> list[Section]:
    """Move paragraphs in e.g. Chinese out of an English section into a body section after it: the detectors read
    English only, so there they are shown and reported as not scored, and the English text is scored without them."""
    out: list[Section] = []
    for s in sections:
        out.append(s)
        other = [p for p in s.paragraphs if in_other_script(p)] if s.section_type in SCORED_TYPES else []
        if other and len(other) < len(s.paragraphs):
            s.paragraphs = [p for p in s.paragraphs if not in_other_script(p)]
            out.append(Section(0, "body", None, other))
    for i, s in enumerate(out):
        s.position = i
    return out


def _merge_adjacent(sections: list[Section]) -> list[Section]:
    out: list[Section] = []
    for s in sections:
        if out and out[-1].section_type == s.section_type and not s.own_heading and not (
                out[-1].own_heading and s.heading):
            out[-1].paragraphs.extend(s.paragraphs)
            out[-1].warnings.extend(w for w in s.warnings if w not in out[-1].warnings)
            continue
        out.append(s)
    for i, s in enumerate(out):
        s.position = i
    return out
