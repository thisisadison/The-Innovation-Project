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
                time_window, topic_id, topic_name, field_name, domain_name,
                cns_recent_count, cns_prev_count, growth_pct,
                cell_count, nature_count, science_count, xinn_count, opportunity_score
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                ("3y", "T1", "Single-cell transcriptomics", "Biochemistry", "Life Sciences", 160, 120, 33.3, 70, 65, 25, 0, 168.3),
                ("3y", "T2", "Perovskite Materials", "Materials Science", "Physical Sciences", 115, 74, 55.4, 0, 59, 56, 4, 37.9),
                ("12m", "T3", "AI Co-Scientist", "Computer Science", "Physical Sciences", 32, 12, 166.7, 2, 20, 10, 0, 57.0),
            ],
        )
        conn.executemany(
            """
            INSERT INTO cns_top_papers (
                time_window, openalex_id, journal_code, journal_name, doi, doi_url, title,
                publication_date, publication_year, cited_by_count, cites_ytd,
                topic_name, field_name, countries_json, institutions_json, is_multi_country
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    "3y",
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
                (
                    "6m",
                    "https://openalex.org/W200",
                    "SCIENCE",
                    "Science",
                    "10.1126/science.2026.00002",
                    "https://doi.org/10.1126/science.2026.00002",
                    "Fresh 2026 Quantum Sensor Breakthrough",
                    "2026-10-15",
                    2026,
                    48,
                    48,
                    "Quantum Sensors",
                    "Physics and Astronomy",
                    json.dumps(["US", "DE"]),
                    json.dumps(["MIT"]),
                    1,
                ),
                (
                    "3m",
                    "https://openalex.org/W200",
                    "SCIENCE",
                    "Science",
                    "10.1126/science.2026.00002",
                    "https://doi.org/10.1126/science.2026.00002",
                    "Fresh 2026 Quantum Sensor Breakthrough",
                    "2026-10-15",
                    2026,
                    48,
                    48,
                    "Quantum Sensors",
                    "Physics and Astronomy",
                    json.dumps(["US", "DE"]),
                    json.dumps(["MIT"]),
                    1,
                ),
            ],
        )
        conn.executemany(
            """
            INSERT INTO cns_window_meta (entity, time_window, period_start, period_end, prior_start, prior_end)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                ("topics", "12m", "2025-12-10", "2026-12-10", "2024-12-09", "2025-12-09"),
                ("topics", "3y", "2024-01-01", "2026-12-31", "2021-01-01", "2023-12-31"),
                ("papers", "6m", "2026-06-13", "2026-12-10", None, None),
                ("papers", "3m", "2026-09-11", "2026-12-10", None, None),
            ],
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
    assert st["cache"]["census_papers_count"] == 3540
    assert st["cache"]["topics_count"] == 3
    assert st["cache"]["top_papers_count"] == 2
    assert st["cache"]["has_recency_windows"] is True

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

    # Frontiers white-space filtering & recency window isolation (12m vs 3y)
    fr_all = client.get("/api/cns/frontiers?window=3y").json()
    assert fr_all["window"] == "3y"
    assert fr_all["summary"]["total_topics"] == 2
    assert fr_all["summary"]["whitespace_count"] + fr_all["summary"]["covered_count"] == 2
    assert fr_all["topics"][0]["signal"] == "gap"
    fr_ws = client.get("/api/cns/frontiers?window=3y&only_whitespace=true").json()
    assert fr_ws["summary"]["total_topics"] == 1
    assert fr_ws["topics"][0]["topic_name"] == "Single-cell transcriptomics"

    fr_12m = client.get("/api/cns/frontiers?window=12m").json()
    assert fr_12m["window"] == "12m"
    assert fr_12m["window_meta"]["period_start"] == "2025-12-10"
    assert fr_12m["summary"]["total_topics"] == 1
    assert fr_12m["topics"][0]["topic_name"] == "AI Co-Scientist"
    assert fr_12m["topics"][0]["signal"] == "gap"

    # Top CNS papers search & recency window isolation (3m / 6m / 3y)
    tp = client.get("/api/cns/top-papers?window=3y&journal=NATURE&q=DeepSeek").json()
    assert tp["total"] == 1
    assert tp["years"] == [2025]
    assert tp["items"][0]["cited_by_count"] == 20000
    assert "fwci" not in tp["items"][0]

    tp_6m = client.get("/api/cns/top-papers?window=6m").json()
    assert tp_6m["window"] == "6m"
    assert tp_6m["window_meta"]["period_start"] == "2026-06-13"
    assert tp_6m["total"] == 1
    assert tp_6m["years"] == [2026]
    assert tp_6m["items"][0]["title"] == "Fresh 2026 Quantum Sensor Breakthrough"

    tp_3m = client.get("/api/cns/top-papers?window=3m").json()
    assert tp_3m["total"] == 1
    assert tp_3m["items"][0]["openalex_id"] == "https://openalex.org/W200"

    # Strict isolation: internal catalog tables remain completely untouched (0 internal publications)
    ov = client.get("/api/dashboard/overview").json()
    assert ov["kpis"]["total_publications"] == 0


def test_cns_legacy_schema_migrates_to_3y_window(tmp_path: Path) -> None:
    """Legacy cns_topics / cns_top_papers tables without time_window migrate safely to '3y'."""
    db_path = tmp_path / "legacy_cns.db"
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE cns_topics (
                topic_id TEXT PRIMARY KEY,
                topic_name TEXT NOT NULL,
                field_name TEXT,
                domain_name TEXT,
                cns_recent_count INTEGER NOT NULL DEFAULT 0,
                cns_prev_count INTEGER NOT NULL DEFAULT 0,
                growth_pct REAL,
                cell_count INTEGER NOT NULL DEFAULT 0,
                nature_count INTEGER NOT NULL DEFAULT 0,
                science_count INTEGER NOT NULL DEFAULT 0,
                xinn_count INTEGER NOT NULL DEFAULT 0,
                opportunity_score REAL NOT NULL DEFAULT 0.0
            );
            CREATE TABLE cns_top_papers (
                openalex_id TEXT PRIMARY KEY,
                journal_code TEXT NOT NULL,
                journal_name TEXT NOT NULL,
                doi TEXT,
                doi_url TEXT,
                title TEXT NOT NULL,
                publication_date TEXT,
                publication_year INTEGER,
                cited_by_count INTEGER NOT NULL DEFAULT 0,
                cites_ytd INTEGER NOT NULL DEFAULT 0,
                topic_name TEXT,
                field_name TEXT,
                countries_json TEXT NOT NULL DEFAULT '[]',
                institutions_json TEXT NOT NULL DEFAULT '[]',
                is_multi_country INTEGER NOT NULL DEFAULT 0
            );
            INSERT INTO cns_topics (topic_id, topic_name, cns_recent_count) VALUES ('T_OLD', 'Legacy Topic', 90);
            INSERT INTO cns_top_papers (openalex_id, journal_code, journal_name, title, cited_by_count)
            VALUES ('W_OLD', 'NATURE', 'Nature', 'Legacy Top Paper', 5000);
            """
        )

    init_db(db_path)
    with get_connection(db_path) as conn:
        t_row = conn.execute("SELECT time_window, topic_id FROM cns_topics").fetchone()
        p_row = conn.execute("SELECT time_window, openalex_id FROM cns_top_papers").fetchone()
        assert dict(t_row) == {"time_window": "3y", "topic_id": "T_OLD"}
        assert dict(p_row) == {"time_window": "3y", "openalex_id": "W_OLD"}


def test_global_hot_topics_share_momentum_and_15_journal_match(tmp_path: Path) -> None:
    """Verify share-adjusted global momentum AND live cross-matching against all 15 Innovation journals."""
    db_path = tmp_path / "global_topics.db"
    init_db(db_path)

    with get_connection(db_path) as conn:
        j1 = conn.execute(
            "INSERT INTO journals (name, short_code, display_order, is_flagship) VALUES ('The Innovation', 'XINN', 1, 1)"
        ).lastrowid
        j2 = conn.execute(
            "INSERT INTO journals (name, short_code, display_order, is_flagship) VALUES ('The Innovation Medicine', 'TIM', 2, 0)"
        ).lastrowid

        # 2 sister/flagship papers cover T_COV (1-2 papers -> 'early_coverage')
        # 0 papers cover T_GAP (0 papers -> 'gap')
        for idx, (jid, jcode, jname, doi) in enumerate(
            [
                (j1, "XINN", "The Innovation", "10.1016/j.xinn.2026.1"),
                (j2, "TIM", "The Innovation Medicine", "10.1016/j.tim.2026.2"),
            ],
            start=1,
        ):
            conn.execute(
                """
                INSERT INTO publications (
                    journal_id, journal_name, journal_code, sheet_row, volume, issue,
                    issue_date, issue_year, issue_month, is_planned, title_raw, title, category, macro_category, doi, wechat_status
                ) VALUES (?, ?, ?, ?, 1, 1, '2026-10-01', 2026, 10, 0, ?, ?, 'Article', 'Original Research', ?, 'promoted')
                """,
                (jid, jname, jcode, idx, f"Paper {idx}", f"Paper {idx}", doi),
            )
            conn.execute(
                """
                INSERT INTO publication_citations (
                    doi, cited_by_count, topic_id, topic_name, field_name, matched
                ) VALUES (?, 10, 'https://openalex.org/T_COV', 'Covered Horizon', 'Medicine', 1)
                """,
                (doi,),
            )

        conn.executemany(
            """
            INSERT INTO global_hot_topics (
                time_window, topic_id, topic_name, field_name, domain_name,
                recent_count, prev_count, total_recent_global, total_prev_global,
                recent_share_pct, share_momentum_pct
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                ("6m", "https://openalex.org/T_GAP", "Quantum Bio-Sensing", "Physics", "Physical Sciences", 400, 200, 100000, 100000, 0.4, 100.0),
                ("6m", "https://openalex.org/T_COV", "Covered Horizon", "Medicine", "Health Sciences", 900, 750, 100000, 100000, 0.9, 20.0),
            ],
        )
        conn.execute(
            """
            INSERT INTO cns_window_meta (entity, time_window, period_start, period_end, prior_start, prior_end)
            VALUES ('global_topics', '6m', '2026-06-13', '2026-12-10', '2025-12-14', '2026-06-12')
            """
        )

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    client = TestClient(app)

    mom = client.get("/api/cns/global-topics?window=6m&sort_by=momentum").json()
    assert mom["window"] == "6m"
    assert mom["innovation_topics_synced"] is True
    assert mom["summary"]["total_topics"] == 2
    assert mom["summary"]["gap_count"] == 1
    assert mom["summary"]["covered_count"] == 1
    assert mom["summary"]["gap_count"] + mom["summary"]["covered_count"] == mom["summary"]["total_topics"]
    assert mom["summary"]["fastest_topic"] == "Quantum Bio-Sensing"
    assert mom["topics"][0]["topic_name"] == "Quantum Bio-Sensing"
    assert mom["topics"][0]["innovation_papers"] == 0
    assert mom["topics"][0]["signal"] == "gap"

    cov_row = next(r for r in mom["topics"] if r["topic_name"] == "Covered Horizon")
    assert cov_row["innovation_papers"] == 2
    assert cov_row["innovation_journals"] == ["TIM", "XINN"]
    assert cov_row["signal"] == "early_coverage"

    vol = client.get("/api/cns/global-topics?window=6m&sort_by=volume").json()
    assert vol["topics"][0]["topic_name"] == "Covered Horizon"


def test_cns_auto_sync_should_run_rules(tmp_path: Path) -> None:
    """Verify scheduled interval, failure backoff, zero-interval disable, and /api/cns/status reporting."""
    from backend.services.cns.sync import _should_run_cns_sync

    db_path = tmp_path / "cns_sched.db"
    init_db(db_path)

    # Fresh DB with no prior runs -> should run (unless disabled via interval <= 0)
    assert _should_run_cns_sync(db_path, 24.0) is True
    assert _should_run_cns_sync(db_path, 0.0) is False

    # Recent completed run (2 hours ago) suppresses another run within 24h window
    with get_connection(db_path) as conn:
        run_id = conn.execute(
            """
            INSERT INTO cns_sync_runs (status, step_label, progress_pct, finished_at)
            VALUES ('completed', 'Synced', 100, datetime('now', '-2 hours'))
            """
        ).lastrowid
    assert _should_run_cns_sync(db_path, 24.0) is False

    # Older completed run (25 hours ago) allows refresh
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE cns_sync_runs SET finished_at = datetime('now', '-25 hours') WHERE id = ?",
            (run_id,),
        )
    assert _should_run_cns_sync(db_path, 24.0) is True

    # Failed run within 1 hour enforces 1-hour backoff
    with get_connection(db_path) as conn:
        fail_id = conn.execute(
            """
            INSERT INTO cns_sync_runs (status, error_message, finished_at)
            VALUES ('failed', 'Network offline', datetime('now', '-10 minutes'))
            """
        ).lastrowid
    assert _should_run_cns_sync(db_path, 24.0) is False

    # Once past the 1-hour failure backoff, retry is allowed again
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE cns_sync_runs SET finished_at = datetime('now', '-2 hours') WHERE id = ?",
            (fail_id,),
        )
    assert _should_run_cns_sync(db_path, 24.0) is True

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    client = TestClient(app)
    status = client.get("/api/cns/status").json()
    assert status["auto_sync"]["enabled"] is True
    assert status["auto_sync"]["interval_hours"] == 24.0


def test_cns_monthly_trends_and_complete_months(tmp_path: Path) -> None:
    """Verify _last_complete_months omits the current partial month and trend_lines return for global & CNS."""
    from datetime import date
    from backend.services.cns.sync import _last_complete_months

    months = _last_complete_months(date(2026, 12, 11), 12)
    assert len(months) == 12
    assert months[0] == ("2025-12", "2025-12-01", "2025-12-31")
    assert months[-1] == ("2026-11", "2026-11-01", "2026-11-30")
    assert all(ym != "2026-12" for ym, _, _ in months)

    db_path = tmp_path / "monthly_trends.db"
    _seed_cns_db(db_path)
    with get_connection(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO global_hot_topics (
                time_window, topic_id, topic_name, field_name, domain_name,
                recent_count, prev_count, total_recent_global, total_prev_global,
                recent_share_pct, share_momentum_pct
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                ("6m", "T1", "Single-cell transcriptomics", "Biochemistry", "Life Sciences", 400, 200, 100000, 100000, 0.4, 100.0),
            ],
        )
        conn.executemany(
            """
            INSERT INTO topic_monthly_trends (
                scope, topic_id, topic_name, field_name, month, paper_count, total_scope_papers, share_pct
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                ("global", "T1", "Single-cell transcriptomics", "Biochemistry", "2026-10", 60, 10000, 0.6),
                ("global", "T1", "Single-cell transcriptomics", "Biochemistry", "2026-11", 80, 10000, 0.8),
                ("cns", "T1", "Single-cell transcriptomics", "Biochemistry", "2026-10", 12, 0, 0.0),
                ("cns", "T1", "Single-cell transcriptomics", "Biochemistry", "2026-11", 15, 0, 0.0),
            ],
        )

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    client = TestClient(app)

    gl = client.get("/api/cns/global-topics?window=6m").json()
    assert gl["trend_lines"]["months"] == ["2026-10", "2026-11"]
    assert gl["trend_lines"]["series"][0]["shares"] == [0.6, 0.8]

    fr = client.get("/api/cns/frontiers?window=3y").json()
    assert fr["trend_lines"]["months"] == ["2026-10", "2026-11"]
    assert fr["trend_lines"]["series"][0]["counts"] == [12, 15]


def test_cns_7d_weekly_windows_and_ordering(tmp_path: Path) -> None:
    """Verify 7d window support on global hot topics and newest-first ordering on 7d CNS papers."""
    db_path = tmp_path / "weekly_7d.db"
    _seed_cns_db(db_path)
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO global_hot_topics (
                time_window, topic_id, topic_name, field_name, domain_name,
                recent_count, prev_count, total_recent_global, total_prev_global,
                recent_share_pct, share_momentum_pct
            ) VALUES ('7d', 'T_7D', 'Weekly Fusion Breakthroughs', 'Physics', 'Physical Sciences', 85, 40, 44000, 44000, 0.193, 112.5)
            """
        )
        conn.executemany(
            """
            INSERT INTO cns_top_papers (
                time_window, openalex_id, journal_code, journal_name, doi, doi_url, title,
                publication_date, publication_year, cited_by_count, cites_ytd,
                topic_name, field_name, countries_json, institutions_json, is_multi_country
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                ("7d", "W_OLDER_HI", "NATURE", "Nature", "10.1038/1", "https://doi.org/10.1038/1", "Dec 5 Higher Cited", "2026-12-05", 2026, 4, 4, "AI", "CS", "[]", "[]", 0),
                ("7d", "W_NEWER_LO", "CELL", "Cell", "10.1016/2", "https://doi.org/10.1016/2", "Dec 10 Brand New", "2026-12-10", 2026, 0, 0, "Genomics", "Biology", "[]", "[]", 0),
            ],
        )

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    client = TestClient(app)

    gl7 = client.get("/api/cns/global-topics?window=7d").json()
    assert gl7["window"] == "7d"
    assert gl7["topics"][0]["topic_name"] == "Weekly Fusion Breakthroughs"

    p7 = client.get("/api/cns/top-papers?window=7d").json()
    assert p7["window"] == "7d"
    assert [r["title"] for r in p7["items"]] == ["Dec 10 Brand New", "Dec 5 Higher Cited"]


def test_preprint_radar_30d_global_and_cns_3m_6m_windows(tmp_path: Path) -> None:
    """Verify buffered 30d global / 14d-30d preprint window specs, CNS 3m growth suppression, and preprint API."""
    from datetime import date
    from backend.services.cns.sync import (
        _build_frontier_window_specs,
        _build_global_topic_window_specs,
        _build_preprint_window_specs,
    )

    ref = date(2026, 12, 16)
    g_specs = _build_global_topic_window_specs(ref)
    # Global 30d buffers 7 days behind today to avoid Crossref indexing lag
    assert g_specs["30d"]["period_end"] == "2026-12-09"
    assert g_specs["30d"]["period_start"] == "2026-11-10"
    assert g_specs["30d"]["prior_end"] == "2026-11-09"

    p_specs = _build_preprint_window_specs(ref)
    # Preprint windows buffer 4 days behind today
    assert p_specs["14d"]["period_end"] == "2026-12-12"
    assert p_specs["14d"]["period_start"] == "2026-11-29"
    assert p_specs["30d"]["period_end"] == "2026-12-12"
    assert p_specs["30d"]["period_start"] == "2026-11-13"

    f_specs = _build_frontier_window_specs(ref)
    assert {"3m", "6m", "12m", "3y"}.issubset(set(f_specs.keys()))

    db_path = tmp_path / "recency_layers.db"
    _seed_cns_db(db_path)
    with get_connection(db_path) as conn:
        jid_flag = conn.execute("INSERT INTO journals (name, short_code, display_order) VALUES ('The Innovation', 'XINN', 1)").lastrowid
        conn.execute(
            """
            INSERT INTO publications (
                journal_id, journal_name, journal_code, sheet_row, volume, issue,
                issue_date, issue_year, issue_month, is_planned,
                title_raw, title, category, macro_category, doi, wechat_status
            ) VALUES (?, 'The Innovation', 'XINN', 1, 7, 1, '2026-11-01', 2026, 11, 0,
                      'Covered Preprint Topic', 'Covered Preprint Topic', 'Article', 'Original Research', '10.1016/j.xinn.2026.5', 'pending')
            """,
            (jid_flag,),
        )
        conn.execute(
            "INSERT INTO publication_citations (doi, openalex_id, cited_by_count, topic_id, topic_name, matched) VALUES ('10.1016/j.xinn.2026.5', 'W5', 3, 'https://openalex.org/T_COV', 'Covered Bio Topic', 1)"
        )
        # Seed CNS 3m (should suppress growth_pct even if DB row has a value) & 6m
        conn.executemany(
            """
            INSERT INTO cns_topics (
                time_window, topic_id, topic_name, field_name, domain_name,
                cns_recent_count, cns_prev_count, growth_pct,
                cell_count, nature_count, science_count, xinn_count, opportunity_score
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                ("3m", "T_3M", "Small Sample Topic", "Physics", "Physical Sciences", 8, 5, 60.0, 2, 4, 2, 0, 8.0),
                ("6m", "T_6M", "Mid Window Topic", "Physics", "Physical Sciences", 20, 12, 66.7, 5, 10, 5, 0, 36.7),
            ],
        )
        # Seed Preprint hot topics (ALL + BIORXIV server_scope)
        conn.executemany(
            """
            INSERT INTO preprint_hot_topics (
                time_window, server_scope, topic_id, topic_name, field_name, domain_name,
                recent_count, prev_count, total_recent_preprints, total_prev_preprints,
                recent_share_pct, share_momentum_pct,
                arxiv_count, biorxiv_count, medrxiv_count, chemrxiv_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                ("30d", "ALL", "https://openalex.org/T_AI", "World Models in Robotics", "Computer Science", "Physical Sciences", 420, 180, 40000, 38000, 1.05, 121.6, 410, 5, 2, 3),
                ("30d", "ALL", "https://openalex.org/T_COV", "Covered Bio Topic", "Biochemistry", "Life Sciences", 300, 220, 40000, 38000, 0.75, 29.5, 10, 240, 45, 5),
                ("30d", "BIORXIV", "https://openalex.org/T_COV", "Covered Bio Topic", "Biochemistry", "Life Sciences", 240, 140, 5200, 5100, 4.615, 68.1, 10, 240, 45, 5),
                ("14d", "ALL", "https://openalex.org/T_AI", "World Models in Robotics", "Computer Science", "Physical Sciences", 220, 100, 20000, 19000, 1.10, 109.0, 215, 2, 1, 2),
            ],
        )
        conn.execute(
            """
            INSERT INTO global_hot_topics (
                time_window, topic_id, topic_name, field_name, domain_name,
                recent_count, prev_count, total_recent_global, total_prev_global,
                recent_share_pct, share_momentum_pct
            ) VALUES ('30d', 'T_G30', '30d Solid-State Electrolytes', 'Materials Science', 'Physical Sciences', 610, 410, 310000, 305000, 0.197, 46.4)
            """
        )

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    client = TestClient(app)

    c3 = client.get("/api/cns/frontiers?window=3m").json()
    assert c3["window"] == "3m"
    assert c3["topics"][0]["growth_pct"] is None
    assert c3["summary"]["fastest_growth_pct"] is None

    c6 = client.get("/api/cns/frontiers?window=6m").json()
    assert c6["window"] == "6m"
    assert c6["topics"][0]["growth_pct"] == 66.7

    g30 = client.get("/api/cns/global-topics?window=30d").json()
    assert g30["window"] == "30d"
    assert g30["topics"][0]["topic_name"] == "30d Solid-State Electrolytes"

    pr_all = client.get("/api/cns/preprint-topics?window=30d").json()
    assert pr_all["window"] == "30d"
    assert pr_all["effective_sort"] == "momentum"
    assert pr_all["summary"]["gap_count"] == 1
    assert pr_all["summary"]["covered_count"] == 1
    assert pr_all["summary"]["gap_count"] + pr_all["summary"]["covered_count"] == pr_all["summary"]["total_topics"]
    assert pr_all["topics"][0]["topic_name"] == "World Models in Robotics"
    assert pr_all["topics"][0]["signal"] == "gap"
    assert pr_all["topics"][1]["innovation_papers"] == 1
    assert pr_all["topics"][1]["signal"] == "early_coverage"

    # Single-server filter uses its own per-server scope & exact per-server momentum
    pr_bio = client.get("/api/cns/preprint-topics?window=30d&server=BIORXIV").json()
    assert pr_bio["server"] == "BIORXIV"
    assert pr_bio["effective_sort"] == "momentum"
    assert pr_bio["topics"][0]["topic_name"] == "Covered Bio Topic"
    assert pr_bio["topics"][0]["active_preprint_count"] == 240
    assert pr_bio["topics"][0]["share_momentum_pct"] == 68.1

    pr14 = client.get("/api/cns/preprint-topics?window=14d").json()
    assert pr14["window"] == "14d"
    assert pr14["topics"][0]["active_preprint_count"] == 220

    # Verify legacy preprint_hot_topics without server_scope migrates cleanly on init_db
    leg_db = tmp_path / "legacy_preprint.db"
    with get_connection(leg_db) as conn:
        conn.execute(
            """
            CREATE TABLE preprint_hot_topics (
                time_window TEXT NOT NULL,
                topic_id TEXT NOT NULL,
                topic_name TEXT NOT NULL,
                PRIMARY KEY (time_window, topic_id)
            )
            """
        )
    init_db(leg_db)
    with get_connection(leg_db) as conn:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(preprint_hot_topics)").fetchall()}
        assert "server_scope" in cols


def test_balanced_recent_cns_papers_and_30d_spec(tmp_path: Path) -> None:
    """_build_paper_window_specs includes 30d and get_balanced_recent_cns_papers balances Cell/Nature/Science."""
    from datetime import date

    from backend.services.cns.analytics import get_balanced_recent_cns_papers
    from backend.services.cns.sync import _build_paper_window_specs

    specs = _build_paper_window_specs(date(2026, 12, 16))
    assert "30d" in specs
    assert specs["30d"]["period_start"] == "2026-11-17"
    assert specs["30d"]["period_end"] == "2026-12-16"

    db_path = tmp_path / "balanced_cns.db"
    init_db(db_path)

    with get_connection(db_path) as conn:
        # No 7d fallback any more (7d is not synced): an empty 30d stays empty and stays labelled 30d
        conn.execute(
            """
            INSERT INTO cns_top_papers (
                time_window, openalex_id, journal_code, journal_name, title,
                publication_date, publication_year, cited_by_count, field_name
            ) VALUES ('7d', 'W_7D_SCI', 'SCIENCE', 'Science', 'Old 7d Science Paper',
                      '2026-12-10', 2026, 1, 'Materials Science')
            """
        )
        fb = get_balanced_recent_cns_papers(conn, window="30d", per_journal=4, limit=12)
        assert fb["window"] == "30d"
        assert fb["items"] == []

        # Populate 6 papers per journal in 30d
        rows = []
        for idx in range(6):
            rows.append((
                "30d", f"W_CELL_{idx}", "CELL", "Cell", f"Cell Paper {idx}",
                f"2026-12-{10 - idx:02d}", 2026, idx, "Biochemistry, Genetics and Molecular Biology"
            ))
            rows.append((
                "30d", f"W_NAT_{idx}", "NATURE", "Nature", f"Nature Paper {idx}",
                f"2026-12-{12 - idx:02d}", 2026, idx + 1, "Neuroscience"
            ))
            rows.append((
                "30d", f"W_SCI_{idx}", "SCIENCE", "Science", f"Science Paper {idx}",
                f"2026-12-{15 - idx:02d}", 2026, idx + 2, "Physics and Astronomy"
            ))
        conn.executemany(
            """
            INSERT INTO cns_top_papers (
                time_window, openalex_id, journal_code, journal_name, title,
                publication_date, publication_year, cited_by_count, field_name
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        bal = get_balanced_recent_cns_papers(conn, window="30d", per_journal=4, limit=12)
        assert bal["window"] == "30d"
        assert bal["total"] == 18
        assert len(bal["items"]) == 12
        counts_by_j = {}
        for item in bal["items"]:
            counts_by_j[item["journal_code"]] = counts_by_j.get(item["journal_code"], 0) + 1
        assert counts_by_j == {"CELL": 4, "NATURE": 4, "SCIENCE": 4}
        dates = [it["publication_date"] for it in bal["items"]]
        assert dates == sorted(dates, reverse=True)


def test_cns_single_journal_filter_and_no_unrelated_trend_fallback(tmp_path: Path) -> None:
    """_get_topic_trend_lines returns empty series when no cached topic matches field, and CELL filter drops empty fields."""
    from backend.services.cns.analytics import get_cns_frontiers, get_global_hot_topics

    db_path = tmp_path / "cns_filter_audit.db"
    init_db(db_path)

    with get_connection(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO cns_topics (
                time_window, topic_id, topic_name, field_name, domain_name,
                cns_recent_count, cns_prev_count, growth_pct,
                cell_count, nature_count, science_count, xinn_count, opportunity_score
            ) VALUES ('12m', ?, ?, ?, 'Life Sciences', ?, 10, 50.0, ?, ?, ?, 0, 10.0)
            """,
            [
                ("https://openalex.org/T_CELL", "Cell Biology Topic", "Biochemistry", 20, 12, 5, 3),
                ("https://openalex.org/T_NAT_ONLY", "Earth Crust Dynamics", "Earth and Planetary Sciences", 15, 0, 10, 5),
            ],
        )
        conn.executemany(
            """
            INSERT INTO global_hot_topics (
                time_window, topic_id, topic_name, field_name, domain_name,
                recent_count, prev_count, total_recent_global, total_prev_global,
                recent_share_pct, share_momentum_pct
            ) VALUES ('6m', ?, ?, ?, 'Physical Sciences', 300, 200, 100000, 100000, 0.3, 50.0)
            """,
            [
                ("https://openalex.org/T_CHEM", "Catalysis Frontier", "Chemistry"),
                ("https://openalex.org/T_CS", "Neural Compression", "Computer Science"),
            ],
        )
        # Only CS topic has cached trend lines; Chemistry does NOT
        conn.execute(
            """
            INSERT INTO topic_monthly_trends (scope, topic_id, topic_name, field_name, month, paper_count, total_scope_papers, share_pct)
            VALUES ('global', 'https://openalex.org/T_CS', 'Neural Compression', 'Computer Science', '2026-11', 60, 100000, 0.06)
            """
        )
        conn.execute(
            """
            INSERT INTO topic_monthly_trends (scope, topic_id, topic_name, field_name, month, paper_count, total_scope_papers, share_pct)
            VALUES ('cns', 'https://openalex.org/T_CELL', 'Cell Biology Topic', 'Biochemistry', '2026-11', 5, 200, 2.5)
            """
        )

        cell_fr = get_cns_frontiers(conn, window="12m", journal="CELL")
        assert cell_fr["journal"] == "CELL"
        assert cell_fr["fields"] == ["Biochemistry"]
        assert len(cell_fr["topics"]) == 1
        assert cell_fr["topics"][0]["growth_pct"] is None
        assert cell_fr["trend_lines"]["series"] == []

        chem_gl = get_global_hot_topics(conn, window="6m", field="Chemistry")
        assert len(chem_gl["topics"]) == 1
        assert chem_gl["trend_lines"]["series"] == []





def test_sync_no_longer_builds_unused_7d_windows() -> None:
    """Global topics and CNS papers have no 7d window: nothing shows it, and a week of CNS papers has no Cell."""
    from datetime import date

    from backend.services.cns.sync import _build_global_topic_window_specs, _build_paper_window_specs

    ref = date(2026, 12, 21)
    assert set(_build_global_topic_window_specs(ref)) == {"30d", "3m", "6m", "12m"}
    assert set(_build_paper_window_specs(ref)) == {"30d", "3m", "6m", "12m", "3y"}


def test_topic_authors_reports_lookback_months(tmp_path: Path) -> None:
    """The Author Finder reply says how far back it looked: 12 months for preprints, 24 for Global and CNS."""
    from backend.services.cns.authors import get_topic_authors

    db_path = tmp_path / "authors.db"
    init_db(db_path)
    payload = json.dumps({"works_scanned": 50, "authors": []})
    with get_connection(db_path) as conn:
        for scope in ("preprints", "global", "cns"):
            conn.execute(
                """
                INSERT INTO topic_author_cache (scope, topic_id, topic_name, field_name, payload_json, fetched_at)
                VALUES (?, 'https://openalex.org/T10001', 'Test Topic', 'Physics', ?, datetime('now'))
                """,
                (scope, payload),
            )
        months = {
            scope: get_topic_authors(conn, topic_id="T10001", scope=scope)["lookback_months"]
            for scope in ("preprints", "global", "cns")
        }
    assert months == {"preprints": 12, "global": 24, "cns": 24}
