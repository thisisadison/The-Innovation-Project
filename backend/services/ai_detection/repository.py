"""SQLite schema and persistence helpers for the AI detection feature (tables prefixed ``aid_``)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from backend.db.database import DEFAULT_DB_PATH, get_connection

STATUS_QUEUED = "queued"
STATUS_RUNNING = "running"
STATUS_DONE = "done"
STATUS_FAILED = "failed"


def init_ai_detection_tables(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS aid_analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            status TEXT NOT NULL DEFAULT 'queued',
            error_message TEXT,
            source_type TEXT NOT NULL,              -- pdf | latex | text
            filename TEXT,
            sha256 TEXT NOT NULL,
            file_path TEXT,
            doi TEXT,
            publication_id INTEGER,
            title TEXT,
            discipline TEXT,
            parser TEXT,
            word_count INTEGER,
            scored_word_count INTEGER,
            overall_band TEXT,
            overall_score REAL,
            high_share REAL,
            citation_flag INTEGER NOT NULL DEFAULT 0,
            reference_count INTEGER,
            profile TEXT,
            detector_versions_json TEXT NOT NULL DEFAULT '{}',
            baseline_version TEXT,
            warnings_json TEXT NOT NULL DEFAULT '[]',
            text_purged INTEGER NOT NULL DEFAULT 0,
            citation_counts_json TEXT NOT NULL DEFAULT '{}'
        );

        CREATE TABLE IF NOT EXISTS aid_sections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            analysis_id INTEGER NOT NULL REFERENCES aid_analyses(id) ON DELETE CASCADE,
            position INTEGER NOT NULL,
            section_type TEXT NOT NULL,
            heading TEXT,
            text TEXT,
            word_count INTEGER NOT NULL DEFAULT 0,
            scored INTEGER NOT NULL DEFAULT 0,
            band TEXT,
            score REAL,
            ci_low REAL,
            ci_high REAL,
            detector_scores_json TEXT NOT NULL DEFAULT '{}',
            warnings_json TEXT NOT NULL DEFAULT '[]'
        );

        CREATE TABLE IF NOT EXISTS aid_chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            analysis_id INTEGER NOT NULL REFERENCES aid_analyses(id) ON DELETE CASCADE,
            section_id INTEGER NOT NULL REFERENCES aid_sections(id) ON DELETE CASCADE,
            position INTEGER NOT NULL,
            start_char INTEGER NOT NULL,
            end_char INTEGER NOT NULL,
            word_count INTEGER NOT NULL,
            scored INTEGER NOT NULL DEFAULT 1,
            fused_score REAL,
            band TEXT,
            detector_scores_json TEXT NOT NULL DEFAULT '{}',
            features_json TEXT NOT NULL DEFAULT '{}'
        );

        CREATE TABLE IF NOT EXISTS aid_citations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            analysis_id INTEGER NOT NULL REFERENCES aid_analyses(id) ON DELETE CASCADE,
            position INTEGER NOT NULL,
            raw_text TEXT NOT NULL,
            doi TEXT,
            status TEXT NOT NULL DEFAULT 'unchecked',  -- unchecked | verified | unverified | mismatch
            reason TEXT,
            matched_json TEXT
        );

        CREATE TABLE IF NOT EXISTS aid_baselines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            version TEXT NOT NULL,
            discipline TEXT NOT NULL DEFAULT 'all',
            section_type TEXT NOT NULL DEFAULT 'all',
            n_docs INTEGER NOT NULL DEFAULT 0,
            n_chunks INTEGER NOT NULL DEFAULT 0,
            stats_json TEXT NOT NULL DEFAULT '{}',
            thresholds_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(version, discipline, section_type)
        );

        CREATE TABLE IF NOT EXISTS aid_lookup_cache (
            cache_key TEXT PRIMARY KEY,
            source TEXT NOT NULL,
            response_json TEXT,
            fetched_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE INDEX IF NOT EXISTS idx_aid_analyses_status ON aid_analyses(status);
        CREATE INDEX IF NOT EXISTS idx_aid_analyses_band ON aid_analyses(overall_band, citation_flag);
        CREATE INDEX IF NOT EXISTS idx_aid_analyses_doi ON aid_analyses(doi);
        CREATE INDEX IF NOT EXISTS idx_aid_sections_analysis ON aid_sections(analysis_id, position);
        CREATE INDEX IF NOT EXISTS idx_aid_chunks_section ON aid_chunks(section_id, position);
        CREATE INDEX IF NOT EXISTS idx_aid_citations_analysis ON aid_citations(analysis_id, position);
        """
    )
    _ensure_column(conn, "aid_analyses", "citation_counts_json", "TEXT NOT NULL DEFAULT '{}'")
    for column, decl in (
        ("batch", "TEXT"), ("verdict", "TEXT"), ("verdict_type", "TEXT"), ("flagged_chunks", "INTEGER"),
        ("scored_chunks", "INTEGER"), ("flagged_share", "REAL"), ("label_shares_json", "TEXT NOT NULL DEFAULT '{}'"),
        ("pending_refs_json", "TEXT"),  # references still to be looked up; NULL once checked
    ):
        _ensure_column(conn, "aid_analyses", column, decl)
    for column, decl in (("label", "TEXT"), ("ai_type", "TEXT"), ("type_score", "REAL"), ("ai_score", "INTEGER"),
                         ("reasons_json", "TEXT")):  # NULL = no reasons available, [] = no pattern stands out
        _ensure_column(conn, "aid_chunks", column, decl)
    _ensure_column(conn, "aid_sections", "ai_score", "INTEGER")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_aid_analyses_batch ON aid_analyses(batch)")


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, decl: str) -> None:
    """Add a column to a table created by an earlier version of this module."""
    cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")


# ---------------------------------------------------------------------------------------------------------------
# Analyses
# ---------------------------------------------------------------------------------------------------------------

def create_analysis(
    *,
    source_type: str,
    sha256: str,
    file_path: str | None,
    filename: str | None,
    doi: str | None = None,
    title: str | None = None,
    discipline: str | None = None,
    publication_id: int | None = None,
    batch: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> int:
    with get_connection(db_path) as conn:
        init_ai_detection_tables(conn)
        cur = conn.execute(
            """
            INSERT INTO aid_analyses (source_type, sha256, file_path, filename, doi, title, discipline, publication_id,
                                      batch)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (source_type, sha256, file_path, filename, doi, title, discipline, publication_id, batch),
        )
        return int(cur.lastrowid)


def set_status(analysis_id: int, status: str, *, error: str | None = None, db_path: Path | str = DEFAULT_DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE aid_analyses SET status = ?, error_message = ?, updated_at = datetime('now') WHERE id = ?",
            (status, error, analysis_id),
        )


def get_analysis_row(analysis_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any] | None:
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM aid_analyses WHERE id = ?", (analysis_id,)).fetchone()
        return dict(row) if row else None


def ids_with_status(statuses: tuple[str, ...], db_path: Path | str = DEFAULT_DB_PATH) -> list[int]:
    with get_connection(db_path) as conn:
        init_ai_detection_tables(conn)
        rows = conn.execute(
            f"SELECT id FROM aid_analyses WHERE status IN ({','.join('?' * len(statuses))}) ORDER BY id",
            statuses,
        )
        return [int(r["id"]) for r in rows]


def save_results(
    analysis_id: int,
    *,
    summary: dict[str, Any],
    sections: list[dict[str, Any]],
    citations: list[dict[str, Any]],
    pending_references: list[dict[str, Any]] | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> None:
    """Replace any previous results for this analysis and mark it done, in one transaction."""
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM aid_sections WHERE analysis_id = ?", (analysis_id,))
        conn.execute("DELETE FROM aid_citations WHERE analysis_id = ?", (analysis_id,))
        for sec in sections:
            cur = conn.execute(
                """
                INSERT INTO aid_sections (analysis_id, position, section_type, heading, text, word_count, scored,
                                          band, score, ci_low, ci_high, detector_scores_json, warnings_json,
                                          ai_score)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    analysis_id, sec["position"], sec["section_type"], sec.get("heading"), sec.get("text"),
                    sec["word_count"], int(sec["scored"]), sec.get("band"), sec.get("score"), sec.get("ci_low"),
                    sec.get("ci_high"), json.dumps(sec.get("detector_scores", {})), json.dumps(sec.get("warnings", [])),
                    sec.get("ai_score"),
                ),
            )
            section_id = int(cur.lastrowid)
            conn.executemany(
                """
                INSERT INTO aid_chunks (analysis_id, section_id, position, start_char, end_char, word_count, scored,
                                        fused_score, band, detector_scores_json, features_json, label, ai_type,
                                        type_score, ai_score, reasons_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        analysis_id, section_id, ch["position"], ch["start_char"], ch["end_char"], ch["word_count"],
                        int(ch["scored"]), ch.get("fused_score"), ch.get("band"),
                        json.dumps(ch.get("detector_scores", {})), json.dumps(ch.get("features", {})),
                        ch.get("label"), ch.get("ai_type"), ch.get("type_score"), ch.get("ai_score"),
                        json.dumps(ch["reasons"]) if ch.get("reasons") is not None else None,
                    )
                    for ch in sec.get("chunks", [])
                ],
            )
        _insert_citations(conn, analysis_id, citations)
        conn.execute(
            """
            UPDATE aid_analyses
            SET status = 'done', error_message = NULL, updated_at = datetime('now'),
                parser = ?, word_count = ?, scored_word_count = ?, overall_band = ?, overall_score = ?, high_share = ?,
                citation_flag = ?, reference_count = ?, profile = ?, detector_versions_json = ?, baseline_version = ?,
                warnings_json = ?, citation_counts_json = ?, title = COALESCE(title, ?),
                verdict = ?, verdict_type = ?, flagged_chunks = ?, scored_chunks = ?, flagged_share = ?,
                label_shares_json = ?, pending_refs_json = ?
            WHERE id = ?
            """,
            (
                summary.get("parser"), summary.get("word_count"), summary.get("scored_word_count"),
                summary.get("overall_band"), summary.get("overall_score"), summary.get("high_share"),
                int(bool(summary.get("citation_flag"))), summary.get("reference_count"), summary.get("profile"),
                json.dumps(summary.get("detector_versions", {})), summary.get("baseline_version"),
                json.dumps(summary.get("warnings", [])), json.dumps(summary.get("citation_counts") or {}),
                summary.get("title"), summary.get("verdict"), summary.get("verdict_type"), summary.get("flagged_chunks"),
                summary.get("scored_chunks"), summary.get("flagged_share"), json.dumps(summary.get("label_shares") or {}),
                json.dumps(pending_references) if pending_references else None,
                analysis_id,
            ),
        )


def _insert_citations(conn: sqlite3.Connection, analysis_id: int, citations: list[dict[str, Any]]) -> None:
    conn.executemany(
        """
        INSERT INTO aid_citations (analysis_id, position, raw_text, doi, status, reason, matched_json)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                analysis_id, c["position"], c["raw_text"], c.get("doi"), c.get("status", "unchecked"),
                c.get("reason"), json.dumps(c["matched"]) if c.get("matched") is not None else None,
            )
            for c in citations
        ],
    )


def ids_with_pending_references(db_path: Path | str = DEFAULT_DB_PATH) -> list[int]:
    with get_connection(db_path) as conn:
        init_ai_detection_tables(conn)
        rows = conn.execute("SELECT id FROM aid_analyses WHERE status = 'done' AND pending_refs_json IS NOT NULL ORDER BY id")
        return [int(r["id"]) for r in rows]


def get_pending_references(analysis_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT pending_refs_json FROM aid_analyses WHERE id = ? AND status = 'done'", (analysis_id,)
        ).fetchone()
    return json.loads(row[0]) if row and row[0] else []


def save_reference_check(
    analysis_id: int,
    *,
    pending: list[dict[str, Any]],
    citations: list[dict[str, Any]],
    summary: dict[str, Any],
    warnings: list[str],
    db_path: Path | str = DEFAULT_DB_PATH,
) -> None:
    """Store the lookups, unless the analysis was re-run or its text purged while they were under way."""
    with get_connection(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT pending_refs_json, warnings_json FROM aid_analyses WHERE id = ? AND status = 'done'", (analysis_id,)
        ).fetchone()
        if not row or row["pending_refs_json"] != json.dumps(pending):
            return
        conn.execute("DELETE FROM aid_citations WHERE analysis_id = ?", (analysis_id,))
        _insert_citations(conn, analysis_id, citations)
        conn.execute(
            """
            UPDATE aid_analyses SET pending_refs_json = NULL, citation_flag = ?, citation_counts_json = ?, warnings_json = ?
            WHERE id = ?
            """,
            (int(bool(summary["citation_flag"])), json.dumps(summary["citation_counts"]),
             json.dumps(json.loads(row["warnings_json"]) + warnings), analysis_id),
        )


_ANALYSIS_JSON = ("detector_versions_json", "warnings_json", "citation_counts_json", "label_shares_json")


def _decode(row: sqlite3.Row, *json_cols: str) -> dict[str, Any]:
    out = dict(row)
    for col in json_cols:
        raw = out.pop(col, None)
        out[col.removesuffix("_json")] = json.loads(raw) if raw else None
    return out


def _analysis(row: sqlite3.Row) -> dict[str, Any]:
    out = _decode(row, *_ANALYSIS_JSON)
    out["refs_pending"] = out["status"] == "done" and out.pop("pending_refs_json", None) is not None
    return out


def get_analysis_detail(analysis_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any] | None:
    with get_connection(db_path) as conn:
        init_ai_detection_tables(conn)
        row = conn.execute("SELECT * FROM aid_analyses WHERE id = ?", (analysis_id,)).fetchone()
        if not row:
            return None
        analysis = _analysis(row)
        sections = []
        for s in conn.execute("SELECT * FROM aid_sections WHERE analysis_id = ? ORDER BY position", (analysis_id,)):
            sec = _decode(s, "detector_scores_json", "warnings_json")
            sec["chunks"] = [
                _decode(c, "detector_scores_json", "features_json", "reasons_json")
                for c in conn.execute("SELECT * FROM aid_chunks WHERE section_id = ? ORDER BY position", (s["id"],))
            ]
            sections.append(sec)
        citations = [
            _decode(c, "matched_json")
            for c in conn.execute("SELECT * FROM aid_citations WHERE analysis_id = ? ORDER BY position", (analysis_id,))
        ]
        analysis["sections"] = sections
        analysis["citations"] = citations
        return analysis


def list_analyses(
    *,
    status: str | None = None,
    band: str | None = None,
    citation_flag: bool | None = None,
    reference_problems: bool = False,
    verdict: str | None = None,
    batch: str | None = None,
    page: int = 1,
    page_size: int = 25,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    where, params = [], []
    if status:
        where.append("status = ?")
        params.append(status)
    if band:
        where.append("overall_band = ?")
        params.append(band)
    if citation_flag is not None:
        where.append("citation_flag = ?")
        params.append(int(citation_flag))
    if reference_problems:  # what the list shows as "1 problem" or more; the flag needs several
        where.append("status = 'done' AND json_extract(citation_counts_json, '$.mismatch') > 0")
    if verdict:
        where.append("verdict = ?")
        params.append(verdict)
    if batch:
        where.append("batch = ?")
        params.append(batch)
    clause = f"WHERE {' AND '.join(where)}" if where else ""
    with get_connection(db_path) as conn:
        init_ai_detection_tables(conn)
        total = conn.execute(f"SELECT COUNT(*) AS n FROM aid_analyses {clause}", params).fetchone()["n"]
        rows = conn.execute(
            f"""
            SELECT * FROM aid_analyses {clause}
            ORDER BY CASE WHEN status IN ('queued', 'running') THEN 0 ELSE 1 END,
                     CASE overall_band WHEN 'elevated' THEN 0 WHEN 'moderate' THEN 1 WHEN 'low' THEN 2 ELSE 3 END,
                     COALESCE(flagged_share, 0) DESC, citation_flag DESC,
                     COALESCE(overall_score, -1) DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, (page - 1) * page_size],
        )
        items = [_analysis(r) for r in rows]
    return {"total": total, "page": page, "page_size": page_size, "items": items}


def list_batches(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    """Named uploads, newest first, with how far each has got."""
    with get_connection(db_path) as conn:
        init_ai_detection_tables(conn)
        rows = conn.execute(
            """
            SELECT batch AS name, COUNT(*) AS total,
                   SUM(status IN ('done', 'failed')) AS finished,
                   SUM(status = 'done' AND overall_band IN ('moderate', 'elevated')) AS likely_ai
            FROM aid_analyses WHERE batch IS NOT NULL GROUP BY batch ORDER BY MAX(id) DESC
            """
        )
        return [dict(r) for r in rows]


def delete_analysis(analysis_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> tuple[str, str | None]:
    """Delete an analysis with its sections, passages and references, unless it is running right now.

    Returns (outcome, file path to delete): outcome is "deleted", "missing" or "running". Uploads are stored by
    content, so one file can back several analyses: its path is returned only when no other analysis still uses it."""
    with get_connection(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT status, file_path FROM aid_analyses WHERE id = ?", (analysis_id,)).fetchone()
        if row is None:
            return "missing", None
        if row["status"] == STATUS_RUNNING:
            return "running", None
        conn.execute("DELETE FROM aid_analyses WHERE id = ?", (analysis_id,))  # children go by ON DELETE CASCADE
        path = row["file_path"]
        if path and conn.execute("SELECT 1 FROM aid_analyses WHERE file_path = ? LIMIT 1", (path,)).fetchone():
            path = None
        return "deleted", path


def purge_text_older_than(days: int, db_path: Path | str = DEFAULT_DB_PATH) -> list[str]:
    """Drop stored manuscript text (keep scores) for analyses older than ``days``. Returns file paths to delete."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, file_path FROM aid_analyses WHERE text_purged = 0 AND created_at < datetime('now', ?)",
            (f"-{int(days)} days",),
        ).fetchall()
        ids = [r["id"] for r in rows]
        if ids:
            marks = ",".join("?" * len(ids))
            conn.execute(f"UPDATE aid_sections SET text = NULL WHERE analysis_id IN ({marks})", ids)
            conn.execute(f"UPDATE aid_citations SET raw_text = '' WHERE analysis_id IN ({marks})", ids)
            conn.execute(
                f"UPDATE aid_analyses SET text_purged = 1, file_path = NULL, pending_refs_json = NULL WHERE id IN ({marks})", ids
            )
        # Uploads are stored by content: a newer analysis of the same file still needs it (to re-run, or if queued).
        paths = {r["file_path"] for r in rows if r["file_path"]}
        return sorted(
            p for p in paths
            if not conn.execute("SELECT 1 FROM aid_analyses WHERE file_path = ? LIMIT 1", (p,)).fetchone()
        )


# ---------------------------------------------------------------------------------------------------------------
# Baselines
# ---------------------------------------------------------------------------------------------------------------

def list_baselines(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    with get_connection(db_path) as conn:
        init_ai_detection_tables(conn)
        rows = conn.execute("SELECT * FROM aid_baselines ORDER BY created_at DESC, discipline, section_type")
        return [_decode(r, "stats_json", "thresholds_json") for r in rows]


def get_active_baseline(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    """All rows of the most recently created baseline version (empty if none has been built yet)."""
    with get_connection(db_path) as conn:
        init_ai_detection_tables(conn)
        latest = conn.execute("SELECT version FROM aid_baselines ORDER BY id DESC LIMIT 1").fetchone()
        if not latest:
            return []
        rows = conn.execute("SELECT * FROM aid_baselines WHERE version = ?", (latest["version"],))
        return [_decode(r, "stats_json", "thresholds_json") for r in rows]


def save_baseline(rows: list[dict[str, Any]], db_path: Path | str = DEFAULT_DB_PATH) -> None:
    """Insert (or replace) the rows of one baseline version; the newest version becomes the active one."""
    with get_connection(db_path) as conn:
        init_ai_detection_tables(conn)
        for r in rows:
            conn.execute(
                "DELETE FROM aid_baselines WHERE version = ? AND discipline = ? AND section_type = ?",
                (r["version"], r.get("discipline", "all"), r.get("section_type", "all")),
            )
            conn.execute(
                """
                INSERT INTO aid_baselines (version, discipline, section_type, n_docs, n_chunks, stats_json, thresholds_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (r["version"], r.get("discipline", "all"), r.get("section_type", "all"), r.get("n_docs", 0),
                 r.get("n_chunks", 0), json.dumps(r.get("stats", {})), json.dumps(r.get("thresholds", {}))),
            )
