"""Test fixture miner (see tests/fixtures/miners). Optional /submission/params.json overrides PARAMS."""
import json, os, sys, time
from pathlib import Path

raise_at_init = True
class Miner:
    def __init__(self, path):
        open("/submission/weights_that_are_missing.onnx", "rb")
    def predict_batch(self, batch_images, offset, n_keypoints):
        return [{"frame_id": offset, "boxes": []}]
