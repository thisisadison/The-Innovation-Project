"""Pluggable deterministic NMT translation engine with SQLite caching and scientific glossary protection."""

from __future__ import annotations

import html
import logging
import re
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import requests

from backend.config import Settings, get_settings
from backend.services.i18n.repository import (
    get_cached_translations,
    get_translation_cache_stats,
    upsert_translations,
)

logger = logging.getLogger(__name__)

# Canonical academic discipline / field glossary (OpenAlex top-level fields & publishing terms).
# Ensures deterministic, publication-accurate Chinese terminology without MT drift.
EXACT_GLOSSARY_EN_ZH: dict[str, str] = {
    "Agricultural and Biological Sciences": "农业与生物科学",
    "Arts and Humanities": "艺术与人文",
    "Biochemistry, Genetics and Molecular Biology": "生物化学、遗传学与分子生物学",
    "Biochemistry": "生物化学",
    "Business, Management and Accounting": "商业、管理与会计",
    "Chemical Engineering": "化学工程",
    "Chemistry": "化学",
    "Computer Science": "计算机科学",
    "Decision Sciences": "决策科学",
    "Dentistry": "口腔医学",
    "Earth and Planetary Sciences": "地球与行星科学",
    "Economics, Econometrics and Finance": "经济与金融",
    "Energy": "能源科学",
    "Engineering": "工程学",
    "Environmental Science": "环境科学",
    "Health Professions": "健康科学",
    "Immunology and Microbiology": "免疫学与微生物学",
    "Materials Science": "材料科学",
    "Mathematics": "数学",
    "Medicine": "医学",
    "Multidisciplinary": "交叉学科",
    "Neuroscience": "神经科学",
    "Nursing": "护理学",
    "Pharmacology, Toxicology and Pharmaceutics": "药理学、毒理学与药剂学",
    "Physics and Astronomy": "物理与天文学",
    "Psychology": "心理学",
    "Social Sciences": "社会科学",
    "Veterinary": "兽医学",
    "Life Science": "生命科学",
    "Life Sciences": "生命科学",
    "Physical Sciences": "物质科学",
    "Health Sciences": "健康科学",
    "Air Pollution": "大气污染",
    "Cancer/Oncology": "肿瘤/癌症",
    "COVID-19": "新冠疫情",
    "Environment Changes": "环境变化",
    "Nutrition": "营养学",
}

# Case-sensitive proper nouns / acronyms preserved intact through NMT calls
PROTECTED_TERMS: tuple[str, ...] = (
    "The Innovation",
    "Web of Science",
    "AlphaFold 3",
    "AlphaFold",
    "DeepSeek-R1",
    "DeepSeek",
    "CRISPR-Cas9",
    "CRISPR",
    "OpenAlex",
    "Scopus",
    "WeChat",
    "SCIE",
    "GPT-4",
    "GPTs",
    "LLMs",
    "LLM",
    "mRNA",
    "DNA",
    "RNA",
    "AI",
)

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
_ERROR_MARKERS = (
    "MYMEMORY WARNING",
    "QUERY LENGTH LIMIT",
    "INVALID LANGUAGE",
    "PLEASE SELECT TWO DISTINCT LANGUAGES",
    "NO QUERY SPECIFIED",
)


def resolve_active_provider(settings: Settings | None = None) -> str:
    """Resolve the active deterministic NMT provider from environment config."""
    cfg = settings or get_settings()
    mode = (cfg.translate_provider or "auto").strip().lower()
    if mode == "disabled":
        return "disabled"
    if mode == "azure":
        return "azure" if cfg.azure_translator_key else "disabled"
    if mode == "deepl":
        return "deepl" if cfg.deepl_api_key else "disabled"
    if mode == "mymemory":
        return "mymemory"
    # Default "auto": prefer highest-accuracy free-tier key if configured, else zero-key MyMemory
    if cfg.azure_translator_key:
        return "azure"
    if cfg.deepl_api_key:
        return "deepl"
    return "mymemory"


def get_i18n_status(conn: sqlite3.Connection, settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or get_settings()
    provider = resolve_active_provider(cfg)
    cache = get_translation_cache_stats(conn)
    return {
        "provider": provider,
        "configured_mode": cfg.translate_provider,
        "has_azure_key": bool(cfg.azure_translator_key),
        "has_deepl_key": bool(cfg.deepl_api_key),
        "has_polite_email": bool(cfg.translate_contact_email),
        "glossary_terms": len(EXACT_GLOSSARY_EN_ZH),
        "cache": cache,
    }


def _needs_translation(text: str, source_lang: str, target_lang: str) -> bool:
    """Skip empty strings, DOIs, pure numbers, or strings already in the target script."""
    s = text.strip()
    if not s or source_lang == target_lang:
        return False
    if _DOI_RE.match(s):
        return False
    if target_lang.startswith("zh"):
        # Skip strings with no Latin letters or already predominantly Chinese
        latin_cnt = len(_LATIN_RE.findall(s))
        cjk_cnt = len(_CJK_RE.findall(s))
        if latin_cnt == 0:
            return False
        if cjk_cnt > 0 and cjk_cnt >= latin_cnt:
            return False
    return True


def _protect_terms(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Replace brand names & scientific acronyms with opaque tokens before sending to NMT."""
    masked = text
    replacements: list[tuple[str, str]] = []
    for idx, term in enumerate(PROTECTED_TERMS):
        pattern = re.compile(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])")
        if pattern.search(masked):
            token = f"ZXQ{900 + idx}K"
            masked = pattern.sub(token, masked)
            replacements.append((token, term))
    return masked, replacements


def _restore_terms(text: str, replacements: list[tuple[str, str]]) -> str:
    restored = html.unescape(text).strip()
    for token, term in replacements:
        restored = re.sub(re.escape(token), term, restored, flags=re.IGNORECASE)
    return restored


def _is_valid_translation(source: str, translated: str | None) -> bool:
    if not translated:
        return False
    cleaned = translated.strip()
    if not cleaned:
        return False
    upper = cleaned.upper()
    if any(marker in upper for marker in _ERROR_MARKERS):
        return False
    # Reject HTML error pages or leftover placeholder corruption
    if "<html" in cleaned.lower() or "ZXQ9" in upper:
        return False
    return True


def _translate_via_azure(
    texts: list[str],
    source_lang: str,
    target_lang: str,
    cfg: Settings,
) -> dict[str, str]:
    """Microsoft Azure AI Translator v3.0 (F0 Free Tier: 2,000,000 chars/month)."""
    if not cfg.azure_translator_key or not texts:
        return {}
    azure_to = "zh-Hans" if target_lang.startswith("zh") else target_lang
    azure_from = "zh-Hans" if source_lang.startswith("zh") else source_lang
    url = f"{cfg.azure_translator_endpoint}/translate"
    headers = {
        "Ocp-Apim-Subscription-Key": cfg.azure_translator_key,
        "Ocp-Apim-Subscription-Region": cfg.azure_translator_region,
        "Content-Type": "application/json",
    }

    out: dict[str, str] = {}
    # Batch up to 40 items / ~8,000 chars per HTTP call
    batch: list[tuple[str, str, list[tuple[str, str]]]] = []
    batch_chars = 0

    def flush() -> None:
        nonlocal batch, batch_chars
        if not batch:
            return
        body = [{"text": masked} for _, masked, _ in batch]
        try:
            resp = requests.post(
                url,
                params={"api-version": "3.0", "from": azure_from, "to": azure_to},
                headers=headers,
                json=body,
                timeout=12,
            )
            resp.raise_for_status()
            payload = resp.json()
            if isinstance(payload, list) and len(payload) == len(batch):
                for (orig, _, repls), item in zip(batch, payload):
                    translations = item.get("translations") or []
                    if translations:
                        restored = _restore_terms(translations[0].get("text", ""), repls)
                        if _is_valid_translation(orig, restored):
                            out[orig] = restored
        except Exception as exc:
            logger.warning("Azure Translator batch failed: %s", exc)
        finally:
            batch = []
            batch_chars = 0

    for src in texts:
        masked, repls = _protect_terms(src)
        if batch and (len(batch) >= 40 or batch_chars + len(masked) > 8000):
            flush()
        batch.append((src, masked, repls))
        batch_chars += len(masked)
    flush()
    return out


def _translate_via_deepl(
    texts: list[str],
    source_lang: str,
    target_lang: str,
    cfg: Settings,
) -> dict[str, str]:
    """DeepL API v2 (Free tier keys ending in :fx get 500,000 chars/month free)."""
    if not cfg.deepl_api_key or not texts:
        return {}
    is_free = cfg.deepl_api_key.strip().endswith(":fx")
    url = "https://api-free.deepl.com/v2/translate" if is_free else "https://api.deepl.com/v2/translate"
    dl_target = "ZH-HANS" if target_lang.startswith("zh") else target_lang.upper()
    dl_source = source_lang.upper()
    headers = {
        "Authorization": f"DeepL-Auth-Key {cfg.deepl_api_key.strip()}",
        "Content-Type": "application/json",
    }

    out: dict[str, str] = {}
    for i in range(0, len(texts), 40):
        chunk = texts[i : i + 40]
        prepared = [(src, *_protect_terms(src)) for src in chunk]
        try:
            resp = requests.post(
                url,
                headers=headers,
                json={
                    "text": [masked for _, masked, _ in prepared],
                    "source_lang": dl_source,
                    "target_lang": dl_target,
                },
                timeout=15,
            )
            resp.raise_for_status()
            items = resp.json().get("translations") or []
            if len(items) == len(prepared):
                for (orig, _, repls), item in zip(prepared, items):
                    restored = _restore_terms(item.get("text", ""), repls)
                    if _is_valid_translation(orig, restored):
                        out[orig] = restored
        except Exception as exc:
            logger.warning("DeepL batch failed: %s", exc)
    return out


def _translate_via_mymemory(
    texts: list[str],
    source_lang: str,
    target_lang: str,
    cfg: Settings,
) -> dict[str, str]:
    """Free zero-key deterministic NMT fallback with fail-fast circuit breaker and time budget."""
    if not texts:
        return {}
    mm_src = "en" if source_lang.startswith("en") else source_lang
    mm_dst = "zh-CN" if target_lang.startswith("zh") else target_lang
    langpair = f"{mm_src}|{mm_dst}"
    stop_event = threading.Event()
    lock = threading.Lock()
    consecutive_errors = 0
    deadline = time.monotonic() + 6.0

    def fetch_one(src: str) -> tuple[str, str | None]:
        nonlocal consecutive_errors
        if stop_event.is_set() or time.monotonic() >= deadline:
            return src, None
        masked, repls = _protect_terms(src)
        # MyMemory enforces 500-byte single query cap; keep clean margin
        if len(masked.encode("utf-8")) > 480:
            return src, None
        params: dict[str, str] = {"q": masked, "langpair": langpair}
        if cfg.translate_contact_email:
            params["de"] = cfg.translate_contact_email
        try:
            resp = requests.get(
                "https://api.mymemory.translated.net/get",
                params=params,
                timeout=(2.5, 4.0),
            )
            if resp.status_code == 429:
                stop_event.set()
                return src, None
            resp.raise_for_status()
            data = resp.json()
            raw_trans = (data.get("responseData") or {}).get("translatedText") or ""
            if "MYMEMORY WARNING" in raw_trans.upper() or data.get("responseStatus") == 429:
                stop_event.set()
                return src, None
            with lock:
                consecutive_errors = 0
            restored = _restore_terms(raw_trans, repls)
            if _is_valid_translation(src, restored):
                return src, restored
        except Exception as exc:
            with lock:
                consecutive_errors += 1
                if consecutive_errors >= 2:
                    stop_event.set()
            logger.debug("MyMemory lookup failed for %r: %s", src[:40], exc)
        return src, None

    out: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for orig, trans in pool.map(fetch_one, texts):
            if trans:
                out[orig] = trans
    return out


def translate_batch(
    conn: sqlite3.Connection,
    texts: list[str],
    *,
    source_lang: str = "en",
    target_lang: str = "zh",
    settings: Settings | None = None,
) -> dict[str, Any]:
    """
    Resolve a batch of dynamic strings deterministically:
      1. SQLite translation_cache (including pinned editorial overrides — 0 ms)
      2. Canonical scientific glossary (exact match)
      3. Active deterministic NMT provider (Azure F0 -> DeepL Free -> MyMemory zero-key)
    All newly translated items are persisted into SQLite so every term is translated at most once.
    """
    cfg = settings or get_settings()
    src_lang = (source_lang or "en").strip().lower()
    dst_lang = (target_lang or "zh").strip().lower()
    provider = resolve_active_provider(cfg)

    unique_texts = [t for t in dict.fromkeys(texts) if isinstance(t, str) and t.strip()]
    translations: dict[str, str] = {}
    if not unique_texts:
        return {
            "provider": provider,
            "source_lang": src_lang,
            "target_lang": dst_lang,
            "translations": {},
            "cache_hits": 0,
            "glossary_hits": 0,
            "api_translated": 0,
        }

    # 1. Persistent SQLite cache (overrides always win!)
    cached = get_cached_translations(conn, unique_texts, source_lang=src_lang, target_lang=dst_lang)
    translations.update(cached)
    cache_hits = len(cached)

    # 2. Exact scientific glossary + pass-through non-translatable strings
    glossary_hits = 0
    to_fetch: list[str] = []
    for text in unique_texts:
        if text in translations:
            continue
        if not _needs_translation(text, src_lang, dst_lang):
            translations[text] = text
            continue
        if src_lang == "en" and dst_lang.startswith("zh") and text in EXACT_GLOSSARY_EN_ZH:
            translations[text] = EXACT_GLOSSARY_EN_ZH[text]
            glossary_hits += 1
            continue
        to_fetch.append(text)

    # 3. Call deterministic NMT provider for genuine misses
    api_results: dict[str, str] = {}
    if to_fetch and provider != "disabled":
        if provider == "azure":
            api_results = _translate_via_azure(to_fetch, src_lang, dst_lang, cfg)
        elif provider == "deepl":
            api_results = _translate_via_deepl(to_fetch, src_lang, dst_lang, cfg)
        elif provider == "mymemory":
            api_results = _translate_via_mymemory(to_fetch, src_lang, dst_lang, cfg)

        if api_results:
            upsert_translations(
                conn,
                api_results,
                source_lang=src_lang,
                target_lang=dst_lang,
                provider=provider,
                is_override=False,
            )
            translations.update(api_results)

    # 4. Graceful fallback: never fail UI if offline or rate-limited; do NOT cache failures
    for text in to_fetch:
        translations.setdefault(text, text)

    return {
        "provider": provider,
        "source_lang": src_lang,
        "target_lang": dst_lang,
        "translations": translations,
        "cache_hits": cache_hits,
        "glossary_hits": glossary_hits,
        "api_translated": len(api_results),
    }
