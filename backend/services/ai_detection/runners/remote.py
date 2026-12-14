"""Runner that calls an inference endpoint (``runners/server.py`` or any service with the same contract).

Contract:  POST {base_url}/v1/{kind}  {"texts": [...]}  ->  {"outputs": [{...}, ...], "info": {...}}
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from backend.services.ai_detection.runners.base import ModelRunner


class RemoteRunner(ModelRunner):
    def __init__(
        self,
        kind: str,
        base_url: str,
        *,
        api_key: str = "",
        timeout: float = 120.0,
        batch_size: int = 16,
        post: Callable[..., Any] | None = None,
    ) -> None:
        self.kind = kind
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.batch_size = max(1, batch_size)
        self._post = post
        self._remote_info: dict[str, Any] | None = None

    def info(self) -> dict[str, Any]:
        info = {"kind": self.kind, "backend": "remote", "url": self.base_url}
        if self._remote_info:
            info.update({f"remote_{k}": v for k, v in self._remote_info.items()})
            info["version"] = self._remote_info.get("version")
        else:
            info["version"] = f"remote:{self.base_url}"
        return info

    def _send(self, texts: list[str]) -> dict[str, Any]:
        url = f"{self.base_url}/v1/{self.kind}"
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        if self._post is not None:
            resp = self._post(url, json={"texts": texts}, headers=headers)
        else:
            import requests

            resp = requests.post(url, json={"texts": texts}, headers=headers, timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()

    def run(self, texts: list[str]) -> list[dict[str, float]]:
        out: list[dict[str, float]] = []
        for i in range(0, len(texts), self.batch_size):
            batch = texts[i: i + self.batch_size]
            body = self._send(batch)
            outputs = body.get("outputs") or []
            if len(outputs) != len(batch):
                raise RuntimeError(f"remote {self.kind} returned {len(outputs)} results for {len(batch)} texts")
            self._remote_info = body.get("info") or self._remote_info
            out.extend(outputs)
        return out
