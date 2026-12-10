"""Batch OpenAlex citation & institution sync engine with thread-safe live progress."""

from __future__ import annotations

import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import requests

from backend.config import get_settings
from backend.db.database import get_connection, init_db

OPENALEX_WORKS_URL = "https://api.openalex.org/works"
BATCH_SIZE = 50
MAX_WORKERS = 4

_SYNC_LOCK = threading.Lock()
_ACTIVE_SYNC_RUN_ID: int | None = None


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

    return {
        "doi": doi,
        "openalex_id": work.get("id"),
        "cited_by_count": int(work.get("cited_by_count") or 0),
        "counts_by_year_json": json.dumps(counts_map, sort_keys=True),
        "fwci": fwci,
        "countries_json": json.dumps(countries),
        "institutions_json": json.dumps(institutions_list[:20], ensure_ascii=False),
        "authors_json": json.dumps(authors_list, ensure_ascii=False),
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
        "select": "id,doi,cited_by_count,counts_by_year,fwci,authorships",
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
                        records.append({"authors_json": "[]", **rec})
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
                            countries_json, institutions_json, authors_json, is_international, is_multi_country,
                            matched, source, synced_at
                        ) VALUES (
                            :doi, :openalex_id, :cited_by_count, :counts_by_year_json, :fwci,
                            :countries_json, :institutions_json, :authors_json, :is_international, :is_multi_country,
                            :matched, :source, datetime('now')
                        )
                        ON CONFLICT(doi) DO UPDATE SET
                            openalex_id = excluded.openalex_id,
                            cited_by_count = excluded.cited_by_count,
                            counts_by_year_json = excluded.counts_by_year_json,
                            fwci = excluded.fwci,
                            countries_json = excluded.countries_json,
                            institutions_json = excluded.institutions_json,
                            authors_json = excluded.authors_json,
                            is_international = excluded.is_international,
                            is_multi_country = excluded.is_multi_country,
                            matched = excluded.matched,
                            source = excluded.source,
                            synced_at = datetime('now')
                        """,
                        records,
                    )
                    conn.execute(
                        "UPDATE citation_sync_runs SET processed_dois = ?, matched_dois = ? WHERE id = ?",
                        (processed, matched_total, run_id),
                    )

        with get_connection(db_path) as conn:
            conn.execute(
                """
                UPDATE citation_sync_runs
                SET status = 'completed', processed_dois = ?, matched_dois = ?, finished_at = datetime('now')
                WHERE id = ?
                """,
                (processed, matched_total, run_id),
            )
        return {
            "run_id": run_id,
            "status": "completed",
            "total_dois": len(dois),
            "processed_dois": processed,
            "matched_dois": matched_total,
        }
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
