"""Model runners: *where* a model runs, separated from *how* its output becomes a detector score.

Every runner takes a list of texts and returns one dict of raw numbers per text:
  * kind "encoder":    {"p_ai": float}
  * kind "binoculars": {"ppl": float, "x_ppl": float, "binoculars": float}

``LocalRunner`` subclasses run in-process (torch on CPU or GPU). ``RemoteRunner`` sends the same request to an
inference endpoint (see ``runners/server.py``), so moving a model to a cloud GPU is a config change only.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

KINDS = ("encoder", "binoculars")


class ModelRunner(ABC):
    kind: str = ""

    @abstractmethod
    def info(self) -> dict[str, Any]:
        """Model ids, backend and version string (must not load the model)."""

    @abstractmethod
    def run(self, texts: list[str]) -> list[dict[str, float]]:
        ...

    def version(self) -> str:
        i = self.info()
        return str(i.get("version") or i.get("model") or self.kind)
