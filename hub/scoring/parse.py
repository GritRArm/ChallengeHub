"""Turn one raw miner frame into clean boxes (R-11 ... R-20).

Two kinds of problems are kept apart on purpose:
* structural problems (wrong container, wrong types, missing keys) mean the miner broke the contract. The
  caller turns `structural_error` into RED "bad output: <path>" (R-11, R-12);
* value problems (NaN, swapped corners, odd class ids...) only cost the miner that one box. They are counted
  so the preflight can warn, but never fail the run (R-13 ... R-18).
"""
from __future__ import annotations

import math
import numbers

from .types import Parsed, PredBox

COORD_KEYS = ("x1", "y1", "x2", "y2")


def _is_number(v) -> bool:
    return isinstance(v, numbers.Real) and not isinstance(v, bool)


def _to_float(v) -> float:
    """float(v), mapping absurdly large ints to inf so they land in the 'non-finite' bucket."""
    try:
        return float(v)
    except OverflowError:
        return math.inf


def _class_id(v, n_classes: int) -> int | None:
    """R-16: ints and integral floats (1.0) pass; bool, strings, 1.5, out-of-range are 'bad class'."""
    if isinstance(v, bool) or not isinstance(v, numbers.Real):
        return None
    if isinstance(v, numbers.Integral):
        c = int(v)
    else:
        f = float(v)
        if not math.isfinite(f) or not f.is_integer():
            return None
        c = int(f)
    return c if 0 <= c < n_classes else None


def parse_frame(raw, w: int, h: int, n_classes: int, max_boxes: int,
                expected_frame_id=None) -> Parsed:
    """Parse the miner's frame dict ``{"frame_id": .., "boxes": [{x1,y1,x2,y2,cls_id,conf}, ..], ...}``.

    Extra keys, polygons and keypoints are ignored (R-20). `expected_frame_id` is optional: pass the id the
    harness sent, and a mismatch becomes a structural error (R-11).
    """
    out = Parsed()
    if not isinstance(raw, dict):
        out.structural_error = "frame"
        return out
    if expected_frame_id is not None and raw.get("frame_id") != expected_frame_id:
        out.structural_error = "frame_id"
        return out
    boxes = raw.get("boxes")
    if not isinstance(boxes, (list, tuple)):
        out.structural_error = "boxes"
        return out

    kept: list[tuple[int, PredBox]] = []   # (original position, box)
    out.n_raw = len(boxes)
    for i, b in enumerate(boxes):
        if not isinstance(b, dict):
            out.structural_error = f"boxes[{i}]"
            return out
        for key in (*COORD_KEYS, "cls_id"):
            if key not in b:
                out.structural_error = f"boxes[{i}].{key}"
                return out
        for key in COORD_KEYS:
            if not _is_number(b[key]):
                out.structural_error = f"boxes[{i}].{key}"
                return out
        conf_raw = b.get("conf")
        if conf_raw is not None and not _is_number(conf_raw):
            out.structural_error = f"boxes[{i}].conf"
            return out

        x1, y1, x2, y2 = (_to_float(b[k]) for k in COORD_KEYS)
        if not all(math.isfinite(v) for v in (x1, y1, x2, y2)):
            out.nonfinite += 1
            continue
        if x2 < x1 or y2 < y1:
            out.swapped += 1
            continue
        if x2 == x1 or y2 == y1:
            out.zero_area += 1
            continue
        cx1, cy1, cx2, cy2 = max(0.0, x1), max(0.0, y1), min(float(w), x2), min(float(h), y2)
        if cx2 <= cx1 or cy2 <= cy1:
            out.zero_area += 1
            continue
        if (cx1, cy1, cx2, cy2) != (x1, y1, x2, y2):
            out.clipped += 1

        cls = _class_id(b["cls_id"], n_classes)
        if cls is None:
            out.bad_class += 1
            continue

        if conf_raw is None:
            conf = 1.0
            out.conf_missing += 1
        else:
            conf = _to_float(conf_raw)
            if not math.isfinite(conf):
                out.bad_conf += 1
                continue
        kept.append((i, PredBox(cx1, cy1, cx2, cy2, cls, conf)))

    if max_boxes >= 0 and len(kept) > max_boxes:
        # keep the most confident; ties keep the earlier box (same order rule as M-10)
        top = sorted(kept, key=lambda t: (-t[1].conf, t[0]))[:max_boxes]
        out.truncated = len(kept) - max_boxes
        kept = sorted(top, key=lambda t: t[0])
    out.boxes = [bx for _, bx in kept]
    return out
