"""Test fixture miner (see tests/fixtures/miners). Optional /submission/params.json overrides PARAMS."""
import json, os, sys, time
from pathlib import Path

import random
class Miner:
    def __init__(self, path): pass
    def predict_batch(self, batch_images, offset, n_keypoints):
        h, w = batch_images[0].shape[:2]
        r = random.Random(os.urandom(8))
        return [{"frame_id": offset, "boxes": [{"x1": r.randint(0, w // 2), "y1": r.randint(0, h // 2),
                 "x2": w // 2 + r.randint(1, w // 2), "y2": h // 2 + r.randint(1, h // 2), "cls_id": r.randint(0, 3),
                 "conf": r.random()}]}]
