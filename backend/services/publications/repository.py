"""SQLite schema and repository helpers for The Innovation publications catalog."""

from __future__ import annotations

import sqlite3
from typing import Any


def init_publication_tables(conn: sqlite3.Connection) -> None:
    """Create publication catalog, virtual collection, import, and quality tables."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS import_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            collecting_date TEXT,
            journal_count INTEGER NOT NULL DEFAULT 0,
            publication_count INTEGER NOT NULL DEFAULT 0,
            collection_count INTEGER NOT NULL DEFAULT 0,
            collection_link_count INTEGER NOT NULL DEFAULT 0,
            quality_issue_count INTEGER NOT NULL DEFAULT 0,
            imported_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS journals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            short_code TEXT NOT NULL,
            display_order INTEGER NOT NULL DEFAULT 0,
            is_flagship INTEGER NOT NULL DEFAULT 0,
            launch_date TEXT,
            launch_year INTEGER,
            volume_issue_summary TEXT
        );

        CREATE TABLE IF NOT EXISTS publications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            journal_id INTEGER NOT NULL REFERENCES journals(id) ON DELETE CASCADE,
            journal_name TEXT NOT NULL,
            journal_code TEXT NOT NULL,
            sheet_row INTEGER NOT NULL,
            volume INTEGER NOT NULL,
            issue INTEGER NOT NULL,
            item_number INTEGER,
            issue_date_raw TEXT,
            issue_date TEXT,
            issue_year INTEGER,
            issue_month INTEGER,
            is_planned INTEGER NOT NULL DEFAULT 0,
            is_embargo INTEGER NOT NULL DEFAULT 0,
            title_raw TEXT NOT NULL,
            title TEXT NOT NULL,
            chinese_title TEXT,
            category_raw TEXT,
            category TEXT NOT NULL,
            macro_category TEXT NOT NULL,
            source_citation TEXT,
            doi_raw TEXT,
            doi TEXT,
            doi_url TEXT,
            discipline_raw TEXT,
            disciplines_json TEXT NOT NULL DEFAULT '[]',
            wechat_raw TEXT,
            wechat_status TEXT NOT NULL,
            wechat_date TEXT,
            wechat_lag_days INTEGER
        );

        CREATE TABLE IF NOT EXISTS virtual_collections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            display_order INTEGER NOT NULL DEFAULT 0,
            name_raw TEXT NOT NULL,
            name_en TEXT NOT NULL,
            name_zh TEXT,
            summary_count INTEGER
        );

        CREATE TABLE IF NOT EXISTS publication_collections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            collection_id INTEGER NOT NULL REFERENCES virtual_collections(id) ON DELETE CASCADE,
            publication_id INTEGER REFERENCES publications(id) ON DELETE CASCADE,
            vc_item_code TEXT,
            title TEXT,
            doi TEXT,
            sheet_row INTEGER NOT NULL,
            matched INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS data_quality_issues (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            severity TEXT NOT NULL,
            issue_type TEXT NOT NULL,
            sheet_name TEXT NOT NULL,
            sheet_row INTEGER NOT NULL,
            journal_name TEXT,
            field_name TEXT NOT NULL,
            raw_value TEXT,
            normalized_value TEXT,
            message TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_pub_journal_year ON publications(journal_id, issue_year);
        CREATE INDEX IF NOT EXISTS idx_pub_doi ON publications(doi);
        CREATE INDEX IF NOT EXISTS idx_pub_category ON publications(category, macro_category);
        CREATE INDEX IF NOT EXISTS idx_pub_wechat ON publications(wechat_status, wechat_date);
        CREATE INDEX IF NOT EXISTS idx_pc_collection ON publication_collections(collection_id);
        CREATE INDEX IF NOT EXISTS idx_pc_publication ON publication_collections(publication_id);
        CREATE INDEX IF NOT EXISTS idx_dq_type ON data_quality_issues(issue_type, severity);
        """
    )


def clear_publication_data(conn: sqlite3.Connection) -> None:
    """Clear current catalog data before an atomic re-import."""
    conn.execute("DELETE FROM publication_collections")
    conn.execute("DELETE FROM publications")
    conn.execute("DELETE FROM virtual_collections")
    conn.execute("DELETE FROM journals")
    conn.execute("DELETE FROM data_quality_issues")


def get_latest_import(conn: sqlite3.Connection) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT id, filename, collecting_date, journal_count, publication_count,
               collection_count, collection_link_count, quality_issue_count, imported_at
        FROM import_runs
        ORDER BY id DESC
        LIMIT 1
        """
    ).fetchone()
    return dict(row) if row else None


def get_import_history(conn: sqlite3.Connection, limit: int = 10) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT id, filename, collecting_date, journal_count, publication_count,
               collection_count, collection_link_count, quality_issue_count, imported_at
        FROM import_runs
        ORDER BY id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]
