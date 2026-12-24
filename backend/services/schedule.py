"""Shared fixed-clock daily scheduling helper (default 06:00 UTC+8 / Beijing time).

Uses fixed numeric timezone offsets (``datetime.timezone(timedelta(...))``) so behavior
is identical on Windows and macOS without requiring the external ``tzdata`` package.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone


def parse_daily_hhmm(raw: str | None, default: tuple[int, int] = (6, 0)) -> tuple[int, int]:
    """Parse an 'HH:MM' 24-hour clock string, falling back cleanly to default."""
    if not raw:
        return default
    parts = str(raw).strip().split(":")
    if len(parts) != 2:
        return default
    try:
        hour = int(parts[0])
        minute = int(parts[1])
    except ValueError:
        return default
    if 0 <= hour <= 23 and 0 <= minute <= 59:
        return hour, minute
    return default


def parse_sqlite_utc(raw: str | None) -> datetime | None:
    """Parse SQLite UTC timestamp ('YYYY-MM-DD HH:MM:SS' or ISO-8601) into naive UTC datetime."""
    if not raw:
        return None
    s = str(raw).strip().replace("T", " ").rstrip("Z")
    if "+" in s:
        s = s.split("+", 1)[0].strip()
    s = s[:19]
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def get_daily_slot_bounds(
    now_utc: datetime | None = None,
    *,
    hour: int = 6,
    minute: int = 0,
    offset_minutes: int = 0,
    tz_offset_hours: float = 8.0,
) -> tuple[datetime, datetime]:
    """Return (last_slot_utc_naive, next_slot_utc_naive) with last <= now < next."""
    now_naive = (
        now_utc.replace(tzinfo=None)
        if now_utc is not None
        else datetime.now(timezone.utc).replace(tzinfo=None)
    )
    tz = timezone(timedelta(hours=float(tz_offset_hours)))
    now_local = now_naive.replace(tzinfo=timezone.utc).astimezone(tz)
    candidate_local = (
        now_local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        + timedelta(minutes=offset_minutes)
    )
    if candidate_local <= now_local:
        last_local = candidate_local
        next_local = candidate_local + timedelta(days=1)
    else:
        last_local = candidate_local - timedelta(days=1)
        next_local = candidate_local

    last_utc = last_local.astimezone(timezone.utc).replace(tzinfo=None)
    next_utc = next_local.astimezone(timezone.utc).replace(tzinfo=None)
    return last_utc, next_utc


def is_daily_slot_due(
    last_completed_utc: datetime | None,
    *,
    now_utc: datetime | None = None,
    hour: int = 6,
    minute: int = 0,
    offset_minutes: int = 0,
    tz_offset_hours: float = 8.0,
    recent_grace_hours: float = 4.0,
) -> bool:
    """Return True if today's scheduled daily slot has passed without a completed run."""
    if last_completed_utc is None:
        return True
    now_naive = (
        now_utc.replace(tzinfo=None)
        if now_utc is not None
        else datetime.now(timezone.utc).replace(tzinfo=None)
    )
    last_naive = last_completed_utc.replace(tzinfo=None)
    if (now_naive - last_naive) < timedelta(hours=recent_grace_hours):
        return False
    last_slot_utc, _ = get_daily_slot_bounds(
        now_naive,
        hour=hour,
        minute=minute,
        offset_minutes=offset_minutes,
        tz_offset_hours=tz_offset_hours,
    )
    return last_naive < last_slot_utc


def compute_next_daily_sync(
    last_completed_utc: datetime | None,
    *,
    now_utc: datetime | None = None,
    hour: int = 6,
    minute: int = 0,
    offset_minutes: int = 0,
    tz_offset_hours: float = 8.0,
    recent_grace_hours: float = 4.0,
) -> tuple[str | None, bool]:
    """Return (next_sync_utc_str, due_soon) for dashboard ETA badges."""
    now_naive = (
        now_utc.replace(tzinfo=None)
        if now_utc is not None
        else datetime.now(timezone.utc).replace(tzinfo=None)
    )
    if is_daily_slot_due(
        last_completed_utc,
        now_utc=now_naive,
        hour=hour,
        minute=minute,
        offset_minutes=offset_minutes,
        tz_offset_hours=tz_offset_hours,
        recent_grace_hours=recent_grace_hours,
    ):
        return None, True

    _, next_slot_utc = get_daily_slot_bounds(
        now_naive,
        hour=hour,
        minute=minute,
        offset_minutes=offset_minutes,
        tz_offset_hours=tz_offset_hours,
    )
    if last_completed_utc is not None:
        last_naive = last_completed_utc.replace(tzinfo=None)
        if (next_slot_utc - last_naive) < timedelta(hours=recent_grace_hours):
            next_slot_utc += timedelta(days=1)

    return next_slot_utc.strftime("%Y-%m-%d %H:%M:%S"), False
