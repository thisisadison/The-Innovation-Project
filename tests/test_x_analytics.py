"""Tests for X (Twitter) Analytics CSV/XLSX import, exact queries, and auto-sync ETA."""

from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from openpyxl import Workbook

from backend.api.deps import get_db_path
from backend.config import Settings
from backend.db.database import get_connection, init_db
from backend.main import create_app
from backend.services.citations.analytics import get_citation_status
from backend.services.cns.analytics import get_cns_status
from backend.services.x_analytics.analytics import get_x_dashboard, get_x_status
from backend.services.x_analytics.importer import import_x_file

SAMPLE_CONTENT_CSV = """\
Post id,Date,Post text,Post Link,Impressions,Likes,Engagements,Bookmarks,Shares,New follows,Replies,Reposts,Profile visits,Detail Expands,URL Clicks,Hashtag Clicks,Permalink Clicks,Media views,Video views
2.11491E+18,"Tue, Dec 15, 2026","Check out our latest issue in The Innovation Water! #WaterSecurity",https://x.com/The_InnovationJ/status/2132701867452899395,1200,10,45,2,1,1,0,6,3,10,5,2,0,20,
2.11491E+18,"Mon, Dec 14, 2026","Healthy aging review highlights new dietary balance insights without trailing tags clipped here because X truncated the rest of the message around two hundred and eighty characters in the exported CSV file while keeping engagement stats intact for this article",https://x.com/The_InnovationJ/status/2101167763423158294,7350,38,85,7,3,5,0,12,4,13,28,3,0,17,
2.00151E+18,"Mon, Nov 2, 2026","Older November post on Energy Transition #CleanEnergy",https://x.com/The_InnovationJ/status/2001507663184625893,500,4,12,1,0,0,0,2,1,2,1,0,0,5,
""".encode("utf-8")

SAMPLE_OVERVIEW_CSV = """\
Date,Impressions,Likes,Engagements,Bookmarks,Shares,New follows,Unfollows,Replies,Reposts,Profile visits,Create Post,Video views,Media views
"Tue, Dec 15, 2026",1500,12,50,3,1,4,1,0,7,3,2,0,20
"Mon, Dec 14, 2026",8000,40,100,8,3,6,1,1,15,5,4,1,30
"Sun, Dec 13, 2026",400,2,5,0,0,1,2,0,1,0,0,0,2
"Mon, Nov 2, 2026",900,5,15,1,0,2,0,0,3,1,7,0,10
""".encode("utf-8")


def test_x_content_import_lossless_post_id_and_idempotent_upsert(tmp_path: Path) -> None:
    db_path = tmp_path / "x_content.db"
    res1 = import_x_file(SAMPLE_CONTENT_CSV, "account_analytics_content.csv", db_path)
    assert res1["dataset_type"] == "content"
    assert res1["rows_upserted"] == 3
    assert res1["min_date"] == "2026-11-02"
    assert res1["max_date"] == "2026-12-15"

    # Re-upload overlapping export with updated impressions: must update cleanly with zero duplicates
    updated_csv = SAMPLE_CONTENT_CSV.replace(b",1200,", b",1450,")
    res2 = import_x_file(updated_csv, "account_analytics_content_v2.csv", db_path)
    assert res2["rows_upserted"] == 3

    with get_connection(db_path) as conn:
        ids = [r["post_id"] for r in conn.execute("SELECT post_id FROM x_posts ORDER BY post_id").fetchall()]
        assert ids == [
            "2001507663184625893",
            "2101167763423158294",
            "2132701867452899395",
        ]
        updated_impr = conn.execute(
            "SELECT impressions FROM x_posts WHERE post_id = '2132701867452899395'"
        ).fetchone()["impressions"]
        assert updated_impr == 1450
        trunc_flag = conn.execute(
            "SELECT is_truncated FROM x_posts WHERE post_id = '2101167763423158294'"
        ).fetchone()["is_truncated"]
        assert trunc_flag == 1


def test_x_xlsx_upload_and_multi_file_api_dashboard(tmp_path: Path) -> None:
    db_path = tmp_path / "x_api.db"
    init_db(db_path)

    # Build an .xlsx Content workbook to verify Excel upload path too
    wb = Workbook()
    ws = wb.active
    ws.append([
        "Post id", "Date", "Post text", "Post Link", "Impressions", "Likes", "Engagements",
        "Bookmarks", "Shares", "New follows", "Replies", "Reposts", "Profile visits",
        "Detail Expands", "URL Clicks", "Hashtag Clicks", "Permalink Clicks", "Media views", "Video views",
    ])
    for i in range(1, 24):
        ws.append([
            "2.11491E+18",
            f"Dec {min(i, 15):02d}, 2026" if i <= 15 else f"Nov {i:02d}, 2026",
            f"Post number {i} highlight",
            f"https://x.com/The_InnovationJ/status/{2100000000000000000 + i}",
            100 * i, i, 2 * i, 1, 0, 1, 0, i % 5, 1, 1, i, 0, 0, 5, 0,
        ])
    xlsx_buf = io.BytesIO()
    wb.save(xlsx_buf)

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    client = TestClient(app)

    # Reject unrecognized / invalid files cleanly with HTTP 400
    bad = client.post("/api/x-analytics/upload", files=[("files", ("bad.csv", b"foo,bar\n1,2\n", "text/csv"))])
    assert bad.status_code == 400
    bad_ext = client.post("/api/x-analytics/upload", files=[("files", ("bad.txt", b"hello", "text/plain"))])
    assert bad_ext.status_code == 400

    # Upload Overview CSV + Content XLSX together
    up = client.post(
        "/api/x-analytics/upload",
        files=[
            ("files", ("overview.csv", SAMPLE_OVERVIEW_CSV, "text/csv")),
            ("files", ("content.xlsx", xlsx_buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
        ],
    )
    assert up.status_code == 200
    body = up.json()
    assert len(body["uploaded"]) == 2
    assert body["status"]["data_as_of"] == "2026-12-15"
    assert body["status"]["data_span_start"] == "2026-11-02"
    assert body["status"]["content"]["count"] == 23
    assert body["status"]["overview"]["count"] == 4

    # 7d window anchors to data_as_of (2026-12-15 -> 2026-12-09..2026-12-15)
    d7 = client.get("/api/x-analytics/dashboard", params={"window": "7d"}).json()
    assert d7["range"]["start"] == "2026-12-09"
    assert d7["range"]["end"] == "2026-12-15"
    assert d7["kpis"]["total_impressions"] == 9900  # 1500 + 8000 + 400
    assert d7["kpis"]["net_follows"] == 7  # (4+6+1) - (1+1+2)

    # All window + pagination (23 posts -> page 1 = 20, page 2 = 3)
    d_all_p1 = client.get("/api/x-analytics/dashboard", params={"window": "all", "page": 1, "page_size": 20}).json()
    d_all_p2 = client.get("/api/x-analytics/dashboard", params={"window": "all", "page": 2, "page_size": 20}).json()
    assert d_all_p1["posts"]["total"] == 23
    assert d_all_p1["posts"]["total_pages"] == 2
    assert len(d_all_p1["posts"]["items"]) == 20
    assert len(d_all_p2["posts"]["items"]) == 3
    assert [b["bucket"] for b in d_all_p1["cadence_buckets"]] == ["0", "1-2", "3-5", "6+"]
    assert len(d_all_p1["weekday_stats"]) == 7
    assert d_all_p1["posts"]["items"][0]["impressions"] == 2300

    # Ascending vs descending sort direction on column headers
    d_asc = client.get(
        "/api/x-analytics/dashboard",
        params={"window": "all", "sort_by": "impressions", "sort_dir": "asc", "page": 1, "page_size": 20},
    ).json()
    assert d_asc["posts"]["items"][0]["impressions"] == 100
    d_date_asc = client.get(
        "/api/x-analytics/dashboard",
        params={"window": "all", "sort_by": "post_date", "sort_dir": "asc", "page": 1, "page_size": 5},
    ).json()
    d_date_desc = client.get(
        "/api/x-analytics/dashboard",
        params={"window": "all", "sort_by": "post_date", "sort_dir": "desc", "page": 1, "page_size": 5},
    ).json()
    assert d_date_asc["posts"]["items"][0]["post_date"] <= d_date_desc["posts"]["items"][0]["post_date"]
    assert d_date_asc["posts"]["items"][0]["post_date"] == "2026-11-16"
    assert d_date_desc["posts"]["items"][0]["post_date"] == "2026-12-15"

    # Search filter & custom date range
    filtered = client.get(
        "/api/x-analytics/dashboard",
        params={"date_from": "2026-12-01", "date_to": "2026-12-15", "q": "Post number 15"},
    ).json()
    assert filtered["range"]["window"] == "custom"
    assert filtered["posts"]["total"] == 1


def test_next_auto_sync_eta_fields(tmp_path: Path) -> None:
    db_path = tmp_path / "sync_eta.db"
    init_db(db_path)

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    two_hours_ago = (now_utc - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S")
    today_str = now_utc.date().isoformat()

    with get_connection(db_path) as conn:
        jid = conn.execute(
            "INSERT INTO journals (name, short_code, display_order, is_flagship, launch_year) VALUES ('The Innovation', 'XINN', 1, 1, 2020)"
        ).lastrowid
        conn.execute(
            """
            INSERT INTO publications (
                journal_id, journal_name, journal_code, sheet_row, volume, issue,
                issue_date, issue_year, issue_month, is_planned,
                title_raw, title, category, macro_category, doi, doi_url, wechat_status
            ) VALUES (?, 'The Innovation', 'XINN', 1, 7, 1, '2026-01-01', 2026, 1, 0,
                      'Test', 'Test', 'Article', 'Original Research', '10.1016/j.xinn.2026.1', 'https://doi.org/10.1016/j.xinn.2026.1', 'promoted')
            """,
            (jid,),
        )
        conn.execute(
            "INSERT INTO citation_sync_runs (status, total_dois, processed_dois, matched_dois, finished_at) VALUES ('completed', 1, 1, 1, ?)",
            (two_hours_ago,),
        )
        conn.execute(
            "INSERT INTO citation_snapshots (snapshot_date, doi, cited_by_count) VALUES (?, '10.1016/j.xinn.2026.1', 5)",
            (today_str,),
        )
        conn.execute(
            "INSERT INTO cns_sync_runs (status, step_label, progress_pct, finished_at) VALUES ('completed', 'Done', 100, ?)",
            (two_hours_ago,),
        )

        # Enabled: next sync times are scheduled in the future
        with patch("backend.services.citations.analytics.get_settings", return_value=Settings(db_path=db_path, auto_sync_daily=True)), \
             patch("backend.services.cns.analytics.get_settings", return_value=Settings(db_path=db_path, auto_sync_cns=True, auto_sync_cns_interval_hours=24.0)):
            cit_st = get_citation_status(conn)
            cns_st = get_cns_status(conn)
            assert cit_st["auto_sync"]["enabled"] is True
            assert cit_st["auto_sync"]["due_soon"] is False
            assert cit_st["auto_sync"]["next_sync_at"] is not None
            assert cns_st["auto_sync"]["enabled"] is True
            assert cns_st["auto_sync"]["due_soon"] is False
            assert cns_st["auto_sync"]["next_sync_at"] is not None

        # Disabled: next_sync_at and due_soon are cleared cleanly
        with patch("backend.services.citations.analytics.get_settings", return_value=Settings(db_path=db_path, auto_sync_daily=False)), \
             patch("backend.services.cns.analytics.get_settings", return_value=Settings(db_path=db_path, auto_sync_cns=False)):
            assert get_citation_status(conn)["auto_sync"] == {"enabled": False, "next_sync_at": None, "due_soon": False}
            assert get_cns_status(conn)["auto_sync"]["enabled"] is False
            assert get_cns_status(conn)["auto_sync"]["next_sync_at"] is None


def test_x_cadence_buckets_include_exact_median_and_average(tmp_path: Path) -> None:
    db_path = tmp_path / "x_cadence.db"
    skewed_overview = """\
Date,Impressions,Likes,Engagements,Bookmarks,Shares,New follows,Unfollows,Replies,Reposts,Profile visits,Create Post,Video views,Media views
"Fri, Dec 11, 2026",50,1,2,0,0,0,0,0,0,0,0,0,0
"Sat, Dec 12, 2026",100,1,4,0,0,0,0,0,0,0,1,0,0
"Sun, Dec 13, 2026",200,2,6,0,0,1,0,0,0,0,1,0,0
"Mon, Dec 14, 2026",9000,40,90,5,2,5,0,1,10,4,2,0,20
""".encode("utf-8")
    matching_content = """\
Post id,Date,Post text,Post link,Impressions,Likes,Engagements,Bookmarks,Shares,New follows,Replies,Reposts,Profile visits,Detail expands,URL clicks,Hashtag clicks,Permalink clicks
101,"Sat, Dec 12, 2026","Post A",https://x.com/The_InnovationJ/status/101,120,2,5,0,0,0,0,1,0,2,1,0,0
102,"Sun, Dec 13, 2026","Post B",https://x.com/The_InnovationJ/status/102,180,3,7,0,0,0,0,1,0,3,1,0,0
103,"Mon, Dec 14, 2026","Post C",https://x.com/The_InnovationJ/status/103,600,10,20,1,0,0,0,2,1,5,3,0,0
104,"Mon, Dec 14, 2026","Post D",https://x.com/The_InnovationJ/status/104,3000,30,70,4,2,5,1,8,3,10,12,0,0
""".encode("utf-8")
    import_x_file(skewed_overview, "overview.csv", db_path)
    import_x_file(matching_content, "content.csv", db_path)

    with get_connection(db_path) as conn:
        dash = get_x_dashboard(conn, window="all")

    buckets = {b["bucket"]: b for b in dash["cadence_buckets"]}
    assert buckets["0"]["median_impressions"] == 50.0
    assert buckets["0"]["avg_impressions"] == 50.0
    assert buckets["0"]["median_per_post"] is None
    assert buckets["0"]["avg_per_post"] is None
    assert buckets["0"]["sample_posts"] == 0

    # "1-2" bucket has daily impressions [100, 200, 9000] and actual x_posts impressions [120, 180, 600, 3000]
    b12 = buckets["1-2"]
    assert b12["days"] == 3
    assert b12["sample_posts"] == 4
    assert b12["median_impressions"] == 200.0
    assert b12["avg_impressions"] == 3100.0
    assert b12["median_per_post"] == 390.0
    assert b12["avg_per_post"] == 975.0

    # Absent weekdays in a <7d slice must return None instead of 0.0
    wd_map = {w["label"]: w for w in dash["weekday_stats"]}
    assert wd_map["Mon"]["days"] == 1 and wd_map["Mon"]["median_impressions"] == 9000.0
    assert wd_map["Tue"]["days"] == 0
    assert wd_map["Tue"]["median_impressions"] is None
    assert wd_map["Tue"]["median_eng_rate_pct"] is None
    assert wd_map["Tue"]["avg_posts"] is None

