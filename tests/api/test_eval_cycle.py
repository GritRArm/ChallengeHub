"""Eval cycle end to end with a fake sandbox (no Docker): scheduler slots → evals → jobs → scoring → board.

Covers L-02, L-06, L-11, L-21, L-22, L-23, L-32, I-01, I-08, I-13, I-15, I-16, R-05, R-08, R-19, R-32, W-01,
W-07, W-13, T-02, T-03, T-13, F-01, F-06, F-07, F-13, plus the reveal rules of the detail page.
"""
from __future__ import annotations

import json

import pytest

from hub import app_state, board, challenges, clock, db, evals, jobs, scheduler
from hub.sandbox import driver
from tests.api.conftest import setup_teacher, signup

CLASSES = ["apple", "banana"]


class FakeEngine:
    pass


def fake_run_snapshot(engine, snapshot_dir, images, limits, *, run_label, n_keypoints=0, on_image=None):
    """Behaviour is read from behaviour.json in the snapshot: perfect | empty | crash_init | crash_at | slow."""
    beh = json.loads((snapshot_dir / "behaviour.json").read_text())
    outs = []
    for i, im in enumerate(images):
        if beh["mode"] == "crash_at" and i == beh["at"]:
            return driver.RunResult(outcome="own_fail", category="crash", message="boom", failed_index=i,
                                    images=outs, init_ms=5.0, echo_ms=0.1, log_tail="Traceback…", peak_mem_mb=10)
        boxes = []
        if beh["mode"] in ("perfect", "slow"):
            lv = db.scalar("SELECT max(version) FROM labels WHERE image_id=?", (int(im.ref),))
            for b in json.loads(db.scalar("SELECT boxes FROM labels WHERE image_id=? AND version=?",
                                          (int(im.ref), lv))):              # labels are stored as fractions
                boxes.append({"x1": b["x1"] * 640, "y1": b["y1"] * 480, "x2": b["x2"] * 640, "y2": b["y2"] * 480,
                              "cls_id": CLASSES.index(b["k"]), "conf": 0.9})
        ms = beh.get("ms", 20.0)
        outs.append(driver.ImageOut(ref=im.ref, frame={"frame_id": 0, "boxes": boxes}, ms=ms, error=None))
    if beh["mode"] == "crash_init":
        return driver.RunResult(outcome="own_fail", category="init_error", message="init failed", failed_index=None,
                                images=[], init_ms=None, echo_ms=0.1, log_tail="", peak_mem_mb=None)
    return driver.RunResult(outcome="ok", category=None, message="", failed_index=None, images=outs, init_ms=5.0,
                            echo_ms=0.1, log_tail="hello from miner", peak_mem_mb=50)


@pytest.fixture
def world(client, cfg, new_client, monkeypatch, fake_clock):
    teacher = setup_teacher(client, cfg)
    monkeypatch.setattr(driver, "run_snapshot", fake_run_snapshot)
    app_state.set_engine(FakeEngine())
    db.set_setting("sandbox_ok", True)
    blobs = app_state.blobs()
    # challenge
    r = client.post("/api/challenges", json={"slug": "fruit", "title": "Fruit"})
    ch = r.json()["challenge"]
    client.patch("/api/challenges/fruit", json={"row_version": ch["row_version"], "classes": CLASSES,
                                                "end_at": "2026-12-01T12:00:00Z",
                                                "settings": {"n_images": 6, "interval_min": 15, "min_evals": 2,
                                                             "window_k": 3, "latency_ms": 100.0, "theta": 40.0}})
    cid = challenges.by_slug("fruit")["id"]
    # images + reviewed labels: 8 positives, 4 negatives in live; 5 in final
    for i in range(17):
        sha = blobs.put_bytes(f"img{i}".encode())
        iid = db.insert("INSERT INTO images(sha, orig_sha, w, h, bytes, source, status, created_at) VALUES(?,?,?,?,?,?,?,?)",
                        (sha, sha, 640, 480, 10, "teacher", "accepted", clock.iso()))
        boxes = [] if i in (8, 9, 10, 11) else [{"k": CLASSES[i % 2], "x1": 0.15625, "y1": 0.2083, "x2": 0.34375, "y2": 0.5417}]
        db.insert("INSERT INTO labels(image_id, version, boxes, status, author_id, created_at) VALUES(?,?,?,?,?,?)",
                  (iid, 1, json.dumps(boxes), "reviewed", teacher["id"], clock.iso()))
        db.insert("INSERT INTO challenge_images(challenge_id, image_id, split, added_at) VALUES(?,?,?,?)",
                  (cid, iid, "live" if i < 12 else "final", clock.iso()))
    # three students with active commits + snapshots
    ents = {}
    for name, beh in (("perfect", {"mode": "perfect"}), ("empty", {"mode": "empty"}),
                      ("crashy", {"mode": "crash_at", "at": 2}), ("slowpoke", {"mode": "slow", "ms": 500.0})):
        s = new_client()
        uid = signup(s, name, name.capitalize()).json()["user"]["id"]
        client.post(f"/api/users/{uid}/approve", json={})
        db.run("UPDATE users SET gogs_state='verified', gogs_uid=?, gogs_user=? WHERE id=?", (5000 + uid, name, uid))
        ents[name] = {"client": s, "uid": uid}
    db.run("UPDATE challenges SET state='open', start_at=? WHERE id=?", (clock.iso(), cid))
    for name, e in ents.items():
        eid = e["client"].post("/api/challenges/fruit/join", json={}).json()["entrant"]["id"]
        cmt = db.insert("INSERT INTO commits(challenge_id, entrant_id, sha, state, requested_at, activated_at,"
                        " model_hash, content_hash) VALUES(?,?,?,?,?,?,?,?)",
                        (cid, eid, (name[0] * 40)[:40], "active", clock.iso(), clock.iso(), f"m-{name}", f"c-{name}"))
        snap = cfg.path("snapshots", str(cmt))
        snap.mkdir(parents=True)
        (snap / "miner.py").write_text("# fake")
        beh = {"perfect": {"mode": "perfect"}, "empty": {"mode": "empty"}, "crashy": {"mode": "crash_at", "at": 2},
               "slowpoke": {"mode": "slow", "ms": 500.0}}[name]
        (snap / "behaviour.json").write_text(json.dumps(beh))
        e["eid"] = eid
    return {"cid": cid, "ents": ents, "teacher": client}


def drain():
    """Run every queued job synchronously (what the worker pool does)."""
    for _ in range(200):
        j = jobs.lease(("eval", "check", "quick", "default"), "test")
        if j is None:
            return
        jobs.run_one(j)


def test_L02_L32_slots_and_eval_runs(world, fake_clock):
    scheduler.tick()
    assert db.scalar("SELECT count(*) FROM evals") == 0              # first slot is start + X
    fake_clock.advance(15 * 60)
    scheduler.tick()
    ev = db.one("SELECT * FROM evals WHERE kind='live'")
    assert ev is not None and len(json.loads(ev["images"])) == 6
    drain()
    ev = db.one("SELECT * FROM evals WHERE id=?", (ev["id"],))
    assert ev["state"] == "done"
    by = {r["entrant_id"]: r for r in db.all("SELECT * FROM eval_results WHERE eval_id=?", (ev["id"],))}
    e = world["ents"]
    assert by[e["perfect"]["eid"]]["state"] == "ok"
    assert by[e["crashy"]["eid"]]["state"] == "own_fail" and by[e["crashy"]["eid"]]["failed_index"] == 2   # R-08
    assert by[e["slowpoke"]["eid"]]["latency_state"] == "fail"
    assert by[e["perfect"]["eid"]]["latency_state"] == "pass"
    uses = db.scalar("SELECT sum(uses) FROM challenge_images WHERE split='live'")
    assert uses == 6                                                   # I-16


def test_I08_I13_sampling_keeps_positive_and_is_seeded(world):
    ch = challenges.get(world["cid"])
    ids1, _ = evals.sample_live(ch, 1, evals.seed_for(ch, "live", 1))
    ids2, _ = evals.sample_live(ch, 1, evals.seed_for(ch, "live", 1))
    assert ids1 == ids2
    positives = [i for i in ids1 if json.loads(db.scalar("SELECT boxes FROM labels WHERE image_id=?", (i,)))]
    assert positives


def test_I01_small_pool_skips(world):
    db.run("UPDATE challenge_images SET removed_at=? WHERE split='live' AND image_id > 3", (clock.iso(),))
    ch = challenges.get(world["cid"])
    ids, reason = evals.sample_live(ch, 1, "ab" * 32)
    assert reason == "pool_small"


def test_W01_W07_board_window_and_ranks(world, fake_clock):
    for _ in range(3):
        fake_clock.advance(15 * 60)
        scheduler.tick()
        drain()
    snap = board.build(world["cid"])
    rows = {r["entrant_id"]: r for r in snap["rows"]}
    e = world["ents"]
    perfect = rows[e["perfect"]["eid"]]
    assert perfect["rank"] == 1 and perfect["official"] is not None
    assert perfect["evals_counted"] == 3
    # perfect model: mAP 100, FP 100 → raw 100 → after 60 with θ=40 (the empty-model raw, M-06)
    card = next(iter(perfect["cards"].values()))
    assert abs(card["raw"] - 100.0) < 1e-6 and abs(card["after"] - 60.0) < 1e-6 and card["top"] is True   # W-13
    empty = rows[e["empty"]["eid"]]
    ec = next(iter(empty["cards"].values()))
    assert abs(ec["raw"] - 40.0) < 1e-6 and abs(ec["after"]) < 1e-9       # R-19 / M-06: empty model raw 40 → 0
    slow = rows[e["slowpoke"]["eid"]]
    assert {"kind": "excluded_latency"} in slow["chips"] and slow["official"] is None   # T-13 after 3 fails
    dots = [c["latency"] for c in slow["cards"].values()]
    assert set(dots) <= {"1", "2", "3"}


def test_T13_excluded_model_not_run_next_eval(world, fake_clock):
    for _ in range(4):
        fake_clock.advance(15 * 60)
        scheduler.tick()
        drain()
    last = db.one("SELECT id FROM evals WHERE kind='live' ORDER BY number DESC LIMIT 1")
    slow_eid = world["ents"]["slowpoke"]["eid"]
    r = db.one("SELECT * FROM eval_results WHERE eval_id=? AND entrant_id=?", (last["id"], slow_eid))
    assert r["excluded"] == "excluded_latency" and r["state"] == "grey"


def test_L21_L22_L23_run_now_and_skip(world, fake_clock):
    t = world["teacher"]
    assert t.post("/api/challenges/fruit/run-now", json={}).status_code == 201
    assert t.post("/api/challenges/fruit/run-now", json={}).json()["error"] == "eval_running"
    drain()
    assert t.post("/api/challenges/fruit/skip-next", json={}).json()["skip_next"] is True
    fake_clock.advance(15 * 60)
    scheduler.tick()
    assert db.scalar("SELECT count(*) FROM evals WHERE kind='live'") == 1     # skipped by teacher
    fake_clock.advance(15 * 60)
    scheduler.tick()
    assert db.scalar("SELECT count(*) FROM evals WHERE kind='live'") == 2


def test_L22_busy_slot_is_skipped(world, fake_clock):
    fake_clock.advance(15 * 60)
    scheduler.tick()                                                       # eval 1 created, not drained
    fake_clock.advance(15 * 60)
    scheduler.tick()
    assert db.scalar("SELECT count(*) FROM evals WHERE kind='live'") == 1
    assert db.scalar("SELECT count(*) FROM audit WHERE action='eval.skipped' AND after LIKE '%busy%'") == 1


def test_L11_F06_F07_end_final_and_hidden_detail(world, fake_clock):
    fake_clock.advance(15 * 60)
    scheduler.tick()
    drain()
    fake_clock.set("2026-12-01T12:00:01Z")
    scheduler.tick()                                                       # → ending
    assert challenges.get(world["cid"])["state"] == "ending"
    scheduler.tick()                                                       # → final eval + final_running
    assert challenges.get(world["cid"])["state"] == "final_running"
    fin = db.one("SELECT * FROM evals WHERE kind='final'")
    assert len(json.loads(fin["images"])) == 5
    drain()
    scheduler.tick()
    assert challenges.get(world["cid"])["state"] == "final_review"
    s = world["ents"]["perfect"]["client"]
    s.post("/api/login", json={"username": "perfect", "password": "Good-Pass-123"})     # 3 h passed: idle timeout
    t = world["teacher"]
    t.post("/api/login", json={"username": "teacher1", "password": "Correct-Horse-9"})
    d = s.get("/api/challenges/fruit/evals/final/1").json()
    assert d["hidden"] is True and "after" not in d["result"] and "gallery" not in d          # F-07
    mine = s.get("/api/challenges/fruit/evals/mine").json()["evals"]
    final_row = next(x for x in mine if x["kind"] == "final")
    assert final_row["hidden"] is True and "after" not in final_row
    assert t.post("/api/challenges/fruit/finalize", json={"confirm": "fruit"}).status_code == 200
    d = s.get("/api/challenges/fruit/evals/final/1").json()
    assert d.get("hidden") is None and d["result"]["after"] is not None and len(d["gallery"]) == 5


def test_live_detail_reveal_rules(world, fake_clock):
    fake_clock.advance(15 * 60)
    scheduler.tick()
    drain()
    e = world["ents"]
    me = e["perfect"]["client"]
    d = me.get("/api/challenges/fruit/evals/live/1").json()
    assert d["result"]["after"] > 0 and len(d["gallery"]) == 6 and "gt" in d["gallery"][0] and d["log"]
    other = e["empty"]["client"]
    r = other.get(f"/api/challenges/fruit/evals/live/1?entrant={e['perfect']['eid']}")
    assert r.status_code == 404                                            # students_see_others off (S-05)
    img = me.get(d["gallery"][0]["url"])
    assert img.status_code == 200
    ev_id = db.scalar("SELECT id FROM evals WHERE kind='live'")
    assert other.get(f"/api/evals/{ev_id}/images/0").status_code == 200    # their own entry is in this eval too


def test_R32_all_fail_same_image_is_grey(world, fake_clock):
    for name in ("perfect", "empty", "slowpoke"):
        cmt = db.scalar("SELECT id FROM commits WHERE entrant_id=? AND state='active'", (world["ents"][name]["eid"],))
        p = app_state.cfg().path("snapshots", str(cmt), "behaviour.json")
        p.write_text(json.dumps({"mode": "crash_at", "at": 2}))
    fake_clock.advance(15 * 60)
    scheduler.tick()
    drain()
    ev = db.one("SELECT * FROM evals WHERE kind='live'")
    assert ev["state"] == "not_counted" and ev["reason"] == "image_problem"
    assert db.scalar("SELECT count(*) FROM eval_results WHERE eval_id=? AND category='image_problem'", (ev["id"],)) == 4
