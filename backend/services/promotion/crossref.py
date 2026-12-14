"""Crossref DOI registration dates for the whole journal family.

The registration date (Crossref ``created``) stands in for the online date where OpenAlex only knows the year: that is
nearly every sister-journal paper (10.59717/...), whose OpenAlex publication_date is a 1 January placeholder. For
flagship papers, where OpenAlex has the real date, the two agree to within a week for 97.5% of papers (median 0 days,
checked 2026-12-14).
"""

from __future__ import annotations

from typing import Any

import requests

FLAGSHIP_ISSN = "2666-6758"
SISTER_PREFIX = "10.59717"


def _page_through(sess: requests.Session, url: str, email: str | None, headers: dict[str, str]) -> list[dict[str, Any]]:
    items_out: list[dict[str, Any]] = []
    cursor = "*"
    for _ in range(40):
        params: dict[str, Any] = {"rows": 1000, "cursor": cursor, "select": "DOI,created"}
        if email:
            params["mailto"] = email
        resp = sess.get(url, params=params, headers=headers, timeout=60)
        resp.raise_for_status()
        msg = resp.json().get("message") or {}
        items = msg.get("items") or []
        items_out.extend(items)
        nxt = msg.get("next-cursor")
        if not items or not nxt or nxt == cursor:
            break
        cursor = nxt
    return items_out


def fetch_crossref_dates(email: str | None = None, session: requests.Session | None = None) -> dict[str, str]:
    """DOI -> YYYY-MM-DD the DOI was registered, for the flagship and every sister journal."""
    sess = session or requests.Session()
    headers = {"User-Agent": f"TheInnovationDashboard/1.0 (mailto:{email or 'editorial@the-innovation.org'})"}
    out: dict[str, str] = {}
    for url in (
        f"https://api.crossref.org/journals/{FLAGSHIP_ISSN}/works",
        f"https://api.crossref.org/prefixes/{SISTER_PREFIX}/works",
    ):
        for it in _page_through(sess, url, email, headers):
            doi = (it.get("DOI") or "").lower()
            created = ((it.get("created") or {}).get("date-time") or "")[:10]
            if doi and len(created) == 10:
                out[doi] = created
    return out
