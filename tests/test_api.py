"""Smoke tests for the FastAPI scaffold and paper repository."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.deps import get_db_path
from backend.db.database import init_db
from backend.main import create_app
from backend.services.papers.repository import upsert_batch_rows


def _make_client(tmp_path: Path) -> tuple[TestClient, Path]:
    db_path = tmp_path / "test.db"
    init_db(db_path)
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    return TestClient(app), db_path


def test_health(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_papers_batches_and_summary(tmp_path: Path) -> None:
    client, db_path = _make_client(tmp_path)
    upsert_batch_rows(
        "demo",
        [
            {"row_index": 0, "doi": "10.1000/test-1", "title": "Paper One", "year": 2025},
            {"row_index": 1, "doi": "10.1000/test-2", "title": "Paper Two", "year": 2026},
        ],
        db_path=db_path,
    )

    batches = client.get("/api/papers/batches")
    assert batches.status_code == 200
    data = batches.json()
    assert len(data) == 1
    assert data[0]["batch_name"] == "demo"
    assert data[0]["total"] == 2

    summary = client.get("/api/papers/batches/demo/summary")
    assert summary.status_code == 200
    assert summary.json()["status_counts"] == {"pending": 2}

    papers = client.get("/api/papers/batches/demo")
    assert papers.status_code == 200
    assert len(papers.json()) == 2


def test_app_static_assets_disable_stale_cache(tmp_path: Path) -> None:
    """HTML, JS, and CSS must revalidate on every load so git-pulled UI updates never mix old JS with new HTML."""
    client, _ = _make_client(tmp_path)
    for asset_path in ("/", "/js/i18n.js", "/js/app.js", "/css/styles.css"):
        resp = client.get(asset_path)
        assert resp.status_code == 200
        assert resp.headers.get("cache-control") == "no-cache, must-revalidate"


def test_weekly_brief_endpoint(tmp_path: Path) -> None:
    """Verify /api/dashboard/weekly-brief aggregates spikes, gaps, CNS papers, and WeChat queue cleanly."""
    from backend.db.database import get_connection

    client, db_path = _make_client(tmp_path)
    with get_connection(db_path) as conn:
        jid = conn.execute(
            "INSERT INTO journals (name, short_code, display_order, is_flagship) VALUES ('The Innovation', 'XINN', 1, 1)"
        ).lastrowid
        conn.executemany(
            """
            INSERT INTO publications (
                journal_id, journal_name, journal_code, sheet_row, volume, issue,
                issue_date, issue_year, issue_month, is_planned,
                title_raw, title, category, macro_category, doi, wechat_status
            ) VALUES (?, 'The Innovation', 'XINN', ?, 7, 1, '2026-12-01', 2026, 12, 0, ?, ?, 'Article', 'Original Research', ?, 'pending')
            """,
            [
                (jid, 1, "Brief Paper 1", "Brief Paper 1", "10.1016/j.xinn.2026.9001"),
                (jid, 2, "Brief Paper 2", "Brief Paper 2", "10.1016/j.xinn.2026.9002"),
            ],
        )

    resp = client.get("/api/dashboard/weekly-brief?window=7d")
    assert resp.status_code == 200
    data = resp.json()
    assert data["window"] == "7d"
    assert "generated_at" in data
    assert "report_period" in data
    assert data["report_period"]["week_code"].startswith(str(data["report_period"]["iso_year"]) + "-W")
    assert 1 <= data["report_period"]["iso_week"] <= 53
    assert data["report_period"]["start_date"] <= data["report_period"]["end_date"]
    assert "freshness" in data
    assert data["summary"]["total_catalog_papers"] == 2
    assert "recent_papers_7d_count" in data["summary"]
    assert data["summary"]["wechat_pending_count"] == 2
    assert "wechat_recent_unpromoted_count" in data["summary"]
    assert {p["title"] for p in data["wechat_pending_queue"]} == {"Brief Paper 1", "Brief Paper 2"}
    assert isinstance(data["wechat_recent_unpromoted"], list)
    assert len(data["wechat_recent_unpromoted"]) == data["summary"]["wechat_recent_unpromoted_count"]
    assert data["rising_window_meta"]["mode"] == "uninitialized"
    assert data["rising_papers"] == []
    assert isinstance(data["global_gaps"], list)
    assert isinstance(data["cns_breakthroughs"], list)
