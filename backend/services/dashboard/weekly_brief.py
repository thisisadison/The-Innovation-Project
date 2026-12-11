"""Read-only Weekly Editorial Brief aggregator combining live spikes, global gaps, CNS breakthroughs, and WeChat queue."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from backend.services.citations.analytics import get_citation_spikes, get_citation_status
from backend.services.cns.analytics import get_cns_status, get_cns_top_papers, get_global_hot_topics
from backend.services.publications.analytics import DashboardFilter, get_wechat_analytics


def get_weekly_brief(conn: sqlite3.Connection, *, window: str = "7d") -> dict[str, Any]:
    """Assemble a verified, single-page executive editorial brief from SQLite caches."""
    win = window if window in {"7d", "30d", "prev"} else "7d"
    now_utc = datetime.now(timezone.utc)

    spikes = get_citation_spikes(conn, DashboardFilter(), window=win, page=1, page_size=8)
    global_gaps = get_global_hot_topics(conn, window="7d", sort_by="momentum", only_gaps=True)
    cns_recent = get_cns_top_papers(conn, window="7d", page=1, page_size=12)
    wechat = get_wechat_analytics(conn, DashboardFilter())
    cit_status = get_citation_status(conn)
    cns_status = get_cns_status(conn)

    cat_counts = conn.execute(
        """
        SELECT COUNT(*) AS papers_cnt, COUNT(DISTINCT journal_id) AS journals_cnt
        FROM publications
        """
    ).fetchone()

    cutoff_7d = (now_utc.date() - timedelta(days=7)).isoformat()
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

    snaps = spikes.get("snapshots") or {}
    spike_summary = spikes.get("summary") or {}
    gap_summary = global_gaps.get("summary") or {}
    wc_summary = wechat.get("summary") or {}

    cit_latest = (cit_status.get("latest_run") or {}).get("finished_at") or cit_status.get("cache", {}).get("last_synced_at")
    cns_latest = (cns_status.get("latest_run") or {}).get("finished_at") or cns_status.get("cache", {}).get("last_synced_at")

    return {
        "window": win,
        "generated_at": now_utc.strftime("%Y-%m-%d %H:%M UTC"),
        "freshness": {
            "citations_last_synced": cit_latest,
            "cns_last_synced": cns_latest,
            "snapshot_count": snaps.get("count", 0),
            "current_snapshot_date": snaps.get("latest_date"),
            "baseline_snapshot_date": snaps.get("baseline_date"),
            "delta_days": snaps.get("actual_days"),
        },
        "summary": {
            "total_catalog_papers": int(cat_counts["papers_cnt"] or 0),
            "total_journals": int(cat_counts["journals_cnt"] or 0),
            "spike_mode": spikes.get("mode", "ytd_velocity"),
            "spiking_papers": int(spike_summary.get("spiking_papers") or 0),
            "new_citations_total": int(spike_summary.get("total_new_citations") or 0),
            "milestone_count": int(spike_summary.get("milestones_crossed") or 0),
            "global_gap_count": int(gap_summary.get("gap_count") or 0),
            "cns_recent_count": int(cns_recent.get("total") or 0),
            "wechat_pending_count": int(wc_summary.get("pending") or 0),
            "wechat_coverage_pct": float(wc_summary.get("rate_pct") or 0.0),
            "recent_papers_7d_count": int(recent_7d_total or 0),
            "recent_papers_30d_count": int(recent_30d_total or 0),
        },
        "rising_papers": spikes.get("items") or [],
        "global_gaps": (global_gaps.get("topics") or [])[:8],
        "global_window_meta": global_gaps.get("window_meta"),
        "cns_breakthroughs": cns_recent.get("items") or [],
        "cns_window_meta": cns_recent.get("window_meta"),
        "wechat_pending": (wechat.get("pending_queue") or [])[:8],
        "recent_publications": recent_pubs,
    }
