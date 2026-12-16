"""Turn an uploaded manuscript (PDF, LaTeX or plain text) into an ordered list of text blocks.

A *block* is roughly one paragraph or one heading. Lines inside a block are kept (joined with ``\\n``) so that the
section splitter can still spot a heading sitting on the first line of a block.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

SOURCE_TYPES = ("pdf", "latex", "text")
EXTENSIONS = {".pdf": "pdf", ".tex": "latex", ".latex": "latex", ".txt": "text", ".md": "text"}


@dataclass
class ExtractedDocument:
    blocks: list[str]
    parser: str
    pages: int | None = None
    warnings: list[str] = field(default_factory=list)
    headings: list[int] = field(default_factory=list)  # blocks known to be top-level headings (LaTeX \section)


def source_type_for(filename: str) -> str | None:
    return EXTENSIONS.get(Path(filename).suffix.lower())


def extract(path: Path | str, source_type: str) -> ExtractedDocument:
    path = Path(path)
    if source_type == "pdf":
        from backend.services.ai_detection.ingest.pdf import extract_pdf

        return extract_pdf(path)
    if source_type == "latex":
        from backend.services.ai_detection.ingest.latex import extract_latex

        return extract_latex(path.read_text(encoding="utf-8", errors="replace"))
    if source_type == "text":
        from backend.services.ai_detection.ingest.text import extract_text

        return extract_text(path.read_text(encoding="utf-8", errors="replace"))
    raise ValueError(f"Unsupported source type: {source_type}")
