"""Pack a section's paragraphs into ~200-400 word chunks with character offsets into the section text."""

from __future__ import annotations

from dataclasses import dataclass

from backend.services.ai_detection.textutils import sentences, word_count


@dataclass
class Chunk:
    position: int
    start_char: int
    end_char: int
    text: str
    word_count: int
    scored: bool = True


@dataclass
class _Piece:
    start: int
    end: int
    words: int


def _pieces(section_text: str, paragraphs: list[str], max_words: int) -> list[_Piece]:
    """Paragraphs as pieces; paragraphs longer than ``max_words`` are split at sentence boundaries."""
    out: list[_Piece] = []
    cursor = 0
    for para in paragraphs:
        p_start = section_text.find(para, cursor)
        if p_start < 0:
            p_start = cursor
        cursor = p_start + len(para)
        n = word_count(para)
        if n <= max_words:
            out.append(_Piece(p_start, p_start + len(para), n))
            continue
        s_cursor = p_start
        group_start, group_words, group_end = None, 0, p_start
        for sent in sentences(para):
            # sentences() normalises whitespace; locate by the first few characters
            probe = sent[:40]
            idx = section_text.find(probe, s_cursor)
            s_start = idx if idx >= 0 else s_cursor
            s_end = min(s_start + len(sent), p_start + len(para))
            s_cursor = s_end
            sw = word_count(sent)
            if group_start is not None and group_words + sw > max_words:
                out.append(_Piece(group_start, group_end, group_words))
                group_start, group_words = None, 0
            if group_start is None:
                group_start = s_start
            group_words += sw
            group_end = s_end
        if group_start is not None:
            out.append(_Piece(group_start, p_start + len(para), group_words))
    return out


def chunk_section(
    paragraphs: list[str],
    *,
    target_words: int = 300,
    max_words: int = 400,
    min_words: int = 50,
) -> list[Chunk]:
    section_text = "\n\n".join(paragraphs)
    pieces = _pieces(section_text, paragraphs, max_words)
    groups: list[list[_Piece]] = []
    current: list[_Piece] = []
    current_words = 0
    for piece in pieces:
        if current and current_words + piece.words > max_words:
            groups.append(current)
            current, current_words = [], 0
        current.append(piece)
        current_words += piece.words
        if current_words >= target_words:
            groups.append(current)
            current, current_words = [], 0
    if current:
        # A short tail is merged into the previous chunk rather than scored on its own.
        if groups and current_words < min_words:
            groups[-1].extend(current)
        else:
            groups.append(current)

    chunks: list[Chunk] = []
    for i, group in enumerate(groups):
        start, end = group[0].start, group[-1].end
        n = sum(p.words for p in group)
        chunks.append(Chunk(i, start, end, section_text[start:end], n, scored=n >= min_words))
    return chunks
