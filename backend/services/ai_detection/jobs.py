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
from backend.services.ai_detection.pipeline import run_analysis

log = logging.getLogger(__name__)


class JobQueue(ABC):
    @abstractmethod
    def submit(self, analysis_id: int, db_path: Path | str) -> None:
        ...


class InlineJobQueue(JobQueue):
    """Runs the analysis synchronously (tests, scripts)."""

    def submit(self, analysis_id: int, db_path: Path | str) -> None:
        run_analysis(analysis_id, db_path)


class ThreadJobQueue(JobQueue):
    def __init__(self) -> None:
        self._q: queue.Queue[tuple[int, str]] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._recovered: set[str] = set()

    def _ensure_worker(self, db_path: str) -> None:
        with self._lock:
            if db_path not in self._recovered:
                # Re-queue work interrupted by a restart.
                self._recovered.add(db_path)
                for aid in repo.ids_with_status((repo.STATUS_QUEUED, repo.STATUS_RUNNING), db_path):
                    self._q.put((aid, db_path))
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._work, name="ai-detection-worker", daemon=True)
                self._thread.start()

    def _work(self) -> None:
        while True:
            analysis_id, db_path = self._q.get()
            try:
                row = repo.get_analysis_row(analysis_id, db_path)
                if row and row["status"] in (repo.STATUS_QUEUED, repo.STATUS_RUNNING):
                    run_analysis(analysis_id, db_path)
            except Exception:
                log.exception("worker crashed on analysis %s", analysis_id)
            finally:
                self._q.task_done()

    def submit(self, analysis_id: int, db_path: Path | str) -> None:
        db = str(db_path)
        already_recovered = db in self._recovered
        self._ensure_worker(db)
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
