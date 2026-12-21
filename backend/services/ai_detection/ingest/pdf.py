"""PDF text extraction.

Primary: PyMuPDF block extraction with two-column reading order and running header/footer removal.
Fallback: pypdf (already a dashboard dependency) when PyMuPDF is not installed.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from backend.services.ai_detection.ingest import ExtractedDocument, UnreadableFile
from backend.services.ai_detection.textutils import dehyphenate, normalize_whitespace

LOCKED = "This PDF is password-protected. Save a copy without the password and upload that."
DAMAGED = "This PDF is damaged and could not be opened. Export it again and upload the new file."
_EDGE_FRACTION = 0.08  # top/bottom band of the page where running headers/footers live


def _signature(text: str) -> str:
    """Normalise a line so page-specific bits (page numbers) don't stop repeats from matching."""
    return re.sub(r"\d+", "#", text.strip().lower())[:80]


def _order_blocks(blocks: list[tuple[float, float, float, float, str]], width: float) -> list[tuple]:
    """Reading order for one- and two-column pages.

    Full-width blocks split the page into horizontal bands; inside a band, the left column is read before the right.
    """
    full, cols = [], []
    for b in blocks:
        x0, _y0, x1, _y1, _t = b
        if (x1 - x0) > 0.6 * width or (x0 < 0.45 * width and x1 > 0.55 * width):
            full.append(b)
        else:
            cols.append(b)
    full.sort(key=lambda b: b[1])
    ordered: list[tuple] = []
    remaining = sorted(cols, key=lambda b: b[1])
    for fb in full + [None]:
        limit = fb[1] if fb is not None else float("inf")
        band = [b for b in remaining if b[1] < limit]
        remaining = [b for b in remaining if b[1] >= limit]
        left = [b for b in band if b[0] < 0.5 * width]
        right = [b for b in band if b[0] >= 0.5 * width]
        ordered.extend(sorted(left, key=lambda b: b[1]))
        ordered.extend(sorted(right, key=lambda b: b[1]))
        if fb is not None:
            ordered.append(fb)
    return ordered


def _import_pymupdf():
    try:
        import pymupdf

        return pymupdf
    except ImportError:
        import fitz  # older PyMuPDF releases

        return fitz


def _extract_pymupdf(path: Path) -> ExtractedDocument:
    fitz = _import_pymupdf()

    warnings: list[str] = []
    pages: list[list[tuple]] = []
    edge_sigs: Counter[str] = Counter()
    try:
        opened = fitz.open(path)
    except fitz.FileDataError as exc:
        raise UnreadableFile(DAMAGED) from exc
    with opened as doc:
        if doc.needs_pass:
            raise UnreadableFile(LOCKED)
        page_count = doc.page_count
        for page in doc:
            width, height = page.rect.width, page.rect.height
            raw = [
                (b[0], b[1], b[2], b[3], b[4])
                for b in page.get_text("blocks")
                if b[6] == 0 and b[4].strip()  # text blocks only (type 1 = image)
            ]
            for b in raw:
                if b[1] < height * _EDGE_FRACTION or b[3] > height * (1 - _EDGE_FRACTION):
                    edge_sigs[_signature(b[4])] += 1
            pages.append(_order_blocks(raw, width))
            pages[-1] = [(b, height) for b in pages[-1]]

    repeat_min = max(2, int(0.5 * page_count))
    blocks: list[str] = []
    dropped = 0
    for page_blocks in pages:
        for (x0, y0, x1, y1, text), height in page_blocks:
            at_edge = y0 < height * _EDGE_FRACTION or y1 > height * (1 - _EDGE_FRACTION)
            stripped = text.strip()
            if at_edge and (edge_sigs[_signature(stripped)] >= repeat_min or re.fullmatch(r"[\d\s\-–/|]+", stripped)):
                dropped += 1
                continue
            cleaned = dehyphenate(normalize_whitespace(stripped))
            if cleaned:
                blocks.append(cleaned)
    total_chars = sum(len(b) for b in blocks)
    if page_count and total_chars / page_count < 200:
        warnings.append("Very little extractable text: the PDF may be scanned images. Results are unreliable.")
    return ExtractedDocument(blocks=blocks, parser="pymupdf", pages=page_count, warnings=warnings)


def _extract_pypdf(path: Path) -> ExtractedDocument:
    from pypdf import PdfReader

    reader = PdfReader(str(path), strict=False)
    lines: list[str] = []
    for page in reader.pages:
        try:
            lines.extend((page.extract_text() or "").split("\n"))
        except Exception:
            continue
        lines.append("")  # page break acts as a paragraph break

    # Rebuild paragraphs: break after a line that ends a sentence and is noticeably shorter than a full line.
    lengths = sorted(len(ln) for ln in lines if ln.strip())
    full_line = lengths[int(len(lengths) * 0.75)] if lengths else 80
    blocks, current = [], []
    for ln in lines:
        s = ln.strip()
        if not s:
            if current:
                blocks.append("\n".join(current))
                current = []
            continue
        current.append(s)
        if re.search(r"[.!?:]$", s) and len(s) < 0.8 * full_line:
            blocks.append("\n".join(current))
            current = []
    if current:
        blocks.append("\n".join(current))
    blocks = [dehyphenate(normalize_whitespace(b)) for b in blocks if b.strip()]
    warnings = ["Parsed with the basic pypdf fallback (install PyMuPDF for better layout handling)."]
    if len(reader.pages) and sum(len(b) for b in blocks) / len(reader.pages) < 200:
        warnings.append("Very little extractable text: the PDF may be scanned images. Results are unreliable.")
    return ExtractedDocument(blocks=blocks, parser="pypdf", pages=len(reader.pages), warnings=warnings)


def extract_pdf(path: Path) -> ExtractedDocument:
    try:
        _import_pymupdf()
    except ImportError:
        from pypdf.errors import DependencyError, FileNotDecryptedError, PdfReadError

        try:
            return _extract_pypdf(path)
        except (FileNotDecryptedError, DependencyError) as exc:  # DependencyError: no library to decrypt it
            raise UnreadableFile(LOCKED) from exc
        except PdfReadError as exc:
            raise UnreadableFile(DAMAGED) from exc
    return _extract_pymupdf(path)
