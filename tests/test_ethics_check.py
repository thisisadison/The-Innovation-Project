"""Tests for local Manuscript Ethics & Declarations Pre-Check."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.deps import get_db_path
from backend.db.database import get_connection, init_db
from backend.main import create_app
from backend.services.ethics.analyzer import analyze_manuscript_ethics
from backend.services.ethics.extractor import extract_docx

COMPLETE_BIOMED = [
    "Randomized Trial of Biomarker-Guided Therapy in Lung Cancer Patients",
    "Methods: In this randomized controlled trial, 120 patients were enrolled between 2024 and 2025. "
    "All experiments involving C57BL/6 mice followed ARRIVE guidelines and were approved by the Institutional Animal Care and Use Committee (IACUC Protocol No. IACUC-2024-088). "
    "Our machine learning pipeline was built in PyTorch.",
    "Ethics approval and consent to participate: The study protocol was approved by the Institutional Review Board of Peking Union Medical College Hospital (IRB No. 2024-K-0412). "
    "Written informed consent was obtained from all participants. The clinical trial was registered at ClinicalTrials.gov (NCT05841234).",
    "Declaration of generative AI and AI-assisted technologies in the writing process: During the preparation of this work the authors used ChatGPT solely to improve language clarity and reviewed all content.",
    "Declaration of competing interests: The authors declare that they have no known competing financial interests or personal relationships.",
    "Funding: This work was supported by the National Natural Science Foundation of China (NSFC No. 82371234).",
    "Data availability: RNA-seq datasets are deposited in NCBI GEO under accession GSE245678 and Zenodo (https://zenodo.org/records/12345678).",
    "Code availability: Source code is publicly available at https://github.com/example-lab/biomarker-ai.",
    "Author contributions: Conceptualization, A.L.; Methodology, B.W.; Writing – original draft, A.L.; Supervision, C.Z.",
]

INCOMPLETE_BIOMED = [
    "Hospital Cohort Analysis Using Deep Learning",
    "Methods: We retrospectively analyzed serum samples from 85 hospitalized patients and trained a neural network using Python and ChatGPT for drafting.",
    "Data availability: Data are available from the corresponding author upon reasonable request.",
]

PHYSICS_PAPER = [
    "Topological Edge States in Photonic Crystals",
    "Introduction: We design a silicon-nitride metasurface exhibiting broadband topological waveguides under room-temperature laser excitation.",
    "Declaration of generative AI and AI-assisted technologies: No generative AI tools were used.",
    "Declaration of competing interests: The authors declare no competing financial interests.",
    "Funding: This work received no specific grant from any funding agency.",
    "Data availability: All simulation datasets are hosted at https://zenodo.org/records/99887766.",
    "Author contributions: Conceptualization, X.Y.; Investigation, Z.Q.; Supervision, M.N.",
]


def _make_docx_bytes(paragraphs: list[str]) -> bytes:
    body_xml = "".join(
        f"<w:p><w:r><w:t>{p.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')}</w:t></w:r></w:p>"
        for p in paragraphs
    )
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body_xml}</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", doc_xml)
    return buf.getvalue()


def _by_key(items: list[dict]) -> dict[str, dict]:
    return {it["item_key"]: it for it in items}


def test_complete_biomedical_manuscript_passes_and_extracts_ids():
    items, summary = analyze_manuscript_ethics(COMPLETE_BIOMED)
    by_k = _by_key(items)

    assert len(items) == 10
    assert by_k["human_ethics"]["auto_status"] == "pass"
    assert any("2024-K-0412" in x for x in by_k["human_ethics"]["extracted_ids"])
    assert by_k["informed_consent"]["auto_status"] == "pass"
    assert by_k["clinical_trial"]["auto_status"] == "pass"
    assert "NCT05841234" in by_k["clinical_trial"]["extracted_ids"]
    assert by_k["animal_ethics"]["auto_status"] == "pass"
    assert by_k["ai_declaration"]["auto_status"] == "pass"
    assert by_k["competing_interests"]["auto_status"] == "pass"
    assert by_k["funding"]["auto_status"] == "pass"
    assert any("82371234" in x for x in by_k["funding"]["extracted_ids"])
    assert by_k["data_availability"]["auto_status"] == "pass"
    assert any("GSE245678" in x for x in by_k["data_availability"]["extracted_ids"])
    assert by_k["code_availability"]["auto_status"] == "pass"
    assert any("github.com/example-lab/biomarker-ai" in x for x in by_k["code_availability"]["extracted_ids"])
    assert by_k["author_contributions"]["auto_status"] == "pass"
    assert summary["missing_count"] == 0
    assert summary["readiness"] == "ready"


def test_incomplete_biomedical_flags_missing_and_upon_request():
    items, summary = analyze_manuscript_ethics(INCOMPLETE_BIOMED)
    by_k = _by_key(items)

    assert by_k["human_ethics"]["auto_status"] == "missing"
    assert by_k["informed_consent"]["auto_status"] == "missing"
    assert by_k["ai_declaration"]["auto_status"] == "missing"
    assert "ChatGPT" in by_k["ai_declaration"]["triggered_by"]
    assert by_k["data_availability"]["auto_status"] == "review"
    assert by_k["code_availability"]["auto_status"] == "review"
    assert summary["readiness"] == "action_required"


def test_physics_paper_marks_human_animal_trial_na():
    items, summary = analyze_manuscript_ethics(PHYSICS_PAPER)
    by_k = _by_key(items)

    assert by_k["human_ethics"]["auto_status"] == "na"
    assert by_k["informed_consent"]["auto_status"] == "na"
    assert by_k["clinical_trial"]["auto_status"] == "na"
    assert by_k["animal_ethics"]["auto_status"] == "na"
    assert by_k["code_availability"]["auto_status"] == "na"
    assert by_k["ai_declaration"]["auto_status"] == "pass"
    assert by_k["funding"]["auto_status"] == "pass"
    assert summary["readiness"] == "ready"


def test_docx_extraction_and_api_crud_plus_ai_reuse(tmp_path: Path):
    db_path = tmp_path / "test.db"
    init_db(db_path)

    docx_file = tmp_path / "manuscript.docx"
    docx_file.write_bytes(_make_docx_bytes(PHYSICS_PAPER))
    doc = extract_docx(docx_file)
    assert len(doc.blocks) == len(PHYSICS_PAPER)

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    client = TestClient(app)

    # 1. Upload .docx
    resp = client.post(
        "/api/ethics/checks",
        files={"file": ("manuscript.docx", docx_file.read_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert resp.status_code == 201
    created = resp.json()
    cid = created["id"]
    assert created["readiness"] == "ready"
    assert len(created["items"]) == 10

    # 2. Override an item to missing and verify readiness recomputes
    patch = client.patch(
        f"/api/ethics/checks/{cid}/items/funding",
        json={"editor_status": "missing", "editor_note": "Add grant ID"},
    )
    assert patch.status_code == 200
    updated = patch.json()
    assert updated["readiness"] == "action_required"
    assert updated["missing_count"] == 1
    funding_item = _by_key(updated["items"])["funding"]
    assert funding_item["effective_status"] == "missing"
    assert funding_item["editor_note"] == "Add grant ID"

    # 3. Seed an AI Detection record with stored sections and reuse it
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO aid_analyses (status, source_type, filename, sha256, title, word_count)
            VALUES ('done', 'pdf', 'sample.pdf', 'abc123', 'Sample AI Reuse Study', 150)
            """
        )
        aid_id = int(cur.lastrowid)
        conn.execute(
            """
            INSERT INTO aid_sections (analysis_id, position, section_type, heading, text, word_count)
            VALUES (?, 1, 'methods', 'Methods', ?, 50)
            """,
            (aid_id, "\n\n".join(INCOMPLETE_BIOMED)),
        )
        conn.commit()

    src_resp = client.get("/api/ethics/sources/ai-detection")
    assert src_resp.status_code == 200
    assert any(s["id"] == aid_id for s in src_resp.json()["items"])

    reuse_resp = client.post(f"/api/ethics/checks/from-ai-detection/{aid_id}")
    assert reuse_resp.status_code == 201
    reused = reuse_resp.json()
    assert reused["origin_kind"] == "ai_detection"
    assert reused["origin_ai_id"] == aid_id
    assert reused["readiness"] == "action_required"

    # 4. List & delete
    listed = client.get("/api/ethics/checks").json()
    assert listed["total"] == 2
    assert client.delete(f"/api/ethics/checks/{cid}").status_code == 204
    assert client.get(f"/api/ethics/checks/{cid}").status_code == 404
