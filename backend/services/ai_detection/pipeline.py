"""End-to-end analysis: extract -> sections -> chunks -> detectors -> fuse -> bands.

``analyze_document`` is pure (no database) so it can be used from scripts and tests; ``run_analysis`` wraps it
for a stored analysis row.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from backend.db.database import DEFAULT_DB_PATH
from backend.services.ai_detection import repository as repo
from backend.services.ai_detection.chunker import chunk_section
from backend.services.ai_detection.citations.checker import check_references, summarise
from backend.services.ai_detection.citations.extract import Reference, split_references
from backend.services.ai_detection.detectors.ai_type import AiTypeClassifier, get_type_classifier
from backend.services.ai_detection.detectors.base import DetectorContext
from backend.services.ai_detection.detectors.registry import get_detectors
from backend.services.ai_detection.ingest import UnreadableFile, extract
from backend.services.ai_detection.reasons import explain, load_weights
from backend.services.ai_detection.scoring.aggregate import (
    BAND_ELEVATED,
    BAND_LOW,
    PAPER_RULES,
    PaperRule,
    Thresholds,
    bootstrap_ci,
    fuse,
    paper_band,
    weighted_mean,
)
from backend.services.ai_detection.scoring.fusion import FusionModel
from backend.services.ai_detection.scoring.verdict import passage_label, text_verdict
from backend.services.ai_detection.sections import split_sections
from backend.services.ai_detection.settings import AIDetectionSettings, get_ai_settings
from backend.services.ai_detection.textutils import (
    ENGLISH_MIN_SHARE,
    SCORING_INPUT_VERSION,
    english_share,
    scoring_view,
    text_size,
)

log = logging.getLogger(__name__)

SHORT_SECTION_WORDS = 150
AI_TYPE_KEY = "ai_type"  # the second model's entry in detector_versions
PAPER_RULE_KEY = "paper_rule"  # the paper rule's entry, when it is switched on


@dataclass
class Baseline:
    """Thresholds, stylometry priors and the fitted fusion model of one calibration run.

    ``usable`` is switched off when the running detectors differ from the ones the fusion was fitted on: its
    thresholds would then be meaningless, so the provisional defaults are used instead.
    """

    version: str | None = None
    rows: list[dict[str, Any]] = field(default_factory=list)
    usable: bool = True

    def _row(self, discipline: str | None, section_type: str) -> dict[str, Any] | None:
        for d, s in ((discipline, section_type), (discipline, "all"), ("all", section_type), ("all", "all")):
            for r in self.rows:
                if r["discipline"] == (d or "all") and r["section_type"] == s:
                    return r
        return None

    def stats(self, discipline: str | None, section_type: str, detector: str) -> dict[str, Any] | None:
        row = self._row(discipline, section_type)
        return (row or {}).get("stats", {}).get(detector) if row else None

    @property
    def fusion(self) -> FusionModel | None:
        for r in self.rows:
            d = (r.get("stats") or {}).get("fusion")
            if d:
                return FusionModel.from_dict(d)
        return None

    def thresholds(self, discipline: str | None, section_type: str, settings: AIDetectionSettings) -> Thresholds:
        if not self.usable:
            return Thresholds(settings.default_moderate, settings.default_elevated, calibrated=False)
        row = self._row(discipline, section_type)
        t = (row or {}).get("thresholds") or {}
        if "moderate" in t and "elevated" in t:
            return Thresholds(float(t["moderate"]), float(t["elevated"]), calibrated=True)
        return Thresholds(settings.default_moderate, settings.default_elevated, calibrated=False)


def paper_rule(settings: AIDetectionSettings, encoder_version: str | None, calibrated: bool) -> PaperRule | None:
    """The rule for whole papers, if it is switched on and was set for this detector and its calibrated cut-offs."""
    return PAPER_RULES.get(encoder_version or "") if settings.paper_rule and calibrated else None


@dataclass
class AnalysisOutput:
    summary: dict[str, Any]
    sections: list[dict[str, Any]]
    citations: list[dict[str, Any]]
    pending_references: list[Reference] = field(default_factory=list)


def analyze_document(
    path: Path | str,
    source_type: str,
    *,
    settings: AIDetectionSettings | None = None,
    discipline: str | None = None,
    baseline: Baseline | None = None,
    db_path: Path | str | None = None,
    http_get=None,
    defer_references: bool = False,
) -> AnalysisOutput:
    """Score one manuscript. ``db_path`` is used for the citation lookup cache; ``http_get`` replaces the HTTP call
    (tests replay recorded responses). ``defer_references`` leaves the lookups, which can take minutes, to the caller:
    the references to check come back in ``pending_references``."""
    settings = settings or get_ai_settings()
    baseline = baseline or Baseline()
    doc = extract(path, source_type)
    sections = split_sections(doc.blocks, doc.headings)
    detectors = get_detectors(settings)
    available = [d for d in detectors if d.availability()[0]]

    warnings = list(doc.warnings)
    model = baseline.fusion
    if model is not None:
        ok, why = model.compatible({d.name: d.version for d in available} | {"input": SCORING_INPUT_VERSION})
        if not ok:
            baseline = Baseline(version=baseline.version, rows=baseline.rows, usable=False)
            model = None
            warnings.append(f"Calibrated baseline {baseline.version} does not match the running detectors ({why}); "
                            "bands use provisional default thresholds.")
    if not baseline.rows:
        warnings.append("No calibrated baseline yet: bands use provisional default thresholds.")
    missing = [f"{d.name} ({d.availability()[1]})" for d in detectors if not d.availability()[0]]
    if missing:
        warnings.append("Detectors not running: " + "; ".join(missing))

    out_sections: list[dict[str, Any]] = []
    references: list[Reference] = []
    all_scores: list[float] = []
    all_weights: list[float] = []
    high_words = 0
    total_words = 0
    non_english = 0

    for sec in sections:
        text = sec.text
        sec_words = text_size(text)
        total_words += sec_words
        record: dict[str, Any] = {
            "position": sec.position,
            "section_type": sec.section_type,
            "heading": sec.heading,
            "text": text,
            "word_count": sec_words,
            "scored": False,
            "warnings": list(sec.warnings),
            "chunks": [],
        }
        if sec.section_type == "references":
            for r in split_references(sec.paragraphs):
                r.position = len(references)
                references.append(r)
        if not sec.scored_type:
            out_sections.append(record)
            continue
        share = english_share(text)
        if share is not None and share < ENGLISH_MIN_SHARE:
            # The detectors and the baseline are English-only: a score here would be meaningless.
            # Replaces the splitter's notes, which say how the section is scored.
            record["warnings"] = ["Not scored: this section does not appear to be in English."]
            non_english += 1
            out_sections.append(record)
            continue

        thresholds = baseline.thresholds(discipline, sec.section_type, settings)
        chunks = chunk_section(
            sec.paragraphs,
            target_words=settings.chunk_target_words,
            max_words=settings.chunk_max_words,
            min_words=settings.chunk_min_words,
        )
        scored_chunks = [c for c in chunks if c.scored]
        per_detector: dict[str, list] = {}
        for det in available:
            ctx = DetectorContext(sec.section_type, discipline, baseline.stats(discipline, sec.section_type, det.name))
            try:
                per_detector[det.name] = det.score([scoring_view(c.text) for c in scored_chunks], ctx)
            except Exception as exc:  # one failing detector must not sink the analysis
                log.exception("detector %s failed", det.name)
                warnings.append(f"Detector {det.name} failed: {str(exc)[:120]}")

        chunk_records = []
        unscorable = 0
        values, weights = [], []
        det_values: dict[str, list[tuple[float, int]]] = {}
        scored_iter = iter(range(len(scored_chunks)))
        for ch in chunks:
            ch_rec: dict[str, Any] = {
                "position": ch.position,
                "start_char": ch.start_char,
                "end_char": ch.end_char,
                "word_count": ch.word_count,
                "scored": ch.scored,
                "detector_scores": {},
                "features": {},
            }
            if ch.scored:
                i = next(scored_iter)
                for name, results in per_detector.items():
                    res = results[i]
                    ch_rec["detector_scores"][name] = res.score
                    ch_rec["features"].update({f"{name}.{k}": v for k, v in res.features.items()})
                    if res.score is not None:
                        det_values.setdefault(name, []).append((res.score, ch.word_count))
                if model is not None:
                    # Calibrated thresholds only fit the fusion's own scale: if an input is missing (stylometry
                    # abstains under 3 sentences) the chunk stays unscored rather than mixing in a provisional score.
                    fused = model.predict(ch_rec["features"])
                    if fused is None:
                        unscorable += 1
                else:
                    fused = fuse(ch_rec["detector_scores"], settings.detector_weights)
                fused = round(fused, 4) if fused is not None else None
                ch_rec["fused_score"] = fused
                ch_rec["band"] = thresholds.band(fused)
                ch_rec["ai_score"] = thresholds.ai_score(fused)
                if fused is not None:
                    values.append(fused)
                    weights.append(ch.word_count)
                    if fused >= thresholds.elevated:
                        high_words += ch.word_count
            chunk_records.append(ch_rec)

        record["chunks"] = chunk_records
        if unscorable:
            record["warnings"].append(f"{unscorable} chunk(s) left unscored: too few sentences for the calibrated model.")
        score = weighted_mean(values, weights)
        if score is not None:
            ci_low, ci_high = bootstrap_ci(values, weights)
            record.update(
                scored=True,
                score=round(score, 4),
                ai_score=thresholds.ai_score(score),
                ci_low=ci_low,
                ci_high=ci_high,
                band=thresholds.band(score),
                detector_scores={
                    name: round(weighted_mean([v for v, _ in vals], [w for _, w in vals]) or 0.0, 4)
                    for name, vals in det_values.items()
                },
            )
            all_scores.extend(values)
            all_weights.extend(weights)
            scored_words = sum(weights)
            if sec.section_type == "methods":
                record["warnings"].append("Methods text is formulaic; treat this score with extra caution.")
            if scored_words < SHORT_SECTION_WORDS:
                record["warnings"].append(f"Short section ({scored_words} scored words): score is less reliable.")
        else:
            record["warnings"].append("Too little prose to score.")
        out_sections.append(record)

    if settings.grobid_url and source_type == "pdf":
        try:
            from backend.services.ai_detection.citations.grobid import extract_references_grobid

            grobid_refs = extract_references_grobid(path, settings.grobid_url)
            if grobid_refs:
                references = grobid_refs
        except Exception as exc:
            log.warning("GROBID reference extraction failed: %s", exc)
            warnings.append(f"GROBID unavailable ({type(exc).__name__}); references parsed from text instead.")
    pending = references if defer_references and settings.citation_lookups else []
    if pending:
        citations, citation_summary = _unchecked(pending, None, settings)
    else:
        citations, citation_summary = _check_citations(references, settings, db_path, http_get, warnings)
    if non_english:
        warnings.append(f"{non_english} section(s) not scored because they do not appear to be in English; "
                        "the detectors are trained on English text only.")
    type_version = _label_passages(out_sections, settings, warnings)
    encoder_version = next((d.version for d in available if d.name == "encoder"), None)
    _explain_passages(out_sections, encoder_version)
    scored_sections = [s for s in out_sections if s["scored"]]
    scored_words_total = int(sum(all_weights))
    if not scored_sections:
        warnings.append("Nothing in this document could be scored.")
    rule = paper_rule(settings, encoder_version, bool(baseline.rows) and baseline.usable)
    all_chunks = [c for s in out_sections for c in s["chunks"]]
    overall_band = paper_band([s["band"] for s in scored_sections],
                              [(c.get("band"), c["word_count"]) for c in all_chunks], rule)
    summary = {
        "parser": doc.parser,
        "word_count": total_words,
        "scored_word_count": scored_words_total,
        "overall_band": overall_band,
        "overall_score": max((s["score"] for s in scored_sections), default=None),
        "mean_score": round(weighted_mean(all_scores, all_weights) or 0.0, 4) if all_scores else None,
        "high_share": round(high_words / scored_words_total, 4) if scored_words_total else None,
        "citation_flag": citation_summary["citation_flag"],
        "citation_counts": citation_summary["citation_counts"],
        "reference_count": len(citations),
        "profile": settings.profile,
        "detector_versions": {
            d.name: (d.version if d.availability()[0] else f"unavailable: {d.availability()[1]}") for d in detectors
        } | ({AI_TYPE_KEY: type_version} if type_version else {}) | ({PAPER_RULE_KEY: rule.version} if rule else {}),
        "baseline_version": baseline.version if baseline.usable else None,
        "calibrated": bool(baseline.rows) and baseline.usable,
        "fusion": model.version if model is not None else "weighted-mean (provisional)",
        "elevated_band": BAND_ELEVATED,
        "warnings": warnings,
    } | text_verdict(overall_band, all_chunks, check_elevated_only=rule is not None)
    return AnalysisOutput(summary=summary, sections=out_sections, citations=citations, pending_references=pending)


def _label_passages(sections: list[dict[str, Any]], settings: AIDetectionSettings, warnings: list[str]) -> str | None:
    """Give every scored passage its label; flagged ones first go through the written-or-polished model. Returns that
    model's version when it can run. It never changes a score or a band."""
    chunks = [(c, s["text"]) for s in sections for c in s["chunks"]]
    flagged = [(c, text) for c, text in chunks if c.get("band") not in (None, BAND_LOW)]
    classifier = get_type_classifier(settings)
    version = classifier.version if isinstance(classifier, AiTypeClassifier) else None
    if version and flagged:
        try:
            results = classifier.classify([scoring_view(text[c["start_char"]:c["end_char"]]) for c, text in flagged])
            for (c, _), (score, kind) in zip(flagged, results):
                c["type_score"], c["ai_type"] = score, kind
        except Exception as exc:  # the detection result stands without it
            log.exception("written-or-polished model failed")
            warnings.append(f"AI-written and AI-polished could not be told apart: {str(exc)[:120]}")
    for c, _ in chunks:
        c["label"] = passage_label(c.get("band"), c.get("ai_type"))
    return version


def _explain_passages(sections: list[dict[str, Any]], encoder_version: str | None) -> None:
    """Reasons for the flagged passages, if weights were fitted for this detector. Never changes a score or a band."""
    try:
        weights = load_weights(encoder_version) if encoder_version else None
        if weights is None:
            return
        for s in sections:
            for c in s["chunks"]:
                if c.get("band") in (None, BAND_LOW):
                    continue
                found = explain(s["text"][c["start_char"]:c["end_char"]], s["section_type"], weights)
                for r in found:  # offsets into the section's text, like the passage's own
                    r["spans"] = [[a + c["start_char"], b + c["start_char"]] for a, b in r["spans"]]
                c["reasons"] = found
    except Exception:  # the detection result stands without them
        log.exception("reasons failed")


def _check_citations(
    references: list[Reference], settings: AIDetectionSettings, db_path, http_get, warnings: list[str]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Signal C. Kept apart from the style score: a citation problem never changes a section's band."""
    reason = "Not checked: citation lookups are switched off on this server"
    if references and settings.citation_lookups:
        try:
            results = check_references(references, settings, db_path=db_path, http_get=http_get)
            return results, summarise(results, settings.citation_mismatch_flag)
        except Exception as exc:  # lookups must never sink the analysis
            log.exception("citation check failed")
            warnings.append(f"Citation check failed: {str(exc)[:120]}")
            reason = "Not checked: the citation check failed for this analysis (see warnings); re-run to retry"
    elif references:
        warnings.append("Citation lookups are off (AI_CITATION_LOOKUPS=0): references were extracted but not checked.")
    return _unchecked(references, reason, settings)


def _unchecked(
    references: list[Reference], reason: str | None, settings: AIDetectionSettings
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    results = [{"position": r.position, "raw_text": r.raw_text, "doi": r.doi, "status": "unchecked", "reason": reason,
                "matched": None} for r in references]
    return results, summarise(results, settings.citation_mismatch_flag) | {"citation_flag": False}


PACKAGED_BASELINES = Path(__file__).parent / "baselines"


def packaged_baseline(encoder: str | None = None) -> Baseline:
    """The newest baseline JSON shipped in the repo (written by scripts/ai_detection/fit_calibration.py) that was fitted for
    ``encoder``, else the newest of all: its thresholds are then not used, and the analysis says why."""
    newest = None
    for path in sorted(PACKAGED_BASELINES.glob("*.json"), reverse=True):
        data = json.loads(path.read_text(encoding="utf-8"))
        base = Baseline(version=data["version"], rows=data["rows"])
        newest = newest or base
        if not encoder or (base.fusion and base.fusion.detectors.get("encoder") == encoder):
            return base
    return newest or Baseline()


def load_baseline(db_path: Path | str = DEFAULT_DB_PATH, encoder: str | None = None) -> Baseline:
    """The active baseline in the database, else the newest packaged one, else none (provisional thresholds)."""
    rows = repo.get_active_baseline(db_path)
    if rows:
        return Baseline(version=rows[0]["version"], rows=rows)
    return packaged_baseline(encoder)


def engine_state(settings: AIDetectionSettings, db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any]:
    """What an analysis started now would use: detector versions, and the baseline if it fits those detectors."""
    versions = {d.name: d.version for d in get_detectors(settings) if d.availability()[0]}
    baseline = load_baseline(db_path, versions.get("encoder"))
    fits = baseline.fusion is None or baseline.fusion.compatible(versions | {"input": SCORING_INPUT_VERSION})[0]
    classifier = get_type_classifier(settings)
    if isinstance(classifier, AiTypeClassifier):
        versions[AI_TYPE_KEY] = classifier.version
    if rule := paper_rule(settings, versions.get("encoder"), bool(baseline.rows) and fits):
        versions[PAPER_RULE_KEY] = rule.version
    return {
        "versions": versions,
        "installed_baseline": baseline.version if baseline.rows else None,
        "baseline_version": baseline.version if baseline.rows and fits else None,
        "calibrated": bool(baseline.rows) and fits,
    }


def is_outdated(analysis: dict[str, Any], state: dict[str, Any]) -> bool:
    """True when a finished analysis came from other models or cut-offs than the ones in use now."""
    if analysis["status"] != "done":
        return False
    used = analysis.get("detector_versions") or {}
    return (analysis.get("baseline_version") != state["baseline_version"]
            or used.get(PAPER_RULE_KEY) != state["versions"].get(PAPER_RULE_KEY)  # also when it is switched off again
            or any(used.get(name) != version for name, version in state["versions"].items()))


UNEXPECTED_FAILURE = "Something went wrong during this check. Re-run it; if it fails again, the server log has the details."


def run_analysis(analysis_id: int, db_path: Path | str = DEFAULT_DB_PATH, settings: AIDetectionSettings | None = None) -> None:
    """The AI check: seconds per paper. References stay pending for ``run_reference_check``."""
    row = repo.get_analysis_row(analysis_id, db_path)
    if row is None:
        return
    repo.set_status(analysis_id, repo.STATUS_RUNNING, db_path=db_path)
    try:
        settings = settings or get_ai_settings()
        if not row["file_path"] or not Path(row["file_path"]).is_file():
            raise UnreadableFile("The stored file is no longer available: upload the manuscript again.")
        output = analyze_document(
            row["file_path"],
            row["source_type"],
            settings=settings,
            discipline=row.get("discipline"),
            baseline=load_baseline(db_path, settings.encoder_model),
            db_path=db_path,
            defer_references=True,
        )
        repo.save_results(
            analysis_id, summary=output.summary, sections=output.sections, citations=output.citations,
            pending_references=[asdict(r) for r in output.pending_references], db_path=db_path,
        )
    except Exception as exc:
        log.exception("analysis %s failed", analysis_id)
        message = str(exc) if isinstance(exc, UnreadableFile) else UNEXPECTED_FAILURE
        repo.set_status(analysis_id, repo.STATUS_FAILED, error=message, db_path=db_path)


def run_reference_check(
    analysis_id: int, db_path: Path | str = DEFAULT_DB_PATH, settings: AIDetectionSettings | None = None
) -> None:
    """Look up the references a finished analysis left pending. Never changes the AI result."""
    pending = repo.get_pending_references(analysis_id, db_path)
    if not pending:
        return
    warnings: list[str] = []
    settings = settings or get_ai_settings()
    citations, summary = _check_citations([Reference(**r) for r in pending], settings, db_path, None, warnings)
    repo.save_reference_check(analysis_id, pending=pending, citations=citations, summary=summary, warnings=warnings,
                              db_path=db_path)
