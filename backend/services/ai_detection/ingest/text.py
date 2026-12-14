"""Plain-text / pasted manuscripts."""

from __future__ import annotations

import re

from backend.services.ai_detection.ingest import ExtractedDocument
from backend.services.ai_detection.textutils import dehyphenate, normalize_whitespace


def extract_text(raw: str) -> ExtractedDocument:
    text = dehyphenate(normalize_whitespace(raw))
    if "\n\n" in text:
        blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    else:
        # No blank lines (e.g. pasted from a PDF viewer): every line is its own block.
        blocks = [ln.strip() for ln in text.split("\n") if ln.strip()]
    warnings = [] if blocks else ["No text found."]
    return ExtractedDocument(blocks=blocks, parser="text", warnings=warnings)
