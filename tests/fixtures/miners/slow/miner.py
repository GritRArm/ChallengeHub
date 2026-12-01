"""Test fixture miner (see tests/fixtures/miners). Optional /submission/params.json overrides PARAMS."""
import json, os, sys, time
from pathlib import Path

PARAMS = {"sleep_ms": 100, "init_sleep_ms": 0}
class Miner:
    def __init__(self, path):
        p = Path(path) / "params.json"
        if p.exists(): PARAMS.update(json.loads(p.read_text()))
        time.sleep(PARAMS["init_sleep_ms"] / 1000)
    def predict_batch(self, batch_images, offset, n_keypoints):
        time.sleep(PARAMS["sleep_ms"] / 1000)
        return [{"frame_id": offset, "boxes": [{"x1": 1, "y1": 2, "x2": 30, "y2": 40, "cls_id": 0, "conf": 0.9}]}]
