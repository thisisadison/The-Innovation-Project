"""Signal C orchestration: look each reference up and decide its status; raise the citation flag.

Order per reference (cheapest and most decisive first):
  1. DOI (and repaired line-broken variants): CrossRef → OpenAlex → Semantic Scholar. If no index knows it, ask
     doi.org whether it is registered at all; an unregistered DOI whose title also can't be found is a Mismatch.
  2. arXiv id: Semantic Scholar.
  3. Title search: CrossRef bibliographic search on the whole reference, then OpenAlex on the title guess, then
     Semantic Scholar's title match for preprint-style references.
A source that can't be reached never produces a Mismatch: the reference stays Unverified with the reason.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from backend.services.ai_detection.citations.extract import Reference
from backend.services.ai_detection.citations.lookup import Clients, HttpGet, LookupFailed, Work, build_clients
from backend.services.ai_detection.citations.matcher import (
    MISMATCH, UNVERIFIED, VERIFIED, Comparison, judge_doi_record, judge_search_hit, reverse_coverage, title_tokens,
)

log = logging.getLogger(__name__)


def looks_like_typo(cited: str, real: str | None) -> bool:
    """A mistyped DOI differs from the real one by a few characters; an invented one doesn't resemble it."""
    if not real:
        return False
    from difflib import SequenceMatcher

    a, b = cited.lower(), real.lower()
    if a in b or b in a:  # truncated, or junk glued on: "10.x/abc.(inspanish)"
        return True
    return SequenceMatcher(None, a, b).ratio() >= 0.85


def _matched(work: Work | None, comp: Comparison | None, **extra: Any) -> dict[str, Any] | None:
    if work is None:
        return extra or None
    d = work.to_dict()
    if comp is not None:
        d["comparison"] = comp.as_dict()
    d.update(extra)
    return d


class _Attempt:
    """Calls a lookup, remembering failures instead of raising."""

    def __init__(self) -> None:
        self.failed: list[str] = []

    def __call__(self, name: str, fn, *args):
        try:
            return fn(*args)
        except LookupFailed as exc:
            self.failed.append(f"{name} ({exc})")
            return None
        except Exception as exc:  # a parsing surprise in one source must not sink the check
            log.warning("lookup %s failed: %s", name, exc)
            self.failed.append(f"{name} (error)")
            return None


def _resolve_doi(doi: str, c: Clients, attempt: _Attempt) -> Work | None:
    if c.crossref:
        w = attempt("CrossRef", c.crossref.by_doi, doi)
        if w:
            return w
    if c.openalex:
        w = attempt("OpenAlex", c.openalex.by_doi, doi)
        if w:
            return w
    if c.semanticscholar:
        return attempt("Semantic Scholar", c.semanticscholar.by_id, f"DOI:{doi}")
    return None


def _similarity(ref: Reference, work: Work, comp: Comparison) -> float:
    """How closely the record's title matches the reference, both ways (0-2)."""
    return comp.title_cov + (reverse_coverage(ref.title, work.title) if ref.title else comp.title_cov)


def _search(ref: Reference, c: Clients, attempt: _Attempt) -> tuple[str, str, Work | None, Comparison | None]:
    """Judge every search hit; the closest title decides.

    A Verified hit wins unless a clearly closer title (an exact match by other authors and year) says Mismatch, so a
    loosely similar record (e.g. a book chapter with a similar title) can't vouch for an invented reference.
    """
    searches = []
    if c.crossref:
        searches.append(("CrossRef", c.crossref.search, ref.raw_text))
    if c.crossref and ref.title:  # the whole-reference search can be thrown off by wrong authors or year
        searches.append(("CrossRef", c.crossref.search, ref.title))
    if c.openalex and ref.title:
        searches.append(("OpenAlex", c.openalex.search, ref.title))
    if c.semanticscholar and ref.title and ref.looks_like_preprint:
        searches.append(("Semantic Scholar", c.semanticscholar.match, ref.title))
    judged: list[tuple[float, str, str, Work, Comparison]] = []
    for name, fn, query in searches:
        for work in attempt(name, fn, query) or []:
            status, reason, comp = judge_search_hit(ref, work)
            judged.append((_similarity(ref, work, comp), status, reason, work, comp))
            if status == VERIFIED and judged[-1][0] >= 1.8:  # near-exact title by the cited authors: done
                return status, reason, work, comp
    verified = [j for j in judged if j[1] == VERIFIED]
    mismatched = [j for j in judged if j[1] == MISMATCH]
    best_v = max(verified, key=lambda j: j[0], default=None)
    best_m = max(mismatched, key=lambda j: j[0], default=None)
    if best_v and not (best_m and best_m[0] > best_v[0] + 0.1):
        return best_v[1], best_v[2], best_v[3], best_v[4]
    if best_m:
        return best_m[1], best_m[2], best_m[3], best_m[4]
    return UNVERIFIED, "Not found in " + ", ".join(c.names), None, None


def check_reference(ref: Reference, clients: Clients) -> dict[str, Any]:
    attempt = _Attempt()
    out: dict[str, Any] = {"position": ref.position, "raw_text": ref.raw_text, "doi": ref.doi}

    def done(status: str, reason: str, matched: dict[str, Any] | None = None) -> dict[str, Any]:
        if status == UNVERIFIED and attempt.failed and not matched:
            reason += f"; lookup failed: {', '.join(sorted(set(attempt.failed)))}"
        out.update(status=status, reason=reason, matched=matched)
        return out

    # 1. DOI
    if ref.doi_candidates:
        results = []
        for doi in ref.doi_candidates:
            work = _resolve_doi(doi, clients, attempt)
            if work:
                status, reason, comp = judge_doi_record(ref, work)
                results.append((status, reason, work, comp, doi))
                if status == VERIFIED:
                    break
        if results:
            order = {VERIFIED: 0, UNVERIFIED: 1, MISMATCH: 2}
            status, reason, work, comp, doi = min(results, key=lambda r: order[r[0]])
            if status == MISMATCH and any(r[0] != MISMATCH for r in results):
                status = UNVERIFIED
            out["doi"] = doi
            return done(status, reason, _matched(work, comp))
        if attempt.failed:
            return done(UNVERIFIED, "Could not check the DOI")
        registered = [d for d in ref.doi_candidates if attempt("doi.org", clients.doiorg.exists, d)]
        s_status, s_reason, s_work, s_comp = _search(ref, clients, attempt)
        if registered:
            if s_status == VERIFIED:
                return done(VERIFIED, f"DOI is registered (not indexed by {', '.join(clients.names)}); {s_reason.lower()}",
                            _matched(s_work, s_comp))
            return done(UNVERIFIED, f"DOI is registered at doi.org but not indexed by {', '.join(clients.names)}")
        if attempt.failed:
            return done(UNVERIFIED, "Could not check the DOI")
        if s_status == VERIFIED and looks_like_typo(ref.doi, s_work.doi):
            return done(UNVERIFIED, f"DOI {ref.doi} is not registered; the cited work is {s_work.doi} "
                        "(probably a typo in the DOI)", _matched(s_work, s_comp, doi_not_registered=True))
        if s_status == VERIFIED:
            return done(MISMATCH, f"DOI {ref.doi} is not registered; the cited work's real DOI is "
                        f"{s_work.doi or 'different'}", _matched(s_work, s_comp, doi_not_registered=True))
        substantial = ref.title and len(title_tokens(ref.title)) >= 4 and not ref.non_english
        if substantial:
            return done(MISMATCH, f"DOI {ref.doi} is not registered at doi.org and the title was not found",
                        {"doi_not_registered": True})
        return done(UNVERIFIED, f"DOI {ref.doi} is not registered at doi.org", {"doi_not_registered": True})

    # 2. arXiv id: arXiv's DataCite DOI in OpenAlex, then Semantic Scholar
    if ref.arxiv_id:
        work = None
        if clients.openalex:
            work = attempt("OpenAlex", clients.openalex.by_doi, f"10.48550/arxiv.{ref.arxiv_id}")
        if not work and clients.semanticscholar:
            work = attempt("Semantic Scholar", clients.semanticscholar.by_id, f"ARXIV:{ref.arxiv_id}")
        if work:
            status, reason, comp = judge_doi_record(ref, work)
            reason = reason.replace("DOI resolves", f"arXiv:{ref.arxiv_id} resolves")
            return done(status, reason, _matched(work, comp))

    # 3. Title search
    status, reason, work, comp = _search(ref, clients, attempt)
    if status == UNVERIFIED and (ref.looks_like_book or ref.non_english):
        reason += " (books, proceedings and non-English sources are often not indexed)"
    return done(status, reason, _matched(work, comp))


def check_references(
    refs: list[Reference],
    settings,
    *,
    db_path: Path | str | None = None,
    http_get: HttpGet | None = None,
    clients: Clients | None = None,
) -> list[dict[str, Any]]:
    clients = clients or build_clients(settings, db_path=db_path, http_get=http_get)
    todo = refs[: settings.citation_max_refs]
    with ThreadPoolExecutor(max_workers=max(1, settings.citation_workers)) as pool:
        results = list(pool.map(lambda r: check_reference(r, clients), todo))
    for ref in refs[settings.citation_max_refs:]:
        results.append({"position": ref.position, "raw_text": ref.raw_text, "doi": ref.doi, "status": "unchecked",
                        "reason": f"Not checked: over the limit of {settings.citation_max_refs} references",
                        "matched": None})
    return results


def summarise(results: list[dict[str, Any]], flag_at: int) -> dict[str, Any]:
    counts = {s: 0 for s in (VERIFIED, UNVERIFIED, MISMATCH, "unchecked")}
    for r in results:
        counts[r.get("status", "unchecked")] = counts.get(r.get("status", "unchecked"), 0) + 1
    return {"citation_counts": counts, "citation_flag": counts[MISMATCH] >= flag_at}
