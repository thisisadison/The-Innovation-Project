"""Endpoints for Manuscript Ethics & Declarations Pre-Check (local deterministic checklist)."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel

from backend.api.deps import get_db_path
from backend.services.ai_detection.ingest.text import extract_text
from backend.services.ai_detection.settings import AIDetectionSettings, get_ai_settings
from backend.services.ethics import repository as repo
from backend.services.ethics.analyzer import analyze_manuscript_ethics
from backend.services.ethics.extractor import (
    extract_ethics_document,
    extract_from_ai_analysis,
    infer_title,
    source_type_for_ethics,
)

router = APIRouter(prefix="/ethics", tags=["ethics"])


class ItemOverrideRequest(BaseModel):
    editor_status: str | None = None
    editor_note: str | None = None


@router.get("/sources/ai-detection")
def get_reusable_ai_sources(
    limit: int = Query(default=40, ge=1, le=200),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    return {"items": repo.list_reusable_ai_analyses(limit=limit, db_path=db_path)}


@router.post("/checks", status_code=201)
async def create_ethics_check(
    file: UploadFile | None = File(default=None, description="PDF, .docx, .tex or .txt manuscript"),
    text: str | None = Form(default=None, description="Pasted manuscript text"),
    title: str | None = Form(default=None),
    settings: AIDetectionSettings = Depends(get_ai_settings),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    if file is not None and file.filename:
        source_type = source_type_for_ethics(file.filename)
        if source_type is None:
            raise HTTPException(400, "Unsupported file type: upload a .pdf, .docx, .tex or .txt file.")
        max_bytes = settings.max_upload_mb * 1024 * 1024
        data = await file.read(max_bytes + 1)
        if not data:
            raise HTTPException(400, "Uploaded file is empty.")
        if len(data) > max_bytes:
            raise HTTPException(413, f"File is larger than {settings.max_upload_mb} MB.")
        if source_type == "pdf" and not data.startswith(b"%PDF"):
            raise HTTPException(400, "This file does not look like a PDF.")
        suffix = Path(file.filename).suffix.lower() or f".{source_type}"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(data)
            tmp_path = Path(tmp.name)
        try:
            doc = extract_ethics_document(tmp_path, source_type)
        finally:
            tmp_path.unlink(missing_ok=True)
        if not doc.blocks:
            raise HTTPException(422, "Could not extract readable text from this file.")
        items, summary = analyze_manuscript_ethics(doc.blocks)
        resolved_title = (title or "").strip() or infer_title(doc, file.filename)
        return repo.save_check(
            title=resolved_title,
            filename=file.filename,
            source_type=source_type,
            origin_kind="upload",
            origin_ai_id=None,
            parser=doc.parser,
            warnings=doc.warnings,
            items=items,
            summary=summary,
            db_path=db_path,
        )

    if text and text.strip():
        doc = extract_text(text)
        if not doc.blocks:
            raise HTTPException(400, "Provided text is empty.")
        items, summary = analyze_manuscript_ethics(doc.blocks)
        resolved_title = (title or "").strip() or infer_title(doc, None)
        return repo.save_check(
            title=resolved_title,
            filename=None,
            source_type="text",
            origin_kind="text",
            origin_ai_id=None,
            parser=doc.parser,
            warnings=doc.warnings,
            items=items,
            summary=summary,
            db_path=db_path,
        )

    raise HTTPException(400, "Provide a manuscript file or pasted text.")


@router.post("/checks/from-ai-detection/{analysis_id}", status_code=201)
def create_ethics_check_from_ai(
    analysis_id: int,
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    try:
        doc, meta = extract_from_ai_analysis(analysis_id, db_path)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    if not doc.blocks:
        raise HTTPException(422, "Selected AI Detection manuscript has no readable text available.")
    items, summary = analyze_manuscript_ethics(doc.blocks)
    resolved_title = (meta.get("title") or "").strip() or infer_title(doc, meta.get("filename"))
    return repo.save_check(
        title=resolved_title,
        filename=meta.get("filename"),
        source_type=meta.get("source_type") or "pdf",
        origin_kind="ai_detection",
        origin_ai_id=int(meta["id"]),
        parser=doc.parser,
        warnings=doc.warnings,
        items=items,
        summary=summary,
        db_path=db_path,
    )


@router.get("/checks")
def list_ethics_checks(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    return repo.list_checks(limit=limit, offset=offset, db_path=db_path)


@router.get("/checks/{check_id}")
def get_ethics_check(
    check_id: int,
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    data = repo.get_check(check_id, db_path=db_path)
    if not data:
        raise HTTPException(404, f"Ethics check {check_id} not found")
    return data


@router.patch("/checks/{check_id}/items/{item_key}")
def patch_ethics_check_item(
    check_id: int,
    item_key: str,
    body: ItemOverrideRequest,
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    try:
        updated = repo.update_item_override(
            check_id,
            item_key,
            editor_status=body.editor_status,
            editor_note=body.editor_note,
            db_path=db_path,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not updated:
        raise HTTPException(404, f"Item '{item_key}' not found in ethics check {check_id}")
    return updated


@router.delete("/checks/{check_id}", status_code=204)
def delete_ethics_check(
    check_id: int,
    db_path: Path = Depends(get_db_path),
) -> Response:
    if not repo.delete_check(check_id, db_path=db_path):
        raise HTTPException(404, f"Ethics check {check_id} not found")
    return Response(status_code=204)
