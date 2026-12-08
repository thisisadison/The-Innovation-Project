"""Citation analytics, 2-year Impact Factor estimation, impact drivers, and global reach."""

from __future__ import annotations

import json
import sqlite3
import statistics
from collections import Counter, defaultdict
from typing import Any

from backend.services.citations.repository import get_citation_cache_stats, get_latest_sync_run
from backend.services.citations.sync import is_sync_running
from backend.services.publications.analytics import DashboardFilter, _build_where, _pct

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


def compute_two_year_if(
    rows: list[sqlite3.Row],
    target_year: int,
    *,
    min_citable_items: int = 5,
) -> dict[str, Any]:
    """Clarivate-style 2-Year IF estimate on OpenAlex yearly citation counts.

    Formula for target year Y:
        numerator   = citations received in year Y by ALL published items from Y-2 and Y-1
        denominator = count of citable items (Original Research + Review & Synthesis) published in Y-2 and Y-1
    """
    window_years = {target_year - 2, target_year - 1}
    window_rows = [
        r
        for r in rows
        if r["issue_year"] in window_years and not r["is_planned"]
    ]
    citable_items = sum(1 for r in window_rows if r["macro_category"] in CITABLE_MACROS)
    matched_items = sum(1 for r in window_rows if r["matched"] == 1)

    yr_key = str(target_year)
    cites_in_year = 0
    for r in window_rows:
        if r["matched"] == 1:
            cby = _safe_json_dict(r["counts_by_year_json"])
            cites_in_year += cby.get(yr_key, 0)

    eligible = citable_items >= min_citable_items and matched_items > 0
    est_if = round(cites_in_year / citable_items, 2) if eligible else None

    return {
        "year": target_year,
        "est_if": est_if,
        "cites_in_year": cites_in_year,
        "citable_items": citable_items,
        "total_items_window": len(window_rows),
        "matched_items_window": matched_items,
        "eligible": eligible,
    }


def get_citation_status(conn: sqlite3.Connection) -> dict[str, Any]:
    cache = get_citation_cache_stats(conn)
    latest_run = get_latest_sync_run(conn)
    running = is_sync_running()

    # Guard against stale 'running' row left behind by a previous killed process
    if latest_run and latest_run["status"] == "running" and not running:
        latest_run = {**latest_run, "status": "interrupted"}

    return {
        "is_running": running,
        "latest_run": latest_run,
        "cache": {
            **cache,
            "coverage_pct": _pct(cache["matched_dois"], cache["catalog_dois"]),
        },
    }


def get_citation_overview(conn: sqlite3.Connection, f: DashboardFilter) -> dict[str, Any]:
    status = get_citation_status(conn)
    where_sql, params = _build_where(f, "p")

    filtered_rows = conn.execute(
        f"""
        SELECT p.id, p.journal_id, p.journal_name, p.journal_code,
               j.display_order, j.is_flagship, j.launch_year,
               p.issue_year, p.is_planned, p.category, p.macro_category,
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

    # For 2-year IF calculations we need full multi-year history of the selected journal scope
    if_filter = DashboardFilter(
        year_from=None,
        year_to=None,
        journals=f.journals,
        macro_category=None,
        include_planned=False,
    )
    if_where, if_params = _build_where(if_filter, "p")
    history_rows = conn.execute(
        f"""
        SELECT p.id, p.journal_id, p.journal_name, p.journal_code,
               j.display_order, j.is_flagship, j.launch_year,
               p.issue_year, p.is_planned, p.macro_category,
               COALESCE(pc.matched, 0) AS matched,
               COALESCE(pc.cited_by_count, 0) AS cited_by_count,
               pc.counts_by_year_json
        FROM publications p
        JOIN journals j ON j.id = p.journal_id
        LEFT JOIN publication_citations pc ON pc.doi = p.doi
        {if_where}
        ORDER BY j.display_order ASC
        """,
        if_params,
    ).fetchall()

    full_year, ytd_year = _detect_reference_years(history_rows)

    matched_rows = [r for r in filtered_rows if r["matched"] == 1]
    total_papers = len(filtered_rows)
    matched_count = len(matched_rows)
    has_citations = status["cache"]["matched_dois"] > 0

    cite_values = [r["cited_by_count"] for r in matched_rows]
    total_citations = sum(cite_values)
    highly_cited_50 = sum(1 for c in cite_values if c >= 50)
    highly_cited_100 = sum(1 for c in cite_values if c >= 100)

    mature_rows = [
        r for r in matched_rows
        if r["issue_year"] is not None and r["issue_year"] <= full_year and not r["is_planned"]
    ]
    uncited_mature = sum(1 for r in mature_rows if r["cited_by_count"] == 0)

    affiliated_rows = [r for r in matched_rows if len(_safe_json_list(r["countries_json"])) > 0]
    intl_count = sum(1 for r in affiliated_rows if r["is_international"] == 1)

    # Determine primary scope for the headline 2-Yr IF card & trend chart:
    # When viewing "All 15 Journals", highlight the Flagship so newer sister journals don't dilute its headline IF.
    # When filtering to a specific journal, show that journal's own IF!
    distinct_journals = sorted({(r["display_order"], r["journal_id"], r["journal_name"], r["is_flagship"]) for r in history_rows})
    if len(distinct_journals) == 1:
        _, target_jid, target_jname, _ = distinct_journals[0]
        if_scope_rows = [r for r in history_rows if r["journal_id"] == target_jid]
        if_scope_label = target_jname
        if_scope_is_flagship = bool(distinct_journals[0][3])
    else:
        flagship_rows = [r for r in history_rows if r["is_flagship"] == 1]
        if flagship_rows:
            if_scope_rows = flagship_rows
            if_scope_label = "The Innovation (Flagship)"
            if_scope_is_flagship = True
        else:
            if_scope_rows = history_rows
            if_scope_label = "Selected Journals"
            if_scope_is_flagship = False

    min_pub_yr = min((r["issue_year"] for r in if_scope_rows if r["issue_year"]), default=2020)
    trend_start = max(2022, min_pub_yr + 2)
    if_trend = []
    for yr in range(trend_start, ytd_year + 1):
        res = compute_two_year_if(if_scope_rows, yr)
        res["is_ytd"] = yr == ytd_year
        if_trend.append(res)

    if_full = compute_two_year_if(if_scope_rows, full_year)
    if_ytd = compute_two_year_if(if_scope_rows, ytd_year)

    # Calendar-year citations received across filtered papers (for sparklines & growth view)
    cites_by_cal_year: Counter[int] = Counter()
    for r in matched_rows:
        cby = _safe_json_dict(r["counts_by_year_json"])
        for yr_s, cnt in cby.items():
            if yr_s.isdigit():
                y = int(yr_s)
                if 2020 <= y <= ytd_year:
                    cites_by_cal_year[y] += cnt

    citations_by_year = [
        {"year": y, "citations": cites_by_cal_year.get(y, 0), "is_ytd": y == ytd_year}
        for y in range(2020, ytd_year + 1)
    ]

    # Per-journal citation & IF scorecard
    by_j_filtered: dict[int, list[sqlite3.Row]] = defaultdict(list)
    for r in filtered_rows:
        by_j_filtered[r["journal_id"]].append(r)

    by_j_history: dict[int, list[sqlite3.Row]] = defaultdict(list)
    for r in history_rows:
        by_j_history[r["journal_id"]].append(r)

    journals_meta = conn.execute(
        "SELECT id, name, short_code, display_order, is_flagship, launch_year FROM journals ORDER BY display_order ASC"
    ).fetchall()

    journals_scorecard: list[dict[str, Any]] = []
    for j in journals_meta:
        j_rows = by_j_filtered.get(j["id"], [])
        if not j_rows:
            continue
        j_matched = [r for r in j_rows if r["matched"] == 1]
        j_cites = [r["cited_by_count"] for r in j_matched]
        j_mature = [
            r for r in j_matched
            if r["issue_year"] is not None and r["issue_year"] <= full_year and not r["is_planned"]
        ]
        j_uncited_mature = sum(1 for r in j_mature if r["cited_by_count"] == 0)
        j_affil = [r for r in j_matched if len(_safe_json_list(r["countries_json"])) > 0]
        j_intl = sum(1 for r in j_affil if r["is_international"] == 1)

        j_hist = by_j_history.get(j["id"], [])
        j_if_full = compute_two_year_if(j_hist, full_year)
        j_if_ytd = compute_two_year_if(j_hist, ytd_year)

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
                "avg_citations": _mean_or_zero(j_cites),
                "median_citations": _median_or_zero(j_cites),
                "max_citations": max(j_cites) if j_cites else 0,
                "est_if_full": j_if_full["est_if"],
                "if_full_cites": j_if_full["cites_in_year"],
                "if_full_citable": j_if_full["citable_items"],
                "est_if_ytd": j_if_ytd["est_if"],
                "if_ytd_cites": j_if_ytd["cites_in_year"],
                "if_ytd_citable": j_if_ytd["citable_items"],
                "mature_count": len(j_mature),
                "uncited_mature_pct": _pct(j_uncited_mature, len(j_mature)) if j_mature else None,
                "international_reach_pct": _pct(j_intl, len(j_affil)) if j_affil else None,
            }
        )

    return {
        "has_citations": has_citations,
        "status": status,
        "if_scope_label": if_scope_label,
        "if_scope_is_flagship": if_scope_is_flagship,
        "if_years": {"full_year": full_year, "ytd_year": ytd_year},
        "kpis": {
            "total_citations": total_citations,
            "filtered_papers": total_papers,
            "matched_papers": matched_count,
            "coverage_pct": _pct(matched_count, total_papers),
            "avg_citations_per_paper": _mean_or_zero(cite_values),
            "median_citations": _median_or_zero(cite_values),
            "est_if_full": if_full["est_if"],
            "if_full_cites": if_full["cites_in_year"],
            "if_full_citable": if_full["citable_items"],
            "est_if_ytd": if_ytd["est_if"],
            "if_ytd_cites": if_ytd["cites_in_year"],
            "if_ytd_citable": if_ytd["citable_items"],
            "highly_cited_50": highly_cited_50,
            "highly_cited_100": highly_cited_100,
            "uncited_mature_count": uncited_mature,
            "mature_papers_count": len(mature_rows),
            "uncited_mature_pct": _pct(uncited_mature, len(mature_rows)) if mature_rows else 0.0,
            "international_papers_count": intl_count,
            "affiliated_papers_count": len(affiliated_rows),
            "international_reach_pct": _pct(intl_count, len(affiliated_rows)) if affiliated_rows else 0.0,
        },
        "if_trend": if_trend,
        "citations_by_year": citations_by_year,
        "journals_scorecard": journals_scorecard,
    }


def get_citation_drivers(conn: sqlite3.Connection, f: DashboardFilter) -> dict[str, Any]:
    where_sql, params = _build_where(f, "p")
    rows = conn.execute(
        f"""
        SELECT p.id, p.issue_year, p.is_planned, p.category, p.macro_category,
               p.wechat_status,
               COALESCE(pc.matched, 0) AS matched,
               COALESCE(pc.cited_by_count, 0) AS cited_by_count,
               pc.counts_by_year_json
        FROM publications p
        JOIN journals j ON j.id = p.journal_id
        LEFT JOIN publication_citations pc ON pc.doi = p.doi
        {where_sql}
        """,
        params,
    ).fetchall()

    full_year, _ = _detect_reference_years(rows)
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

    # 3. Same-Year Cohort WeChat Promotion Effect (completed years <= full_year)
    wc_by_yr: dict[int, dict[str, list[int]]] = defaultdict(lambda: {"promoted": [], "not_promoted": []})
    all_prom: list[int] = []
    all_non: list[int] = []
    for r in matched_rows:
        yr = r["issue_year"]
        if yr is None or yr > full_year or r["is_planned"]:
            continue
        if r["wechat_status"] == "promoted":
            wc_by_yr[yr]["promoted"].append(r["cited_by_count"])
            all_prom.append(r["cited_by_count"])
        else:
            wc_by_yr[yr]["not_promoted"].append(r["cited_by_count"])
            all_non.append(r["cited_by_count"])

    wechat_by_year = []
    for yr in sorted(wc_by_yr.keys()):
        p_vals = wc_by_yr[yr]["promoted"]
        n_vals = wc_by_yr[yr]["not_promoted"]
        wechat_by_year.append(
            {
                "year": yr,
                "promoted_count": len(p_vals),
                "promoted_avg": _mean_or_zero(p_vals) if p_vals else None,
                "promoted_median": _median_or_zero(p_vals) if p_vals else None,
                "non_promoted_count": len(n_vals),
                "non_promoted_avg": _mean_or_zero(n_vals) if n_vals else None,
                "non_promoted_median": _median_or_zero(n_vals) if n_vals else None,
            }
        )

    prom_avg = _mean_or_zero(all_prom)
    non_avg = _mean_or_zero(all_non)
    lift_pct = round(((prom_avg - non_avg) / non_avg) * 100.0, 1) if non_avg > 0 else None

    return {
        "full_year_cutoff": full_year,
        "by_category": by_category,
        "by_macro_category": by_macro,
        "by_collection": by_collection,
        "wechat_effect": {
            "summary": {
                "promoted_count": len(all_prom),
                "promoted_avg": prom_avg,
                "promoted_median": _median_or_zero(all_prom),
                "non_promoted_count": len(all_non),
                "non_promoted_avg": non_avg,
                "non_promoted_median": _median_or_zero(all_non),
                "lift_pct": lift_pct,
            },
            "by_year": wechat_by_year,
        },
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

    full_year, ytd_year = _detect_reference_years(rows) if rows else (2025, 2026)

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
                "fwci": r["fwci"],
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


def get_citation_geography(conn: sqlite3.Connection, f: DashboardFilter) -> dict[str, Any]:
    where_sql, params = _build_where(f, "p")
    rows = conn.execute(
        f"""
        SELECT p.journal_id, p.journal_code, p.journal_name,
               j.display_order, j.is_flagship, p.issue_year,
               COALESCE(pc.matched, 0) AS matched,
               COALESCE(pc.cited_by_count, 0) AS cited_by_count,
               pc.countries_json, pc.institutions_json,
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

    by_journal_raw: dict[str, dict[str, Any]] = {}
    by_year_raw: dict[int, dict[str, int]] = defaultdict(lambda: {"affiliated": 0, "intl": 0})

    affiliated_total = 0
    intl_total = 0
    multi_total = 0

    for r in matched_rows:
        countries = _safe_json_list(r["countries_json"])
        insts = _safe_json_list(r["institutions_json"])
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
                country_cites[c].append(r["cited_by_count"])

        for inst in set(insts):
            inst_papers[inst] += 1
            inst_cites[inst].append(r["cited_by_count"])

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

    top_institutions = [
        {
            "name": inst,
            "papers": cnt,
            "total_citations": sum(inst_cites[inst]),
            "avg_citations": _mean_or_zero(inst_cites[inst]),
        }
        for inst, cnt in inst_papers.most_common(15)
    ]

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
        },
        "by_journal": by_journal,
        "by_year": by_year,
        "top_countries": top_countries,
        "top_non_cn_countries": top_non_cn,
        "top_institutions": top_institutions,
    }
