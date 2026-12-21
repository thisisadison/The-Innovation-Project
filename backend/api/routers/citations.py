"""Live OpenAlex citation sync and bibliometric impact endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Query

from backend.api.deps import get_db_path
from backend.api.routers.dashboard import _parse_filter
from backend.db.database import get_connection
from backend.services.citations.analytics import (
    get_citation_drivers,
    get_citation_geography,
    get_citation_overview,
    get_citation_spikes,
    get_citation_status,
    get_internal_hot_topics,
    get_top_cited_papers,
)
from backend.services.citations.impact_factor import get_estimated_impact_factors
from backend.services.citations.sync import start_citation_sync
from backend.services.publications.analytics import DashboardFilter

router = APIRouter(prefix="/citations", tags=["citations"])


@router.get("/status")
def citations_status(db_path: Path = Depends(get_db_path)) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_citation_status(conn)


@router.post("/sync")
def citations_sync(db_path: Path = Depends(get_db_path)) -> dict[str, Any]:
    """Trigger a full live OpenAlex refresh in the background."""
    return start_citation_sync(db_path=db_path, background=True)


@router.get("/overview")
def citations_overview(
    flt: DashboardFilter = Depends(_parse_filter),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_citation_overview(conn, flt)


@router.get("/impact-factor")
def citations_impact_factor(
    flt: DashboardFilter = Depends(_parse_filter),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    """Estimated two-year impact factor per journal and year (OpenAlex citations; journal scope only)."""
    with get_connection(db_path) as conn:
        return get_estimated_impact_factors(conn, flt.journals)


@router.get("/drivers")
def citations_drivers(
    flt: DashboardFilter = Depends(_parse_filter),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_citation_drivers(conn, flt)


@router.get("/top-papers")
def citations_top_papers(
    flt: DashboardFilter = Depends(_parse_filter),
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    international_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=5, le=100),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_top_cited_papers(
            conn,
            flt,
            q=q,
            category=category,
            international_only=international_only,
            page=page,
            page_size=page_size,
        )


@router.get("/spikes")
def citations_spikes(
    flt: DashboardFilter = Depends(_parse_filter),
    window: str = Query(default="14d"),
    pub_age: str = Query(default="all", pattern="^(all|24m|12m|6m)$"),
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    international_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=5, le=100),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_citation_spikes(
            conn,
            flt,
            window=window,
            pub_age=pub_age,
            q=q,
            category=category,
            international_only=international_only,
            page=page,
            page_size=page_size,
        )


@router.get("/geography")
def citations_geography(
    flt: DashboardFilter = Depends(_parse_filter),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_citation_geography(conn, flt)


@router.get("/topics")
def citations_hot_topics(
    flt: DashboardFilter = Depends(_parse_filter),
    sort_by: str = Query(default="cites_ytd"),
    field: str | None = Query(default=None),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=5, le=100),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_internal_hot_topics(
            conn,
            flt,
            sort_by=sort_by,
            field=field or None,
            q=q,
            page=page,
            page_size=page_size,
        )
