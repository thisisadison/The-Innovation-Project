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
