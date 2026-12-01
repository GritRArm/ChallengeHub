"""CPU core allocation for sandbox runs (R-30, L-31).

The eval cores (config `engine.eval_cores`, default: all but core 0) are split into fixed slots of
`cores` whole cores each. A run takes one slot for its whole duration, so two runs never share a core and
latency stays comparable. Priority order is decided by the job lanes (final > live > quick > preflight).
"""
from __future__ import annotations

import os
import threading
from contextlib import contextmanager


class CoreAllocator:
    def __init__(self, cores: list[int] | None = None):
        if not cores:
            n = os.cpu_count() or 2
            cores = list(range(1, n)) if n > 1 else [0]
        self.cores = sorted(set(cores))
        self._free = set(self.cores)
        self._cv = threading.Condition()

    def capacity(self, per_run: int) -> int:
        return max(1, len(self.cores) // max(1, per_run))

    @contextmanager
    def take(self, per_run: int, timeout: float | None = None):
        per_run = max(1, min(per_run, len(self.cores)))
        with self._cv:
            ok = self._cv.wait_for(lambda: len(self._free) >= per_run, timeout=timeout)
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
