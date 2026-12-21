"""Pydantic schemas for the AI detection API (the contract for the dashboard frontend)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Band = Literal["low", "moderate", "elevated"]
Status = Literal["queued", "running", "done", "failed"]
PassageLabel = Literal["human", "possible", "ai_written", "ai_polished", "ai_unclear"]
Verdict = Literal["human", "human_check", "parts_possible", "parts_likely", "possible", "likely"]


class AnalysisCreated(BaseModel):
    id: int
    status: Status


class TextAnalysisRequest(BaseModel):
    text: str = Field(..., min_length=1, description="Manuscript text (plain text or LaTeX source)")
    source_type: Literal["text", "latex"] = "text"
    title: str | None = None
    doi: str | None = None
    discipline: str | None = None


class FromDownloadsRequest(BaseModel):
    batch_name: str
    dois: list[str] | None = Field(default=None, description="Only these DOIs (default: every downloaded PDF)")
    folder: str | None = Field(default=None, description="Folder holding the PDFs (default: downloads/<batch_name>)")
    discipline: str | None = None


class FromDownloadsResponse(BaseModel):
    queued: list[AnalysisCreated]
    skipped: list[dict[str, str]]


class Reason(BaseModel):
    key: str = Field(description="Writing pattern, e.g. 'ing_clause' (services/ai_detection/reasons.py)")
    value: float = Field(description="Times it occurs in the passage; "
                                     "'long_words': letters per word; 'varied_words': share of different words in 50")
    usual: float = Field(description="The same for human papers: a passage of this length in this section type")
    spans: list[tuple[int, int]] = Field(default=[], description="Where it occurs: offsets into the section's `text`")


class ChunkResult(BaseModel):
    id: int
    position: int
    start_char: int = Field(description="Offset into the section's `text`")
    end_char: int
    word_count: int
    scored: bool
    fused_score: float | None = None
    ai_score: int | None = Field(
        default=None, description="Score to show, 0-100 on one scale for all sections: 50 = Moderate cut-off, 80 = Elevated. "
                                  "Not a probability")
    band: Band | None = None
    label: PassageLabel | None = Field(default=None, description="Plain-language result for this passage")
    ai_type: Literal["written", "polished"] | None = Field(
        default=None, description="Flagged passages only: AI-written or human text polished by AI (null = unsure)")
    type_score: float | None = Field(default=None, description="0 = polished, 1 = written")
    reasons: list[Reason] | None = Field(
        default=None, description="Flagged passages only: up to 3 patterns the detector reacts to, strongest first. "
                                  "Empty = no named pattern stands out, null = not available")
    detector_scores: dict[str, float | None] = {}
    features: dict[str, Any] = {}


class SectionResult(BaseModel):
    id: int
    position: int
    section_type: str
    heading: str | None = None
    text: str | None = Field(default=None, description="Cleaned prose that was scored (null once purged)")
    word_count: int
    scored: bool
    band: Band | None = None
    ai_score: int | None = Field(
        default=None, description="Score to show, 0-100 on one scale for all sections: 50 = Moderate cut-off, 80 = Elevated. "
                                  "Not a probability")
    score: float | None = None
    ci_low: float | None = Field(default=None, description="90% bootstrap interval over chunks")
    ci_high: float | None = None
    detector_scores: dict[str, float] | None = None
    warnings: list[str] | None = None
    chunks: list[ChunkResult] = []


class CitationResult(BaseModel):
    id: int
    position: int
    raw_text: str
    doi: str | None = None
    status: Literal["unchecked", "verified", "unverified", "mismatch"]
    reason: str | None = None
    matched: dict[str, Any] | None = None


class AnalysisSummary(BaseModel):
    id: int
    created_at: str
    updated_at: str
    status: Status
    error_message: str | None = None
    source_type: str
    filename: str | None = None
    sha256: str
    doi: str | None = None
    publication_id: int | None = None
    title: str | None = None
    discipline: str | None = None
    parser: str | None = None
    word_count: int | None = None
    scored_word_count: int | None = None
    overall_band: Band | None = Field(default=None, description="Band of the whole text: section averages and Elevated passages (scoring/aggregate.py paper_band)")
    overall_score: float | None = Field(default=None, description="Highest section score (0-1)")
    high_share: float | None = Field(default=None, description="Share of scored words in Elevated chunks")
    citation_flag: bool = Field(default=False, description="Raised at >= AI_CITATION_MISMATCH_FLAG mismatched references")
    citation_counts: dict[str, int] | None = Field(
        default=None, description="References per status: verified / unverified / mismatch / unchecked"
    )
    reference_count: int | None = None
    profile: str | None = None
    detector_versions: dict[str, str] | None = None
    baseline_version: str | None = None
    warnings: list[str] | None = None
    text_purged: bool = False
    batch: str | None = None
    verdict: Verdict | None = Field(default=None, description="Headline (null on analyses made before it existed)")
    verdict_type: Literal["written", "polished"] | None = None
    flagged_chunks: int | None = Field(default=None, description="Passages above Low")
    scored_chunks: int | None = None
    flagged_share: float | None = Field(default=None, description="Share of scored words in passages above Low")
    label_shares: dict[PassageLabel, float] | None = Field(default=None, description="Share of scored words per label")
    refs_pending: bool = Field(default=False, description="Result is ready; references are still being looked up")
    outdated: bool = Field(default=False, description="Made with other models or cut-offs than the current ones")


class AnalysisDetail(AnalysisSummary):
    sections: list[SectionResult] = []
    citations: list[CitationResult] = []


class AnalysisPage(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[AnalysisSummary]


class BatchRow(BaseModel):
    name: str
    total: int
    finished: int
    likely_ai: int = Field(description="Finished manuscripts whose band is Moderate or Elevated")


class DetectorStatus(BaseModel):
    name: str
    version: str
    available: bool
    reason: str


class ModelsHealth(BaseModel):
    profile: str
    device: str
    torch_threads: int
    detectors: list[DetectorStatus]
    baseline_version: str | None
    calibrated: bool
    queue_pending: int | None = None


class BaselineRow(BaseModel):
    id: int
    version: str
    discipline: str
    section_type: str
    n_docs: int
    n_chunks: int
    stats: dict[str, Any] | None = None
    thresholds: dict[str, Any] | None = None
    created_at: str
