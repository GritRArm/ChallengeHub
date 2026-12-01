"""SN44-style pillars: mAP50 with a size-adaptive IoU bar, FP-per-image score, micro precision/recall, F1.

Everything here is a from-scratch implementation of the published formulas (see docs/plan.md section 7).
All pillar values are on a 0-100 scale. Tie-breaks are fixed so a re-score is bit-for-bit repeatable:
* predictions are ranked by (-conf, image index, box index)               (M-10)
* a prediction takes the unmatched same-class GT with the highest IoU;
  equal IoU -> the lowest GT index                                         (M-11)
* it is a TP only if that IoU reaches *that GT's* adaptive threshold; otherwise it is a FP and the GT stays free.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import linear_sum_assignment

from .types import GtImage, PredBox

# (GT area / image area, required IoU). Ratios are clamped to the outer anchors; between anchors the
# threshold moves linearly in log10(ratio). The middle plateau (0.01..0.05) is flat at 0.50.
ADAPTIVE_ANCHORS = ((0.0005, 0.30), (0.01, 0.50), (0.05, 0.50), (0.25, 0.70))
_LOG_R = np.log10([a[0] for a in ADAPTIVE_ANCHORS])
_THR = np.array([a[1] for a in ADAPTIVE_ANCHORS])
_THR_MIN = float(_THR.min())

F1_IOU_THRESHOLDS = (0.3, 0.5)
FPPI_ZERO_AT = 10.0   # FP pillar reaches 0 at this many false positives per image


def adaptive_iou_threshold(ratio) -> np.ndarray | float:
    """Required IoU for a GT whose area is `ratio` of the image area (scalar or array)."""
    r = np.clip(np.asarray(ratio, dtype=np.float64), ADAPTIVE_ANCHORS[0][0], ADAPTIVE_ANCHORS[-1][0])
    out = np.interp(np.log10(r), _LOG_R, _THR)
    return float(out) if out.ndim == 0 else out


def _iou_matrix(p: np.ndarray, g: np.ndarray) -> np.ndarray:
    """IoU of every prediction (rows) with every GT (columns); boxes are x1,y1,x2,y2 in the first 4 columns."""
    iw = np.minimum(p[:, None, 2], g[None, :, 2]) - np.maximum(p[:, None, 0], g[None, :, 0])
    ih = np.minimum(p[:, None, 3], g[None, :, 3]) - np.maximum(p[:, None, 1], g[None, :, 1])
    inter = np.clip(iw, 0.0, None) * np.clip(ih, 0.0, None)
    ap = (p[:, 2] - p[:, 0]) * (p[:, 3] - p[:, 1])
    ag = (g[:, 2] - g[:, 0]) * (g[:, 3] - g[:, 1])
    union = ap[:, None] + ag[None, :] - inter
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(union > 0, inter / union, 0.0)


@dataclass
class Analysis:
    """Per-prediction match flags plus per-image tables; the bootstrap reuses these instead of re-matching.

    Prediction arrays are sorted class-major, then by the global rank order (-conf, image, box).
    """

    n_images: int
    n_classes: int
    gt_counts: np.ndarray    # (n_images, n_classes) GT boxes per image and class
    f1_img: np.ndarray       # (n_images,) mean over IoU 0.3/0.5 of Hungarian F1
    cls: np.ndarray
    img: np.ndarray
    box: np.ndarray
    conf: np.ndarray
    tp: np.ndarray           # bool

    def pillars(self) -> dict:
        return _pillars_from(self)


class PreparedGts:
    """GT side of an eval, prepared once and reused for every entrant (arrays, adaptive thresholds, counts)."""

    def __init__(self, gts: list[GtImage], n_classes: int):
        self.n_images = len(gts)
        self.refs = [g.ref for g in gts]
        counts = np.array([len(g.boxes) for g in gts], dtype=np.int64)
        self.m = counts
        self.off = np.concatenate(([0], np.cumsum(counts)))
        flat = [b for g in gts for b in g.boxes]
        self.arr = np.asarray(flat, dtype=np.float64).reshape(len(flat), 5)
        area = np.repeat([float(max(1, g.w * g.h)) for g in gts], counts) if flat else np.zeros(0)
        self.thr = np.asarray(adaptive_iou_threshold((self.arr[:, 2] - self.arr[:, 0]) * (self.arr[:, 3] - self.arr[:, 1]) / area)) \
            if flat else np.zeros(0)
        self.n_classes = max(n_classes, int(self.arr[:, 4].max()) + 1 if flat else 0)


def analyze(gts, preds: dict, n_classes: int) -> Analysis:
    """Match every prediction of one entrant. `gts` is a list[GtImage] or a `PreparedGts` (faster for many entrants)."""
    prep = gts if isinstance(gts, PreparedGts) else PreparedGts(gts, n_classes)
    n_img = prep.n_images
    plist: list = []
    n_per = np.zeros(n_img, dtype=np.int64)
    for i, ref in enumerate(prep.refs):
        lst = preds.get(ref)
        if lst:
            plist.extend(lst)
            n_per[i] = len(lst)
    N = len(plist)
    pa = np.asarray(plist, dtype=np.float64).reshape(N, 6)
    hi = max(prep.n_classes, n_classes, int(pa[:, 4].max()) + 1 if N else 0)
    gt_counts = np.zeros((n_img, hi), dtype=np.int64)
    if prep.arr.size:
        np.add.at(gt_counts, (np.repeat(np.arange(n_img), prep.m), prep.arr[:, 4].astype(np.int64)), 1)

    p_off = np.concatenate(([0], np.cumsum(n_per)))
    img_of_pred = np.repeat(np.arange(n_img), n_per)
    box_idx = np.arange(N) - p_off[img_of_pred]
    m_of_pred = prep.m[img_of_pred]
    pair_cnt = m_of_pred                                   # pairs per prediction = GT boxes of its image
    T = int(pair_cnt.sum())
    # one vectorised pass over every (prediction, GT of the same image) pair of the whole eval
    pair_pred = np.repeat(np.arange(N), pair_cnt)
    pair_start = np.concatenate(([0], np.cumsum(pair_cnt)))
    k = np.arange(T) - pair_start[pair_pred]
    pair_gt = prep.off[img_of_pred[pair_pred]] + k
    d, g = pa[pair_pred], prep.arr[pair_gt]
    iw = np.minimum(d[:, 2], g[:, 2]) - np.maximum(d[:, 0], g[:, 0])
    ih = np.minimum(d[:, 3], g[:, 3]) - np.maximum(d[:, 1], g[:, 1])
    inter = np.maximum(iw, 0.0) * np.maximum(ih, 0.0)
    union = (d[:, 2] - d[:, 0]) * (d[:, 3] - d[:, 1]) + (g[:, 2] - g[:, 0]) * (g[:, 3] - g[:, 1]) - inter
    with np.errstate(divide="ignore", invalid="ignore"):
        iou = np.where(union > 0, inter / union, 0.0)
    iou_cls = np.where(d[:, 4] == g[:, 4], iou, 0.0)
    # No GT can be matched below the lowest anchor threshold, so only pairs at or above it can ever matter.
    sel = np.nonzero(iou_cls >= _THR_MIN)[0]
    cands: dict[int, list] = {}
    for pp, jj, vv in zip(pair_pred[sel].tolist(), k[sel].tolist(), iou_cls[sel].tolist()):
        cands.setdefault(pp, []).append((vv, jj))
    thr = prep.thr.tolist()
    conf = pa[:, 5].tolist()
    gt_off = prep.off.tolist()
    n_l, m_l, p_l = n_per.tolist(), prep.m.tolist(), p_off.tolist()
    pair_base = pair_start.tolist()

    f1_img = np.zeros(n_img)
    tp = [False] * N
    for ii in range(n_img):
        n, m = n_l[ii], m_l[ii]
        if n == 0 and m == 0:
            f1_img[ii] = 1.0
            continue
        if n == 0 or m == 0:
            continue                      # nothing to match; any predictions stay false positives
        p0 = p_l[ii]
        base = pair_base[p0]
        # class-agnostic Hungarian F1 (SN44 "iou" pillar); one assignment serves both thresholds
        if n == 1 or m == 1:
            vals = [float(iou[base:base + n * m].max())]
        else:
            M = iou[base:base + n * m].reshape(n, m)
            r, c = linear_sum_assignment(-M)
            vals = M[r, c].tolist()
        f1_img[ii] = sum(2.0 * sum(1 for v in vals if v >= t) / (n + m) for t in F1_IOU_THRESHOLDS) \
            / len(F1_IOU_THRESHOLDS)
        # greedy class-aware matching in confidence order (stable: ties keep box order, M-10)
        gt0 = gt_off[ii]
        matched = [False] * m
        for pi in sorted(range(n), key=lambda j: -conf[p0 + j]):
            row = cands.get(p0 + pi)
            if not row:
                continue
            best, bj = 0.0, -1
            for v, j in row:                  # ascending GT index, strict '>' keeps the lowest on equal IoU
                if v > best and not matched[j]:
                    best, bj = v, j
            if bj >= 0 and best >= thr[gt0 + bj]:
                matched[bj] = True
                tp[p0 + pi] = True

    cls_a = pa[:, 4].astype(np.int64)
    tp_a = np.asarray(tp, dtype=bool)
    order = np.lexsort((box_idx, img_of_pred, -pa[:, 5], cls_a))
    return Analysis(n_img, hi, gt_counts, f1_img, cls_a[order], img_of_pred[order], box_idx[order],
                    pa[:, 5][order], tp_a[order])


def average_precision(tp_sorted: np.ndarray, n_gt: int) -> float:
    """All-point (VOC) interpolated AP of one class from TP flags already in rank order."""
    if n_gt <= 0 or tp_sorted.size == 0:
        return 0.0
    cum = np.cumsum(tp_sorted)
    prec = cum / np.arange(1, tp_sorted.size + 1)
    env = np.maximum.accumulate(prec[::-1])[::-1]
    # every TP raises recall by 1/n_gt and is worth the best precision at or after it
    return float(env[tp_sorted].sum() / n_gt)


def fp_pillar(fp_count: float, n_images: float) -> float:
    """M-04: 100 * max(0, 1 - FPPI/10); no images -> 0 (nothing was measured)."""
    if n_images <= 0:
        return 0.0
    return 100.0 * max(0.0, 1.0 - (fp_count / n_images) / FPPI_ZERO_AT)


def _pillars_from(a: Analysis) -> dict:
    C = a.n_classes
    npos = a.gt_counts.sum(axis=0)
    starts = np.searchsorted(a.cls, np.arange(C + 1), side="left")
    per_class: dict[int, dict] = {}
    aps = []
    for c in range(C):
        seg = slice(starts[c], starts[c + 1])
        tpc = a.tp[seg]
        n_pred = int(tpc.size)
        n_tp = int(tpc.sum())
        n_gt = int(npos[c])
        ap = average_precision(tpc, n_gt) * 100.0 if n_gt > 0 else None
        if ap is not None:
            aps.append(ap)
        if n_gt or n_pred:
            per_class[c] = {"ap": ap, "n_gt": n_gt, "n_pred": n_pred, "tp": n_tp, "fp": n_pred - n_tp}
    tp_total = int(a.tp.sum())
    fp_total = int(a.tp.size - tp_total)
    gt_total = int(npos.sum())
    denom_p = tp_total + fp_total
    return {
        "map50": float(np.mean(aps)) if aps else 0.0,
        "fp": fp_pillar(fp_total, a.n_images),
        "precision": 100.0 * tp_total / denom_p if denom_p else 0.0,
        "recall": 100.0 * tp_total / gt_total if gt_total else 0.0,
        "f1": 100.0 * float(a.f1_img.mean()) if a.n_images else 0.0,
        "per_class": per_class,
        "fppi": fp_total / a.n_images if a.n_images else 0.0,
        "tp": tp_total,
        "fp_count": fp_total,
        "n_gt": gt_total,
        "n_pred": int(a.tp.size),
        "n_images": a.n_images,
        "classes_in_map": len(aps),
        "map_defined": bool(aps),                 # False: no class has GT -> caller makes the eval GREY (M-12)
        "precision_defined": denom_p > 0,         # M-05: shown as "-" when False
        "recall_defined": gt_total > 0,
    }


def pillars(gts: list[GtImage], preds: dict, n_classes: int) -> dict:
    """Score one entrant's predictions (`preds`: image ref -> list[PredBox]) on one eval's frozen images."""
    return analyze(gts, preds, n_classes).pillars()
