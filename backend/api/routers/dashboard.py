"""Main dashboard analytics, publications search, CSV export, and Excel import endpoints."""

from __future__ import annotations

import csv
import datetime as dt
import io
import logging
import re
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from backend.api.deps import get_db_path
from backend.config import Settings, get_settings
from backend.db.backup import create_db_backup
from backend.db.database import get_connection

logger = logging.getLogger(__name__)
from backend.services.dashboard.weekly_brief import get_weekly_brief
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
from backend.services.publications.editor import (
    batch_create_publications,
    create_publication,
    delete_publication,
    extract_dois_from_text,
    get_publication_by_id,
    lookup_doi_metadata,
    quick_update_wechat,
    update_publication,
)
from backend.services.publications.exporter import build_master_workbook_bytes
from backend.services.publications.importer import import_excel_workbook

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _parse_filter(
    year_from: int | None = Query(default=None, ge=2000, le=2100),
    year_to: int | None = Query(default=None, ge=2000, le=2100),
    month_from: str | None = Query(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    month_to: str | None = Query(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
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
        month_from=month_from,
        month_to=month_to,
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


@router.get("/weekly-brief")
def dashboard_weekly_brief(
    window: str = Query(default="7d"),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_weekly_brief(conn, window=window)


@router.get("/publications")
def dashboard_publications(
    flt: DashboardFilter = Depends(_parse_filter),
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    collection: str | None = Query(default=None, description="Virtual Collection Roman code e.g. I, II, IV"),
    wechat_status: str | None = Query(default=None, pattern="^(promoted|pending|not_promoted)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=5, le=100),
    include_undated: bool = Query(default=True, description="Keep papers with no issue date whatever the date range"),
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
            include_undated=include_undated,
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


MAX_UPLOAD_ARCHIVES = 10


def _rotate_upload_archives(upload_dir: Path, keep: int = MAX_UPLOAD_ARCHIVES) -> None:
    """Keep only the newest uploaded master Excel workbooks."""
    if keep <= 0 or not upload_dir.exists():
        return
    matches = sorted(upload_dir.glob("*.xlsx"), key=lambda p: p.name, reverse=True)
    for stale in matches[keep:]:
        try:
            stale.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("Failed to remove old uploaded workbook %s: %s", stale, exc)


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
    now = dt.datetime.now()
    stamp = now.strftime("%Y%m%d_%H%M%S")
    upload_dir = settings.data_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    saved_path = upload_dir / f"{stamp}_{safe_name}"
    if saved_path.exists():
        saved_path = upload_dir / f"{stamp}_{now.strftime('%f')}_{safe_name}"

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    saved_path.write_bytes(content)

    backup_path: Path | None = None
    try:
        backup_path = create_db_backup(db_path, reason="pre_upload")
    except Exception as exc:
        logger.warning("Pre-upload SQLite backup failed: %s", exc)

    try:
        summary = import_excel_workbook(saved_path, db_path=db_path, source_filename=raw_name)
    except ValueError as exc:
        saved_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        saved_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=f"Failed to parse Excel workbook: {exc}") from exc

    _rotate_upload_archives(upload_dir)

    return {
        "status": "ok",
        "summary": asdict(summary),
        "backup_file": backup_path.name if backup_path else None,
    }


# ==================== EDITORIAL MANAGER: CRUD, DOI AUTO-FILL & MASTER EXCEL EXPORT ====================


class DoiLookupRequest(BaseModel):
    dois: list[str] = Field(default_factory=list)
    text: str | None = None


class PublicationWriteRequest(BaseModel):
    journal_code: str
    volume: int = Field(ge=1)
    issue: int = Field(ge=1)
    issue_date: str | None = None
    is_planned: bool = False
    title: str
    chinese_title: str | None = None
    category: str = "Article"
    source_citation: str | None = None
    doi: str | None = None
    discipline_raw: str | None = None
    collection_codes: list[str] = Field(default_factory=list)
    wechat_status: str = "not_promoted"
    wechat_date: str | None = None
    wechat_raw: str | None = None
    citation_record: dict[str, Any] | None = None


class BatchCreateRequest(BaseModel):
    items: list[PublicationWriteRequest] = Field(default_factory=list)


class QuickWeChatRequest(BaseModel):
    wechat_status: str = Field(pattern="^(promoted|pending|not_promoted)$")
    wechat_date: str | None = None
    wechat_raw: str | None = None


@router.post("/publications/lookup-doi")
def lookup_dois_endpoint(
    body: DoiLookupRequest,
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    dois = list(body.dois)
    if body.text:
        dois.extend(extract_dois_from_text(body.text))
    if not dois:
        raise HTTPException(status_code=400, detail="Please enter at least one valid DOI (e.g. 10.1016/j.xinn.2025.100001).")
    with get_connection(db_path) as conn:
        items = lookup_doi_metadata(conn, dois)
    return {"count": len(items), "items": items}


@router.get("/publications/{pub_id}")
def get_single_publication(
    pub_id: int,
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        pub = get_publication_by_id(conn, pub_id)
    if not pub:
        raise HTTPException(status_code=404, detail="Publication not found.")
    return pub


@router.post("/publications")
def create_single_publication(
    body: PublicationWriteRequest,
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    try:
        with get_connection(db_path) as conn:
            created = create_publication(conn, body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", "publication": created}


@router.post("/publications/batch")
def batch_create_publications_endpoint(
    body: BatchCreateRequest,
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    if not body.items:
        raise HTTPException(status_code=400, detail="No papers provided for batch import.")
    try:
        with get_connection(db_path) as conn:
            result = batch_create_publications(conn, [i.model_dump() for i in body.items])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", **result}


@router.put("/publications/{pub_id}")
def update_single_publication(
    pub_id: int,
    body: PublicationWriteRequest,
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    try:
        with get_connection(db_path) as conn:
            updated = update_publication(conn, pub_id, body.model_dump())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", "publication": updated}


@router.patch("/publications/{pub_id}/wechat")
def patch_publication_wechat(
    pub_id: int,
    body: QuickWeChatRequest,
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    try:
        with get_connection(db_path) as conn:
            updated = quick_update_wechat(
                conn,
                pub_id,
                wechat_status=body.wechat_status,
                wechat_date=body.wechat_date,
                wechat_raw=body.wechat_raw,
            )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", "publication": updated}


@router.delete("/publications/{pub_id}")
def delete_single_publication(
    pub_id: int,
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        ok = delete_publication(conn, pub_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Publication not found.")
    return {"status": "ok", "deleted_id": pub_id}


@router.get("/export.xlsx")
def export_master_excel(db_path: Path = Depends(get_db_path)) -> Response:
    """Download a clean, styled 16-sheet Master Excel workbook directly from SQLite."""
    with get_connection(db_path) as conn:
        content = build_master_workbook_bytes(conn)
    filename = f"The_Innovation_Master_Catalog_{dt.date.today().isoformat()}.xlsx"
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
