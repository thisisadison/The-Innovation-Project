"""Fitted fusion: logistic regression over detector features, producing a calibrated P(AI) per chunk.

The same class fits offline (``scripts/ai_detection/fit_calibration.py``) and scores in the pipeline. A fitted model is
stored inside a baseline (``aid_baselines.stats_json["fusion"]``) together with the detector versions it was fitted
on; the pipeline only uses it when the running detectors match, otherwise it falls back to the provisional weighted
mean and says so. NumPy only (already installed with torch); fitting uses Newton/IRLS with L2 regularisation.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any

# Inputs come from the pipeline's per-chunk features ("<detector>.<feature>").
TRANSFORMS = {
    "encoder.p_ai": "logit",
    "binoculars.binoculars": "identity",
    "stylometry.sent_len_cv": "identity",
    "stylometry.sent_len_mean": "identity",
    "stylometry.mattr": "identity",
    "stylometry.mtld": "log",
    "stylometry.marker_rate": "log1p",
}


def _transform(kind: str, x: float) -> float:
    if kind == "logit":
        p = min(max(float(x), 1e-4), 1 - 1e-4)
        return math.log(p / (1 - p))
    if kind == "log":
        return math.log(max(float(x), 1e-6))
    if kind == "log1p":
        return math.log1p(max(float(x), 0.0))
    return float(x)


def feature_vector(raw: dict[str, Any], names: list[str]) -> list[float] | None:
    out = []
    for n in names:
        v = raw.get(n)
        if v is None:
            return None
        out.append(_transform(TRANSFORMS.get(n, "identity"), v))
    return out


@dataclass
class FusionModel:
    features: list[str]
    means: list[float]
    sds: list[float]
    coef: list[float]
    intercept: float
    detectors: dict[str, str] = field(default_factory=dict)  # detector name -> version the model was fitted on
    version: str = ""

    def predict(self, raw: dict[str, Any]) -> float | None:
        x = feature_vector(raw, self.features)
        if x is None:
            return None
        z = self.intercept + sum(c * (v - m) / s for c, v, m, s in zip(self.coef, x, self.means, self.sds))
        return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))

    def compatible(self, running: dict[str, str]) -> tuple[bool, str]:
        fitted_input, running_input = self.detectors.get("input", "input-v1"), running.get("input", "input-v1")
        if fitted_input != running_input:
            return False, f"fusion fitted on scoring {fitted_input}, running {running_input}"
        for name, version in self.detectors.items():
            if name == "input":
                continue
            if running.get(name) != version:
                return False, f"fusion fitted on {name}={version}, running {running.get(name) or 'none'}"
        return True, "ok"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "FusionModel":
        return cls(**{k: d[k] for k in cls.__dataclass_fields__ if k in d})


def fit(rows: list[dict[str, Any]], labels: list[int], names: list[str], *, l2: float = 1.0,
        balance: bool = True, iters: int = 50) -> FusionModel:
    """Fit on rows of raw features. Classes are re-weighted to equal total weight when ``balance``."""
    import numpy as np

    X = np.array([feature_vector(r, names) for r in rows], dtype=float)
    y = np.array(labels, dtype=float)
    means, sds = X.mean(axis=0), X.std(axis=0)
    sds[sds == 0] = 1.0
    Z = np.hstack([np.ones((len(X), 1)), (X - means) / sds])
    w = np.ones(len(y))
    if balance:
        pos = y.sum()
        neg = len(y) - pos
        w = np.where(y == 1, len(y) / (2 * pos), len(y) / (2 * neg))
    beta = np.zeros(Z.shape[1])
    reg = np.eye(Z.shape[1]) * l2
    reg[0, 0] = 0.0  # don't shrink the intercept
    for _ in range(iters):
        p = 1 / (1 + np.exp(-np.clip(Z @ beta, -30, 30)))
        grad = Z.T @ (w * (p - y)) + reg @ beta
        H = (Z * (w * p * (1 - p))[:, None]).T @ Z + reg
        step = np.linalg.solve(H, grad)
        beta -= step
        if np.abs(step).max() < 1e-8:
            break
    return FusionModel(features=list(names), means=means.tolist(), sds=sds.tolist(), coef=beta[1:].tolist(),
                       intercept=float(beta[0]))
