"""Turn an uploaded manuscript (PDF, LaTeX or plain text) into an ordered list of text blocks.

A *block* is roughly one paragraph or one heading. Lines inside a block are kept (joined with ``\\n``) so that the
section splitter can still spot a heading sitting on the first line of a block.
"""

from __future__ import annotations

import codecs
from dataclasses import dataclass, field
from pathlib import Path

from backend.services.ai_detection.textutils import in_other_script

SOURCE_TYPES = ("pdf", "latex", "text")
EXTENSIONS = {".pdf": "pdf", ".tex": "latex", ".latex": "latex", ".txt": "text", ".md": "text"}


class UnreadableFile(ValueError):
    """The manuscript itself cannot be read. The message is shown to the editor."""


@dataclass
class ExtractedDocument:
    blocks: list[str]
    parser: str
    pages: int | None = None
    warnings: list[str] = field(default_factory=list)
    headings: list[int] = field(default_factory=list)  # blocks known to be top-level headings (LaTeX \section)


def source_type_for(filename: str) -> str | None:
    return EXTENSIONS.get(Path(filename).suffix.lower())


def read_text(path: Path) -> str:
    """Text in UTF-8, in UTF-16 (Windows "Unicode" files) or, when that makes it Chinese, in GBK."""
    data = path.read_bytes()
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", errors="replace")
    text = data.decode("utf-8", errors="replace")
    if "\ufffd" in text:
        # Western Windows text also decodes as GBK, with a stray Chinese character for each curly quote.
        chinese = data.decode("gb18030", errors="replace")
        if in_other_script(chinese):
            return chinese
    return text


def extract(path: Path | str, source_type: str) -> ExtractedDocument:
    path = Path(path)
    if source_type == "pdf":
        from backend.services.ai_detection.ingest.pdf import extract_pdf

        return extract_pdf(path)
    if source_type == "latex":
        from backend.services.ai_detection.ingest.latex import extract_latex

        return extract_latex(read_text(path))
    if source_type == "text":
        from backend.services.ai_detection.ingest.text import extract_text

        return extract_text(read_text(path))
    raise ValueError(f"Unsupported source type: {source_type}")
