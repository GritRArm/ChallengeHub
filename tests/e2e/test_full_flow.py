"""Full flow on real parts: dev Gogs 0.14.4 + Docker sandbox + yolo11n + a real photo.

teacher setup → images + labels + pools → student signs up, links Gogs with the .verify code, is approved →
challenge opens → student joins → pushes miner.py + yolo11n.onnx → commits → fetch + rules + sandbox load test →
active → teacher "run eval now" → real sandbox run → score → board. Skips without docker or the sandbox image.
"""
from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw
from starlette.testclient import TestClient

from hub import app_state, board, config, db, jobs
from hub.app import create_app

ROOT = Path(__file__).resolve().parents[2]
GOOD = ROOT / "tests" / "fixtures" / "miners" / "good"
BUS = next(iter((ROOT / ".tools" / "export-venv").glob("lib/python*/site-packages/ultralytics/assets/bus.jpg")), None)
COCO6 = ["person", "bicycle", "car", "motorcycle", "airplane", "bus"]
# Approximate boxes on ultralytics' bus.jpg (810x1080): bus + 3 people, as fractions of the image.
BUS_GT = [("bus", 17, 231, 802, 768), ("person", 48, 398, 245, 902), ("person", 670, 380, 810, 875),
          ("person", 221, 405, 345, 857)]


def _sandbox_image_present() -> bool:
    r = subprocess.run(["docker", "image", "inspect", "chub-sandbox:1"], capture_output=True)
    return r.returncode == 0


pytestmark = pytest.mark.skipif(not (GOOD / "yolo11n.onnx").exists() or BUS is None or not _sandbox_image_present(),
                                reason="needs the good miner, ultralytics bus.jpg and the chub-sandbox:1 image")


class C:
    def __init__(self, tc):
        self.tc = tc

    def get(self, u, **kw):
        return self.tc.get(u, **kw)

    def post(self, u, json=None, **kw):
        h = kw.pop("headers", {})
        h["X-CHUB"] = "1"
        return self.tc.post(u, json=json, headers=h, **kw)

    def patch(self, u, json=None):
        return self.tc.patch(u, json=json, headers={"X-CHUB": "1"})


def _plain_jpeg(seed: int) -> bytes:
    """Visually different images (random blocks), so they are not near-duplicates (D-14)."""
    import random
    rng = random.Random(seed)
    im = Image.new("RGB", (640, 480), (rng.randrange(256), rng.randrange(256), rng.randrange(256)))
    d = ImageDraw.Draw(im)
    for _ in range(40):
        x, y = rng.randrange(600), rng.randrange(440)
        d.rectangle([x, y, x + rng.randrange(20, 200), y + rng.randrange(20, 200)],
                    fill=(rng.randrange(256), rng.randrange(256), rng.randrange(256)))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=90)
    return out.getvalue()


def drain(limit=50):
    for _ in range(limit):
        j = jobs.lease(("eval", "check", "quick", "default"), "e2e")
        if j is None:
            return
        jobs.run_one(j)


def test_full_flow_real_gogs_and_sandbox(gogs, bot, uniq, tmp_path):
    from hub import security
    from hub.gt import store as gt_store
    data = tmp_path / "data"
    cfg = config.load(data)
    config.set_value(cfg, "gogs", "base_url", gogs.base_url)
    config.set_value(cfg, "gogs", "bot_token", bot.token)
    cfg = config.load(data)
    app = create_app(cfg, start_background=False)
    with TestClient(app, base_url="http://127.0.0.1") as tc_t, TestClient(app, base_url="http://127.0.0.1") as tc_s:
        t, s = C(tc_t), C(tc_s)
        code = security.ensure_setup_code(cfg.data_dir)
        assert t.post("/api/setup", json={"code": code, "username": "teacher1", "password": "Correct-Horse-9",
                                          "name": "Ms Lee", "nickname": "MsLee"}).status_code == 200
        teacher = db.one("SELECT * FROM users WHERE username='teacher1'")
        db.set_setting("sandbox_ok", True)
        slug = uniq("fr").lower()
        ch = t.post("/api/challenges", json={"slug": slug, "title": "Bus Detect"}).json()["challenge"]
        r = t.patch(f"/api/challenges/{slug}", json={
            "row_version": ch["row_version"], "classes": COCO6, "end_at": "2099-01-01T00:00:00Z",
            "settings": {"n_images": 2, "min_evals": 1, "window_k": 3, "cores": 2, "latency_ms": 5000.0,
                         "theta": 40.0}})
        assert r.status_code == 200, r.text
        cid = r.json()["challenge"]["id"]
        # images: bus (live), two plain images (live, sample), one plain (final)
        blobs = app_state.blobs()
        bus = gt_store.ingest_image(blobs, BUS.read_bytes(), source="teacher", actor_id=teacher["id"])
        ids = {"bus": bus.image_id}
        for k in range(3):
            ids[f"p{k}"] = gt_store.ingest_image(blobs, _plain_jpeg(k), source="teacher",
                                                 actor_id=teacher["id"]).image_id
        actor = dict(teacher)
        w, h = bus.w, bus.h
        boxes = [{"k": k, "x1": x1 / w, "y1": y1 / h, "x2": x2 / w, "y2": y2 / h} for k, x1, y1, x2, y2 in BUS_GT]
        for name, iid in ids.items():
            lab = gt_store.save_labels(iid, boxes if name == "bus" else [], actor=actor, base_version=None)
            gt_store.review_labels(iid, lab["version"], actor=actor)
        gt_store.assign_pool(cid, [ids["bus"], ids["p0"]], "live", actor)
        gt_store.assign_pool(cid, [ids["p1"]], "sample", actor)
        gt_store.assign_pool(cid, [ids["p2"]], "final", actor)
        # student: Gogs account + hub sign-up + .verify link
        stu = gogs.create_user(uniq("stu"))
        r = s.post("/api/signup", json={"username": stu.name[:30], "password": "Good-Pass-123", "name": "Kim Minsu",
                                        "nickname": "Minsu", "gogs_url": f"{gogs.base_url}/{stu.name}"})
        assert r.status_code == 201, r.text
        link = s.post("/api/me/gogs/link", json={"url": f"{gogs.base_url}/{stu.name}"})
        assert link.status_code == 200, link.text
        gogs.create_repo(stu, "tv-verify")
        gogs.push(stu, "tv-verify", {".verify": link.json()["code"] + "\n"})
        v = s.post("/api/me/gogs/verify")
        assert v.status_code == 200 and v.json()["verified"] is True, v.text
        uid = db.scalar("SELECT id FROM users WHERE username=?", (stu.name[:30],))
        assert t.post(f"/api/users/{uid}/approve", json={}).status_code == 200
        # open + join
        r = t.post(f"/api/challenges/{slug}/open", json={})
        assert r.status_code == 200, r.text
        assert s.post(f"/api/challenges/{slug}/join", json={}).status_code == 201
        # push the real miner, then commit
        repo = db.scalar("SELECT repo_name FROM challenges WHERE id=?", (cid,))
        gogs.create_repo(stu, repo, private=True)
        gogs.add_collaborator(stu, stu.name, repo, bot.name, "read")
        sha = gogs.push(stu, repo, {"miner.py": (GOOD / "miner.py").read_bytes(),
                                    "yolo11n.onnx": (GOOD / "yolo11n.onnx").read_bytes()})
        info = s.get(f"/api/challenges/{slug}/repo").json()
        assert info["branches"][0]["sha"] == sha
        # "Check repo" (preflight): real sandbox on the public sample images, never counted (T-08)
        pf = s.post(f"/api/challenges/{slug}/preflight", json={"sha": sha})
        assert pf.status_code == 202, pf.text
        drain()
        res_pf = s.get(f"/api/jobs/{pf.json()['job_id']}").json()
        assert res_pf["state"] == "done" and res_pf["result"]["ok"] is True, res_pf
        assert len(res_pf["result"]["images"]) == 1 and res_pf["result"]["log"] is not None
        assert s.get(res_pf["result"]["images"][0]["url"]).status_code == 200
        # sample set download for local_check.py
        z = s.get(f"/api/challenges/{slug}/sample.zip")
        assert z.status_code == 200 and z.headers["content-type"] == "application/zip"
        import zipfile as _zf
        names = _zf.ZipFile(io.BytesIO(z.content)).namelist()
        assert "settings.json" in names and "data.yaml" in names and any(n.startswith("images/") for n in names)
        r = s.post(f"/api/challenges/{slug}/commits", json={"sha": sha, "idem": "abc"})
        assert r.status_code == 202, r.text
        drain()
        c = db.one("SELECT * FROM commits WHERE sha=?", (sha,))
        assert c["state"] == "active", (c["state"], c["reason_code"], c["reason_detail"])
        # a quick check ran after activation; now a real counted eval
        r = t.post(f"/api/challenges/{slug}/run-now", json={})
        assert r.status_code == 201, r.text
        drain()
        ev = db.one("SELECT * FROM evals WHERE challenge_id=? AND kind='live' ORDER BY number DESC LIMIT 1", (cid,))
        res = db.one("SELECT * FROM eval_results WHERE eval_id=?", (ev["id"],))
        assert res["state"] == "ok", dict(res)
        sc = db.one("SELECT * FROM eval_scores WHERE result_id=? AND current=1", (res["id"],))
        pillars = json.loads(sc["pillars"])
        assert pillars["map50"] > 50, pillars                      # yolo11n finds the bus and the people
        assert res["p95_ms"] is not None and res["latency_state"] in ("pass", "retimed", "not_measured")
        snap = board.build(cid)
        assert snap["rows"][0]["rank"] == 1
        d = s.get(f"/api/challenges/{slug}/evals/live/{ev['number']}").json()
        assert len(d["gallery"]) == 2 and any(it["tp"] > 0 for it in d["gallery"])
