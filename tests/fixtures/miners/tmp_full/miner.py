"""Test fixture miner."""
class Miner:
    def __init__(self, path): pass
    def predict_batch(self, batch_images, offset, n_keypoints):
        with open("/tmp/fill", "wb") as f:
            while True: f.write(b"\x00" * (8 << 20))
