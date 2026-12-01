"""Combine pillars into the leaderboard score.

raw   = sum(w_i * pillar_i)                      (weights sum to 1, M-09)
after = beta * max(max(raw - theta, 0), floor)   (M-07, M-08)
"""
from __future__ import annotations

import math

WEIGHT_TOL = 1e-9


class ScoringConfigError(ValueError):
    """`.code` is a text key (static/texts/en.json -> errors.<code>), never shown raw."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


def check_weights(weights: dict) -> None:
    if not weights or any((not math.isfinite(w)) or w < 0 for w in weights.values()):
        raise ScoringConfigError("weights_invalid")
    if abs(math.fsum(weights.values()) - 1.0) > WEIGHT_TOL:
        raise ScoringConfigError("weights_sum")


def raw_score(pillars: dict, weights: dict) -> float:
    check_weights(weights)
    missing = [k for k, w in weights.items() if w > 0 and k not in pillars]
    if missing:
        raise ScoringConfigError("pillar_missing", ",".join(sorted(missing)))
    return math.fsum(w * float(pillars[k]) for k, w in weights.items() if w > 0)


def after_theta(raw: float, theta: float, beta: float, floor: float) -> float:
    return beta * max(max(raw - theta, 0.0), floor)


def score(pillars: dict, weights: dict, theta: float, beta: float, floor: float) -> tuple[float, float]:
    """Return (raw, after). Full float64 precision; rounding is for display only (M-13)."""
    raw = raw_score(pillars, weights)
    return raw, after_theta(raw, theta, beta, floor)


def empty_model_pillars() -> dict:
    """What a model that predicts nothing scores: no false positives, nothing found (M-06)."""
    return {"fp": 100.0, "map50": 0.0, "map50_95": 0.0, "precision": 0.0, "recall": 0.0, "f1": 0.0}


def empty_model_raw(weights: dict) -> float:
    """M-06: raw score of the built-in empty model, i.e. w_FP * 100. theta below this is blocked."""
    check_weights(weights)
    return math.fsum(w * empty_model_pillars().get(k, 0.0) for k, w in weights.items())


def check_theta(theta: float, weights: dict) -> None:
    """Reject a theta the empty model would already beat (it would then score above 0 by doing nothing)."""
    if theta < empty_model_raw(weights) - 1e-12:
        raise ScoringConfigError("theta_below_empty_model")
