"""Main dashboard analytics, publications search, CSV export, and Excel import endpoints."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse

from backend.api.deps import get_db_path
from backend.config import Settings, get_settings
from backend.db.database import get_connection
from backend.services.publications.analytics import (
    DashboardFilter,
    get_categories,
    get_collections,
    get_data_quality,
    get_filter_options,
    get_journal_comparison,
    get_overview,
    get_trends,
    get_wechat_analytics,
    search_publications,
)
from backend.services.publications.importer import import_excel_workbook

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _parse_filter(
    year_from: int | None = Query(default=None, ge=2000, le=2100),
    year_to: int | None = Query(default=None, ge=2000, le=2100),
    journals: str | None = Query(default=None, description="Comma-separated journal codes or names"),
    macro_category: str | None = Query(default=None),
    include_planned: bool = Query(default=True),
) -> DashboardFilter:
    j_tuple: tuple[str, ...] = ()
    if journals:
        j_tuple = tuple(tok.strip() for tok in journals.split(",") if tok.strip())
    return DashboardFilter(
        year_from=year_from,
        year_to=year_to,
        journals=j_tuple,
        macro_category=macro_category or None,
        include_planned=include_planned,
    )


@router.get("/filters")
def dashboard_filters(db_path: Path = Depends(get_db_path)) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_filter_options(conn)


@router.get("/overview")
def dashboard_overview(
    flt: DashboardFilter = Depends(_parse_filter),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_overview(conn, flt)


@router.get("/journals")
def dashboard_journals(
    flt: DashboardFilter = Depends(_parse_filter),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_journal_comparison(conn, flt)


@router.get("/trends")
def dashboard_trends(
    flt: DashboardFilter = Depends(_parse_filter),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_trends(conn, flt)


@router.get("/categories")
def dashboard_categories(
    flt: DashboardFilter = Depends(_parse_filter),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_categories(conn, flt)


@router.get("/collections")
def dashboard_collections(
    flt: DashboardFilter = Depends(_parse_filter),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_collections(conn, flt)


@router.get("/wechat")
def dashboard_wechat(
    flt: DashboardFilter = Depends(_parse_filter),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_wechat_analytics(conn, flt)


@router.get("/publications")
def dashboard_publications(
    flt: DashboardFilter = Depends(_parse_filter),
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    collection: str | None = Query(default=None, description="Virtual Collection Roman code e.g. I, II, IV"),
    wechat_status: str | None = Query(default=None, pattern="^(promoted|pending|not_promoted)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=5, le=100),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return search_publications(
            conn,
            flt,
            q=q,
            category=category,
            collection_code=collection,
            wechat_status=wechat_status,
            page=page,
            page_size=page_size,
        )


@router.get("/publications/export.csv")
def export_publications_csv(
    flt: DashboardFilter = Depends(_parse_filter),
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    collection: str | None = Query(default=None),
    wechat_status: str | None = Query(default=None),
    db_path: Path = Depends(get_db_path),
) -> StreamingResponse:
    with get_connection(db_path) as conn:
        result = search_publications(
            conn,
            flt,
            q=q,
            category=category,
            collection_code=collection,
            wechat_status=wechat_status,
            page=1,
            page_size=10000,
        )

    buf = io.StringIO()
    # UTF-8 BOM ensures Excel opens Chinese characters cleanly
    buf.write("\ufeff")
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Journal",
            "Code",
            "Volume",
            "Issue",
            "Issue Date",
            "Planned",
            "Title",
            "Chinese Title",
            "Category",
            "Macro Category",
            "DOI",
            "Disciplines",
            "Virtual Collections",
            "WeChat Status",
            "WeChat Date",
            "WeChat Lag (Days)",
        ]
    )
    for item in result["items"]:
        writer.writerow(
            [
                item["journal_name"],
                item["journal_code"],
                item["volume"],
                item["issue"],
                item["issue_date"] or "",
                "Yes" if item["is_planned"] else "No",
                item["title"],
                item["chinese_title"] or "",
                item["category"],
                item["macro_category"],
                item["doi_url"] or item["doi"] or "",
                "; ".join(item["disciplines"]),
                "; ".join(item["collections"]),
                item["wechat_status"],
                item["wechat_date"] or "",
                "" if item["wechat_lag_days"] is None else item["wechat_lag_days"],
            ]
        )

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="innovation_publications_export.csv"'},
    )


@router.get("/quality")
def dashboard_quality(db_path: Path = Depends(get_db_path)) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_data_quality(conn)


@router.post("/import")
async def import_workbook_upload(
    file: UploadFile = File(...),
    settings: Settings = Depends(get_settings),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    """Upload a master Innovation Excel workbook (.xlsx) and refresh the database."""
    raw_name = file.filename or "uploaded_publications.xlsx"
    if not raw_name.lower().endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="Please upload an Excel .xlsx file.")

    safe_name = re.sub(r"[^A-Za-z0-9._\-\u4e00-\u9fff]+", "_", Path(raw_name).name)
    upload_dir = settings.data_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    saved_path = upload_dir / safe_name

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    saved_path.write_bytes(content)

    try:
        summary = import_excel_workbook(saved_path, db_path=db_path, source_filename=raw_name)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Failed to parse Excel workbook: {exc}") from exc

    return {"status": "ok", "summary": asdict(summary)}
