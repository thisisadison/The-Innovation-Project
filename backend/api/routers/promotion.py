"""Promotional effectiveness endpoints: sync status, citation windows, platform footprint and the score."""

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
    get_score_table,
)
from backend.services.promotion.sync import ALL_STAGES, start_promotion_sync
from backend.services.publications.analytics import DashboardFilter

router = APIRouter(prefix="/promotion", tags=["promotion"])


def _weights(
    w_timeliness: float = Query(default=25, ge=0, le=100),
    w_spread: float = Query(default=25, ge=0, le=100),
    w_attention: float = Query(default=25, ge=0, le=100),
    w_impact: float = Query(default=25, ge=0, le=100),
) -> dict[str, float]:
    return {"timeliness": w_timeliness, "spread": w_spread, "attention": w_attention, "impact": w_impact}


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


@router.get("/scores")
def promotion_scores(
    flt: DashboardFilter = Depends(_parse_filter),
    weights: dict[str, float] = Depends(_weights),
    sort: str = Query(default="score"),
    direction: str = Query(default="desc", pattern="^(asc|desc)$"),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=5, le=100),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_score_table(
            conn, flt, weights=weights, sort=sort, direction=direction, q=q, page=page, page_size=page_size
        )


@router.get("/platforms")
def promotion_platforms(
    flt: DashboardFilter = Depends(_parse_filter),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_platforms(conn, flt)
