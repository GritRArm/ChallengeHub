"""Test fixture: asks onnxruntime for 64 threads on a busy matmul; the cpuset/cpus quota must contain the damage."""
import os, time
import numpy as np
import onnxruntime as ort


class Miner:
    def __init__(self, path):
        so = ort.SessionOptions()
        so.intra_op_num_threads = 64
        so.inter_op_num_threads = 1
        self.sess = ort.InferenceSession(str(path / "matmul.onnx"), so, providers=["CPUExecutionProvider"])
        self.x = np.random.default_rng(0).standard_normal((1536, 1536)).astype(np.float32)

    def predict_batch(self, batch_images, offset, n_keypoints):
        w0, c0 = time.perf_counter(), time.process_time()
        for _ in range(6):
            self.sess.run(None, {"X": self.x})
        wall, cpu = time.perf_counter() - w0, time.process_time() - c0
        return [{"frame_id": offset, "boxes": [], "probe": {"wall": wall, "cpu": cpu,
                 "affinity": len(os.sched_getaffinity(0)), "threads_env": os.environ.get("CHUB_THREADS")}}]
