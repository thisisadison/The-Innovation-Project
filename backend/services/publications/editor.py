"""Editorial CRUD, DOI auto-fill (OpenAlex + Crossref), batch issue entry, and inline WeChat updates."""

from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import requests

from backend.config import get_settings
from backend.services.citations.sync import OPENALEX_WORKS_URL, _clean_doi, _parse_openalex_work
from backend.services.publications.importer import (
    _calc_lag,
    clean_title,
    normalize_category,
    normalize_disciplines,
    normalize_doi,
)

DOI_EXTRACT_RE = re.compile(r"10\.\d{4,9}/[^\s,;\"'<>]+", re.IGNORECASE)

DOI_PREFIX_TO_JOURNAL_CODE: dict[str, str] = {
    "j.xinn.": "XINN",
    "j.xinn-life.": "TIL",
    "j.xinn-geo.": "TIG",
    "j.xinn-mater.": "TIMS",
    "j.xinn-med.": "TIME",
    "j.xinn-energy.": "TIE",
    "j.xinn-info.": "TII",
    "j.xinn-disc.": "TIDD",
    "j.xinn-oncol.": "TIO",
    "j.xinn-nutr.": "TIN",
    "j.xinn-water.": "TIW",
    "j.xinn-neuro.": "TINE",
    "j.xinn-insights.": "TIIS",
    "j.xinn-phys.": "TIP",
    "j.xinn-rev.": "TIRV",
}


def extract_dois_from_text(raw_text: str) -> list[str]:
    """Extract and normalize unique DOIs from pasted lines or mixed text."""
    seen: set[str] = set()
    result: list[str] = []
    for match in DOI_EXTRACT_RE.findall(raw_text or ""):
        cleaned = match.rstrip(".,;)]}")
        norm = _clean_doi(cleaned)
        if norm and norm not in seen:
            seen.add(norm)
            result.append(norm)
    return result


def _guess_journal_code(doi: str, source_name: str | None = None) -> str | None:
    d_low = doi.lower()
    for prefix, code in DOI_PREFIX_TO_JOURNAL_CODE.items():
        if prefix in d_low:
            return code
    if source_name:
        s_low = source_name.strip().lower()
        name_map = {
            "the innovation": "XINN",
            "the innovation life": "TIL",
            "the innovation geoscience": "TIG",
            "the innovation materials": "TIMS",
            "the innovation medicine": "TIME",
            "the innovation energy": "TIE",
            "the innovation informatics": "TII",
            "the innovation drug discovery": "TIDD",
            "the innovation oncology": "TIO",
            "the innovation nutrition": "TIN",
            "the innovation water": "TIW",
            "the innovation neurology": "TINE",
            "the innovation insights": "TIIS",
            "the innovation physics": "TIP",
            "the innovation reviews": "TIRV",
        }
        if s_low in name_map:
            return name_map[s_low]
    return None


def _guess_category(work_type: str | None, title: str | None = None) -> str:
    wt = (work_type or "").strip().lower()
    t_low = (title or "").strip().lower()
    if "review" in wt or t_low.startswith("a survey") or t_low.startswith("review"):
        return "Review"
    if "editorial" in wt:
        return "Editorial"
    if "letter" in wt:
        return "Letter"
    if "perspective" in wt:
        return "Perspective"
    if "comment" in wt:
        return "Commentary"
    return "Article"


def _parse_int_or_none(val: Any) -> int | None:
    if val is None or val == "":
        return None
    s = re.sub(r"[^\d]", "", str(val))
    return int(s) if s else None


def _fetch_crossref_single(doi: str, email: str | None) -> dict[str, Any] | None:
    headers = {"User-Agent": f"TheInnovationDashboard/1.0 (mailto:{email or 'editorial@the-innovation.org'})"}
    try:
        resp = requests.get(f"https://api.crossref.org/works/{doi}", headers=headers, timeout=12)
        if resp.status_code != 200:
            return None
        msg = resp.json().get("message") or {}
        titles = msg.get("title") or []
        title = clean_title(titles[0]) if titles else ""
        container = (msg.get("container-title") or [None])[0]

        date_parts = (
            (msg.get("published-print") or {}).get("date-parts")
            or (msg.get("published-online") or {}).get("date-parts")
            or (msg.get("issued") or {}).get("date-parts")
            or []
        )
        issue_date = None
        if date_parts and date_parts[0]:
            dp = date_parts[0]
            y = int(dp[0])
            m = int(dp[1]) if len(dp) > 1 else 1
            d = int(dp[2]) if len(dp) > 2 else 1
            issue_date = f"{y:04d}-{m:02d}-{d:02d}"

        return {
            "doi": doi,
            "doi_url": f"https://doi.org/{doi}",
            "found": True,
            "source_api": "crossref",
            "title": title,
            "journal_name": container,
            "suggested_journal_code": _guess_journal_code(doi, container),
            "volume": _parse_int_or_none(msg.get("volume")),
            "issue": _parse_int_or_none(msg.get("issue")),
            "issue_date": issue_date,
            "suggested_category": _guess_category(msg.get("type"), title),
            "cited_by_count": int(msg.get("is-referenced-by-count") or 0),
            "citation_record": None,
        }
    except Exception:
        return None


def lookup_doi_metadata(conn: sqlite3.Connection, raw_dois: list[str]) -> list[dict[str, Any]]:
    """Resolve one or many DOIs via OpenAlex (batch) with Crossref fallback + local duplicate check."""
    cleaned: list[str] = []
    seen: set[str] = set()
    for d in raw_dois:
        norm = _clean_doi(d)
        if norm and norm not in seen:
            seen.add(norm)
            cleaned.append(norm)
    if not cleaned:
        return []

    # Check local SQLite for existing duplicates
    placeholders = ",".join("?" for _ in cleaned)
    existing_rows = conn.execute(
        f"SELECT id, doi, journal_code, volume, issue, title FROM publications WHERE LOWER(doi) IN ({placeholders})",
        cleaned,
    ).fetchall()
    existing_map = {r["doi"].lower(): dict(r) for r in existing_rows}

    settings = get_settings()
    oa_results: dict[str, dict[str, Any]] = {}

    # Batch query OpenAlex (up to 50 DOIs per call)
    headers = {
        "User-Agent": f"TheInnovationDashboard/1.0 (mailto:{settings.unpaywall_email or 'editorial@the-innovation.org'})"
    }
    for i in range(0, len(cleaned), 50):
        batch = cleaned[i : i + 50]
        params: dict[str, Any] = {
            "filter": "doi:" + "|".join(f"https://doi.org/{d}" for d in batch),
            "per-page": len(batch),
            "select": "id,doi,title,publication_date,publication_year,type,biblio,primary_location,cited_by_count,counts_by_year,fwci,authorships",
        }
        if settings.openalex_api_key:
            params["api_key"] = settings.openalex_api_key
        if settings.unpaywall_email:
            params["mailto"] = settings.unpaywall_email
        try:
            resp = requests.get(OPENALEX_WORKS_URL, params=params, headers=headers, timeout=20)
            if resp.status_code == 200:
                for w in resp.json().get("results") or []:
                    d = _clean_doi(w.get("doi"))
                    if not d:
                        continue
                    title = clean_title(w.get("title") or "")
                    bib = w.get("biblio") or {}
                    src = ((w.get("primary_location") or {}).get("source") or {}).get("display_name")
                    cit_rec = _parse_openalex_work(w)
                    oa_results[d] = {
                        "doi": d,
                        "doi_url": f"https://doi.org/{d}",
                        "found": True,
                        "source_api": "openalex",
                        "title": title,
                        "journal_name": src,
                        "suggested_journal_code": _guess_journal_code(d, src),
                        "volume": _parse_int_or_none(bib.get("volume")),
                        "issue": _parse_int_or_none(bib.get("issue")),
                        "issue_date": w.get("publication_date"),
                        "suggested_category": _guess_category(w.get("type"), title),
                        "cited_by_count": int(w.get("cited_by_count") or 0),
                        "citation_record": cit_rec,
                    }
        except Exception:
            pass

    # Crossref fallback for brand-new DOIs not yet in OpenAlex
    missing = [d for d in cleaned if d not in oa_results]
    if missing:
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = {pool.submit(_fetch_crossref_single, d, settings.unpaywall_email): d for d in missing[:25]}
            for fut in as_completed(futs):
                d = futs[fut]
                cr = fut.result()
                if cr:
                    oa_results[d] = cr

    output: list[dict[str, Any]] = []
    for d in cleaned:
        item = oa_results.get(d) or {
            "doi": d,
            "doi_url": f"https://doi.org/{d}",
            "found": False,
            "source_api": None,
            "title": "",
            "journal_name": None,
            "suggested_journal_code": _guess_journal_code(d),
            "volume": None,
            "issue": None,
            "issue_date": None,
            "suggested_category": "Article",
            "cited_by_count": 0,
            "citation_record": None,
        }
        dup = existing_map.get(d)
        item["already_exists"] = dup is not None
        item["existing_publication"] = dup
        output.append(item)

    return output


def _parse_iso_date_parts(iso_str: str | None) -> tuple[str | None, int | None, int | None]:
    if not iso_str or not iso_str.strip():
        return None, None, None
    s = iso_str.strip()
    m = re.match(r"^(\d{4})-(\d{2})(?:-(\d{2}))?$", s)
    if not m:
        raise ValueError(f"Invalid date format '{s}'. Expected YYYY-MM-DD.")
    yr, mo = int(m.group(1)), int(m.group(2))
    day = int(m.group(3)) if m.group(3) else 1
    d = dt.date(yr, mo, day)
    return d.isoformat(), yr, mo


def _normalize_wechat_fields(
    wechat_status: str,
    wechat_date: str | None,
    wechat_raw: str | None,
    issue_date_iso: str | None,
) -> tuple[str, str | None, str | None, int | None]:
    st = (wechat_status or "not_promoted").strip().lower()
    if st not in {"promoted", "pending", "not_promoted"}:
        st = "not_promoted"

    if st == "promoted":
        iso_wc, _, _ = _parse_iso_date_parts(wechat_date) if wechat_date else (None, None, None)
        if not iso_wc:
            iso_wc = dt.date.today().isoformat()
        wc_d = dt.date.fromisoformat(iso_wc)
        raw = wechat_raw or wc_d.strftime("%Y%m%d")
        lag = _calc_lag(issue_date_iso, wc_d)
        return "promoted", iso_wc, raw, lag

    if st == "pending":
        raw = (wechat_raw or "").strip() or "待推送"
        return "pending", None, raw, None

    return "not_promoted", None, ((wechat_raw or "").strip() or None), None


def _sync_collections_for_pub(
    conn: sqlite3.Connection,
    pub_id: int,
    doi: str | None,
    title: str,
    collection_codes: list[str],
) -> None:
    conn.execute("DELETE FROM publication_collections WHERE publication_id = ?", (pub_id,))
    if not collection_codes:
        return
    vcs = {
        r["code"]: r["id"]
        for r in conn.execute("SELECT id, code FROM virtual_collections").fetchall()
    }
    seen_ids: set[int] = set()
    for code in collection_codes:
        cid = vcs.get(code.strip())
        if cid and cid not in seen_ids:
            seen_ids.add(cid)
            conn.execute(
                """
                INSERT INTO publication_collections (
                    collection_id, publication_id, vc_item_code, title, doi, sheet_row, matched
                ) VALUES (?, ?, NULL, ?, ?, 0, 1)
                """,
                (cid, pub_id, title, doi),
            )


def _upsert_citation_record(conn: sqlite3.Connection, cit: dict[str, Any] | None) -> None:
    if not cit or not cit.get("doi"):
        return
    rec = {"authors_json": "[]", "topic_id": None, "topic_name": None, "field_name": None, **cit}
    conn.execute(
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
        rec,
    )


def get_publication_by_id(conn: sqlite3.Connection, pub_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT p.*, j.is_flagship
        FROM publications p
        JOIN journals j ON j.id = p.journal_id
        WHERE p.id = ?
        """,
        (pub_id,),
    ).fetchone()
    if not row:
        return None
    d = dict(row)
    try:
        d["disciplines"] = json.loads(d.get("disciplines_json") or "[]")
    except json.JSONDecodeError:
        d["disciplines"] = []
    vcs = conn.execute(
        """
        SELECT vc.code
        FROM publication_collections pc
        JOIN virtual_collections vc ON vc.id = pc.collection_id
        WHERE pc.publication_id = ?
        ORDER BY vc.display_order ASC
        """,
        (pub_id,),
    ).fetchall()
    d["collection_codes"] = [r["code"] for r in vcs]
    return d


def create_publication(conn: sqlite3.Connection, data: dict[str, Any]) -> dict[str, Any]:
    journal_code = (data.get("journal_code") or "").strip().upper()
    j_row = conn.execute(
        "SELECT id, name, short_code FROM journals WHERE UPPER(short_code) = ? OR name = ?",
        (journal_code, (data.get("journal_name") or "").strip()),
    ).fetchone()
    if not j_row:
        raise ValueError(f"Unknown journal '{journal_code or data.get('journal_name')}'.")

    title_raw = (data.get("title") or "").strip()
    if not title_raw:
        raise ValueError("Paper title is required.")
    title_clean = clean_title(title_raw)

    volume = int(data.get("volume") or 1)
    issue = int(data.get("issue") or 1)
    if volume < 1 or issue < 1:
        raise ValueError("Volume and Issue must be positive integers.")

    issue_date_iso, issue_year, issue_month = _parse_iso_date_parts(data.get("issue_date"))
    if issue_date_iso is None:
        issue_year = int(data.get("issue_year") or dt.date.today().year)
        issue_month = int(data.get("issue_month") or dt.date.today().month)
        issue_date_iso = f"{issue_year:04d}-{issue_month:02d}-01"

    is_planned = 1 if data.get("is_planned") else 0
    category, macro_category, _ = normalize_category(data.get("category") or "Article")
    chinese_title = (data.get("chinese_title") or "").strip() or None
    source_citation = (data.get("source_citation") or "").strip() or None

    raw_doi = (data.get("doi") or "").strip()
    doi, doi_url, _ = normalize_doi(raw_doi)
    if doi:
        dup = conn.execute(
            "SELECT id, journal_code, title FROM publications WHERE LOWER(doi) = ?",
            (doi.lower(),),
        ).fetchone()
        if dup:
            raise ValueError(f"DOI '{doi}' already exists in {dup['journal_code']} (ID #{dup['id']}).")

    disc_raw = (data.get("discipline_raw") or "").strip()
    if not disc_raw and isinstance(data.get("disciplines"), list):
        disc_raw = " | ".join(str(x).strip() for x in data["disciplines"] if str(x).strip())
    disciplines = normalize_disciplines(disc_raw)

    wc_status, wc_date, wc_raw, wc_lag = _normalize_wechat_fields(
        data.get("wechat_status") or "not_promoted",
        data.get("wechat_date"),
        data.get("wechat_raw"),
        issue_date_iso,
    )

    next_item = (
        conn.execute(
            "SELECT COALESCE(MAX(item_number), 0) + 1 AS nxt FROM publications WHERE journal_id = ? AND volume = ? AND issue = ?",
            (j_row["id"], volume, issue),
        ).fetchone()["nxt"]
    )
    next_row = (
        conn.execute(
            "SELECT COALESCE(MAX(sheet_row), 0) + 1 AS nxt FROM publications WHERE journal_id = ?",
            (j_row["id"],),
        ).fetchone()["nxt"]
    )

    issue_date_raw = dt.date.fromisoformat(issue_date_iso).strftime("%b-%d-%Y")
    if is_planned:
        issue_date_raw = f"{issue_date_raw} (planned)"

    cur = conn.execute(
        """
        INSERT INTO publications (
            journal_id, journal_name, journal_code, sheet_row, volume, issue, item_number,
            issue_date_raw, issue_date, issue_year, issue_month, is_planned, is_embargo,
            title_raw, title, chinese_title, category_raw, category, macro_category,
            source_citation, doi_raw, doi, doi_url, discipline_raw, disciplines_json,
            wechat_raw, wechat_status, wechat_date, wechat_lag_days
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            j_row["id"],
            j_row["name"],
            j_row["short_code"],
            next_row,
            volume,
            issue,
            next_item,
            issue_date_raw,
            issue_date_iso,
            issue_year,
            issue_month,
            is_planned,
            title_raw,
            title_clean,
            chinese_title,
            category,
            category,
            macro_category,
            source_citation,
            doi_url or raw_doi or None,
            doi,
            doi_url,
            disc_raw or None,
            json.dumps(disciplines, ensure_ascii=False),
            wc_raw,
            wc_status,
            wc_date,
            wc_lag,
        ),
    )
    pub_id = int(cur.lastrowid)

    collection_codes = data.get("collection_codes") or []
    _sync_collections_for_pub(conn, pub_id, doi, title_clean, collection_codes)

    if data.get("citation_record"):
        _upsert_citation_record(conn, data["citation_record"])

    return get_publication_by_id(conn, pub_id) or {"id": pub_id}


def update_publication(conn: sqlite3.Connection, pub_id: int, data: dict[str, Any]) -> dict[str, Any]:
    existing = get_publication_by_id(conn, pub_id)
    if not existing:
        raise KeyError(f"Publication #{pub_id} not found.")

    journal_code = (data.get("journal_code") or existing["journal_code"]).strip().upper()
    j_row = conn.execute(
        "SELECT id, name, short_code FROM journals WHERE UPPER(short_code) = ?",
        (journal_code,),
    ).fetchone()
    if not j_row:
        raise ValueError(f"Unknown journal '{journal_code}'.")

    title_raw = (data["title"] if "title" in data else existing["title"]).strip()
    if not title_raw:
        raise ValueError("Paper title cannot be empty.")
    title_clean = clean_title(title_raw)

    volume = int(data["volume"]) if data.get("volume") is not None else existing["volume"]
    issue = int(data["issue"]) if data.get("issue") is not None else existing["issue"]
    is_planned = int(bool(data["is_planned"])) if "is_planned" in data else existing["is_planned"]

    if "issue_date" in data:
        issue_date_iso, issue_year, issue_month = _parse_iso_date_parts(data.get("issue_date"))
        if not issue_date_iso:
            issue_date_iso, issue_year, issue_month = (
                existing["issue_date"],
                existing["issue_year"],
                existing["issue_month"],
            )
    else:
        issue_date_iso, issue_year, issue_month = (
            existing["issue_date"],
            existing["issue_year"],
            existing["issue_month"],
        )

    cat_in = data.get("category") if "category" in data else existing["category"]
    category, macro_category, _ = normalize_category(cat_in or "Article")
    chinese_title = (
        (data.get("chinese_title") or "").strip() or None
        if "chinese_title" in data
        else existing["chinese_title"]
    )
    source_citation = (
        (data.get("source_citation") or "").strip() or None
        if "source_citation" in data
        else existing["source_citation"]
    )

    if "doi" in data:
        raw_doi = (data.get("doi") or "").strip()
        doi, doi_url, _ = normalize_doi(raw_doi)
        if doi:
            dup = conn.execute(
                "SELECT id, journal_code FROM publications WHERE LOWER(doi) = ? AND id != ?",
                (doi.lower(), pub_id),
            ).fetchone()
            if dup:
                raise ValueError(f"DOI '{doi}' already belongs to publication #{dup['id']} ({dup['journal_code']}).")
    else:
        doi, doi_url = existing["doi"], existing["doi_url"]

    if "discipline_raw" in data or "disciplines" in data:
        disc_raw = (data.get("discipline_raw") or "").strip()
        if not disc_raw and isinstance(data.get("disciplines"), list):
            disc_raw = " | ".join(str(x).strip() for x in data["disciplines"] if str(x).strip())
        disciplines = normalize_disciplines(disc_raw)
    else:
        disc_raw = existing["discipline_raw"]
        disciplines = existing["disciplines"]

    if "wechat_status" in data or "wechat_date" in data or "wechat_raw" in data:
        next_wc_status = data.get("wechat_status", existing["wechat_status"])
        raw_in = data.get("wechat_raw")
        if (
            raw_in is None
            and (next_wc_status or "").strip().lower() == "not_promoted"
            and existing["wechat_status"] == "not_promoted"
        ):
            raw_in = existing["wechat_raw"]
        wc_status, wc_date, wc_raw, wc_lag = _normalize_wechat_fields(
            next_wc_status,
            data.get("wechat_date", existing["wechat_date"]),
            raw_in,
            issue_date_iso,
        )
    else:
        wc_status, wc_date, wc_raw, wc_lag = (
            existing["wechat_status"],
            existing["wechat_date"],
            existing["wechat_raw"],
            existing["wechat_lag_days"],
        )

    issue_date_raw = existing["issue_date_raw"]
    if issue_date_iso:
        issue_date_raw = dt.date.fromisoformat(issue_date_iso).strftime("%b-%d-%Y")
        if is_planned:
            issue_date_raw = f"{issue_date_raw} planned"

    conn.execute(
        """
        UPDATE publications SET
            journal_id = ?, journal_name = ?, journal_code = ?,
            volume = ?, issue = ?,
            issue_date_raw = ?, issue_date = ?, issue_year = ?, issue_month = ?, is_planned = ?,
            title_raw = ?, title = ?, chinese_title = ?,
            category_raw = ?, category = ?, macro_category = ?,
            source_citation = ?, doi_raw = ?, doi = ?, doi_url = ?,
            discipline_raw = ?, disciplines_json = ?,
            wechat_raw = ?, wechat_status = ?, wechat_date = ?, wechat_lag_days = ?
        WHERE id = ?
        """,
        (
            j_row["id"],
            j_row["name"],
            j_row["short_code"],
            volume,
            issue,
            issue_date_raw,
            issue_date_iso,
            issue_year,
            issue_month,
            is_planned,
            title_raw,
            title_clean,
            chinese_title,
            category,
            category,
            macro_category,
            source_citation,
            doi_url or doi,
            doi,
            doi_url,
            disc_raw or None,
            json.dumps(disciplines, ensure_ascii=False),
            wc_raw,
            wc_status,
            wc_date,
            wc_lag,
            pub_id,
        ),
    )

    if "collection_codes" in data and data["collection_codes"] is not None:
        _sync_collections_for_pub(conn, pub_id, doi, title_clean, data["collection_codes"])

    if data.get("citation_record"):
        _upsert_citation_record(conn, data["citation_record"])

    return get_publication_by_id(conn, pub_id) or {"id": pub_id}


def quick_update_wechat(
    conn: sqlite3.Connection,
    pub_id: int,
    *,
    wechat_status: str,
    wechat_date: str | None = None,
    wechat_raw: str | None = None,
) -> dict[str, Any]:
    existing = conn.execute(
        "SELECT id, issue_date FROM publications WHERE id = ?",
        (pub_id,),
    ).fetchone()
    if not existing:
        raise KeyError(f"Publication #{pub_id} not found.")

    wc_status, wc_date, wc_raw, wc_lag = _normalize_wechat_fields(
        wechat_status,
        wechat_date,
        wechat_raw,
        existing["issue_date"],
    )
    conn.execute(
        """
        UPDATE publications
        SET wechat_status = ?, wechat_date = ?, wechat_raw = ?, wechat_lag_days = ?
        WHERE id = ?
        """,
        (wc_status, wc_date, wc_raw, wc_lag, pub_id),
    )
    return get_publication_by_id(conn, pub_id) or {"id": pub_id}


def delete_publication(conn: sqlite3.Connection, pub_id: int) -> bool:
    cur = conn.execute("DELETE FROM publications WHERE id = ?", (pub_id,))
    return cur.rowcount > 0


def batch_create_publications(conn: sqlite3.Connection, items: list[dict[str, Any]]) -> dict[str, Any]:
    created_ids: list[int] = []
    skipped: list[dict[str, str]] = []

    for item in items:
        raw_doi = (item.get("doi") or "").strip()
        doi, _, _ = normalize_doi(raw_doi)
        if doi:
            dup = conn.execute("SELECT id, journal_code FROM publications WHERE LOWER(doi) = ?", (doi.lower(),)).fetchone()
            if dup:
                skipped.append({"doi": doi, "reason": f"Already exists in {dup['journal_code']} (#{dup['id']})"})
                continue
        created = create_publication(conn, item)
        created_ids.append(created["id"])

    return {
        "created_count": len(created_ids),
        "skipped_count": len(skipped),
        "created_ids": created_ids,
        "skipped": skipped,
    }
