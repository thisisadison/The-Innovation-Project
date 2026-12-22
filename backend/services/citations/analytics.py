"""Exact OpenAlex citation analytics, impact drivers, and global reach (zero estimated IFs)."""

from __future__ import annotations

import json
import sqlite3
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

from backend.config import get_settings
from backend.services.citations.repository import get_citation_cache_stats, get_latest_sync_run
from backend.services.citations.sync import is_sync_running
from backend.services.publications.analytics import DashboardFilter, _build_where, _parse_ym_int, _pct

CITABLE_MACROS = {"Original Research", "Review & Synthesis"}

# ISO 3166-1 alpha-2 -> (English name, Simplified Chinese name)
COUNTRY_NAMES: dict[str, tuple[str, str]] = {
    "CN": ("China (Mainland)", "中国大陆"),
    "US": ("United States", "美国"),
    "GB": ("United Kingdom", "英国"),
    "DE": ("Germany", "德国"),
    "AU": ("Australia", "澳大利亚"),
    "CA": ("Canada", "加拿大"),
    "JP": ("Japan", "日本"),
    "FR": ("France", "法国"),
    "SG": ("Singapore", "新加坡"),
    "HK": ("Hong Kong, China", "中国香港"),
    "NL": ("Netherlands", "荷兰"),
    "CH": ("Switzerland", "瑞士"),
    "IT": ("Italy", "意大利"),
    "KR": ("South Korea", "韩国"),
    "ES": ("Spain", "西班牙"),
    "SE": ("Sweden", "瑞典"),
    "IN": ("India", "印度"),
    "DK": ("Denmark", "丹麦"),
    "BE": ("Belgium", "比利时"),
    "AT": ("Austria", "奥地利"),
    "NO": ("Norway", "挪威"),
    "FI": ("Finland", "芬兰"),
    "BR": ("Brazil", "巴西"),
    "IL": ("Israel", "以色列"),
    "RU": ("Russia", "俄罗斯"),
    "TW": ("Taiwan, China", "中国台湾"),
    "MO": ("Macao, China", "中国澳门"),
    "NZ": ("New Zealand", "新西兰"),
    "IE": ("Ireland", "爱尔兰"),
    "PL": ("Poland", "波兰"),
    "PT": ("Portugal", "葡萄牙"),
    "CZ": ("Czechia", "捷克"),
    "ZA": ("South Africa", "南非"),
    "SA": ("Saudi Arabia", "沙特阿拉伯"),
    "MX": ("Mexico", "墨西哥"),
    "AR": ("Argentina", "阿根廷"),
    "CL": ("Chile", "智利"),
    "TR": ("Turkey", "土耳其"),
    "GR": ("Greece", "希腊"),
    "MY": ("Malaysia", "马来西亚"),
    "TH": ("Thailand", "泰国"),
    "VN": ("Vietnam", "越南"),
    "ID": ("Indonesia", "印度尼西亚"),
    "PH": ("Philippines", "菲律宾"),
    "PK": ("Pakistan", "巴基斯坦"),
    "EG": ("Egypt", "埃及"),
    "IR": ("Iran", "伊朗"),
    "AE": ("United Arab Emirates", "阿联酋"),
    "QA": ("Qatar", "卡塔尔"),
    "HU": ("Hungary", "匈牙利"),
    "RO": ("Romania", "罗马尼亚"),
    "CO": ("Colombia", "哥伦比亚"),
    "NG": ("Nigeria", "尼日利亚"),
    "KE": ("Kenya", "肯尼亚"),
    "ET": ("Ethiopia", "埃塞俄比亚"),
    "BD": ("Bangladesh", "孟加拉国"),
    "NP": ("Nepal", "尼泊尔"),
    "LU": ("Luxembourg", "卢森堡"),
    "IS": ("Iceland", "冰岛"),
    "SK": ("Slovakia", "斯洛伐克"),
    "SI": ("Slovenia", "斯洛文尼亚"),
    "HR": ("Croatia", "克罗地亚"),
    "RS": ("Serbia", "塞尔维亚"),
    "UA": ("Ukraine", "乌克兰"),
    "KZ": ("Kazakhstan", "哈萨克斯坦"),
}


def _country_label(code: str) -> dict[str, str]:
    en, zh = COUNTRY_NAMES.get(code, (code, code))
    return {"code": code, "name_en": en, "name_zh": zh}


def _safe_json_dict(raw: str | None) -> dict[str, int]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return {str(k): int(v) for k, v in parsed.items() if v is not None}
    except (json.JSONDecodeError, ValueError, TypeError):
        pass
    return {}


def _safe_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x) for x in parsed if x]
    except (json.JSONDecodeError, ValueError, TypeError):
        pass
    return []


def _safe_json_objects(raw: str | None) -> list[dict[str, Any]]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [x for x in parsed if isinstance(x, dict)]
    except (json.JSONDecodeError, ValueError, TypeError):
        pass
    return []


def _mean_or_zero(values: list[int | float]) -> float:
    if not values:
        return 0.0
    return round(sum(values) / len(values), 1)


def _median_or_zero(values: list[int | float]) -> float:
    if not values:
        return 0.0
    return round(float(statistics.median(values)), 1)


def _detect_reference_years(rows: list[sqlite3.Row]) -> tuple[int, int]:
    """Return (latest_full_year, current_ytd_year) based on citation counts & catalog years."""
    max_cit_yr = 0
    for r in rows:
        cby = _safe_json_dict(r["counts_by_year_json"])
        for yr_s, cnt in cby.items():
            if cnt > 0 and yr_s.isdigit():
                y = int(yr_s)
                if y > max_cit_yr:
                    max_cit_yr = y
    if max_cit_yr >= 2022:
        ytd_year = max_cit_yr
        full_year = max_cit_yr - 1
    else:
        ytd_year = 2026
        full_year = 2025
    return full_year, ytd_year


# A paper counts as "mature" for the uncited rate once it is 365 days old. A calendar rule
# ("last year or earlier") made every paper from the year just ended count on 1 Jan,
# including those published days before, and pushed the uncited rate up several-fold.
MATURE_AGE_DAYS = 365


def _mature_cutoff(today: date | None = None) -> str:
    return ((today or datetime.now(timezone.utc).date()) - timedelta(days=MATURE_AGE_DAYS)).isoformat()


def _is_mature(r: sqlite3.Row, cutoff: str) -> bool:
    return not r["is_planned"] and r["issue_date"] is not None and str(r["issue_date"])[:10] <= cutoff


def _detect_catalog_reference_years(conn: sqlite3.Connection) -> tuple[int, int]:
    """Detect (latest_full_year, current_ytd_year) across the full matched catalog."""
    rows = conn.execute(
        "SELECT counts_by_year_json FROM publication_citations WHERE matched = 1 AND counts_by_year_json IS NOT NULL"
    ).fetchall()
    return _detect_reference_years(rows) if rows else (2025, 2026)


def parse_utc_timestamp(raw: str | None) -> datetime | None:
    """Parse a SQLite UTC timestamp ('YYYY-MM-DD HH:MM:SS' or ISO) to naive UTC datetime."""
    if not raw:
        return None
    cleaned = str(raw).strip()[:19].replace("T", " ")
    try:
        return datetime.strptime(cleaned, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def get_citation_status(conn: sqlite3.Connection) -> dict[str, Any]:
    cache = get_citation_cache_stats(conn)
    latest_run = get_latest_sync_run(conn)
    running = is_sync_running()

    # Guard against stale 'running' row left behind by a previous killed process
    if latest_run and latest_run["status"] == "running" and not running:
        latest_run = {**latest_run, "status": "interrupted"}

    settings = get_settings()
    enabled = bool(settings.auto_sync_daily)
    auto_sync: dict[str, Any] = {"enabled": enabled, "next_sync_at": None, "due_soon": False}
    if enabled and cache["catalog_dois"] > 0:
        from backend.services.schedule import compute_next_daily_sync, parse_daily_hhmm

        hour, minute = parse_daily_hhmm(settings.auto_sync_time)
        completed = conn.execute(
            "SELECT finished_at FROM citation_sync_runs WHERE status = 'completed' AND finished_at IS NOT NULL ORDER BY id DESC LIMIT 1"
        ).fetchone()
        fin_dt = parse_utc_timestamp(completed["finished_at"]) if completed else None
        next_sync_at, due_soon = compute_next_daily_sync(
            fin_dt,
            hour=hour,
            minute=minute,
            offset_minutes=0,
            tz_offset_hours=settings.auto_sync_tz_offset_hours,
        )
        auto_sync["next_sync_at"] = next_sync_at
        auto_sync["due_soon"] = due_soon

    return {
        "is_running": running,
        "latest_run": latest_run,
        "cache": {
            **cache,
            "coverage_pct": _pct(cache["matched_dois"], cache["catalog_dois"]),
        },
        "auto_sync": auto_sync,
    }


def get_citation_overview(conn: sqlite3.Connection, f: DashboardFilter) -> dict[str, Any]:
    status = get_citation_status(conn)
    where_sql, params = _build_where(f, "p")

    filtered_rows = conn.execute(
        f"""
        SELECT p.id, p.journal_id, p.journal_name, p.journal_code,
               j.display_order, j.is_flagship, j.launch_year,
               p.issue_year, p.issue_date, p.is_planned, p.category, p.macro_category,
               p.wechat_status,
               COALESCE(pc.matched, 0) AS matched,
               COALESCE(pc.cited_by_count, 0) AS cited_by_count,
               pc.counts_by_year_json,
               pc.fwci,
               COALESCE(pc.is_international, 0) AS is_international,
               COALESCE(pc.is_multi_country, 0) AS is_multi_country,
               pc.countries_json
        FROM publications p
        JOIN journals j ON j.id = p.journal_id
        LEFT JOIN publication_citations pc ON pc.doi = p.doi
        {where_sql}
        ORDER BY j.display_order ASC, p.issue_date ASC
        """,
        params,
    ).fetchall()

    full_year, ytd_year = _detect_reference_years(filtered_rows)

    matched_rows = [r for r in filtered_rows if r["matched"] == 1]
    total_papers = len(filtered_rows)
    matched_count = len(matched_rows)
    has_citations = status["cache"]["matched_dois"] > 0

    cite_values = [r["cited_by_count"] for r in matched_rows]
    total_citations = sum(cite_values)
    highly_cited_50 = sum(1 for c in cite_values if c >= 50)
    highly_cited_100 = sum(1 for c in cite_values if c >= 100)

    mature_cutoff = _mature_cutoff()
    mature_rows = [r for r in matched_rows if _is_mature(r, mature_cutoff)]
    uncited_mature = sum(1 for r in mature_rows if r["cited_by_count"] == 0)

    affiliated_rows = [r for r in matched_rows if len(_safe_json_list(r["countries_json"])) > 0]
    intl_count = sum(1 for r in affiliated_rows if r["is_international"] == 1)

    # Calendar-year exact citations accrued across filtered papers (Flagship vs. Sister Journals)
    cites_by_cal_year: Counter[int] = Counter()
    flag_cites_by_year: Counter[int] = Counter()
    sis_cites_by_year: Counter[int] = Counter()
    for r in matched_rows:
        cby = _safe_json_dict(r["counts_by_year_json"])
        for yr_s, cnt in cby.items():
            if yr_s.isdigit():
                y = int(yr_s)
                if 2020 <= y <= ytd_year:
                    cites_by_cal_year[y] += cnt
                    if r["is_flagship"] == 1:
                        flag_cites_by_year[y] += cnt
                    else:
                        sis_cites_by_year[y] += cnt

    citations_by_year = [
        {
            "year": y,
            "citations": cites_by_cal_year.get(y, 0),
            "flagship": flag_cites_by_year.get(y, 0),
            "sister": sis_cites_by_year.get(y, 0),
            "is_ytd": y == ytd_year,
        }
        for y in range(2020, ytd_year + 1)
    ]

    cites_ytd_total = cites_by_cal_year.get(ytd_year, 0)
    cites_prev_total = cites_by_cal_year.get(full_year, 0)
    cites_yoy_pct = (
        round(((cites_ytd_total - cites_prev_total) / cites_prev_total) * 100.0, 1)
        if cites_prev_total > 0
        else None
    )

    # Per-journal exact citation scorecard (100% verifiable OpenAlex counts — zero IF estimation)
    by_j_filtered: dict[int, list[sqlite3.Row]] = defaultdict(list)
    for r in filtered_rows:
        by_j_filtered[r["journal_id"]].append(r)

    journals_meta = conn.execute(
        "SELECT id, name, short_code, display_order, is_flagship, launch_year FROM journals ORDER BY display_order ASC"
    ).fetchall()

    journals_scorecard: list[dict[str, Any]] = []
    ytd_key = str(ytd_year)
    full_key = str(full_year)
    for j in journals_meta:
        j_rows = by_j_filtered.get(j["id"], [])
        if not j_rows:
            continue
        j_matched = [r for r in j_rows if r["matched"] == 1]
        j_cites = [r["cited_by_count"] for r in j_matched]
        j_cites_ytd = sum(_safe_json_dict(r["counts_by_year_json"]).get(ytd_key, 0) for r in j_matched)
        j_cites_prev = sum(_safe_json_dict(r["counts_by_year_json"]).get(full_key, 0) for r in j_matched)
        j_high50 = sum(1 for c in j_cites if c >= 50)
        j_mature = [r for r in j_matched if _is_mature(r, mature_cutoff)]
        j_uncited_mature = sum(1 for r in j_mature if r["cited_by_count"] == 0)
        j_affil = [r for r in j_matched if len(_safe_json_list(r["countries_json"])) > 0]
        j_intl = sum(1 for r in j_affil if r["is_international"] == 1)

        journals_scorecard.append(
            {
                "journal_id": j["id"],
                "name": j["name"],
                "short_name": j["name"].replace("The Innovation ", "") if j["name"] != "The Innovation" else "The Innovation (Flagship)",
                "short_code": j["short_code"],
                "is_flagship": bool(j["is_flagship"]),
                "launch_year": j["launch_year"],
                "publications": len(j_rows),
                "matched_papers": len(j_matched),
                "coverage_pct": _pct(len(j_matched), len(j_rows)),
                "total_citations": sum(j_cites),
                "cites_ytd": j_cites_ytd,
                "cites_prev_year": j_cites_prev,
                "avg_citations": _mean_or_zero(j_cites),
                "median_citations": _median_or_zero(j_cites),
                "highly_cited_50": j_high50,
                "max_citations": max(j_cites) if j_cites else 0,
                "mature_count": len(j_mature),
                "uncited_mature_pct": _pct(j_uncited_mature, len(j_mature)) if j_mature else None,
                "international_reach_pct": _pct(j_intl, len(j_affil)) if j_affil else None,
            }
        )

    return {
        "has_citations": has_citations,
        "status": status,
        "ref_years": {"full_year": full_year, "ytd_year": ytd_year},
        "kpis": {
            "total_citations": total_citations,
            "cites_ytd": cites_ytd_total,
            "cites_prev_year": cites_prev_total,
            "cites_yoy_pct": cites_yoy_pct,
            "filtered_papers": total_papers,
            "matched_papers": matched_count,
            "coverage_pct": _pct(matched_count, total_papers),
            "avg_citations_per_paper": _mean_or_zero(cite_values),
            "median_citations": _median_or_zero(cite_values),
            "highly_cited_50": highly_cited_50,
            "highly_cited_100": highly_cited_100,
            "uncited_mature_count": uncited_mature,
            "mature_papers_count": len(mature_rows),
            "uncited_mature_pct": _pct(uncited_mature, len(mature_rows)) if mature_rows else None,
            "international_papers_count": intl_count,
            "affiliated_papers_count": len(affiliated_rows),
            "international_reach_pct": _pct(intl_count, len(affiliated_rows)) if affiliated_rows else 0.0,
        },
        "citations_by_year": citations_by_year,
        "journals_scorecard": journals_scorecard,
    }


def get_citation_drivers(conn: sqlite3.Connection, f: DashboardFilter) -> dict[str, Any]:
    where_sql, params = _build_where(f, "p")
    rows = conn.execute(
        f"""
        SELECT p.id, p.category, p.macro_category,
               COALESCE(pc.matched, 0) AS matched,
               COALESCE(pc.cited_by_count, 0) AS cited_by_count
        FROM publications p
        JOIN journals j ON j.id = p.journal_id
        LEFT JOIN publication_citations pc ON pc.doi = p.doi
        {where_sql}
        """,
        params,
    ).fetchall()

    matched_rows = [r for r in rows if r["matched"] == 1]

    # 1. By detailed Category
    cat_cites: dict[str, list[int]] = defaultdict(list)
    cat_macro: dict[str, str] = {}
    macro_cites: dict[str, list[int]] = defaultdict(list)
    for r in matched_rows:
        cat_cites[r["category"]].append(r["cited_by_count"])
        cat_macro[r["category"]] = r["macro_category"]
        macro_cites[r["macro_category"]].append(r["cited_by_count"])

    by_category = [
        {
            "category": cat,
            "macro_category": cat_macro[cat],
            "matched_papers": len(vals),
            "total_citations": sum(vals),
            "avg_citations": _mean_or_zero(vals),
            "median_citations": _median_or_zero(vals),
        }
        for cat, vals in cat_cites.items()
        if len(vals) >= 5
    ]
    by_category.sort(key=lambda x: x["avg_citations"], reverse=True)
    by_category = by_category[:12]

    by_macro = [
        {
            "macro_category": m,
            "matched_papers": len(vals),
            "total_citations": sum(vals),
            "avg_citations": _mean_or_zero(vals),
            "median_citations": _median_or_zero(vals),
        }
        for m, vals in macro_cites.items()
    ]
    by_macro.sort(key=lambda x: x["avg_citations"], reverse=True)

    # 2. By Virtual Collection
    pub_cites = {r["id"]: r["cited_by_count"] for r in matched_rows}
    vcs = [
        dict(r)
        for r in conn.execute(
            "SELECT id, code, name_en, name_zh, display_order FROM virtual_collections ORDER BY display_order ASC"
        ).fetchall()
    ]
    vc_links = conn.execute(
        "SELECT collection_id, publication_id FROM publication_collections WHERE publication_id IS NOT NULL"
    ).fetchall()

    vc_vals: dict[int, list[int]] = defaultdict(list)
    seen_vc_pub: set[tuple[int, int]] = set()
    for lnk in vc_links:
        pid = lnk["publication_id"]
        cid = lnk["collection_id"]
        if pid in pub_cites and (cid, pid) not in seen_vc_pub:
            seen_vc_pub.add((cid, pid))
            vc_vals[cid].append(pub_cites[pid])

    by_collection = []
    for v in vcs:
        vals = vc_vals.get(v["id"], [])
        if not vals:
            continue
        by_collection.append(
            {
                "code": v["code"],
                "name_en": v["name_en"],
                "name_zh": v["name_zh"],
                "matched_papers": len(vals),
                "total_citations": sum(vals),
                "avg_citations": _mean_or_zero(vals),
                "median_citations": _median_or_zero(vals),
            }
        )
    by_collection.sort(key=lambda x: x["avg_citations"], reverse=True)

    return {
        "by_category": by_category,
        "by_macro_category": by_macro,
        "by_collection": by_collection,
    }


def get_top_cited_papers(
    conn: sqlite3.Connection,
    f: DashboardFilter,
    *,
    q: str | None = None,
    category: str | None = None,
    international_only: bool = False,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    clauses: list[str] = ["COALESCE(pc.matched, 0) = 1"]
    params: list[Any] = []

    base_where, base_params = _build_where(f, "p")
    if base_where:
        clauses.append(base_where.removeprefix("WHERE "))
        params.extend(base_params)

    if q and q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(p.title LIKE ? OR p.chinese_title LIKE ? OR p.doi LIKE ? OR pc.institutions_json LIKE ?)")
        params.extend([like, like, like, like])

    if category:
        clauses.append("p.category = ?")
        params.append(category)

    if international_only:
        clauses.append("pc.is_international = 1")

    where_sql = f"WHERE {' AND '.join(clauses)}"

    total = conn.execute(
        f"""
        SELECT COUNT(*) AS cnt
        FROM publications p
        JOIN journals j ON j.id = p.journal_id
        LEFT JOIN publication_citations pc ON pc.doi = p.doi
        {where_sql}
        """,
        params,
    ).fetchone()["cnt"]

    offset = (max(page, 1) - 1) * page_size
    rows = conn.execute(
        f"""
        SELECT p.id, p.journal_code, p.journal_name, p.volume, p.issue,
               p.issue_date, p.issue_year, p.title, p.chinese_title,
               p.category, p.macro_category, p.doi, p.doi_url, p.wechat_status,
               pc.cited_by_count, pc.counts_by_year_json, pc.fwci,
               pc.countries_json, pc.institutions_json, pc.is_international
        FROM publications p
        JOIN journals j ON j.id = p.journal_id
        LEFT JOIN publication_citations pc ON pc.doi = p.doi
        {where_sql}
        ORDER BY pc.cited_by_count DESC, p.issue_date DESC, p.id ASC
        LIMIT ? OFFSET ?
        """,
        [*params, page_size, offset],
    ).fetchall()

    full_year, ytd_year = _detect_catalog_reference_years(conn)

    items = []
    for idx, r in enumerate(rows, start=offset + 1):
        cby = _safe_json_dict(r["counts_by_year_json"])
        countries = [_country_label(c) for c in _safe_json_list(r["countries_json"])]
        insts = _safe_json_list(r["institutions_json"])[:3]
        items.append(
            {
                "rank": idx,
                "id": r["id"],
                "journal_code": r["journal_code"],
                "journal_name": r["journal_name"],
                "volume": r["volume"],
                "issue": r["issue"],
                "issue_date": r["issue_date"],
                "issue_year": r["issue_year"],
                "title": r["title"],
                "chinese_title": r["chinese_title"],
                "category": r["category"],
                "macro_category": r["macro_category"],
                "doi": r["doi"],
                "doi_url": r["doi_url"],
                "wechat_status": r["wechat_status"],
                "cited_by_count": r["cited_by_count"],
                "cites_full_year": cby.get(str(full_year), 0),
                "cites_ytd_year": cby.get(str(ytd_year), 0),
                "countries": countries,
                "institutions": insts,
                "is_international": bool(r["is_international"]),
            }
        )

    pages = max(1, (total + page_size - 1) // page_size) if total else 1
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "years": {"full_year": full_year, "ytd_year": ytd_year},
        "items": items,
    }


def get_citation_spikes(
    conn: sqlite3.Connection,
    f: DashboardFilter,
    *,
    window: str = "14d",
    pub_age: str = "all",
    q: str | None = None,
    category: str | None = None,
    international_only: bool = False,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """Rank Innovation papers by verified recent citing works (7d or 14d) via OpenAlex."""
    win = "7d" if window == "7d" else "14d"
    days = 7 if win == "7d" else 14
    col = "cites_7d" if win == "7d" else "cites_14d"
    age_days_map = {"24m": 730, "12m": 365, "6m": 183}
    age_key = pub_age if pub_age in age_days_map else "all"

    meta = conn.execute(
        """
        SELECT period_start, period_14d_start, period_end,
               citing_works_scanned, cited_papers_count, total_cites_7d,
               cited_papers_14d_count, total_cites_14d, synced_at
        FROM weekly_citation_meta
        WHERE id = 1
        """
    ).fetchone()

    period_start = None
    if meta is not None:
        period_start = meta["period_start"] if win == "7d" else meta["period_14d_start"]

    if meta is None or not period_start:
        return {
            "mode": "uninitialized",
            "window": win,
            "pub_age": age_key,
            "pub_age_cutoff": None,
            "period": {
                "start": None,
                "end": None,
                "days": days,
                "synced_at": None,
            },
            "summary": {
                "spiking_papers": 0,
                "total_new_citations": 0,
                "top_mover_cites": 0,
            },
            "years": {"full_year": 2025, "ytd_year": 2026},
            "total": 0,
            "page": 1,
            "page_size": page_size,
            "pages": 1,
            "items": [],
        }

    # Filter by journal scope, published date range (consistent with other Impact & Reach tabs),
    # optional pub_age (backward compat), macro_category, search/category/intl
    clauses: list[str] = ["COALESCE(pc.matched, 0) = 1", f"w.{col} > 0"]
    params: list[Any] = []
    ym_from = _parse_ym_int(f.month_from)
    ym_to = _parse_ym_int(f.month_to)
    if ym_from is not None:
        clauses.append("(p.issue_year * 100 + COALESCE(p.issue_month, 1)) >= ?")
        params.append(ym_from)
    elif f.year_from is not None:
        clauses.append("p.issue_year >= ?")
        params.append(f.year_from)
    if ym_to is not None:
        clauses.append("(p.issue_year * 100 + COALESCE(p.issue_month, 12)) <= ?")
        params.append(ym_to)
    elif f.year_to is not None:
        clauses.append("p.issue_year <= ?")
        params.append(f.year_to)
    if f.macro_category:
        clauses.append("p.macro_category = ?")
        params.append(f.macro_category)
    cutoff_iso: str | None = None
    if age_key in age_days_map:
        raw_end = meta["period_end"]
        try:
            end_dt = date.fromisoformat(str(raw_end)[:10]) if raw_end else datetime.now(timezone.utc).date()
        except ValueError:
            end_dt = datetime.now(timezone.utc).date()
        cutoff_iso = (end_dt - timedelta(days=age_days_map[age_key])).isoformat()
        clauses.append("COALESCE(p.is_planned, 0) = 0")
        clauses.append("p.issue_date >= ?")
        params.append(cutoff_iso)
    if f.journals:
        placeholders = ",".join("?" for _ in f.journals)
        clauses.append(f"p.journal_code IN ({placeholders})")
        params.extend(f.journals)
    if q and q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(p.title LIKE ? OR p.chinese_title LIKE ? OR p.doi LIKE ? OR pc.institutions_json LIKE ?)")
        params.extend([like, like, like, like])
    if category:
        clauses.append("p.category = ?")
        params.append(category)
    if international_only:
        clauses.append("pc.is_international = 1")

    where_sql = f"WHERE {' AND '.join(clauses)}"
    agg = conn.execute(
        f"""
        SELECT COUNT(*) AS spiking_papers,
               COALESCE(SUM(w.{col}), 0) AS total_new,
               COALESCE(MAX(w.{col}), 0) AS top_cites
        FROM weekly_paper_citations w
        JOIN publications p ON p.doi = w.doi
        JOIN publication_citations pc ON pc.doi = p.doi
        {where_sql}
        """,
        params,
    ).fetchone()

    total = int(agg["spiking_papers"] or 0)
    offset = (max(page, 1) - 1) * page_size
    rows = conn.execute(
        f"""
        SELECT p.id, p.journal_code, p.journal_name, p.volume, p.issue,
               p.issue_date, p.issue_year, p.title, p.chinese_title,
               p.category, p.macro_category, p.doi, p.doi_url, p.wechat_status,
               pc.cited_by_count, pc.counts_by_year_json,
               pc.countries_json, pc.institutions_json, pc.is_international,
               w.cites_7d, w.cites_14d, w.{col} AS cites_in_window
        FROM weekly_paper_citations w
        JOIN publications p ON p.doi = w.doi
        JOIN publication_citations pc ON pc.doi = p.doi
        {where_sql}
        ORDER BY w.{col} DESC, pc.cited_by_count DESC, p.issue_date DESC, p.id ASC
        LIMIT ? OFFSET ?
        """,
        [*params, page_size, offset],
    ).fetchall()

    full_year, ytd_year = _detect_catalog_reference_years(conn)
    items: list[dict[str, Any]] = []
    for idx, r in enumerate(rows, start=offset + 1):
        cby = _safe_json_dict(r["counts_by_year_json"])
        items.append(
            {
                "rank": idx,
                "id": r["id"],
                "journal_code": r["journal_code"],
                "journal_name": r["journal_name"],
                "volume": r["volume"],
                "issue": r["issue"],
                "issue_date": r["issue_date"],
                "issue_year": r["issue_year"],
                "title": r["title"],
                "chinese_title": r["chinese_title"],
                "category": r["category"],
                "macro_category": r["macro_category"],
                "doi": r["doi"],
                "doi_url": r["doi_url"],
                "wechat_status": r["wechat_status"],
                "cites_in_window": int(r["cites_in_window"] or 0),
                "cites_7d": int(r["cites_7d"] or 0),
                "cites_14d": int(r["cites_14d"] or 0),
                "cited_by_count": int(r["cited_by_count"] or 0),
                "cites_full_year": cby.get(str(full_year), 0),
                "cites_ytd_year": cby.get(str(ytd_year), 0),
                "countries": [_country_label(c) for c in _safe_json_list(r["countries_json"])],
                "institutions": _safe_json_list(r["institutions_json"])[:3],
                "is_international": bool(r["is_international"]),
            }
        )

    pages = max(1, (total + page_size - 1) // page_size) if total else 1
    return {
        "mode": "citing_works",
        "window": win,
        "pub_age": age_key,
        "pub_age_cutoff": cutoff_iso,
        "period": {
            "start": period_start,
            "end": meta["period_end"],
            "days": days,
            "synced_at": meta["synced_at"],
        },
        "summary": {
            "spiking_papers": total,
            "total_new_citations": int(agg["total_new"] or 0),
            "top_mover_cites": int(agg["top_cites"] or 0),
        },
        "years": {"full_year": full_year, "ytd_year": ytd_year},
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "items": items,
    }


def get_citation_geography(conn: sqlite3.Connection, f: DashboardFilter) -> dict[str, Any]:
    where_sql, params = _build_where(f, "p")
    rows = conn.execute(
        f"""
        SELECT p.journal_id, p.journal_code, p.journal_name,
               j.display_order, j.is_flagship, p.issue_year,
               COALESCE(pc.matched, 0) AS matched,
               COALESCE(pc.cited_by_count, 0) AS cited_by_count,
               pc.countries_json, pc.institutions_json, pc.authors_json,
               COALESCE(pc.is_international, 0) AS is_international,
               COALESCE(pc.is_multi_country, 0) AS is_multi_country
        FROM publications p
        JOIN journals j ON j.id = p.journal_id
        LEFT JOIN publication_citations pc ON pc.doi = p.doi
        {where_sql}
        ORDER BY j.display_order ASC
        """,
        params,
    ).fetchall()

    matched_rows = [r for r in rows if r["matched"] == 1]

    country_papers: Counter[str] = Counter()
    country_cites: dict[str, list[int]] = defaultdict(list)
    inst_papers: Counter[str] = Counter()
    inst_cites: dict[str, list[int]] = defaultdict(list)

    author_stats: dict[str, dict[str, Any]] = {}
    authors_synced = False

    by_journal_raw: dict[str, dict[str, Any]] = {}
    by_year_raw: dict[int, dict[str, int]] = defaultdict(lambda: {"affiliated": 0, "intl": 0})

    affiliated_total = 0
    intl_total = 0
    multi_total = 0

    for r in matched_rows:
        countries = _safe_json_list(r["countries_json"])
        insts = _safe_json_list(r["institutions_json"])
        authors = _safe_json_objects(r["authors_json"])
        cites = int(r["cited_by_count"] or 0)
        jcode = r["journal_code"]
        jb = by_journal_raw.setdefault(
            jcode,
            {
                "display_order": r["display_order"],
                "journal_code": jcode,
                "journal_name": r["journal_name"],
                "short_name": r["journal_name"].replace("The Innovation ", "") if r["journal_name"] != "The Innovation" else "The Innovation (Flagship)",
                "is_flagship": bool(r["is_flagship"]),
                "matched_papers": 0,
                "affiliated_papers": 0,
                "international_papers": 0,
                "multi_country_papers": 0,
            },
        )
        jb["matched_papers"] += 1

        if countries:
            affiliated_total += 1
            jb["affiliated_papers"] += 1
            if r["is_international"]:
                intl_total += 1
                jb["international_papers"] += 1
            if r["is_multi_country"]:
                multi_total += 1
                jb["multi_country_papers"] += 1
            if r["issue_year"] is not None:
                by_year_raw[r["issue_year"]]["affiliated"] += 1
                if r["is_international"]:
                    by_year_raw[r["issue_year"]]["intl"] += 1

            for c in set(countries):
                country_papers[c] += 1
                country_cites[c].append(cites)

        for inst in set(insts):
            inst_papers[inst] += 1
            inst_cites[inst].append(cites)

        if authors:
            authors_synced = True
            seen_in_paper: set[str] = set()
            for a in authors:
                a_name = str(a.get("name") or "").strip()
                if not a_name:
                    continue
                a_id = str(a.get("id") or "").strip() or None
                a_key = a_id if a_id else f"name:{a_name.lower()}"
                if a_key in seen_in_paper:
                    continue
                seen_in_paper.add(a_key)

                st = author_stats.setdefault(
                    a_key,
                    {
                        "openalex_id": a_id,
                        "name": a_name,
                        "all_cites": [],
                        "lead_cites": [],
                        "corresponding_papers": 0,
                        "inst_counter": Counter(),
                        "country_counter": Counter(),
                        "journals": set(),
                    },
                )
                if a_id and not st["openalex_id"]:
                    st["openalex_id"] = a_id
                st["all_cites"].append(cites)
                pos = str(a.get("position") or "middle").lower()
                is_corr = bool(a.get("is_corresponding"))
                if pos in ("first", "last") or is_corr:
                    st["lead_cites"].append(cites)
                if is_corr:
                    st["corresponding_papers"] += 1
                if a.get("institution"):
                    st["inst_counter"][str(a["institution"])] += 1
                if a.get("country"):
                    st["country_counter"][str(a["country"]).upper()] += 1
                st["journals"].add(jcode)

    by_journal = []
    for jb in sorted(by_journal_raw.values(), key=lambda x: x["display_order"]):
        aff = jb["affiliated_papers"]
        by_journal.append(
            {
                "journal_code": jb["journal_code"],
                "journal_name": jb["journal_name"],
                "short_name": jb["short_name"],
                "is_flagship": jb["is_flagship"],
                "matched_papers": jb["matched_papers"],
                "affiliated_papers": aff,
                "international_papers": jb["international_papers"],
                "international_pct": _pct(jb["international_papers"], aff) if aff else 0.0,
                "multi_country_pct": _pct(jb["multi_country_papers"], aff) if aff else 0.0,
            }
        )

    by_year = [
        {
            "year": yr,
            "affiliated_papers": st["affiliated"],
            "international_papers": st["intl"],
            "international_pct": _pct(st["intl"], st["affiliated"]),
        }
        for yr, st in sorted(by_year_raw.items())
    ]

    top_countries = []
    for code, cnt in country_papers.most_common(15):
        lbl = _country_label(code)
        top_countries.append(
            {
                **lbl,
                "papers": cnt,
                "pct_of_affiliated": _pct(cnt, affiliated_total),
                "avg_citations": _mean_or_zero(country_cites[code]),
                "is_cn": code == "CN",
            }
        )

    top_non_cn = [
        {
            **_country_label(code),
            "papers": cnt,
            "pct_of_affiliated": _pct(cnt, affiliated_total),
            "avg_citations": _mean_or_zero(country_cites[code]),
        }
        for code, cnt in country_papers.most_common(25)
        if code != "CN"
    ][:15]

    def _build_inst_entry(inst: str, cnt: int) -> dict[str, Any]:
        c_list = inst_cites[inst]
        h50 = sum(1 for c in c_list if c >= 50)
        return {
            "name": inst,
            "papers": cnt,
            "total_citations": sum(c_list),
            "avg_citations": _mean_or_zero(c_list),
            "median_citations": _median_or_zero(c_list),
            "highly_cited_50": h50,
            "hit_50_pct": _pct(h50, cnt),
            "max_citations": max(c_list) if c_list else 0,
        }

    top_institutions = [
        _build_inst_entry(inst, cnt)
        for inst, cnt in inst_papers.most_common(15)
    ]

    # Multi-metric union across every UI sort & threshold so volume/total leaders
    # (e.g. Chinese Academy of Sciences) are never truncated by avg-only sorting.
    all_inst_entries = [_build_inst_entry(inst, cnt) for inst, cnt in inst_papers.items()]
    selected_insts: dict[str, dict[str, Any]] = {}
    for min_p in (1, 3, 5):
        eligible = [row for row in all_inst_entries if row["papers"] >= min_p]
        for metric in ("avg_citations", "median_citations", "total_citations", "papers"):
            ranked = sorted(
                eligible,
                key=lambda x: (x[metric], x["total_citations"], x["papers"]),
                reverse=True,
            )[:25]
            for row in ranked:
                selected_insts[row["name"]] = row

    institutions_pool = sorted(
        selected_insts.values(),
        key=lambda x: (x["avg_citations"], x["total_citations"], x["papers"]),
        reverse=True,
    )

    # Author pool using the same multi-metric union across Lead/Senior vs All roles
    repeat_authors = [st for st in author_stats.values() if len(st["all_cites"]) >= 2]
    if len(repeat_authors) < 15:
        source_authors = sorted(
            author_stats.values(),
            key=lambda st: (sum(st["all_cites"]), len(st["all_cites"])),
            reverse=True,
        )[:40]
    else:
        source_authors = repeat_authors

    author_entries: list[dict[str, Any]] = []
    for st in source_authors:
        all_c = st["all_cites"]
        lead_c = st["lead_cites"]
        h50 = sum(1 for c in all_c if c >= 50)
        lh50 = sum(1 for c in lead_c if c >= 50)
        top_inst = st["inst_counter"].most_common(1)[0][0] if st["inst_counter"] else None
        top_country = st["country_counter"].most_common(1)[0][0] if st["country_counter"] else None
        author_entries.append(
            {
                "openalex_id": st["openalex_id"],
                "name": st["name"],
                "primary_institution": top_inst,
                "primary_country": _country_label(top_country) if top_country else None,
                "journals": sorted(st["journals"]),
                "papers": len(all_c),
                "lead_papers": len(lead_c),
                "corresponding_papers": st["corresponding_papers"],
                "total_citations": sum(all_c),
                "avg_citations": _mean_or_zero(all_c),
                "median_citations": _median_or_zero(all_c),
                "highly_cited_50": h50,
                "hit_50_pct": _pct(h50, len(all_c)),
                "max_citations": max(all_c) if all_c else 0,
                "lead_total_citations": sum(lead_c),
                "lead_avg_citations": _mean_or_zero(lead_c),
                "lead_median_citations": _median_or_zero(lead_c),
                "lead_highly_cited_50": lh50,
                "lead_hit_50_pct": _pct(lh50, len(lead_c)) if lead_c else 0.0,
                "lead_max_citations": max(lead_c) if lead_c else 0,
            }
        )

    multi_paper_authors = [row for row in author_entries if row["papers"] >= 2]
    selected_authors: dict[str, dict[str, Any]] = {
        (row["openalex_id"] or row["name"].lower()): row
        for row in multi_paper_authors
    }
    if not selected_authors:
        for row in sorted(
            author_entries,
            key=lambda x: (x["avg_citations"], x["total_citations"], x["papers"]),
            reverse=True,
        )[:50]:
            selected_authors[row["openalex_id"] or row["name"].lower()] = row

    top_authors = sorted(
        selected_authors.values(),
        key=lambda x: (x["avg_citations"], x["total_citations"], x["papers"]),
        reverse=True,
    )

    return {
        "summary": {
            "matched_papers": len(matched_rows),
            "affiliated_papers": affiliated_total,
            "international_papers": intl_total,
            "international_pct": _pct(intl_total, affiliated_total),
            "multi_country_papers": multi_total,
            "multi_country_pct": _pct(multi_total, affiliated_total),
            "unique_countries": len(country_papers),
            "unique_institutions": len(inst_papers),
            "unique_authors": len(author_stats),
            "authors_synced": authors_synced,
        },
        "by_journal": by_journal,
        "by_year": by_year,
        "top_countries": top_countries,
        "top_non_cn_countries": top_non_cn,
        "top_institutions": top_institutions,
        "institutions": institutions_pool,
        "top_authors": top_authors,
    }


def get_internal_hot_topics(
    conn: sqlite3.Connection,
    f: DashboardFilter,
    *,
    sort_by: str = "cites_ytd",
    field: str | None = None,
    q: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """Exact OpenAlex primary-topic momentum and citation impact across The Innovation 15-journal catalog."""
    where_sql, params = _build_where(f, "p")
    rows = conn.execute(
        f"""
        SELECT p.id, p.journal_code, p.issue_date, p.issue_year,
               pc.cited_by_count, pc.counts_by_year_json,
               pc.topic_id, pc.topic_name, pc.field_name,
               COALESCE(pc.matched, 0) AS matched
        FROM publications p
        JOIN journals j ON j.id = p.journal_id
        LEFT JOIN publication_citations pc ON pc.doi = p.doi
        {where_sql}
        """,
        params,
    ).fetchall()

    matched_rows = [r for r in rows if r["matched"] == 1]
    topics_synced = any(r["topic_id"] for r in matched_rows)
    full_year, ytd_year = _detect_reference_years(matched_rows) if matched_rows else (2025, 2026)

    today = datetime.now(timezone.utc).date()
    today_iso = today.isoformat()
    cut_12m = (today - timedelta(days=365)).isoformat()
    cut_24m = (today - timedelta(days=730)).isoformat()

    # Compute rolling 12m vs prior-12m momentum over the full journal/category history (unaffected by date-range filter or planned issues)
    hist_filter = DashboardFilter(journals=f.journals, macro_category=f.macro_category, include_planned=False)
    hist_where, hist_params = _build_where(hist_filter, "p")
    hist_rows = conn.execute(
        f"""
        SELECT p.issue_date, p.issue_year, pc.topic_id, COALESCE(pc.matched, 0) AS matched
        FROM publications p
        JOIN journals j ON j.id = p.journal_id
        LEFT JOIN publication_citations pc ON pc.doi = p.doi
        {hist_where}
        """,
        hist_params,
    ).fetchall()
    hist_12m: dict[str, tuple[int, int]] = {}
    for hr in hist_rows:
        if hr["matched"] != 1 or not hr["topic_id"]:
            continue
        tid = hr["topic_id"]
        iso_dt = (hr["issue_date"] or "").strip() or (f"{hr['issue_year']}-06-15" if hr["issue_year"] else "")
        if not iso_dt or iso_dt > today_iso:
            continue
        r_cnt, p_cnt = hist_12m.get(tid, (0, 0))
        if iso_dt >= cut_12m:
            hist_12m[tid] = (r_cnt + 1, p_cnt)
        elif iso_dt >= cut_24m:
            hist_12m[tid] = (r_cnt, p_cnt + 1)

    present_years: set[int] = set()
    buckets: dict[str, dict[str, Any]] = {}
    for r in matched_rows:
        tid = r["topic_id"]
        tname = r["topic_name"]
        if not tid or not tname:
            continue
        b = buckets.get(tid)
        if b is None:
            r12_full, p12_full = hist_12m.get(tid, (0, 0))
            b = {
                "topic_id": tid,
                "topic_name": tname,
                "field_name": r["field_name"] or "Multidisciplinary",
                "papers": 0,
                "recent_12m_papers": r12_full,
                "prior_12m_papers": p12_full,
                "cites_list": [],
                "cites_ytd": 0,
                "journals": set(),
                "papers_by_year": Counter(),
                "cites_by_year": Counter(),
            }
            buckets[tid] = b

        b["papers"] += 1
        cites = int(r["cited_by_count"] or 0)
        b["cites_list"].append(cites)
        if r["issue_year"] is not None:
            yr = int(r["issue_year"])
            b["papers_by_year"][yr] += 1
            present_years.add(yr)
        cby = _safe_json_dict(r["counts_by_year_json"])
        b["cites_ytd"] += int(cby.get(str(ytd_year), 0) or 0)
        for yr_str, cnt_val in cby.items():
            try:
                yi = int(yr_str)
            except (TypeError, ValueError):
                continue
            if 2020 <= yi <= ytd_year:
                b["cites_by_year"][yi] += int(cnt_val or 0)
                present_years.add(yi)
        if r["journal_code"]:
            b["journals"].add(r["journal_code"])

    all_topics: list[dict[str, Any]] = []
    for b in buckets.values():
        r12 = b["recent_12m_papers"]
        p12 = b["prior_12m_papers"]
        growth = round(((r12 - p12) / p12) * 100.0, 1) if p12 >= 2 else None
        is_new_surge = p12 == 0 and r12 >= 2
        c_list = b["cites_list"]
        j_list = sorted(b["journals"])
        all_topics.append(
            {
                "topic_id": b["topic_id"],
                "topic_name": b["topic_name"],
                "field_name": b["field_name"],
                "papers": b["papers"],
                "recent_12m_papers": r12,
                "prior_12m_papers": p12,
                "growth_pct": growth,
                "is_new_surge": is_new_surge,
                "total_citations": sum(c_list),
                "cites_ytd": b["cites_ytd"],
                "avg_citations": _mean_or_zero(c_list),
                "median_citations": _median_or_zero(c_list),
                "highly_cited_50": sum(1 for c in c_list if c >= 50),
                "journals": j_list,
                "journal_count": len(j_list),
            }
        )

    fields = sorted({t["field_name"] for t in all_topics if t["field_name"]})

    filtered = all_topics
    if field:
        filtered = [t for t in filtered if t["field_name"] == field]
    if q and q.strip():
        ql = q.strip().lower()
        filtered = [
            t
            for t in filtered
            if ql in t["topic_name"].lower() or ql in (t["field_name"] or "").lower()
        ]

    if sort_by == "recent_12m":
        filtered.sort(key=lambda x: (x["recent_12m_papers"], x["cites_ytd"], x["papers"]), reverse=True)
    elif sort_by == "avg_citations":
        filtered.sort(key=lambda x: (x["avg_citations"], x["total_citations"], x["papers"]), reverse=True)
    elif sort_by == "papers":
        filtered.sort(key=lambda x: (x["papers"], x["cites_ytd"], x["total_citations"]), reverse=True)
    elif sort_by == "growth_pct":
        filtered.sort(
            key=lambda x: (
                1 if x["growth_pct"] is not None else 0,
                x["growth_pct"] if x["growth_pct"] is not None else -9999.0,
                1 if x["is_new_surge"] else 0,
                x["recent_12m_papers"],
                x["cites_ytd"],
            ),
            reverse=True,
        )
    else:
        filtered.sort(key=lambda x: (x["cites_ytd"], x["recent_12m_papers"], x["total_citations"]), reverse=True)

    fastest = max(
        [t for t in filtered if t["growth_pct"] is not None],
        key=lambda x: (x["growth_pct"], x["recent_12m_papers"]),
        default=None,
    )
    top_ytd = max(filtered, key=lambda x: (x["cites_ytd"], x["recent_12m_papers"]), default=None)

    total = len(filtered)
    safe_page_size = max(5, min(int(page_size), 100))
    total_pages = max(1, (total + safe_page_size - 1) // safe_page_size) if total else 1
    safe_page = max(1, min(int(page), total_pages))
    start = (safe_page - 1) * safe_page_size
    end = start + safe_page_size

    years_axis = sorted(y for y in present_years if 2020 <= y <= ytd_year)
    if not years_axis:
        years_axis = list(range(2021, ytd_year + 1))

    trend_series = []
    for item in filtered[:6]:
        b = buckets[item["topic_id"]]
        trend_series.append(
            {
                "topic_id": item["topic_id"],
                "topic_name": item["topic_name"],
                "field_name": item["field_name"],
                "cites": [int(b["cites_by_year"].get(y, 0)) for y in years_axis],
                "papers": [int(b["papers_by_year"].get(y, 0)) for y in years_axis],
            }
        )

    return {
        "topics_synced": topics_synced,
        "years": {"full_year": full_year, "ytd_year": ytd_year},
        "fields": fields,
        "total": total,
        "page": safe_page,
        "page_size": safe_page_size,
        "total_pages": total_pages,
        "top_chart_topics": filtered[:15],
        "trend_lines": {"years": years_axis, "series": trend_series},
        "summary": {
            "total_topics": total,
            "cross_journal_topics": sum(1 for t in filtered if t["journal_count"] >= 2),
            "fastest_topic": fastest["topic_name"] if fastest else None,
            "fastest_growth_pct": fastest["growth_pct"] if fastest else None,
            "top_ytd_topic": top_ytd["topic_name"] if top_ytd else None,
            "top_ytd_cites": top_ytd["cites_ytd"] if top_ytd else 0,
        },
        "topics": filtered[start:end],
    }


def get_weekly_rising_papers(
    conn: sqlite3.Connection,
    *,
    limit: int = 8,
    window: str = "14d",
) -> dict[str, Any]:
    """Return exact citing-work counts (7d or 14d) for Innovation catalog papers."""
    win = "7d" if window == "7d" else "14d"
    meta = conn.execute(
        """
        SELECT period_start, period_14d_start, period_end, citing_works_scanned,
               cited_papers_count, total_cites_7d,
               cited_papers_14d_count, total_cites_14d, synced_at
        FROM weekly_citation_meta
        WHERE id = 1
        """
    ).fetchone()

    if meta is None:
        return {
            "window": win,
            "mode": "uninitialized",
            "period_start": None,
            "period_end": None,
            "synced_at": None,
            "summary": {
                "cited_papers_count": 0,
                "total_cites_7d": 0,
                "total_cites_14d": 0,
                "total_cites_window": 0,
            },
            "items": [],
        }

    cites_col = "cites_7d" if win == "7d" else "cites_14d"
    rows = conn.execute(
        f"""
        SELECT p.id, p.journal_code, p.journal_name,
               p.title, p.chinese_title, p.category, p.doi, p.doi_url,
               w.cites_7d, w.cites_14d, pc.cited_by_count
        FROM weekly_paper_citations w
        JOIN publications p ON p.doi = w.doi
        JOIN publication_citations pc ON pc.doi = w.doi
        WHERE w.{cites_col} > 0
        ORDER BY w.{cites_col} DESC, pc.cited_by_count DESC, p.issue_date DESC, p.id ASC
        LIMIT ?
        """,
        (max(1, int(limit)),),
    ).fetchall()

    items = [
        {
            "rank": idx,
            "id": r["id"],
            "journal_code": r["journal_code"],
            "journal_name": r["journal_name"],
            "title": r["title"],
            "chinese_title": r["chinese_title"],
            "category": r["category"],
            "doi": r["doi"],
            "doi_url": r["doi_url"],
            "cites_7d": int(r["cites_7d"] or 0),
            "cites_14d": int(r["cites_14d"] or 0),
            "cites_window": int(r[cites_col] or 0),
            "cited_by_count": int(r["cited_by_count"] or 0),
        }
        for idx, r in enumerate(rows, start=1)
    ]

    period_start = meta["period_start"] if win == "7d" else (meta["period_14d_start"] or meta["period_start"])
    cited_papers = int((meta["cited_papers_count"] if win == "7d" else meta["cited_papers_14d_count"]) or 0)
    total_7d = int(meta["total_cites_7d"] or 0)
    total_14d = int(meta["total_cites_14d"] or 0)
    total_window = total_7d if win == "7d" else total_14d

    return {
        "window": win,
        "mode": "weekly_citing_works",
        "period_start": period_start,
        "period_end": meta["period_end"],
        "synced_at": meta["synced_at"],
        "summary": {
            "cited_papers_count": cited_papers,
            "total_cites_7d": total_7d,
            "total_cites_14d": total_14d,
            "total_cites_window": total_window,
        },
        "items": items,
    }
