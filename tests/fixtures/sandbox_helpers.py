"""Shared helpers for the sandbox tests (unit + escape). Import with: sys.path.insert(0, <tests/fixtures>)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
MINERS = Path(__file__).resolve().parent / "miners"
HARNESS = ROOT / "sandbox_image" / "harness.py"
FAKE_HARNESS = Path(__file__).resolve().parent / "fake_harness.py"

from hub.sandbox.engine import Engine  # noqa: E402


def make_jpegs(n: int, w: int = 640, h: int = 480, seed: int = 0):
    """n distinct small JPEGs as ImageIn objects."""
    from hub.sandbox import ImageIn
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        img = cv2.GaussianBlur(rng.integers(0, 255, (h, w, 3), dtype=np.uint8), (0, 0), 3)
        cv2.rectangle(img, (50 + i, 60), (200 + i, 220), (0, 200, 255), -1)
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])
        out.append(ImageIn(f"img{i:03d}", buf.tobytes()))
    return out


def stage_miner(name: str, dest: Path, params: dict | None = None) -> Path:
    """Copy tests/fixtures/miners/<name> to dest/<name> (+ params.json), return the snapshot dir."""
    import tempfile
    dest.mkdir(parents=True, exist_ok=True)
    d = Path(tempfile.mkdtemp(dir=dest)) / name
    shutil.copytree(MINERS / name, d)
    if params is not None:
        (d / "params.json").write_text(json.dumps(params))
    return d


class LocalEngine(Engine):
    """Runs the harness (real or fake) as a plain host process, no docker. Only for benign fixtures.

    Lets the driver logic (timing, ordering, categories, cleanup) be tested fast and without docker.
    """

    def __init__(self, harness: Path = HARNESS, env: dict | None = None, fail_runs: int = 0):
        super().__init__()
        self.harness, self.extra_env, self.fail_runs = harness, env or {}, fail_runs
        self.procs: dict[str, subprocess.Popen] = {}
        self.runs = 0
        self.removed: list[str] = []

    def run(self, spec):
        from hub.sandbox.engine import EngineError
        self.runs += 1
        if self.runs <= self.fail_runs:
            raise EngineError("simulated engine failure")
        env = dict(os.environ, CHUB_SUBMISSION=str(spec.submission_dir), CHUB_THREADS=str(spec.threads),
                   **self.extra_env)
        p = subprocess.Popen([sys.executable, "-I", str(self.harness)], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, bufsize=0,
                             start_new_session=True)
        self.procs[spec.name] = p
        return p

    def kill(self, name):
        p = self.procs.get(name)
        if p and p.poll() is None:
            try:
                os.killpg(p.pid, 9)
            except ProcessLookupError:
                pass

    def inspect_state(self, name):
        p = self.procs.get(name)
        if not p:
            return {}
        return {"OOMKilled": False, "ExitCode": p.returncode if p.returncode is not None else -1,
                "Running": p.poll() is None}

    def remove(self, name):
        self.removed.append(name)
        self.kill(name)

    def kill_by_label(self, label):
        return 0


def percentile(values, q):
    """T-04: sorted[ceil(q*n)-1]."""
    import math
    s = sorted(values)
    return s[max(math.ceil(q * len(s)) - 1, 0)] if s else None
