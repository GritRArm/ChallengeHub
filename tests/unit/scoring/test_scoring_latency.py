"""latency.py: percentile, classify, streak state machine (T-01 .. T-13)."""
import pytest

from hub.scoring import latency as L
from hub.scoring.latency import StreakState, update_streak


# ---- T-04 percentile -------------------------------------------------------------------------------------
def test_T04_percentile_definition_after_warmup():
    ms = [999.0, 999.0, 999.0] + list(range(1, 21))          # 3 warm-up + 20 measured
    assert L.percentile(ms) == 19                             # ceil(0.95*20)=19 -> 19th smallest
    assert L.percentile(ms, q=1.0) == 20
    assert L.percentile(ms, q=0.5) == 10


@pytest.mark.parametrize("n,expected_rank", [(1, 1), (2, 2), (10, 10), (20, 19), (21, 20), (40, 38), (100, 95)])
def test_T04_percentile_rank_matches_ceil(n, expected_rank):
    assert L.percentile(list(range(1, n + 1)), warmup=0) == expected_rank


def test_T04_float_noise_does_not_shift_rank():
    # 0.07 * 100 == 7.000000000000001 in binary floating point; a naive ceil would pick rank 8
    assert 0.07 * 100 > 7
    assert L.percentile(list(range(1, 101)), q=0.07, warmup=0) == 7


def test_T04_percentile_not_measured_when_fewer_than_one_after_warmup():
    assert L.percentile([], warmup=3) is None
    assert L.percentile([5, 5, 5], warmup=3) is None
    assert L.percentile([5, 5, 5, 7], warmup=3) == 7


def test_T04_percentile_is_order_insensitive_after_warmup_and_ignores_none():
    assert L.percentile([1, 1, 1, 9, 3, None, 5, 7], warmup=3) == 9


# ---- T-03 / T-05 classify -----------------------------------------------------------------------------------
def test_T03_p95_equal_to_limit_passes():
    assert L.classify(100.0, 100.0) == "pass"
    assert L.classify(99.9, 100.0) == "pass"


def test_T05_borderline_band_is_up_to_1_1x():
    assert L.classify(100.1, 100.0) == "borderline"
    assert L.classify(110.0, 100.0) == "borderline"
    assert L.classify(110.1, 100.0) == "fail"


def test_T05_not_measured_and_no_limit():
    assert L.classify(None, 100.0) == "not_measured"
    assert L.classify(500.0, None) == "pass"


def test_T05_retime_keeps_lower_value():
    assert L.best_of([104.0, 98.0]) == 98.0
    assert L.best_of([104.0, None]) == 104.0
    assert L.best_of([None]) is None


# ---- streak table ------------------------------------------------------------------------------------------
S = StreakState


def run(state, *obs):
    for o in obs:
        state = update_streak(state, o)
    return state


@pytest.mark.parametrize("start,obs,expected", [
    # T-02 a pass clears a building streak, a settled 3 stays
    (S(streak=2), "pass", 0),
    (S(streak=1), "pass", 0),
    (S(streak=3), "pass", 3),
    # latency fails count +1, capped at 3
    (S(streak=0), "fail", 1), (S(streak=1), "fail", 2), (S(streak=2), "fail", 3), (S(streak=3), "fail", 3),
    # T-07 hangs and too-slow count +1
    (S(streak=1), "own_fail_hang", 2), (S(streak=2), "too_slow", 3), (S(streak=0), "hang", 1),
    # T-07 crash / bad output reset a building streak, never a settled one
    (S(streak=2), "own_fail_crash", 0), (S(streak=1), "bad_output", 0), (S(streak=0), "crash", 0),
    (S(streak=3), "own_fail_crash", 3),
    # T-06 grey and not measured neither count nor reset
    (S(streak=2), "grey", 2), (S(streak=2), "not_measured", 2), (S(streak=0), "grey", 0),
    # T-08 preflight / quick checks are never counted
    (S(streak=2), "preflight", 2),
    # T-09 pause carries on, T-10 a limit change affects future evals only
    (S(streak=2), "pause", 2), (S(streak=2), "limit_changed", 2),
    # T-11 machine moved: building -> 0
    (S(streak=2), "machine_moved", 0), (S(streak=1), "machine_moved", 0),
    # T-12 teacher clears an exclusion
    (S(streak=3), "teacher_clear", 0), (S(streak=2), "teacher_clear", 0),
])
def test_T_streak_transitions(start, obs, expected):
    assert update_streak(start, obs).streak == expected


def test_T01_new_content_starts_at_zero_same_content_keeps_streak():
    s = run(S(content_hash="aaa"), "fail", "fail")
    assert s.streak == 2
    assert update_streak(s, "new_content", content_hash="bbb") == S(content_hash="bbb", streak=0)
    # same files committed again: streak is kept (no laundering)
    assert update_streak(s, "pass", content_hash="aaa").streak == 0         # a real pass still clears it
    assert update_streak(s, "fail", content_hash="aaa").streak == 3
    # an observation on different content restarts first
    assert update_streak(s, "fail", content_hash="bbb").streak == 1


def test_T01_settled_exclusion_stays_until_new_content_even_when_recommitted():
    s = run(S(content_hash="aaa"), "fail", "fail", "fail")
    assert s.excluded
    again = update_streak(s, "pass", content_hash="aaa")
    assert again.excluded and again.streak == 3
    fresh = update_streak(s, "new_content", content_hash="ccc")
    assert not fresh.excluded and fresh.streak == 0


def test_T11_machine_moved_keeps_settled_exclusion_with_recheck_flag():
    s = update_streak(S(content_hash="a", streak=3), "machine_moved")
    assert s.streak == 3 and s.recheck is True and s.excluded
    assert update_streak(s, "teacher_clear").recheck is False


def test_T13_excluded_property():
    assert not S(streak=2).excluded and S(streak=3).excluded


def test_T07_sequences_fail_fail_crash_fail():
    assert run(S(), "fail", "fail", "own_fail_crash", "fail").streak == 1
    assert run(S(), "fail", "fail", "grey", "fail").streak == 3             # grey neither counts nor resets
    assert run(S(), "fail", "pass", "fail", "fail").streak == 2


def test_T06_three_in_a_row_with_not_measured_between():
    assert run(S(), "fail", "not_measured", "fail", "not_measured", "fail").excluded


def test_unknown_observation_is_an_error():
    with pytest.raises(ValueError):
        update_streak(S(), "bogus")
