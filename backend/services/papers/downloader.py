"""Open-access PDF downloader: DOI -> every known source -> candidate URLs -> download -> verify it's the paper."""

from __future__ import annotations

import difflib
import io
import json
import re
import shutil
import tarfile
import threading
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote, urljoin, urlparse

import pandas as pd
import requests

try:
    from curl_cffi import requests as curl_requests
except ImportError:
    curl_requests = None  # type: ignore[assignment]

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None  # type: ignore[assignment]

from backend.db.database import DEFAULT_DB_PATH, init_db
from backend.services.papers.repository import (
    batch_summary,
    fetch_batch_rows,
    update_paper_status,
    upsert_batch_rows,
)
from backend.services.papers.verifier import WRONG, verify_pdf

MIN_PDF_BYTES = 5_000
MAX_PDF_BYTES = 100 * 1024 * 1024  # 100 MB safety cap

PMC_S3_BASE = "https://pmc-oa-opendata.s3.amazonaws.com"
PMC_OA_FCGI = "https://www.ncbi.nlm.nih.gov/pmc/utils/oa/oa.fcgi"
NCBI_IDCONV = "https://www.ncbi.nlm.nih.gov/pmc/utils/idconv/v1.0/"
NCBI_ELINK = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/elink.fcgi"
EUROPEPMC_SEARCH_API = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
OPENALEX_API = "https://api.openalex.org/works"
OPENALEX_CONTENT = "https://content.openalex.org/works"
UNPAYWALL_API = "https://api.unpaywall.org/v2"
SEMANTIC_SCHOLAR_API = "https://api.semanticscholar.org/graph/v1/paper"
OPENAIRE_API = "https://api.openaire.eu/search/publications"
CROSSREF_API = "https://api.crossref.org/works"
ARXIV_API = "http://export.arxiv.org/api/query"
OSTI_PURL = "https://www.osti.gov/servlets/purl"

# Never attempted: known CAPTCHA walls / non-content DOI prefixes.
SKIP_URL_TOKENS = ("10.60692/", "optica.org", "doi.org/10.1364/")
# PDFs that are clearly not the article (site policies, help pages, supplementary material).
NON_ARTICLE_URL_TOKENS = (
    "/esm/", "mediaobjects", "supplement", "supporting", "trademark", "policy.pdf", "help.pdf",
    "_help", "/help/", "guide.pdf", "author-guidelines", "license", "copyright",
)
# URLs on open repositories/mirrors (tried before publisher sites).
REPO_URL_TOKENS = (
    "pmc.ncbi.nlm.nih.gov", "ncbi.nlm.nih.gov/pmc", "europepmc.org", "arxiv.org", "zenodo.org",
    "figshare.com", "osti.gov", "hdl.handle.net", "ssrn.com", "10.2139/ssrn", ".edu", ".ac.", "hal.",
    "pure.", "repository", "dspace", "bitstream", "viewcontent.cgi",
)
TRANSIENT_HTTP = {408, 425, 500, 502, 503, 504, 520, 521, 522, 524}  # retried with backoff
HOST_STRIKE_LIMIT = 3  # stop hitting a host after this many 401/403/challenge responses in one run
# Lower rank = tried earlier. Unknown sources default to 40; repository URLs get -5.
SOURCE_RANK = {
    "pmc_s3": 0, "spreadsheet_pdf_url": 5, "europe_pmc": 8, "dspace_api": 10, "zenodo_api": 10,
    "figshare_api": 10, "osti": 10, "arxiv_api": 12, "repository_pdf": 15, "unpaywall": 20,
    "openalex_location": 20, "openaire": 22, "semantic_scholar": 25, "landing_meta_pdf": 30, "crossref_link": 35,
}

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/pdf,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "sec-ch-ua": '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"macOS"',
}


# ----------------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------------
def sanitize_doi(doi: str) -> str:
    """DOI -> safe filename stem (e.g. 10.1126_science.aav9973)."""
    cleaned = re.sub(r"^https?://(dx\.)?doi\.org/", "", str(doi).strip(), flags=re.IGNORECASE)
    return re.sub(r'[<>:"/\\|?*]', "_", cleaned)


def extract_pmcid(url: str | None) -> str | None:
    m = re.search(r"(?:pmc/articles/|articles/)(?:PMC)?(\d+)", url or "", re.IGNORECASE)
    return f"PMC{m.group(1)}" if m else None


def extract_figshare_id(url: str | None) -> str | None:
    if not url or "figshare.com" not in url.lower():
        return None
    m = re.search(r"/(\d+)(?:/\d+)?/?$", url.split("?")[0])
    return m.group(1) if m else None


def extract_zenodo_id(url: str | None) -> str | None:
    m = re.search(r"zenodo\.org/records?/(\d+)", url or "", re.IGNORECASE)
    return m.group(1) if m else None


def is_valid_pdf_file(path: Path) -> bool:
    if not path.is_file() or not MIN_PDF_BYTES <= path.stat().st_size <= MAX_PDF_BYTES:
        return False
    with path.open("rb") as fh:
        return fh.read(5) == b"%PDF-"


def _coerce_pdf_bytes(data: bytes) -> bytes | None:
    """PDF bytes, tolerating a short junk prefix some repositories prepend (e.g. OSTI stamping logs)."""
    idx = data[:4096].find(b"%PDF-")
    return data[idx:] if idx >= 0 else None


def _short(exc: Exception | str, limit: int = 160) -> str:
    text = str(exc).strip()
    return text.splitlines()[0][:limit] if text else type(exc).__name__


def _has_any(text: str, tokens: tuple[str, ...]) -> bool:
    low = text.lower()
    return any(t in low for t in tokens)


def _should_skip_url(url: str) -> bool:
    return _has_any(url, SKIP_URL_TOKENS + NON_ARTICLE_URL_TOKENS)


def _is_repo_or_mirror_url(url: str) -> bool:
    return _has_any(url, REPO_URL_TOKENS)


def _rank(source: str, url: str) -> int:
    return SOURCE_RANK.get(source, 40) - (5 if _is_repo_or_mirror_url(url) else 0)


def _normalize_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


def _title_ratio(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _normalize_title(a), _normalize_title(b)).ratio()


def _rewrite_url(url: str) -> str:
    """Rewrite viewer/landing URL shapes into their direct-file equivalents."""
    m = re.match(r"(https?://[^/]+)(?:/[^?#]*)?/bitstreams/([0-9a-f-]{36})/download", url, re.IGNORECASE)
    if m:  # DSpace 7 Angular download page -> REST content endpoint
        return f"{m.group(1)}/server/api/core/bitstreams/{m.group(2)}/content"
    m = re.match(r"https?://(?:www\.)?arxiv\.org/abs/([^?#]+)", url, re.IGNORECASE)
    if m:
        return f"https://arxiv.org/pdf/{m.group(1)}"
    m = re.search(r"osti\.gov/(?:pages/)?biblio/(\d+)", url, re.IGNORECASE)
    if m:
        return f"{OSTI_PURL}/{m.group(1)}"
    return url


def _safe_page_content(page, retries: int = 4) -> str:
    """Read page HTML even if a client-side redirect is in flight."""
    for _ in range(retries):
        try:
            page.wait_for_load_state("domcontentloaded", timeout=4_000)
        except Exception:
            pass
        try:
            return page.content()
        except Exception:
            page.wait_for_timeout(800)
    return ""


def _detect_challenge_wall(html: str, url: str) -> str | None:
    """Detect CAPTCHA / Cloudflare / WAF block pages so we stop and report them instead of retrying."""
    if _has_any(url or "", ("/captcha/", "opg.optica.org", "checkjs.cfm")):
        return f"CAPTCHA wall at {url}"
    head = (html or "")[:120_000]
    if _has_any(head, (
        "cf-turnstile", "challenges.cloudflare.com", "cdn-cgi/challenge-platform", "just a moment...",
        "attention required! | cloudflare", "verify you are human", "checking your browser before accessing",
    )):
        return f"Cloudflare Turnstile / JS challenge at {url}"
    if _has_any(head, (
        "radware bot manager", "incident_id=", "_incapsula_resource", "request unsuccessful. incapsula",
        "recaptcha/api.js", "hcaptcha.com/1/api.js",
    )):
        return f"Inline WAF CAPTCHA challenge at {url}"
    return None


def _synthesize_publisher_pdf_urls(resolved_url: str, doi: str) -> list[str]:
    """Standard direct-PDF URL patterns for major publisher platforms."""
    low, enc = resolved_url.lower(), quote(doi, safe="/")
    if not doi:
        return []
    if "pubs.acs.org/doi/" in low and "/doi/pdf/" not in low:
        return [f"https://pubs.acs.org/doi/pdf/{enc}"]
    if "journals.sagepub.com/doi/" in low and "/doi/pdf/" not in low:
        return [f"https://journals.sagepub.com/doi/pdf/{enc}"]
    if "tandfonline.com/doi/" in low and "/doi/pdf/" not in low:
        return [f"https://www.tandfonline.com/doi/pdf/{enc}?needAccess=true"]
    if "onlinelibrary.wiley.com/doi/" in low and "/doi/pdfdirect/" not in low:
        return [f"https://onlinelibrary.wiley.com/doi/pdfdirect/{enc}"]
    if "mdpi.com/" in low and not low.endswith("/pdf"):
        return [resolved_url.rstrip("/") + "/pdf"]
    return []


_PDF_HREF_TOKENS = (
    ".pdf", "/doi/pdf/", "/doi/pdfdirect/", "/doi/epdf/", "/article-pdf/", "/bitstream/", "/bitstreams/",
    "viewcontent.cgi", "/files/", "/pdf/", "pdf=render", "blobtype=pdf",
)
_PDF_LABELS = ("download pdf", "full text pdf", "view pdf", "pdf (", "pdf version", "download full text")
_EMBED_TOKENS = (".pdf", "ielx", "getpdf", "viewer", "ptpmcrender", "article-pdf")
_LINK_SKIP_TOKENS = ("appendix", "editorial", "metrics") + NON_ARTICLE_URL_TOKENS


def _extract_pdf_links_from_html(html: str, base_url: str) -> list[str]:
    """Likely full-text PDF URLs from meta tags, IEEE metadata, embedded viewers and anchor links."""
    found: list[str] = []

    def add(u: str) -> None:
        u = urljoin(base_url, u.strip())
        if u not in found:
            found.append(u)

    for tag in re.findall(r"<meta[^>]*citation_pdf_url[^>]*>", html, re.IGNORECASE):
        m = re.search(r'content=["\']([^"\']+)', tag, re.IGNORECASE)
        if m:
            add(m.group(1))
    for m in re.finditer(r'"pdfPath"\s*:\s*"([^"]+\.pdf[^"]*)"', html):  # IEEE Xplore metadata JSON
        add(urljoin("https://ieeexplore.ieee.org", m.group(1).replace("\\/", "/")))
    for m in re.finditer(r'<(?:iframe|embed|object)[^>]+(?:src|data)=["\']([^"\']+)["\']', html, re.IGNORECASE):
        if _has_any(urljoin(base_url, m.group(1)), _EMBED_TOKENS):
            add(m.group(1))
    for m in re.finditer(r"<a([^>]+)>([\s\S]{0,250}?)</a>", html, re.IGNORECASE):
        href = re.search(r'href=["\']([^"\']+)["\']', m.group(1), re.IGNORECASE)
        raw = href.group(1).strip() if href else ""
        if not raw or raw.startswith(("#", "javascript:", "mailto:")):
            continue
        full = urljoin(base_url, raw)
        label = re.sub(r"<[^>]+>", " ", m.group(2)).strip().lower()
        is_pdf = _has_any(full, _PDF_HREF_TOKENS) or raw.lower().startswith("pdf/")
        is_label = label == "pdf" or any(lbl in label for lbl in _PDF_LABELS)
        if (is_pdf or is_label) and not _has_any(full, _LINK_SKIP_TOKENS):
            add(full)
    return found


def _looks_like_dspace7(html: str) -> bool:
    return _has_any(html[:5000], ("<title>dspace</title>", "<ds-app", "dspace-angular"))


# ----------------------------------------------------------------------------
# Data classes
# ----------------------------------------------------------------------------
@dataclass
class DownloadResult:
    doi: str
    status: str  # downloaded | downloaded_manual | rate_limited | needs_manual
    source: str | None = None
    local_file: str | None = None
    pdf_url: str | None = None
    openalex_id: str | None = None
    error: str | None = None
    manual_url: str | None = None  # best page for a human to open if automation failed
    attempts: list[str] = field(default_factory=list)


@dataclass
class Candidate:
    source: str
    url: str
    rank: int


@dataclass
class Discovery:
    """Everything learned about one paper from all sources."""

    candidates: list[Candidate] = field(default_factory=list)
    landing_urls: list[str] = field(default_factory=list)
    pmcids: list[str] = field(default_factory=list)
    work_id: str | None = None
    has_content_pdf: bool = False

    def add_pdf(self, source: str, url: str | None) -> None:
        if not url or not str(url).startswith("http"):
            return
        url = _rewrite_url(str(url).strip())
        if not _should_skip_url(url) and all(c.url != url for c in self.candidates):
            self.candidates.append(Candidate(source, url, _rank(source, url)))

    def add_landing(self, url: str | None) -> None:
        if url and str(url).startswith("http") and url not in self.landing_urls:
            self.landing_urls.append(str(url).strip())
            self.add_pmcid(extract_pmcid(url))

    def add_pmcid(self, pmcid: str | None) -> None:
        if pmcid:
            pmcid = pmcid.upper() if pmcid.upper().startswith("PMC") else f"PMC{pmcid}"
            if pmcid not in self.pmcids:
                self.pmcids.append(pmcid)

    def ordered(self) -> list[Candidate]:
        return sorted(self.candidates, key=lambda c: c.rank)  # stable: ties keep discovery order


# ----------------------------------------------------------------------------
# Downloader
# ----------------------------------------------------------------------------
class PaperDownloader:
    """Reusable DOI -> PDF pipeline (no university credentials needed)."""

    def __init__(
        self,
        *,
        output_dir: Path | str = Path("downloads/paper1"),
        db_path: Path | str = DEFAULT_DB_PATH,
        email: str | None = None,
        openalex_api_key: str | None = None,
        timeout: int = 20,
        download_timeout: int = 90,
        wait_on_rate_limit: bool = False,
        use_headless_browser: bool = True,
    ) -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = Path(db_path)
        self.email = email
        self.openalex_api_key = openalex_api_key
        self.timeout = timeout
        self.download_timeout = download_timeout
        self.wait_on_rate_limit = wait_on_rate_limit
        self.use_headless_browser = use_headless_browser and sync_playwright is not None

        self._tls = threading.local()  # per-thread sessions (curl_cffi sessions are not thread-safe)
        self._io_pool = ThreadPoolExecutor(max_workers=16, thread_name_prefix="dl-io")
        self._host_strikes: dict[str, int] = {}
        self._strike_lock = threading.Lock()
        self._pw = None
        self._browser_context = None
        self._profile_dir = self.output_dir / ".chromium_profile"
        init_db(self.db_path)

    # --- sessions & HTTP helpers ------------------------------------------------
    @property
    def api_session(self) -> requests.Session:
        if getattr(self._tls, "api", None) is None:
            contact = f" (mailto:{self.email})" if self.email else ""
            self._tls.api = requests.Session()
            self._tls.api.headers.update({
                "User-Agent": f"InnovationResearchDownloader/1.0{contact}",
                "Accept": "application/json,text/plain,*/*;q=0.5",
            })
        return self._tls.api

    @property
    def web_session(self):
        if getattr(self._tls, "web", None) is None:
            self._tls.web = curl_requests.Session(impersonate="chrome") if curl_requests else requests.Session()
            self._tls.web.headers.update(BROWSER_HEADERS)
        return self._tls.web

    def _get(self, url: str, params: dict | None = None, timeout: float = 8, **kw) -> Any | None:
        """GET via the API session; returns the response on HTTP 200, else None. Never raises."""
        try:
            resp = self.api_session.get(url, params=params, timeout=timeout, **kw)
            return resp if resp.status_code == 200 else None
        except Exception:
            return None

    def _get_json(self, url: str, params: dict | None = None, timeout: float = 8) -> dict:
        resp = self._get(url, params, timeout)
        try:
            return resp.json() if resp is not None else {}
        except ValueError:
            return {}

    def _host_blocked(self, host: str) -> bool:
        with self._strike_lock:
            return self._host_strikes.get(host, 0) >= HOST_STRIKE_LIMIT

    def _strike(self, host: str) -> None:
        with self._strike_lock:
            self._host_strikes[host] = self._host_strikes.get(host, 0) + 1

    def _get_browser_context(self):
        if self._browser_context is None and self.use_headless_browser:
            self._profile_dir.mkdir(parents=True, exist_ok=True)
            self._pw = sync_playwright().start()
            ctx = self._pw.chromium.launch_persistent_context(
                user_data_dir=str(self._profile_dir),
                headless=True,
                accept_downloads=True,
                ignore_https_errors=True,
                user_agent=BROWSER_HEADERS["User-Agent"],
                extra_http_headers={
                    "sec-ch-ua": BROWSER_HEADERS["sec-ch-ua"],
                    "sec-ch-ua-mobile": BROWSER_HEADERS["sec-ch-ua-mobile"],
                    "sec-ch-ua-platform": BROWSER_HEADERS["sec-ch-ua-platform"],
                    "Accept-Language": BROWSER_HEADERS["Accept-Language"],
                },
                viewport={"width": 1280, "height": 800},
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                ],
            )
            ctx.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined});")
            self._browser_context = ctx
        return self._browser_context

    def close(self) -> None:
        self._io_pool.shutdown(wait=False, cancel_futures=True)
        self._io_pool = ThreadPoolExecutor(max_workers=16, thread_name_prefix="dl-io")
        for closer in (self._browser_context, self._pw):
            if closer is not None:
                try:
                    closer.close() if closer is self._browser_context else closer.stop()
                except Exception:
                    pass
        self._browser_context = self._pw = None

    # --- Excel in/out ---------------------------------------------------------------
    def import_excel(self, excel_path: Path | str, batch_name: str, sheet_name: str | int = 0) -> int:
        df = pd.read_excel(excel_path, sheet_name=sheet_name)
        if "doi" not in df.columns:
            raise ValueError(f"Expected a 'doi' column in {excel_path}, found: {list(df.columns)}")

        def val(row: pd.Series, col: str, cast: Callable[[Any], Any] = str) -> Any:
            v = row.get(col)
            return None if v is None or pd.isna(v) else cast(v)

        def pmid_str(v: Any) -> str:
            return str(int(v)) if isinstance(v, float) else str(v).strip()

        records = []
        for idx, row in df.iterrows():
            doi = (val(row, "doi") or "").strip()
            if not doi:
                continue
            rec = {"row_index": int(idx), "doi": doi, "year": val(row, "year", int), "pmid": val(row, "pmid", pmid_str)}
            for col in ("title", "journal", "publisher", "oa_status", "landing_url", "openalex_id", "pdf_url"):
                rec[col] = val(row, col)
            records.append(rec)
        return upsert_batch_rows(batch_name, records, db_path=self.db_path)

    def export_excel(
        self, source_excel: Path | str, output_excel: Path | str, batch_name: str, sheet_name: str | int = 0
    ) -> Path:
        df = pd.read_excel(source_excel, sheet_name=sheet_name)
        db_rows = {r["doi"]: r for r in fetch_batch_rows(batch_name, db_path=self.db_path)}
        cols = ("pdf_url", "openalex_id", "download_status", "download_source", "local_file",
                "pdf_check", "download_error", "manual_url")
        for col in cols:
            df[col] = (df[col] if col in df.columns else None)
            df[col] = df[col].astype("object")

        for idx, row in df.iterrows():
            rec = db_rows.get(str(row.get("doi", "")).strip())
            if not rec:
                continue
            done = str(rec["download_status"]).startswith("downloaded")
            local = self.output_dir / str(rec.get("local_file") or "")
            check = verify_pdf(local, rec["doi"], rec.get("title")) if done and rec.get("local_file") and local.is_file() else None
            values = {
                "pdf_url": rec.get("pdf_url") or row.get("pdf_url"),
                "openalex_id": rec.get("openalex_id") or row.get("openalex_id"),
                "download_status": rec["download_status"],
                "download_source": rec.get("download_source"),
                "local_file": rec.get("local_file"),
                "pdf_check": f"{check.verdict}: {check.reason}" if check else None,
                "download_error": None if done else rec.get("error_message"),
                "manual_url": None if done else rec.get("manual_url"),
            }
            for col, v in values.items():
                df.at[idx, col] = v

        out_path = Path(output_excel)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_excel(out_path, index=False)
        return out_path

    # --- download one URL -----------------------------------------------------------
    def _download_pdf_to(
        self,
        url: str,
        dest: Path,
        *,
        params: dict[str, str] | None = None,
        referer: str | None = None,
        retries: int = 2,
        track_host: bool = True,
    ) -> tuple[bool, int | None, str | None]:
        """GET url and save it to dest if it is a real PDF. Retries transient failures with backoff."""
        tmp_path = dest.with_suffix(".pdf.tmp")
        headers = {**BROWSER_HEADERS, **({"Referer": referer} if referer else {})}
        host = urlparse(url).netloc.lower()
        if track_host and self._host_blocked(host):
            return False, None, f"skipped ({host} refused {HOST_STRIKE_LIMIT}+ times this run)"

        code: int | None = None
        err: str | None = None
        for attempt in range(retries + 1):
            backoff = 1.5 * (attempt + 1)
            try:
                resp = self.web_session.get(
                    url, params=params, headers=headers, timeout=self.download_timeout,
                    allow_redirects=True, verify=False,
                )
            except Exception as exc:
                code, err = None, _short(exc)
                if attempt < retries and _has_any(err, ("timed out", "timeout", "reset", "(35)", "(56)")):
                    time.sleep(backoff)
                    continue
                return False, None, err

            code = resp.status_code
            final_host = urlparse(str(resp.url)).netloc.lower()
            if code == 429:
                return False, 429, f"HTTP 429 (Retry-After: {resp.headers.get('Retry-After', '')})"
            if code in TRANSIENT_HTTP and attempt < retries:
                err = f"HTTP {code}"
                time.sleep(backoff)
                continue
            if code != 200:
                if track_host and code in (401, 403):
                    self._strike(final_host)
                return False, code, f"HTTP {code} at {final_host}"

            data = _coerce_pdf_bytes(resp.content)
            if data is None:
                ctype = resp.headers.get("Content-Type", "unknown")
                challenge = _detect_challenge_wall(resp.text if "html" in ctype.lower() else "", str(resp.url))
                if challenge:
                    if track_host:
                        self._strike(final_host)
                    return False, 200, challenge
                return False, 200, f"Not a PDF ({ctype.split(';')[0]}) at {final_host}"
            if len(data) > MAX_PDF_BYTES:
                return False, 200, "Exceeded 100 MB safety limit"
            try:
                tmp_path.write_bytes(data)
                if not is_valid_pdf_file(tmp_path):
                    tmp_path.unlink(missing_ok=True)
                    return False, 200, "File failed PDF size/header verification"
                tmp_path.replace(dest)
            except Exception as exc:
                tmp_path.unlink(missing_ok=True)
                return False, 200, _short(exc)
            return True, 200, None
        return False, code, err or f"HTTP {code}"

    # --- sources: each returns PDF URLs and/or landing URLs, never raises ---------------
    def _europepmc(self, doi: str, pmid: str | None) -> tuple[str | None, list[str]]:
        pmcid, pdfs = None, []
        for q in ([f"EXT_ID:{pmid}"] if pmid else []) + [f'DOI:"{doi}"']:
            data = self._get_json(EUROPEPMC_SEARCH_API, {"query": q, "resultType": "core", "format": "json"})
            for rec in (data.get("resultList") or {}).get("result") or []:
                pmcid = pmcid or rec.get("pmcid")
                for ft in (rec.get("fullTextUrlList") or {}).get("fullTextUrl") or []:
                    if str(ft.get("documentStyle", "")).lower() == "pdf" and ft.get("url"):
                        pdfs.append(ft["url"])
        return pmcid, pdfs

    def _ncbi_pmcid(self, doi: str, pmid: str | None) -> str | None:
        params = {"ids": str(pmid or doi), "format": "json", **({"email": self.email} if self.email else {})}
        return next((r["pmcid"] for r in self._get_json(NCBI_IDCONV, params).get("records") or [] if r.get("pmcid")), None)

    def _pubmed_linkout(self, pmid: str | None) -> list[str]:
        """Publisher/full-text URLs NCBI LinkOut knows for this PMID."""
        if not pmid:
            return []
        params = {"dbfrom": "pubmed", "id": str(pmid).strip(), "cmd": "prlinks", "retmode": "json",
                  **({"email": self.email} if self.email else {})}
        data = self._get_json(NCBI_ELINK, params)
        return [
            obj["url"]["value"]
            for linkset in data.get("linksets") or []
            for item in linkset.get("idurllist") or []
            for obj in item.get("objurls") or []
            if (obj.get("url") or {}).get("value")
        ]

    def _pmc_s3(self, pmcid: str) -> str | None:
        """PDF in the PMC open-data S3 bucket (OA subset only)."""
        resp = self._get(PMC_S3_BASE, {"list-type": "2", "prefix": f"{pmcid}."})
        keys = sorted((k for k in re.findall(r"<Key>([^<]+)</Key>", resp.text) if k.lower().endswith(".pdf")),
                      reverse=True) if resp is not None else []
        return f"{PMC_S3_BASE}/{quote(keys[0])}" if keys else None

    def _download_pmc_oa_archive(self, pmcid: str, dest: Path) -> tuple[bool, str | None]:
        """PMC OA web service: direct PDF, or a .tar.gz package containing the PDF."""
        resp = self._get(PMC_OA_FCGI, {"id": pmcid})
        if resp is None:
            return False, None
        links: dict[str, str] = {}
        for tag in re.findall(r"<link\b[^>]*>", resp.text):
            fmt, href = re.search(r'format="([^"]*)"', tag), re.search(r'href="([^"]*)"', tag)
            if fmt and href:
                links[fmt.group(1).lower()] = href.group(1).replace("ftp://", "https://", 1)
        if links.get("pdf") and self._download_pdf_to(links["pdf"], dest)[0]:
            return True, links["pdf"]
        tgz = links.get("tgz")
        pkg = self._get(tgz, timeout=30) if tgz else None
        if pkg is None or len(pkg.content) >= MAX_PDF_BYTES:
            return False, None
        try:
            with tarfile.open(fileobj=io.BytesIO(pkg.content), mode="r:gz") as tf:
                members = sorted((m for m in tf.getmembers() if m.isfile() and m.name.lower().endswith(".pdf")),
                                 key=lambda m: m.size, reverse=True)
                for member in members:
                    fh = tf.extractfile(member)
                    data = fh.read() if fh else b""
                    if data.startswith(b"%PDF-") and MIN_PDF_BYTES <= len(data) <= MAX_PDF_BYTES:
                        dest.write_bytes(data)
                        return True, tgz
        except Exception:
            pass
        return False, None

    def _openaire(self, doi: str) -> list[str]:
        resp = self._get(OPENAIRE_API, {"doi": doi, "format": "json"})
        urls = dict.fromkeys(u.rstrip(".,;)]}") for u in re.findall(r'https?://[^"\s<>]+', resp.text)) if resp else {}
        return [u for u in urls if _has_any(u, (".pdf", "/bitstream/", "/bitstreams/", "viewcontent.cgi", "/files/"))][:5]

    def _crossref(self, doi: str) -> list[str]:
        links = (self._get_json(f"{CROSSREF_API}/{quote(doi, safe='')}").get("message") or {}).get("link") or []
        return [lk["URL"] for lk in links
                if lk.get("URL") and ("pdf" in str(lk.get("content-type", "")).lower() or lk["URL"].lower().endswith(".pdf"))]

    def _arxiv(self, title: str | None) -> str | None:
        """arXiv preprint with (nearly) the same title."""
        words = re.sub(r"[^a-zA-Z0-9\s]", " ", title or "").split()[:12]
        if len(words) < 4:
            return None
        query = "ti:" + "+AND+ti:".join(quote(w) for w in words)
        resp = self._get(f"{ARXIV_API}?search_query={query}&max_results=3")
        for entry in re.findall(r"<entry>([\s\S]*?)</entry>", resp.text if resp else ""):
            t = re.search(r"<title>([\s\S]*?)</title>", entry)
            i = re.search(r"<id>([^<]+)</id>", entry)
            if t and i and _title_ratio(title or "", t.group(1)) >= 0.88:
                return f"https://arxiv.org/pdf/{i.group(1).strip().split('/abs/')[-1]}.pdf"
        return None

    def _semantic_scholar(self, doi: str) -> str | None:
        data = self._get_json(f"{SEMANTIC_SCHOLAR_API}/{quote(f'DOI:{doi}', safe=':')}", {"fields": "openAccessPdf"})
        return (data.get("openAccessPdf") or {}).get("url")

    def _unpaywall(self, doi: str) -> tuple[list[str], list[str]]:
        if not self.email:
            return [], []
        data = self._get_json(f"{UNPAYWALL_API}/{quote(doi, safe='')}", {"email": self.email})
        locs = [data.get("best_oa_location") or {}, *(data.get("oa_locations") or [])]
        pdfs = [loc["url_for_pdf"] for loc in locs if loc.get("url_for_pdf")]
        landings = [loc.get("url_for_landing_page") or loc.get("url") for loc in locs]
        return pdfs, [u for u in landings if u]

    def _openalex(self, doi: str, title: str | None) -> dict[str, Any]:
        """OpenAlex by DOI, plus a title search to catch unmerged preprint/repository records."""
        info: dict[str, Any] = {"work_id": None, "pdf_urls": [], "landing_urls": [], "has_content_pdf": False}
        key = {"api_key": self.openalex_api_key} if self.openalex_api_key else {}

        def take(work: dict) -> None:
            for loc in [work.get("best_oa_location") or {}, *(work.get("locations") or [])]:
                info["pdf_urls"] += [loc["pdf_url"]] if loc.get("pdf_url") else []
                info["landing_urls"] += [loc["landing_page_url"]] if loc.get("landing_page_url") else []

        work = self._get_json(f"{OPENALEX_API}/{quote(f'https://doi.org/{doi}', safe='')}", key)
        if work:
            info["work_id"] = (work.get("id") or "").rstrip("/").split("/")[-1] or None
            info["has_content_pdf"] = bool((work.get("has_content") or {}).get("pdf"))
            take(work)

        if title and len(title.strip()) >= 15:
            for w in self._get_json(OPENALEX_API, {"search": title[:160], "per-page": "3", **key}).get("results") or []:
                w_title = w.get("title") or ""
                # Errata/retractions share the article's title but are not the article
                if w.get("type") in ("erratum", "retraction") or re.match(
                    r"\s*(correction|erratum|corrigendum|retraction)\b", w_title, re.IGNORECASE
                ):
                    continue
                ratio = _title_ratio(title, w_title)
                if ratio < 0.88:
                    continue
                if not info["has_content_pdf"] and ratio >= 0.92 and (w.get("has_content") or {}).get("pdf"):
                    info["work_id"] = (w.get("id") or "").rstrip("/").split("/")[-1] or info["work_id"]
                    info["has_content_pdf"] = True
                take(w)
        return info

    def _figshare(self, article_id: str) -> str | None:
        files = self._get_json(f"https://api.figshare.com/v2/articles/{article_id}").get("files") or []
        return next((f["download_url"] for f in files
                     if str(f.get("name", "")).lower().endswith(".pdf") and f.get("download_url")), None)

    def _zenodo(self, record_id: str) -> str | None:
        files = self._get_json(f"https://zenodo.org/api/records/{record_id}").get("files") or []
        for f in files:
            if str(f.get("key", "")).lower().endswith(".pdf"):
                return f"https://zenodo.org/records/{record_id}/files/{quote(f['key'])}?download=1"
        links = ((f.get("links") or {}).get("content") or (f.get("links") or {}).get("self") for f in files)
        return next((u for u in links if u), None)

    def _dspace7(self, page_url: str) -> list[str]:
        """DSpace 7 (Angular) item/handle page -> ORIGINAL-bundle bitstreams via its REST API."""
        p = urlparse(page_url)
        api = f"{p.scheme}://{p.netloc}/server/api"
        handle = re.search(r"/handle/(\d+(?:\.\d+)*/[^/?#]+)", p.path)
        uuid = re.search(r"/items/([0-9a-f-]{36})", p.path, re.IGNORECASE)

        def get(url: str, params: dict | None = None) -> dict:
            try:
                r = self.web_session.get(url, params=params, headers={"Accept": "application/json"},
                                         timeout=self.timeout, allow_redirects=True, verify=False)
                return r.json() if r.status_code == 200 else {}
            except Exception:
                return {}

        if handle:
            item = get(f"{api}/pid/find", {"id": f"hdl:{handle.group(1)}"})
        elif uuid:
            item = get(f"{api}/core/items/{uuid.group(1)}")
        else:
            return []
        try:
            bundles = get(item["_links"]["bundles"]["href"]).get("_embedded", {}).get("bundles") or []
            urls: list[str] = []
            for bundle in (b for b in bundles if b.get("name") == "ORIGINAL"):
                for bs in get(bundle["_links"]["bitstreams"]["href"]).get("_embedded", {}).get("bitstreams") or []:
                    content = ((bs.get("_links") or {}).get("content") or {}).get("href")
                    if content:  # PDFs first
                        urls.insert(0, content) if str(bs.get("name", "")).lower().endswith(".pdf") else urls.append(content)
            return urls[:6]
        except (KeyError, TypeError, AttributeError):
            return []

    def _scrape_for_pdfs(self, page_url: str | None, doi: str = "") -> list[str]:
        """Fetch a landing/repository page and pull out direct PDF links."""
        if not page_url or _should_skip_url(page_url) or self._host_blocked(urlparse(page_url).netloc.lower()):
            return []
        resp = None
        for attempt in range(2):  # one retry: university servers often drop the first connection
            try:
                resp = self.web_session.get(page_url, timeout=self.timeout, allow_redirects=True, verify=False)
                if resp.status_code not in TRANSIENT_HTTP:
                    break
            except Exception:
                resp = None
            time.sleep(1.5 * (attempt + 1))
        try:
            if resp is None or resp.status_code != 200:
                return []
            final_url = str(resp.url)
            if "application/pdf" in resp.headers.get("Content-Type", "").lower() or _coerce_pdf_bytes(resp.content[:4096]):
                return [final_url]
            html = resp.text[:400_000]
            if _looks_like_dspace7(html):
                return self._dspace7(final_url)
            links = _extract_pdf_links_from_html(html, final_url)
            return (links + [u for u in _synthesize_publisher_pdf_urls(final_url, doi) if u not in links])[:8]
        except Exception:
            return []

    def _expand_url(self, url: str) -> list[tuple[str, str]]:
        """Record URL -> direct-file candidates via host APIs (Zenodo, Figshare) and URL rewrites."""
        out: list[tuple[str, str]] = []
        if (zen := extract_zenodo_id(url)) and (pdf := self._zenodo(zen)):
            out.append(("zenodo_api", pdf))
        if (fs := extract_figshare_id(url)) and (pdf := self._figshare(fs)):
            out.append(("figshare_api", pdf))
        rewritten = _rewrite_url(url)
        if rewritten != url:
            out.append(("osti" if "osti.gov" in rewritten else "arxiv_api" if "arxiv.org" in rewritten else "repository_pdf", rewritten))
        return out

    def _gather(self, calls: list[tuple[Callable, tuple]], timeout: float = 90) -> list[Any]:
        """Run calls concurrently on the shared I/O pool; failed/slow calls yield None."""
        futures = [self._io_pool.submit(fn, *args) for fn, args in calls]
        results = []
        for fut in futures:
            try:
                results.append(fut.result(timeout=timeout))
            except Exception:
                results.append(None)
        return results

    # --- discovery ----------------------------------------------------------------------
    def _discover(self, paper: dict[str, Any]) -> Discovery:
        doi, title, pmid, landing_url = paper["doi"], paper.get("title"), paper.get("pmid"), paper.get("landing_url")
        disc = Discovery()
        disc.add_pdf("spreadsheet_pdf_url", paper.get("pdf_url"))
        disc.add_landing(landing_url)

        # 1. Ask every metadata source at once
        epmc, ncbi, linkout, openaire, crossref, arxiv, s2, upw, oa = self._gather([
            (self._europepmc, (doi, pmid)), (self._ncbi_pmcid, (doi, pmid)), (self._pubmed_linkout, (pmid,)),
            (self._openaire, (doi,)), (self._crossref, (doi,)), (self._arxiv, (title,)),
            (self._semantic_scholar, (doi,)), (self._unpaywall, (doi,)), (self._openalex, (doi, title)),
        ], timeout=60)
        epmc_pmcid, epmc_pdfs = epmc or (None, [])
        upw_pdfs, upw_landings = upw or ([], [])
        oa = oa or {}
        disc.add_pmcid(epmc_pmcid)
        disc.add_pmcid(ncbi)
        disc.work_id = oa.get("work_id") or paper.get("openalex_id")
        disc.has_content_pdf = bool(oa.get("has_content_pdf"))
        for source, urls in (("europe_pmc", epmc_pdfs), ("openaire", openaire), ("crossref_link", crossref),
                             ("arxiv_api", [arxiv]), ("semantic_scholar", [s2]), ("unpaywall", upw_pdfs),
                             ("openalex_location", oa.get("pdf_urls"))):
            for u in urls or []:
                disc.add_pdf(source, u)
        for u in [*(linkout or []), *upw_landings, *(oa.get("landing_urls") or [])]:
            disc.add_landing(u)

        # 2. Every PMCID found anywhere -> PMC S3 + Europe PMC render
        for pmcid, s3 in zip(disc.pmcids, self._gather([(self._pmc_s3, (p,)) for p in disc.pmcids])):
            disc.add_pdf("pmc_s3", s3)
            disc.add_pdf("europe_pmc", f"https://europepmc.org/articles/{pmcid}?pdf=render")
            disc.add_pdf("europe_pmc", f"https://europepmc.org/backend/ptpmcrender.fcgi?accid={pmcid}&blobtype=pdf")

        # 3. Expand every URL found (Zenodo/Figshare APIs, OSTI/arXiv/DSpace rewrites)
        for found in self._gather([(self._expand_url, (u,)) for u in disc.landing_urls + [c.url for c in disc.candidates]]):
            for source, u in found or []:
                disc.add_pdf(source, u)

        # 4. Scrape repository pages + the publisher landing page for embedded PDF links
        targets = [("repository_pdf", u) for u in disc.landing_urls
                   if (_is_repo_or_mirror_url(u) or "hdl.handle.net" in u.lower())
                   and not _has_any(u, ("pubmed.ncbi", "pmc.ncbi", "ncbi.nlm.nih.gov/pmc", "europepmc.org", "doaj.org", "ssrn"))]
        doi_url = f"https://doi.org/{doi}"
        if landing_url and not _is_repo_or_mirror_url(landing_url):
            targets.append(("landing_meta_pdf", landing_url))
        if doi_url != landing_url:
            targets.append(("landing_meta_pdf", doi_url))
        targets = targets[:8]
        for (source, _), links in zip(targets, self._gather([(self._scrape_for_pdfs, (u, doi)) for _, u in targets])):
            for u in links or []:
                disc.add_pdf(source, u)

        disc.add_landing(doi_url)
        return disc

    @staticmethod
    def _pick_manual_url(paper: dict[str, Any], disc: Discovery | None) -> str:
        """Best page for a human: PMC article > open repository record > spreadsheet landing > DOI."""
        if disc and disc.pmcids:
            return f"https://pmc.ncbi.nlm.nih.gov/articles/{disc.pmcids[0]}/"
        for u in (disc.landing_urls if disc else []):
            if _is_repo_or_mirror_url(u) and "pubmed" not in u:
                return u
        return paper.get("landing_url") or f"https://doi.org/{paper['doi']}"

    # ------------------------------------------------------------------
    # Network-intercepting headless Chromium fallback
    # ------------------------------------------------------------------
    def _download_via_headless_browser(
        self,
        web_urls: list[str],
        dest: Path,
        *,
        doi: str,
        pmcid: str | None = None,
        extra_pdf_hints: list[str] | None = None,
    ) -> tuple[bool, str | None, str | None]:
        context = self._get_browser_context()
        if context is None:
            return False, None, "Playwright not installed"

        tmp_path = dest.with_suffix(".pdf.tmp")
        page = context.new_page()
        captured_pdf_url: list[str] = []

        # Route interception captures the raw PDF stream BEFORE Chromium's built-in PDF viewer
        # consumes/discards the buffer (fixes CloudPMC PoW URLs, IEEE stamp.jsp iframes, & DSpace/Bepress PDFs).
        def intercept_pdf_route(route) -> None:
            if captured_pdf_url or is_valid_pdf_file(tmp_path):
                try:
                    route.continue_()
                except Exception:
                    pass
                return
            req_url = route.request.url
            try:
                resp = route.fetch(timeout=20_000)
                ctype = resp.headers.get("content-type", "").lower()
                if resp.status in (200, 206) and (
                    "application/pdf" in ctype
                    or "application/octet-stream" in ctype
                    or any(tok in req_url.lower() for tok in (".pdf", "ielx", "ptpmcrender", "viewcontent.cgi", "/bitstream/", "/bitstreams/"))
                ):
                    body = resp.body()
                    if body.startswith(b"%PDF-") and MIN_PDF_BYTES <= len(body) <= MAX_PDF_BYTES:
                        tmp_path.write_bytes(body)
                        captured_pdf_url.append(req_url)
                route.fulfill(response=resp)
            except Exception:
                try:
                    route.continue_()
                except Exception:
                    pass

        def handle_download(download) -> None:
            if captured_pdf_url or is_valid_pdf_file(tmp_path):
                return
            try:
                dl_tmp = dest.with_suffix(".dl.tmp")
                download.save_as(str(dl_tmp))
                if is_valid_pdf_file(dl_tmp):
                    dl_tmp.replace(tmp_path)
                    captured_pdf_url.append(download.url)
                else:
                    dl_tmp.unlink(missing_ok=True)
            except Exception:
                pass

        page.route("**/*", intercept_pdf_route)
        page.on("download", handle_download)

        def _check_captured(fallback_url: str) -> tuple[bool, str | None]:
            if is_valid_pdf_file(tmp_path):
                tmp_path.replace(dest)
                return True, (captured_pdf_url[0] if captured_pdf_url else fallback_url)
            return False, None

        # Build prioritized target list: PMC / EuropePMC / Repository mirrors FIRST, publisher URLs SECOND
        targets: list[str] = []
        if pmcid:
            targets.append(f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/pdf/")
            targets.append(f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/")
            targets.append(f"https://europepmc.org/articles/{pmcid}?pdf=render")

        repo_urls = [u for u in web_urls if u and _is_repo_or_mirror_url(u)]
        other_urls = [u for u in web_urls if u and not _is_repo_or_mirror_url(u)]
        for u in repo_urls + other_urls:
            if u not in targets:
                targets.append(u)

        last_err = "no public PDF found"
        try:
            for target_url in targets[:5]:
                low_t = target_url.lower()
                if any(bad in low_t for bad in ("optica.org", "10.60692/", "doi.org/10.1364/")):
                    continue
                try:
                    page.goto(target_url, wait_until="domcontentloaded", timeout=15_000)
                except Exception as nav_exc:
                    if "Download is starting" in str(nav_exc):
                        page.wait_for_timeout(2_500)
                    else:
                        last_err = f"headless_browser: {nav_exc}"
                        continue

                page.wait_for_timeout(2_000)
                ok_cap, cap_u = _check_captured(page.url)
                if ok_cap:
                    return True, cap_u, None

                final_url = page.url
                html = _safe_page_content(page)
                challenge_msg = _detect_challenge_wall(html, final_url)
                if challenge_msg:
                    last_err = f"headless_browser: {challenge_msg}"
                    continue

                # CloudPMC JS Proof-of-Work challenge ("Preparing to download...")
                if "pmc.ncbi.nlm.nih.gov" in final_url or "ncbi.nlm.nih.gov/pmc" in final_url:
                    saw_pow = "Preparing to download" in html
                    for _ in range(15):
                        ok_cap, cap_u = _check_captured(page.url)
                        if ok_cap:
                            return True, cap_u, None
                        cur_html = _safe_page_content(page, retries=2)
                        if cur_html:
                            if "Preparing to download" in cur_html:
                                saw_pow = True
                            elif saw_pow:
                                break
                        page.wait_for_timeout(1_000)
                    ok_cap, cap_u = _check_captured(page.url)
                    if ok_cap:
                        return True, cap_u, None
                    # Once PoW cookie is set, explicitly re-request the /pdf/ endpoint in the same session
                    if pmcid:
                        try:
                            page.goto(
                                f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/pdf/",
                                wait_until="domcontentloaded",
                                timeout=15_000,
                            )
                            page.wait_for_timeout(2_500)
                        except Exception:
                            page.wait_for_timeout(2_000)
                        ok_cap, cap_u = _check_captured(page.url)
                        if ok_cap:
                            return True, cap_u, None
                    if saw_pow:
                        last_err = f"headless_browser: CloudPMC PoW interstitial did not yield PDF at {final_url}"
                    html = _safe_page_content(page)

                # IEEE Xplore Gold OA: open stamp.jsp so its iframe triggers route interception on /ielx7/*.pdf
                ar_match = re.search(r"ieeexplore\.ieee\.org/(?:abstract/)?document/(\d+)", final_url)
                if not ar_match and "ieeexplore.ieee.org" in final_url:
                    ar_html_m = re.search(r'"arnumber"\s*:\s*"?(\d+)"?', html)
                    if ar_html_m:
                        ar_match = ar_html_m
                if ar_match:
                    stamp_url = f"https://ieeexplore.ieee.org/stamp/stamp.jsp?tp=&arnumber={ar_match.group(1)}"
                    try:
                        page.goto(stamp_url, wait_until="domcontentloaded", timeout=15_000)
                    except Exception:
                        pass
                    for _ in range(8):
                        ok_cap, cap_u = _check_captured(stamp_url)
                        if ok_cap:
                            return True, cap_u, None
                        page.wait_for_timeout(1_000)
                    html = _safe_page_content(page)
                    final_url = page.url

                pdf_links = _extract_pdf_links_from_html(html, final_url)
                for synth in _synthesize_publisher_pdf_urls(final_url, doi):
                    if synth not in pdf_links:
                        pdf_links.append(synth)
                for h in extra_pdf_hints or []:
                    if h not in pdf_links:
                        pdf_links.append(h)

                for link in pdf_links[:4]:
                    low_l = link.lower()
                    if any(bad in low_l for bad in ("optica.org", "10.60692/", "doi.org/10.1364/")):
                        continue
                    try:
                        try:
                            page.goto(link, wait_until="domcontentloaded", timeout=12_000)
                        except Exception as nav_exc:
                            if "Download is starting" not in str(nav_exc):
                                raise
                        page.wait_for_timeout(1_500)
                        if "pmc.ncbi.nlm.nih.gov" in page.url:
                            for _ in range(12):
                                ok_cap, cap_u = _check_captured(page.url)
                                if ok_cap:
                                    return True, cap_u, None
                                cur_html = _safe_page_content(page, retries=2)
                                if cur_html and "Preparing to download" not in cur_html:
                                    break
                                page.wait_for_timeout(1_000)
                        ok_cap, cap_u = _check_captured(page.url)
                        if ok_cap:
                            return True, cap_u, None
                    except Exception:
                        continue

            return False, None, last_err
        finally:
            tmp_path.unlink(missing_ok=True)
            try:
                page.close()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Pipeline: HTTP phase (parallel) -> browser phase (serial)
    # ------------------------------------------------------------------
    def _quarantine(self, path: Path, doi: str, tag: str) -> Path:
        """Move a wrong PDF into _rejected/ (never deleted)."""
        rejected = self.output_dir / "_rejected"
        rejected.mkdir(exist_ok=True)
        target = rejected / f"{sanitize_doi(doi)}__{tag}__{int(time.time())}.pdf"
        shutil.move(str(path), str(target))
        return target

    def _reject_if_wrong(self, dest: Path, paper: dict[str, Any], source: str) -> str | None:
        """If dest is clearly not this paper, move it to _rejected/ and return why."""
        check = verify_pdf(dest, paper["doi"], paper.get("title"))
        if check.verdict != WRONG:
            return None
        return f"wrong paper ({check.reason}) -> moved to {self._quarantine(dest, paper['doi'], source).name}"

    def _http_phase(self, paper: dict[str, Any]) -> tuple[DownloadResult, Discovery | None]:
        """Every non-browser strategy. Thread-safe; returns the discovery for reuse by the browser phase."""
        doi = paper["doi"]
        filename = f"{sanitize_doi(doi)}.pdf"
        dest = self.output_dir / filename
        if is_valid_pdf_file(dest) and not self._reject_if_wrong(dest, paper, "existing_file"):
            return DownloadResult(doi, "downloaded", paper.get("download_source") or "existing_file", filename,
                                  paper.get("pdf_url"), paper.get("openalex_id")), None

        disc = self._discover(paper)
        attempts: list[str] = []
        last_err: str | None = None

        def success(source: str, url: str | None) -> DownloadResult | None:
            """A PDF landed at dest: keep it only if it really is this paper."""
            nonlocal last_err
            reason = self._reject_if_wrong(dest, paper, source)
            if reason:
                attempts.append(f"-- {source}: {url} -> {reason}")
                last_err = f"{source}: {reason}"
                return None
            attempts.append(f"OK {source}: {url}")
            return DownloadResult(doi, "downloaded", source, filename, url, disc.work_id, attempts=attempts)

        for pmcid in disc.pmcids:  # PMC OA package (PDF, or .tar.gz with the PDF inside)
            got, href = self._download_pmc_oa_archive(pmcid, dest)
            if got and (res := success("pmc_oa_archive", href)):
                return res, disc

        for cand in disc.ordered():  # every candidate, best-ranked first
            referer = "https://europepmc.org/" if "europepmc.org" in cand.url else paper.get("landing_url")
            got, _code, err = self._download_pdf_to(cand.url, dest, referer=referer)
            if got:
                if res := success(cand.source, cand.url):
                    return res, disc
                continue
            attempts.append(f"-- {cand.source}: {cand.url} -> {err}")
            if err and not err.startswith("skipped"):
                last_err = f"{cand.source}: {err}"

        if self.openalex_api_key and disc.work_id and disc.has_content_pdf:  # OpenAlex cached-PDF API
            content_url = f"{OPENALEX_CONTENT}/{disc.work_id}.pdf"
            for attempt in range(2):
                got, code, err = self._download_pdf_to(
                    content_url, dest, params={"api_key": self.openalex_api_key}, track_host=False)
                if got:
                    if res := success("openalex_content_api", content_url):
                        return res, disc
                    break
                attempts.append(f"-- openalex_content_api: {content_url} -> {err}")
                if code == 429 and self.wait_on_rate_limit and attempt == 0:
                    time.sleep(310)
                    continue
                if code == 429:
                    return DownloadResult(doi, "rate_limited", openalex_id=disc.work_id, error=err,
                                          manual_url=self._pick_manual_url(paper, disc), attempts=attempts), disc
                last_err = f"openalex_content_api: {err}"
                break

        if disc.candidates:
            error = f"{len(disc.candidates)} candidates tried; last: {last_err}"
        else:
            error = last_err or "no usable open PDF link in any source (publisher-only or CAPTCHA-protected) - download manually"
        return DownloadResult(doi, "needs_manual", openalex_id=disc.work_id, error=error,
                              manual_url=self._pick_manual_url(paper, disc), attempts=attempts), disc

    def _browser_phase(self, paper: dict[str, Any], prior: DownloadResult, disc: Discovery) -> DownloadResult:
        """Headless Chromium across mirrors -> landing -> DOI. Must run on the thread that owns Playwright."""
        doi = paper["doi"]
        dest = self.output_dir / f"{sanitize_doi(doi)}.pdf"
        targets = [u for u in disc.landing_urls if _is_repo_or_mirror_url(u)]
        targets += [u for u in dict.fromkeys([paper.get("landing_url"), f"https://doi.org/{doi}", *disc.landing_urls])
                    if u and u not in targets]

        got, resolved_pdf, err = self._download_via_headless_browser(
            targets, dest, doi=doi, pmcid=disc.pmcids[0] if disc.pmcids else None,
            extra_pdf_hints=[c.url for c in disc.ordered()],
        )
        if got and (reason := self._reject_if_wrong(dest, paper, "headless_browser")):
            got, err = False, f"headless_browser: {reason} (from {resolved_pdf})"
        attempts = prior.attempts + [f"OK headless_browser: {resolved_pdf}" if got else f"-- headless_browser -> {err}"]
        if got:
            return DownloadResult(doi, "downloaded", "headless_browser", dest.name, resolved_pdf, disc.work_id,
                                  attempts=attempts)
        error = prior.error
        if err and err != "no public PDF found":
            error = f"{err} | {prior.error}" if prior.error else err
        return DownloadResult(doi, "needs_manual", openalex_id=disc.work_id, error=error,
                              manual_url=prior.manual_url, attempts=attempts)

    def download_one(self, paper: dict[str, Any]) -> DownloadResult:
        result, disc = self._http_phase(paper)
        if result.status == "needs_manual" and disc is not None and self.use_headless_browser:
            result = self._browser_phase(paper, result, disc)
        return result

    def _record(self, batch_name: str, r: DownloadResult) -> None:
        update_paper_status(
            batch_name, r.doi, download_status=r.status, download_source=r.source, local_file=r.local_file,
            pdf_url=r.pdf_url, openalex_id=r.openalex_id, error_message=r.error, manual_url=r.manual_url,
            attempt_log=json.dumps(r.attempts[-60:]) if r.attempts else None, db_path=self.db_path,
        )

    def run_batch(
        self,
        batch_name: str,
        *,
        statuses: list[str] | None = None,
        workers: int = 4,
        delay_seconds: float = 0.0,
        on_progress: Callable[[int, int, DownloadResult], None] | None = None,
    ) -> dict[str, int]:
        """Phase 1: HTTP strategies, `workers` papers in parallel. Phase 2: browser fallback, one at a time."""
        papers = fetch_batch_rows(batch_name, statuses=statuses or ["pending", "rate_limited"], db_path=self.db_path)
        done = 0

        def finish(result: DownloadResult) -> None:
            nonlocal done
            done += 1
            self._record(batch_name, result)
            if on_progress:
                on_progress(done, len(papers), result)

        needs_browser: list[tuple[dict[str, Any], DownloadResult, Discovery]] = []
        try:
            with ThreadPoolExecutor(max_workers=max(1, workers), thread_name_prefix="dl-paper") as pool:
                futures = {pool.submit(self._http_phase, p): p for p in papers}
                for fut in as_completed(futures):
                    paper = futures[fut]
                    try:
                        result, disc = fut.result()
                    except Exception as exc:
                        result, disc = DownloadResult(paper["doi"], "needs_manual", openalex_id=paper.get("openalex_id"),
                                                      error=f"unexpected_error: {_short(exc)}"), None
                    if result.status == "needs_manual" and disc is not None and self.use_headless_browser:
                        needs_browser.append((paper, result, disc))
                    else:
                        finish(result)

            for i, (paper, prior, disc) in enumerate(needs_browser):
                try:
                    result = self._browser_phase(paper, prior, disc)
                except Exception as exc:
                    prior.error = f"{prior.error} | browser unexpected_error: {_short(exc)}"
                    result = prior
                finish(result)
                if delay_seconds > 0 and i < len(needs_browser) - 1:
                    time.sleep(delay_seconds)
        finally:
            self.close()
        return batch_summary(batch_name, db_path=self.db_path)

    # ------------------------------------------------------------------
    # Manual assist: you download in your own browser, we verify + file it
    # ------------------------------------------------------------------
    def run_manual_assist(self, batch_name: str, *, browser_downloads_dir: Path | str | None = None) -> dict[str, int]:
        watch_dir = Path(browser_downloads_dir) if browser_downloads_dir else Path.home() / "Downloads"
        if not watch_dir.exists():
            raise FileNotFoundError(f"Browser downloads folder not found: {watch_dir}")

        remaining = fetch_batch_rows(batch_name, statuses=["needs_manual", "rate_limited", "pending"], db_path=self.db_path)
        print(f"\nFound {len(remaining)} papers remaining. Watching: {watch_dir}")
        for idx, paper in enumerate(remaining, start=1):
            doi = paper["doi"]
            url = paper.get("manual_url") or paper.get("landing_url") or f"https://doi.org/{doi}"
            dest = self.output_dir / f"{sanitize_doi(doi)}.pdf"
            print(f"[{idx}/{len(remaining)}] {doi} | {url}")
            print(f"  title: {(paper.get('title') or '?')[:110]}")
            if paper.get("error_message"):
                print(f"  why:   {paper['error_message'][:200]}")
            t0 = time.time()
            existing = {p.name for p in watch_dir.glob("*.pdf")}
            webbrowser.open_new_tab(url)

            while True:
                cmd = input("  -> Press [Enter] after saving PDF (or 's'=skip, 'r'=reopen, 'q'=quit): ").strip().lower()
                if cmd == "q":
                    return batch_summary(batch_name, db_path=self.db_path)
                if cmd == "r":
                    webbrowser.open_new_tab(url)
                    continue
                if cmd == "s":
                    update_paper_status(batch_name, doi, download_status="manual_unavailable",
                                        error_message="skipped_manual", db_path=self.db_path)
                    break

                for _ in range(10):  # wait for in-progress browser downloads to finish
                    if not any(watch_dir.glob("*.crdownload")) and not any(watch_dir.glob("*.part")):
                        break
                    time.sleep(0.5)
                new_pdfs = sorted((p for p in watch_dir.glob("*.pdf") if p.name not in existing or p.stat().st_mtime >= t0 - 2),
                                  key=lambda p: p.stat().st_mtime, reverse=True)
                pdf = next((p for p in new_pdfs if is_valid_pdf_file(p)), None)
                if not pdf:
                    print("  ! No new valid PDF detected in Downloads yet.")
                    continue

                check = verify_pdf(pdf, doi, paper.get("title"))
                print(f"  check: {check.verdict} - {check.reason}")
                if check.verdict == WRONG and input("  ! This doesn't look like the paper. Keep it anyway? [y/N]: ").strip().lower() != "y":
                    self._quarantine(pdf, doi, "manual")
                    existing.add(pdf.name)
                    print("  Moved to _rejected/. Save the right PDF and press Enter again.")
                    continue
                shutil.move(str(pdf), str(dest))
                update_paper_status(batch_name, doi, download_status="downloaded_manual", download_source="browser_assist",
                                    local_file=dest.name, error_message=None, db_path=self.db_path)
                print(f"  OK -> Saved as {dest}\n")
                break
        return batch_summary(batch_name, db_path=self.db_path)
