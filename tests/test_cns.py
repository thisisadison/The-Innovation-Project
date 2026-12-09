"""Unit and API tests for isolated CNS (Cell, Nature, Science) benchmarks."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.deps import get_db_path
from backend.db.database import get_connection, init_db
from backend.main import create_app


def _seed_cns_db(db_path: Path) -> None:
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
                ("XINN", "The Innovation", "S4210236180", "2666-6758", 1, 1, 1200, 63000, 93, 635),
                ("CELL", "Cell", "S110447773", "0092-8674", 0, 2, 27000, 9700000, 1310, 22000),
                ("NATURE", "Nature", "S137773608", "0028-0836", 0, 3, 449000, 29500000, 1979, 117000),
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
                ("XINN", 2026, 1, 90, 5, 5.6, 1, 1.1, 45, 50.0, 90, 100.0),
                ("CELL", 2025, 0, 400, 320, 80.0, 200, 50.0, 220, 55.0, 380, 95.0),
                ("CELL", 2026, 1, 450, 10, 2.2, 2, 0.4, 250, 55.6, 400, 88.9),
                ("NATURE", 2025, 0, 1200, 960, 80.0, 760, 63.3, 780, 65.0, 1000, 83.3),
                ("NATURE", 2026, 1, 1300, 30, 2.3, 5, 0.4, 845, 65.0, 1050, 80.8),
            ],
        )
        conn.executemany(
            """
            INSERT INTO cns_topics (
                topic_id, topic_name, field_name, domain_name,
                cns_recent_count, cns_prev_count, growth_pct,
                cell_count, nature_count, science_count, xinn_count, opportunity_score
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                ("T1", "Single-cell transcriptomics", "Biochemistry", "Life Sciences", 160, 120, 33.3, 70, 65, 25, 0, 168.3),
                ("T2", "Perovskite Materials", "Materials Science", "Physical Sciences", 115, 74, 55.4, 0, 59, 56, 4, 37.9),
            ],
        )
        conn.execute(
            """
            INSERT INTO cns_top_papers (
                openalex_id, journal_code, journal_name, doi, doi_url, title,
                publication_date, publication_year, cited_by_count, cites_ytd,
                topic_name, field_name, countries_json, institutions_json, is_multi_country
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "https://openalex.org/W100",
                "NATURE",
                "Nature",
                "10.1038/s41586-025-00001-1",
                "https://doi.org/10.1038/s41586-025-00001-1",
                "DeepSeek-R1 reasoning benchmark",
                "2025-09-17",
                2025,
                20000,
                15000,
                "Large Language Models",
                "Computer Science",
                json.dumps(["CN", "US"]),
                json.dumps(["DeepSeek", "Tsinghua University"]),
                1,
            ),
        )


def test_cns_endpoints_and_isolation(tmp_path: Path) -> None:
    db_path = tmp_path / "cns_test.db"
    _seed_cns_db(db_path)

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    client = TestClient(app)

    st = client.get("/api/cns/status").json()
    assert st["has_data"] is True
    assert st["cache"]["journals_count"] == 3
    assert st["cache"]["topics_count"] == 2
    assert st["cache"]["top_papers_count"] == 1

    # Exact full-census pooled head-to-head comparison (zero sampling, zero IF/FWCI estimates)
    h2h = client.get("/api/cns/head-to-head?competitors=CELL,NATURE").json()
    assert h2h["mature_years"] == [2025]
    assert h2h["kpis"]["xinn_cited_50_pct"] == 40.0
    assert h2h["kpis"]["cns_cited_50_pct"] == 80.0
    assert h2h["kpis"]["xinn_cited_100_pct"] == 20.0
    assert h2h["kpis"]["cns_cited_100_pct"] == 60.0
    assert h2h["kpis"]["xinn_multi_country_pct"] == 47.9
    assert h2h["kpis"]["cns_multi_country_pct"] == 62.5
    assert h2h["kpis"]["xinn_oa_pct"] == 100.0
    assert h2h["kpis"]["cns_oa_pct"] == 84.5
    assert "xinn_if_ytd" not in h2h["kpis"]
    assert "xinn_fwci" not in h2h["kpis"]

    # Frontiers white-space filtering
    fr_all = client.get("/api/cns/frontiers").json()
    assert fr_all["summary"]["total_topics"] == 2
    assert fr_all["topics"][0]["signal"] == "high_opportunity"
    fr_ws = client.get("/api/cns/frontiers?only_whitespace=true").json()
    assert fr_ws["summary"]["total_topics"] == 1
    assert fr_ws["topics"][0]["topic_name"] == "Single-cell transcriptomics"

    # Top CNS papers search
    tp = client.get("/api/cns/top-papers?journal=NATURE&q=DeepSeek").json()
    assert tp["total"] == 1
    assert tp["items"][0]["cited_by_count"] == 20000
    assert "fwci" not in tp["items"][0]

    # Strict isolation: internal catalog tables remain completely untouched (0 internal publications)
    ov = client.get("/api/dashboard/overview").json()
    assert ov["kpis"]["total_publications"] == 0
