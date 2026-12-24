"""Promotional effectiveness endpoints: sync status, the citation comparison and where papers were shared."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Query

from backend.api.deps import get_db_path
from backend.api.routers.dashboard import _parse_filter
from backend.db.database import get_connection
from backend.services.promotion.analytics import (
    get_effectiveness,
    get_platforms,
    get_promotion_status,
)
from backend.services.promotion.radar import get_radar_payload, sync_radar_data
from backend.services.promotion.sync import ALL_STAGES, start_promotion_sync
from backend.services.publications.analytics import DashboardFilter

router = APIRouter(prefix="/promotion", tags=["promotion"])


@router.get("/status")
def promotion_status(db_path: Path = Depends(get_db_path)) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_promotion_status(conn)


@router.post("/sync")
def promotion_sync(
    sources: str | None = Query(default=None, description=f"Comma-separated subset of: {', '.join(ALL_STAGES)}"),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    stages = tuple(s.strip() for s in sources.split(",") if s.strip()) if sources else None
    return start_promotion_sync(db_path, stages=stages, background=True)


@router.get("/effectiveness")
def promotion_effectiveness(
    flt: DashboardFilter = Depends(_parse_filter),
    window: str = Query(default="6m", pattern="^(3m|6m|1y)$"),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_effectiveness(conn, flt, window=window)


@router.get("/platforms")
def promotion_platforms(
    flt: DashboardFilter = Depends(_parse_filter),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_platforms(conn, flt)


@router.get("/radar")
def promotion_radar(
    flt: DashboardFilter = Depends(_parse_filter),
    days: int = Query(default=7, ge=1, le=30),
    category: str = Query(default="all", pattern="^(all|news|x|social|policy_patent|other)$"),
    source: str = Query(default="all"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_radar_payload(
            conn,
            flt,
            days=days,
            category=category,
            source=source,
            page=page,
            page_size=page_size,
        )


@router.post("/radar/refresh")
def promotion_radar_refresh(db_path: Path = Depends(get_db_path)) -> dict[str, Any]:
    return sync_radar_data(db_path=db_path, include_mentions=True, include_headlines=True)
