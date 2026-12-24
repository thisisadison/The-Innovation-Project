"""Unit tests for the AI detection engine: ingest, sections, chunking, stylometry, citations, scoring."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from backend.services.ai_detection.chunker import chunk_section
from backend.services.ai_detection.citations.extract import clean_doi, find_doi, split_references
from backend.services.ai_detection.detectors.base import DetectorContext
from backend.services.ai_detection.detectors.stylometry import StylometryDetector, features, marker_spans, mtld
from backend.services.ai_detection.ingest.latex import extract_latex
from backend.services.ai_detection.ingest.text import extract_text
from backend.services.ai_detection.pipeline import analyze_document
from backend.services.ai_detection.scoring.aggregate import Thresholds, bootstrap_ci, fuse, max_band
from backend.services.ai_detection.sections import classify_heading, is_prose, split_sections
from backend.services.ai_detection.settings import OWN_ENCODER, PROFILES, load_settings
from backend.services.ai_detection.textutils import sentences

FIXTURES = Path(__file__).parent / "fixtures" / "ai_detection"


# --- text utilities ---------------------------------------------------------------------------------------------

def test_sentences_protect_abbreviations_and_decimals() -> None:
    text = "Smith et al. reported 3.5 mm of rain (Fig. 2). Yields rose, e.g. in wheat. J. K. Rowe disagreed!"
    assert sentences(text) == [
        "Smith et al. reported 3.5 mm of rain (Fig. 2).",
        "Yields rose, e.g. in wheat.",
        "J. K. Rowe disagreed!",
    ]


# --- sections ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("1. Introduction", "introduction"),
        ("MATERIALS AND METHODS", "methods"),
        ("2 Materials and methods", "methods"),
        ("STAR Methods", "methods"),
        ("Results and Discussion", "results"),
        ("IV. CONCLUSIONS", "conclusion"),
        ("References", "references"),
        ("Declaration of interests", "back_matter"),
        ("Public summary", "abstract"),
        ("We introduce a method.", None),
        ("2.1 Study sites", None),
    ],
)
def test_classify_heading(line: str, expected: str | None) -> None:
    assert classify_heading(line) == expected


def test_is_prose_drops_captions_equations_and_labels() -> None:
    assert not is_prose("Figure 3. Mean green-up date by site and year.")
    assert not is_prose("Table S2 Model coefficients")
    assert not is_prose("y = 0.42x + 3.1 ± 0.07 (12) [3]")
    assert not is_prose("2.1 Study sites")
    assert is_prose("We marked twelve permanent plots at each of the three sites in 2009.")


def test_split_sections_imrad_and_references_not_scored() -> None:
    blocks = extract_text((FIXTURES / "human_style.txt").read_text(encoding="utf-8")).blocks
    sections = split_sections(blocks)
    types = [s.section_type for s in sections]
    assert types == [
        "front_matter", "abstract", "introduction", "methods", "results", "discussion", "conclusion",
        "back_matter", "references",
    ]
    by_type = {s.section_type: s for s in sections}
    assert not by_type["references"].scored_type and by_type["methods"].scored_type
    assert "Figure 1." not in by_type["methods"].text  # caption stripped
    assert "Study sites" not in by_type["methods"].text  # subheading stripped
    assert "Reynolds, J.F." not in " ".join(s.text for s in sections if s.scored_type)


def test_inline_abstract_and_inferred_abstract() -> None:
    inline = split_sections(["A title", "Abstract: " + "We measured things carefully. " * 20, "Introduction", "Body text here. " * 10])
    assert inline[1].section_type == "abstract" and inline[1].text.startswith("We measured")

    long_para = "This paragraph has no heading but reads like an abstract of the paper. " * 8
    inferred = split_sections(["Some Title", "A. Author, B. Author", long_para, "Introduction", "Body. " * 30])
    assert inferred[1].section_type == "abstract"
    assert inferred[1].warnings


def test_no_headings_scores_as_body() -> None:
    sections = split_sections(["Plain pasted text without headings. " * 10, "Second paragraph of prose here. " * 10])
    assert [s.section_type for s in sections] == ["body"]
    assert len(sections[0].paragraphs) == 2


# --- chunking ---------------------------------------------------------------------------------------------------

def test_chunks_cover_text_with_correct_offsets() -> None:
    paras = [("Sentence number %d has a few words in it. " % i) * 6 for i in range(12)]
    text = "\n\n".join(paras)
    chunks = chunk_section(paras, target_words=150, max_words=200, min_words=50)
    assert len(chunks) > 1
    for ch in chunks:
        assert text[ch.start_char:ch.end_char] == ch.text
        assert ch.word_count <= 200 + 60  # a merged short tail may exceed max slightly
    assert chunks[0].start_char == 0 and chunks[-1].end_char == len(text)


def test_long_paragraph_split_at_sentences_and_short_tail_merged() -> None:
    para = " ".join(f"This is sentence {i} of a very long paragraph." for i in range(120))
    chunks = chunk_section([para], target_words=300, max_words=400, min_words=50)
    assert all(ch.word_count <= 460 for ch in chunks)
    assert all(ch.scored for ch in chunks)
    tiny = chunk_section(["Only a few words here."], min_words=50)
    assert len(tiny) == 1 and not tiny[0].scored


# --- stylometry -------------------------------------------------------------------------------------------------

def test_stylometry_separates_samples() -> None:
    human = (FIXTURES / "human_style.txt").read_text(encoding="utf-8")
    ai = (FIXTURES / "ai_style.txt").read_text(encoding="utf-8")
    det = StylometryDetector()
    h, a = det.score([human, ai], DetectorContext("body"))
    assert h.score is not None and a.score is not None
    assert a.score > 0.9 > 0.5 > h.score
    assert a.features["marker_strong"] > h.features["marker_strong"]
    assert a.features["sent_len_cv"] < h.features["sent_len_cv"]


def test_weak_markers_count_less_than_strong() -> None:
    weak = features("Furthermore, the results were robust. Moreover, they were comprehensive. Additionally, we checked.")
    strong = features("We delve into the intricate data. It underscores a pivotal point. A meticulous showcase.")
    assert weak["marker_rate"] < strong["marker_rate"]
    assert marker_spans("We delve deeper.") == [(3, 8)]


def test_stylometry_uses_baseline_stats_when_given() -> None:
    text = "We delve into the intricate data here. It underscores a pivotal point today. " * 5
    det = StylometryDetector()
    default = det.score([text], DetectorContext("body"))[0].score
    lenient = det.score([text], DetectorContext("body", baseline_stats={"marker_rate": {"mean": 80.0, "sd": 10.0},
                                                                       "sent_len_cv": {"mean": 0.1, "sd": 0.1}}))[0].score
    assert lenient < default


def test_mtld_is_higher_for_more_varied_text() -> None:
    repetitive = ("the cat sat on the mat " * 20).split()
    varied = ("quick brown foxes jump over lazy dogs while seven wizards box nimble zebras quietly beneath "
              "golden autumn trees near rivers flowing toward distant mountains under pale winter skies").split() * 2
    assert mtld(varied) > mtld(repetitive)


# --- citations --------------------------------------------------------------------------------------------------

def test_split_numbered_references_and_dois() -> None:
    refs = split_references([
        "1. Smith, A. (2020). A paper title. J. Things 1, 2-3. https://doi.org/10.1000/abc.123. "
        "2. Lee, B. (2019). Another title here. Nature 5, 6. doi:10.1038/s41586-019-1234-5",
        "[3] Wu, C. Third paper with a long enough title. Science (2018).",
    ])
    assert [r.doi for r in refs] == ["10.1000/abc.123", "10.1038/s41586-019-1234-5", None]
    assert refs[0].raw_text.startswith("Smith")


def test_clean_doi_strips_trailing_punctuation_but_keeps_balanced_parens() -> None:
    assert clean_doi("10.1016/S0140-6736(20)30183-5).") == "10.1016/s0140-6736(20)30183-5"
    assert find_doi("see doi: 10.1093/ \nnar/gkab123,") == "10.1093/nar/gkab123"


# --- LaTeX ------------------------------------------------------------------------------------------------------

LATEX = r"""
\documentclass{article}
\title{A Test}
\begin{document}
\maketitle
\begin{abstract}
We study green-up timing across three sites using fourteen years of plot photographs and soil probes.
\end{abstract}
\section{Introduction}
Phenology models rely on temperature~\cite{reynolds2004}. The rate is $r = k\theta^2$ per day.
% a comment that must disappear
\begin{equation} y = mx + c \end{equation}
\begin{figure}\caption{Hidden caption}\end{figure}
\section*{Methods}
We fitted mixed models \citep[see][p.~3]{bates2015} with plot as a random effect.
\begin{thebibliography}{9}
\bibitem{reynolds2004} J. F. Reynolds et al. Modifying the pulse-reserve paradigm. Oecologia, 2004. \doi{10.1007/s00442-004-1524-4}
\bibitem{bates2015} D. Bates et al. Fitting linear mixed-effects models using lme4. \url{https://doi.org/10.18637/jss.v067.i01}
\end{thebibliography}
\end{document}
"""


def test_latex_strips_math_floats_and_citations() -> None:
    doc = extract_latex(LATEX)
    joined = "\n".join(doc.blocks)
    assert "Abstract" in doc.blocks and "Introduction" in doc.blocks and "Methods" in doc.blocks
    for gone in ("cite", "reynolds2004", "mx + c", "Hidden caption", "a comment", "theta", "documentclass"):
        assert gone not in joined
    assert "Phenology models rely on temperature." in joined
    sections = split_sections(doc.blocks)
    refs = next(s for s in sections if s.section_type == "references")
    assert [r.doi for r in split_references(refs.paragraphs)] == ["10.1007/s00442-004-1524-4", "10.18637/jss.v067.i01"]


def test_latex_with_external_bib_warns() -> None:
    doc = extract_latex(r"\begin{document}\section{Intro} Text here. \bibliography{refs}\end{document}")
    assert any(".bib" in w for w in doc.warnings)


# --- PDF --------------------------------------------------------------------------------------------------------

def test_pdf_two_columns_and_running_headers(tmp_path: Path) -> None:
    pymupdf = pytest.importorskip("pymupdf")
    from backend.services.ai_detection.ingest.pdf import extract_pdf

    path = tmp_path / "paper.pdf"
    doc = pymupdf.open()
    left = "Introduction\n\n" + "Left column prose about soil water and plant growth. " * 12
    right = "Right column continues the argument with more careful prose here. " * 12
    for page_no in range(3):
        page = doc.new_page(width=600, height=800)
        page.insert_textbox(pymupdf.Rect(40, 20, 560, 40), "Journal of Tests | Running Header", fontsize=8)
        page.insert_textbox(pymupdf.Rect(40, 80, 290, 740), left if page_no == 0 else right.replace("Right", "More"), fontsize=9)
        page.insert_textbox(pymupdf.Rect(310, 80, 560, 740), right, fontsize=9)
        page.insert_textbox(pymupdf.Rect(280, 770, 320, 790), str(page_no + 1), fontsize=8)
    doc.save(path)

    out = extract_pdf(path)
    joined = "\n".join(out.blocks)
    assert out.parser == "pymupdf" and out.pages == 3
    assert "Running Header" not in joined
    assert joined.index("Left column") < joined.index("Right column")  # left column read first
    sections = split_sections(out.blocks)
    assert [s.section_type for s in sections] == ["introduction"]  # empty front matter is dropped
    assert "Running Header" not in sections[0].text and "More column" in sections[0].text


# --- scoring ----------------------------------------------------------------------------------------------------

def test_thresholds_fuse_and_bands() -> None:
    t = Thresholds(0.6, 0.8)
    assert [t.band(x) for x in (None, 0.1, 0.6, 0.85)] == [None, "low", "moderate", "elevated"]
    assert fuse({"a": 0.2, "b": None, "c": 0.8}, {"c": 3.0}) == pytest.approx(0.65)
    assert fuse({"a": None}, {}) is None
    assert max_band(["low", None, "moderate"]) == "moderate"


def test_bootstrap_ci_brackets_mean() -> None:
    values, weights = [0.1, 0.2, 0.3, 0.9], [300, 300, 300, 300]
    lo, hi = bootstrap_ci(values, weights)
    assert lo is not None and hi is not None and lo <= 0.375 <= hi
    assert bootstrap_ci([0.5], [100]) == (None, None)


# --- settings & end-to-end --------------------------------------------------------------------------------------

def test_profiles_and_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AI_PROFILE", "cloud-gpu")
    monkeypatch.setenv("AI_BINOCULARS_BACKEND", "remote")
    s = load_settings()
    assert s.device == "cuda" and s.binoculars_observer == PROFILES["cloud-gpu"]["AI_BINOCULARS_OBSERVER"]
    assert s.binoculars_backend == "remote"
    monkeypatch.setenv("AI_PROFILE", "nope")
    with pytest.raises(ValueError):
        load_settings()


def test_each_detector_reads_as_much_as_its_cut_offs_were_set_with(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AI_MAX_TOKENS", raising=False)
    monkeypatch.delenv("AI_ENCODER_MODEL", raising=False)
    s = load_settings()
    assert s.encoder_model == OWN_ENCODER and s.encoder_max_tokens == 768
    assert replace(s, encoder_model=f"C:\\models\\{OWN_ENCODER}").encoder_max_tokens == 768
    assert replace(s, encoder_model="ai-detector-sci-v2-modernbert").encoder_max_tokens == 512
    monkeypatch.setenv("AI_MAX_TOKENS", "256")
    assert load_settings().encoder_max_tokens == 256


def test_pc_gpu_profile_scores_like_the_laptop_profile() -> None:
    pc, laptop = PROFILES["pc-gpu"], PROFILES["laptop"]
    assert pc["AI_DEVICE"] == "cuda"
    assert {k for k in laptop if pc[k] != laptop[k]} == {"AI_DEVICE", "AI_BATCH_SIZE"}


def test_analyze_document_end_to_end() -> None:
    human = analyze_document(FIXTURES / "human_style.txt", "text")
    ai = analyze_document(FIXTURES / "ai_style.txt", "text")
    assert human.summary["overall_band"] == "low"
    assert ai.summary["overall_band"] == "elevated"
    assert ai.summary["high_share"] > 0.9
    assert human.summary["reference_count"] == 3
    assert human.summary["calibrated"] is False
    methods = next(s for s in human.sections if s["section_type"] == "methods")
    assert any("formulaic" in w for w in methods["warnings"])
    for sec in human.sections:
        for ch in sec["chunks"]:
            assert 0 <= ch["start_char"] < ch["end_char"] <= len(sec["text"])


# ---------------------------------------------------------------- numbered headings of the paper's own
PROSE = "We study the model in detail and report what we found in each of the cases considered here. "


def _types(blocks: list[str]) -> list[tuple[str, str | None]]:
    return [(s.section_type, s.heading) for s in split_sections(blocks)]


def test_own_numbered_headings_start_sections() -> None:
    blocks = ["A title", "Abstract", PROSE * 5, "1 Introduction", PROSE * 10, "2 Problem formulation", PROSE * 10,
              "3 Search space", PROSE * 10, "4 Conclusion", PROSE * 5, "References", "[1] A. Author, 2019."]
    assert _types(blocks)[1:] == [("abstract", "Abstract"), ("introduction", "1 Introduction"),
                                  ("body", "2 Problem formulation"), ("body", "3 Search space"),
                                  ("conclusion", "4 Conclusion"), ("references", "References")]


def test_number_on_its_own_line_and_roman_numbering() -> None:
    blocks = ["A title", "Abstract", PROSE * 5, "1\nIntroduction", PROSE * 10, "2\nSkew fibrations", PROSE * 10,
              "3\nConclusion", PROSE * 5]
    assert [t for t, _ in _types(blocks)] == ["front_matter", "abstract", "introduction", "body", "conclusion"]
    roman = ["A title", "Abstract", PROSE * 5, "I. INTRODUCTION", PROSE * 10, "1) Reserves that balance demand", PROSE,
             "II. PROBLEM FORMULATION", PROSE * 10, "III. CONCLUSION", PROSE * 5]
    assert ("body", "II. PROBLEM FORMULATION") in _types(roman)
    assert not any("Reserves" in (h or "") for _, h in _types(roman))


def test_stray_numbers_are_not_headings() -> None:
    # affiliations, list items and algorithm steps: a numbered sequence without any standard heading is not an outline
    blocks = ["A title", "1 Technical University of Munich", "2 Duke University", "3 Indian Institute of Technology",
              "Abstract", PROSE * 5, "Introduction", PROSE * 10, "Conclusion", PROSE * 5]
    assert [t for t, _ in _types(blocks)] == ["front_matter", "abstract", "introduction", "conclusion"]


def test_numbered_table_rows_are_not_headings() -> None:
    blocks = ["A title", "Abstract", PROSE * 5, "1 Introduction", PROSE * 10, "2 Omics in crops", PROSE * 10]
    blocks += [f"{n} {crop}" for n, crop in enumerate(["Rice", "Wheat", "Maize", "Soybean", "Tomato", "Pepper", "Barley"], 3)]
    blocks += ["3 Systems biology", PROSE * 10, "4 Conclusion", PROSE * 5]
    assert [h for _, h in _types(blocks)][2:] == ["1 Introduction", "2 Omics in crops", "3 Systems biology", "4 Conclusion"]


def test_first_page_acknowledgment_does_not_swallow_the_paper() -> None:
    blocks = ["A title", "Abstract", PROSE * 5, "Introduction", PROSE * 10, "Acknowledgments:", "We thank our colleagues."]
    blocks += [PROSE * 5] * 12 + ["References", "[1] A. Author, 2019."]
    body = [s for s in split_sections(blocks) if s.section_type == "body"]
    assert len(body) == 1 and body[0].word_count > 600


def test_latex_sections_with_custom_titles() -> None:
    src = (r"\begin{document}\begin{abstract}" + PROSE * 5 + r"\end{abstract}\section{Introduction} " + PROSE * 10
           + r"\section{Search space} " + PROSE * 5 + r"\subsection{Cells} " + PROSE * 5
           + r"\section*{Conclusion} " + PROSE * 5 + r"\end{document}")
    doc = extract_latex(src)
    sections = split_sections(doc.blocks, doc.headings)
    assert [(s.section_type, s.heading) for s in sections] == [
        ("abstract", "Abstract"), ("introduction", "Introduction"), ("body", "Search space"), ("conclusion", "Conclusion")]
    assert "@@" not in "".join(doc.blocks)
