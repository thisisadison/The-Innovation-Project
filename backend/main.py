"""FastAPI application entry point."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from starlette.types import Scope

from backend.api.routers import ai_detection, auth, citations, cns, dashboard, ethics, health, i18n, papers, promotion, x_analytics
from backend.config import get_settings
from backend.db.backup import ensure_daily_backup
from backend.db.database import get_connection, init_db
from backend.services.auth import DashboardAuthMiddleware
from backend.services.citations.sync import (
    close_interrupted_citation_runs,
    start_daily_citation_scheduler,
    stop_daily_citation_scheduler,
)
from backend.services.cns.sync import (
    close_interrupted_cns_runs,
    start_cns_auto_scheduler,
    stop_cns_auto_scheduler,
)
from backend.services.promotion.sync import (
    close_interrupted_promo_runs,
    start_promotion_auto_scheduler,
    stop_promotion_auto_scheduler,
)
from backend.services.publications.importer import import_excel_workbook

logger = logging.getLogger(__name__)


def _auto_seed_default_workbook() -> None:
    """If publications table is empty and a default workbook exists in data/, import it."""
    settings = get_settings()
    default_xlsx = settings.data_dir / "innovation_publications.xlsx"
    if not default_xlsx.exists():
        return
    with get_connection(settings.db_path) as conn:
        count = conn.execute("SELECT COUNT(*) AS cnt FROM publications").fetchone()["cnt"]
    if count == 0:
        import_excel_workbook(default_xlsx, db_path=settings.db_path)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    init_db(settings.db_path)
    close_interrupted_citation_runs(settings.db_path)
    close_interrupted_cns_runs(settings.db_path)
    close_interrupted_promo_runs(settings.db_path)
    if not os.environ.get("PYTEST_CURRENT_TEST"):
        try:
            ensure_daily_backup(settings.db_path)
        except Exception as exc:
            logger.warning("Startup daily SQLite backup failed: %s", exc)
    _auto_seed_default_workbook()
    ai_detection.resume_interrupted(settings.db_path)
    if settings.auto_sync_daily and not os.environ.get("PYTEST_CURRENT_TEST"):
        start_daily_citation_scheduler(settings.db_path)
    if settings.auto_sync_cns and settings.auto_sync_cns_interval_hours > 0 and not os.environ.get("PYTEST_CURRENT_TEST"):
        start_cns_auto_scheduler(settings.db_path, interval_hours=settings.auto_sync_cns_interval_hours)
    if settings.auto_sync_promo and settings.auto_sync_promo_interval_hours > 0 and not os.environ.get("PYTEST_CURRENT_TEST"):
        start_promotion_auto_scheduler(settings.db_path, interval_hours=settings.auto_sync_promo_interval_hours)
    try:
        yield
    finally:
        stop_daily_citation_scheduler()
        stop_cns_auto_scheduler()
        stop_promotion_auto_scheduler()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.2.0",
        lifespan=lifespan,
    )

    # Add auth middleware before CORS so CORS wraps 401/403 responses too
    app.add_middleware(DashboardAuthMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router, prefix="/api")
    app.include_router(auth.router, prefix="/api")
    app.include_router(i18n.router, prefix="/api")
    app.include_router(dashboard.router, prefix="/api")
    app.include_router(citations.router, prefix="/api")
    app.include_router(cns.router, prefix="/api")
    app.include_router(papers.router, prefix="/api")
    app.include_router(ai_detection.router, prefix="/api")
    app.include_router(ethics.router, prefix="/api")
    app.include_router(promotion.router, prefix="/api")
    app.include_router(x_analytics.router, prefix="/api")

    frontend_dir = settings.project_root / "frontend"
    if frontend_dir.exists() and (frontend_dir / "index.html").exists():
        app.mount("/", _NoCacheAppStaticFiles(directory=str(frontend_dir), html=True), name="frontend")

    return app


class _NoCacheAppStaticFiles(StaticFiles):
    """Serve app HTML/JS/CSS with no-cache so git-pulled updates apply without hard refresh."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        resp = await super().get_response(path, scope)
        norm = path.lstrip("/")
        if (not norm.startswith("vendor/") and norm.endswith((".html", ".js", ".css"))) or norm in ("", ".", "/"):
            resp.headers["Cache-Control"] = "no-cache, must-revalidate"
        return resp


app = create_app()
