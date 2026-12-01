"""Per-image TP / FP / FN marking for the eval gallery (display only; the score comes from hub.scoring).

Same rule as the SN44 pillar: per image, predictions in confidence order (stable on ties, M-10) greedily take
the best-IoU unmatched GT of the same class (lowest GT index on equal IoU, M-11); a match is a TP when the IoU
reaches that GT's size-adaptive threshold. Unmatched GT boxes are FN. A unit test cross-checks the TP count
against hub.scoring.sn44.analyze so the pictures always agree with the score.
"""
from __future__ import annotations

from .scoring.sn44 import adaptive_iou_threshold
from .scoring.types import GtImage


def _iou(a, b) -> float:
    ix1, iy1, ix2, iy2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def mark(gt: GtImage, preds: list) -> dict:
    """{"pred": [{x1,y1,x2,y2,cls,conf,tp,iou}], "gt": [{x1,y1,x2,y2,cls,matched}], "tp","fp","fn"}"""
    area = float(gt.w * gt.h) or 1.0
    thr = [float(adaptive_iou_threshold(((g[2] - g[0]) * (g[3] - g[1])) / area)) for g in gt.boxes]
    matched = [False] * len(gt.boxes)
    order = sorted(range(len(preds)), key=lambda j: -preds[j][5])
    out_p = [None] * len(preds)
    for j in order:
        p = preds[j]
        best, bj = 0.0, -1
        for gi, g in enumerate(gt.boxes):
            if g[4] != p[4] or matched[gi]:
                continue
            v = _iou(p, g)
            if v > best:
                best, bj = v, gi
        tp = bj >= 0 and best >= thr[bj]
        if tp:
            matched[bj] = True
        out_p[j] = {"x1": p[0], "y1": p[1], "x2": p[2], "y2": p[3], "cls": int(p[4]), "conf": round(float(p[5]), 4),
                    "tp": bool(tp), "iou": round(best, 3) if bj >= 0 else 0.0}
    out_g = [{"x1": g[0], "y1": g[1], "x2": g[2], "y2": g[3], "cls": int(g[4]), "matched": matched[i]}
             for i, g in enumerate(gt.boxes)]
    tp = sum(1 for p in out_p if p["tp"])
    return {"pred": out_p, "gt": out_g, "tp": tp, "fp": len(preds) - tp, "fn": len(gt.boxes) - tp}
