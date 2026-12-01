"""Slot arithmetic: L-02, L-08, L-15, L-24, L-25, L-26, L-27."""
from __future__ import annotations

from hub import clock
from hub.schedule import anchor_for, in_hours, latest_due_slot, max_possible_evals, next_slot, tz

T0 = clock.parse("2026-12-01T00:00:00Z").timestamp()
X = 15 * 60
UTC = tz("UTC")


def test_L02_first_slot_after_one_interval_and_no_backfill():
    assert latest_due_slot(T0, X, T0 + 60, None) is None
    assert latest_due_slot(T0, X, T0 + X, None) == T0 + X
    # server down for 2 hours: only the latest slot runs, never the missed ones
    assert latest_due_slot(T0, X, T0 + 2 * 3600 + 30, T0 + X) == T0 + 8 * X


def test_L26_clock_jump_forward_runs_at_most_one():
    last = T0 + X
    s = latest_due_slot(T0, X, T0 + 10 * 86400, last)
    assert s is not None and s > last
    assert latest_due_slot(T0, X, T0 + 10 * 86400, s) is None


def test_L27_clock_jump_backward_never_repeats_a_slot():
    last = T0 + 4 * X
    assert latest_due_slot(T0, X, T0 + 2 * X, last) is None


def test_L08_resume_moves_anchor_no_burst():
    resume = T0 + 3 * 3600 + 123
    a = anchor_for(T0, resume, None, None)
    assert a == resume
    assert latest_due_slot(a, X, resume + 10, T0 + X) is None
    assert latest_due_slot(a, X, resume + X, T0 + X) == resume + X


def test_L15_interval_change_reanchors_on_last_eval():
    last_eval = T0 + 5 * X
    a = anchor_for(T0, None, T0 + 5 * X + 100, last_eval)
    assert a == last_eval


def test_L24_eval_hours_weekdays_and_overnight():
    hours = {"enabled": True, "days": [0, 1, 2, 3, 4], "start": "08:00", "end": "18:00"}
    mon_9 = clock.parse("2026-11-30T09:00:00Z").timestamp()     # Monday
    sat_9 = clock.parse("2026-12-05T09:00:00Z").timestamp()     # Saturday
    assert in_hours(mon_9, hours, UTC) and not in_hours(sat_9, hours, UTC)
    night = {"enabled": True, "days": [0], "start": "22:00", "end": "06:00"}
    assert in_hours(clock.parse("2026-11-30T23:00:00Z").timestamp(), night, UTC)   # Mon 23:00
    assert in_hours(clock.parse("2026-12-01T05:00:00Z").timestamp(), night, UTC)   # Tue 05:00 belongs to Mon
    assert not in_hours(clock.parse("2026-12-01T23:00:00Z").timestamp(), night, UTC)


def test_L24_countdown_skips_to_next_allowed_slot():
    hours = {"enabled": True, "days": [0, 1, 2, 3, 4], "start": "08:00", "end": "18:00"}
    fri_1755 = clock.parse("2026-12-04T17:55:00Z").timestamp()
    anchor = clock.parse("2026-11-30T08:00:00Z").timestamp()
    nxt = next_slot(anchor, X, fri_1755, hours, UTC)
    assert clock.iso(nxt).startswith("2026-12-07T08:00")          # Monday morning


def test_L25_dst_safe_slots_are_utc():
    zone = tz("Europe/Berlin")                                      # DST ends 2026-10-25 03:00 → 02:00
    hours = {"enabled": True, "days": list(range(7)), "start": "02:00", "end": "03:00"}
    a = clock.parse("2026-10-25T00:00:00Z").timestamp()
    slots = [a + k * X for k in range(1, 12) if in_hours(a + k * X, hours, zone)]
    assert len(slots) == len(set(slots))                            # repeated local hour → distinct UTC slots


def test_L04_max_possible_evals():
    assert max_possible_evals(T0, T0 + 3600, X, {}, UTC) == 3
