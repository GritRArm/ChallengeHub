"""Eval slot arithmetic (pure functions, no DB) — L-02, L-08, L-15, L-24…L-27.

Slots are UTC instants `anchor + k·X` (k ≥ 1). The anchor is the start time, moved to the resume time after a
pause (L-08: no burst after resume) and to the last eval's start after an interval change (L-15).
Missed slots are never run later: when the hub wakes up late (server down, clock jump forward) it runs at
most one eval, for the latest due slot (L-02, L-26, D12). Eval hours are local wall-clock windows in the site
time zone with a weekday mask; overnight windows (22:00–06:00) work; DST is safe because slots are UTC
instants and the unique key is the UTC slot (L-25).
"""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MAX_LOOKAHEAD_SLOTS = 20_000


def tz(name: str) -> dt.tzinfo:
    try:
        return ZoneInfo(name or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return dt.timezone.utc


def _hm(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def in_hours(t: float, hours: dict, zone: dt.tzinfo) -> bool:
    """True if UTC epoch t falls inside the eval-hours window (or hours are disabled)."""
    if not hours or not hours.get("enabled"):
        return True
    local = dt.datetime.fromtimestamp(t, zone)
    minutes = local.hour * 60 + local.minute
    start, end = _hm(hours.get("start", "00:00")), _hm(hours.get("end", "23:59"))
    days = set(hours.get("days", range(7)))
    wd = local.weekday()
    if start == end:
        return wd in days
    if start < end:
        return wd in days and start <= minutes < end
    # overnight window: the part after midnight belongs to the previous day's window
    if minutes >= start:
        return wd in days
    if minutes < end:
        return (wd - 1) % 7 in days
    return False


def latest_due_slot(anchor: float, interval_s: float, now: float, after: float | None) -> float | None:
    """The latest slot `anchor + k·X` (k ≥ 1) with slot ≤ now and slot > `after` (last created slot)."""
    if now < anchor + interval_s:
        return None
    k = int((now - anchor) // interval_s)
    slot = anchor + k * interval_s
    if after is not None and slot <= after + 1e-6:
        return None
    return slot


def next_slot(anchor: float, interval_s: float, now: float, hours: dict, zone: dt.tzinfo,
              end: float | None = None) -> float | None:
    """The next allowed slot strictly after now (for the countdown, L-24). None if none before the end."""
    k = max(1, int((now - anchor) // interval_s) + 1)
    for i in range(MAX_LOOKAHEAD_SLOTS):
        s = anchor + (k + i) * interval_s
        if end is not None and s >= end:
            return None
        if s > now and in_hours(s, hours, zone):
            return s
    return None


def anchor_for(start_at: float, last_resume_at: float | None, last_interval_change_at: float | None,
               last_eval_started: float | None) -> float:
    """Where the slot grid starts now: start → resume time (L-08) → last eval start after an interval edit (L-15)."""
    a = start_at
    if last_resume_at and last_resume_at > a:
        a = last_resume_at
    if last_interval_change_at and last_interval_change_at > a and last_eval_started:
        a = max(a, last_eval_started)
    return a


def max_possible_evals(start: float, end: float, interval_s: float, hours: dict, zone: dt.tzinfo) -> int:
    """L-04: how many evals can still happen before the end (for the 'min evals unreachable' warning)."""
    n, k = 0, 1
    while True:
        s = start + k * interval_s
        if s >= end or k > MAX_LOOKAHEAD_SLOTS:
            return n
        if in_hours(s, hours, zone):
            n += 1
        k += 1
