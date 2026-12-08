"""Paper PDF downloader & verification service."""

from backend.services.papers.downloader import DownloadResult, PaperDownloader, sanitize_doi
from backend.services.papers.repository import (
    batch_summary,
    fetch_batch_rows,
    list_batches,
    reset_paper,
    update_paper_status,
    upsert_batch_rows,
)
from backend.services.papers.verifier import CHECK, OK, UNREADABLE, WRONG, Verification, verify_pdf

__all__ = [
    "CHECK",
    "DownloadResult",
    "OK",
    "PaperDownloader",
    "UNREADABLE",
    "Verification",
    "WRONG",
    "batch_summary",
    "fetch_batch_rows",
    "list_batches",
    "reset_paper",
    "sanitize_doi",
    "update_paper_status",
    "upsert_batch_rows",
    "verify_pdf",
]
