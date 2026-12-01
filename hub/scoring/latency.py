"""Latency gate: percentile, classification and the per-(entrant, content hash) streak (T-01 ... T-13).

Latency is a gate only, never part of the score (M-16). Three failures in a row exclude the model until it
has new content.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

EXCLUDE_AT = 3


def percentile(ms: list, q: float = 0.95, warmup: int = 3) -> float | None:
    """T-04: sorted[ceil(q*n)-1] after dropping the first `warmup` measurements; n < 1 -> None."""
    vals = [float(x) for x in ms[max(0, warmup):] if x is not None and math.isfinite(x)]
    n = len(vals)
    if n < 1:
        return None
    k = min(n, max(1, math.ceil(round(q * n, 9))))     # round() guards 0.95*20 = 19.000000000000004
    return sorted(vals)[k - 1]


def classify(p95: float | None, limit: float | None, borderline: float = 1.1) -> str:
    """'pass' (p95 <= limit, T-03), 'borderline' (<= 1.1 x limit: re-time, T-05), 'fail', or 'not_measured'."""
    if limit is None:
        return "pass"
    if p95 is None:
        return "not_measured"
    if p95 <= limit:
        return "pass"
    if p95 <= limit * borderline:
        return "borderline"
    return "fail"


def best_of(timings: list) -> float | None:
    """T-05: after a re-time keep the lower value; None entries (no time left) are ignored."""
    vals = [t for t in timings if t is not None]
    return min(vals) if vals else None


# observations -------------------------------------------------------------------------------------------
PASS = "pass"
FAIL = "fail"                      # latency fail after the borderline re-time
NOT_MEASURED = "not_measured"      # host busy / no time left / n < 1 (T-05, T-06, R-31)
GREY = "grey"                      # server fault, not the model's doing (T-06)
OWN_FAIL_CRASH = "own_fail_crash"  # RED crash / bad output / init error / OOM (T-07)
OWN_FAIL_HANG = "own_fail_hang"    # RED hang or too slow, also counts as a latency fail (T-07, R-09, R-10)
NEW_CONTENT = "new_content"        # a commit with a different content hash (T-01)
PREFLIGHT = "preflight"            # preflight / quick checks are shown, never counted (T-08)
PAUSE = "pause"                    # T-09
LIMIT_CHANGED = "limit_changed"    # T-10: affects future evals only
MACHINE_MOVED = "machine_moved"    # T-11
TEACHER_CLEAR = "teacher_clear"    # T-12

_ALIASES = {"crash": OWN_FAIL_CRASH, "bad_output": OWN_FAIL_CRASH, "hang": OWN_FAIL_HANG,
            "too_slow": OWN_FAIL_HANG, "timeout": OWN_FAIL_HANG, "own_fail": OWN_FAIL_CRASH}
_NEUTRAL = {NOT_MEASURED, GREY, PREFLIGHT, PAUSE, LIMIT_CHANGED}


@dataclass(frozen=True)
class StreakState:
    content_hash: str | None = None
    streak: int = 0            # 0..3; 3 = settled exclusion
    recheck: bool = False      # T-11: a settled exclusion that should be re-checked on the new machine

    @property
    def excluded(self) -> bool:
        """T-13: an excluded commit is not run in live evals."""
        return self.streak >= EXCLUDE_AT


def update_streak(state: StreakState, observation: str, content_hash: str | None = None) -> StreakState:
    """Pure transition. If `content_hash` is given and differs from the state's, the state restarts at 0 first
    (T-01: new content starts clean, same content keeps its streak so re-committing cannot launder it)."""
    obs = _ALIASES.get(observation, observation)
    if content_hash is not None and content_hash != state.content_hash:
        state = StreakState(content_hash=content_hash)
    if obs == NEW_CONTENT:
        return StreakState(content_hash=content_hash if content_hash is not None else state.content_hash)
    if obs in _NEUTRAL:
        return state
    if obs == PASS:
        return state if state.excluded else replace(state, streak=0)     # T-02
    if obs in (FAIL, OWN_FAIL_HANG):
        return replace(state, streak=min(EXCLUDE_AT, state.streak + 1))  # T-07: hangs and too-slow +1
    if obs == OWN_FAIL_CRASH:
        return state if state.excluded else replace(state, streak=0)     # T-07: crash resets a building streak
    if obs == MACHINE_MOVED:
        if state.excluded:
            return replace(state, recheck=True)                          # T-11: settled stays, prompt a recheck
        return replace(state, streak=0)                                  # building streaks -> 0
    if obs == TEACHER_CLEAR:
        return replace(state, streak=0, recheck=False)                   # T-12
    raise ValueError(f"unknown streak observation: {observation!r}")
