"""Background job queue for analyses.

``ThreadJobQueue`` runs one worker thread in-process (right for a laptop: CPU-bound models must not run in
parallel). When the dashboard is hosted, swap in an RQ/Celery-backed implementation of ``JobQueue``.
"""

from __future__ import annotations

import logging
import queue
import threading
from abc import ABC, abstractmethod
from pathlib import Path

from backend.services.ai_detection import repository as repo
from backend.services.ai_detection.pipeline import run_analysis, run_reference_check

log = logging.getLogger(__name__)


class JobQueue(ABC):
    @abstractmethod
    def submit(self, analysis_id: int, db_path: Path | str) -> None:
        ...


class InlineJobQueue(JobQueue):
    """Runs the analysis synchronously (tests, scripts)."""

    def submit(self, analysis_id: int, db_path: Path | str) -> None:
        run_analysis(analysis_id, db_path)
        run_reference_check(analysis_id, db_path)


class ThreadJobQueue(JobQueue):
    """Two workers: one for the AI check (CPU-bound, seconds per paper) and one for the reference lookups (waiting on
    rate-limited public services, up to minutes per paper), so a long reference list never holds up the next paper."""

    def __init__(self) -> None:
        self._q: queue.Queue[tuple[int, str]] = queue.Queue()
        self._refs: queue.Queue[tuple[int, str]] = queue.Queue()
        self._threads: dict[str, threading.Thread] = {}
        self._lock = threading.Lock()
        self._recovered: set[str] = set()

    def _ensure_workers(self, db_path: str) -> None:
        with self._lock:
            if db_path not in self._recovered:
                # Re-queue work interrupted by a restart.
                self._recovered.add(db_path)
                for aid in repo.ids_with_status((repo.STATUS_QUEUED, repo.STATUS_RUNNING), db_path):
                    self._q.put((aid, db_path))
                for aid in repo.ids_with_pending_references(db_path):
                    self._refs.put((aid, db_path))
            for name, jobs, run in (("ai-detection-worker", self._q, self._run_one),
                                    ("ai-detection-references", self._refs, run_reference_check)):
                if name not in self._threads or not self._threads[name].is_alive():
                    self._threads[name] = threading.Thread(target=self._loop, args=(jobs, run), name=name, daemon=True)
                    self._threads[name].start()

    def _run_one(self, analysis_id: int, db_path: str) -> None:
        row = repo.get_analysis_row(analysis_id, db_path)
        if row and row["status"] in (repo.STATUS_QUEUED, repo.STATUS_RUNNING):
            run_analysis(analysis_id, db_path)
            self._refs.put((analysis_id, db_path))

    @staticmethod
    def _loop(jobs: queue.Queue[tuple[int, str]], run) -> None:
        while True:
            analysis_id, db_path = jobs.get()
            try:
                run(analysis_id, db_path)
            except Exception:
                log.exception("worker crashed on analysis %s", analysis_id)
            finally:
                jobs.task_done()

    def resume(self, db_path: Path | str) -> None:
        """Pick up analyses a restart interrupted (still queued or running), and reference checks left unfinished."""
        self._ensure_workers(str(db_path))

    def submit(self, analysis_id: int, db_path: Path | str) -> None:
        db = str(db_path)
        already_recovered = db in self._recovered
        self._ensure_workers(db)
        if already_recovered:
            self._q.put((analysis_id, db))
        # (on first use the recovery scan above already picked up this queued analysis)

    def pending(self) -> int:
        return self._q.qsize()


_default_queue: ThreadJobQueue | None = None


def get_default_queue() -> ThreadJobQueue:
    global _default_queue
    if _default_queue is None:
        _default_queue = ThreadJobQueue()
    return _default_queue
