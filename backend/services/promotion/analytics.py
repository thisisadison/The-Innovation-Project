"""Promotional effectiveness analytics: citation windows, fair comparisons, platform footprint and the score.

Rules that keep the comparisons fair:
- Every window (3m / 6m / 1y) starts at the paper's online publication date, so promoted and unpromoted papers run
  on the same clock (see resolve_online_date: OpenAlex, else Crossref DOI registration, else the issue date).
- A paper counts for a window only once the window has fully passed. Citations are counted up to two weeks ago,
  because OpenAlex is still adding the newest ones.
- A paper's citations are ranked only against papers of the same journal, article group (macro category) and online
  year. Small groups are pooled across journals so new journals are compared with each other, not with the flagship.
- "Promoted" for a window means posted on WeChat before the window ended; papers posted later are left out of that
  window's comparison.
"""

from __future__ import annotations

import json
import math
import sqlite3
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any

from backend.config import get_settings
from backend.services.promotion.altmetric import NEWS_PLATFORMS, PLATFORM_FIELDS, POLICY_PLATFORMS, SOCIAL_PLATFORMS
from backend.services.promotion.repository import get_latest_promo_run, get_promo_data_counts
from backend.services.promotion.sync import data_through_date, is_promo_sync_running
from backend.services.publications.analytics import DashboardFilter, _build_where

WINDOWS: dict[str, int] = {"3m": 91, "6m": 182, "1y": 365}
MIN_COHORT = 8
MIN_GROUP_FOR_COMPARISON = 5
MIN_SCORE_COVERAGE = 0.5  # a paper's parts with data must carry MORE than this share of the connected parts' weight
LAG_BUCKETS: tuple[tuple[str, int, int], ...] = (
    ("le7", -100000, 7),
    ("d8_30", 8, 30),
    ("d31_90", 31, 90),
    ("gt90", 91, 100000),
)
COMPONENTS = ("timeliness", "spread", "attention", "impact")
DEFAULT_WEIGHTS: dict[str, float] = {c: 25.0 for c in COMPONENTS}


# ------------------------------------------------------------------ helpers
def _d(raw: str | None) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None


def _r(v: float | None, n: int = 1) -> float | None:
    return None if v is None else round(v, n)


def midrank_percentiles(values: list[float]) -> list[float]:
    """Percentile of each value within the list, ties sharing the average rank (all-equal -> 50)."""
    n = len(values)
    if n == 0:
        return []
    order = sorted(range(n), key=lambda i: values[i])
    pct = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and values[order[j + 1]] == values[order[i]]:
            j += 1
        # values below = i, ties = j - i + 1
        p = (i + (j - i + 1) / 2.0) / n * 100.0
        for k in range(i, j + 1):
            pct[order[k]] = p
        i = j + 1
    return pct


def cohort_percentiles(items: list[tuple[Any, float, tuple, tuple]]) -> dict[Any, float]:
    """items: (id, value, full_key, fallback_key). Rank within full_key; pool small groups by fallback_key."""
    groups: dict[tuple, list[tuple[Any, float, tuple]]] = defaultdict(list)
    for pid, val, full_key, fb_key in items:
        groups[full_key].append((pid, val, fb_key))
    out: dict[Any, float] = {}
    pooled: dict[tuple, list[tuple[Any, float]]] = defaultdict(list)
    for members in groups.values():
        if len(members) >= MIN_COHORT:
            for (pid, _, _), p in zip(members, midrank_percentiles([m[1] for m in members])):
                out[pid] = p
        else:
            for pid, val, fb in members:
                pooled[fb].append((pid, val))
    for members in pooled.values():
        if len(members) >= MIN_COHORT:
            for (pid, _), p in zip(members, midrank_percentiles([m[1] for m in members])):
                out[pid] = p
    return out


def _compare(a: list[float], b: list[float]) -> dict[str, Any]:
    """Mean percentile difference A - B with a normal-approximation 95% interval."""
    res: dict[str, Any] = {
        "promoted_n": len(a),
        "not_promoted_n": len(b),
        "promoted_mean_pct": _r(statistics.fmean(a)) if a else None,
        "not_promoted_mean_pct": _r(statistics.fmean(b)) if b else None,
        "diff_pts": None,
        "ci_low": None,
        "ci_high": None,
        "enough_data": len(a) >= MIN_GROUP_FOR_COMPARISON and len(b) >= MIN_GROUP_FOR_COMPARISON,
    }
    if a and b:
        diff = statistics.fmean(a) - statistics.fmean(b)
        res["diff_pts"] = _r(diff)
        if len(a) >= 2 and len(b) >= 2:
            se = math.sqrt(statistics.variance(a) / len(a) + statistics.variance(b) / len(b))
            res["ci_low"] = _r(diff - 1.96 * se)
            res["ci_high"] = _r(diff + 1.96 * se)
    return res


@dataclass
class Paper:
    id: int
    doi: str
    title: str
    chinese_title: str | None
    doi_url: str | None
    journal_code: str
    journal_name: str
    display_order: int
    category: str
    macro: str
    wechat_status: str
    wechat_date: date | None
    online_date: date | None
    online_source: str
    citing_synced: bool
    lag_days: int | None = None
    cites: dict[str, int] = field(default_factory=dict)
    cite_pct: dict[str, float] = field(default_factory=dict)

    @property
    def full_key(self) -> tuple:
        return (self.journal_code, self.macro, self.online_date.year if self.online_date else None)

    @property
    def fb_key(self) -> tuple:
        return (self.macro, self.online_date.year if self.online_date else None)


def resolve_online_date(openalex: date | None, crossref: date | None, issue: date | None) -> tuple[date | None, str]:
    """Pick the best online date and say where it came from.

    OpenAlex gives 1 January when it only knows the year (nearly all sister-journal papers), so a 1 January date
    gives way to the Crossref DOI registration date, which matches OpenAlex's real dates for the flagship.
    """
    if openalex and (openalex.month, openalex.day) != (1, 1):
        return openalex, "openalex"
    if crossref:
        return crossref, "crossref"
    if issue:
        return issue, "issue"
    return openalex, ("openalex" if openalex else "none")


def _load_papers(conn: sqlite3.Connection, f: DashboardFilter) -> list[Paper]:
    flt = DashboardFilter(
        year_from=f.year_from,
        year_to=f.year_to,
        month_from=f.month_from,
        month_to=f.month_to,
        journals=f.journals,
        macro_category=f.macro_category,
        include_planned=False,
    )
    where_sql, params = _build_where(flt, "p")
    extra = "p.doi IS NOT NULL AND p.doi != ''"
    where_sql = f"{where_sql} AND {extra}" if where_sql else f"WHERE {extra}"
    rows = conn.execute(
        f"""
        SELECT p.id, LOWER(p.doi) AS doi, p.title, p.chinese_title, p.doi_url, p.journal_code, p.journal_name,
               j.display_order, p.category, p.macro_category, p.wechat_status, p.wechat_date, p.issue_date,
               d.online_date, d.citing_synced_at, c.created_date AS crossref_date
        FROM publications p
        JOIN journals j ON j.id = p.journal_id
        LEFT JOIN promo_paper_dates d ON d.doi = LOWER(p.doi)
        LEFT JOIN promo_crossref_dates c ON c.doi = LOWER(p.doi)
        {where_sql}
        """,
        params,
    ).fetchall()
    out: list[Paper] = []
    for r in rows:
        online, src = resolve_online_date(_d(r["online_date"]), _d(r["crossref_date"]), _d(r["issue_date"]))
        wc_date = _d(r["wechat_date"])
        p = Paper(
            id=r["id"],
            doi=r["doi"],
            title=r["title"],
            chinese_title=r["chinese_title"],
            doi_url=r["doi_url"],
            journal_code=r["journal_code"],
            journal_name=r["journal_name"],
            display_order=r["display_order"],
            category=r["category"],
            macro=r["macro_category"],
            wechat_status=r["wechat_status"],
            wechat_date=wc_date,
            online_date=online,
            online_source=src,
            citing_synced=r["citing_synced_at"] is not None,
        )
        if p.wechat_status == "promoted" and wc_date and online:
            p.lag_days = (wc_date - online).days
        out.append(p)
    return out


def _load_citing_dates(conn: sqlite3.Connection, dois: set[str]) -> dict[str, list[date]]:
    out: dict[str, list[date]] = defaultdict(list)
    for r in conn.execute("SELECT cited_doi, citing_date FROM promo_citing_works WHERE citing_date IS NOT NULL"):
        if r[0] in dois:
            d = _d(r[1])
            if d:
                out[r[0]].append(d)
    return out


def _window_status(p: Paper, window_days: int) -> str:
    if p.wechat_status == "not_promoted":
        return "not_promoted"
    if p.wechat_status == "promoted" and p.wechat_date and p.online_date:
        return "promoted" if (p.wechat_date - p.online_date).days <= window_days else "promoted_later"
    return "other"  # pending, or promoted without a usable date


def _compute_windows(papers: list[Paper], citing: dict[str, list[date]], through: date) -> dict[str, list[Paper]]:
    """Fill cites/cite_pct per window; return the eligible papers per window."""
    eligible: dict[str, list[Paper]] = {}
    for wk, wd in WINDOWS.items():
        el = [p for p in papers if p.online_date and p.citing_synced and (p.online_date.toordinal() + wd) <= through.toordinal()]
        for p in el:
            end = p.online_date.toordinal() + wd
            p.cites[wk] = sum(1 for d in citing.get(p.doi, []) if d.toordinal() <= end)
        pct = cohort_percentiles([(p.id, float(p.cites[wk]), p.full_key, p.fb_key) for p in el])
        for p in el:
            if p.id in pct:
                p.cite_pct[wk] = pct[p.id]
        eligible[wk] = el
    return eligible


# ------------------------------------------------------------------ platforms
def _empty_platform() -> dict[str, Any]:
    return {"platforms": {}, "checked": False, "altmetric_score": None, "altmetric_url": None, "mendeley": 0}


def _load_platforms(conn: sqlite3.Connection) -> tuple[dict[str, dict[str, Any]], dict[str, bool]]:
    """Per-DOI platform footprint from Altmetric, the one source for everything beyond WeChat.

    "checked" means Altmetric answered for the paper (found, or not found = no mentions); papers it has not been
    asked about yet stay unchecked, so they count as unknown rather than as zero.
    """
    per: dict[str, dict[str, Any]] = defaultdict(_empty_platform)
    for r in conn.execute("SELECT doi, status, score, counts_json, readers_json, details_url FROM promo_altmetric"):
        if r["status"] not in ("ok", "not_found"):
            continue
        x = per[r["doi"]]
        x["checked"] = True
        x["altmetric_score"] = float(r["score"] or 0.0)
        x["altmetric_url"] = r["details_url"]
        try:
            counts = json.loads(r["counts_json"] or "{}")
            readers = json.loads(r["readers_json"] or "{}")
        except json.JSONDecodeError:
            counts, readers = {}, {}
        x["mendeley"] = int(readers.get("mendeley") or 0)
        for fld, label in PLATFORM_FIELDS.items():
            n = int(counts.get(fld) or 0)
            if n > 0:
                x["platforms"][label] = n
    return per, {"altmetric": bool(per)}


# ------------------------------------------------------------------ status
def get_promotion_status(conn: sqlite3.Connection) -> dict[str, Any]:
    settings = get_settings()
    latest = get_latest_promo_run(conn)
    running = is_promo_sync_running()
    if latest and latest["status"] == "running" and not running:
        latest = {**latest, "status": "interrupted"}
    return {
        "is_running": running,
        "latest_run": latest,
        "counts": get_promo_data_counts(conn),
        "configured": {
            "openalex": True,
            "crossref": True,
            "altmetric": bool(settings.altmetric_api_key),
        },
        "data_through": data_through_date().isoformat(),
    }


# ------------------------------------------------------------------ effectiveness
def get_effectiveness(
    conn: sqlite3.Connection, f: DashboardFilter, *, window: str = "6m", today: date | None = None
) -> dict[str, Any]:
    window = window if window in WINDOWS else "6m"
    wd = WINDOWS[window]
    through = data_through_date(today)
    papers = _load_papers(conn, f)
    citing = _load_citing_dates(conn, {p.doi for p in papers})
    eligible = _compute_windows(papers, citing, through)[window]

    promoted = [p for p in eligible if _window_status(p, wd) == "promoted" and window in p.cite_pct]
    not_promoted = [p for p in eligible if _window_status(p, wd) == "not_promoted" and window in p.cite_pct]
    later = [p for p in eligible if _window_status(p, wd) == "promoted_later"]

    def cites_summary(group: list[Paper]) -> dict[str, Any]:
        vals = [p.cites[window] for p in group]
        return {
            "median_cites": _r(statistics.median(vals)) if vals else None,
            "mean_cites": _r(statistics.fmean(vals), 2) if vals else None,
        }

    overall = _compare([p.cite_pct[window] for p in promoted], [p.cite_pct[window] for p in not_promoted])
    overall["promoted_cites"] = cites_summary(promoted)
    overall["not_promoted_cites"] = cites_summary(not_promoted)

    def grouped(key_fn) -> list[dict[str, Any]]:
        a: dict[Any, list[Paper]] = defaultdict(list)
        b: dict[Any, list[Paper]] = defaultdict(list)
        for p in promoted:
            a[key_fn(p)].append(p)
        for p in not_promoted:
            b[key_fn(p)].append(p)
        rows = []
        for k in set(a) | set(b):
            row = _compare([p.cite_pct[window] for p in a[k]], [p.cite_pct[window] for p in b[k]])
            row["key"] = k
            rows.append(row)
        return rows

    journal_meta = {p.journal_code: (p.journal_name, p.display_order) for p in papers}
    by_journal = sorted(grouped(lambda p: p.journal_code), key=lambda r: journal_meta.get(r["key"], ("", 99))[1])
    for row in by_journal:
        row["journal_code"] = row.pop("key")
        row["journal_name"] = journal_meta.get(row["journal_code"], ("", 0))[0]
    by_macro = sorted(grouped(lambda p: p.macro), key=lambda r: -(r["promoted_n"] + r["not_promoted_n"]))
    for row in by_macro:
        row["macro_category"] = row.pop("key")
    by_year = sorted(grouped(lambda p: p.online_date.year), key=lambda r: r["key"])
    for row in by_year:
        row["year"] = row.pop("key")

    timing = []
    for key, lo, hi in LAG_BUCKETS:
        grp = [p for p in promoted if p.lag_days is not None and lo <= p.lag_days <= hi]
        vals = [p.cite_pct[window] for p in grp]
        timing.append(
            {
                "bucket": key,
                "n": len(grp),
                "mean_pct": _r(statistics.fmean(vals)) if vals else None,
                "median_cites": _r(statistics.median([p.cites[window] for p in grp])) if grp else None,
            }
        )

    return {
        "window": window,
        "window_days": wd,
        "data_through": through.isoformat(),
        "coverage": {
            "papers": len(papers),
            "with_openalex_online_date": sum(1 for p in papers if p.online_source == "openalex"),
            "online_date_sources": dict(Counter(p.online_source for p in papers)),
            "with_citing_dates": sum(1 for p in papers if p.citing_synced),
            "eligible": len(eligible),
            "promoted_in_window": len(promoted),
            "promoted_later": len(later),
            "not_promoted": len(not_promoted),
            "ranked": sum(1 for p in eligible if window in p.cite_pct),
        },
        "overall": overall,
        "by_journal": by_journal,
        "by_macro": by_macro,
        "by_year": by_year,
        "timing": timing,
    }


# ------------------------------------------------------------------ score
def _normalize_weights(weights: dict[str, float] | None) -> dict[str, float]:
    w = {c: max(0.0, float((weights or {}).get(c, DEFAULT_WEIGHTS[c]))) for c in COMPONENTS}
    if sum(w.values()) <= 0:
        w = dict(DEFAULT_WEIGHTS)
    return w


def _score_rows(
    conn: sqlite3.Connection, f: DashboardFilter, weights: dict[str, float] | None, today: date | None
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    w = _normalize_weights(weights)
    through = data_through_date(today)
    papers = _load_papers(conn, f)
    citing = _load_citing_dates(conn, {p.doi for p in papers})
    _compute_windows(papers, citing, through)
    platforms, active = _load_platforms(conn)
    spread_available = attention_available = active["altmetric"]
    connected = {"timeliness": True, "spread": spread_available, "attention": attention_available, "impact": True}
    connected_weight = sum(w[c] for c in COMPONENTS if connected[c])
    connected_parts = sum(1 for c in COMPONENTS if connected[c] and w[c] > 0)

    promoted = [p for p in papers if p.wechat_status == "promoted" and p.lag_days is not None]
    plat = {p.doi: platforms.get(p.doi) or _empty_platform() for p in promoted}

    def n_platforms(p: Paper) -> int:
        return len(plat[p.doi]["platforms"])

    def mentions(p: Paper) -> int:
        return sum(plat[p.doi]["platforms"].values())

    timeliness_pct = cohort_percentiles([(p.id, float(max(0, p.lag_days)), p.full_key, p.fb_key) for p in promoted])
    checked = [p for p in promoted if plat[p.doi]["checked"]]
    spread_raw = {p.id: float(n_platforms(p) * 1000 + min(mentions(p), 999)) for p in checked}
    spread_pct = cohort_percentiles([(p.id, spread_raw[p.id], p.full_key, p.fb_key) for p in checked])
    attention_raw = {p.id: float(plat[p.doi]["altmetric_score"] or 0.0) for p in checked}
    attention_pct = cohort_percentiles([(p.id, attention_raw[p.id], p.full_key, p.fb_key) for p in checked])

    rows: list[dict[str, Any]] = []
    for p in promoted:
        comps: dict[str, float | None] = {
            # Sooner is better, so the percentile is flipped
            "timeliness": _r(100.0 - timeliness_pct[p.id]) if p.id in timeliness_pct else None,
            "spread": None,
            "attention": None,
            "impact": None,
        }
        if p.id in spread_raw:
            comps["spread"] = 0.0 if spread_raw[p.id] == 0 else _r(spread_pct.get(p.id))
        if p.id in attention_raw:
            comps["attention"] = 0.0 if attention_raw[p.id] == 0 else _r(attention_pct.get(p.id))
        impact_window = next((wk for wk in ("1y", "6m", "3m") if wk in p.cite_pct), None)
        if impact_window:
            comps["impact"] = _r(p.cite_pct[impact_window])
        used = {c: v for c, v in comps.items() if v is not None and w[c] > 0}
        wsum = sum(w[c] for c in used)
        # Missing parts hand their weight to the rest, but only up to a point: a paper is scored once the parts it
        # has carry more than half of the weight of the parts whose source is connected (never timeliness alone,
        # with equal weights). Spread and attention count only once Altmetric or Bluesky is connected.
        # A paper Altmetric has not checked yet is judged on the parts it can have (timeliness, impact)
        paper_weight = connected_weight if plat[p.doi]["checked"] else w["timeliness"] + w["impact"]
        covered = wsum / paper_weight if paper_weight else 0.0
        score = _r(sum(w[c] * v for c, v in used.items()) / wsum) if wsum and covered > MIN_SCORE_COVERAGE else None
        x = plat[p.doi]
        rows.append(
            {
                "id": p.id,
                "doi": p.doi,
                "doi_url": p.doi_url,
                "title": p.title,
                "chinese_title": p.chinese_title,
                "journal_code": p.journal_code,
                "journal_name": p.journal_name,
                "category": p.category,
                "macro_category": p.macro,
                "online_date": p.online_date.isoformat() if p.online_date else None,
                "online_date_source": p.online_source,
                "wechat_date": p.wechat_date.isoformat() if p.wechat_date else None,
                "lag_days": p.lag_days,
                "score": score,
                "score_partial": score is not None and len(used) < connected_parts,
                "components": comps,
                "impact_window": impact_window,
                "cites": dict(p.cites),
                "platforms": dict(sorted(x["platforms"].items(), key=lambda kv: -kv[1])),
                "platform_count": len(x["platforms"]),
                "altmetric_score": x["altmetric_score"],
                "altmetric_url": x["altmetric_url"],
                "altmetric_checked": x["checked"],
                "mendeley": x["mendeley"],
            }
        )
    meta = {
        "weights": w,
        "available": {
            "timeliness": True,
            "spread": spread_available,
            "attention": attention_available,
            "impact": True,
        },
        "attention_source": "altmetric" if active["altmetric"] else None,
        "sources_active": active,
        "data_through": through.isoformat(),
    }
    return rows, meta


SORT_KEYS = {"score", "timeliness", "spread", "attention", "impact", "lag_days", "wechat_date", "altmetric_score"}


def get_score_table(
    conn: sqlite3.Connection,
    f: DashboardFilter,
    *,
    weights: dict[str, float] | None = None,
    sort: str = "score",
    direction: str = "desc",
    q: str | None = None,
    page: int = 1,
    page_size: int = 20,
    today: date | None = None,
) -> dict[str, Any]:
    rows, meta = _score_rows(conn, f, weights, today)

    scored = [r for r in rows if r["score"] is not None]
    hist = [0] * 10
    for r in scored:
        hist[min(9, int(r["score"] // 10))] += 1
    by_journal: dict[str, list[float]] = defaultdict(list)
    names: dict[str, str] = {}
    by_month: dict[str, list[float]] = defaultdict(list)
    for r in scored:
        by_journal[r["journal_code"]].append(r["score"])
        names[r["journal_code"]] = r["journal_name"]
        if r["wechat_date"]:
            by_month[r["wechat_date"][:7]].append(r["score"])
    summary = {
        "promoted_papers": len(rows),
        "scored_papers": len(scored),
        "mean_score": _r(statistics.fmean([r["score"] for r in scored])) if scored else None,
        "median_score": _r(statistics.median([r["score"] for r in scored])) if scored else None,
        "histogram": hist,
        "by_journal": sorted(
            (
                {"journal_code": k, "journal_name": names[k], "n": len(v), "mean_score": _r(statistics.fmean(v))}
                for k, v in by_journal.items()
            ),
            key=lambda x: -(x["mean_score"] or 0),
        ),
        "by_month": [
            {"month": k, "n": len(v), "mean_score": _r(statistics.fmean(v))} for k, v in sorted(by_month.items())
        ],
        "component_means": {
            c: _r(statistics.fmean(vals)) if (vals := [r["components"][c] for r in rows if r["components"][c] is not None]) else None
            for c in COMPONENTS
        },
    }

    if q:
        needle = q.strip().lower()
        rows = [
            r for r in rows
            if needle in (r["title"] or "").lower() or needle in r["doi"] or needle in (r["chinese_title"] or "").lower()
        ]
    sort = sort if sort in SORT_KEYS else "score"

    def sort_val(r: dict[str, Any]) -> Any:
        if sort in COMPONENTS:
            return r["components"][sort]
        return r.get(sort)

    present = [r for r in rows if sort_val(r) is not None]
    missing = [r for r in rows if sort_val(r) is None]
    present.sort(key=sort_val, reverse=direction != "asc")
    rows = present + missing
    total = len(rows)
    start = (page - 1) * page_size
    return {
        **meta,
        "summary": summary,
        "total": total,
        "page": page,
        "page_size": page_size,
        "rows": rows[start : start + page_size],
    }


# ------------------------------------------------------------------ platforms tab
def get_platforms(conn: sqlite3.Connection, f: DashboardFilter, *, today: date | None = None) -> dict[str, Any]:
    """Where papers were shared beyond WeChat, from Altmetric. Only papers Altmetric has checked are counted."""
    papers = _load_papers(conn, f)
    platforms, active = _load_platforms(conn)
    per = {p.doi: platforms.get(p.doi) or _empty_platform() for p in papers}
    checked = [p for p in papers if per[p.doi]["checked"]]
    mentioned = [p for p in checked if per[p.doi]["platforms"]]

    def total(labels: frozenset[str]) -> int:
        return sum(n for p in checked for k, n in per[p.doi]["platforms"].items() if k in labels)

    reach: dict[str, dict[str, int]] = defaultdict(lambda: {"papers": 0, "mentions": 0})
    promoted_n = sum(1 for p in papers if p.wechat_status == "promoted")
    reach["WeChat"] = {"papers": promoted_n, "mentions": promoted_n}
    for p in checked:
        for label, n in per[p.doi]["platforms"].items():
            reach[label]["papers"] += 1
            reach[label]["mentions"] += n
    platform_reach = sorted(({"platform": k, **v} for k, v in reach.items()), key=lambda r: (-r["papers"], r["platform"]))

    # Attention ranked within journal / article group / online year, like citations on the Effectiveness tab
    attention_pct = cohort_percentiles(
        [(p.id, float(per[p.doi]["altmetric_score"] or 0.0), p.full_key, p.fb_key) for p in checked]
    )

    def group_stats(group: list[Paper]) -> dict[str, Any]:
        if not group:
            return {"n": 0, "with_other_platform_pct": None, "mean_platforms": None, "mean_attention": None,
                    "median_attention": None, "attention_rank": None}
        att = [float(per[p.doi]["altmetric_score"] or 0.0) for p in group]
        ranks = [attention_pct[p.id] for p in group if p.id in attention_pct]
        return {
            "n": len(group),
            "with_other_platform_pct": _r(sum(1 for p in group if per[p.doi]["platforms"]) / len(group) * 100.0),
            "mean_platforms": _r(statistics.fmean(len(per[p.doi]["platforms"]) for p in group), 2),
            "mean_attention": _r(statistics.fmean(att), 1),
            "median_attention": _r(statistics.median(att), 1),
            "attention_rank": _r(statistics.fmean(ranks)) if ranks else None,
        }

    promoted = [p for p in checked if p.wechat_status == "promoted"]
    not_promoted = [p for p in checked if p.wechat_status == "not_promoted"]
    attention_compare = _compare(
        [attention_pct[p.id] for p in promoted if p.id in attention_pct],
        [attention_pct[p.id] for p in not_promoted if p.id in attention_pct],
    )

    by_year: dict[int, dict[str, list[Paper]]] = defaultdict(lambda: {"promoted": [], "not_promoted": []})
    for p in promoted + not_promoted:
        if p.online_date:
            by_year[p.online_date.year][p.wechat_status].append(p)

    def share(group: list[Paper]) -> float | None:
        return _r(sum(1 for p in group if per[p.doi]["platforms"]) / len(group) * 100.0) if group else None

    top = sorted(
        mentioned,
        key=lambda p: (
            per[p.doi]["altmetric_score"] or 0.0,
            len(per[p.doi]["platforms"]),
            sum(per[p.doi]["platforms"].values()),
        ),
        reverse=True,
    )[:15]

    return {
        "sources_active": active,
        "attention_source": "altmetric" if active["altmetric"] else None,
        "kpis": {
            "papers": len(papers),
            "promoted_wechat": promoted_n,
            "altmetric_checked": len(checked),
            "with_other_platform": len(mentioned),
            "with_other_platform_pct": _r(len(mentioned) / len(checked) * 100.0) if checked else None,
            "mean_platforms": _r(statistics.fmean(len(per[p.doi]["platforms"]) for p in checked), 2) if checked else None,
            "altmetric_median_score": _r(statistics.median(per[p.doi]["altmetric_score"] or 0.0 for p in mentioned), 1)
            if mentioned
            else None,
            "altmetric_top_score": _r(max(per[p.doi]["altmetric_score"] or 0.0 for p in mentioned), 1) if mentioned else None,
            "social_mentions": total(SOCIAL_PLATFORMS),
            "x_mentions": total(frozenset({"X"})),
            "news_mentions": total(NEWS_PLATFORMS),
            "policy_mentions": total(POLICY_PLATFORMS),
            "mendeley_readers": sum(per[p.doi]["mendeley"] for p in checked),
        },
        "platform_reach": platform_reach,
        "promoted_vs_not": {"promoted": group_stats(promoted), "not_promoted": group_stats(not_promoted)},
        "attention_compare": attention_compare,
        "by_year": [
            {
                "year": y,
                "promoted_n": len(g["promoted"]),
                "promoted_pct": share(g["promoted"]),
                "not_promoted_n": len(g["not_promoted"]),
                "not_promoted_pct": share(g["not_promoted"]),
            }
            for y, g in sorted(by_year.items())
        ],
        "top_papers": [
            {
                "doi": p.doi,
                "doi_url": p.doi_url,
                "title": p.title,
                "chinese_title": p.chinese_title,
                "journal_code": p.journal_code,
                "category": p.category,
                "online_date": p.online_date.isoformat() if p.online_date else None,
                "wechat_status": p.wechat_status,
                "platforms": dict(sorted(per[p.doi]["platforms"].items(), key=lambda kv: -kv[1])),
                "altmetric_score": per[p.doi]["altmetric_score"],
                "altmetric_url": per[p.doi]["altmetric_url"],
                "mendeley": per[p.doi]["mendeley"],
            }
            for p in top
        ],
    }


def utc_today() -> date:
    return datetime.now(timezone.utc).date()
