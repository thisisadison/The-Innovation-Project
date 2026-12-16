"""Read-only Weekly Editorial Brief aggregator combining live spikes, global gaps, CNS breakthroughs, and WeChat queue."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from backend.services.citations.analytics import get_citation_status, get_weekly_rising_papers
from backend.services.cns.analytics import get_balanced_recent_cns_papers, get_cns_status, get_global_hot_topics
from backend.services.publications.analytics import DashboardFilter, get_wechat_analytics


def get_weekly_brief(conn: sqlite3.Connection, *, window: str = "7d") -> dict[str, Any]:
    """Assemble a verified, single-page executive editorial brief from SQLite caches."""
    win = window if window in {"7d", "30d", "prev"} else "7d"
    now_utc = datetime.now(timezone.utc)

    weekly_cites = get_weekly_rising_papers(conn, limit=8, window="14d")
    global_gaps = get_global_hot_topics(conn, window="30d", sort_by="momentum", only_gaps=True)
    cns_recent = get_balanced_recent_cns_papers(conn, window="30d", per_journal=4, limit=12)
    wechat = get_wechat_analytics(conn, DashboardFilter())
    cit_status = get_citation_status(conn)
    cns_status = get_cns_status(conn)

    cat_counts = conn.execute(
        """
        SELECT COUNT(*) AS papers_cnt, COUNT(DISTINCT journal_id) AS journals_cnt
        FROM publications
        """
    ).fetchone()

    cutoff_7d = (now_utc.date() - timedelta(days=6)).isoformat()
    cutoff_30d = (now_utc.date() - timedelta(days=30)).isoformat()
    recent_pubs = [
        dict(r)
        for r in conn.execute(
            """
            SELECT journal_code, journal_name, volume, issue, issue_date,
                   title, chinese_title, category, doi_url, wechat_status
            FROM publications
            WHERE is_planned = 0
              AND issue_date IS NOT NULL
              AND issue_date >= ?
            ORDER BY issue_date DESC, id DESC
            LIMIT 8
            """,
            (cutoff_7d,),
            ).fetchall()
    ]
    recent_7d_total = conn.execute(
        """
        SELECT COUNT(*) AS cnt
        FROM publications
        WHERE is_planned = 0
          AND issue_date IS NOT NULL
          AND issue_date >= ?
        """,
        (cutoff_7d,),
    ).fetchone()["cnt"]
    recent_30d_total = conn.execute(
        """
        SELECT COUNT(*) AS cnt
        FROM publications
        WHERE is_planned = 0
          AND issue_date IS NOT NULL
          AND issue_date >= ?
        """,
        (cutoff_30d,),
    ).fetchone()["cnt"]

    weekly_summary = weekly_cites.get("summary") or {}
    gap_summary = global_gaps.get("summary") or {}
    wc_summary = wechat.get("summary") or {}

    cit_latest = (cit_status.get("latest_run") or {}).get("finished_at") or cit_status.get("cache", {}).get("last_synced_at")
    cns_latest = (cns_status.get("latest_run") or {}).get("finished_at") or cns_status.get("cache", {}).get("last_synced_at")
    today = now_utc.date()
    iso_year, iso_week, _ = today.isocalendar()

    return {
        "window": win,
        "generated_at": now_utc.strftime("%Y-%m-%d %H:%M UTC"),
        "report_period": {
            "iso_year": iso_year,
            "iso_week": iso_week,
            "week_code": f"{iso_year}-W{iso_week:02d}",
            "start_date": (today - timedelta(days=6)).isoformat(),
            "end_date": today.isoformat(),
        },
        "freshness": {
            "citations_last_synced": cit_latest,
            "cns_last_synced": cns_latest,
            "weekly_citations_synced_at": weekly_cites.get("synced_at"),
        },
        "summary": {
            "total_catalog_papers": int(cat_counts["papers_cnt"] or 0),
            "total_journals": int(cat_counts["journals_cnt"] or 0),
            "spike_mode": weekly_cites.get("mode", "uninitialized"),
            "spiking_papers": int(weekly_summary.get("cited_papers_count") or 0),
            "new_citations_total": int(
                weekly_summary.get("total_cites_window")
                or weekly_summary.get("total_cites_14d")
                or weekly_summary.get("total_cites_7d")
                or 0
            ),
            "milestone_count": 0,
            "global_gap_count": int(gap_summary.get("gap_count") or 0),
            "cns_recent_count": int(cns_recent.get("total") or 0),
            "wechat_pending_count": int(wc_summary.get("pending") or 0),
            # Published in the last 30 days with no WeChat date (same list as the WeChat tab's "Recent Unpromoted (30d)")
            "wechat_recent_unpromoted_count": len(wechat.get("recent_unpromoted") or []),
            "wechat_coverage_pct": float(wc_summary.get("recorded_rate_pct") or 0.0),
            "recent_papers_7d_count": int(recent_7d_total or 0),
            "recent_papers_30d_count": int(recent_30d_total or 0),
        },
        "rising_window_meta": {
            "window": weekly_cites.get("window", "14d"),
            "mode": weekly_cites.get("mode", "uninitialized"),
            "period_start": weekly_cites.get("period_start"),
            "period_end": weekly_cites.get("period_end"),
            "synced_at": weekly_cites.get("synced_at"),
        },
        "rising_papers": weekly_cites.get("items") or [],
        "global_gaps": (global_gaps.get("topics") or [])[:8],
        "global_window_meta": global_gaps.get("window_meta"),
        "cns_breakthroughs": cns_recent.get("items") or [],
        "cns_window_meta": cns_recent.get("window_meta"),
        "recent_publications": recent_pubs,
        "wechat_pending_queue": wechat.get("pending_queue") or [],
        "wechat_recent_unpromoted": wechat.get("recent_unpromoted") or [],
    }
