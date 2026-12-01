"""Per-image bootstrap confidence interval for the final score (M-15).

The images of the eval are resampled with replacement (B = 1000, fixed seed, so the interval never flickers)
and the *whole* pipeline is re-evaluated on each resample. Hidden below 30 images (returns None).

Why it is fast for the SN44 preset: matching a prediction to a GT never crosses images, so the TP/FP flag of
each prediction is computed once (`sn44.analyze`). A resample only changes how many times each image appears:
a prediction is replicated `count[image]` times, GT counts are scaled the same way, and AP / FPPI / precision /
recall / F1 are recomputed with numpy on the replicated arrays. Equal-confidence copies sit next to each other
(rank order: conf, original image, box, copy), which is the same order the main score uses when every
multiplicity is 1.
"""
from __future__ import annotations

import numpy as np

from . import coco_map, sn44
from .compose import check_weights
from .types import GtImage

MIN_IMAGES = 30
DEFAULT_B = 1000


def _interval(values: np.ndarray, level: float) -> tuple[float, float]:
    a = (1.0 - level) / 2.0 * 100.0
    lo, hi = np.percentile(values, [a, 100.0 - a])
    return float(lo), float(hi)


def _counts(n: int, b: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(b, n))
    out = np.zeros((b, n), dtype=np.int64)
    for s in range(b):
        out[s] = np.bincount(idx[s], minlength=n)
    return out


def ci(per_image, b: int = DEFAULT_B, seed: int = 0, level: float = 0.95) -> tuple[float, float] | None:
    """CI of the mean of per-image values (for statistics that really are per-image means)."""
    x = np.asarray(per_image, dtype=np.float64)
    n = x.size
    if n < MIN_IMAGES:
        return None
    counts = _counts(n, b, seed)
    return _interval(counts @ x / n, level)


def statistically_tied(a: tuple | None, b: tuple | None) -> bool:
    """M-15: overlapping intervals are shown as "statistically tied"."""
    return a is not None and b is not None and a[0] <= b[1] and b[0] <= a[1]


def _sn44_samples(an: sn44.Analysis, counts: np.ndarray, weights: dict) -> dict[str, np.ndarray]:
    b, n = counts.shape
    C = an.n_classes
    N = an.cls.size
    need = {k for k, w in weights.items() if w > 0}
    out = {k: np.zeros(b) for k in need}
    want_ap = "map50" in need
    for s in range(b):
        m = counts[s]
        w = m[an.img]
        idx = np.repeat(np.arange(N), w)
        tp_e = an.tp[idx]
        n_tp = int(tp_e.sum())
        n_pred = int(idx.size)
        if "fp" in need:
            out["fp"][s] = sn44.fp_pillar(n_pred - n_tp, n)
        if "precision" in need:
            out["precision"][s] = 100.0 * n_tp / n_pred if n_pred else 0.0
        if "recall" in need:
            gt_total = int(m @ an.gt_counts.sum(axis=1))
            out["recall"][s] = 100.0 * n_tp / gt_total if gt_total else 0.0
        if "f1" in need:
            out["f1"][s] = 100.0 * float(m @ an.f1_img) / n
        if want_ap:
            npos = m @ an.gt_counts
            cls_e = an.cls[idx]
            ap = np.zeros(C)
            if idx.size:
                per_cls = np.bincount(cls_e, minlength=C)
                starts = np.concatenate(([0], np.cumsum(per_cls)[:-1]))
                cum = np.cumsum(tp_e)
                before = np.concatenate(([0], cum))[starts]
                k = np.arange(idx.size) - starts[cls_e] + 1
                prec = (cum - before[cls_e]) / k
                off = (C - cls_e) * 2.0           # later classes sit lower, so the running max cannot leak
                env = np.maximum.accumulate((prec + off)[::-1])[::-1] - off
                num = np.bincount(cls_e[tp_e], weights=env[tp_e], minlength=C)
                np.divide(num, npos, out=ap, where=npos > 0)
            valid = npos > 0
            out["map50"][s] = 100.0 * float(ap[valid].mean()) if valid.any() else 0.0
    return out


def _coco_samples(gts: list[GtImage], preds: dict, n_classes: int, counts: np.ndarray,
                  weights: dict) -> dict[str, np.ndarray]:
    b = counts.shape[0]
    keys = [k for k, w in weights.items() if w > 0]
    out = {k: np.zeros(b) for k in keys}
    for s in range(b):
        g2: list[GtImage] = []
        p2: dict = {}
        for i, c in enumerate(counts[s]):
            for j in range(int(c)):
                ref = f"{gts[i].ref}#{j}"
                g2.append(GtImage(ref, gts[i].w, gts[i].h, gts[i].boxes))
                p2[ref] = preds.get(gts[i].ref) or []
        r = coco_map.evaluate(g2, p2, n_classes)
        for k in keys:
            out[k][s] = r[k]
    return out


def score_ci(gts: list[GtImage], preds: dict, n_classes: int, *, weights: dict, theta: float,
             beta: float = 1.0, floor: float = 0.0, preset: str = "sn44", b: int = DEFAULT_B,
             seed: int = 0, level: float = 0.95) -> tuple[float, float] | None:
    """95% interval of the final `after` score; None below 30 images. `preset` is "sn44" or "coco"."""
    check_weights(weights)
    n = len(gts)
    if n < MIN_IMAGES:
        return None
    counts = _counts(n, b, seed)
    if preset == "sn44":
        pill = _sn44_samples(sn44.analyze(gts, preds, n_classes), counts, weights)
    elif preset == "coco":
        pill = _coco_samples(gts, preds, n_classes, counts, weights)
    else:
        raise ValueError(f"unknown preset {preset!r}")
    raw = np.zeros(b)
    for k, w in weights.items():
        if w > 0:
            raw += w * pill[k]
    after = beta * np.maximum(np.maximum(raw - theta, 0.0), floor)
    return _interval(after, level)
