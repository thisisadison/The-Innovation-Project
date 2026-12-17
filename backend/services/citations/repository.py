"""SQLite tables and repository helpers for OpenAlex citation enrichment."""

from __future__ import annotations

import sqlite3
from typing import Any


def init_citation_tables(conn: sqlite3.Connection) -> None:
    """Create cached citation metrics and sync-run tracking tables."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS publication_citations (
            doi TEXT PRIMARY KEY,
            openalex_id TEXT,
            cited_by_count INTEGER NOT NULL DEFAULT 0,
            counts_by_year_json TEXT NOT NULL DEFAULT '{}',
            fwci REAL,
            countries_json TEXT NOT NULL DEFAULT '[]',
            institutions_json TEXT NOT NULL DEFAULT '[]',
            authors_json TEXT NOT NULL DEFAULT '[]',
            topic_id TEXT,
            topic_name TEXT,
            field_name TEXT,
            is_international INTEGER NOT NULL DEFAULT 0,
            is_multi_country INTEGER NOT NULL DEFAULT 0,
            matched INTEGER NOT NULL DEFAULT 0,
            source TEXT NOT NULL DEFAULT 'openalex',
            synced_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS citation_sync_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            status TEXT NOT NULL,
            total_dois INTEGER NOT NULL DEFAULT 0,
            processed_dois INTEGER NOT NULL DEFAULT 0,
            matched_dois INTEGER NOT NULL DEFAULT 0,
            source TEXT NOT NULL DEFAULT 'openalex',
            error_message TEXT,
            started_at TEXT NOT NULL DEFAULT (datetime('now')),
            finished_at TEXT
        );

        CREATE TABLE IF NOT EXISTS citation_snapshots (
            snapshot_date TEXT NOT NULL,
            doi TEXT NOT NULL,
            cited_by_count INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (snapshot_date, doi)
        );

        CREATE TABLE IF NOT EXISTS weekly_paper_citations (
            doi TEXT PRIMARY KEY,
            openalex_id TEXT NOT NULL,
            cites_7d INTEGER NOT NULL DEFAULT 0,
            cites_14d INTEGER NOT NULL DEFAULT 0,
            period_start TEXT NOT NULL,
            period_14d_start TEXT,
            period_end TEXT NOT NULL,
            synced_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS weekly_citation_meta (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            period_start TEXT NOT NULL,
            period_14d_start TEXT,
            period_end TEXT NOT NULL,
            citing_works_scanned INTEGER NOT NULL DEFAULT 0,
            cited_papers_count INTEGER NOT NULL DEFAULT 0,
            total_cites_7d INTEGER NOT NULL DEFAULT 0,
            cited_papers_14d_count INTEGER NOT NULL DEFAULT 0,
            total_cites_14d INTEGER NOT NULL DEFAULT 0,
            synced_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS impact_factor_core_cache (
            journal_code TEXT NOT NULL,
            year INTEGER NOT NULL,
            cites_all INTEGER NOT NULL DEFAULT 0,
            cites_citable INTEGER NOT NULL DEFAULT 0,
            citing_works_scanned INTEGER NOT NULL DEFAULT 0,
            citable_items_cached INTEGER,
            synced_at TEXT NOT NULL DEFAULT (datetime('now')),
            PRIMARY KEY (journal_code, year)
        );

        CREATE INDEX IF NOT EXISTS idx_cit_count ON publication_citations(cited_by_count DESC);
        CREATE INDEX IF NOT EXISTS idx_cit_intl ON publication_citations(is_international, matched);
        CREATE INDEX IF NOT EXISTS idx_cit_snap_doi_date ON citation_snapshots(doi, snapshot_date DESC);
        CREATE INDEX IF NOT EXISTS idx_cit_snap_date ON citation_snapshots(snapshot_date DESC);
        CREATE INDEX IF NOT EXISTS idx_weekly_cit_count ON weekly_paper_citations(cites_7d DESC);
        """
    )

    cols = {r["name"] for r in conn.execute("PRAGMA table_info(publication_citations)").fetchall()}
    if "authors_json" not in cols:
        conn.execute("ALTER TABLE publication_citations ADD COLUMN authors_json TEXT NOT NULL DEFAULT '[]'")
    if "topic_id" not in cols:
        conn.execute("ALTER TABLE publication_citations ADD COLUMN topic_id TEXT")
    if "topic_name" not in cols:
        conn.execute("ALTER TABLE publication_citations ADD COLUMN topic_name TEXT")
    if "field_name" not in cols:
        conn.execute("ALTER TABLE publication_citations ADD COLUMN field_name TEXT")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cit_topic ON publication_citations(topic_id)")

    wcols = {r["name"] for r in conn.execute("PRAGMA table_info(weekly_paper_citations)").fetchall()}
    if "cites_14d" not in wcols:
        conn.execute("ALTER TABLE weekly_paper_citations ADD COLUMN cites_14d INTEGER NOT NULL DEFAULT 0")
    if "period_14d_start" not in wcols:
        conn.execute("ALTER TABLE weekly_paper_citations ADD COLUMN period_14d_start TEXT")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_weekly_cit_14d ON weekly_paper_citations(cites_14d DESC)")

    mcols = {r["name"] for r in conn.execute("PRAGMA table_info(weekly_citation_meta)").fetchall()}
    if "period_14d_start" not in mcols:
        conn.execute("ALTER TABLE weekly_citation_meta ADD COLUMN period_14d_start TEXT")
    if "cited_papers_14d_count" not in mcols:
        conn.execute("ALTER TABLE weekly_citation_meta ADD COLUMN cited_papers_14d_count INTEGER NOT NULL DEFAULT 0")
    if "total_cites_14d" not in mcols:
        conn.execute("ALTER TABLE weekly_citation_meta ADD COLUMN total_cites_14d INTEGER NOT NULL DEFAULT 0")

    if_cols = {r["name"] for r in conn.execute("PRAGMA table_info(impact_factor_core_cache)").fetchall()}
    if "journal_code" not in if_cols:
        conn.executescript(
            """
            CREATE TABLE impact_factor_core_cache_new (
                journal_code TEXT NOT NULL,
                year INTEGER NOT NULL,
                cites_all INTEGER NOT NULL DEFAULT 0,
                cites_citable INTEGER NOT NULL DEFAULT 0,
                citing_works_scanned INTEGER NOT NULL DEFAULT 0,
                synced_at TEXT NOT NULL DEFAULT (datetime('now')),
                PRIMARY KEY (journal_code, year)
            );
            INSERT OR REPLACE INTO impact_factor_core_cache_new (
                journal_code, year, cites_all, cites_citable, citing_works_scanned, synced_at
            )
            SELECT j.short_code, c.year, c.cites_all, c.cites_citable, c.citing_works_scanned, c.synced_at
            FROM impact_factor_core_cache c
            JOIN journals j ON j.id = c.journal_id;
            DROP TABLE impact_factor_core_cache;
            ALTER TABLE impact_factor_core_cache_new RENAME TO impact_factor_core_cache;
            """
        )

    if_cols = {r["name"] for r in conn.execute("PRAGMA table_info(impact_factor_core_cache)").fetchall()}
    if "citable_items_cached" not in if_cols:
        conn.execute("ALTER TABLE impact_factor_core_cache ADD COLUMN citable_items_cached INTEGER")

    # Seed initial Day-1 baseline snapshot from existing matched citations if snapshots table is empty
    snap_exists = conn.execute("SELECT 1 FROM citation_snapshots LIMIT 1").fetchone()
    if snap_exists is None:
        conn.execute(
            """
            INSERT OR IGNORE INTO citation_snapshots (snapshot_date, doi, cited_by_count)
            SELECT DATE(COALESCE(synced_at, datetime('now'))), doi, cited_by_count
            FROM publication_citations
            WHERE matched = 1
            """
        )


def get_latest_sync_run(conn: sqlite3.Connection) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT id, status, total_dois, processed_dois, matched_dois,
               source, error_message, started_at, finished_at
        FROM citation_sync_runs
        ORDER BY id DESC
        LIMIT 1
        """
    ).fetchone()
    return dict(row) if row else None


def get_citation_cache_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM publications WHERE doi IS NOT NULL AND doi != '') AS catalog_dois,
            COUNT(pc.doi) AS synced_dois,
            SUM(CASE WHEN pc.matched = 1 THEN 1 ELSE 0 END) AS matched_dois,
            MAX(pc.synced_at) AS last_synced_at
        FROM publications p
        LEFT JOIN publication_citations pc ON pc.doi = p.doi
        WHERE p.doi IS NOT NULL AND p.doi != ''
        """
    ).fetchone()
    snap_row = conn.execute(
        """
        SELECT COUNT(DISTINCT snapshot_date) AS snapshot_count,
               MAX(snapshot_date) AS latest_snapshot_date
        FROM citation_snapshots
        """
    ).fetchone()
    return {
        "catalog_dois": row["catalog_dois"] or 0,
        "synced_dois": row["synced_dois"] or 0,
        "matched_dois": row["matched_dois"] or 0,
        "last_synced_at": row["last_synced_at"],
        "snapshot_count": snap_row["snapshot_count"] or 0,
        "latest_snapshot_date": snap_row["latest_snapshot_date"],
    }
