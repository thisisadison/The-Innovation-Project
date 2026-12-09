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

        CREATE TABLE IF NOT EXISTS cns_top_papers (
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

        CREATE TABLE IF NOT EXISTS cns_sync_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            status TEXT NOT NULL,
            step_label TEXT,
            progress_pct INTEGER NOT NULL DEFAULT 0,
            error_message TEXT,
            started_at TEXT NOT NULL DEFAULT (datetime('now')),
            finished_at TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_cns_topics_recent ON cns_topics(cns_recent_count DESC);
        CREATE INDEX IF NOT EXISTS idx_cns_papers_cites ON cns_top_papers(cited_by_count DESC);
        CREATE INDEX IF NOT EXISTS idx_cns_papers_journal ON cns_top_papers(journal_code, publication_year);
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
    t_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM cns_topics").fetchone()["cnt"]
    p_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM cns_top_papers").fetchone()["cnt"]
    return {
        "journals_count": j_row["cnt"] or 0,
        "topics_count": t_cnt or 0,
        "top_papers_count": p_cnt or 0,
        "last_synced_at": j_row["last_synced_at"],
    }
