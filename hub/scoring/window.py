"""Leaderboard window: official / provisional score per entrant and ranking (W-01 ... W-17).

Pure function of the points it is given, so the board can be recomputed from the DB at any time (W-17).
Times may be floats (epoch seconds) or datetimes (naive = UTC); `now` is passed in, never read here.
"""
from __future__ import annotations

import datetime as _dt
import math
from dataclasses import dataclass, field

from .compose import ScoringConfigError

ZERO_EPS = 1e-12
TIE_DECIMALS = 9      # scores closer than this are one score (float noise must not split a shared rank)


@dataclass(frozen=True)
class Point:
    """One finished eval of one entrant. `after` is the after-theta score. `grey=True` evals are skipped (W-04)."""

    key: object            # eval id / number, used as a stable tie-break and reported back
    t: object              # eval start time (float epoch or datetime)
    after: float | None
    grey: bool = False


@dataclass
class WindowResult:
    official: float | None       # None below the minimum ("-")
    provisional: float | None    # mean so far; equals official once the minimum is reached
    counted: int                 # counted (non-grey) evals inside the window, before dropping zeros
    used: int                    # evals the mean is over
    dropped_zeros: int
    keys: list = field(default_factory=list)          # keys of the evals the mean is over
    dropped_keys: list = field(default_factory=list)


def _ts(t) -> float:
    if isinstance(t, _dt.datetime):
        if t.tzinfo is None:
            t = t.replace(tzinfo=_dt.timezone.utc)
        return t.timestamp()
    return float(t)


def _is_zero(x: float) -> bool:
    return abs(x) <= ZERO_EPS


def check_window_settings(k: int, min_evals: int) -> None:
    """W-02: a minimum above K could never be reached, so saving is blocked."""
    if min_evals > k:
        raise ScoringConfigError("window_min_gt_k")


def compute(points, *, k: int, min_evals: int, drop_zeros: int = 2, warmup_zeros: int = 0,
            mode: str = "last_k", hours: float | None = None, now=None) -> WindowResult:
    """Window mean for one entrant.

    mode "last_k": the last K counted evals (grey skipped, so the window reaches further back, W-04).
    mode "hours":  counted evals that started within `hours` of `now` (W-06); K is not used.
    Zero handling (W-03): leading zeros (up to `warmup_zeros`) are dropped first, then up to `drop_zeros`
    more zeros, oldest first; in total never more than count - min_evals, so the minimum always survives.
    """
    pts = [p for p in points if not p.grey and p.after is not None and math.isfinite(p.after)]
    pts.sort(key=lambda p: (_ts(p.t), str(p.key)))
    if mode == "hours":
        if hours is None or now is None:
            raise ScoringConfigError("window_hours_needs_now")
        cutoff = _ts(now) - float(hours) * 3600.0
        pts = [p for p in pts if _ts(p.t) >= cutoff]
    elif mode == "last_k":
        check_window_settings(k, min_evals)
        pts = pts[-k:] if k > 0 else []
    else:
        raise ScoringConfigError("window_mode")

    n = len(pts)
    budget = max(0, n - max(1, min_evals))
    dropped: set[int] = set()
    lead = 0
    while lead < n and lead < warmup_zeros and len(dropped) < budget and _is_zero(pts[lead].after):
        dropped.add(lead)
        lead += 1
    extra = 0
    for i, p in enumerate(pts):
        if extra >= drop_zeros or len(dropped) >= budget:
            break
        if i not in dropped and _is_zero(p.after):
            dropped.add(i)
            extra += 1
    kept = [p for i, p in enumerate(pts) if i not in dropped]
    mean = math.fsum(p.after for p in kept) / len(kept) if kept else None
    return WindowResult(
        official=mean if (n >= min_evals and kept) else None,
        provisional=mean,
        counted=n, used=len(kept), dropped_zeros=len(dropped),
        keys=[p.key for p in kept],
        dropped_keys=[p.key for i, p in enumerate(pts) if i in dropped],
    )


@dataclass(frozen=True)
class RankRow:
    key: object
    official: float | None
    first_seen: object = None     # smaller = earlier; None sorts last
    provisional: float | None = None


@dataclass(frozen=True)
class Ranked:
    key: object
    rank: int | None      # None: unranked ("-")
    position: int         # display order, 0-based: ranked first, then unranked


def _tie_value(x: float) -> float:
    return round(x, TIE_DECIMALS)


def rank(rows) -> list[Ranked]:
    """W-07: shared ranks (1, 1, 3) on the full-precision official score; display order by first-seen.

    Rows without an official score are unranked, listed after the ranked ones by provisional score.
    """
    def fs(r):
        return (r.first_seen is None, r.first_seen if r.first_seen is not None else 0)

    ranked = sorted((r for r in rows if r.official is not None),
                    key=lambda r: (-_tie_value(r.official), fs(r), str(r.key)))
    unranked = sorted((r for r in rows if r.official is None),
                      key=lambda r: (r.provisional is None, -(r.provisional or 0.0), fs(r), str(r.key)))
    out: list[Ranked] = []
    prev = None
    rk = 0
    for i, r in enumerate(ranked):
        v = _tie_value(r.official)
        if v != prev:
            rk = i + 1
            prev = v
        out.append(Ranked(r.key, rk, i))
    for j, r in enumerate(unranked):
        out.append(Ranked(r.key, None, len(ranked) + j))
    return out
