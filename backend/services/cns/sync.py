"""100% exact full-census OpenAlex aggregation sync engine for CNS (Cell, Nature, Science) benchmarks."""

from __future__ import annotations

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
YEARS_RANGE = list(range(2020, 2027))
YTD_YEAR = 2026

_CNS_SYNC_LOCK = threading.Lock()
_ACTIVE_CNS_RUN_ID: int | None = None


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
    for attempt in range(3):
        try:
            resp = requests.get(url, params=req_params, headers=headers, timeout=timeout)
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code in (429, 500, 502, 503, 504):
                time.sleep(1.2 * (attempt + 1))
                continue
            resp.raise_for_status()
        except Exception as exc:
            last_exc = exc
            time.sleep(0.8 * (attempt + 1))
    if last_exc:
        raise last_exc
    return {}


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


def _fetch_journal_exact_census(src: dict[str, Any], *, api_key: str | None, email: str | None) -> dict[int, dict[str, Any]]:
    """Fetch 100% exact full-census annual counts (zero sampling!) via OpenAlex group_by."""
    sid = src["source_id"]
    base_f = f"primary_location.source.id:{sid},publication_year:2020-{YTD_YEAR},{PEER_REVIEWED_FILTER}"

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
    for yr in YEARS_RANGE:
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
    end_12m = today
    start_12m = today - timedelta(days=365)
    prior_end_12m = start_12m - timedelta(days=1)
    prior_start_12m = prior_end_12m - timedelta(days=365)
    return {
        "12m": {
            "recent_filter": f"from_publication_date:{start_12m.isoformat()},to_publication_date:{end_12m.isoformat()}",
            "prior_filter": f"from_publication_date:{prior_start_12m.isoformat()},to_publication_date:{prior_end_12m.isoformat()}",
            "period_start": start_12m.isoformat(),
            "period_end": end_12m.isoformat(),
            "prior_start": prior_start_12m.isoformat(),
            "prior_end": prior_end_12m.isoformat(),
        },
        "3y": {
            "recent_filter": f"publication_year:2024-{YTD_YEAR}",
            "prior_filter": "publication_year:2021-2023",
            "period_start": "2024-01-01",
            "period_end": f"{YTD_YEAR}-12-31",
            "prior_start": "2021-01-01",
            "prior_end": "2023-12-31",
        },
    }


def _build_paper_window_specs(today: date) -> dict[str, dict[str, str]]:
    """Build exact OpenAlex date filters and date spans for top-papers recency windows."""
    specs: dict[str, dict[str, str]] = {}
    for code, days in (("3m", 90), ("6m", 180), ("12m", 365)):
        start_dt = today - timedelta(days=days)
        specs[code] = {
            "date_filter": f"from_publication_date:{start_dt.isoformat()},to_publication_date:{today.isoformat()}",
            "period_start": start_dt.isoformat(),
            "period_end": today.isoformat(),
        }
    specs["3y"] = {
        "date_filter": f"publication_year:2024-{YTD_YEAR}",
        "period_start": "2024-01-01",
        "period_end": f"{YTD_YEAR}-12-31",
    }
    return specs


def _build_global_topic_window_specs(today: date) -> dict[str, dict[str, str]]:
    """Build rolling equal-length window specs (3m/6m/12m) for global peer-reviewed topics."""
    specs: dict[str, dict[str, str]] = {}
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
        share_mom = (
            round(((r_share - p_share) / p_share) * 100.0, 1)
            if p_cnt >= 50 and p_share > 0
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
    with ThreadPoolExecutor(max_workers=4) as pool:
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
        growth = round(((recent_cnt - prev_cnt) / prev_cnt) * 100.0, 1) if prev_cnt >= 5 else None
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


def _fetch_cns_top_papers_for_source(
    src: dict[str, Any],
    *,
    window: str = "3y",
    date_filter: str | None = None,
    api_key: str | None,
    email: str | None,
) -> list[dict[str, Any]]:
    span_filter = date_filter or f"publication_year:2024-{YTD_YEAR}"
    data = _oa_get(
        OPENALEX_WORKS_URL,
        {
            "filter": f"primary_location.source.id:{src['source_id']},{span_filter},{PEER_REVIEWED_FILTER}",
            "sort": "cited_by_count:desc",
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
            if e.get("year") == YTD_YEAR:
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
        _update_run_progress(db_path, run_id, "Fetching Cell, Nature, Science & Flagship metadata...", 15)
        with ThreadPoolExecutor(max_workers=4) as pool:
            meta_futs = [pool.submit(_fetch_source_meta, src, api_key=api_key, email=email) for src in BENCHMARK_SOURCES]
            journal_metas = [f.result() for f in meta_futs]

        _update_run_progress(db_path, run_id, "Running exact full-census peer-reviewed counts (2020–2026)...", 40)
        annual_counts: dict[str, dict[int, dict[str, Any]]] = {}
        with ThreadPoolExecutor(max_workers=4) as pool:
            cnt_futs = {
                pool.submit(_fetch_journal_exact_census, src, api_key=api_key, email=email): src["code"]
                for src in BENCHMARK_SOURCES
            }
            for fut in as_completed(cnt_futs):
                annual_counts[cnt_futs[fut]] = fut.result()

        _update_run_progress(db_path, run_id, "Scanning Research Frontiers (Last 12m & 3-Year)...", 65)
        topics: list[dict[str, Any]] = []
        window_meta_rows: list[dict[str, Any]] = []
        for win in ("12m", "3y"):
            t_rows, t_meta = _fetch_cns_topics(window=win, api_key=api_key, email=email, ref_date=today)
            topics.extend(t_rows)
            window_meta_rows.append(t_meta)

        _update_run_progress(db_path, run_id, "Scanning Global Science Hot Topics (3m / 6m / 12m)...", 78)
        global_topics: list[dict[str, Any]] = []
        for g_win in ("3m", "6m", "12m"):
            g_rows, g_meta = _fetch_global_hot_topics(window=g_win, api_key=api_key, email=email, ref_date=today)
            global_topics.extend(g_rows)
            window_meta_rows.append(g_meta)

        _update_run_progress(db_path, run_id, "Pulling top CNS papers (3m / 6m / 12m / 2024–2026)...", 88)
        cns_only = [s for s in BENCHMARK_SOURCES if not s["is_innovation"]]
        paper_specs = _build_paper_window_specs(today)
        top_papers: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=4) as pool:
            p_futs = [
                pool.submit(
                    _fetch_cns_top_papers_for_source,
                    src,
                    window=win_code,
                    date_filter=spec["date_filter"],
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
                for yr in YEARS_RANGE:
                    cnts = annual_counts.get(code, {}).get(yr, {})
                    annual_rows.append(
                        {
                            "journal_code": code,
                            "year": yr,
                            "is_ytd": 1 if yr == YTD_YEAR else 0,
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
