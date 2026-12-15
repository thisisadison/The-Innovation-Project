"""SQLite schema for X (Twitter) Analytics exports (manual CSV now, X API v2 ready)."""

from __future__ import annotations

import sqlite3


def init_x_analytics_tables(conn: sqlite3.Connection) -> None:
    """Create X post metrics, daily account overview, and import checkpoint tables."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS x_posts (
            post_id TEXT PRIMARY KEY,
            post_date TEXT NOT NULL,
            post_text TEXT NOT NULL,
            post_link TEXT NOT NULL,
            is_truncated INTEGER NOT NULL DEFAULT 0,
            impressions INTEGER NOT NULL DEFAULT 0,
            likes INTEGER NOT NULL DEFAULT 0,
            engagements INTEGER NOT NULL DEFAULT 0,
            bookmarks INTEGER NOT NULL DEFAULT 0,
            shares INTEGER NOT NULL DEFAULT 0,
            new_follows INTEGER NOT NULL DEFAULT 0,
            replies INTEGER NOT NULL DEFAULT 0,
            reposts INTEGER NOT NULL DEFAULT 0,
            profile_visits INTEGER NOT NULL DEFAULT 0,
            detail_expands INTEGER NOT NULL DEFAULT 0,
            url_clicks INTEGER NOT NULL DEFAULT 0,
            hashtag_clicks INTEGER NOT NULL DEFAULT 0,
            permalink_clicks INTEGER NOT NULL DEFAULT 0,
            media_views INTEGER NOT NULL DEFAULT 0,
            video_views INTEGER NOT NULL DEFAULT 0,
            source TEXT NOT NULL DEFAULT 'csv_upload',
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS x_daily_overview (
            day_date TEXT PRIMARY KEY,
            impressions INTEGER NOT NULL DEFAULT 0,
            likes INTEGER NOT NULL DEFAULT 0,
            engagements INTEGER NOT NULL DEFAULT 0,
            bookmarks INTEGER NOT NULL DEFAULT 0,
            shares INTEGER NOT NULL DEFAULT 0,
            new_follows INTEGER NOT NULL DEFAULT 0,
            unfollows INTEGER NOT NULL DEFAULT 0,
            replies INTEGER NOT NULL DEFAULT 0,
            reposts INTEGER NOT NULL DEFAULT 0,
            profile_visits INTEGER NOT NULL DEFAULT 0,
            posts_created INTEGER NOT NULL DEFAULT 0,
            video_views INTEGER NOT NULL DEFAULT 0,
            media_views INTEGER NOT NULL DEFAULT 0,
            source TEXT NOT NULL DEFAULT 'csv_upload',
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS x_import_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            dataset_type TEXT NOT NULL,
            filename TEXT NOT NULL,
            rows_read INTEGER NOT NULL DEFAULT 0,
            rows_upserted INTEGER NOT NULL DEFAULT 0,
            min_date TEXT,
            max_date TEXT,
            source TEXT NOT NULL DEFAULT 'csv_upload',
            imported_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE INDEX IF NOT EXISTS idx_x_posts_date ON x_posts(post_date DESC);
        CREATE INDEX IF NOT EXISTS idx_x_posts_impr ON x_posts(impressions DESC);
        CREATE INDEX IF NOT EXISTS idx_x_import_type ON x_import_runs(dataset_type, id DESC);
        """
    )
