"""Model integration tests: real weights, real inference. Opt-in:

    AI_RUN_MODEL_TESTS=1 pytest -m models

They check that each neural detector loads under the laptop profile, points the right way on the two samples, and
gives the same scores in-process and through the inference server.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.services.ai_detection.detectors.base import DetectorContext
from backend.services.ai_detection.detectors.neural import BinocularsDetector, EncoderDetector
from backend.services.ai_detection.detectors.registry import build_runner
from backend.services.ai_detection.runners.remote import RemoteRunner
from backend.services.ai_detection.runners.server import create_inference_app
from backend.services.ai_detection.settings import load_settings

pytestmark = pytest.mark.models
FIXTURES = Path(__file__).parent / "fixtures" / "ai_detection"


def _intro(name: str) -> str:
    text = (FIXTURES / name).read_text(encoding="utf-8")
    start = text.index("ntroduction") + len("ntroduction")
    end = min(i for i in (text.find("Methods", start), text.find("2. Materials", start)) if i > 0)
    return text[start:end].strip()


@pytest.fixture(scope="module")
def settings():
    return replace(load_settings(), profile="laptop", device="cpu", encoder_backend="local", binoculars_backend="local")


@pytest.fixture(scope="module")
def encoder_runner(settings):
    runner = build_runner("encoder", settings)
    assert not isinstance(runner, str), runner
    return runner


@pytest.fixture(scope="module")
def binoculars_runner(settings):
    runner = build_runner("binoculars", settings)
    assert not isinstance(runner, str), runner
    return runner


def test_encoder_scores_ai_sample_higher(encoder_runner) -> None:
    det = EncoderDetector(encoder_runner)
    human, ai = det.score([_intro("human_style.txt"), _intro("ai_style.txt")], DetectorContext("introduction"))
    assert 0.0 <= human.score <= 1.0 and 0.0 <= ai.score <= 1.0
    assert ai.score > human.score


def test_binoculars_ratio_lower_for_ai_sample(binoculars_runner, settings) -> None:
    det = BinocularsDetector(binoculars_runner, settings.binoculars_center, settings.binoculars_scale)
    human, ai = det.score([_intro("human_style.txt"), _intro("ai_style.txt")], DetectorContext("introduction"))
    assert ai.features["binoculars"] < human.features["binoculars"]
    assert ai.score > human.score


def test_local_and_remote_match_with_real_models(encoder_runner, binoculars_runner) -> None:
    texts = [_intro("human_style.txt"), _intro("ai_style.txt")]
    client = TestClient(create_inference_app({"encoder": encoder_runner, "binoculars": binoculars_runner}, api_key=""))
    for kind, local in (("encoder", encoder_runner), ("binoculars", binoculars_runner)):
        remote = RemoteRunner(kind, "http://inference", post=client.post)
        for a, b in zip(local.run(texts), remote.run(texts)):
            for key in a:
                assert a[key] == pytest.approx(b[key], abs=1e-4)
