"""The check and update tool for new AI models (scripts/ai_detection/model_watch.py): made-up data, no model needed."""

import json
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "ai_detection"))

import model_watch as mw  # noqa: E402

PASSAGE = " ".join(f"The samples in group {i} were measured again after two weeks." for i in range(8))


def test_passages_from_jsonl_and_folder(tmp_path):
    f = tmp_path / "p.jsonl"
    f.write_text("\n".join(json.dumps(r) for r in [{"text": PASSAGE, "section_type": "methods"}, {"text": PASSAGE},
                                                    {"text": "Too short."}]), encoding="utf-8")
    rows = mw.load_passages(f)
    assert len(rows) == 1 and rows[0]["section_type"] == "methods" and rows[0]["label"] == 1  # repeat and short one dropped
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "01.txt").write_text(PASSAGE, encoding="utf-8")
    assert [(r["id"], r["section_type"]) for r in mw.load_passages(tmp_path / "d")] == [("01", "body")]


@pytest.mark.parametrize("k, n, start", [(96, 100, "still covered"), (70, 100, "update needed"), (30, 30, "too few")])
def test_verdict(k, n, start):
    assert mw.verdict(k, n).startswith(start)


def test_verdict_says_when_it_is_close():
    assert "close to" in mw.verdict(41, 50) and "close to" not in mw.verdict(960, 1000)


def test_rates_use_the_same_false_flags_and_keep_translations_apart():
    human = [{"label": 0, "source": "a", "generator": "human"}] * 200
    rows = human + [{"label": 1, "source": "a"}, {"label": 1, "source": "a", "new": True}, {"label": 0, "source": "translated"}]
    r = mw.rates(rows, [i / 200 for i in range(200)] + [2.0, 0.5, 3.0])
    assert r["human"] == pytest.approx(mw.FPR, abs=0.006)
    assert (r["known"], r["new"], r["translated"]) == (1.0, 0.0, 1.0)


def test_weights_give_each_part_its_share():
    rows = ([{"label": 1, "source": "a"}] * 10 + [{"label": 1, "source": "a", "new": True}] * 2
            + [{"label": 0, "source": "a"}] * 5 + [{"label": 0, "source": "translated"}])
    w = mw.row_weights(rows)
    assert sum(w[:12]) == pytest.approx(1) and sum(w[12:]) == pytest.approx(1) and sum(w[10:12]) == pytest.approx(mw.NEW_SHARE)


def test_pass_marks():
    before = {"new": 0.70, "known": 0.95}
    assert mw.passed(before, {"new": 0.81, "known": 0.945})
    assert not mw.passed(before, {"new": 0.78, "known": 0.95})
    assert not mw.passed(before, {"new": 0.95, "known": 0.93})


def test_refit_learns_the_new_model_and_starts_from_the_old_decision():
    np, _ = pytest.importorskip("numpy"), pytest.importorskip("torch")
    rng = np.random.default_rng(0)
    h = rng.normal(size=(300, 4))
    y = np.repeat([0.0, 1.0, 1.0], 100)
    h[100:200, 0] += 6  # known AI: the old decision looks at the first number
    h[200:, 1] += 6     # new AI: only the second number shows it
    offset = 2 * (h[:, 0] - 3)
    w = np.ones(300)
    d, b = mw.refit(h, offset, y, w, 1e-3)
    z = offset + h @ d + b
    assert (offset[200:] > 0).mean() < 0.1 and (z[200:] > 0).mean() > 0.95 and (z[:100] > 0).mean() < 0.05
    d, _ = mw.refit(h, offset, y, w, 1e6)
    assert abs(d).max() < 1e-3  # a huge penalty changes nothing


def test_the_same_paper_stays_on_one_side():
    groups = [f"arxiv:{random.Random(i).random()}" for i in range(2000)]
    share = sum(mw.held_back(g, 0.4) for g in groups) / len(groups)
    assert 0.36 < share < 0.44 and all(mw.held_back(g, 0.4) == mw.held_back(g, 0.4) for g in groups[:10])
