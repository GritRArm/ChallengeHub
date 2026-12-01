"""Shared helpers for the e2e tests (a miner that passes the static rules, fake ONNX bytes)."""
GOOD_MINER = (
    "class Miner:\n"
    "    def __init__(self, path_hf_repo=None):\n"
    "        pass\n\n"
    "    def predict_batch(self, batch_images, offset, n_keypoints):\n"
    "        return []\n"
)
ONNX = b"\x08\x07fake-onnx-bytes" * 8


def good(**extra) -> dict:
    d = {"miner.py": GOOD_MINER, "model.onnx": ONNX}
    d.update(extra)
    return d
