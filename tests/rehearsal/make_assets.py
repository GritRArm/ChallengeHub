"""Rehearsal assets: the teacher's photo zip and 30 students' model repos (run on the dev machine, never in the LAN).

Photos: COCO128 (Ultralytics, GPL-3.0; the photos keep their COCO licences) - used ONLY for this rehearsal, never shipped
and never shown in the manuals. Four classes: person, car, chair, cup (COCO ids 0, 2, 56, 41 -> challenge ids 0..3).
Photos with none of them become negatives (empty label file).

Miners: every student starts from student_kit/miner.py (as real students do) and changes it a little, so the class
gets every outcome the hub must handle: good models of different quality, a model that forgot the class mapping,
a crash, a slow one, an empty one, an import error (fixed later), a wrong frame count, and a copy of another student.

Run: .venv/bin/python tests/rehearsal/make_assets.py <coco128 dir> <out dir>
"""
from __future__ import annotations

import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COCO, OUT = Path(sys.argv[1]), Path(sys.argv[2])
CLASSES = ["person", "car", "chair", "cup"]
COCO_TO_CH = {0: 0, 2: 1, 56: 2, 41: 3}
MODELS = {"y11": ROOT / "tests/fixtures/miners/good/yolo11n.onnx", "y26": ROOT / "tests/fixtures/miners/good_e2e/yolo26n.onnx"}


def photos_zip() -> dict:
    out = OUT / "rehearsal-photos.zip"
    stats = {"images": 0, "negatives": 0, "boxes": {c: 0 for c in CLASSES}}
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        z.writestr("data.yaml", "names:\n" + "".join(f"  {i}: {n}\n" for i, n in enumerate(CLASSES)))
        for img in sorted((COCO / "images/train2017").glob("*.jpg")):
            lab = COCO / "labels/train2017" / (img.stem + ".txt")
            lines = []
            if lab.exists():
                for ln in lab.read_text().splitlines():
                    p = ln.split()
                    if p and int(p[0]) in COCO_TO_CH:
                        lines.append(" ".join([str(COCO_TO_CH[int(p[0])])] + p[1:5]))
                        stats["boxes"][CLASSES[COCO_TO_CH[int(p[0])]]] += 1
            z.write(img, f"images/{img.name}")
            z.writestr(f"labels/{img.stem}.txt", "\n".join(lines) + ("\n" if lines else ""))   # empty file = negative
            stats["images"] += 1
            stats["negatives"] += not lines
    return stats


TEMPLATE = (ROOT / "student_kit/miner.py").read_text()


def miner(conf=0.25, nms=0.45, max_det=300, mapping=True, extra_init="", extra_pred="", frames_minus=0, imports="") -> str:
    s = TEMPLATE
    s = s.replace("CONF_THRESHOLD = 0.25", f"CONF_THRESHOLD = {conf}").replace("NMS_IOU = 0.45", f"NMS_IOU = {nms}")
    s = s.replace("MAX_DETECTIONS = 300", f"MAX_DETECTIONS = {max_det}")
    if mapping:     # what a student adds: the model knows 80 COCO classes, the challenge wants 4, numbered 0..3
        s = s.replace(f"MAX_DETECTIONS = {max_det}", f"MAX_DETECTIONS = {max_det}\nCLASS_MAP = {COCO_TO_CH!r}   # COCO id -> challenge id")
        s = s.replace("        for b, c, k in zip(boxes[order], conf[order], cls[order]):\n",
                      "        for b, c, k in zip(boxes[order], conf[order], cls[order]):\n            if int(k) not in CLASS_MAP:\n                continue\n")
        s = s.replace("cls_id=int(k), conf=float(c)", "cls_id=CLASS_MAP[int(k)], conf=float(c)")
    if imports:
        s = s.replace("import cv2\n", f"import cv2\n{imports}\n", 1)
    if extra_init:
        s = s.replace("        self.size_hw = (", f"        {extra_init}\n        self.size_hw = (", 1)
    if extra_pred:
        s = s.replace("        results = []\n        for i, img in enumerate(batch_images):\n",
                      f"        results = []\n        {extra_pred}\n        for i, img in enumerate(batch_images):\n", 1)
    if frames_minus:
        s = s.replace("        return results\n\n    def _detect", f"        return results[:-{frames_minus}]\n\n    def _detect", 1)
    assert "class Miner" in s
    return s


# name, model, miner source, what the rehearsal expects to see
STUDENTS: list[tuple[str, str, str, str]] = []
GOOD = [("y11", 0.25), ("y26", 0.25), ("y11", 0.35), ("y26", 0.35), ("y11", 0.15), ("y26", 0.15), ("y11", 0.5),
        ("y26", 0.5), ("y11", 0.65), ("y26", 0.65), ("y11", 0.3), ("y26", 0.3), ("y11", 0.4), ("y26", 0.4),
        ("y11", 0.2), ("y26", 0.2), ("y11", 0.45), ("y26", 0.45), ("y11", 0.55), ("y26", 0.55)]
NAMES = ["ana", "bao", "carla", "dev", "emre", "fatima", "goran", "hiro", "ines", "jamal", "kofi", "lea", "mateo",
         "nadia", "oskar", "pia", "quinn", "rosa", "sami", "tara", "umar", "vera", "wen", "xavi", "yara", "zane",
         "abel", "bianca", "cyrus", "dalia"]
for n, (m, c) in zip(NAMES, GOOD):
    STUDENTS.append((n, m, miner(conf=c, nms=0.45 if m == "y11" else 0.5), f"good ({m}, conf {c})"))
SPECIAL = [
    ("y11", miner(mapping=False), "forgot the class mapping: car shows as chair, chairs/cups out of range"),
    ("y11", miner(extra_init="self.n = 0", extra_pred="self.n += 1\n        if self.n == 3:\n            raise RuntimeError('boom on the third call')"),
     "crashes on image 3: RED 'crash at image'"),
    ("y11", miner(imports="import time", extra_pred="time.sleep(1.2)"), "slow: 1.2 s per image -> latency fails"),
    ("y11", miner(conf=1.01), "outputs nothing: raw = 40 = theta -> 0"),
    ("y11", miner(imports="import ultralytics  # not in the sandbox"), "import error: rejected by the load test, fixed in a second commit"),
    ("y26", miner(frames_minus=1), "returns one result too few: RED 'bad output'"),
    ("y11", None, "copy of ana's files: 'same as #N' chip (ana pushed first)"),
    ("y26", miner(conf=0.25, imports="import sys", extra_pred="print('debug', len(batch_images)); print('x' * 2000, file=sys.stderr)"),
     "prints to stdout and stderr: still scored (R-21, R-23)"),
    ("y11", miner(conf=0.25, max_det=3), "keeps only 3 boxes per image: weaker recall"),
    ("y26", miner(conf=0.05, max_det=300), "very low threshold: many false positives"),
]
ROLE = dict(zip(["nomap", "crash", "slow", "empty", "importerr", "frames", "copy", "prints", "maxdet3", "lowconf"], NAMES[len(GOOD):]))
for n, (m, src, why) in zip(NAMES[len(GOOD):], SPECIAL):
    STUDENTS.append((n, m, src if src is not None else STUDENTS[0][2], why))
assert len(STUDENTS) == 30 and len(ROLE) == 10


def repos() -> list[dict]:
    root = OUT / "repos"
    shutil.rmtree(root, ignore_errors=True)
    plan = []
    for name, model, src, why in STUDENTS:
        d = root / name
        d.mkdir(parents=True)
        (d / "miner.py").write_text(src)
        shutil.copy(MODELS[STUDENTS[0][1]] if name == ROLE["copy"] else MODELS[model], d / "model.onnx")   # the copier: ana's exact files
        (d / "README.md").write_text(f"# {name}'s model\n\n{why}\n")
        plan.append({"student": name, "model": model, "expect": why, "role": next((r for r, v in ROLE.items() if v == name), "good")})
    fixed = OUT / "repos-fixed" / ROLE["importerr"]                             # the import-error student's second try
    shutil.rmtree(fixed.parent, ignore_errors=True)
    fixed.mkdir(parents=True)
    (fixed / "miner.py").write_text(miner(conf=0.3))
    shutil.copy(MODELS["y11"], fixed / "model.onnx")
    return plan


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    s = photos_zip()
    plan = repos()
    (OUT / "plan.json").write_text(json.dumps({"classes": CLASSES, "photos": s, "students": plan}, indent=1))
    print(json.dumps(s), len(plan), "students")
