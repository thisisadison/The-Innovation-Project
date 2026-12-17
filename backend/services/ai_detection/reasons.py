"""Why was a passage flagged? Named writing patterns that are unusual for human papers and that push our detector's
score up.

The detector itself gives no reasons: its last layer mixes everything into one score. Instead, scripts/ai_detection/
fit_reasons.py measures how strongly each pattern below moves that score and stores the weights per detector version in
``reason_weights/``. A reason says what the detector reacts to, not that AI wrote the text, and the patterns explain only
part of the score. Nothing here changes a score, a band or a label.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from backend.services.ai_detection.detectors.stylometry import _MARKER_RE, features
from backend.services.ai_detection.textutils import scoring_text, sentences, words

WEIGHTS_DIR = Path(__file__).parent / "reason_weights"
MAX_REASONS = 3
MIN_COUNT = 2  # one em dash or one "moreover" is never a reason
MAX_CHANCE = 0.05  # a count at least this likely at the usual rate can be chance (short passages)
MIN_SENTENCES = 5  # sentence lengths cannot be "even" in fewer
MIN_PUSH = 0.3  # smallest push on the detector's logit worth showing
MAX_Z = 4.0  # one extreme value must not drown the rest

_LINKING_RE = re.compile(
    r"\b(?:(?:furthermore|moreover|additionally|notably|consequently|importantly|collectively|in addition|in contrast|"
    r"in summary|taken together)\b|overall(?=,)|as a result(?=,))", re.IGNORECASE)  # not "overall survival"
# ", highlighting the need": a clause tacked on with an -ing verb. The excluded words are prepositions or list items.
_ING_RE = re.compile(
    r"(?<=, )(?:thereby |thus |further )?(?!(?:including|according|following|depending|during|regarding|concerning|"
    r"excluding|assuming|using|being|corresponding|beginning|meaning|ranging|nothing|something|anything|everything)\b)"
    r"[a-z]{2,}ing\b(?! (?:and|or)\b)(?: [\w-]+){0,3}")
_TRIAD_RE = re.compile(r"\b[a-z][\w-]+(?: [a-z][\w-]+)?, [a-z][\w-]+(?: [a-z][\w-]+)?, (?:and|or) [a-z][\w-]+")
_ABSTRACT_RE = re.compile(r"\b\w{4,}(?:tion|ment|ity|ness|ance|ence)s?\b", re.IGNORECASE)
# "these findings", "this approach". Left out: "this is", "this suggests", and a paper naming itself ("this study").
_THIS_NOUN_RE = re.compile(
    r"\b(?:this|these) (?!(?:is|are|was|were|has|have|had|can|could|may|might|will|would|should|must|does|do|did|in|to|and|"
    r"of|paper|study|work|article|manuscript|review|thesis|two|three|(?:include|allow|suggest|make|mean|lead|enable|"
    r"indicate|show|provide|require|ensure|give|demonstrate|reflect|represent)s?|impl(?:y|ies)|results in)\b)[a-z][\w-]+",
    re.IGNORECASE)
_EM_DASH_RE = re.compile(r"(?:[\w)]+ ?)?—(?: ?[\w(]+)?")
_PASSIVE_RE = re.compile(r"\b(?:is|are|was|were|be|been|being) (?:\w+ly )?\w+(?:ed|en)\b", re.IGNORECASE)
_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")
_BRACKET_RE = re.compile(r"\(")


def _ai_words(text: str) -> list[tuple[int, int]]:
    return [m.span() for m in _MARKER_RE.finditer(text) if not _LINKING_RE.fullmatch(m.group())]


def _find(rx: re.Pattern[str]):
    return lambda text: [m.span() for m in rx.finditer(text)]


@dataclass(frozen=True)
class Pattern:
    key: str
    more: bool = True  # True: AI-like when there is more of it than usual; False: when there is less
    find: Any = None  # counted patterns: text -> spans
    feature: str = ""  # other patterns: name of a stylometry feature, or "word_len"


PATTERNS = (
    Pattern("ai_words", find=_ai_words),
    Pattern("linking", find=_find(_LINKING_RE)),
    Pattern("ing_clause", find=_find(_ING_RE)),
    Pattern("triads", find=_find(_TRIAD_RE)),
    Pattern("abstract_nouns", find=_find(_ABSTRACT_RE)),
    Pattern("this_noun", find=_find(_THIS_NOUN_RE)),
    Pattern("em_dash", find=_find(_EM_DASH_RE)),
    Pattern("long_words", feature="word_len"),
    Pattern("varied_words", feature="mattr"),
    Pattern("even_sentences", more=False, feature="sent_len_cv"),
    Pattern("few_passives", more=False, find=_find(_PASSIVE_RE)),
    Pattern("few_numbers", more=False, find=_find(_NUMBER_RE)),
    Pattern("few_brackets", more=False, find=_find(_BRACKET_RE)),
)
BY_KEY = {p.key: p for p in PATTERNS}


def measure(text: str) -> dict[str, float]:
    """Every pattern's value: occurrences per 1,000 words for counted patterns, else the feature itself."""
    clean = scoring_text(text)
    tokens = words(clean)
    n = max(len(tokens), 1)
    other = features(clean) | {"word_len": sum(map(len, tokens)) / n}
    return {p.key: 1000.0 * len(p.find(text)) / n if p.find else float(other[p.feature]) for p in PATTERNS}


def excess(key: str, value: float, usual: dict[str, float]) -> float:
    """How far a value lies from the human average, in human standard deviations; positive = towards AI-like."""
    z = (value - usual["mean"]) / usual["sd"] if usual["sd"] else 0.0
    return max(-MAX_Z, min(MAX_Z, z if BY_KEY[key].more else -z))


def is_unusual(key: str, value: float, usual: dict[str, float]) -> bool:
    """Beyond what 9 in 10 human passages of this section type show."""
    return value > usual["edge"] if BY_KEY[key].more else value < usual["edge"]


def _chance(count: int, usual: float) -> float:
    """Probability of ``count`` or more when ``usual`` are expected (Poisson)."""
    return 1.0 - sum(math.exp(-usual) * usual**i / math.factorial(i) for i in range(count))


@lru_cache(maxsize=8)
def load_weights(encoder_version: str) -> dict[str, Any] | None:
    """The weights fitted for exactly this detector, or None: another detector reacts to other things."""
    for path in WEIGHTS_DIR.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["encoder"] == encoder_version:
            return data
    return None


def explain(text: str, section_type: str, weights: dict[str, Any]) -> list[dict[str, Any]]:
    """Up to three reasons for a flagged passage, strongest first; empty when no named pattern stands out.

    ``value`` and ``usual`` are counts in a passage of this length for counted patterns. ``spans`` are offsets into
    ``text``, so no manuscript text is copied.
    """
    usual_all = weights["usual"].get(section_type) or weights["usual"]["body"]
    values = measure(text)
    n_words = len(words(scoring_text(text)))
    found = []
    for key, weight in weights["weights"].items():
        pattern, usual, value = BY_KEY[key], usual_all[key], values[key]
        push = weight * excess(key, value, usual)
        if push < MIN_PUSH or not is_unusual(key, value, usual):
            continue
        if key == "even_sentences" and len(sentences(text)) < MIN_SENTENCES:
            continue
        spans: list[tuple[int, int]] = []
        shown, normal = value, usual["mean"]
        if pattern.find:
            spans = pattern.find(text)
            shown, normal = len(spans), normal * n_words / 1000.0
            if pattern.more and (shown < MIN_COUNT or _chance(shown, normal) > MAX_CHANCE):
                continue
        found.append((push, {"key": key, "value": round(shown, 3), "usual": round(normal, 3),
                             "spans": [list(s) for s in spans] if pattern.more else []}))
    found.sort(key=lambda f: -f[0])
    return [r for _, r in found[:MAX_REASONS]]
