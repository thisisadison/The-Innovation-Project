"""Unit and API integration tests for the Innovation publications parser and dashboard."""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from pathlib import Path

import openpyxl
from fastapi.testclient import TestClient

from backend.api.deps import get_db_path
from backend.config import PROJECT_ROOT, get_settings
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
    test_settings = replace(get_settings(), data_dir=tmp_path, db_path=db_path)
    app.dependency_overrides[get_db_path] = lambda: db_path
    app.dependency_overrides[get_settings] = lambda: test_settings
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
    tr = client.get("/api/dashboard/trends").json()
    assert len(tr["annual"]) == 2
    assert len(tr["monthly"]) == 2
    assert tr["monthly"][0]["mom_growth_pct"] is None
    assert isinstance(tr["monthly"][1]["mom_growth_pct"], (int, float))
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


def test_hardened_importer_column_shifts_and_bad_upload_guard(tmp_path: Path) -> None:
    client, db_path = _make_client(tmp_path)

    # 1. Seed initial valid workbook
    base_xlsx = _create_sample_workbook(tmp_path / "base.xlsx")
    import_excel_workbook(base_xlsx, db_path=db_path)
    assert client.get("/api/dashboard/overview").json()["kpis"]["total_publications"] == 3

    # 2. Upload an accidental wrong Excel (e.g. flat scratch sheet) -> must return 422 AND preserve DB!
    wrong_wb = openpyxl.Workbook()
    ws = wrong_wb.active
    ws.title = "RandomSheet"
    ws.append(["doi", "title"])
    ws.append(["10.1000/random", "Not a master catalog"])
    wrong_path = tmp_path / "wrong.xlsx"
    wrong_wb.save(wrong_path)

    with wrong_path.open("rb") as f:
        bad_resp = client.post(
            "/api/dashboard/import",
            files={"file": ("wrong.xlsx", f, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
    assert bad_resp.status_code == 422
    # Existing 3 publications must remain untouched
    assert client.get("/api/dashboard/overview").json()["kpis"]["total_publications"] == 3

    # 3. Workbook with shifted/extra columns, plural 'Virtual Collections', Vol./No. headers, scratch sheet & new journal
    mut_wb = openpyxl.Workbook()
    vc = mut_wb.active
    vc.title = "Virtual Collections"
    vc.append(["Order", "Virtual Collections", "Number of Row", "Papers", "JOURNAL", "Volume + Issue", "Items"])
    vc.append(["I", "Climate (气候)", "Row 5-5", 1, "The Innovation Climate (TICL)", "Volume 1 Issue 1", 1])
    vc.append([])
    vc.append(["#", "Extra Col", "Title--Climate", "Category", "Extra Notes", "DOI--Fulltext"])
    vc.append(["I-1", "x", "Shifted Columns Paper", "Letter", "note", "https://doi.org/10.59717/j.xinn-clim.2027.100001"])

    notes = mut_wb.create_sheet("Editor Notes")
    notes.append(["Reminder", "Do not delete this tab"])

    jws = mut_wb.create_sheet("The Innovation Climate")
    # Extra columns inserted & reordered: Vol./No., 中文标题 moved early, Citations inserted before DOI
    jws.append(["Vol. 1", "No. 1", "中文标题", "Title", "Citations", "DOI", "Category", "WeChat", "Discipline"])
    jws.append(["Jan-15-2027", 1, "气候变暖论文", "Shifted Columns Paper", 42, "https://doi.org/10.59717/j.xinn-clim.2027.100001", "Letter", 20270110, "气候 | Geoscience"])

    mut_path = tmp_path / "mutated.xlsx"
    mut_wb.save(mut_path)

    summary = import_excel_workbook(mut_path, db_path=db_path)
    assert summary.journal_count == 1  # 'Editor Notes' scratch sheet skipped
    assert summary.publication_count == 1
    assert summary.collection_count == 1
    assert summary.matched_collection_links == 1

    ov = client.get("/api/dashboard/overview").json()["kpis"]
    assert ov["original_research_count"] == 1  # Letter -> Original Research
    assert ov["wechat_promoted_count"] == 1
    pubs = client.get("/api/dashboard/publications").json()["items"]
    assert pubs[0]["chinese_title"] == "气候变暖论文"
    assert pubs[0]["journal_code"] == "TICL"
    assert pubs[0]["doi"] == "10.59717/j.xinn-clim.2027.100001"


def _not_imported_issues(db_path: Path) -> list[dict]:
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        return [
            dict(r)
            for r in conn.execute("SELECT * FROM data_quality_issues WHERE issue_type = 'papers_not_imported'")
        ]


def test_journal_sheet_with_unreadable_header_raises_hygiene_error(tmp_path: Path) -> None:
    """A mistyped header ('Volume 1' where 'Issue 1' belongs) must not drop a journal silently."""
    path = _create_sample_workbook(tmp_path / "bad_header.xlsx")
    wb = openpyxl.load_workbook(path)
    wb["The Innovation Life"]["B1"] = "Volume 1"
    # Neither a scratch sheet that lists DOIs nor a journal sheet with no papers yet is an error
    notes = wb.create_sheet("Editor Notes")
    notes.append(["Check", "https://doi.org/10.1016/j.xinn.2025.100001"])
    wb.create_sheet("The Innovation Future").append(["Volume 1", "Volume 1", "Title", "Category", "Source", "DOI"])
    wb.save(path)

    db_path = tmp_path / "bad_header.db"
    summary = import_excel_workbook(path, db_path=db_path)
    assert summary.journal_count == 1
    assert summary.publication_count == 2

    issues = _not_imported_issues(db_path)
    assert len(issues) == 1
    assert issues[0]["severity"] == "error"
    assert issues[0]["sheet_name"] == "The Innovation Life"
    assert issues[0]["sheet_row"] == 1
    assert issues[0]["raw_value"] == "Volume 1 | Volume 1"
    assert issues[0]["message"].startswith("1 paper not imported")


def test_papers_above_first_readable_header_raise_hygiene_error(tmp_path: Path) -> None:
    path = _create_sample_workbook(tmp_path / "partial.xlsx")
    wb = openpyxl.load_workbook(path)
    til = wb["The Innovation Life"]
    til["B1"] = "Volume 1"
    til.append([None, 2, "Paper Without DOI Yet", "Review"])
    til.append(["Volume 1", "Issue 2", "Title", "Category", "Source", "DOI", "Discipline", "WeChat", "中文标题"])
    til.append(["Apr-1-2026", 1, "Paper Delta", "Review", "Citation D", "https://doi.org/10.59717/j.xinn-life.2026.100002"])
    wb.save(path)

    db_path = tmp_path / "partial.db"
    summary = import_excel_workbook(path, db_path=db_path)
    assert summary.journal_count == 2
    assert summary.publication_count == 3

    issues = _not_imported_issues(db_path)
    assert len(issues) == 1
    assert issues[0]["message"].startswith("2 papers not imported")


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
    assert summary.quality_issue_count == 18


def test_month_precision_filtering(tmp_path: Path) -> None:
    client, db_path = _make_client(tmp_path)
    xlsx_path = _create_sample_workbook(tmp_path / "sample_months.xlsx")
    import_excel_workbook(xlsx_path, db_path=db_path)

    filters = client.get("/api/dashboard/filters").json()
    assert filters["months"][0] == "2025-02"
    assert filters["months"][-1] == "2026-03"

    # Only Feb 2025 -> should match 2 XINN papers (not Mar 2026 TIL paper)
    ov_feb = client.get("/api/dashboard/overview?month_from=2025-02&month_to=2025-02").json()["kpis"]
    assert ov_feb["total_publications"] == 2
    assert ov_feb["year_span"] == "2025-02"

    # Only Mar 2026 -> should match 1 TIL paper
    ov_mar = client.get("/api/dashboard/overview?month_from=2026-03&month_to=2026-03").json()["kpis"]
    assert ov_mar["total_publications"] == 1
    assert ov_mar["active_journals"] == 1


def test_wechat_recent_unpromoted_30d_only(tmp_path: Path) -> None:
    from datetime import datetime, timedelta, timezone

    from backend.db.database import get_connection

    client, db_path = _make_client(tmp_path)
    init_db(db_path)
    today = datetime.now(timezone.utc).date()
    d_10d = (today - timedelta(days=10)).isoformat()
    d_60d = (today - timedelta(days=60)).isoformat()

    with get_connection(db_path) as conn:
        jid = conn.execute(
            "INSERT INTO journals (name, short_code, display_order, is_flagship, launch_year) VALUES ('The Innovation', 'XINN', 1, 1, 2020)"
        ).lastrowid
        rows = [
            (jid, 1, d_10d, today.year, today.month, 0, "Recent Unpromoted 10d", "not_promoted"),
            (jid, 2, d_60d, int(d_60d[:4]), int(d_60d[5:7]), 0, "Stale Unpromoted 60d", "not_promoted"),
            (jid, 3, d_10d, today.year, today.month, 1, "Planned Item", "not_promoted"),
        ]
        for j, rnum, idate, yr, mo, planned, title, wc_st in rows:
            conn.execute(
                """
                INSERT INTO publications (
                    journal_id, journal_name, journal_code, sheet_row, volume, issue,
                    issue_date, issue_year, issue_month, is_planned,
                    title_raw, title, category, macro_category, doi, wechat_status
                ) VALUES (?, 'The Innovation', 'XINN', ?, 7, 1, ?, ?, ?, ?, ?, ?, 'Article', 'Original Research', ?, ?)
                """,
                (j, rnum, idate, yr, mo, planned, title, title, f"10.1016/j.xinn.2026.5{rnum:04d}", wc_st),
            )

    with get_connection(db_path) as conn:  # an explicit NA is a decision; the blank cells above are not
        conn.execute("UPDATE publications SET wechat_raw = 'NA' WHERE title = 'Stale Unpromoted 60d'")

    wc = client.get("/api/dashboard/wechat").json()
    titles = [item["title"] for item in wc["recent_unpromoted"]]
    assert titles == ["Recent Unpromoted 10d"]
    s = wc["summary"]
    assert (s["not_promoted"], s["marked_not_promoted"], s["blank"]) == (3, 1, 2)
    # Blank cells are left out of the rate: 0 promoted out of the 1 paper with a WeChat entry
    assert (s["rate_pct"], s["recorded_rate_pct"]) == (0.0, 0.0)
    assert (wc["by_journal"][0]["blank"], wc["by_journal"][0]["total"]) == (2, 3)


def test_wechat_rate_consistent_across_overview_journals_collections_wechat_and_brief(tmp_path: Path) -> None:
    """Overview, Journal Scorecard, Collections, WeChat tab, and Weekly Brief use the exact same recorded-entry denominator."""
    from backend.db.database import get_connection
    from backend.services.dashboard.weekly_brief import get_weekly_brief
    from backend.services.publications.analytics import (
        DashboardFilter,
        get_collections,
        get_journal_comparison,
        get_overview,
        get_wechat_analytics,
    )

    db_path = tmp_path / "wechat_consistency.db"
    init_db(db_path)
    with get_connection(db_path) as conn:
        jid = conn.execute(
            "INSERT INTO journals (name, short_code, display_order, is_flagship, launch_year) VALUES ('The Innovation', 'XINN', 1, 1, 2020)"
        ).lastrowid
        cid = conn.execute(
            "INSERT INTO virtual_collections (code, display_order, name_raw, name_en, name_zh) VALUES ('I', 1, 'I Life & Health', 'Life & Health', '生命健康')"
        ).lastrowid
        # 2 promoted, 1 explicit NA, 1 pending, 2 blank => 4 recorded, 2/4 = 50.0%
        samples = [
            (1, "Promoted 1", "promoted", "2026-01-05"),
            (2, "Promoted 2", "promoted", "2026-01-06"),
            (3, "Explicit NA", "not_promoted", "NA"),
            (4, "Pending", "pending", "待推送"),
            (5, "Blank 1", "not_promoted", ""),
            (6, "Blank 2", "not_promoted", None),
        ]
        for row_idx, title, status, raw in samples:
            pid = conn.execute(
                """
                INSERT INTO publications (
                    journal_id, journal_name, journal_code, sheet_row, volume, issue,
                    issue_date, issue_year, issue_month, is_planned,
                    title_raw, title, category, macro_category, doi, wechat_raw, wechat_status
                ) VALUES (?, 'The Innovation', 'XINN', ?, 7, 1, '2026-01-05', 2026, 1, 0,
                          ?, ?, 'Article', 'Original Research', ?, ?, ?)
                """,
                (jid, row_idx, title, title, f"10.1016/j.xinn.2026.9{row_idx:04d}", raw, status),
            ).lastrowid
            conn.execute(
                "INSERT INTO publication_collections (publication_id, collection_id, sheet_row, matched) VALUES (?, ?, ?, 1)",
                (pid, cid, row_idx),
            )

        # Also verify explicit '无' within 30d is excluded from recent_unpromoted + duplicate VC link is deduped in heatmap + trends has multi_collection_pct
        declined_recent = conn.execute(
            """
            INSERT INTO publications (
                journal_id, journal_name, journal_code, sheet_row, volume, issue,
                issue_date, issue_year, issue_month, is_planned,
                title_raw, title, category, macro_category, doi, wechat_raw, wechat_status
            ) VALUES (?, 'The Innovation', 'XINN', 99, 7, 1, date('now', '-5 days'), 2026, 12, 0,
                      'Explicitly Declined Recent', 'Explicitly Declined Recent', 'Article', 'Original Research',
                      '10.1016/j.xinn.2026.99999', '无', 'not_promoted')
            """,
            (jid,),
        ).lastrowid
        # Add 2nd collection + duplicate link row for declined_recent to test deduplication & multi_collection_pct
        cid2 = conn.execute(
            "INSERT INTO virtual_collections (code, display_order, name_raw, name_en, name_zh) VALUES ('II', 2, 'II Energy', 'Energy', '能源')"
        ).lastrowid
        conn.executemany(
            "INSERT INTO publication_collections (publication_id, collection_id, sheet_row, matched) VALUES (?, ?, 99, 1)",
            [(declined_recent, cid), (declined_recent, cid), (declined_recent, cid2)],
        )

        f = DashboardFilter()
        ov = get_overview(conn, f)
        jr = get_journal_comparison(conn, f)
        cols = get_collections(conn, f)
        wc = get_wechat_analytics(conn, f)
        wb = get_weekly_brief(conn)

        from backend.services.publications.analytics import get_trends

        tr = get_trends(conn, f)
        assert tr["annual"][0]["multi_collection_pct"] > 0
        # Duplicate (cid, declined_recent) row must not inflate heatmap count beyond deduplicated collection count
        assert cols["collections"][0]["count"] == 7
        i_col_idx = next(idx for idx, lbl in enumerate(cols["heatmap"]["x_labels"]) if lbl.startswith("I "))
        assert sum(cell[2] for cell in cols["heatmap"]["data"] if cell[0] == i_col_idx) == 7
        # Explicit '无' recent paper must NOT appear in actionable recent_unpromoted queue
        assert wc["recent_unpromoted"] == []
        # 2 promoted out of (7 total - 2 blank = 5 recorded) = 40.0% across every tab
        expected = 40.0
        assert ov["kpis"]["wechat_rate_pct"] == expected
        assert ov["kpis"]["wechat_blank_count"] == 2
        assert jr["journals"][0]["wechat_rate_pct"] == expected
        assert jr["journals"][0]["wechat_blank_count"] == 2
        assert cols["collections"][0]["wechat_rate_pct"] == expected
        assert wc["summary"]["recorded_rate_pct"] == expected
        assert wc["by_journal"][0]["recorded_rate_pct"] == expected
        assert wb["summary"]["wechat_coverage_pct"] == expected


def test_growth_compares_same_months_and_leaves_out_planned_issues(tmp_path: Path) -> None:
    """Growth compares published papers over the same months of each year; planned issues never count."""
    from backend.db.database import get_connection

    client, db_path = _make_client(tmp_path)
    with get_connection(db_path) as conn:
        xinn = conn.execute(
            "INSERT INTO journals (name, short_code, display_order, is_flagship, launch_year) VALUES ('The Innovation', 'XINN', 1, 1, 2020)"
        ).lastrowid
        til = conn.execute(
            "INSERT INTO journals (name, short_code, display_order, is_flagship, launch_year) VALUES ('The Innovation Life', 'TIL', 2, 0, 2026)"
        ).lastrowid
        papers = (
            [(xinn, "The Innovation", "XINN", 2025, m, 0) for m in range(1, 13)]  # one a month in 2025
            + [(xinn, "The Innovation", "XINN", 2026, m, 0) for m in (1, 1, 2, 2, 3, 3)]  # two a month, Jan–Mar 2026
            + [(til, "The Innovation Life", "TIL", 2026, 2, 0)] * 2  # new journal, nothing in 2025
            + [(xinn, "The Innovation", "XINN", 2027, 1, 1)] * 3  # planned January 2027 issue
        )
        for n, (jid, jname, code, yr, mo, planned) in enumerate(papers, start=1):
            conn.execute(
                """
                INSERT INTO publications (
                    journal_id, journal_name, journal_code, sheet_row, volume, issue,
                    issue_date, issue_year, issue_month, is_planned,
                    title_raw, title, category, macro_category, doi, wechat_status
                ) VALUES (?, ?, ?, ?, 1, 1, ?, ?, ?, ?, ?, ?, 'Article', 'Original Research', ?, 'not_promoted')
                """,
                (jid, jname, code, n, f"{yr}-{mo:02d}-01", yr, mo, planned, f"P{n}", f"P{n}", f"10.1/x.{n}"),
            )

    # Jan–Mar 2026 (6 XINN + 2 TIL = 8) against Jan–Mar 2025 (3): the planned 2027 papers change nothing
    for planned in ("true", "false"):
        k = client.get("/api/dashboard/overview", params={"include_planned": planned}).json()["kpis"]
        assert k["yoy_growth_pct"] == 166.7
        assert k["yoy_label"] == "Jan–Mar 2026 vs Jan–Mar 2025"
        assert k["yoy_period"] == {"year": 2026, "prev_year": 2025, "month_from": 1, "month_to": 3}

    journals = {j["short_code"]: j for j in client.get("/api/dashboard/journals").json()["journals"]}
    assert journals["XINN"]["yoy_growth_pct"] == 100.0  # 6 vs 3
    assert (journals["TIL"]["yoy_growth_pct"], journals["TIL"]["yoy_new"]) == (None, True)

    # A range that starts in February 2025 compares Feb–Mar in both years: 6 vs 2
    k = client.get("/api/dashboard/overview", params={"month_from": "2025-02", "month_to": "2027-12"}).json()["kpis"]
    assert (k["yoy_growth_pct"], k["yoy_label"]) == (200.0, "Feb–Mar 2026 vs Feb–Mar 2025")

    # A range inside one year has no earlier year to compare with
    k = client.get("/api/dashboard/overview", params={"month_from": "2026-01", "month_to": "2026-12"}).json()["kpis"]
    assert (k["yoy_growth_pct"], k["yoy_label"]) == (None, None)


def test_papers_without_issue_date_are_flagged_and_still_listed(tmp_path: Path) -> None:
    client, db_path = _make_client(tmp_path)
    xlsx_path = _create_sample_workbook(tmp_path / "undated.xlsx")
    wb = openpyxl.load_workbook(xlsx_path)
    til = wb["The Innovation Life"]
    til.append(["Volume 1", "Issue 2", "Title", "Category", "Source", "DOI", "Discipline", "WeChat", "中文标题"])
    til.append([None, 1, "Paper Undated", "Article", "Citation D", "https://doi.org/10.59717/j.xinn-life.2026.100002", "Life Science", None, "论文丁"])
    wb.save(xlsx_path)
    import_excel_workbook(xlsx_path, db_path=db_path)

    issues = client.get("/api/dashboard/quality").json()["issues"]
    flagged = [i for i in issues if i["issue_type"] == "missing_issue_date"]
    assert len(flagged) == 1 and "Paper Undated" in flagged[0]["message"]

    rng = {"month_from": "2025-01", "month_to": "2026-12"}
    k = client.get("/api/dashboard/overview", params=rng).json()["kpis"]
    assert (k["total_publications"], k["undated_count"]) == (3, 1)

    # The Catalog keeps the undated paper whatever the date range, listed first
    pubs = client.get("/api/dashboard/publications", params=rng).json()
    assert pubs["total"] == 4
    assert (pubs["items"][0]["title"], pubs["items"][0]["issue_year"]) == ("Paper Undated", None)
    narrow = client.get("/api/dashboard/publications", params={"month_from": "2026-03", "month_to": "2026-03"}).json()
    assert sorted(i["title"] for i in narrow["items"]) == ["Paper Gamma", "Paper Undated"]
    # The journal side panel asks for date-range papers only, so its list matches its totals
    panel = client.get("/api/dashboard/publications", params={**rng, "journals": "TIL", "include_undated": "false"}).json()
    assert [i["title"] for i in panel["items"]] == ["Paper Gamma"]
