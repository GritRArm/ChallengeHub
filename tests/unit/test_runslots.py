"""L-31: when cores are busy, waiting sandbox runs get them strictly by rank (final > live > quick > commit check
> audit / pre-label > repo check), first come first served within a rank; a run never shares a core."""
from __future__ import annotations

import threading
import time

import pytest

from hub.runslots import CoreAllocator


def _queue(alloc, order, kinds_cores, hold=0.05):
    """Start one thread per (name, kind, cores) in the given order while every core is busy; record who got cores."""
    threads = []
    for name, kind, cores in kinds_cores:
        def run(name=name, kind=kind, cores=cores):
            with alloc.take(cores, timeout=10, kind=kind):
                order.append(name)
                time.sleep(hold)
        t = threading.Thread(target=run)
        t.start()
        threads.append(t)
        for _ in range(200):                               # make the arrival order certain
            if len(alloc.waiting()) == len(threads):
                break
            time.sleep(0.005)
    return threads


def test_L31_final_gets_freed_cores_before_earlier_waiting_checks():
    alloc = CoreAllocator([1, 2])
    order: list[str] = []
    with alloc.take(2, kind="live"):                         # every core busy
        threads = _queue(alloc, order, [("preflight", "preflight", 2), ("commit", "commit", 2),
                                        ("quick", "quick", 2), ("final", "final", 2), ("live", "live", 2)])
        assert [p for p, _ in alloc.waiting()] == [0, 1, 2, 3, 5]
    for t in threads:
        t.join(5)
    assert order == ["final", "live", "quick", "commit", "preflight"]


def test_L31_same_rank_first_come_first_served():
    alloc = CoreAllocator([1, 2])
    order: list[str] = []
    with alloc.take(2, kind="live"):
        threads = _queue(alloc, order, [("a", "live", 2), ("b", "live", 2), ("c", "live", 2)])
    for t in threads:
        t.join(5)
    assert order == ["a", "b", "c"]


def test_L31_a_small_low_rank_run_does_not_jump_ahead_of_a_waiting_final():
    alloc = CoreAllocator([1, 2, 3, 4])
    got: list[str] = []
    big = alloc.take(3, kind="live")
    big.__enter__()                                         # 1 core free, the final needs 2
    holder: dict = {}

    def final():
        cm = alloc.take(2, timeout=10, kind="final")
        holder["cs"] = cm.__enter__()
        got.append("final")
        holder["cm"] = cm
    t_final = threading.Thread(target=final)
    t_final.start()
    while not alloc.waiting():
        time.sleep(0.005)

    def check():
        with alloc.take(1, timeout=0.3, kind="preflight"):
            got.append("preflight")
    with pytest.raises(TimeoutError):
        check()                                             # 1 core is free, but the final waits first
    assert got == [] and alloc.waiting() == [(0, alloc.waiting()[0][1])]
    big.__exit__(None, None, None)
    t_final.join(5)
    assert got == ["final"] and len(holder["cs"].split(",")) == 2
    holder["cm"].__exit__(None, None, None)
    assert alloc.waiting() == []


def test_L31_timed_out_waiter_leaves_the_queue_and_cores_never_shared():
    alloc = CoreAllocator([1, 2, 3, 4])
    with alloc.take(2, kind="live") as a, alloc.take(2, kind="live") as b:
        assert not set(a.split(",")) & set(b.split(","))
        with pytest.raises(TimeoutError):
            with alloc.take(2, timeout=0.05, kind="final"):
                pass
        assert alloc.waiting() == []
