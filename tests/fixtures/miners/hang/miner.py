"""Test fixture miner (see tests/fixtures/miners). Optional /submission/params.json overrides PARAMS."""
import json, os, sys, time
from pathlib import Path

PARAMS = {"at": 0}
class Miner:
    def __init__(self, path):
        self.n = 0
        p = Path(path) / "params.json"
        if p.exists(): PARAMS.update(json.loads(p.read_text()))
    def predict_batch(self, batch_images, offset, n_keypoints):
        self.n += 1
        if self.n - 1 == PARAMS["at"]:
            while True: time.sleep(60)
        return [{"frame_id": offset, "boxes": []}]
