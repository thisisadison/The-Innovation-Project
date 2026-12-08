"""Signal B: stylometric features (CPU only, no model).

Features per chunk:
  * sentence-length mean / SD / coefficient of variation ("burstiness": LLM prose tends to be more uniform)
  * lexical diversity: MTLD and moving-average type-token ratio (MATTR, 50-word window)
  * LLM marker rate: hits per 1,000 words from a lexicon of words/phrases that became sharply over-represented in
    academic writing after 2023 (e.g. "delve", "intricate", "underscore", "showcase", "pivotal")

Until a baseline is built (milestone 4) the score uses provisional priors for human academic prose and is marked
uncalibrated. With a baseline, features are z-scored against the matching discipline/section statistics.
"""

from __future__ import annotations

import math
import re
from statistics import fmean, pstdev

from backend.services.ai_detection.detectors.base import Detector, DetectorContext, DetectorResult
from backend.services.ai_detection.textutils import sentences, words

# Words / phrases over-represented in LLM-assisted academic text. Inflections are covered by the regex stems.
# STRONG: sharp post-2023 frequency jumps, rare in pre-2022 human academic prose.
_STRONG_PATTERNS = [
    r"delv(?:e|es|ed|ing)", r"intricat(?:e|ely|acies|acy)", r"underscor(?:e|es|ed|ing)", r"showcas(?:e|es|ed|ing)",
    r"pivotal", r"meticulous(?:ly)?", r"realms?", r"commendabl[ey]", r"noteworthy", r"garner(?:s|ed|ing)?",
    r"multifaceted", r"paramount", r"tapestry", r"seamless(?:ly)?", r"bolster(?:s|ed|ing)?",
    r"invaluable", r"unravel(?:s|ed|ing|led|ling)?", r"embark(?:s|ed|ing)?",
    r"groundbreaking", r"holistic(?:ally)?", r"interplay", r"testament",
    r"navigat(?:e|es|ing) the", r"ever-evolving", r"game-?changer",
    r"in the realm of", r"it is (?:important|crucial|worth) (?:to note|noting)", r"plays? a (?:crucial|pivotal|vital) role",
    r"pav(?:e|es|ed|ing) the way", r"a deeper understanding", r"(?:rich|complex) tapestry", r"in today's",
    r"valuable insights?",
]
# WEAK: also LLM-favoured, but ordinary in human (and especially non-native) academic English, so counted at a
# quarter weight to avoid penalising ESL authors for textbook connectives.
_WEAK_PATTERNS = [
    r"furthermore", r"moreover", r"notably", r"additionally", r"comprehensive(?:ly)?", r"crucial(?:ly)?",
    r"robust(?:ness)?", r"leverag(?:e|es|ed|ing)", r"foster(?:s|ed|ing)?", r"underpin(?:s|ned|ning)?", r"landscape",
    r"nuanced?", r"elucidat(?:e|es|ed|ing)", r"synerg(?:y|ies|istic)", r"harness(?:es|ed|ing)?", r"cutting-edge",
    r"shed(?:s|ding)? (?:new )?light on", r"align(?:s|ed)? with",
]
_WEAK_WEIGHT = 0.25
_STRONG_RE = re.compile(r"\b(?:" + "|".join(_STRONG_PATTERNS) + r")\b", re.IGNORECASE)
_WEAK_RE = re.compile(r"\b(?:" + "|".join(_WEAK_PATTERNS) + r")\b", re.IGNORECASE)
_MARKER_RE = re.compile(r"\b(?:" + "|".join(_STRONG_PATTERNS + _WEAK_PATTERNS) + r")\b", re.IGNORECASE)

# Provisional priors for human-written academic prose (replaced by baseline statistics once built).
DEFAULT_PRIORS: dict[str, dict[str, float]] = {
    "sent_len_cv": {"mean": 0.45, "sd": 0.12},
    "marker_rate": {"mean": 1.0, "sd": 2.0},
    "mattr": {"mean": 0.72, "sd": 0.05},
    "mtld": {"mean": 80.0, "sd": 25.0},
    "sent_len_mean": {"mean": 23.0, "sd": 6.0},
}
# Logistic weights on z-scores (direction: + means "more AI-like"). Lexical diversity is reported but not weighted
# until the baseline shows which direction holds for this corpus.
_WEIGHTS = {"sent_len_cv": -0.9, "marker_rate": 1.2}
_BIAS = -1.0


def _mtld_pass(tokens: list[str], threshold: float) -> float:
    factors, types, count = 0.0, set(), 0
    for tok in tokens:
        count += 1
        types.add(tok)
        if len(types) / count <= threshold:
            factors += 1
            types, count = set(), 0
    if count:
        ttr = len(types) / count
        factors += (1 - ttr) / (1 - threshold) if ttr < 1 else 0
    return len(tokens) / factors if factors else float(len(tokens))


def mtld(tokens: list[str], threshold: float = 0.72) -> float:
    if len(tokens) < 10:
        return float("nan")
    return (_mtld_pass(tokens, threshold) + _mtld_pass(tokens[::-1], threshold)) / 2


def mattr(tokens: list[str], window: int = 50) -> float:
    if not tokens:
        return float("nan")
    if len(tokens) <= window:
        return len(set(tokens)) / len(tokens)
    counts: dict[str, int] = {}
    for tok in tokens[:window]:
        counts[tok] = counts.get(tok, 0) + 1
    ratios = [len(counts) / window]
    for i in range(window, len(tokens)):
        out_tok, in_tok = tokens[i - window], tokens[i]
        counts[out_tok] -= 1
        if counts[out_tok] == 0:
            del counts[out_tok]
        counts[in_tok] = counts.get(in_tok, 0) + 1
        ratios.append(len(counts) / window)
    return fmean(ratios)


def features(text: str) -> dict[str, float]:
    sents = sentences(text)
    lengths = [len(words(s)) for s in sents if words(s)]
    tokens = [w.lower() for w in words(text)]
    n = len(tokens)
    mean_len = fmean(lengths) if lengths else 0.0
    sd_len = pstdev(lengths) if len(lengths) > 1 else 0.0
    strong = len(_STRONG_RE.findall(text))
    weak = len(_WEAK_RE.findall(text))
    markers = strong + _WEAK_WEIGHT * weak
    return {
        "words": float(n),
        "sentences": float(len(lengths)),
        "sent_len_mean": round(mean_len, 3),
        "sent_len_sd": round(sd_len, 3),
        "sent_len_cv": round(sd_len / mean_len, 4) if mean_len else 0.0,
        "mattr": round(mattr(tokens), 4) if n else 0.0,
        "mtld": round(mtld(tokens), 3) if n >= 10 else 0.0,
        "marker_strong": float(strong),
        "marker_weak": float(weak),
        "marker_rate": round(1000.0 * markers / n, 3) if n else 0.0,
    }


def marker_spans(text: str) -> list[tuple[int, int]]:
    """Character spans of LLM-marker hits (for highlighting in the UI)."""
    return [m.span() for m in _MARKER_RE.finditer(text)]


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


class StylometryDetector(Detector):
    name = "stylometry"
    version = "stylometry-v1"
    description = "Sentence-length burstiness, lexical diversity and LLM marker vocabulary (CPU, no model)."

    def score(self, texts: list[str], ctx: DetectorContext) -> list[DetectorResult]:
        priors = ctx.baseline_stats or DEFAULT_PRIORS
        results = []
        for text in texts:
            f = features(text)
            if f["sentences"] < 3:
                results.append(DetectorResult(None, f))
                continue
            z: dict[str, float] = {}
            for key, stat in priors.items():
                if key in f and stat.get("sd"):
                    z[key] = (f[key] - stat["mean"]) / stat["sd"]
            logit = _BIAS + sum(w * max(-4.0, min(4.0, z.get(k, 0.0))) for k, w in _WEIGHTS.items())
            f.update({f"z_{k}": round(v, 3) for k, v in z.items()})
            results.append(DetectorResult(round(_sigmoid(logit), 4), f))
        return results
