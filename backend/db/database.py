"""Shared SQLite connection helpers (WAL-enabled for safe concurrent reads/writes)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from backend.config import DEFAULT_DB_PATH


def get_connection(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA busy_timeout=15000;")
    return conn


def init_db(db_path: Path | str = DEFAULT_DB_PATH) -> None:
    """Initialize all database tables across dashboard domains."""
    from backend.services.ai_detection.repository import init_ai_detection_tables
    from backend.services.ethics.repository import init_ethics_tables
    from backend.services.citations.repository import init_citation_tables
    from backend.services.cns.repository import init_cns_tables
    from backend.services.i18n.repository import init_i18n_tables
    from backend.services.papers.repository import init_paper_tables
    from backend.services.promotion.repository import init_promotion_tables
    from backend.services.publications.repository import init_publication_tables
    from backend.services.x_analytics.repository import init_x_analytics_tables

    with get_connection(db_path) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        init_paper_tables(conn)
        init_publication_tables(conn)
        init_ai_detection_tables(conn)
        init_ethics_tables(conn)
        init_citation_tables(conn)
        init_cns_tables(conn)
        init_i18n_tables(conn)
        init_promotion_tables(conn)
        init_x_analytics_tables(conn)
