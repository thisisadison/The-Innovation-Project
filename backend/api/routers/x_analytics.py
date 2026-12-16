"""FastAPI endpoints for X (Twitter) Analytics CSV/Excel uploads and queries."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile

from backend.api.deps import get_db_path
from backend.db.database import get_connection
from backend.services.x_analytics.analytics import get_x_dashboard, get_x_status
from backend.services.x_analytics.importer import import_x_file

router = APIRouter(prefix="/x-analytics", tags=["x-analytics"])

_MAX_UPLOAD_BYTES = 20 * 1024 * 1024
_ALLOWED_EXTS = (".csv", ".xlsx", ".xlsm")


@router.get("/status")
def x_status(db_path: Path = Depends(get_db_path)) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_x_status(conn)


@router.get("/dashboard")
def x_dashboard(
    window: str = Query(default="30d"),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    q: str | None = Query(default=None),
    sort_by: str = Query(default="impressions"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=5, le=100),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_x_dashboard(
            conn,
            window=window,
            date_from=date_from or None,
            date_to=date_to or None,
            q=q or None,
            sort_by=sort_by,
            sort_dir=sort_dir,
            page=page,
            page_size=page_size,
        )


@router.post("/upload")
async def x_upload(
    files: list[UploadFile] = File(...),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    if not files:
        raise HTTPException(status_code=400, detail="No files provided.")

    results: list[dict[str, Any]] = []
    for up in files:
        name = up.filename or "upload.csv"
        if not name.lower().endswith(_ALLOWED_EXTS):
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file '{name}'. Upload an X Analytics .csv or .xlsx export.",
            )
        content = await up.read()
        if not content:
            raise HTTPException(status_code=400, detail=f"File '{name}' is empty.")
        if len(content) > _MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=400, detail=f"File '{name}' exceeds 20 MB limit.")
        try:
            res = import_x_file(content, name, db_path)
            results.append(res)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    with get_connection(db_path) as conn:
        status = get_x_status(conn)
    return {"uploaded": results, "status": status}
