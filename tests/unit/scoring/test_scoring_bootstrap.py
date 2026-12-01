"""bootstrap.py: M-15 (B = 1000, fixed seed, hidden below 30 images) and the fast path's exactness."""
import random
import time

import numpy as np
import pytest

from hub.scoring import bootstrap, sn44
from hub.scoring.types import GtImage, PredBox
from scoring_testlib import random_scene

W2 = {"map50": 0.6, "fp": 0.4}
W5 = {"map50": 0.2, "fp": 0.2, "precision": 0.2, "recall": 0.2, "f1": 0.2}


def unique_conf(preds, seed=1):
    rng = random.Random(seed)
    return {k: [PredBox(*b[:5], rng.random()) for b in v] for k, v in preds.items()}


def test_M15_hidden_below_30_images():
    gts, preds, n = random_scene(1, n_images=29, n_classes=3)
    assert bootstrap.score_ci(gts, preds, n, weights=W2, theta=0.0) is None
    assert bootstrap.ci([1.0] * 29) is None
    gts, preds, n = random_scene(1, n_images=30, n_classes=3)
    assert bootstrap.score_ci(gts, preds, n, weights=W2, theta=0.0, b=50) is not None
    assert bootstrap.ci([1.0] * 30, b=50) is not None


def test_M15_fixed_seed_is_repeatable_and_seed_changes_it():
    gts, preds, n = random_scene(2, n_images=40, n_classes=3)
    a = bootstrap.score_ci(gts, preds, n, weights=W2, theta=10.0, seed=7, b=200)
    b = bootstrap.score_ci(gts, preds, n, weights=W2, theta=10.0, seed=7, b=200)
    c = bootstrap.score_ci(gts, preds, n, weights=W2, theta=10.0, seed=8, b=200)
    assert a == b and a != c


def test_M15_default_b_is_1000():
    assert bootstrap.DEFAULT_B == 1000


@pytest.mark.parametrize("seed", [3, 4, 5])
def test_M15_fast_path_equals_recomputing_on_resampled_images(seed):
    gts, preds, n = random_scene(seed, n_images=35, n_classes=4)
    preds = unique_conf(preds, seed)                      # distinct confidences: no tie-order ambiguity
    counts = bootstrap._counts(len(gts), 6, seed=11)
    fast = bootstrap._sn44_samples(sn44.analyze(gts, preds, n), counts, W5)
    for s in range(counts.shape[0]):
        g2, p2 = [], {}
        for i, c in enumerate(counts[s]):
            for j in range(int(c)):
                ref = f"{gts[i].ref}#{j}"
                g2.append(GtImage(ref, gts[i].w, gts[i].h, gts[i].boxes))
                p2[ref] = preds.get(gts[i].ref, [])
        ref_p = sn44.pillars(g2, p2, n)
        for k in W5:
            assert fast[k][s] == pytest.approx(ref_p[k], abs=1e-9), (k, s)


def test_M15_all_ones_resample_reproduces_the_point_estimate():
    gts, preds, n = random_scene(9, n_images=32, n_classes=3)
    counts = np.ones((1, len(gts)), dtype=np.int64)
    fast = bootstrap._sn44_samples(sn44.analyze(gts, preds, n), counts, W5)
    full = sn44.pillars(gts, preds, n)
    for k in W5:
        assert fast[k][0] == pytest.approx(full[k], abs=1e-9)


def test_M15_interval_brackets_the_point_estimate_and_orders_lo_hi():
    gts, preds, n = random_scene(12, n_images=60, n_classes=3)
    lo, hi = bootstrap.score_ci(gts, preds, n, weights=W2, theta=0.0)
    p = sn44.pillars(gts, preds, n)
    point = 0.6 * p["map50"] + 0.4 * p["fp"]
    assert lo <= hi and lo - 1.0 <= point <= hi + 1.0


def test_M15_theta_and_beta_applied_per_resample():
    gts, preds, n = random_scene(13, n_images=40, n_classes=3)
    lo, hi = bootstrap.score_ci(gts, preds, n, weights=W2, theta=99.0, b=100)
    assert (lo, hi) == (0.0, 0.0)
    lo1, hi1 = bootstrap.score_ci(gts, preds, n, weights=W2, theta=0.0, beta=1.0, b=100, seed=2)
    lo2, hi2 = bootstrap.score_ci(gts, preds, n, weights=W2, theta=0.0, beta=0.5, b=100, seed=2)
    assert (lo2, hi2) == (pytest.approx(lo1 / 2), pytest.approx(hi1 / 2))


def test_M15_statistically_tied_when_intervals_overlap():
    assert bootstrap.statistically_tied((40.0, 50.0), (49.0, 60.0))
    assert bootstrap.statistically_tied((40.0, 50.0), (50.0, 60.0))
    assert not bootstrap.statistically_tied((40.0, 50.0), (50.1, 60.0))
    assert not bootstrap.statistically_tied(None, (1.0, 2.0))


def test_M15_generic_ci_of_a_mean_has_roughly_right_width():
    rng = np.random.default_rng(0)
    x = rng.normal(50.0, 10.0, size=200)
    lo, hi = bootstrap.ci(x, seed=1)
    se = 10.0 / np.sqrt(200)
    assert hi - lo == pytest.approx(2 * 1.96 * se, rel=0.25)
    assert lo < x.mean() < hi


def test_M15_coco_preset_smoke():
    gts, preds, n = random_scene(14, n_images=30, n_classes=2)
    r = bootstrap.score_ci(gts, preds, n, weights={"map50_95": 1.0}, theta=0.0, preset="coco", b=10)
    assert r is not None and r[0] <= r[1]


def test_perf_bootstrap_200_images_under_one_second():
    rng = random.Random(5)
    gts, preds = [], {}
    from hub.scoring.types import GtBox
    from scoring_testlib import jitter, rand_box
    for i in range(200):
        boxes = [GtBox(*rand_box(rng, 640, 480, integer=False), rng.randrange(5)) for _ in range(rng.randint(0, 6))]
        gts.append(GtImage(f"i{i}", 640, 480, boxes))
        preds[f"i{i}"] = [PredBox(*jitter(rng, b[:4], 640, 480, 0.1), b.cls, rng.random()) for b in boxes] + \
                         [PredBox(*rand_box(rng, 640, 480, integer=False), rng.randrange(5), rng.random())
                          for _ in range(rng.randint(0, 4))]
    t0 = time.perf_counter()
    r = bootstrap.score_ci(gts, preds, 5, weights=W2, theta=10.0)
    dt = time.perf_counter() - t0
    assert r is not None and dt < 1.0, f"{dt:.3f}s"
    t0 = time.perf_counter()
    bootstrap.score_ci(gts, preds, 5, weights=W5, theta=10.0)
    assert time.perf_counter() - t0 < 2.0
