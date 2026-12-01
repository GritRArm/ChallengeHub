"""Demo simulator: pretends to be the sandbox and the Gogs server, so the demo runs anywhere.

Each demo snapshot contains `behaviour.json` describing a pretend model:
    {"skill": 0.85, "lat": 120, "jit": 15, "crash_rate": 0.0, "empty": false, "init_error": false,
     "fp_rate": 0.3, "seed": 7}
The simulator reads the image's ground truth and answers like a model of that skill would:
it finds most boxes (more for higher skill), jitters their corners, sometimes picks the wrong class, adds a few
false alarms, and reports per-image times around `lat` ms. Answers are deterministic per (seed, image), so a
model gives the same answer to the same image every time (like a real model; audit re-runs agree).

Only `python -m hub demo` installs this. It is never active in a normal installation.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

from .. import db
from ..sandbox.driver import ImageOut, RunResult


class DemoEngine:
    """Stands in for the Docker engine."""

    def ping(self) -> bool:
        return True

    def image_present(self) -> bool:
        return True

    def kill_by_label(self, label: str) -> int:
        return 0

    def prune_leftovers(self) -> int:
        return 0


def _gt(image_id: int) -> tuple[int, int, list]:
    im = db.one("SELECT w, h FROM images WHERE id=?", (image_id,))
    lab = db.one("SELECT boxes FROM labels WHERE image_id=? AND status IN ('reviewed','frozen') ORDER BY version DESC "
                 "LIMIT 1", (image_id,))
    boxes = json.loads(lab["boxes"]) if lab else []
    return im["w"], im["h"], boxes


def _classes_for(snapshot_dir: Path) -> list[str]:
    try:
        return json.loads((snapshot_dir / "classes.json").read_text())
    except OSError:
        return ["apple", "banana", "orange"]


def run_snapshot(engine, snapshot_dir, images, limits, *, run_label="", n_keypoints=0, on_image=None) -> RunResult:
    snapshot_dir = Path(snapshot_dir)
    beh = json.loads((snapshot_dir / "behaviour.json").read_text())
    classes = _classes_for(snapshot_dir)
    if beh.get("init_error"):
        return RunResult("own_fail", "init_error", "Miner() raised an error", None, [], None, 0.4,
                         "Traceback (most recent call last):\n  File \"miner.py\", line 31, in __init__\n"
                         "    self.session = ort.InferenceSession(path / 'model.onnx')\n"
                         "FileNotFoundError: model.onnx\n", 60.0)
    run_rng = random.Random(f"{beh.get('seed', 0)}:{run_label}")
    crash_at = None
    imgs = list(images)
    if beh.get("crash_rate", 0) and run_rng.random() < beh["crash_rate"] and imgs:
        crash_at = run_rng.randrange(len(imgs))
    outs: list[ImageOut] = []
    log = [f"[miner] loaded model ({beh.get('name', 'model')}.onnx)"]
    for i, im in enumerate(imgs):
        if crash_at is not None and i == crash_at:
            outs.append(ImageOut(im.ref, None, None, "crash"))
            log.append("Traceback (most recent call last):\n  File \"miner.py\", line 88, in predict_batch\n"
                       "    boxes = out[0][keep]\nIndexError: index 300 is out of bounds for axis 0 with size 300")
            if on_image:
                on_image(i, outs[-1])
            return RunResult("own_fail", "crash", f"crash at image {i + 1}/{len(imgs)}", i, outs, 210.0, 0.4,
                             "\n".join(log), 180.0)
        rng = random.Random(f"{beh.get('seed', 0)}:{im.ref}")
        w, h, gt = _gt(int(im.ref))
        boxes = []
        skill = float(beh.get("skill", 0.7))
        if not beh.get("empty"):
            for b in gt:
                if b.get("k") not in classes:
                    continue
                size = max(b["x2"] - b["x1"], b["y2"] - b["y1"])
                if rng.random() > min(0.99, skill ** 0.6 * (0.85 + 0.15 * min(1.0, size * 4))):
                    continue                                                        # missed
                jit = (1 - skill) * 0.22
                bw, bh = (b["x2"] - b["x1"]) * w, (b["y2"] - b["y1"]) * h
                x1 = b["x1"] * w + rng.gauss(0, jit * bw)
                y1 = b["y1"] * h + rng.gauss(0, jit * bh)
                x2 = b["x2"] * w + rng.gauss(0, jit * bw)
                y2 = b["y2"] * h + rng.gauss(0, jit * bh)
                cls = classes.index(b["k"])
                if rng.random() < (1 - skill) * 0.25:
                    cls = rng.randrange(len(classes))                               # wrong class
                conf = max(0.05, min(0.99, rng.gauss(0.45 + 0.5 * skill, 0.12)))
                boxes.append({"x1": int(x1), "y1": int(y1), "x2": int(x2), "y2": int(y2), "cls_id": cls,
                              "conf": round(conf, 3)})
            for _ in range(int(rng.expovariate(1.0 / max(0.01, beh.get("fp_rate", (1 - skill) * 1.5))))):
                x, y = rng.uniform(0, w - 60), rng.uniform(0, h - 60)
                s = rng.uniform(30, 120)
                boxes.append({"x1": int(x), "y1": int(y), "x2": int(min(w, x + s)), "y2": int(min(h, y + s)),
                              "cls_id": rng.randrange(len(classes)), "conf": round(rng.uniform(0.05, 0.5), 3)})
        ms = max(6.0, rng.gauss(beh.get("lat", 120), beh.get("jit", 12)) + run_rng.gauss(0, 3))
        out = ImageOut(im.ref, {"frame_id": 0, "boxes": boxes, "polygons": [], "keypoints": []}, round(ms, 1), None)
        outs.append(out)
        if on_image:
            on_image(i, out)
    log.append(f"[miner] {len(outs)} images done")
    return RunResult("ok", None, "", None, outs, round(run_rng.uniform(300, 900), 1), 0.4, "\n".join(log),
                     round(run_rng.uniform(120, 260), 1))


# ------------------------------------------------------------------------------------------- pretend Gogs
def install() -> None:
    """Swap the sandbox and Gogs for the simulator (demo process only)."""
    from .. import app_state, commits, fetch
    from ..sandbox import driver
    app_state.set_engine(DemoEngine())
    driver.run_snapshot = run_snapshot
    db.set_setting("sandbox_ok", True)
    db.set_setting("needs_calibration", False)
    db.set_setting("gogs.health", {"state": "ok", "since": None, "failures": 0})

    def demo_client():
        return DemoGogs()
    commits.client = demo_client
    commits._gogs_health_blocks = lambda: None

    def demo_start_link(subject_kind, subject, url_text):
        name = url_text.rstrip("/").split("/")[-1] or "student"
        return {"code": "CHUB-DEMO-0000", "owner": name, "verify_repo": "tv-verify", "expires_at": None,
                "demo": True}

    def demo_check_link(subject_kind, subject):
        if subject_kind == "user":
            db.run("UPDATE users SET gogs_state='verified', gogs_uid=?, gogs_user=? WHERE id=?",
                   (500000 + subject["id"], subject["username"], subject["id"]))
        else:
            db.run("UPDATE groups SET org_state='verified', org_uid=?, org_name=? WHERE id=?",
                   (600000 + subject["id"], f"team-{subject['id']}", subject["id"]))
        return {"verified": True, "owner": "demo"}
    commits.start_link = demo_start_link
    commits.check_link = demo_check_link
    fetch.fetch_snapshot = demo_fetch


class _Repo:
    def __init__(self, entrant: dict):
        self.id = entrant["repo_id"] or (700000 + entrant["id"])
        self.owner_id = entrant["repo_owner_id"]
        # private-mode challenges use private repos (bot as collaborator), public ones public repos (G-21)
        self.private = db.scalar("SELECT visibility FROM challenges WHERE id=?", (entrant["challenge_id"],), "private") != "public"
        self.mirror = False
        self.empty = False
        self.fork = False
        self.default_branch = "master"


class _Branch:
    def __init__(self, name, sha, message):
        self.name, self.sha, self.message = name, sha, message


class DemoGogs:
    """Branches come from settings['demo.branches'][entrant_id] = [{name, sha, message, behaviour}]."""

    def get_repo(self, owner, name):
        e = db.one("SELECT * FROM entrants WHERE repo_owner_name=? AND repo_name=? ORDER BY id DESC LIMIT 1",
                   (owner, name))
        if e is None:
            from ..gogs import NotFound
            raise NotFound("repo")
        return _Repo(dict(e))

    def heads(self, owner, name, info=None):
        e = db.one("SELECT id FROM entrants WHERE repo_owner_name=? AND repo_name=? ORDER BY id DESC LIMIT 1",
                   (owner, name))
        branches = db.get_setting("demo.branches", {}).get(str(e["id"]), []) if e else []
        return [_Branch(b["name"], b["sha"], b["message"]) for b in branches]

    def whoami(self):
        class U:
            name = "challenge-bot"
        return U()


def demo_fetch(client, owner, repo, sha, *, expected_owner_id, expected_repo_id=None, blobs=None, snapshots_dir=None,
               commit_id=None, limits=None, tmp_dir=None):
    from .build import write_snapshot
    from ..fetch import FetchError, SnapshotResult
    for eid, branches in db.get_setting("demo.branches", {}).items():
        for b in branches:
            if b["sha"] == sha:
                snap, files, model_hash, content_hash = write_snapshot(Path(snapshots_dir), str(commit_id),
                                                                       b["behaviour"])
                return SnapshotResult(True, files, model_hash, content_hash, snapshot_dir=snap, commit_sha=sha)
    raise FetchError("sha_unreachable", "unknown demo commit")
