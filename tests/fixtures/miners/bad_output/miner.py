"""Test fixture miner (see tests/fixtures/miners). Optional /submission/params.json overrides PARAMS."""
import json, os, sys, time
from pathlib import Path

class Miner:
    def __init__(self, path): pass
    def predict_batch(self, batch_images, offset, n_keypoints):
        return {"frame_id": 0, "boxes": []}   # a dict, not a list of frames
