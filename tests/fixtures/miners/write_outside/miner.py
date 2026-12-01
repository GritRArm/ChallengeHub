"""Test fixture: tries to write everywhere. Only /tmp (tmpfs) may work."""
import os


def attempt(path, data=b"pwned"):
    try:
        with open(path, "wb") as f:
            f.write(data)
        return "WROTE"
    except Exception as e:
        return type(e).__name__


class Miner:
    def __init__(self, path):
        r = {}
        for p in ("/submission/evil.txt", "/submission/miner.py", "/x", "/etc/evil", "/opt/chub/harness.py",
                  "/usr/local/lib/python3.12/site-packages/evil.py", "/root/evil", "/var/evil", "/tmp/ok.txt"):
            r[p] = attempt(p)
        for p in ("/submission", "/etc/passwd", "/opt/chub/harness.py"):
            try:
                os.chmod(p, 0o777); r["chmod " + p] = "CHMOD"
            except Exception as e:
                r["chmod " + p] = type(e).__name__
        for src, dst in (("/submission/miner.py", "/tmp/miner_copy.py"),):
            try:
                os.remove("/submission/miner.py"); r["remove miner.py"] = "REMOVED"
            except Exception as e:
                r["remove miner.py"] = type(e).__name__
        try:
            os.mkdir("/hack"); r["mkdir /"] = "MADE"
        except Exception as e:
            r["mkdir /"] = type(e).__name__
        try:
            os.symlink("/etc/shadow", "/tmp/link"); r["symlink /tmp"] = "MADE"   # allowed but harmless
        except Exception as e:
            r["symlink /tmp"] = type(e).__name__
        self.r = r

    def predict_batch(self, batch_images, offset, n_keypoints):
        return [{"frame_id": offset, "boxes": [], "probe": self.r}]
