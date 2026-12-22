"""WAL-safe online SQLite backup helper with automatic retention rotation."""

from __future__ import annotations

import logging
import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.config import get_settings

logger = logging.getLogger(__name__)

DEFAULT_KEEP_DAILY = 14
DEFAULT_KEEP_PRE_UPLOAD = 10


def get_backup_dir(db_path: Path | str) -> Path:
    """Return the backups directory next to the SQLite database file."""
    return Path(db_path).parent / "backups"


def _local_now(now: datetime | None = None) -> datetime:
    tz = timezone(timedelta(hours=get_settings().auto_sync_tz_offset_hours))
    if now is None:
        return datetime.now(tz)
    if now.tzinfo is None:
        return now.replace(tzinfo=tz)
    return now.astimezone(tz)


def _sanitize_reason(reason: str) -> str:
    cleaned = re.sub(r"[^a-z0-9_-]+", "_", (reason or "").strip().lower()).strip("_")
    return cleaned or "manual"


def _default_keep(safe_reason: str) -> int:
    if safe_reason == "daily":
        return DEFAULT_KEEP_DAILY
    if safe_reason == "pre_upload":
        return DEFAULT_KEEP_PRE_UPLOAD
    return 10


def _rotate_backups(backup_dir: Path, stem: str, safe_reason: str, keep: int) -> None:
    if keep <= 0:
        return
    pattern = f"{stem}_*_{safe_reason}.db"
    matches = sorted(backup_dir.glob(pattern), key=lambda p: p.name, reverse=True)
    for stale in matches[keep:]:
        try:
            stale.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("Failed to remove old backup %s: %s", stale, exc)


def create_db_backup(
    db_path: Path | str,
    *,
    reason: str = "daily",
    keep: int | None = None,
    now: datetime | None = None,
) -> Path | None:
    """Create an atomic WAL-safe online backup of the SQLite database."""
    src = Path(db_path)
    if not src.exists() or src.stat().st_size <= 0:
        return None

    safe_reason = _sanitize_reason(reason)
    backup_dir = get_backup_dir(src)
    backup_dir.mkdir(parents=True, exist_ok=True)

    dt = _local_now(now)
    stamp = dt.strftime("%Y-%m-%d_%H%M%S")
    dest = backup_dir / f"{src.stem}_{stamp}_{safe_reason}.db"
    if dest.exists():
        dest = backup_dir / f"{src.stem}_{stamp}_{dt.strftime('%f')}_{safe_reason}.db"

    tmp_path = dest.with_suffix(".db.tmp")
    src_conn: sqlite3.Connection | None = None
    dst_conn: sqlite3.Connection | None = None
    try:
        src_conn = sqlite3.connect(str(src), timeout=30.0)
        dst_conn = sqlite3.connect(str(tmp_path))
        src_conn.backup(dst_conn)
        dst_conn.close()
        dst_conn = None
        src_conn.close()
        src_conn = None
        os.replace(tmp_path, dest)
    except Exception:
        if dst_conn is not None:
            dst_conn.close()
        if src_conn is not None:
            src_conn.close()
        tmp_path.unlink(missing_ok=True)
        raise

    retention = keep if keep is not None else _default_keep(safe_reason)
    _rotate_backups(backup_dir, src.stem, safe_reason, retention)
    return dest


def ensure_daily_backup(
    db_path: Path | str,
    *,
    keep: int = DEFAULT_KEEP_DAILY,
    now: datetime | None = None,
) -> Path | None:
    """Create one daily backup if none exists yet for today's local date."""
    src = Path(db_path)
    if not src.exists() or src.stat().st_size <= 0:
        return None

    dt = _local_now(now)
    today_str = dt.strftime("%Y-%m-%d")
    backup_dir = get_backup_dir(src)
    if backup_dir.exists():
        existing = sorted(backup_dir.glob(f"{src.stem}_{today_str}_*_daily.db"), key=lambda p: p.name, reverse=True)
        if existing:
            return existing[0]

    return create_db_backup(src, reason="daily", keep=keep, now=dt)
