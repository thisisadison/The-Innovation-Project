"""SQLite tables for promotional-effectiveness data (OpenAlex dates and citations, Crossref dates, Altmetric)."""

from __future__ import annotations

import json
import sqlite3
from typing import Any


def init_promotion_tables(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        -- Each paper's online publication date (OpenAlex keeps the earliest known date) and citing-work fetch state
        CREATE TABLE IF NOT EXISTS promo_paper_dates (
            doi TEXT PRIMARY KEY,
            openalex_id TEXT,
            online_date TEXT,
            cited_by_count INTEGER NOT NULL DEFAULT 0,
            citing_fetched_count INTEGER NOT NULL DEFAULT 0,
            citing_synced_at TEXT,
            synced_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        -- One row per (cited paper, citing work), with the citing work's publication date
        CREATE TABLE IF NOT EXISTS promo_citing_works (
            cited_doi TEXT NOT NULL,
            citing_id TEXT NOT NULL,
            citing_date TEXT,
            PRIMARY KEY (cited_doi, citing_id)
        );

        CREATE TABLE IF NOT EXISTS promo_altmetric (
            doi TEXT PRIMARY KEY,
            status TEXT NOT NULL,
            altmetric_id INTEGER,
            score REAL,
            counts_json TEXT NOT NULL DEFAULT '{}',
            readers_json TEXT NOT NULL DEFAULT '{}',
            details_url TEXT,
            first_seen TEXT,
            fetched_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        -- Crossref DOI registration date: the online date where OpenAlex only knows the year
        CREATE TABLE IF NOT EXISTS promo_crossref_dates (
            doi TEXT PRIMARY KEY,
            created_date TEXT NOT NULL,
            fetched_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS promo_sync_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            status TEXT NOT NULL,
            stage TEXT,
            stages_json TEXT NOT NULL DEFAULT '{}',
            processed INTEGER NOT NULL DEFAULT 0,
            total INTEGER NOT NULL DEFAULT 0,
            error_message TEXT,
            started_at TEXT NOT NULL DEFAULT (datetime('now')),
            finished_at TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_promo_citing_doi_date ON promo_citing_works(cited_doi, citing_date);
        """
    )


def get_latest_promo_run(conn: sqlite3.Connection) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM promo_sync_runs ORDER BY id DESC LIMIT 1").fetchone()
    if row is None:
        return None
    out = dict(row)
    try:
        out["stages"] = json.loads(out.pop("stages_json") or "{}")
    except json.JSONDecodeError:
        out["stages"] = {}
    return out


def get_promo_data_counts(conn: sqlite3.Connection) -> dict[str, Any]:
    one = lambda sql: conn.execute(sql).fetchone()[0]  # noqa: E731
    return {
        "papers_with_online_date": one("SELECT COUNT(*) FROM promo_paper_dates WHERE online_date IS NOT NULL"),
        "crossref_dates": one("SELECT COUNT(*) FROM promo_crossref_dates"),
        "papers_with_citing_dates": one("SELECT COUNT(*) FROM promo_paper_dates WHERE citing_synced_at IS NOT NULL"),
        "citing_works": one("SELECT COUNT(*) FROM promo_citing_works"),
        "altmetric_checked": one("SELECT COUNT(*) FROM promo_altmetric WHERE status IN ('ok', 'not_found')"),
        "altmetric_tracked": one("SELECT COUNT(*) FROM promo_altmetric WHERE status = 'ok'"),
        "altmetric_last_fetched": one("SELECT MAX(fetched_at) FROM promo_altmetric"),
    }
