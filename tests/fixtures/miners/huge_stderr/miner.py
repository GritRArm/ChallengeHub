"""Test fixture miner (see tests/fixtures/miners). Optional /submission/params.json overrides PARAMS."""
import json, os, sys, time
from pathlib import Path

class Miner:
    def __init__(self, path):
        sys.stderr.write("HEAD-MARKER\n")
        for _ in range(80):
            sys.stderr.write("x" * 65535 + "\n")   # ~5 MB
        sys.stderr.write("TAIL-MARKER\n")
        sys.stderr.flush()
    def predict_batch(self, batch_images, offset, n_keypoints):
        return [{"frame_id": offset, "boxes": []}]
