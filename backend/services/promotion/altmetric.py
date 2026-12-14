"""Altmetric Details Page API (needs ALTMETRIC_API_KEY): per-paper mentions across X, Facebook, news, blogs, policy,
Reddit, Wikipedia, video and more, plus Mendeley readers and the Altmetric Attention Score.

A 404 means Altmetric has seen no mentions of the paper, which is recorded as a real zero.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

import requests

DETAILS_URL = "https://api.altmetric.com/v1/doi/{doi}"
REQUEST_GAP_SECONDS = 1.0

# Altmetric's "cited_by_*_count" fields -> platform label shown on the dashboard
PLATFORM_FIELDS: dict[str, str] = {
    "cited_by_tweeters_count": "X",
    "cited_by_bluesky_count": "Bluesky",
    "cited_by_fbwalls_count": "Facebook",
    "cited_by_msm_count": "News",
    "cited_by_feeds_count": "Blogs",
    "cited_by_policies_count": "Policy",
    "cited_by_rdts_count": "Reddit",
    "cited_by_wikipedia_count": "Wikipedia",
    "cited_by_videos_count": "Video",
    "cited_by_patents_count": "Patents",
    "cited_by_linkedin_count": "LinkedIn",
    "cited_by_weibo_count": "Weibo",
    "cited_by_qna_count": "Q&A",
    "cited_by_peer_review_sites_count": "Peer review",
    "cited_by_rh_count": "Research highlights",
    "cited_by_gplus_count": "Google+",
    "cited_by_pinners_count": "Pinterest",
}


# Groupings for the Platforms tab
SOCIAL_PLATFORMS = frozenset({"X", "Bluesky", "Facebook", "Reddit", "LinkedIn", "Weibo", "Video", "Q&A", "Google+", "Pinterest"})
NEWS_PLATFORMS = frozenset({"News", "Blogs"})
POLICY_PLATFORMS = frozenset({"Policy"})


class AltmetricAuthError(RuntimeError):
    pass


class AltmetricRateLimited(RuntimeError):
    pass


def parse_details(payload: dict[str, Any]) -> dict[str, Any]:
    counts = {k: int(v) for k, v in payload.items() if k.startswith("cited_by_") and isinstance(v, (int, float))}
    readers = {k: int(v) for k, v in (payload.get("readers") or {}).items() if str(v).isdigit()}
    added_on = payload.get("added_on")
    first_seen = (
        datetime.fromtimestamp(int(added_on), tz=timezone.utc).date().isoformat()
        if isinstance(added_on, (int, float))
        else None
    )
    return {
        "status": "ok",
        "altmetric_id": payload.get("altmetric_id"),
        "score": float(payload["score"]) if isinstance(payload.get("score"), (int, float)) else None,
        "counts": counts,
        "readers": readers,
        "details_url": payload.get("details_url"),
        "first_seen": first_seen,
    }


def fetch_altmetric(doi: str, api_key: str, session: requests.Session) -> dict[str, Any]:
    for attempt in range(3):
        resp = session.get(DETAILS_URL.format(doi=doi), params={"key": api_key}, timeout=30)
        if resp.status_code == 200:
            return parse_details(resp.json())
        if resp.status_code == 404:
            return {"status": "not_found", "counts": {}, "readers": {}, "score": 0.0}
        if resp.status_code in (401, 403):
            raise AltmetricAuthError(f"Altmetric refused the key ({resp.status_code}): check ALTMETRIC_API_KEY in .env")
        if resp.status_code == 429:
            raise AltmetricRateLimited("Altmetric rate limit reached; the rest will be fetched on the next sync")
        if resp.status_code >= 500:
            time.sleep(2.0 * (attempt + 1))
            continue
        resp.raise_for_status()
    return {"status": "error", "counts": {}, "readers": {}, "score": None}
