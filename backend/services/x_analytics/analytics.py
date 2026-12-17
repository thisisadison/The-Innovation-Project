"""Exact analytical queries for uploaded X (Twitter) Analytics datasets."""

from __future__ import annotations

import math
import sqlite3
import statistics
from datetime import date, timedelta
from typing import Any

_SORT_COLS: dict[str, tuple[str, str]] = {
    "impressions": ("impressions", "engagements DESC, post_date DESC"),
    "engagements": ("engagements", "impressions DESC, post_date DESC"),
    "reposts": ("reposts", "impressions DESC, post_date DESC"),
    "bookmarks": ("bookmarks", "impressions DESC, post_date DESC"),
    "url_clicks": ("url_clicks", "impressions DESC, post_date DESC"),
    "post_date": ("post_date", "impressions DESC"),
}

_WINDOW_DAYS: dict[str, int] = {
    "7d": 7,
    "14d": 14,
    "30d": 30,
    "90d": 90,
}

_WEEKDAY_LABELS: list[str] = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _median_or_none(vals: list[float | int]) -> float | None:
    if not vals:
        return None
    return round(float(statistics.median(vals)), 1)


def get_x_status(conn: sqlite3.Connection) -> dict[str, Any]:
    """Return latest upload checkpoints and covered date spans for X Analytics."""
    content_agg = conn.execute(
        """
        SELECT COUNT(*) AS cnt, MIN(post_date) AS min_d, MAX(post_date) AS max_d,
               COALESCE(SUM(is_truncated), 0) AS trunc_cnt
        FROM x_posts
        """
    ).fetchone()
    overview_agg = conn.execute(
        """
        SELECT COUNT(*) AS cnt, MIN(day_date) AS min_d, MAX(day_date) AS max_d
        FROM x_daily_overview
        """
    ).fetchone()
    last_content_run = conn.execute(
        "SELECT filename, imported_at, source FROM x_import_runs WHERE dataset_type = 'content' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    last_overview_run = conn.execute(
        "SELECT filename, imported_at, source FROM x_import_runs WHERE dataset_type = 'overview' ORDER BY id DESC LIMIT 1"
    ).fetchone()

    c_cnt = int(content_agg["cnt"] or 0)
    o_cnt = int(overview_agg["cnt"] or 0)
    max_dates = [d for d in (content_agg["max_d"], overview_agg["max_d"]) if d]
    min_dates = [d for d in (content_agg["min_d"], overview_agg["min_d"]) if d]

    return {
        "has_any": c_cnt > 0 or o_cnt > 0,
        "has_content": c_cnt > 0,
        "has_overview": o_cnt > 0,
        "mode": "manual_csv",
        "data_as_of": max(max_dates) if max_dates else None,
        "data_span_start": min(min_dates) if min_dates else None,
        "content": {
            "count": c_cnt,
            "min_date": content_agg["min_d"],
            "max_date": content_agg["max_d"],
            "truncated_count": int(content_agg["trunc_cnt"] or 0),
            "last_imported_at": last_content_run["imported_at"] if last_content_run else None,
            "last_filename": last_content_run["filename"] if last_content_run else None,
        },
        "overview": {
            "count": o_cnt,
            "min_date": overview_agg["min_d"],
            "max_date": overview_agg["max_d"],
            "last_imported_at": last_overview_run["imported_at"] if last_overview_run else None,
            "last_filename": last_overview_run["filename"] if last_overview_run else None,
        },
    }


def _resolve_date_range(
    status: dict[str, Any],
    *,
    window: str,
    date_from: str | None,
    date_to: str | None,
) -> tuple[str | None, str | None, str]:
    as_of = status["data_as_of"]
    span_start = status["data_span_start"]
    if not as_of or not span_start:
        return None, None, window

    if date_from or date_to:
        start_d = (date_from or span_start)[:10]
        end_d = (date_to or as_of)[:10]
        if start_d > end_d:
            start_d, end_d = end_d, start_d
        return start_d, end_d, "custom"

    norm_win = (window or "30d").lower()
    if norm_win == "all" or norm_win not in _WINDOW_DAYS:
        return span_start, as_of, "all"

    days = _WINDOW_DAYS[norm_win]
    end_dt = date.fromisoformat(as_of)
    start_dt = max(date.fromisoformat(span_start), end_dt - timedelta(days=days - 1))
    return start_dt.isoformat(), end_dt.isoformat(), norm_win


def get_x_dashboard(
    conn: sqlite3.Connection,
    *,
    window: str = "30d",
    date_from: str | None = None,
    date_to: str | None = None,
    q: str | None = None,
    sort_by: str = "impressions",
    sort_dir: str = "desc",
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """Return exact account KPIs, daily curves, cadence efficiency, weekday stats, and paginated posts."""
    status = get_x_status(conn)
    if not status["has_any"]:
        return {
            "status": status,
            "range": {"window": window, "start": None, "end": None, "days": 0},
            "kpis": {},
            "daily_series": [],
            "cadence_buckets": [],
            "weekday_stats": [],
            "posts": {"total": 0, "page": 1, "page_size": page_size, "total_pages": 1, "items": []},
        }

    start_d, end_d, active_window = _resolve_date_range(status, window=window, date_from=date_from, date_to=date_to)
    days_in_range = (date.fromisoformat(end_d) - date.fromisoformat(start_d)).days + 1 if start_d and end_d else 0

    ov_rows = conn.execute(
        """
        SELECT day_date, impressions, likes, engagements, bookmarks, shares,
               new_follows, unfollows, replies, reposts, profile_visits, posts_created,
               video_views, media_views
        FROM x_daily_overview
        WHERE day_date >= ? AND day_date <= ?
        ORDER BY day_date ASC
        """,
        (start_d, end_d),
    ).fetchall()

    all_post_rows = conn.execute(
        """
        SELECT post_id, post_date, post_text, post_link, is_truncated,
               impressions, likes, engagements, bookmarks, shares,
               replies, reposts, url_clicks, hashtag_clicks, profile_visits
        FROM x_posts
        WHERE post_date >= ? AND post_date <= ?
        """,
        (start_d, end_d),
    ).fetchall()

    if ov_rows:
        tot_impr = sum(int(r["impressions"]) for r in ov_rows)
        tot_eng = sum(int(r["engagements"]) for r in ov_rows)
        tot_rep = sum(int(r["reposts"]) for r in ov_rows)
        tot_bm = sum(int(r["bookmarks"]) for r in ov_rows)
        tot_sh = sum(int(r["shares"]) for r in ov_rows)
        tot_likes = sum(int(r["likes"]) for r in ov_rows)
        new_f = sum(int(r["new_follows"]) for r in ov_rows)
        un_f = sum(int(r["unfollows"]) for r in ov_rows)
        net_f: int | None = new_f - un_f
        posts_created: int | None = sum(int(r["posts_created"]) for r in ov_rows)
        totals_source = "overview"
    else:
        tot_impr = sum(int(r["impressions"]) for r in all_post_rows)
        tot_eng = sum(int(r["engagements"]) for r in all_post_rows)
        tot_rep = sum(int(r["reposts"]) for r in all_post_rows)
        tot_bm = sum(int(r["bookmarks"]) for r in all_post_rows)
        tot_sh = sum(int(r["shares"]) for r in all_post_rows)
        tot_likes = sum(int(r["likes"]) for r in all_post_rows)
        new_f = None
        un_f = None
        net_f = None
        posts_created = len(all_post_rows)
        totals_source = "content_posts"

    post_impr_vals = [int(r["impressions"]) for r in all_post_rows]
    post_impr_sum = sum(post_impr_vals)
    tot_url_clicks = sum(int(r["url_clicks"]) for r in all_post_rows)
    truncated_in_win = sum(int(r["is_truncated"]) for r in all_post_rows)

    kpis: dict[str, Any] = {
        "totals_source": totals_source,
        "overview_days": len(ov_rows),
        "total_impressions": tot_impr,
        "total_engagements": tot_eng,
        "engagement_rate_pct": round((tot_eng / tot_impr) * 100.0, 2) if tot_impr else 0.0,
        "total_reposts": tot_rep,
        "total_bookmarks": tot_bm,
        "total_shares": tot_sh,
        "total_likes": tot_likes,
        "new_follows": new_f,
        "unfollows": un_f,
        "net_follows": net_f,
        "posts_created": posts_created,
        "posts_in_window": len(all_post_rows),
        "median_impressions_per_post": _median_or_none(post_impr_vals),
        "total_url_clicks": tot_url_clicks,
        "url_ctr_pct": round((tot_url_clicks / post_impr_sum) * 100.0, 2) if post_impr_sum else 0.0,
        "truncated_posts_in_window": truncated_in_win,
    }

    daily_series = [
        {
            "date": r["day_date"],
            "impressions": int(r["impressions"]),
            "engagements": int(r["engagements"]),
            "posts_created": int(r["posts_created"]),
            "reposts": int(r["reposts"]),
            "likes": int(r["likes"]),
            "new_follows": int(r["new_follows"]),
            "unfollows": int(r["unfollows"]),
            "net_follows": int(r["new_follows"]) - int(r["unfollows"]),
            "eng_rate_pct": round((int(r["engagements"]) / int(r["impressions"])) * 100.0, 2)
            if int(r["impressions"]) > 0
            else 0.0,
        }
        for r in ov_rows
    ]

    # Posting cadence buckets: daily reach from Overview, per-post reach from actual x_posts
    bucket_defs = [
        ("0", lambda n: n == 0),
        ("1-2", lambda n: 1 <= n <= 2),
        ("3-5", lambda n: 3 <= n <= 5),
        ("6+", lambda n: n >= 6),
    ]
    cadence_buckets: list[dict[str, Any]] = []
    if ov_rows:
        day_to_bucket: dict[str, str] = {}
        for r in ov_rows:
            n_posts = int(r["posts_created"])
            for b_key, pred in bucket_defs:
                if pred(n_posts):
                    day_to_bucket[str(r["day_date"])] = b_key
                    break

        posts_by_bucket: dict[str, list[int]] = {b_key: [] for b_key, _ in bucket_defs}
        for pr in all_post_rows:
            bk = day_to_bucket.get(str(pr["post_date"]))
            if bk is not None:
                posts_by_bucket[bk].append(int(pr["impressions"]))

        for b_key, pred in bucket_defs:
            grp = [r for r in ov_rows if pred(int(r["posts_created"]))]
            if not grp:
                continue
            impr_vals = [int(r["impressions"]) for r in grp]
            post_vals = posts_by_bucket.get(b_key, []) if b_key != "0" else []
            eng_rates = [
                (int(r["engagements"]) / int(r["impressions"])) * 100.0 for r in grp if int(r["impressions"]) > 0
            ]
            cadence_buckets.append(
                {
                    "bucket": b_key,
                    "days": len(grp),
                    "sample_posts": len(post_vals),
                    "median_impressions": _median_or_none(impr_vals),
                    "avg_impressions": round(sum(impr_vals) / len(impr_vals), 1),
                    "median_per_post": _median_or_none(post_vals),
                    "avg_per_post": round(sum(post_vals) / len(post_vals), 1) if post_vals else None,
                    "median_eng_rate_pct": round(float(statistics.median(eng_rates)), 2) if eng_rates else 0.0,
                }
            )

    # Day-of-week performance (Mon=0 .. Sun=6 from Overview)
    weekday_stats: list[dict[str, Any]] = []
    if ov_rows:
        by_wd: dict[int, list[sqlite3.Row]] = {i: [] for i in range(7)}
        for r in ov_rows:
            wd = date.fromisoformat(r["day_date"]).weekday()
            by_wd[wd].append(r)
        for wd in range(7):
            grp = by_wd[wd]
            eng_rates = [
                (int(r["engagements"]) / int(r["impressions"])) * 100.0 for r in grp if int(r["impressions"]) > 0
            ]
            weekday_stats.append(
                {
                    "weekday": wd,
                    "label": _WEEKDAY_LABELS[wd],
                    "days": len(grp),
                    "median_impressions": _median_or_none([int(r["impressions"]) for r in grp]) if grp else None,
                    "median_eng_rate_pct": (round(float(statistics.median(eng_rates)), 2) if eng_rates else 0.0) if grp else None,
                    "avg_posts": round(sum(int(r["posts_created"]) for r in grp) / len(grp), 1) if grp else None,
                }
            )

    # Paginated post explorer
    where_parts = ["post_date >= ?", "post_date <= ?"]
    params: list[Any] = [start_d, end_d]
    if q and q.strip():
        where_parts.append("LOWER(post_text) LIKE ?")
        params.append(f"%{q.strip().lower()}%")
    where_sql = " AND ".join(where_parts)
    dir_sql = "ASC" if (sort_dir or "").lower() == "asc" else "DESC"
    col, tiebreak = _SORT_COLS.get(sort_by or "impressions", _SORT_COLS["impressions"])
    order_sql = f"{col} {dir_sql}, {tiebreak}"

    total_posts = int(conn.execute(f"SELECT COUNT(*) AS cnt FROM x_posts WHERE {where_sql}", params).fetchone()["cnt"])
    total_pages = max(1, math.ceil(total_posts / page_size))
    safe_page = max(1, min(page, total_pages))
    offset = (safe_page - 1) * page_size

    post_page_rows = conn.execute(
        f"""
        SELECT post_id, post_date, post_text, post_link, is_truncated,
               impressions, likes, engagements, bookmarks, shares,
               replies, reposts, url_clicks, hashtag_clicks, profile_visits
        FROM x_posts
        WHERE {where_sql}
        ORDER BY {order_sql}
        LIMIT ? OFFSET ?
        """,
        (*params, page_size, offset),
    ).fetchall()

    return {
        "status": status,
        "range": {"window": active_window, "start": start_d, "end": end_d, "days": days_in_range},
        "kpis": kpis,
        "daily_series": daily_series,
        "cadence_buckets": cadence_buckets,
        "weekday_stats": weekday_stats,
        "posts": {
            "total": total_posts,
            "page": safe_page,
            "page_size": page_size,
            "total_pages": total_pages,
            "items": [dict(r) for r in post_page_rows],
        },
    }
