"""SN44-style pillars: hand-computed cases plus a cross-check against a naive reference (M-01..M-11, I-10)."""
import math
import time

import numpy as np
import pytest

from hub.scoring import sn44
from hub.scoring.types import GtBox, GtImage, PredBox
from scoring_testlib import random_scene, reference_ap


def P(x1, y1, x2, y2, cls=0, conf=0.9):
    return PredBox(x1, y1, x2, y2, cls, conf)


def img(ref, boxes, w=1000, h=1000):
    return GtImage(ref, w, h, [GtBox(*b) for b in boxes])


# ---- adaptive threshold -------------------------------------------------------------------------------
@pytest.mark.parametrize("ratio,expected", [
    (0.0, 0.30), (1e-6, 0.30), (0.0005, 0.30),            # clamped at the low anchor
    (0.01, 0.50), (0.03, 0.50), (0.05, 0.50),              # flat plateau
    (0.25, 0.70), (0.9, 0.70), (1.0, 0.70),                # clamped at the high anchor
    (math.sqrt(0.0005 * 0.01), 0.40),                      # log-midpoint of the first slope
    (math.sqrt(0.05 * 0.25), 0.60),                        # log-midpoint of the last slope
])
def test_M11_adaptive_threshold_anchors_and_log_interpolation(ratio, expected):
    assert sn44.adaptive_iou_threshold(ratio) == pytest.approx(expected, abs=1e-12)


def test_M11_adaptive_threshold_is_monotone_non_decreasing():
    rs = np.logspace(-5, 0, 400)
    t = sn44.adaptive_iou_threshold(rs)
    assert np.all(np.diff(t) >= -1e-15)


def test_M11_tiny_gt_uses_low_bar_but_mid_gt_does_not():
    # tiny GT 20x20 on 1000x1000 (ratio 0.0004 -> 0.30): IoU 0.4286 is a TP
    g = [img("a", [(0, 0, 20, 20, 0)])]
    assert sn44.pillars(g, {"a": [P(8, 0, 28, 20)]}, 1)["tp"] == 1
    # mid GT 100x100 (ratio 0.01 -> 0.50): the same IoU 0.4286 is a FP
    g = [img("a", [(0, 0, 100, 100, 0)])]
    r = sn44.pillars(g, {"a": [P(40, 0, 140, 100)]}, 1)
    assert (r["tp"], r["fp_count"], r["map50"]) == (0, 1, 0.0)


def test_M11_large_gt_needs_iou_070():
    g = [img("a", [(0, 0, 600, 600, 0)])]             # ratio 0.36 -> 0.70
    assert sn44.pillars(g, {"a": [P(100, 0, 700, 600)]}, 1)["tp"] == 1   # IoU 0.714
    assert sn44.pillars(g, {"a": [P(120, 0, 720, 600)]}, 1)["tp"] == 0   # IoU 0.667


def test_M11_iou_exactly_at_threshold_counts_as_match():
    g = [img("a", [(0, 0, 100, 100, 0)])]            # thr 0.5
    assert sn44.pillars(g, {"a": [P(0, 0, 100, 50)]}, 1)["tp"] == 1     # IoU exactly 0.5


def test_M11_equal_iou_lowest_gt_index_wins():
    # both GTs give IoU 0.4286 (>= 0.30). First pred must take GT0, so the exact pred for GT0 then fails.
    g = [img("a", [(0, 0, 20, 20, 0), (16, 0, 36, 20, 0)])]
    preds = {"a": [P(8, 0, 28, 20, conf=0.9), P(0, 0, 20, 20, conf=0.8)]}
    a = sn44.analyze(g, preds, 1)
    assert a.tp.tolist() == [True, False]


def test_M11_pred_takes_best_iou_gt_even_if_another_would_pass():
    # nested boxes: pred overlaps the large GT best (IoU 0.64 < 0.70) and a small GT passes its 0.30 bar.
    g = [img("a", [(0, 0, 20, 20, 0), (0, 0, 600, 600, 0)])]
    pred = P(0, 0, 480, 480)                      # IoU with big GT 230400/360000 = 0.64; with small 400/230400
    r = sn44.pillars(g, {"a": [pred]}, 1)
    assert r["tp"] == 0                           # best-IoU GT fails its bar -> FP (SN44 semantics)


# ---- AP / mAP -------------------------------------------------------------------------------------------
def test_M04_ap_hand_computed_all_point():
    # 2 GT; ranked TP, FP, TP -> precision .5 envelope 2/3 -> AP = .5*1 + .5*(2/3)
    g = [img("a", [(0, 0, 100, 100, 0)]), img("b", [(0, 0, 100, 100, 0)])]
    preds = {"a": [P(0, 0, 100, 100, conf=0.9)],
             "b": [P(500, 500, 600, 600, conf=0.8), P(0, 0, 100, 100, conf=0.7)]}
    r = sn44.pillars(g, preds, 1)
    assert r["map50"] == pytest.approx(100 * (0.5 + 0.5 * 2 / 3))
    assert r["precision"] == pytest.approx(100 * 2 / 3)
    assert r["recall"] == pytest.approx(100.0)


def test_M10_ties_sort_by_image_then_box_index():
    # equal conf: the FP in image 0 is ranked before the TP in image 1 -> AP = 0.5 (not 1.0)
    g = [img("a", [], ), img("b", [(0, 0, 100, 100, 0)])]
    preds = {"a": [P(0, 0, 50, 50, conf=1.0)], "b": [P(0, 0, 100, 100, conf=1.0)]}
    assert sn44.pillars(g, preds, 1)["map50"] == pytest.approx(50.0)
    # reversed image order flips it
    g2 = [g[1], g[0]]
    assert sn44.pillars(g2, preds, 1)["map50"] == pytest.approx(100.0)


def test_M10_ties_inside_one_image_sort_by_box_index():
    g = [img("a", [(0, 0, 100, 100, 0)])]
    fp_first = {"a": [P(500, 500, 600, 600, conf=1.0), P(0, 0, 100, 100, conf=1.0)]}
    tp_first = {"a": [P(0, 0, 100, 100, conf=1.0), P(500, 500, 600, 600, conf=1.0)]}
    assert sn44.pillars(g, fp_first, 1)["map50"] == pytest.approx(50.0)
    assert sn44.pillars(g, tp_first, 1)["map50"] == pytest.approx(100.0)


def test_M02_gt_class_without_predictions_counts_as_zero():
    g = [img("a", [(0, 0, 100, 100, 0), (200, 200, 300, 300, 1)])]
    r = sn44.pillars(g, {"a": [P(0, 0, 100, 100, 0)]}, 2)
    assert r["map50"] == pytest.approx(50.0)
    assert r["per_class"][1]["ap"] == 0.0


def test_M03_I10_class_only_in_predictions_left_out_of_map_but_counts_as_fp():
    g = [img("a", [(0, 0, 100, 100, 0)])]
    preds = {"a": [P(0, 0, 100, 100, 0), P(500, 500, 600, 600, 1, 0.99)]}
    r = sn44.pillars(g, preds, 3)
    assert r["map50"] == pytest.approx(100.0) and r["classes_in_map"] == 1
    assert r["per_class"][1]["ap"] is None and r["per_class"][1]["fp"] == 1
    assert r["fp_count"] == 1 and r["fppi"] == 1.0
    assert r["fp"] == pytest.approx(90.0)
    assert r["precision"] == pytest.approx(50.0)


def test_M12_no_class_has_gt_marks_map_undefined():
    g = [img("a", [])]
    r = sn44.pillars(g, {"a": [P(0, 0, 10, 10)]}, 2)
    assert r["map_defined"] is False and r["map50"] == 0.0 and r["fp_count"] == 1


def test_M01_empty_image_adds_nothing_to_map_or_counts():
    g = [img("a", [(0, 0, 100, 100, 0)]), img("e", [])]
    r = sn44.pillars(g, {"a": [P(0, 0, 100, 100)]}, 1)
    assert r["map50"] == pytest.approx(100.0) and r["fp_count"] == 0
    assert r["fp"] == pytest.approx(100.0)        # FPPI 0 over 2 images


def test_wrong_class_is_fp_and_missed_gt():
    g = [img("a", [(0, 0, 100, 100, 0)])]
    r = sn44.pillars(g, {"a": [P(0, 0, 100, 100, 1)]}, 2)
    assert (r["tp"], r["fp_count"], r["map50"]) == (0, 1, 0.0)


def test_pred_for_unknown_image_ref_is_ignored():
    g = [img("a", [(0, 0, 100, 100, 0)])]
    r = sn44.pillars(g, {"a": [P(0, 0, 100, 100)], "zzz": [P(0, 0, 5, 5)]}, 1)
    assert r["n_pred"] == 1


# ---- FP pillar / FPPI -------------------------------------------------------------------------------------
@pytest.mark.parametrize("fp,n,expected", [
    (0, 10, 100.0), (5, 10, 95.0), (10, 10, 90.0), (50, 10, 50.0), (100, 10, 0.0), (400, 10, 0.0),
    (1, 1, 90.0), (0, 0, 0.0),
])
def test_M04_fp_pillar_formula(fp, n, expected):
    assert sn44.fp_pillar(fp, n) == pytest.approx(expected)


def test_M04_fppi_uses_all_classes_and_image_count_of_the_eval():
    g = [img(f"i{i}", [(0, 0, 100, 100, 0)]) for i in range(4)]
    preds = {"i0": [P(0, 0, 100, 100, 0)] + [P(300 + 20 * k, 300, 310 + 20 * k, 310, k % 2, 0.5) for k in range(10)]}
    r = sn44.pillars(g, preds, 2)
    assert r["fp_count"] == 10 and r["fppi"] == 2.5
    assert r["fp"] == pytest.approx(75.0)


# ---- precision / recall / F1 -----------------------------------------------------------------------------
def test_M05_precision_recall_undefined_are_zero_with_flags():
    g = [img("a", [(0, 0, 100, 100, 0)])]
    r = sn44.pillars(g, {}, 1)
    assert r["precision"] == 0.0 and r["precision_defined"] is False and r["recall_defined"] is True
    r = sn44.pillars([img("a", [])], {"a": [P(0, 0, 9, 9)]}, 1)
    assert r["recall"] == 0.0 and r["recall_defined"] is False and r["precision_defined"] is True


def test_f1_hungarian_class_agnostic_two_thresholds():
    g = [img("a", [(0, 0, 100, 100, 0), (200, 0, 300, 100, 1)])]
    # wrong class on box 1 still pairs (class-agnostic): F1 = 1
    r = sn44.pillars(g, {"a": [P(0, 0, 100, 100, 1), P(200, 0, 300, 100, 0)]}, 2)
    assert r["f1"] == pytest.approx(100.0)
    # IoU 0.4: counts at t=0.3 only -> mean(1, 0) = 0.5
    g = [img("a", [(0, 0, 100, 100, 0)])]
    r = sn44.pillars(g, {"a": [P(0, 0, 100, 40, 0)]}, 1)         # IoU exactly 0.4
    assert r["f1"] == pytest.approx(50.0)
    # one of two GTs found: 2*1/(1+2) = 2/3 at both thresholds
    g = [img("a", [(0, 0, 100, 100, 0), (500, 500, 600, 600, 0)])]
    r = sn44.pillars(g, {"a": [P(0, 0, 100, 100, 0)]}, 1)
    assert r["f1"] == pytest.approx(100 * 2 / 3)


def test_f1_empty_empty_image_is_one_and_one_sided_is_zero():
    g = [img("e", []), img("a", [(0, 0, 100, 100, 0)])]
    r = sn44.pillars(g, {}, 1)
    assert r["f1"] == pytest.approx(50.0)               # (1 + 0) / 2, SN44 counts a correct empty image


def test_empty_eval_has_no_division_errors():
    r = sn44.pillars([], {}, 2)
    assert r["map50"] == r["fp"] == r["f1"] == r["precision"] == r["recall"] == 0.0


# ---- naive reference cross-check ----------------------------------------------------------------------------
def _thr(ratio):
    r = min(max(ratio, 0.0005), 0.25)
    pts = [(0.0005, 0.30), (0.01, 0.50), (0.05, 0.50), (0.25, 0.70)]
    for (r0, t0), (r1, t1) in zip(pts, pts[1:]):
        if r0 <= r <= r1:
            return t0 + (t1 - t0) * (math.log10(r) - math.log10(r0)) / (math.log10(r1) - math.log10(r0))


def _iou(a, b):
    iw = min(a[2], b[2]) - max(a[0], b[0])
    ih = min(a[3], b[3]) - max(a[1], b[1])
    if iw <= 0 or ih <= 0:
        return 0.0
    i = iw * ih
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i)


def naive_pillars(gts, preds, n_classes):
    per = {}
    n_fp_all = n_tp_all = n_gt_all = 0
    classes = set()
    for ii, g in enumerate(gts):
        classes |= {b[4] for b in g.boxes}
        classes |= {b[4] for b in preds.get(g.ref, [])}
    for c in sorted(classes):
        rows = []
        n_gt = 0
        for ii, g in enumerate(gts):
            n_gt += sum(1 for b in g.boxes if b[4] == c)
            for bi, p in enumerate(preds.get(g.ref, [])):
                if p[4] == c:
                    rows.append((-p[5], ii, bi, p))
        rows.sort(key=lambda r: r[:3])
        used = {}
        flags = []
        for _, ii, bi, p in rows:
            g = gts[ii]
            cand = [(j, b) for j, b in enumerate(g.boxes) if b[4] == c]
            best, bj = 0.0, None
            for j, b in cand:
                if used.get((ii, j)):
                    continue
                v = _iou(p, b)
                if v > best:
                    best, bj = v, j
            ok = False
            if bj is not None:
                b = g.boxes[bj]
                if best >= _thr((b[2] - b[0]) * (b[3] - b[1]) / (g.w * g.h)):
                    used[(ii, bj)] = True
                    ok = True
            flags.append(int(ok))
        per[c] = (reference_ap(flags, n_gt) * 100 if n_gt else None, sum(flags), len(flags) - sum(flags), n_gt)
        n_tp_all += sum(flags)
        n_fp_all += len(flags) - sum(flags)
        n_gt_all += n_gt
    aps = [v[0] for v in per.values() if v[0] is not None]
    return {"map50": float(np.mean(aps)) if aps else 0.0, "tp": n_tp_all, "fp_count": n_fp_all,
            "n_gt": n_gt_all, "per": per}


@pytest.mark.parametrize("seed", range(120))
def test_M10_M11_matches_naive_reference(seed):
    gts, preds, n_classes = random_scene(seed, many=(seed % 7 == 0))
    ours = sn44.pillars(gts, preds, n_classes)
    ref = naive_pillars(gts, preds, n_classes)
    assert ours["map50"] == pytest.approx(ref["map50"], abs=1e-9)
    assert (ours["tp"], ours["fp_count"], ours["n_gt"]) == (ref["tp"], ref["fp_count"], ref["n_gt"])
    for c, (ap, tp, fp, n_gt) in ref["per"].items():
        pc = ours["per_class"][c]
        assert (pc["tp"], pc["fp"], pc["n_gt"]) == (tp, fp, n_gt)
        if ap is None:
            assert pc["ap"] is None
        else:
            assert pc["ap"] == pytest.approx(ap, abs=1e-9)


def test_M10_repeatable():
    gts, preds, n = random_scene(5, n_images=20)
    assert sn44.pillars(gts, preds, n) == sn44.pillars(gts, preds, n)


# ---- performance -------------------------------------------------------------------------------------------
def test_perf_50_images_40_entrants_under_half_second():
    gts, preds, n_classes = random_scene(77, n_images=50, n_classes=5)
    print("preds per image", sum(map(len, preds.values())) / 50)
    t0 = time.perf_counter()
    for _ in range(40):                       # 40 entrants on the same 50 images
        sn44.pillars(gts, preds, n_classes)
    dt = time.perf_counter() - t0
    assert dt < 0.5, f"{dt:.3f}s"


def test_perf_heavy_scene_prepared_gts():
    """50 images x ~10 GT x ~25 predictions, 40 entrants, with the GT prepared once."""
    import random
    from scoring_testlib import jitter, rand_box
    rng = random.Random(3)
    gts, preds = [], {}
    for i in range(50):
        boxes = [GtBox(*rand_box(rng, 640, 480, integer=False), rng.randrange(5)) for _ in range(10)]
        gts.append(GtImage(f"i{i}", 640, 480, boxes))
        preds[f"i{i}"] = [PredBox(*jitter(rng, b[:4], 640, 480, 0.1), b.cls, rng.random()) for b in boxes] + \
                         [PredBox(*rand_box(rng, 640, 480, integer=False), rng.randrange(5), rng.random())
                          for _ in range(15)]
    prep = sn44.PreparedGts(gts, 5)
    assert sn44.analyze(prep, preds, 5).pillars() == sn44.pillars(gts, preds, 5)
    t0 = time.perf_counter()
    for _ in range(40):
        sn44.analyze(prep, preds, 5).pillars()
    dt = time.perf_counter() - t0
    assert dt < 1.0, f"{dt:.3f}s"


def naive_f1(gts, preds):
    from scipy.optimize import linear_sum_assignment
    vals = []
    for g in gts:
        P, G = preds.get(g.ref, []), g.boxes
        per_t = []
        for t in (0.3, 0.5):
            if not P and not G:
                per_t.append(1.0)
            elif not P or not G:
                per_t.append(0.0)
            else:
                cost = np.array([[-_iou(p, b) for b in G] for p in P])
                r, c = linear_sum_assignment(cost)
                tp = sum(1 for i, j in zip(r, c) if -cost[i, j] >= t)
                per_t.append(2 * tp / (2 * tp + (len(G) - tp) + (len(P) - tp)))
        vals.append(sum(per_t) / 2)
    return 100 * sum(vals) / len(vals)


@pytest.mark.parametrize("seed", range(60))
def test_f1_matches_naive_reference(seed):
    gts, preds, n = random_scene(300 + seed, many=(seed % 10 == 0))
    assert sn44.pillars(gts, preds, n)["f1"] == pytest.approx(naive_f1(gts, preds), abs=1e-9)
