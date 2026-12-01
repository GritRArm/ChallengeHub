"""One place for time, so every rule that depends on time can be tested with a fake clock.

Logic code must call `now()` / `ts()` / `monotonic()` from here, never `time.time()` or `datetime.now()`.
All stored times are UTC ISO-8601 strings ("2026-12-03T05:45:00.000000Z") or float epochs, never local time.
"""
from __future__ import annotations

import datetime as _dt
import threading
import time as _time

UTC = _dt.timezone.utc


class RealClock:
    def ts(self) -> float:
        return _time.time()

    def monotonic(self) -> float:
        return _time.monotonic()


class FakeClock:
    """Manually driven clock for tests. `advance()` moves both wall and monotonic time;
    `jump()` moves only wall time (simulates a clock jump, L-26/L-27)."""

    def __init__(self, start: float | str = "2026-12-01T00:00:00Z"):
        self._lock = threading.Lock()
        self._ts = parse(start).timestamp() if isinstance(start, str) else float(start)
        self._mono = 1000.0

    def ts(self) -> float:
        with self._lock:
            return self._ts

    def monotonic(self) -> float:
        with self._lock:
            return self._mono

    def advance(self, seconds: float) -> None:
        with self._lock:
            self._ts += seconds
            self._mono += seconds

    def jump(self, seconds: float) -> None:
        with self._lock:
            self._ts += seconds

    def set(self, when: str | float) -> None:
        with self._lock:
            self._ts = parse(when).timestamp() if isinstance(when, str) else float(when)


_clock: RealClock | FakeClock = RealClock()


def use(clock: RealClock | FakeClock) -> None:
    global _clock
    _clock = clock


def reset() -> None:
    use(RealClock())


def ts() -> float:
    return _clock.ts()


def monotonic() -> float:
    return _clock.monotonic()


def now() -> _dt.datetime:
    return _dt.datetime.fromtimestamp(_clock.ts(), UTC)


def iso(t: float | _dt.datetime | None = None) -> str:
    """UTC ISO string with a Z suffix and microseconds (sorts correctly as text)."""
    if t is None:
        t = now()
    if isinstance(t, (int, float)):
        t = _dt.datetime.fromtimestamp(t, UTC)
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def parse(s: str) -> _dt.datetime:
    """Parse an ISO string (Z or offset). Naive strings are treated as UTC."""
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    d = _dt.datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def to_ts(s: str | None) -> float | None:
    return None if s is None else parse(s).timestamp()
