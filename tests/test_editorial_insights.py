"""Tests for Citation Spikes Paper Age filter and Topic Author Finder API + cache."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api.deps import get_db_path
from backend.db.database import get_connection, init_db
from backend.main import create_app


def _seed_spikes_db(db_path: Path) -> None:
    init_db(db_path)
    with get_connection(db_path) as conn:
        jid = conn.execute(
            "INSERT INTO journals (name, short_code, display_order, is_flagship, launch_year) "
            "VALUES ('The Innovation', 'XINN', 1, 1, 2020)"
        ).lastrowid
        conn.execute(
            """
            INSERT INTO weekly_citation_meta (
                id, period_start, period_14d_start, period_end, citing_works_scanned,
                cited_papers_count, total_cites_7d, cited_papers_14d_count, total_cites_14d
            ) VALUES (1, '2026-12-12', '2026-12-05', '2026-12-18', 100, 4, 20, 4, 40)
            """
        )
        papers = [
            # (idx, issue_date, is_planned, doi, cites_14d, total_cites)
            (1, "2021-08-01", 0, "10.1016/j.xinn.2021.1", 100, 16000),  # old mega-paper
            (2, "2025-06-01", 0, "10.1016/j.xinn.2025.2", 15, 200),     # within 24m (18m old)
            (3, "2026-03-01", 0, "10.1016/j.xinn.2026.3", 8, 50),       # within 12m (9m old)
            (4, "2026-10-01", 0, "10.1016/j.xinn.2026.4", 4, 12),       # within 6m (2.5m old)
            (5, "2026-12-28", 1, "10.1016/j.xinn.2026.5", 9, 9),        # planned (excluded for age filters)
        ]
        for idx, idate, planned, doi, c14, ctot in papers:
            conn.execute(
                """
                INSERT INTO publications (
                    journal_id, journal_name, journal_code, sheet_row, volume, issue,
                    issue_date, issue_year, issue_month, is_planned,
                    title_raw, title, category, macro_category, doi, doi_url, wechat_status
                ) VALUES (?, 'The Innovation', 'XINN', ?, 7, 1, ?, ?, ?, ?, ?, ?, 'Article', 'Original Research', ?, ?, 'promoted')
                """,
                (jid, idx, idate, int(idate[:4]), int(idate[5:7]), planned, f"Paper {idx}", f"Paper {idx}", doi, f"https://doi.org/{doi}"),
            )
            conn.execute(
                "INSERT INTO publication_citations (doi, cited_by_count, matched, authors_json) VALUES (?, ?, 1, ?)",
                (
                    doi,
                    ctot,
                    json.dumps(
                        [{"id": "https://openalex.org/A111", "name": "Alice Chen", "position": "last", "is_corresponding": True}]
                    )
                    if idx == 2
                    else "[]",
                ),
            )
            conn.execute(
                """
                INSERT INTO weekly_paper_citations (
                    doi, openalex_id, cites_7d, period_start, period_end, cites_14d, period_14d_start
                ) VALUES (?, ?, ?, '2026-12-12', '2026-12-18', ?, '2026-12-05')
                """,
                (doi, f"https://openalex.org/W{idx}", c14 // 2, c14),
            )


def test_citation_spikes_pub_age_filter(tmp_path: Path) -> None:
    db_path = tmp_path / "spikes_age.db"
    _seed_spikes_db(db_path)

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    with TestClient(app) as client:
        r_all = client.get("/api/citations/spikes", params={"window": "14d", "pub_age": "all"})
        assert r_all.status_code == 200
        assert r_all.json()["total"] == 5

        r_24m = client.get("/api/citations/spikes", params={"window": "14d", "pub_age": "24m"})
        assert r_24m.status_code == 200
        dois_24m = {it["doi"] for it in r_24m.json()["items"]}
        assert dois_24m == {"10.1016/j.xinn.2025.2", "10.1016/j.xinn.2026.3", "10.1016/j.xinn.2026.4"}

        r_12m = client.get("/api/citations/spikes", params={"window": "14d", "pub_age": "12m"})
        assert r_12m.status_code == 200
        dois_12m = {it["doi"] for it in r_12m.json()["items"]}
        assert dois_12m == {"10.1016/j.xinn.2026.3", "10.1016/j.xinn.2026.4"}

        # Standard top-bar Published month range filter
        r_range = client.get("/api/citations/spikes", params={"window": "14d", "month_from": "2025-06", "month_to": "2026-06"})
        assert r_range.status_code == 200
        dois_range = {it["doi"] for it in r_range.json()["items"]}
        assert dois_range == {"10.1016/j.xinn.2025.2", "10.1016/j.xinn.2026.3"}

        r_6m = client.get("/api/citations/spikes", params={"window": "14d", "pub_age": "6m"})
        assert r_6m.status_code == 200
        dois_6m = {it["doi"] for it in r_6m.json()["items"]}
        assert dois_6m == {"10.1016/j.xinn.2026.4"}


def test_topic_authors_extraction_cache_and_innovation_match(tmp_path: Path) -> None:
    db_path = tmp_path / "authors.db"
    _seed_spikes_db(db_path)

    fake_works = {
        "results": [
            {
                "id": "https://openalex.org/W1",
                "doi": "https://doi.org/10.1038/s41586-026-0001",
                "title": "Breakthrough Ferroptosis Paper",
                "publication_year": 2026,
                "cited_by_count": 120,
                "primary_location": {"source": {"display_name": "Nature"}},
                "authorships": [
                    {
                        "author": {"id": "https://openalex.org/A111", "display_name": "Alice Chen"},
                        "author_position": "last",
                        "is_corresponding": True,
                        "institutions": [{"display_name": "Tsinghua University"}],
                        "countries": ["CN"],
                    },
                    {
                        "author": {"id": "https://openalex.org/A222", "display_name": "Bob Smith"},
                        "author_position": "middle",
                        "is_corresponding": True,
                        "institutions": [{"display_name": "MIT"}],
                        "countries": ["US"],
                    },
                    {
                        "author": {"id": "https://openalex.org/A333", "display_name": "Junior Student"},
                        "author_position": "middle",
                        "is_corresponding": False,
                        "institutions": [{"display_name": "MIT"}],
                        "countries": ["US"],
                    },
                ],
            }
        ]
    }
    fake_authors = {
        "results": [
            {
                "id": "https://openalex.org/A111",
                "display_name": "Alice Chen",
                "orcid": "https://orcid.org/0000-0001-0001-0001",
                "works_count": 85,
                "cited_by_count": 9400,
                "summary_stats": {"h_index": 42},
                "last_known_institutions": [],
            },
            {
                "id": "https://openalex.org/A222",
                "display_name": "Bob Smith",
                "orcid": None,
                "works_count": 60,
                "cited_by_count": 5200,
                "summary_stats": {"h_index": 31},
                "last_known_institutions": [],
            },
        ]
    }

    calls: list[str] = []

    def fake_oa_get(url: str, params: dict, **kwargs):
        calls.append(url)
        if url.endswith("/works"):
            return fake_works
        return fake_authors

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    with patch("backend.services.cns.authors._oa_get", side_effect=fake_oa_get):
        with TestClient(app) as client:
            r1 = client.get(
                "/api/cns/topic-authors",
                params={"topic_id": "https://openalex.org/T10099", "scope": "cns", "topic_name": "Ferroptosis"},
            )
            assert r1.status_code == 200
            body1 = r1.json()
            assert body1["cached"] is False
            assert len(calls) == 2
            assert body1["summary"] == {"total_authors": 2, "new_targets": 1, "past_innovation_authors": 1}

            by_id = {a["author_id"]: a for a in body1["authors"]}
            # Junior non-corresponding middle author excluded
            assert "https://openalex.org/A333" not in by_id
            assert by_id["https://openalex.org/A111"]["is_new_target"] is False
            assert by_id["https://openalex.org/A111"]["innovation_papers"] == 1
            assert by_id["https://openalex.org/A111"]["innovation_journals"] == ["XINN"]
            assert by_id["https://openalex.org/A111"]["h_index"] == 42
            assert by_id["https://openalex.org/A222"]["is_new_target"] is True

            # Second call hits 7-day SQLite cache (no extra OpenAlex requests)
            r2 = client.get(
                "/api/cns/topic-authors",
                params={"topic_id": "T10099", "scope": "cns"},
            )
            assert r2.status_code == 200
            assert r2.json()["cached"] is True
            assert len(calls) == 2

            # refresh=true bypasses cache
            r3 = client.get(
                "/api/cns/topic-authors",
                params={"topic_id": "T10099", "scope": "cns", "refresh": "true"},
            )
            assert r3.status_code == 200
            assert r3.json()["cached"] is False
            assert len(calls) == 4
