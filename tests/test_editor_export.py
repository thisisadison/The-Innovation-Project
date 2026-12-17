"""Unit and integration tests for Editorial Manager CRUD, DOI lookup, inline WeChat, and 16-sheet Excel export."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api.deps import get_db_path
from backend.db.database import init_db
from backend.main import create_app
from backend.services.publications.editor import extract_dois_from_text
from backend.services.publications.importer import import_excel_workbook
from tests.test_publications import _create_sample_workbook


def _setup_client_with_sample(tmp_path: Path) -> tuple[TestClient, Path]:
    db_path = tmp_path / "editor_test.db"
    init_db(db_path)
    xlsx_path = _create_sample_workbook(tmp_path / "seed.xlsx")
    import_excel_workbook(xlsx_path, db_path=db_path)

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    return TestClient(app), db_path


def test_extract_dois_from_mixed_text() -> None:
    raw = """
    1. https://doi.org/10.1016/j.xinn.2026.100801.
    2. 10.59717/j.xinn-life.2026.100021;
    Duplicate: https://dx.doi.org/10.1016/J.XINN.2026.100801
    """
    dois = extract_dois_from_text(raw)
    assert dois == [
        "10.1016/j.xinn.2026.100801",
        "10.59717/j.xinn-life.2026.100021",
    ]


def test_editorial_crud_and_inline_wechat_and_batch(tmp_path: Path) -> None:
    client, _ = _setup_client_with_sample(tmp_path)

    # 1. Create single paper with Virtual Collections
    create_resp = client.post(
        "/api/dashboard/publications",
        json={
            "journal_code": "XINN",
            "volume": 7,
            "issue": 2,
            "issue_date": "2026-06-15",
            "is_planned": False,
            "title": "Next-Generation Ocean Carbon Capture",
            "chinese_title": "新一代海洋碳捕集技术",
            "category": "Article",
            "doi": "https://doi.org/10.1016/j.xinn.2026.100999",
            "discipline_raw": "Geoscience | Energy",
            "collection_codes": ["I", "II"],
            "wechat_status": "pending",
        },
    )
    assert create_resp.status_code == 200
    pub = create_resp.json()["publication"]
    pub_id = pub["id"]
    assert pub["doi"] == "10.1016/j.xinn.2026.100999"
    assert pub["collection_codes"] == ["I", "II"]
    assert pub["wechat_status"] == "pending"

    # Duplicate DOI rejected
    dup_resp = client.post(
        "/api/dashboard/publications",
        json={
            "journal_code": "XINN",
            "volume": 7,
            "issue": 2,
            "issue_date": "2026-06-15",
            "title": "Duplicate Attempt",
            "doi": "10.1016/j.xinn.2026.100999",
        },
    )
    assert dup_resp.status_code == 422

    # 2. Inline Quick WeChat Promote
    patch_resp = client.patch(
        f"/api/dashboard/publications/{pub_id}/wechat",
        json={"wechat_status": "promoted", "wechat_date": "2026-06-18"},
    )
    assert patch_resp.status_code == 200
    updated_wc = patch_resp.json()["publication"]
    assert updated_wc["wechat_status"] == "promoted"
    assert updated_wc["wechat_date"] == "2026-06-18"
    assert updated_wc["wechat_lag_days"] == 3

    # 3. Full Edit (update title & Virtual Collections)
    put_resp = client.put(
        f"/api/dashboard/publications/{pub_id}",
        json={
            "journal_code": "XINN",
            "volume": 7,
            "issue": 2,
            "issue_date": "2026-06-15",
            "title": "Next-Generation Ocean Carbon Capture (Revised)",
            "chinese_title": "新一代海洋碳捕集技术（修订）",
            "category": "Review",
            "doi": "10.1016/j.xinn.2026.100999",
            "collection_codes": ["I"],
            "wechat_status": "promoted",
            "wechat_date": "2026-06-18",
        },
    )
    assert put_resp.status_code == 200
    edited = put_resp.json()["publication"]
    assert edited["category"] == "Review"
    assert edited["macro_category"] == "Review & Synthesis"
    assert edited["collection_codes"] == ["I"]

    # 4. Batch Create Issue (1 new + 1 duplicate skipped)
    batch_resp = client.post(
        "/api/dashboard/publications/batch",
        json={
            "items": [
                {
                    "journal_code": "TIL",
                    "volume": 2,
                    "issue": 1,
                    "issue_date": "2026-07-01",
                    "title": "Synthetic Biology Breakthrough",
                    "category": "Article",
                    "doi": "10.59717/j.xinn-life.2026.100555",
                    "wechat_status": "pending",
                },
                {
                    "journal_code": "XINN",
                    "volume": 7,
                    "issue": 2,
                    "issue_date": "2026-06-15",
                    "title": "Duplicate In Batch",
                    "doi": "10.1016/j.xinn.2026.100999",
                },
            ]
        },
    )
    assert batch_resp.status_code == 200
    b_data = batch_resp.json()
    assert b_data["created_count"] == 1
    assert b_data["skipped_count"] == 1

    # 5. Delete single paper
    del_resp = client.delete(f"/api/dashboard/publications/{pub_id}")
    assert del_resp.status_code == 200
    assert client.get(f"/api/dashboard/publications/{pub_id}").status_code == 404


def test_master_excel_export_round_trip(tmp_path: Path) -> None:
    client, _ = _setup_client_with_sample(tmp_path)

    # Add a planned paper + Virtual Collection tags via web editor before exporting
    resp_add = client.post(
        "/api/dashboard/publications",
        json={
            "journal_code": "TIL",
            "volume": 2,
            "issue": 2,
            "issue_date": "2026-12-01",
            "is_planned": True,
            "title": "Planned Genomics Review",
            "chinese_title": "基因组学计划综述",
            "category": "Review",
            "doi": "10.59717/j.xinn-life.2026.100888",
            "collection_codes": ["I", "II"],
            "wechat_status": "pending",
        },
    )
    assert resp_add.status_code == 200

    # Export clean styled Master Excel (.xlsx)
    exp_resp = client.get("/api/dashboard/export.xlsx")
    assert exp_resp.status_code == 200
    assert "spreadsheetml.sheet" in exp_resp.headers["content-type"]

    exported_path = tmp_path / "exported_master.xlsx"
    exported_path.write_bytes(exp_resp.content)

    # Re-import exported workbook into a brand-new SQLite DB -> 100% exact reconciliation & 0 anomalies!
    rt_db = tmp_path / "round_trip.db"
    summary = import_excel_workbook(exported_path, db_path=rt_db)
    assert summary.journal_count == 2
    assert summary.publication_count == 4  # 3 seed + 1 added via web
    assert summary.collection_count == 2
    assert summary.collection_link_count == 5  # 3 seed + 2 added via web
    assert summary.matched_collection_links == 5
    assert summary.quality_issue_count == 0


def test_doi_lookup_endpoint_with_mocked_openalex(tmp_path: Path) -> None:
    client, _ = _setup_client_with_sample(tmp_path)

    class _FakeResp:
        status_code = 200

        def json(self):
            return {
                "results": [
                    {
                        "id": "https://openalex.org/W777",
                        "doi": "https://doi.org/10.1016/j.xinn.2026.100777",
                        "title": "AI-Guided Materials Discovery",
                        "publication_date": "2026-04-10",
                        "type": "article",
                        "biblio": {"volume": "7", "issue": "3"},
                        "primary_location": {"source": {"display_name": "The Innovation"}},
                        "cited_by_count": 12,
                        "counts_by_year": [{"year": 2026, "cited_by_count": 12}],
                        "fwci": 3.5,
                        "authorships": [{"countries": ["CN", "US"], "institutions": [{"display_name": "CAS"}]}],
                    }
                ]
            }

    with patch("backend.services.publications.editor.requests.get", return_value=_FakeResp()):
        r = client.post(
            "/api/dashboard/publications/lookup-doi",
            json={"text": "10.1016/j.xinn.2026.100777\n10.1016/j.xinn.2025.100001"},
        )
    assert r.status_code == 200
    data = r.json()
    assert data["count"] == 2
    first = data["items"][0]
    assert first["found"] is True
    assert first["title"] == "AI-Guided Materials Discovery"
    assert first["suggested_journal_code"] == "XINN"
    assert first["already_exists"] is False
    second = data["items"][1]
    assert second["already_exists"] is True


def test_editor_preserves_explicit_wechat_raw_on_unrelated_edit(tmp_path: Path) -> None:
    """Editing an explicitly marked NA/无 paper without changing WeChat status preserves wechat_raw."""
    from backend.db.database import get_connection

    client, db_path = _setup_client_with_sample(tmp_path)
    with get_connection(db_path) as conn:
        pid = conn.execute("SELECT id FROM publications LIMIT 1").fetchone()["id"]
        conn.execute(
            "UPDATE publications SET wechat_status = 'not_promoted', wechat_raw = '无', wechat_date = NULL WHERE id = ?",
            (pid,),
        )

    put_resp = client.put(
        f"/api/dashboard/publications/{pid}",
        json={
            "journal_code": "XINN",
            "volume": 6,
            "issue": 1,
            "issue_date": "2025-05-01",
            "title": "Edited Without Wiping WeChat Raw",
            "chinese_title": "修订标题",
            "category": "Article",
            "collection_codes": ["I"],
            "wechat_status": "not_promoted",
        },
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["publication"]["wechat_raw"] == "无"
