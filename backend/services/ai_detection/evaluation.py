"""Evaluation metrics for detectors (pure Python, no numpy/sklearn needed).

Labels: 1 = AI-generated, 0 = human. Scores: higher = more AI-like.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from dataclasses import dataclass


def auroc(labels: list[int], scores: list[float]) -> float | None:
    """Area under the ROC curve via the Mann-Whitney U statistic (ties count half)."""
    pos = [s for y, s in zip(labels, scores) if y == 1]
    neg = [s for y, s in zip(labels, scores) if y == 0]
    if not pos or not neg:
        return None
    order = sorted(range(len(scores)), key=lambda i: scores[i])
    ranks = [0.0] * len(scores)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and scores[order[j + 1]] == scores[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    rank_sum = sum(r for r, y in zip(ranks, labels) if y == 1)
    u = rank_sum - len(pos) * (len(pos) + 1) / 2
    return u / (len(pos) * len(neg))


def threshold_at_fpr(human_scores: list[float], fpr: float) -> float:
    """Smallest threshold such that at most ``fpr`` of human scores are strictly above it."""
    s = sorted(human_scores)
    allowed = math.floor(fpr * len(s))  # humans allowed above the threshold
    idx = len(s) - 1 - allowed
    return s[max(0, idx)]


@dataclass
class OperatingPoint:
    target_fpr: float
    threshold: float
    fpr: float
    tpr: float
    false_positives: int
    n_human: int
    fpr_upper_95: float  # Clopper-Pearson upper bound on the true FPR


def clopper_pearson_upper(k: int, n: int, alpha: float = 0.05) -> float:
    """One-sided upper (1 - alpha) bound for a binomial proportion with k successes out of n."""
    if n == 0:
        return 1.0
    if k >= n:
        return 1.0
    lo, hi = k / n, 1.0
    for _ in range(60):  # bisection on the binomial CDF
        mid = (lo + hi) / 2
        if _binom_cdf(k, n, mid) > alpha:
            lo = mid
        else:
            hi = mid
    return hi


def _binom_cdf(k: int, n: int, p: float) -> float:
    total, term = 0.0, (1 - p) ** n
    for i in range(k + 1):
        if i > 0:
            term *= (n - i + 1) / i * p / (1 - p)
        total += term
    return min(1.0, total)


def operating_point(labels: list[int], scores: list[float], target_fpr: float) -> OperatingPoint:
    human = [s for y, s in zip(labels, scores) if y == 0]
    ai = [s for y, s in zip(labels, scores) if y == 1]
    t = threshold_at_fpr(human, target_fpr)
    fp = sum(s > t for s in human)
    tp = sum(s > t for s in ai)
    return OperatingPoint(
        target_fpr=target_fpr,
        threshold=round(t, 6),
        fpr=fp / len(human) if human else 0.0,
        tpr=tp / len(ai) if ai else 0.0,
        false_positives=fp,
        n_human=len(human),
        fpr_upper_95=round(clopper_pearson_upper(fp, len(human)), 4),
    )


def bootstrap_auroc_ci(
    labels: list[int], scores: list[float], groups: list[str], *, n_boot: int = 300, seed: int = 11
) -> tuple[float | None, float | None]:
    """95% CI for AUROC, resampling *groups* (papers), not individual texts, to respect pairing."""
    by_group: dict[str, list[int]] = defaultdict(list)
    for i, g in enumerate(groups):
        by_group[g].append(i)
    keys = list(by_group)
    if len(keys) < 2:
        return None, None
    rng = random.Random(seed)
    stats = []
    for _ in range(n_boot):
        idx = [i for _ in keys for i in by_group[rng.choice(keys)]]
        a = auroc([labels[i] for i in idx], [scores[i] for i in idx])
        if a is not None:
            stats.append(a)
    if not stats:
        return None, None
    stats.sort()
    return round(stats[int(0.025 * len(stats))], 4), round(stats[min(len(stats) - 1, int(0.975 * len(stats)))], 4)
