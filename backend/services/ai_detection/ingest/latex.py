"""LaTeX source to prose blocks.

Drops math, floats and citation commands, turns sectioning commands into heading blocks, and converts an inline
``thebibliography`` into a References section. Uses pylatexenc for the final LaTeX->text step when available.
"""

from __future__ import annotations

import re

from backend.services.ai_detection.ingest import ExtractedDocument
from backend.services.ai_detection.textutils import normalize_whitespace

_DROP_ENVS = (
    "equation", "align", "alignat", "gather", "multline", "eqnarray", "displaymath", "math", "split", "flalign",
    "figure", "table", "tabular", "tabularx", "longtable", "algorithm", "algorithmic", "lstlisting", "verbatim",
    "minted", "tikzpicture", "wrapfigure", "subfigure", "comment",
)
_DROP_CMDS_WITH_ARG = (
    "cite", "citep", "citet", "citealp", "citeauthor", "citeyear", "parencite", "textcite", "autocite", "ref",
    "eqref", "autoref", "cref", "Cref", "pageref", "label", "footnote", "thanks", "includegraphics", "url",
    "bibliographystyle", "vspace", "hspace", "input", "include", "affiliation", "email", "orcid",
)
_TOP_SECTION_RE = re.compile(r"\\section\*?\s*(?:\[[^\]]*\])?\s*\{([^{}]*)\}")
_SECTION_RE = re.compile(r"\\(?:section|subsection|subsubsection|paragraph|chapter)\*?\s*(?:\[[^\]]*\])?\s*\{([^{}]*)\}")


def _strip_comments(src: str) -> str:
    return re.sub(r"(?<!\\)%.*", "", src)


def _drop_envs(src: str) -> str:
    for env in _DROP_ENVS:
        src = re.sub(rf"\\begin\{{{env}\*?\}}.*?\\end\{{{env}\*?\}}", " ", src, flags=re.DOTALL)
    return src


def _drop_cmds(src: str) -> str:
    names = "|".join(_DROP_CMDS_WITH_ARG)
    # ~\cite[p. 3]{key}  ->  ""   (one level of nested braces is enough for these commands)
    return re.sub(rf"~?\\(?:{names})\*?(?:\[[^\]]*\])*\{{(?:[^{{}}]|\{{[^{{}}]*\}})*\}}", "", src)


def _fallback_to_text(src: str) -> str:
    src = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?\{([^{}]*)\}", r"\1", src)  # \emph{x} -> x
    src = re.sub(r"\\[a-zA-Z]+\*?", "", src)
    src = src.replace("{", "").replace("}", "").replace("~", " ")
    return src


def _to_text(src: str) -> tuple[str, str]:
    try:
        from pylatexenc.latex2text import LatexNodes2Text

        return LatexNodes2Text(math_mode="remove", strict_latex_spaces=True).latex_to_text(src), "latex+pylatexenc"
    except ImportError:
        return _fallback_to_text(src), "latex"
    except Exception:
        return _fallback_to_text(src), "latex"


def extract_latex(src: str) -> ExtractedDocument:
    warnings: list[str] = []
    src = _strip_comments(src)
    if "\\begin{document}" in src:
        src = src.split("\\begin{document}", 1)[1]
    src = src.split("\\end{document}", 1)[0]

    # References: inline bibliography becomes a heading + one block per entry; external .bib can't be read.
    bib_entries: list[str] = []
    bib = re.search(r"\\begin\{thebibliography\}.*?\\end\{thebibliography\}", src, flags=re.DOTALL)
    if bib:
        bib_entries = [e.strip() for e in re.split(r"\\bibitem(?:\[[^\]]*\])?\{[^}]*\}", bib.group(0))[1:]]
        bib_entries = [re.sub(r"\\end\{thebibliography\}", "", e).strip() for e in bib_entries]
        src = src.replace(bib.group(0), " ")
    elif re.search(r"\\(?:bibliography|addbibresource|printbibliography)\b", src):
        warnings.append("References are in a separate .bib file that was not uploaded; citation checks are skipped.")

    src = re.sub(r"\\begin\{abstract\}", "\n\n@@HEADING@@Abstract\n\n", src)
    src = re.sub(r"\\end\{abstract\}", "\n\n", src)
    src = _TOP_SECTION_RE.sub(lambda m: f"\n\n@@HEADING@@@@TOP@@{m.group(1).strip()}\n\n", src)
    src = _SECTION_RE.sub(lambda m: f"\n\n@@HEADING@@{m.group(1).strip()}\n\n", src)
    src = re.sub(r"\\(?:maketitle|tableofcontents|newpage|clearpage|appendix)\b", "\n\n", src)
    src = re.sub(r"\\title\s*\{([^{}]*)\}", "", src)
    src = re.sub(r"\\author\s*\{(?:[^{}]|\{[^{}]*\})*\}", "", src)
    src = _drop_envs(src)
    src = re.sub(r"\\\[.*?\\\]", " ", src, flags=re.DOTALL)          # \[ display math \]
    src = re.sub(r"\$\$.*?\$\$", " ", src, flags=re.DOTALL)            # $$ display math $$
    src = re.sub(r"(?<!\\)\$[^$]*?(?<!\\)\$", "", src)                 # $inline$
    src = re.sub(r"\\\(.*?\\\)", "", src, flags=re.DOTALL)             # \( inline \)
    src = _drop_cmds(src)

    text, parser = _to_text(src)
    text = normalize_whitespace(text)
    blocks: list[str] = []
    headings: list[int] = []
    for raw in re.split(r"\n\s*\n", text):
        b = raw.strip()
        if not b:
            continue
        if b.startswith("@@HEADING@@"):
            b = b.removeprefix("@@HEADING@@")
            if b.startswith("@@TOP@@"):
                b = b.removeprefix("@@TOP@@")
                headings.append(len(blocks))
            blocks.append(b.strip())
        else:
            blocks.append(re.sub(r"\s*\n\s*", " ", b))
    if bib_entries:
        blocks.append("References")
        for entry in bib_entries:
            # keep DOIs/URLs in references: \url{x} -> x, \doi{x} -> doi:x, \href{x}{label} -> x
            entry = re.sub(r"\\doi\{([^{}]*)\}", r" doi:\1 ", entry)
            entry = re.sub(r"\\(?:url|href)\{([^{}]*)\}(?:\{[^{}]*\})?", r" \1 ", entry)
            entry_text, _ = _to_text(_drop_cmds(entry))
            entry_text = normalize_whitespace(entry_text).replace("\n", " ")
            if entry_text:
                blocks.append(entry_text)
    if not blocks:
        warnings.append("No text found.")
    return ExtractedDocument(blocks=blocks, parser=parser, warnings=warnings, headings=headings)
