"""Unit and API integration tests for the Innovation publications parser and dashboard."""

from __future__ import annotations

from pathlib import Path

import openpyxl
from fastapi.testclient import TestClient

from backend.api.deps import get_db_path
from backend.config import PROJECT_ROOT
from backend.db.database import init_db
from backend.main import create_app
from backend.services.publications.importer import (
    import_excel_workbook,
    normalize_category,
    normalize_doi,
    parse_issue_date,
    parse_wechat,
)


def _create_sample_workbook(path: Path) -> Path:
    wb = openpyxl.Workbook()

    # Sheet 1: Virtual Collection
    vc = wb.active
    vc.title = "Virtual Collection"
    vc.append(["Order", "Virtual Collections", "Number of Row", "Papers", "JOURNAL", "Volume + Issue", "Items"])
    vc.append(["I", "Life Science (生命科学)", "Row 21-22", 2, "The Innovation (XINN)", "Volume 1 Issue 1", 2])
    vc.append(["II", "Medicine (医学)", "Row 25-25", 1, "The Innovation Life (TIL)", "Volume 1 Issue 1", 1])
    for _ in range(15):
        vc.append([])
    vc.append(["", "", "", "", "Collecting Date: 2026-12-02"])
    vc.append([])
    vc.append(["#", "Title--Life Science", "Category", "Source", "DOI--Click DOI", "Discipline", "WeChat", "中文标题"])
    vc.append(["I-1", "Paper Alpha", "Article", "Citation A", "https://doi.org/10.1016/j.xinn.2025.100001", "生命", 20250210, "论文甲"])
    vc.append(["I-2", "Paper Gamma", "Review", "Citation C", "https://doi.org/10.59717/j.xinn-life.2026.100001", "Life Science", 20260305, "论文丙"])
    vc.append([])
    vc.append(["#", "Title--Medicine", "Category", "Source", "DOI--Click DOI", "Discipline", "WeChat", "中文标题"])
    vc.append(["II-1", "Paper Alpha", "Article", "Citation A", "https://doi.org/10.1016/j.xinn.2025.100001", "医学", 20250210, "论文甲"])

    # Sheet 2: The Innovation
    xinn = wb.create_sheet("The Innovation")
    xinn.append(["Volume 6", "Issue 1", "Title", "Category", "Source", "DOI", "Discipline", "WeChat", "中文标题"])
    xinn.append(["Feb-1-2025", 1, "Paper <i>Alpha</i>", "Article", "Citation A", "https://doi.org/10.1016/j.xinn.2025.100001", "生命 | 医学", 20250210, "论文甲"])
    xinn.append([None, 2, "Paper Beta", "Reprot", "Citation B", "https://doi.org/10.1016/j.xinn.2025.100002.", "Medicine", "待推送", "论文乙"])

    # Sheet 3: The Innovation Life
    til = wb.create_sheet("The Innovation Life")
    til.append(["Volume 1", "Issue 1", "Title", "Category", "Source", "DOI", "Discipline", "WeChat", "中文标题"])
    til.append(["Mar-1-2026", 1, "Paper Gamma", "Review", "Citation C", "https://doi.org/10.59717/j.xinn-life.2026.100001", "Life Science", 20260305, "论文丙"])

    wb.save(path)
    return path


def _make_client(tmp_path: Path) -> tuple[TestClient, Path]:
    db_path = tmp_path / "test_pub.db"
    init_db(db_path)
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    return TestClient(app), db_path


def test_normalizers() -> None:
    doi, url, anom = normalize_doi("https://doi.org/10.59717/j.xinn - mater.2026.100197.")
    assert doi == "10.59717/j.xinn-mater.2026.100197"
    assert url == "https://doi.org/10.59717/j.xinn-mater.2026.100197"
    assert anom == "malformed_doi"

    cat, macro, typo = normalize_category("Reprot")
    assert (cat, macro, typo) == ("Report", "Original Research", True)

    iso, yr, mo, planned, d_anom = parse_issue_date("Feb-27-205")
    assert (iso, yr, mo, planned, d_anom) == ("2025-02-27", 2025, 2, False, "date_year_typo")

    iso2, yr2, mo2, planned2, d_anom2 = parse_issue_date("Dec-2026 (planned)")
    assert (iso2, yr2, mo2, planned2, d_anom2) == ("2026-12-01", 2026, 12, True, None)

    st, dt_str, lag, w_anom = parse_wechat(20250210, "2025-02-01")
    assert (st, dt_str, lag, w_anom) == ("promoted", "2025-02-10", 9, None)

    st2, dt_str2, lag2, _ = parse_wechat("待推送", "2025-02-01")
    assert (st2, dt_str2, lag2) == ("pending", None, None)


def test_full_dashboard_endpoints_and_upload(tmp_path: Path) -> None:
    client, db_path = _make_client(tmp_path)
    xlsx_path = _create_sample_workbook(tmp_path / "sample.xlsx")

    # Upload via API
    with xlsx_path.open("rb") as f:
        resp = client.post(
            "/api/dashboard/import",
            files={"file": ("sample.xlsx", f, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
    assert resp.status_code == 200
    summary = resp.json()["summary"]
    assert summary["journal_count"] == 2
    assert summary["publication_count"] == 3
    assert summary["collection_count"] == 2
    assert summary["matched_collection_links"] == 3
    assert summary["quality_issue_count"] >= 2  # malformed_doi + category_typo

    # Filters
    flt = client.get("/api/dashboard/filters").json()
    assert flt["has_data"] is True
    assert flt["years"] == [2025, 2026]

    # Overview
    ov = client.get("/api/dashboard/overview").json()
    assert ov["kpis"]["total_publications"] == 3
    assert ov["kpis"]["multi_collection_count"] == 1  # Paper Alpha in I & II
    assert ov["kpis"]["wechat_promoted_count"] == 2
    assert ov["kpis"]["wechat_pending_count"] == 1

    # Journals
    jr = client.get("/api/dashboard/journals").json()
    assert len(jr["journals"]) == 2
    assert jr["journals"][0]["short_code"] == "XINN"

    # Trends, Categories, Collections, WeChat, Quality
    assert len(client.get("/api/dashboard/trends").json()["annual"]) == 2
    assert client.get("/api/dashboard/categories").json()["total"] == 3
    cols = client.get("/api/dashboard/collections").json()
    assert len(cols["collections"]) == 2
    assert cols["top_overlaps"][0]["count"] == 1

    wc = client.get("/api/dashboard/wechat").json()
    assert wc["summary"]["pending"] == 1
    assert len(wc["pending_queue"]) == 1

    dq = client.get("/api/dashboard/quality").json()
    assert dq["total"] >= 2

    # Explorer & CSV Export
    pubs = client.get("/api/dashboard/publications", params={"q": "论文甲"}).json()
    assert pubs["total"] == 1
    assert pubs["items"][0]["title"] == "Paper Alpha"  # HTML <i> tag stripped

    csv_resp = client.get("/api/dashboard/publications/export.csv")
    assert csv_resp.status_code == 200
    assert "Paper Alpha" in csv_resp.text

    # Frontend HTML served at /
    html_resp = client.get("/")
    assert html_resp.status_code == 200
    assert "The Innovation" in html_resp.text


def test_real_master_workbook_if_present(tmp_path: Path) -> None:
    real_xlsx = PROJECT_ROOT / "data" / "innovation_publications.xlsx"
    if not real_xlsx.exists():
        return
    db_path = tmp_path / "real_check.db"
    summary = import_excel_workbook(real_xlsx, db_path=db_path)
    assert summary.journal_count == 15
    assert summary.publication_count == 2645
    assert summary.collection_count == 15
    assert summary.collection_link_count == 2936
    assert summary.matched_collection_links == 2936
