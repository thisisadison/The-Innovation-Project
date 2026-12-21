"""Passage labels, headline, written-or-polished fallback, batches, re-run and outdated results."""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest

from backend.services.ai_detection import pipeline
from backend.services.ai_detection.detectors import ai_type
from backend.services.ai_detection.runners.base import ModelRunner
from backend.services.ai_detection.scoring.aggregate import PAPER_RULES, Thresholds, paper_band
from backend.services.ai_detection.scoring.verdict import passage_label, text_verdict
from backend.services.ai_detection.settings import load_settings
from tests.test_ai_detection_api import env  # noqa: F401  (fixture)

FIXTURES = Path(__file__).parent / "fixtures" / "ai_detection"
API = "/api/ai-detection"


def _c(band: str, words: int = 300, kind: str | None = None) -> dict:
    return {"band": band, "word_count": words, "ai_type": kind}


@pytest.mark.parametrize("band,kind,label", [
    (None, None, None), ("low", None, "human"), ("moderate", "written", "possible"), ("elevated", "written", "ai_written"),
    ("elevated", "polished", "ai_polished"), ("elevated", None, "ai_unclear"),
])
def test_passage_label(band, kind, label) -> None:
    assert passage_label(band, kind) == label


@pytest.mark.parametrize("overall,chunks,verdict,kind", [
    ("low", [_c("low")] * 4, "human", None),
    ("low", [_c("low")] * 3 + [_c("elevated", kind="written")], "human_check", None),  # never an AI headline on Low
    ("moderate", [_c("low")] * 3 + [_c("moderate")], "parts_possible", None),
    ("moderate", [_c("moderate", kind="polished")] * 2, "possible", "polished"),
    ("elevated", [_c("low")] * 3 + [_c("elevated", kind="written")], "parts_likely", "written"),
    ("elevated", [_c("elevated", kind="written"), _c("elevated", kind="polished")], "likely", None),  # mixed
    ("elevated", [_c("elevated", kind="written")] + [_c("elevated")] * 3, "likely", None),  # mostly undecided
    (None, [], None, None),
])
def test_headline(overall, chunks, verdict, kind) -> None:
    v = text_verdict(overall, chunks)
    assert (v["verdict"], v["verdict_type"]) == (verdict, kind)


@pytest.mark.parametrize("cuts", [(0.36, 0.61), (0.864, 0.9662), (0.6, 0.8)])
def test_shown_score_always_agrees_with_the_band(cuts) -> None:
    thr = Thresholds(*cuts)
    shown = [thr.ai_score(i / 10000) for i in range(10001)]
    assert shown == sorted(shown) and (shown[0], shown[-1]) == (0, 100)
    for i, s in enumerate(shown):
        assert thr.band(i / 10000) == ("low" if s < 50 else "moderate" if s < 80 else "elevated")
    assert thr.ai_score(None) is None


def test_counts_and_shares() -> None:
    v = text_verdict("elevated", [_c("low", 600), _c("elevated", 300, "written"), _c("moderate", 100),
                                  {"band": None, "word_count": 20}])
    assert (v["flagged_chunks"], v["scored_chunks"], v["flagged_share"]) == (2, 3, 0.4)
    assert v["label_shares"] == {"human": 0.6, "ai_written": 0.3, "possible": 0.1}


RULE = next(iter(PAPER_RULES.values()))


@pytest.mark.parametrize("sections,passages,before,now", [
    (["low"] * 3, ["elevated"] * 2 + ["low"] * 8, "low", "moderate"),  # scattered AI passages that averages hide
    (["low"] * 3, ["elevated"] * 1 + ["low"] * 9, "low", "low"),  # one is not enough
    (["low"] * 3, ["elevated"] * 2 + ["low"] * 30, "low", "low"),  # nor two in a long paper
    (["low", "moderate"], ["moderate"] * 3 + ["low"] * 7, "moderate", "low"),  # no passage stands out
    (["low", "moderate"], ["elevated"] + ["low"] * 9, "moderate", "moderate"),
    (["low", "elevated"], ["elevated"] + ["low"] * 9, "elevated", "elevated"),  # Elevated never changes
    (["moderate"], ["moderate"], "moderate", "moderate"),  # short text: the rule was set on whole papers
    ([], [], None, None),
])
def test_paper_rule(sections, passages, before, now) -> None:
    words = [(b, 300) for b in passages] + [(None, 20)]
    assert paper_band(sections, words, None) == before
    assert paper_band(sections, words, RULE) == now


def test_paper_rule_headline_asks_for_a_check_only_on_elevated_passages() -> None:
    possible, likely = [_c("low")] * 5 + [_c("moderate")], [_c("low")] * 5 + [_c("elevated")]
    assert text_verdict("low", possible)["verdict"] == "human_check"
    v = text_verdict("low", possible, check_elevated_only=True)
    assert (v["verdict"], v["flagged_chunks"]) == ("human", 1)
    assert text_verdict("low", likely, check_elevated_only=True)["verdict"] == "human_check"


def test_paper_rule_is_on_by_default_and_needs_its_own_detector_and_cutoffs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AI_PAPER_RULE", "0")
    encoder, off = next(iter(PAPER_RULES)), load_settings()
    assert pipeline.paper_rule(off, encoder, True) is None
    monkeypatch.delenv("AI_PAPER_RULE")
    on = load_settings()
    assert pipeline.paper_rule(on, encoder, True) is RULE
    assert pipeline.paper_rule(on, encoder, False) is None and pipeline.paper_rule(on, "another-detector", True) is None
    state = {"baseline_version": "b", "versions": {"paper_rule": RULE.version}}
    done = {"status": "done", "baseline_version": "b", "detector_versions": {}}
    assert pipeline.is_outdated(done, state)
    done["detector_versions"] = state["versions"]
    assert not pipeline.is_outdated(done, state) and pipeline.is_outdated(done, state | {"versions": {}})


class _Stub(ModelRunner):
    kind = "encoder"

    def __init__(self, p: float = 0.95, fail: bool = False) -> None:
        self.p, self.fail, self.seen = p, fail, []

    def info(self) -> dict:
        return {"kind": self.kind, "backend": "stub", "model": "type-stub", "version": "type-stub"}

    def run(self, texts: list[str]) -> list[dict[str, float]]:
        if self.fail:
            raise RuntimeError("no memory")
        self.seen += texts
        return [{"p_ai": self.p} for _ in texts]


def _analyse(name: str, monkeypatch: pytest.MonkeyPatch, classifier) -> pipeline.AnalysisOutput:
    monkeypatch.setattr(pipeline, "get_type_classifier", lambda _s: classifier)
    return pipeline.analyze_document(FIXTURES / name, "text", settings=replace(load_settings(), citation_lookups=False))


def test_type_model_sees_only_flagged_passages(monkeypatch: pytest.MonkeyPatch) -> None:
    stub = _Stub()
    out = _analyse("ai_style.txt", monkeypatch, ai_type.AiTypeClassifier(stub, 0.3, 0.7))
    flagged = [c for s in out.sections for c in s["chunks"] if c.get("band") in ("moderate", "elevated")]
    assert flagged and len(stub.seen) == len(flagged) and all(c["ai_type"] == "written" for c in flagged)
    assert out.summary["detector_versions"]["ai_type"] == "type-stub"
    human = _Stub()
    out = _analyse("human_style.txt", monkeypatch, ai_type.AiTypeClassifier(human, 0.3, 0.7))
    assert human.seen == [] and out.summary["verdict"] == "human"


def test_missing_or_failing_type_model_keeps_the_result(monkeypatch: pytest.MonkeyPatch) -> None:
    plain = _analyse("ai_style.txt", monkeypatch, "model folder not found")
    broken = _analyse("ai_style.txt", monkeypatch, ai_type.AiTypeClassifier(_Stub(fail=True), 0.3, 0.7))
    for out in (plain, broken):
        labels = {c["label"] for s in out.sections for c in s["chunks"] if c.get("band") == "elevated"}
        assert labels == {"ai_unclear"}
        assert out.summary["overall_band"] == "elevated" and out.summary["verdict_type"] is None
    assert any("could not be told apart" in w for w in broken.summary["warnings"])


def test_type_limits_and_unsure() -> None:
    stub = _Stub()
    clf = ai_type.AiTypeClassifier(stub, 0.3, 0.7)
    kinds = []
    for p in (0.1, 0.5, 0.9):
        stub.p = p
        kinds.append(clf.classify(["x"])[0][1])
    assert kinds == ["polished", None, "written"]


def test_type_model_missing_folder_or_switched_off() -> None:
    off = replace(load_settings(), type_model="")
    unknown = replace(load_settings(), type_model="no-such-model")
    assert "switched off" in ai_type.get_type_classifier(off)
    assert isinstance(ai_type.get_type_classifier(unknown), str)


def _upload(client, name: str, **data) -> int:
    resp = client.post(f"{API}/analyses", files={"file": (name, (FIXTURES / name).read_bytes(), "text/plain")}, data=data)
    assert resp.status_code == 202
    return resp.json()["id"]


def test_batches_and_filters(env) -> None:  # noqa: F811
    client, _, _ = env
    _upload(client, "ai_style.txt", batch="March intake")
    _upload(client, "human_style.txt", batch="March intake")
    _upload(client, "human_style.txt")
    assert client.get(f"{API}/batches").json() == [{"name": "March intake", "total": 2, "finished": 2, "likely_ai": 1}]
    page = client.get(f"{API}/analyses", params={"batch": "March intake"}).json()
    assert page["total"] == 2 and page["items"][0]["verdict"] in ("likely", "parts_likely")
    assert client.get(f"{API}/analyses", params={"verdict": "human"}).json()["total"] == 2
    assert client.get(f"{API}/analyses", params={"verdict": "nonsense"}).status_code == 422


def test_low_papers_with_flagged_passages_come_before_other_low_ones(env) -> None:  # noqa: F811
    client, db_path, _ = env
    first, second = _upload(client, "human_style.txt"), _upload(client, "human_style.txt")
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE aid_analyses SET flagged_share = 0.1, verdict = 'human_check' WHERE id = ?", (first,))
    assert [i["id"] for i in client.get(f"{API}/analyses").json()["items"]] == [first, second]


def test_outdated_result_is_marked_and_rerun_replaces_it(env) -> None:  # noqa: F811
    client, db_path, _ = env
    aid = _upload(client, "ai_style.txt")
    assert client.get(f"{API}/analyses/{aid}").json()["outdated"] is False
    with sqlite3.connect(db_path) as conn:
        conn.execute("""UPDATE aid_analyses SET detector_versions_json = '{"stylometry": "old"}', verdict = NULL""")
    assert client.get(f"{API}/analyses").json()["items"][0]["outdated"] is True
    assert client.post(f"{API}/analyses/{aid}/rerun").status_code == 202
    detail = client.get(f"{API}/analyses/{aid}").json()
    assert detail["outdated"] is False and detail["verdict"] and detail["status"] == "done"
    assert client.get(f"{API}/analyses").json()["total"] == 1


def test_rerun_refusals(env) -> None:  # noqa: F811
    client, db_path, _ = env
    assert client.post(f"{API}/analyses/999/rerun").status_code == 404
    aid = _upload(client, "human_style.txt")
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE aid_analyses SET status = 'running'")
    assert client.post(f"{API}/analyses/{aid}/rerun").status_code == 409
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE aid_analyses SET status = 'done', file_path = NULL")
    assert client.post(f"{API}/analyses/{aid}/rerun").status_code == 409


def test_database_from_before_these_columns_is_upgraded(env) -> None:  # noqa: F811
    client, db_path, _ = env
    aid = _upload(client, "human_style.txt")
    with sqlite3.connect(db_path) as conn:
        conn.execute("DROP INDEX idx_aid_analyses_batch")
        for table, columns in (("aid_analyses", ("batch", "verdict", "verdict_type", "flagged_chunks", "scored_chunks",
                                                 "flagged_share", "label_shares_json")),
                               ("aid_chunks", ("label", "ai_type", "type_score", "ai_score", "reasons_json")),
                               ("aid_sections", ("ai_score",))):
            for column in columns:
                conn.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
    detail = client.get(f"{API}/analyses/{aid}").json()
    assert detail["overall_band"] == "low" and detail["verdict"] is None
    assert client.post(f"{API}/analyses/{aid}/rerun").status_code == 202
    assert client.get(f"{API}/analyses/{aid}").json()["verdict"] == "human"


_REFS = "\n\nReferences\n\n1. Smith J, Brown K. Soil water and growth. J Ecol. 2019;10:1-9. doi:10.1000/one\n\n" \
        "2. Jones P, Green T. Plant roots in dry soil. Ecology. 2018;9:2-8. doi:10.1000/two\n"


def test_result_is_ready_before_references_are_looked_up(env, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    from backend.services.ai_detection import jobs
    from backend.services.ai_detection import repository as repo

    client, db_path, _ = env
    monkeypatch.setattr(pipeline, "get_ai_settings", lambda: replace(load_settings(), citation_lookups=True))
    real_check = jobs.run_reference_check
    monkeypatch.setattr(jobs, "run_reference_check", lambda *_: None)  # lookups still under way
    aid = client.post(f"{API}/analyses", data={"text": (FIXTURES / "ai_style.txt").read_text(encoding="utf-8") + _REFS}).json()["id"]
    before = client.get(f"{API}/analyses/{aid}").json()
    assert before["status"] == "done" and before["verdict"] and before["refs_pending"] is True
    assert before["reference_count"] == 2 and before["citation_counts"]["unchecked"] == 2
    assert repo.ids_with_pending_references(db_path) == [aid]  # picked up again after a restart

    monkeypatch.setattr(pipeline, "check_references", lambda refs, *_a, **_k: [
        {"position": r.position, "raw_text": r.raw_text, "doi": r.doi, "status": "mismatch", "reason": "x", "matched": None}
        for r in refs])
    real_check(aid, db_path)
    after = client.get(f"{API}/analyses/{aid}").json()
    assert after["refs_pending"] is False and after["citation_flag"] is True
    assert after["citation_counts"]["mismatch"] == 2 and len(after["citations"]) == 2
    assert (after["verdict"], after["overall_score"]) == (before["verdict"], before["overall_score"])


def test_slow_references_do_not_hold_up_the_next_paper(env, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    import threading
    import time

    from backend.services.ai_detection import jobs
    from backend.services.ai_detection import repository as repo

    _, db_path, tmp_path = env
    path = tmp_path / "p.txt"
    path.write_bytes((FIXTURES / "human_style.txt").read_bytes())
    release, started = threading.Event(), threading.Event()
    monkeypatch.setattr(jobs, "run_reference_check", lambda *_: (started.set(), release.wait(20)))
    q = jobs.ThreadJobQueue()
    ids = []
    for _ in range(3):
        ids.append(repo.create_analysis(source_type="text", sha256="x", file_path=str(path), filename="p.txt", db_path=db_path))
        q.submit(ids[-1], db_path)
    deadline = time.time() + 15
    while time.time() < deadline and any(repo.get_analysis_row(i, db_path)["status"] != "done" for i in ids):
        time.sleep(0.05)
    try:
        assert started.wait(5) and [repo.get_analysis_row(i, db_path)["status"] for i in ids] == ["done"] * 3
    finally:
        release.set()


def test_analyses_cut_off_by_a_restart_resume_at_startup(env, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    import time

    from fastapi.testclient import TestClient

    from backend.config import get_settings
    from backend.main import create_app
    from backend.services.ai_detection import jobs
    from backend.services.ai_detection import repository as repo

    _, db_path, tmp_path = env
    path = tmp_path / "p.txt"
    path.write_bytes((FIXTURES / "human_style.txt").read_bytes())
    stuck = repo.create_analysis(source_type="text", sha256="x", file_path=str(path), filename="p.txt", db_path=db_path)
    repo.set_status(stuck, repo.STATUS_RUNNING, db_path=db_path)  # the server stopped halfway through
    monkeypatch.setenv("DATABASE_PATH", str(db_path))  # the startup code reads the settings, not the test's overrides
    get_settings.cache_clear()
    jobs._default_queue = None  # a fresh process
    try:
        with TestClient(create_app()):  # runs the startup code
            deadline = time.time() + 15
            while time.time() < deadline and repo.get_analysis_row(stuck, db_path)["status"] != "done":
                time.sleep(0.05)
        assert repo.get_analysis_row(stuck, db_path)["status"] == "done"
    finally:
        jobs._default_queue = None
        get_settings.cache_clear()
