"""Unit and API tests for exact OpenAlex citation parsing and analytics endpoints."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api.deps import get_db_path
from backend.db.database import get_connection, init_db
from backend.main import create_app
from backend.services.citations.analytics import (
    get_citation_drivers,
    get_citation_geography,
    get_citation_overview,
    get_citation_spikes,
    get_top_cited_papers,
    get_weekly_rising_papers,
)
from backend.services.citations.impact_factor import get_estimated_impact_factors
from backend.services.citations.sync import (
    _parse_openalex_work,
    start_citation_sync,
    sync_core_impact_factor_citations,
    sync_weekly_paper_citations,
)
from backend.services.publications.analytics import DashboardFilter


def _seed_sample_db(db_path: Path) -> None:
    init_db(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO journals (name, short_code, display_order, is_flagship, launch_year)
            VALUES ('The Innovation', 'XINN', 1, 1, 2020)
            """
        )
        jid = cur.lastrowid

        cur_vc = conn.execute(
            """
            INSERT INTO virtual_collections (code, display_order, name_raw, name_en, name_zh, summary_count)
            VALUES ('I', 1, 'I Life Science (生命科学)', 'Life Science', '生命科学', 2)
            """
        )
        vc_id = cur_vc.lastrowid

        # 5 citable items in 2023-2024 + 1 non-citable commentary in 2024 (counts in IF numerator, NOT denominator!)
        pubs = [
            ("10.1016/j.xinn.2023.100001", 2023, "Article", "Original Research", "promoted", 30, {"2024": 10, "2025": 20, "2026": 5}, ["CN", "US"], ["Chinese Academy of Sciences", "MIT"], [{"id": "https://openalex.org/A1", "name": "Alice Zhang", "position": "first", "is_corresponding": True, "institution": "Chinese Academy of Sciences", "country": "CN"}, {"id": "https://openalex.org/A2", "name": "Bob Li", "position": "middle", "is_corresponding": False, "institution": "MIT", "country": "US"}]),
            ("10.1016/j.xinn.2023.100002", 2023, "Article", "Original Research", "promoted", 20, {"2024": 5, "2025": 15, "2026": 4}, ["CN"], ["Peking University"], [{"id": "https://openalex.org/A3", "name": "Carol Wang", "position": "first", "is_corresponding": False, "institution": "Peking University", "country": "CN"}]),
            ("10.1016/j.xinn.2024.100003", 2024, "Review", "Review & Synthesis", "promoted", 50, {"2024": 10, "2025": 40, "2026": 12}, ["CN", "GB"], ["Chinese Academy of Sciences", "Oxford"], [{"id": "https://openalex.org/A1", "name": "Alice Zhang", "position": "last", "is_corresponding": True, "institution": "Chinese Academy of Sciences", "country": "CN"}]),
            ("10.1016/j.xinn.2024.100004", 2024, "Report", "Original Research", "not_promoted", 10, {"2025": 10, "2026": 3}, ["US"], ["Harvard University"], [{"id": "https://openalex.org/A2", "name": "Bob Li", "position": "first", "is_corresponding": False, "institution": "Harvard University", "country": "US"}]),
            ("10.1016/j.xinn.2024.100005", 2024, "Letter", "Original Research", "not_promoted", 5, {"2025": 5, "2026": 1}, ["CN"], ["Tsinghua University"], []),
            ("10.1016/j.xinn.2024.100006", 2024, "Commentary", "Opinion & Commentary", "promoted", 15, {"2025": 10, "2026": 5}, ["CN", "AU"], ["Zhejiang University"], []),
        ]
        for idx, (doi, yr, cat, macro, wc, cites, cby, countries, insts, authors) in enumerate(pubs, start=1):
            p_cur = conn.execute(
                """
                INSERT INTO publications (
                    journal_id, journal_name, journal_code, sheet_row, volume, issue,
                    issue_date, issue_year, issue_month, is_planned,
                    title_raw, title, category, macro_category, doi, doi_url, wechat_status
                ) VALUES (?, 'The Innovation', 'XINN', ?, ?, 1, ?, ?, 5, 0, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    jid,
                    idx + 1,
                    yr - 2019,
                    f"{yr}-05-01",
                    yr,
                    f"Sample Paper {idx}",
                    f"Sample Paper {idx}",
                    cat,
                    macro,
                    doi,
                    f"https://doi.org/{doi}",
                    wc,
                ),
            )
            pid = p_cur.lastrowid
            if idx <= 3:
                conn.execute(
                    "INSERT INTO publication_collections (collection_id, publication_id, doi, sheet_row, matched) VALUES (?, ?, ?, ?, 1)",
                    (vc_id, pid, doi, idx + 1),
                )
            is_intl = 1 if any(c != "CN" for c in countries) else 0
            is_multi = 1 if len(countries) >= 2 else 0
            conn.execute(
                """
                INSERT INTO publication_citations (
                    doi, openalex_id, cited_by_count, counts_by_year_json, fwci,
                    countries_json, institutions_json, authors_json, is_international, is_multi_country, matched
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (
                    doi,
                    f"https://openalex.org/W{idx}",
                    cites,
                    json.dumps(cby),
                    2.5,
                    json.dumps(countries),
                    json.dumps(insts),
                    json.dumps(authors),
                    is_intl,
                    is_multi,
                ),
            )


def test_parse_openalex_work_normalizes_doi_and_geography() -> None:
    parsed = _parse_openalex_work(
        {
            "id": "https://openalex.org/W12345",
            "doi": "https://doi.org/10.1016/J.XINN.2024.100001",
            "cited_by_count": 42,
            "fwci": 4.3219,
            "counts_by_year": [{"year": 2025, "cited_by_count": 30}, {"year": 2026, "cited_by_count": 12}],
            "authorships": [
                {
                    "author": {"id": "https://openalex.org/A10", "display_name": "Jane Doe"},
                    "author_position": "first",
                    "is_corresponding": True,
                    "countries": ["CN"],
                    "institutions": [{"display_name": "CAS"}],
                },
                {
                    "author": {"id": "https://openalex.org/A20", "display_name": "John Smith"},
                    "author_position": "last",
                    "is_corresponding": False,
                    "countries": ["US", "GB"],
                    "institutions": [{"display_name": "MIT"}, {"display_name": "CAS"}],
                },
            ],
        }
    )
    assert parsed is not None
    assert parsed["doi"] == "10.1016/j.xinn.2024.100001"
    assert parsed["cited_by_count"] == 42
    assert parsed["fwci"] == 4.322
    assert json.loads(parsed["counts_by_year_json"]) == {"2025": 30, "2026": 12}
    assert json.loads(parsed["countries_json"]) == ["CN", "GB", "US"]
    assert json.loads(parsed["institutions_json"]) == ["CAS", "MIT"]
    authors = json.loads(parsed["authors_json"])
    assert len(authors) == 2
    assert authors[0] == {
        "id": "https://openalex.org/A10",
        "name": "Jane Doe",
        "position": "first",
        "is_corresponding": True,
        "institution": "CAS",
        "country": "CN",
    }
    assert authors[1]["position"] == "last"
    assert parsed["is_international"] == 1
    assert parsed["is_multi_country"] == 1


def test_exact_citation_counts_and_scorecard(tmp_path: Path) -> None:
    db_path = tmp_path / "test_cit.db"
    _seed_sample_db(db_path)

    with get_connection(db_path) as conn:
        ov = get_citation_overview(conn, DashboardFilter())
        assert ov["ref_years"] == {"full_year": 2025, "ytd_year": 2026}
        assert "est_if_full" not in ov["kpis"]
        assert "est_if_ytd" not in ov["kpis"]
        assert ov["kpis"]["total_citations"] == 130
        assert ov["kpis"]["cites_prev_year"] == 100
        assert ov["kpis"]["cites_ytd"] == 30
        assert ov["kpis"]["cites_yoy_pct"] == -70.0
        assert ov["kpis"]["highly_cited_50"] == 1
        assert ov["kpis"]["highly_cited_100"] == 0
        assert ov["kpis"]["international_reach_pct"] == 66.7  # 4 of 6 papers have non-CN

        by_yr = {row["year"]: row for row in ov["citations_by_year"]}
        assert by_yr[2025]["citations"] == 100
        assert by_yr[2025]["flagship"] == 100
        assert by_yr[2025]["sister"] == 0
        assert by_yr[2026]["citations"] == 30
        assert by_yr[2026]["is_ytd"] is True

        sc = ov["journals_scorecard"][0]
        assert sc["total_citations"] == 130
        assert sc["cites_ytd"] == 30
        assert sc["median_citations"] == 17.5
        assert sc["highly_cited_50"] == 1

        drivers = get_citation_drivers(conn, DashboardFilter())
        assert "wechat_effect" not in drivers
        assert "full_year_cutoff" not in drivers
        assert len(drivers["by_macro_category"]) >= 1
        assert len(drivers["by_collection"]) == 1
        assert drivers["by_collection"][0]["avg_citations"] == 33.3

        top = get_top_cited_papers(conn, DashboardFilter(), international_only=True)
        assert top["total"] == 4
        assert top["items"][0]["cited_by_count"] == 50
        assert "fwci" not in top["items"][0]

        geo = get_citation_geography(conn, DashboardFilter())
        assert geo["summary"]["international_papers"] == 4
        assert geo["summary"]["unique_countries"] == 4
        assert geo["summary"]["authors_synced"] is True
        assert geo["summary"]["unique_authors"] == 3

        cas_inst = next(i for i in geo["institutions"] if i["name"] == "Chinese Academy of Sciences")
        assert cas_inst["papers"] == 2
        assert cas_inst["avg_citations"] == 40.0
        assert cas_inst["median_citations"] == 40.0
        assert cas_inst["highly_cited_50"] == 1
        assert cas_inst["hit_50_pct"] == 50.0

        authors_by_name = {a["name"]: a for a in geo["top_authors"]}
        alice = authors_by_name["Alice Zhang"]
        assert alice["papers"] == 2
        assert alice["lead_papers"] == 2
        assert alice["avg_citations"] == 40.0
        assert alice["lead_avg_citations"] == 40.0
        assert alice["hit_50_pct"] == 50.0
        bob = authors_by_name["Bob Li"]
        assert bob["papers"] == 2
        assert bob["lead_papers"] == 1
        assert bob["avg_citations"] == 20.0
        assert bob["lead_avg_citations"] == 10.0


def test_mocked_sync_and_api_endpoints(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "api_cit.db"
    _seed_sample_db(db_path)

    fake_batch_result = {
        "10.1016/j.xinn.2023.100001": {
            "doi": "10.1016/j.xinn.2023.100001",
            "openalex_id": "https://openalex.org/W999",
            "cited_by_count": 99,
            "counts_by_year_json": json.dumps({"2025": 60, "2026": 39}),
            "fwci": 5.0,
            "countries_json": json.dumps(["CN", "US"]),
            "institutions_json": json.dumps(["CAS"]),
            "authors_json": json.dumps([{"id": "https://openalex.org/A9", "name": "Mock Author", "position": "first", "is_corresponding": True, "institution": "CAS", "country": "CN"}]),
            "is_international": 1,
            "is_multi_country": 1,
            "matched": 1,
            "source": "openalex",
        }
    }

    with (
        patch("backend.services.citations.sync._fetch_openalex_batch", return_value=fake_batch_result),
        patch(
            "backend.services.citations.sync._fetch_weekly_citing_batch",
            return_value=({"https://openalex.org/W999": 3}, {"https://openalex.org/W999": 7}, 7),
        ),
        patch(
            "backend.services.citations.sync.sync_core_impact_factor_citations",
            return_value={"status": "completed", "updated_pairs": 0},
        ),
    ):
        res = start_citation_sync(db_path=db_path, background=False)
        assert res["status"] == "completed"
        assert res["total_dois"] == 6
        assert res["matched_dois"] == 1

    with get_connection(db_path) as conn:
        row_7d = conn.execute(
            "SELECT cites_7d, cites_14d FROM weekly_paper_citations WHERE doi = '10.1016/j.xinn.2023.100001'"
        ).fetchone()
        assert row_7d is not None and row_7d["cites_7d"] == 3 and row_7d["cites_14d"] == 7

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    client = TestClient(app)

    assert client.get("/api/citations/status").status_code == 200
    assert client.get("/api/citations/overview").status_code == 200
    assert client.get("/api/citations/drivers").status_code == 200
    assert client.get("/api/citations/top-papers").status_code == 200
    assert client.get("/api/citations/geography").status_code == 200

    top_resp = client.get("/api/citations/top-papers").json()
    assert top_resp["total"] == 1
    assert top_resp["items"][0]["cited_by_count"] == 99


def test_geography_multi_metric_union_preserves_volume_leaders(tmp_path: Path) -> None:
    """Volume & total-citation leaders must stay in geo pools even when >120 smaller entities have higher avg citations."""
    db_path = tmp_path / "test_union.db"
    init_db(db_path)

    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO journals (name, short_code, display_order, is_flagship, launch_year)
            VALUES ('The Innovation', 'XINN', 1, 1, 2020)
            """
        )
        jid = cur.lastrowid

        row_num = 1

        def _insert_paper(doi: str, cites: int, insts: list[str], authors: list[dict]) -> None:
            nonlocal row_num
            conn.execute(
                """
                INSERT INTO publications (
                    journal_id, journal_name, journal_code, sheet_row, volume, issue,
                    issue_date, issue_year, issue_month, is_planned,
                    title_raw, title, category, macro_category, doi, doi_url, wechat_status
                ) VALUES (?, 'The Innovation', 'XINN', ?, 1, 1, '2024-05-01', 2024, 5, 0, ?, ?, 'Article', 'Original Research', ?, ?, 'promoted')
                """,
                (jid, row_num, doi, doi, doi, f"https://doi.org/{doi}"),
            )
            conn.execute(
                """
                INSERT INTO publication_citations (
                    doi, openalex_id, cited_by_count, counts_by_year_json, fwci,
                    countries_json, institutions_json, authors_json, is_international, is_multi_country, matched
                ) VALUES (?, ?, ?, '{"2025": 10}', 1.0, '["CN"]', ?, ?, 0, 0, 1)
                """,
                (doi, f"https://openalex.org/W{row_num}", cites, json.dumps(insts), json.dumps(authors)),
            )
            row_num += 1

        # 130 small institutes + 160 low-volume authors with avg = 200 citations (2 papers each)
        for idx in range(160):
            inst_list = [f"Small Institute {idx}"] if idx < 130 else []
            author_id = f"https://openalex.org/A_SMALL_{idx}"
            author_name = f"Small Author {idx}"
            for p_idx in range(2):
                _insert_paper(
                    f"10.1016/j.xinn.2024.8{idx:03d}{p_idx}",
                    200,
                    inst_list,
                    [
                        {
                            "id": author_id,
                            "name": author_name,
                            "position": "first",
                            "is_corresponding": True,
                            "institution": inst_list[0] if inst_list else "Other Inst",
                            "country": "CN",
                        }
                    ],
                )

        # 1 prolific volume leader with lower avg (30) across 20 papers (total = 600)
        # and 1 prolific lead author across 10 papers (avg = 30, total = 300; wait: 2*200=400 vs 10*30=300, use 15 papers => total = 450!)
        for p_idx in range(20):
            authors = []
            if p_idx < 15:
                authors.append(
                    {
                        "id": "https://openalex.org/A_PROLIFIC",
                        "name": "Prolific Lead",
                        "position": "last",
                        "is_corresponding": True,
                        "institution": "Chinese Academy of Sciences",
                        "country": "CN",
                    }
                )
            _insert_paper(
                f"10.1016/j.xinn.2024.99{p_idx:03d}",
                30,
                ["Chinese Academy of Sciences"],
                authors,
            )

        geo = get_citation_geography(conn, DashboardFilter())

    insts_by_name = {row["name"]: row for row in geo["institutions"]}
    assert "Chinese Academy of Sciences" in insts_by_name
    assert insts_by_name["Chinese Academy of Sciences"]["papers"] == 20
    assert insts_by_name["Chinese Academy of Sciences"]["total_citations"] == 600
    assert max(geo["institutions"], key=lambda r: r["papers"])["name"] == "Chinese Academy of Sciences"
    assert max(geo["institutions"], key=lambda r: r["total_citations"])["name"] == "Chinese Academy of Sciences"

    authors_by_name = {row["name"]: row for row in geo["top_authors"]}
    assert len(geo["top_authors"]) == 161
    assert "Prolific Lead" in authors_by_name
    assert authors_by_name["Prolific Lead"]["lead_papers"] == 15
    assert authors_by_name["Prolific Lead"]["lead_total_citations"] == 450
    assert max(geo["top_authors"], key=lambda r: r["lead_papers"])["name"] == "Prolific Lead"
    assert max(geo["top_authors"], key=lambda r: r["lead_total_citations"])["name"] == "Prolific Lead"


def test_citation_spikes_citing_works_windows_and_filter_isolation(tmp_path: Path) -> None:
    """Citation Spikes uses verified 7d/14d citing works and follows the Published range and journal scope."""
    db_path = tmp_path / "spikes_citing.db"
    _seed_sample_db(db_path)

    with get_connection(db_path) as conn:
        jid_til = conn.execute(
            "INSERT INTO journals (name, short_code, display_order, is_flagship, launch_year) VALUES ('The Innovation Life', 'TIL', 2, 0, 2023)"
        ).lastrowid
        conn.execute(
            """
            INSERT INTO publications (
                journal_id, journal_name, journal_code, sheet_row, volume, issue,
                issue_date, issue_year, issue_month, is_planned,
                title_raw, title, category, macro_category, doi, doi_url, wechat_status
            ) VALUES (?, 'The Innovation Life', 'TIL', 20, 4, 1, '2026-03-01', 2026, 3, 0,
                      'TIL Weekly Mover', 'TIL Weekly Mover', 'Article', 'Original Research',
                      '10.59717/j.xinn-life.2026.100020', 'https://doi.org/10.59717/j.xinn-life.2026.100020', 'promoted')
            """,
            (jid_til,),
        )
        conn.execute(
            """
            INSERT INTO publication_citations (
                doi, openalex_id, cited_by_count, counts_by_year_json, fwci,
                countries_json, institutions_json, authors_json, is_international, is_multi_country, matched, synced_at
            ) VALUES ('10.59717/j.xinn-life.2026.100020', 'https://openalex.org/WTIL20', 42, '{"2026": 42}',
                      4.0, '["CN"]', '["CAS"]', '[]', 0, 0, 1, '2026-12-14 00:00:00')
            """
        )

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    client = TestClient(app)

    # 1. Uninitialized weekly_citation_meta returns empty list (no snapshot or /mo fallback)
    uninit = client.get("/api/citations/spikes").json()
    assert uninit["mode"] == "uninitialized"
    assert uninit["window"] == "14d"
    assert uninit["items"] == []

    # 2. Populate 7d + 14d citing counts across 2023 XINN + 2026 TIL papers
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO weekly_citation_meta (
                id, period_start, period_14d_start, period_end, citing_works_scanned,
                cited_papers_count, total_cites_7d, cited_papers_14d_count, total_cites_14d
            ) VALUES (1, '2026-12-08', '2026-12-01', '2026-12-14', 25, 2, 11, 2, 23)
            """
        )
        conn.executemany(
            """
            INSERT INTO weekly_paper_citations (
                doi, openalex_id, cites_7d, cites_14d, period_start, period_14d_start, period_end
            ) VALUES (?, ?, ?, ?, '2026-12-08', '2026-12-01', '2026-12-14')
            """,
            [
                ("10.1016/j.xinn.2023.100001", "https://openalex.org/W1", 4, 15),
                ("10.59717/j.xinn-life.2026.100020", "https://openalex.org/WTIL20", 7, 8),
            ],
        )

    # Default 14d ranks XINN 2023 paper first (15 > 8)
    s14 = client.get("/api/citations/spikes").json()
    assert s14["mode"] == "citing_works"
    assert s14["window"] == "14d"
    assert s14["period"]["start"] == "2026-12-01"
    assert s14["period"]["end"] == "2026-12-14"
    assert s14["total"] == 2
    assert s14["summary"]["total_new_citations"] == 23
    assert [i["doi"] for i in s14["items"]] == [
        "10.1016/j.xinn.2023.100001",
        "10.59717/j.xinn-life.2026.100020",
    ]
    assert s14["items"][0]["cites_in_window"] == 15

    # 7d ranks TIL 2026 paper first (7 > 4)
    s7 = client.get("/api/citations/spikes?window=7d").json()
    assert s7["window"] == "7d"
    assert s7["period"]["start"] == "2026-12-08"
    assert s7["summary"]["total_new_citations"] == 11
    assert [i["doi"] for i in s7["items"]] == [
        "10.59717/j.xinn-life.2026.100020",
        "10.1016/j.xinn.2023.100001",
    ]
    assert s7["items"][0]["cites_in_window"] == 7

    # The top-bar Published range applies to Spikes, like the other Impact & Reach tabs, and so does journal scope
    range_2026 = client.get("/api/citations/spikes?month_from=2026-01&month_to=2026-12").json()
    assert range_2026["total"] == 1
    assert range_2026["items"][0]["doi"] == "10.59717/j.xinn-life.2026.100020"
    range_2023 = client.get("/api/citations/spikes?month_from=2023-01&month_to=2023-12").json()
    assert range_2023["total"] == 1
    assert range_2023["items"][0]["doi"] == "10.1016/j.xinn.2023.100001"
    scoped = client.get("/api/citations/spikes?journals=TIL").json()
    assert scoped["total"] == 1
    assert scoped["items"][0]["journal_code"] == "TIL"


def test_internal_hot_topics_parsing_and_analytics(tmp_path: Path) -> None:
    """Verify primary_topic parsing and exact /api/citations/topics aggregation & sorting."""
    parsed = _parse_openalex_work(
        {
            "id": "https://openalex.org/W555",
            "doi": "https://doi.org/10.1016/j.xinn.2026.555",
            "cited_by_count": 12,
            "primary_topic": {
                "id": "https://openalex.org/T99",
                "display_name": "LLM Reasoning",
                "field": {"display_name": "Computer Science"},
            },
            "authorships": [],
        }
    )
    assert parsed is not None
    assert parsed["topic_id"] == "https://openalex.org/T99"
    assert parsed["topic_name"] == "LLM Reasoning"
    assert parsed["field_name"] == "Computer Science"

    db_path = tmp_path / "topics.db"
    _seed_sample_db(db_path)

    with get_connection(db_path) as conn:
        # Assign topics across existing 6 papers cleanly
        conn.execute(
            "UPDATE publication_citations SET topic_id = 'https://openalex.org/T_AI', topic_name = 'AI Agents', field_name = 'Computer Science' WHERE doi IN ('10.1016/j.xinn.2023.100001', '10.1016/j.xinn.2024.100003')"
        )
        conn.execute(
            "UPDATE publication_citations SET topic_id = 'https://openalex.org/T_BIO', topic_name = 'Spatial Genomics', field_name = 'Biochemistry' WHERE doi IN ('10.1016/j.xinn.2023.100002', '10.1016/j.xinn.2024.100004', '10.1016/j.xinn.2024.100005')"
        )

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    client = TestClient(app)

    resp = client.get("/api/citations/topics?sort_by=papers").json()
    assert resp["topics_synced"] is True
    assert resp["summary"]["total_topics"] == 2
    assert resp["topics"][0]["topic_name"] == "Spatial Genomics"
    assert resp["topics"][0]["papers"] == 3
    assert resp["topics"][0]["total_citations"] == 35  # 20 + 10 + 5

    by_cites = client.get("/api/citations/topics?sort_by=cites_ytd").json()
    assert by_cites["topics"][0]["topic_name"] == "AI Agents"
    assert by_cites["topics"][0]["cites_ytd"] == 17  # 5 + 12

    filtered = client.get("/api/citations/topics?q=spatial").json()
    assert len(filtered["topics"]) == 1
    assert filtered["topics"][0]["topic_name"] == "Spatial Genomics"


def test_internal_topics_pagination_and_trend_lines(tmp_path: Path) -> None:
    """Verify full pagination metadata, fixed top_chart_topics, and yearly trend_lines."""
    db_path = tmp_path / "topics_paginated.db"
    _seed_sample_db(db_path)

    with get_connection(db_path) as conn:
        jid = conn.execute("SELECT id FROM journals LIMIT 1").fetchone()["id"]
        for i in range(12):
            doi = f"10.1016/j.xinn.2025.7{i:04d}"
            conn.execute(
                """
                INSERT INTO publications (
                    journal_id, journal_name, journal_code, sheet_row, volume, issue,
                    issue_date, issue_year, issue_month, is_planned,
                    title_raw, title, category, macro_category, doi, doi_url, wechat_status
                ) VALUES (?, 'The Innovation', 'XINN', ?, 6, 1, '2025-04-01', 2025, 4, 0, ?, ?, 'Article', 'Original Research', ?, ?, 'promoted')
                """,
                (jid, 100 + i, f"Topic Paper {i}", f"Topic Paper {i}", doi, f"https://doi.org/{doi}"),
            )
            conn.execute(
                """
                INSERT INTO publication_citations (
                    doi, openalex_id, cited_by_count, counts_by_year_json,
                    topic_id, topic_name, field_name, matched
                ) VALUES (?, ?, ?, '{"2025": 4, "2026": 6}', ?, ?, 'Engineering', 1)
                """,
                (doi, f"https://openalex.org/WP{i}", 10 + i, f"https://openalex.org/TP_{i:02d}", f"Frontier {i:02d}"),
            )

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    client = TestClient(app)

    p1 = client.get("/api/citations/topics?sort_by=papers&page=1&page_size=5").json()
    p2 = client.get("/api/citations/topics?sort_by=papers&page=2&page_size=5").json()

    assert p1["total"] == 12
    assert p1["total_pages"] == 3
    assert p1["page"] == 1
    assert len(p1["topics"]) == 5
    assert p2["page"] == 2
    assert len(p2["topics"]) == 5
    assert len(p1["top_chart_topics"]) == 12
    assert p1["top_chart_topics"] == p2["top_chart_topics"]
    assert p1["trend_lines"]["years"]
    assert len(p1["trend_lines"]["series"]) == 6
    assert len(p1["trend_lines"]["series"][0]["cites"]) == len(p1["trend_lines"]["years"])


def test_weekly_citing_works_strict_and_14d_sync(tmp_path: Path) -> None:
    """Weekly Brief never falls back to /mo, and single-pass sync populates exact 7d and 14d counts."""
    from datetime import date

    db_path = tmp_path / "weekly_strict.db"
    init_db(db_path)
    with get_connection(db_path) as conn:
        jid = conn.execute(
            "INSERT INTO journals (name, short_code, display_order, is_flagship, launch_year) VALUES ('The Innovation', 'XINN', 1, 1, 2020)"
        ).lastrowid
        conn.execute(
            """
            INSERT INTO publications (
                journal_id, journal_name, journal_code, sheet_row, volume, issue,
                issue_date, issue_year, issue_month, is_planned,
                title_raw, title, category, macro_category, doi, doi_url, wechat_status
            ) VALUES (?, 'The Innovation', 'XINN', 1, 7, 6, '2026-06-01', 2026, 6, 0,
                      'A Survey on LLM-as-a-Judge', 'A Survey on LLM-as-a-Judge',
                      'Article', 'Original Research', '10.1016/j.xinn.2025.101253',
                      'https://doi.org/10.1016/j.xinn.2025.101253', 'promoted')
            """,
            (jid,),
        )
        conn.execute(
            """
            INSERT INTO publication_citations (
                doi, openalex_id, cited_by_count, counts_by_year_json, fwci,
                countries_json, institutions_json, authors_json, is_international, is_multi_country, matched, synced_at
            ) VALUES ('10.1016/j.xinn.2025.101253', 'https://openalex.org/W7120088840', 2418,
                      '{"2024": 9, "2025": 738, "2026": 1668}', 12.0, '["CN"]', '["CAS"]', '[]', 0, 0, 1, '2026-12-10 00:00:00')
            """
        )

        # Strict weekly: uninitialized weekly_citation_meta returns empty list (no /mo proxy)
        uninit = get_weekly_rising_papers(conn, limit=8)
        assert uninit["mode"] == "uninitialized"
        assert uninit["items"] == []

    # Sync exact 7d & 14d citing works (mocked) and verify API output
    with patch(
        "backend.services.citations.sync._fetch_weekly_citing_batch",
        return_value=({"https://openalex.org/W7120088840": 8}, {"https://openalex.org/W7120088840": 19}, 19),
    ):
        sync_res = sync_weekly_paper_citations(db_path=db_path, ref_date=date(2026, 12, 14))
    assert sync_res["period_start"] == "2026-12-08"
    assert sync_res["period_14d_start"] == "2026-12-01"
    assert sync_res["period_end"] == "2026-12-14"
    assert sync_res["cited_papers_count"] == 1
    assert sync_res["total_cites_7d"] == 8
    assert sync_res["cited_papers_14d_count"] == 1
    assert sync_res["total_cites_14d"] == 19

    with get_connection(db_path) as conn:
        rising_7d = get_weekly_rising_papers(conn, limit=8, window="7d")
        assert rising_7d["window"] == "7d"
        assert rising_7d["items"][0]["cites_7d"] == 8
        assert rising_7d["items"][0]["cites_window"] == 8

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    client = TestClient(app)
    brief = client.get("/api/dashboard/weekly-brief?window=7d").json()
    assert brief["rising_window_meta"]["window"] == "14d"
    assert brief["rising_window_meta"]["mode"] == "weekly_citing_works"
    assert brief["rising_window_meta"]["period_start"] == "2026-12-01"
    assert brief["rising_window_meta"]["period_end"] == "2026-12-14"
    assert brief["summary"]["new_citations_total"] == 19
    assert len(brief["rising_papers"]) == 1
    assert brief["rising_papers"][0]["cites_7d"] == 8
    assert brief["rising_papers"][0]["cites_14d"] == 19
    assert brief["rising_papers"][0]["cites_window"] == 19
    assert brief["rising_papers"][0]["cited_by_count"] == 2418


def test_cwts_core_impact_factor_sync_cache_and_early_window_guard(tmp_path: Path) -> None:
    """CWTS Core sync caches journal-year citations, skips completed historical years, and suppresses early YoY arrows."""
    db_path = tmp_path / "core_if.db"
    init_db(db_path)

    with get_connection(db_path) as conn:
        xinn_id = conn.execute(
            "INSERT INTO journals (name, short_code, display_order, is_flagship, launch_year) VALUES ('The Innovation', 'XINN', 1, 1, 2020)"
        ).lastrowid
        tig_id = conn.execute(
            "INSERT INTO journals (name, short_code, display_order, is_flagship, launch_year) VALUES ('The Innovation Geoscience', 'TIG', 2, 0, 2023)"
        ).lastrowid

        papers = [
            # XINN 2022-2024 -> complete 2024 & 2025 windows
            (xinn_id, "The Innovation", "XINN", 1, 2022, "Article", "10.1016/j.xinn.2022.1", "W100", {"2024": 10, "2025": 20, "2026": 5}),
            (xinn_id, "The Innovation", "XINN", 2, 2023, "Article", "10.1016/j.xinn.2023.1", "W101", {"2024": 10, "2025": 30, "2026": 8}),
            (xinn_id, "The Innovation", "XINN", 3, 2024, "Commentary", "10.1016/j.xinn.2024.1", "W102", {"2025": 12, "2026": 3}),
            # TIG launched 2023 -> 2024 window is early (window_complete=False), 2025 window is complete
            (tig_id, "The Innovation Geoscience", "TIG", 1, 2023, "Article", "10.1016/j.tig.2023.1", "W200", {"2024": 25, "2025": 15, "2026": 6}),
            (tig_id, "The Innovation Geoscience", "TIG", 2, 2024, "Review", "10.1016/j.tig.2024.1", "W201", {"2025": 15, "2026": 6}),
        ]
        for jid, jname, jcode, row_idx, yr, cat, doi, oid, cby in papers:
            conn.execute(
                """
                INSERT INTO publications (
                    journal_id, journal_name, journal_code, sheet_row, volume, issue,
                    issue_date, issue_year, issue_month, is_planned,
                    title_raw, title, category, macro_category, doi, doi_url, wechat_status
                ) VALUES (?, ?, ?, ?, 1, 1, ?, ?, 1, 0, ?, ?, ?, 'Original Research', ?, ?, 'promoted')
                """,
                (jid, jname, jcode, row_idx, f"{yr}-01-01", yr, f"Paper {doi}", f"Paper {doi}", cat, doi, f"https://doi.org/{doi}"),
            )
            conn.execute(
                """
                INSERT INTO publication_citations (
                    doi, openalex_id, cited_by_count, counts_by_year_json, matched
                ) VALUES (?, ?, ?, ?, 1)
                """,
                (doi, f"https://openalex.org/{oid}", sum(cby.values()), json.dumps(cby)),
            )

        # Fallback path before cache is populated: XINN has complete 2024 & 2025 -> change_pct set; TIG 2024 was early -> None
        fallback = get_estimated_impact_factors(conn)
        assert fallback["citation_scope"] == "all_openalex"
        xinn_fb = next(j for j in fallback["journals"] if j["short_code"] == "XINN")
        tig_fb = next(j for j in fallback["journals"] if j["short_code"] == "TIG")
        assert xinn_fb["change_pct"] is not None
        assert tig_fb["change_pct"] is None

    calls: list[tuple[tuple[str, ...], int]] = []

    def fake_core_batch(short_ids, citable_short_ids, year, **kwargs):
        calls.append((tuple(short_ids), year))
        c_all = len(short_ids) * 10 + (year - 2020)
        c_cit = len([s for s in short_ids if s in citable_short_ids]) * 9
        return c_all, c_cit, c_all

    with patch("backend.services.citations.sync._fetch_core_if_batch", side_effect=fake_core_batch):
        first_sync = sync_core_impact_factor_citations(db_path=db_path)
        assert first_sync["skipped_cached_pairs"] == 0
        # Second incremental sync skips completed historical years (year < full_year=2025)
        calls.clear()
        second_sync = sync_core_impact_factor_citations(db_path=db_path)
        assert second_sync["skipped_cached_pairs"] > 0
        assert all(yr >= 2025 for _, yr in calls)
        # Force refresh recomputes every historical year too
        calls.clear()
        forced_sync = sync_core_impact_factor_citations(db_path=db_path, force_all_years=True)
        assert forced_sync["skipped_cached_pairs"] == 0
        assert any(yr < 2025 for _, yr in calls)

        with get_connection(db_path) as conn:
            cached_if = get_estimated_impact_factors(conn)
            assert cached_if["citation_scope"] == "cwts_core"
            assert cached_if["core_synced_at"] is not None
            xinn_c = next(j for j in cached_if["journals"] if j["short_code"] == "XINN")
            tig_c = next(j for j in cached_if["journals"] if j["short_code"] == "TIG")
            y2025_xinn = next(y for y in xinn_c["years"] if y["year"] == 2025)
            assert y2025_xinn["citation_scope"] == "cwts_core"
            # XINN 2025 window: W101 (Article) + W102 (Commentary) => c_all=25, c_cit=9, n_citable=1
            assert y2025_xinn["citations"] == 25
            assert y2025_xinn["citations_to_citable"] == 9
            assert y2025_xinn["est_if"] == 25.0
            assert y2025_xinn["est_if_citable_only"] == 9.0
            assert xinn_c["change_pct"] is not None
            assert tig_c["change_pct"] is None

        # Safeguard: if a historical window's citable_items count changes (e.g. category edited), historical year auto-resyncs
        with get_connection(db_path) as conn:
            conn.execute("UPDATE publications SET category = 'Article' WHERE doi = '10.1016/j.xinn.2024.1'")
        calls.clear()
        auto_invalidated = sync_core_impact_factor_citations(db_path=db_path)
        assert any(yr in (2024, 2025) for _, yr in calls)
        assert auto_invalidated["updated_pairs"] >= 1

    # Regression: wiping & re-inserting journals (shifting AUTOINCREMENT id) keeps CWTS Core cache intact via journal_code
    with get_connection(db_path) as conn:
        from backend.services.publications.repository import clear_publication_data

        saved_pubs = [dict(r) for r in conn.execute("SELECT * FROM publications ORDER BY id").fetchall()]
        clear_publication_data(conn)
        new_xinn_id = conn.execute(
            "INSERT INTO journals (name, short_code, display_order, is_flagship, launch_year) VALUES ('The Innovation', 'XINN', 1, 1, 2020)"
        ).lastrowid
        new_tig_id = conn.execute(
            "INSERT INTO journals (name, short_code, display_order, is_flagship, launch_year) VALUES ('The Innovation Geoscience', 'TIG', 2, 0, 2023)"
        ).lastrowid
        assert new_xinn_id > 2
        for sp in saved_pubs:
            jid_new = new_xinn_id if sp["journal_code"] == "XINN" else new_tig_id
            conn.execute(
                """
                INSERT INTO publications (
                    journal_id, journal_name, journal_code, sheet_row, volume, issue,
                    issue_date, issue_year, issue_month, is_planned,
                    title_raw, title, category, macro_category, doi, doi_url, wechat_status
                ) VALUES (?, ?, ?, ?, 1, 1, ?, ?, 1, 0, ?, ?, ?, 'Original Research', ?, ?, 'promoted')
                """,
                (jid_new, sp["journal_name"], sp["journal_code"], sp["sheet_row"], sp["issue_date"], sp["issue_year"], sp["title"], sp["title"], sp["category"], sp["doi"], sp["doi_url"]),
            )
        after_reimport = get_estimated_impact_factors(conn)
        assert after_reimport["citation_scope"] == "cwts_core"

    # Regression: legacy journal_id-keyed cache migrates cleanly on init_db + specialty reviews count as citable
    leg_db = tmp_path / "legacy_core_if.db"
    with get_connection(leg_db) as conn:
        conn.executescript(
            """
            CREATE TABLE journals (
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, short_code TEXT NOT NULL,
                display_order INTEGER NOT NULL DEFAULT 0, is_flagship INTEGER NOT NULL DEFAULT 0, launch_year INTEGER
            );
            INSERT INTO journals (id, name, short_code, display_order, is_flagship, launch_year) VALUES (9, 'The Innovation Reviews', 'TIRV', 12, 0, 2025);
            CREATE TABLE impact_factor_core_cache (
                journal_id INTEGER NOT NULL, year INTEGER NOT NULL,
                cites_all INTEGER NOT NULL DEFAULT 0, cites_citable INTEGER NOT NULL DEFAULT 0,
                citing_works_scanned INTEGER NOT NULL DEFAULT 0, synced_at TEXT NOT NULL DEFAULT (datetime('now')),
                PRIMARY KEY (journal_id, year)
            );
            INSERT INTO impact_factor_core_cache (journal_id, year, cites_all, cites_citable) VALUES (9, 2026, 40, 40);
            """
        )
    init_db(leg_db)
    with get_connection(leg_db) as conn:
        tirv_row = conn.execute("SELECT journal_code, year, cites_all FROM impact_factor_core_cache").fetchone()
        assert dict(tirv_row) == {"journal_code": "TIRV", "year": 2026, "cites_all": 40}
        # Specialty review subtypes (Express Review / Roadmap) count as citable items
        for i, cat in enumerate(("Express Review", "Roadmap"), start=1):
            doi = f"10.59717/j.xinn-rev.2025.{i}"
            conn.execute(
                """
                INSERT INTO publications (
                    journal_id, journal_name, journal_code, sheet_row, volume, issue,
                    issue_date, issue_year, issue_month, is_planned,
                    title_raw, title, category, macro_category, doi, wechat_status
                ) VALUES (9, 'The Innovation Reviews', 'TIRV', ?, 1, 1, '2025-06-01', 2025, 6, 0, ?, ?, ?, 'Review & Synthesis', ?, 'promoted')
                """,
                (i, f"Rev {i}", f"Rev {i}", cat, doi),
            )
            conn.execute("INSERT INTO publication_citations (doi, matched, cited_by_count, counts_by_year_json) VALUES (?, 1, 20, '{\"2026\": 20}')", (doi,))
        tirv_if = get_estimated_impact_factors(conn, ("TIRV",))
        assert tirv_if["citation_scope"] == "cwts_core"
        assert tirv_if["journals"][0]["years"][0]["citable_items"] == 2
        assert tirv_if["journals"][0]["years"][0]["est_if"] == 20.0


def test_internal_topics_12m_momentum_preserves_full_history_under_date_filter(tmp_path: Path) -> None:
    """Narrowing month_from does not chop off prior-12m baseline and fabricate New Surge badges."""
    from datetime import date, timedelta

    from backend.services.citations.analytics import get_internal_hot_topics

    db_path = tmp_path / "int_topics_date_filter.db"
    init_db(db_path)
    today = date.today()
    cur_dt = (today - timedelta(days=45)).isoformat()
    prev_dt = (today - timedelta(days=420)).isoformat()

    with get_connection(db_path) as conn:
        jid = conn.execute(
            "INSERT INTO journals (name, short_code, display_order, is_flagship, launch_year) VALUES ('The Innovation', 'XINN', 1, 1, 2020)"
        ).lastrowid
        # 2 recent papers + 2 prior-12m papers => full-history growth = 0.0%, NOT New Surge
        samples = [
            (1, cur_dt, int(cur_dt[:4]), int(cur_dt[5:7]), "10.1016/j.xinn.cur.1"),
            (2, cur_dt, int(cur_dt[:4]), int(cur_dt[5:7]), "10.1016/j.xinn.cur.2"),
            (3, prev_dt, int(prev_dt[:4]), int(prev_dt[5:7]), "10.1016/j.xinn.prev.1"),
            (4, prev_dt, int(prev_dt[:4]), int(prev_dt[5:7]), "10.1016/j.xinn.prev.2"),
        ]
        for rnum, dt_s, yr, mo, doi in samples:
            conn.execute(
                """
                INSERT INTO publications (
                    journal_id, journal_name, journal_code, sheet_row, volume, issue,
                    issue_date, issue_year, issue_month, is_planned,
                    title_raw, title, category, macro_category, doi, wechat_status
                ) VALUES (?, 'The Innovation', 'XINN', ?, 1, 1, ?, ?, ?, 0, ?, ?, 'Article', 'Original Research', ?, 'promoted')
                """,
                (jid, rnum, dt_s, yr, mo, f"Paper {rnum}", f"Paper {rnum}", doi),
            )
            conn.execute(
                """
                INSERT INTO publication_citations (
                    doi, openalex_id, cited_by_count, counts_by_year_json,
                    topic_id, topic_name, field_name, matched
                ) VALUES (?, ?, 5, '{"2026": 5}', 'https://openalex.org/T_HIST', 'Stable Frontier', 'Chemistry', 1)
                """,
                (doi, f"https://openalex.org/W_H_{rnum}"),
            )

        narrowed = get_internal_hot_topics(conn, DashboardFilter(month_from=cur_dt[:7]))
        t_row = narrowed["topics"][0]
        assert t_row["papers"] == 2
        assert t_row["recent_12m_papers"] == 2
        assert t_row["prior_12m_papers"] == 2
        assert t_row["growth_pct"] == 0.0
        assert t_row["is_new_surge"] is False


def test_uncited_mature_none_and_global_ytd_year_in_top_cited(tmp_path: Path) -> None:
    """New journals (0 mature papers) return uncited_mature_pct=None, and searching older papers keeps catalog ytd_year."""
    db_path = tmp_path / "mature_none.db"
    init_db(db_path)

    with get_connection(db_path) as conn:
        jid = conn.execute(
            "INSERT INTO journals (name, short_code, display_order, is_flagship, launch_year) VALUES ('The Innovation Insights', 'TIIS', 15, 0, 2026)"
        ).lastrowid
        # 2026 immature paper (1 cite in 2026) + older 2022 paper (50 cites in 2024, 0 in 2026)
        conn.execute(
            """
            INSERT INTO publications (
                journal_id, journal_name, journal_code, sheet_row, volume, issue,
                issue_date, issue_year, issue_month, is_planned,
                title_raw, title, category, macro_category, doi, wechat_status
            ) VALUES (?, 'The Innovation Insights', 'TIIS', 1, 1, 1, '2026-06-01', 2026, 6, 0,
                      'New 2026 Paper', 'New 2026 Paper', 'Article', 'Original Research', '10.59717/j.tiis.2026.1', 'promoted')
            """,
            (jid,),
        )
        conn.execute(
            "INSERT INTO publication_citations (doi, openalex_id, cited_by_count, counts_by_year_json, matched) VALUES ('10.59717/j.tiis.2026.1', 'W_NEW', 1, '{\"2026\": 1}', 1)"
        )

        # TIIS overview alone has 0 mature papers => uncited_mature_pct is None
        ov_new = get_citation_overview(conn, DashboardFilter(journals=("TIIS",)))
        assert ov_new["kpis"]["mature_papers_count"] == 0
        assert ov_new["kpis"]["uncited_mature_pct"] is None

        # Add an older 2022 paper from another journal with 0 citations in 2026; searching it must still keep ytd_year=2026
        jid2 = conn.execute(
            "INSERT INTO journals (name, short_code, display_order, is_flagship, launch_year) VALUES ('The Innovation', 'XINN', 1, 1, 2020)"
        ).lastrowid
        conn.execute(
            """
            INSERT INTO publications (
                journal_id, journal_name, journal_code, sheet_row, volume, issue,
                issue_date, issue_year, issue_month, is_planned,
                title_raw, title, category, macro_category, doi, wechat_status
            ) VALUES (?, 'The Innovation', 'XINN', 1, 3, 1, '2022-01-01', 2022, 1, 0,
                      'Legacy Resistance Paper', 'Legacy Resistance Paper', 'Article', 'Original Research', '10.1016/j.xinn.2022.999', 'promoted')
            """,
            (jid2,),
        )
        conn.execute(
            "INSERT INTO publication_citations (doi, openalex_id, cited_by_count, counts_by_year_json, matched) VALUES ('10.1016/j.xinn.2022.999', 'W_OLD', 50, '{\"2024\": 50}', 1)"
        )
        top = get_top_cited_papers(conn, DashboardFilter(), q="Legacy Resistance")
        assert top["years"]["ytd_year"] == 2026
        assert top["items"][0]["cites_ytd_year"] == 0


def test_mature_uncited_counts_papers_by_age_not_calendar_year(tmp_path: Path) -> None:
    """On 2 Jan 2027 the old rule ("2026 or earlier") made every 2026 paper mature; the age rule needs 365 days."""
    from datetime import date

    from backend.services.citations import analytics as cit_analytics

    db_path = tmp_path / "mature_age.db"
    init_db(db_path)
    rows = [  # doi, issue_date, total cites, cites by year
        ("10.1016/j.xinn.age.1", "2025-06-01", 0, {}),  # 1.5 years old, uncited -> counted
        ("10.1016/j.xinn.age.2", "2025-12-31", 3, {"2026": 2, "2027": 1}),  # 1 year + 2 days, cited -> counted
        ("10.1016/j.xinn.age.3", "2026-12-20", 0, {}),  # 13 days old -> left out
        ("10.1016/j.xinn.age.4", "2026-06-01", 0, {}),  # 7 months old -> left out
    ]
    with get_connection(db_path) as conn:
        jid = conn.execute(
            "INSERT INTO journals (name, short_code, display_order, is_flagship, launch_year) VALUES ('The Innovation', 'XINN', 1, 1, 2020)"
        ).lastrowid
        for i, (doi, issued, cites, cby) in enumerate(rows, start=1):
            conn.execute(
                """
                INSERT INTO publications (
                    journal_id, journal_name, journal_code, sheet_row, volume, issue,
                    issue_date, issue_year, issue_month, is_planned,
                    title_raw, title, category, macro_category, doi, wechat_status
                ) VALUES (?, 'The Innovation', 'XINN', ?, 1, 1, ?, ?, ?, 0, ?, ?, 'Article', 'Original Research', ?, 'promoted')
                """,
                (jid, i, issued, int(issued[:4]), int(issued[5:7]), f"Age Paper {i}", f"Age Paper {i}", doi),
            )
            conn.execute(
                "INSERT INTO publication_citations (doi, openalex_id, cited_by_count, counts_by_year_json, matched) VALUES (?, ?, ?, ?, 1)",
                (doi, f"W_AGE{i}", cites, json.dumps(cby)),
            )
        real_cutoff = cit_analytics._mature_cutoff
        with patch.object(cit_analytics, "_mature_cutoff", lambda today=None: real_cutoff(date(2027, 1, 2))):
            ov = get_citation_overview(conn, DashboardFilter())

    assert ov["ref_years"]["full_year"] == 2026  # the year has rolled over
    k = ov["kpis"]
    assert (k["mature_papers_count"], k["uncited_mature_count"], k["uncited_mature_pct"]) == (2, 1, 50.0)
    assert ov["journals_scorecard"][0]["mature_count"] == 2
    assert ov["journals_scorecard"][0]["uncited_mature_pct"] == 50.0
