"""Check your miner on your own PC, offline, and get the same score the board would give on the sample set.

Usage (from the folder with your miner.py and .onnx):

    python local_check.py --sample fruit-2026-sample.zip
    python local_check.py --sample fruit-2026-sample.zip --miner path/to/your/repo --show 3

Download the sample zip from the challenge page ("Student kit → Sample set"). It contains the sample images,
their labels, the class list (data.yaml) and the scoring settings (settings.json).

What it does:
  1. loads your Miner exactly like the sandbox (class Miner(path); predict_batch([image], 0, 0))
  2. feeds each image as BGR uint8 (H, W, 3), one at a time, timing each call
  3. checks your output format (same rules as the hub) and scores it with the hub's own scoring code
  4. prints per-image TP / FP / FN, the pillars, raw → after, latency p95 vs the limit, and warnings
     (missing confidence, class ids that look shifted by one, too many boxes)
Your code runs normally here (not in a sandbox) — it is your own code. The hub's timing is on its CPU cores, so
your local latency is only a hint.
"""
from __future__ import annotations

import argparse
import importlib.util
import io
import json
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
try:                                          # inside the student kit the scoring code is vendored
    from chub_scoring import compose, coco_map, latency, parse, sn44
    from chub_scoring.types import GtImage
except ImportError:                           # in the hub repo (developers)
    sys.path.insert(0, str(HERE.parent))
    from hub.scoring import compose, coco_map, latency, parse, sn44
    from hub.scoring.types import GtImage

import numpy as np

try:
    import cv2
except ImportError:
    sys.exit("opencv-python-headless is missing. Use the portable Python in the student kit.")


def load_sample(path: Path):
    z = zipfile.ZipFile(path)
    settings = json.loads(z.read("settings.json"))
    names = sorted(n for n in z.namelist() if n.startswith("images/") and n.endswith(".jpg"))
    items = []
    for n in names:
        data = z.read(n)
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        h, w = img.shape[:2]
        lab = n.replace("images/", "labels/").rsplit(".", 1)[0] + ".txt"
        boxes = []
        for line in z.read(lab).decode().splitlines() if lab in z.namelist() else []:
            p = line.split()
            if len(p) != 5:
                continue
            c, cx, cy, bw, bh = int(p[0]), *map(float, p[1:])
            boxes.append(((cx - bw / 2) * w, (cy - bh / 2) * h, (cx + bw / 2) * w, (cy + bh / 2) * h, c))
        items.append((Path(n).stem, img, GtImage(ref=Path(n).stem, w=w, h=h, boxes=boxes)))
    return settings, items


def load_miner(repo: Path):
    spec = importlib.util.spec_from_file_location("miner", repo / "miner.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["miner"] = mod
    spec.loader.exec_module(mod)
    return mod.Miner(repo)


def to_dict(r):
    if hasattr(r, "model_dump"):
        return r.model_dump()
    if hasattr(r, "dict"):
        return r.dict()
    return dict(r)


def shifted_hint(gts, preds, n_classes) -> str | None:
    """If moving every class id by ±1 gives clearly more matches, the class order is probably wrong."""
    def tp_with(shift):
        moved = {k: [(b[0], b[1], b[2], b[3], b[4] + shift, b[5]) for b in v if 0 <= b[4] + shift < n_classes]
                 for k, v in preds.items()}
        a = sn44.analyze(gts, moved, n_classes)
        return int(a.tp.sum())
    base = tp_with(0)
    for s in (-1, 1):
        if tp_with(s) > max(2, base * 2):
            return f"class ids look shifted by {s:+d} — check your class order against data.yaml"
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Score your miner on the challenge sample set, offline.")
    ap.add_argument("--sample", required=True, type=Path, help="sample zip downloaded from the challenge page")
    ap.add_argument("--miner", type=Path, default=Path("."), help="folder with miner.py and your .onnx")
    ap.add_argument("--show", type=int, default=0, help="print the boxes of the first N images")
    a = ap.parse_args(argv)
    settings, items = load_sample(a.sample)
    n_classes = len(settings["classes"])
    print(f"Challenge {settings['challenge']}: {len(items)} sample images, {n_classes} classes, preset "
          f"{settings['preset']}")
    t0 = time.perf_counter()
    miner = load_miner(a.miner.resolve())
    print(f"Miner loaded in {(time.perf_counter() - t0) * 1000:.0f} ms")
    preds, ms, warnings = {}, [], []
    gts = []
    for ref, img, gt in items:
        t = time.perf_counter()
        out = miner.predict_batch(batch_images=[img], offset=0, n_keypoints=0)
        ms.append((time.perf_counter() - t) * 1000)
        if not isinstance(out, list) or len(out) != 1:
            print(f"  {ref}: BAD OUTPUT — predict_batch must return a list with exactly one result")
            return 2
        p = parse.parse_frame(to_dict(out[0]), gt.w, gt.h, n_classes, settings["max_boxes"], expected_frame_id=0)
        if p.structural_error:
            print(f"  {ref}: BAD OUTPUT at {p.structural_error}")
            return 2
        if p.conf_missing:
            warnings.append(f"{ref}: {p.conf_missing} boxes have no conf (counted as 1.0)")
        if p.bad_class:
            warnings.append(f"{ref}: {p.bad_class} boxes have a class id outside 0..{n_classes - 1} (dropped)")
        if p.truncated:
            warnings.append(f"{ref}: {p.truncated} boxes over the limit of {settings['max_boxes']} (dropped)")
        preds[ref] = list(p.boxes)
        gts.append(gt)
    if settings["preset"] == "coco":
        cm = coco_map.evaluate(gts, preds, n_classes)
        sp = sn44.pillars(gts, preds, n_classes)
        pillars = {"map50_95": cm["map50_95"], "map50": cm["map50"], "fp": sp["fp"], "precision": sp["precision"],
                   "recall": sp["recall"], "f1": sp["f1"]}
    else:
        sp = sn44.pillars(gts, preds, n_classes)
        pillars = {k: sp[k] for k in ("map50", "fp", "precision", "recall", "f1")}
    raw, after = compose.score(pillars, settings["weights"], settings["theta"], settings["beta"], settings["floor"])
    print("\nPer image (TP / FP / FN):")
    for gt in gts:
        a1 = sn44.analyze([gt], {gt.ref: preds[gt.ref]}, n_classes)
        tp = int(a1.tp.sum())
        print(f"  {gt.ref}: {tp} / {len(preds[gt.ref]) - tp} / {len(gt.boxes) - tp}")
    for i, (ref, _, gt) in enumerate(items[:a.show]):
        print(f"\n  boxes {ref}: predicted {[[round(x) for x in b[:4]] + [b[4], round(b[5], 2)] for b in preds[ref]]}")
        print(f"            ground truth {[[round(x) for x in b[:4]] + [b[4]] for b in gt.boxes]}")
    print("\nPillars: " + ", ".join(f"{k} {v:.2f}" for k, v in pillars.items()))
    print(f"Score:   {raw:.2f} → {after:.2f}   (weights {settings['weights']}, θ {settings['theta']})")
    p95 = latency.percentile(ms, settings["latency_q"], warmup=min(3, max(0, len(ms) - 1)))
    if p95 is not None:
        verdict = "OK" if p95 <= settings["latency_ms"] else "TOO SLOW"
        print(f"Latency: p{int(settings['latency_q'] * 100)} {p95:.0f} ms (limit {settings['latency_ms']:.0f} ms) "
              f"{verdict} — your PC, only a hint")
    hint = shifted_hint(gts, preds, n_classes)
    if hint:
        warnings.append(hint)
    if warnings:
        print("\nWarnings:")
        for w in warnings[:30]:
            print("  - " + w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
