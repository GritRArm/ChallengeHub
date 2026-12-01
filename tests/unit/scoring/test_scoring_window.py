"""window.py: W-01 .. W-17."""
import datetime as dt

import pytest

from hub.scoring import window as W
from hub.scoring.compose import ScoringConfigError
from hub.scoring.window import Point, RankRow


def pts(values, start=0.0, step=900.0, grey=()):
    return [Point(i, start + i * step, v, grey=(i in grey)) for i, v in enumerate(values)]


def comp(values, **kw):
    kw.setdefault("k", 30)
    kw.setdefault("min_evals", 30)
    kw.setdefault("drop_zeros", 2)
    kw.setdefault("warmup_zeros", 0)
    grey = kw.pop("grey", ())
    return W.compute(pts(values, grey=grey), **kw)


def test_W01_fewer_than_min_gives_provisional_only():
    r = comp([10.0, 20.0, 30.0])
    assert r.official is None and r.provisional == pytest.approx(20.0) and r.counted == 3


def test_W01_no_evals():
    r = comp([])
    assert r.official is None and r.provisional is None and r.counted == 0


def test_W01_exactly_min_gives_official():
    r = comp([10.0] * 30)
    assert r.official == pytest.approx(10.0) == r.provisional


def test_W02_min_greater_than_k_is_blocked():
    with pytest.raises(ScoringConfigError) as e:
        comp([1.0], k=10, min_evals=11)
    assert e.value.code == "window_min_gt_k"
    W.check_window_settings(10, 10)


def test_last_k_window_takes_the_most_recent():
    r = comp(list(range(1, 41)), k=30, min_evals=30)
    assert r.counted == 30 and r.official == pytest.approx(sum(range(11, 41)) / 30)


def test_W03_drop_zeros_never_below_min():
    # 32 evals, 5 zeros, Z=2, min 30: budget = 2 -> two zeros dropped
    vals = [0.0, 0.0, 0.0, 0.0, 0.0] + [50.0] * 27
    r = comp(vals, k=40, min_evals=30)
    assert r.dropped_zeros == 2 and r.used == 30
    assert r.official == pytest.approx(50 * 27 / 30)


def test_W03_drop_limited_by_count_minus_min():
    vals = [0.0, 0.0] + [50.0] * 29                     # 31 evals, budget 1
    r = comp(vals, k=40, min_evals=30)
    assert r.dropped_zeros == 1 and r.used == 30
    assert r.official == pytest.approx(50 * 29 / 30)


def test_W03_exactly_min_drops_nothing():
    vals = [0.0, 0.0] + [50.0] * 28
    r = comp(vals, k=30, min_evals=30)
    assert r.dropped_zeros == 0 and r.official == pytest.approx(50 * 28 / 30)


def test_W03_below_min_drops_nothing_and_zeros_stay_in_provisional():
    r = comp([0.0, 0.0, 60.0], min_evals=30)
    assert r.dropped_zeros == 0 and r.provisional == pytest.approx(20.0)


def test_W03_up_to_z_drops_oldest_zeros_first():
    r = comp([0.0, 30.0, 0.0, 30.0, 0.0] + [30.0] * 30, k=40, min_evals=30, drop_zeros=2)
    assert r.dropped_keys == [0, 2]


def test_W03_warmup_zeros_leading_only():
    vals = [0.0, 0.0, 0.0, 40.0, 0.0] + [40.0] * 30
    r = comp(vals, k=40, min_evals=30, drop_zeros=1, warmup_zeros=2)
    assert r.dropped_keys == [0, 1, 2]         # 2 leading (warm-up) + 1 more zero
    r = comp([40.0, 0.0] + [40.0] * 33, k=40, min_evals=30, drop_zeros=0, warmup_zeros=2)
    assert r.dropped_zeros == 0                 # the zero is not leading and Z = 0


def test_W04_grey_evals_are_skipped_and_window_reaches_further_back():
    vals = list(range(1, 36))
    r = comp(vals, k=30, min_evals=30, grey={34, 33, 32})
    assert r.counted == 30
    assert r.keys[-1] == 31 and r.keys[0] == 2
    # not counted toward the minimum
    r = comp([10.0] * 30, min_evals=30, grey={0})
    assert r.counted == 29 and r.official is None


def test_W04_missing_after_value_is_not_counted():
    r = W.compute([Point(0, 0.0, None), Point(1, 1.0, 10.0)], k=5, min_evals=1)
    assert r.counted == 1 and r.official == 10.0


def test_W05_window_spans_commits_no_reset():
    # compute() has no notion of commits: all points count
    r = comp([10.0] * 15 + [30.0] * 15)
    assert r.official == pytest.approx(20.0)


def test_W06_hours_mode_counts_evals_started_within_d_hours():
    now = 10 * 3600.0
    points = [Point(i, i * 900.0, float(i)) for i in range(40)]            # one every 15 min
    r = W.compute(points, k=30, min_evals=4, drop_zeros=0, warmup_zeros=0, mode="hours", hours=2, now=now)
    # started within [8h, 10h] -> index 32..39 (t=28800..35100)
    assert r.counted == 8 and r.keys[0] == 32
    assert r.official == pytest.approx(sum(range(32, 40)) / 8)


def test_W06_hours_mode_below_min_official_none_and_boundary_included():
    now = 3600.0
    points = [Point(0, 0.0, 10.0), Point(1, 1800.0, 20.0)]
    r = W.compute(points, k=30, min_evals=3, drop_zeros=0, warmup_zeros=0, mode="hours", hours=1, now=now)
    assert r.counted == 2 and r.official is None and r.provisional == pytest.approx(15.0)


def test_W06_hours_mode_accepts_datetimes():
    now = dt.datetime(2026, 12, 3, 12, 0, tzinfo=dt.timezone.utc)
    pp = [Point(1, now - dt.timedelta(hours=3), 10.0), Point(2, now - dt.timedelta(hours=1), 30.0)]
    r = W.compute(pp, k=30, min_evals=1, drop_zeros=0, warmup_zeros=0, mode="hours", hours=2, now=now)
    assert r.counted == 1 and r.official == 30.0


def test_W06_hours_mode_needs_now_and_hours():
    with pytest.raises(ScoringConfigError):
        W.compute([], k=3, min_evals=1, drop_zeros=0, warmup_zeros=0, mode="hours", hours=2, now=None)


def test_W10_late_joiner_missed_evals_are_not_zeros():
    r = comp([40.0] * 5, min_evals=5)
    assert r.official == pytest.approx(40.0)


def test_W12_provisional_is_available_when_official_is_withheld():
    r = comp([10.0, 30.0], min_evals=30)
    assert r.official is None and r.provisional == pytest.approx(20.0)


def test_W16_all_zeros_official_zero_and_ranked():
    r = comp([0.0] * 30)
    assert r.official == 0.0
    r = comp([0.0] * 35, k=40)
    assert r.official == 0.0 and r.used == 33
    ranked = W.rank([RankRow("a", 0.0), RankRow("b", None, provisional=5.0)])
    assert [(x.key, x.rank) for x in ranked] == [("a", 1), ("b", None)]


def test_W17_unsorted_input_gives_same_result():
    a = pts([5.0, 10.0, 15.0, 0.0])
    b = list(reversed(a))
    kw = dict(k=10, min_evals=1, drop_zeros=0, warmup_zeros=0)
    assert W.compute(a, **kw).official == W.compute(b, **kw).official


# ---- ranking ----------------------------------------------------------------------------------------------
def test_W07_shared_ranks_1_1_3():
    rows = [RankRow("a", 50.0, 3), RankRow("b", 60.0, 2), RankRow("c", 60.0, 1), RankRow("d", 10.0, 4)]
    out = W.rank(rows)
    assert [(r.key, r.rank) for r in out] == [("c", 1), ("b", 1), ("a", 3), ("d", 4)]


def test_W07_display_order_by_first_seen_unknown_last():
    rows = [RankRow("x", 5.0, None), RankRow("y", 5.0, 7), RankRow("z", 5.0, 2)]
    out = W.rank(rows)
    assert [r.key for r in out] == ["z", "y", "x"] and {r.rank for r in out} == {1}


def test_W07_float_noise_does_not_break_a_tie():
    out = W.rank([RankRow("a", 0.1 + 0.2, 1), RankRow("b", 0.3, 2)])
    assert [r.rank for r in out] == [1, 1]


def test_M13_rank_uses_full_precision_not_display_rounding():
    out = W.rank([RankRow("a", 35.571, 1), RankRow("b", 35.574, 2)])      # both display 35.57
    assert [(r.key, r.rank) for r in out] == [("b", 1), ("a", 2)]


def test_W11_W12_unranked_listed_after_ranked_by_provisional():
    rows = [RankRow("u1", None, 1, provisional=3.0), RankRow("r", 10.0, 2), RankRow("u2", None, 3, provisional=9.0),
            RankRow("u3", None, 4)]
    out = W.rank(rows)
    assert [(r.key, r.rank, r.position) for r in out] == [("r", 1, 0), ("u2", None, 1), ("u1", None, 2),
                                                           ("u3", None, 3)]
