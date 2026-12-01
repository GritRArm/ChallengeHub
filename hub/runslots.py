"""CPU core allocation for sandbox runs (R-30, L-31).

The eval cores (config `engine.eval_cores`, default: all but core 0) are split into fixed slots of
`cores` whole cores each. A run takes one slot for its whole duration, so two runs never share a core and
latency stays comparable.

When cores are busy, waiting runs get them in a strict order (L-31): the best-ranked waiter goes first, even if
a smaller, lower-ranked run would fit now — so a stream of student checks can never delay a final eval.
Same rank: first come, first served.
"""
from __future__ import annotations

import itertools
import os
import threading
from contextlib import contextmanager

# lower = sooner. "selftest" is the calibration run (never while an eval runs, but it must not wait behind checks).
PRIORITY = {"final": 0, "live": 1, "quick": 2, "selftest": 2, "commit": 3, "audit": 4, "prelabel": 4, "preflight": 5}


class CoreAllocator:
    def __init__(self, cores: list[int] | None = None):
        if not cores:
            n = os.cpu_count() or 2
            cores = list(range(1, n)) if n > 1 else [0]
        self.cores = sorted(set(cores))
        self._free = set(self.cores)
        self._cv = threading.Condition()
        self._waiting: list[tuple[int, int]] = []          # (priority, arrival) of runs waiting for cores
        self._seq = itertools.count()

    def capacity(self, per_run: int) -> int:
        return max(1, len(self.cores) // max(1, per_run))

    def waiting(self) -> list[tuple[int, int]]:
        with self._cv:
            return sorted(self._waiting)

    @contextmanager
    def take(self, per_run: int, timeout: float | None = None, kind: str = "live"):
        per_run = max(1, min(per_run, len(self.cores)))
        me = (PRIORITY.get(kind, 3), next(self._seq))
        with self._cv:
            self._waiting.append(me)
            ok = self._cv.wait_for(lambda: min(self._waiting) == me and len(self._free) >= per_run, timeout=timeout)
            self._waiting.remove(me)
            self._cv.notify_all()                         # the next-ranked waiter may fit now
            if not ok:
                raise TimeoutError("no free cores")
            # prefer adjacent cores (same physical package/cache) for steadier timing
            chosen = sorted(self._free)[:per_run]
            for c in chosen:
                self._free.discard(c)
        try:
            yield ",".join(str(c) for c in chosen)
        finally:
            with self._cv:
                self._free.update(chosen)
                self._cv.notify_all()


_alloc: CoreAllocator | None = None


def init(cores: list[int] | None) -> CoreAllocator:
    global _alloc
    _alloc = CoreAllocator(cores)
    return _alloc


def allocator() -> CoreAllocator:
    global _alloc
    if _alloc is None:
        _alloc = CoreAllocator(None)
    return _alloc
