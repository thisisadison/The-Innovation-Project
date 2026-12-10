"""REST endpoints for deterministic cached NMT translation and editorial overrides."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.api.deps import get_db_path
from backend.db.database import get_connection
from backend.services.i18n.repository import upsert_translations
from backend.services.i18n.translator import get_i18n_status, translate_batch

router = APIRouter(prefix="/i18n", tags=["i18n"])


class TranslateBatchRequest(BaseModel):
    texts: list[str] = Field(default_factory=list, max_length=150)
    source_lang: str = Field(default="en", max_length=12)
    target_lang: str = Field(default="zh", max_length=12)


class TranslationOverrideRequest(BaseModel):
    source_text: str = Field(min_length=1, max_length=1000)
    translated_text: str = Field(min_length=1, max_length=1000)
    source_lang: str = Field(default="en", max_length=12)
    target_lang: str = Field(default="zh", max_length=12)


@router.get("/status")
def api_i18n_status(db_path: Path = Depends(get_db_path)) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        return get_i18n_status(conn)


@router.post("/translate")
def api_i18n_translate(
    body: TranslateBatchRequest,
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    if not body.texts:
        return {
            "provider": "none",
            "source_lang": body.source_lang,
            "target_lang": body.target_lang,
            "translations": {},
            "cache_hits": 0,
            "glossary_hits": 0,
            "api_translated": 0,
        }
    with get_connection(db_path) as conn:
        return translate_batch(
            conn,
            body.texts,
            source_lang=body.source_lang,
            target_lang=body.target_lang,
        )


@router.put("/override")
def api_i18n_override(
    body: TranslationOverrideRequest,
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    src = body.source_text.strip()
    dst = body.translated_text.strip()
    if not src or not dst:
        raise HTTPException(status_code=400, detail="source_text and translated_text are required.")
    with get_connection(db_path) as conn:
        upsert_translations(
            conn,
            {src: dst},
            source_lang=body.source_lang.strip().lower(),
            target_lang=body.target_lang.strip().lower(),
            provider="editorial_override",
            is_override=True,
        )
    return {
        "ok": True,
        "source_text": src,
        "translated_text": dst,
        "source_lang": body.source_lang.strip().lower(),
        "target_lang": body.target_lang.strip().lower(),
    }
