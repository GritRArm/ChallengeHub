"""Challenge Hub student miner template (YOLO11 / YOLO26 ONNX).

The hub imports this file inside a locked-down container, builds `Miner(path)` once, and then calls
`predict_batch(...)` once per image. The contract is the public Bittensor SN44 / TurboVision miner interface:

    class Miner:
        def __init__(self, path_hf_repo: Path) -> None
        def predict_batch(self, batch_images, offset, n_keypoints) -> list[TVFrameResult]

What you may use here: numpy, opencv (cv2), onnxruntime, pillow, pydantic, and the standard library.
There is no network, no GPU, and the repo folder is read-only. Put your model file (*.onnx) next to this file.

Edit the three CONSTANTS below, or replace any step; the contract above is the only thing that must stay.
"""
from __future__ import annotations

import os
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
from pydantic import BaseModel

# ---- things you will want to tune -------------------------------------------------------------------------------
CONF_THRESHOLD = 0.25   # drop detections below this confidence (higher = fewer false positives, lower = more recall)
NMS_IOU = 0.45          # boxes of the same class that overlap more than this are merged (raw-output models only)
MAX_DETECTIONS = 300    # keep at most this many boxes per image


# ---- the TurboVision result types (same field names as the public SN44 example miner) ----------------------------
class BoundingBox(BaseModel):
    x1: int
    y1: int
    x2: int
    y2: int
    cls_id: int
    conf: float


class Polygon(BaseModel):
    cls_id: int
    conf: float
    points: list[tuple[int, int]]


class TVFrameResult(BaseModel):
    frame_id: int
    boxes: list[BoundingBox] | None = None
    polygons: list[Polygon] | None = None
    keypoints: list[tuple[int, int]] | None = None


# ---- pre / post processing ---------------------------------------------------------------------------------------
def letterbox(img_bgr: np.ndarray, size_hw: tuple[int, int]):
    """Resize keeping the aspect ratio and pad with grey to exactly size_hw.

    Returns (padded image, scale, (pad_x, pad_y)); the last two are needed to map boxes back to the original image.
    """
    in_h, in_w = size_hw
    h, w = img_bgr.shape[:2]
    scale = min(in_w / w, in_h / h)
    new_w, new_h = round(w * scale), round(h * scale)
    resized = cv2.resize(img_bgr, (new_w, new_h), interpolation=cv2.INTER_LINEAR) if (new_w, new_h) != (w, h) else img_bgr
    pad_x, pad_y = (in_w - new_w) / 2, (in_h - new_h) / 2
    top, left = int(round(pad_y - 0.1)), int(round(pad_x - 0.1))
    out = cv2.copyMakeBorder(resized, top, in_h - new_h - top, left, in_w - new_w - left,
                             cv2.BORDER_CONSTANT, value=(114, 114, 114))
    return out, scale, (left, top)


def decode(output: np.ndarray, conf_thr: float, nms_iou: float):
    """Turn one model output into (xyxy boxes in model-input pixels, scores, class ids). Auto-detects the format:

    * end-to-end / NMS-free (YOLO26 default export): shape (1, 300, 6), rows are [x1, y1, x2, y2, conf, cls].
    * raw (YOLO11, or YOLO26 exported without end2end): shape (1, 4+nc, 8400), columns are [cx, cy, w, h, class scores...];
      this needs confidence filtering and NMS here.
    """
    a = np.asarray(output)[0]
    if a.ndim != 2:
        raise ValueError(f"unexpected output shape {output.shape}")
    if a.shape[1] == 6 and a.shape[0] < 2000:                      # end-to-end: already filtered by the model
        keep = a[:, 4] >= conf_thr
        a = a[keep]
        return a[:, :4].astype(np.float32), a[:, 4].astype(np.float32), a[:, 5].astype(np.int64)
    if a.shape[0] < a.shape[1]:                                    # (4+nc, N) -> (N, 4+nc)
        a = a.T
    scores_all = a[:, 4:]
    cls = scores_all.argmax(1)
    conf = scores_all[np.arange(len(a)), cls]
    keep = conf >= conf_thr
    a, cls, conf = a[keep], cls[keep], conf[keep]
    if len(a) == 0:
        return np.zeros((0, 4), np.float32), np.zeros(0, np.float32), np.zeros(0, np.int64)
    cx, cy, w, h = a[:, 0], a[:, 1], a[:, 2], a[:, 3]
    xywh = np.stack([cx - w / 2, cy - h / 2, w, h], 1)
    idx = cv2.dnn.NMSBoxesBatched(xywh.tolist(), conf.tolist(), cls.tolist(), conf_thr, nms_iou)
    idx = np.asarray(idx, dtype=np.int64).reshape(-1)
    boxes = np.stack([xywh[:, 0], xywh[:, 1], xywh[:, 0] + xywh[:, 2], xywh[:, 1] + xywh[:, 3]], 1)[idx]
    return boxes.astype(np.float32), conf[idx].astype(np.float32), cls[idx].astype(np.int64)


class Miner:
    def __init__(self, path_hf_repo: Path) -> None:
        path_hf_repo = Path(path_hf_repo)
        models = sorted(path_hf_repo.glob("*.onnx"))
        if not models:
            raise FileNotFoundError("no .onnx file next to miner.py")
        # The hub sets CHUB_THREADS to the number of CPU cores you are given. Using more threads than cores only
        # makes you slower (and your latency worse), so do not hard-code a larger number.
        threads = int(os.environ.get("CHUB_THREADS") or os.cpu_count() or 1)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = threads
        opts.inter_op_num_threads = 1
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.session = ort.InferenceSession(str(models[0]), opts, providers=["CPUExecutionProvider"])
        inp = self.session.get_inputs()[0]
        self.input_name = inp.name
        h, w = inp.shape[2], inp.shape[3]
        # A fixed-size export reports ints; a dynamic export reports names such as 'height'. Images are any size
        # up to 1920 px, so letterboxing to one size (640 here) is the safe choice.
        self.size_hw = (h if isinstance(h, int) else 640, w if isinstance(w, int) else 640)

    def predict_batch(self, batch_images: list[np.ndarray], offset: int, n_keypoints: int) -> list[TVFrameResult]:
        """batch_images: BGR uint8 arrays (H, W, 3). Returns one TVFrameResult per image, frame_id = offset + position."""
        results = []
        for i, img in enumerate(batch_images):
            results.append(TVFrameResult(frame_id=offset + i, boxes=self._detect(img)))
        return results

    def _detect(self, img_bgr: np.ndarray) -> list[BoundingBox]:
        h, w = img_bgr.shape[:2]
        padded, scale, (pad_x, pad_y) = letterbox(img_bgr, self.size_hw)
        x = cv2.cvtColor(padded, cv2.COLOR_BGR2RGB)                       # models are trained on RGB
        x = np.ascontiguousarray(x.transpose(2, 0, 1)[None], dtype=np.float32) / 255.0   # NCHW, 0..1
        out = self.session.run(None, {self.input_name: x})[0]
        boxes, conf, cls = decode(out, CONF_THRESHOLD, NMS_IOU)
        order = np.argsort(-conf)[:MAX_DETECTIONS]
        result = []
        for b, c, k in zip(boxes[order], conf[order], cls[order]):
            x1 = float(np.clip((b[0] - pad_x) / scale, 0, w))             # undo the letterbox: back to original pixels
            y1 = float(np.clip((b[1] - pad_y) / scale, 0, h))
            x2 = float(np.clip((b[2] - pad_x) / scale, 0, w))
            y2 = float(np.clip((b[3] - pad_y) / scale, 0, h))
            if x2 - x1 < 1 or y2 - y1 < 1:
                continue
            result.append(BoundingBox(x1=int(x1), y1=int(y1), x2=int(round(x2)), y2=int(round(y2)),
                                      cls_id=int(k), conf=float(c)))
        return result
