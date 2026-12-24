"""Reasons for a flagged passage: what counts as a pattern, when it is shown, and that it never touches the result."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest

from backend.services.ai_detection import pipeline
from backend.services.ai_detection import reasons as rs
from backend.services.ai_detection.settings import OWN_ENCODER, load_settings
from tests.test_ai_detection_api import env  # noqa: F401  (fixture)

FIXTURES = Path(__file__).parent / "fixtures" / "ai_detection"
API = "/api/ai-detection"
WEIGHTS = rs.load_weights("ai-detector-sci-v2-modernbert")  # a fixed list of patterns, to test how reasons work
PLAIN = "We took water from the lake in May and kept it cold. The fish ate less as it got warm. " * 8
STYLED = (
    "The model was trained on lake data, highlighting the need for care, and it ran for a day, offering a clear view. "
    "It underscores a pivotal and intricate link. These findings and this approach support these methods and this view. ")


@pytest.mark.parametrize("key,text,found", [
    ("ai_words", "This pivotal link is robust. Moreover, it holds.", ["pivotal", "robust"]),
    ("linking", "Moreover, overall survival rose. Overall, it held.", ["Moreover", "Overall"]),
    ("ing_clause", "It fell, highlighting the need for care, including roots, and ranging from 1 to 2.", ["highlighting the need for"]),
    ("triads", "We saw heat, light, and noise.", ["saw heat, light, and noise"]),
    ("this_noun", "These findings hold. This study shows that this is so, and this suggests more. These include fish.", ["These findings"]),
    ("few_passives", "Samples were quickly collected and we ate.", ["were quickly collected"]),
])
def test_patterns_point_at_the_right_words(key, text, found) -> None:
    assert [text[a:b] for a, b in rs.BY_KEY[key].find(text)] == found


def test_the_live_detector_has_reasons_and_the_page_can_word_them() -> None:
    live = rs.load_weights(OWN_ENCODER)
    assert live and len(live["weights"]) >= 4
    js = (Path(__file__).parents[1] / "frontend" / "js" / "ai-detection.js").read_text(encoding="utf-8")
    wordings = re.findall(r"aidWhy: \{(.*?)\},\n", js)
    assert len(wordings) == 2  # English and Chinese
    facts = re.search(r"const fact = t\(\{(.*?)\}", js).group(1)
    for key in live["weights"]:
        assert all(f"{key}:" in w for w in wordings), key
        assert rs.BY_KEY[key].find or f"{key}:" in facts, key  # a measured pattern is not a count
        assert all(key in usual for usual in live["usual"].values())
    assert rs.explain(STYLED + PLAIN, "methods", live)


def test_reasons_are_the_strongest_three_and_spans_match_the_count() -> None:
    text = STYLED + PLAIN
    got = rs.explain(text, "methods", WEIGHTS)
    assert len(got) == rs.MAX_REASONS and {"ing_clause", "ai_words"} <= {r["key"] for r in got}
    for r in got:
        assert r["value"] == len(r["spans"]) > r["usual"]
    assert "highlighting the need for" in [text[a:b] for r in got for a, b in r["spans"]]


def test_plain_text_has_no_reason() -> None:
    assert rs.explain(PLAIN, "methods", WEIGHTS) == []


def test_a_count_that_can_be_chance_is_no_reason() -> None:
    text = "These results and this method were as we had hoped when the work began. " + PLAIN[:400]
    usual = {k: dict(v, mean=10.0, edge=12.0) for k, v in WEIGHTS["usual"]["body"].items()}  # about 1 expected here
    weights = {"weights": {"this_noun": 5.0}, "usual": {"body": usual}}
    assert rs.measure(text)["this_noun"] > 12 and rs.explain(text, "body", weights) == []


def test_unknown_section_type_uses_body_and_other_detectors_have_no_weights() -> None:
    assert rs.explain(STYLED + PLAIN, "literature_review", WEIGHTS) == rs.explain(STYLED + PLAIN, "body", WEIGHTS)
    assert rs.load_weights("some-other-detector") is None and rs.load_weights(f"{OWN_ENCODER}@int8") is None


def _analyse(monkeypatch: pytest.MonkeyPatch, weights) -> pipeline.AnalysisOutput:
    def load(_version):
        if isinstance(weights, Exception):
            raise weights
        return weights

    monkeypatch.setattr(pipeline, "load_weights", load)
    real = pipeline._explain_passages
    monkeypatch.setattr(pipeline, "_explain_passages", lambda sections, _v: real(sections, "encoder-stub"))
    out = pipeline.analyze_document(FIXTURES / "ai_style.txt", "text", settings=replace(load_settings(), citation_lookups=False))
    monkeypatch.undo()
    return out


def test_only_flagged_passages_get_reasons_and_nothing_else_changes(monkeypatch: pytest.MonkeyPatch) -> None:
    with_reasons, without = _analyse(monkeypatch, WEIGHTS), _analyse(monkeypatch, None)
    broken = _analyse(monkeypatch, RuntimeError("unreadable file"))
    chunks = [(s, c) for s in with_reasons.sections for c in s["chunks"]]
    flagged = [(s, c) for s, c in chunks if c.get("band") in ("moderate", "elevated")]
    assert flagged and all(("reasons" in c) == ((s, c) in flagged) for s, c in chunks)
    phrases = [s["text"][a:b] for s, c in flagged for r in c["reasons"] if r["key"] == "ai_words" for a, b in r["spans"]]
    assert phrases and all(rs._MARKER_RE.fullmatch(p) for p in phrases)  # offsets are into the section's text
    for _, c in chunks:
        c.pop("reasons", None)
    assert with_reasons.sections == without.sections == broken.sections
    assert with_reasons.summary == without.summary == broken.summary


def test_api_tells_no_pattern_from_not_available(env, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    client, _, _ = env

    def reasons(found) -> list:
        def explain(sections, _version):
            for c in (c for s in sections for c in s["chunks"] if found is not None):
                c["reasons"] = found

        monkeypatch.setattr(pipeline, "_explain_passages", explain)
        aid = client.post(f"{API}/analyses", data={"text": (FIXTURES / "ai_style.txt").read_text(encoding="utf-8")}).json()["id"]
        return [c["reasons"] for s in client.get(f"{API}/analyses/{aid}").json()["sections"] for c in s["chunks"]]

    one = {"key": "triads", "value": 2.0, "usual": 0.3, "spans": [[0, 5], [9, 12]]}
    for found in (None, [], [one]):
        got = reasons(found)
        assert got and all(r == found for r in got)
