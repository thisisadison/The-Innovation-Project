"""Regression tests for parsing problems found by the stage 6 whole-system test on real PMC / arXiv files."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.services.ai_detection.citations.extract import split_references
from backend.services.ai_detection.pipeline import analyze_document
from backend.services.ai_detection.sections import classify_heading, split_sections
from backend.services.ai_detection.textutils import english_share, normalize_whitespace


def test_numbered_references_split_mid_line() -> None:
    # Two-column PDF: blocks break inside an entry and the next entry starts mid-line.
    paras = [
        "[1] R. C. Petersen, G. E. Smith, and E. Kokmen, “Mild cognitive impairment: clinical characterization",
        "and outcome,” Archives of Neurology, vol. 56, no. 3, pp. 303–308, 1999. [2] S. Gauthier, B. Reisberg,",
        "“Mild cognitive impairment,” Lancet, vol. 367, no. 9518, pp. 1262–1270, 2006. [3] W. P. Goldman and",
        "J. C. Morris, “Evidence that age-associated memory impairment is not a normal variant of aging,”",
        "Alzheimer Disease and Associated Disorders, vol. 15, no. 2, pp. 72–79, 2001. [4] C. DeCarli, “Mild",
        "cognitive impairment: prevalence, prognosis,” Lancet Neurology, vol. 2, no. 1, pp. 15–21, 2003.",
    ]
    refs = split_references(paras)
    assert len(refs) == 4
    assert refs[2].raw_text.startswith("W. P. Goldman") and refs[2].years == [2001]


def test_numbered_sequence_survives_lowercase_particle_and_a_missed_marker() -> None:
    entries = [f"{i}. Author{chr(64 + i)} AB, Other CD. A study of thing {i}. J Test. 201{i % 10};{i}:1–9."
               for i in range(1, 8)]
    entries[3] = "4. de Simoni Gouveia JJ, da Silva MV. Selection signatures in livestock. Genet Mol Biol. 2014;37:330–42."
    refs = split_references([" ".join(entries)])
    assert len(refs) == 7
    assert refs[3].raw_text.startswith("de Simoni")


def test_author_year_entries_split_mid_line_and_running_header_dropped() -> None:
    paras = [
        "Abdelhady, D., El-Abasy, M., Abou-Asa, S., & El-Magd, M. (2017). The ameliorative effect of Aspergillus",
        "awamori on hepatic damage in rabbits. Animals, 8, 168. https://doi.org/10.3390/ani8100168 Apel, K., &",
        "Hirt, H. (2004). Reactive oxygen species: Metabolism, oxidative stress, and signal transduction. Annual",
        "Review of Plant Biology, 55, 373–399. Barton, M. D. (2000). Antibiotic use in animal feed and its impact",
        "234 | EL-DEEP et al.",
        "on human health. Nutrition Research Reviews, 13, 279–299. Bhatt, R., Agrawal, A., & Sahoo, A. (2017).",
        "Effect of probiotic supplementation on growth performance of rabbits. Journal of Applied Animal Research,",
        "45, 304–309. Chen, X., & Li, Y. (2019). Selenium and gut health in rabbits. Animals, 9, 12. Diaz, P. (2018).",
        "Feed additives for rabbits. World Rabbit Science, 26, 1–10.",
    ]
    refs = split_references(paras)
    assert [r.raw_text.split(",")[0] for r in refs] == ["Abdelhady", "Apel", "Barton", "Bhatt", "Chen", "Diaz"]
    assert not any("EL-DEEP" in r.raw_text for r in refs)
    assert refs[0].doi == "10.3390/ani8100168"


def test_wiley_bar_numbered_headings() -> None:
    assert classify_heading("1 | INTRODUCTION") == "introduction"
    assert classify_heading("2 | MATERIALS AND METHODS") == "methods"


def test_zero_width_characters_and_typographic_spaces_removed() -> None:
    assert normalize_whitespace("https://​doi.​org/10.​1136/x y z") == "https://doi.org/10.1136/x y z"


PROSE = ("This paragraph describes the topic in ordinary prose for several sentences. It mentions earlier work and "
         "explains why the question matters to readers in the field. It then sets out the argument that follows. ")


def test_abstract_does_not_swallow_body_under_unknown_headings() -> None:
    blocks = ["A Review Title", "Abstract", PROSE, "Gut microbiota and ageing", PROSE * 3, "Mechanisms in older adults", PROSE * 2]
    secs = split_sections(blocks)
    types = [s.section_type for s in secs]
    assert types[:3] == ["front_matter", "abstract", "body"]
    assert secs[1].word_count < 60
    body = next(s for s in secs if s.section_type == "body")
    assert body.word_count == 170 and "not recognised" in body.warnings[0]


def test_body_rescued_from_early_keywords_block() -> None:
    blocks = ["Journal 2016", "Abstract", PROSE, "Keywords", "glucose; pregnancy", PROSE * 3, PROSE * 3, "References",
              "1. Smith J. A paper. J Test. 2001;1:1-2."]
    secs = split_sections(blocks)
    body = next(s for s in secs if s.section_type == "body")
    assert body.word_count > 150 and "not recognised" in body.warnings[0]


def test_english_share_separates_languages() -> None:
    en = ("The results of this study show that the levels of fructosamine were correlated with the glycated "
          "haemoglobin in pregnant women, and this is consistent with earlier reports from other groups.")
    pt = ("Os resultados deste estudo mostram que os níveis de frutosamina foram correlacionados com a hemoglobina "
          "glicada em gestantes, e isso é consistente com relatos anteriores de outros grupos de pesquisa.")
    assert english_share(en) > 0.2
    assert english_share(pt) < 0.05
    assert english_share("too short") is None


def test_non_english_section_is_not_scored(tmp_path: Path) -> None:
    pt = ("O diabetes mellitus na gravidez está associado a maiores taxas de complicações maternas e perinatais. "
          "A melhor forma de se prevenir as complicações é evitar a hiperglicemia durante toda a gestação. ") * 6
    en = ("Diabetes in pregnancy is associated with higher rates of maternal and perinatal complications. The best way "
          "to prevent these complications is to avoid hyperglycaemia throughout the pregnancy, as shown before. ") * 4
    f = tmp_path / "paper.txt"
    f.write_text(f"Abstract\n\n{en}\n\nIntroduction\n\n{pt}\n\nMethods\n\n{en}", encoding="utf-8")
    out = analyze_document(f, "text")
    intro = next(s for s in out.sections if s["section_type"] == "introduction")
    assert not intro["scored"] and any("not appear to be in English" in w for w in intro["warnings"])
    assert next(s for s in out.sections if s["section_type"] == "methods")["scored"]
    assert any("not appear to be in English" in w for w in out.summary["warnings"])


CHINESE = "本研究利用卫星遥感数据分析了草地物候的变化特征，并探讨了气候变化对植被生长季的影响。结果表明，过去二十年间生长季显著延长。" * 4
CHINESE_WARNING = "not appear to be in English"


@pytest.mark.parametrize("between", ["", "Keywords\n\ngrassland; phenology; soil moisture\n\n"], ids=["plain", "keywords"])
def test_chinese_body_is_kept_and_reported_beside_an_english_abstract(tmp_path: Path, between: str) -> None:
    # Only Latin letters counted as words: the body was dropped as "labels" and the abstract alone was judged, unsaid.
    f = tmp_path / "paper.txt"
    f.write_text(f"Abstract\n\n{PROSE * 2}\n\n{between}引言\n\n{CHINESE}\n\n方法\n\n{CHINESE}", encoding="utf-8")
    out = analyze_document(f, "text")
    assert sum(s["text"].count(CHINESE) for s in out.sections) == 2
    abstract = next(s for s in out.sections if s["section_type"] == "abstract")
    assert abstract["scored"] and abstract["text"] == (PROSE * 2).strip()
    body = [s for s in out.sections if CHINESE in s["text"]]
    assert all(not s["scored"] and len(s["warnings"]) == 1 and CHINESE_WARNING in s["warnings"][0] for s in body)
    assert any(CHINESE_WARNING in w for w in out.summary["warnings"])
    assert out.summary["word_count"] > 400 > out.summary["scored_word_count"]


def test_text_in_another_script_without_headings_is_kept_and_reported(tmp_path: Path) -> None:
    russian = "В этой работе мы изучаем влияние влажности почвы на сроки весеннего развития степной растительности. " * 6
    for text in (CHINESE, russian):
        f = tmp_path / "paper.txt"
        f.write_text(text, encoding="utf-8")
        out = analyze_document(f, "text")
        assert [s["text"] for s in out.sections] == [text.strip()]
        assert out.summary["overall_band"] is None and any(CHINESE_WARNING in w for w in out.summary["warnings"])


def test_a_chinese_paragraph_does_not_change_the_english_section_around_it() -> None:
    plain = split_sections(["Introduction", PROSE, PROSE])
    mixed = split_sections(["Introduction", PROSE, CHINESE, PROSE])
    assert mixed[0].text == plain[0].text
    assert [s.text for s in mixed[1:]] == [CHINESE]


def test_letter_spaced_and_non_english_reference_headings() -> None:
    assert classify_heading("R E F E R E N C E S") == "references"
    assert classify_heading("AC K N OW L E D G M E N T S") == "back_matter"
    assert classify_heading("Referências") == "references"
    assert classify_heading("Referencias bibliográficas") == "references"
    assert classify_heading("O RC I D") is None


def test_bare_numbered_references_at_paragraph_starts() -> None:
    paras = [
        "1 Pedersen LM, Pedersen J. Causes of perinatal death in diabetic pregnancy. Acta Med Scand 1967;476:175–181",
        "2 Agarwal MM, Hughes PF. Gestational diabetes screening using glycated proteins. Diabetes Care 2001;24:1–5",
        "3 Delgado M R, Novik A V. Utilidad de la medición de fructosamina como indicador de control en",
        "pacientes con diabetes gestacional. Rev Med Chil 2011;139(11):1444–1450",
        "4 Watson WJ, Herbert WN. Glycosylated hemoglobin and fructosamine. Am J Perinatol 1991;8:1–4",
    ]
    refs = split_references(paras)
    assert len(refs) == 4
    assert refs[2].raw_text.endswith("1444–1450") and refs[2].years == [2011]


def test_ethics_subheading_stays_in_methods_and_keyword_box_returns_text() -> None:
    blocks = ["Abstract", PROSE, "Introduction", "Short opening line of the introduction here.", "Keywords",
              "glucose; pregnancy; fructosamine", PROSE * 2, "Materials and methods", "Ethics statement", PROSE * 2,
              "Results", PROSE, "Highlights", "References", "1. Smith J. A paper. J Test. 2001;1:1-2."]
    secs = {s.section_type: s for s in split_sections(blocks)}
    assert secs["introduction"].word_count > 60       # text after the keyword box went back to the introduction
    assert secs["methods"].word_count > 60            # "Ethics statement" did not end the methods
    assert [s.section_type for s in split_sections(blocks)].count("abstract") == 1  # bare "Highlights" dropped


# ---------------------------------------------------------------------------------- step A: stable scoring input
def test_scoring_text_canonicalises_typesetting_only():
    from backend.services.ai_detection.textutils import scoring_text

    assert scoring_text("identiﬁed signiﬁcant diﬀerences in ﬂuid") == "identified significant differences in fluid"
    assert scoring_text("Alzheimer’s “gut” axis, 10–20 days") == "Alzheimer's \"gut\" axis, 10-20 days"
    assert scoring_text("a choice — kept") == "a choice — kept"  # em dash is a writing choice


def test_soft_hyphen_line_break_rejoins_word():
    from backend.services.ai_detection.textutils import normalize_whitespace

    assert normalize_whitespace("further investi­\ngations were") == "further investigations were"


def test_rejoin_split_paragraphs():
    from backend.services.ai_detection.textutils import rejoin_split_paragraphs

    long_prev = "The cohort was followed for five years and " + "data were collected at each visit " * 4 + "using"
    paras = ["2.1 Study area", "The region is large.", long_prev, "Standard forms. Then more.",
             "Samples were dried and", "stored at -80 °C.", "Ending with a colon:", "A list item."]
    out = rejoin_split_paragraphs(paras)
    assert out[0] == "2.1 Study area"                      # heading kept
    assert out[2].endswith("using Standard forms. Then more.")  # long unfinished paragraph continued
    assert out[3] == "Samples were dried and stored at -80 °C."  # lower-case continuation
    assert out[4:] == ["Ending with a colon:", "A list item."]


def test_scoring_view_drops_edge_fragments():
    from backend.services.ai_detection.textutils import scoring_view

    body = " ".join(f"Sentence number {i} reports a complete finding about the cohort." for i in range(8))
    assert scoring_view("of the samples were dried. " + body + " The next step was to") == body
    short = "and then. A whole sentence here. Another one ends"
    assert scoring_view(short) == short  # under 50 words left: nothing dropped
    assert scoring_view("“Quoted” ﬁnding. " + body) == '"Quoted" finding. ' + body


def test_fusion_from_older_scoring_input_is_refused():
    from backend.services.ai_detection.scoring.fusion import FusionModel
    from backend.services.ai_detection.textutils import SCORING_INPUT_VERSION

    old = FusionModel(features=["encoder.p_ai"], means=[0.0], sds=[1.0], coef=[1.0], intercept=0.0,
                      detectors={"encoder": "m"})
    ok, why = old.compatible({"encoder": "m", "input": SCORING_INPUT_VERSION})
    assert not ok and "input-v1" in why
    new = FusionModel(features=["encoder.p_ai"], means=[0.0], sds=[1.0], coef=[1.0], intercept=0.0,
                      detectors={"encoder": "m", "input": SCORING_INPUT_VERSION})
    assert new.compatible({"encoder": "m", "input": SCORING_INPUT_VERSION})[0]
