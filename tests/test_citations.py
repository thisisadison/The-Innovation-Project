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
from backend.services.citations.sync import _parse_openalex_work, start_citation_sync, sync_weekly_paper_citations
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
        assert drivers["wechat_effect"]["summary"]["promoted_count"] == 4
        assert drivers["wechat_effect"]["summary"]["non_promoted_count"] == 2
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
        patch("backend.services.citations.sync._fetch_weekly_citing_batch", return_value=({"https://openalex.org/W999": 3}, 3)),
    ):
        res = start_citation_sync(db_path=db_path, background=False)
        assert res["status"] == "completed"
        assert res["total_dois"] == 6
        assert res["matched_dois"] == 1

    with get_connection(db_path) as conn:
        row_7d = conn.execute(
            "SELECT cites_7d FROM weekly_paper_citations WHERE doi = '10.1016/j.xinn.2023.100001'"
        ).fetchone()
        assert row_7d is not None and row_7d["cites_7d"] == 3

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


def test_citation_snapshots_and_spikes_modes(tmp_path: Path) -> None:
    """Verify Day-1 baseline seeding + ytd_velocity fallback AND multi-snapshot exact deltas."""
    db_path = tmp_path / "spikes.db"
    _seed_sample_db(db_path)

    with get_connection(db_path) as conn:
        # Clear snapshots and insert a 2026 paper with 0 cites + 45 cites + 95 cites to test crossings
        conn.execute("DELETE FROM citation_snapshots")
        jid = conn.execute("SELECT id FROM journals LIMIT 1").fetchone()["id"]
        extra_pubs = [
            ("10.1016/j.xinn.2026.200001", 2026, "Article", 0, {"2026": 0}),
            ("10.1016/j.xinn.2026.200002", 2026, "Article", 45, {"2026": 45}),
            ("10.1016/j.xinn.2025.200003", 2025, "Review", 95, {"2025": 40, "2026": 55}),
        ]
        for idx, (doi, yr, cat, cites, cby) in enumerate(extra_pubs, start=20):
            conn.execute(
                """
                INSERT INTO publications (
                    journal_id, journal_name, journal_code, sheet_row, volume, issue,
                    issue_date, issue_year, issue_month, is_planned,
                    title_raw, title, category, macro_category, doi, doi_url, wechat_status
                ) VALUES (?, 'The Innovation', 'XINN', ?, 7, 1, ?, ?, 3, 0, ?, ?, ?, 'Original Research', ?, ?, 'promoted')
                """,
                (jid, idx, f"{yr}-03-01", yr, f"Spike Test {doi}", f"Spike Test {doi}", cat, doi, f"https://doi.org/{doi}"),
            )
            conn.execute(
                """
                INSERT INTO publication_citations (
                    doi, openalex_id, cited_by_count, counts_by_year_json, fwci,
                    countries_json, institutions_json, authors_json, is_international, is_multi_country, matched, synced_at
                ) VALUES (?, ?, ?, ?, 1.0, '["CN"]', '["CAS"]', '[]', 0, 0, 1, '2026-12-01 00:00:00')
                """,
                (doi, f"https://openalex.org/W{idx}", cites, json.dumps(cby)),
            )
        conn.execute("UPDATE publication_citations SET synced_at = '2026-12-01 00:00:00'")

    # init_db must seed Day-1 snapshot baseline from publication_citations
    init_db(db_path)

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    client = TestClient(app)

    st = client.get("/api/citations/status").json()
    assert st["cache"]["snapshot_count"] == 1
    assert st["cache"]["latest_snapshot_date"] == "2026-12-01"

    day1 = client.get("/api/citations/spikes").json()
    assert day1["mode"] == "ytd_velocity"
    assert day1["snapshots"]["count"] == 1
    assert day1["summary"]["top_velocity"] > 0

    # Record a second snapshot 7 days later (+2 on 0-cited, +10 on 45->55, +13 on 95->108)
    # PLUS a newly added DOI present ONLY in snapshot #2 (must NOT produce a fake +500 spike!)
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO publications (
                journal_id, journal_name, journal_code, sheet_row, volume, issue,
                issue_date, issue_year, issue_month, is_planned,
                title_raw, title, category, macro_category, doi, doi_url, wechat_status
            ) VALUES (
                (SELECT id FROM journals LIMIT 1), 'The Innovation', 'XINN', 99, 5, 1,
                '2024-01-01', 2024, 1, 0, 'Newly Backfilled Historical Paper',
                'Newly Backfilled Historical Paper', 'Article', 'Original Research',
                '10.1016/j.xinn.2024.999999', 'https://doi.org/10.1016/j.xinn.2024.999999', 'promoted'
            )
            """
        )
        conn.execute(
            """
            INSERT INTO publication_citations (
                doi, openalex_id, cited_by_count, counts_by_year_json, fwci,
                countries_json, institutions_json, authors_json, is_international, is_multi_country, matched, synced_at
            ) VALUES (
                '10.1016/j.xinn.2024.999999', 'https://openalex.org/W9999', 500, '{"2026": 200}', 5.0,
                '["CN"]', '["CAS"]', '[]', 0, 0, 1, '2026-12-08 00:00:00'
            )
            """
        )
        # Copy snapshot #1 DOIs to 2026-12-08 and apply gains on the 3 test papers + backfilled DOI
        conn.execute(
            """
            INSERT INTO citation_snapshots (snapshot_date, doi, cited_by_count)
            SELECT '2026-12-08', doi, cited_by_count FROM citation_snapshots WHERE snapshot_date = '2026-12-01'
            """
        )
        conn.execute(
            "UPDATE citation_snapshots SET cited_by_count = 2 WHERE snapshot_date = '2026-12-08' AND doi = '10.1016/j.xinn.2026.200001'"
        )
        conn.execute(
            "UPDATE citation_snapshots SET cited_by_count = 55 WHERE snapshot_date = '2026-12-08' AND doi = '10.1016/j.xinn.2026.200002'"
        )
        conn.execute(
            "UPDATE citation_snapshots SET cited_by_count = 108 WHERE snapshot_date = '2026-12-08' AND doi = '10.1016/j.xinn.2025.200003'"
        )
        conn.execute(
            "INSERT INTO citation_snapshots (snapshot_date, doi, cited_by_count) VALUES ('2026-12-08', '10.1016/j.xinn.2024.999999', 500)"
        )

    sp = client.get("/api/citations/spikes?window=7d").json()
    assert sp["mode"] == "snapshot_delta"
    assert sp["snapshots"]["count"] == 2
    assert sp["snapshots"]["baseline_date"] == "2026-12-01"
    assert sp["snapshots"]["latest_date"] == "2026-12-08"
    assert sp["snapshots"]["actual_days"] == 7
    assert sp["total"] == 3
    assert sp["summary"]["total_new_citations"] == 25  # 13 + 10 + 2
    assert sp["summary"]["milestones_crossed"] == 3
    assert sp["summary"]["top_mover_delta"] == 13

    by_doi = {item["doi"]: item for item in sp["items"]}
    assert "10.1016/j.xinn.2024.999999" not in by_doi
    assert by_doi["10.1016/j.xinn.2025.200003"]["delta"] == 13
    assert by_doi["10.1016/j.xinn.2025.200003"]["milestone"] == "crossed_100"
    assert by_doi["10.1016/j.xinn.2026.200002"]["delta"] == 10
    assert by_doi["10.1016/j.xinn.2026.200002"]["milestone"] == "crossed_50"
    assert by_doi["10.1016/j.xinn.2026.200001"]["delta"] == 2
    assert by_doi["10.1016/j.xinn.2026.200001"]["milestone"] == "first_cited"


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


def test_weekly_citing_works_strict_and_ytd_velocity_fix(tmp_path: Path) -> None:
    """Weekly Brief never falls back to /mo, uses exact 7d citing works, and fixes YTD prior-citation pace."""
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
        conn.execute(
            "INSERT INTO citation_snapshots (snapshot_date, doi, cited_by_count) VALUES ('2026-12-10', '10.1016/j.xinn.2025.101253', 2418)"
        )

        # 1. Strict weekly: uninitialized weekly_citation_meta returns empty list (no /mo proxy)
        uninit = get_weekly_rising_papers(conn, limit=8)
        assert uninit["mode"] == "uninitialized"
        assert uninit["items"] == []

        # 2. Day-1 YTD pace uses 2026-01-01 when paper already has prior-year citations
        spikes = get_citation_spikes(conn, DashboardFilter(), window="7d")
        assert spikes["mode"] == "ytd_velocity"
        assert spikes["items"][0]["cites_per_month"] < 155.0

    # 3. Sync exact 7d citing works (mocked) and verify API output
    with patch(
        "backend.services.citations.sync._fetch_weekly_citing_batch",
        return_value=({"https://openalex.org/W7120088840": 8}, 12),
    ):
        sync_res = sync_weekly_paper_citations(db_path=db_path, ref_date=date(2026, 12, 11))
    assert sync_res["period_start"] == "2026-12-05"
    assert sync_res["period_end"] == "2026-12-11"
    assert sync_res["cited_papers_count"] == 1
    assert sync_res["total_cites_7d"] == 8

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    client = TestClient(app)
    brief = client.get("/api/dashboard/weekly-brief?window=7d").json()
    assert brief["rising_window_meta"]["mode"] == "weekly_citing_works"
    assert brief["rising_window_meta"]["period_start"] == "2026-12-05"
    assert brief["rising_window_meta"]["period_end"] == "2026-12-11"
    assert len(brief["rising_papers"]) == 1
    assert brief["rising_papers"][0]["cites_7d"] == 8
    assert brief["rising_papers"][0]["cited_by_count"] == 2418
