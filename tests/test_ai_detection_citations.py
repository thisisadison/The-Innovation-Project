"""Signal C: reference extraction, lookups (recorded responses only), matcher, flag and pipeline wiring."""

from __future__ import annotations

import dataclasses
import json
import sqlite3
from pathlib import Path

import pytest

from backend.db.database import init_db
from backend.services.ai_detection.citations.checker import check_reference, check_references, summarise
from backend.services.ai_detection.citations.extract import (
    doi_candidates, fix_spacing_diacritics, merge_entries, parse_reference, split_references,
)
from backend.services.ai_detection.citations.grobid import parse_tei
from backend.services.ai_detection.citations.lookup import Clients, LookupCache, LookupFailed, RateLimiter, Work
from backend.services.ai_detection.citations.matcher import MISMATCH, UNVERIFIED, VERIFIED, judge_doi_record
from backend.services.ai_detection.pipeline import analyze_document
from backend.services.ai_detection.settings import load_settings

FIX = Path(__file__).parent / "fixtures" / "ai_detection" / "citations"
CASES = json.loads((FIX / "references.json").read_text(encoding="utf-8"))
RECORDED = json.loads((FIX / "recorded_lookups.json").read_text(encoding="utf-8"))


def fixture_key(url: str, params: dict) -> str:
    keep = sorted((k, str(v)) for k, v in params.items() if k not in ("mailto", "api_key"))
    return url + ("?" + "&".join(f"{k}={v}" for k, v in keep) if keep else "")


def replay(url, params, headers, timeout):
    key = fixture_key(url, params)
    if key not in RECORDED:
        raise AssertionError(f"unrecorded request (re-run scripts/ai_detection/record_citation_fixtures.py): {key}")
    status, body = RECORDED[key]
    return status, body


def offline(url, params, headers, timeout):
    raise LookupFailed("network down", transient=False)  # transient errors would be retried with back-off


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    monkeypatch.setattr(RateLimiter, "wait", lambda self: None)  # replayed responses need no politeness delay


@pytest.fixture()
def settings():
    return dataclasses.replace(load_settings(), citation_lookups=True, citation_contact_email="", citation_workers=2)


# --- extraction --------------------------------------------------------------------------------------------------

def test_hanging_indent_blocks_are_merged_into_entries() -> None:
    blocks = [
        "Berner, C., Brockman, G., Chan, B., Cheung, V., Debiak, P.,",
        "Dennison, C., Farhi, D., et al. Dota 2 with large scale deep reinforcement learning. arXiv preprint arXiv:1912.06680, 2019.",
        "Campbell, M., Hoane, A. J., and Hsu, F.-h. Deep Blue.",
        "Artificial Intelligence, 134(1-2):57-83, 2002. doi: 10. 1016/S0004-3702(01)00129-1.",
        "Clark, J. and Amodei, D. Faulty reward functions in the",
        "wild. Internet: https://blog.openai.com/faulty-reward-functions, 2016.",
    ]
    entries = merge_entries(blocks)
    assert len(entries) == 3
    assert entries[1].startswith("Campbell") and "Artificial Intelligence" in entries[1]
    refs = split_references(blocks)
    assert refs[1].doi == "10.1016/s0004-3702(01)00129-1"
    assert refs[0].arxiv_id == "1912.06680" and refs[0].years == [2019]  # arXiv id is not a year


def test_numbered_entries_split_across_blocks() -> None:
    entries = merge_entries(["[1] Smith, A. (2020). A paper title that wraps", "onto the next line. J. Things 1, 2.",
                             "[2] Lee, B. (2019). Another title. Nature 5, 6."])
    assert len(entries) == 2 and entries[0].endswith("J. Things 1, 2.")


def test_doi_repairs_for_line_breaks() -> None:
    cands = doi_candidates("https://doi.org/10.1007/s00442- 004-1524-4")
    assert cands[0] == "10.1007/s00442-004-1524-4"
    assert doi_candidates("doi: 10. 1016/S0004-3702(01)00129-1.") == ["10.1016/s0004-3702(01)00129-1"]
    assert doi_candidates("doi:10.1093/ nar/gkab123,") == ["10.1093/nar/gkab123"]


@pytest.mark.parametrize("text,title,surname", [
    ("Reynolds, J.F., Kemp, P.R., and Ogle, K. (2004). Modifying the pulse-reserve paradigm. Oecologia 141, 194.",
     "Modifying the pulse-reserve paradigm", "Reynolds"),
    ("Küttler, H., Nardelli, N., and Rocktäschel, T. The nethack learning environment. Advances in NeurIPS, 2020.",
     "The nethack learning environment", "Kuttler"),
    ("Smith J, Doe AB, Lee C. Effects of soil moisture on green-up timing in drylands. Ecology. 2019;100:e02745.",
     "Effects of soil moisture on green-up timing in drylands", "Smith"),
    ('J. Smith, A. B. Doe, and C. Lee, "Effects of soil moisture on green-up," Ecology, vol. 100, 2019.',
     "Effects of soil moisture on green-up", "Smith"),
    ("van der Berg, J., and de Vries, K. (2018). Groundwater and plant phenology. J. Hydrol. 560, 1-9.",
     "Groundwater and plant phenology", "Berg"),
])
def test_title_and_author_guesses(text: str, title: str, surname: str) -> None:
    ref = parse_reference(0, text)
    assert ref.title == title
    assert surname in ref.surnames


def test_spacing_diacritics_and_appendix_text_are_handled() -> None:
    assert fix_spacing_diacritics("K¨uttler and Rockt¨aschel") == "Küttler and Rocktäschel"
    refs = split_references([
        "Yang, H., Yue, S., and He, Y. Auto-gpt for online decision making. arXiv preprint arXiv:2306.02224, 2023.",
        "A. Factorio's Economic System For each item in the game, its value is computed from the raw resources "
        "needed to craft it, and agents are rewarded for the value they produce over time. " * 3,
    ])
    assert len(refs) == 1


@pytest.mark.parametrize("cited", [
    "arXiv:2303.08774", "arXiv preprint arXiv:2303.08774v2", "arxiv abs/2303.08774",
    "URL https://arxiv.org/abs/2303.08774.", "https://arxiv.org/pdf/2303.08774v2", "https://arxiv. org/abs/ 2303.08774",
])
def test_arxiv_ids_in_every_citation_style(cited: str) -> None:
    ref = parse_reference(0, f"OpenAI, Achiam, J., and Zoph, B. Gpt-4 technical report, 2024. {cited}")
    assert ref.arxiv_id == "2303.08774"
    assert ref.years == [2024]  # the id's digits are not read as a year


def test_arxiv_link_is_looked_up_by_its_id() -> None:
    ref = parse_reference(0, "Team, G., Anil, R., and Vinyals, O. Gemini: A family of highly capable multimodal models, "
                             "2024. URL https://arxiv.org/abs/2312.11805.")
    asked: list[str] = []
    work = Work(source="openalex", doi="10.48550/arxiv.2312.11805", title="Gemini: A family of highly capable multimodal models",
                year=2023, authors=["Team", "Anil", "Vinyals"], type="posted-content")

    class OpenAlex:
        def by_doi(self, doi):
            asked.append(doi)
            return work

    out = check_reference(ref, Clients(crossref=None, openalex=OpenAlex(), semanticscholar=None, doiorg=None))
    assert asked == ["10.48550/arxiv.2312.11805"]
    assert out["status"] == "verified"


def test_book_and_non_english_hints() -> None:
    assert parse_reference(0, "Burnham, K.P. (2002). Model Selection. Springer, New York.").looks_like_book
    assert not parse_reference(0, "Jimenez, C. E., Press, O. Swe-bench. arXiv:2310.06770, 2023.").looks_like_book
    assert parse_reference(0, "张伟, 李娜 (2015). 干旱区草地物候对土壤水分的响应. 生态学报 35, 1021-1030.").non_english


# --- matcher -----------------------------------------------------------------------------------------------------

REF = ("Reynolds, J.F., Kemp, P.R., Ogle, K., and Fernandez, R.J. (2004). Modifying the pulse-reserve paradigm for "
       "deserts of North America. Oecologia 141, 194-210. doi:10.1007/s00442-004-1524-4")


def test_matcher_verifies_and_rejects() -> None:
    ref = parse_reference(0, REF)
    right = Work("crossref", ref.doi, "Modifying the ‘pulse–reserve’ paradigm for deserts of North America", "Oecologia",
                 ["Reynolds", "Kemp", "Ogle", "Fernandez"], 2004, "journal-article")
    wrong = Work("crossref", ref.doi, "Fitting Linear Mixed-Effects Models Using lme4", "Journal of Statistical Software",
                 ["Bates", "Machler"], 2015, "journal-article")
    assert judge_doi_record(ref, right)[0] == VERIFIED
    assert judge_doi_record(ref, wrong)[0] == MISMATCH


def test_matcher_never_mismatches_book_chapters_bare_dois_or_non_english() -> None:
    chapter = Work("crossref", "10.1007/978-3-319-1", "Kernel density estimation", "Statistical Methods for Ecology",
                   ["Other"], 2010, "book-chapter")
    ref = parse_reference(0, "Burnham, K.P. (2010). Statistical Methods for Ecology. Springer, 1-20. "
                             "doi:10.1007/978-3-319-1")
    assert judge_doi_record(ref, chapter)[0] != MISMATCH
    bare = parse_reference(0, "https://doi.org/10.1000/xyz123")
    other = Work("crossref", "10.1000/xyz123", "A completely unrelated study of cats", None, ["Cat"], 1999, "journal-article")
    assert judge_doi_record(bare, other)[0] == UNVERIFIED
    zh = parse_reference(0, "张伟, 李娜 (2015). 干旱区草地物候对土壤水分的响应. 生态学报 35, 1021-1030. doi:10.1000/zh1")
    assert judge_doi_record(zh, other)[0] != MISMATCH


# --- checker with recorded responses -----------------------------------------------------------------------------

def test_recorded_reference_set(settings) -> None:
    refs = [parse_reference(i, c["text"]) for i, c in enumerate(CASES)]
    results = check_references(refs, settings, http_get=replay)
    for case, res in zip(CASES, results):
        if case["expect"] == "not_mismatch":
            assert res["status"] != MISMATCH, case["note"]
        else:
            assert res["status"] == case["expect"], (case["note"], res["reason"])
    genuine = [r for c, r in zip(CASES, results) if c["expect"] in ("verified", "not_mismatch")]
    assert not [r for r in genuine if r["status"] == MISMATCH]  # zero false Mismatches
    mismatch = next(r for c, r in zip(CASES, results) if c["note"] == "swapped DOI")
    assert mismatch["matched"]["title"].startswith("Fitting Linear Mixed-Effects")


def test_network_failure_is_unverified_never_mismatch(settings) -> None:
    refs = [parse_reference(i, c["text"]) for i, c in enumerate(CASES)]
    for res in check_references(refs, settings, http_get=offline):
        assert res["status"] == UNVERIFIED
        assert "lookup failed" in res["reason"] or "Could not check" in res["reason"]


def test_typo_vs_invented_doi() -> None:
    from backend.services.ai_detection.citations.checker import looks_like_typo

    assert looks_like_typo("10.1016/j.cell.2019.05.013", "10.1016/j.cell.2019.05.031")
    assert not looks_like_typo("10.1016/s26404228x647", "10.1016/j.foreco.2015.01.002")
    assert not looks_like_typo("10.1016/j.cell.2019.05.013", None)
    assert looks_like_typo("10.17735/cyg.v29i1-2.31012.(inspanish", "10.17735/cyg.v29i1-2.31012")
    assert doi_candidates("https://doi.org/10.17735/cyg.v29i1-2.31012.(inspanish)")[-1] == "10.17735/cyg.v29i1-2.31012"


def test_flag_threshold() -> None:
    results = [{"status": MISMATCH}, {"status": VERIFIED}, {"status": MISMATCH}, {"status": UNVERIFIED}]
    s = summarise(results, 2)
    assert s["citation_flag"] and s["citation_counts"] == {"verified": 1, "unverified": 1, "mismatch": 2, "unchecked": 0}
    assert not summarise(results, 3)["citation_flag"]


def test_lookup_cache_sqlite_ttl(tmp_path: Path) -> None:
    db = tmp_path / "t.db"
    init_db(db)
    cache = LookupCache(db)
    cache.put("crossref:doi:x", "crossref", {"title": "T"})
    cache.put("crossref:doi:missing", "crossref", None)
    assert cache.get("crossref:doi:x") == (True, {"title": "T"})
    assert cache.get("crossref:doi:missing") == (True, None)
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE aid_lookup_cache SET fetched_at = '2000-01-01 00:00:00'")
    assert cache.get("crossref:doi:missing") == (False, None)  # stale entries are refetched


def test_grobid_tei_parsing() -> None:
    tei = """<TEI xmlns="http://www.tei-c.org/ns/1.0"><text><back><listBibl>
      <biblStruct><analytic><title level="a">Modifying the pulse-reserve paradigm for deserts of North America</title>
        <author><persName><forename>J</forename><surname>Reynolds</surname></persName></author></analytic>
        <monogr><title level="j">Oecologia</title><imprint><date type="published" when="2004"/></imprint></monogr>
        <idno type="DOI">10.1007/S00442-004-1524-4</idno>
        <note type="raw_reference">Reynolds JF et al. (2004) Modifying the pulse-reserve paradigm for deserts of North America. Oecologia 141:194-210</note>
      </biblStruct></listBibl></back></text></TEI>"""
    (ref,) = parse_tei(tei)
    assert ref.doi == "10.1007/s00442-004-1524-4"
    assert ref.title.startswith("Modifying") and ref.surnames == ["Reynolds"] and 2004 in ref.years


# --- pipeline ----------------------------------------------------------------------------------------------------

def test_pipeline_sets_citation_flag_without_touching_style_bands(tmp_path: Path, settings) -> None:
    body = (Path(__file__).parent / "fixtures" / "ai_detection" / "human_style.txt").read_text(encoding="utf-8")
    body = body[: body.index("References\n")]  # replace the fixture's own (numbered) list
    refs = [c["text"] for c in CASES if c["expect"] == "mismatch"] + [CASES[0]["text"]]
    doc = tmp_path / "paper.txt"
    doc.write_text(body + "\n\nReferences\n\n" + "\n\n".join(refs), encoding="utf-8")

    on = analyze_document(doc, "text", settings=settings, http_get=replay)
    off = analyze_document(doc, "text", settings=dataclasses.replace(settings, citation_lookups=False))
    assert on.summary["citation_flag"] is True
    assert on.summary["citation_counts"]["mismatch"] == 4
    assert off.summary["citation_flag"] is False
    assert any("Citation lookups are off" in w for w in off.summary["warnings"])
    assert [s.get("band") for s in on.sections] == [s.get("band") for s in off.sections]
