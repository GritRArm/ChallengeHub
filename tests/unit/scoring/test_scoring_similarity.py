"""similarity.py: B-01 .. B-20 (score rule, grouping, overrides, baselines) and prediction agreement."""
import pytest

from hub.scoring import similarity as S
from hub.scoring.similarity import Override, TieConfig, TieEntrant, compare, group
from hub.scoring.types import PredBox

CFG = TieConfig(threshold=5.0, seed="challenge-1")


def scores(n, base=50.0, offset=0.0, start=1, diff_at=(), diff=9.0):
    """n evals numbered start.. ; `diff_at` = eval numbers where the score differs by `diff` extra."""
    return {k: base + offset + (diff if k in diff_at else 0.0) for k in range(start, start + n)}


def A(n=20, **kw):
    return scores(n, **kw)


# ---- B-02 recent sample --------------------------------------------------------------------------------------
def test_B02_all_equal_for_18_common_evals_is_same():
    v = compare(A(20), A(20), CFG)
    assert v.similar and v.stage == "same" and (v.recent_compared, v.hist_compared) == (10, 10)


def test_B02_one_recent_diff_is_still_same():
    b = scores(20, diff_at={20})
    assert compare(A(20), b, CFG).similar


def test_B02_two_recent_diffs_means_different():
    b = scores(20, diff_at={20, 19})
    v = compare(A(20), b, CFG)
    assert not v.similar and v.stage == "recent_different" and v.recent_diffs == 2


def test_B02_diffs_outside_the_recent_10_do_not_count_there():
    b = scores(20, diff_at={1, 2})                  # old evals only (recent = 11..20)
    v = compare(A(20), b, CFG)
    assert v.recent_diffs == 0                       # recent sample is clean
    assert v.similar                                 # 2 old diffs < 3


# ---- B-02 historical sample -----------------------------------------------------------------------------------
def test_B02_historical_three_diffs_different_two_diffs_same():
    # 30 evals; recent = 21..30; the historical 10 are drawn from 1..20 by hash, so diff ALL of them
    b3 = scores(30, diff_at=set(range(1, 21)))
    v = compare(A(30), b3, CFG)
    assert not v.similar and v.stage == "historical_different" and v.hist_diffs == 10
    b0 = scores(30)
    assert compare(A(30), b0, CFG).similar


def test_B02_historical_exactly_two_diffs_is_same_exactly_three_is_different():
    a = A(30)
    cfg = CFG
    older = sorted(range(1, 21), key=lambda k: S._hash_rank(cfg.seed, k))[:10]
    two = scores(30, diff_at=set(older[:2]))
    three = scores(30, diff_at=set(older[:3]))
    assert compare(a, two, cfg).similar
    v = compare(a, three, cfg)
    assert not v.similar and v.stage == "historical_different" and v.hist_diffs == 3


def test_B02_historical_sample_excludes_the_recent_ten():
    older = sorted(range(1, 21), key=lambda k: S._hash_rank(CFG.seed, k))[:10]
    # a diff on a recent eval (21..30) can never be in the historical sample
    assert not set(older) & set(range(21, 31))


def test_B17_historical_seed_is_fixed_per_challenge_and_changes_the_pick():
    picks = {}
    for seed in ("s1", "s2", "s3", "s4"):
        picks[seed] = tuple(sorted(range(1, 21), key=lambda k: S._hash_rank(seed, k))[:10])
        assert picks[seed] == tuple(sorted(range(1, 21), key=lambda k: S._hash_rank(seed, k))[:10])   # stable
    assert len(set(picks.values())) > 1
    # verdict is stable across repeated calls
    b = scores(30, diff_at={1, 5, 9, 13})
    assert compare(A(30), b, CFG) == compare(A(30), b, CFG)


def test_B02_needs_8_recent_and_8_historical():
    assert compare(A(7), A(7), CFG).stage == "recent_insufficient"
    assert not compare(A(7), A(7), CFG).similar
    assert compare(A(17), A(17), CFG).stage == "historical_insufficient"     # 10 recent + 7 older
    assert compare(A(18), A(18), CFG).similar                                  # 10 + 8 -> enough
    assert compare(A(8), A(8), CFG).stage == "historical_insufficient"          # 8 recent, 0 older


def test_B02_both_scores_must_be_above_zero():
    a = A(20)
    b = scores(20)
    for k in (20, 19, 18):
        b[k] = 0.0                                   # zero evals are not "common"
    v = compare(a, b, CFG)
    assert v.recent_compared == 10 and v.stage in ("same", "historical_insufficient")
    # drop three more zeros from the older ones: 20 - 3 zeros = 17 common -> insufficient historical
    for k in (1, 2, 3):
        b[k] = 0.0
    assert compare(a, b, CFG).stage == "historical_insufficient"


def test_B02_recent_means_the_highest_eval_numbers_even_when_listed_unordered():
    a = {5: 10.0, 1: 10.0, 9: 10.0, 3: 10.0}
    a.update({k: 10.0 for k in range(10, 22)})
    b = dict(a)
    b[21] = 90.0
    b[20] = 90.0
    assert compare(a, b, CFG).stage == "recent_different"


def test_B02_only_common_evals_are_compared():
    a = scores(20)
    b = scores(20, start=11)                          # overlaps only on 11..20
    assert compare(a, b, CFG).stage == "historical_insufficient"


# ---- B-03 / B-04 / B-05 ---------------------------------------------------------------------------------------
def test_B03_not_enough_common_evals_means_no_demotion():
    res = group([TieEntrant("a", "h1", 1, A(5)), TieEntrant("b", "h2", 2, A(5))], CFG)
    assert res.demotions == {} and len(res.groups) == 2


def test_B04_difference_equal_to_threshold_counts_as_within():
    a = A(20, base=50.0)
    b = A(20, base=55.0)                              # every diff exactly 5.0
    assert compare(a, b, CFG).similar
    c = A(20, base=55.001)
    assert not compare(a, c, CFG).similar


def test_B04_float_noise_at_the_threshold_is_within():
    cfg = TieConfig(threshold=0.05)
    a = {k: 0.50 for k in range(1, 21)}
    b = {k: 0.55 for k in range(1, 21)}               # 0.55 - 0.50 = 0.050000000000000044
    assert compare(a, b, cfg).similar


def test_B05_equal_window_means_are_not_a_tie_by_themselves():
    a = {k: (40.0 if k % 2 else 60.0) for k in range(1, 25)}
    b = {k: (60.0 if k % 2 else 40.0) for k in range(1, 25)}
    assert sum(a.values()) == sum(b.values())
    assert not compare(a, b, CFG).similar


def test_threshold_for_profile_scales_sn44_values():
    assert S.threshold_for_profile(1) == pytest.approx(3.9)
    assert S.threshold_for_profile(2) == pytest.approx(4.1)
    assert S.threshold_for_profile(3) == pytest.approx(5.0)
    assert S.threshold_for_profile(3, scale=1.0) == pytest.approx(0.05)


# ---- B-01 same hash ------------------------------------------------------------------------------------------
def test_B01_same_hash_matches_at_once_without_any_scores():
    res = group([TieEntrant("a", "H", 1, {}), TieEntrant("b", "H", 2, {})], CFG)
    assert res.demotions == {"b": "a"}
    assert res.groups[0].verdicts["b"].stage == "same_hash"


# ---- grouping: B-06 .. B-09, B-19, B-20 -------------------------------------------------------------------------
def E(id, h, fs, base, n=20):
    return TieEntrant(id, h, fs, scores(n, base=base))


def test_B06_nontransitive_anchored():
    # A~B (diff 3), B~C (diff 3), A!~C (diff 6): C is compared with the anchor A only
    ents = [E("A", "hA", 1, 50.0), E("B", "hB", 2, 53.0), E("C", "hC", 3, 56.0)]
    res = group(ents, CFG)
    assert [g.members for g in res.groups] == [["A", "B"], ["C"]]
    assert res.demotions == {"B": "A"}


def test_B06_rank_order_decides_who_anchors():
    # same entrants, B first in rank: B anchors and both A and C join it
    ents = [E("B", "hB", 2, 53.0), E("A", "hA", 1, 50.0), E("C", "hC", 3, 56.0)]
    res = group(ents, CFG)
    assert len(res.groups) == 1 and res.groups[0].anchor == "B"
    assert res.groups[0].original == "A"                          # earliest first-seen leads the group
    assert res.demotions == {"B": "A", "C": "A"}


def test_B07_copy_of_a_copy_joins_one_group_by_hash():
    a = E("A", "hA", 1, 50.0)
    b = E("B", "hB", 5, 52.0)                                      # copy of A (score-similar)
    c = TieEntrant("C", "hB", 9, scores(20, base=80.0))             # copies B's files: same hash, far scores
    res = group([a, b, c], CFG)
    assert len(res.groups) == 1
    assert res.groups[0].members == ["A", "B", "C"]
    assert res.demotions == {"B": "A", "C": "A"}
    assert res.groups[0].verdicts["C"].stage == "same_hash"


def test_B08_order_inside_group_is_first_seen_unknown_last():
    ents = [E("late", "h1", 9, 50.0), E("unknown", "h2", None, 50.0), E("early", "h3", 2, 50.0)]
    g = group(ents, CFG).groups[0]
    assert g.members == ["early", "late", "unknown"] and g.original == "early"


def test_B08_all_first_seen_unknown_asks_the_teacher():
    res = group([E("a", "h1", None, 50.0), E("b", "h2", None, 50.0)], CFG)
    assert res.groups[0].teacher_decides and res.demotions == {}


def test_B09_same_poll_first_seen_teacher_decides_and_nobody_is_demoted():
    ents = [E("a", "h1", 4, 50.0), E("b", "h2", 4, 50.0), E("c", "h3", 6, 50.0)]
    res = group(ents, CFG)
    g = res.groups[0]
    assert g.teacher_decides and g.original is None and res.demotions == {}


def test_B09_teacher_resolves_tie_by_override_naming_the_original():
    ents = [E("a", "h1", 4, 50.0), E("b", "h2", 4, 50.0)]
    ov = {frozenset(("h1", "h2")): Override("same", original_hash="h2")}
    res = group(ents, CFG, overrides=ov)
    assert res.groups[0].original == "b" and res.demotions == {"a": "b"} and not res.groups[0].teacher_decides
    same_hash = [TieEntrant("a", "H", 4), TieEntrant("b", "H", 4)]
    res = group(same_hash, CFG, overrides={frozenset(("H",)): Override("same", original_id="b")})
    assert res.demotions == {"a": "b"}


def test_B14_override_same_forces_a_group_without_enough_evidence():
    ents = [E("a", "h1", 1, 50.0, n=3), E("b", "h2", 2, 90.0, n=3)]
    assert group(ents, CFG).demotions == {}
    res = group(ents, CFG, overrides={frozenset(("h1", "h2")): Override("same")})
    assert res.demotions == {"b": "a"}


def test_B14_override_different_splits_score_similar_models():
    ents = [E("a", "h1", 1, 50.0), E("b", "h2", 2, 50.0)]
    assert group(ents, CFG).demotions == {"b": "a"}
    res = group(ents, CFG, overrides={frozenset(("h2", "h1")): Override("different")})
    assert res.demotions == {} and len(res.groups) == 2


def test_B19_original_unranked_copy_still_points_at_it():
    # the original sits LAST in rank order (e.g. below the line) but was seen first
    ents = [E("copy", "h2", 8, 50.0), E("orig", "h1", 1, 50.0)]
    res = group(ents, CFG)
    assert res.demotions == {"copy": "orig"}
    assert res.groups[0].members[0] == "orig"                      # B-20: original first, copy below


def test_B16_B18_group_is_a_pure_function_of_its_inputs():
    ents = [E("A", "hA", 1, 50.0), E("B", "hB", 2, 53.0), E("C", "hC", 3, 56.0)]
    assert group(ents, CFG) == group(list(ents), CFG)


# ---- B-13 baselines ---------------------------------------------------------------------------------------------
def test_B13_baseline_match_by_hash_gets_chip_and_no_copy_flag():
    base = TieEntrant("baseline-yolo", "HB", 0, scores(20, base=30.0))
    s1 = TieEntrant("s1", "HB", 5, scores(20, base=30.0))
    s2 = TieEntrant("s2", "HB", 6, scores(20, base=30.0))
    res = group([s1, s2], CFG, baselines=[base])
    assert res.baseline_chips == {"s1": "baseline-yolo", "s2": "baseline-yolo"}
    assert res.demotions == {} and res.groups == []                # two baseline users are not "copies" of each other


def test_B13_baseline_match_by_score_similarity():
    base = TieEntrant("bl", "HB", 0, scores(20, base=30.0))
    close = TieEntrant("s1", "H1", 5, scores(20, base=32.0))
    far = TieEntrant("s2", "H2", 6, scores(20, base=60.0))
    res = group([far, close], CFG, baselines=[base])
    assert res.baseline_chips == {"s1": "bl"} and len(res.groups) == 1


# ---- prediction agreement ----------------------------------------------------------------------------------------
def test_agreement_identical_outputs():
    p = {"a": [PredBox(0, 0, 10, 10, 0, 0.9), PredBox(20, 20, 40, 40, 1, 0.8)]}
    r = S.prediction_agreement(p, dict(p))
    assert r["matched_fraction"] == 1.0 and r["mean_iou"] == pytest.approx(1.0)


def test_agreement_same_class_required_and_fraction():
    a = {"i": [PredBox(0, 0, 10, 10, 0, 0.9), PredBox(50, 50, 60, 60, 0, 0.9)]}
    b = {"i": [PredBox(0, 0, 10, 10, 1, 0.9), PredBox(50, 50, 60, 60, 0, 0.9), PredBox(80, 80, 90, 90, 0, 0.9)]}
    r = S.prediction_agreement(a, b)
    assert r["matched"] == 1 and r["matched_fraction"] == pytest.approx(2 / 5) and r["mean_iou"] == 1.0


def test_agreement_mean_iou_over_matched_pairs():
    a = {"i": [PredBox(0, 0, 10, 10, 0, 1.0)]}
    b = {"i": [PredBox(0, 0, 10, 8, 0, 1.0)]}                       # IoU 0.8
    assert S.prediction_agreement(a, b)["mean_iou"] == pytest.approx(0.8)
    far = {"i": [PredBox(0, 0, 10, 4, 0, 1.0)]}                      # IoU 0.4 < 0.5: not matched
    r = S.prediction_agreement(a, far)
    assert r["matched"] == 0 and r["matched_fraction"] == 0.0


def test_agreement_empty_cases():
    assert S.prediction_agreement({}, {})["matched_fraction"] == 1.0
    r = S.prediction_agreement({"i": [PredBox(0, 0, 5, 5, 0, 1.0)]}, {})
    assert r["matched_fraction"] == 0.0 and r["n_a"] == 1 and r["n_b"] == 0
