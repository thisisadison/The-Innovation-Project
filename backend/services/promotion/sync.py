"""Background sync for promotional-effectiveness data, one stage per source.

Stages: OpenAlex online dates and dated citations -> Crossref DOI registration dates -> Altmetric mentions.
A stage whose credentials are missing is marked "not_configured" and skipped; a stage that fails or runs out of
allowance is recorded and the remaining stages still run.
"""

from __future__ import annotations

import json
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

from backend.config import get_settings
from backend.db.database import get_connection, init_db
from backend.services.promotion import altmetric as altmetric_src
from backend.services.promotion import openalex as openalex_src
from backend.services.promotion.crossref import fetch_crossref_dates

ALL_STAGES = ("crossref", "openalex", "altmetric", "radar")
# A paper's citations only count within its first year online; after that year plus six months for OpenAlex to
# index late citing works, its numbers are final and refreshes skip it
CITATIONS_SETTLE_DAYS = 365 + 183
ALTMETRIC_REFRESH_DAYS = 7
ALTMETRIC_MAX_PER_RUN = 3000

_LOCK = threading.Lock()
_ACTIVE_RUN_ID: int | None = None
_PROMO_SCHEDULER_STOP = threading.Event()
_PROMO_SCHEDULER_THREAD: threading.Thread | None = None


def is_promo_sync_running() -> bool:
    return _ACTIVE_RUN_ID is not None


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class _Run:
    """Writes the run's per-stage status and progress so the dashboard can poll it."""

    def __init__(self, db_path: Path, run_id: int) -> None:
        self.db_path = db_path
        self.run_id = run_id
        self.stages: dict[str, dict[str, Any]] = {}

    def stage(self, name: str, status: str, detail: str = "", count: int | None = None) -> None:
        self.stages[name] = {"status": status, "detail": detail, "count": count, "at": _now()}
        with get_connection(self.db_path) as conn:
            conn.execute(
                "UPDATE promo_sync_runs SET stage = ?, stages_json = ? WHERE id = ?",
                (name, json.dumps(self.stages), self.run_id),
            )

    def progress(self, processed: int, total: int) -> None:
        with get_connection(self.db_path) as conn:
            conn.execute(
                "UPDATE promo_sync_runs SET processed = ?, total = ? WHERE id = ?", (processed, total, self.run_id)
            )


def _settled_dois(conn, today: date | None = None) -> set[str]:
    """Papers whose citation numbers can no longer change: fetched once, and online long enough ago."""
    from backend.services.promotion.analytics import resolve_online_date  # analytics imports this module

    def _d(v: str | None) -> date | None:
        try:
            return date.fromisoformat(str(v)[:10]) if v else None
        except ValueError:
            return None

    cutoff = (today or datetime.now(timezone.utc).date()) - timedelta(days=CITATIONS_SETTLE_DAYS)
    settled: set[str] = set()
    for r in conn.execute(
        """
        SELECT d.doi, d.online_date, d.citing_synced_at, c.created_date, MIN(p.issue_date) AS issue_date
        FROM promo_paper_dates d
        JOIN publications p ON LOWER(TRIM(p.doi)) = d.doi
        LEFT JOIN promo_crossref_dates c ON c.doi = d.doi
        WHERE d.citing_synced_at IS NOT NULL
        GROUP BY d.doi
        """
    ):
        online, _ = resolve_online_date(_d(r["online_date"]), _d(r["created_date"]), _d(r["issue_date"]))
        if online and online < cutoff:
            settled.add(r["doi"])
    return settled


def _family_dois(conn) -> set[str]:
    return {
        r[0].strip().lower()
        for r in conn.execute(
            "SELECT DISTINCT doi FROM publications WHERE doi IS NOT NULL AND doi != '' AND is_planned = 0"
        ).fetchall()
    }


# ---------------------------------------------------------------- OpenAlex
def _stage_openalex(run: _Run, client: openalex_src.OpenAlexClient) -> None:
    with get_connection(run.db_path) as conn:
        settled = _settled_dois(conn)
        dois = sorted(_family_dois(conn) - settled)
    run.stage(
        "openalex", "running", f"Checking {len(dois)} papers still in their citation window ({len(settled)} final, skipped)"
    )
    run.progress(0, len(dois))
    dates = openalex_src.fetch_online_dates(client, dois)
    with get_connection(run.db_path) as conn:
        conn.executemany(
            """
            INSERT INTO promo_paper_dates (doi, openalex_id, online_date, cited_by_count, synced_at)
            VALUES (?, ?, ?, ?, datetime('now'))
            ON CONFLICT(doi) DO UPDATE SET
                openalex_id = excluded.openalex_id,
                online_date = excluded.online_date,
                cited_by_count = excluded.cited_by_count,
                synced_at = excluded.synced_at
            """,
            [(d, v["openalex_id"], v["online_date"], v["cited_by_count"]) for d, v in dates.items()],
        )
        # Nothing to fetch for uncited papers
        conn.execute(
            "UPDATE promo_paper_dates SET citing_synced_at = datetime('now'), citing_fetched_count = 0 "
            "WHERE cited_by_count = 0"
        )
        rows = conn.execute(
            """
            SELECT doi, openalex_id, cited_by_count, citing_fetched_count, citing_synced_at
            FROM promo_paper_dates
            WHERE openalex_id IS NOT NULL AND cited_by_count > 0
              AND (citing_synced_at IS NULL OR cited_by_count > citing_fetched_count)
            """
        ).fetchall()
        rows = [r for r in rows if r["doi"] not in settled]

    full = [r for r in rows if r["citing_synced_at"] is None]
    refresh = [r for r in rows if r["citing_synced_at"] is not None]
    jobs: list[tuple[list[tuple[str, str, int]], str | None]] = []
    for batch in openalex_src.plan_citing_batches(
        [(r["doi"], r["openalex_id"].rsplit("/", 1)[-1], r["cited_by_count"]) for r in full]
    ):
        jobs.append((batch, None))
    if refresh:
        from_date = min(openalex_src.refresh_from_date(r["citing_synced_at"]) or "1900-01-01" for r in refresh)
        expected = [
            (r["doi"], r["openalex_id"].rsplit("/", 1)[-1], max(r["cited_by_count"] - r["citing_fetched_count"], r["cited_by_count"] // 6, 1))
            for r in refresh
        ]
        for batch in openalex_src.plan_citing_batches(expected):
            jobs.append((batch, from_date))

    expected_counts = {r["doi"]: r["cited_by_count"] for r in rows}
    run.stage("openalex", "running", f"Fetching dated citations for {len(rows)} papers ({len(jobs)} batches)")
    done_papers = 0
    try:
        for idx, (batch, from_date) in enumerate(jobs, start=1):
            found = openalex_src.fetch_citing_batch(client, batch, from_date=from_date)
            batch_dois = [d for d, _, _ in batch]
            with get_connection(run.db_path) as conn:
                if from_date is None:
                    conn.executemany("DELETE FROM promo_citing_works WHERE cited_doi = ?", [(d,) for d in batch_dois])
                conn.executemany(
                    "INSERT OR REPLACE INTO promo_citing_works (cited_doi, citing_id, citing_date) VALUES (?, ?, ?)",
                    [(doi, wid, wdate) for doi, works in found.items() for wid, wdate in works],
                )
                conn.executemany(
                    "UPDATE promo_paper_dates SET citing_fetched_count = ?, citing_synced_at = datetime('now') WHERE doi = ?",
                    [(expected_counts.get(d, 0), d) for d in batch_dois],
                )
            done_papers += len(batch)
            run.progress(done_papers, len(rows))
        run.stage(
            "openalex",
            "done",
            f"{len(dates)} papers checked, {len(settled)} with final numbers skipped; dated citations updated for "
            f"{done_papers} papers ({client.requests_made} OpenAlex requests)",
            count=done_papers,
        )
    except openalex_src.BudgetExhausted as exc:
        run.stage("openalex", "paused", f"{exc}. {done_papers} of {len(rows)} papers done; the rest resume next sync.", count=done_papers)


# ---------------------------------------------------------------- Crossref
def _stage_crossref(run: _Run, email: str | None) -> None:
    run.stage("crossref", "running", "Fetching DOI registration dates from Crossref")
    created = fetch_crossref_dates(email)
    with get_connection(run.db_path) as conn:
        conn.executemany(
            "INSERT INTO promo_crossref_dates (doi, created_date, fetched_at) VALUES (?, ?, datetime('now')) "
            "ON CONFLICT(doi) DO UPDATE SET created_date = excluded.created_date, fetched_at = excluded.fetched_at",
            list(created.items()),
        )
    run.stage("crossref", "done", f"{len(created)} registration dates", count=len(created))


# ---------------------------------------------------------------- Altmetric
def _save_altmetric(conn, rows: list[tuple[str, dict[str, Any]]]) -> None:
    conn.executemany(
        """
        INSERT INTO promo_altmetric (
            doi, status, altmetric_id, score, counts_json, readers_json, details_url, first_seen, fetched_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
        ON CONFLICT(doi) DO UPDATE SET
            status = excluded.status, altmetric_id = excluded.altmetric_id, score = excluded.score,
            counts_json = excluded.counts_json, readers_json = excluded.readers_json,
            details_url = excluded.details_url, first_seen = excluded.first_seen,
            fetched_at = excluded.fetched_at
        """,
        [
            (
                doi,
                res["status"],
                res.get("altmetric_id"),
                res.get("score"),
                json.dumps(res.get("counts") or {}),
                json.dumps(res.get("readers") or {}),
                res.get("details_url"),
                res.get("first_seen"),
            )
            for doi, res in rows
        ],
    )


def _stage_altmetric(
    run: _Run, api_key: str | None, api_secret: str | None = None, *, max_per_run: int = ALTMETRIC_MAX_PER_RUN
) -> None:
    if not api_key:
        run.stage("altmetric", "not_configured", "Add ALTMETRIC_API_KEY (and ALTMETRIC_API_SECRET for Explorer) to .env")
        return
    if api_secret:
        _stage_altmetric_explorer(run, api_key, api_secret)
    else:
        _stage_altmetric_details(run, api_key, max_per_run=max_per_run)


def _stage_altmetric_explorer(run: _Run, api_key: str, api_secret: str) -> None:
    """One bulk pull of everything Altmetric tracks for the journals; papers it does not return have no attention."""
    with get_connection(run.db_path) as conn:
        known = _family_dois(conn)
    run.stage("altmetric", "running", "Fetching the journals' research outputs from Altmetric Explorer")
    try:
        found = altmetric_src.fetch_explorer_outputs(api_key, api_secret, on_page=run.progress)
    except altmetric_src.AltmetricRateLimited as exc:
        run.stage("altmetric", "paused", str(exc), count=0)
        return
    except altmetric_src.AltmetricAuthError as exc:
        run.stage("altmetric", "failed", str(exc), count=0)
        return
    none = {"status": "not_found", "score": 0.0, "counts": {}, "readers": {}}
    rows = [(doi, found.get(doi, none)) for doi in sorted(known)]
    with get_connection(run.db_path) as conn:
        _save_altmetric(conn, rows)
    mentioned = sum(1 for _, res in rows if res.get("counts"))
    run.stage(
        "altmetric", "done", f"{len(rows)} papers checked; {mentioned} have Altmetric mentions", count=len(rows)
    )


def _stage_altmetric_details(run: _Run, api_key: str, *, max_per_run: int = ALTMETRIC_MAX_PER_RUN) -> None:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=ALTMETRIC_REFRESH_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
    with get_connection(run.db_path) as conn:
        known = _family_dois(conn)
        fetched = {
            r["doi"]: (r["status"], r["fetched_at"])
            for r in conn.execute("SELECT doi, status, fetched_at FROM promo_altmetric").fetchall()
        }
    never = sorted(d for d in known if d not in fetched)
    stale = sorted(
        (d for d in known if d in fetched and (fetched[d][0] == "error" or fetched[d][1] < cutoff)),
        key=lambda d: fetched[d][1],
    )
    todo = (never + stale)[:max_per_run]
    if not todo:
        run.stage("altmetric", "done", "All papers checked within the last week", count=0)
        return

    session = requests.Session()
    done = 0
    tracked = 0
    run.stage("altmetric", "running", f"Checking {len(todo)} papers on Altmetric")
    run.progress(0, len(todo))
    try:
        for doi in todo:
            res = altmetric_src.fetch_altmetric(doi, api_key, session)
            with get_connection(run.db_path) as conn:
                _save_altmetric(conn, [(doi, res)])
            done += 1
            tracked += 1 if res["status"] == "ok" else 0
            if done % 20 == 0:
                run.progress(done, len(todo))
            time.sleep(altmetric_src.REQUEST_GAP_SECONDS)
        run.progress(done, len(todo))
        run.stage("altmetric", "done", f"{done} papers checked; {tracked} have Altmetric mentions", count=done)
    except altmetric_src.AltmetricRateLimited as exc:
        run.stage("altmetric", "paused", f"{exc}. {done} of {len(todo)} checked.", count=done)
    except altmetric_src.AltmetricAuthError as exc:
        run.stage("altmetric", "failed", str(exc), count=done)


# ---------------------------------------------------------------- Orchestration
def _run_job(run_id: int, db_path: Path, stages: tuple[str, ...]) -> dict[str, Any]:
    global _ACTIVE_RUN_ID
    settings = get_settings()
    run = _Run(db_path, run_id)
    status = "completed"
    error_msg: str | None = None
    try:
        if "crossref" in stages:
            try:
                _stage_crossref(run, settings.unpaywall_email)
            except Exception as exc:  # keep going with the other sources
                run.stage("crossref", "failed", str(exc)[:300])
        if "openalex" in stages:
            try:
                client = openalex_src.OpenAlexClient(api_key=settings.openalex_api_key, email=settings.unpaywall_email)
                _stage_openalex(run, client)
            except Exception as exc:
                run.stage("openalex", "failed", str(exc)[:300])
        if "altmetric" in stages:
            try:
                _stage_altmetric(run, settings.altmetric_api_key, settings.altmetric_api_secret)
            except Exception as exc:
                run.stage("altmetric", "failed", str(exc)[:300])
        if "radar" in stages:
            try:
                from backend.services.promotion.radar import sync_radar_data

                run.stage("radar", "running", "Refreshing live mentions & science media headlines")
                res = sync_radar_data(db_path=db_path)
                msg = f"{res['mentions_saved']} live mentions, {res['headlines_saved']} media headlines"
                if res.get("feed_errors"):
                    msg += f" ({len(res['feed_errors'])} feed errors)"
                if res.get("mentions_capped"):
                    msg = "Live mentions hit the Altmetric page limit, so some mentions from the last 30 days were not fetched · " + msg
                run.stage(
                    "radar",
                    "partial" if res.get("mentions_capped") else "done",
                    msg,
                    count=res["mentions_saved"] + res["headlines_saved"],
                )
            except Exception as exc:
                run.stage("radar", "failed", str(exc)[:300])

        failed_stages = [k for k, v in run.stages.items() if v.get("status") == "failed"]
        if failed_stages:
            status = "failed" if len(failed_stages) == len(run.stages) else "partial"
            error_msg = "; ".join(
                f"{k}: {run.stages[k].get('detail') or 'failed'}" for k in failed_stages
            )[:500]
    except Exception as exc:
        status = "failed"
        error_msg = str(exc)[:500]
    finally:
        with get_connection(db_path) as conn:
            conn.execute(
                """
                UPDATE promo_sync_runs
                SET status = ?,
                    stage = NULL,
                    error_message = COALESCE(?, error_message),
                    finished_at = datetime('now')
                WHERE id = ?
                """,
                (status, error_msg, run_id),
            )
        with _LOCK:
            if _ACTIVE_RUN_ID == run_id:
                _ACTIVE_RUN_ID = None
    return {"run_id": run_id, "status": status, "stages": run.stages}


def close_interrupted_promo_runs(db_path: Path | str) -> int:
    """Mark any orphaned 'running' promotion sync rows as 'interrupted'."""
    target = Path(db_path)
    if not target.exists():
        return 0
    with get_connection(target) as conn:
        cur = conn.execute(
            """
            UPDATE promo_sync_runs
            SET status = 'interrupted',
                stage = NULL,
                error_message = COALESCE(error_message, 'Interrupted by server restart'),
                finished_at = datetime('now')
            WHERE status = 'running'
            """
        )
        return int(cur.rowcount or 0)


def start_promotion_sync(
    db_path: Path | str | None = None,
    *,
    stages: tuple[str, ...] | None = None,
    background: bool = True,
) -> dict[str, Any]:
    global _ACTIVE_RUN_ID
    target = Path(db_path) if db_path is not None else get_settings().db_path
    init_db(target)
    chosen = tuple(s for s in (stages or ALL_STAGES) if s in ALL_STAGES)
    with _LOCK:
        if _ACTIVE_RUN_ID is not None:
            return {"status": "already_running", "run_id": _ACTIVE_RUN_ID}
        with get_connection(target) as conn:
            # A run left 'running' by a killed process is closed off first
            conn.execute(
                """
                UPDATE promo_sync_runs
                SET status = 'interrupted',
                    stage = NULL,
                    error_message = COALESCE(error_message, 'Interrupted by server restart'),
                    finished_at = datetime('now')
                WHERE status = 'running'
                """
            )
            run_id = int(conn.execute("INSERT INTO promo_sync_runs (status) VALUES ('running')").lastrowid)
        _ACTIVE_RUN_ID = run_id

    if background:
        threading.Thread(target=_run_job, args=(run_id, target, chosen), daemon=True).start()
        return {"status": "started", "run_id": run_id, "stages": list(chosen)}
    return _run_job(run_id, target, chosen)


def data_through_date(today: date | None = None) -> date:
    """Citations are counted up to two weeks ago: OpenAlex is still adding the most recent ones."""
    return (today or datetime.now(timezone.utc).date()) - timedelta(days=14)


def _should_run_promotion_sync(db_path: Path, interval_hours: float = 24.0) -> bool:
    """Return True if an automatic Promotion / Altmetric refresh is due for today's fixed slot."""
    if interval_hours <= 0 or not db_path.exists() or is_promo_sync_running():
        return False
    from backend.services.citations.sync import is_sync_running
    from backend.services.cns.sync import is_cns_sync_running
    from backend.services.schedule import is_daily_slot_due, parse_daily_hhmm, parse_sqlite_utc

    if is_sync_running() or is_cns_sync_running():
        return False

    settings = get_settings()
    hour, minute = parse_daily_hhmm(settings.auto_sync_time)
    with get_connection(db_path) as conn:
        has_dois = conn.execute(
            "SELECT 1 FROM publications WHERE doi IS NOT NULL AND TRIM(doi) != '' LIMIT 1"
        ).fetchone()
        if not has_dois:
            return False

        recent_failed = conn.execute(
            """
            SELECT 1 FROM promo_sync_runs
            WHERE status IN ('failed', 'partial')
              AND finished_at IS NOT NULL
              AND (julianday('now') - julianday(finished_at)) * 24.0 < 1.0
            LIMIT 1
            """,
        ).fetchone()
        if recent_failed:
            return False

        completed = conn.execute(
            """
            SELECT finished_at FROM promo_sync_runs
            WHERE status = 'completed' AND finished_at IS NOT NULL
            ORDER BY id DESC LIMIT 1
            """
        ).fetchone()
        last_completed = parse_sqlite_utc(completed["finished_at"]) if completed else None
        return is_daily_slot_due(
            last_completed,
            hour=hour,
            minute=minute,
            offset_minutes=10,
            tz_offset_hours=settings.auto_sync_tz_offset_hours,
        )


def _promo_scheduler_loop(db_path: Path, interval_hours: float) -> None:
    # Staggered after Citations (+60s) and CNS (+90s) so SQLite and OpenAlex never collide at boot
    if _PROMO_SCHEDULER_STOP.wait(120):
        return
    while not _PROMO_SCHEDULER_STOP.is_set():
        try:
            if _should_run_promotion_sync(db_path, interval_hours=interval_hours):
                start_promotion_sync(db_path=db_path, background=True)
        except Exception:
            pass
        if _PROMO_SCHEDULER_STOP.wait(60):
            return


def start_promotion_auto_scheduler(db_path: Path, interval_hours: float = 24.0) -> None:
    """Start a quiet daemon thread that refreshes Promotion & Altmetric data on schedule."""
    global _PROMO_SCHEDULER_THREAD
    if _PROMO_SCHEDULER_THREAD and _PROMO_SCHEDULER_THREAD.is_alive():
        return
    _PROMO_SCHEDULER_STOP.clear()
    _PROMO_SCHEDULER_THREAD = threading.Thread(
        target=_promo_scheduler_loop,
        args=(Path(db_path), float(interval_hours)),
        daemon=True,
        name="auto-promo-sync",
    )
    _PROMO_SCHEDULER_THREAD.start()


def stop_promotion_auto_scheduler() -> None:
    """Signal the Promotion background auto-scheduler to exit cleanly."""
    global _PROMO_SCHEDULER_THREAD
    _PROMO_SCHEDULER_STOP.set()
    t = _PROMO_SCHEDULER_THREAD
    _PROMO_SCHEDULER_THREAD = None
    if t and t.is_alive():
        t.join(timeout=2)
