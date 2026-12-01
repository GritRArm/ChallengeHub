"""Box geometry for labels: cleaning (D-43), QA warnings (D-44), hard checks at review (I-18) and
dihedral transforms (the "flip" option of D-10).

Boxes are dicts {"k": class_key, "x1", "y1", "x2", "y2"} with coordinates normalized to [0, 1] of the stored
(normalized) image, so they stay valid at any display size. Pixel boxes are produced only for scoring
(`store.eval_gt`).
"""
from __future__ import annotations

import math
from typing import Any

from ..webutil import ApiError

MAX_BOXES = 1000
MIN_PX = 2                    # D-27, I-18: smaller than this is not a usable box
TINY_PX = 8                   # D-44: QA warning below this
DUP_IOU = 0.9                 # D-44


def _num(v: Any) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    f = float(v)
    return f if math.isfinite(f) else None


def iou(a: dict, b: dict) -> float:
    iw = min(a["x2"], b["x2"]) - max(a["x1"], b["x1"])
    ih = min(a["y2"], b["y2"]) - max(a["y1"], b["y1"])
    if iw <= 0 or ih <= 0:
        return 0.0
    inter = iw * ih
    ua = (a["x2"] - a["x1"]) * (a["y2"] - a["y1"]) + (b["x2"] - b["x1"]) * (b["y2"] - b["y1"]) - inter
    return inter / ua if ua > 0 else 0.0


def clean_boxes(raw: Any, key_ok=None) -> tuple[list[dict], list[dict]]:
    """Validate and clean boxes sent by a person or a parser. Returns (boxes, warnings).

    * wrong shape, non-finite numbers, or an unknown class key (when `key_ok` is given) → ApiError("bad_box", index)
    * x1>x2 / y1>y2 are swapped (drawn right-to-left)
    * partly outside [0,1] → clipped with a warning; fully outside or empty after clipping → dropped (D-43)
    Warnings are {"i": index in the input, "code": ...}."""
    if not isinstance(raw, list):
        raise ApiError("bad_boxes", 400)
    if len(raw) > MAX_BOXES:
        raise ApiError("too_many_boxes", 400, max=MAX_BOXES)
    out, warns = [], []
    for i, b in enumerate(raw):
        if not isinstance(b, dict) or not isinstance(b.get("k"), str) or not b["k"] or len(b["k"]) > 64:
            raise ApiError("bad_box", 400, index=i)
        vals = [_num(b.get(c)) for c in ("x1", "y1", "x2", "y2")]
        if any(v is None for v in vals):
            raise ApiError("bad_box", 400, index=i)
        if key_ok is not None and not key_ok(b["k"]):
            raise ApiError("unknown_class", 400, index=i, key=b["k"])
        x1, y1, x2, y2 = min(vals[0], vals[2]), min(vals[1], vals[3]), max(vals[0], vals[2]), max(vals[1], vals[3])
        if x2 <= 0 or y2 <= 0 or x1 >= 1 or y1 >= 1:
            warns.append({"i": i, "code": "dropped_outside"})
            continue
        if x1 < 0 or y1 < 0 or x2 > 1 or y2 > 1:
            warns.append({"i": i, "code": "clipped"})
        x1, y1, x2, y2 = max(0.0, x1), max(0.0, y1), min(1.0, x2), min(1.0, y2)
        if x2 <= x1 or y2 <= y1:
            warns.append({"i": i, "code": "dropped_empty"})
            continue
        out.append({"k": b["k"], "x1": round(x1, 6), "y1": round(y1, 6), "x2": round(x2, 6), "y2": round(y2, 6)})
    return out, warns


def qa_warnings(boxes: list[dict], w: int, h: int) -> list[dict]:
    """D-44: duplicates, tiny boxes, boxes that cannot be scored. Indices refer to `boxes`."""
    out = []
    for i, b in enumerate(boxes):
        pw, ph = (b["x2"] - b["x1"]) * w, (b["y2"] - b["y1"]) * h
        if min(pw, ph) < MIN_PX:
            out.append({"i": i, "code": "too_small"})
        elif min(pw, ph) < TINY_PX:
            out.append({"i": i, "code": "tiny_box"})
        for j in range(i):
            v = iou(boxes[j], b)
            if v >= DUP_IOU:
                out.append({"i": i, "j": j, "code": "duplicate_box" if boxes[j]["k"] == b["k"] else "conflicting_classes"})
    return out


def bad_indices(boxes: list[dict], w: int, h: int) -> list[int]:
    """I-18: boxes that must block review (not finite, outside [0,1], empty, under 2 px)."""
    bad = []
    for i, b in enumerate(boxes):
        v = [_num(b.get(c)) for c in ("x1", "y1", "x2", "y2")]
        if any(x is None for x in v):
            bad.append(i)
            continue
        x1, y1, x2, y2 = v
        if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1) or (x2 - x1) * w < MIN_PX or (y2 - y1) * h < MIN_PX:
            bad.append(i)
    return bad


# (x, y) -> new (x, y), y axis down. Same meaning as Pillow's Transpose names (verified in the tests).
_OPS = {
    "flip_h": lambda x, y: (1 - x, y),
    "flip_v": lambda x, y: (x, 1 - y),
    "rot90": lambda x, y: (1 - y, x),            # clockwise
    "rot180": lambda x, y: (1 - x, 1 - y),
    "rot270": lambda x, y: (y, 1 - x),           # counter-clockwise 90
    "transpose": lambda x, y: (y, x),
    "transverse": lambda x, y: (1 - y, 1 - x),
}
# EXIF orientation value -> the operation that turns the raw picture into the displayed one (Pillow's table)
EXIF_OP = {2: "flip_h", 3: "rot180", 4: "flip_v", 5: "transpose", 6: "rot90", 7: "transverse", 8: "rot270"}
OPS = tuple(_OPS) + ("exif",)


def transform(boxes: list[dict], op: str, exif_orientation: int = 1) -> list[dict]:
    if op == "exif":
        op = EXIF_OP.get(exif_orientation, "")
        if not op:
            return [dict(b) for b in boxes]
    f = _OPS.get(op)
    if f is None:
        raise ApiError("bad_op", 400)
    out = []
    for b in boxes:
        ax, ay = f(b["x1"], b["y1"])
        bx, by = f(b["x2"], b["y2"])
        out.append({"k": b["k"], "x1": round(min(ax, bx), 6), "y1": round(min(ay, by), 6),
                    "x2": round(max(ax, bx), 6), "y2": round(max(ay, by), 6)})
    return out
