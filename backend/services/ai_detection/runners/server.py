"""Inference endpoint: exposes local runners over HTTP with the ``RemoteRunner`` contract.

Run it on whatever machine has the compute (a cloud GPU box, or the laptop itself):
    python scripts/ai_detection/inference_server.py --port 8100
then point the dashboard at it:  AI_BINOCULARS_BACKEND=remote  AI_BINOCULARS_URL=http://host:8100
"""

from __future__ import annotations

import hmac
import os

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from backend.services.ai_detection.runners.base import ModelRunner

MAX_TEXTS = 64
MAX_CHARS = 20_000


class InferenceRequest(BaseModel):
    texts: list[str] = Field(..., min_length=1, max_length=MAX_TEXTS)


def create_inference_app(runners: dict[str, ModelRunner], api_key: str | None = None) -> FastAPI:
    api_key = api_key if api_key is not None else os.getenv("AI_INFERENCE_API_KEY", "")
    app = FastAPI(title="AI detection inference", version="1")

    def _auth(authorization: str | None) -> None:
        if api_key and not hmac.compare_digest(authorization or "", f"Bearer {api_key}"):
            raise HTTPException(401, "invalid or missing API key")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "runners": {k: r.info() for k, r in runners.items()}}

    @app.post("/v1/{kind}")
    def infer(kind: str, body: InferenceRequest, authorization: str | None = Header(default=None)) -> dict:
        _auth(authorization)
        runner = runners.get(kind)
        if runner is None:
            raise HTTPException(404, f"no runner for '{kind}' (available: {', '.join(runners)})")
        if any(len(t) > MAX_CHARS for t in body.texts):
            raise HTTPException(413, f"each text must be at most {MAX_CHARS} characters")
        return {"outputs": runner.run(body.texts), "info": runner.info()}

    return app
