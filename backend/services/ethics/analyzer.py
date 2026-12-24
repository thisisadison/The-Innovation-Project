"""Deterministic 10-item Ethics & Declarations Pre-Check analyzer (Cell Press / The Innovation / COPE)."""

from __future__ import annotations

import re
from typing import Any

MAX_SNIPPET_LEN = 280
MAX_EVIDENCE = 2

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _dedupe(values: list[str], limit: int = 8) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for raw in values:
        v = re.sub(r"\s+", " ", raw).strip(" .;,()[]")
        if not v:
            continue
        key = v.lower()
        if key not in seen:
            seen.add(key)
            out.append(v)
            if len(out) >= limit:
                break
    return out


def _clean_snippet(text: str, start: int | None = None, end: int | None = None) -> str:
    flat = re.sub(r"\s+", " ", text).strip()
    if len(flat) <= MAX_SNIPPET_LEN:
        return flat
    if start is None or end is None:
        return flat[: MAX_SNIPPET_LEN - 1].rstrip() + "…"
    half = (MAX_SNIPPET_LEN - max(0, end - start)) // 2
    s = max(0, start - max(40, half))
    e = min(len(flat), end + max(60, half))
    if e - s > MAX_SNIPPET_LEN:
        e = s + MAX_SNIPPET_LEN
    snippet = flat[s:e].strip()
    if s > 0:
        snippet = "…" + snippet
    if e < len(flat):
        snippet = snippet.rstrip() + "…"
    return snippet


def _collect_evidence(
    blocks: list[str],
    pattern: re.Pattern[str],
    *,
    include_next_if_heading: bool = True,
    max_items: int = MAX_EVIDENCE,
) -> list[str]:
    snippets: list[str] = []
    seen_norm: set[str] = set()
    for i, block in enumerate(blocks):
        m = pattern.search(block)
        if not m:
            continue
        candidate = block
        # If the matched block is just a short heading, append the next paragraph for real context.
        if (
            include_next_if_heading
            and len(block.strip()) <= 75
            and i + 1 < len(blocks)
            and len(blocks[i + 1].strip()) > 10
        ):
            candidate = f"{block.strip()}: {blocks[i + 1].strip()}"
            m = pattern.search(candidate) or m
        snip = _clean_snippet(candidate, m.start(), m.end())
        norm = snip.lower()[:80]
        if norm not in seen_norm:
            seen_norm.add(norm)
            snippets.append(snip)
            if len(snippets) >= max_items:
                break
    return snippets


def _trigger_terms(full_text: str, pattern: re.Pattern[str]) -> list[str]:
    return _dedupe([m.group(0) for m in pattern.finditer(full_text)], limit=6)


# ---------------------------------------------------------------------------
# Compiled Patterns
# ---------------------------------------------------------------------------

_HUMAN_TRIGGER_RE = re.compile(
    r"\b(?:patients?|human participants?|human subjects?|healthy volunteers?|clinical cohort|"
    r"blood samples?|tissue biopsies|biopsy|serum samples?|plasma samples?|human donors?|"
    r"hospitalized|enrolled patients?|retrospective study|prospective study|cohort study|"
    r"human embryos?|human stem cells?|questionnaire|survey respondents?)\b",
    re.IGNORECASE,
)
_HUMAN_ETHICS_STMT_RE = re.compile(
    r"(?:institutional review board|\bIRB\b|ethics? committee|ethical approval|ethics? approval|"
    r"declaration of helsinki|medical ethics|human research ethics|ethics? review|"
    r"approved by (?:the )?(?:local |institutional |hospital )?(?:ethics|ethical|review)|"
    r"ethical standards|study protocol was approved)",
    re.IGNORECASE,
)
_ETHICS_ID_RE = re.compile(
    r"(?:\b(?:IRB|IEC|REC|HREC|ERB|EC|Ethics|Approval|Protocol|Ref\.?)\s*(?:No\.?|Number|#|:|-|ID)?\s*"
    r"([A-Z]{0,6}\d{2,4}[-/][A-Z0-9\-/]{2,20}|[A-Z0-9]{4,}-[A-Z0-9\-/]{2,18}|\d{4,10})\b"
    r"|\b((?:20\d{2}|19\d{2})[-/][A-Z0-9]{2,12}(?:[-/][A-Z0-9]{1,8})?)\b"
    r"|\b([A-Z]{2,6}-\d{4}-\d{2,6})\b)",
    re.IGNORECASE,
)

_CONSENT_RE = re.compile(
    r"(?:informed consent|written consent|verbal consent|signed consent|"
    r"consent (?:was |were )?(?:obtained|provided|waived|exempted)|"
    r"waiver of (?:informed )?consent|consent for publication|"
    r"de-?identified public(?:ly available)? data(?:set)?)",
    re.IGNORECASE,
)

_TRIAL_TRIGGER_RE = re.compile(
    r"\b(?:clinical trial|randomized controlled trial|\bRCT\b|randomised controlled trial|"
    r"phase\s+(?:I|II|III|IV|1|2|3|4)\s+(?:clinical\s+)?trial|interventional study|"
    r"double-?blind(?:\s+placebo-?controlled)?|placebo-?controlled trial)\b",
    re.IGNORECASE,
)
_TRIAL_ID_RE = re.compile(
    r"\b(?:NCT\d{8}|ChiCTR\d{6,12}|ISRCTN\d{6,10}|ACTRN\d{10,16}|"
    r"UMIN\d{9}|EudraCT[\s\-]*\d{4}-\d{6}-\d{2}|DRKS\d{8}|CRD\d{11}|JPRN-[A-Z0-9]+)\b",
    re.IGNORECASE,
)
_TRIAL_REG_STMT_RE = re.compile(
    r"(?:clinicaltrials\.gov|chictr\.org|trial registration|registered (?:at|with|in|under)|"
    r"registry identifier|registration (?:no\.?|number|id))",
    re.IGNORECASE,
)

_ANIMAL_TRIGGER_RE = re.compile(
    r"\b(?:mice|mouse|rats?|zebrafish|rabbits?|macaques?|non-?human primates?|"
    r"xenografts?|in vivo(?:\s+experiments?|\s+studies|\s+model)?|animal experiments?|"
    r"animal models?|C57BL/6|BALB/c|Sprague-?Dawley|Wistar|nude mice|animal welfare)\b",
    re.IGNORECASE,
)
_ANIMAL_ETHICS_STMT_RE = re.compile(
    r"(?:\bIACUC\b|institutional animal care|animal ethics?(?: committee| approval| protocol)?|"
    r"animal care and use|animal welfare|ARRIVE guidelines?|Guide for the Care and Use of Laboratory Animals|"
    r"experimental animal(?:s)? ethics|animal use protocol)",
    re.IGNORECASE,
)

_GENAI_DECL_RE = re.compile(
    r"(?:declaration of generative\s*ai|generative\s*ai\s+and\s+ai-?assisted|"
    r"use of generative\s*ai|ai-?assisted technologies?\s+in\s+the\s+writing|"
    r"large language model[s]?\s+(?:was|were)\s+used\s+(?:solely|only|to)\s+(?:improve|polish|edit|assist))",
    re.IGNORECASE,
)
_GENAI_TOOLS_RE = re.compile(
    r"\b(?:ChatGPT|GPT-?3\.5|GPT-?4[o]?|GPT-?5|Claude|Gemini|DeepSeek|GitHub Copilot|LLaMA|Llama\s*3)\b",
    re.IGNORECASE,
)

_COI_HEADING_RE = re.compile(
    r"(?:declaration of (?:competing )?interests?|competing (?:financial )?interests?|"
    r"conflicts? of interests?|financial disclosures?|competing interests statement)",
    re.IGNORECASE,
)
_COI_NONE_RE = re.compile(
    r"(?:no competing (?:financial )?interests?|no conflict[s]? of interest|"
    r"nothing to declare|declare[s]? no (?:competing |financial |known )?(?:interests?|conflicts?)|"
    r"no known competing financial interests)",
    re.IGNORECASE,
)
_COI_PRESENT_RE = re.compile(
    r"(?:patent(?:s|ed| pending)?|advisory board|equity|stock(?:holder| options)?|"
    r"shareholder|founder|co-?founder|consultant|consulting fees|honoraria|"
    r"employee of|receives? funding from|serves? as (?:an? )?advisor)",
    re.IGNORECASE,
)

_FUNDING_STMT_RE = re.compile(
    r"(?:\bfunding\b|financial support|grant(?:s| support)?|supported by|funded by|"
    r"received no specific grant|no external funding|no funding was received)",
    re.IGNORECASE,
)
_GRANT_ID_RE = re.compile(
    r"\b(?:NSFC\s*(?:No\.?|#|:)?\s*\d{6,10}|"
    r"(?:Grant|Award|Project|Contract)\s*(?:No\.?|Number|#|:)\s*[A-Z0-9][A-Z0-9\-/]{3,24}|"
    r"(?:R01|R21|U01|K99|P01|P30|F32)[A-Z]{2}\d{5,7}|"
    r"ERC-[A-Z0-9\-]{4,18}|"
    r"20\d{2}Y[A-Z]{2}\d{5,8}|"
    r"No\.\s*\d{6,12})\b",
    re.IGNORECASE,
)

_DATA_STMT_RE = re.compile(
    r"(?:data availability(?: statement)?|availability of data|resource availability|"
    r"lead contact and materials availability|data and materials availability|"
    r"deposited (?:in|at|to) (?:the )?(?:NCBI|GEO|SRA|PRIDE|Zenodo|Figshare|Dryad|OSF|ENA|ArrayExpress|MassIVE))",
    re.IGNORECASE,
)
_DATA_REPO_RE = re.compile(
    r"(?:https?://(?:www\.)?(?:zenodo\.org|figshare\.com|datadryad\.org|osf\.io|"
    r"huggingface\.co|kaggle\.com|github\.com|gitlab\.com|ncbi\.nlm\.nih\.gov|"
    r"ebi\.ac\.uk|proteomexchange\.org|dataverse\.harvard\.edu|mendeley\.com)[^\s,;)\]>]*|"
    r"\b(?:GSE\d{4,7}|GSM\d{5,8}|PRJNA\d{5,8}|PRJEB\d{4,8}|PXD\d{5,7}|"
    r"SAMN\d{6,10}|SRR\d{6,10}|E-MTAB-\d{3,6}|MSV\d{6,9}|OMIX\d{5,8}|"
    r"10\.5281/zenodo\.\d+|10\.6084/m9\.figshare\.\d+)\b)",
    re.IGNORECASE,
)
_DATA_REQUEST_ONLY_RE = re.compile(
    r"(?:upon reasonable request|available from the (?:corresponding )?author(?:s)? on request|"
    r"available upon request|by request from the authors?)",
    re.IGNORECASE,
)

_CODE_TRIGGER_RE = re.compile(
    r"\b(?:python|pytorch|tensorflow|keras|scikit-?learn|machine learning|deep learning|"
    r"neural network|algorithm|source code|custom scripts?|R package|bioinformatics pipeline|"
    r"computational pipeline|matlab|github|gitlab|source-code|codebase)\b",
    re.IGNORECASE,
)
_CODE_STMT_RE = re.compile(
    r"(?:code availability(?: statement)?|availability of (?:source )?code|"
    r"software availability|scripts? (?:are|is) available|source code (?:is|are) available|"
    r"code (?:used in this study )?(?:is|are) available|all original code)",
    re.IGNORECASE,
)
_CODE_REPO_RE = re.compile(
    r"(?:https?://(?:www\.)?(?:github\.com|gitlab\.com|bitbucket\.org|zenodo\.org|"
    r"pypi\.org|cran\.r-project\.org|bioconductor\.org|huggingface\.co|codeocean\.com)[^\s,;)\]>]*|"
    r"\b(?:github\.com|gitlab\.com|bitbucket\.org)/[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+)",
    re.IGNORECASE,
)

_CONTRIB_HEADING_RE = re.compile(
    r"(?:author contributions?|authors'? contributions?|credit authorship|contributions? statement|"
    r"conceptualization\s*[,;:]\s*)",
    re.IGNORECASE,
)
_CREDIT_ROLES_RE = re.compile(
    r"\b(?:Conceptualization|Data curation|Formal analysis|Funding acquisition|"
    r"Investigation|Methodology|Project administration|Resources|Software|"
    r"Supervision|Validation|Visualization|Writing\s*[–—-]\s*original draft|"
    r"Writing\s*[–—-]\s*review\s*(?:&|and)\s*editing)\b",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Individual Check Evaluators
# ---------------------------------------------------------------------------

def _extract_context_ids(blocks: list[str], context_re: re.Pattern[str], id_re: re.Pattern[str]) -> list[str]:
    found: list[str] = []
    for i, block in enumerate(blocks):
        if not context_re.search(block):
            continue
        window = block
        if len(block.strip()) <= 75 and i + 1 < len(blocks):
            window = f"{block} {blocks[i + 1]}"
        for m in id_re.finditer(window):
            token = m.group(0).strip()
            # Filter out bare 4-digit years mistakenly caught as IDs.
            if re.fullmatch(r"(?:19|20)\d{2}", token):
                continue
            found.append(token)
    return _dedupe(found, limit=6)


def _check_human_ethics(blocks: list[str], full_text: str) -> tuple[dict[str, Any], bool]:
    triggers = _trigger_terms(full_text, _HUMAN_TRIGGER_RE)
    has_stmt = bool(_HUMAN_ETHICS_STMT_RE.search(full_text))
    triggered = bool(triggers) or has_stmt

    if not triggered:
        return (
            {
                "item_key": "human_ethics",
                "category": "ethics",
                "auto_status": "na",
                "summary_en": "No human subjects, patient cohorts, or human-derived samples detected.",
                "summary_zh": "未检测到人体受试者、临床患者队列或人类样本相关内容。",
                "evidence": [],
                "extracted_ids": [],
                "triggered_by": [],
            },
            False,
        )

    evidence = _collect_evidence(blocks, _HUMAN_ETHICS_STMT_RE)
    ids = _extract_context_ids(blocks, _HUMAN_ETHICS_STMT_RE, _ETHICS_ID_RE)
    if has_stmt and ids:
        status = "pass"
        en = "IRB / ethics committee approval statement and reference ID detected."
        zh = "已检测到伦理委员会/IRB 审批声明及批件编号。"
    elif has_stmt:
        status = "review"
        en = "Ethics approval statement found, but no explicit approval/protocol number was parsed — verify ID."
        zh = "已检测到伦理审批声明，但未自动提取到明确批件编号，请人工核对。"
    else:
        status = "missing"
        evidence = _collect_evidence(blocks, _HUMAN_TRIGGER_RE, max_items=1)
        en = "Human/clinical keywords detected without an IRB or ethics approval statement."
        zh = "检测到人体/临床研究关键词，但未找到 IRB 或伦理审批声明。"

    return (
        {
            "item_key": "human_ethics",
            "category": "ethics",
            "auto_status": status,
            "summary_en": en,
            "summary_zh": zh,
            "evidence": evidence,
            "extracted_ids": ids,
            "triggered_by": triggers,
        },
        True,
    )


def _check_informed_consent(blocks: list[str], full_text: str, human_triggered: bool) -> dict[str, Any]:
    has_consent = bool(_CONSENT_RE.search(full_text))
    if not human_triggered and not has_consent:
        return {
            "item_key": "informed_consent",
            "category": "ethics",
            "auto_status": "na",
            "summary_en": "Not applicable — no human-subject study detected.",
            "summary_zh": "不适用 — 未检测到人体受试者研究。",
            "evidence": [],
            "extracted_ids": [],
            "triggered_by": [],
        }
    if has_consent:
        return {
            "item_key": "informed_consent",
            "category": "ethics",
            "auto_status": "pass",
            "summary_en": "Informed consent (or explicit waiver / de-identified data note) found.",
            "summary_zh": "已检测到知情同意说明（或明确的豁免/去标识化数据声明）。",
            "evidence": _collect_evidence(blocks, _CONSENT_RE),
            "extracted_ids": [],
            "triggered_by": _trigger_terms(full_text, _HUMAN_TRIGGER_RE),
        }
    return {
        "item_key": "informed_consent",
        "category": "ethics",
        "auto_status": "missing",
        "summary_en": "Human-subject study detected, but no informed consent or waiver statement was found.",
        "summary_zh": "检测到人体研究内容，但未找到知情同意或豁免声明。",
        "evidence": _collect_evidence(blocks, _HUMAN_TRIGGER_RE, max_items=1),
        "extracted_ids": [],
        "triggered_by": _trigger_terms(full_text, _HUMAN_TRIGGER_RE),
    }


def _check_clinical_trial(blocks: list[str], full_text: str) -> dict[str, Any]:
    triggers = _trigger_terms(full_text, _TRIAL_TRIGGER_RE)
    ids = _dedupe([m.group(0) for m in _TRIAL_ID_RE.finditer(full_text)], limit=6)
    has_reg_stmt = bool(_TRIAL_REG_STMT_RE.search(full_text))

    if not triggers and not ids and not has_reg_stmt:
        return {
            "item_key": "clinical_trial",
            "category": "ethics",
            "auto_status": "na",
            "summary_en": "No interventional clinical trial or registry identifier detected.",
            "summary_zh": "未检测到临床试验或试验注册号相关内容。",
            "evidence": [],
            "extracted_ids": [],
            "triggered_by": [],
        }
    if ids:
        return {
            "item_key": "clinical_trial",
            "category": "ethics",
            "auto_status": "pass",
            "summary_en": f"Clinical trial registration ID detected ({', '.join(ids[:3])}).",
            "summary_zh": f"已检测到临床试验注册号（{', '.join(ids[:3])}）。",
            "evidence": _collect_evidence(blocks, _TRIAL_ID_RE),
            "extracted_ids": ids,
            "triggered_by": triggers,
        }
    if has_reg_stmt:
        return {
            "item_key": "clinical_trial",
            "category": "ethics",
            "auto_status": "review",
            "summary_en": "Trial registration mentioned, but no standard registry ID (NCT/ChiCTR/ISRCTN) parsed.",
            "summary_zh": "提及试验注册，但未提取到标准注册号（NCT/ChiCTR/ISRCTN），请核对。",
            "evidence": _collect_evidence(blocks, _TRIAL_REG_STMT_RE),
            "extracted_ids": [],
            "triggered_by": triggers,
        }
    return {
        "item_key": "clinical_trial",
        "category": "ethics",
        "auto_status": "missing",
        "summary_en": "Clinical trial terminology detected without a registry ID (e.g., NCT or ChiCTR).",
        "summary_zh": "检测到临床试验关键词，但未找到注册号（如 NCT 或 ChiCTR）。",
        "evidence": _collect_evidence(blocks, _TRIAL_TRIGGER_RE, max_items=1),
        "extracted_ids": [],
        "triggered_by": triggers,
    }


def _check_animal_ethics(blocks: list[str], full_text: str) -> dict[str, Any]:
    triggers = _trigger_terms(full_text, _ANIMAL_TRIGGER_RE)
    has_stmt = bool(_ANIMAL_ETHICS_STMT_RE.search(full_text))

    if not triggers and not has_stmt:
        return {
            "item_key": "animal_ethics",
            "category": "ethics",
            "auto_status": "na",
            "summary_en": "No animal experiments detected.",
            "summary_zh": "未检测到动物实验相关内容。",
            "evidence": [],
            "extracted_ids": [],
            "triggered_by": [],
        }

    evidence = _collect_evidence(blocks, _ANIMAL_ETHICS_STMT_RE)
    ids = _extract_context_ids(blocks, _ANIMAL_ETHICS_STMT_RE, _ETHICS_ID_RE)
    if has_stmt and ids:
        status = "pass"
        en = "Animal ethics / IACUC approval statement and protocol ID detected."
        zh = "已检测到动物伦理/IACUC 审批声明及方案编号。"
    elif has_stmt:
        status = "review"
        en = "Animal ethics / IACUC statement found, but no explicit protocol number was parsed — verify ID."
        zh = "已检测到动物伦理/IACUC 声明，但未提取到明确编号，请人工核对。"
    else:
        status = "missing"
        evidence = _collect_evidence(blocks, _ANIMAL_TRIGGER_RE, max_items=1)
        en = "Animal experiment keywords detected without an IACUC or animal ethics statement."
        zh = "检测到动物实验关键词，但未找到 IACUC 或动物伦理审批声明。"

    return {
        "item_key": "animal_ethics",
        "category": "ethics",
        "auto_status": status,
        "summary_en": en,
        "summary_zh": zh,
        "evidence": evidence,
        "extracted_ids": ids,
        "triggered_by": triggers,
    }


def _check_ai_declaration(blocks: list[str], full_text: str) -> dict[str, Any]:
    has_decl = bool(_GENAI_DECL_RE.search(full_text))
    tools = _trigger_terms(full_text, _GENAI_TOOLS_RE)
    if has_decl:
        return {
            "item_key": "ai_declaration",
            "category": "declarations",
            "auto_status": "pass",
            "summary_en": "Declaration of generative AI / AI-assisted technologies detected.",
            "summary_zh": "已检测到生成式 AI / AI 辅助技术使用声明。",
            "evidence": _collect_evidence(blocks, _GENAI_DECL_RE),
            "extracted_ids": [],
            "triggered_by": tools,
        }
    if tools:
        return {
            "item_key": "ai_declaration",
            "category": "declarations",
            "auto_status": "missing",
            "summary_en": f"Generative AI tools mentioned ({', '.join(tools[:3])}), but no formal declaration section found.",
            "summary_zh": f"文中提及生成式 AI 工具（{', '.join(tools[:3])}），但未见正式声明章节。",
            "evidence": _collect_evidence(blocks, _GENAI_TOOLS_RE, max_items=1),
            "extracted_ids": [],
            "triggered_by": tools,
        }
    return {
        "item_key": "ai_declaration",
        "category": "declarations",
        "auto_status": "missing",
        "summary_en": "No Declaration of Generative AI statement found (required by Cell Press / Elsevier policy).",
        "summary_zh": "未找到生成式 AI 使用声明（Cell Press / Elsevier 要求投稿必附）。",
        "evidence": [],
        "extracted_ids": [],
        "triggered_by": [],
    }


def _check_competing_interests(blocks: list[str], full_text: str) -> dict[str, Any]:
    has_heading = bool(_COI_HEADING_RE.search(full_text))
    has_none = bool(_COI_NONE_RE.search(full_text))
    if not has_heading and not has_none:
        return {
            "item_key": "competing_interests",
            "category": "declarations",
            "auto_status": "missing",
            "summary_en": "No Declaration of Interests / Competing Interests statement detected.",
            "summary_zh": "未检测到利益冲突声明（Declaration of Interests）。",
            "evidence": [],
            "extracted_ids": [],
            "triggered_by": [],
        }

    evidence = _collect_evidence(blocks, _COI_HEADING_RE) or _collect_evidence(blocks, _COI_NONE_RE)
    joined_ev = " ".join(evidence)
    if has_none and not _COI_PRESENT_RE.search(joined_ev):
        return {
            "item_key": "competing_interests",
            "category": "declarations",
            "auto_status": "pass",
            "summary_en": "Authors declare no competing financial or personal interests.",
            "summary_zh": "作者声明无利益冲突。",
            "evidence": evidence,
            "extracted_ids": [],
            "triggered_by": [],
        }
    return {
        "item_key": "competing_interests",
        "category": "declarations",
        "auto_status": "review",
        "summary_en": "Competing interests section found — verify disclosures (patents, equity, advisory roles).",
        "summary_zh": "已找到利益冲突声明，请人工核对专利、股权或顾问关系等披露是否完整。",
        "evidence": evidence,
        "extracted_ids": [],
        "triggered_by": _trigger_terms(joined_ev, _COI_PRESENT_RE),
    }


def _check_funding(blocks: list[str], full_text: str) -> dict[str, Any]:
    has_stmt = bool(_FUNDING_STMT_RE.search(full_text))
    ids = _extract_context_ids(blocks, _FUNDING_STMT_RE, _GRANT_ID_RE)
    if not has_stmt:
        return {
            "item_key": "funding",
            "category": "declarations",
            "auto_status": "missing",
            "summary_en": "No funding statement or grant acknowledgment detected.",
            "summary_zh": "未检测到基金资助声明。",
            "evidence": [],
            "extracted_ids": [],
            "triggered_by": [],
        }
    evidence = _collect_evidence(blocks, _FUNDING_STMT_RE)
    if ids or re.search(r"no specific grant|no external funding|no funding was received", full_text, re.IGNORECASE):
        return {
            "item_key": "funding",
            "category": "declarations",
            "auto_status": "pass",
            "summary_en": "Funding statement detected" + (f" with {len(ids)} grant reference(s)." if ids else " (explicit no-funding note)."),
            "summary_zh": "已检测到基金资助声明" + (f"（提取到 {len(ids)} 个项目编号）。" if ids else "（明确声明无资助）。"),
            "evidence": evidence,
            "extracted_ids": ids,
            "triggered_by": [],
        }
    return {
        "item_key": "funding",
        "category": "declarations",
        "auto_status": "review",
        "summary_en": "Funding text found, but no specific grant numbers were parsed — confirm completeness.",
        "summary_zh": "已检测到资助说明，但未提取到明确项目编号，请人工确认。",
        "evidence": evidence,
        "extracted_ids": [],
        "triggered_by": [],
    }


def _check_data_availability(blocks: list[str], full_text: str) -> dict[str, Any]:
    has_stmt = bool(_DATA_STMT_RE.search(full_text))
    repos = _dedupe([m.group(0) for m in _DATA_REPO_RE.finditer(full_text)], limit=6)
    req_only = bool(_DATA_REQUEST_ONLY_RE.search(full_text))
    if not has_stmt and not repos and not req_only:
        return {
            "item_key": "data_availability",
            "category": "declarations",
            "auto_status": "missing",
            "summary_en": "No Data Availability statement or public repository accession detected.",
            "summary_zh": "未检测到数据可用性声明或公共数据库编号。",
            "evidence": [],
            "extracted_ids": [],
            "triggered_by": [],
        }
    evidence = _collect_evidence(blocks, _DATA_STMT_RE) or _collect_evidence(blocks, _DATA_REPO_RE) or _collect_evidence(blocks, _DATA_REQUEST_ONLY_RE)
    if repos:
        return {
            "item_key": "data_availability",
            "category": "declarations",
            "auto_status": "pass",
            "summary_en": f"Public data repository or accession detected ({len(repos)} link/ID).",
            "summary_zh": f"已检测到公共数据仓库或登录号（共 {len(repos)} 项）。",
            "evidence": evidence,
            "extracted_ids": repos,
            "triggered_by": [],
        }
    if req_only:
        return {
            "item_key": "data_availability",
            "category": "declarations",
            "auto_status": "review",
            "summary_en": "States data is 'available upon reasonable request' without a public repository link.",
            "summary_zh": "声明数据“合理请求可获取”，但未提供公共仓库链接，建议复核。",
            "evidence": evidence,
            "extracted_ids": [],
            "triggered_by": ["upon request"],
        }
    return {
        "item_key": "data_availability",
        "category": "declarations",
        "auto_status": "review",
        "summary_en": "Data Availability section found, but no standard accession/repository URL was parsed.",
        "summary_zh": "已找到数据可用性章节，但未识别出标准仓库链接或登录号，请核对。",
        "evidence": evidence,
        "extracted_ids": [],
        "triggered_by": [],
    }


def _check_code_availability(blocks: list[str], full_text: str) -> dict[str, Any]:
    triggers = _trigger_terms(full_text, _CODE_TRIGGER_RE)
    has_stmt = bool(_CODE_STMT_RE.search(full_text))
    raw_repos = _dedupe([m.group(0) for m in _CODE_REPO_RE.finditer(full_text)], limit=6)
    # Zenodo hosts both datasets and code: only treat it as a code repo when code context is present.
    repos = [
        r for r in raw_repos
        if has_stmt or triggers or "zenodo.org" not in r.lower()
    ]

    if repos:
        return {
            "item_key": "code_availability",
            "category": "declarations",
            "auto_status": "pass",
            "summary_en": f"Public code repository URL detected ({len(repos)} link).",
            "summary_zh": f"已检测到开源代码仓库链接（共 {len(repos)} 项）。",
            "evidence": _collect_evidence(blocks, _CODE_STMT_RE) or _collect_evidence(blocks, _CODE_REPO_RE),
            "extracted_ids": repos,
            "triggered_by": triggers,
        }
    if has_stmt:
        return {
            "item_key": "code_availability",
            "category": "declarations",
            "auto_status": "review",
            "summary_en": "Code availability mentioned, but no public GitHub/GitLab/Zenodo URL was found.",
            "summary_zh": "提及代码可用性，但未提取到 GitHub/GitLab/Zenodo 等公开链接，请核对。",
            "evidence": _collect_evidence(blocks, _CODE_STMT_RE),
            "extracted_ids": [],
            "triggered_by": triggers,
        }
    if triggers:
        return {
            "item_key": "code_availability",
            "category": "declarations",
            "auto_status": "review",
            "summary_en": "Computational/ML keywords detected without an explicit Code Availability statement.",
            "summary_zh": "检测到计算/机器学习相关内容，建议确认是否需要补充代码可用性声明。",
            "evidence": _collect_evidence(blocks, _CODE_TRIGGER_RE, max_items=1),
            "extracted_ids": [],
            "triggered_by": triggers,
        }
    return {
        "item_key": "code_availability",
        "category": "declarations",
        "auto_status": "na",
        "summary_en": "No custom software, code, or ML workflow detected.",
        "summary_zh": "未检测到自定义代码、软件或机器学习流程。",
        "evidence": [],
        "extracted_ids": [],
        "triggered_by": [],
    }


def _check_author_contributions(blocks: list[str], full_text: str) -> dict[str, Any]:
    has_heading = bool(_CONTRIB_HEADING_RE.search(full_text))
    roles = _trigger_terms(full_text, _CREDIT_ROLES_RE)
    if has_heading or len(roles) >= 3:
        evidence = _collect_evidence(blocks, _CONTRIB_HEADING_RE) or _collect_evidence(blocks, _CREDIT_ROLES_RE)
        return {
            "item_key": "author_contributions",
            "category": "declarations",
            "auto_status": "pass",
            "summary_en": "Author contributions / CRediT roles statement detected." if roles else "Author contributions section detected (verify CRediT roles).",
            "summary_zh": "已检测到作者贡献声明（CRediT 角色）。" if roles else "已检测到作者贡献章节，建议核对是否包含完整 CRediT 角色。",
            "evidence": evidence,
            "extracted_ids": roles[:6],
            "triggered_by": [],
        }
    return {
        "item_key": "author_contributions",
        "category": "declarations",
        "auto_status": "missing",
        "summary_en": "No Author Contributions / CRediT statement detected.",
        "summary_zh": "未检测到作者贡献声明（Author Contributions / CRediT）。",
        "evidence": [],
        "extracted_ids": [],
        "triggered_by": [],
    }


# ---------------------------------------------------------------------------
# Public Entry Point
# ---------------------------------------------------------------------------

def compute_summary(items: list[dict[str, Any]]) -> dict[str, Any]:
    counts = {"pass": 0, "review": 0, "missing": 0, "na": 0}
    for it in items:
        eff = it.get("editor_status") or it.get("auto_status") or "review"
        if eff in counts:
            counts[eff] += 1
        else:
            counts["review"] += 1
    if counts["missing"] > 0:
        readiness = "action_required"
    elif counts["review"] > 0:
        readiness = "needs_review"
    else:
        readiness = "ready"
    return {
        "pass_count": counts["pass"],
        "review_count": counts["review"],
        "missing_count": counts["missing"],
        "na_count": counts["na"],
        "readiness": readiness,
    }


def analyze_manuscript_ethics(blocks: list[str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run all 10 deterministic compliance checks against extracted document blocks."""
    cleaned_blocks = [b.strip() for b in blocks if b and b.strip()]
    full_text = "\n\n".join(cleaned_blocks)
    word_count = len(full_text.split())

    human_item, human_triggered = _check_human_ethics(cleaned_blocks, full_text)
    items = [
        human_item,
        _check_informed_consent(cleaned_blocks, full_text, human_triggered),
        _check_clinical_trial(cleaned_blocks, full_text),
        _check_animal_ethics(cleaned_blocks, full_text),
        _check_ai_declaration(cleaned_blocks, full_text),
        _check_competing_interests(cleaned_blocks, full_text),
        _check_funding(cleaned_blocks, full_text),
        _check_data_availability(cleaned_blocks, full_text),
        _check_code_availability(cleaned_blocks, full_text),
        _check_author_contributions(cleaned_blocks, full_text),
    ]
    for idx, item in enumerate(items, start=1):
        item["position"] = idx
        item["editor_status"] = None
        item["editor_note"] = ""
        item["effective_status"] = item["auto_status"]

    summary = compute_summary(items)
    summary["word_count"] = word_count
    return items, summary
