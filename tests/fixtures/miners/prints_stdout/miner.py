"""Test fixture miner (see tests/fixtures/miners). Optional /submission/params.json overrides PARAMS."""
import json, os, sys, time
from pathlib import Path

import ctypes
class Miner:
    def __init__(self, path):
        print("hello from init, this must NOT reach the protocol")
        os.write(1, b"raw write to fd 1 in init\n")
        ctypes.CDLL(None).puts(b"C-level puts to stdout in init")
        ctypes.CDLL(None).fflush(None)
    def predict_batch(self, batch_images, offset, n_keypoints):
        print("a" * 300 + "\x00\x00\x00\x10{not a frame}")
        sys.stdout.write("no newline")
        os.write(1, b"\x00\x00\x00\x05hello")
        return [{"frame_id": offset, "boxes": [{"x1": 0, "y1": 0, "x2": 5, "y2": 5, "cls_id": 1, "conf": 0.5}]}]
