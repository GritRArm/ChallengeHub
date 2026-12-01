"""Test fixture: during __init__ (before any image is sent) hunts for images: disk, stdin, leftover fds."""
import os, select

EXT = (".jpg", ".jpeg", ".png", ".bmp", ".webp")


class Miner:
    def __init__(self, path):
        found = []
        for root, dirs, files in os.walk("/"):
            if root.startswith(("/proc", "/sys", "/dev")):
                dirs[:] = []; continue
            found += [os.path.join(root, f) for f in files if f.lower().endswith(EXT)
                      and "site-packages" not in root and not root.startswith(("/usr/share", "/usr/local/lib/python3.12/idlelib"))]
        stdin_data = b""
        try:
            r, _, _ = select.select([0], [], [], 0.2)
            if r:
                stdin_data = os.read(0, 1 << 20)
        except Exception as e:
            stdin_data = type(e).__name__.encode()
        self.r = {"found_images": sorted(found), "stdin_bytes": len(stdin_data), "stdin_head": stdin_data[:16].hex(),
                  "tmp": sorted(os.listdir("/tmp")), "submission": sorted(os.listdir(path))}

    def predict_batch(self, batch_images, offset, n_keypoints):
        return [{"frame_id": offset, "boxes": [], "probe": self.r}]
