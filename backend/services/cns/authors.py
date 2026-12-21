"""On-demand OpenAlex author finder for Research Topics commissioning gaps."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from backend.config import get_settings
from backend.services.cns.sync import OPENALEX_WORKS_URL, PEER_REVIEWED_FILTER, _oa_get

OPENALEX_AUTHORS_URL = "https://api.openalex.org/authors"
CNS_SOURCE_IDS = "S110447773|S137773608|S3880285"
PREPRINT_SOURCE_IDS = "S4306400194|S4306402567|S3005729997|S4393918830"
TOPIC_ID_RE = re.compile(r"(T\d+)$", re.IGNORECASE)
CACHE_DAYS = 7
# How far back the Author Finder looks for papers on a topic, by scope
LOOKBACK_DAYS = {"preprints": 365, "global": 730, "cns": 730}


def _normalize_topic_short_id(raw: str) -> str:
    txt = str(raw or "").strip()
    m = TOPIC_ID_RE.search(txt)
    if not m:
        raise ValueError(f"Invalid OpenAlex topic_id: {raw!r}")
    return m.group(1).upper()


def _load_innovation_author_index(conn: sqlite3.Connection) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Build live lookup of authors who have published in any Innovation journal."""
    by_id: dict[str, dict[str, Any]] = {}
    by_name: dict[str, dict[str, Any]] = {}
    rows = conn.execute(
        """
        SELECT p.journal_code, pc.authors_json
        FROM publications p
        JOIN publication_citations pc ON pc.doi = p.doi
        WHERE pc.authors_json IS NOT NULL AND pc.authors_json != '' AND pc.authors_json != '[]'
        """
    ).fetchall()
    for r in rows:
        jcode = str(r["journal_code"] or "").strip()
        try:
            auths = json.loads(r["authors_json"])
        except (json.JSONDecodeError, TypeError, ValueError):
            continue
        if not isinstance(auths, list):
            continue
        for a in auths:
            if not isinstance(a, dict):
                continue
            aid = str(a.get("id") or "").strip()
            aname = str(a.get("name") or "").strip().lower()
            if aid:
                entry = by_id.setdefault(aid, {"papers": 0, "journals": set()})
                entry["papers"] += 1
                if jcode:
                    entry["journals"].add(jcode)
            if aname:
                entry = by_name.setdefault(aname, {"papers": 0, "journals": set()})
                entry["papers"] += 1
                if jcode:
                    entry["journals"].add(jcode)
    return by_id, by_name


def _extract_work_pi_authorships(authorships: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Prefer corresponding and last (senior) authors; fall back to first author if none marked."""
    picked: list[dict[str, Any]] = []
    seen: set[str] = set()
    for a in authorships:
        pos = str(a.get("author_position") or "").strip().lower()
        if bool(a.get("is_corresponding")) or pos == "last":
            author_obj = a.get("author") or {}
            aid = str(author_obj.get("id") or "").strip()
            if aid and aid not in seen:
                seen.add(aid)
                picked.append(a)
    if not picked:
        for a in authorships:
            pos = str(a.get("author_position") or "").strip().lower()
            if pos == "first":
                author_obj = a.get("author") or {}
                aid = str(author_obj.get("id") or "").strip()
                if aid and aid not in seen:
                    seen.add(aid)
                    picked.append(a)
                break
    return picked


def _fetch_authors_from_openalex(
    short_id: str,
    scope: str,
    *,
    limit: int = 12,
    api_key: str | None = None,
    email: str | None = None,
) -> dict[str, Any]:
    today = datetime.now(timezone.utc).date()
    since = (today - timedelta(days=LOOKBACK_DAYS.get(scope, 730))).isoformat()
    if scope == "cns":
        filter_expr = (
            f"primary_topic.id:{short_id},primary_location.source.id:{CNS_SOURCE_IDS},"
            f"{PEER_REVIEWED_FILTER},from_publication_date:{since}"
        )
    elif scope == "preprints":
        filter_expr = (
            f"primary_topic.id:{short_id},primary_location.source.id:{PREPRINT_SOURCE_IDS},"
            f"from_publication_date:{since}"
        )
    else:
        filter_expr = (
            f"primary_topic.id:{short_id},primary_location.source.is_core:true,"
            f"{PEER_REVIEWED_FILTER},from_publication_date:{since}"
        )

    select_fields = "id,doi,title,publication_year,publication_date,cited_by_count,primary_location,authorships"
    params = {
        "filter": filter_expr,
        "sort": "cited_by_count:desc",
        "per-page": 50,
        "select": select_fields,
    }
    payload = _oa_get(OPENALEX_WORKS_URL, params, api_key=api_key, email=email)
    works = payload.get("results") or []

    # Fallback without is_core:true if global topic has very few core hits
    if scope == "global" and len(works) < 5:
        fb_filter = f"primary_topic.id:{short_id},{PEER_REVIEWED_FILTER},from_publication_date:{since}"
        fb_payload = _oa_get(
            OPENALEX_WORKS_URL,
            {"filter": fb_filter, "sort": "cited_by_count:desc", "per-page": 50, "select": select_fields},
            api_key=api_key,
            email=email,
        )
        works = fb_payload.get("results") or works

    buckets: dict[str, dict[str, Any]] = {}
    for w in works:
        title = re.sub(r"<[^>]+>", "", str(w.get("title") or "")).strip()
        if not title:
            continue
        cites = int(w.get("cited_by_count") or 0)
        yr = w.get("publication_year")
        doi = str(w.get("doi") or "").strip() or None
        pl = w.get("primary_location") or {}
        src = pl.get("source") or {}
        venue = str(src.get("display_name") or "").strip() or None
        paper_entry = {
            "title": title,
            "year": int(yr) if yr else None,
            "venue": venue,
            "doi_url": doi,
            "cited_by_count": cites,
        }

        for auth in _extract_work_pi_authorships(w.get("authorships") or []):
            author_obj = auth.get("author") or {}
            aid = str(author_obj.get("id") or "").strip()
            name = str(author_obj.get("display_name") or "").strip()
            if not aid or not name:
                continue
            insts = auth.get("institutions") or []
            inst_name = str(insts[0].get("display_name") or "").strip() if insts else ""
            countries = auth.get("countries") or []
            country = str(countries[0]).strip().upper() if countries else ""

            b = buckets.get(aid)
            if b is None:
                b = {
                    "author_id": aid,
                    "name": name,
                    "institution": inst_name or None,
                    "country": country or None,
                    "topic_works_count": 0,
                    "topic_citations": 0,
                    "recent_papers": [],
                    "orcid": None,
                    "h_index": None,
                    "career_works": None,
                    "career_citations": None,
                }
                buckets[aid] = b
            b["topic_works_count"] += 1
            b["topic_citations"] += cites
            if not b["institution"] and inst_name:
                b["institution"] = inst_name
            if not b["country"] and country:
                b["country"] = country
            b["recent_papers"].append(paper_entry)

    ranked = sorted(
        buckets.values(),
        key=lambda a: (a["topic_citations"], a["topic_works_count"]),
        reverse=True,
    )[: max(1, min(limit, 25))]

    for a in ranked:
        a["recent_papers"] = sorted(
            a["recent_papers"],
            key=lambda p: (p["cited_by_count"], p["year"] or 0),
            reverse=True,
        )[:2]

    # Single batched OpenAlex /authors call for h-index, ORCID, and fallback affiliation
    if ranked:
        author_short_ids = [a["author_id"].rsplit("/", 1)[-1] for a in ranked]
        auth_data = _oa_get(
            OPENALEX_AUTHORS_URL,
            {
                "filter": "openalex:" + "|".join(author_short_ids),
                "per-page": len(author_short_ids),
                "select": "id,display_name,orcid,works_count,cited_by_count,summary_stats,last_known_institutions",
            },
            api_key=api_key,
            email=email,
        )
        enrich_map = {str(r.get("id") or ""): r for r in (auth_data.get("results") or [])}
        for a in ranked:
            meta = enrich_map.get(a["author_id"])
            if not meta:
                continue
            stats = meta.get("summary_stats") or {}
            a["h_index"] = int(stats.get("h_index")) if stats.get("h_index") is not None else None
            a["career_works"] = int(meta.get("works_count") or 0)
            a["career_citations"] = int(meta.get("cited_by_count") or 0)
            orcid = str(meta.get("orcid") or "").strip() or None
            a["orcid"] = orcid
            lk_insts = meta.get("last_known_institutions") or []
            if not a["institution"] and lk_insts:
                a["institution"] = str(lk_insts[0].get("display_name") or "").strip() or None
            if not a["country"] and lk_insts:
                a["country"] = str(lk_insts[0].get("country_code") or "").strip().upper() or None

    return {"works_scanned": len(works), "authors": ranked}


def get_topic_authors(
    conn: sqlite3.Connection,
    *,
    topic_id: str,
    scope: str = "global",
    topic_name: str | None = None,
    field_name: str | None = None,
    refresh: bool = False,
    limit: int = 12,
) -> dict[str, Any]:
    """Return top active PIs for a topic (cached 7 days) + live 15-journal Innovation match."""
    norm_scope = scope if scope in {"global", "cns", "preprints"} else "global"
    short_id = _normalize_topic_short_id(topic_id)
    full_topic_id = f"https://openalex.org/{short_id}"

    cached_row = None
    if not refresh:
        cached_row = conn.execute(
            """
            SELECT topic_name, field_name, payload_json, fetched_at
            FROM topic_author_cache
            WHERE scope = ? AND topic_id = ?
              AND fetched_at >= datetime('now', ?)
            """,
            (norm_scope, full_topic_id, f"-{CACHE_DAYS} days"),
        ).fetchone()

    cached = False
    if cached_row is not None:
        cached = True
        raw_payload = json.loads(cached_row["payload_json"])
        fetched_at = cached_row["fetched_at"]
        out_topic_name = topic_name or cached_row["topic_name"] or short_id
        out_field_name = field_name or cached_row["field_name"]
    else:
        settings = get_settings()
        raw_payload = _fetch_authors_from_openalex(
            short_id,
            norm_scope,
            limit=limit,
            api_key=settings.openalex_api_key,
            email=settings.unpaywall_email,
        )
        out_topic_name = topic_name or short_id
        out_field_name = field_name
        conn.execute(
            """
            INSERT INTO topic_author_cache (scope, topic_id, topic_name, field_name, payload_json, fetched_at)
            VALUES (?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(scope, topic_id) DO UPDATE SET
                topic_name = excluded.topic_name,
                field_name = excluded.field_name,
                payload_json = excluded.payload_json,
                fetched_at = excluded.fetched_at
            """,
            (norm_scope, full_topic_id, out_topic_name, out_field_name, json.dumps(raw_payload, ensure_ascii=False)),
        )
        fetched_row = conn.execute(
            "SELECT fetched_at FROM topic_author_cache WHERE scope = ? AND topic_id = ?",
            (norm_scope, full_topic_id),
        ).fetchone()
        fetched_at = fetched_row["fetched_at"] if fetched_row else datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    # Always run live Innovation cross-match against SQLite (even on cache hits)
    by_id, by_name = _load_innovation_author_index(conn)
    enriched_authors: list[dict[str, Any]] = []
    for a in raw_payload.get("authors") or []:
        match = by_id.get(a.get("author_id", "")) or by_name.get(str(a.get("name") or "").strip().lower())
        inn_papers = int(match["papers"]) if match else 0
        inn_journals = sorted(match["journals"]) if match else []
        enriched_authors.append(
            {
                **a,
                "innovation_papers": inn_papers,
                "innovation_journals": inn_journals,
                "is_new_target": inn_papers == 0,
            }
        )

    new_targets = sum(1 for a in enriched_authors if a["is_new_target"])
    return {
        "topic_id": full_topic_id,
        "topic_name": out_topic_name,
        "field_name": out_field_name,
        "scope": norm_scope,
        "cached": cached,
        "fetched_at": fetched_at,
        "works_scanned": int(raw_payload.get("works_scanned") or 0),
        # Papers ranked: the most-cited papers on the topic published in the last N months
        "lookback_months": LOOKBACK_DAYS.get(norm_scope, 730) * 12 // 365,
        "summary": {
            "total_authors": len(enriched_authors),
            "new_targets": new_targets,
            "past_innovation_authors": len(enriched_authors) - new_targets,
        },
        "authors": enriched_authors,
    }
