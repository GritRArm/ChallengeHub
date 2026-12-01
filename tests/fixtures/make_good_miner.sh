#!/usr/bin/env bash
# Regenerate the "good" test miners: the student kit template + a COCO-pretrained ONNX.
#   tests/fixtures/miners/good/yolo11n.onnx      raw output (1, 84, 8400)   ~10.7 MB  (kept in git)
#   tests/fixtures/miners/good_e2e/yolo26n.onnx  end-to-end (1, 300, 6)     ~9.9 MB   (generated, gitignore it)
# Needs internet once (pip + weights download) and ~3 GB of disk for the throwaway export venv.
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
venv="$root/.tools/export-venv"
work="$root/.tools/export-work"
if [ ! -x "$venv/bin/python" ]; then
  uv venv "$venv" --python 3.12
  uv pip install --python "$venv/bin/python" ultralytics onnx onnxslim onnxruntime
fi
mkdir -p "$work/e2e" && cd "$work"
"$venv/bin/python" - <<'PY'
from ultralytics import YOLO
# imgsz 640, static shape, simplified, opset 17 (supported by the pinned onnxruntime 1.32).
YOLO("yolo11n.pt").export(format="onnx", imgsz=640, dynamic=False, simplify=True, opset=17)
import os; os.chdir("e2e")
# YOLO26 only gives the NMS-free (1, 300, 6) layout when end2end=True is asked for explicitly.
YOLO("../yolo26n.pt" if os.path.exists("../yolo26n.pt") else "yolo26n.pt").export(
    format="onnx", imgsz=640, dynamic=False, simplify=True, opset=17, end2end=True)
PY
for d in good good_e2e; do mkdir -p "$root/tests/fixtures/miners/$d"; cp "$root/student_kit/miner.py" "$root/tests/fixtures/miners/$d/miner.py"; done
cp "$work/yolo11n.onnx" "$root/tests/fixtures/miners/good/yolo11n.onnx"
cp "$work/e2e/yolo26n.onnx" "$root/tests/fixtures/miners/good_e2e/yolo26n.onnx"
ls -la "$root/tests/fixtures/miners/good" "$root/tests/fixtures/miners/good_e2e"
