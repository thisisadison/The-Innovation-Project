"""Endpoints for AI-generated text detection & reference integrity (editorial triage)."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile

from backend.api.deps import get_db_path
from backend.config import Settings, get_settings
from backend.schemas.ai_detection import (
    AnalysisCreated,
    AnalysisDetail,
    AnalysisPage,
    BaselineRow,
    DetectorStatus,
    FromDownloadsRequest,
    FromDownloadsResponse,
    ModelsHealth,
    TextAnalysisRequest,
)
from backend.services.ai_detection import repository as repo
from backend.services.ai_detection import storage
from backend.services.ai_detection.detectors.registry import get_detectors
from backend.services.ai_detection.ingest import source_type_for
from backend.services.ai_detection.jobs import JobQueue, ThreadJobQueue, get_default_queue
from backend.services.ai_detection.pipeline import load_baseline
from backend.services.ai_detection.settings import AIDetectionSettings, get_ai_settings
from backend.services.ai_detection.textutils import SCORING_INPUT_VERSION
from backend.services.papers.repository import fetch_batch_rows

router = APIRouter(prefix="/ai-detection", tags=["ai-detection"])


def get_job_queue() -> JobQueue:
    return get_default_queue()


def _apply_retention(settings: AIDetectionSettings, db_path: Path) -> None:
    if settings.retention_days > 0:
        storage.delete_files(repo.purge_text_older_than(settings.retention_days, db_path), settings.storage_dir)


def _queue(
    data: bytes,
    extension: str,
    source_type: str,
    *,
    filename: str | None,
    doi: str | None,
    title: str | None,
    discipline: str | None,
    settings: AIDetectionSettings,
    db_path: Path,
    jobs: JobQueue,
) -> AnalysisCreated:
    digest, path = storage.save_upload(data, extension, settings.storage_dir)
    analysis_id = repo.create_analysis(
        source_type=source_type,
        sha256=digest,
        file_path=str(path),
        filename=filename,
        doi=(doi or "").strip().lower() or None,
        title=title,
        discipline=discipline,
        db_path=db_path,
    )
    jobs.submit(analysis_id, db_path)
    row = repo.get_analysis_row(analysis_id, db_path)
    return AnalysisCreated(id=analysis_id, status=row["status"] if row else "queued")


@router.post("/analyses", response_model=AnalysisCreated, status_code=202)
async def create_analysis(
    file: UploadFile | None = File(default=None, description="PDF, .tex or .txt manuscript"),
    text: str | None = Form(default=None, description="Pasted text, instead of a file"),
    doi: str | None = Form(default=None),
    title: str | None = Form(default=None),
    discipline: str | None = Form(default=None),
    settings: AIDetectionSettings = Depends(get_ai_settings),
    db_path: Path = Depends(get_db_path),
    jobs: JobQueue = Depends(get_job_queue),
) -> AnalysisCreated:
    """Queue a manuscript for analysis. Poll `GET /analyses/{id}` until status is `done` or `failed`."""
    _apply_retention(settings, db_path)
    if file is not None and file.filename:
        source_type = source_type_for(file.filename)
        if source_type is None:
            raise HTTPException(400, "Unsupported file type: upload a .pdf, .tex or .txt file.")
        data = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
        if not data:
            raise HTTPException(400, "Uploaded file is empty.")
        if len(data) > settings.max_upload_mb * 1024 * 1024:
            raise HTTPException(413, f"File is larger than {settings.max_upload_mb} MB.")
        if source_type == "pdf" and not data.startswith(b"%PDF"):
            raise HTTPException(400, "This file does not look like a PDF.")
        extension = Path(file.filename).suffix
        return _queue(data, extension, source_type, filename=file.filename, doi=doi, title=title,
                      discipline=discipline, settings=settings, db_path=db_path, jobs=jobs)
    if text and text.strip():
        return _queue(text.encode("utf-8"), ".txt", "text", filename=None, doi=doi, title=title,
                      discipline=discipline, settings=settings, db_path=db_path, jobs=jobs)
    raise HTTPException(400, "Provide a file or text.")


@router.post("/analyses/text", response_model=AnalysisCreated, status_code=202)
def create_text_analysis(
    body: TextAnalysisRequest,
    settings: AIDetectionSettings = Depends(get_ai_settings),
    db_path: Path = Depends(get_db_path),
    jobs: JobQueue = Depends(get_job_queue),
) -> AnalysisCreated:
    """JSON alternative to the multipart upload, for pasted text or LaTeX source."""
    _apply_retention(settings, db_path)
    extension = ".tex" if body.source_type == "latex" else ".txt"
    return _queue(body.text.encode("utf-8"), extension, body.source_type, filename=None, doi=body.doi,
                  title=body.title, discipline=body.discipline, settings=settings, db_path=db_path, jobs=jobs)


@router.post("/analyses/from-downloads", response_model=FromDownloadsResponse, status_code=202)
def create_from_downloads(
    body: FromDownloadsRequest,
    app_settings: Settings = Depends(get_settings),
    settings: AIDetectionSettings = Depends(get_ai_settings),
    db_path: Path = Depends(get_db_path),
    jobs: JobQueue = Depends(get_job_queue),
) -> FromDownloadsResponse:
    """Queue PDFs already fetched by the paper downloader (`paper_downloads` table)."""
    downloads_root = app_settings.downloads_dir.resolve()
    folder = Path(body.folder) if body.folder else downloads_root / body.batch_name
    if not folder.is_absolute():
        folder = app_settings.project_root / folder
    folder = folder.resolve()
    if folder != downloads_root and downloads_root not in folder.parents:
        raise HTTPException(400, f"Folder must be inside {downloads_root}")

    rows = fetch_batch_rows(body.batch_name, db_path=db_path)
    if not rows:
        raise HTTPException(404, f"Batch '{body.batch_name}' not found")
    wanted = {d.strip().lower() for d in body.dois} if body.dois else None

    queued, skipped = [], []
    for r in rows:
        doi = str(r["doi"]).lower()
        if wanted is not None and doi not in wanted:
            continue
        if not str(r["download_status"]).startswith("downloaded") or not r.get("local_file"):
            skipped.append({"doi": doi, "reason": f"not downloaded ({r['download_status']})"})
            continue
        path = folder / str(r["local_file"])
        if not path.is_file():
            skipped.append({"doi": doi, "reason": f"file not found: {path.name}"})
            continue
        queued.append(
            _queue(path.read_bytes(), ".pdf", "pdf", filename=path.name, doi=doi, title=r.get("title"),
                   discipline=body.discipline, settings=settings, db_path=db_path, jobs=jobs)
        )
    return FromDownloadsResponse(queued=queued, skipped=skipped)


@router.get("/analyses", response_model=AnalysisPage)
def list_analyses(
    status: str | None = Query(default=None, pattern="^(queued|running|done|failed)$"),
    band: str | None = Query(default=None, pattern="^(low|moderate|elevated)$"),
    citation_flag: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db_path: Path = Depends(get_db_path),
) -> AnalysisPage:
    """Triage queue, highest-risk first."""
    return AnalysisPage(**repo.list_analyses(status=status, band=band, citation_flag=citation_flag, page=page,
                                             page_size=page_size, db_path=db_path))


@router.get("/analyses/{analysis_id}", response_model=AnalysisDetail)
def get_analysis(analysis_id: int, db_path: Path = Depends(get_db_path)) -> AnalysisDetail:
    detail = repo.get_analysis_detail(analysis_id, db_path)
    if detail is None:
        raise HTTPException(404, f"Analysis {analysis_id} not found")
    return AnalysisDetail(**detail)


@router.get("/baselines", response_model=list[BaselineRow])
def list_baselines(db_path: Path = Depends(get_db_path)) -> list[BaselineRow]:
    return [BaselineRow(**b) for b in repo.list_baselines(db_path)]


@router.get("/health/models", response_model=ModelsHealth)
def models_health(
    settings: AIDetectionSettings = Depends(get_ai_settings),
    db_path: Path = Depends(get_db_path),
    jobs: JobQueue = Depends(get_job_queue),
) -> ModelsHealth:
    detectors = []
    running: dict[str, str] = {}
    for d in get_detectors(settings):
        ok, reason = d.availability()
        detectors.append(DetectorStatus(name=d.name, version=d.version, available=ok, reason=reason))
        if ok:
            running[d.name] = d.version
    # The same baseline an analysis would use: the one installed in the database, else the packaged one; it counts as
    # calibrated only if its fusion was fitted on the detectors that are running now.
    running["input"] = SCORING_INPUT_VERSION
    baseline = load_baseline(db_path)
    calibrated = bool(baseline.rows) and (baseline.fusion is None or baseline.fusion.compatible(running)[0])
    return ModelsHealth(
        profile=settings.profile,
        device=settings.device,
        torch_threads=settings.torch_threads,
        detectors=detectors,
        baseline_version=baseline.version if baseline.rows else None,
        calibrated=calibrated,
        queue_pending=jobs.pending() if isinstance(jobs, ThreadJobQueue) else None,
    )
