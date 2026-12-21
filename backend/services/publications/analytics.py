"""Analytics queries for internal comparison across The Innovation journal family."""

from __future__ import annotations

import json
import sqlite3
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Any

from backend.services.publications.repository import get_import_history, get_latest_import


@dataclass(frozen=True)
class DashboardFilter:
    year_from: int | None = None
    year_to: int | None = None
    month_from: str | None = None
    month_to: str | None = None
    journals: tuple[str, ...] = ()
    macro_category: str | None = None
    include_planned: bool = True


def _parse_ym_int(raw: str | None) -> int | None:
    if not raw:
        return None
    parts = raw.strip().split("-")
    if len(parts) != 2 or not (parts[0].isdigit() and parts[1].isdigit()):
        return None
    yr, mo = int(parts[0]), int(parts[1])
    if not (1900 <= yr <= 2200 and 1 <= mo <= 12):
        return None
    return yr * 100 + mo


def _build_where(f: DashboardFilter, alias: str = "p", *, include_undated: bool = False) -> tuple[str, list[Any]]:
    """WHERE clause for the shared filters.

    include_undated keeps papers with no issue date whatever the date range (the catalogue uses it,
    so those papers can still be found and fixed; charts by date leave them out).
    """
    clauses: list[str] = []
    params: list[Any] = []
    ym_from = _parse_ym_int(f.month_from)
    ym_to = _parse_ym_int(f.month_to)
    if ym_from is not None:
        clauses.append(f"({alias}.issue_year * 100 + COALESCE({alias}.issue_month, 1)) >= ?")
        params.append(ym_from)
    elif f.year_from is not None:
        clauses.append(f"{alias}.issue_year >= ?")
        params.append(f.year_from)
    if ym_to is not None:
        clauses.append(f"({alias}.issue_year * 100 + COALESCE({alias}.issue_month, 12)) <= ?")
        params.append(ym_to)
    elif f.year_to is not None:
        clauses.append(f"{alias}.issue_year <= ?")
        params.append(f.year_to)
    if include_undated and clauses:
        clauses = [f"({alias}.issue_year IS NULL OR ({' AND '.join(clauses)}))"]
    if f.journals:
        placeholders = ",".join("?" for _ in f.journals)
        clauses.append(f"({alias}.journal_code IN ({placeholders}) OR {alias}.journal_name IN ({placeholders}))")
        params.extend(f.journals)
        params.extend(f.journals)
    if f.macro_category:
        clauses.append(f"{alias}.macro_category = ?")
        params.append(f.macro_category)
    if not f.include_planned:
        clauses.append(f"{alias}.is_planned = 0")
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


def _pct(part: int | float, total: int | float) -> float:
    if not total:
        return 0.0
    return round((part / total) * 100.0, 1)


def _is_wechat_blank(row: sqlite3.Row) -> bool:
    """Blank Excel WeChat cell means not yet recorded (unknown), not explicitly unpromoted."""
    return row["wechat_status"] == "not_promoted" and not (row["wechat_raw"] or "").strip()


def _median_or_none(values: list[int | float]) -> float | None:
    if not values:
        return None
    return round(float(statistics.median(values)), 1)


_MONTH_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _growth_period(rows: list[sqlite3.Row], f: DashboardFilter) -> dict[str, int] | None:
    """Same-months comparison for year-over-year growth, using published papers only.

    The latest year with published (not planned) papers is compared with the year before, over the
    months both years cover: from January (or the filter's start month, if it falls in the earlier
    year) to the latest published month of the latest year. A planned issue next year, or a new year
    with only one month published, can no longer be compared against a whole year.
    """
    published = [r for r in rows if not r["is_planned"] and r["issue_year"] is not None]
    if not published:
        return None
    year = max(r["issue_year"] for r in published)
    months = [r["issue_month"] for r in published if r["issue_year"] == year and r["issue_month"] is not None]
    month_to = max(months) if months else 12
    month_from = 1
    ym_from = _parse_ym_int(f.month_from)
    if ym_from is None and f.year_from is not None:
        ym_from = f.year_from * 100 + 1
    if ym_from is not None:
        if ym_from // 100 >= year:
            return None
        if ym_from // 100 == year - 1:
            month_from = ym_from % 100
    if month_from > month_to:
        return None
    return {"year": year, "prev_year": year - 1, "month_from": month_from, "month_to": month_to}


def _count_in_period(rows: list[sqlite3.Row], year: int, month_from: int, month_to: int) -> int:
    """Published papers in `year` between month_from and month_to (a paper with no month counts only for a full year)."""
    full_year = month_from == 1 and month_to == 12
    n = 0
    for r in rows:
        if r["is_planned"] or r["issue_year"] != year:
            continue
        m = r["issue_month"]
        if (m is None and full_year) or (m is not None and month_from <= m <= month_to):
            n += 1
    return n


def _growth_label(period: dict[str, int]) -> str:
    m0, m1 = period["month_from"], period["month_to"]
    y, py = period["year"], period["prev_year"]
    if m0 == 1 and m1 == 12:
        return f"{y} vs {py}"
    months = _MONTH_ABBR[m0 - 1] if m0 == m1 else f"{_MONTH_ABBR[m0 - 1]}–{_MONTH_ABBR[m1 - 1]}"
    return f"{months} {y} vs {months} {py}"


def get_filter_options(conn: sqlite3.Connection) -> dict[str, Any]:
    journals = [
        dict(r)
        for r in conn.execute(
            """
            SELECT j.id, j.name, j.short_code, j.display_order, j.is_flagship,
                   j.launch_date, j.launch_year, COUNT(p.id) AS publication_count
            FROM journals j
            LEFT JOIN publications p ON p.journal_id = j.id
            GROUP BY j.id
            ORDER BY j.display_order ASC
            """
        ).fetchall()
    ]
    years = [
        r["issue_year"]
        for r in conn.execute(
            "SELECT DISTINCT issue_year FROM publications WHERE issue_year IS NOT NULL ORDER BY issue_year ASC"
        ).fetchall()
    ]
    ym_bounds = conn.execute(
        """
        SELECT MIN(issue_year * 100 + COALESCE(issue_month, 1)) AS min_ym,
               MAX(issue_year * 100 + COALESCE(issue_month, 12)) AS max_ym
        FROM publications
        WHERE issue_year IS NOT NULL
        """
    ).fetchone()
    months: list[str] = []
    if ym_bounds and ym_bounds["min_ym"] and ym_bounds["max_ym"]:
        y_cur, m_cur = divmod(int(ym_bounds["min_ym"]), 100)
        y_end, m_end = divmod(int(ym_bounds["max_ym"]), 100)
        while (y_cur, m_cur) <= (y_end, m_end):
            months.append(f"{y_cur:04d}-{m_cur:02d}")
            m_cur += 1
            if m_cur > 12:
                m_cur = 1
                y_cur += 1
    macro_categories = [
        r["macro_category"]
        for r in conn.execute(
            "SELECT macro_category, COUNT(*) AS c FROM publications GROUP BY macro_category ORDER BY c DESC"
        ).fetchall()
    ]
    categories = [
        r["category"]
        for r in conn.execute(
            "SELECT category, COUNT(*) AS c FROM publications GROUP BY category ORDER BY c DESC"
        ).fetchall()
    ]
    collections = [
        dict(r)
        for r in conn.execute(
            "SELECT id, code, name_en, name_zh, display_order FROM virtual_collections ORDER BY display_order ASC"
        ).fetchall()
    ]
    live_pub_count = conn.execute("SELECT COUNT(*) AS cnt FROM publications").fetchone()["cnt"]
    live_vc_count = len(collections)
    live_j_count = len(journals)
    return {
        "has_data": len(journals) > 0,
        "latest_import": get_latest_import(conn),
        "import_history": get_import_history(conn, limit=5),
        "catalog_counts": {
            "publications": live_pub_count,
            "journals": live_j_count,
            "collections": live_vc_count,
        },
        "journals": journals,
        "years": years,
        "months": months,
        "macro_categories": macro_categories,
        "categories": categories,
        "collections": collections,
    }


def get_overview(conn: sqlite3.Connection, f: DashboardFilter) -> dict[str, Any]:
    latest_import = get_latest_import(conn)
    where_sql, params = _build_where(f, "p")

    rows = conn.execute(
        f"""
        SELECT p.id, p.journal_id, p.journal_name, p.journal_code, j.is_flagship,
               p.volume, p.issue, p.issue_year, p.issue_month, p.is_planned, p.is_embargo,
               p.category, p.macro_category, p.wechat_raw, p.wechat_status, p.wechat_lag_days
        FROM publications p
        JOIN journals j ON j.id = p.journal_id
        {where_sql}
        """,
        params,
    ).fetchall()

    total = len(rows)
    active_journals = len({r["journal_id"] for r in rows})
    total_issues = len({(r["journal_id"], r["volume"], r["issue"]) for r in rows})
    flagship_count = sum(1 for r in rows if r["is_flagship"] == 1)
    sister_count = total - flagship_count
    planned_count = sum(1 for r in rows if r["is_planned"] == 1)
    embargo_count = sum(1 for r in rows if r["is_embargo"] == 1)

    original_research = sum(1 for r in rows if r["macro_category"] == "Original Research")
    reviews = sum(1 for r in rows if r["macro_category"] == "Review & Synthesis")
    commentary = sum(1 for r in rows if r["macro_category"] == "Opinion & Commentary")
    news_features = sum(1 for r in rows if r["macro_category"] == "News & Features")

    wc_promoted = sum(1 for r in rows if r["wechat_status"] == "promoted")
    wc_pending = sum(1 for r in rows if r["wechat_status"] == "pending")
    wc_blank = sum(1 for r in rows if _is_wechat_blank(r))
    wc_recorded = total - wc_blank
    wc_lags = [r["wechat_lag_days"] for r in rows if r["wechat_lag_days"] is not None]

    # Year-over-year growth: published papers only, same months in both years (see _growth_period)
    year_counts = Counter(r["issue_year"] for r in rows if r["issue_year"] is not None)
    sorted_years = sorted(year_counts.keys())
    yoy_growth_pct: float | None = None
    yoy_label: str | None = None
    yoy_period = _growth_period(rows, f)
    if yoy_period:
        n_curr = _count_in_period(rows, yoy_period["year"], yoy_period["month_from"], yoy_period["month_to"])
        n_prev = _count_in_period(rows, yoy_period["prev_year"], yoy_period["month_from"], yoy_period["month_to"])
        if n_prev > 0:
            yoy_growth_pct = round(((n_curr - n_prev) / n_prev) * 100.0, 1)
            yoy_label = _growth_label(yoy_period)
        else:
            yoy_period = None

    # Multi-collection interdisciplinary papers within filtered publication set
    pub_ids = {r["id"] for r in rows}
    multi_vc_count = 0
    if pub_ids:
        vc_links = conn.execute(
            "SELECT publication_id, COUNT(DISTINCT collection_id) AS cnt FROM publication_collections WHERE publication_id IS NOT NULL GROUP BY publication_id"
        ).fetchall()
        multi_vc_count = sum(1 for r in vc_links if r["publication_id"] in pub_ids and r["cnt"] >= 2)

    undated_where, undated_params = _build_where(
        replace(f, month_from=None, month_to=None, year_from=None, year_to=None), "p"
    )
    undated_sql = f"{undated_where} AND p.issue_year IS NULL" if undated_where else "WHERE p.issue_year IS NULL"
    undated_count = conn.execute(
        f"SELECT COUNT(*) AS cnt FROM publications p {undated_sql}", undated_params
    ).fetchone()["cnt"]

    dq_rows = conn.execute(
        "SELECT severity, COUNT(*) AS cnt FROM data_quality_issues GROUP BY severity"
    ).fetchall()
    dq_summary = {r["severity"]: r["cnt"] for r in dq_rows}
    dq_total = sum(dq_summary.values())

    vc_total = conn.execute("SELECT COUNT(*) AS cnt FROM virtual_collections").fetchone()["cnt"]

    # Compact period span label so KPI chips never overflow
    yms_present = sorted(
        (r["issue_year"], r["issue_month"])
        for r in rows
        if r["issue_year"] is not None and r["issue_month"] is not None
    )
    if len(sorted_years) == 1 and yms_present:
        y0, m0 = yms_present[0]
        _, m1 = yms_present[-1]
        if m0 == m1:
            span_label = f"{y0:04d}-{m0:02d}"
        elif m0 == 1 and m1 == 12:
            span_label = f"{y0:04d}"
        else:
            span_label = f"{y0:04d}.{m0:02d}–{m1:02d}"
    elif sorted_years:
        span_label = f"{sorted_years[0]}–{sorted_years[-1]}"
    else:
        span_label = "N/A"

    return {
        "has_data": total > 0 or latest_import is not None,
        "latest_import": latest_import,
        "kpis": {
            "total_publications": total,
            "active_journals": active_journals,
            "total_issues": total_issues,
            "avg_articles_per_issue": round(total / total_issues, 1) if total_issues else 0.0,
            "flagship_count": flagship_count,
            "flagship_share_pct": _pct(flagship_count, total),
            "sister_count": sister_count,
            "sister_share_pct": _pct(sister_count, total),
            "original_research_count": original_research,
            "original_research_pct": _pct(original_research, total),
            "review_count": reviews,
            "review_pct": _pct(reviews, total),
            "commentary_count": commentary,
            "commentary_pct": _pct(commentary, total),
            "news_count": news_features,
            "news_pct": _pct(news_features, total),
            "wechat_promoted_count": wc_promoted,
            "wechat_pending_count": wc_pending,
            "wechat_recorded_count": wc_recorded,
            "wechat_blank_count": wc_blank,
            "wechat_rate_pct": _pct(wc_promoted, wc_recorded),
            "wechat_median_lag_days": _median_or_none(wc_lags),
            "virtual_collections_count": vc_total,
            "multi_collection_count": multi_vc_count,
            "multi_collection_pct": _pct(multi_vc_count, total),
            "planned_count": planned_count,
            "embargo_count": embargo_count,
            "yoy_growth_pct": yoy_growth_pct,
            "yoy_label": yoy_label,
            "yoy_period": yoy_period,
            "undated_count": undated_count,
            "year_span": span_label,
            "quality_issues_total": dq_total,
            "quality_errors": dq_summary.get("error", 0),
            "quality_warnings": dq_summary.get("warning", 0),
            "quality_info": dq_summary.get("info", 0),
        },
    }


def get_journal_comparison(conn: sqlite3.Connection, f: DashboardFilter) -> dict[str, Any]:
    where_sql, params = _build_where(f, "p")
    rows = conn.execute(
        f"""
        SELECT p.id, p.journal_id, p.journal_name, p.journal_code,
               j.display_order, j.is_flagship, j.launch_date, j.launch_year,
               p.volume, p.issue, p.issue_date, p.issue_year, p.issue_month, p.is_planned,
               p.macro_category, p.category, p.wechat_raw, p.wechat_status, p.wechat_lag_days
        FROM publications p
        JOIN journals j ON j.id = p.journal_id
        {where_sql}
        ORDER BY j.display_order ASC, p.issue_date ASC
        """,
        params,
    ).fetchall()

    # Map publication_id -> collection count
    vc_counts: dict[int, int] = {
        r["publication_id"]: r["cnt"]
        for r in conn.execute(
            "SELECT publication_id, COUNT(DISTINCT collection_id) AS cnt FROM publication_collections WHERE publication_id IS NOT NULL GROUP BY publication_id"
        ).fetchall()
    }

    by_journal: dict[int, list[sqlite3.Row]] = defaultdict(list)
    all_years: set[int] = set()
    for r in rows:
        by_journal[r["journal_id"]].append(r)
        if r["issue_year"] is not None:
            all_years.add(r["issue_year"])
    sorted_years = sorted(all_years)
    growth_period = _growth_period(rows, f)

    scorecards: list[dict[str, Any]] = []
    annual_series: list[dict[str, Any]] = []

    # Preserve journal display order
    journal_order = conn.execute(
        "SELECT id, name, short_code, display_order, is_flagship, launch_date, launch_year, volume_issue_summary FROM journals ORDER BY display_order ASC"
    ).fetchall()

    for j in journal_order:
        j_rows = by_journal.get(j["id"], [])
        if not j_rows:
            continue
        n = len(j_rows)
        issues = {(r["volume"], r["issue"]) for r in j_rows}
        issue_count = len(issues)
        years_active = sorted({r["issue_year"] for r in j_rows if r["issue_year"] is not None})
        orig = sum(1 for r in j_rows if r["macro_category"] == "Original Research")
        rev = sum(1 for r in j_rows if r["macro_category"] == "Review & Synthesis")
        comm = sum(1 for r in j_rows if r["macro_category"] == "Opinion & Commentary")
        news = sum(1 for r in j_rows if r["macro_category"] == "News & Features")
        wc_prom = sum(1 for r in j_rows if r["wechat_status"] == "promoted")
        wc_pend = sum(1 for r in j_rows if r["wechat_status"] == "pending")
        wc_blank = sum(1 for r in j_rows if _is_wechat_blank(r))
        wc_recorded = n - wc_blank
        lags = [r["wechat_lag_days"] for r in j_rows if r["wechat_lag_days"] is not None]
        multi_vc = sum(1 for r in j_rows if vc_counts.get(r["id"], 0) >= 2)
        non_planned_dates = [r["issue_date"] for r in j_rows if r["issue_date"] and not r["is_planned"]]
        latest_date = max(non_planned_dates) if non_planned_dates else None

        yr_counts = Counter(r["issue_year"] for r in j_rows if r["issue_year"] is not None)
        yoy_pct: float | None = None
        yoy_new = False
        if growth_period:
            gp = growth_period
            n_curr = _count_in_period(j_rows, gp["year"], gp["month_from"], gp["month_to"])
            n_prev = _count_in_period(j_rows, gp["prev_year"], gp["month_from"], gp["month_to"])
            if n_prev > 0:
                yoy_pct = round(((n_curr - n_prev) / n_prev) * 100.0, 1)
            elif n_curr > 0:
                yoy_new = True  # no papers in the earlier period: a new journal, not a % change

        scorecards.append(
            {
                "journal_id": j["id"],
                "name": j["name"],
                "short_name": j["name"].replace("The Innovation ", "") if j["name"] != "The Innovation" else "The Innovation (Flagship)",
                "short_code": j["short_code"],
                "is_flagship": bool(j["is_flagship"]),
                "launch_date": j["launch_date"],
                "launch_year": j["launch_year"],
                "latest_issue_date": latest_date,
                "active_years_count": len(years_active),
                "total_publications": n,
                "issue_count": issue_count,
                "avg_per_issue": round(n / issue_count, 1) if issue_count else 0.0,
                "original_research_count": orig,
                "original_research_pct": _pct(orig, n),
                "review_count": rev,
                "review_pct": _pct(rev, n),
                "commentary_count": comm,
                "commentary_pct": _pct(comm, n),
                "news_count": news,
                "news_pct": _pct(news, n),
                "wechat_promoted_count": wc_prom,
                "wechat_pending_count": wc_pend,
                "wechat_recorded_count": wc_recorded,
                "wechat_blank_count": wc_blank,
                "wechat_rate_pct": _pct(wc_prom, wc_recorded),
                "median_wechat_lag": _median_or_none(lags),
                "multi_vc_pct": _pct(multi_vc, n),
                "yoy_growth_pct": yoy_pct,
                "yoy_new": yoy_new,
                "by_year": {str(y): yr_counts.get(y, 0) for y in sorted_years},
            }
        )
        annual_series.append(
            {
                "name": j["name"],
                "short_code": j["short_code"],
                "is_flagship": bool(j["is_flagship"]),
                "counts": [yr_counts.get(y, 0) for y in sorted_years],
            }
        )

    return {
        "years": sorted_years,
        "growth_period": growth_period,
        "journals": scorecards,
        "annual_series": annual_series,
    }


def get_trends(conn: sqlite3.Connection, f: DashboardFilter) -> dict[str, Any]:
    where_sql, params = _build_where(f, "p")
    rows = conn.execute(
        f"""
        SELECT p.id, p.journal_id, p.journal_name, p.journal_code, j.is_flagship,
               p.volume, p.issue, p.issue_year, p.issue_month, p.is_planned
        FROM publications p
        JOIN journals j ON j.id = p.journal_id
        {where_sql}
        """,
        params,
    ).fetchall()

    vc_counts: dict[int, int] = {
        r["publication_id"]: int(r["cnt"])
        for r in conn.execute(
            "SELECT publication_id, COUNT(DISTINCT collection_id) AS cnt FROM publication_collections WHERE publication_id IS NOT NULL GROUP BY publication_id"
        ).fetchall()
    }

    annual_buckets: dict[int, dict[str, Any]] = {}
    monthly_buckets: dict[str, dict[str, Any]] = {}
    issue_cadence: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    seen_issues_by_j_yr: dict[tuple[str, int], set[tuple[int, int]]] = defaultdict(set)

    for r in rows:
        yr = r["issue_year"]
        mo = r["issue_month"]
        if yr is not None:
            b = annual_buckets.setdefault(
                yr,
                {"year": yr, "total": 0, "flagship": 0, "sister": 0, "multi_vc": 0, "journals": set(), "issues": set()},
            )
            b["total"] += 1
            if r["is_flagship"]:
                b["flagship"] += 1
            else:
                b["sister"] += 1
            if vc_counts.get(r["id"], 0) >= 2:
                b["multi_vc"] += 1
            b["journals"].add(r["journal_id"])
            b["issues"].add((r["journal_id"], r["volume"], r["issue"]))
            seen_issues_by_j_yr[(r["journal_code"], yr)].add((r["volume"], r["issue"]))

        if yr is not None and mo is not None:
            ym = f"{yr:04d}-{mo:02d}"
            mb = monthly_buckets.setdefault(
                ym,
                {"total": 0, "flagship": 0, "sister": 0, "journals": set(), "issues": set()},
            )
            mb["total"] += 1
            if r["is_flagship"]:
                mb["flagship"] += 1
            else:
                mb["sister"] += 1
            mb["journals"].add(r["journal_id"])
            mb["issues"].add((r["journal_id"], r["volume"], r["issue"]))

    annual: list[dict[str, Any]] = []
    prev_total: int | None = None
    for yr in sorted(annual_buckets.keys()):
        b = annual_buckets[yr]
        issues_cnt = len(b["issues"])
        yoy = round(((b["total"] - prev_total) / prev_total) * 100.0, 1) if prev_total else None
        annual.append(
            {
                "year": yr,
                "total": b["total"],
                "flagship": b["flagship"],
                "sister": b["sister"],
                "sister_share_pct": _pct(b["sister"], b["total"]),
                "multi_collection_pct": _pct(b["multi_vc"], b["total"]),
                "active_journals": len(b["journals"]),
                "issues_count": issues_cnt,
                "avg_per_issue": round(b["total"] / issues_cnt, 1) if issues_cnt else 0.0,
                "yoy_growth_pct": yoy,
            }
        )
        prev_total = b["total"]

    monthly = []
    prev_mo_total: int | None = None
    for ym in sorted(monthly_buckets.keys()):
        mb = monthly_buckets[ym]
        mom = round(((mb["total"] - prev_mo_total) / prev_mo_total) * 100.0, 1) if prev_mo_total else None
        monthly.append(
            {
                "period": ym,
                "total": mb["total"],
                "flagship": mb["flagship"],
                "sister": mb["sister"],
                "active_journals": len(mb["journals"]),
                "issues_count": len(mb["issues"]),
                "mom_growth_pct": mom,
            }
        )
        prev_mo_total = mb["total"]

    for (jcode, yr), iss_set in seen_issues_by_j_yr.items():
        issue_cadence[jcode][yr] = len(iss_set)

    # Journal launch timeline
    launches = [
        dict(r)
        for r in conn.execute(
            """
            SELECT name, short_code, is_flagship, launch_date, launch_year
            FROM journals
            ORDER BY launch_date ASC, display_order ASC
            """
        ).fetchall()
    ]

    return {
        "annual": annual,
        "monthly": monthly,
        "issue_cadence": {k: dict(sorted(v.items())) for k, v in issue_cadence.items()},
        "launches": launches,
    }


def get_categories(conn: sqlite3.Connection, f: DashboardFilter) -> dict[str, Any]:
    where_sql, params = _build_where(f, "p")
    rows = conn.execute(
        f"""
        SELECT p.journal_name, p.journal_code, j.display_order,
               p.issue_year, p.category, p.macro_category
        FROM publications p
        JOIN journals j ON j.id = p.journal_id
        {where_sql}
        """,
        params,
    ).fetchall()

    total = len(rows)
    cat_counter = Counter(r["category"] for r in rows)
    macro_counter = Counter(r["macro_category"] for r in rows)

    macro_order = ["Original Research", "Review & Synthesis", "Opinion & Commentary", "News & Features", "Other"]
    macro_present = [m for m in macro_order if macro_counter.get(m, 0) > 0]

    # Journal x Macro breakdown
    j_meta: dict[str, tuple[int, str]] = {}
    j_macro: dict[str, Counter[str]] = defaultdict(Counter)
    yr_macro: dict[int, Counter[str]] = defaultdict(Counter)

    for r in rows:
        j_meta[r["journal_code"]] = (r["display_order"], r["journal_name"])
        j_macro[r["journal_code"]][r["macro_category"]] += 1
        if r["issue_year"] is not None:
            yr_macro[r["issue_year"]][r["macro_category"]] += 1

    by_journal = []
    for code, (_, jname) in sorted(j_meta.items(), key=lambda item: item[1][0]):
        j_tot = sum(j_macro[code].values())
        by_journal.append(
            {
                "journal_code": code,
                "journal_name": jname,
                "short_name": jname.replace("The Innovation ", "") if jname != "The Innovation" else "The Innovation",
                "total": j_tot,
                "counts": {m: j_macro[code].get(m, 0) for m in macro_present},
                "pcts": {m: _pct(j_macro[code].get(m, 0), j_tot) for m in macro_present},
            }
        )

    by_year = []
    for yr in sorted(yr_macro.keys()):
        y_tot = sum(yr_macro[yr].values())
        by_year.append(
            {
                "year": yr,
                "total": y_tot,
                "counts": {m: yr_macro[yr].get(m, 0) for m in macro_present},
                "pcts": {m: _pct(yr_macro[yr].get(m, 0), y_tot) for m in macro_present},
            }
        )

    return {
        "total": total,
        "macro_order": macro_present,
        "macro_summary": [
            {"macro_category": m, "count": macro_counter[m], "pct": _pct(macro_counter[m], total)}
            for m in macro_present
        ],
        "detailed": [
            {"category": c, "count": cnt, "pct": _pct(cnt, total)}
            for c, cnt in cat_counter.most_common()
        ],
        "by_journal": by_journal,
        "by_year": by_year,
    }


def get_collections(conn: sqlite3.Connection, f: DashboardFilter) -> dict[str, Any]:
    where_sql, params = _build_where(f, "p")
    pub_rows = conn.execute(
        f"""
        SELECT p.id, p.journal_code, p.journal_name, j.display_order, j.is_flagship,
               p.disciplines_json, p.wechat_raw, p.wechat_status
        FROM publications p
        JOIN journals j ON j.id = p.journal_id
        {where_sql}
        """,
        params,
    ).fetchall()

    pub_map = {r["id"]: r for r in pub_rows}

    vcs = [
        dict(r)
        for r in conn.execute(
            "SELECT id, code, display_order, name_en, name_zh, summary_count FROM virtual_collections ORDER BY display_order ASC"
        ).fetchall()
    ]
    vc_by_id = {v["id"]: v for v in vcs}

    links = conn.execute(
        "SELECT collection_id, publication_id FROM publication_collections WHERE publication_id IS NOT NULL"
    ).fetchall()

    vc_pub_ids: dict[int, set[int]] = defaultdict(set)
    pub_vc_ids: dict[int, set[int]] = defaultdict(set)
    heatmap_counts: dict[tuple[str, str], int] = Counter()
    seen_pairs: set[tuple[int, int]] = set()

    for lnk in links:
        pid = lnk["publication_id"]
        cid = lnk["collection_id"]
        if pid not in pub_map or cid not in vc_by_id or (cid, pid) in seen_pairs:
            continue
        seen_pairs.add((cid, pid))
        vc_pub_ids[cid].add(pid)
        pub_vc_ids[pid].add(cid)
        heatmap_counts[(pub_map[pid]["journal_code"], vc_by_id[cid]["code"])] += 1

    collections_summary = []
    for v in vcs:
        pids = vc_pub_ids.get(v["id"], set())
        n = len(pids)
        flag = sum(1 for pid in pids if pub_map[pid]["is_flagship"] == 1)
        wc = sum(1 for pid in pids if pub_map[pid]["wechat_status"] == "promoted")
        wc_blank = sum(1 for pid in pids if _is_wechat_blank(pub_map[pid]))
        collections_summary.append(
            {
                "id": v["id"],
                "code": v["code"],
                "name_en": v["name_en"],
                "name_zh": v["name_zh"],
                "count": n,
                "flagship_count": flag,
                "sister_count": n - flag,
                "wechat_rate_pct": _pct(wc, n - wc_blank),
            }
        )

    # Overlap distribution (0, 1, 2, 3+ collections)
    overlap_buckets = Counter()
    pair_counter: Counter[tuple[str, str]] = Counter()
    for pid in pub_map:
        cids = sorted(pub_vc_ids.get(pid, set()))
        k = len(cids)
        label = "3+" if k >= 3 else str(k)
        overlap_buckets[label] += 1
        if k >= 2:
            for i in range(len(cids)):
                for j_idx in range(i + 1, len(cids)):
                    a = vc_by_id[cids[i]]["name_en"]
                    b = vc_by_id[cids[j_idx]]["name_en"]
                    pair_counter[(a, b)] += 1

    # Heatmap journals ordered
    journals_ordered = sorted(
        {(r["display_order"], r["journal_code"], r["journal_name"]) for r in pub_rows},
        key=lambda x: x[0],
    )
    heatmap_x = [f"{v['code']} {v['name_en']}" for v in vcs]
    heatmap_y = [j[1] for j in journals_ordered]
    heatmap_y_labels = [j[2].replace("The Innovation ", "") if j[2] != "The Innovation" else "The Innovation" for j in journals_ordered]
    heatmap_data = []
    for y_idx, (_, jcode, _) in enumerate(journals_ordered):
        for x_idx, v in enumerate(vcs):
            val = heatmap_counts.get((jcode, v["code"]), 0)
            heatmap_data.append([x_idx, y_idx, val])

    # Top normalized disciplines
    disc_counter: Counter[str] = Counter()
    for r in pub_rows:
        try:
            discs = json.loads(r["disciplines_json"] or "[]")
        except json.JSONDecodeError:
            discs = []
        for d in discs:
            disc_counter[d] += 1

    return {
        "collections": collections_summary,
        "overlap_distribution": [
            {"collections_count": lbl, "papers": overlap_buckets.get(lbl, 0)}
            for lbl in ["0", "1", "2", "3+"]
        ],
        "top_overlaps": [
            {"pair": f"{a} ↔ {b}", "source": a, "target": b, "count": cnt}
            for (a, b), cnt in pair_counter.most_common(12)
        ],
        "heatmap": {
            "x_labels": heatmap_x,
            "y_codes": heatmap_y,
            "y_labels": heatmap_y_labels,
            "data": heatmap_data,
        },
        "top_disciplines": [
            {"discipline": d, "count": cnt}
            for d, cnt in disc_counter.most_common(20)
        ],
    }


def get_wechat_analytics(conn: sqlite3.Connection, f: DashboardFilter) -> dict[str, Any]:
    where_sql, params = _build_where(f, "p")
    rows = conn.execute(
        f"""
        SELECT p.id, p.journal_code, p.journal_name, j.display_order,
               p.volume, p.issue, p.issue_date, p.issue_year, p.is_planned,
               p.title, p.chinese_title, p.category, p.macro_category, p.doi_url,
               p.wechat_raw, p.wechat_status, p.wechat_date, p.wechat_lag_days
        FROM publications p
        JOIN journals j ON j.id = p.journal_id
        {where_sql}
        ORDER BY p.issue_date DESC, p.id DESC
        """,
        params,
    ).fetchall()

    total = len(rows)
    promoted = sum(1 for r in rows if r["wechat_status"] == "promoted")
    pending = sum(1 for r in rows if r["wechat_status"] == "pending")
    not_promoted = total - promoted - pending
    blank = sum(1 for r in rows if _is_wechat_blank(r))
    lags = [r["wechat_lag_days"] for r in rows if r["wechat_lag_days"] is not None]
    within_7d = sum(1 for lg in lags if lg <= 7)

    # Lag distribution
    lag_buckets = {
        "Before issue (<0d)": 0,
        "Launch week (0–7d)": 0,
        "Month 1 (8–30d)": 0,
        "Quarter 1 (31–90d)": 0,
        "Long tail (>90d)": 0,
    }
    for lg in lags:
        if lg < 0:
            lag_buckets["Before issue (<0d)"] += 1
        elif lg <= 7:
            lag_buckets["Launch week (0–7d)"] += 1
        elif lg <= 30:
            lag_buckets["Month 1 (8–30d)"] += 1
        elif lg <= 90:
            lag_buckets["Quarter 1 (31–90d)"] += 1
        else:
            lag_buckets["Long tail (>90d)"] += 1

    # By journal
    j_stats: dict[str, dict[str, Any]] = {}
    for r in rows:
        code = r["journal_code"]
        s = j_stats.setdefault(
            code,
            {
                "display_order": r["display_order"],
                "journal_code": code,
                "journal_name": r["journal_name"],
                "short_name": r["journal_name"].replace("The Innovation ", "") if r["journal_name"] != "The Innovation" else "The Innovation",
                "total": 0,
                "promoted": 0,
                "pending": 0,
                "not_promoted": 0,
                "blank": 0,
                "lags": [],
            },
        )
        s["total"] += 1
        s[r["wechat_status"]] += 1
        s["blank"] += _is_wechat_blank(r)
        if r["wechat_lag_days"] is not None:
            s["lags"].append(r["wechat_lag_days"])

    by_journal = []
    for s in sorted(j_stats.values(), key=lambda x: x["display_order"]):
        by_journal.append(
            {
                "journal_code": s["journal_code"],
                "journal_name": s["journal_name"],
                "short_name": s["short_name"],
                "total": s["total"],
                "promoted": s["promoted"],
                "pending": s["pending"],
                "not_promoted": s["not_promoted"],
                "blank": s["blank"],
                "rate_pct": _pct(s["promoted"], s["total"]),
                # Out of papers with a WeChat entry: a blank cell is unknown, not "not promoted"
                "recorded_rate_pct": _pct(s["promoted"], s["total"] - s["blank"]),
                "median_lag_days": _median_or_none(s["lags"]),
            }
        )

    # By macro category & top categories
    cat_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "promoted": 0, "pending": 0, "blank": 0})
    yr_stats: dict[int, dict[str, int]] = defaultdict(lambda: {"total": 0, "promoted": 0, "pending": 0, "blank": 0})
    for r in rows:
        cat_stats[r["category"]]["total"] += 1
        cat_stats[r["category"]]["blank"] += _is_wechat_blank(r)
        if r["wechat_status"] in ("promoted", "pending"):
            cat_stats[r["category"]][r["wechat_status"]] += 1
        if r["issue_year"] is not None:
            yr_stats[r["issue_year"]]["total"] += 1
            yr_stats[r["issue_year"]]["blank"] += _is_wechat_blank(r)
            if r["wechat_status"] in ("promoted", "pending"):
                yr_stats[r["issue_year"]][r["wechat_status"]] += 1

    by_category = [
        {
            "category": cat,
            "total": st["total"],
            "promoted": st["promoted"],
            "pending": st["pending"],
            "blank": st["blank"],
            "rate_pct": _pct(st["promoted"], st["total"]),
            "recorded_rate_pct": _pct(st["promoted"], st["total"] - st["blank"]),
        }
        for cat, st in sorted(cat_stats.items(), key=lambda item: item[1]["total"], reverse=True)[:12]
    ]

    by_year = [
        {
            "year": yr,
            "total": st["total"],
            "promoted": st["promoted"],
            "pending": st["pending"],
            "blank": st["blank"],
            "rate_pct": _pct(st["promoted"], st["total"]),
            "recorded_rate_pct": _pct(st["promoted"], st["total"] - st["blank"]),
        }
        for yr, st in sorted(yr_stats.items())
    ]

    # Actionable queue: pending items first, then recent unpromoted non-planned items
    pending_queue = [
        {
            "id": r["id"],
            "journal_code": r["journal_code"],
            "journal_name": r["journal_name"],
            "volume": r["volume"],
            "issue": r["issue"],
            "issue_date": r["issue_date"],
            "title": r["title"],
            "chinese_title": r["chinese_title"],
            "category": r["category"],
            "doi_url": r["doi_url"],
            "wechat_raw": r["wechat_raw"],
            "wechat_status": r["wechat_status"],
        }
        for r in rows
        if r["wechat_status"] == "pending"
    ]
    today_date = datetime.now(timezone.utc).date()
    today_iso = today_date.isoformat()
    cutoff_30d = (today_date - timedelta(days=30)).isoformat()
    recent_unpromoted = [
        {
            "id": r["id"],
            "journal_code": r["journal_code"],
            "journal_name": r["journal_name"],
            "volume": r["volume"],
            "issue": r["issue"],
            "issue_date": r["issue_date"],
            "title": r["title"],
            "chinese_title": r["chinese_title"],
            "category": r["category"],
            "doi_url": r["doi_url"],
            "wechat_raw": r["wechat_raw"] or "(empty)",
            "wechat_status": r["wechat_status"],
        }
        for r in rows
        if (
            r["wechat_status"] == "not_promoted"
            and _is_wechat_blank(r)
            and not r["is_planned"]
            and r["issue_date"] is not None
            and cutoff_30d <= str(r["issue_date"])[:10] <= today_iso
        )
    ]

    return {
        "summary": {
            "total": total,
            "promoted": promoted,
            "pending": pending,
            "not_promoted": not_promoted,
            "marked_not_promoted": not_promoted - blank,
            "blank": blank,
            "blank_published": sum(1 for r in rows if not r["is_planned"] and _is_wechat_blank(r)),
            "rate_pct": _pct(promoted, total),
            "recorded_rate_pct": _pct(promoted, total - blank),
            "median_lag_days": _median_or_none(lags),
            "mean_lag_days": round(sum(lags) / len(lags), 1) if lags else None,
            "within_7d_pct": _pct(within_7d, len(lags)),
        },
        "lag_distribution": [{"bucket": k, "count": v} for k, v in lag_buckets.items()],
        "by_journal": by_journal,
        "by_category": by_category,
        "by_year": by_year,
        "pending_queue": pending_queue,
        "recent_unpromoted": recent_unpromoted,
    }


def search_publications(
    conn: sqlite3.Connection,
    f: DashboardFilter,
    *,
    q: str | None = None,
    category: str | None = None,
    collection_code: str | None = None,
    wechat_status: str | None = None,
    page: int = 1,
    page_size: int = 25,
    include_undated: bool = True,
) -> dict[str, Any]:
    """Catalogue search. Papers with no issue date are kept whatever the date range (include_undated),
    so they can be found and fixed; the journal side panel turns this off to match its date-range totals."""
    clauses: list[str] = []
    params: list[Any] = []

    base_where, base_params = _build_where(f, "p", include_undated=include_undated)
    if base_where:
        clauses.append(base_where.removeprefix("WHERE "))
        params.extend(base_params)

    if q and q.strip():
        like = f"%{q.strip()}%"
        clauses.append(
            "(p.title LIKE ? OR COALESCE(p.chinese_title, '') LIKE ? OR COALESCE(p.doi, '') LIKE ? OR COALESCE(p.source_citation, '') LIKE ? OR COALESCE(p.discipline_raw, '') LIKE ?)"
        )
        params.extend([like, like, like, like, like])
    if category:
        clauses.append("p.category = ?")
        params.append(category)
    if wechat_status:
        clauses.append("p.wechat_status = ?")
        params.append(wechat_status)
    if collection_code:
        clauses.append(
            """
            p.id IN (
                SELECT pc.publication_id
                FROM publication_collections pc
                JOIN virtual_collections vc ON vc.id = pc.collection_id
                WHERE vc.code = ? AND pc.publication_id IS NOT NULL
            )
            """
        )
        params.append(collection_code)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    total = conn.execute(f"SELECT COUNT(*) AS cnt FROM publications p {where_sql}", params).fetchone()["cnt"]

    offset = max(page - 1, 0) * page_size
    rows = conn.execute(
        f"""
        SELECT p.id, p.journal_name, p.journal_code, p.volume, p.issue,
               p.issue_date, p.issue_year, p.is_planned, p.is_embargo,
               p.title, p.chinese_title, p.category, p.macro_category,
               p.doi, p.doi_url, p.discipline_raw, p.disciplines_json,
               p.wechat_raw, p.wechat_status, p.wechat_date, p.wechat_lag_days,
               p.source_citation
        FROM publications p
        {where_sql}
        ORDER BY (p.issue_year IS NULL) DESC, COALESCE(p.issue_date, '0000-00-00') DESC, p.journal_id ASC, p.item_number ASC
        LIMIT ? OFFSET ?
        """,
        [*params, page_size, offset],
    ).fetchall()

    # Fetch virtual collections for these rows
    ids = [r["id"] for r in rows]
    vc_map: dict[int, list[str]] = defaultdict(list)
    if ids:
        placeholders = ",".join("?" for _ in ids)
        for lnk in conn.execute(
            f"""
            SELECT pc.publication_id, vc.code, vc.name_en
            FROM publication_collections pc
            JOIN virtual_collections vc ON vc.id = pc.collection_id
            WHERE pc.publication_id IN ({placeholders})
            ORDER BY vc.display_order ASC
            """,
            ids,
        ).fetchall():
            vc_map[lnk["publication_id"]].append(f"{lnk['code']} {lnk['name_en']}")

    items = []
    for r in rows:
        item = dict(r)
        try:
            item["disciplines"] = json.loads(item.pop("disciplines_json") or "[]")
        except json.JSONDecodeError:
            item["disciplines"] = []
        item["collections"] = vc_map.get(r["id"], [])
        items.append(item)

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max((total + page_size - 1) // page_size, 1),
        "items": items,
    }


def get_data_quality(conn: sqlite3.Connection) -> dict[str, Any]:
    rows = conn.execute(
        """
        SELECT id, severity, issue_type, sheet_name, sheet_row, journal_name,
               field_name, raw_value, normalized_value, message
        FROM data_quality_issues
        ORDER BY
            CASE severity WHEN 'error' THEN 1 WHEN 'warning' THEN 2 ELSE 3 END,
            sheet_name ASC,
            sheet_row ASC
        """
    ).fetchall()
    sev_counts = Counter(r["severity"] for r in rows)
    type_counts = Counter(r["issue_type"] for r in rows)
    return {
        "total": len(rows),
        "by_severity": {
            "error": sev_counts.get("error", 0),
            "warning": sev_counts.get("warning", 0),
            "info": sev_counts.get("info", 0),
        },
        "by_type": [{"issue_type": k, "count": v} for k, v in type_counts.most_common()],
        "issues": [dict(r) for r in rows],
    }
