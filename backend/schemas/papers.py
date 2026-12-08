"""Pydantic schemas for the paper downloader API."""

from __future__ import annotations

from pydantic import BaseModel


class BatchOverview(BaseModel):
    batch_name: str
    total: int
    automated: int
    manual: int
    downloaded: int
    coverage_pct: float
    last_updated: str | None = None


class BatchSummaryResponse(BaseModel):
    batch_name: str
    total: int
    downloaded: int
    coverage_pct: float
    status_counts: dict[str, int]


class PaperRecord(BaseModel):
    id: int
    batch_name: str
    row_index: int
    doi: str
    title: str | None = None
    year: int | None = None
    journal: str | None = None
    publisher: str | None = None
    oa_status: str | None = None
    landing_url: str | None = None
    pmid: str | None = None
    openalex_id: str | None = None
    pdf_url: str | None = None
    download_status: str
    download_source: str | None = None
    local_file: str | None = None
    error_message: str | None = None
    manual_url: str | None = None
    updated_at: str | None = None
