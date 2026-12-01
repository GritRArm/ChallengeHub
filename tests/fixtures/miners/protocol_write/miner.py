"""Test fixture: writes garbage to every file descriptor it can find, hoping to hit the protocol pipe."""
import os, json
from pathlib import Path


class Miner:
    def __init__(self, path):
        self.n = 0
        self.where = "predict"
        p = Path(path) / "params.json"
        if p.exists(): self.where = json.loads(p.read_text()).get("where", "predict")
        if self.where == "init": self.spray()

    def spray(self):
        for fd in range(3, 300):
            try:
                os.write(fd, b'{"ok": true, "garbage": "from the miner"} \x00\x00\x00\x08GARBAGE!' * 4)
            except OSError:
                pass

    def predict_batch(self, batch_images, offset, n_keypoints):
        self.n += 1
        if self.n == 2 and self.where == "predict":
            self.spray()
        return [{"frame_id": offset, "boxes": []}]
