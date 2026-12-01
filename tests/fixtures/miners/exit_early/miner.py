"""Test fixture miner (see tests/fixtures/miners). Optional /submission/params.json overrides PARAMS."""
import json, os, sys, time
from pathlib import Path

PARAMS = {"at": 2, "how": "_exit"}   # how: _exit | sys_exit | kill | segv
class Miner:
    def __init__(self, path):
        self.n = 0
        p = Path(path) / "params.json"
        if p.exists(): PARAMS.update(json.loads(p.read_text()))
    def predict_batch(self, batch_images, offset, n_keypoints):
        self.n += 1
        if self.n - 1 == PARAMS["at"]:
            h = PARAMS["how"]
            if h == "_exit": os._exit(0)
            if h == "sys_exit": sys.exit(0)
            if h == "segv":
                import ctypes; ctypes.string_at(0)
            os.kill(os.getpid(), 9)
        return [{"frame_id": offset, "boxes": []}]
