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

        -- Live timestamped mentions from Altmetric Explorer /research_outputs/mentions
        CREATE TABLE IF NOT EXISTS promo_live_mentions (
            mention_id TEXT PRIMARY KEY,
            altmetric_id INTEGER,
            doi TEXT,
            post_type TEXT NOT NULL,
            category TEXT NOT NULL,
            posted_on TEXT NOT NULL,
            title TEXT,
            summary TEXT,
            url TEXT,
            author_name TEXT,
            sentiment TEXT,
            fetched_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        -- Official science media headlines (RSS/RDF/Atom) for newsjacking repost matcher
        CREATE TABLE IF NOT EXISTS promo_media_headlines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_key TEXT NOT NULL,
            source_name TEXT NOT NULL,
            title TEXT NOT NULL,
            summary TEXT,
            url TEXT NOT NULL UNIQUE,
            published_at TEXT,
            fetched_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE INDEX IF NOT EXISTS idx_promo_citing_doi_date ON promo_citing_works(cited_doi, citing_date);
        CREATE INDEX IF NOT EXISTS idx_promo_mentions_posted ON promo_live_mentions(posted_on DESC);
        CREATE INDEX IF NOT EXISTS idx_promo_mentions_cat_posted ON promo_live_mentions(category, posted_on DESC);
        CREATE INDEX IF NOT EXISTS idx_promo_headlines_pub ON promo_media_headlines(published_at DESC);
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
    """Coverage of each source, counted over the papers in the catalog (planned papers excluded)."""
    catalog = (
        "SELECT DISTINCT LOWER(TRIM(doi)) AS doi FROM publications WHERE doi IS NOT NULL AND doi != '' AND is_planned = 0"
    )
    one = lambda sql: conn.execute(f"WITH cat AS ({catalog}) {sql}").fetchone()[0]  # noqa: E731
    return {
        "catalog_papers": one("SELECT COUNT(*) FROM cat"),
        "papers_with_online_date": one(
            "SELECT COUNT(*) FROM promo_paper_dates d JOIN cat USING (doi) WHERE d.online_date IS NOT NULL"
        ),
        "papers_with_citing_dates": one(
            "SELECT COUNT(*) FROM promo_paper_dates d JOIN cat USING (doi) WHERE d.citing_synced_at IS NOT NULL"
        ),
        "crossref_papers": one("SELECT COUNT(*) FROM promo_crossref_dates c JOIN cat USING (doi)"),
        "citing_works": one("SELECT COUNT(*) FROM promo_citing_works w JOIN cat ON cat.doi = w.cited_doi"),
        "altmetric_checked": one(
            "SELECT COUNT(*) FROM promo_altmetric a JOIN cat USING (doi) WHERE a.status IN ('ok', 'not_found')"
        ),
        # Papers with at least one mention; Altmetric also returns papers that only have Mendeley readers
        "altmetric_mentioned": one(
            "SELECT COUNT(*) FROM promo_altmetric a JOIN cat USING (doi) "
            "WHERE a.status = 'ok' AND a.counts_json NOT IN ('', '{}')"
        ),
        "altmetric_last_fetched": one("SELECT MAX(fetched_at) FROM promo_altmetric"),
    }
