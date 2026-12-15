"""Importer for X (Twitter) Premium Analytics Content and Overview CSV / Excel exports."""

from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from backend.db.database import get_connection, init_db

_STATUS_ID_RE = re.compile(r"/status/(\d+)")


def _parse_int(val: Any) -> int:
    if val is None:
        return 0
    if isinstance(val, bool):
        return int(val)
    if isinstance(val, (int, float)):
        return int(round(val))
    s = str(val).strip().replace(",", "")
    if not s or s == "-" or s == "—":
        return 0
    try:
        return int(float(s))
    except ValueError:
        return 0


def _parse_x_date(val: Any) -> str | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date().isoformat()
    if isinstance(val, date):
        return val.isoformat()
    s = str(val).strip()
    if not s:
        return None
    if re.match(r"^\d{4}-\d{2}-\d{2}", s):
        return s[:10]
    for fmt in ("%a, %b %d, %Y", "%b %d, %Y", "%Y/%m/%d", "%m/%d/%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _decode_csv_text(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _read_tabular_rows(content: bytes, filename: str) -> tuple[list[str], list[dict[str, Any]]]:
    lower = filename.lower()
    if lower.endswith(".xlsx") or lower.endswith(".xlsm"):
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb.active
        it = ws.iter_rows(values_only=True)
        try:
            header_row = next(it)
        except StopIteration:
            return [], []
        headers = [str(c).strip().lower() if c is not None else "" for c in header_row]
        rows: list[dict[str, Any]] = []
        for raw_row in it:
            if not any(v is not None and str(v).strip() != "" for v in raw_row):
                continue
            rows.append({headers[i]: (raw_row[i] if i < len(raw_row) else None) for i in range(len(headers)) if headers[i]})
        return headers, rows

    text = _decode_csv_text(content)
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return [], []
    headers = [h.strip().lower() for h in reader.fieldnames if h is not None]
    rows = []
    for raw_dict in reader:
        norm = {(k or "").strip().lower(): v for k, v in raw_dict.items() if k}
        if any(v is not None and str(v).strip() != "" for v in norm.values()):
            rows.append(norm)
    return headers, rows


def _detect_dataset_type(headers: list[str]) -> str:
    hset = set(headers)
    if "post link" in hset and "post text" in hset and "impressions" in hset:
        return "content"
    if "date" in hset and "impressions" in hset and ("create post" in hset or "unfollows" in hset) and "post link" not in hset:
        return "overview"
    raise ValueError(
        "Unrecognized X Analytics file format. Upload a native X Premium 'Content' or 'Overview' CSV/XLSX export."
    )


def _extract_post_id(post_link: str, post_id_raw: Any) -> str | None:
    m = _STATUS_ID_RE.search(post_link or "")
    if m:
        return m.group(1)
    if post_id_raw is not None:
        s = str(post_id_raw).strip()
        # Reject Excel scientific notation (e.g. 2.11491E+18) when Post Link didn't provide full precision
        if re.match(r"^\d{6,25}$", s):
            return s
    return None


def _is_post_truncated(text: str, hashtag_clicks: int) -> int:
    cleaned = (text or "").strip()
    if not cleaned:
        return 0
    if hashtag_clicks > 0 and "#" not in cleaned:
        return 1
    if len(cleaned) >= 255 and "#" not in cleaned[-35:] and not cleaned.endswith((".", "!", "?", "…")):
        return 1
    return 0


def import_x_file(
    content: bytes,
    filename: str,
    db_path: Path | str,
    *,
    source: str = "csv_upload",
) -> dict[str, Any]:
    """Parse an X Premium Analytics Content or Overview CSV/XLSX export and upsert into SQLite."""
    headers, rows = _read_tabular_rows(content, filename)
    if not headers or not rows:
        raise ValueError(f"File '{filename}' contains no data rows.")

    dataset_type = _detect_dataset_type(headers)
    init_db(db_path)

    if dataset_type == "content":
        records: list[tuple[Any, ...]] = []
        dates: list[str] = []
        for r in rows:
            post_link = str(r.get("post link") or "").strip()
            post_id = _extract_post_id(post_link, r.get("post id"))
            post_date = _parse_x_date(r.get("date"))
            if not post_id or not post_date:
                continue
            post_text = str(r.get("post text") or "").strip()
            hashtag_clicks = _parse_int(r.get("hashtag clicks"))
            records.append(
                (
                    post_id,
                    post_date,
                    post_text,
                    post_link,
                    _is_post_truncated(post_text, hashtag_clicks),
                    _parse_int(r.get("impressions")),
                    _parse_int(r.get("likes")),
                    _parse_int(r.get("engagements")),
                    _parse_int(r.get("bookmarks")),
                    _parse_int(r.get("shares")),
                    _parse_int(r.get("new follows")),
                    _parse_int(r.get("replies")),
                    _parse_int(r.get("reposts")),
                    _parse_int(r.get("profile visits")),
                    _parse_int(r.get("detail expands")),
                    _parse_int(r.get("url clicks")),
                    hashtag_clicks,
                    _parse_int(r.get("permalink clicks")),
                    _parse_int(r.get("media views")),
                    _parse_int(r.get("video views")),
                    source,
                )
            )
            dates.append(post_date)

        if not records:
            raise ValueError(f"No valid Content rows with status link and date were found in '{filename}'.")

        min_d, max_d = min(dates), max(dates)
        with get_connection(db_path) as conn:
            conn.executemany(
                """
                INSERT INTO x_posts (
                    post_id, post_date, post_text, post_link, is_truncated,
                    impressions, likes, engagements, bookmarks, shares, new_follows,
                    replies, reposts, profile_visits, detail_expands, url_clicks,
                    hashtag_clicks, permalink_clicks, media_views, video_views,
                    source, updated_at
                ) VALUES (
                    ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, datetime('now')
                )
                ON CONFLICT(post_id) DO UPDATE SET
                    post_date = excluded.post_date,
                    post_text = excluded.post_text,
                    post_link = excluded.post_link,
                    is_truncated = excluded.is_truncated,
                    impressions = excluded.impressions,
                    likes = excluded.likes,
                    engagements = excluded.engagements,
                    bookmarks = excluded.bookmarks,
                    shares = excluded.shares,
                    new_follows = excluded.new_follows,
                    replies = excluded.replies,
                    reposts = excluded.reposts,
                    profile_visits = excluded.profile_visits,
                    detail_expands = excluded.detail_expands,
                    url_clicks = excluded.url_clicks,
                    hashtag_clicks = excluded.hashtag_clicks,
                    permalink_clicks = excluded.permalink_clicks,
                    media_views = excluded.media_views,
                    video_views = excluded.video_views,
                    source = excluded.source,
                    updated_at = datetime('now')
                """,
                records,
            )
            conn.execute(
                """
                INSERT INTO x_import_runs (dataset_type, filename, rows_read, rows_upserted, min_date, max_date, source)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                ("content", filename, len(rows), len(records), min_d, max_d, source),
            )
        return {
            "dataset_type": "content",
            "filename": filename,
            "rows_read": len(rows),
            "rows_upserted": len(records),
            "min_date": min_d,
            "max_date": max_d,
        }

    # overview
    ov_records: list[tuple[Any, ...]] = []
    ov_dates: list[str] = []
    for r in rows:
        day_date = _parse_x_date(r.get("date"))
        if not day_date:
            continue
        ov_records.append(
            (
                day_date,
                _parse_int(r.get("impressions")),
                _parse_int(r.get("likes")),
                _parse_int(r.get("engagements")),
                _parse_int(r.get("bookmarks")),
                _parse_int(r.get("shares")),
                _parse_int(r.get("new follows")),
                _parse_int(r.get("unfollows")),
                _parse_int(r.get("replies")),
                _parse_int(r.get("reposts")),
                _parse_int(r.get("profile visits")),
                _parse_int(r.get("create post")),
                _parse_int(r.get("video views")),
                _parse_int(r.get("media views")),
                source,
            )
        )
        ov_dates.append(day_date)

    if not ov_records:
        raise ValueError(f"No valid Overview rows with date were found in '{filename}'.")

    min_d, max_d = min(ov_dates), max(ov_dates)
    with get_connection(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO x_daily_overview (
                day_date, impressions, likes, engagements, bookmarks, shares,
                new_follows, unfollows, replies, reposts, profile_visits,
                posts_created, video_views, media_views, source, updated_at
            ) VALUES (
                ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?, datetime('now')
            )
            ON CONFLICT(day_date) DO UPDATE SET
                impressions = excluded.impressions,
                likes = excluded.likes,
                engagements = excluded.engagements,
                bookmarks = excluded.bookmarks,
                shares = excluded.shares,
                new_follows = excluded.new_follows,
                unfollows = excluded.unfollows,
                replies = excluded.replies,
                reposts = excluded.reposts,
                profile_visits = excluded.profile_visits,
                posts_created = excluded.posts_created,
                video_views = excluded.video_views,
                media_views = excluded.media_views,
                source = excluded.source,
                updated_at = datetime('now')
            """,
            ov_records,
        )
        conn.execute(
            """
            INSERT INTO x_import_runs (dataset_type, filename, rows_read, rows_upserted, min_date, max_date, source)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            ("overview", filename, len(rows), len(ov_records), min_d, max_d, source),
        )
    return {
        "dataset_type": "overview",
        "filename": filename,
        "rows_read": len(rows),
        "rows_upserted": len(ov_records),
        "min_date": min_d,
        "max_date": max_d,
    }
