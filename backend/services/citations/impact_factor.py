"""Estimated journal impact factor from OpenAlex CWTS Core yearly citation counts.

Same formula as Clarivate's two-year Journal Impact Factor, filtered to OpenAlex CWTS Core
peer-reviewed journals (``primary_location.source.is_core:true``, excluding preprints/theses):

    estimate for year Y = CWTS Core citations received in Y (to items published in Y-1 and Y-2)
                          / citable items the journal published in Y-1 and Y-2

When ``impact_factor_core_cache`` has not yet been synced for a journal-year, falls back to raw
OpenAlex ``counts_by_year``. Because CWTS Core (~36k-40k journals) is broader than Clarivate's
Web of Science Core Collection (~22k journals), estimates run consistently higher than official JIFs.
Publication year is the issue year, which is how Clarivate assigns items to a JIF window.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from typing import Any

from backend.services.citations.analytics import _detect_reference_years, _safe_json_dict

# Agreed with the editorial team: Reports, specialty review formats, and Guidelines count as citable items.
CITABLE_CATEGORIES: frozenset[str] = frozenset(
    {
        "Article",
        "Review",
        "Report",
        "Express Review",
        "Deep Review",
        "Evidence Review",
        "Methods Review",
        "Roadmap",
        "Guideline",
        "Guideline Snapshot",
    }
)


def _round(value: float | None, digits: int = 2) -> float | None:
    return None if value is None else round(value, digits)


def get_estimated_impact_factors(conn: sqlite3.Connection, journals: tuple[str, ...] = ()) -> dict[str, Any]:
    """Return estimated two-year impact factors per journal and year.

    Only the journal scope applies: the month/year filters would cut a JIF window in half, so they are ignored.
    """
    clauses = ["p.is_planned = 0", "p.issue_year IS NOT NULL"]
    params: list[Any] = []
    if journals:
        marks = ",".join("?" for _ in journals)
        clauses.append(f"(p.journal_code IN ({marks}) OR p.journal_name IN ({marks}))")
        params.extend(journals)
        params.extend(journals)

    rows = conn.execute(
        f"""
        SELECT p.journal_id, p.issue_year, p.category,
               j.name, j.short_code, j.display_order, j.is_flagship, j.launch_year,
               COALESCE(pc.matched, 0) AS matched,
               pc.counts_by_year_json
        FROM publications p
        JOIN journals j ON j.id = p.journal_id
        LEFT JOIN publication_citations pc ON pc.doi = p.doi
        WHERE {' AND '.join(clauses)}
        """,
        params,
    ).fetchall()

    full_year, ytd_year = _detect_reference_years(rows)

    core_cache: dict[tuple[str, int], sqlite3.Row] = {}
    try:
        for cr in conn.execute(
            "SELECT journal_code, year, cites_all, cites_citable, synced_at FROM impact_factor_core_cache"
        ).fetchall():
            core_cache[(str(cr["journal_code"]), int(cr["year"]))] = cr
    except sqlite3.OperationalError:
        core_cache = {}

    used_scopes: set[str] = set()
    used_synced_at: list[str] = []

    by_journal: dict[int, list[sqlite3.Row]] = defaultdict(list)
    for r in rows:
        by_journal[r["journal_id"]].append(r)

    out: list[dict[str, Any]] = []
    for jid, j_rows in by_journal.items():
        meta = j_rows[0]
        first_year = min(r["issue_year"] for r in j_rows)
        by_year: dict[int, list[sqlite3.Row]] = defaultdict(list)
        for r in j_rows:
            by_year[r["issue_year"]].append(r)

        years: list[dict[str, Any]] = []
        # The first estimate needs at least one publication year behind it (Y-1 >= first_year)
        for year in range(first_year + 1, ytd_year + 1):
            items = by_year.get(year - 1, []) + by_year.get(year - 2, [])
            citable = [r for r in items if r["category"] in CITABLE_CATEGORIES]
            if not citable:
                continue
            key = str(year)
            cites_all = 0
            cites_citable = 0
            matched = 0
            for r in items:
                if not r["matched"]:
                    continue
                matched += 1
                c = _safe_json_dict(r["counts_by_year_json"]).get(key, 0)
                cites_all += c
                if r["category"] in CITABLE_CATEGORIES:
                    cites_citable += c

            cached = core_cache.get((str(meta["short_code"]), int(year)))
            if cached is not None:
                cites_all = int(cached["cites_all"])
                cites_citable = int(cached["cites_citable"])
                citation_scope = "cwts_core"
                if cached["synced_at"]:
                    used_synced_at.append(str(cached["synced_at"]))
            else:
                citation_scope = "all_openalex"
            used_scopes.add(citation_scope)

            n_citable = len(citable)
            years.append(
                {
                    "year": year,
                    "est_if": _round(cites_all / n_citable),
                    "est_if_citable_only": _round(cites_citable / n_citable),
                    "citations": cites_all,
                    "citations_to_citable": cites_citable,
                    "citations_to_non_citable": max(0, cites_all - cites_citable),
                    "non_citable_share_pct": _round(
                        (cites_all - cites_citable) / cites_all * 100.0 if cites_all else 0.0, 1
                    ),
                    "citable_items": n_citable,
                    "total_items": len(items),
                    "coverage_pct": _round(matched / len(items) * 100.0 if items else 0.0, 1),
                    # Clarivate publishes a JIF only once both window years have items
                    "window_complete": (year - 2) >= first_year,
                    "is_partial_year": year == ytd_year,
                    "citation_scope": citation_scope,
                }
            )

        latest = next((y for y in years if y["year"] == full_year), None)
        prev = next((y for y in years if y["year"] == full_year - 1), None)
        change_pct = None
        if latest and prev and prev["est_if"] and latest["window_complete"] and prev["window_complete"]:
            change_pct = _round((latest["est_if"] - prev["est_if"]) / prev["est_if"] * 100.0, 1)

        name = meta["name"]
        out.append(
            {
                "journal_id": jid,
                "name": name,
                "short_name": name.replace("The Innovation ", "") if name != "The Innovation" else "The Innovation",
                "short_code": meta["short_code"],
                "is_flagship": bool(meta["is_flagship"]),
                "display_order": meta["display_order"],
                "first_year": first_year,
                "years": years,
                "latest": latest,
                "previous": prev,
                "change_pct": change_pct,
                "current": next((y for y in years if y["year"] == ytd_year), None),
            }
        )

    out.sort(key=lambda j: j["display_order"])
    if used_scopes == {"cwts_core"}:
        overall_scope = "cwts_core"
    elif "cwts_core" in used_scopes:
        overall_scope = "mixed"
    else:
        overall_scope = "all_openalex"

    return {
        "ref_years": {"full_year": full_year, "ytd_year": ytd_year},
        "citable_categories": sorted(CITABLE_CATEGORIES),
        "citation_scope": overall_scope,
        "core_synced_at": max(used_synced_at) if used_synced_at else None,
        "journals": out,
    }
