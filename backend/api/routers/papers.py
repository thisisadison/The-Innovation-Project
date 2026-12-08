"""Endpoints for the paper PDF downloader feature."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.api.deps import get_db_path
from backend.schemas.papers import BatchOverview, BatchSummaryResponse, PaperRecord
from backend.services.papers.repository import batch_summary, fetch_batch_rows, list_batches

router = APIRouter(prefix="/papers", tags=["papers"])


@router.get("/batches", response_model=list[BatchOverview])
def get_batches(db_path: Path = Depends(get_db_path)) -> list[BatchOverview]:
    rows = list_batches(db_path=db_path)
    return [
        BatchOverview(
            batch_name=r["batch_name"],
            total=r["total"],
            automated=r["automated"],
            manual=r["manual"],
            downloaded=r["downloaded"],
            coverage_pct=round(100.0 * r["downloaded"] / r["total"], 1) if r["total"] else 0.0,
            last_updated=r["last_updated"],
        )
        for r in rows
    ]


@router.get("/batches/{batch_name}/summary", response_model=BatchSummaryResponse)
def get_batch_summary(batch_name: str, db_path: Path = Depends(get_db_path)) -> BatchSummaryResponse:
    counts = batch_summary(batch_name, db_path=db_path)
    if not counts:
        raise HTTPException(status_code=404, detail=f"Batch '{batch_name}' not found")
    total = sum(counts.values())
    downloaded = sum(v for k, v in counts.items() if k.startswith("downloaded"))
    return BatchSummaryResponse(
        batch_name=batch_name,
        total=total,
        downloaded=downloaded,
        coverage_pct=round(100.0 * downloaded / total, 1) if total else 0.0,
        status_counts=counts,
    )


@router.get("/batches/{batch_name}", response_model=list[PaperRecord])
def get_batch_papers(
    batch_name: str,
    status: list[str] | None = Query(default=None, description="Optional download_status filter(s)"),
    db_path: Path = Depends(get_db_path),
) -> list[PaperRecord]:
    rows = fetch_batch_rows(batch_name, statuses=status, db_path=db_path)
    if not rows and not status:
        raise HTTPException(status_code=404, detail=f"Batch '{batch_name}' not found")
    return [PaperRecord(**r) for r in rows]


# TODO: POST /batches/{batch_name}/run (background job + progress streaming)
# TODO: POST /batches/{batch_name}/manual-upload (web replacement for CLI assist)
