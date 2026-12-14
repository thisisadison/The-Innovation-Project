"""Evaluation metrics (stage 3) and dev-set text cleaning."""

import importlib.util
from pathlib import Path

import pytest

from backend.services.ai_detection.evaluation import (
    auroc, bootstrap_auroc_ci, clopper_pearson_upper, operating_point, threshold_at_fpr,
)


def test_auroc_perfect_inverse_and_chance():
    assert auroc([0, 0, 1, 1], [0.1, 0.2, 0.8, 0.9]) == 1.0
    assert auroc([0, 0, 1, 1], [0.9, 0.8, 0.2, 0.1]) == 0.0
    assert auroc([0, 1], [0.5, 0.5]) == 0.5  # ties count half


def test_auroc_matches_pair_counting():
    labels = [0, 1, 0, 1, 1, 0, 0, 1]
    scores = [0.3, 0.4, 0.35, 0.9, 0.1, 0.1, 0.6, 0.6]
    pos = [s for y, s in zip(labels, scores) if y]
    neg = [s for y, s in zip(labels, scores) if not y]
    brute = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (len(pos) * len(neg))
    assert auroc(labels, scores) == pytest.approx(brute)


def test_auroc_needs_both_classes():
    assert auroc([1, 1], [0.2, 0.3]) is None


def test_threshold_respects_target_fpr():
    human = [i / 100 for i in range(100)]  # 0.00 .. 0.99
    t = threshold_at_fpr(human, 0.05)
    assert sum(h > t for h in human) <= 5
    assert sum(h > t for h in human) == 5
    assert sum(h > threshold_at_fpr(human, 0.0) for h in human) == 0


def test_operating_point():
    labels = [0] * 100 + [1] * 10
    scores = [i / 100 for i in range(100)] + [0.995] * 8 + [0.5, 0.2]
    op = operating_point(labels, scores, 0.01)
    assert op.false_positives == 1 and op.fpr == 0.01
    assert op.tpr == 0.8
    assert op.fpr_upper_95 > 0.01


def test_clopper_pearson_upper_known_values():
    # zero failures in n trials: upper bound = 1 - alpha**(1/n) ("rule of three" ~ 3/n)
    assert clopper_pearson_upper(0, 200) == pytest.approx(1 - 0.05 ** (1 / 200), abs=1e-4)
    assert clopper_pearson_upper(2, 200) == pytest.approx(0.0313, abs=1e-3)
    assert clopper_pearson_upper(5, 5) == 1.0


def test_bootstrap_ci_brackets_point_estimate():
    labels = [0, 1] * 30
    scores = [0.2 + (i % 7) / 20 if y == 0 else 0.4 + (i % 5) / 10 for i, y in enumerate(labels)]
    groups = [f"p{i // 2}" for i in range(len(labels))]
    lo, hi = bootstrap_auroc_ci(labels, scores, groups, n_boot=200)
    assert lo <= auroc(labels, scores) <= hi


def _load_build_dev_set():
    path = Path(__file__).resolve().parents[1] / "scripts" / "ai_detection" / "build_dev_set.py"
    spec = importlib.util.spec_from_file_location("build_dev_set", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_dev_set_cleaning_removes_formatting_tells():
    clean = _load_build_dev_set().clean
    human = "  We study the\n  spectrum of   the operator.\n  Results follow.  "
    assert clean(human) == "We study the spectrum of the operator. Results follow."
    assert clean("Abstract: We present a method.") == "We present a method."
