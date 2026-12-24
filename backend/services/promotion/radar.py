"""Live Promotion Radar: Altmetric Explorer mentions + official science media RSS -> catalog matcher."""

from __future__ import annotations

import logging
import math
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

import requests

from backend.config import get_settings
from backend.db.database import get_connection, init_db
from backend.services.promotion.altmetric import (
    AltmetricAuthError,
    AltmetricRateLimited,
    fetch_explorer_mentions,
)
from backend.services.publications.analytics import DashboardFilter

logger = logging.getLogger(__name__)

MEDIA_FEEDS: list[dict[str, str]] = [
    {"key": "nature", "name": "Nature", "url": "https://www.nature.com/nature.rss"},
    {"key": "science", "name": "Science News", "url": "https://www.science.org/rss/news_current.xml"},
    {"key": "sciencedaily", "name": "ScienceDaily", "url": "https://www.sciencedaily.com/rss/top/science.xml"},
    {"key": "phys_org", "name": "Phys.org", "url": "https://phys.org/rss-feed/breaking/"},
    {"key": "medicalxpress", "name": "MedicalXpress", "url": "https://medicalxpress.com/rss-feed/breaking/"},
    {"key": "mit_tr", "name": "MIT Tech Review", "url": "https://www.technologyreview.com/feed/"},
]

_HTML_RE = re.compile(r"<[^>]+>")
_TOKEN_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9\-]{2,}")

# Thorough English + generic academic stopwords so headline matching stays high-signal
_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "from", "this", "are", "was", "were", "have", "has", "had",
        "not", "but", "what", "all", "can", "into", "over", "more", "than", "about", "after", "before",
        "between", "through", "during", "without", "within", "under", "across", "against", "among",
        "toward", "towards", "using", "used", "use", "via", "new", "novel", "first", "high", "low",
        "large", "small", "long", "short", "early", "late", "could", "may", "might", "will", "would",
        "should", "how", "why", "when", "where", "which", "who", "their", "there", "these", "those",
        "they", "its", "our", "your", "also", "most", "some", "such", "many", "much", "very", "just",
        "only", "even", "both", "each", "other", "another", "between", "while", "since", "because",
        "like", "make", "makes", "made", "find", "finds", "found", "show", "shows", "shown", "reveal",
        "reveals", "revealed", "suggest", "suggests", "study", "studies", "research", "researchers",
        "paper", "report", "reports", "science", "scientific", "scientist", "scientists", "method",
        "methods", "approach", "approaches", "model", "models", "data", "analysis", "results", "system",
        "systems", "based", "level", "levels", "rate", "rates", "effect", "effects", "impact", "impacts",
        "risk", "risks", "factor", "factors", "role", "roles", "potential", "evidence", "towards",
        "toward", "current", "future", "global", "world", "human", "humans", "people", "years", "year",
        "month", "months", "week", "weeks", "days", "day", "time", "times", "help", "helps", "better",
        "higher", "lower", "faster", "slower", "change", "changes", "changing", "increase", "increases",
        "increased", "decrease", "decreased", "improve", "improves", "improved", "enhanced", "develop",
        "develops", "developed", "development", "challenge", "challenges", "review", "perspective",
        "nature", "news", "briefing", "daily", "podcasts", "podcast", "correction", "editorial",
        "author", "authors", "journal", "university", "college", "team", "group", "work", "works",
        "way", "ways", "life", "state", "states", "case", "cases", "type", "types", "form", "forms",
        "part", "parts", "power", "energy", "cell", "cells", "control", "process", "processes",
        "discovery", "breakthrough", "scientists", "finds", "could", "linked", "turns", "gets", "look",
        "inside", "behind", "next", "real", "open", "single", "multi", "two", "three", "four", "five",
        "million", "billion", "percent", "major", "common", "simple", "complex", "strong", "weak",
        "natural", "artificial", "general", "special", "specific", "direct", "indirect", "novel",
        "toward", "design", "structure", "property", "properties", "performance", "function", "functions",
        "mechanism", "mechanisms", "activity", "response", "responses", "growth", "health", "disease",
        "diseases", "clinical", "patient", "patients", "treatment", "therapy", "drug", "drugs",
        "platform", "platforms", "launching", "trusted", "standard", "standards", "access", "phase",
        "trial", "trials", "strategy", "strategies", "light", "dark", "natural", "experimental",
        "detect", "detected", "undetected", "helps", "global", "ready", "make", "making", "hard",
        "future", "bright", "images", "first", "offers", "preventing", "engineered", "engineer",
        "editorial", "commentary", "insights", "overview", "update", "series", "framework", "pathway",
        "pathways", "target", "targets", "effects", "factors", "causes", "linked", "shows", "show",
        "found", "finds", "using", "towards", "toward", "materials", "material", "device", "devices",
    }
)

# High-frequency academic/method bigrams that shouldn't trigger a standalone match without another shared term
_GENERIC_BIGRAMS = frozenset(
    {
        "machine learning", "deep learning", "artificial intelligence", "neural network",
        "neural networks", "language model", "language models", "public health", "climate change",
        "human health", "immune response", "risk factor", "phase trial", "long term", "high performance",
        "energy storage", "renewable energy", "real world", "real time", "single cell", "data driven",
        "cell therapy", "drug discovery", "mental health", "brain function", "water quality",
        "cancer cells", "tumor cells", "stem cells", "solid state", "quantum computing",
    }
)

# Short domain acronyms worth keeping if lowercase matches exactly (uppercased in source)
_SHORT_KEEP = frozenset({"ai", "ml", "llm", "llms", "rna", "dna", "mrna", "crispr", "car", "t", "glp", "pfas", "ev", "evs", "co2", "ch4", "h2", "mri", "pet", "ecg", "eeg", "mof", "led", "gpu", "qpu"})


def _strip_html(raw: str | None, max_len: int = 320) -> str:
    if not raw:
        return ""
    txt = re.sub(r"\s+", " ", unescape(_HTML_RE.sub(" ", raw))).strip()
    if len(txt) > max_len:
        return txt[: max_len - 1].rstrip() + "…"
    return txt


def _parse_feed_datetime(raw: str | None) -> str:
    if not raw:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    s = raw.strip()
    try:
        dt = parsedate_to_datetime(s)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc)
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        pass
    norm = s.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(norm)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc)
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s[:19], fmt).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if "}" in tag else tag.lower()


def parse_rss_xml(xml_text: str, *, source_key: str, source_name: str, max_items: int = 25) -> list[dict[str, Any]]:
    """Parse RSS 2.0, RDF (RSS 1.0, e.g. Nature), and Atom feeds with stdlib ElementTree."""
    items: list[dict[str, Any]] = []
    try:
        root = ET.fromstring(xml_text.strip())
    except ET.ParseError as exc:
        logger.warning("RSS XML parse error for %s: %s", source_key, exc)
        return items

    for elem in root.iter():
        tag = _local_tag(elem.tag)
        if tag not in ("item", "entry"):
            continue
        title = ""
        link = ""
        summary = ""
        pub_raw = ""
        for child in elem:
            ctag = _local_tag(child.tag)
            if ctag == "title" and not title:
                title = _strip_html(child.text, max_len=240)
            elif ctag == "link" and not link:
                href = (child.attrib.get("href") or "").strip()
                link = href or (child.text or "").strip()
            elif ctag in ("description", "summary", "content") and not summary:
                summary = _strip_html(child.text, max_len=300)
            elif ctag in ("pubdate", "date", "published", "updated") and not pub_raw:
                pub_raw = (child.text or "").strip()

        if not title or not link or not link.startswith("http"):
            continue
        # Skip noisy Nature corrections / author notices
        if re.match(r"^(?:author correction|publisher correction|retraction note|editorial note|daily briefing):", title, re.IGNORECASE):
            continue
        items.append(
            {
                "source_key": source_key,
                "source_name": source_name,
                "title": title,
                "summary": summary or None,
                "url": link,
                "published_at": _parse_feed_datetime(pub_raw),
            }
        )
        if len(items) >= max_items:
            break
    return items


def fetch_media_headlines(*, max_per_feed: int = 25, timeout: int = 12) -> tuple[list[dict[str, Any]], list[str]]:
    """Fetch headlines across all configured official science media RSS feeds."""
    all_items: list[dict[str, Any]] = []
    errors: list[str] = []
    session = requests.Session()
    headers = {"User-Agent": "Mozilla/5.0 (compatible; TheInnovationDashboard/1.0)"}
    for feed in MEDIA_FEEDS:
        try:
            resp = session.get(feed["url"], headers=headers, timeout=timeout)
            resp.raise_for_status()
            parsed = parse_rss_xml(
                resp.text,
                source_key=feed["key"],
                source_name=feed["name"],
                max_items=max_per_feed,
            )
            all_items.extend(parsed)
        except Exception as exc:
            msg = f"{feed['name']}: {exc}"
            logger.warning("Failed fetching RSS feed %s", msg)
            errors.append(msg)
    return all_items, errors


def _tokenize_specific(text: str) -> list[str]:
    if not text:
        return []
    tokens: list[str] = []
    # Capture alphanumeric scientific tokens including hyphenated compounds
    for raw in _TOKEN_RE.findall(text):
        low = raw.lower().strip("-")
        if low.isdigit():
            continue
        if len(low) < 4 and low not in _SHORT_KEEP:
            continue
        if low in _STOPWORDS:
            continue
        tokens.append(low)
    return tokens


def _bigrams(tokens: list[str]) -> set[str]:
    return {f"{tokens[i]} {tokens[i + 1]}" for i in range(len(tokens) - 1)}


def _build_journal_filter_sql(flt: DashboardFilter | None) -> tuple[str, list[Any]]:
    clauses = ["p.is_planned = 0"]
    params: list[Any] = []
    if flt:
        if flt.journals:
            placeholders = ",".join("?" for _ in flt.journals)
            clauses.append(f"(j.short_code IN ({placeholders}) OR j.name IN ({placeholders}))")
            params.extend(flt.journals)
            params.extend(flt.journals)
        if flt.macro_category:
            clauses.append("p.macro_category = ?")
            params.append(flt.macro_category)
    return " AND ".join(clauses), params


def sync_radar_data(
    db_path: Path | str | None = None,
    *,
    include_mentions: bool = True,
    include_headlines: bool = True,
) -> dict[str, Any]:
    """Refresh live Altmetric Explorer mentions + official science media RSS headlines."""
    settings = get_settings()
    target = Path(db_path) if db_path is not None else settings.db_path
    init_db(target)

    mentions_saved = 0
    mentions_error: str | None = None
    capped_queries: list[str] = []
    headlines_saved = 0
    feed_errors: list[str] = []

    if include_mentions and settings.altmetric_api_key and settings.altmetric_api_secret:
        try:
            raw_mentions = fetch_explorer_mentions(
                settings.altmetric_api_key,
                settings.altmetric_api_secret,
                timeframe="1m",
                max_pages_per_query=15,
                capped=capped_queries,
            )
            with get_connection(target) as conn:
                aid_to_doi = {
                    int(r["altmetric_id"]): r["doi"]
                    for r in conn.execute(
                        "SELECT altmetric_id, doi FROM promo_altmetric WHERE altmetric_id IS NOT NULL"
                    ).fetchall()
                }
                conn.executemany(
                    """
                    INSERT INTO promo_live_mentions (
                        mention_id, altmetric_id, doi, post_type, category,
                        posted_on, title, summary, url, author_name, sentiment, fetched_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
                    ON CONFLICT(mention_id) DO UPDATE SET
                        altmetric_id = excluded.altmetric_id,
                        doi = COALESCE(excluded.doi, promo_live_mentions.doi),
                        post_type = excluded.post_type,
                        category = excluded.category,
                        posted_on = excluded.posted_on,
                        title = excluded.title,
                        summary = excluded.summary,
                        url = excluded.url,
                        author_name = COALESCE(excluded.author_name, promo_live_mentions.author_name),
                        sentiment = excluded.sentiment,
                        fetched_at = datetime('now')
                    """,
                    [
                        (
                            m["mention_id"],
                            m["altmetric_id"],
                            aid_to_doi.get(m["altmetric_id"]) if m["altmetric_id"] is not None else None,
                            m["post_type"],
                            m["category"],
                            m["posted_on"],
                            m["title"],
                            m["summary"],
                            m["url"],
                            m["author_name"],
                            m["sentiment"],
                        )
                        for m in raw_mentions
                    ],
                )
                conn.execute(
                    "DELETE FROM promo_live_mentions WHERE posted_on < datetime('now', '-45 days')"
                )
                conn.commit()
            mentions_saved = len(raw_mentions)
        except (AltmetricRateLimited, AltmetricAuthError) as exc:
            mentions_error = str(exc)
        except Exception as exc:
            mentions_error = str(exc)[:300]
            logger.warning("Failed syncing Altmetric live mentions: %s", exc)
    elif include_mentions:
        mentions_error = "not_configured"

    if include_headlines:
        headlines, feed_errors = fetch_media_headlines(max_per_feed=25)
        if headlines:
            with get_connection(target) as conn:
                conn.executemany(
                    """
                    INSERT INTO promo_media_headlines (
                        source_key, source_name, title, summary, url, published_at, fetched_at
                    ) VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
                    ON CONFLICT(url) DO UPDATE SET
                        title = excluded.title,
                        summary = excluded.summary,
                        published_at = excluded.published_at,
                        fetched_at = datetime('now')
                    """,
                    [
                        (
                            h["source_key"],
                            h["source_name"],
                            h["title"],
                            h["summary"],
                            h["url"],
                            h["published_at"],
                        )
                        for h in headlines
                    ],
                )
                conn.execute(
                    "DELETE FROM promo_media_headlines WHERE published_at < datetime('now', '-21 days')"
                )
                conn.commit()
            headlines_saved = len(headlines)

    return {
        "mentions_saved": mentions_saved,
        "mentions_error": mentions_error,
        # True when Altmetric had more mentions than the page limit lets us fetch
        "mentions_capped": bool(capped_queries),
        "headlines_saved": headlines_saved,
        "feed_errors": feed_errors,
    }


def match_headlines_to_catalog(
    headlines: list[dict[str, Any]],
    papers: list[dict[str, Any]],
    *,
    max_headlines: int = 15,
    max_papers_per_headline: int = 3,
) -> list[dict[str, Any]]:
    """Strict IDF + bigram matcher linking breaking science headlines to existing catalog papers."""
    if not headlines or not papers:
        return []

    n_docs = len(papers)
    df: Counter[str] = Counter()
    paper_tokens: list[set[str]] = []
    paper_bigrams: list[set[str]] = []
    inv_index: dict[str, list[int]] = defaultdict(list)

    for idx, p in enumerate(papers):
        toks_list = _tokenize_specific(f"{p.get('title') or ''} {p.get('primary_topic_name') or ''}")
        tok_set = set(toks_list)
        bg_set = _bigrams(toks_list)
        paper_tokens.append(tok_set)
        paper_bigrams.append(bg_set)
        for tok in tok_set:
            df[tok] += 1
            inv_index[tok].append(idx)

    # Very common catalog terms (>8% of papers) are too generic for headline newsjacking
    max_df = max(25, int(n_docs * 0.08))
    idf = {tok: math.log((n_docs + 1) / (cnt + 1)) + 1.0 for tok, cnt in df.items()}

    matched_out: list[dict[str, Any]] = []
    for h in headlines:
        h_toks_list = _tokenize_specific(h.get("title") or "")
        h_summary_toks = _tokenize_specific(h.get("summary") or "")
        h_title_set = set(h_toks_list)
        h_title_bg = _bigrams(h_toks_list)
        h_all_set = h_title_set | set(h_summary_toks[:20])

        # Candidate papers must share at least one specific (low-DF) token from the headline title
        cand_hits: Counter[int] = Counter()
        for tok in h_title_set:
            if tok not in inv_index or df[tok] > max_df:
                continue
            for pidx in inv_index[tok]:
                cand_hits[pidx] += 1

        scored_papers: list[tuple[float, list[str], dict[str, Any]]] = []
        for pidx, _cnt in cand_hits.items():
            p_toks = paper_tokens[pidx]
            shared_title = [t for t in (h_title_set & p_toks) if df.get(t, 99999) <= max_df]
            shared_bg_all = sorted(h_title_bg & paper_bigrams[pidx])
            shared_bg = [bg for bg in shared_bg_all if bg not in _GENERIC_BIGRAMS]
            shared_extra = [t for t in ((h_all_set - h_title_set) & p_toks) if df.get(t, 99999) <= max_df]

            if not shared_title:
                continue
            title_idf = sum(idf.get(t, 1.0) for t in shared_title)
            extra_idf = sum(idf.get(t, 1.0) * 0.45 for t in shared_extra[:3])
            total_score = title_idf + extra_idf + len(shared_bg) * 3.5 + (len(shared_bg_all) - len(shared_bg)) * 1.2

            # Strict threshold: avoid noisy generic-word or generic-method matches
            strong_bigram = len(shared_bg) >= 1 and total_score >= 10.5
            strong_multi = len(shared_title) >= 2 and title_idf >= 11.2
            if not (strong_bigram or strong_multi):
                continue

            terms: list[str] = []
            for bg in shared_bg[:2]:
                terms.append(bg)
            for tok in sorted(shared_title, key=lambda x: idf.get(x, 0.0), reverse=True):
                if not any(tok in t for t in terms):
                    terms.append(tok)
                if len(terms) >= 4:
                    break

            p = papers[pidx]
            tie_bonus = min(1.5, math.log1p(int(p.get("cited_by_count") or 0)) * 0.25)
            scored_papers.append((total_score + tie_bonus, terms, p))

        if not scored_papers:
            continue
        scored_papers.sort(key=lambda x: (x[0], x[2].get("issue_date") or ""), reverse=True)
        top_matches = []
        best_terms: list[str] = []
        for sc, terms, p in scored_papers[:max_papers_per_headline]:
            if not best_terms:
                best_terms = terms
            top_matches.append(
                {
                    "doi": p["doi"],
                    "title": p["title"],
                    "journal_code": p["journal_code"],
                    "is_flagship": bool(p["is_flagship"]),
                    "issue_date": p["issue_date"],
                    "cited_by_count": int(p.get("cited_by_count") or 0),
                    "wechat_status": p["wechat_status"],
                    "score": round(sc, 1),
                    "matched_terms": terms,
                }
            )
        matched_out.append(
            {
                "source_key": h["source_key"],
                "source_name": h["source_name"],
                "title": h["title"],
                "summary": h.get("summary") or "",
                "url": h["url"],
                "published_at": h["published_at"],
                "matched_terms": best_terms,
                "best_score": top_matches[0]["score"],
                "papers": top_matches,
            }
        )

    matched_out.sort(key=lambda x: (x["published_at"] or "", x["best_score"]), reverse=True)
    return matched_out[:max_headlines]


def get_radar_payload(
    conn: sqlite3.Connection,
    flt: DashboardFilter | None = None,
    *,
    days: int = 7,
    category: str = "all",
    source: str = "all",
    page: int = 1,
    page_size: int = 12,
) -> dict[str, Any]:
    """Build combined KPIs + paginated Live Mentions + matched Science Media Headlines."""
    where_j, j_params = _build_journal_filter_sql(flt)
    days = days if days in (1, 7, 30) else 7
    cat_norm = (category or "all").strip().lower()
    src_norm = (source or "all").strip().lower()

    # Check if tables exist gracefully
    has_mentions_tbl = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='promo_live_mentions'"
    ).fetchone()
    if not has_mentions_tbl:
        return {
            "kpis": {
                "mentions_24h": 0,
                "mentions_7d": 0,
                "mentions_30d": 0,
                "news_policy_7d": 0,
                "buzzing_unpromoted_7d": 0,
                "matched_headlines_count": 0,
            },
            "mentions": {"total": 0, "page": 1, "total_pages": 1, "items": []},
            "headlines": {"total": 0, "available_sources": [], "items": []},
            "last_fetched": None,
        }

    # Resolve mentions joined to our catalog (deduped to 1 row per mention_id)
    mentions_base_sql = f"""
        WITH pub_map AS (
            SELECT LOWER(TRIM(p.doi)) AS doi,
                   p.title AS paper_title,
                   p.issue_date,
                   p.wechat_status,
                   j.short_code AS journal_code,
                   j.is_flagship
            FROM publications p
            JOIN journals j ON j.id = p.journal_id
            WHERE {where_j} AND p.doi IS NOT NULL AND p.doi != ''
            GROUP BY LOWER(TRIM(p.doi))
        )
        SELECT m.mention_id, m.altmetric_id, COALESCE(m.doi, pa.doi) AS doi,
               m.post_type, m.category, m.posted_on, m.title, m.summary,
               m.url, m.author_name, m.sentiment,
               pm.paper_title, pm.journal_code, pm.is_flagship, pm.issue_date, pm.wechat_status
        FROM promo_live_mentions m
        LEFT JOIN promo_altmetric pa ON pa.altmetric_id = m.altmetric_id AND m.altmetric_id IS NOT NULL
        JOIN pub_map pm ON pm.doi = COALESCE(m.doi, pa.doi)
    """
    all_rows = [dict(r) for r in conn.execute(mentions_base_sql, j_params).fetchall()]

    now = datetime.now(timezone.utc)
    cut_24h = (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
    cut_7d = (now - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
    cut_30d = (now - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
    cut_sel = cut_24h if days == 1 else (cut_7d if days == 7 else cut_30d)

    m_24h = sum(1 for r in all_rows if r["posted_on"] >= cut_24h)
    rows_7d = [r for r in all_rows if r["posted_on"] >= cut_7d]
    m_7d = len(rows_7d)
    m_30d = sum(1 for r in all_rows if r["posted_on"] >= cut_30d)
    news_policy_7d = sum(
        1 for r in rows_7d if r["category"] in ("news", "policy_patent") or r["post_type"] == "blog"
    )
    buzzing_unpromoted_7d = len(
        {r["doi"] for r in rows_7d if r["doi"] and r["wechat_status"] != "promoted"}
    )
    # The same three counts for the window picked on the page (24h / 7d / 30d)
    rows_sel = [r for r in all_rows if r["posted_on"] >= cut_sel]
    news_policy_sel = sum(
        1 for r in rows_sel if r["category"] in ("news", "policy_patent") or r["post_type"] == "blog"
    )
    buzzing_unpromoted_sel = len(
        {r["doi"] for r in rows_sel if r["doi"] and r["wechat_status"] != "promoted"}
    )

    filtered_mentions = [
        r for r in all_rows
        if r["posted_on"] >= cut_sel and (cat_norm == "all" or r["category"] == cat_norm)
    ]
    filtered_mentions.sort(key=lambda r: r["posted_on"], reverse=True)
    total_m = len(filtered_mentions)
    total_pages = max(1, math.ceil(total_m / page_size))
    cur_page = max(1, min(page, total_pages))
    start = (cur_page - 1) * page_size
    page_mentions = filtered_mentions[start : start + page_size]

    # Headlines -> Catalog Matcher
    cut_h = (now - timedelta(days=14)).strftime("%Y-%m-%d %H:%M:%S")
    raw_headlines = [
        dict(r)
        for r in conn.execute(
            """
            SELECT source_key, source_name, title, summary, url, published_at
            FROM promo_media_headlines
            WHERE published_at >= ?
            ORDER BY published_at DESC
            """,
            (cut_h,),
        ).fetchall()
    ]
    papers_sql = f"""
        SELECT LOWER(TRIM(p.doi)) AS doi, p.title, p.issue_date, p.wechat_status,
               j.short_code AS journal_code, j.is_flagship,
               COALESCE(pc.cited_by_count, 0) AS cited_by_count,
               pc.topic_name AS primary_topic_name
        FROM publications p
        JOIN journals j ON j.id = p.journal_id
        LEFT JOIN publication_citations pc ON pc.doi = LOWER(TRIM(p.doi))
        WHERE {where_j} AND p.doi IS NOT NULL AND p.doi != ''
    """
    catalog_papers = [dict(r) for r in conn.execute(papers_sql, j_params).fetchall()]
    all_matched = match_headlines_to_catalog(raw_headlines, catalog_papers, max_headlines=40)

    src_counts: Counter[tuple[str, str]] = Counter()
    for hm in all_matched:
        src_counts[(hm["source_key"], hm["source_name"])] += 1
    available_sources = [
        {"key": k, "name": n, "count": cnt}
        for (k, n), cnt in sorted(src_counts.items(), key=lambda x: (-x[1], x[0][1]))
    ]
    filtered_headlines = (
        all_matched if src_norm == "all" else [h for h in all_matched if h["source_key"] == src_norm]
    )[:15]

    last_m = conn.execute("SELECT MAX(fetched_at) FROM promo_live_mentions").fetchone()[0]
    last_h = conn.execute("SELECT MAX(fetched_at) FROM promo_media_headlines").fetchone()[0]
    last_fetched = max([x for x in (last_m, last_h) if x], default=None)

    return {
        "kpis": {
            "mentions_24h": m_24h,
            "mentions_7d": m_7d,
            "mentions_30d": m_30d,
            "news_policy_7d": news_policy_7d,
            "buzzing_unpromoted_7d": buzzing_unpromoted_7d,
            "window_days": days,
            "mentions_window": len(rows_sel),
            "news_policy_window": news_policy_sel,
            "buzzing_unpromoted_window": buzzing_unpromoted_sel,
            "matched_headlines_count": len(all_matched),
        },
        "mentions": {
            "total": total_m,
            "page": cur_page,
            "total_pages": total_pages,
            "items": page_mentions,
        },
        "headlines": {
            "total": len(filtered_headlines),
            "total_all": len(all_matched),
            "raw_count": len(raw_headlines),
            "available_sources": available_sources,
            "items": filtered_headlines,
        },
        "last_fetched": last_fetched,
    }
