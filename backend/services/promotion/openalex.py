"""OpenAlex: each paper's online date, and every citing work with its publication date.

OpenAlex bills per request (the project key's free allowance is about 10,000 a day, shared with the citation and
CNS syncs). Citing works are therefore fetched in batches of papers (one `cites:` filter OR-ing up to 50 papers,
200 citing works per page), which needs roughly one request per 200 citations instead of one per paper. A run stops
early, and resumes next time, if the day's remaining allowance drops below ``BUDGET_FLOOR``.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

import requests

OPENALEX_WORKS_URL = "https://api.openalex.org/works"
DOI_BATCH = 50
CITES_BATCH_MAX_PAPERS = 50
CITES_BATCH_MAX_CITATIONS = 2000
MAX_PAGES_PER_BATCH = 60
BUDGET_FLOOR = 2500  # leave this many requests for the daily citation and CNS syncs
REFRESH_LOOKBACK_DAYS = 120  # re-scan this far back on refresh: OpenAlex adds citing works weeks after they appear


class BudgetExhausted(RuntimeError):
    pass


@dataclass
class OpenAlexClient:
    api_key: str | None
    email: str | None
    session: requests.Session = field(default_factory=requests.Session)
    requests_made: int = 0
    remaining: int | None = None

    def get(self, params: dict[str, Any]) -> dict[str, Any]:
        if self.remaining is not None and self.remaining < BUDGET_FLOOR:
            raise BudgetExhausted(f"OpenAlex daily allowance low ({self.remaining} requests left)")
        q = dict(params)
        if self.api_key:
            q["api_key"] = self.api_key
        if self.email:
            q["mailto"] = self.email
        headers = {"User-Agent": f"TheInnovationDashboard/1.0 (mailto:{self.email or 'editorial@the-innovation.org'})"}
        last_exc: Exception | None = None
        for attempt in range(4):
            try:
                resp = self.session.get(OPENALEX_WORKS_URL, params=q, headers=headers, timeout=40)
                self.requests_made += 1
                rem = resp.headers.get("x-ratelimit-remaining")
                if rem is not None and rem.lstrip("-").isdigit():
                    self.remaining = int(rem)
                if resp.status_code == 200:
                    return resp.json()
                if resp.status_code == 429 and self.remaining is not None and self.remaining <= 0:
                    raise BudgetExhausted("OpenAlex daily allowance used up")
                if resp.status_code in (429, 500, 502, 503, 504):
                    time.sleep(1.5 * (attempt + 1))
                    continue
                resp.raise_for_status()
            except BudgetExhausted:
                raise
            except Exception as exc:  # network hiccups: retry
                last_exc = exc
                time.sleep(1.0 * (attempt + 1))
        if last_exc:
            raise last_exc
        raise RuntimeError("OpenAlex request failed")


def fetch_online_dates(client: OpenAlexClient, dois: list[str]) -> dict[str, dict[str, Any]]:
    """DOI -> {openalex_id, online_date, cited_by_count}."""
    out: dict[str, dict[str, Any]] = {}
    for i in range(0, len(dois), DOI_BATCH):
        chunk = dois[i : i + DOI_BATCH]
        payload = client.get(
            {
                "filter": "doi:" + "|".join(f"https://doi.org/{d}" for d in chunk),
                "per-page": len(chunk),
                "select": "id,doi,publication_date,cited_by_count",
            }
        )
        for w in payload.get("results") or []:
            doi = (w.get("doi") or "").lower().replace("https://doi.org/", "")
            if not doi:
                continue
            out[doi] = {
                "openalex_id": w.get("id"),
                "online_date": w.get("publication_date"),
                "cited_by_count": int(w.get("cited_by_count") or 0),
            }
    return out


def plan_citing_batches(papers: list[tuple[str, str, int]]) -> list[list[tuple[str, str, int]]]:
    """Group (doi, short_openalex_id, expected_citations) so each batch stays within the paging limits."""
    batches: list[list[tuple[str, str, int]]] = []
    cur: list[tuple[str, str, int]] = []
    cur_cites = 0
    for p in sorted(papers, key=lambda x: x[2]):
        if cur and (len(cur) >= CITES_BATCH_MAX_PAPERS or cur_cites + p[2] > CITES_BATCH_MAX_CITATIONS):
            batches.append(cur)
            cur, cur_cites = [], 0
        cur.append(p)
        cur_cites += p[2]
    if cur:
        batches.append(cur)
    return batches


def fetch_citing_batch(
    client: OpenAlexClient,
    batch: list[tuple[str, str, int]],
    *,
    from_date: str | None = None,
) -> dict[str, list[tuple[str, str | None]]]:
    """For one batch of papers, return DOI -> [(citing work id, citing publication date)]."""
    by_full_id = {f"https://openalex.org/{sid}": doi for doi, sid, _ in batch}
    out: dict[str, list[tuple[str, str | None]]] = {doi: [] for doi, _, _ in batch}
    flt = "cites:" + "|".join(sid for _, sid, _ in batch)
    if from_date:
        flt += f",from_publication_date:{from_date}"
    cursor = "*"
    for _ in range(MAX_PAGES_PER_BATCH):
        payload = client.get(
            {"filter": flt, "select": "id,publication_date,referenced_works", "per-page": 200, "cursor": cursor}
        )
        results = payload.get("results") or []
        for w in results:
            wid = (w.get("id") or "").replace("https://openalex.org/", "")
            for ref in w.get("referenced_works") or []:
                doi = by_full_id.get(ref)
                if doi:
                    out[doi].append((wid, w.get("publication_date")))
        nxt = (payload.get("meta") or {}).get("next_cursor")
        if not results or not nxt or nxt == cursor:
            break
        cursor = str(nxt)
    return out


def refresh_from_date(last_synced: str | None, today: date | None = None) -> str | None:
    """Full fetch for never-synced papers; otherwise only citing works from the lookback window onward."""
    if not last_synced:
        return None
    try:
        last = date.fromisoformat(last_synced[:10])
    except ValueError:
        return None
    return (last - timedelta(days=REFRESH_LOOKBACK_DAYS)).isoformat()


ProgressFn = Callable[[int, int, str], None]
