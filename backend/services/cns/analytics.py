"""Read-only exact full-census analytical queries for isolated CNS (Cell, Nature, Science) benchmarks."""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from backend.config import get_settings
from backend.services.citations.analytics import _country_label, parse_utc_timestamp
from backend.services.cns.repository import get_cns_cache_stats, get_latest_cns_sync_run
from backend.services.cns.sync import is_cns_sync_running


def _safe_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x) for x in parsed if x]
    except (json.JSONDecodeError, TypeError, ValueError):
        pass
    return []


def _pct(part: int, total: int) -> float:
    return round((part / total) * 100.0, 1) if total else 0.0


def get_cns_status(conn: sqlite3.Connection) -> dict[str, Any]:
    cache = get_cns_cache_stats(conn)
    latest_run = get_latest_cns_sync_run(conn)
    running = is_cns_sync_running()
    if latest_run and latest_run["status"] == "running" and not running:
        latest_run = {**latest_run, "status": "interrupted"}
    settings = get_settings()
    enabled = bool(settings.auto_sync_cns and settings.auto_sync_cns_interval_hours > 0)
    auto_sync: dict[str, Any] = {
        "enabled": enabled,
        "interval_hours": settings.auto_sync_cns_interval_hours,
        "next_sync_at": None,
        "due_soon": False,
    }
    if enabled:
        from backend.services.schedule import compute_next_daily_sync, parse_daily_hhmm

        hour, minute = parse_daily_hhmm(settings.auto_sync_time)
        completed = conn.execute(
            "SELECT finished_at FROM cns_sync_runs WHERE status = 'completed' AND finished_at IS NOT NULL ORDER BY id DESC LIMIT 1"
        ).fetchone()
        fin_dt = parse_utc_timestamp(completed["finished_at"]) if completed else None
        next_sync_at, due_soon = compute_next_daily_sync(
            fin_dt,
            hour=hour,
            minute=minute,
            offset_minutes=5,
            tz_offset_hours=settings.auto_sync_tz_offset_hours,
        )
        auto_sync["next_sync_at"] = next_sync_at
        auto_sync["due_soon"] = due_soon

    return {
        "is_running": running,
        "has_data": cache["journals_count"] > 0,
        "latest_run": latest_run,
        "cache": cache,
        "auto_sync": auto_sync,
    }


def get_cns_head_to_head(
    conn: sqlite3.Connection,
    *,
    year_from: int = 2020,
    year_to: int | None = None,
    competitors: tuple[str, ...] = ("CELL", "NATURE", "SCIENCE"),
) -> dict[str, Any]:
    status = get_cns_status(conn)
    selected_codes = ["XINN", *[c for c in competitors if c in {"CELL", "NATURE", "SCIENCE"}]]
    if len(selected_codes) == 1:
        selected_codes = ["XINN", "CELL", "NATURE", "SCIENCE"]

    available_years = [
        int(r["year"])
        for r in conn.execute("SELECT DISTINCT year FROM cns_annual_metrics ORDER BY year ASC").fetchall()
    ]
    fallback_year = max(available_years) if available_years else datetime.now(timezone.utc).date().year
    effective_year_to = year_to if year_to is not None else fallback_year

    placeholders = ",".join("?" for _ in selected_codes)
    journals = [
        dict(r)
        for r in conn.execute(
            f"SELECT * FROM cns_journals WHERE code IN ({placeholders}) ORDER BY display_order ASC",
            selected_codes,
        ).fetchall()
    ]
    annual_rows = [
        dict(r)
        for r in conn.execute(
            f"""
            SELECT * FROM cns_annual_metrics
            WHERE journal_code IN ({placeholders}) AND year >= ? AND year <= ?
            ORDER BY year ASC
            """,
            [*selected_codes, year_from, effective_year_to],
        ).fetchall()
    ]

    all_years = sorted({r["year"] for r in annual_rows})
    ytd_year = max((r["year"] for r in annual_rows if r["is_ytd"] == 1), default=fallback_year)
    # Mature cohorts (excluding brand-new YTD year) for fair 50+/100+ milestone rates
    mature_years = [y for y in all_years if y < ytd_year] or all_years

    by_code_year: dict[tuple[str, int], dict[str, Any]] = {
        (r["journal_code"], r["year"]): r for r in annual_rows
    }
    by_code: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in annual_rows:
        by_code[r["journal_code"]].append(r)

    scorecard: list[dict[str, Any]] = []
    cited50_series: list[dict[str, Any]] = []
    cited100_series: list[dict[str, Any]] = []
    volume_series: list[dict[str, Any]] = []
    collab_series: list[dict[str, Any]] = []

    for j in journals:
        code = j["code"]
        j_rows = by_code.get(code, [])
        j_mature = [r for r in j_rows if r["year"] in mature_years]

        tot_pr = sum(r["peer_reviewed_count"] for r in j_rows)
        tot_mc = sum(r["multi_country_count"] for r in j_rows)
        tot_oa = sum(r["oa_count"] for r in j_rows)

        mat_pr = sum(r["peer_reviewed_count"] for r in j_mature)
        mat_c50 = sum(r["cited_50_count"] for r in j_mature)
        mat_c100 = sum(r["cited_100_count"] for r in j_mature)

        scorecard.append(
            {
                "code": code,
                "name": j["name"],
                "is_innovation": bool(j["is_innovation"]),
                "peer_reviewed_total": tot_pr,
                "avg_annual_papers": round(tot_pr / max(len(j_rows), 1)),
                "mature_peer_reviewed": mat_pr,
                "cited_50_count": mat_c50,
                "cited_50_pct": _pct(mat_c50, mat_pr),
                "cited_100_count": mat_c100,
                "cited_100_pct": _pct(mat_c100, mat_pr),
                "multi_country_count": tot_mc,
                "multi_country_pct": _pct(tot_mc, tot_pr),
                "oa_count": tot_oa,
                "oa_pct": _pct(tot_oa, tot_pr),
                "h_index": j["h_index"],
            }
        )

        cited50_series.append(
            {
                "code": code,
                "name": j["name"],
                "is_innovation": bool(j["is_innovation"]),
                "values": [by_code_year.get((code, yr), {}).get("cited_50_pct", 0.0) for yr in mature_years],
            }
        )
        cited100_series.append(
            {
                "code": code,
                "name": j["name"],
                "is_innovation": bool(j["is_innovation"]),
                "values": [by_code_year.get((code, yr), {}).get("cited_100_pct", 0.0) for yr in mature_years],
            }
        )
        volume_series.append(
            {
                "code": code,
                "name": j["name"],
                "is_innovation": bool(j["is_innovation"]),
                "values": [by_code_year.get((code, yr), {}).get("peer_reviewed_count", 0) for yr in all_years],
            }
        )
        collab_series.append(
            {
                "code": code,
                "name": j["name"],
                "is_innovation": bool(j["is_innovation"]),
                "values": [by_code_year.get((code, yr), {}).get("multi_country_pct", 0.0) for yr in all_years],
            }
        )

    # Exact weighted CNS pool averages (exact sum / exact total — zero unweighted approximations!)
    xinn_sc = next((s for s in scorecard if s["code"] == "XINN"), None)
    cns_scs = [s for s in scorecard if s["code"] != "XINN"]

    cns_mat_pr = sum(s["mature_peer_reviewed"] for s in cns_scs)
    cns_mat_c50 = sum(s["cited_50_count"] for s in cns_scs)
    cns_mat_c100 = sum(s["cited_100_count"] for s in cns_scs)
    cns_tot_pr = sum(s["peer_reviewed_total"] for s in cns_scs)
    cns_tot_mc = sum(s["multi_country_count"] for s in cns_scs)
    cns_tot_oa = sum(s["oa_count"] for s in cns_scs)

    mature_span = f"{mature_years[0]}–{mature_years[-1]}" if len(mature_years) >= 2 else (str(mature_years[0]) if mature_years else "")

    return {
        "has_data": status["has_data"],
        "status": status,
        "years": all_years,
        "available_years": available_years,
        "ytd_year": ytd_year,
        "mature_years": mature_years,
        "mature_span": mature_span,
        "kpis": {
            "xinn_cited_50_pct": xinn_sc["cited_50_pct"] if xinn_sc else 0.0,
            "xinn_cited_50_count": xinn_sc["cited_50_count"] if xinn_sc else 0,
            "xinn_mature_total": xinn_sc["mature_peer_reviewed"] if xinn_sc else 0,
            "cns_cited_50_pct": _pct(cns_mat_c50, cns_mat_pr),
            "xinn_cited_100_pct": xinn_sc["cited_100_pct"] if xinn_sc else 0.0,
            "xinn_cited_100_count": xinn_sc["cited_100_count"] if xinn_sc else 0,
            "cns_cited_100_pct": _pct(cns_mat_c100, cns_mat_pr),
            "xinn_multi_country_pct": xinn_sc["multi_country_pct"] if xinn_sc else 0.0,
            "cns_multi_country_pct": _pct(cns_tot_mc, cns_tot_pr),
            "xinn_oa_pct": xinn_sc["oa_pct"] if xinn_sc else 0.0,
            "cns_oa_pct": _pct(cns_tot_oa, cns_tot_pr),
        },
        "scorecard": scorecard,
        "cited50_series": cited50_series,
        "cited100_series": cited100_series,
        "volume_series": volume_series,
        "collab_series": collab_series,
    }


def _get_window_meta(conn: sqlite3.Connection, entity: str, time_window: str) -> dict[str, str] | None:
    row = conn.execute(
        """
        SELECT period_start, period_end, prior_start, prior_end
        FROM cns_window_meta
        WHERE entity = ? AND time_window = ?
        """,
        (entity, time_window),
    ).fetchone()
    return dict(row) if row else None


def _get_topic_trend_lines(
    conn: sqlite3.Connection,
    scope: str,
    candidate_topics: list[dict[str, Any]],
    max_series: int = 6,
) -> dict[str, Any]:
    rows = conn.execute(
        """
        SELECT topic_id, topic_name, field_name, month, paper_count, share_pct
        FROM topic_monthly_trends
        WHERE scope = ?
        ORDER BY month ASC
        """,
        (scope,),
    ).fetchall()
    if not rows:
        return {"months": [], "series": []}

    months = sorted({str(r["month"]) for r in rows})
    by_topic: dict[str, dict[str, Any]] = {}
    for r in rows:
        tid = str(r["topic_id"])
        entry = by_topic.get(tid)
        if entry is None:
            entry = {
                "topic_id": tid,
                "topic_name": str(r["topic_name"]),
                "field_name": str(r["field_name"] or "Multidisciplinary"),
                "counts": {},
                "shares": {},
            }
            by_topic[tid] = entry
        entry["counts"][str(r["month"])] = int(r["paper_count"] or 0)
        entry["shares"][str(r["month"])] = float(r["share_pct"] or 0.0)

    chosen_ids: list[str] = []
    for c in candidate_topics:
        tid = str(c.get("topic_id") or "")
        if tid in by_topic and tid not in chosen_ids:
            chosen_ids.append(tid)
            if len(chosen_ids) >= max_series:
                break

    series = []
    for tid in chosen_ids:
        entry = by_topic[tid]
        series.append(
            {
                "topic_id": entry["topic_id"],
                "topic_name": entry["topic_name"],
                "field_name": entry["field_name"],
                "counts": [entry["counts"].get(m, 0) for m in months],
                "shares": [round(entry["shares"].get(m, 0.0), 4) for m in months],
            }
        )
    return {"months": months, "series": series}


def get_cns_frontiers(
    conn: sqlite3.Connection,
    *,
    window: str = "3y",
    journal: str = "ALL",
    field: str | None = None,
    only_whitespace: bool = False,
) -> dict[str, Any]:
    win = window if window in {"3m", "6m", "12m", "3y"} else "3y"
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM cns_topics WHERE time_window = ? ORDER BY cns_recent_count DESC",
            (win,),
        ).fetchall()
    ]
    available_windows = [
        r["time_window"]
        for r in conn.execute("SELECT DISTINCT time_window FROM cns_topics ORDER BY time_window ASC").fetchall()
    ]
    j_key = (journal or "ALL").upper()
    if j_key == "CELL":
        journal_rows = [r for r in rows if r["cell_count"] > 0]
    elif j_key == "NATURE":
        journal_rows = [r for r in rows if r["nature_count"] > 0]
    elif j_key == "SCIENCE":
        journal_rows = [r for r in rows if r["science_count"] > 0]
    else:
        j_key = "ALL"
        journal_rows = [r for r in rows if r["cns_recent_count"] > 0]

    fields = sorted({r["field_name"] for r in journal_rows if r["field_name"]})

    filtered: list[dict[str, Any]] = []
    for r in journal_rows:
        if field and r["field_name"] != field:
            continue
        if j_key == "CELL":
            j_cnt = r["cell_count"]
        elif j_key == "NATURE":
            j_cnt = r["nature_count"]
        elif j_key == "SCIENCE":
            j_cnt = r["science_count"]
        else:
            j_cnt = r["cns_recent_count"]

        x_cnt = r["xinn_count"]
        g_pct = None if (win == "3m" or j_key != "ALL") else r["growth_pct"]
        signal = _classify_topic_coverage(x_cnt)

        if only_whitespace and signal != "gap":
            continue

        filtered.append(
            {
                **r,
                "growth_pct": g_pct,
                "active_cns_count": j_cnt,
                "signal": signal,
            }
        )

    if only_whitespace:
        filtered.sort(key=lambda x: (x["active_cns_count"], x["growth_pct"] or -9999.0), reverse=True)
    else:
        filtered.sort(key=lambda x: x["active_cns_count"], reverse=True)

    high_opp_count = sum(1 for t in filtered if t["signal"] == "gap")
    covered_count = sum(1 for t in filtered if t["xinn_count"] > 0)
    fastest = sorted(
        [t for t in filtered if t["growth_pct"] is not None],
        key=lambda x: x["growth_pct"],
        reverse=True,
    )

    trend_lines = {"months": [], "series": []} if j_key != "ALL" else _get_topic_trend_lines(conn, "cns", filtered)

    return {
        "window": win,
        "journal": j_key,
        "window_meta": _get_window_meta(conn, "topics", win),
        "available_windows": available_windows,
        "fields": fields,
        "summary": {
            "total_topics": len(filtered),
            "whitespace_count": high_opp_count,
            "covered_count": covered_count,
            "fastest_topic": fastest[0]["topic_name"] if fastest else None,
            "fastest_growth_pct": fastest[0]["growth_pct"] if fastest else None,
        },
        "trend_lines": trend_lines,
        "topics": filtered,
    }


def get_cns_top_papers(
    conn: sqlite3.Connection,
    *,
    window: str = "3y",
    journal: str = "ALL",
    year: int | None = None,
    field: str | None = None,
    q: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    win = window if window in {"7d", "30d", "3m", "6m", "12m", "3y"} else "3y"
    clauses: list[str] = ["time_window = ?"]
    params: list[Any] = [win]

    j_up = (journal or "ALL").upper()
    if j_up in {"CELL", "NATURE", "SCIENCE"}:
        clauses.append("journal_code = ?")
        params.append(j_up)
    if year is not None:
        clauses.append("publication_year = ?")
        params.append(year)
    if field:
        clauses.append("field_name = ?")
        params.append(field)
    if q and q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(title LIKE ? OR topic_name LIKE ? OR institutions_json LIKE ? OR doi LIKE ?)")
        params.extend([like, like, like, like])

    where_sql = f"WHERE {' AND '.join(clauses)}"

    fields = [
        r["field_name"]
        for r in conn.execute(
            "SELECT DISTINCT field_name FROM cns_top_papers WHERE time_window = ? AND field_name IS NOT NULL ORDER BY field_name ASC",
            (win,),
        ).fetchall()
    ]
    years = [
        r["publication_year"]
        for r in conn.execute(
            "SELECT DISTINCT publication_year FROM cns_top_papers WHERE time_window = ? AND publication_year IS NOT NULL ORDER BY publication_year DESC",
            (win,),
        ).fetchall()
    ]
    available_windows = [
        r["time_window"]
        for r in conn.execute("SELECT DISTINCT time_window FROM cns_top_papers ORDER BY time_window ASC").fetchall()
    ]

    total = conn.execute(f"SELECT COUNT(*) AS cnt FROM cns_top_papers {where_sql}", params).fetchone()["cnt"]
    offset = (max(page, 1) - 1) * page_size
    order_clause = "ORDER BY publication_date DESC, cited_by_count DESC" if win in {"7d", "30d"} else "ORDER BY cited_by_count DESC, publication_date DESC"
    rows = conn.execute(
        f"""
        SELECT * FROM cns_top_papers
        {where_sql}
        {order_clause}
        LIMIT ? OFFSET ?
        """,
        [*params, page_size, offset],
    ).fetchall()

    items = []
    for idx, r in enumerate(rows, start=offset + 1):
        items.append(
            {
                "rank": idx,
                "openalex_id": r["openalex_id"],
                "journal_code": r["journal_code"],
                "journal_name": r["journal_name"],
                "doi": r["doi"],
                "doi_url": r["doi_url"],
                "title": r["title"],
                "publication_date": r["publication_date"],
                "publication_year": r["publication_year"],
                "cited_by_count": r["cited_by_count"],
                "cites_ytd": r["cites_ytd"],
                "topic_name": r["topic_name"],
                "field_name": r["field_name"],
                "countries": [_country_label(c) for c in _safe_list(r["countries_json"])],
                "institutions": _safe_list(r["institutions_json"])[:3],
                "is_multi_country": bool(r["is_multi_country"]),
            }
        )

    ytd_row = conn.execute("SELECT MAX(year) AS yr FROM cns_annual_metrics WHERE is_ytd = 1").fetchone()
    ytd_year = (
        int(ytd_row["yr"])
        if (ytd_row and ytd_row["yr"] is not None)
        else (max(years) if years else datetime.now(timezone.utc).date().year)
    )

    pages = max(1, (total + page_size - 1) // page_size) if total else 1
    return {
        "window": win,
        "window_meta": _get_window_meta(conn, "papers", win),
        "available_windows": available_windows,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "fields": fields,
        "years": years,
        "ytd_year": ytd_year,
        "items": items,
    }


def get_balanced_recent_cns_papers(
    conn: sqlite3.Connection,
    *,
    window: str = "30d",
    per_journal: int = 4,
    limit: int = 12,
) -> dict[str, Any]:
    """Return newest peer-reviewed CNS papers balanced across Cell, Nature, and Science."""
    preferred = window if window in {"7d", "30d"} else "30d"
    rows_30 = conn.execute(
        "SELECT * FROM cns_top_papers WHERE time_window = ? ORDER BY publication_date DESC, openalex_id ASC",
        (preferred,),
    ).fetchall()
    effective_win = preferred
    all_rows = rows_30
    if not all_rows and preferred == "30d":
        effective_win = "7d"
        all_rows = conn.execute(
            "SELECT * FROM cns_top_papers WHERE time_window = '7d' ORDER BY publication_date DESC, openalex_id ASC"
        ).fetchall()

    selected: list[sqlite3.Row] = []
    selected_ids: set[str] = set()
    for j_code in ("CELL", "NATURE", "SCIENCE"):
        taken = 0
        for r in all_rows:
            if r["journal_code"] == j_code and r["openalex_id"] not in selected_ids:
                selected.append(r)
                selected_ids.add(r["openalex_id"])
                taken += 1
                if taken >= per_journal:
                    break

    if len(selected) < limit:
        for r in all_rows:
            if r["openalex_id"] not in selected_ids:
                selected.append(r)
                selected_ids.add(r["openalex_id"])
                if len(selected) >= limit:
                    break

    selected.sort(key=lambda r: r["journal_code"] or "")
    selected.sort(key=lambda r: r["publication_date"] or "", reverse=True)
    selected = selected[:limit]

    items = []
    for idx, r in enumerate(selected, start=1):
        items.append(
            {
                "rank": idx,
                "openalex_id": r["openalex_id"],
                "journal_code": r["journal_code"],
                "journal_name": r["journal_name"],
                "doi": r["doi"],
                "doi_url": r["doi_url"],
                "title": r["title"],
                "publication_date": r["publication_date"],
                "publication_year": r["publication_year"],
                "cited_by_count": r["cited_by_count"],
                "cites_ytd": r["cites_ytd"],
                "topic_name": r["topic_name"],
                "field_name": r["field_name"],
                "countries": [_country_label(c) for c in _safe_list(r["countries_json"])],
                "institutions": _safe_list(r["institutions_json"])[:3],
                "is_multi_country": bool(r["is_multi_country"]),
            }
        )

    return {
        "window": effective_win,
        "window_meta": _get_window_meta(conn, "papers", effective_win),
        "total": len(all_rows),
        "items": items,
    }


def _load_innovation_topic_coverage(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    """Return live 15-journal topic coverage counts keyed by OpenAlex topic_id."""
    cut_12m = (datetime.now(timezone.utc).date() - timedelta(days=365)).isoformat()
    pub_topic_rows = conn.execute(
        """
        SELECT pc.topic_id,
               COUNT(DISTINCT p.id) AS total_papers,
               SUM(CASE WHEN COALESCE(p.issue_date, printf('%04d-06-15', COALESCE(p.issue_year, 2020))) >= ? THEN 1 ELSE 0 END) AS recent_12m,
               GROUP_CONCAT(DISTINCT p.journal_code) AS journals_csv
        FROM publications p
        JOIN publication_citations pc ON pc.doi = p.doi
        WHERE COALESCE(pc.matched, 0) = 1 AND pc.topic_id IS NOT NULL
        GROUP BY pc.topic_id
        """,
        (cut_12m,),
    ).fetchall()
    return {
        r["topic_id"]: {
            "total": int(r["total_papers"] or 0),
            "recent_12m": int(r["recent_12m"] or 0),
            "journals": sorted(j for j in str(r["journals_csv"] or "").split(",") if j),
        }
        for r in pub_topic_rows
    }


def _classify_topic_coverage(count: int) -> str:
    """Classify topic coverage purely by Innovation paper count so gap + covered == total."""
    if count <= 0:
        return "gap"
    if count <= 2:
        return "early_coverage"
    return "strong_presence"


def get_global_hot_topics(
    conn: sqlite3.Connection,
    *,
    window: str = "6m",
    field: str | None = None,
    sort_by: str = "momentum",
    only_gaps: bool = False,
) -> dict[str, Any]:
    """Exact global OpenAlex peer-reviewed hot topics matched against all 15 Innovation journals."""
    win = window if window in {"7d", "30d", "3m", "6m", "12m"} else "6m"
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM global_hot_topics WHERE time_window = ?",
            (win,),
        ).fetchall()
    ]
    available_windows = [
        r["time_window"]
        for r in conn.execute("SELECT DISTINCT time_window FROM global_hot_topics ORDER BY time_window ASC").fetchall()
    ]
    fields = sorted({r["field_name"] for r in rows if r["field_name"]})

    inn_map = _load_innovation_topic_coverage(conn)
    inn_topics_synced = len(inn_map) > 0

    enriched: list[dict[str, Any]] = []
    for r in rows:
        if field and r["field_name"] != field:
            continue
        cov = inn_map.get(r["topic_id"], {"total": 0, "recent_12m": 0, "journals": []})
        inn_total = cov["total"]
        signal = _classify_topic_coverage(inn_total)

        if only_gaps and signal != "gap":
            continue

        enriched.append(
            {
                **r,
                "innovation_papers": inn_total,
                "innovation_recent_12m": cov["recent_12m"],
                "innovation_journals": cov["journals"],
                "signal": signal,
            }
        )

    if sort_by == "volume":
        enriched.sort(key=lambda x: (x["recent_count"], x["share_momentum_pct"] or -9999.0), reverse=True)
    else:
        enriched.sort(
            key=lambda x: (
                1 if x["share_momentum_pct"] is not None else 0,
                x["share_momentum_pct"] if x["share_momentum_pct"] is not None else -9999.0,
                x["recent_count"],
            ),
            reverse=True,
        )

    fastest = max(
        [t for t in enriched if t["share_momentum_pct"] is not None],
        key=lambda x: (x["share_momentum_pct"], x["recent_count"]),
        default=None,
    )
    meta = _get_window_meta(conn, "global_topics", win)
    return {
        "window": win,
        "window_meta": meta,
        "available_windows": available_windows,
        "innovation_topics_synced": inn_topics_synced,
        "fields": fields,
        "summary": {
            "total_topics": len(enriched),
            "gap_count": sum(1 for t in enriched if t["signal"] == "gap"),
            "covered_count": sum(1 for t in enriched if t["innovation_papers"] > 0),
            "fastest_topic": fastest["topic_name"] if fastest else None,
            "fastest_momentum_pct": fastest["share_momentum_pct"] if fastest else None,
            "total_recent_global": rows[0]["total_recent_global"] if rows else 0,
            "total_prev_global": rows[0]["total_prev_global"] if rows else 0,
        },
        "trend_lines": _get_topic_trend_lines(conn, "global", enriched),
        "topics": enriched,
    }


def get_preprint_hot_topics(
    conn: sqlite3.Connection,
    *,
    window: str = "30d",
    server: str = "ALL",
    field: str | None = None,
    sort_by: str = "momentum",
    only_gaps: bool = False,
) -> dict[str, Any]:
    """Curated scholarly preprint hot topics (arXiv/bioRxiv/medRxiv/ChemRxiv) matched against all 15 journals."""
    win = window if window in {"14d", "30d"} else "30d"
    srv = (server or "ALL").upper()
    if srv not in {"ALL", "ARXIV", "BIORXIV", "MEDRXIV", "CHEMRXIV"}:
        srv = "ALL"

    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM preprint_hot_topics WHERE time_window = ? AND server_scope = ?",
            (win, srv),
        ).fetchall()
    ]
    available_windows = [
        r["time_window"]
        for r in conn.execute("SELECT DISTINCT time_window FROM preprint_hot_topics ORDER BY time_window ASC").fetchall()
    ]
    fields = sorted({r["field_name"] for r in rows if r["field_name"]})

    inn_map = _load_innovation_topic_coverage(conn)
    inn_topics_synced = len(inn_map) > 0

    enriched: list[dict[str, Any]] = []
    for r in rows:
        if field and r["field_name"] != field:
            continue
        active_cnt = int(r["recent_count"] or 0)
        cov = inn_map.get(r["topic_id"], {"total": 0, "recent_12m": 0, "journals": []})
        inn_total = cov["total"]
        signal = _classify_topic_coverage(inn_total)
        if only_gaps and signal != "gap":
            continue

        enriched.append(
            {
                **r,
                "active_preprint_count": active_cnt,
                "innovation_papers": inn_total,
                "innovation_recent_12m": cov["recent_12m"],
                "innovation_journals": cov["journals"],
                "signal": signal,
            }
        )

    effective_sort = "volume" if sort_by == "volume" else "momentum"
    if effective_sort == "volume":
        enriched.sort(
            key=lambda x: (x["active_preprint_count"], x["share_momentum_pct"] or -9999.0),
            reverse=True,
        )
    else:
        enriched.sort(
            key=lambda x: (
                1 if x["share_momentum_pct"] is not None else 0,
                x["share_momentum_pct"] if x["share_momentum_pct"] is not None else -9999.0,
                x["active_preprint_count"],
            ),
            reverse=True,
        )

    fastest = max(
        [t for t in enriched if t["share_momentum_pct"] is not None],
        key=lambda x: (x["share_momentum_pct"], x["active_preprint_count"]),
        default=None,
    )
    meta = _get_window_meta(conn, "preprint_topics", win)
    return {
        "window": win,
        "server": srv,
        "effective_sort": effective_sort,
        "window_meta": meta,
        "available_windows": available_windows,
        "innovation_topics_synced": inn_topics_synced,
        "fields": fields,
        "summary": {
            "total_topics": len(enriched),
            "gap_count": sum(1 for t in enriched if t["signal"] == "gap"),
            "covered_count": sum(1 for t in enriched if t["innovation_papers"] > 0),
            "fastest_topic": fastest["topic_name"] if fastest else None,
            "fastest_momentum_pct": fastest["share_momentum_pct"] if fastest else None,
            "total_recent_preprints": rows[0]["total_recent_preprints"] if rows else 0,
            "total_prev_preprints": rows[0]["total_prev_preprints"] if rows else 0,
        },
        "topics": enriched,
    }
