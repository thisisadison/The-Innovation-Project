"""Shared test setup.

Unit tests must stay fast and model-free, so the AI detection engine runs with the stylometry detector only unless
a test builds its own settings, and citation lookups are off (tests use recorded responses). Real-model tests are marked ``models`` and run only with AI_RUN_MODEL_TESTS=1.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("AI_DETECTORS", "stylometry")
os.environ.setdefault("AI_TYPE_MODEL", "off")  # the written-or-polished model is loaded only by its own tests
os.environ.setdefault("AI_CITATION_LOOKUPS", "0")  # unit tests never touch the network


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "models: loads real ML models (set AI_RUN_MODEL_TESTS=1 to run)")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if os.getenv("AI_RUN_MODEL_TESTS") == "1":
        return
    skip = pytest.mark.skip(reason="set AI_RUN_MODEL_TESTS=1 to run tests that load real models")
    for item in items:
        if "models" in item.keywords:
            item.add_marker(skip)
