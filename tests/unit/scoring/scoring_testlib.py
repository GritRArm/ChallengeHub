"""Shared helpers for the scoring tests: random scenes and a plain reference implementation."""
from __future__ import annotations

import random

from hub.scoring.types import GtBox, GtImage, PredBox


def rand_box(rng: random.Random, w: int, h: int, *, integer: bool, min_side: float = 2.0):
    bw = rng.uniform(min_side, w * rng.choice([0.05, 0.2, 0.6]))
    bh = rng.uniform(min_side, h * rng.choice([0.05, 0.2, 0.6]))
    x1 = rng.uniform(0, max(0.0, w - bw))
    y1 = rng.uniform(0, max(0.0, h - bh))
    if integer:
        x1, y1, bw, bh = int(x1), int(y1), max(1, int(bw)), max(1, int(bh))
    return float(x1), float(y1), float(min(w, x1 + bw)), float(min(h, y1 + bh))


def jitter(rng: random.Random, box, w: int, h: int, amount: float):
    x1, y1, x2, y2 = box
    bw, bh = x2 - x1, y2 - y1
    nx1 = min(max(0.0, x1 + rng.uniform(-amount, amount) * bw), w - 1.0)
    ny1 = min(max(0.0, y1 + rng.uniform(-amount, amount) * bh), h - 1.0)
    nx2 = min(float(w), max(nx1 + 1.0, x2 + rng.uniform(-amount, amount) * bw))
    ny2 = min(float(h), max(ny1 + 1.0, y2 + rng.uniform(-amount, amount) * bh))
    return nx1, ny1, nx2, ny2


def random_scene(seed: int, *, n_images=None, n_classes=None, many: bool = False):
    """Return (gts, preds, n_classes). Predictions are noisy copies of GT plus junk, duplicates, tied scores."""
    rng = random.Random(seed)
    n_classes = n_classes or rng.randint(1, 6)
    n_images = n_images if n_images is not None else rng.randint(1, 8)
    integer = rng.random() < 0.5
    tie_scores = rng.random() < 0.4
    gts, preds = [], {}
    for i in range(n_images):
        w, h = rng.choice([(640, 480), (320, 240), (1920, 1080), (100, 100), (777, 513)])
        n_gt = 0 if rng.random() < 0.15 else rng.randint(1, 10)
        boxes = []
        for _ in range(n_gt):
            b = rand_box(rng, w, h, integer=integer)
            boxes.append(GtBox(*b, rng.randrange(n_classes)))
        gts.append(GtImage(f"img{i}", w, h, boxes))
        plist = []
        if rng.random() > 0.15:
            for g in boxes:
                for _ in range(rng.choice([0, 1, 1, 1, 2])):          # 2 = duplicate detections
                    jit = rng.choice([0.0, 0.02, 0.1, 0.3])
                    bb = jitter(rng, g[:4], w, h, jit) if jit else g[:4]
                    cls = g.cls if rng.random() < 0.85 else rng.randrange(n_classes)
                    plist.append((bb, cls))
            for _ in range(rng.randint(0, 6)):                        # junk
                plist.append((rand_box(rng, w, h, integer=integer), rng.randrange(n_classes)))
            if many and i == 0:
                c = rng.randrange(n_classes)
                for _ in range(rng.randint(110, 200)):
                    plist.append((rand_box(rng, w, h, integer=integer), c))
        pbs = []
        for bb, cls in plist:
            conf = rng.choice([0.1, 0.5, 0.9, 1.0]) if tie_scores else rng.random()
            pbs.append(PredBox(*bb, cls, conf))
        rng.shuffle(pbs)
        preds[f"img{i}"] = pbs
    return gts, preds, n_classes


def reference_ap(tp_flags, n_gt):
    """Textbook VOC all-point AP from TP flags in rank order (independent of hub.scoring.sn44)."""
    if n_gt == 0 or not tp_flags:
        return 0.0
    cum_tp = cum_fp = 0
    rec, prec = [], []
    for f in tp_flags:
        cum_tp += f
        cum_fp += 1 - f
        rec.append(cum_tp / n_gt)
        prec.append(cum_tp / (cum_tp + cum_fp))
    mrec = [0.0] + rec + [1.0]
    mpre = [0.0] + prec + [0.0]
    for i in range(len(mpre) - 2, -1, -1):
        mpre[i] = max(mpre[i], mpre[i + 1])
    return sum((mrec[i + 1] - mrec[i]) * mpre[i + 1] for i in range(len(mrec) - 1))
