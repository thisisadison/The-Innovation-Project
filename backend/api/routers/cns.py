"""Isolated REST API router for CNS (Cell, Nature, Science) benchmarks."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.api.deps import get_db_path
from backend.db.database import get_connection
from backend.services.cns.analytics import (
    get_cns_frontiers,
    get_cns_head_to_head,
    get_cns_status,
    get_cns_top_papers,
    get_global_hot_topics,
    get_preprint_hot_topics,
)
from backend.services.cns.authors import get_topic_authors
from backend.services.cns.sync import start_cns_sync

router = APIRouter(prefix="/cns", tags=["cns-benchmarks"])


@router.get("/status")
def cns_status(db_path: Path = Depends(get_db_path)) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_cns_status(conn)


@router.post("/sync")
def cns_sync(db_path: Path = Depends(get_db_path)) -> dict[str, Any]:
    """Trigger an isolated background CNS benchmark refresh via OpenAlex."""
    return start_cns_sync(db_path=db_path, background=True)


@router.get("/head-to-head")
def cns_head_to_head(
    year_from: int = Query(default=2020, ge=2020, le=2100),
    year_to: int | None = Query(default=None, ge=2020, le=2100),
    competitors: str = Query(default="CELL,NATURE,SCIENCE"),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    comp_tuple = tuple(c.strip().upper() for c in competitors.split(",") if c.strip())
    with get_connection(db_path) as conn:
        return get_cns_head_to_head(
            conn,
            year_from=year_from,
            year_to=year_to,
            competitors=comp_tuple,
        )


@router.get("/frontiers")
def cns_frontiers(
    window: str = Query(default="3y"),
    journal: str = Query(default="ALL"),
    field: str | None = Query(default=None),
    only_whitespace: bool = Query(default=False),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_cns_frontiers(
            conn,
            window=window,
            journal=journal,
            field=field or None,
            only_whitespace=only_whitespace,
        )


@router.get("/top-papers")
def cns_top_papers(
    window: str = Query(default="3y"),
    journal: str = Query(default="ALL"),
    year: int | None = Query(default=None, ge=2020, le=2100),
    field: str | None = Query(default=None),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=5, le=100),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_cns_top_papers(
            conn,
            window=window,
            journal=journal,
            year=year,
            field=field or None,
            q=q,
            page=page,
            page_size=page_size,
        )


@router.get("/global-topics")
def cns_global_topics(
    window: str = Query(default="6m"),
    field: str | None = Query(default=None),
    sort_by: str = Query(default="momentum"),
    only_gaps: bool = Query(default=False),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_global_hot_topics(
            conn,
            window=window,
            field=field or None,
            sort_by=sort_by,
            only_gaps=only_gaps,
        )


@router.get("/preprint-topics")
def cns_preprint_topics(
    window: str = Query(default="30d"),
    server: str = Query(default="ALL"),
    field: str | None = Query(default=None),
    sort_by: str = Query(default="momentum"),
    only_gaps: bool = Query(default=False),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_preprint_hot_topics(
            conn,
            window=window,
            server=server,
            field=field or None,
            sort_by=sort_by,
            only_gaps=only_gaps,
        )


@router.get("/topic-authors")
def cns_topic_authors(
    topic_id: str = Query(..., min_length=2),
    scope: str = Query(default="global", pattern="^(global|cns|preprints)$"),
    topic_name: str | None = Query(default=None),
    field_name: str | None = Query(default=None),
    refresh: bool = Query(default=False),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        try:
            return get_topic_authors(
                conn,
                topic_id=topic_id,
                scope=scope,
                topic_name=topic_name or None,
                field_name=field_name or None,
                refresh=refresh,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"OpenAlex author lookup failed: {exc}") from exc
