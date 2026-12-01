"""Test fixture miner (see tests/fixtures/miners). Optional /submission/params.json overrides PARAMS."""
import json, os, sys, time
from pathlib import Path

PARAMS = {"where": "predict"}
class Miner:
    def __init__(self, path):
        p = Path(path) / "params.json"
        if p.exists(): PARAMS.update(json.loads(p.read_text()))
        if PARAMS["where"] == "init": self.bomb()
    def bomb(self):
        hold = []
        while True:
            hold.append(bytearray(b"\x01") * (32 * 1024 * 1024))
    def predict_batch(self, batch_images, offset, n_keypoints):
        self.bomb()
