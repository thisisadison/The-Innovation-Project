"""Regression snapshots: 10 fixed open-access papers must keep their scorecards within tolerance.

Needs the PDFs (`python -I scripts/ai_detection/snapshots.py fetch`) and the encoder model (requirements-ai.txt and
its weights); otherwise skipped. After an intended change, re-record with `snapshots.py record` and say why in the
commit message.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("snapshots", ROOT / "scripts" / "ai_detection" / "snapshots.py")
snapshots = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(snapshots)

SNAPS = sorted(snapshots.SNAP_DIR.glob("*.json"))


def _encoder_ready() -> tuple[bool, str]:
    from backend.services.ai_detection.detectors.registry import get_detectors
    from backend.services.ai_detection.settings import load_settings

    import os

    old = os.environ.get("AI_DETECTORS")
    os.environ["AI_DETECTORS"] = "stylometry,encoder"
    try:
        dets = {d.name: d for d in get_detectors(load_settings())}
    finally:
        if old is None:
            os.environ.pop("AI_DETECTORS", None)
        else:
            os.environ["AI_DETECTORS"] = old
    enc = dets.get("encoder")
    return (enc.availability() if enc else (False, "encoder not configured"))


def test_snapshot_files_exist() -> None:
    assert len(SNAPS) == len(snapshots.PAPERS), "record the snapshots with scripts/ai_detection/snapshots.py record"


@pytest.mark.parametrize("snap_path", SNAPS, ids=[p.stem for p in SNAPS])
def test_scorecard_matches_snapshot(snap_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    pdf = snapshots.pdf_path(snap["name"])
    if not pdf.exists():
        pytest.skip("snapshot PDFs not downloaded: python -I scripts/ai_detection/snapshots.py fetch")
    monkeypatch.setenv("AI_DETECTORS", "stylometry,encoder")
    ok, why = _encoder_ready()
    if not ok:
        pytest.skip(f"encoder unavailable: {why}")
    card = snapshots.scorecard(pdf)
    if card["detector_versions"] != snap["detector_versions"] or card["baseline_version"] != snap["baseline_version"]:
        pytest.fail(f"versions changed ({snap['detector_versions']}, {snap['baseline_version']} -> "
                    f"{card['detector_versions']}, {card['baseline_version']}): re-record the snapshots on purpose")
    problems = snapshots.compare(snap, card)
    assert not problems, f"{snap['name']} ({snap['why']}):\n  " + "\n  ".join(problems)


def test_compare_tolerates_small_drift_and_flags_real_changes() -> None:
    snap = {"reference_count": 10, "overall_band": "low", "tolerance": snapshots.TOLERANCE,
            "sections": [{"type": "abstract", "words": 200, "scored": True, "chunks": 1, "score": 0.30, "band": "low"}]}
    same = json.loads(json.dumps(snap))
    same["sections"][0]["score"] = 0.31
    assert snapshots.compare(snap, same) == []
    moved = json.loads(json.dumps(snap))
    moved["sections"][0]["score"] = 0.40
    moved["reference_count"] = 8
    msgs = snapshots.compare(snap, moved)
    assert any("score" in m for m in msgs) and any("reference" in m for m in msgs)
