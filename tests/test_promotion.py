"""Tests for the estimated impact factor and the Promotional Effectiveness analytics, sources, sync and API."""

from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.api.deps import get_db_path
from backend.db.database import get_connection, init_db
from backend.main import create_app
from backend.services.citations.impact_factor import get_estimated_impact_factors
from backend.services.promotion import altmetric as altmetric_src
from backend.services.promotion import analytics as A
from backend.services.promotion import openalex as openalex_src
from backend.services.promotion import sync as promo_sync
from backend.services.promotion.crossref import fetch_crossref_dates
from backend.services.publications.analytics import DashboardFilter
from tests.test_citations import _seed_sample_db

TODAY = date(2026, 1, 1)  # data_through = 2025-12-18, so every window of a paper online in Jan 2024 has finished
ONLINE = date(2024, 1, 15)


# ------------------------------------------------------------------ fixtures
def _doi(i: int) -> str:
    return f"10.1016/j.xinn.2024.{100000 + i}"


def _seed_promo_db(db_path: Path) -> None:
    """20 flagship papers online on the same day, all in one cohort.

    1-5   promoted 10 days after going online, 5 citations each
    6-10  promoted 40 days after going online, 5 citations each
    11-18 not promoted, 1 citation each
    19    promoted 200 days after going online, 3 citations
    20    pending, no citations
    """
    init_db(db_path)
    with get_connection(db_path) as conn:
        jid = conn.execute(
            "INSERT INTO journals (name, short_code, display_order, is_flagship, launch_year) "
            "VALUES ('The Innovation', 'XINN', 1, 1, 2020)"
        ).lastrowid
        for i in range(1, 21):
            if i <= 5:
                status, lag, cites = "promoted", 10, 5
            elif i <= 10:
                status, lag, cites = "promoted", 40, 5
            elif i <= 18:
                status, lag, cites = "not_promoted", None, 1
            elif i == 19:
                status, lag, cites = "promoted", 200, 3
            else:
                status, lag, cites = "pending", None, 0
            wechat_date = (ONLINE + timedelta(days=lag)).isoformat() if lag is not None else None
            conn.execute(
                """
                INSERT INTO publications (
                    journal_id, journal_name, journal_code, sheet_row, volume, issue,
                    issue_date, issue_year, issue_month, is_planned,
                    title_raw, title, category, macro_category, doi, doi_url, wechat_status, wechat_date
                ) VALUES (?, 'The Innovation', 'XINN', ?, 5, 1, '2024-05-01', 2024, 5, 0, ?, ?, 'Article',
                          'Original Research', ?, ?, ?, ?)
                """,
                (jid, i + 1, f"Paper {i}", f"Paper {i}", _doi(i), f"https://doi.org/{_doi(i)}", status, wechat_date),
            )
            conn.execute(
                "INSERT INTO promo_paper_dates (doi, openalex_id, online_date, cited_by_count, citing_fetched_count, "
                "citing_synced_at, synced_at) VALUES (?, ?, ?, ?, ?, datetime('now'), datetime('now'))",
                (_doi(i), f"https://openalex.org/W{i}", ONLINE.isoformat(), cites, cites),
            )
            conn.executemany(
                "INSERT INTO promo_citing_works (cited_doi, citing_id, citing_date) VALUES (?, ?, ?)",
                [(_doi(i), f"W{i}x{k}", (ONLINE + timedelta(days=20)).isoformat()) for k in range(cites)],
            )


@pytest.fixture()
def promo_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "promo.db"
    _seed_promo_db(db_path)
    return db_path


class FakeResponse:
    def __init__(self, status_code: int = 200, payload: Any = None, headers: dict[str, str] | None = None) -> None:
        self.status_code = status_code
        self._payload = payload if payload is not None else {}
        self.headers = headers or {}

    def json(self) -> Any:
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeSession:
    def __init__(self, responses: list[FakeResponse]) -> None:
        self.responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def get(self, url: str, params: dict[str, Any] | None = None, **_: Any) -> FakeResponse:
        self.calls.append({"url": url, "params": dict(params or {})})
        return self.responses.pop(0)


# ------------------------------------------------------------------ estimated impact factor
def test_estimated_impact_factor_counts_all_citations_over_citable_items(tmp_path: Path) -> None:
    db_path = tmp_path / "if.db"
    _seed_sample_db(db_path)
    with get_connection(db_path) as conn:
        res = get_estimated_impact_factors(conn)
    assert res["citable_categories"] == ["Article", "Report", "Review"]
    xinn = next(j for j in res["journals"] if j["short_code"] == "XINN")
    y2025 = next(y for y in xinn["years"] if y["year"] == 2025)
    # 2025 citations to 2023-2024 items: 20 + 15 + 40 + 10 + 5 (Letter) + 10 (Commentary) = 100
    # Citable items: two 2023 Articles, the 2024 Review and the 2024 Report = 4
    assert y2025["citations"] == 100
    assert y2025["citable_items"] == 4
    assert y2025["est_if"] == 25.0
    assert y2025["est_if_citable_only"] == 21.25
    assert y2025["citations_to_non_citable"] == 15
    assert xinn["latest"]["year"] == 2025
    assert xinn["current"]["is_partial_year"] is True


def test_impact_factor_endpoint(tmp_path: Path) -> None:
    db_path = tmp_path / "if_api.db"
    _seed_sample_db(db_path)
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    client = TestClient(app)
    resp = client.get("/api/citations/impact-factor")
    assert resp.status_code == 200
    assert resp.json()["journals"][0]["latest"]["est_if"] == 25.0
    assert client.get("/api/citations/impact-factor", params={"journals": "NOPE"}).json()["journals"] == []


# ------------------------------------------------------------------ online dates
def test_online_date_prefers_real_openalex_then_crossref_then_issue() -> None:
    real, placeholder = date(2024, 3, 7), date(2024, 1, 1)
    crossref, issue = date(2024, 3, 9), date(2024, 5, 1)
    assert A.resolve_online_date(real, crossref, issue) == (real, "openalex")
    # OpenAlex only knows the year: the Crossref registration date wins
    assert A.resolve_online_date(placeholder, crossref, issue) == (crossref, "crossref")
    assert A.resolve_online_date(placeholder, None, issue) == (issue, "issue")
    assert A.resolve_online_date(None, None, None) == (None, "none")


def test_crossref_dates_read_flagship_and_sister_journals() -> None:
    flagship = {"message": {"items": [
        {"DOI": "10.1016/J.XINN.2024.100600", "created": {"date-time": "2024-03-02T01:00:00Z"}},
        {"DOI": "10.1016/j.xinn.2024.100601"},  # no date: skipped
    ], "next-cursor": "x"}}
    sisters = {"message": {"items": [
        {"DOI": "10.59717/j.xinn-geo.2023.100044", "created": {"date-time": "2023-12-06T13:30:06Z"}},
    ], "next-cursor": "y"}}
    empty = {"message": {"items": []}}
    sess = FakeSession([FakeResponse(200, flagship), FakeResponse(200, empty), FakeResponse(200, sisters), FakeResponse(200, empty)])
    assert fetch_crossref_dates(session=sess) == {
        "10.1016/j.xinn.2024.100600": "2024-03-02",
        "10.59717/j.xinn-geo.2023.100044": "2023-12-06",
    }
    assert "journals/2666-6758" in sess.calls[0]["url"]
    assert "prefixes/10.59717" in sess.calls[2]["url"]
    assert sess.calls[1]["params"]["cursor"] == "x"


# ------------------------------------------------------------------ percentiles and comparison
def test_midrank_percentiles_and_small_cohort_pooling() -> None:
    assert A.midrank_percentiles([1, 2, 2, 3]) == [12.5, 50.0, 50.0, 87.5]
    assert A.midrank_percentiles([7, 7, 7]) == [50.0, 50.0, 50.0]
    # 3 papers in a tiny journal are pooled with 5 from another tiny journal (same macro and year): 8 = MIN_COHORT
    items = [(f"a{i}", float(i), ("TIA", "M", 2024), ("M", 2024)) for i in range(3)]
    items += [(f"b{i}", float(i), ("TIB", "M", 2024), ("M", 2024)) for i in range(5)]
    pct = A.cohort_percentiles(items)
    assert len(pct) == 8
    # Too few even after pooling: left unranked
    assert A.cohort_percentiles(items[:4]) == {}


def test_compare_flags_small_groups() -> None:
    res = A._compare([60.0, 70.0, 80.0], [40.0, 50.0])
    assert res["diff_pts"] == 25.0
    assert res["enough_data"] is False
    assert res["ci_low"] < 25.0 < res["ci_high"]


# ------------------------------------------------------------------ effectiveness
def test_effectiveness_windows_split_promoted_later(promo_db: Path) -> None:
    with get_connection(promo_db) as conn:
        e3 = A.get_effectiveness(conn, DashboardFilter(), window="3m", today=TODAY)
        e1 = A.get_effectiveness(conn, DashboardFilter(), window="1y", today=TODAY)
    # Cohort of 20: pending=0 cites -> 2.5, not promoted=1 -> 25, paper 19=3 -> 47.5, promoted=5 -> 75
    cov = e3["coverage"]
    assert (cov["eligible"], cov["promoted_in_window"], cov["promoted_later"], cov["not_promoted"]) == (20, 10, 1, 8)
    o = e3["overall"]
    assert (o["promoted_mean_pct"], o["not_promoted_mean_pct"], o["diff_pts"]) == (75.0, 25.0, 50.0)
    assert o["enough_data"] is True
    timing = {r["bucket"]: r["n"] for r in e3["timing"]}
    assert timing == {"le7": 0, "d8_30": 5, "d31_90": 5, "gt90": 0}
    # Within a year paper 19 (posted on day 200) counts as promoted
    assert e1["coverage"]["promoted_in_window"] == 11
    assert e1["coverage"]["promoted_later"] == 0
    assert e1["overall"]["promoted_mean_pct"] == 72.5
    assert e1["overall"]["diff_pts"] == 47.5


def test_effectiveness_skips_windows_that_have_not_finished(promo_db: Path) -> None:
    with get_connection(promo_db) as conn:
        # 2024-03-01 - 14 days: the 3-month window (to mid-April) has not finished for anyone
        e = A.get_effectiveness(conn, DashboardFilter(), window="3m", today=date(2024, 3, 1))
    assert e["coverage"]["eligible"] == 0
    assert e["overall"]["diff_pts"] is None


# ------------------------------------------------------------------ score
def test_score_uses_available_parts_and_needs_half_the_weight(promo_db: Path) -> None:
    with get_connection(promo_db) as conn:
        res = A.get_score_table(conn, DashboardFilter(), today=TODAY, page_size=50)
        rows = {r["doi"]: r for r in res["rows"]}
        assert res["total"] == 11
        assert res["available"] == {"timeliness": True, "spread": False, "attention": False, "impact": True}
        first = rows[_doi(1)]
        # Lags 10 (x5), 40 (x5), 200 (x1): a 10-day lag ranks 22.7 -> timeliness 77.3; impact is the 1y rank 75
        assert first["components"]["timeliness"] == pytest.approx(77.3)
        assert first["components"]["impact"] == 75.0
        assert first["impact_window"] == "1y"
        assert first["score"] == pytest.approx((77.3 + 75.0) / 2, abs=0.06)
        assert first["score_partial"] is False  # spread and attention are not connected, so nothing is missing
        assert res["rows"][0]["score"] >= res["rows"][-1]["score"]

        # Before any citation window finishes, timeliness alone carries only half of the connected weight: unscored
        early = A.get_score_table(conn, DashboardFilter(), today=date(2024, 3, 1))
        assert all(r["score"] is None for r in early["rows"])

        # Impact only (timeliness weight 0, social sources not connected): scored on impact alone, not partial
        impact_only = A.get_score_table(
            conn, DashboardFilter(), weights={"timeliness": 0, "spread": 25, "attention": 25, "impact": 25}, today=TODAY,
            page_size=50,
        )
        r_imp = next(r for r in impact_only["rows"] if r["doi"] == _doi(1))
        assert r_imp["score"] == 75.0 and r_imp["score_partial"] is False

        # Timeliness only: carries all the weight, so the score is the timeliness part
        res_t = A.get_score_table(
            conn, DashboardFilter(), weights={"timeliness": 100, "spread": 0, "attention": 0, "impact": 0}, today=TODAY,
            page_size=50,
        )
        r1 = next(r for r in res_t["rows"] if r["doi"] == _doi(1))
        assert r1["score"] == r1["components"]["timeliness"]
        assert r1["score_partial"] is False


def test_score_and_platforms_come_from_altmetric(promo_db: Path) -> None:
    with get_connection(promo_db) as conn:
        conn.execute(
            "INSERT INTO promo_altmetric (doi, status, score, counts_json, readers_json, details_url, fetched_at) "
            "VALUES (?, 'ok', 12.5, ?, '{\"mendeley\": 4}', 'https://altmetric.com/details/1', datetime('now'))",
            (_doi(1), json.dumps({"cited_by_tweeters_count": 3, "cited_by_msm_count": 1, "cited_by_policies_count": 2})),
        )
        # Every other promoted paper was checked and has no mentions, except 3 (lookup failed) and 4 (not asked yet)
        conn.executemany(
            "INSERT INTO promo_altmetric (doi, status, score, counts_json, readers_json, fetched_at) "
            "VALUES (?, 'not_found', 0, '{}', '{}', datetime('now'))",
            [(_doi(i),) for i in (2, 5, 6, 7, 8, 9, 10, 19)],
        )
        conn.execute(  # a failed lookup does not count as checked
            "INSERT INTO promo_altmetric (doi, status, score, fetched_at) VALUES (?, 'error', NULL, datetime('now'))",
            (_doi(3),),
        )
        res = A.get_score_table(conn, DashboardFilter(), today=TODAY, page_size=50, sort="attention")
        assert res["attention_source"] == "altmetric"
        assert res["available"]["attention"] and res["available"]["spread"]
        rows = {r["doi"]: r for r in res["rows"]}
        top = res["rows"][0]
        assert top["doi"] == _doi(1)
        assert top["platforms"] == {"X": 3, "News": 1, "Policy": 2}
        # 9 checked promoted papers, only paper 1 with attention: it ranks (8 + 0.5) / 9 = 94.4
        assert top["components"]["attention"] == pytest.approx(94.4)
        assert top["components"]["spread"] == pytest.approx(94.4)
        assert top["score_partial"] is False
        assert rows[_doi(2)]["components"]["attention"] == 0.0
        assert rows[_doi(2)]["components"]["spread"] == 0.0
        # Not checked yet (paper 3 errored, paper 4 never asked): no spread or attention, scored on the rest, partial
        for d in (_doi(3), _doi(4)):
            assert rows[d]["components"]["spread"] is None and rows[d]["components"]["attention"] is None
            assert rows[d]["score"] is not None and rows[d]["score_partial"] is True
        assert rows[_doi(2)]["score_partial"] is False

        plat = A.get_platforms(conn, DashboardFilter())
    k = plat["kpis"]
    assert (k["altmetric_checked"], k["with_other_platform"], k["with_other_platform_pct"]) == (9, 1, 11.1)
    assert (k["social_mentions"], k["x_mentions"], k["news_mentions"], k["policy_mentions"]) == (3, 3, 1, 2)
    assert k["mendeley_readers"] == 4 and k["altmetric_median_score"] == 12.5
    reach = {r["platform"]: r["papers"] for r in plat["platform_reach"]}
    assert reach == {"WeChat": 11, "X": 1, "News": 1, "Policy": 1}
    assert plat["promoted_vs_not"]["promoted"]["n"] == 9
    assert plat["promoted_vs_not"]["not_promoted"]["n"] == 0
    assert plat["by_year"] == [
        {"year": 2024, "promoted_n": 9, "promoted_pct": 11.1, "not_promoted_n": 0, "not_promoted_pct": None}
    ]
    assert [r["doi"] for r in plat["top_papers"]] == [_doi(1)]
    assert plat["top_papers"][0]["mendeley"] == 4


def test_attention_rank_compares_within_cohort(promo_db: Path) -> None:
    with get_connection(promo_db) as conn:
        for i in range(1, 19):  # promoted 1-10 get attention 10, not promoted 11-18 get 2
            conn.execute(
                "INSERT INTO promo_altmetric (doi, status, score, counts_json, fetched_at) VALUES (?, 'ok', ?, ?, datetime('now'))",
                (_doi(i), 10.0 if i <= 10 else 2.0, json.dumps({"cited_by_tweeters_count": 1})),
            )
        plat = A.get_platforms(conn, DashboardFilter())
    # 18 checked papers in one cohort: attention 2 (x8) ranks 22.2, attention 10 (x10) ranks 72.2
    assert plat["promoted_vs_not"]["promoted"]["attention_rank"] == pytest.approx(72.2)
    assert plat["promoted_vs_not"]["not_promoted"]["attention_rank"] == pytest.approx(22.2)
    assert plat["attention_compare"]["diff_pts"] == pytest.approx(50.0)
    assert plat["attention_compare"]["enough_data"] is True


def test_score_search_and_paging(promo_db: Path) -> None:
    with get_connection(promo_db) as conn:
        page2 = A.get_score_table(conn, DashboardFilter(), today=TODAY, page=2, page_size=5)
        found = A.get_score_table(conn, DashboardFilter(), today=TODAY, q="paper 19")
    assert page2["total"] == 11 and len(page2["rows"]) == 5
    assert [r["doi"] for r in found["rows"]] == [_doi(19)]


# ------------------------------------------------------------------ sources (no network)
def test_openalex_client_stops_at_budget_floor() -> None:
    sess = FakeSession([FakeResponse(200, {"results": []}, {"x-ratelimit-remaining": "100"})])
    client = openalex_src.OpenAlexClient(api_key=None, email=None, session=sess)
    client.get({"filter": "doi:x"})
    assert client.remaining == 100
    with pytest.raises(openalex_src.BudgetExhausted):
        client.get({"filter": "doi:y"})
    assert len(sess.calls) == 1


def test_plan_and_fetch_citing_batches() -> None:
    papers = [(f"d{i}", f"W{i}", 10) for i in range(60)]
    assert [len(b) for b in openalex_src.plan_citing_batches(papers)] == [50, 10]
    assert [len(b) for b in openalex_src.plan_citing_batches([("a", "W1", 1500), ("b", "W2", 600)])] == [1, 1]

    pages = [
        {
            "results": [
                {"id": "https://openalex.org/WA", "publication_date": "2024-02-01",
                 "referenced_works": ["https://openalex.org/W1", "https://openalex.org/W2", "https://openalex.org/W9"]},
            ],
            "meta": {"next_cursor": "c2"},
        },
        {
            "results": [{"id": "https://openalex.org/WB", "publication_date": "2024-03-01", "referenced_works": ["https://openalex.org/W1"]}],
            "meta": {"next_cursor": None},
        },
    ]
    seen: list[dict[str, Any]] = []

    class Client:
        def get(self, params: dict[str, Any]) -> dict[str, Any]:
            seen.append(params)
            return pages[len(seen) - 1]

    out = openalex_src.fetch_citing_batch(Client(), [("doi1", "W1", 2), ("doi2", "W2", 1)], from_date="2024-01-01")
    assert out == {"doi1": [("WA", "2024-02-01"), ("WB", "2024-03-01")], "doi2": [("WA", "2024-02-01")]}
    assert seen[0]["filter"] == "cites:W1|W2,from_publication_date:2024-01-01"
    assert seen[1]["cursor"] == "c2"
    assert openalex_src.refresh_from_date("2024-06-01 10:00:00") == "2024-02-02"
    assert openalex_src.refresh_from_date(None) is None


def test_altmetric_fetch_handles_each_status() -> None:
    payload = {
        "altmetric_id": 42, "score": 17.25, "details_url": "https://altmetric.com/details/42", "added_on": 1704067200,
        "cited_by_tweeters_count": 5, "cited_by_bluesky_count": 2, "readers": {"mendeley": "31"},
    }
    ok = altmetric_src.fetch_altmetric("10.1/x", "k", FakeSession([FakeResponse(200, payload)]))
    assert ok["status"] == "ok" and ok["score"] == 17.25
    assert ok["counts"] == {"cited_by_tweeters_count": 5, "cited_by_bluesky_count": 2}
    assert ok["readers"] == {"mendeley": 31}
    assert ok["first_seen"] == "2024-01-01"
    assert altmetric_src.fetch_altmetric("10.1/x", "k", FakeSession([FakeResponse(404)]))["status"] == "not_found"
    with pytest.raises(altmetric_src.AltmetricAuthError):
        altmetric_src.fetch_altmetric("10.1/x", "k", FakeSession([FakeResponse(403)]))
    with pytest.raises(altmetric_src.AltmetricRateLimited):
        altmetric_src.fetch_altmetric("10.1/x", "k", FakeSession([FakeResponse(429)]))


def _explorer_item(output_id: str, doi: str, score: float, mentions: dict[str, int], mendeley: int = 0) -> dict:
    return {
        "id": output_id,
        "type": "research-output",
        "attributes": {
            "identifiers": {"dois": [doi]},
            "altmetric-score": score,
            "mentions": mentions,
            "readers": {"mendeley": mendeley},
        },
    }


def _explorer_page(items: list[dict], pages: int) -> dict:
    return {"meta": {"response": {"status": "ok", "total-pages": pages}}, "data": items}


def test_explorer_digest_sorts_filters_and_joins_with_pipes() -> None:
    import hashlib
    import hmac

    filters = {"scope": "all", "doi_prefix": "10.59717"}
    expected = hmac.new(b"s3cret", b"doi_prefix|10.59717|scope|all", hashlib.sha1).hexdigest()
    assert altmetric_src.explorer_digest("s3cret", filters) == expected
    listed = altmetric_src.explorer_digest("s3cret", {"scope": "all", "journal_id": ["a", "b"]})
    assert listed == hmac.new(b"s3cret", b"journal_id|a|b|scope|all", hashlib.sha1).hexdigest()


def test_explorer_fetch_pages_through_both_journal_queries(monkeypatch) -> None:
    monkeypatch.setattr(altmetric_src, "EXPLORER_GAP_SECONDS", 0)
    sess = FakeSession([
        FakeResponse(200, _explorer_page([_explorer_item("11", "10.1016/J.XINN.2024.100001", 12.5,
                                                         {"tweet": 3, "msm": 1, "podcast": 0}, mendeley=4)], 2)),
        FakeResponse(200, _explorer_page([_explorer_item("12", "10.1016/j.xinn.2024.100002", 1.0, {"bluesky": 2})], 2)),
        FakeResponse(200, _explorer_page([_explorer_item("13", "10.59717/j.xinn-geo.2024.100003", 0.0, {})], 1)),
    ])
    pages: list[tuple[int, int]] = []
    found = altmetric_src.fetch_explorer_outputs("k", "s", sess, on_page=lambda p, n: pages.append((p, n)))
    assert set(found) == {"10.1016/j.xinn.2024.100001", "10.1016/j.xinn.2024.100002", "10.59717/j.xinn-geo.2024.100003"}
    first = found["10.1016/j.xinn.2024.100001"]
    assert first["counts"] == {"cited_by_tweeters_count": 3, "cited_by_msm_count": 1}  # zero counts dropped
    assert first["readers"] == {"mendeley": 4} and first["score"] == 12.5 and first["altmetric_id"] == 11
    assert first["details_url"] == "https://www.altmetric.com/details/11"
    assert found["10.1016/j.xinn.2024.100002"]["counts"] == {"cited_by_bluesky_count": 2}
    assert pages == [(1, 2), (2, 2), (1, 1)]
    q1, q2 = sess.calls[0]["params"], sess.calls[2]["params"]
    assert q1["filter[journal_id][]"] == [altmetric_src.FLAGSHIP_JOURNAL_ID] and q1["filter[scope]"] == "all"
    assert q1["digest"] == altmetric_src.explorer_digest("s", {"scope": "all", "journal_id": [altmetric_src.FLAGSHIP_JOURNAL_ID]})
    assert sess.calls[1]["params"]["page[number]"] == 2
    assert q2["filter[doi_prefix]"] == "10.59717"


def test_explorer_errors_explain_what_to_check() -> None:
    expired = {"errors": [{"status": "400", "code": "expired_api_key", "title": "Expired API key"}]}
    with pytest.raises(altmetric_src.AltmetricAuthError, match="Expired API key.*ALTMETRIC_API_SECRET"):
        altmetric_src.fetch_explorer_outputs("k", "s", FakeSession([FakeResponse(400, expired)]))
    with pytest.raises(altmetric_src.AltmetricRateLimited):
        altmetric_src.fetch_explorer_outputs("k", "s", FakeSession([FakeResponse(429)]))


# ------------------------------------------------------------------ full sync with every source mocked
def test_sync_runs_every_stage_with_mocked_sources(promo_db: Path, monkeypatch) -> None:
    settings = SimpleNamespace(
        openalex_api_key=None, unpaywall_email=None, altmetric_api_key="placeholder", altmetric_api_secret=None
    )
    monkeypatch.setattr(promo_sync, "get_settings", lambda: settings)
    monkeypatch.setattr(altmetric_src, "REQUEST_GAP_SECONDS", 0)

    with get_connection(promo_db) as conn:  # start from a clean slate for paper 1's dates and citations
        conn.execute("DELETE FROM promo_citing_works WHERE cited_doi = ?", (_doi(1),))
        conn.execute("DELETE FROM promo_paper_dates WHERE doi = ?", (_doi(1),))

    asked: list[str] = []

    def fake_dates(_client, dois):
        asked.extend(dois)
        return {_doi(1): {"openalex_id": "https://openalex.org/W1", "online_date": ONLINE.isoformat(), "cited_by_count": 2}}

    def fake_citing(_client, batch, from_date=None):
        return {doi: [("WZ1", "2024-02-01"), ("WZ2", "2024-03-01")] if doi == _doi(1) else [] for doi, _, _ in batch}

    def fake_altmetric(doi, _key, _session):
        if doi == _doi(4):
            return {"status": "ok", "score": 8.0, "counts": {"cited_by_tweeters_count": 2}, "readers": {}, "altmetric_id": 4}
        return {"status": "not_found", "counts": {}, "readers": {}, "score": 0.0}

    with (
        patch.object(promo_sync.openalex_src, "fetch_online_dates", side_effect=fake_dates),
        patch.object(promo_sync.openalex_src, "fetch_citing_batch", side_effect=fake_citing),
        patch.object(promo_sync, "fetch_crossref_dates", return_value={_doi(6): "2024-01-20"}),
        patch.object(promo_sync.altmetric_src, "fetch_altmetric", side_effect=fake_altmetric),
    ):
        res = promo_sync.start_promotion_sync(promo_db, background=False)

    assert res["status"] == "completed"
    assert {k: v["status"] for k, v in res["stages"].items()} == {"openalex": "done", "crossref": "done", "altmetric": "done"}
    # Papers 2-20 went online in Jan 2024 and were fetched already: their numbers are final, so only paper 1 is asked
    assert asked == [_doi(1)]
    with get_connection(promo_db) as conn:
        cited = conn.execute("SELECT COUNT(*) FROM promo_citing_works WHERE cited_doi = ?", (_doi(1),)).fetchone()[0]
        alt = dict(conn.execute("SELECT doi, status FROM promo_altmetric").fetchall())
        crossref_dates = dict(conn.execute("SELECT doi, created_date FROM promo_crossref_dates").fetchall())
        status = A.get_promotion_status(conn)
    assert cited == 2
    assert len(alt) == 20 and alt[_doi(4)] == "ok" and alt[_doi(5)] == "not_found"
    assert crossref_dates == {_doi(6): "2024-01-20"}
    assert status["latest_run"]["status"] == "completed"
    assert (status["counts"]["altmetric_checked"], status["counts"]["altmetric_tracked"]) == (20, 1)


def test_sync_marks_altmetric_not_configured(promo_db: Path, monkeypatch) -> None:
    settings = SimpleNamespace(openalex_api_key=None, unpaywall_email=None, altmetric_api_key=None, altmetric_api_secret=None)
    monkeypatch.setattr(promo_sync, "get_settings", lambda: settings)
    res = promo_sync.start_promotion_sync(promo_db, stages=("altmetric", "bluesky"), background=False)
    # Unknown stage names (such as the removed "bluesky") are ignored
    assert {k: v["status"] for k, v in res["stages"].items()} == {"altmetric": "not_configured"}


def test_sync_uses_altmetric_explorer_when_a_secret_is_set(promo_db: Path, monkeypatch) -> None:
    settings = SimpleNamespace(
        openalex_api_key=None, unpaywall_email=None, altmetric_api_key="placeholder", altmetric_api_secret="placeholder"
    )
    monkeypatch.setattr(promo_sync, "get_settings", lambda: settings)
    found = {
        _doi(1): {"status": "ok", "altmetric_id": 11, "score": 12.5, "counts": {"cited_by_tweeters_count": 3},
                  "readers": {"mendeley": 4}, "details_url": "https://www.altmetric.com/details/11"},
        _doi(2): {"status": "ok", "altmetric_id": 12, "score": 0.0, "counts": {}, "readers": {"mendeley": 2}},
        "10.1016/j.xinn.2099.199999": {"status": "ok", "score": 5.0, "counts": {"cited_by_msm_count": 1}, "readers": {}},
    }
    with (
        patch.object(promo_sync.altmetric_src, "fetch_explorer_outputs", return_value=found) as explorer,
        patch.object(promo_sync.altmetric_src, "fetch_altmetric") as per_paper,
    ):
        res = promo_sync.start_promotion_sync(promo_db, stages=("altmetric",), background=False)
    assert res["stages"]["altmetric"]["status"] == "done"
    assert res["stages"]["altmetric"]["detail"] == "20 papers checked; 1 have Altmetric mentions"
    assert explorer.call_args.args == ("placeholder", "placeholder")
    per_paper.assert_not_called()
    with get_connection(promo_db) as conn:
        rows = {r["doi"]: dict(r) for r in conn.execute("SELECT doi, status, score, details_url FROM promo_altmetric")}
    assert len(rows) == 20  # every catalog paper; outputs outside the catalog are ignored
    assert rows[_doi(1)]["status"] == "ok" and rows[_doi(1)]["score"] == 12.5
    assert rows[_doi(3)]["status"] == "not_found" and rows[_doi(3)]["score"] == 0.0

    monkeypatch.setattr(promo_sync.altmetric_src, "fetch_explorer_outputs",
                        lambda *a, **k: (_ for _ in ()).throw(altmetric_src.AltmetricAuthError("Expired API key")))
    res = promo_sync.start_promotion_sync(promo_db, stages=("altmetric",), background=False)
    assert res["stages"]["altmetric"] == {**res["stages"]["altmetric"], "status": "failed", "detail": "Expired API key"}


# ------------------------------------------------------------------ API
def test_promotion_api_endpoints(promo_db: Path) -> None:
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: promo_db
    client = TestClient(app)

    status = client.get("/api/promotion/status").json()
    assert status["counts"]["papers_with_online_date"] == 20
    assert set(status["configured"]) == {"openalex", "crossref", "altmetric"}

    for window in ("3m", "6m", "1y"):
        resp = client.get("/api/promotion/effectiveness", params={"window": window, "journals": "XINN"})
        assert resp.status_code == 200
        assert resp.json()["window"] == window
    assert client.get("/api/promotion/effectiveness", params={"window": "2y"}).status_code == 422

    scores = client.get(
        "/api/promotion/scores",
        params={"w_timeliness": 50, "w_spread": 0, "w_attention": 0, "w_impact": 50, "sort": "timeliness", "direction": "asc", "page_size": 5},
    )
    assert scores.status_code == 200
    body = scores.json()
    assert body["weights"] == {"timeliness": 50.0, "spread": 0.0, "attention": 0.0, "impact": 50.0}
    assert body["total"] == 11 and len(body["rows"]) == 5
    timeliness = [r["components"]["timeliness"] for r in body["rows"]]
    assert timeliness == sorted(timeliness)

    plat = client.get("/api/promotion/platforms")
    assert plat.status_code == 200
    assert plat.json()["platform_reach"][0]["platform"] == "WeChat"

    with patch("backend.api.routers.promotion.start_promotion_sync", return_value={"status": "started", "run_id": 1}) as m:
        resp = client.post("/api/promotion/sync", params={"sources": "crossref,altmetric"})
    assert resp.status_code == 200
    assert m.call_args.kwargs["stages"] == ("crossref", "altmetric")


# ------------------------------------------------------------------ incremental refresh and data transfer
def test_settled_papers_are_skipped_once_their_window_is_final(promo_db: Path) -> None:
    with get_connection(promo_db) as conn:
        conn.execute("UPDATE promo_paper_dates SET citing_synced_at = NULL WHERE doi = ?", (_doi(2),))
        # Online 2024-01-15: the 1-year window plus six months ends mid-July 2025
        assert promo_sync._settled_dois(conn, today=date(2025, 7, 1)) == set()
        settled = promo_sync._settled_dois(conn, today=date(2025, 8, 1))
    assert len(settled) == 19 and _doi(2) not in settled  # never fetched: still needs its one full pull


def test_export_and_import_promotion_data(promo_db: Path, tmp_path: Path) -> None:
    from backend.services.promotion.transfer import export_promo_data, import_promo_data

    with get_connection(promo_db) as conn:
        conn.execute("INSERT INTO promo_crossref_dates (doi, created_date) VALUES (?, '2024-01-15')", (_doi(1),))
        conn.execute(
            "INSERT INTO promo_altmetric (doi, status, score, fetched_at) VALUES (?, 'ok', 4.0, '2026-01-01 00:00:00')",
            (_doi(1),),
        )
    out = tmp_path / "promo-data.db"
    exported = export_promo_data(promo_db, out)
    assert exported == {"promo_paper_dates": 20, "promo_citing_works": 61, "promo_crossref_dates": 1, "promo_altmetric": 1}
    with pytest.raises(FileExistsError):
        export_promo_data(promo_db, out)

    other = tmp_path / "work-pc.db"
    init_db(other)
    with get_connection(other) as conn:  # the other machine already has a newer Altmetric check for paper 1
        conn.execute(
            "INSERT INTO promo_altmetric (doi, status, score, fetched_at) VALUES (?, 'ok', 9.0, '2026-06-01 00:00:00')",
            (_doi(1),),
        )
    gained = import_promo_data(other, out)
    assert gained == {"promo_paper_dates": 20, "promo_citing_works": 61, "promo_crossref_dates": 1, "promo_altmetric": 0}
    assert import_promo_data(other, out) == dict.fromkeys(gained, 0)  # importing twice changes nothing
    with get_connection(other) as conn:
        assert conn.execute("SELECT score FROM promo_altmetric WHERE doi = ?", (_doi(1),)).fetchone()[0] == 9.0
        row = conn.execute("SELECT citing_synced_at, cited_by_count FROM promo_paper_dates WHERE doi = ?", (_doi(1),)).fetchone()
    assert row["citing_synced_at"] is not None and row["cited_by_count"] == 5

    junk = tmp_path / "junk.db"
    sqlite3.connect(junk).execute("CREATE TABLE x (a)").connection.commit()
    with pytest.raises(ValueError, match="not a promotion data export"):
        import_promo_data(other, junk)
