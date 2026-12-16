"""API tests for /api/ai-detection (inline job queue, temp database and storage)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api.deps import get_db_path
from backend.api.routers.ai_detection import get_job_queue
from backend.config import get_settings
from backend.db.database import init_db
from backend.main import create_app
from backend.services.ai_detection.jobs import InlineJobQueue
from backend.services.ai_detection.settings import get_ai_settings, load_settings
from backend.services.papers.repository import update_paper_status, upsert_batch_rows

FIXTURES = Path(__file__).parent / "fixtures" / "ai_detection"


@pytest.fixture()
def env(tmp_path: Path) -> tuple[TestClient, Path, Path]:
    db_path = tmp_path / "test.db"
    init_db(db_path)
    app_settings = replace(get_settings(), project_root=tmp_path, downloads_dir=tmp_path / "downloads")
    ai_settings = replace(load_settings(), storage_dir=tmp_path / "ai_store")
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    app.dependency_overrides[get_settings] = lambda: app_settings
    app.dependency_overrides[get_ai_settings] = lambda: ai_settings
    app.dependency_overrides[get_job_queue] = lambda: InlineJobQueue()
    return TestClient(app), db_path, tmp_path


def test_upload_text_file_and_fetch_scorecard(env: tuple[TestClient, Path, Path]) -> None:
    client, _, _ = env
    data = (FIXTURES / "ai_style.txt").read_bytes()
    resp = client.post("/api/ai-detection/analyses", files={"file": ("paper.txt", data, "text/plain")},
                       data={"discipline": "ecology"})
    assert resp.status_code == 202
    created = resp.json()
    assert created["status"] == "done"  # inline queue runs synchronously

    detail = client.get(f"/api/ai-detection/analyses/{created['id']}").json()
    assert detail["overall_band"] == "elevated"
    assert detail["discipline"] == "ecology"
    assert detail["detector_versions"]["stylometry"] == "stylometry-v1"
    intro = next(s for s in detail["sections"] if s["section_type"] == "introduction")
    chunk = intro["chunks"][0]
    assert intro["text"][chunk["start_char"]:chunk["end_char"]].startswith("In the realm")
    assert "stylometry" in chunk["detector_scores"]


def test_json_text_endpoint_and_latex(env: tuple[TestClient, Path, Path]) -> None:
    client, _, _ = env
    body = {"text": r"\begin{document}\section{Introduction}" + "Plants grew. " * 40 + r"\end{document}",
            "source_type": "latex", "title": "LaTeX test"}
    created = client.post("/api/ai-detection/analyses/text", json=body).json()
    detail = client.get(f"/api/ai-detection/analyses/{created['id']}").json()
    assert detail["status"] == "done" and detail["source_type"] == "latex" and detail["title"] == "LaTeX test"
    assert detail["sections"][0]["section_type"] == "introduction"


def test_list_is_sorted_and_filterable(env: tuple[TestClient, Path, Path]) -> None:
    client, _, _ = env
    for name in ("human_style.txt", "ai_style.txt"):
        client.post("/api/ai-detection/analyses", files={"file": (name, (FIXTURES / name).read_bytes(), "text/plain")})
    page = client.get("/api/ai-detection/analyses").json()
    assert page["total"] == 2
    assert [i["overall_band"] for i in page["items"]] == ["elevated", "low"]  # highest risk first
    flagged = client.get("/api/ai-detection/analyses", params={"band": "elevated"}).json()
    assert flagged["total"] == 1 and flagged["items"][0]["filename"] == "ai_style.txt"


def test_upload_validation(env: tuple[TestClient, Path, Path]) -> None:
    client, _, _ = env
    assert client.post("/api/ai-detection/analyses", files={"file": ("x.docx", b"abc", "application/octet-stream")}).status_code == 400
    assert client.post("/api/ai-detection/analyses", files={"file": ("x.pdf", b"not a pdf", "application/pdf")}).status_code == 400
    assert client.post("/api/ai-detection/analyses", data={"text": "   "}).status_code == 400
    assert client.get("/api/ai-detection/analyses/999").status_code == 404


def test_from_downloads_queues_only_existing_pdfs(env: tuple[TestClient, Path, Path]) -> None:
    pymupdf = pytest.importorskip("pymupdf")
    client, db_path, tmp_path = env
    folder = tmp_path / "downloads" / "demo"
    folder.mkdir(parents=True)
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_textbox(pymupdf.Rect(50, 50, 550, 800), "Introduction\n\n" + "Prose about soil water and growth. " * 30)
    pdf.save(folder / "one.pdf")

    upsert_batch_rows("demo", [{"row_index": 0, "doi": "10.1000/one"}, {"row_index": 1, "doi": "10.1000/two"},
                               {"row_index": 2, "doi": "10.1000/three"}], db_path=db_path)
    update_paper_status("demo", "10.1000/one", download_status="downloaded", local_file="one.pdf", db_path=db_path)
    update_paper_status("demo", "10.1000/two", download_status="downloaded", local_file="missing.pdf", db_path=db_path)

    resp = client.post("/api/ai-detection/analyses/from-downloads", json={"batch_name": "demo"})
    assert resp.status_code == 202
    body = resp.json()
    assert len(body["queued"]) == 1
    assert {s["doi"] for s in body["skipped"]} == {"10.1000/two", "10.1000/three"}
    detail = client.get(f"/api/ai-detection/analyses/{body['queued'][0]['id']}").json()
    assert detail["doi"] == "10.1000/one" and detail["parser"] == "pymupdf"

    outside = client.post("/api/ai-detection/analyses/from-downloads", json={"batch_name": "demo", "folder": "../.."})
    assert outside.status_code == 400


def test_models_health_reports_detectors(env: tuple[TestClient, Path, Path]) -> None:
    client, _, tmp_path = env
    misconfigured = replace(load_settings(), storage_dir=tmp_path / "ai_store", detectors=("stylometry", "encoder"),
                            encoder_model="", encoder_backend="remote", encoder_url="")
    client.app.dependency_overrides[get_ai_settings] = lambda: misconfigured
    health = client.get("/api/ai-detection/health/models").json()
    assert health["profile"] == "laptop" and health["device"] == "cpu"
    status = {d["name"]: d for d in health["detectors"]}
    assert status["stylometry"]["available"] is True
    assert status["encoder"]["available"] is False
    assert "AI_ENCODER_URL" in status["encoder"]["reason"]
    assert health["calibrated"] is False
    assert client.get("/api/ai-detection/baselines").json() == []


def test_retention_purges_old_text(env: tuple[TestClient, Path, Path]) -> None:
    from backend.db.database import get_connection
    from backend.services.ai_detection import repository as repo

    client, db_path, _ = env
    created = client.post("/api/ai-detection/analyses", data={"text": "Some prose to analyse here. " * 30}).json()
    with get_connection(db_path) as conn:
        conn.execute("UPDATE aid_analyses SET created_at = datetime('now', '-40 days') WHERE id = ?", (created["id"],))
    paths = repo.purge_text_older_than(30, db_path)
    assert len(paths) == 1
    detail = client.get(f"/api/ai-detection/analyses/{created['id']}").json()
    assert detail["text_purged"] is True
    assert all(s["text"] is None for s in detail["sections"])
    assert detail["overall_score"] is not None  # scores are kept


def test_queue_orders_by_band_before_raw_score(env: tuple[TestClient, Path, Path]) -> None:
    # Thresholds differ by section type, so a Low paper can have a higher raw score than a Moderate one.
    import sqlite3

    client, db_path, _ = env
    ids = [client.post("/api/ai-detection/analyses", files={"file": (f"h{i}.txt", (FIXTURES / "human_style.txt").read_bytes(),
                                                                     "text/plain")}).json()["id"] for i in range(3)]
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE aid_analyses SET overall_band='low', overall_score=0.95 WHERE id=?", (ids[0],))
        conn.execute("UPDATE aid_analyses SET overall_band='moderate', overall_score=0.50 WHERE id=?", (ids[1],))
        conn.execute("UPDATE aid_analyses SET overall_band='low', overall_score=0.20, citation_flag=1 WHERE id=?", (ids[2],))
    page = client.get("/api/ai-detection/analyses").json()
    assert [i["id"] for i in page["items"]] == [ids[1], ids[2], ids[0]]


def test_models_health_reports_packaged_baseline(env: tuple[TestClient, Path, Path]) -> None:
    # No baseline installed in the database: analyses use the packaged one, so health must report it too. Its fusion
    # was fitted on stylometry + encoder, so with stylometry alone it is not usable (calibrated False).
    client, _, _ = env
    health = client.get("/api/ai-detection/health/models").json()
    from backend.services.ai_detection.pipeline import packaged_baseline

    assert health["baseline_version"] == packaged_baseline().version
    assert health["calibrated"] is False
