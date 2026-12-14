"""Serve the AI detection models over HTTP (the box with the compute runs this).

    python scripts/ai_detection/inference_server.py --port 8100 [--kinds encoder,binoculars]

The dashboard then uses it with:
    AI_ENCODER_BACKEND=remote     AI_ENCODER_URL=http://<host>:8100
    AI_BINOCULARS_BACKEND=remote  AI_BINOCULARS_URL=http://<host>:8100
Set AI_INFERENCE_API_KEY on both sides to require a bearer token. Model choice follows AI_PROFILE / AI_* settings.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import uvicorn  # noqa: E402

from backend.services.ai_detection.detectors.registry import build_runner  # noqa: E402
from backend.services.ai_detection.runners.server import create_inference_app  # noqa: E402
from backend.services.ai_detection.settings import load_settings  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default="127.0.0.1", help="Use 0.0.0.0 to accept connections from other machines")
    parser.add_argument("--port", type=int, default=8100)
    parser.add_argument("--kinds", default="encoder,binoculars")
    args = parser.parse_args()

    settings = replace(load_settings(), encoder_backend="local", binoculars_backend="local")
    runners = {}
    for kind in (k.strip() for k in args.kinds.split(",") if k.strip()):
        runner = build_runner(kind, settings)
        if isinstance(runner, str):
            sys.exit(f"cannot serve {kind}: {runner}")
        runners[kind] = runner
        print(f"serving {kind}: {runner.info()}")
    uvicorn.run(create_inference_app(runners), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
