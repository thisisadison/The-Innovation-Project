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

        CREATE INDEX IF NOT EXISTS idx_cit_count ON publication_citations(cited_by_count DESC);
        CREATE INDEX IF NOT EXISTS idx_cit_intl ON publication_citations(is_international, matched);
        """
    )

    cols = {r["name"] for r in conn.execute("PRAGMA table_info(publication_citations)").fetchall()}
    if "authors_json" not in cols:
        conn.execute("ALTER TABLE publication_citations ADD COLUMN authors_json TEXT NOT NULL DEFAULT '[]'")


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
    return {
        "catalog_dois": row["catalog_dois"] or 0,
        "synced_dois": row["synced_dois"] or 0,
        "matched_dois": row["matched_dois"] or 0,
        "last_synced_at": row["last_synced_at"],
    }
