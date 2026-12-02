"""Lifecycle / restart / label / latency rules that had no test of their own.

Rule IDs (docs/edge-cases.md) are in the test names. Covered here:
L-06 L-13 L-19 L-20 L-28 L-29 L-30 L-31, I-03 I-04 I-05 I-09 I-15 I-16, R-03 R-27 R-29 R-31, D-41,
T-02 T-08 T-09 T-10 T-12.

Uses the fake-sandbox "world" from test_eval_cycle.py (no Docker, no Gogs). "Restart" tests leave the database in
the state a crash leaves behind (rows running, leases not renewed) and then call the real recovery code.
A test marked xfail(strict) states the rule exactly; the code does not follow it yet (reason says why).
"""
from __future__ import annotations

import json
import os
import signal
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from hub import (app_state, audit, board, challenges, clock, commits, db, evals, jobs, runslots, scheduler)
from hub.gt import store as gt_store
from hub.sandbox import driver
from tests.api.conftest import signup  # noqa: F401  (kept for readers: how users are made)
from tests.api.test_eval_cycle import CLASSES, FakeEngine, drain, fake_run_snapshot, world  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
SLOT = 15 * 60


# ------------------------------------------------------------------------------------------------ helpers
def next_slot(fc) -> None:
    """Advance one eval interval and let the scheduler act."""
    fc.advance(SLOT)
    scheduler.tick()


def live_evals(cid: int) -> list[dict]:
    return [dict(r) for r in db.all("SELECT * FROM evals WHERE challenge_id=? AND kind='live' ORDER BY number", (cid,))]


def result_of(world, name: str, ev_id: int) -> dict:
    return dict(db.one("SELECT * FROM eval_results WHERE eval_id=? AND entrant_id=?",
                       (ev_id, world["ents"][name]["eid"])))


def score_of(result_id: int):
    r = db.one("SELECT * FROM eval_scores WHERE result_id=? AND current=1", (result_id,))
    return dict(r) if r else None


def login(world, name: str) -> None:
    """Sessions idle out after 2 h of fake time; sign in again before looking at a page."""
    world["ents"][name]["client"].post("/api/login", json={"username": name, "password": "Good-Pass-123"})


def teacher_login(world):
    world["teacher"].post("/api/login", json={"username": "teacher1", "password": "Correct-Horse-9"})
    return world["teacher"]


def student(world, name: str):
    return world["ents"][name]["client"]


def set_behaviour(world, name: str, behaviour: dict) -> None:
    cmt = db.scalar("SELECT id FROM commits WHERE entrant_id=? AND state='active'", (world["ents"][name]["eid"],))
    (app_state.cfg().path("snapshots", str(cmt)) / "behaviour.json").write_text(json.dumps(behaviour))


def patch_challenge(world, **settings):
    ch = challenges.get(world["cid"])
    r = world["teacher"].patch("/api/challenges/fruit", json={"row_version": ch["row_version"], "settings": settings})
    assert r.status_code == 200, r.text
    return r.json()


def only_perfect(world) -> None:
    """Keep only the 'perfect' entrant active, so one eval = one result (fewer moving parts)."""
    for name in ("empty", "crashy", "slowpoke"):
        db.run("UPDATE entrants SET status='withdrawn' WHERE id=?", (world["ents"][name]["eid"],))


def relabel(image_id: int, boxes: list[dict]) -> int:
    """A teacher saves and reviews a new label version; returns the new version number."""
    head = gt_store.get_labels(image_id)["head"]
    new = gt_store.save_labels(image_id, boxes, actor=None, base_version=head["version"],
                              challenge_id=1, review=True)
    return new["version"]


def make_final_review(world, fc) -> None:
    """Run one live eval, end the challenge, run the final and stop in final_review."""
    next_slot(fc)
    drain()
    fc.set("2026-12-01T12:00:01Z")
    scheduler.tick()
    scheduler.tick()
    drain()
    scheduler.tick()
    assert challenges.get(world["cid"])["state"] == "final_review"


# ------------------------------------------------------------------------------------------------ L-06
def test_L06_pause_during_eval_it_finishes_and_counts_but_no_new_evals(world, fake_clock):
    t = world["teacher"]
    next_slot(fake_clock)                                          # eval 1 created, nothing run yet
    ev = live_evals(world["cid"])[0]
    assert ev["state"] == "created"
    assert t.post("/api/challenges/fruit/pause", json={}).status_code == 200
    assert challenges.get(world["cid"])["state"] == "paused"
    drain()                                                        # the running eval finishes ...
    ev = dict(db.one("SELECT * FROM evals WHERE id=?", (ev["id"],)))
    assert ev["state"] == "done"
    assert db.scalar("SELECT sum(uses) FROM challenge_images WHERE split='live'") == 6      # ... and counts (I-16)
    snap = board.build(world["cid"])
    perfect = next(r for r in snap["rows"] if r["entrant_id"] == world["ents"]["perfect"]["eid"])
    assert perfect["evals_counted"] == 1 and score_of(result_of(world, "perfect", ev["id"])["id"])["after"] > 0
    for _ in range(3):                                             # ... and nothing new starts while paused
        next_slot(fake_clock)
        drain()
    assert len(live_evals(world["cid"])) == 1
    assert t.post("/api/challenges/fruit/run-now", json={}).json()["error"] == "challenge_not_open"
    assert db.scalar("SELECT count(*) FROM evals WHERE kind='quick'") == 0


# ------------------------------------------------------------------------------------------------ I-15 / I-16
def test_I15_one_seeded_order_per_eval_same_for_everyone(world, fake_clock, monkeypatch):
    seen: dict[str, list[list[str]]] = {}

    def spy(engine, snap, images, limits, *, run_label, **kw):
        imgs = list(images)
        seen.setdefault(run_label, []).append([i.ref for i in imgs])
        return fake_run_snapshot(engine, snap, imgs, limits, run_label=run_label, **kw)
    monkeypatch.setattr(driver, "run_snapshot", spy)
    orders = []
    for _ in range(3):                                             # (a 4th eval would skip the latency-excluded model)
        next_slot(fake_clock)
        drain()
    for ev in live_evals(world["cid"]):
        stored = [str(i) for i in json.loads(ev["images"])]
        orders.append(stored)
        rids = [r["id"] for r in db.all("SELECT id FROM eval_results WHERE eval_id=?", (ev["id"],))]
        sent = [seen[f"r{rid}"][0] for rid in rids if f"r{rid}" in seen]
        assert len(sent) == len(rids) == 4
        assert all(s == stored for s in sent)                      # every entrant got the same images in one order
        ch = challenges.get(world["cid"])
        assert ev["seed"] == evals.seed_for(ch, "live", ev["number"])            # the order comes from the stored seed
    # the order is seeded per eval: different evals do not all use one fixed order
    assert len({tuple(o) for o in orders}) > 1
    # what a student sees: gallery positions follow the same order for two different students
    ev1 = live_evals(world["cid"])[0]
    urls = {}
    for name in ("perfect", "empty"):
        login(world, name)
        d = student(world, name).get("/api/challenges/fruit/evals/live/1").json()
        urls[name] = [g["url"] for g in d["gallery"]]
    assert urls["perfect"] == urls["empty"] and len(urls["perfect"]) == 6


def test_I16_usage_counter_counts_only_done_or_partial_evals(world, fake_clock):
    def uses() -> int:
        return db.scalar("SELECT sum(uses) FROM challenge_images WHERE split='live'")
    # eval 1: done (everybody finishes or fails on their own) -> counted
    next_slot(fake_clock)
    drain()
    e1 = live_evals(world["cid"])[0]
    assert e1["state"] in ("done", "partial") and uses() == 6
    # eval 2: partial (one model is a server problem = grey) -> counted
    next_slot(fake_clock)
    db.run("UPDATE eval_results SET state='grey', category='server', finished_at=? WHERE eval_id=? AND entrant_id=?",
           (clock.iso(), live_evals(world["cid"])[1]["id"], world["ents"]["perfect"]["eid"]))
    db.run("UPDATE jobs SET state='cancelled' WHERE idem_key=?", (f"eval_run:{result_of(world, 'perfect', live_evals(world['cid'])[1]['id'])['id']}",))
    drain()
    e2 = live_evals(world["cid"])[1]
    assert e2["state"] == "partial" and uses() == 12
    # eval 3: not counted (every model failed on the same image = the image is the problem, R-32) -> NOT counted
    for name in ("perfect", "empty", "slowpoke"):
        set_behaviour(world, name, {"mode": "crash_at", "at": 2})
    next_slot(fake_clock)
    drain()
    e3 = live_evals(world["cid"])[2]
    assert e3["state"] == "not_counted" and uses() == 12
    # eval 4: not counted because every result is grey (no model could run)
    for name in ("perfect", "empty", "slowpoke", "crashy"):
        cmt = db.scalar("SELECT id FROM commits WHERE entrant_id=? AND state='active'", (world["ents"][name]["eid"],))
        (app_state.cfg().path("snapshots", str(cmt)) / "miner.py").unlink()          # snapshot missing = GREY server
    next_slot(fake_clock)
    drain()
    e4 = live_evals(world["cid"])[3]
    assert e4["state"] == "not_counted" and e4["reason"] == "all_grey" and uses() == 12


# ------------------------------------------------------------------------------------------------ L-13
def test_L13_extend_after_end_before_finalize_reopens_and_supersedes_final(world, fake_clock):
    make_final_review(world, fake_clock)
    t = teacher_login(world)
    final1 = dict(db.one("SELECT * FROM evals WHERE kind='final'"))
    assert db.scalar("SELECT count(*) FROM commits WHERE challenge_id=? AND state='final'", (world["cid"],)) == 4
    # changing the end time by plain edit is refused: extending after the end goes through "Re-open"
    ch = challenges.get(world["cid"])
    r = t.patch("/api/challenges/fruit", json={"row_version": ch["row_version"], "end_at": "2026-12-01T18:00:00Z"})
    assert r.json()["error"] == "use_reopen"
    r = t.post("/api/challenges/fruit/reopen", json={"end_at": "2026-12-01T15:00:00Z", "reason": "more time",
                                                     "confirm": "fruit"})
    assert r.status_code == 200, r.text
    ch = challenges.get(world["cid"])
    assert ch["state"] == "open" and clock.to_ts(ch["end_at"]) == clock.to_ts("2026-12-01T15:00:00Z")
    assert db.one("SELECT state FROM evals WHERE id=?", (final1["id"],))["state"] == "superseded"   # final superseded
    assert db.scalar("SELECT count(*) FROM commits WHERE challenge_id=? AND state='active'", (world["cid"],)) == 4
    # a student does not see the superseded final any more
    login(world, "perfect")
    mine = student(world, "perfect").get("/api/challenges/fruit/evals/mine").json()["evals"]
    assert all(x["kind"] != "final" for x in mine)
    # live evals go on, and when the new end passes a NEW final runs (the old one stays superseded)
    next_slot(fake_clock)
    drain()
    assert len(live_evals(world["cid"])) == 2
    fake_clock.set("2026-12-01T15:00:01Z")
    scheduler.tick()
    scheduler.tick()
    drain()
    scheduler.tick()
    finals = [dict(x) for x in db.all("SELECT * FROM evals WHERE kind='final' ORDER BY number")]
    assert [f["state"] for f in finals][0] == "superseded" and len(finals) == 2 and finals[1]["state"] == "done"
    assert challenges.get(world["cid"])["state"] == "final_review"


def test_L13_reopen_from_ending_and_final_running_too(world, fake_clock):
    next_slot(fake_clock)
    drain()
    fake_clock.set("2026-12-01T12:00:01Z")
    scheduler.tick()
    t = teacher_login(world)
    assert challenges.get(world["cid"])["state"] == "ending"
    assert t.post("/api/challenges/fruit/reopen", json={"end_at": "2026-12-01T14:00:00Z", "reason": "x",
                                                        "confirm": "fruit"}).status_code == 200
    assert challenges.get(world["cid"])["state"] == "open"
    fake_clock.set("2026-12-01T14:00:01Z")
    scheduler.tick()
    scheduler.tick()
    t = teacher_login(world)
    assert challenges.get(world["cid"])["state"] == "final_running"      # final created, not yet run
    fin = db.one("SELECT * FROM evals WHERE kind='final'")
    assert t.post("/api/challenges/fruit/reopen", json={"end_at": "2026-12-01T17:00:00Z", "reason": "again",
                                                        "confirm": "fruit"}).status_code == 200
    assert db.one("SELECT state FROM evals WHERE id=?", (fin["id"],))["state"] == "superseded"


# ------------------------------------------------------------------------------------------------ latency / streak rules
def slow_streak(world, name="slowpoke"):
    return db.one("SELECT * FROM streaks WHERE entrant_id=?", (world["ents"][name]["eid"],))


def board_dots(world, name="slowpoke") -> dict:
    snap = board.build(world["cid"])
    row = next(r for r in snap["rows"] if r["entrant_id"] == world["ents"][name]["eid"])
    return {n: c["latency"] for n, c in row["cards"].items()}, row


def test_L19_latency_limit_change_is_future_only(world, fake_clock):
    t = teacher_login(world)
    next_slot(fake_clock)
    drain()
    ev1 = live_evals(world["cid"])[0]
    before = result_of(world, "slowpoke", ev1["id"])
    assert before["latency_state"] == "fail" and before["p95_ms"] == 500.0
    dots_before, _ = board_dots(world)
    # the teacher relaxes the limit AND the percentile
    patch_challenge(world, latency_ms=1000.0, latency_q=0.9)
    after = result_of(world, "slowpoke", ev1["id"])
    assert (after["latency_state"], after["p95_ms"]) == ("fail", 500.0)           # past result untouched
    assert slow_streak(world)["count"] == 1
    evals.rescore_challenge({"challenge_id": world["cid"]}, None)                 # even a re-score keeps the verdict
    assert result_of(world, "slowpoke", ev1["id"])["latency_state"] == "fail"
    assert board_dots(world)[0] == dots_before
    # a new eval is judged with the new limit
    next_slot(fake_clock)
    drain()
    ev2 = live_evals(world["cid"])[1]
    assert result_of(world, "slowpoke", ev2["id"])["latency_state"] == "pass"


def _has_rejudge() -> bool:
    from hub.app import create_app  # noqa: F401
    from hub.api import all_routes
    paths = [getattr(r, "path", "") for r in all_routes()]
    return any("judge" in p for p in paths) or any("judge" in n for n in dir(evals))


def test_L19_rejudge_latency_recomputes_past_evals_from_stored_times(world, fake_clock):
    assert _has_rejudge()
    next_slot(fake_clock)
    drain()
    ev1 = live_evals(world["cid"])[0]
    teacher_login(world)
    patch_challenge(world, latency_ms=1000.0)
    # (once implemented: call it here, then the past verdict must flip to pass from the stored times)
    fn = next(getattr(evals, n) for n in dir(evals) if "judge" in n)
    fn(world["cid"])
    assert result_of(world, "slowpoke", ev1["id"])["latency_state"] == "pass"


def test_T10_limit_change_is_future_only_streak_and_exclusion_stay(world, fake_clock):
    teacher_login(world)
    for _ in range(2):
        next_slot(fake_clock)
        drain()
    assert slow_streak(world)["count"] == 2
    patch_challenge(world, latency_ms=1000.0)
    assert slow_streak(world)["count"] == 2                                        # the change did not touch the streak
    assert [result_of(world, "slowpoke", e["id"])["latency_state"] for e in live_evals(world["cid"])] == ["fail"] * 2
    next_slot(fake_clock)                                                          # eval 3 uses the new limit: pass
    drain()
    assert slow_streak(world)["count"] == 0 and slow_streak(world)["settled"] == 0


def test_T10_settled_exclusion_stays_after_limit_change(world, fake_clock):
    for _ in range(3):
        next_slot(fake_clock)
        drain()
    assert slow_streak(world)["settled"] == 1
    teacher_login(world)
    patch_challenge(world, latency_ms=1000.0)
    next_slot(fake_clock)
    drain()
    r = result_of(world, "slowpoke", live_evals(world["cid"])[3]["id"])
    assert r["excluded"] == "excluded_latency" and r["state"] == "grey"            # still excluded: not re-judged
    assert slow_streak(world)["settled"] == 1


def test_T02_a_pass_clears_a_building_streak_a_settled_three_stays(world, fake_clock):
    from hub.scoring.latency import StreakState, update_streak
    assert update_streak(StreakState(streak=2), "pass").streak == 0
    assert update_streak(StreakState(streak=3), "pass").streak == 3
    # through real evals: two fails, then a pass clears it
    teacher_login(world)
    for _ in range(2):
        next_slot(fake_clock)
        drain()
    assert slow_streak(world)["count"] == 2
    patch_challenge(world, latency_ms=1000.0)
    next_slot(fake_clock)
    drain()
    assert slow_streak(world)["count"] == 0
    dots, _ = board_dots(world)
    assert [dots[n] for n in sorted(dots)] == ["1", "2", "pass"]                    # what the student sees
    # a settled 3 stays through later passes, until new content
    patch_challenge(world, latency_ms=100.0)
    for _ in range(3):
        next_slot(fake_clock)
        drain()
    assert slow_streak(world)["settled"] == 1 and slow_streak(world)["count"] == 3
    patch_challenge(world, latency_ms=1000.0)
    next_slot(fake_clock)
    drain()
    assert slow_streak(world)["settled"] == 1 and slow_streak(world)["count"] == 3  # a pass would be impossible: excluded
    eid = world["ents"]["slowpoke"]["eid"]
    db.run("UPDATE commits SET state='superseded' WHERE entrant_id=? AND state='active'", (eid,))
    cmt = db.insert("INSERT INTO commits(challenge_id, entrant_id, sha, state, requested_at, activated_at, model_hash,"
                    " content_hash) VALUES(?,?,?,?,?,?,?,?)",
                    (world["cid"], eid, "f" * 40, "active", clock.iso(), clock.iso(), "m-new", "c-new"))
    snap = app_state.cfg().path("snapshots", str(cmt))
    snap.mkdir(parents=True)
    (snap / "miner.py").write_text("# fake")
    (snap / "behaviour.json").write_text(json.dumps({"mode": "slow", "ms": 500.0}))
    patch_challenge(world, latency_ms=100.0)
    next_slot(fake_clock)
    drain()
    last = live_evals(world["cid"])[-1]
    assert result_of(world, "slowpoke", last["id"])["excluded"] is None            # new content runs again
    new_row = db.one("SELECT * FROM streaks WHERE entrant_id=? AND content_hash='c-new'", (eid,))
    assert new_row["count"] == 1 and new_row["settled"] == 0


def test_T08_quick_checks_and_preflight_are_shown_never_counted(world, fake_clock, monkeypatch):
    from hub import fetch
    ch = challenges.get(world["cid"])
    eid = world["ents"]["slowpoke"]["eid"]
    # three quick checks that fail the latency limit: shown to the student, but no streak
    for _ in range(3):
        ev = evals.create_eval(ch, "quick", created_by="commit", only_entrant=eid)
        assert ev is not None
        drain()
    quick = [dict(r) for r in db.all("SELECT * FROM evals WHERE kind='quick'")]
    assert len(quick) == 3 and all(q["state"] in ("done", "partial") for q in quick)
    assert db.one("SELECT latency_state FROM eval_results WHERE eval_id=?", (quick[0]["id"],))["latency_state"] == "fail"
    assert slow_streak(world) is None                                              # never counted
    login(world, "slowpoke")
    mine = student(world, "slowpoke").get("/api/challenges/fruit/evals/mine").json()["evals"]
    assert [x["kind"] for x in mine].count("quick") == 3 and all(x["latency"] == "fail" for x in mine)   # shown
    # a preflight ("Check repo") run is not counted either
    monkeypatch.setattr(commits, "client", lambda: object())

    def fake_fetch(client, owner, repo, sha, *, snapshots_dir, commit_id, **kw):
        snap = snapshots_dir / str(commit_id)
        snap.mkdir(parents=True, exist_ok=True)
        (snap / "miner.py").write_text("# fake")
        (snap / "behaviour.json").write_text(json.dumps({"mode": "slow", "ms": 500.0}))
        return fetch.SnapshotResult(True, files=[], model_hash="m", content_hash="c-pf", snapshot_dir=snap,
                                    commit_sha=sha)
    monkeypatch.setattr(fetch, "fetch_snapshot", fake_fetch)
    user = dict(db.one("SELECT * FROM users WHERE username='slowpoke'"))
    jid = commits.preflight(user, ch, "a" * 40)
    drain()
    assert db.one("SELECT state FROM jobs WHERE id=?", (jid,))["state"] == "done"
    assert slow_streak(world) is None
    assert db.scalar("SELECT count(*) FROM evals WHERE kind='live'") == 0
    # and the first live eval still runs the model (it is not excluded)
    next_slot(fake_clock)
    drain()
    assert result_of(world, "slowpoke", live_evals(world["cid"])[0]["id"])["state"] == "ok"
    assert slow_streak(world)["count"] == 1


def test_T09_pause_the_streak_carries_on(world, fake_clock):
    t = teacher_login(world)
    for _ in range(2):
        next_slot(fake_clock)
        drain()
    assert slow_streak(world)["count"] == 2
    assert t.post("/api/challenges/fruit/pause", json={}).status_code == 200
    fake_clock.advance(3600)
    scheduler.tick()
    t = teacher_login(world)
    assert t.post("/api/challenges/fruit/resume", json={}).status_code == 200
    assert slow_streak(world)["count"] == 2                                        # not reset by the pause
    next_slot(fake_clock)
    drain()
    assert len(live_evals(world["cid"])) == 3
    st = slow_streak(world)
    assert st["count"] == 3 and st["settled"] == 1                                 # carried on: 2 + 1 = settled
    dots, row = board_dots(world)
    assert [dots[n] for n in sorted(dots)] == ["1", "2", "3"] and {"kind": "excluded_latency"} in row["chips"]


def settle_slowpoke(world, fake_clock):
    for _ in range(3):
        next_slot(fake_clock)
        drain()
    assert slow_streak(world)["settled"] == 1


def test_T12_teacher_clears_an_exclusion_streak_zero_and_audited(world, fake_clock):
    settle_slowpoke(world, fake_clock)
    t = teacher_login(world)
    eid = world["ents"]["slowpoke"]["eid"]
    n_audit = db.scalar("SELECT count(*) FROM audit")
    r = t.post(f"/api/entrants/{eid}/clear-latency", json={"reason": "fixed their model after class"})
    assert r.status_code == 200, r.text
    st = slow_streak(world)
    assert st["count"] == 0 and st["settled"] == 0                                  # streak 0
    row = db.one("SELECT * FROM audit WHERE action='latency.clear' ORDER BY id DESC LIMIT 1")
    assert row is not None and row["reason"] == "fixed their model after class" and row["object_id"] == str(eid)
    assert db.scalar("SELECT count(*) FROM audit") > n_audit and audit.verify_chain()[0]
    # the model runs again in the next eval
    next_slot(fake_clock)
    drain()
    res = result_of(world, "slowpoke", live_evals(world["cid"])[-1]["id"])
    assert res["excluded"] is None and res["state"] == "ok"
    # a student cannot do it
    s = student(world, "slowpoke")
    login(world, "slowpoke")
    assert s.post(f"/api/entrants/{eid}/clear-latency", json={"reason": "please"}).status_code in (401, 403)


def test_T12_clearing_an_exclusion_is_announced(world, fake_clock):
    settle_slowpoke(world, fake_clock)
    t = teacher_login(world)
    eid = world["ents"]["slowpoke"]["eid"]
    n_msg = db.scalar("SELECT count(*) FROM messages")
    n_not = db.scalar("SELECT count(*) FROM notifications WHERE user_id=?", (world["ents"]["slowpoke"]["uid"],))
    assert t.post(f"/api/entrants/{eid}/clear-latency", json={"reason": "fixed"}).status_code == 200
    announced = (db.scalar("SELECT count(*) FROM messages") > n_msg or
                 db.scalar("SELECT count(*) FROM notifications WHERE user_id=?",
                           (world["ents"]["slowpoke"]["uid"],)) > n_not)
    assert announced


# ------------------------------------------------------------------------------------------------ L-20
def test_L20_cores_and_memory_change_apply_to_future_runs_only(world, fake_clock, monkeypatch):
    seen = []

    def spy(engine, snap, images, limits, *, run_label, **kw):
        seen.append((run_label, limits.cpuset.count(",") + 1, limits.memory_mb))
        return fake_run_snapshot(engine, snap, images, limits, run_label=run_label, **kw)
    monkeypatch.setattr(driver, "run_snapshot", spy)
    next_slot(fake_clock)
    drain()
    assert {(c, m) for _, c, m in seen} == {(2, 4096)}
    teacher_login(world)
    patch_challenge(world, cores=1, memory_mb=2048)
    ev1 = live_evals(world["cid"])[0]
    assert ev1["state"] == "done"                                                   # the past eval is not redone
    seen.clear()
    db.set_setting("needs_calibration", False)                                      # (calibrated again)
    next_slot(fake_clock)
    drain()
    assert seen and {(c, m) for _, c, m in seen} == {(1, 2048)}


def test_L20_cores_or_memory_change_forces_calibration_with_a_warning(world, fake_clock):
    t = teacher_login(world)
    ch = challenges.get(world["cid"])
    r = t.patch("/api/challenges/fruit", json={"row_version": ch["row_version"], "settings": {"cores": 1}})
    assert r.status_code == 200
    assert any("warn" in k for k in r.json())                                       # the teacher is warned
    assert db.get_setting("needs_calibration", False) is True                       # calibration is forced
    health = t.get("/api/admin/health").json()
    assert health["needs_calibration"] is True
    next_slot(fake_clock)                                                           # and evals wait for it
    assert db.scalar("SELECT count(*) FROM evals WHERE kind='live'") == 0
    assert db.scalar("SELECT count(*) FROM audit WHERE action='eval.skipped' AND after LIKE '%calibration%'") == 1


# ------------------------------------------------------------------------------------------------ R-27 / R-31 (timing)
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))


def retime(monkeypatch, *, ms=None, echo_ms=None, echo_max_ms=None):
    """Wrap the fake sandbox: replace the per-image times (list, by position) and/or the echo calibration."""
    import dataclasses

    def run(engine, snap, images, limits, *, run_label, **kw):
        res = fake_run_snapshot(engine, snap, images, limits, run_label=run_label, **kw)
        outs = res.images
        if ms is not None:
            outs = [dataclasses.replace(o, ms=ms[i] if i < len(ms) else ms[-1]) for i, o in enumerate(outs)]
        extra = {}
        if echo_ms is not None:
            extra["echo_ms"] = echo_ms
        if echo_max_ms is not None:
            extra["echo_max_ms"] = echo_max_ms
        return dataclasses.replace(res, images=outs, **extra)
    monkeypatch.setattr(driver, "run_snapshot", run)


def test_R27_three_warmup_images_are_excluded_from_latency(world, fake_clock, monkeypatch):
    only_perfect(world)
    retime(monkeypatch, ms=[900.0, 900.0, 900.0, 20.0, 20.0, 20.0])               # slow first 3, then fast
    next_slot(fake_clock)
    drain()
    r = result_of(world, "perfect", live_evals(world["cid"])[0]["id"])
    assert r["latency_state"] == "pass" and r["p95_ms"] == 20.0                    # limit is 100 ms
    assert r["max_ms"] == 900.0                                                    # the slow images were measured ...
    assert slow_streak(world, "perfect") is None or slow_streak(world, "perfect")["count"] == 0
    login(world, "perfect")
    d = student(world, "perfect").get("/api/challenges/fruit/evals/live/1").json()
    assert d["result"]["latency"]["state"] == "pass" and d["result"]["latency"]["p95"] == 20.0   # ... and shown


def test_R27_only_three_images_are_excluded_not_four(world, fake_clock, monkeypatch):
    only_perfect(world)
    retime(monkeypatch, ms=[900.0, 900.0, 900.0, 900.0, 20.0, 20.0])             # the 4th slow image counts
    next_slot(fake_clock)
    drain()
    r = result_of(world, "perfect", live_evals(world["cid"])[0]["id"])
    assert r["latency_state"] == "fail" and r["p95_ms"] == 900.0


def test_R27_real_driver_slow_first_images_still_pass_latency(client, tmp_path):
    """The real driver + harness (as a host process): the miner needs 0.3 s for its first 3 images (model warm-up).
    Those are measured (ms is recorded) but are not part of the latency verdict."""
    from sandbox_helpers import LocalEngine, make_jpegs
    snap = tmp_path / "snap"
    snap.mkdir()
    (snap / "miner.py").write_text(
        "import time\n"
        "class Miner:\n"
        "    def __init__(self, path):\n"
        "        self.n = 0\n"
        "    def predict_batch(self, batch_images, offset, n_keypoints):\n"
        "        self.n += 1\n"
        "        time.sleep(0.3 if self.n <= 3 else 0.01)\n"
        "        return [{'frame_id': offset, 'boxes': []}]\n")
    res = driver.run_snapshot(LocalEngine(), snap, make_jpegs(6), driver.Limits(cpuset="0", init_timeout_s=20,
                                                                                image_timeout_s=10, warmup=3),
                              run_label="r27")
    assert res.outcome == "ok"
    ms = [o.ms for o in res.images]
    assert all(m >= 250 for m in ms[:3]) and all(m < 150 for m in ms[3:]), ms
    s = challenges.defaults()                                                      # limit 200 ms, p95
    state, p95 = evals._latency(res, [m for m in ms], s)
    assert state == "pass" and p95 < 150


def test_R31_host_busy_score_kept_latency_not_measured(world, fake_clock, monkeypatch):
    db.set_setting("echo_baseline_ms", 0.5)
    retime(monkeypatch, echo_ms=6.0, echo_max_ms=6.0)                              # echo is 5.5 ms over the baseline
    next_slot(fake_clock)
    drain()
    ev = live_evals(world["cid"])[0]
    perfect, slow = result_of(world, "perfect", ev["id"]), result_of(world, "slowpoke", ev["id"])
    assert perfect["state"] == "ok" and score_of(perfect["id"])["after"] > 0       # score kept
    assert perfect["latency_state"] == "not_measured"
    assert slow["latency_state"] == "not_measured" and slow["state"] == "ok"      # a slow model is not failed either
    assert (slow_streak(world) or {"count": 0})["count"] == 0                      # neither counted nor reset
    dots, _ = board_dots(world)
    assert list(dots.values()) == ["not_measured"]                                    # the grey dot
    login(world, "perfect")
    d = student(world, "perfect").get("/api/challenges/fruit/evals/live/1").json()
    assert d["result"]["after"] > 0 and d["result"]["latency"]["state"] == "not_measured"


def test_R31_echo_exactly_baseline_plus_5_ms_is_still_measured(world, fake_clock, monkeypatch):
    db.set_setting("echo_baseline_ms", 0.5)
    retime(monkeypatch, echo_ms=5.5, echo_max_ms=5.5)                              # not "> baseline + 5"
    next_slot(fake_clock)
    drain()
    ev = live_evals(world["cid"])[0]
    assert result_of(world, "perfect", ev["id"])["latency_state"] == "pass"
    assert result_of(world, "slowpoke", ev["id"])["latency_state"] == "fail"


def test_R31_real_driver_busy_host_echo_marks_latency_not_measured(client, tmp_path):
    """Load: the fake harness answers every message 40 ms late (a busy host). The driver's echo calibration sees it
    and the eval turns the latency verdict into 'not measured'."""
    from sandbox_helpers import FAKE_HARNESS, LocalEngine, make_jpegs
    db.set_setting("echo_baseline_ms", 0.5)
    eng = LocalEngine(harness=FAKE_HARNESS, env={"FAKE_ECHO_MS": "40", "FAKE_PREDICT_MS": "5"})
    snap = tmp_path / "s"
    snap.mkdir()
    res = driver.run_snapshot(eng, snap, make_jpegs(6), driver.Limits(cpuset="0"), run_label="r31")
    assert res.outcome == "ok" and res.echo_ms > 30
    state, _ = evals._latency(res, [o.ms for o in res.images], challenges.defaults())
    assert state == "not_measured"
    quiet = LocalEngine(harness=FAKE_HARNESS, env={"FAKE_PREDICT_MS": "5"})
    res2 = driver.run_snapshot(quiet, snap, make_jpegs(6), driver.Limits(cpuset="0"), run_label="r31b")
    db.set_setting("echo_baseline_ms", res2.echo_ms)                               # calibrated on a quiet host
    assert evals._latency(res2, [o.ms for o in res2.images], challenges.defaults())[0] == "pass"


def test_R31_one_slow_echo_spike_p95_over_baseline_marks_not_measured(world, fake_clock, monkeypatch):
    db.set_setting("echo_baseline_ms", 0.5)
    retime(monkeypatch, echo_ms=0.5, echo_max_ms=12.0)                             # median fine, p95 = 12 ms > 5.5
    next_slot(fake_clock)
    drain()
    ev = live_evals(world["cid"])[0]
    assert result_of(world, "perfect", ev["id"])["latency_state"] == "not_measured"


# ------------------------------------------------------------------------------------------------ R-03
def break_scoring(monkeypatch):
    real = evals.score_predictions

    def boom(*a, **kw):
        raise ZeroDivisionError("bug in hub scoring")
    monkeypatch.setattr(evals, "score_predictions", boom)
    return real


def test_R03_bug_in_scoring_is_grey_scoring_error_and_predictions_are_kept(world, fake_clock, monkeypatch):
    break_scoring(monkeypatch)
    next_slot(fake_clock)
    drain()
    ev = live_evals(world["cid"])[0]
    for name in ("perfect", "empty", "slowpoke"):                                   # models that ran fine
        r = result_of(world, name, ev["id"])
        assert (r["state"], r["category"]) == ("grey", "scoring_error"), name
        assert r["preds_blob"] and evals.get_json(r["preds_blob"])                  # predictions kept
        assert score_of(r["id"]) is None
    assert result_of(world, "crashy", ev["id"])["state"] == "own_fail"              # the student's own crash stays RED
    login(world, "perfect")
    d = student(world, "perfect").get("/api/challenges/fruit/evals/live/1").json()
    assert d["result"]["state"] == "grey" and d["result"]["category"] == "scoring_error"
    _, row = board_dots(world, "perfect")
    assert row["evals_counted"] == 0                                                # nobody is punished with a zero


def test_R03_after_the_bug_is_fixed_a_rescore_repairs_the_grey_results(world, fake_clock, monkeypatch):
    real = break_scoring(monkeypatch)
    next_slot(fake_clock)
    drain()
    ev = live_evals(world["cid"])[0]
    monkeypatch.setattr(evals, "score_predictions", real)                           # the bug is fixed
    t = teacher_login(world)
    r = t.post("/api/challenges/fruit/rescore", json={"reason": "scoring bug fixed"})
    assert r.status_code == 202
    drain()
    res = result_of(world, "perfect", ev["id"])
    assert res["state"] == "ok" and abs(score_of(res["id"])["raw"] - 100.0) < 1e-6
    assert dict(db.one("SELECT * FROM evals WHERE id=?", (ev["id"],)))["state"] in ("done", "partial")


# ------------------------------------------------------------------------------------------------ R-29
def _decode(data: bytes):
    import cv2
    import numpy as np
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED)


def test_R29_grayscale_and_huge_images_are_never_sent_normalized_at_upload(world, fake_clock, monkeypatch):
    import cv2
    import numpy as np
    blobs = app_state.blobs()
    rng = np.random.default_rng(1)
    gray8 = cv2.GaussianBlur(rng.integers(0, 255, (480, 640), dtype=np.uint8), (0, 0), 3)          # 1 channel
    gray16 = (cv2.GaussianBlur(rng.integers(0, 255, (480, 640), dtype=np.uint8), (0, 0), 3).astype(np.uint16) * 257)
    huge = np.zeros((3000, 4000, 3), np.uint8)
    huge[:, :2000] = (10, 200, 90)
    huge[1000:2000, 1000:3000] = (250, 30, 30)
    uploads = {"gray8": cv2.imencode(".jpg", gray8)[1].tobytes(), "gray16": cv2.imencode(".png", gray16)[1].tobytes(),
               "huge": cv2.imencode(".png", huge)[1].tobytes()}
    assert _decode(uploads["gray8"]).ndim == 2 and _decode(uploads["gray16"]).dtype == np.uint16   # the inputs are odd
    ids = {}
    for name, data in uploads.items():
        ing = gt_store.ingest_image(blobs, data, source="teacher", orig_name=name + ".img")
        assert ing.created, name
        row = db.one("SELECT * FROM images WHERE id=?", (ing.image_id,))
        stored = _decode(blobs.read(row["sha"]))
        assert stored.dtype == np.uint8 and stored.ndim == 3 and stored.shape[2] == 3, name     # 8-bit, 3 channels
        assert max(stored.shape[:2]) <= 1920 and (row["w"], row["h"]) == (stored.shape[1], stored.shape[0]), name
        ids[name] = ing.image_id
        db.run("UPDATE images SET status='accepted' WHERE id=?", (ing.image_id,))
        db.insert("INSERT INTO labels(image_id, version, boxes, status, created_at) VALUES(?,?,?,?,?)",
                  (ing.image_id, 1, "[]", "reviewed", clock.iso()))
        db.insert("INSERT INTO challenge_images(challenge_id, image_id, split, added_at) VALUES(?,?,?,?)",
                  (world["cid"], ing.image_id, "live", clock.iso()))
    assert max(db.one("SELECT w, h FROM images WHERE id=?", (ids["huge"],))) == 1920               # downsized
    # an eval over the whole live pool: whatever reaches the sandbox is already normalized
    teacher_login(world)
    patch_challenge(world, n_images=15)
    sent: dict[str, bytes] = {}

    def spy(engine, snap, images, limits, *, run_label, **kw):
        imgs = list(images)
        for i in imgs:
            sent[i.ref] = i.data
        return fake_run_snapshot(engine, snap, imgs, limits, run_label=run_label, **kw)
    monkeypatch.setattr(driver, "run_snapshot", spy)
    next_slot(fake_clock)
    drain()
    assert set(str(i) for i in ids.values()) <= set(sent)                       # the odd images really were sampled
    for name, iid in ids.items():                                                  # (the other pool images are dummies)
        arr = _decode(sent[str(iid)])
        assert arr.dtype == np.uint8 and arr.ndim == 3 and arr.shape[2] == 3 and max(arr.shape[:2]) <= 1920, name


# ------------------------------------------------------------------------------------------------ I-03 / I-04 / I-05 / I-09
def v1_model(monkeypatch, calls=None):
    """A model that answers exactly the version-1 labels (what the teacher saw first)."""
    def run(engine, snap, images, limits, *, run_label, **kw):
        outs = []
        for im in list(images):
            boxes = [{"x1": b["x1"] * 640, "y1": b["y1"] * 480, "x2": b["x2"] * 640, "y2": b["y2"] * 480,
                      "cls_id": CLASSES.index(b["k"]), "conf": 0.9}
                     for b in json.loads(db.scalar("SELECT boxes FROM labels WHERE image_id=? AND version=1",
                                                   (int(im.ref),)))]
            outs.append(driver.ImageOut(ref=im.ref, frame={"frame_id": 0, "boxes": boxes}, ms=20.0, error=None))
        if calls is not None:
            calls.append(run_label)
        return driver.RunResult(outcome="ok", category=None, message="", failed_index=None, images=outs,
                                init_ms=5.0, echo_ms=0.1, log_tail="", peak_mem_mb=10)
    monkeypatch.setattr(driver, "run_snapshot", run)


MOVED = [{"k": "banana", "x1": 0.6, "y1": 0.6, "x2": 0.9, "y2": 0.9}]


def gallery_gt(world, name: str, number: int) -> list:
    login(world, name)
    d = student(world, name).get(f"/api/challenges/fruit/evals/live/{number}").json()
    return d["gallery"], d


def test_I03_removed_image_stays_in_past_evals_and_is_kept_while_referenced(world, fake_clock):
    next_slot(fake_clock)
    drain()
    ev1 = live_evals(world["cid"])[0]
    used = json.loads(ev1["images"])
    victim = used[0]
    blobs = app_state.blobs()
    sha = db.scalar("SELECT sha FROM images WHERE id=?", (victim,))
    gal0, d0 = gallery_gt(world, "perfect", 1)
    before = (d0["result"]["after"], len(gal0), gal0[0]["gt"])
    teacher_login(world)
    assert gt_store.remove_from_pool(world["cid"], [victim], None)["removed"] == [victim]
    assert gt_store.delete_image(blobs, victim, None, "bad photo") == "retired"      # referenced: kept, only retired
    assert db.scalar("SELECT status FROM images WHERE id=?", (victim,)) == "retired"
    assert blobs.read(sha)                                                           # stored by hash, still there
    gal1, d1 = gallery_gt(world, "perfect", 1)
    assert (d1["result"]["after"], len(gal1), gal1[0]["gt"]) == before               # past eval looks the same
    idx = used.index(victim)
    r = student(world, "perfect").get(gal1[idx]["url"])
    assert r.status_code == 200 and r.content == blobs.read(sha)                     # and the image still shows
    evals.rescore_challenge({"challenge_id": world["cid"]}, None)                     # a re-score still works
    assert score_of(result_of(world, "perfect", ev1["id"])["id"])["after"] == before[0]
    # the removed image is not used in new evals
    next_slot(fake_clock)
    drain()
    assert victim not in json.loads(live_evals(world["cid"])[1]["images"])


def test_I03_image_never_used_is_purged_when_removed(world):
    blobs = app_state.blobs()
    iid = db.scalar("SELECT image_id FROM challenge_images WHERE split='live' ORDER BY image_id LIMIT 1")
    sha = db.scalar("SELECT sha FROM images WHERE id=?", (iid,))
    gt_store.remove_from_pool(world["cid"], [iid], None)
    assert gt_store.delete_image(blobs, iid, None, "duplicate") == "purged"
    assert db.scalar("SELECT status FROM images WHERE id=?", (iid,)) == "purged"
    assert not blobs.path(sha).exists()


def test_I04_relabel_affects_future_evals_only_past_evals_stay(world, fake_clock, monkeypatch):
    only_perfect(world)
    teacher_login(world)
    patch_challenge(world, n_images=12)                                             # every eval uses all 12 images
    v1_model(monkeypatch)
    next_slot(fake_clock)
    drain()
    ev1 = live_evals(world["cid"])[0]
    x = json.loads(ev1["images"])[0]
    idx = json.loads(ev1["images"]).index(x)
    res1 = result_of(world, "perfect", ev1["id"])
    raw1 = score_of(res1["id"])["raw"]
    assert abs(raw1 - 100.0) < 1e-6
    gal1, d1 = gallery_gt(world, "perfect", 1)
    v2 = relabel(x, MOVED)
    assert v2 == 2
    # past eval: same frozen version, same GT on screen, same score — also after a re-score (I-13)
    assert json.loads(db.one("SELECT label_versions FROM evals WHERE id=?", (ev1["id"],))["label_versions"])[str(x)] == 1
    gal1b, d1b = gallery_gt(world, "perfect", 1)
    assert gal1b[idx]["gt"] == gal1[idx]["gt"] and d1b["result"]["after"] == d1["result"]["after"]
    evals.rescore_challenge({"challenge_id": world["cid"]}, None)
    assert abs(score_of(res1["id"])["raw"] - raw1) < 1e-9
    # future eval: new version, scored against the new boxes (the old-label model now misses image x)
    next_slot(fake_clock)
    drain()
    ev2 = live_evals(world["cid"])[1]
    assert json.loads(ev2["label_versions"])[str(x)] == 2
    gal2, d2 = gallery_gt(world, "perfect", 2)
    assert gal2[json.loads(ev2["images"]).index(x)]["gt"] != gal1[idx]["gt"]
    assert score_of(result_of(world, "perfect", ev2["id"])["id"])["raw"] < raw1 - 1e-6


def test_I05_label_edited_during_a_running_eval_uses_frozen_versions(world, fake_clock, monkeypatch):
    for name in ("crashy", "slowpoke"):
        db.run("UPDATE entrants SET status='withdrawn' WHERE id=?", (world["ents"][name]["eid"],))
    teacher_login(world)
    patch_challenge(world, n_images=12)
    calls: list[str] = []
    v1_model(monkeypatch, calls)
    next_slot(fake_clock)                                                           # eval created, frozen
    ev = live_evals(world["cid"])[0]
    imgs = json.loads(ev["images"])
    frozen = json.loads(ev["label_versions"])
    assert set(frozen.values()) == {1} and len(frozen) == 12
    job = jobs.lease(("eval",), "t")                                                # first model runs ...
    jobs.run_one(job)
    assert dict(db.one("SELECT * FROM evals WHERE id=?", (ev["id"],)))["state"] == "running"
    for iid in imgs[:4]:                                                            # ... the teacher edits labels ...
        assert relabel(iid, MOVED) == 2
    drain()                                                                         # ... the second model runs after
    assert len(calls) == 2
    ev = dict(db.one("SELECT * FROM evals WHERE id=?", (ev["id"],)))
    assert ev["state"] == "done" and json.loads(ev["label_versions"]) == frozen
    for name in ("perfect", "empty"):                                               # both scored on the SAME v1 labels
        r = result_of(world, name, ev["id"])
        assert abs(score_of(r["id"])["raw"] - 100.0) < 1e-6, name
    gal, d = gallery_gt(world, "perfect", 1)
    v1_boxes = json.loads(db.scalar("SELECT boxes FROM labels WHERE image_id=? AND version=1", (imgs[0],)))
    assert len(gal[0]["gt"]) == len(v1_boxes)                                       # the screen shows v1, not the edit


def test_I09_final_sample_with_no_gt_is_grey_for_everyone(world, fake_clock):
    final_ids = [r["image_id"] for r in db.all("SELECT image_id FROM challenge_images WHERE split='final'")]
    for iid in final_ids:                                                           # no object in any final image
        db.run("UPDATE labels SET boxes='[]' WHERE image_id=?", (iid,))
    fake_clock.set("2026-12-01T12:00:01Z")
    scheduler.tick()
    scheduler.tick()
    drain()
    fin = dict(db.one("SELECT * FROM evals WHERE kind='final'"))
    ran = [r for r in db.all("SELECT * FROM eval_results WHERE eval_id=?", (fin["id"],)) if r["category"] != "crash"]
    assert ran
    for r in ran:
        if r["state"] == "own_fail":
            continue                                                                # a student's own crash stays RED
        assert r["state"] == "grey" and r["category"] in evals.GREY_CATEGORIES, (r["entrant_id"], r["state"],
                                                                                 r["category"])
        assert score_of(r["id"]) is None                                            # nobody gets a score


def test_I09_live_pool_without_any_box_runs_no_eval_and_says_why(world, fake_clock):
    for (iid,) in [(r["image_id"],) for r in db.all("SELECT image_id FROM challenge_images WHERE split='live'")]:
        db.run("UPDATE labels SET boxes='[]' WHERE image_id=?", (iid,))
    next_slot(fake_clock)
    assert live_evals(world["cid"]) == []                                           # nobody gets a score
    assert db.scalar("SELECT count(*) FROM audit WHERE action='eval.skipped' AND after LIKE '%no_gt%'") == 1


# ------------------------------------------------------------------------------------------------ L-28 / L-29 (restart)
class Crash(BaseException):
    """The hub process dies in the middle of a sandbox run (not an Exception: nothing can handle it)."""


def crash_once(monkeypatch, calls: list):
    """The first sandbox run is cut off by a 'kill'; later runs work. `calls` records [run_label, image refs]."""
    state = {"dead": False}

    def run(engine, snap, images, limits, *, run_label, **kw):
        imgs = list(images)
        calls.append((run_label, [i.ref for i in imgs]))
        if not state["dead"]:
            state["dead"] = True
            raise Crash()
        return fake_run_snapshot(engine, snap, imgs, limits, run_label=run_label, **kw)
    monkeypatch.setattr(driver, "run_snapshot", run)


def kill_mid_run(job_lane=("eval",)):
    job = jobs.lease(job_lane, "worker-that-dies")
    with pytest.raises(Crash):
        jobs.run_one(job)
    return job


def test_L29_restart_mid_eval_resumes_same_images(world, fake_clock, monkeypatch):
    calls: list = []
    crash_once(monkeypatch, calls)
    next_slot(fake_clock)                                                           # 09:15, deadline 09:30
    ev = live_evals(world["cid"])[0]
    images, roster = ev["images"], ev["roster"]
    kill_mid_run()                                                                  # first model: container running ...
    dead = db.one("SELECT * FROM eval_results WHERE state='running'")
    assert dead is not None and db.one("SELECT state FROM jobs WHERE state='running'") is not None
    fake_clock.advance(130)                                                         # restart 2 min later, lease expired
    scheduler.recover_on_start()
    assert db.one("SELECT state FROM jobs WHERE idem_key=?", (f"eval_run:{dead['id']}",))["state"] == "queued"
    drain()
    ev2 = dict(db.one("SELECT * FROM evals WHERE id=?", (ev["id"],)))
    assert ev2["state"] == "done" and ev2["images"] == images and ev2["roster"] == roster      # same eval, same images
    assert db.scalar("SELECT count(*) FROM evals WHERE kind='live'") == 1                      # no second eval
    first = [refs for label, refs in calls if label == f"r{dead['id']}"]
    assert len(first) == 2 and first[0] == first[1] == [str(i) for i in json.loads(images)]    # resumed on the same list
    r = dict(db.one("SELECT * FROM eval_results WHERE id=?", (dead["id"],)))
    assert r["state"] == "ok" and r["attempt"] == 2 and score_of(r["id"])["after"] > 0
    snap = board.build(world["cid"])
    perfect = next(row for row in snap["rows"] if row["entrant_id"] == world["ents"]["perfect"]["eid"])
    assert perfect["evals_counted"] == 1                                            # the resumed run counts


def test_L29_restart_after_the_deadline_is_grey_server_restart(world, fake_clock, monkeypatch):
    calls: list = []
    seen = {"n": 0}

    def run(engine, snap, images, limits, *, run_label, **kw):
        imgs = list(images)
        seen["n"] += 1
        calls.append(run_label)
        if seen["n"] == 3:                                                          # the third model's run is cut off
            raise Crash()
        return fake_run_snapshot(engine, snap, imgs, limits, run_label=run_label, **kw)
    monkeypatch.setattr(driver, "run_snapshot", run)
    next_slot(fake_clock)
    ev = live_evals(world["cid"])[0]
    for _ in range(2):                                                              # two models finished before the crash
        jobs.run_one(jobs.lease(("eval",), "w"))
    kill_mid_run()
    fake_clock.advance(20 * 60)                                                     # down 20 min: past the 09:30 deadline
    scheduler.recover_on_start()
    n_runs = len(calls)
    drain()                                                                         # nothing is resumed any more
    assert len(calls) == n_runs
    ev2 = dict(db.one("SELECT * FROM evals WHERE id=?", (ev["id"],)))
    assert ev2["state"] == "partial" and ev2["images"] == ev["images"]
    states = {r["entrant_id"]: (r["state"], r["category"]) for r in
              db.all("SELECT * FROM eval_results WHERE eval_id=?", (ev["id"],))}
    done = [e for e, (s, c) in states.items() if s in ("ok", "own_fail")]
    restarted = [e for e, (s, c) in states.items() if (s, c) == ("grey", "server_restart")]
    assert len(done) == 2 and len(restarted) == 2                                   # unfinished ones are GREY, none re-run
    assert db.scalar("SELECT count(*) FROM jobs WHERE kind='eval_run' AND state IN ('queued','running')") == 0
    snap = board.build(world["cid"])
    grey_rows = [r for r in snap["rows"] if r["entrant_id"] in restarted]
    assert len(grey_rows) == 2
    assert all(next(iter(r["cards"].values()))["reason"] == "server_restart" for r in grey_rows)
    assert all(r["evals_counted"] == 0 for r in grey_rows)                          # not counted against them
    name = next(n for n, e in world["ents"].items() if e["eid"] == restarted[0])
    login(world, name)
    d = student(world, name).get("/api/challenges/fruit/evals/live/1").json()
    assert (d["result"]["state"], d["result"]["category"]) == ("grey", "server_restart")


def test_L28_server_down_across_the_end_ends_at_end_time_then_the_final_runs(world, fake_clock):
    next_slot(fake_clock)                                                           # a live eval is in flight ...
    live = live_evals(world["cid"])[0]
    jobs.lease(("eval",), "dies")                                                   # ... one model mid-run ...
    fake_clock.set("2026-12-01T15:30:00Z")                                          # ... and the server is off until 15:30
    scheduler.recover_on_start()                                                    # boot
    scheduler.tick()
    ch = challenges.get(world["cid"])
    assert ch["state"] == "ending"
    assert clock.to_ts(ch["ended_at"]) == clock.to_ts("2026-12-01T12:00:00Z")       # ended at end_time, not at boot time
    assert dict(db.one("SELECT * FROM evals WHERE id=?", (live["id"],)))["state"] in ("partial", "not_counted", "done")
    scheduler.tick()
    assert challenges.get(world["cid"])["state"] == "final_running"
    drain()
    scheduler.tick()
    assert challenges.get(world["cid"])["state"] == "final_review"
    fin = dict(db.one("SELECT * FROM evals WHERE kind='final'"))
    assert fin["state"] in ("done", "partial") and len(json.loads(fin["images"])) == 5
    assert len(live_evals(world["cid"])) == 1                                       # no catch-up evals for the downtime
    states = [r["to_state"] for r in db.all("SELECT * FROM challenge_state_log WHERE challenge_id=? ORDER BY id",
                                            (world["cid"],))]
    assert states[-3:] == ["ending", "final_running", "final_review"]


# ------------------------------------------------------------------------------------------------ L-30 (kill -9)
KILL9_CHILD = r"""
import os, signal, sys
from hub import db
db.init(sys.argv[1])
db.run("INSERT INTO jobs(kind, idem_key, payload, state, lane, priority, attempt, max_attempts, worker, lease_until,"
       " created_at) VALUES('eval_run','eval_run:committed','{}','running','eval',30,%s,2,'dead-worker',"
       "'2026-12-01T09:02:00.000000Z','2026-12-01T09:00:00.000000Z')" % sys.argv[2])
c = db.conn()
c.execute("BEGIN IMMEDIATE")                                    # a write that never gets committed
c.execute("INSERT INTO jobs(kind, idem_key, payload, state, lane, created_at) VALUES('eval_run','eval_run:torn','{}',"
          "'queued','eval','2026-12-01T09:00:00.000000Z')")
print("ready", flush=True)
os.kill(os.getpid(), signal.SIGKILL)
"""


def kill9_child(path: Path, attempt: int) -> None:
    p = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, %r); exec(sys.stdin.read())" % str(ROOT),
                        str(path), str(attempt)], input=KILL9_CHILD, capture_output=True, text=True, timeout=60)
    assert p.returncode == -signal.SIGKILL and "ready" in p.stdout, (p.returncode, p.stdout, p.stderr)


def test_L30_power_loss_wal_survives_and_leases_expire(tmp_path, fake_clock):
    path = tmp_path / "kill9.sqlite"
    kill9_child(path, attempt=1)                                                    # the process dies with SIGKILL
    assert Path(str(path) + "-wal").exists() and Path(str(path) + "-wal").stat().st_size > 0   # WAL left behind
    try:
        db.init(path)                                                               # "boot": the WAL is replayed
        assert db.one("SELECT 1 FROM jobs WHERE idem_key='eval_run:committed'") is not None    # committed row survived
        assert db.one("SELECT 1 FROM jobs WHERE idem_key='eval_run:torn'") is None             # half-done write is gone
        assert db.one("PRAGMA integrity_check")[0] == "ok"
        fake_clock.set("2026-12-01T09:01:00Z")                                      # lease (09:02) still valid
        assert jobs.recover_expired() == 0
        assert db.one("SELECT state FROM jobs WHERE idem_key='eval_run:committed'")["state"] == "running"
        fake_clock.set("2026-12-01T09:03:00Z")                                      # lease expired
        assert jobs.recover_expired() == 1
        j = db.one("SELECT * FROM jobs WHERE idem_key='eval_run:committed'")
        assert j["state"] == "queued" and j["worker"] is None                       # back in the queue, attempt 1 < 2
    finally:
        db.close_thread()


def test_L30_job_that_already_used_all_attempts_fails_server_grey_after_kill(tmp_path, fake_clock):
    path = tmp_path / "kill9b.sqlite"
    kill9_child(path, attempt=2)
    try:
        db.init(path)
        fake_clock.set("2026-12-01T09:03:00Z")
        assert jobs.recover_expired() == 1
        assert db.one("SELECT state FROM jobs WHERE idem_key='eval_run:committed'")["state"] == "failed"
    finally:
        db.close_thread()


def test_L30_eval_result_left_running_after_power_loss_is_rerun_after_leases_expire(world, fake_clock, monkeypatch):
    calls: list = []
    crash_once(monkeypatch, calls)
    next_slot(fake_clock)
    kill_mid_run()                                                                  # power cut while a model was running
    drain()                                                                         # too early: the lease still holds
    assert db.scalar("SELECT count(*) FROM eval_results WHERE state='running'") == 1
    fake_clock.advance(jobs.LEASE_S + 1)                                            # "leases expire"
    scheduler.recover_on_start()
    drain()
    ev = live_evals(world["cid"])[0]
    assert ev["state"] == "done"
    assert db.scalar("SELECT count(*) FROM eval_results WHERE eval_id=? AND state IN ('queued','running')",
                     (ev["id"],)) == 0


def test_L30_orphan_containers_with_chub_run_label_are_killed_on_boot(cfg, fake_clock, monkeypatch):
    from starlette.testclient import TestClient
    from hub import app as app_mod
    from hub.sandbox import engine as engine_mod

    class RecordingEngine:
        pruned = 0
        killed: list = []
        orphans = ["chub.run=r17"]

        def __init__(self, *a, **kw):
            pass

        def ping(self):
            return True

        def image_present(self):
            return True

        def prune_leftovers(self):
            RecordingEngine.pruned += 1
            return len(self.orphans)

        def kill_by_label(self, label):
            RecordingEngine.killed.append(label)
            return 1
    monkeypatch.setattr(engine_mod, "Engine", RecordingEngine)
    a = app_mod.create_app(cfg, start_background=True)
    try:
        with TestClient(a, base_url="http://127.0.0.1"):
            deadline = time.monotonic() + 1.5
            while time.monotonic() < deadline and not (RecordingEngine.pruned or RecordingEngine.killed):
                time.sleep(0.05)
            assert RecordingEngine.pruned or RecordingEngine.killed
    finally:
        db.close_thread()


# ------------------------------------------------------------------------------------------------ L-31
def clone_challenge(world, slug: str = "berry") -> int:
    """A second open challenge on the same images, with the same four students and their active models."""
    src = challenges.get(world["cid"])
    cid2 = db.insert(
        "INSERT INTO challenges(slug, title, classes, state, repo_name, verify_repo, settings, start_at, end_at, secret,"
        " created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (slug, slug.title(), src["classes"], "open", f"tv-{slug}", src["verify_repo"], src["settings"], src["start_at"],
         src["end_at"], "second-secret", clock.iso()))
    for r in db.all("SELECT * FROM challenge_images WHERE challenge_id=?", (world["cid"],)):
        db.insert("INSERT INTO challenge_images(challenge_id, image_id, split, added_at) VALUES(?,?,?,?)",
                  (cid2, r["image_id"], r["split"], clock.iso()))
    for name, e in world["ents"].items():
        eid2 = db.insert("INSERT INTO entrants(challenge_id, kind, user_id, joined_at) VALUES(?,?,?,?)",
                         (cid2, "user", e["uid"], clock.iso()))
        old = db.one("SELECT * FROM commits WHERE entrant_id=? AND state='active'", (e["eid"],))
        cmt = db.insert("INSERT INTO commits(challenge_id, entrant_id, sha, state, requested_at, activated_at,"
                        " model_hash, content_hash) VALUES(?,?,?,?,?,?,?,?)",
                        (cid2, eid2, old["sha"], "active", clock.iso(), clock.iso(), old["model_hash"],
                         old["content_hash"]))
        snap = app_state.cfg().path("snapshots", str(cmt))
        snap.mkdir(parents=True)
        (snap / "miner.py").write_text("# fake")
        (snap / "behaviour.json").write_text(
            (app_state.cfg().path("snapshots", str(old["id"])) / "behaviour.json").read_text())
        e.setdefault("eid2", eid2)
    return cid2


def test_L31_several_challenges_open_share_slots_but_never_cores(world, fake_clock, monkeypatch):
    cid2 = clone_challenge(world)
    monkeypatch.setattr(runslots, "_alloc", runslots.CoreAllocator([1, 2, 3, 4]))     # 4 cores / 2 per run = 2 slots
    next_slot(fake_clock)
    e1, e2 = live_evals(world["cid"]), live_evals(cid2)
    assert len(e1) == 1 and len(e2) == 1                                            # busy is per challenge: both start
    lock = threading.Lock()
    active: dict[str, set] = {}
    stats = {"max": 0, "overlap": False}

    def run(engine, snap, images, limits, *, run_label, **kw):
        cores = set(limits.cpuset.split(","))
        with lock:
            for other in active.values():
                if other & cores:
                    stats["overlap"] = True                                         # two runs on one core
            active[run_label] = cores
            stats["max"] = max(stats["max"], len(active))
        time.sleep(0.12)                                                            # long enough for runs to overlap
        with lock:
            del active[run_label]
        return fake_run_snapshot(engine, snap, list(images), limits, run_label=run_label, **kw)
    monkeypatch.setattr(driver, "run_snapshot", run)

    def worker(i):
        while (job := jobs.lease(("eval",), f"w{i}")) is not None:
            jobs.run_one(job)
        db.close_thread()
    threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]       # 4 workers for 2 core slots
    for th in threads:
        th.start()
    for th in threads:
        th.join(30)
    assert stats["max"] == 2 and not stats["overlap"]                               # slots shared, cores never
    for cid in (world["cid"], cid2):
        ev = live_evals(cid)[0]
        assert ev["state"] in ("done", "partial")
        assert db.scalar("SELECT count(*) FROM eval_results WHERE eval_id=? AND state IN ('queued','running')",
                         (ev["id"],)) == 0


def test_L31_priority_final_then_live_then_quick_then_preflight(world, fake_clock, monkeypatch):
    from hub import fetch  # noqa: F401
    cid2 = clone_challenge(world)
    ch1, ch2 = challenges.get(world["cid"]), challenges.get(cid2)
    next_slot(fake_clock)                                                           # live evals of both challenges
    assert len(live_evals(world["cid"])) == 1 and len(live_evals(cid2)) == 1
    # enqueue the rest in the WRONG order on purpose
    monkeypatch.setattr(commits, "client", lambda: object())
    user = dict(db.one("SELECT * FROM users WHERE username='perfect'"))
    commits.preflight(user, ch2, "a" * 40)                                          # preflight (challenge 2)
    evals.create_eval(ch1, "quick", created_by="commit", only_entrant=world["ents"]["perfect"]["eid"])   # quick (1)
    db.run("UPDATE commits SET state='final' WHERE challenge_id=? AND entrant_id=?",
           (cid2, world["ents"]["perfect"]["eid2"]))
    assert evals.create_eval(ch2, "final", created_by="system") is not None         # final (challenge 2)
    order = []
    while (job := jobs.lease(("eval", "quick"), "w")) is not None:
        if job.kind == "preflight":
            order.append("preflight")
        else:
            order.append(db.scalar("SELECT e.kind FROM eval_results r JOIN evals e ON e.id=r.eval_id WHERE r.id=?",
                                   (job.payload["result_id"],)))
    kinds = [k for i, k in enumerate(order) if i == 0 or k != order[i - 1]]
    assert kinds == ["final", "live", "quick", "preflight"], order                  # across both challenges


# ------------------------------------------------------------------------------------------------ D-41
@pytest.fixture
def prelabel_world(world, monkeypatch):
    """A baseline model + 4 images that have no labels yet; the simulated sandbox (hub/demo/sim.py) runs it."""
    from hub.demo import sim
    eid = db.insert("INSERT INTO entrants(challenge_id, kind, baseline_name, joined_at) VALUES(?,?,?,?)",
                    (world["cid"], "baseline", "yolo-base", clock.iso()))
    cmt = db.insert("INSERT INTO commits(challenge_id, entrant_id, sha, state, requested_at, activated_at, model_hash,"
                    " content_hash) VALUES(?,?,?,?,?,?,?,?)",
                    (world["cid"], eid, "b" * 40, "active", clock.iso(), clock.iso(), "m-base", "c-base"))
    snap = app_state.cfg().path("snapshots", str(cmt))
    snap.mkdir(parents=True)
    (snap / "miner.py").write_text("# fake")
    (snap / "classes.json").write_text(json.dumps(CLASSES))
    mode = {"b": {"skill": 0.9, "fp_rate": 0.5}}
    (snap / "behaviour.json").write_text(json.dumps(mode["b"]))
    blobs = app_state.blobs()
    ids = []
    for i in range(4):
        sha = blobs.put_bytes(f"unlabeled{i}".encode())
        ids.append(db.insert("INSERT INTO images(sha, orig_sha, w, h, bytes, source, status, created_at)"
                             " VALUES(?,?,?,?,?,?,?,?)", (sha, sha, 640, 480, 10, "teacher", "inbox", clock.iso())))
    state = {"mode": "ok"}

    def run(engine, snapshot_dir, images, limits, *, run_label, **kw):
        imgs = list(images)
        if state["mode"] == "crash":                                                # crashes on the 3rd image
            outs = [driver.ImageOut(i.ref, {"frame_id": 0, "boxes": []}, 20.0, None) for i in imgs[:2]]
            outs.append(driver.ImageOut(imgs[2].ref, None, None, "crash"))
            return driver.RunResult("own_fail", "crash", "crash at image 3/4", 2, outs, 5.0, 0.1, "", 10)
        if state["mode"] == "server":
            return driver.RunResult("grey", "server", "container could not be started", None, [], None, None, "", None)
        return sim.run_snapshot(engine, snapshot_dir, imgs, limits, run_label=run_label, **kw)
    monkeypatch.setattr(driver, "run_snapshot", run)
    return {"ids": ids, "state": state, "world": world}


def rows_for(ids):
    return db.scalar(f"SELECT count(*) FROM labels WHERE image_id IN ({','.join('?' * len(ids))})", tuple(ids))


def start_prelabel(pw) -> dict:
    t = teacher_login(pw["world"])
    r = t.post("/api/challenges/fruit/prelabel", json={"image_ids": pw["ids"]})
    assert r.status_code == 202, r.text
    jid = r.json()["job_id"]
    drain()
    return t.get(f"/api/jobs/{jid}").json() | {"job_id": jid}


@pytest.mark.parametrize("mode,category", [("crash", "crash"), ("server", "server")])
def test_D41_prelabel_job_that_fails_writes_nothing_and_reports_a_category(prelabel_world, mode, category):
    prelabel_world["state"]["mode"] = mode
    st = start_prelabel(prelabel_world)
    assert st["state"] == "done" and st["result"] == {"ok": False, "category": category}     # the category is shown
    assert rows_for(prelabel_world["ids"]) == 0                                     # not even the 2 images before the crash
    assert {r["status"] for r in db.all("SELECT status FROM images WHERE id IN (%s)" %
                                        ",".join(map(str, prelabel_world["ids"])))} == {"inbox"}


def test_D41_without_a_baseline_model_nothing_is_written_and_the_reason_is_named(world, monkeypatch):
    iid = db.insert("INSERT INTO images(sha, orig_sha, w, h, bytes, source, status, created_at) VALUES(?,?,?,?,?,?,?,?)",
                    ("s" * 64, "s" * 64, 640, 480, 10, "teacher", "inbox", clock.iso()))
    t = teacher_login(world)
    jid = t.post("/api/challenges/fruit/prelabel", json={"image_ids": [iid]}).json()["job_id"]
    drain()
    assert t.get(f"/api/jobs/{jid}").json()["result"] == {"ok": False, "category": "no_baseline"}
    assert rows_for([iid]) == 0


def test_D41_retry_after_a_failed_prelabel_job_runs_again_and_writes(prelabel_world):
    prelabel_world["state"]["mode"] = "crash"
    first = start_prelabel(prelabel_world)
    assert first["result"]["ok"] is False and rows_for(prelabel_world["ids"]) == 0
    prelabel_world["state"]["mode"] = "ok"                                          # the problem is gone: press Retry
    second = start_prelabel(prelabel_world)
    assert second["result"] and second["result"]["ok"] is True
    assert rows_for(prelabel_world["ids"]) == 4                                     # version 0 'model' labels written
    assert {r["author_kind"] for r in db.all("SELECT author_kind FROM labels")} >= {"model"}


def test_D41_success_path_saves_model_version_0_only(prelabel_world):
    st = start_prelabel(prelabel_world)
    assert st["result"]["ok"] is True and st["result"]["saved"] == 4
    rows = db.all("SELECT * FROM labels WHERE image_id IN (%s)" % ",".join(map(str, prelabel_world["ids"])))
    assert {(r["version"], r["author_kind"]) for r in rows} == {(0, "model")}


def _too_slow(monkeypatch, *, echo_ms):
    """The sandbox stopped a model as too slow (R-10) with this echo time (R-31 host-busy check)."""
    import dataclasses

    def run(engine, snap, images, limits, *, run_label, **kw):
        res = fake_run_snapshot(engine, snap, images, limits, run_label=run_label, **kw)
        return dataclasses.replace(res, outcome="own_fail", category="too_slow", message="too slow, stopped",
                                   failed_index=len(res.images) - 1, echo_ms=echo_ms, echo_max_ms=echo_ms)
    monkeypatch.setattr(driver, "run_snapshot", run)


def test_R10_R31_too_slow_on_a_busy_hub_is_grey_not_the_students_fault(world, fake_clock, monkeypatch):
    """Found in the offline rehearsal: good models were stopped as 'too slow' (RED, score 0, streak +1) while the hub
    PC was busy with other work. A busy hub (echo > baseline + 5 ms) makes it GREY 'server busy': not counted."""
    db.set_setting("echo_baseline_ms", 0.5)
    _too_slow(monkeypatch, echo_ms=9.0)
    next_slot(fake_clock)
    drain()
    ev = live_evals(world["cid"])[0]
    r = result_of(world, "perfect", ev["id"])
    assert (r["state"], r["category"]) == ("grey", "server_busy")
    assert (slow_streak(world, "perfect") or {"count": 0})["count"] == 0
    texts = __import__("json").load(open("static/texts/en.json"))
    assert texts["category.server_busy"].startswith("Server busy")


def test_R10_too_slow_on_a_quiet_hub_stays_red(world, fake_clock, monkeypatch):
    db.set_setting("echo_baseline_ms", 0.5)
    _too_slow(monkeypatch, echo_ms=1.0)
    next_slot(fake_clock)
    drain()
    r = result_of(world, "perfect", live_evals(world["cid"])[0]["id"])
    assert (r["state"], r["category"], r["latency_state"]) == ("own_fail", "too_slow", "fail")
