"""Document extraction helpers for Ethics Pre-Check (PDF, DOCX, LaTeX, plain text, or AI Detection reuse)."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from backend.db.database import get_connection
from backend.services.ai_detection.ingest import ExtractedDocument, extract

ETHICS_EXTENSIONS: dict[str, str] = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".tex": "latex",
    ".latex": "latex",
    ".txt": "text",
    ".md": "text",
}

_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_SKIP_TITLE_RE = re.compile(
    r"^(?:original article|research article|review|perspective|commentary|letter|editorial|"
    r"manuscript|preprint|article|brief communication|short report|open access|"
    r"page \d+|volume \d+|doi\s*:|https?://)",
    re.IGNORECASE,
)


def source_type_for_ethics(filename: str) -> str | None:
    return ETHICS_EXTENSIONS.get(Path(filename).suffix.lower())


def _extract_paragraph_text(p_elem: ET.Element) -> str:
    parts: list[str] = []
    for node in p_elem.iter():
        tag = node.tag
        if tag == f"{_W_NS}t" and node.text:
            parts.append(node.text)
        elif tag == f"{_W_NS}tab":
            parts.append(" ")
        elif tag == f"{_W_NS}br":
            parts.append("\n")
    return re.sub(r"[ \t]+", " ", "".join(parts)).strip()


def extract_docx(path: Path | str) -> ExtractedDocument:
    """Extract ordered paragraphs and table rows from a .docx archive using stdlib XML parsing."""
    docx_path = Path(path)
    blocks: list[str] = []
    warnings: list[str] = []
    try:
        with zipfile.ZipFile(docx_path) as zf:
            if "word/document.xml" not in zf.namelist():
                return ExtractedDocument(
                    blocks=[],
                    parser="docx-stdlib",
                    warnings=["DOCX archive is missing word/document.xml"],
                )
            xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            body = root.find(f"{_W_NS}body")
            if body is None:
                body = root
            for child in body:
                if child.tag == f"{_W_NS}p":
                    txt = _extract_paragraph_text(child)
                    if txt:
                        blocks.append(txt)
                elif child.tag == f"{_W_NS}tbl":
                    for row in child.findall(f".//{_W_NS}tr"):
                        cell_texts: list[str] = []
                        for cell in row.findall(f"./{_W_NS}tc"):
                            c_parts = [
                                _extract_paragraph_text(p)
                                for p in cell.findall(f".//{_W_NS}p")
                            ]
                            c_joined = " ".join(p for p in c_parts if p).strip()
                            if c_joined:
                                cell_texts.append(c_joined)
                        if cell_texts:
                            blocks.append(" | ".join(cell_texts))
    except (zipfile.BadZipFile, ET.ParseError, OSError) as exc:
        warnings.append(f"Could not parse DOCX: {exc}")
    return ExtractedDocument(blocks=blocks, parser="docx-stdlib", warnings=warnings)


def extract_ethics_document(path: Path | str, source_type: str) -> ExtractedDocument:
    """Dispatch document extraction for Ethics Pre-Check."""
    p = Path(path)
    if source_type == "docx":
        return extract_docx(p)
    return extract(p, source_type)


def extract_from_ai_analysis(
    analysis_id: int,
    db_path: Path | str,
) -> tuple[ExtractedDocument, dict[str, Any]]:
    """Load an existing AI Detection manuscript (file on disk if present, else stored section text)."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, source_type, filename, title, file_path, status, text_purged
            FROM aid_analyses
            WHERE id = ?
            """,
            (analysis_id,),
        ).fetchone()
        if not row:
            raise LookupError(f"AI Detection analysis {analysis_id} not found")

        meta = dict(row)
        file_path_raw = meta.get("file_path")
        if file_path_raw:
            fp = Path(file_path_raw)
            if fp.is_file():
                doc = extract_ethics_document(fp, meta["source_type"])
                if doc.blocks:
                    return doc, meta

        sections = conn.execute(
            """
            SELECT heading, text
            FROM aid_sections
            WHERE analysis_id = ?
            ORDER BY position ASC, id ASC
            """,
            (analysis_id,),
        ).fetchall()

    blocks: list[str] = []
    for s in sections:
        heading = (s["heading"] or "").strip()
        text = (s["text"] or "").strip()
        if heading:
            blocks.append(heading)
        if text:
            for para in re.split(r"\n\s*\n", text):
                cleaned = para.strip()
                if cleaned:
                    blocks.append(cleaned)

    warnings: list[str] = []
    if not blocks:
        warnings.append("No stored text or source file found for this AI Detection entry.")
    else:
        warnings.append("Extracted from stored AI Detection sections (original file unavailable).")
    return ExtractedDocument(blocks=blocks, parser="aid-sections", warnings=warnings), meta


def infer_title(doc: ExtractedDocument, fallback_name: str | None = None) -> str:
    """Pick a clean manuscript title from the first substantial non-header block."""
    for block in doc.blocks[:8]:
        first_line = " ".join(block.splitlines()).strip()
        if len(first_line) < 12 or len(first_line) > 220:
            continue
        if _SKIP_TITLE_RE.match(first_line):
            continue
        if first_line.lower().startswith(("abstract", "introduction", "keywords", "authors:")):
            continue
        return first_line[:180]
    if fallback_name:
        return Path(fallback_name).stem[:180]
    return "Untitled Manuscript"
