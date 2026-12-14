"""Bibliographic lookup clients (CrossRef, OpenAlex, Semantic Scholar, doi.org) with a SQLite cache.

Each client turns an API response into the same small ``Work`` record. Only reference metadata (DOIs, titles,
reference strings) is ever sent, never manuscript text. Requests carry a contact address when one is configured
(CrossRef and OpenAlex "polite pool"), are rate-limited per source, and are cached in ``aid_lookup_cache``:
found records for 90 days, "not found" answers for 14. Network errors are not cached, so the next run tries again.

The HTTP call is injectable (``http_get``) so tests replay recorded responses and never touch the network.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
import time
import urllib.parse
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from backend.services.ai_detection.citations.extract import ascii_fold

log = logging.getLogger(__name__)

USER_AGENT = "InnovationAIDetection/0.1 (editorial reference checks)"
FOUND_TTL = timedelta(days=90)
MISSING_TTL = timedelta(days=14)

# (status_code, parsed_json_or_None). Raise LookupFailed for network errors.
HttpGet = Callable[[str, dict[str, Any], dict[str, str], float], tuple[int, Any]]


class LookupFailed(Exception):
    """The source could not be reached or refused the request (not the same as 'not found')."""

    def __init__(self, message: str, *, transient: bool = True, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.transient = transient
        self.retry_after = retry_after


@dataclass
class Work:
    source: str
    doi: str | None = None
    title: str | None = None
    container: str | None = None
    authors: list[str] = field(default_factory=list)  # family names, ASCII-folded
    year: int | None = None
    type: str | None = None
    url: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Work":
        return cls(**{k: d.get(k) for k in cls.__dataclass_fields__ if k in d})


def requests_get(url: str, params: dict[str, Any], headers: dict[str, str], timeout: float) -> tuple[int, Any]:
    import requests

    try:
        r = requests.get(url, params=params, headers=headers, timeout=timeout)
    except requests.RequestException as exc:
        raise LookupFailed(f"{type(exc).__name__}") from exc
    if r.status_code == 429 or r.status_code >= 500:
        try:
            retry_after = float(r.headers.get("Retry-After", ""))
        except ValueError:
            retry_after = None
        raise LookupFailed(f"HTTP {r.status_code}", retry_after=retry_after)
    try:
        body = r.json() if r.content else None
    except ValueError:
        body = None
    return r.status_code, body


class RateLimiter:
    def __init__(self, min_interval: float) -> None:
        self.min_interval = min_interval
        self._lock = threading.Lock()
        self._next = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            delay = self._next - now
            self._next = max(now, self._next) + self.min_interval
        if delay > 0:
            time.sleep(delay)


class LookupCache:
    """``aid_lookup_cache`` when a database path is given, otherwise an in-process dict."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = db_path
        self._mem: dict[str, tuple[str, datetime]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> tuple[bool, Any]:
        """(hit, value). value is None for a cached 'not found'."""
        if self.db_path is None:
            with self._lock:
                item = self._mem.get(key)
            if not item:
                return False, None
            raw, fetched = item
        else:
            with sqlite3.connect(self.db_path) as conn:
                row = conn.execute(
                    "SELECT response_json, fetched_at FROM aid_lookup_cache WHERE cache_key = ?", (key,)
                ).fetchone()
            if not row:
                return False, None
            raw, fetched = row[0], datetime.fromisoformat(row[1]).replace(tzinfo=timezone.utc)
        value = json.loads(raw) if raw else None
        ttl = FOUND_TTL if value is not None else MISSING_TTL
        if datetime.now(timezone.utc) - fetched > ttl:
            return False, None
        return True, value

    def put(self, key: str, source: str, value: Any) -> None:
        raw = json.dumps(value) if value is not None else None
        now = datetime.now(timezone.utc)
        if self.db_path is None:
            with self._lock:
                self._mem[key] = (raw, now)
            return
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO aid_lookup_cache (cache_key, source, response_json, fetched_at) VALUES (?, ?, ?, ?)",
                (key, source, raw, now.strftime("%Y-%m-%d %H:%M:%S")),
            )


def _year(parts: Any) -> int | None:
    try:
        return int(parts["date-parts"][0][0])
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def _surname_from_display(name: str) -> str:
    name = ascii_fold(name or "").strip()
    if "," in name:
        return name.split(",")[0].strip()
    return name.split()[-1] if name.split() else ""


def _strip_markup(text: str | None) -> str | None:
    if not text:
        return text
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", text)).strip()


class _Client:
    source = "base"
    min_interval = 0.1
    max_concurrent = 4
    retries = 3

    def __init__(self, *, http_get: HttpGet | None = None, cache: LookupCache | None = None, email: str = "",
                 api_key: str = "", timeout: float = 20.0) -> None:
        self.http_get = http_get or requests_get
        self.cache = cache or LookupCache()
        self.email = email
        self.api_key = api_key
        self.timeout = timeout
        self.limiter = RateLimiter(self.min_interval)
        self._slots = threading.BoundedSemaphore(self._concurrency())

    def _concurrency(self) -> int:
        return self.max_concurrent

    def _headers(self) -> dict[str, str]:
        ua = f"{USER_AGENT} mailto:{self.email}" if self.email else USER_AGENT
        return {"User-Agent": ua, "Accept": "application/json"}

    def _cached(self, key: str, fetch: Callable[[], Any]) -> Any:
        full = f"{self.source}:{key}"
        hit, value = self.cache.get(full)
        if hit:
            return value
        for attempt in range(self.retries):
            with self._slots:
                self.limiter.wait()
                try:
                    value = fetch()
                    break
                except LookupFailed as exc:
                    if not exc.transient or attempt == self.retries - 1:
                        raise
                    delay = exc.retry_after if exc.retry_after is not None else 1.5 * 2 ** attempt
            time.sleep(min(delay, 10.0))
        self.cache.put(full, self.source, value)
        return value

    def _get(self, url: str, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> tuple[int, Any]:
        return self.http_get(url, params or {}, headers or self._headers(), self.timeout)


class CrossRefClient(_Client):
    source = "crossref"
    min_interval = 0.25  # public pool: 5 req/s and 1 concurrent request; polite pool (with mailto): 10 req/s, 3
    base = "https://api.crossref.org"
    _select = "DOI,title,subtitle,author,issued,container-title,type"

    def _concurrency(self) -> int:
        return 3 if self.email else 1

    @staticmethod
    def parse(m: dict[str, Any]) -> Work:
        title = _strip_markup(" ".join((m.get("title") or [""])[:1] + (m.get("subtitle") or [])[:1]))
        authors = [ascii_fold(a.get("family") or a.get("name") or "") for a in (m.get("author") or [])]
        return Work(
            source="crossref", doi=(m.get("DOI") or "").lower() or None, title=title or None,
            container=(m.get("container-title") or [None])[0], authors=[a for a in authors if a][:20],
            year=_year(m.get("issued")) or _year(m.get("published-print")) or _year(m.get("published-online")),
            type=m.get("type"),
        )

    def _params(self, extra: dict[str, Any]) -> dict[str, Any]:
        return {**extra, **({"mailto": self.email} if self.email else {})}

    def by_doi(self, doi: str) -> Work | None:
        def fetch():
            status, body = self._get(f"{self.base}/works/{urllib.parse.quote(doi, safe='/')}", self._params({}))
            if status == 404 or not body:
                return None
            if status != 200:
                raise LookupFailed(f"HTTP {status}")
            return self.parse(body["message"]).to_dict()

        d = self._cached(f"doi:{doi}", fetch)
        return Work.from_dict(d) if d else None

    def search(self, reference: str, rows: int = 5) -> list[Work]:
        q = reference[:600]

        def fetch():
            status, body = self._get(f"{self.base}/works",
                                     self._params({"query.bibliographic": q, "rows": rows, "select": self._select}))
            if status != 200 or not body:
                raise LookupFailed(f"HTTP {status}")
            return [self.parse(m).to_dict() for m in body["message"].get("items", [])]

        return [Work.from_dict(d) for d in (self._cached(f"search:{q.lower()}", fetch) or [])]


class OpenAlexClient(_Client):
    source = "openalex"
    min_interval = 0.12
    base = "https://api.openalex.org"
    _select = "doi,display_name,publication_year,authorships,primary_location,type"

    @staticmethod
    def parse(w: dict[str, Any]) -> Work:
        doi = (w.get("doi") or "").lower().replace("https://doi.org/", "") or None
        authors = [_surname_from_display((a.get("author") or {}).get("display_name", "")) for a in w.get("authorships") or []]
        src = ((w.get("primary_location") or {}).get("source") or {}).get("display_name")
        return Work(source="openalex", doi=doi, title=_strip_markup(w.get("display_name")), container=src,
                    authors=[a for a in authors if a][:20], year=w.get("publication_year"), type=w.get("type"))

    def _params(self, extra: dict[str, Any]) -> dict[str, Any]:
        p = dict(extra)
        if self.email:
            p["mailto"] = self.email
        if self.api_key:
            p["api_key"] = self.api_key
        return p

    def by_doi(self, doi: str) -> Work | None:
        def fetch():
            status, body = self._get(f"{self.base}/works/https://doi.org/{urllib.parse.quote(doi, safe='/')}",
                                     self._params({"select": self._select}))
            if status == 404 or not body:
                return None
            if status != 200:
                raise LookupFailed(f"HTTP {status}")
            return self.parse(body).to_dict()

        d = self._cached(f"doi:{doi}", fetch)
        return Work.from_dict(d) if d else None

    def search(self, title: str, rows: int = 5) -> list[Work]:
        q = title[:300]

        def fetch():
            status, body = self._get(f"{self.base}/works",
                                     self._params({"search": q, "per-page": rows, "select": self._select}))
            if status != 200 or not body:
                raise LookupFailed(f"HTTP {status}")
            return [self.parse(w).to_dict() for w in body.get("results", [])]

        return [Work.from_dict(d) for d in (self._cached(f"search:{q.lower()}", fetch) or [])]


class SemanticScholarClient(_Client):
    source = "semanticscholar"
    min_interval = 1.1  # the shared unauthenticated pool allows ~1 request/second
    max_concurrent = 1
    base = "https://api.semanticscholar.org/graph/v1"
    _fields = "title,authors,year,venue,externalIds,publicationTypes"

    def _headers(self) -> dict[str, str]:
        h = super()._headers()
        if self.api_key:
            h["x-api-key"] = self.api_key
        return h

    @staticmethod
    def parse(p: dict[str, Any]) -> Work:
        ext = p.get("externalIds") or {}
        doi = (ext.get("DOI") or "").lower() or None
        if not doi and ext.get("ArXiv"):
            doi = f"10.48550/arxiv.{ext['ArXiv']}".lower()
        authors = [_surname_from_display(a.get("name", "")) for a in p.get("authors") or []]
        types = p.get("publicationTypes") or []
        return Work(source="semanticscholar", doi=doi, title=p.get("title"), container=p.get("venue") or None,
                    authors=[a for a in authors if a][:20], year=p.get("year"), type=types[0] if types else None)

    def by_id(self, paper_id: str) -> Work | None:
        """``paper_id`` like ``DOI:10.1038/...`` or ``ARXIV:2402.01817``."""
        def fetch():
            status, body = self._get(f"{self.base}/paper/{urllib.parse.quote(paper_id, safe=':/')}",
                                     {"fields": self._fields})
            if status == 404 or not body:
                return None
            if status != 200:
                raise LookupFailed(f"HTTP {status}")
            return self.parse(body).to_dict()

        d = self._cached(f"id:{paper_id.lower()}", fetch)
        return Work.from_dict(d) if d else None

    def match(self, title: str) -> list[Work]:
        q = title[:300]

        def fetch():
            status, body = self._get(f"{self.base}/paper/search/match", {"query": q, "fields": self._fields})
            if status == 404 or not body:
                return []
            if status != 200:
                raise LookupFailed(f"HTTP {status}")
            return [self.parse(p).to_dict() for p in body.get("data", [])[:1]]

        return [Work.from_dict(d) for d in (self._cached(f"match:{q.lower()}", fetch) or [])]


class DoiOrgClient(_Client):
    """Is a DOI registered at all (any agency: CrossRef, DataCite, mEDRA, ...)? Uses the Handle API."""

    source = "doi.org"
    min_interval = 0.1

    def exists(self, doi: str) -> bool:
        def fetch():
            status, body = self._get(f"https://doi.org/api/handles/{urllib.parse.quote(doi, safe='/')}")
            if status == 404 or (body and body.get("responseCode") == 100):
                return None
            if status == 200 and body and body.get("responseCode") == 1:
                return {"exists": True}
            raise LookupFailed(f"HTTP {status}")

        return self._cached(f"handle:{doi}", fetch) is not None


@dataclass
class Clients:
    crossref: CrossRefClient | None
    openalex: OpenAlexClient | None
    semanticscholar: SemanticScholarClient | None
    doiorg: DoiOrgClient

    @property
    def names(self) -> list[str]:
        return [n for n in ("crossref", "openalex", "semanticscholar") if getattr(self, n) is not None]


def build_clients(settings, *, db_path: Path | str | None = None, http_get: HttpGet | None = None) -> Clients:
    cache = LookupCache(db_path)
    common = dict(http_get=http_get, cache=cache, email=settings.citation_contact_email, timeout=settings.citation_timeout)
    src = set(settings.citation_sources)
    return Clients(
        crossref=CrossRefClient(**common) if "crossref" in src else None,
        openalex=OpenAlexClient(**common, api_key=settings.openalex_api_key) if "openalex" in src else None,
        semanticscholar=(SemanticScholarClient(**common, api_key=settings.semantic_scholar_api_key)
                         if "semanticscholar" in src else None),
        doiorg=DoiOrgClient(**common),
    )
