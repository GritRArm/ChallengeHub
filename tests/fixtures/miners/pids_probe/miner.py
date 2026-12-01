"""Test fixture: forks sleeping children until the pids limit stops it; reports how many it got."""
import os, signal, time


class Miner:
    def __init__(self, path): pass

    def predict_batch(self, batch_images, offset, n_keypoints):
        kids, err = [], None
        for _ in range(3000):
            try:
                pid = os.fork()
            except OSError as e:
                err = type(e).__name__ + ":" + str(e.errno)
                break
            if pid == 0:
                time.sleep(30); os._exit(0)
            kids.append(pid)
        n = len(kids)
        for pid in kids:
            try: os.kill(pid, signal.SIGKILL)
            except OSError: pass
        for pid in kids:
            try: os.waitpid(pid, 0)
            except OSError: pass
        return [{"frame_id": offset, "boxes": [], "probe": {"forked": n, "error": err}}]
