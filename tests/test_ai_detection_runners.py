"""Runner layer tests with stub models: local vs remote parity, server contract, detector mappings."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.services.ai_detection import pipeline
from backend.services.ai_detection.detectors.neural import BinocularsDetector, EncoderDetector
from backend.services.ai_detection.detectors.base import DetectorContext
from backend.services.ai_detection.detectors.registry import build_runner
from backend.services.ai_detection.detectors.stylometry import StylometryDetector
from backend.services.ai_detection.runners.base import ModelRunner
from backend.services.ai_detection.runners.local import find_ai_label
from backend.services.ai_detection.runners.remote import RemoteRunner
from backend.services.ai_detection.runners.server import create_inference_app
from backend.services.ai_detection.settings import load_settings

FIXTURES = Path(__file__).parent / "fixtures" / "ai_detection"


class StubEncoder(ModelRunner):
    """Deterministic fake classifier: more 'delve'-style words -> higher P(AI)."""

    kind = "encoder"

    def info(self) -> dict[str, Any]:
        return {"kind": self.kind, "backend": "local", "model": "stub", "version": "stub-encoder-1"}

    def run(self, texts: list[str]) -> list[dict[str, float]]:
        out = []
        for t in texts:
            low = t.lower()
            hits = sum(low.count(w) for w in ("delve", "pivotal", "intricate", "underscore"))
            out.append({"p_ai": round(min(0.99, 0.05 + 0.15 * hits), 6)})
        return out


class StubBinoculars(ModelRunner):
    kind = "binoculars"

    def info(self) -> dict[str, Any]:
        return {"kind": self.kind, "backend": "local", "version": "stub-bino-1"}

    def run(self, texts: list[str]) -> list[dict[str, float]]:
        return [{"ppl": 2.0, "x_ppl": 2.5, "binoculars": round(0.7 + (len(t) % 7) / 20, 6)} for t in texts]


def _remote(kind: str, app_runners: dict[str, ModelRunner], api_key: str = "", client_key: str = "") -> RemoteRunner:
    client = TestClient(create_inference_app(app_runners, api_key=api_key))
    return RemoteRunner(kind, "http://inference", api_key=client_key, batch_size=2, post=client.post)


def test_local_and_remote_give_identical_outputs() -> None:
    texts = ["We delve into pivotal data.", "Plain human words.", "An intricate, pivotal result.", "x"]
    local = StubEncoder()
    remote = _remote("encoder", {"encoder": StubEncoder()})
    assert remote.run(texts) == local.run(texts)  # also exercises batching (batch_size=2)
    assert remote.version() == "stub-encoder-1"  # remote reports the server's model version

    bino_local, bino_remote = StubBinoculars(), _remote("binoculars", {"binoculars": StubBinoculars()})
    det_l = BinocularsDetector(bino_local, 0.9, 0.06).score(texts, DetectorContext("body"))
    det_r = BinocularsDetector(bino_remote, 0.9, 0.06).score(texts, DetectorContext("body"))
    assert [d.score for d in det_l] == [d.score for d in det_r]


def test_inference_server_contract_and_auth() -> None:
    app = create_inference_app({"encoder": StubEncoder()}, api_key="s3cret")
    client = TestClient(app)
    assert client.post("/v1/encoder", json={"texts": ["a"]}).status_code == 401
    ok = client.post("/v1/encoder", json={"texts": ["a"]}, headers={"Authorization": "Bearer s3cret"})
    assert ok.status_code == 200 and ok.json()["info"]["version"] == "stub-encoder-1"
    assert client.post("/v1/binoculars", json={"texts": ["a"]}, headers={"Authorization": "Bearer s3cret"}).status_code == 404
    assert client.post("/v1/encoder", json={"texts": ["x" * 30_000]}, headers={"Authorization": "Bearer s3cret"}).status_code == 413
    assert client.post("/v1/encoder", json={"texts": []}, headers={"Authorization": "Bearer s3cret"}).status_code == 422
    assert _remote("encoder", {"encoder": StubEncoder()}, api_key="k", client_key="k").run(["a"])


def test_remote_rejects_wrong_result_count() -> None:
    class Bad:
        def json(self) -> dict:
            return {"outputs": [{"p_ai": 0.1}]}

        def raise_for_status(self) -> None:
            return None

    runner = RemoteRunner("encoder", "http://x", post=lambda *a, **k: Bad())
    with pytest.raises(RuntimeError):
        runner.run(["a", "b"])


@pytest.mark.parametrize(
    ("labels", "expected"),
    [
        ({0: "Human", 1: "AI"}, 1),
        ({0: "Fake", 1: "Real"}, 0),
        ({0: "human", 1: "chatgpt"}, 1),
        ({0: "machine-generated", 1: "human-written"}, 0),
        ({0: "real", 1: "LABEL_1"}, 1),
    ],
)
def test_find_ai_label(labels: dict[int, str], expected: int) -> None:
    assert find_ai_label(labels) == expected


def test_find_ai_label_unknown_and_override() -> None:
    with pytest.raises(ValueError):
        find_ai_label({0: "LABEL_0", 1: "LABEL_1"})
    assert find_ai_label({0: "LABEL_0", 1: "LABEL_1"}, override="LABEL_0") == 0


def test_binoculars_mapping_direction_and_baseline_override() -> None:
    class Fixed(StubBinoculars):
        def run(self, texts: list[str]) -> list[dict[str, float]]:
            return [{"ppl": 1.0, "x_ppl": 1.0, "binoculars": r} for r in (0.75, 0.90, 1.05)]

    det = BinocularsDetector(Fixed(), center=0.90, scale=0.06)
    low, mid, high = (r.score for r in det.score(["a", "b", "c"], DetectorContext("body")))
    assert low > 0.9 and mid == pytest.approx(0.5) and high < 0.1  # lower ratio = more AI-like
    shifted = det.score(["a", "b", "c"], DetectorContext("body", baseline_stats={"center": 0.75, "scale": 0.06}))
    assert shifted[0].score == pytest.approx(0.5)


def test_registry_reports_misconfiguration_without_loading_models() -> None:
    base = load_settings()
    assert "URL" in build_runner("binoculars", replace(base, binoculars_backend="remote", binoculars_url=""))
    assert isinstance(build_runner("encoder", replace(base, encoder_backend="remote", encoder_url="http://h")), RemoteRunner)
    assert "unknown backend" in build_runner("encoder", replace(base, encoder_backend="gpu-cluster"))


def test_pipeline_fuses_neural_and_stylometry(monkeypatch: pytest.MonkeyPatch) -> None:
    detectors = [StylometryDetector(), EncoderDetector(StubEncoder()), BinocularsDetector(StubBinoculars(), 0.9, 0.06)]
    monkeypatch.setattr(pipeline, "get_detectors", lambda settings: detectors)
    out = pipeline.analyze_document(FIXTURES / "ai_style.txt", "text")
    intro = next(s for s in out.sections if s["section_type"] == "introduction")
    chunk = intro["chunks"][0]
    assert set(chunk["detector_scores"]) == {"stylometry", "encoder", "binoculars"}
    assert "binoculars.binoculars" in chunk["features"] and "encoder.p_ai" in chunk["features"]
    scores = [v for v in chunk["detector_scores"].values()]
    assert chunk["fused_score"] == pytest.approx(sum(scores) / 3, abs=1e-3)
    assert out.summary["detector_versions"] == {"stylometry": "stylometry-v1", "encoder": "stub-encoder-1",
                                                "binoculars": "stub-bino-1"}


def test_resolve_model_source_prefers_hand_placed_weights(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from backend.services.ai_detection.runners import local

    monkeypatch.setattr(local, "LOCAL_MODELS_DIR", tmp_path)
    assert local.resolve_model_source("Qwen/Qwen2.5-0.5B") == "Qwen/Qwen2.5-0.5B"  # nothing local: use the hub
    folder = tmp_path / "Qwen2.5-0.5B"
    folder.mkdir()
    (folder / "config.json").write_text("{}")
    assert local.resolve_model_source("Qwen/Qwen2.5-0.5B") == "Qwen/Qwen2.5-0.5B"  # config but no weights yet
    (folder / "model.safetensors").write_bytes(b"x")
    assert local.resolve_model_source("Qwen/Qwen2.5-0.5B") == str(folder)
    assert local.resolve_model_source(str(folder)) == str(folder)  # explicit path works too
