"""Plain-language result: a label for each passage and a headline for the whole text.

The headline can only say AI when the calibrated article band does, so the false-positive rate measured for the bands
also holds for the headline. Flagged passages in an otherwise Low article are reported as passages to check.
"""

from __future__ import annotations

from typing import Any

from backend.services.ai_detection.scoring.aggregate import BAND_ELEVATED, BAND_LOW, BAND_MODERATE

# Passage labels
HUMAN = "human"
POSSIBLE = "possible"
AI_WRITTEN = "ai_written"
AI_POLISHED = "ai_polished"
AI_UNCLEAR = "ai_unclear"  # likely AI; written or polished not decided

# Headlines
V_HUMAN = "human"
V_HUMAN_CHECK = "human_check"  # article band Low, but some passages are flagged
V_PARTS_POSSIBLE = "parts_possible"
V_PARTS_LIKELY = "parts_likely"
V_POSSIBLE = "possible"
V_LIKELY = "likely"
VERDICTS = (V_HUMAN, V_HUMAN_CHECK, V_PARTS_POSSIBLE, V_PARTS_LIKELY, V_POSSIBLE, V_LIKELY)

WHOLE_TEXT_SHARE = 0.5  # flagged words at or above this share: the headline speaks about the text, not parts of it
TYPE_MAJORITY = 2 / 3  # the headline says written or polished only if this share of the typed flagged words agrees


def passage_label(band: str | None, ai_type: str | None) -> str | None:
    if band is None:
        return None
    if band == BAND_LOW:
        return HUMAN
    if band == BAND_MODERATE:
        return POSSIBLE
    return {"written": AI_WRITTEN, "polished": AI_POLISHED}.get(ai_type or "", AI_UNCLEAR)


def text_verdict(overall_band: str | None, chunks: list[dict[str, Any]], *, check_elevated_only: bool = False) -> dict[str, Any]:
    """Headline, counts and word shares from the scored passages (each with ``band``, ``word_count``, ``ai_type``).
    ``check_elevated_only`` (with the paper rule): the headline of a Low paper asks for a check only if a passage is
    Elevated, because one in five human papers has a Moderate one. The passages stay marked in the text."""
    scored = [c for c in chunks if c.get("band")]
    flagged = [c for c in scored if c["band"] != BAND_LOW]
    total = sum(c["word_count"] for c in scored)
    out: dict[str, Any] = {
        "verdict": None,
        "verdict_type": None,
        "flagged_chunks": len(flagged),
        "scored_chunks": len(scored),
        "flagged_share": None,
        "label_shares": {},
    }
    if not overall_band or not total:
        return out
    out["flagged_share"] = round(sum(c["word_count"] for c in flagged) / total, 4)
    words: dict[str, int] = {}
    for c in scored:
        label = passage_label(c["band"], c.get("ai_type"))
        words[label] = words.get(label, 0) + c["word_count"]
    out["label_shares"] = {k: round(v / total, 4) for k, v in words.items()}

    if overall_band == BAND_LOW:
        check = [c for c in flagged if c["band"] == BAND_ELEVATED] if check_elevated_only else flagged
        out["verdict"] = V_HUMAN_CHECK if check else V_HUMAN
        return out
    whole = out["flagged_share"] >= WHOLE_TEXT_SHARE
    if overall_band == BAND_ELEVATED:
        out["verdict"] = V_LIKELY if whole else V_PARTS_LIKELY
    else:
        out["verdict"] = V_POSSIBLE if whole else V_PARTS_POSSIBLE
    out["verdict_type"] = _main_type(flagged)
    return out


def _main_type(flagged: list[dict[str, Any]]) -> str | None:
    """Written or polished, if most flagged words have a type and most of those agree."""
    by_type = {t: sum(c["word_count"] for c in flagged if c.get("ai_type") == t) for t in ("written", "polished")}
    typed = sum(by_type.values())
    if typed * 2 < sum(c["word_count"] for c in flagged):
        return None
    best = max(by_type, key=lambda t: by_type[t])
    return best if typed and by_type[best] >= TYPE_MAJORITY * typed else None
