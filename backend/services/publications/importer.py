"""Parser and SQLite importer for The Innovation master publications Excel workbook."""

from __future__ import annotations

import datetime as dt
import html
import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import openpyxl

from backend.db.database import get_connection, init_db
from backend.services.publications.repository import clear_publication_data

VOL_RE = re.compile(r"^Volume\s*(\d+)", re.IGNORECASE)
ISSUE_RE = re.compile(r"^Issue\s*(\d+)", re.IGNORECASE)
VC_CODE_RE = re.compile(r"^([IVX]+)-(\d+)$")
HTML_TAG_RE = re.compile(r"<[^>]+>")
JOURNAL_CODE_RE = re.compile(r"^(.*?)\s*\(([A-Z]{2,8})\)\s*$")
VC_NAME_ZH_RE = re.compile(r"^(.*?)\s*\(([^)]+)\)\s*$")
COLLECTING_DATE_RE = re.compile(r"Collecting\s+Date\s*:\s*([0-9-]+)", re.IGNORECASE)

DEFAULT_JOURNAL_CODES: dict[str, str] = {
    "The Innovation": "XINN",
    "The Innovation Life": "TIL",
    "The Innovation Geoscience": "TIG",
    "The Innovation Materials": "TIMS",
    "The Innovation Medicine": "TIME",
    "The Innovation Energy": "TIE",
    "The Innovation Informatics": "TII",
    "The Innovation Drug Discovery": "TIDD",
    "The Innovation Oncology": "TIO",
    "The Innovation Nutrition": "TIN",
    "The Innovation Water": "TIW",
    "The Innovation Neurology": "TINE",
    "The Innovation Insights": "TIIS",
    "The Innovation Physics": "TIP",
    "The Innovation Reviews": "TIRV",
}

CATEGORY_ALIASES: dict[str, str] = {
    "reprot": "Report",
    "report": "Report",
    "article": "Article",
    "review": "Review",
    "deep review": "Deep Review",
    "evidence review": "Evidence Review",
    "express review": "Express Review",
    "methods review": "Methods Review",
    "roadmap": "Roadmap",
    "commentary": "Commentary",
    "editorial": "Editorial",
    "letter": "Letter",
    "correspondence": "Correspondence",
    "perspective": "Perspective",
    "perspectives": "Perspective",
    "news & buzz": "News & Buzz",
    "news & buzzs": "News & Buzz",
    "news": "News & Buzz",
    "out-of-the-box": "Out-of-the-Box",
    "out-of-box": "Out-of-the-Box",
    "outbox": "Out-of-the-Box",
    "guideline": "Guideline",
    "guideline snapshot": "Guideline Snapshot",
    "inauguration": "Inauguration",
    "translational patent": "Translational Patent",
    "illustration": "Illustration",
    "obituary": "Obituary",
    "innovation points": "Innovation Points",
    "legend": "Legend",
    "istory": "Istory",
}

MACRO_CATEGORY_MAP: dict[str, str] = {
    "Article": "Original Research",
    "Report": "Original Research",
    "Letter": "Original Research",
    "Review": "Review & Synthesis",
    "Deep Review": "Review & Synthesis",
    "Evidence Review": "Review & Synthesis",
    "Express Review": "Review & Synthesis",
    "Methods Review": "Review & Synthesis",
    "Roadmap": "Review & Synthesis",
    "Guideline": "Review & Synthesis",
    "Guideline Snapshot": "Review & Synthesis",
    "Commentary": "Opinion & Commentary",
    "Perspective": "Opinion & Commentary",
    "Editorial": "Opinion & Commentary",
    "Correspondence": "Opinion & Commentary",
    "Out-of-the-Box": "Opinion & Commentary",
    "Inauguration": "Opinion & Commentary",
    "News & Buzz": "News & Features",
    "Illustration": "News & Features",
    "Translational Patent": "News & Features",
    "Innovation Points": "News & Features",
    "Legend": "News & Features",
    "Istory": "News & Features",
    "Obituary": "News & Features",
}

DISCIPLINE_CANONICAL: dict[str, str] = {
    "生命": "Life Science",
    "生命科学": "Life Science",
    "life science": "Life Science",
    "life sciences": "Life Science",
    "生物": "Life Science",
    "医学": "Medicine",
    "medicine": "Medicine",
    "临床医学": "Clinical Medicine",
    "clinical medicine": "Clinical Medicine",
    "精准医学": "Precision Medicine",
    "precision medicine": "Precision Medicine",
    "公共卫生": "Public Health",
    "public health": "Public Health",
    "生物医学": "Biomedicine",
    "biomedicine": "Biomedicine",
    "地学": "Geoscience",
    "地球科学": "Geoscience",
    "geoscience": "Geoscience",
    "geosciences": "Geoscience",
    "材料": "Materials",
    "材料科学": "Materials",
    "materials": "Materials",
    "material": "Materials",
    "化学": "Chemistry",
    "chemistry": "Chemistry",
    "物理": "Physics",
    "物理学": "Physics",
    "physics": "Physics",
    "能源": "Energy",
    "能源科学": "Energy",
    "energy": "Energy",
    "信息": "Informatics",
    "信息科学": "Informatics",
    "informatics": "Informatics",
    "人工智能": "Artificial Intelligence",
    "ai": "Artificial Intelligence",
    "artificial intelligence": "Artificial Intelligence",
    "生态": "Ecology",
    "生态学": "Ecology",
    "ecology": "Ecology",
    "环境": "Environment",
    "环境科学": "Environment",
    "environment": "Environment",
    "environment & ecology": "Environment & Ecology",
    "海洋": "Marine Science",
    "海洋科学": "Marine Science",
    "marine science": "Marine Science",
    "地理": "Geographical Sciences",
    "地理学": "Geographical Sciences",
    "geographical sciences": "Geographical Sciences",
    "天文": "Astronomy",
    "天文学": "Astronomy",
    "astronomy": "Astronomy",
    "数学": "Mathematics",
    "math": "Mathematics",
    "mathematics": "Mathematics",
    "营养": "Nutrition",
    "营养学": "Nutrition",
    "nutrition": "Nutrition",
    "农学": "Agriculture",
    "农业": "Agriculture",
    "agriculture": "Agriculture",
    "综合": "Interdisciplinary",
    "交叉": "Interdisciplinary",
    "交叉科学": "Interdisciplinary",
    "sciencex": "Interdisciplinary",
    "interdisciplinary": "Interdisciplinary",
    "管理": "Management",
    "管理学": "Management",
    "management": "Management",
    "肿瘤": "Oncology",
    "肿瘤学": "Oncology",
    "oncology": "Oncology",
    "药学": "Drug Discovery",
    "药物": "Drug Discovery",
    "drug discovery": "Drug Discovery",
    "神经": "Neurology",
    "神经科学": "Neurology",
    "neurology": "Neurology",
    "水科学": "Water Science",
    "water": "Water Science",
}

MONTH_MAP: dict[str, int] = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

WECHAT_PENDING_TOKENS = ("待推", "等待", "定稿", "一审", "排版", "审核")
WECHAT_NOT_PROMOTED_TOKENS = {"na", "n/a", "/", "-", "—", "无", "不推送", "none", "null", ""}


@dataclass
class ImportSummary:
    filename: str
    collecting_date: str | None
    journal_count: int
    publication_count: int
    collection_count: int
    collection_link_count: int
    matched_collection_links: int
    quality_issue_count: int


def _clean_str(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip()


def clean_title(raw: str) -> str:
    text = html.unescape(raw)
    text = HTML_TAG_RE.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_title_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", clean_title(title).lower())


def normalize_doi(raw: str) -> tuple[str | None, str | None, str | None]:
    """Return (normalized_doi, doi_url, anomaly_reason)."""
    text = raw.strip()
    if not text:
        return None, None, "missing_doi"

    original = text
    anomaly: str | None = None

    # Strip known URL prefixes
    cleaned = re.sub(r"^https?://(dx\.)?doi\.org/", "", text, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"^https?://www\.the-innovation\.org/article/doi/",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = cleaned.strip()

    # Check trailing junk or internal spaces
    stripped = re.sub(r"[\s|.,;]+$", "", cleaned)
    no_spaces = re.sub(r"\s+", "", stripped)
    if no_spaces != cleaned:
        anomaly = "malformed_doi"

    if not no_spaces.lower().startswith("10."):
        return no_spaces.lower() or None, original if original.startswith("http") else None, "invalid_doi_format"

    norm = no_spaces.lower()
    return norm, f"https://doi.org/{norm}", anomaly


def normalize_category(raw: str) -> tuple[str, str, bool]:
    """Return (canonical_category, macro_category, was_normalized_typo)."""
    cleaned = re.sub(r"\s+", " ", raw.strip())
    if not cleaned:
        return "Uncategorized", "Other", True
    key = cleaned.lower()
    canonical = CATEGORY_ALIASES.get(key, cleaned)
    was_typo = canonical != cleaned
    macro = MACRO_CATEGORY_MAP.get(canonical, "Other")
    return canonical, macro, was_typo


def normalize_disciplines(raw: str) -> list[str]:
    if not raw.strip():
        return []
    parts = re.split(r"[|｜;；,，/、&]+", raw)
    result: list[str] = []
    seen: set[str] = set()
    for part in parts:
        token = re.sub(r"\s+", " ", part).strip()
        if not token or token.lower() in {"na", "n/a", "-", "无"}:
            continue
        mapped = DISCIPLINE_CANONICAL.get(token.lower(), DISCIPLINE_CANONICAL.get(token, token))
        if mapped not in seen:
            seen.add(mapped)
            result.append(mapped)
    return result


def parse_issue_date(raw: Any) -> tuple[str | None, int | None, int | None, bool, str | None]:
    """Return (iso_date, year, month, is_planned, anomaly_reason)."""
    if raw is None:
        return None, None, None, False, None

    if isinstance(raw, (dt.datetime, dt.date)):
        d = raw.date() if isinstance(raw, dt.datetime) else raw
        return d.isoformat(), d.year, d.month, False, None

    text = str(raw).strip()
    if not text:
        return None, None, None, False, None

    is_planned = "planned" in text.lower() or "计划" in text
    cleaned = re.sub(r"\([^)]*\)", "", text).strip()
    cleaned = re.sub(r"--+", "-", cleaned)
    cleaned = re.sub(r"\s+", "-", cleaned)

    # Pattern: Month-Day-Year (including 3-digit typo year like Feb-27-205)
    m = re.match(r"^([A-Za-z]+)-(\d{1,2})-(\d{2,4})$", cleaned)
    if m:
        mon = MONTH_MAP.get(m.group(1).lower())
        day = int(m.group(2))
        yr_str = m.group(3)
        anomaly: str | None = None
        if len(yr_str) == 3 and yr_str.startswith("20"):
            # e.g. '205' -> 2025
            year = 2020 + int(yr_str[2])
            anomaly = "date_year_typo"
        elif len(yr_str) == 2:
            year = 2000 + int(yr_str)
            anomaly = "date_year_2digit"
        else:
            year = int(yr_str)
        if mon:
            try:
                d = dt.date(year, mon, day)
                return d.isoformat(), year, mon, is_planned, anomaly
            except ValueError:
                return None, year, mon, is_planned, "invalid_date"

    # Pattern: Month-Year (e.g. Dec-2026)
    m2 = re.match(r"^([A-Za-z]+)-(\d{4})$", cleaned)
    if m2:
        mon = MONTH_MAP.get(m2.group(1).lower())
        year = int(m2.group(2))
        if mon:
            return dt.date(year, mon, 1).isoformat(), year, mon, is_planned, None

    # Pattern: YYYY-MM-DD
    m3 = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", cleaned)
    if m3:
        year, mon, day = int(m3.group(1)), int(m3.group(2)), int(m3.group(3))
        try:
            d = dt.date(year, mon, day)
            return d.isoformat(), year, mon, is_planned, None
        except ValueError:
            return None, year, mon, is_planned, "invalid_date"

    return None, None, None, is_planned, "unparsed_issue_date"


def parse_wechat(raw: Any, issue_date_iso: str | None) -> tuple[str, str | None, int | None, str | None]:
    """Return (wechat_status, wechat_date_iso, lag_days, anomaly_reason).

    Statuses: 'promoted', 'pending', 'not_promoted'
    """
    if raw is None:
        return "not_promoted", None, None, None

    if isinstance(raw, (dt.datetime, dt.date)):
        d = raw.date() if isinstance(raw, dt.datetime) else raw
        lag = _calc_lag(issue_date_iso, d)
        return "promoted", d.isoformat(), lag, None

    # Handle numeric values from openpyxl (e.g. 20261018 or 20261018.0)
    if isinstance(raw, (int, float)):
        text = str(int(raw))
    else:
        text = str(raw).strip()

    low = text.lower()
    if low in WECHAT_NOT_PROMOTED_TOKENS:
        return "not_promoted", None, None, None

    if any(tok in text for tok in WECHAT_PENDING_TOKENS):
        return "pending", None, None, None

    # ISO timestamp string e.g. '2025-09-23 00:00:00'
    m_iso = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if m_iso:
        try:
            d = dt.date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
            anomaly = "suspicious_wechat_date" if d.year > 2026 or d.year < 2020 else None
            return "promoted", d.isoformat(), _calc_lag(issue_date_iso, d), anomaly
        except ValueError:
            return "promoted", None, None, "invalid_wechat_date"

    # 8-digit YYYYMMDD
    if re.match(r"^\d{8}$", text):
        yr, mo, dy = int(text[:4]), int(text[4:6]), int(text[6:8])
        try:
            d = dt.date(yr, mo, dy)
            anomaly = "suspicious_wechat_date" if yr > 2026 or yr < 2020 else None
            return "promoted", d.isoformat(), _calc_lag(issue_date_iso, d), anomaly
        except ValueError:
            return "promoted", None, None, "invalid_wechat_date"

    # 6-digit YYYYMM (month precision)
    if re.match(r"^20\d{4}$", text):
        yr, mo = int(text[:4]), int(text[4:6])
        if 1 <= mo <= 12:
            d = dt.date(yr, mo, 1)
            return "promoted", f"{yr:04d}-{mo:02d}", None, None
        return "promoted", None, None, "invalid_wechat_date"

    # Slash date M/D/YYYY or YYYY/M/D
    m_slash = re.match(r"^(\d{4})/(\d{1,2})/(\d{1,2})$", text)
    if m_slash:
        try:
            d = dt.date(int(m_slash.group(1)), int(m_slash.group(2)), int(m_slash.group(3)))
            return "promoted", d.isoformat(), _calc_lag(issue_date_iso, d), None
        except ValueError:
            return "promoted", None, None, "invalid_wechat_date"

    # Any other non-empty long string (e.g. accidentally pasted WeChat article title)
    if len(text) > 10:
        return "promoted", None, None, "wechat_title_in_date_cell"

    return "not_promoted", None, None, "unparsed_wechat_value"


def _calc_lag(issue_date_iso: str | None, wechat_date: dt.date) -> int | None:
    if not issue_date_iso:
        return None
    try:
        issue_d = dt.date.fromisoformat(issue_date_iso)
    except ValueError:
        return None
    lag = (wechat_date - issue_d).days
    # Exclude clearly corrupted multi-year date typos from lag calculation
    if abs(lag) > 730:
        return None
    return lag


def _parse_summary_tables(vc_ws: Any) -> tuple[str | None, dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Extract collecting date, journal metadata, and virtual collection metadata from top rows of Virtual Collection."""
    collecting_date: str | None = None
    journal_meta: dict[str, dict[str, Any]] = {}
    vc_meta: list[dict[str, Any]] = []

    for r in range(1, 21):
        vals = [vc_ws.cell(r, c).value for c in range(1, 9)]
        for v in vals:
            if isinstance(v, str):
                m_cd = COLLECTING_DATE_RE.search(v)
                if m_cd:
                    collecting_date = m_cd.group(1)

        # Cols A..D: Virtual collections summary
        order_code = _clean_str(vals[0])
        vc_name_raw = _clean_str(vals[1])
        if re.match(r"^[IVX]+$", order_code) and vc_name_raw:
            m_zh = VC_NAME_ZH_RE.match(vc_name_raw)
            if m_zh:
                name_en = m_zh.group(1).strip()
                name_zh = m_zh.group(2).strip()
            else:
                name_en = vc_name_raw
                name_zh = None
            # Fix known typo in sheet summary: "Phyhics" -> "Physics"
            name_en_clean = name_en.replace("Phyhics", "Physics")
            vc_count = int(vals[3]) if isinstance(vals[3], (int, float)) else None
            vc_meta.append(
                {
                    "code": order_code,
                    "display_order": len(vc_meta) + 1,
                    "name_raw": vc_name_raw,
                    "name_en": name_en_clean,
                    "name_zh": name_zh,
                    "summary_count": vc_count,
                }
            )

        # Cols E..G: Journals summary
        j_raw = _clean_str(vals[4])
        if j_raw and j_raw.startswith("The Innovation"):
            m_j = JOURNAL_CODE_RE.match(j_raw)
            if m_j:
                j_name = m_j.group(1).strip()
                j_code = m_j.group(2).strip()
            else:
                j_name = j_raw
                j_code = DEFAULT_JOURNAL_CODES.get(j_name, j_name[:4].upper())
            journal_meta[j_name] = {
                "short_code": j_code,
                "display_order": len(journal_meta) + 1,
                "volume_issue_summary": _clean_str(vals[5]) or None,
            }

    return collecting_date, journal_meta, vc_meta


def import_excel_workbook(
    excel_path: Path | str,
    db_path: Path | str | None = None,
    source_filename: str | None = None,
) -> ImportSummary:
    """Parse master Innovation workbook and atomically populate SQLite tables."""
    path = Path(excel_path)
    if not path.exists():
        raise FileNotFoundError(f"Workbook not found: {path}")

    filename = source_filename or path.name
    wb = openpyxl.load_workbook(path, data_only=True)

    vc_ws = wb["Virtual Collection"] if "Virtual Collection" in wb.sheetnames else None
    collecting_date: str | None = None
    journal_meta: dict[str, dict[str, Any]] = {}
    vc_meta: list[dict[str, Any]] = []
    if vc_ws is not None:
        collecting_date, journal_meta, vc_meta = _parse_summary_tables(vc_ws)

    # Parse all journal sheets
    journal_sheets = [name for name in wb.sheetnames if name != "Virtual Collection"]
    quality_issues: list[dict[str, Any]] = []
    parsed_journals: list[dict[str, Any]] = []
    parsed_publications: list[dict[str, Any]] = []

    for idx, sheet_name in enumerate(journal_sheets, start=1):
        ws = wb[sheet_name]
        meta = journal_meta.get(sheet_name, {})
        short_code = meta.get("short_code") or DEFAULT_JOURNAL_CODES.get(sheet_name, f"J{idx:02d}")
        display_order = meta.get("display_order") or idx
        is_flagship = 1 if sheet_name == "The Innovation" else 0

        cur_vol: int | None = None
        cur_issue: int | None = None
        cur_issue_date_raw: str | None = None
        cur_issue_date: str | None = None
        cur_issue_year: int | None = None
        cur_issue_month: int | None = None
        cur_is_planned = False
        issue_item_seq = 0
        earliest_date: str | None = None

        for r in range(1, ws.max_row + 1):
            vals = [ws.cell(r, c).value for c in range(1, 10)]
            if all(v is None or str(v).strip() == "" for v in vals):
                continue

            c1 = _clean_str(vals[0])
            c2 = _clean_str(vals[1])
            c3 = _clean_str(vals[2])
            c6 = _clean_str(vals[5])

            m_vol = VOL_RE.match(c1)
            m_iss = ISSUE_RE.match(c2)
            if m_vol and m_iss:
                cur_vol = int(m_vol.group(1))
                cur_issue = int(m_iss.group(1))
                cur_issue_date_raw = None
                cur_issue_date = None
                cur_issue_year = None
                cur_issue_month = None
                cur_is_planned = False
                issue_item_seq = 0
                continue

            if cur_vol is None or cur_issue is None:
                continue

            if not c3 and not c6:
                continue

            # Capture issue date on the first item row (or any row with col A date)
            if vals[0] is not None and _clean_str(vals[0]):
                if cur_issue_date is None and cur_issue_date_raw is None:
                    cur_issue_date_raw = _clean_str(vals[0])
                    iso_d, yr, mo, planned, date_anom = parse_issue_date(vals[0])
                    cur_issue_date = iso_d
                    cur_issue_year = yr
                    cur_issue_month = mo
                    cur_is_planned = planned
                    if date_anom:
                        quality_issues.append(
                            {
                                "severity": "warning",
                                "issue_type": date_anom,
                                "sheet_name": sheet_name,
                                "sheet_row": r,
                                "journal_name": sheet_name,
                                "field_name": "issue_date",
                                "raw_value": cur_issue_date_raw,
                                "normalized_value": iso_d,
                                "message": f"Issue date '{cur_issue_date_raw}' in Vol {cur_vol} Issue {cur_issue} normalized to {iso_d or 'N/A'}.",
                            }
                        )

            issue_item_seq += 1
            item_number: int | None = None
            if vals[1] is not None and _clean_str(vals[1]).isdigit():
                item_number = int(_clean_str(vals[1]))
            else:
                item_number = issue_item_seq

            title_raw = c3
            title_clean = clean_title(title_raw)
            chinese_title = _clean_str(vals[8]) or None
            category_raw = _clean_str(vals[3])
            category, macro_category, cat_typo = normalize_category(category_raw)
            if cat_typo and category_raw:
                quality_issues.append(
                    {
                        "severity": "info",
                        "issue_type": "category_typo",
                        "sheet_name": sheet_name,
                        "sheet_row": r,
                        "journal_name": sheet_name,
                        "field_name": "category",
                        "raw_value": category_raw,
                        "normalized_value": category,
                        "message": f"Category '{category_raw}' standardized to '{category}'.",
                    }
                )

            source_citation = _clean_str(vals[4]) or None
            is_embargo = 1 if (source_citation and source_citation.lower() == "embargo") else 0

            doi, doi_url, doi_anom = normalize_doi(c6)
            if doi_anom:
                quality_issues.append(
                    {
                        "severity": "error" if doi_anom in {"missing_doi", "invalid_doi_format"} else "warning",
                        "issue_type": doi_anom,
                        "sheet_name": sheet_name,
                        "sheet_row": r,
                        "journal_name": sheet_name,
                        "field_name": "doi",
                        "raw_value": c6 or "(empty)",
                        "normalized_value": doi,
                        "message": f"DOI issue ({doi_anom}) on '{title_clean[:60]}'.",
                    }
                )

            discipline_raw = _clean_str(vals[6]) or None
            disciplines = normalize_disciplines(discipline_raw or "")

            wechat_raw = _clean_str(vals[7]) or None
            wc_status, wc_date, wc_lag, wc_anom = parse_wechat(vals[7], cur_issue_date)
            if wc_anom:
                quality_issues.append(
                    {
                        "severity": "warning",
                        "issue_type": wc_anom,
                        "sheet_name": sheet_name,
                        "sheet_row": r,
                        "journal_name": sheet_name,
                        "field_name": "wechat",
                        "raw_value": wechat_raw,
                        "normalized_value": wc_date or wc_status,
                        "message": f"WeChat cell '{(wechat_raw or '')[:50]}' flagged ({wc_anom}).",
                    }
                )

            if cur_issue_date and not cur_is_planned:
                if earliest_date is None or cur_issue_date < earliest_date:
                    earliest_date = cur_issue_date

            parsed_publications.append(
                {
                    "journal_name": sheet_name,
                    "journal_code": short_code,
                    "sheet_row": r,
                    "volume": cur_vol,
                    "issue": cur_issue,
                    "item_number": item_number,
                    "issue_date_raw": cur_issue_date_raw,
                    "issue_date": cur_issue_date,
                    "issue_year": cur_issue_year,
                    "issue_month": cur_issue_month,
                    "is_planned": 1 if cur_is_planned else 0,
                    "is_embargo": is_embargo,
                    "title_raw": title_raw,
                    "title": title_clean,
                    "chinese_title": chinese_title,
                    "category_raw": category_raw or None,
                    "category": category,
                    "macro_category": macro_category,
                    "source_citation": source_citation,
                    "doi_raw": c6 or None,
                    "doi": doi,
                    "doi_url": doi_url,
                    "discipline_raw": discipline_raw,
                    "disciplines_json": json.dumps(disciplines, ensure_ascii=False),
                    "wechat_raw": wechat_raw,
                    "wechat_status": wc_status,
                    "wechat_date": wc_date,
                    "wechat_lag_days": wc_lag,
                }
            )

        launch_year = int(earliest_date[:4]) if earliest_date else None
        parsed_journals.append(
            {
                "name": sheet_name,
                "short_code": short_code,
                "display_order": display_order,
                "is_flagship": is_flagship,
                "launch_date": earliest_date,
                "launch_year": launch_year,
                "volume_issue_summary": meta.get("volume_issue_summary"),
            }
        )

    # Parse Virtual Collection rows
    vc_rows: list[dict[str, Any]] = []
    if vc_ws is not None:
        vc_sections: list[tuple[int, str]] = []
        for r in range(18, vc_ws.max_row + 1):
            c1 = _clean_str(vc_ws.cell(r, 1).value)
            c2 = _clean_str(vc_ws.cell(r, 2).value)
            if c1 == "#" and "title" in c2.lower():
                vc_sections.append((r, c2))

        for s_idx, (start_r, header_text) in enumerate(vc_sections):
            end_r = vc_sections[s_idx + 1][0] - 1 if s_idx + 1 < len(vc_sections) else vc_ws.max_row
            vc_code = vc_meta[s_idx]["code"] if s_idx < len(vc_meta) else f"VC{s_idx + 1}"
            for r in range(start_r + 1, end_r + 1):
                c1 = _clean_str(vc_ws.cell(r, 1).value)
                c2 = _clean_str(vc_ws.cell(r, 2).value)
                c5 = _clean_str(vc_ws.cell(r, 5).value)
                # Ignore blank spacer rows and stray hyperlink-only footer rows
                if not c2 and not VC_CODE_RE.match(c1):
                    continue
                doi_norm, _, _ = normalize_doi(c5)
                vc_rows.append(
                    {
                        "collection_code": vc_code,
                        "vc_item_code": c1 or None,
                        "title": clean_title(c2) if c2 else None,
                        "doi": doi_norm,
                        "sheet_row": r,
                    }
                )

    # Persist atomically in SQLite
    target_db = db_path
    if target_db is not None:
        init_db(target_db)
        conn_ctx = get_connection(target_db)
    else:
        init_db()
        conn_ctx = get_connection()

    matched_links = 0
    with conn_ctx as conn:
        clear_publication_data(conn)

        journal_id_map: dict[str, int] = {}
        for j in parsed_journals:
            cur = conn.execute(
                """
                INSERT INTO journals (name, short_code, display_order, is_flagship, launch_date, launch_year, volume_issue_summary)
                VALUES (:name, :short_code, :display_order, :is_flagship, :launch_date, :launch_year, :volume_issue_summary)
                """,
                j,
            )
            journal_id_map[j["name"]] = int(cur.lastrowid)

        doi_to_pub_id: dict[str, int] = {}
        title_to_pub_id: dict[str, int] = {}
        for p in parsed_publications:
            p_row = dict(p)
            p_row["journal_id"] = journal_id_map[p["journal_name"]]
            cur = conn.execute(
                """
                INSERT INTO publications (
                    journal_id, journal_name, journal_code, sheet_row,
                    volume, issue, item_number,
                    issue_date_raw, issue_date, issue_year, issue_month,
                    is_planned, is_embargo,
                    title_raw, title, chinese_title,
                    category_raw, category, macro_category,
                    source_citation, doi_raw, doi, doi_url,
                    discipline_raw, disciplines_json,
                    wechat_raw, wechat_status, wechat_date, wechat_lag_days
                ) VALUES (
                    :journal_id, :journal_name, :journal_code, :sheet_row,
                    :volume, :issue, :item_number,
                    :issue_date_raw, :issue_date, :issue_year, :issue_month,
                    :is_planned, :is_embargo,
                    :title_raw, :title, :chinese_title,
                    :category_raw, :category, :macro_category,
                    :source_citation, :doi_raw, :doi, :doi_url,
                    :discipline_raw, :disciplines_json,
                    :wechat_raw, :wechat_status, :wechat_date, :wechat_lag_days
                )
                """,
                p_row,
            )
            pub_id = int(cur.lastrowid)
            if p["doi"]:
                doi_to_pub_id[p["doi"]] = pub_id
            tkey = normalize_title_key(p["title"])
            if tkey:
                title_to_pub_id[tkey] = pub_id

        vc_id_map: dict[str, int] = {}
        for vc in vc_meta:
            cur = conn.execute(
                """
                INSERT INTO virtual_collections (code, display_order, name_raw, name_en, name_zh, summary_count)
                VALUES (:code, :display_order, :name_raw, :name_en, :name_zh, :summary_count)
                """,
                vc,
            )
            vc_id_map[vc["code"]] = int(cur.lastrowid)

        for vr in vc_rows:
            cid = vc_id_map.get(vr["collection_code"])
            if cid is None:
                continue
            pub_id = doi_to_pub_id.get(vr["doi"]) if vr["doi"] else None
            if pub_id is None and vr["title"]:
                pub_id = title_to_pub_id.get(normalize_title_key(vr["title"]))
            matched = 1 if pub_id is not None else 0
            if matched:
                matched_links += 1
            else:
                quality_issues.append(
                    {
                        "severity": "info",
                        "issue_type": "vc_unmatched_paper",
                        "sheet_name": "Virtual Collection",
                        "sheet_row": vr["sheet_row"],
                        "journal_name": None,
                        "field_name": "doi",
                        "raw_value": vr["doi"] or vr["title"],
                        "normalized_value": None,
                        "message": f"Virtual Collection item {vr['vc_item_code']} did not match any journal sheet entry.",
                    }
                )
            conn.execute(
                """
                INSERT INTO publication_collections (
                    collection_id, publication_id, vc_item_code, title, doi, sheet_row, matched
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (cid, pub_id, vr["vc_item_code"], vr["title"], vr["doi"], vr["sheet_row"], matched),
            )

        conn.executemany(
            """
            INSERT INTO data_quality_issues (
                severity, issue_type, sheet_name, sheet_row, journal_name,
                field_name, raw_value, normalized_value, message
            ) VALUES (
                :severity, :issue_type, :sheet_name, :sheet_row, :journal_name,
                :field_name, :raw_value, :normalized_value, :message
            )
            """,
            quality_issues,
        )

        conn.execute(
            """
            INSERT INTO import_runs (
                filename, collecting_date, journal_count, publication_count,
                collection_count, collection_link_count, quality_issue_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                filename,
                collecting_date,
                len(parsed_journals),
                len(parsed_publications),
                len(vc_meta),
                len(vc_rows),
                len(quality_issues),
            ),
        )

    return ImportSummary(
        filename=filename,
        collecting_date=collecting_date,
        journal_count=len(parsed_journals),
        publication_count=len(parsed_publications),
        collection_count=len(vc_meta),
        collection_link_count=len(vc_rows),
        matched_collection_links=matched_links,
        quality_issue_count=len(quality_issues),
    )
