"""Main dashboard analytics endpoints (ready to be expanded from dashboard specs)."""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/overview")
def dashboard_overview() -> dict[str, str]:
    """Placeholder endpoint for high-level dashboard KPIs and summaries."""
    return {"status": "scaffold", "message": "Dashboard endpoints will be wired here."}
