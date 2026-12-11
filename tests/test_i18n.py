"""Unit and API tests for pluggable deterministic NMT translation and SQLite caching."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api.deps import get_db_path
from backend.config import Settings
from backend.db.database import get_connection, init_db
from backend.main import create_app
from backend.services.i18n.translator import (
    _is_valid_translation,
    _protect_terms,
    _restore_terms,
    resolve_active_provider,
    translate_batch,
)


def test_provider_resolution_priority() -> None:
    assert resolve_active_provider(Settings(translate_provider="auto", azure_translator_key=None, deepl_api_key=None)) == "mymemory"
    assert resolve_active_provider(Settings(translate_provider="auto", azure_translator_key="az-key", deepl_api_key="dl-key")) == "azure"
    assert resolve_active_provider(Settings(translate_provider="auto", azure_translator_key=None, deepl_api_key="dl-key:fx")) == "deepl"
    assert resolve_active_provider(Settings(translate_provider="disabled", azure_translator_key="az-key")) == "disabled"


def test_protected_terms_and_error_validation() -> None:
    src = "DeepSeek-R1 and AlphaFold 3 published in The Innovation"
    masked, repls = _protect_terms(src)
    assert "DeepSeek-R1" not in masked
    assert "AlphaFold 3" not in masked
    assert "The Innovation" not in masked
    assert _restore_terms(masked, repls) == src

    assert _is_valid_translation("Single-cell RNA sequencing", "单细胞RNA测序") is True
    assert _is_valid_translation("Single-cell RNA sequencing", "MYMEMORY WARNING: YOU USED ALL AVAILABLE FREE TRANSLATIONS") is False
    assert _is_valid_translation("Hello", "<html>502 Bad Gateway</html>") is False


def test_sqlite_cache_glossary_and_overrides(tmp_path: Path) -> None:
    db_path = tmp_path / "i18n_test.db"
    init_db(db_path)

    cfg = Settings(translate_provider="azure", azure_translator_key="fake-key")
    mock_calls: list[list[str]] = []

    def fake_azure(texts, src, dst, _cfg):
        mock_calls.append(list(texts))
        return {t: f"译:{t}" for t in texts}

    with patch("backend.services.i18n.translator._translate_via_azure", side_effect=fake_azure):
        with get_connection(db_path) as conn:
            # First call: 1 glossary term, 1 dynamic term, 1 already-Chinese term, 1 DOI
            res1 = translate_batch(
                conn,
                ["Computer Science", "Quantum error correction", "单细胞测序", "10.1038/s41586-025-00001-1"],
                settings=cfg,
            )
            assert res1["provider"] == "azure"
            assert res1["glossary_hits"] == 1
            assert res1["api_translated"] == 1
            assert res1["cache_hits"] == 0
            assert res1["translations"]["Computer Science"] == "计算机科学"
            assert res1["translations"]["Quantum error correction"] == "译:Quantum error correction"
            assert res1["translations"]["单细胞测序"] == "单细胞测序"
            assert res1["translations"]["10.1038/s41586-025-00001-1"] == "10.1038/s41586-025-00001-1"
            assert mock_calls == [["Quantum error correction"]]

            # Second call: 100% SQLite cache hit, zero external API calls!
            res2 = translate_batch(conn, ["Quantum error correction"], settings=cfg)
            assert res2["cache_hits"] == 1
            assert res2["api_translated"] == 0
            assert res2["translations"]["Quantum error correction"] == "译:Quantum error correction"
            assert len(mock_calls) == 1

    # Verify REST API endpoints & pinned editorial override
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    client = TestClient(app)

    st = client.get("/api/i18n/status")
    assert st.status_code == 200
    assert st.json()["cache"]["cached_count"] == 1

    ov = client.put(
        "/api/i18n/override",
        json={
            "source_text": "Quantum error correction",
            "translated_text": "量子纠错",
            "source_lang": "en",
            "target_lang": "zh",
        },
    )
    assert ov.status_code == 200

    tr = client.post(
        "/api/i18n/translate",
        json={"texts": ["Quantum error correction", "Materials Science"], "source_lang": "en", "target_lang": "zh"},
    )
    assert tr.status_code == 200
    body = tr.json()
    assert body["translations"]["Quantum error correction"] == "量子纠错"
    assert body["translations"]["Materials Science"] == "材料科学"
    assert body["cache_hits"] == 1
    assert body["api_translated"] == 0


def test_mymemory_circuit_breaker_aborts_fast_on_network_failure() -> None:
    """When MyMemory is blocked/unreachable, fail fast after 2 consecutive errors rather than hanging."""
    import requests as req_lib
    from backend.services.i18n.translator import _translate_via_mymemory

    calls = 0

    def fake_get(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        raise req_lib.ConnectionError("Blocked network")

    with patch("backend.services.i18n.translator.requests.get", side_effect=fake_get):
        out = _translate_via_mymemory(
            [f"Uncached research term {i}" for i in range(20)],
            "en",
            "zh",
            Settings(),
        )
    assert out == {}
    assert calls <= 5
