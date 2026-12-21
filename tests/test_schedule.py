"""Unit tests for the shared fixed-clock daily sync scheduler (06:00 UTC+8 default)."""

from __future__ import annotations

from datetime import datetime

from backend.services.schedule import (
    compute_next_daily_sync,
    get_daily_slot_bounds,
    is_daily_slot_due,
    parse_daily_hhmm,
    parse_sqlite_utc,
)


def test_parse_daily_hhmm_and_sqlite_utc() -> None:
    assert parse_daily_hhmm("06:00") == (6, 0)
    assert parse_daily_hhmm("23:45") == (23, 45)
    assert parse_daily_hhmm("25:00") == (6, 0)
    assert parse_daily_hhmm("bad") == (6, 0)
    assert parse_sqlite_utc("2026-12-20 22:00:05") == datetime(2026, 12, 20, 22, 0, 5)
    assert parse_sqlite_utc("2026-12-20T22:00:05Z") == datetime(2026, 12, 20, 22, 0, 5)
    assert parse_sqlite_utc(None) is None


def test_two_machines_converge_to_same_0600_cst_slot() -> None:
    # Dec 21 06:00 CST == Dec 20 22:00 UTC
    now_after_6 = datetime(2026, 12, 20, 22, 15, 0)  # 06:15 CST Dec 21
    mac_last = datetime(2026, 12, 20, 5, 0, 0)       # 13:00 CST Dec 20
    work_last = datetime(2026, 12, 20, 15, 0, 0)     # 23:00 CST Dec 20

    assert is_daily_slot_due(mac_last, now_utc=now_after_6, hour=6, minute=0, tz_offset_hours=8.0) is True
    assert is_daily_slot_due(work_last, now_utc=now_after_6, hour=6, minute=0, tz_offset_hours=8.0) is True

    # After both run at ~06:15 CST, both show exact same next slot: Dec 22 06:00 CST (Dec 21 22:00 UTC)
    next_mac, due_mac = compute_next_daily_sync(now_after_6, now_utc=now_after_6, hour=6, minute=0, tz_offset_hours=8.0)
    next_work, due_work = compute_next_daily_sync(
        datetime(2026, 12, 20, 22, 16, 0), now_utc=now_after_6, hour=6, minute=0, tz_offset_hours=8.0
    )
    assert due_mac is False and due_work is False
    assert next_mac == "2026-12-21 22:00:00"
    assert next_work == "2026-12-21 22:00:00"


def test_catchup_after_sleep_snaps_back_to_0600_next_day() -> None:
    # PC wakes at 09:00 CST Dec 21 (01:00 UTC Dec 21) after sleeping past 06:00 CST
    wake_utc = datetime(2026, 12, 21, 1, 0, 0)
    yesterday_run = datetime(2026, 12, 19, 22, 2, 0)  # 06:02 CST Dec 20
    assert is_daily_slot_due(yesterday_run, now_utc=wake_utc, hour=6, minute=0, tz_offset_hours=8.0) is True

    # After catch-up finishes at 09:03 CST, tomorrow's run still snaps right back to 06:00 CST (zero drift)
    after_catchup = datetime(2026, 12, 21, 1, 3, 0)
    nxt, due = compute_next_daily_sync(after_catchup, now_utc=after_catchup, hour=6, minute=0, tz_offset_hours=8.0)
    assert due is False
    assert nxt == "2026-12-21 22:00:00"


def test_recent_manual_refresh_grace_prevents_double_sync() -> None:
    # Manual refresh at 04:30 CST Dec 21 (20:30 UTC Dec 20)
    manual_utc = datetime(2026, 12, 20, 20, 30, 0)
    at_0600 = datetime(2026, 12, 20, 22, 1, 0)  # 06:01 CST (only 1.5h later)
    assert is_daily_slot_due(manual_utc, now_utc=at_0600, hour=6, minute=0, tz_offset_hours=8.0) is False

    # Checking at 05:00 CST (before 06:00 slot): next_slot is only 1.5h after manual -> bump to next day
    at_0500 = datetime(2026, 12, 20, 21, 0, 0)
    nxt, due = compute_next_daily_sync(manual_utc, now_utc=at_0500, hour=6, minute=0, tz_offset_hours=8.0)
    assert due is False
    assert nxt == "2026-12-21 22:00:00"


def test_staggered_offsets_0600_0605_0610_cst() -> None:
    now_utc = datetime(2026, 12, 20, 20, 0, 0)  # 04:00 CST Dec 21
    _, n_cit = get_daily_slot_bounds(now_utc, hour=6, minute=0, offset_minutes=0, tz_offset_hours=8.0)
    _, n_cns = get_daily_slot_bounds(now_utc, hour=6, minute=0, offset_minutes=5, tz_offset_hours=8.0)
    _, n_promo = get_daily_slot_bounds(now_utc, hour=6, minute=0, offset_minutes=10, tz_offset_hours=8.0)
    assert n_cit.strftime("%Y-%m-%d %H:%M:%S") == "2026-12-20 22:00:00"
    assert n_cns.strftime("%Y-%m-%d %H:%M:%S") == "2026-12-20 22:05:00"
    assert n_promo.strftime("%Y-%m-%d %H:%M:%S") == "2026-12-20 22:10:00"
