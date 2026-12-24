"""SQLite tables and repository helpers for isolated CNS (Cell, Nature, Science) exact census benchmarks."""

from __future__ import annotations

import sqlite3
from typing import Any


def init_cns_tables(conn: sqlite3.Connection) -> None:
    """Create isolated CNS benchmark tables (100% exact OpenAlex census counts, zero sampling/IF estimates)."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS cns_journals (
            code TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            openalex_source_id TEXT NOT NULL,
            issn_l TEXT,
            is_innovation INTEGER NOT NULL DEFAULT 0,
            display_order INTEGER NOT NULL DEFAULT 0,
            total_works INTEGER NOT NULL DEFAULT 0,
            total_citations INTEGER NOT NULL DEFAULT 0,
            h_index INTEGER NOT NULL DEFAULT 0,
            i10_index INTEGER NOT NULL DEFAULT 0,
            synced_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS cns_annual_metrics (
            journal_code TEXT NOT NULL REFERENCES cns_journals(code) ON DELETE CASCADE,
            year INTEGER NOT NULL,
            is_ytd INTEGER NOT NULL DEFAULT 0,
            peer_reviewed_count INTEGER NOT NULL DEFAULT 0,
            multi_country_count INTEGER NOT NULL DEFAULT 0,
            multi_country_pct REAL NOT NULL DEFAULT 0.0,
            oa_count INTEGER NOT NULL DEFAULT 0,
            oa_pct REAL NOT NULL DEFAULT 0.0,
            cited_50_count INTEGER NOT NULL DEFAULT 0,
            cited_50_pct REAL NOT NULL DEFAULT 0.0,
            cited_100_count INTEGER NOT NULL DEFAULT 0,
            cited_100_pct REAL NOT NULL DEFAULT 0.0,
            PRIMARY KEY (journal_code, year)
        );

        CREATE TABLE IF NOT EXISTS cns_topics (
            time_window TEXT NOT NULL DEFAULT '3y',
            topic_id TEXT NOT NULL,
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
            opportunity_score REAL NOT NULL DEFAULT 0.0,
            PRIMARY KEY (time_window, topic_id)
        );

        CREATE TABLE IF NOT EXISTS cns_top_papers (
            time_window TEXT NOT NULL DEFAULT '3y',
            openalex_id TEXT NOT NULL,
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
            is_multi_country INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (time_window, openalex_id)
        );

        CREATE TABLE IF NOT EXISTS cns_window_meta (
            entity TEXT NOT NULL,
            time_window TEXT NOT NULL,
            period_start TEXT,
            period_end TEXT,
            prior_start TEXT,
            prior_end TEXT,
            PRIMARY KEY (entity, time_window)
        );

        CREATE TABLE IF NOT EXISTS cns_sync_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            status TEXT NOT NULL,
            step_label TEXT,
            progress_pct INTEGER NOT NULL DEFAULT 0,
            error_message TEXT,
            started_at TEXT NOT NULL DEFAULT (datetime('now')),
            finished_at TEXT
        );
        """
    )

    # Lightweight schema migration if upgrading from earlier sampled schema
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(cns_annual_metrics)").fetchall()}
    if "cited_50_count" not in cols:
        conn.executescript(
            """
            DROP TABLE IF EXISTS cns_annual_metrics;
            CREATE TABLE cns_annual_metrics (
                journal_code TEXT NOT NULL REFERENCES cns_journals(code) ON DELETE CASCADE,
                year INTEGER NOT NULL,
                is_ytd INTEGER NOT NULL DEFAULT 0,
                peer_reviewed_count INTEGER NOT NULL DEFAULT 0,
                multi_country_count INTEGER NOT NULL DEFAULT 0,
                multi_country_pct REAL NOT NULL DEFAULT 0.0,
                oa_count INTEGER NOT NULL DEFAULT 0,
                oa_pct REAL NOT NULL DEFAULT 0.0,
                cited_50_count INTEGER NOT NULL DEFAULT 0,
                cited_50_pct REAL NOT NULL DEFAULT 0.0,
                cited_100_count INTEGER NOT NULL DEFAULT 0,
                cited_100_pct REAL NOT NULL DEFAULT 0.0,
                PRIMARY KEY (journal_code, year)
            );
            """
        )

    # Idempotent migration adding time_window composite PKs to cns_topics & cns_top_papers
    topic_cols = {r["name"] for r in conn.execute("PRAGMA table_info(cns_topics)").fetchall()}
    if "time_window" not in topic_cols:
        conn.executescript(
            """
            ALTER TABLE cns_topics RENAME TO _cns_topics_legacy;
            CREATE TABLE cns_topics (
                time_window TEXT NOT NULL DEFAULT '3y',
                topic_id TEXT NOT NULL,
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
                opportunity_score REAL NOT NULL DEFAULT 0.0,
                PRIMARY KEY (time_window, topic_id)
            );
            INSERT INTO cns_topics (
                time_window, topic_id, topic_name, field_name, domain_name,
                cns_recent_count, cns_prev_count, growth_pct,
                cell_count, nature_count, science_count, xinn_count, opportunity_score
            )
            SELECT
                '3y', topic_id, topic_name, field_name, domain_name,
                cns_recent_count, cns_prev_count, growth_pct,
                cell_count, nature_count, science_count, xinn_count, opportunity_score
            FROM _cns_topics_legacy;
            DROP TABLE _cns_topics_legacy;
            """
        )

    paper_cols = {r["name"] for r in conn.execute("PRAGMA table_info(cns_top_papers)").fetchall()}
    if "time_window" not in paper_cols:
        conn.executescript(
            """
            ALTER TABLE cns_top_papers RENAME TO _cns_top_papers_legacy;
            CREATE TABLE cns_top_papers (
                time_window TEXT NOT NULL DEFAULT '3y',
                openalex_id TEXT NOT NULL,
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
                is_multi_country INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (time_window, openalex_id)
            );
            INSERT INTO cns_top_papers (
                time_window, openalex_id, journal_code, journal_name, doi, doi_url, title,
                publication_date, publication_year, cited_by_count, cites_ytd,
                topic_name, field_name, countries_json, institutions_json, is_multi_country
            )
            SELECT
                '3y', openalex_id, journal_code, journal_name, doi, doi_url, title,
                publication_date, publication_year, cited_by_count, cites_ytd,
                topic_name, field_name, countries_json, institutions_json, is_multi_country
            FROM _cns_top_papers_legacy;
            DROP TABLE _cns_top_papers_legacy;
            """
        )

    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS global_hot_topics (
            time_window TEXT NOT NULL,
            topic_id TEXT NOT NULL,
            topic_name TEXT NOT NULL,
            field_name TEXT,
            domain_name TEXT,
            recent_count INTEGER NOT NULL DEFAULT 0,
            prev_count INTEGER NOT NULL DEFAULT 0,
            total_recent_global INTEGER NOT NULL DEFAULT 0,
            total_prev_global INTEGER NOT NULL DEFAULT 0,
            recent_share_pct REAL NOT NULL DEFAULT 0.0,
            share_momentum_pct REAL,
            PRIMARY KEY (time_window, topic_id)
        );

        CREATE INDEX IF NOT EXISTS idx_cns_topics_window_recent ON cns_topics(time_window, cns_recent_count DESC);
        CREATE INDEX IF NOT EXISTS idx_cns_papers_window_cites ON cns_top_papers(time_window, cited_by_count DESC);
        CREATE INDEX IF NOT EXISTS idx_cns_papers_window_journal ON cns_top_papers(time_window, journal_code, publication_year);
        CREATE INDEX IF NOT EXISTS idx_global_topics_window ON global_hot_topics(time_window, share_momentum_pct DESC);

        CREATE TABLE IF NOT EXISTS preprint_hot_topics (
            time_window TEXT NOT NULL,
            server_scope TEXT NOT NULL DEFAULT 'ALL',
            topic_id TEXT NOT NULL,
            topic_name TEXT NOT NULL,
            field_name TEXT,
            domain_name TEXT,
            recent_count INTEGER NOT NULL DEFAULT 0,
            prev_count INTEGER NOT NULL DEFAULT 0,
            total_recent_preprints INTEGER NOT NULL DEFAULT 0,
            total_prev_preprints INTEGER NOT NULL DEFAULT 0,
            recent_share_pct REAL NOT NULL DEFAULT 0.0,
            share_momentum_pct REAL,
            arxiv_count INTEGER NOT NULL DEFAULT 0,
            biorxiv_count INTEGER NOT NULL DEFAULT 0,
            medrxiv_count INTEGER NOT NULL DEFAULT 0,
            chemrxiv_count INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (time_window, server_scope, topic_id)
        );

        CREATE TABLE IF NOT EXISTS topic_monthly_trends (
            scope TEXT NOT NULL,
            topic_id TEXT NOT NULL,
            topic_name TEXT NOT NULL,
            field_name TEXT,
            month TEXT NOT NULL,
            paper_count INTEGER NOT NULL DEFAULT 0,
            total_scope_papers INTEGER NOT NULL DEFAULT 0,
            share_pct REAL NOT NULL DEFAULT 0.0,
            PRIMARY KEY (scope, topic_id, month)
        );
        CREATE INDEX IF NOT EXISTS idx_topic_monthly_scope_month ON topic_monthly_trends(scope, month);

        CREATE TABLE IF NOT EXISTS topic_author_cache (
            scope TEXT NOT NULL,
            topic_id TEXT NOT NULL,
            topic_name TEXT,
            field_name TEXT,
            payload_json TEXT NOT NULL,
            fetched_at TEXT NOT NULL DEFAULT (datetime('now')),
            PRIMARY KEY (scope, topic_id)
        );
        """
    )

    pre_cols = {r["name"] for r in conn.execute("PRAGMA table_info(preprint_hot_topics)").fetchall()}
    if "server_scope" not in pre_cols:
        conn.executescript(
            """
            DROP TABLE IF EXISTS preprint_hot_topics;
            CREATE TABLE preprint_hot_topics (
                time_window TEXT NOT NULL,
                server_scope TEXT NOT NULL DEFAULT 'ALL',
                topic_id TEXT NOT NULL,
                topic_name TEXT NOT NULL,
                field_name TEXT,
                domain_name TEXT,
                recent_count INTEGER NOT NULL DEFAULT 0,
                prev_count INTEGER NOT NULL DEFAULT 0,
                total_recent_preprints INTEGER NOT NULL DEFAULT 0,
                total_prev_preprints INTEGER NOT NULL DEFAULT 0,
                recent_share_pct REAL NOT NULL DEFAULT 0.0,
                share_momentum_pct REAL,
                arxiv_count INTEGER NOT NULL DEFAULT 0,
                biorxiv_count INTEGER NOT NULL DEFAULT 0,
                medrxiv_count INTEGER NOT NULL DEFAULT 0,
                chemrxiv_count INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (time_window, server_scope, topic_id)
            );
            """
        )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_preprint_topics_window_scope ON preprint_hot_topics(time_window, server_scope, share_momentum_pct DESC)"
    )


def get_latest_cns_sync_run(conn: sqlite3.Connection) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT id, status, step_label, progress_pct, error_message, started_at, finished_at
        FROM cns_sync_runs
        ORDER BY id DESC
        LIMIT 1
        """
    ).fetchone()
    return dict(row) if row else None


def get_cns_cache_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    j_row = conn.execute(
        "SELECT COUNT(*) AS cnt, MAX(synced_at) AS last_synced_at FROM cns_journals"
    ).fetchone()
    c_cnt = conn.execute(
        "SELECT COALESCE(SUM(peer_reviewed_count), 0) AS cnt FROM cns_annual_metrics"
    ).fetchone()["cnt"]
    t_cnt = conn.execute("SELECT COUNT(DISTINCT topic_id) AS cnt FROM cns_topics").fetchone()["cnt"]
    g_cnt = conn.execute("SELECT COUNT(DISTINCT topic_id) AS cnt FROM global_hot_topics").fetchone()["cnt"]
    p_cnt = conn.execute("SELECT COUNT(DISTINCT openalex_id) AS cnt FROM cns_top_papers").fetchone()["cnt"]
    has_12m_topics = conn.execute(
        "SELECT 1 FROM cns_topics WHERE time_window = '12m' LIMIT 1"
    ).fetchone() is not None
    has_6m_papers = conn.execute(
        "SELECT 1 FROM cns_top_papers WHERE time_window = '6m' LIMIT 1"
    ).fetchone() is not None
    return {
        "journals_count": j_row["cnt"] or 0,
        "census_papers_count": c_cnt or 0,
        "topics_count": t_cnt or 0,
        "global_topics_count": g_cnt or 0,
        "top_papers_count": p_cnt or 0,
        "has_recency_windows": has_12m_topics and has_6m_papers,
        "last_synced_at": j_row["last_synced_at"],
    }
