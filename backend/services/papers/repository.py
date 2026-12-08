"""SQLite persistence helpers for the paper PDF downloader feature."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from backend.db.database import DEFAULT_DB_PATH, get_connection

_IMPORT_COLS = (
    "row_index",
    "doi",
    "title",
    "year",
    "journal",
    "publisher",
    "oa_status",
    "landing_url",
    "pmid",
    "openalex_id",
    "pdf_url",
)


def init_paper_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS paper_downloads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            batch_name TEXT NOT NULL,
            row_index INTEGER NOT NULL,
            doi TEXT NOT NULL,
            title TEXT,
            year INTEGER,
            journal TEXT,
            publisher TEXT,
            oa_status TEXT,
            landing_url TEXT,
            pmid TEXT,
            openalex_id TEXT,
            pdf_url TEXT,
            download_status TEXT NOT NULL DEFAULT 'pending',
            download_source TEXT,
            local_file TEXT,
            error_message TEXT,
            manual_url TEXT,
            attempt_log TEXT,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(batch_name, doi)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_paper_downloads_batch_status ON paper_downloads(batch_name, download_status)"
    )
    # Migrate databases created by older versions
    existing = {row["name"] for row in conn.execute("PRAGMA table_info(paper_downloads)")}
    for col in ("manual_url", "attempt_log"):
        if col not in existing:
            conn.execute(f"ALTER TABLE paper_downloads ADD COLUMN {col} TEXT")


def upsert_batch_rows(
    batch_name: str, rows: list[dict[str, Any]], db_path: Path | str = DEFAULT_DB_PATH
) -> int:
    """Insert new DOI rows for a batch without overwriting already-processed rows. Returns rows inserted."""
    sql = (
        f"INSERT OR IGNORE INTO paper_downloads (batch_name, {', '.join(_IMPORT_COLS)}) "
        f"VALUES ({', '.join('?' * (len(_IMPORT_COLS) + 1))})"
    )
    with get_connection(db_path) as conn:
        init_paper_tables(conn)
        return sum(conn.execute(sql, (batch_name, *(r.get(c) for c in _IMPORT_COLS))).rowcount for r in rows)


def update_paper_status(
    batch_name: str,
    doi: str,
    *,
    download_status: str,
    download_source: str | None = None,
    local_file: str | None = None,
    pdf_url: str | None = None,
    openalex_id: str | None = None,
    error_message: str | None = None,
    manual_url: str | None = None,
    attempt_log: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> None:
    """Set the status; other fields only overwrite when a new value is given (error_message always does)."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE paper_downloads
            SET download_status = ?,
                download_source = COALESCE(?, download_source),
                local_file = COALESCE(?, local_file),
                pdf_url = COALESCE(?, pdf_url),
                openalex_id = COALESCE(?, openalex_id),
                error_message = ?,
                manual_url = COALESCE(?, manual_url),
                attempt_log = COALESCE(?, attempt_log),
                updated_at = CURRENT_TIMESTAMP
            WHERE batch_name = ? AND doi = ?
            """,
            (
                download_status,
                download_source,
                local_file,
                pdf_url,
                openalex_id,
                error_message,
                manual_url,
                attempt_log,
                batch_name,
                doi,
            ),
        )


def reset_paper(batch_name: str, doi: str, *, reason: str, db_path: Path | str = DEFAULT_DB_PATH) -> None:
    """Mark a paper as not downloaded again (e.g. its PDF turned out to be the wrong document)."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE paper_downloads
            SET download_status = 'needs_manual', download_source = NULL, local_file = NULL, pdf_url = NULL,
                error_message = ?, updated_at = CURRENT_TIMESTAMP
            WHERE batch_name = ? AND doi = ?
            """,
            (reason, batch_name, doi),
        )


def fetch_batch_rows(
    batch_name: str, statuses: list[str] | None = None, db_path: Path | str = DEFAULT_DB_PATH
) -> list[dict[str, Any]]:
    sql = "SELECT * FROM paper_downloads WHERE batch_name = ?"
    params: list[Any] = [batch_name]
    if statuses:
        sql += f" AND download_status IN ({','.join('?' * len(statuses))})"
        params += statuses
    with get_connection(db_path) as conn:
        return [dict(row) for row in conn.execute(sql + " ORDER BY row_index ASC", params)]


def batch_summary(batch_name: str, db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, int]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT download_status, COUNT(*) AS cnt FROM paper_downloads WHERE batch_name = ? GROUP BY download_status",
            (batch_name,),
        )
        return {row["download_status"]: row["cnt"] for row in rows}


def list_batches(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    """Return all batches with total counts, downloaded counts, and last updated timestamp."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                batch_name,
                COUNT(*) AS total,
                SUM(CASE WHEN download_status = 'downloaded' THEN 1 ELSE 0 END) AS automated,
                SUM(CASE WHEN download_status = 'downloaded_manual' THEN 1 ELSE 0 END) AS manual,
                SUM(CASE WHEN download_status LIKE 'downloaded%' THEN 1 ELSE 0 END) AS downloaded,
                MAX(updated_at) AS last_updated
            FROM paper_downloads
            GROUP BY batch_name
            ORDER BY last_updated DESC
            """
        )
        return [dict(row) for row in rows]
