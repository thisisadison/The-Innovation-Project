"""SQLite persistence for Manuscript Ethics & Declarations Pre-Check."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from backend.db.database import DEFAULT_DB_PATH, get_connection
from backend.services.ethics.analyzer import compute_summary

VALID_STATUSES = {"pass", "review", "missing", "na"}


def init_ethics_tables(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS ethics_checks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            title TEXT NOT NULL,
            filename TEXT,
            source_type TEXT NOT NULL,
            origin_kind TEXT NOT NULL DEFAULT 'upload', -- upload | text | ai_detection
            origin_ai_id INTEGER,
            parser TEXT,
            word_count INTEGER NOT NULL DEFAULT 0,
            pass_count INTEGER NOT NULL DEFAULT 0,
            review_count INTEGER NOT NULL DEFAULT 0,
            missing_count INTEGER NOT NULL DEFAULT 0,
            na_count INTEGER NOT NULL DEFAULT 0,
            readiness TEXT NOT NULL DEFAULT 'needs_review',
            warnings_json TEXT NOT NULL DEFAULT '[]'
        );

        CREATE TABLE IF NOT EXISTS ethics_check_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            check_id INTEGER NOT NULL REFERENCES ethics_checks(id) ON DELETE CASCADE,
            position INTEGER NOT NULL,
            item_key TEXT NOT NULL,
            category TEXT NOT NULL,
            auto_status TEXT NOT NULL,
            editor_status TEXT,
            editor_note TEXT NOT NULL DEFAULT '',
            summary_en TEXT NOT NULL DEFAULT '',
            summary_zh TEXT NOT NULL DEFAULT '',
            evidence_json TEXT NOT NULL DEFAULT '[]',
            extracted_ids_json TEXT NOT NULL DEFAULT '[]',
            triggered_by_json TEXT NOT NULL DEFAULT '[]',
            UNIQUE(check_id, item_key)
        );

        CREATE INDEX IF NOT EXISTS idx_ethics_checks_created ON ethics_checks(created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_ethics_items_check ON ethics_check_items(check_id, position);
        """
    )


def _deserialize_check(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "title": row["title"],
        "filename": row["filename"],
        "source_type": row["source_type"],
        "origin_kind": row["origin_kind"],
        "origin_ai_id": row["origin_ai_id"],
        "parser": row["parser"],
        "word_count": row["word_count"],
        "pass_count": row["pass_count"],
        "review_count": row["review_count"],
        "missing_count": row["missing_count"],
        "na_count": row["na_count"],
        "readiness": row["readiness"],
        "warnings": json.loads(row["warnings_json"] or "[]"),
    }


def _deserialize_item(row: sqlite3.Row) -> dict[str, Any]:
    editor_status = row["editor_status"] or None
    auto_status = row["auto_status"]
    return {
        "item_key": row["item_key"],
        "position": row["position"],
        "category": row["category"],
        "auto_status": auto_status,
        "editor_status": editor_status,
        "effective_status": editor_status or auto_status,
        "editor_note": row["editor_note"] or "",
        "summary_en": row["summary_en"] or "",
        "summary_zh": row["summary_zh"] or "",
        "evidence": json.loads(row["evidence_json"] or "[]"),
        "extracted_ids": json.loads(row["extracted_ids_json"] or "[]"),
        "triggered_by": json.loads(row["triggered_by_json"] or "[]"),
    }


def save_check(
    *,
    title: str,
    filename: str | None,
    source_type: str,
    origin_kind: str,
    origin_ai_id: int | None,
    parser: str | None,
    warnings: list[str],
    items: list[dict[str, Any]],
    summary: dict[str, Any],
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        init_ethics_tables(conn)
        cur = conn.execute(
            """
            INSERT INTO ethics_checks (
                title, filename, source_type, origin_kind, origin_ai_id,
                parser, word_count, pass_count, review_count, missing_count,
                na_count, readiness, warnings_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                title[:220],
                filename,
                source_type,
                origin_kind,
                origin_ai_id,
                parser,
                int(summary.get("word_count") or 0),
                int(summary["pass_count"]),
                int(summary["review_count"]),
                int(summary["missing_count"]),
                int(summary["na_count"]),
                summary["readiness"],
                json.dumps(warnings, ensure_ascii=False),
            ),
        )
        check_id = int(cur.lastrowid)
        conn.executemany(
            """
            INSERT INTO ethics_check_items (
                check_id, position, item_key, category, auto_status,
                editor_status, editor_note, summary_en, summary_zh,
                evidence_json, extracted_ids_json, triggered_by_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    check_id,
                    int(it["position"]),
                    it["item_key"],
                    it["category"],
                    it["auto_status"],
                    None,
                    "",
                    it["summary_en"],
                    it["summary_zh"],
                    json.dumps(it.get("evidence") or [], ensure_ascii=False),
                    json.dumps(it.get("extracted_ids") or [], ensure_ascii=False),
                    json.dumps(it.get("triggered_by") or [], ensure_ascii=False),
                )
                for it in items
            ],
        )
        conn.commit()
    return get_check(check_id, db_path=db_path)  # type: ignore[return-value]


def get_check(check_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any] | None:
    with get_connection(db_path) as conn:
        init_ethics_tables(conn)
        row = conn.execute("SELECT * FROM ethics_checks WHERE id = ?", (check_id,)).fetchone()
        if not row:
            return None
        item_rows = conn.execute(
            """
            SELECT * FROM ethics_check_items
            WHERE check_id = ?
            ORDER BY position ASC, id ASC
            """,
            (check_id,),
        ).fetchall()
    data = _deserialize_check(row)
    data["items"] = [_deserialize_item(r) for r in item_rows]
    return data


def list_checks(
    *,
    limit: int = 50,
    offset: int = 0,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        init_ethics_tables(conn)
        total = int(conn.execute("SELECT COUNT(*) AS cnt FROM ethics_checks").fetchone()["cnt"])
        rows = conn.execute(
            """
            SELECT * FROM ethics_checks
            ORDER BY id DESC
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        ).fetchall()
    return {
        "total": total,
        "items": [_deserialize_check(r) for r in rows],
    }


def update_item_override(
    check_id: int,
    item_key: str,
    *,
    editor_status: str | None,
    editor_note: str | None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any] | None:
    norm_status = (editor_status or "").strip().lower() or None
    if norm_status is not None and norm_status not in VALID_STATUSES:
        raise ValueError(f"Invalid editor_status: {editor_status}")

    with get_connection(db_path) as conn:
        init_ethics_tables(conn)
        existing = conn.execute(
            "SELECT id, editor_note FROM ethics_check_items WHERE check_id = ? AND item_key = ?",
            (check_id, item_key),
        ).fetchone()
        if not existing:
            return None

        note_val = existing["editor_note"] if editor_note is None else str(editor_note)[:1000]
        conn.execute(
            """
            UPDATE ethics_check_items
            SET editor_status = ?, editor_note = ?
            WHERE check_id = ? AND item_key = ?
            """,
            (norm_status, note_val, check_id, item_key),
        )
        rows = conn.execute(
            "SELECT auto_status, editor_status FROM ethics_check_items WHERE check_id = ?",
            (check_id,),
        ).fetchall()
        summary = compute_summary([dict(r) for r in rows])
        conn.execute(
            """
            UPDATE ethics_checks
            SET pass_count = ?, review_count = ?, missing_count = ?, na_count = ?,
                readiness = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (
                summary["pass_count"],
                summary["review_count"],
                summary["missing_count"],
                summary["na_count"],
                summary["readiness"],
                check_id,
            ),
        )
        conn.commit()
    return get_check(check_id, db_path=db_path)


def delete_check(check_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> bool:
    with get_connection(db_path) as conn:
        init_ethics_tables(conn)
        cur = conn.execute("DELETE FROM ethics_checks WHERE id = ?", (check_id,))
        conn.commit()
        return cur.rowcount > 0


def list_reusable_ai_analyses(
    *,
    limit: int = 40,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    with get_connection(db_path) as conn:
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'aid_analyses'"
        ).fetchone()
        if not exists:
            return []
        rows = conn.execute(
            """
            SELECT a.id, a.created_at, a.title, a.filename, a.source_type, a.status,
                   a.word_count, a.file_path,
                   (SELECT COUNT(*) FROM aid_sections s WHERE s.analysis_id = a.id AND TRIM(COALESCE(s.text, '')) != '') AS section_count
            FROM aid_analyses a
            ORDER BY a.id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    out: list[dict[str, Any]] = []
    for r in rows:
        fp_raw = r["file_path"]
        has_file = bool(fp_raw and Path(fp_raw).is_file())
        if not has_file and int(r["section_count"] or 0) == 0:
            continue
        out.append(
            {
                "id": r["id"],
                "created_at": r["created_at"],
                "title": r["title"] or r["filename"] or f"Analysis #{r['id']}",
                "filename": r["filename"],
                "source_type": r["source_type"],
                "status": r["status"],
                "word_count": int(r["word_count"] or 0),
                "has_file": has_file,
            }
        )
    return out
