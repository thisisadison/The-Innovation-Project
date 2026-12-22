"""100% exact full-census OpenAlex aggregation sync engine for CNS (Cell, Nature, Science) benchmarks."""

from __future__ import annotations

import calendar
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

from backend.config import get_settings
from backend.db.database import get_connection, init_db
from backend.services.citations.sync import OPENALEX_WORKS_URL, _clean_doi

OPENALEX_SOURCES_URL = "https://api.openalex.org/sources"

# Exact OpenAlex Source IDs verified by ISSN (peer-reviewed flagship journals only)
BENCHMARK_SOURCES: list[dict[str, Any]] = [
    {
        "code": "XINN",
        "name": "The Innovation",
        "source_id": "S4210236180",
        "issn_l": "2666-6758",
        "is_innovation": 1,
        "display_order": 1,
    },
    {
        "code": "CELL",
        "name": "Cell",
        "source_id": "S110447773",
        "issn_l": "0092-8674",
        "is_innovation": 0,
        "display_order": 2,
    },
    {
        "code": "NATURE",
        "name": "Nature",
        "source_id": "S137773608",
        "issn_l": "0028-0836",
        "is_innovation": 0,
        "display_order": 3,
    },
    {
        "code": "SCIENCE",
        "name": "Science",
        "source_id": "S3880285",
        "issn_l": "0036-8075",
        "is_innovation": 0,
        "display_order": 4,
    },
]

# Peer-reviewed filter applied identically across Cell, Nature, Science, and The Innovation
# to exclude short magazine news, career columns, and book reviews (>15 references).
PEER_REVIEWED_FILTER = "type:article|review,referenced_works_count:>15"
# Curated scholarly preprint servers indexed natively by OpenAlex (excludes raw datasets like Zenodo/Figshare)
PREPRINT_SOURCES: list[dict[str, str]] = [
    {"code": "ARXIV", "name": "arXiv", "source_id": "S4306400194"},
    {"code": "BIORXIV", "name": "bioRxiv", "source_id": "S4306402567"},
    {"code": "MEDRXIV", "name": "medRxiv", "source_id": "S3005729997"},
    {"code": "CHEMRXIV", "name": "ChemRxiv", "source_id": "S4393918830"},
]
START_YEAR = 2020


def get_current_ytd_year(ref_date: date | None = None) -> int:
    return (ref_date or datetime.now(timezone.utc).date()).year


def get_years_range(ref_date: date | None = None) -> list[int]:
    return list(range(START_YEAR, get_current_ytd_year(ref_date) + 1))


YTD_YEAR = get_current_ytd_year()
# "Last 3 years" = the last 1,095 days, so the window is always 3 full years long
ROLLING_3Y_DAYS = 1095
YEARS_RANGE = get_years_range()

_CNS_SYNC_LOCK = threading.Lock()
_ACTIVE_CNS_RUN_ID: int | None = None
_CNS_SCHEDULER_STOP = threading.Event()
_CNS_SCHEDULER_THREAD: threading.Thread | None = None


def is_cns_sync_running() -> bool:
    return _ACTIVE_CNS_RUN_ID is not None


def _oa_get(
    url: str,
    params: dict[str, Any],
    *,
    api_key: str | None,
    email: str | None,
    timeout: int = 25,
) -> dict[str, Any]:
    req_params = dict(params)
    if api_key:
        req_params["api_key"] = api_key
    if email:
        req_params["mailto"] = email
    headers = {"User-Agent": f"TheInnovationDashboard/1.0 (mailto:{email or 'editorial@the-innovation.org'})"}

    last_exc: Exception | None = None
    for attempt in range(5):
        try:
            resp = requests.get(url, params=req_params, headers=headers, timeout=timeout)
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code in (429, 500, 502, 503, 504):
                last_exc = RuntimeError(f"OpenAlex HTTP {resp.status_code}")
                retry_after = resp.headers.get("Retry-After")
                delay = min(12.0, 1.5 * (2**attempt))
                if retry_after and str(retry_after).strip().isdigit():
                    delay = min(15.0, float(retry_after))
                time.sleep(delay)
                continue
            resp.raise_for_status()
        except Exception as exc:
            last_exc = exc
            time.sleep(min(10.0, 1.0 * (2**attempt)))
    if last_exc:
        raise last_exc
    raise RuntimeError("OpenAlex request failed after retries")


def _update_run_progress(db_path: Path | str, run_id: int, step_label: str, pct: int) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE cns_sync_runs SET step_label = ?, progress_pct = ? WHERE id = ?",
            (step_label, min(100, max(0, pct)), run_id),
        )


def _fetch_source_meta(src: dict[str, Any], *, api_key: str | None, email: str | None) -> dict[str, Any]:
    data = _oa_get(
        f"{OPENALEX_SOURCES_URL}/{src['source_id']}",
        {"select": "id,display_name,issn_l,works_count,cited_by_count,summary_stats"},
        api_key=api_key,
        email=email,
    )
    stats = data.get("summary_stats") or {}
    return {
        "code": src["code"],
        "name": src["name"],
        "openalex_source_id": src["source_id"],
        "issn_l": data.get("issn_l") or src["issn_l"],
        "is_innovation": src["is_innovation"],
        "display_order": src["display_order"],
        "total_works": int(data.get("works_count") or 0),
        "total_citations": int(data.get("cited_by_count") or 0),
        "h_index": int(stats.get("h_index") or 0),
        "i10_index": int(stats.get("i10_index") or 0),
    }


def _fetch_journal_exact_census(
    src: dict[str, Any],
    *,
    ref_date: date | None = None,
    api_key: str | None,
    email: str | None,
) -> dict[int, dict[str, Any]]:
    """Fetch 100% exact full-census annual counts (zero sampling!) via OpenAlex group_by."""
    sid = src["source_id"]
    ytd_year = get_current_ytd_year(ref_date)
    years_range = get_years_range(ref_date)
    base_f = f"primary_location.source.id:{sid},publication_year:{START_YEAR}-{ytd_year},{PEER_REVIEWED_FILTER}"

    tot_data = _oa_get(OPENALEX_WORKS_URL, {"filter": base_f, "group_by": "publication_year"}, api_key=api_key, email=email)
    mc_data = _oa_get(
        OPENALEX_WORKS_URL,
        {"filter": f"{base_f},countries_distinct_count:>1", "group_by": "publication_year"},
        api_key=api_key,
        email=email,
    )
    oa_data = _oa_get(
        OPENALEX_WORKS_URL,
        {"filter": f"{base_f},is_oa:true", "group_by": "publication_year"},
        api_key=api_key,
        email=email,
    )
    c50_data = _oa_get(
        OPENALEX_WORKS_URL,
        {"filter": f"{base_f},cited_by_count:>49", "group_by": "publication_year"},
        api_key=api_key,
        email=email,
    )
    c100_data = _oa_get(
        OPENALEX_WORKS_URL,
        {"filter": f"{base_f},cited_by_count:>99", "group_by": "publication_year"},
        api_key=api_key,
        email=email,
    )

    def _yr_map(payload: dict[str, Any]) -> dict[int, int]:
        return {int(g["key"]): int(g["count"]) for g in payload.get("group_by") or [] if str(g.get("key", "")).isdigit()}

    tot_map = _yr_map(tot_data)
    mc_map = _yr_map(mc_data)
    oa_map = _yr_map(oa_data)
    c50_map = _yr_map(c50_data)
    c100_map = _yr_map(c100_data)

    out: dict[int, dict[str, Any]] = {}
    for yr in years_range:
        total = tot_map.get(yr, 0)
        mc = mc_map.get(yr, 0)
        oa = oa_map.get(yr, 0)
        c50 = c50_map.get(yr, 0)
        c100 = c100_map.get(yr, 0)
        out[yr] = {
            "peer_reviewed_count": total,
            "multi_country_count": mc,
            "multi_country_pct": round((mc / total) * 100.0, 1) if total else 0.0,
            "oa_count": oa,
            "oa_pct": round((oa / total) * 100.0, 1) if total else 0.0,
            "cited_50_count": c50,
            "cited_50_pct": round((c50 / total) * 100.0, 1) if total else 0.0,
            "cited_100_count": c100,
            "cited_100_pct": round((c100 / total) * 100.0, 1) if total else 0.0,
        }
    return out


def _build_frontier_window_specs(today: date) -> dict[str, dict[str, str]]:
    """Build exact OpenAlex date filters and date spans for topic frontier windows."""
    specs: dict[str, dict[str, str]] = {}
    # 3y is a rolling 1,095 days, not calendar years: on 1 Jan a calendar 3-year window holds
    # only ~2 years of papers while the prior window holds 3, which skews every growth %.
    for code, days in (("3m", 90), ("6m", 180), ("12m", 365), ("3y", ROLLING_3Y_DAYS)):
        end_cur = today
        start_cur = today - timedelta(days=days)
        prior_end = start_cur - timedelta(days=1)
        prior_start = prior_end - timedelta(days=days)
        specs[code] = {
            "recent_filter": f"from_publication_date:{start_cur.isoformat()},to_publication_date:{end_cur.isoformat()}",
            "prior_filter": f"from_publication_date:{prior_start.isoformat()},to_publication_date:{prior_end.isoformat()}",
            "period_start": start_cur.isoformat(),
            "period_end": end_cur.isoformat(),
            "prior_start": prior_start.isoformat(),
            "prior_end": prior_end.isoformat(),
        }
    return specs


def _build_paper_window_specs(today: date) -> dict[str, dict[str, str]]:
    """Build exact OpenAlex date filters and date spans for top-papers recency windows."""
    specs: dict[str, dict[str, str]] = {}
    # No 7d: Cell reaches OpenAlex about 3 weeks late, so a week of CNS papers has no Cell at all
    for code, days in (("30d", 29), ("3m", 90), ("6m", 180), ("12m", 365), ("3y", ROLLING_3Y_DAYS)):
        start_dt = today - timedelta(days=days)
        specs[code] = {
            "date_filter": f"from_publication_date:{start_dt.isoformat()},to_publication_date:{today.isoformat()}",
            "period_start": start_dt.isoformat(),
            "period_end": today.isoformat(),
        }
    return specs


def _build_global_topic_window_specs(today: date) -> dict[str, dict[str, str]]:
    """Build rolling equal-length window specs (30d/3m/6m/12m) for global peer-reviewed topics."""
    specs: dict[str, dict[str, str]] = {}
    # 30d uses a 7-day Crossref deposit lag buffer so recent publisher upload cadence doesn't skew momentum
    end_30 = today - timedelta(days=7)
    start_30 = end_30 - timedelta(days=29)
    prev_end_30 = start_30 - timedelta(days=1)
    prev_start_30 = prev_end_30 - timedelta(days=29)
    specs["30d"] = {
        "recent_filter": f"from_publication_date:{start_30.isoformat()},to_publication_date:{end_30.isoformat()}",
        "prior_filter": f"from_publication_date:{prev_start_30.isoformat()},to_publication_date:{prev_end_30.isoformat()}",
        "period_start": start_30.isoformat(),
        "period_end": end_30.isoformat(),
        "prior_start": prev_start_30.isoformat(),
        "prior_end": prev_end_30.isoformat(),
    }
    for code, days in (("3m", 90), ("6m", 180), ("12m", 365)):
        end_cur = today
        start_cur = today - timedelta(days=days)
        end_prev = start_cur - timedelta(days=1)
        start_prev = end_prev - timedelta(days=days)
        specs[code] = {
            "recent_filter": f"from_publication_date:{start_cur.isoformat()},to_publication_date:{end_cur.isoformat()}",
            "prior_filter": f"from_publication_date:{start_prev.isoformat()},to_publication_date:{end_prev.isoformat()}",
            "period_start": start_cur.isoformat(),
            "period_end": end_cur.isoformat(),
            "prior_start": start_prev.isoformat(),
            "prior_end": end_prev.isoformat(),
        }
    return specs


def _build_preprint_window_specs(today: date) -> dict[str, dict[str, str]]:
    """Build 14d/30d preprint windows buffered by 4 days for arXiv/OpenAlex ingestion lag."""
    specs: dict[str, dict[str, str]] = {}
    for code, span_days in (("14d", 14), ("30d", 30)):
        end_cur = today - timedelta(days=4)
        start_cur = end_cur - timedelta(days=span_days - 1)
        end_prev = start_cur - timedelta(days=1)
        start_prev = end_prev - timedelta(days=span_days - 1)
        specs[code] = {
            "recent_filter": f"from_publication_date:{start_cur.isoformat()},to_publication_date:{end_cur.isoformat()}",
            "prior_filter": f"from_publication_date:{start_prev.isoformat()},to_publication_date:{end_prev.isoformat()}",
            "period_start": start_cur.isoformat(),
            "period_end": end_cur.isoformat(),
            "prior_start": start_prev.isoformat(),
            "prior_end": end_prev.isoformat(),
        }
    return specs


def _fetch_global_hot_topics(
    *,
    window: str = "6m",
    api_key: str | None,
    email: str | None,
    ref_date: date | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Fetch all-science OpenAlex topic counts & share-momentum (lag-adjusted) for a rolling window."""
    today = ref_date or datetime.now(timezone.utc).date()
    spec = _build_global_topic_window_specs(today)[window]

    recent_params = {
        "filter": f"{spec['recent_filter']},{PEER_REVIEWED_FILTER}",
        "group_by": "primary_topic.id",
        "per-page": 200,
    }
    prior_params = {
        "filter": f"{spec['prior_filter']},{PEER_REVIEWED_FILTER}",
        "group_by": "primary_topic.id",
        "per-page": 200,
    }

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_recent = pool.submit(_oa_get, OPENALEX_WORKS_URL, recent_params, api_key=api_key, email=email)
        f_prior = pool.submit(_oa_get, OPENALEX_WORKS_URL, prior_params, api_key=api_key, email=email)
        recent_payload = f_recent.result()
        prior_payload = f_prior.result()

    total_recent = int((recent_payload.get("meta") or {}).get("count") or 0)
    total_prev = int((prior_payload.get("meta") or {}).get("count") or 0)

    prev_map = {
        str(g["key"]): int(g["count"])
        for g in (prior_payload.get("group_by") or [])
        if g.get("key")
    }

    candidates: list[dict[str, Any]] = []
    for g in recent_payload.get("group_by") or []:
        tid = str(g.get("key") or "")
        tname = str(g.get("key_display_name") or "").strip()
        if not tid or not tname:
            continue
        r_cnt = int(g["count"])
        p_cnt = prev_map.get(tid, 0)
        r_share = (r_cnt / total_recent) if total_recent > 0 else 0.0
        p_share = (p_cnt / total_prev) if total_prev > 0 else 0.0
        min_prev = 15 if window == "7d" else 50
        share_mom = (
            round(((r_share - p_share) / p_share) * 100.0, 1)
            if p_cnt >= min_prev and p_share > 0
            else None
        )
        candidates.append(
            {
                "time_window": window,
                "topic_id": tid,
                "topic_name": tname,
                "recent_count": r_cnt,
                "prev_count": p_cnt,
                "total_recent_global": total_recent,
                "total_prev_global": total_prev,
                "recent_share_pct": round(r_share * 100.0, 3),
                "share_momentum_pct": share_mom,
            }
        )

    # Multi-metric union: top 35 by share momentum + top 35 by volume so both tabs are exact
    selected: dict[str, dict[str, Any]] = {}
    by_mom = sorted(
        [c for c in candidates if c["share_momentum_pct"] is not None],
        key=lambda x: (x["share_momentum_pct"], x["recent_count"]),
        reverse=True,
    )[:35]
    by_vol = sorted(candidates, key=lambda x: x["recent_count"], reverse=True)[:35]
    for row in [*by_mom, *by_vol]:
        selected[row["topic_id"]] = row

    chosen = list(selected.values())
    short_ids = [r["topic_id"].rsplit("/", 1)[-1] for r in chosen]
    topic_meta: dict[str, tuple[str | None, str | None]] = {}
    for start in range(0, len(short_ids), 50):
        chunk = short_ids[start : start + 50]
        if not chunk:
            continue
        t_data = _oa_get(
            "https://api.openalex.org/topics",
            {"filter": "openalex:" + "|".join(chunk), "per-page": len(chunk), "select": "id,display_name,field,domain"},
            api_key=api_key,
            email=email,
        )
        for tm in t_data.get("results") or []:
            tid = str(tm.get("id") or "")
            field = (tm.get("field") or {}).get("display_name")
            domain = (tm.get("domain") or {}).get("display_name")
            topic_meta[tid] = (field, domain)

    for row in chosen:
        f_name, d_name = topic_meta.get(row["topic_id"], (None, None))
        row["field_name"] = f_name or "Multidisciplinary"
        row["domain_name"] = d_name or "Science"

    meta_row = {
        "entity": "global_topics",
        "time_window": window,
        "period_start": spec["period_start"],
        "period_end": spec["period_end"],
        "prior_start": spec["prior_start"],
        "prior_end": spec["prior_end"],
    }
    return chosen, meta_row


def _fetch_preprint_hot_topics(
    *,
    window: str = "30d",
    api_key: str | None,
    email: str | None,
    ref_date: date | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Fetch curated scholarly preprint topics per server (arXiv/bioRxiv/medRxiv/ChemRxiv) + combined ALL."""
    today = ref_date or datetime.now(timezone.utc).date()
    spec = _build_preprint_window_specs(today)[window]

    # Query recent & prior per server so high-volume arXiv never crowds out bioRxiv/medRxiv/ChemRxiv topics
    queries: dict[str, dict[str, Any]] = {}
    for src in PREPRINT_SOURCES:
        code = src["code"]
        sid = src["source_id"]
        queries[f"{code}_recent"] = {
            "filter": f"primary_location.source.id:{sid},{spec['recent_filter']}",
            "group_by": "primary_topic.id",
            "per-page": 200,
        }
        queries[f"{code}_prev"] = {
            "filter": f"primary_location.source.id:{sid},{spec['prior_filter']}",
            "group_by": "primary_topic.id",
            "per-page": 200,
        }

    res_map: dict[str, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = {pool.submit(_oa_get, OPENALEX_WORKS_URL, p, api_key=api_key, email=email): k for k, p in queries.items()}
        for fut in as_completed(futs):
            res_map[futs[fut]] = fut.result()

    def _to_map_and_names(payload: dict[str, Any]) -> tuple[dict[str, int], dict[str, str], int]:
        counts: dict[str, int] = {}
        names: dict[str, str] = {}
        for g in payload.get("group_by") or []:
            tid = str(g.get("key") or "")
            tname = str(g.get("key_display_name") or "").strip()
            if tid and tname:
                counts[tid] = int(g["count"])
                names[tid] = tname
        tot = int((payload.get("meta") or {}).get("count") or 0)
        return counts, names, tot

    rec_maps: dict[str, dict[str, int]] = {}
    prev_maps: dict[str, dict[str, int]] = {}
    srv_tot_rec: dict[str, int] = {}
    srv_tot_prev: dict[str, int] = {}
    topic_names: dict[str, str] = {}
    for src in PREPRINT_SOURCES:
        c = src["code"]
        rm, rn, rt = _to_map_and_names(res_map[f"{c}_recent"])
        pm, _, pt = _to_map_and_names(res_map[f"{c}_prev"])
        rec_maps[c] = rm
        prev_maps[c] = pm
        srv_tot_rec[c] = rt
        srv_tot_prev[c] = pt
        topic_names.update(rn)

    def _select_scope(
        scope: str,
        tids: list[str],
        r_getter,
        p_getter,
        tot_r: int,
        tot_p: int,
        min_prev: int,
        top_n: int,
    ) -> list[dict[str, Any]]:
        cands: list[dict[str, Any]] = []
        for tid in tids:
            tname = topic_names.get(tid, "")
            if not tname:
                continue
            r_cnt = int(r_getter(tid))
            p_cnt = int(p_getter(tid))
            if r_cnt <= 0:
                continue
            r_share = (r_cnt / tot_r) if tot_r > 0 else 0.0
            p_share = (p_cnt / tot_p) if tot_p > 0 else 0.0
            share_mom = (
                round(((r_share - p_share) / p_share) * 100.0, 1)
                if p_cnt >= min_prev and p_share > 0
                else None
            )
            cands.append(
                {
                    "time_window": window,
                    "server_scope": scope,
                    "topic_id": tid,
                    "topic_name": tname,
                    "recent_count": r_cnt,
                    "prev_count": p_cnt,
                    "total_recent_preprints": tot_r,
                    "total_prev_preprints": tot_p,
                    "recent_share_pct": round(r_share * 100.0, 3),
                    "share_momentum_pct": share_mom,
                    "arxiv_count": rec_maps["ARXIV"].get(tid, 0),
                    "biorxiv_count": rec_maps["BIORXIV"].get(tid, 0),
                    "medrxiv_count": rec_maps["MEDRXIV"].get(tid, 0),
                    "chemrxiv_count": rec_maps["CHEMRXIV"].get(tid, 0),
                }
            )
        selected: dict[str, dict[str, Any]] = {}
        by_mom = sorted(
            [c for c in cands if c["share_momentum_pct"] is not None],
            key=lambda x: (x["share_momentum_pct"], x["recent_count"]),
            reverse=True,
        )[:top_n]
        by_vol = sorted(cands, key=lambda x: x["recent_count"], reverse=True)[:top_n]
        for row in [*by_mom, *by_vol]:
            selected[row["topic_id"]] = row
        return list(selected.values())

    chosen: list[dict[str, Any]] = []
    # Combined ALL scope from union of per-server topics
    all_tids = list(topic_names.keys())
    all_tot_r = sum(srv_tot_rec.values())
    all_tot_p = sum(srv_tot_prev.values())
    chosen.extend(
        _select_scope(
            "ALL",
            all_tids,
            lambda tid: sum(rec_maps[s["code"]].get(tid, 0) for s in PREPRINT_SOURCES),
            lambda tid: sum(prev_maps[s["code"]].get(tid, 0) for s in PREPRINT_SOURCES),
            all_tot_r,
            all_tot_p,
            15 if window == "14d" else 30,
            35,
        )
    )

    srv_min_prev = (
        {"ARXIV": 12, "BIORXIV": 5, "MEDRXIV": 3, "CHEMRXIV": 3}
        if window == "14d"
        else {"ARXIV": 25, "BIORXIV": 10, "MEDRXIV": 5, "CHEMRXIV": 5}
    )
    for src in PREPRINT_SOURCES:
        c = src["code"]
        chosen.extend(
            _select_scope(
                c,
                list(rec_maps[c].keys()),
                lambda tid, sc=c: rec_maps[sc].get(tid, 0),
                lambda tid, sc=c: prev_maps[sc].get(tid, 0),
                srv_tot_rec[c],
                srv_tot_prev[c],
                srv_min_prev[c],
                30,
            )
        )

    short_ids = sorted({r["topic_id"].rsplit("/", 1)[-1] for r in chosen})
    topic_meta: dict[str, tuple[str | None, str | None]] = {}
    for start in range(0, len(short_ids), 50):
        chunk = short_ids[start : start + 50]
        if not chunk:
            continue
        t_data = _oa_get(
            "https://api.openalex.org/topics",
            {"filter": "openalex:" + "|".join(chunk), "per-page": len(chunk), "select": "id,display_name,field,domain"},
            api_key=api_key,
            email=email,
        )
        for tm in t_data.get("results") or []:
            tid = str(tm.get("id") or "")
            field = (tm.get("field") or {}).get("display_name")
            domain = (tm.get("domain") or {}).get("display_name")
            topic_meta[tid] = (field, domain)

    for row in chosen:
        f_name, d_name = topic_meta.get(row["topic_id"], (None, None))
        row["field_name"] = f_name or "Multidisciplinary"
        row["domain_name"] = d_name or "Science"

    meta_row = {
        "entity": "preprint_topics",
        "time_window": window,
        "period_start": spec["period_start"],
        "period_end": spec["period_end"],
        "prior_start": spec["prior_start"],
        "prior_end": spec["prior_end"],
    }
    return chosen, meta_row


def _fetch_cns_topics(
    *,
    window: str = "3y",
    api_key: str | None,
    email: str | None,
    ref_date: date | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Fetch exact full-census top 40 peer-reviewed CNS topics for the requested window vs prior period."""
    today = ref_date or datetime.now(timezone.utc).date()
    spec = _build_frontier_window_specs(today)[window]
    cns_sids = "S110447773|S137773608|S3880285"
    recent_span = spec["recent_filter"]
    prior_span = spec["prior_filter"]

    recent_f = f"primary_location.source.id:{cns_sids},{recent_span},{PEER_REVIEWED_FILTER}"
    prev_f = f"primary_location.source.id:{cns_sids},{prior_span},{PEER_REVIEWED_FILTER}"

    queries = {
        "cns_recent": (OPENALEX_WORKS_URL, {"filter": recent_f, "group_by": "primary_topic.id", "per-page": 45}),
        "cns_prev": (OPENALEX_WORKS_URL, {"filter": prev_f, "group_by": "primary_topic.id", "per-page": 200}),
        "cell": (
            OPENALEX_WORKS_URL,
            {"filter": f"primary_location.source.id:S110447773,{recent_span},{PEER_REVIEWED_FILTER}", "group_by": "primary_topic.id", "per-page": 200},
        ),
        "nature": (
            OPENALEX_WORKS_URL,
            {"filter": f"primary_location.source.id:S137773608,{recent_span},{PEER_REVIEWED_FILTER}", "group_by": "primary_topic.id", "per-page": 200},
        ),
        "science": (
            OPENALEX_WORKS_URL,
            {"filter": f"primary_location.source.id:S3880285,{recent_span},{PEER_REVIEWED_FILTER}", "group_by": "primary_topic.id", "per-page": 200},
        ),
        "xinn": (
            OPENALEX_WORKS_URL,
            {"filter": f"primary_location.source.id:S4210236180,{recent_span},{PEER_REVIEWED_FILTER}", "group_by": "primary_topic.id", "per-page": 200},
        ),
    }

    res_map: dict[str, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = {pool.submit(_oa_get, u, p, api_key=api_key, email=email): k for k, (u, p) in queries.items()}
        for fut in as_completed(futs):
            res_map[futs[fut]] = fut.result()

    def _to_map(payload: dict[str, Any]) -> dict[str, int]:
        return {str(g["key"]): int(g["count"]) for g in payload.get("group_by") or [] if g.get("key")}

    prev_map = _to_map(res_map["cns_prev"])
    cell_map = _to_map(res_map["cell"])
    nature_map = _to_map(res_map["nature"])
    science_map = _to_map(res_map["science"])
    xinn_map = _to_map(res_map["xinn"])

    top_groups = [
        g for g in (res_map["cns_recent"].get("group_by") or [])
        if g.get("key") and g.get("key_display_name")
    ][:40]

    short_ids = [str(g["key"]).rsplit("/", 1)[-1] for g in top_groups]
    topic_meta: dict[str, tuple[str | None, str | None]] = {}
    if short_ids:
        t_data = _oa_get(
            "https://api.openalex.org/topics",
            {"filter": "openalex:" + "|".join(short_ids), "per-page": len(short_ids), "select": "id,display_name,field,domain"},
            api_key=api_key,
            email=email,
        )
        for tm in t_data.get("results") or []:
            tid = str(tm.get("id") or "")
            field = (tm.get("field") or {}).get("display_name")
            domain = (tm.get("domain") or {}).get("display_name")
            topic_meta[tid] = (field, domain)

    records: list[dict[str, Any]] = []
    for g in top_groups:
        tid = str(g["key"])
        recent_cnt = int(g["count"])
        prev_cnt = prev_map.get(tid, 0)
        # 3m CNS window averages too few papers per topic for stable % deltas; suppress growth on 3m
        growth = round(((recent_cnt - prev_cnt) / prev_cnt) * 100.0, 1) if (window != "3m" and prev_cnt >= 5) else None
        x_cnt = xinn_map.get(tid, 0)
        field_name, domain_name = topic_meta.get(tid, (None, None))
        momentum_bonus = max(0.0, min(growth or 0.0, 100.0)) * 0.25
        coverage_discount = 1.0 / (1.0 + x_cnt * 0.6)
        opp_score = round((recent_cnt + momentum_bonus) * coverage_discount, 1)

        records.append(
            {
                "time_window": window,
                "topic_id": tid,
                "topic_name": str(g["key_display_name"]),
                "field_name": field_name or "Multidisciplinary",
                "domain_name": domain_name or "Science",
                "cns_recent_count": recent_cnt,
                "cns_prev_count": prev_cnt,
                "growth_pct": growth,
                "cell_count": cell_map.get(tid, 0),
                "nature_count": nature_map.get(tid, 0),
                "science_count": science_map.get(tid, 0),
                "xinn_count": x_cnt,
                "opportunity_score": opp_score,
            }
        )

    meta_row = {
        "entity": "topics",
        "time_window": window,
        "period_start": spec["period_start"],
        "period_end": spec["period_end"],
        "prior_start": spec["prior_start"],
        "prior_end": spec["prior_end"],
    }
    return records, meta_row


def _last_complete_months(ref_date: date, count: int = 12) -> list[tuple[str, str, str]]:
    """Return the last `count` complete calendar months prior to ref_date's current month, oldest to newest."""
    year = ref_date.year
    month = ref_date.month - 1
    if month == 0:
        year -= 1
        month = 12

    out: list[tuple[str, str, str]] = []
    for _ in range(max(1, count)):
        last_day = calendar.monthrange(year, month)[1]
        ym = f"{year:04d}-{month:02d}"
        out.append((ym, f"{ym}-01", f"{ym}-{last_day:02d}"))
        month -= 1
        if month == 0:
            year -= 1
            month = 12
    out.reverse()
    return out


def _fetch_topic_monthly_trends(
    scope: str,
    seed_topics: list[dict[str, Any]],
    *,
    api_key: str | None,
    email: str | None,
    ref_date: date | None = None,
) -> list[dict[str, Any]]:
    """Fetch exact 12-month monthly publication counts (and share % for global) for top seeded topics."""
    unique_topics: list[tuple[str, str, str]] = []
    seen_ids: set[str] = set()
    for t in seed_topics:
        tid = str(t.get("topic_id") or "")
        tname = str(t.get("topic_name") or "")
        if not tid or not tname or tid in seen_ids:
            continue
        seen_ids.add(tid)
        unique_topics.append((tid, tname, str(t.get("field_name") or "Multidisciplinary")))
        if len(unique_topics) >= 15:
            break

    if not unique_topics:
        return []

    today = ref_date or datetime.now(timezone.utc).date()
    months = _last_complete_months(today, 12)
    short_ids = "|".join(tid.rsplit("/", 1)[-1] for tid, _, _ in unique_topics)
    cns_prefix = "primary_location.source.id:S110447773|S137773608|S3880285," if scope == "cns" else ""

    def _fetch_month(ym: str, start_iso: str, end_iso: str) -> tuple[str, dict[str, int], int]:
        base_f = f"{cns_prefix}from_publication_date:{start_iso},to_publication_date:{end_iso},{PEER_REVIEWED_FILTER}"
        grp = _oa_get(
            OPENALEX_WORKS_URL,
            {"filter": f"primary_topic.id:{short_ids},{base_f}", "group_by": "primary_topic.id", "per-page": 50},
            api_key=api_key,
            email=email,
        )
        cnt_map = {str(g["key"]): int(g["count"]) for g in (grp.get("group_by") or []) if g.get("key")}
        tot_cnt = 0
        if scope == "global":
            tot_res = _oa_get(
                OPENALEX_WORKS_URL,
                {"filter": base_f, "per-page": 1, "select": "id"},
                api_key=api_key,
                email=email,
            )
            tot_cnt = int((tot_res.get("meta") or {}).get("count") or 0)
        return ym, cnt_map, tot_cnt

    month_results: dict[str, tuple[dict[str, int], int]] = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = [pool.submit(_fetch_month, ym, start_iso, end_iso) for ym, start_iso, end_iso in months]
        for fut in as_completed(futs):
            ym, cnt_map, tot_cnt = fut.result()
            month_results[ym] = (cnt_map, tot_cnt)

    rows: list[dict[str, Any]] = []
    for ym, _, _ in months:
        cnt_map, tot_cnt = month_results.get(ym, ({}, 0))
        for tid, tname, fname in unique_topics:
            cnt = int(cnt_map.get(tid, 0))
            share_pct = round((cnt / tot_cnt) * 100.0, 4) if tot_cnt > 0 else 0.0
            rows.append(
                {
                    "scope": scope,
                    "topic_id": tid,
                    "topic_name": tname,
                    "field_name": fname,
                    "month": ym,
                    "paper_count": cnt,
                    "total_scope_papers": tot_cnt,
                    "share_pct": share_pct,
                }
            )
    return rows


def _fetch_cns_top_papers_for_source(
    src: dict[str, Any],
    *,
    window: str = "3y",
    date_filter: str | None = None,
    ref_date: date | None = None,
    api_key: str | None,
    email: str | None,
) -> list[dict[str, Any]]:
    ytd_year = get_current_ytd_year(ref_date)
    if date_filter is None:
        end_dt = ref_date or datetime.now(timezone.utc).date()
        start_dt = end_dt - timedelta(days=ROLLING_3Y_DAYS)
        date_filter = f"from_publication_date:{start_dt.isoformat()},to_publication_date:{end_dt.isoformat()}"
    span_filter = date_filter
    sort_order = "publication_date:desc" if window in {"7d", "30d"} else "cited_by_count:desc"
    data = _oa_get(
        OPENALEX_WORKS_URL,
        {
            "filter": f"primary_location.source.id:{src['source_id']},{span_filter},{PEER_REVIEWED_FILTER}",
            "sort": sort_order,
            "per-page": 40,
            "select": "id,doi,title,publication_date,publication_year,cited_by_count,counts_by_year,primary_topic,authorships",
        },
        api_key=api_key,
        email=email,
    )
    items: list[dict[str, Any]] = []
    for w in data.get("results") or []:
        oid = str(w.get("id") or "")
        title = re.sub(r"<[^>]+>", "", str(w.get("title") or "")).strip()
        if not oid or not title:
            continue
        doi = _clean_doi(w.get("doi"))
        cites_ytd = 0
        for e in w.get("counts_by_year") or []:
            if e.get("year") == ytd_year:
                cites_ytd = int(e.get("cited_by_count") or 0)
                break
        pt = w.get("primary_topic") or {}
        topic_name = pt.get("display_name")
        field_name = (pt.get("field") or {}).get("display_name")

        countries: set[str] = set()
        insts: list[str] = []
        seen_inst: set[str] = set()
        for auth in w.get("authorships") or []:
            for c in auth.get("countries") or []:
                if c and isinstance(c, str):
                    countries.add(c.strip().upper())
            for inst in auth.get("institutions") or []:
                nm = (inst.get("display_name") or "").strip()
                if nm and nm not in seen_inst:
                    seen_inst.add(nm)
                    insts.append(nm)

        items.append(
            {
                "time_window": window,
                "openalex_id": oid,
                "journal_code": src["code"],
                "journal_name": src["name"],
                "doi": doi,
                "doi_url": f"https://doi.org/{doi}" if doi else None,
                "title": title,
                "publication_date": w.get("publication_date"),
                "publication_year": int(w["publication_year"]) if w.get("publication_year") else None,
                "cited_by_count": int(w.get("cited_by_count") or 0),
                "cites_ytd": cites_ytd,
                "topic_name": topic_name,
                "field_name": field_name,
                "countries_json": json.dumps(sorted(countries)),
                "institutions_json": json.dumps(insts[:5], ensure_ascii=False),
                "is_multi_country": 1 if len(countries) >= 2 else 0,
            }
        )
    return items


def _run_cns_sync_job(run_id: int, db_path: Path | str, api_key: str | None, email: str | None) -> dict[str, Any]:
    global _ACTIVE_CNS_RUN_ID
    try:
        today = datetime.now(timezone.utc).date()
        ytd_year = get_current_ytd_year(today)
        years_range = get_years_range(today)
        _update_run_progress(db_path, run_id, "Fetching Cell, Nature, Science & Flagship metadata...", 15)
        with ThreadPoolExecutor(max_workers=2) as pool:
            meta_futs = [pool.submit(_fetch_source_meta, src, api_key=api_key, email=email) for src in BENCHMARK_SOURCES]
            journal_metas = [f.result() for f in meta_futs]

        _update_run_progress(db_path, run_id, f"Running exact full-census peer-reviewed counts ({START_YEAR}–{ytd_year})...", 40)
        annual_counts: dict[str, dict[int, dict[str, Any]]] = {}
        with ThreadPoolExecutor(max_workers=2) as pool:
            cnt_futs = {
                pool.submit(_fetch_journal_exact_census, src, ref_date=today, api_key=api_key, email=email): src["code"]
                for src in BENCHMARK_SOURCES
            }
            for fut in as_completed(cnt_futs):
                annual_counts[cnt_futs[fut]] = fut.result()

        _update_run_progress(db_path, run_id, "Scanning Research Frontiers (3m / 6m / 12m / 3-Year)...", 62)
        topics: list[dict[str, Any]] = []
        window_meta_rows: list[dict[str, Any]] = []
        for win in ("3m", "6m", "12m", "3y"):
            t_rows, t_meta = _fetch_cns_topics(window=win, api_key=api_key, email=email, ref_date=today)
            topics.extend(t_rows)
            window_meta_rows.append(t_meta)

        _update_run_progress(db_path, run_id, "Scanning Global Science Hot Topics (30d / 3m / 6m / 12m)...", 74)
        global_topics: list[dict[str, Any]] = []
        for g_win in ("30d", "3m", "6m", "12m"):
            g_rows, g_meta = _fetch_global_hot_topics(window=g_win, api_key=api_key, email=email, ref_date=today)
            global_topics.extend(g_rows)
            window_meta_rows.append(g_meta)

        _update_run_progress(db_path, run_id, "Scanning Preprint Radar (arXiv / bioRxiv / medRxiv / ChemRxiv)...", 81)
        preprint_topics: list[dict[str, Any]] = []
        for p_win in ("14d", "30d"):
            p_rows, p_meta = _fetch_preprint_hot_topics(window=p_win, api_key=api_key, email=email, ref_date=today)
            preprint_topics.extend(p_rows)
            window_meta_rows.append(p_meta)

        _update_run_progress(db_path, run_id, "Fetching 12-month topic trajectories...", 85)
        global_seed = sorted(
            [r for r in global_topics if r["time_window"] == "6m"],
            key=lambda x: (x["share_momentum_pct"] if x["share_momentum_pct"] is not None else -9999.0, x["recent_count"]),
            reverse=True,
        )[:15]
        cns_seed = sorted(
            [r for r in topics if r["time_window"] == "12m"],
            key=lambda x: x["cns_recent_count"],
            reverse=True,
        )[:15]
        monthly_trends = _fetch_topic_monthly_trends(
            "global", global_seed, api_key=api_key, email=email, ref_date=today
        ) + _fetch_topic_monthly_trends(
            "cns", cns_seed, api_key=api_key, email=email, ref_date=today
        )

        _update_run_progress(db_path, run_id, "Pulling CNS papers (30d / 3m / 6m / 12m / 3-Year)...", 92)
        cns_only = [s for s in BENCHMARK_SOURCES if not s["is_innovation"]]
        paper_specs = _build_paper_window_specs(today)
        top_papers: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=2) as pool:
            p_futs = [
                pool.submit(
                    _fetch_cns_top_papers_for_source,
                    src,
                    window=win_code,
                    date_filter=spec["date_filter"],
                    ref_date=today,
                    api_key=api_key,
                    email=email,
                )
                for win_code, spec in paper_specs.items()
                for src in cns_only
            ]
            for fut in as_completed(p_futs):
                top_papers.extend(fut.result())

        for win_code, spec in paper_specs.items():
            window_meta_rows.append(
                {
                    "entity": "papers",
                    "time_window": win_code,
                    "period_start": spec["period_start"],
                    "period_end": spec["period_end"],
                    "prior_start": None,
                    "prior_end": None,
                }
            )

        with get_connection(db_path) as conn:
            conn.executemany(
                """
                INSERT INTO cns_journals (
                    code, name, openalex_source_id, issn_l, is_innovation, display_order,
                    total_works, total_citations, h_index, i10_index, synced_at
                ) VALUES (
                    :code, :name, :openalex_source_id, :issn_l, :is_innovation, :display_order,
                    :total_works, :total_citations, :h_index, :i10_index, datetime('now')
                )
                ON CONFLICT(code) DO UPDATE SET
                    name = excluded.name,
                    total_works = excluded.total_works,
                    total_citations = excluded.total_citations,
                    h_index = excluded.h_index,
                    i10_index = excluded.i10_index,
                    synced_at = datetime('now')
                """,
                journal_metas,
            )

            annual_rows = []
            for src in BENCHMARK_SOURCES:
                code = src["code"]
                for yr in years_range:
                    cnts = annual_counts.get(code, {}).get(yr, {})
                    annual_rows.append(
                        {
                            "journal_code": code,
                            "year": yr,
                            "is_ytd": 1 if yr == ytd_year else 0,
                            "peer_reviewed_count": cnts.get("peer_reviewed_count", 0),
                            "multi_country_count": cnts.get("multi_country_count", 0),
                            "multi_country_pct": cnts.get("multi_country_pct", 0.0),
                            "oa_count": cnts.get("oa_count", 0),
                            "oa_pct": cnts.get("oa_pct", 0.0),
                            "cited_50_count": cnts.get("cited_50_count", 0),
                            "cited_50_pct": cnts.get("cited_50_pct", 0.0),
                            "cited_100_count": cnts.get("cited_100_count", 0),
                            "cited_100_pct": cnts.get("cited_100_pct", 0.0),
                        }
                    )

            conn.execute("DELETE FROM cns_annual_metrics")
            conn.executemany(
                """
                INSERT INTO cns_annual_metrics (
                    journal_code, year, is_ytd, peer_reviewed_count, multi_country_count, multi_country_pct,
                    oa_count, oa_pct, cited_50_count, cited_50_pct, cited_100_count, cited_100_pct
                ) VALUES (
                    :journal_code, :year, :is_ytd, :peer_reviewed_count, :multi_country_count, :multi_country_pct,
                    :oa_count, :oa_pct, :cited_50_count, :cited_50_pct, :cited_100_count, :cited_100_pct
                )
                """,
                annual_rows,
            )

            conn.execute("DELETE FROM cns_topics")
            conn.executemany(
                """
                INSERT INTO cns_topics (
                    time_window, topic_id, topic_name, field_name, domain_name,
                    cns_recent_count, cns_prev_count, growth_pct,
                    cell_count, nature_count, science_count, xinn_count, opportunity_score
                ) VALUES (
                    :time_window, :topic_id, :topic_name, :field_name, :domain_name,
                    :cns_recent_count, :cns_prev_count, :growth_pct,
                    :cell_count, :nature_count, :science_count, :xinn_count, :opportunity_score
                )
                """,
                topics,
            )

            conn.execute("DELETE FROM cns_top_papers")
            conn.executemany(
                """
                INSERT INTO cns_top_papers (
                    time_window, openalex_id, journal_code, journal_name, doi, doi_url, title,
                    publication_date, publication_year, cited_by_count, cites_ytd,
                    topic_name, field_name, countries_json, institutions_json, is_multi_country
                ) VALUES (
                    :time_window, :openalex_id, :journal_code, :journal_name, :doi, :doi_url, :title,
                    :publication_date, :publication_year, :cited_by_count, :cites_ytd,
                    :topic_name, :field_name, :countries_json, :institutions_json, :is_multi_country
                )
                """,
                top_papers,
            )

            conn.execute("DELETE FROM global_hot_topics")
            conn.executemany(
                """
                INSERT INTO global_hot_topics (
                    time_window, topic_id, topic_name, field_name, domain_name,
                    recent_count, prev_count, total_recent_global, total_prev_global,
                    recent_share_pct, share_momentum_pct
                ) VALUES (
                    :time_window, :topic_id, :topic_name, :field_name, :domain_name,
                    :recent_count, :prev_count, :total_recent_global, :total_prev_global,
                    :recent_share_pct, :share_momentum_pct
                )
                """,
                global_topics,
            )

            conn.execute("DELETE FROM preprint_hot_topics")
            conn.executemany(
                """
                INSERT INTO preprint_hot_topics (
                    time_window, server_scope, topic_id, topic_name, field_name, domain_name,
                    recent_count, prev_count, total_recent_preprints, total_prev_preprints,
                    recent_share_pct, share_momentum_pct,
                    arxiv_count, biorxiv_count, medrxiv_count, chemrxiv_count
                ) VALUES (
                    :time_window, :server_scope, :topic_id, :topic_name, :field_name, :domain_name,
                    :recent_count, :prev_count, :total_recent_preprints, :total_prev_preprints,
                    :recent_share_pct, :share_momentum_pct,
                    :arxiv_count, :biorxiv_count, :medrxiv_count, :chemrxiv_count
                )
                """,
                preprint_topics,
            )

            conn.execute("DELETE FROM cns_window_meta")
            conn.executemany(
                """
                INSERT INTO cns_window_meta (
                    entity, time_window, period_start, period_end, prior_start, prior_end
                ) VALUES (
                    :entity, :time_window, :period_start, :period_end, :prior_start, :prior_end
                )
                """,
                window_meta_rows,
            )

            conn.execute("DELETE FROM topic_monthly_trends")
            conn.executemany(
                """
                INSERT INTO topic_monthly_trends (
                    scope, topic_id, topic_name, field_name, month,
                    paper_count, total_scope_papers, share_pct
                ) VALUES (
                    :scope, :topic_id, :topic_name, :field_name, :month,
                    :paper_count, :total_scope_papers, :share_pct
                )
                """,
                monthly_trends,
            )

            conn.execute(
                """
                UPDATE cns_sync_runs
                SET status = 'completed', step_label = 'Synced', progress_pct = 100, finished_at = datetime('now')
                WHERE id = ?
                """,
                (run_id,),
            )

        return {
            "run_id": run_id,
            "status": "completed",
            "journals_synced": len(journal_metas),
            "topics_synced": len(topics),
            "global_topics_synced": len(global_topics),
            "top_papers_synced": len(top_papers),
        }
    except Exception as exc:
        with get_connection(db_path) as conn:
            conn.execute(
                """
                UPDATE cns_sync_runs
                SET status = 'failed', error_message = ?, finished_at = datetime('now')
                WHERE id = ?
                """,
                (str(exc)[:500], run_id),
            )
        return {"run_id": run_id, "status": "failed", "error": str(exc)}
    finally:
        with _CNS_SYNC_LOCK:
            if _ACTIVE_CNS_RUN_ID == run_id:
                _ACTIVE_CNS_RUN_ID = None


def close_interrupted_cns_runs(db_path: Path | str) -> int:
    """Mark any orphaned 'running' CNS sync rows as 'interrupted'."""
    target = Path(db_path)
    if not target.exists():
        return 0
    with get_connection(target) as conn:
        cur = conn.execute(
            """
            UPDATE cns_sync_runs
            SET status = 'interrupted',
                step_label = 'Interrupted',
                error_message = COALESCE(error_message, 'Interrupted by server restart'),
                finished_at = datetime('now')
            WHERE status = 'running'
            """
        )
        return int(cur.rowcount or 0)


def start_cns_sync(db_path: Path | str | None = None, *, background: bool = True) -> dict[str, Any]:
    """Start an isolated CNS exact-census sync via OpenAlex (async thread or blocking)."""
    global _ACTIVE_CNS_RUN_ID
    settings = get_settings()
    target_db = Path(db_path) if db_path is not None else settings.db_path
    init_db(target_db)

    with _CNS_SYNC_LOCK:
        if _ACTIVE_CNS_RUN_ID is not None:
            return {"status": "already_running", "run_id": _ACTIVE_CNS_RUN_ID}

        with get_connection(target_db) as conn:
            conn.execute(
                """
                UPDATE cns_sync_runs
                SET status = 'interrupted',
                    step_label = 'Interrupted',
                    error_message = COALESCE(error_message, 'Interrupted by server restart'),
                    finished_at = datetime('now')
                WHERE status = 'running'
                """
            )
            cur = conn.execute(
                "INSERT INTO cns_sync_runs (status, step_label, progress_pct) VALUES ('running', 'Starting exact CNS census...', 5)"
            )
            run_id = int(cur.lastrowid)
        _ACTIVE_CNS_RUN_ID = run_id

    if background:
        t = threading.Thread(
            target=_run_cns_sync_job,
            args=(run_id, target_db, settings.openalex_api_key, settings.unpaywall_email),
            daemon=True,
        )
        t.start()
        return {"status": "started", "run_id": run_id}

    return _run_cns_sync_job(run_id, target_db, settings.openalex_api_key, settings.unpaywall_email)


def _should_run_cns_sync(db_path: Path, interval_hours: float = 24.0) -> bool:
    """Return True if an automatic CNS + Global Science sync is due for today's fixed slot."""
    if interval_hours <= 0 or not db_path.exists() or is_cns_sync_running():
        return False
    from backend.services.citations.sync import is_sync_running
    from backend.services.schedule import is_daily_slot_due, parse_daily_hhmm, parse_sqlite_utc

    if is_sync_running():
        return False

    settings = get_settings()
    hour, minute = parse_daily_hhmm(settings.auto_sync_time)
    with get_connection(db_path) as conn:
        recent_failed = conn.execute(
            """
            SELECT 1 FROM cns_sync_runs
            WHERE status IN ('failed', 'partial')
              AND finished_at IS NOT NULL
              AND (julianday('now') - julianday(finished_at)) * 24.0 < 1.0
            LIMIT 1
            """,
        ).fetchone()
        if recent_failed:
            return False

        completed = conn.execute(
            """
            SELECT finished_at FROM cns_sync_runs
            WHERE status = 'completed' AND finished_at IS NOT NULL
            ORDER BY id DESC LIMIT 1
            """
        ).fetchone()
        last_completed = parse_sqlite_utc(completed["finished_at"]) if completed else None
        return is_daily_slot_due(
            last_completed,
            hour=hour,
            minute=minute,
            offset_minutes=5,
            tz_offset_hours=settings.auto_sync_tz_offset_hours,
        )


def _cns_scheduler_loop(db_path: Path, interval_hours: float) -> None:
    # Staggered after Citations (+60s) so OpenAlex / SQLite never collide at boot
    if _CNS_SCHEDULER_STOP.wait(90):
        return
    while not _CNS_SCHEDULER_STOP.is_set():
        try:
            if _should_run_cns_sync(db_path, interval_hours=interval_hours):
                start_cns_sync(db_path=db_path, background=True)
        except Exception:
            pass
        if _CNS_SCHEDULER_STOP.wait(60):
            return


def start_cns_auto_scheduler(db_path: Path, interval_hours: float = 24.0) -> None:
    """Start a quiet daemon thread that refreshes External Trends & CNS on schedule."""
    global _CNS_SCHEDULER_THREAD
    if _CNS_SCHEDULER_THREAD and _CNS_SCHEDULER_THREAD.is_alive():
        return
    _CNS_SCHEDULER_STOP.clear()
    _CNS_SCHEDULER_THREAD = threading.Thread(
        target=_cns_scheduler_loop,
        args=(Path(db_path), float(interval_hours)),
        daemon=True,
        name="auto-cns-sync",
    )
    _CNS_SCHEDULER_THREAD.start()


def stop_cns_auto_scheduler() -> None:
    """Signal the CNS background auto-scheduler to exit cleanly."""
    global _CNS_SCHEDULER_THREAD
    _CNS_SCHEDULER_STOP.set()
    if _CNS_SCHEDULER_THREAD and _CNS_SCHEDULER_THREAD.is_alive():
        _CNS_SCHEDULER_THREAD.join(timeout=2.0)
    _CNS_SCHEDULER_THREAD = None
