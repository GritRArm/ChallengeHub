"""Test fixture miner (see tests/fixtures/miners). Optional /submission/params.json overrides PARAMS."""
import json, os, sys, time
from pathlib import Path

PARAMS = {"mode": "two"}   # two | zero | frame_id
class Miner:
    def __init__(self, path):
        p = Path(path) / "params.json"
        if p.exists(): PARAMS.update(json.loads(p.read_text()))
    def predict_batch(self, batch_images, offset, n_keypoints):
        f = {"frame_id": offset, "boxes": []}
        m = PARAMS["mode"]
        if m == "two": return [f, f]
        if m == "zero": return []
        return [{"frame_id": 7, "boxes": []}]
