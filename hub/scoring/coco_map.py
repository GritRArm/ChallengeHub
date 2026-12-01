"""COCO mAP50-95 / mAP50, reproducing pycocotools' COCOeval(bbox) arithmetic exactly.

pycocotools is NOT imported at runtime (it is only used by the parity tests). The quirks that matter for
exact parity, all on purpose:
* boxes go through the xywh form first: the right edge is x + (x2 - x1), as COCO computes it;
* per image and class, detections are sorted by score with a stable sort and cut to 100;
* a detection takes, among the unmatched GTs whose IoU is >= min(t, 1 - 1e-10), the highest IoU, and on equal
  IoU the *last* such GT (this differs from the SN44 preset, which prefers the lowest GT index);
* precision is sampled at 101 recall points with the right-to-left running maximum;
* classes with no GT are left out; if none has GT the result is 0 with `grey=True` (M-12).
Values are returned on a 0-100 scale.
"""
from __future__ import annotations

import numpy as np

from .types import GtImage

IOU_THRS = np.linspace(0.5, 0.95, int(np.round((0.95 - 0.5) / 0.05)) + 1, endpoint=True)
REC_THRS = np.linspace(0.0, 1.0, int(np.round((1.0 - 0.0) / 0.01)) + 1, endpoint=True)
MAX_DETS = 100
_EPS = float(np.spacing(1))
_THR_CLAMPED = np.minimum(IOU_THRS, 1 - 1e-10)


def _xywh(boxes: np.ndarray) -> np.ndarray:
    out = np.empty((boxes.shape[0], 4))
    out[:, 0] = boxes[:, 0]
    out[:, 1] = boxes[:, 1]
    out[:, 2] = boxes[:, 2] - boxes[:, 0]
    out[:, 3] = boxes[:, 3] - boxes[:, 1]
    return out


def _bbox_iou(d: np.ndarray, g: np.ndarray) -> np.ndarray:
    """(n_dt, n_gt) IoU with COCO's exact operation order."""
    w = np.minimum(d[:, None, 2] + d[:, None, 0], g[None, :, 2] + g[None, :, 0]) - np.maximum(d[:, None, 0], g[None, :, 0])
    h = np.minimum(d[:, None, 3] + d[:, None, 1], g[None, :, 3] + g[None, :, 1]) - np.maximum(d[:, None, 1], g[None, :, 1])
    inter = w * h
    da = (d[:, 2] * d[:, 3])[:, None]
    ga = (g[:, 2] * g[:, 3])[None, :]
    u = da + ga - inter
    ok = (w > 0) & (h > 0)
    return np.where(ok, inter / np.where(ok, u, 1.0), 0.0)


def _match_group(ious: np.ndarray, n_gt: int) -> np.ndarray:
    """dtm[t, d] = True when detection d (already in score order) is matched at IoU threshold t."""
    n_dt = ious.shape[0]
    dtm = np.zeros((len(IOU_THRS), n_dt), dtype=bool)
    if n_dt == 0 or n_gt == 0:
        return dtm
    free = np.ones((len(IOU_THRS), n_gt), dtype=bool)
    rev = np.arange(n_gt - 1, -1, -1)
    for d in range(n_dt):
        row = ious[d]
        cand = free & (row[None, :] >= _THR_CLAMPED[:, None])
        masked = np.where(cand, row[None, :], -1.0)
        best = n_gt - 1 - np.argmax(masked[:, rev], axis=1)   # last index among equal maxima
        hit = cand.any(axis=1)
        ti = np.nonzero(hit)[0]
        dtm[ti, d] = True
        free[ti, best[ti]] = False
    return dtm


def evaluate(gts: list[GtImage], preds: dict, n_classes: int) -> dict:
    """`preds`: image ref -> list of (x1, y1, x2, y2, cls, conf). Returns map50_95, map50, per_class, grey."""
    n_img = len(gts)
    hi = n_classes
    prec = np.full((len(IOU_THRS), len(REC_THRS), hi), -1.0)
    per_cls_scores: list[list] = [[] for _ in range(hi)]   # (score, matched[T]) blocks per image, per class
    npig = np.zeros(hi, dtype=np.int64)

    for ii, g in enumerate(gts):
        gt_arr = np.asarray(g.boxes, dtype=np.float64).reshape(-1, 5)
        pr_arr = np.asarray(preds.get(g.ref) or [], dtype=np.float64).reshape(-1, 6)
        for c in range(hi):
            gsel = gt_arr[gt_arr[:, 4] == c] if gt_arr.size else gt_arr[:0]
            dsel = pr_arr[pr_arr[:, 4] == c] if pr_arr.size else pr_arr[:0]
            n_gt, n_dt = len(gsel), len(dsel)
            npig[c] += n_gt
            if n_gt == 0 and n_dt == 0:
                continue
            order = np.argsort(-dsel[:, 5], kind="mergesort")[:MAX_DETS]
            dsel = dsel[order]
            if n_gt and len(dsel):
                ious = _bbox_iou(_xywh(dsel), _xywh(gsel))
            else:
                ious = np.zeros((len(dsel), n_gt))
            dtm = _match_group(ious, n_gt)
            per_cls_scores[c].append((dsel[:, 5], dtm))

    for c in range(hi):
        if npig[c] == 0 or not per_cls_scores[c]:
            if npig[c] > 0:
                prec[:, :, c] = 0.0     # GT exists but nothing was predicted: AP 0, still counted
            continue
        scores = np.concatenate([s for s, _ in per_cls_scores[c]])
        dtm_all = np.concatenate([m for _, m in per_cls_scores[c]], axis=1)
        inds = np.argsort(-scores, kind="mergesort")
        dtm_all = dtm_all[:, inds]
        tps = dtm_all
        fps = ~dtm_all
        tp_sum = np.cumsum(tps, axis=1).astype(float)
        fp_sum = np.cumsum(fps, axis=1).astype(float)
        nd = tp_sum.shape[1]
        for t in range(len(IOU_THRS)):
            tp, fp = tp_sum[t], fp_sum[t]
            rc = tp / npig[c]
            pr = (tp / (fp + tp + _EPS)).tolist()
            q = np.zeros(len(REC_THRS))
            for i in range(nd - 1, 0, -1):
                if pr[i] > pr[i - 1]:
                    pr[i - 1] = pr[i]
            idx = np.searchsorted(rc, REC_THRS, side="left")
            for ri, pi in enumerate(idx):
                if pi >= nd:
                    break
                q[ri] = pr[pi]
            prec[t, :, c] = q

    valid = prec > -1
    per_class = {}
    for c in range(hi):
        if npig[c] > 0:
            per_class[c] = {"ap50_95": float(prec[:, :, c].mean()) * 100.0,
                            "ap50": float(prec[0, :, c].mean()) * 100.0, "n_gt": int(npig[c])}
    if not valid.any():
        return {"map50_95": 0.0, "map50": 0.0, "per_class": per_class, "grey": True, "n_images": n_img}
    s_all = prec[valid]
    s_50 = prec[0][valid[0]]
    return {"map50_95": float(np.mean(s_all)) * 100.0, "map50": float(np.mean(s_50)) * 100.0,
            "per_class": per_class, "grey": False, "n_images": n_img}
