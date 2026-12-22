"""Batch OpenAlex citation & institution sync engine with thread-safe live progress."""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

from backend.config import get_settings
from backend.db.backup import ensure_daily_backup
from backend.db.database import get_connection, init_db

OPENALEX_WORKS_URL = "https://api.openalex.org/works"
BATCH_SIZE = 50
MAX_WORKERS = 4

_SYNC_LOCK = threading.Lock()
_ACTIVE_SYNC_RUN_ID: int | None = None
_SCHEDULER_STOP = threading.Event()
_SCHEDULER_THREAD: threading.Thread | None = None


def _clean_doi(raw: str | None) -> str | None:
    if not raw:
        return None
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", raw.strip(), flags=re.IGNORECASE)
    return d.strip().lower() or None


def _parse_openalex_work(work: dict[str, Any]) -> dict[str, Any] | None:
    doi = _clean_doi(work.get("doi"))
    if not doi:
        return None

    counts_map: dict[str, int] = {}
    for entry in work.get("counts_by_year") or []:
        yr = entry.get("year")
        cnt = entry.get("cited_by_count")
        if yr is not None and cnt is not None:
            counts_map[str(int(yr))] = int(cnt)

    countries_set: set[str] = set()
    institutions_list: list[str] = []
    seen_insts: set[str] = set()
    deduped_authors: list[dict[str, Any]] = []
    seen_authors: set[str] = set()
    for auth in work.get("authorships") or []:
        for c in auth.get("countries") or []:
            if c and isinstance(c, str):
                countries_set.add(c.strip().upper())
        first_inst_name: str | None = None
        for inst in auth.get("institutions") or []:
            name = (inst.get("display_name") or "").strip()
            if name:
                if first_inst_name is None:
                    first_inst_name = name
                if name not in seen_insts:
                    seen_insts.add(name)
                    institutions_list.append(name)

        author_obj = auth.get("author") or {}
        a_name = (author_obj.get("display_name") or "").strip()
        if a_name:
            a_id = (author_obj.get("id") or "").strip() or None
            a_key = a_id or a_name.lower()
            if a_key not in seen_authors:
                seen_authors.add(a_key)
                a_pos = (auth.get("author_position") or "middle").strip().lower()
                a_corr = bool(auth.get("is_corresponding"))
                first_country = next(
                    (c.strip().upper() for c in (auth.get("countries") or []) if c and isinstance(c, str)),
                    None,
                )
                deduped_authors.append(
                    {
                        "id": a_id,
                        "name": a_name,
                        "position": a_pos,
                        "is_corresponding": a_corr,
                        "institution": first_inst_name,
                        "country": first_country,
                    }
                )

    priority_authors = [
        a for a in deduped_authors if a["position"] in ("first", "last") or a["is_corresponding"]
    ]
    other_authors = [
        a for a in deduped_authors if not (a["position"] in ("first", "last") or a["is_corresponding"])
    ]
    authors_list = (priority_authors + other_authors)[:25]

    countries = sorted(countries_set)
    # International reach for a China-headquartered journal family: includes any institution outside mainland CN
    non_cn = [c for c in countries if c != "CN"]
    is_international = 1 if len(non_cn) > 0 else 0
    is_multi_country = 1 if len(countries) >= 2 else 0

    fwci_val = work.get("fwci")
    fwci = round(float(fwci_val), 3) if isinstance(fwci_val, (int, float)) else None

    pt = work.get("primary_topic") or {}
    topic_id = str(pt["id"]).strip() if pt.get("id") else None
    topic_name = str(pt["display_name"]).strip() if pt.get("display_name") else None
    field_name = str((pt.get("field") or {}).get("display_name") or "").strip() or None

    return {
        "doi": doi,
        "openalex_id": work.get("id"),
        "cited_by_count": int(work.get("cited_by_count") or 0),
        "counts_by_year_json": json.dumps(counts_map, sort_keys=True),
        "fwci": fwci,
        "countries_json": json.dumps(countries),
        "institutions_json": json.dumps(institutions_list[:20], ensure_ascii=False),
        "authors_json": json.dumps(authors_list, ensure_ascii=False),
        "topic_id": topic_id,
        "topic_name": topic_name,
        "field_name": field_name,
        "is_international": is_international,
        "is_multi_country": is_multi_country,
        "matched": 1,
        "source": "openalex",
    }


def _fetch_openalex_batch(
    dois: list[str],
    *,
    api_key: str | None,
    email: str | None,
) -> dict[str, dict[str, Any]]:
    """Fetch a batch of up to 50 DOIs from OpenAlex with polite retry on 429/5xx."""
    doi_filter = "|".join(f"https://doi.org/{d}" for d in dois)
    params: dict[str, Any] = {
        "filter": f"doi:{doi_filter}",
        "per-page": len(dois),
        "select": "id,doi,cited_by_count,counts_by_year,fwci,authorships,primary_topic",
    }
    if api_key:
        params["api_key"] = api_key
    if email:
        params["mailto"] = email

    headers = {"User-Agent": f"TheInnovationDashboard/1.0 (mailto:{email or 'editorial@the-innovation.org'})"}
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            resp = requests.get(OPENALEX_WORKS_URL, params=params, headers=headers, timeout=25)
            if resp.status_code == 200:
                payload = resp.json()
                matched: dict[str, dict[str, Any]] = {}
                for w in payload.get("results") or []:
                    parsed = _parse_openalex_work(w)
                    if parsed:
                        matched[parsed["doi"]] = parsed
                return matched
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


def _iter_openalex_citing_pages(
    filter_expr: str,
    select_fields: str,
    *,
    max_pages: int = 25,
    api_key: str | None = None,
    email: str | None = None,
):
    """Yield pages of OpenAlex works for a cursor-paginated filter with retry on 429/5xx."""
    headers = {"User-Agent": f"TheInnovationDashboard/1.0 (mailto:{email or 'editorial@the-innovation.org'})"}
    cursor = "*"
    for _page in range(max_pages):
        params: dict[str, Any] = {
            "filter": filter_expr,
            "select": select_fields,
            "per-page": 200,
            "cursor": cursor,
        }
        if api_key:
            params["api_key"] = api_key
        if email:
            params["mailto"] = email

        payload: dict[str, Any] | None = None
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                resp = requests.get(OPENALEX_WORKS_URL, params=params, headers=headers, timeout=25)
                if resp.status_code == 200:
                    payload = resp.json()
                    break
                if resp.status_code in (429, 500, 502, 503, 504):
                    time.sleep(1.2 * (attempt + 1))
                    continue
                resp.raise_for_status()
            except Exception as exc:
                last_exc = exc
                time.sleep(0.8 * (attempt + 1))

        if payload is None:
            if last_exc:
                raise last_exc
            break

        results = payload.get("results") or []
        if not results:
            break
        yield results

        next_cursor = (payload.get("meta") or {}).get("next_cursor")
        if not next_cursor or next_cursor == cursor:
            break
        cursor = str(next_cursor)


def _fetch_weekly_citing_batch(
    short_ids: list[str],
    period_14d_start: str,
    period_7d_start: str,
    period_end: str,
    *,
    api_key: str | None,
    email: str | None,
) -> tuple[dict[str, int], dict[str, int], int]:
    """Count verified citing works published in 7d & 14d windows per OpenAlex work ID."""
    if not short_ids:
        return {}, {}, 0

    target_set = {f"https://openalex.org/{sid}" for sid in short_ids}
    counts_7d: dict[str, int] = {}
    counts_14d: dict[str, int] = {}
    works_seen = 0
    filter_expr = f"cites:{'|'.join(short_ids)},from_publication_date:{period_14d_start},to_publication_date:{period_end}"

    for results in _iter_openalex_citing_pages(
        filter_expr,
        "id,publication_date,referenced_works",
        max_pages=25,
        api_key=api_key,
        email=email,
    ):
        works_seen += len(results)
        for work in results:
            pub_date = work.get("publication_date")
            in_7d = bool(pub_date and str(pub_date)[:10] >= period_7d_start)
            for ref in work.get("referenced_works") or []:
                if ref in target_set:
                    counts_14d[ref] = counts_14d.get(ref, 0) + 1
                    if in_7d:
                        counts_7d[ref] = counts_7d.get(ref, 0) + 1

    return counts_7d, counts_14d, works_seen


def _fetch_core_if_batch(
    short_ids: list[str],
    citable_short_ids: set[str],
    year: int,
    *,
    api_key: str | None = None,
    email: str | None = None,
) -> tuple[int, int, int]:
    """Count exact (cites_all, cites_citable, works_seen) from OpenAlex CWTS Core journals."""
    if not short_ids:
        return 0, 0, 0

    target_all = {f"https://openalex.org/{sid}" for sid in short_ids}
    target_citable = {f"https://openalex.org/{sid}" for sid in citable_short_ids}
    cites_all = 0
    cites_citable = 0
    works_seen = 0
    filter_expr = f"cites:{'|'.join(short_ids)},publication_year:{year},primary_location.source.is_core:true"

    for results in _iter_openalex_citing_pages(
        filter_expr,
        "id,referenced_works",
        max_pages=50,
        api_key=api_key,
        email=email,
    ):
        works_seen += len(results)
        for work in results:
            for ref in set(work.get("referenced_works") or []):
                if ref in target_all:
                    cites_all += 1
                    if ref in target_citable:
                        cites_citable += 1

    return cites_all, cites_citable, works_seen


def sync_weekly_paper_citations(
    db_path: Path | str | None = None,
    *,
    ref_date: date | None = None,
    api_key: str | None = None,
    email: str | None = None,
) -> dict[str, Any]:
    """Fetch exact 7-day and 14-day citing works from OpenAlex for all matched catalog DOIs."""
    settings = get_settings()
    target_db = Path(db_path) if db_path is not None else settings.db_path
    key = api_key if api_key is not None else settings.openalex_api_key
    mailto = email if email is not None else settings.unpaywall_email
    init_db(target_db)

    end_dt = ref_date or datetime.now(timezone.utc).date()
    period_7d_start = (end_dt - timedelta(days=6)).isoformat()
    period_14d_start = (end_dt - timedelta(days=13)).isoformat()
    period_end = end_dt.isoformat()

    with get_connection(target_db) as conn:
        matched_rows = conn.execute(
            """
            SELECT doi, openalex_id
            FROM publication_citations
            WHERE matched = 1
              AND openalex_id IS NOT NULL
              AND openalex_id != ''
              AND cited_by_count > 0
            ORDER BY cited_by_count DESC
            """
        ).fetchall()

    oid_to_doi: dict[str, str] = {}
    short_ids: list[str] = []
    for row in matched_rows:
        raw_oid = str(row["openalex_id"]).strip()
        short_id = raw_oid.rsplit("/", 1)[-1]
        if not short_id:
            continue
        norm_oid = f"https://openalex.org/{short_id}"
        if norm_oid not in oid_to_doi:
            oid_to_doi[norm_oid] = str(row["doi"])
            short_ids.append(short_id)

    batches = [short_ids[i : i + BATCH_SIZE] for i in range(0, len(short_ids), BATCH_SIZE)]
    counts_7d_by_oid: dict[str, int] = {}
    counts_14d_by_oid: dict[str, int] = {}
    total_works_scanned = 0

    if batches:
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            futs = [
                pool.submit(
                    _fetch_weekly_citing_batch,
                    batch,
                    period_14d_start,
                    period_7d_start,
                    period_end,
                    api_key=key,
                    email=mailto,
                )
                for batch in batches
            ]
            for fut in as_completed(futs):
                b7, b14, seen = fut.result()
                total_works_scanned += seen
                for oid, cnt in b7.items():
                    counts_7d_by_oid[oid] = counts_7d_by_oid.get(oid, 0) + cnt
                for oid, cnt in b14.items():
                    counts_14d_by_oid[oid] = counts_14d_by_oid.get(oid, 0) + cnt

    all_oids = set(counts_7d_by_oid.keys()) | set(counts_14d_by_oid.keys())
    weekly_rows = [
        (
            oid_to_doi[oid],
            oid,
            int(counts_7d_by_oid.get(oid, 0)),
            int(counts_14d_by_oid.get(oid, 0)),
            period_7d_start,
            period_14d_start,
            period_end,
        )
        for oid in all_oids
        if (counts_7d_by_oid.get(oid, 0) > 0 or counts_14d_by_oid.get(oid, 0) > 0) and oid in oid_to_doi
    ]
    cited_papers_count = sum(1 for r in weekly_rows if r[2] > 0)
    total_cites_7d = sum(r[2] for r in weekly_rows)
    cited_papers_14d_count = sum(1 for r in weekly_rows if r[3] > 0)
    total_cites_14d = sum(r[3] for r in weekly_rows)

    with get_connection(target_db) as conn:
        conn.execute("DELETE FROM weekly_paper_citations")
        if weekly_rows:
            conn.executemany(
                """
                INSERT INTO weekly_paper_citations (
                    doi, openalex_id, cites_7d, cites_14d, period_start, period_14d_start, period_end, synced_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))
                """,
                weekly_rows,
            )
        conn.execute(
            """
            INSERT INTO weekly_citation_meta (
                id, period_start, period_14d_start, period_end, citing_works_scanned,
                cited_papers_count, total_cites_7d, cited_papers_14d_count, total_cites_14d, synced_at
            ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(id) DO UPDATE SET
                period_start = excluded.period_start,
                period_14d_start = excluded.period_14d_start,
                period_end = excluded.period_end,
                citing_works_scanned = excluded.citing_works_scanned,
                cited_papers_count = excluded.cited_papers_count,
                total_cites_7d = excluded.total_cites_7d,
                cited_papers_14d_count = excluded.cited_papers_14d_count,
                total_cites_14d = excluded.total_cites_14d,
                synced_at = datetime('now')
            """,
            (
                period_7d_start,
                period_14d_start,
                period_end,
                total_works_scanned,
                cited_papers_count,
                total_cites_7d,
                cited_papers_14d_count,
                total_cites_14d,
            ),
        )

    return {
        "status": "completed",
        "period_start": period_7d_start,
        "period_14d_start": period_14d_start,
        "period_end": period_end,
        "citing_works_scanned": total_works_scanned,
        "cited_papers_count": cited_papers_count,
        "total_cites_7d": total_cites_7d,
        "cited_papers_14d_count": cited_papers_14d_count,
        "total_cites_14d": total_cites_14d,
    }


def sync_core_impact_factor_citations(
    db_path: Path | str | None = None,
    *,
    force_all_years: bool = False,
    api_key: str | None = None,
    email: str | None = None,
) -> dict[str, Any]:
    """Fetch CWTS Core (is_core:true) 2-year JIF citation counts per journal & year."""
    from collections import defaultdict

    from backend.services.citations.analytics import _detect_reference_years
    from backend.services.citations.impact_factor import CITABLE_CATEGORIES

    settings = get_settings()
    target_db = Path(db_path) if db_path is not None else settings.db_path
    key = api_key if api_key is not None else settings.openalex_api_key
    mailto = email if email is not None else settings.unpaywall_email
    init_db(target_db)

    with get_connection(target_db) as conn:
        rows = conn.execute(
            """
            SELECT p.journal_code, p.issue_year, p.category,
                   COALESCE(pc.matched, 0) AS matched,
                   pc.openalex_id,
                   COALESCE(pc.cited_by_count, 0) AS cited_by_count,
                   pc.counts_by_year_json
            FROM publications p
            LEFT JOIN publication_citations pc ON pc.doi = p.doi
            WHERE p.is_planned = 0 AND p.issue_year IS NOT NULL
            """
        ).fetchall()
        existing_cache = {
            (str(r["journal_code"]), int(r["year"])): (
                int(r["citable_items_cached"]) if r["citable_items_cached"] is not None else None
            )
            for r in conn.execute(
                "SELECT journal_code, year, citable_items_cached FROM impact_factor_core_cache"
            ).fetchall()
        }

    full_year, ytd_year = _detect_reference_years(rows)
    by_journal: dict[str, list[sqlite3.Row]] = defaultdict(list)
    for r in rows:
        by_journal[str(r["journal_code"])].append(r)

    tasks: list[tuple[str, int, list[str], set[str]]] = []
    upsert_rows: list[tuple[str, int, int, int, int, int]] = []
    citable_counts: dict[tuple[str, int], int] = {}
    skipped_cached_pairs = 0

    for jcode, j_rows in by_journal.items():
        first_year = min(int(r["issue_year"]) for r in j_rows)
        by_year: dict[int, list[sqlite3.Row]] = defaultdict(list)
        for r in j_rows:
            by_year[int(r["issue_year"])].append(r)

        for year in range(first_year + 1, ytd_year + 1):
            window_items = by_year.get(year - 1, []) + by_year.get(year - 2, [])
            citable_count = sum(1 for r in window_items if r["category"] in CITABLE_CATEGORIES)
            if citable_count <= 0:
                continue
            citable_counts[(jcode, year)] = citable_count
            if (
                not force_all_years
                and year < full_year
                and (jcode, year) in existing_cache
                and existing_cache[(jcode, year)] == citable_count
            ):
                skipped_cached_pairs += 1
                continue

            short_ids: list[str] = []
            citable_short_ids: set[str] = set()
            seen_ids: set[str] = set()
            for r in window_items:
                if not r["matched"] or int(r["cited_by_count"] or 0) <= 0:
                    continue
                raw_oid = str(r["openalex_id"] or "").strip()
                short_id = raw_oid.rsplit("/", 1)[-1]
                if not short_id or short_id in seen_ids:
                    continue
                seen_ids.add(short_id)
                short_ids.append(short_id)
                if r["category"] in CITABLE_CATEGORIES:
                    citable_short_ids.add(short_id)

            if not short_ids:
                upsert_rows.append((jcode, year, 0, 0, 0, citable_count))
            else:
                tasks.append((jcode, year, short_ids, citable_short_ids))

    total_works_scanned = 0
    if tasks:
        batch_jobs: list[tuple[str, int, list[str], set[str]]] = []
        for jcode, year, short_ids, citable_short_ids in tasks:
            for i in range(0, len(short_ids), BATCH_SIZE):
                batch_jobs.append((jcode, year, short_ids[i : i + BATCH_SIZE], citable_short_ids))

        agg: dict[tuple[str, int], list[int]] = defaultdict(lambda: [0, 0, 0])
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            futs = {
                pool.submit(
                    _fetch_core_if_batch,
                    b_ids,
                    citable_set,
                    yr,
                    api_key=key,
                    email=mailto,
                ): (jcode, yr)
                for jcode, yr, b_ids, citable_set in batch_jobs
            }
            for fut in as_completed(futs):
                jcode, yr = futs[fut]
                c_all, c_cit, seen = fut.result()
                acc = agg[(jcode, yr)]
                acc[0] += c_all
                acc[1] += c_cit
                acc[2] += seen
                total_works_scanned += seen

        for (jcode, yr), (c_all, c_cit, seen) in agg.items():
            upsert_rows.append((jcode, yr, c_all, c_cit, seen, citable_counts.get((jcode, yr), 0)))

    if upsert_rows:
        with get_connection(target_db) as conn:
            conn.executemany(
                """
                INSERT INTO impact_factor_core_cache (
                    journal_code, year, cites_all, cites_citable, citing_works_scanned, citable_items_cached, synced_at
                ) VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
                ON CONFLICT(journal_code, year) DO UPDATE SET
                    cites_all = excluded.cites_all,
                    cites_citable = excluded.cites_citable,
                    citing_works_scanned = excluded.citing_works_scanned,
                    citable_items_cached = excluded.citable_items_cached,
                    synced_at = datetime('now')
                """,
                upsert_rows,
            )

    return {
        "status": "completed",
        "updated_pairs": len(upsert_rows),
        "skipped_cached_pairs": skipped_cached_pairs,
        "total_works_scanned": total_works_scanned,
        "ref_years": {"full_year": full_year, "ytd_year": ytd_year},
    }


def is_sync_running() -> bool:
    return _ACTIVE_SYNC_RUN_ID is not None


def _run_sync_job(run_id: int, db_path: Path | str, api_key: str | None, email: str | None) -> dict[str, Any]:
    global _ACTIVE_SYNC_RUN_ID
    try:
        with get_connection(db_path) as conn:
            dois = [
                r["doi"]
                for r in conn.execute(
                    "SELECT DISTINCT doi FROM publications WHERE doi IS NOT NULL AND doi != '' ORDER BY id ASC"
                ).fetchall()
            ]
            conn.execute(
                "UPDATE citation_sync_runs SET total_dois = ?, processed_dois = 0, matched_dois = 0 WHERE id = ?",
                (len(dois), run_id),
            )

        if not dois:
            with get_connection(db_path) as conn:
                conn.execute(
                    "UPDATE citation_sync_runs SET status = 'completed', finished_at = datetime('now') WHERE id = ?",
                    (run_id,),
                )
            return {"run_id": run_id, "status": "completed", "total_dois": 0, "matched_dois": 0}

        batches = [dois[i : i + BATCH_SIZE] for i in range(0, len(dois), BATCH_SIZE)]
        snap_date = datetime.now(timezone.utc).date().isoformat()
        processed = 0
        matched_total = 0

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            future_map = {
                pool.submit(_fetch_openalex_batch, batch, api_key=api_key, email=email): batch
                for batch in batches
            }
            for fut in as_completed(future_map):
                batch = future_map[fut]
                matched_map = fut.result()

                records: list[dict[str, Any]] = []
                for doi in batch:
                    rec = matched_map.get(doi)
                    if rec is not None:
                        records.append({"authors_json": "[]", "topic_id": None, "topic_name": None, "field_name": None, **rec})
                        matched_total += 1
                    else:
                        records.append(
                            {
                                "doi": doi,
                                "openalex_id": None,
                                "cited_by_count": 0,
                                "counts_by_year_json": "{}",
                                "fwci": None,
                                "countries_json": "[]",
                                "institutions_json": "[]",
                                "authors_json": "[]",
                                "topic_id": None,
                                "topic_name": None,
                                "field_name": None,
                                "is_international": 0,
                                "is_multi_country": 0,
                                "matched": 0,
                                "source": "openalex",
                            }
                        )
                processed += len(batch)

                with get_connection(db_path) as conn:
                    conn.executemany(
                        """
                        INSERT INTO publication_citations (
                            doi, openalex_id, cited_by_count, counts_by_year_json, fwci,
                            countries_json, institutions_json, authors_json, topic_id, topic_name, field_name,
                            is_international, is_multi_country, matched, source, synced_at
                        ) VALUES (
                            :doi, :openalex_id, :cited_by_count, :counts_by_year_json, :fwci,
                            :countries_json, :institutions_json, :authors_json, :topic_id, :topic_name, :field_name,
                            :is_international, :is_multi_country, :matched, :source, datetime('now')
                        )
                        ON CONFLICT(doi) DO UPDATE SET
                            openalex_id = excluded.openalex_id,
                            cited_by_count = excluded.cited_by_count,
                            counts_by_year_json = excluded.counts_by_year_json,
                            fwci = excluded.fwci,
                            countries_json = excluded.countries_json,
                            institutions_json = excluded.institutions_json,
                            authors_json = excluded.authors_json,
                            topic_id = excluded.topic_id,
                            topic_name = excluded.topic_name,
                            field_name = excluded.field_name,
                            is_international = excluded.is_international,
                            is_multi_country = excluded.is_multi_country,
                            matched = excluded.matched,
                            source = excluded.source,
                            synced_at = datetime('now')
                        """,
                        records,
                    )
                    matched_snaps = [
                        (snap_date, r["doi"], r["cited_by_count"])
                        for r in records
                        if r["matched"] == 1
                    ]
                    if matched_snaps:
                        conn.executemany(
                            """
                            INSERT INTO citation_snapshots (snapshot_date, doi, cited_by_count)
                            VALUES (?, ?, ?)
                            ON CONFLICT(snapshot_date, doi) DO UPDATE SET
                                cited_by_count = excluded.cited_by_count
                            """,
                            matched_snaps,
                        )
                    conn.execute(
                        "UPDATE citation_sync_runs SET processed_dois = ?, matched_dois = ? WHERE id = ?",
                        (processed, matched_total, run_id),
                    )

        logger = logging.getLogger(__name__)
        sub_errors: list[str] = []
        try:
            sync_weekly_paper_citations(db_path, api_key=api_key, email=email)
        except Exception as exc:
            logger.warning("Weekly citing-works sync failed during citation run %s: %s", run_id, exc)
            sub_errors.append(f"weekly_citations: {exc}")

        try:
            sync_core_impact_factor_citations(db_path, api_key=api_key, email=email)
        except Exception as exc:
            logger.warning("CWTS Core IF sync failed during citation run %s: %s", run_id, exc)
            sub_errors.append(f"core_if: {exc}")

        final_status = "partial" if sub_errors else "completed"
        err_msg = "; ".join(sub_errors)[:500] if sub_errors else None
        with get_connection(db_path) as conn:
            conn.execute(
                """
                UPDATE citation_sync_runs
                SET status = ?, processed_dois = ?, matched_dois = ?,
                    error_message = ?, finished_at = datetime('now')
                WHERE id = ?
                """,
                (final_status, processed, matched_total, err_msg, run_id),
            )
        out_res: dict[str, Any] = {
            "run_id": run_id,
            "status": final_status,
            "total_dois": len(dois),
            "processed_dois": processed,
            "matched_dois": matched_total,
        }
        if sub_errors:
            out_res["warnings"] = sub_errors
        return out_res
    except Exception as exc:
        with get_connection(db_path) as conn:
            conn.execute(
                """
                UPDATE citation_sync_runs
                SET status = 'failed', error_message = ?, finished_at = datetime('now')
                WHERE id = ?
                """,
                (str(exc)[:500], run_id),
            )
        return {"run_id": run_id, "status": "failed", "error": str(exc)}
    finally:
        with _SYNC_LOCK:
            if _ACTIVE_SYNC_RUN_ID == run_id:
                _ACTIVE_SYNC_RUN_ID = None


def close_interrupted_citation_runs(db_path: Path | str) -> int:
    """Mark any orphaned 'running' citation sync rows as 'interrupted'."""
    target = Path(db_path)
    if not target.exists():
        return 0
    with get_connection(target) as conn:
        cur = conn.execute(
            """
            UPDATE citation_sync_runs
            SET status = 'interrupted',
                error_message = COALESCE(error_message, 'Interrupted by server restart'),
                finished_at = datetime('now')
            WHERE status = 'running'
            """
        )
        return int(cur.rowcount or 0)


def start_citation_sync(db_path: Path | str | None = None, *, background: bool = True) -> dict[str, Any]:
    """Start a full OpenAlex refresh for all DOIs in SQLite (async thread or blocking)."""
    global _ACTIVE_SYNC_RUN_ID
    settings = get_settings()
    target_db = Path(db_path) if db_path is not None else settings.db_path
    init_db(target_db)

    with _SYNC_LOCK:
        if _ACTIVE_SYNC_RUN_ID is not None:
            return {"status": "already_running", "run_id": _ACTIVE_SYNC_RUN_ID}

        with get_connection(target_db) as conn:
            conn.execute(
                """
                UPDATE citation_sync_runs
                SET status = 'interrupted',
                    error_message = COALESCE(error_message, 'Interrupted by server restart'),
                    finished_at = datetime('now')
                WHERE status = 'running'
                """
            )
            total = conn.execute(
                "SELECT COUNT(DISTINCT doi) AS cnt FROM publications WHERE doi IS NOT NULL AND doi != ''"
            ).fetchone()["cnt"]
            cur = conn.execute(
                "INSERT INTO citation_sync_runs (status, total_dois, source) VALUES ('running', ?, 'openalex')",
                (total,),
            )
            run_id = int(cur.lastrowid)
        _ACTIVE_SYNC_RUN_ID = run_id

    if background:
        t = threading.Thread(
            target=_run_sync_job,
            args=(run_id, target_db, settings.openalex_api_key, settings.unpaywall_email),
            daemon=True,
        )
        t.start()
        return {"status": "started", "run_id": run_id, "total_dois": total}

    return _run_sync_job(run_id, target_db, settings.openalex_api_key, settings.unpaywall_email)


def _should_run_daily_sync(db_path: Path) -> bool:
    if not db_path.exists() or is_sync_running():
        return False
    from backend.services.schedule import is_daily_slot_due, parse_daily_hhmm, parse_sqlite_utc

    settings = get_settings()
    hour, minute = parse_daily_hhmm(settings.auto_sync_time)
    with get_connection(db_path) as conn:
        has_dois = conn.execute(
            "SELECT 1 FROM publications WHERE doi IS NOT NULL AND doi != '' LIMIT 1"
        ).fetchone()
        if not has_dois:
            return False
        recent_failed = conn.execute(
            """
            SELECT 1 FROM citation_sync_runs
            WHERE status IN ('failed', 'partial')
              AND finished_at IS NOT NULL
              AND (julianday('now') - julianday(finished_at)) * 24.0 < 1.0
            LIMIT 1
            """
        ).fetchone()
        if recent_failed:
            return False
        completed = conn.execute(
            """
            SELECT finished_at FROM citation_sync_runs
            WHERE status = 'completed' AND finished_at IS NOT NULL
            ORDER BY id DESC LIMIT 1
            """
        ).fetchone()
        last_completed = parse_sqlite_utc(completed["finished_at"]) if completed else None
        return is_daily_slot_due(
            last_completed,
            hour=hour,
            minute=minute,
            offset_minutes=0,
            tz_offset_hours=settings.auto_sync_tz_offset_hours,
        )


def _daily_scheduler_loop(db_path: Path) -> None:
    logger = logging.getLogger(__name__)
    if _SCHEDULER_STOP.wait(60):
        return
    while not _SCHEDULER_STOP.is_set():
        try:
            if _should_run_daily_sync(db_path):
                try:
                    ensure_daily_backup(db_path)
                except Exception as exc:
                    logger.warning("Daily SQLite backup before citation sync failed: %s", exc)
                start_citation_sync(db_path=db_path, background=True)
        except Exception:
            pass
        if _SCHEDULER_STOP.wait(60):
            return


def start_daily_citation_scheduler(db_path: Path) -> None:
    """Start a quiet daemon thread that records one OpenAlex snapshot per UTC day."""
    global _SCHEDULER_THREAD
    if _SCHEDULER_THREAD and _SCHEDULER_THREAD.is_alive():
        return
    _SCHEDULER_STOP.clear()
    _SCHEDULER_THREAD = threading.Thread(
        target=_daily_scheduler_loop,
        args=(Path(db_path),),
        daemon=True,
        name="daily-citation-sync",
    )
    _SCHEDULER_THREAD.start()


def stop_daily_citation_scheduler() -> None:
    """Signal the daily background citation scheduler to exit cleanly."""
    global _SCHEDULER_THREAD
    _SCHEDULER_STOP.set()
    if _SCHEDULER_THREAD and _SCHEDULER_THREAD.is_alive():
        _SCHEDULER_THREAD.join(timeout=2.0)
    _SCHEDULER_THREAD = None
