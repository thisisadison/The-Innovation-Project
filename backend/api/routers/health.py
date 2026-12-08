"""Health-check endpoint."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends

from backend.api.deps import get_db_path
from backend.db.database import get_connection

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check(db_path: Path = Depends(get_db_path)) -> dict[str, str]:
    with get_connection(db_path) as conn:
        conn.execute("SELECT 1").fetchone()
    return {"status": "ok"}
