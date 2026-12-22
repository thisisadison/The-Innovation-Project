"""Regression tests verifying CNS dynamic year rollover (2026 -> 2027+)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api.deps import get_db_path
from backend.db.database import get_connection, init_db
from backend.main import create_app
from backend.services.cns.analytics import get_cns_head_to_head, get_cns_top_papers
from backend.services.cns.sync import (
    _build_frontier_window_specs,
    _build_paper_window_specs,
    _oa_get,
    get_current_ytd_year,
    get_years_range,
)


def _seed_2027_db(db_path: Path) -> None:
    init_db(db_path)
    with get_connection(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO cns_journals (
                code, name, openalex_source_id, issn_l, is_innovation, display_order,
                total_works, total_citations, h_index, i10_index
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                ("XINN", "The Innovation", "S4210236180", "2666-6758", 1, 1, 1300, 70000, 95, 650),
                ("CELL", "Cell", "S110447773", "0092-8674", 0, 2, 27500, 9800000, 1315, 22100),
                ("NATURE", "Nature", "S137773608", "0028-0836", 0, 3, 450000, 29600000, 1982, 117500),
                ("SCIENCE", "Science", "S3880285", "0036-8075", 0, 4, 340000, 25000000, 1850, 102000),
            ],
        )
        conn.executemany(
            """
            INSERT INTO cns_annual_metrics (
                journal_code, year, is_ytd, peer_reviewed_count,
                cited_50_count, cited_50_pct, cited_100_count, cited_100_pct,
                multi_country_count, multi_country_pct, oa_count, oa_pct
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                ("XINN", 2025, 0, 100, 40, 40.0, 20, 20.0, 46, 46.0, 100, 100.0),
                ("XINN", 2026, 0, 120, 60, 50.0, 30, 25.0, 60, 50.0, 120, 100.0),
                ("XINN", 2027, 1, 15, 0, 0.0, 0, 0.0, 8, 53.3, 15, 100.0),
                ("CELL", 2026, 0, 400, 320, 80.0, 200, 50.0, 220, 55.0, 380, 95.0),
                ("CELL", 2027, 1, 40, 0, 0.0, 0, 0.0, 22, 55.0, 38, 95.0),
            ],
        )
        conn.execute(
            """
            INSERT INTO cns_top_papers (
                time_window, openalex_id, journal_code, journal_name, doi, doi_url,
                title, publication_date, publication_year, cited_by_count, cites_ytd,
                topic_name, field_name, countries_json, institutions_json, is_multi_country
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "3y",
                "https://openalex.org/W9999992027",
                "NATURE",
                "Nature",
                "10.1038/test.2027.001",
                "https://doi.org/10.1038/test.2027.001",
                "Early 2027 Nature Breakthrough",
                "2027-01-05",
                2027,
                5,
                5,
                "Quantum Photonics",
                "Physics and Astronomy",
                '["US"]',
                '["MIT"]',
                0,
            ),
        )


def test_sync_year_specs_roll_over_in_2027() -> None:
    jan_2027 = date(2027, 1, 2)
    assert get_current_ytd_year(jan_2027) == 2027
    assert get_years_range(jan_2027) == [2020, 2021, 2022, 2023, 2024, 2025, 2026, 2027]

    # Rolling 1,095 days: on 2 Jan both windows still hold 3 full years of papers
    # (calendar years would compare ~2 days of 2027 + 2025-2026 against all of 2022-2024)
    fr_3y = _build_frontier_window_specs(jan_2027)["3y"]
    assert fr_3y["recent_filter"] == "from_publication_date:2024-01-03,to_publication_date:2027-01-02"
    assert fr_3y["prior_filter"] == "from_publication_date:2021-01-02,to_publication_date:2024-01-02"
    assert fr_3y["period_start"] == "2024-01-03"
    assert fr_3y["period_end"] == "2027-01-02"
    span = lambda a, b: (date.fromisoformat(b) - date.fromisoformat(a)).days
    assert span(fr_3y["period_start"], fr_3y["period_end"]) == span(fr_3y["prior_start"], fr_3y["prior_end"]) == 1095

    paper_3y = _build_paper_window_specs(jan_2027)["3y"]
    assert paper_3y["date_filter"] == "from_publication_date:2024-01-03,to_publication_date:2027-01-02"
    assert paper_3y["period_start"] == "2024-01-03"
    assert paper_3y["period_end"] == "2027-01-02"


def test_head_to_head_and_top_papers_accept_2027(tmp_path: Path) -> None:
    db_path = tmp_path / "cns_2027.db"
    _seed_2027_db(db_path)

    with get_connection(db_path) as conn:
        h2h = get_cns_head_to_head(conn, year_from=2020, year_to=2027)
        assert h2h["ytd_year"] == 2027
        assert 2027 in h2h["available_years"]
        assert 2026 in h2h["mature_years"]
        assert 2027 not in h2h["mature_years"]
        assert h2h["mature_span"] == "2025–2026"
        # XINN mature denominator sums 2025 (100) + 2026 (120) = 220; 50+ = 40 + 60 = 100 (45.5%)
        assert h2h["kpis"]["xinn_mature_total"] == 220
        assert h2h["kpis"]["xinn_cited_50_count"] == 100
        assert h2h["kpis"]["xinn_cited_50_pct"] == 45.5

        papers = get_cns_top_papers(conn, window="3y", year=2027)
        assert papers["ytd_year"] == 2027
        assert papers["total"] == 1
        assert papers["items"][0]["publication_year"] == 2027

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    with TestClient(app) as client:
        r_h2h = client.get("/api/cns/head-to-head", params={"year_from": 2020, "year_to": 2027})
        assert r_h2h.status_code == 200
        assert r_h2h.json()["ytd_year"] == 2027

        r_default = client.get("/api/cns/head-to-head")
        assert r_default.status_code == 200
        assert 2027 in r_default.json()["years"]

        r_top = client.get("/api/cns/top-papers", params={"window": "3y", "year": 2027})
        assert r_top.status_code == 200
        assert r_top.json()["total"] == 1


def test_oa_get_raises_on_persistent_429(monkeypatch: pytest.MonkeyPatch) -> None:
    import requests
    import time as time_mod

    class Dummy429:
        status_code = 429
        headers: dict[str, str] = {}

        def raise_for_status(self) -> None:
            raise RuntimeError("429")

    monkeypatch.setattr(requests, "get", lambda *a, **kw: Dummy429())
    monkeypatch.setattr(time_mod, "sleep", lambda *_a, **_kw: None)

    with pytest.raises(RuntimeError, match="OpenAlex HTTP 429"):
        _oa_get("https://api.openalex.org/works", {"filter": "test"}, api_key=None, email=None)
