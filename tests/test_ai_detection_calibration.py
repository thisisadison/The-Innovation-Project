"""Stage 5: fitted fusion, baselines (DB and packaged), compatibility fallback, and evaluation statistics."""

from __future__ import annotations

import dataclasses
import random
from pathlib import Path

from backend.db.database import init_db
from backend.services.ai_detection.pipeline import Baseline, analyze_document, load_baseline, packaged_baseline
from backend.services.ai_detection.repository import get_active_baseline, save_baseline
from backend.services.ai_detection.scoring import fusion
from backend.services.ai_detection.scoring.aggregate import PAPER_RULES
from backend.services.ai_detection.settings import OWN_ENCODER, load_settings
from backend.services.ai_detection.textutils import SCORING_INPUT_VERSION

FIX = Path(__file__).parent / "fixtures" / "ai_detection"


def _toy(n: int = 400, seed: int = 1):
    rng = random.Random(seed)
    rows, labels = [], []
    for i in range(n):
        y = i % 2
        rows.append({"encoder.p_ai": min(0.999, max(0.001, rng.gauss(0.75 if y else 0.25, 0.15))),
                     "stylometry.sent_len_cv": rng.gauss(0.35 if y else 0.5, 0.1)})
        labels.append(y)
    return rows, labels


def test_fusion_fit_separates_and_round_trips() -> None:
    rows, labels = _toy()
    m = fusion.fit(rows, labels, ["encoder.p_ai", "stylometry.sent_len_cv"])
    assert m.coef[0] > 0 and m.coef[1] < 0  # more AI-like: higher p_ai, lower burstiness
    p_ai = m.predict({"encoder.p_ai": 0.9, "stylometry.sent_len_cv": 0.3})
    p_h = m.predict({"encoder.p_ai": 0.1, "stylometry.sent_len_cv": 0.6})
    assert p_ai > 0.9 > 0.1 > p_h
    again = fusion.FusionModel.from_dict(m.to_dict())
    assert again.predict({"encoder.p_ai": 0.9, "stylometry.sent_len_cv": 0.3}) == p_ai
    assert m.predict({"encoder.p_ai": 0.9}) is None  # missing input: caller falls back


def test_fusion_compatibility_check() -> None:
    m = fusion.FusionModel(["stylometry.sent_len_cv"], [0.4], [0.1], [-1.0], 0.0, detectors={"stylometry": "stylometry-v1"})
    assert m.compatible({"stylometry": "stylometry-v1"})[0]
    ok, why = m.compatible({"stylometry": "stylometry-v2"})
    assert not ok and "stylometry-v2" in why


def _baseline_rows(version: str, detectors: dict[str, str], moderate: float, elevated: float) -> list[dict]:
    m = fusion.FusionModel(["stylometry.sent_len_cv"], [0.45], [0.12], [-1.5], -2.0, detectors=detectors, version=version)
    return [{"version": version, "discipline": "all", "section_type": sec, "n_docs": 10, "n_chunks": 10,
             "thresholds": {"moderate": moderate, "elevated": elevated}, "stats": {"fusion": m.to_dict()}}
            for sec in ("all", "methods")]


def test_baseline_save_and_activate(tmp_path: Path) -> None:
    db = tmp_path / "t.db"
    init_db(db)
    save_baseline(_baseline_rows("v1", {"stylometry": "stylometry-v1"}, 0.3, 0.5), db_path=db)
    save_baseline(_baseline_rows("v2", {"stylometry": "stylometry-v1"}, 0.35, 0.55), db_path=db)
    rows = get_active_baseline(db)
    assert {r["version"] for r in rows} == {"v2"} and len(rows) == 2
    b = load_baseline(db)
    assert b.version == "v2" and b.fusion is not None
    t = b.thresholds(None, "methods", load_settings())
    assert t.calibrated and t.moderate == 0.35


def test_every_own_detector_gets_its_own_packaged_cut_offs() -> None:
    assert packaged_baseline().version == packaged_baseline(OWN_ENCODER).version == "pmc-20261224"
    assert packaged_baseline("ai-detector-sci-v2-modernbert").version == "pmc-20261216"
    assert packaged_baseline("some-other-model").version == "pmc-20261224"  # does not fit, and the analysis says so
    assert set(PAPER_RULES) == {OWN_ENCODER, "ai-detector-sci-v2-modernbert"}
    for row in packaged_baseline().rows:
        assert row["stats"]["stylometry"] and 0 < row["thresholds"]["moderate"] < row["thresholds"]["elevated"] < 1


def test_pipeline_uses_matching_fusion_and_falls_back_otherwise(tmp_path: Path) -> None:
    settings = dataclasses.replace(load_settings(), detectors=("stylometry",), citation_lookups=False)
    doc = FIX / "ai_style.txt"
    good = Baseline("v-good", _baseline_rows("v-good", {"stylometry": "stylometry-v1", "input": SCORING_INPUT_VERSION}, 0.2, 0.4))
    out = analyze_document(doc, "text", settings=settings, baseline=good)
    assert out.summary["calibrated"] and out.summary["fusion"] == "v-good"
    assert out.summary["baseline_version"] == "v-good"

    stale = Baseline("v-stale", _baseline_rows("v-stale", {"encoder": "some-other-model"}, 0.2, 0.4))
    out2 = analyze_document(doc, "text", settings=settings, baseline=stale)
    assert not out2.summary["calibrated"] and out2.summary["baseline_version"] is None
    assert any("does not match the running detectors" in w for w in out2.summary["warnings"])


def test_fisher_exact_matches_known_value() -> None:
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "scripts" / "ai_detection" / "fit_calibration.py"
    spec = importlib.util.spec_from_file_location("fit_calibration", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    # Classic tea-tasting table [[3, 1], [1, 3]]: two-sided p = 0.4857
    assert abs(mod.fisher_two_sided(3, 1, 1, 3) - 0.4857) < 1e-3
    assert mod.fisher_two_sided(10, 0, 0, 10) < 0.001


def _load_fit_calibration():
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "scripts" / "ai_detection" / "fit_calibration.py"
    spec = importlib.util.spec_from_file_location("fit_calibration_paper", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_cut_matches_pipeline_comparison() -> None:
    mod = _load_fit_calibration()
    vals = sorted(float(i) for i in range(100))  # 0..99
    t = mod.cut(vals, 0.05)
    assert sum(v >= t for v in vals) == 5  # the pipeline flags score >= threshold
    assert sum(v >= mod.cut(vals, 0.0) for v in vals) == 0


def test_paper_level_calibration_meets_targets() -> None:
    mod = _load_fit_calibration()
    rng = random.Random(3)
    sections = []
    for p in range(1000):
        for t in ("abstract", "introduction", "methods", "results", "discussion"):
            base = 0.2 if t == "methods" else 0.4
            sections.append({"paper": f"p{p}", "section_type": t, "score": min(1.0, max(0.0, rng.gauss(base, 0.15)))})
    th, qs = mod.calibrate(sections)
    for level, target in mod.TARGETS.items():
        k, n, _ = mod.papers_flagged(sections, mod.level_th(th, level))
        assert k / n <= target
        assert k / n >= target - 0.01  # not needlessly strict
    assert qs["elevated"] < qs["moderate"] < 0.05  # several sections per paper: each section must be stricter
    assert th["methods"]["moderate"] < th["abstract"]["moderate"]  # per-section thresholds follow each type
    assert all(v["elevated"] >= v["moderate"] for v in th.values())
