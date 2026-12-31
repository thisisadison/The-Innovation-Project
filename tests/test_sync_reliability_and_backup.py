"""Tests for sync reliability (partial/interrupted states) and automatic SQLite backups."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api.deps import get_db_path
from backend.api.routers.dashboard import _rotate_upload_archives
from backend.config import get_settings
from backend.db.backup import create_db_backup, ensure_daily_backup, get_backup_dir
from backend.db.database import get_connection, init_db
from backend.main import create_app
from backend.services.citations import sync as cit_sync
from backend.services.cns import sync as cns_sync
from backend.services.promotion import sync as promo_sync
from backend.services.publications.importer import ImportSummary


def _seed_single_doi(db_path: Path, doi: str = "10.1016/j.xinn.2025.100001") -> None:
    init_db(db_path)
    with get_connection(db_path) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO journals (name, short_code) VALUES (?, ?)",
            ("The Innovation", "TII"),
        )
        journal_id = conn.execute("SELECT id FROM journals WHERE short_code = 'TII'").fetchone()["id"]
        conn.execute(
            """
            INSERT INTO publications (
                journal_id, journal_name, journal_code, sheet_row, volume, issue,
                issue_date, title_raw, title, category, macro_category, wechat_status, doi
            ) VALUES (?, 'The Innovation', 'TII', 1, 6, 1, '2025-01-01', 'Sample Paper', 'Sample Paper', 'Article', 'Original Research', 'Not Pushed', ?)
            """,
            (journal_id, doi),
        )


def test_citation_substep_failure_marks_partial_and_schedules_retry(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "innovation.db"
    _seed_single_doi(db_path)

    settings = SimpleNamespace(
        openalex_api_key=None,
        unpaywall_email=None,
        auto_sync_time="00:00",
        auto_sync_tz_offset_hours=0,
    )
    monkeypatch.setattr(cit_sync, "get_settings", lambda: settings)

    fake_work = {
        "10.1016/j.xinn.2025.100001": {
            "doi": "10.1016/j.xinn.2025.100001",
            "openalex_id": "https://openalex.org/W1",
            "cited_by_count": 5,
            "counts_by_year_json": '{"2025": 5}',
            "fwci": 1.2,
            "countries_json": '["CN"]',
            "institutions_json": '["CAS"]',
            "authors_json": "[]",
            "topic_id": "T1",
            "topic_name": "AI",
            "field_name": "Computer Science",
            "is_international": 0,
            "is_multi_country": 0,
            "matched": 1,
            "source": "openalex",
        }
    }

    with (
        patch.object(cit_sync, "_fetch_openalex_batch", return_value=fake_work),
        patch.object(cit_sync, "sync_weekly_paper_citations", side_effect=RuntimeError("OpenAlex timeout")),
        patch.object(cit_sync, "sync_core_impact_factor_citations", return_value=None),
    ):
        res = cit_sync.start_citation_sync(db_path=db_path, background=False)

    assert res["status"] == "partial"
    assert "warnings" in res and "weekly_citations" in res["warnings"][0]

    with get_connection(db_path) as conn:
        row = conn.execute("SELECT status, error_message, finished_at FROM citation_sync_runs WHERE id = ?", (res["run_id"],)).fetchone()
    assert row["status"] == "partial"
    assert "weekly_citations" in (row["error_message"] or "")
    assert row["finished_at"] is not None

    # Within 1-hour cooldown, scheduler waits
    assert cit_sync._should_run_daily_sync(db_path) is False

    # After 2 hours, partial run does NOT satisfy today's completed slot, so retry triggers
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE citation_sync_runs SET finished_at = datetime('now', '-2 hours') WHERE id = ?",
            (res["run_id"],),
        )
    assert cit_sync._should_run_daily_sync(db_path) is True


def test_close_interrupted_runs_all_three_engines(tmp_path: Path) -> None:
    db_path = tmp_path / "innovation.db"
    init_db(db_path)

    with get_connection(db_path) as conn:
        conn.execute("INSERT INTO citation_sync_runs (status, total_dois, source) VALUES ('running', 10, 'openalex')")
        conn.execute(
            "INSERT INTO citation_sync_runs (status, total_dois, source, finished_at) VALUES ('completed', 10, 'openalex', datetime('now'))"
        )
        conn.execute("INSERT INTO cns_sync_runs (status, step_label, progress_pct) VALUES ('running', 'Step 1', 10)")
        conn.execute(
            "INSERT INTO cns_sync_runs (status, step_label, progress_pct, finished_at) VALUES ('completed', 'Done', 100, datetime('now'))"
        )
        conn.execute("INSERT INTO promo_sync_runs (status, stage) VALUES ('running', 'altmetric')")
        conn.execute("INSERT INTO promo_sync_runs (status, finished_at) VALUES ('completed', datetime('now'))")

    assert cit_sync.close_interrupted_citation_runs(db_path) == 1
    assert cns_sync.close_interrupted_cns_runs(db_path) == 1
    assert promo_sync.close_interrupted_promo_runs(db_path) == 1

    with get_connection(db_path) as conn:
        cit_statuses = [r["status"] for r in conn.execute("SELECT status FROM citation_sync_runs ORDER BY id").fetchall()]
        cns_statuses = [r["status"] for r in conn.execute("SELECT status FROM cns_sync_runs ORDER BY id").fetchall()]
        promo_statuses = [r["status"] for r in conn.execute("SELECT status FROM promo_sync_runs ORDER BY id").fetchall()]
        cit_finished = conn.execute("SELECT finished_at FROM citation_sync_runs WHERE status = 'interrupted'").fetchone()["finished_at"]
        cns_finished = conn.execute("SELECT finished_at FROM cns_sync_runs WHERE status = 'interrupted'").fetchone()["finished_at"]
        promo_row = conn.execute("SELECT stage, finished_at FROM promo_sync_runs WHERE status = 'interrupted'").fetchone()

    assert cit_statuses == ["interrupted", "completed"]
    assert cns_statuses == ["interrupted", "completed"]
    assert promo_statuses == ["interrupted", "completed"]
    assert cit_finished is not None
    assert cns_finished is not None
    assert promo_row["stage"] is None
    assert promo_row["finished_at"] is not None


def test_promotion_stage_failure_marks_partial_or_failed_and_retries(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "innovation.db"
    _seed_single_doi(db_path)

    settings = SimpleNamespace(
        openalex_api_key=None,
        unpaywall_email=None,
        altmetric_api_key=None,
        altmetric_api_secret=None,
        auto_sync_time="00:00",
        auto_sync_tz_offset_hours=0,
    )
    monkeypatch.setattr(promo_sync, "get_settings", lambda: settings)

    # Partial failure: crossref succeeds, openalex raises
    with (
        patch.object(promo_sync, "fetch_crossref_dates", return_value={"10.1016/j.xinn.2025.100001": "2025-01-01"}),
        patch.object(promo_sync.openalex_src, "fetch_online_dates", side_effect=RuntimeError("OpenAlex down")),
    ):
        res_partial = promo_sync.start_promotion_sync(db_path, stages=("crossref", "openalex"), background=False)

    assert res_partial["status"] == "partial"
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT status, error_message FROM promo_sync_runs WHERE id = ?", (res_partial["run_id"],)).fetchone()
    assert row["status"] == "partial"
    assert "openalex" in (row["error_message"] or "")

    # Within 1-hour cooldown, scheduler waits
    assert promo_sync._should_run_promotion_sync(db_path, interval_hours=24.0) is False

    # After 2 hours, partial run does NOT block retry
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE promo_sync_runs SET finished_at = datetime('now', '-2 hours') WHERE id = ?",
            (res_partial["run_id"],),
        )
    assert promo_sync._should_run_promotion_sync(db_path, interval_hours=24.0) is True

    # Full failure: single requested stage raises
    with patch.object(promo_sync, "fetch_crossref_dates", side_effect=RuntimeError("Crossref down")):
        res_failed = promo_sync.start_promotion_sync(db_path, stages=("crossref",), background=False)

    assert res_failed["status"] == "failed"
    with get_connection(db_path) as conn:
        row_f = conn.execute("SELECT status, error_message FROM promo_sync_runs WHERE id = ?", (res_failed["run_id"],)).fetchone()
    assert row_f["status"] == "failed"
    assert "crossref" in (row_f["error_message"] or "")


def test_sqlite_backup_integrity_rotation_and_daily_idempotence(tmp_path: Path) -> None:
    db_path = tmp_path / "innovation.db"
    _seed_single_doi(db_path)

    # Confirm WAL mode + live data are copied cleanly without leaving .tmp files
    base_time = datetime(2026, 12, 22, 8, 0, 0, tzinfo=timezone.utc)
    first = ensure_daily_backup(db_path, keep=3, now=base_time)
    assert first is not None and first.exists()
    assert first.name.endswith("_daily.db")

    # Verify SQLite integrity and copied row
    bconn = sqlite3.connect(str(first))
    try:
        assert bconn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert bconn.execute("SELECT COUNT(*) FROM publications").fetchone()[0] == 1
    finally:
        bconn.close()

    # Same-day call is idempotent
    second = ensure_daily_backup(db_path, keep=3, now=base_time + timedelta(hours=2))
    assert second == first

    # Rotation trims only the matching reason bucket
    keep_pre = create_db_backup(db_path, reason="pre_upload", keep=2, now=base_time)
    assert keep_pre is not None
    for i in range(1, 5):
        create_db_backup(db_path, reason="daily", keep=3, now=base_time + timedelta(days=i))

    backup_dir = get_backup_dir(db_path)
    daily_files = sorted(backup_dir.glob("*_daily.db"))
    pre_files = sorted(backup_dir.glob("*_pre_upload.db"))
    tmp_files = list(backup_dir.glob("*.tmp"))

    assert len(daily_files) == 3
    assert len(pre_files) == 1
    assert tmp_files == []


def test_upload_endpoint_creates_pre_upload_backup(tmp_path: Path) -> None:
    db_path = tmp_path / "innovation.db"
    _seed_single_doi(db_path)

    override_settings = SimpleNamespace(data_dir=tmp_path)
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    app.dependency_overrides[get_settings] = lambda: override_settings

    fake_summary = ImportSummary(
        filename="test.xlsx",
        collecting_date="2026-12-22",
        journal_count=1,
        publication_count=1,
        collection_count=0,
        collection_link_count=0,
        matched_collection_links=0,
        quality_issue_count=0,
    )

    with patch("backend.api.routers.dashboard.import_excel_workbook", return_value=fake_summary):
        client = TestClient(app)
        resp = client.post(
            "/api/dashboard/import",
            files={"file": ("test.xlsx", b"PK\x03\x04fake-xlsx-bytes", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )

    assert resp.status_code == 200
    payload = resp.json()
    assert payload["status"] == "ok"
    assert payload["backup_file"] is not None
    assert payload["backup_file"].endswith("_pre_upload.db")
    assert (get_backup_dir(db_path) / payload["backup_file"]).exists()


def test_upload_archive_rotation_caps_stored_workbooks(tmp_path: Path) -> None:
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True)
    for i in range(1, 6):
        (upload_dir / f"2026120{i}_120000_master.xlsx").write_bytes(b"xlsx")

    _rotate_upload_archives(upload_dir, keep=3)
    remaining = sorted(p.name for p in upload_dir.glob("*.xlsx"))
    assert remaining == [
        "20261203_120000_master.xlsx",
        "20261204_120000_master.xlsx",
        "20261205_120000_master.xlsx",
    ]
