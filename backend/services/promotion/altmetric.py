"""Altmetric mentions across X, Bluesky, Facebook, news, blogs, policy, Reddit, Wikipedia, video and more, plus
Mendeley readers and the Altmetric Attention Score.

Two ways in:
- Explorer API (ALTMETRIC_API_KEY + ALTMETRIC_API_SECRET): signed requests that return every tracked output of the
  flagship journal and of the 10.59717 sister journals, 100 per page, so a full refresh takes about 25 requests.
- Details Page API (ALTMETRIC_API_KEY only): one request per paper.

A paper Altmetric does not return (Explorer) or answers 404 for (Details Page) has no tracked attention, which is
recorded as a real zero.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import time
from datetime import datetime, timezone
from html import unescape
from typing import Any, Callable

import requests

DETAILS_URL = "https://api.altmetric.com/v1/doi/{doi}"
REQUEST_GAP_SECONDS = 1.0

EXPLORER_URL = "https://www.altmetric.com/explorer/api/research_outputs"
EXPLORER_MENTIONS_URL = "https://www.altmetric.com/explorer/api/research_outputs/mentions"
EXPLORER_PAGE_SIZE = 100
EXPLORER_GAP_SECONDS = 0.5
# Altmetric's journal record for The Innovation; the sister journals all share the 10.59717 DOI prefix
FLAGSHIP_JOURNAL_ID = "6655ab26d714020001ac81a2"
EXPLORER_QUERIES: tuple[dict[str, Any], ...] = (
    {"journal_id": [FLAGSHIP_JOURNAL_ID]},
    {"doi_prefix": "10.59717"},
)

# Altmetric's "cited_by_*_count" fields -> platform label shown on the dashboard
PLATFORM_FIELDS: dict[str, str] = {
    "cited_by_tweeters_count": "X",
    "cited_by_bluesky_count": "Bluesky",
    "cited_by_fbwalls_count": "Facebook",
    "cited_by_msm_count": "News",
    "cited_by_feeds_count": "Blogs",
    "cited_by_policies_count": "Policy",
    "cited_by_guidelines_count": "Guidelines",
    "cited_by_podcasts_count": "Podcasts",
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

# Explorer's mention source names -> the Details Page field names above, so stored data look the same either way
EXPLORER_MENTION_FIELDS: dict[str, str] = {
    "tweet": "cited_by_tweeters_count",
    "bluesky": "cited_by_bluesky_count",
    "fbwall": "cited_by_fbwalls_count",
    "msm": "cited_by_msm_count",
    "blog": "cited_by_feeds_count",
    "policy": "cited_by_policies_count",
    "guideline": "cited_by_guidelines_count",
    "podcast": "cited_by_podcasts_count",
    "rdt": "cited_by_rdts_count",
    "wikipedia": "cited_by_wikipedia_count",
    "video": "cited_by_videos_count",
    "patent": "cited_by_patents_count",
    "linkedin": "cited_by_linkedin_count",
    "weibo": "cited_by_weibo_count",
    "qna": "cited_by_qna_count",
    "peer_review": "cited_by_peer_review_sites_count",
    "rh": "cited_by_rh_count",
    "gplus": "cited_by_gplus_count",
    "pinterest": "cited_by_pinners_count",
}


# Groupings for the Platforms tab
SOCIAL_PLATFORMS = frozenset({"X", "Bluesky", "Facebook", "Reddit", "LinkedIn", "Weibo", "Video", "Q&A", "Google+", "Pinterest"})
NEWS_PLATFORMS = frozenset({"News", "Blogs", "Podcasts"})
POLICY_PLATFORMS = frozenset({"Policy", "Guidelines"})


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
            raise AltmetricAuthError(
                f"Altmetric refused the key ({resp.status_code}). If it is an Altmetric Explorer key, "
                "also add its secret as ALTMETRIC_API_SECRET in .env"
            )
        if resp.status_code == 429:
            raise AltmetricRateLimited("Altmetric rate limit reached; the rest will be fetched on the next sync")
        if resp.status_code >= 500:
            time.sleep(2.0 * (attempt + 1))
            continue
        resp.raise_for_status()
    return {"status": "error", "counts": {}, "readers": {}, "score": None}


# ------------------------------------------------------------------ Explorer API
def explorer_digest(secret: str, filters: dict[str, Any]) -> str:
    """HMAC-SHA1 of the filters, sorted by name and joined with pipes: "doi_prefix|10.59717|scope|all"."""
    parts: list[str] = []
    for name, value in sorted(filters.items()):
        parts.append(name)
        if isinstance(value, (list, tuple)):
            parts.extend(str(v) for v in value)
        else:
            parts.append(str(value))
    return hmac.new(secret.encode(), "|".join(parts).encode(), hashlib.sha1).hexdigest()


def _explorer_params(api_key: str, secret: str, filters: dict[str, Any], page: int) -> dict[str, Any]:
    params: dict[str, Any] = {
        "key": api_key,
        "digest": explorer_digest(secret, filters),
        "page[size]": EXPLORER_PAGE_SIZE,
        "page[number]": page,
    }
    for name, value in filters.items():
        params[f"filter[{name}][]" if isinstance(value, (list, tuple)) else f"filter[{name}]"] = value
    return params


def parse_explorer_output(item: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    attrs = item.get("attributes") or {}
    dois = [str(d).strip().lower() for d in (attrs.get("identifiers") or {}).get("dois") or [] if d]
    counts = {
        EXPLORER_MENTION_FIELDS.get(name, f"cited_by_{name}_count"): int(n)
        for name, n in (attrs.get("mentions") or {}).items()
        if isinstance(n, (int, float)) and n > 0
    }
    readers = {name: int(n) for name, n in (attrs.get("readers") or {}).items() if isinstance(n, (int, float))}
    score = attrs.get("altmetric-score")
    output_id = str(item.get("id") or "")
    return dois, {
        "status": "ok",
        "altmetric_id": int(output_id) if output_id.isdigit() else None,
        "score": float(score) if isinstance(score, (int, float)) else 0.0,
        "counts": counts,
        "readers": readers,
        "details_url": f"https://www.altmetric.com/details/{output_id}" if output_id else None,
        "first_seen": None,
    }


def _explorer_get(session: requests.Session, params: dict[str, Any], *, url: str = EXPLORER_URL) -> dict[str, Any]:
    for attempt in range(3):
        try:
            resp = session.get(url, params=params, timeout=60)
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))
            continue
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code == 429:
            raise AltmetricRateLimited("Altmetric Explorer rate limit reached; try again later")
        if resp.status_code in (400, 401, 403):
            try:
                err = (resp.json().get("errors") or [{}])[0]
                reason = err.get("title") or err.get("code") or ""
            except ValueError:
                reason = ""
            raise AltmetricAuthError(
                f"Altmetric Explorer refused the request ({resp.status_code}{': ' + reason if reason else ''}). "
                "Check ALTMETRIC_API_KEY and ALTMETRIC_API_SECRET in .env"
            )
        if attempt == 2:
            resp.raise_for_status()
        time.sleep(2 * (attempt + 1))
    raise RuntimeError("unreachable")


def fetch_explorer_outputs(
    api_key: str,
    secret: str,
    session: requests.Session | None = None,
    *,
    queries: tuple[dict[str, Any], ...] = EXPLORER_QUERIES,
    on_page: Callable[[int, int], None] | None = None,
) -> dict[str, dict[str, Any]]:
    """Every output Altmetric tracks for the journal family, keyed by lowercase DOI."""
    session = session or requests.Session()
    found: dict[str, dict[str, Any]] = {}
    for query in queries:
        filters = {"scope": "all", **query}
        page, pages = 1, 1
        while page <= pages:
            body = _explorer_get(session, _explorer_params(api_key, secret, filters, page))
            pages = int(((body.get("meta") or {}).get("response") or {}).get("total-pages") or 0)
            for item in body.get("data") or []:
                dois, record = parse_explorer_output(item)
                for doi in dois:
                    found[doi] = record
            if on_page:
                on_page(page, pages)
            page += 1
            if page <= pages:
                time.sleep(EXPLORER_GAP_SECONDS)
    return found


_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _clean_text(raw: str | None, max_len: int = 260) -> str | None:
    if not raw:
        return None
    txt = re.sub(r"\s+", " ", unescape(_HTML_TAG_RE.sub(" ", str(raw)))).strip()
    if not txt:
        return None
    if len(txt) > max_len:
        return txt[: max_len - 1].rstrip() + "…"
    return txt


def mention_category(post_type: str | None) -> str:
    pt = (post_type or "").strip().lower()
    if pt == "msm":
        return "news"
    if pt == "tweet":
        return "x"
    if pt in ("blog", "rdt", "fbwall", "bluesky", "video", "linkedin", "weibo", "podcast", "qna", "pinterest"):
        return "social"
    if pt in ("policy", "guideline", "patent", "wikipedia", "peer_review", "rh"):
        return "policy_patent"
    return "other"


def _normalize_posted_on(raw: str | None) -> str:
    if not raw:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    s = str(raw).strip().replace(" UTC", "").replace("Z", "")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:19], fmt).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
    return s[:19]


def parse_explorer_mention(
    item: dict[str, Any],
    *,
    profiles: dict[str, str] | None = None,
) -> dict[str, Any] | None:
    mention_id = str(item.get("id") or "").strip()
    if not mention_id:
        return None
    attrs = item.get("attributes") or {}
    post_type = str(attrs.get("post-type") or "other").strip().lower()
    url = (attrs.get("url") or "").strip() or None
    ext_id = str(attrs.get("external-id") or "").strip()
    if not url and ext_id.startswith("twitter."):
        tweet_id = ext_id.split(".", 1)[1].strip()
        if tweet_id.isdigit():
            url = f"https://x.com/i/web/status/{tweet_id}"

    rels = item.get("relationships") or {}
    ro_list = rels.get("research-outputs") or []
    altmetric_id: int | None = None
    if isinstance(ro_list, list) and ro_list:
        ro_data = (ro_list[0] or {}).get("data") or {}
        raw_id = ro_data.get("id")
        if raw_id is not None and str(raw_id).isdigit():
            altmetric_id = int(raw_id)

    author_name: str | None = None
    author_data = (rels.get("author") or {}).get("data") or {}
    author_id = str(author_data.get("id") or "")
    if author_id and profiles and author_id in profiles:
        author_name = profiles[author_id]
    elif attrs.get("author") and isinstance(attrs.get("author"), dict):
        author_name = _clean_text(attrs["author"].get("name") or attrs["author"].get("tweeter_id"), max_len=120)

    sentiment: str | None = None
    sa = attrs.get("sentiment-analysis")
    if isinstance(sa, list) and sa and isinstance(sa[0], dict):
        s_val = str(sa[0].get("sentiment") or "").strip()
        if s_val:
            sentiment = s_val

    return {
        "mention_id": mention_id,
        "altmetric_id": altmetric_id,
        "post_type": post_type,
        "category": mention_category(post_type),
        "posted_on": _normalize_posted_on(attrs.get("posted-on")),
        "title": _clean_text(attrs.get("title"), max_len=240),
        "summary": _clean_text(attrs.get("summary") or attrs.get("content"), max_len=280),
        "url": url,
        "author_name": author_name,
        "sentiment": sentiment,
    }


def _extract_profiles(included: list[dict[str, Any]] | None) -> dict[str, str]:
    profiles: dict[str, str] = {}
    for inc in included or []:
        if not isinstance(inc, dict):
            continue
        inc_id = str(inc.get("id") or "")
        attrs = inc.get("attributes") or {}
        name = _clean_text(attrs.get("name") or attrs.get("handle") or attrs.get("display-name"), max_len=120)
        if inc_id and name:
            profiles[inc_id] = name
    return profiles


def fetch_explorer_mentions(
    api_key: str,
    secret: str,
    session: requests.Session | None = None,
    *,
    timeframe: str = "1m",
    max_pages_per_query: int = 15,
    queries: tuple[dict[str, Any], ...] = EXPLORER_QUERIES,
    capped: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Fetch recent timestamped mentions from Altmetric Explorer across Flagship + Sisters.

    A query with more pages than max_pages_per_query is cut short; its filters are appended to
    `capped` (when given) so the caller can say that some mentions were not fetched.
    """
    session = session or requests.Session()
    seen: dict[str, dict[str, Any]] = {}
    for query in queries:
        filters = {"scope": "all", "timeframe": timeframe, **query}
        page = 1
        pages = 1
        while page <= pages and page <= max_pages_per_query:
            body = _explorer_get(
                session,
                _explorer_params(api_key, secret, filters, page),
                url=EXPLORER_MENTIONS_URL,
            )
            pages = int(((body.get("meta") or {}).get("response") or {}).get("total-pages") or 0)
            profiles = _extract_profiles(body.get("included"))
            for item in body.get("data") or []:
                parsed = parse_explorer_mention(item, profiles=profiles)
                if parsed and parsed["mention_id"] not in seen:
                    seen[parsed["mention_id"]] = parsed
            page += 1
            if page <= pages and page <= max_pages_per_query:
                time.sleep(EXPLORER_GAP_SECONDS)
        if pages > max_pages_per_query and capped is not None:
            capped.append(", ".join(f"{k}={v}" for k, v in query.items()))
    return sorted(seen.values(), key=lambda m: m["posted_on"], reverse=True)
