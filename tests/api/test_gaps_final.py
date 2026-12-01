"""Final-eval rule tests: F-03 F-04 F-05 F-08 F-09 F-11 F-12 F-15 F-16 F-17 F-18 F-20 (docs/edge-cases.md section F).

Uses the fake sandbox "world" of test_eval_cycle.py (no Docker) and the fake Gogs fetch of test_rules_more.py.
The world has four models: perfect (always right), empty (outputs nothing), crashy (crashes on image 3),
slowpoke (500 ms, limit 100 ms). The challenge ends at 12:00 UTC; the final pool has 5 images.
"""
from __future__ import annotations

import json

import pytest

from hub import app_state, audit, board, challenges, clock, db, jobs, scheduler
from hub.sandbox import driver
from tests.api.test_eval_cycle import drain, fake_run_snapshot, world  # noqa: F401  (fixture)
from tests.api.test_rules_more import commit, fake_gogs, sha, st  # noqa: F401  (fixture)

TEACHER = ("teacher1", "Correct-Horse-9")
END = "2026-12-01T12:00:00Z"


# ------------------------------------------------------------------------------------------------ helpers
def login(c, username, password="Good-Pass-123"):
    r = c.post("/api/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text


def login_teacher(client):
    login(client, *TEACHER)


def live_rounds(n, fake_clock):
    """n live evals, one slot (15 min) apart, each fully run."""
    for _ in range(n):
        fake_clock.advance(15 * 60)
        scheduler.tick()
        drain()


def go_to_end(fake_clock, at="2026-12-01T12:00:01Z"):
    """Time passes the end: ending -> final_running (final eval created)."""
    fake_clock.set(at)
    scheduler.tick()
    scheduler.tick()


def finish_final(w=None):
    """Run the final eval's jobs and let the scheduler move on (final_running -> final_review)."""
    drain()
    scheduler.tick()


def to_review(fake_clock, at="2026-12-01T12:00:01Z"):
    go_to_end(fake_clock, at)
    finish_final()


def state_of(w):
    return challenges.get(w["cid"])["state"]


def final_eval():
    r = db.one("SELECT * FROM evals WHERE kind='final' AND state<>'superseded' ORDER BY id DESC LIMIT 1")
    return dict(r) if r else None


def final_result(w, name):
    r = db.one("SELECT r.*, s.after AS score, s.pillars AS pil FROM eval_results r LEFT JOIN eval_scores s ON "
               "s.result_id=r.id AND s.current=1 WHERE r.eval_id=? AND r.entrant_id=?",
               (final_eval()["id"], w["ents"][name]["eid"]))
    return dict(r) if r else None


def final_rows(w):
    snap = board.build(w["cid"])
    return {r["entrant_id"]: r for r in snap["final"]["rows"]}, snap["final"]


def eid(w, name):
    return w["ents"][name]["eid"]


def commit_dir(commit_id):
    return app_state.cfg().path("snapshots", str(commit_id))


def set_behaviour(w, name, beh):
    """Change what an entrant's (fake) model does from now on."""
    cid = db.scalar("SELECT id FROM commits WHERE entrant_id=? AND state IN ('active','final') ORDER BY id DESC LIMIT 1",
                    (eid(w, name),))
    (commit_dir(cid) / "behaviour.json").write_text(json.dumps(beh))
    return cid


def patch_settings(client, **settings):
    ch = challenges.by_slug("fruit")
    return client.patch("/api/challenges/fruit", json={"row_version": ch["row_version"], "settings": settings})


def finalize(client):
    return client.post("/api/challenges/fruit/finalize", json={"confirm": "fruit"})


def spy_driver(monkeypatch, fn=None):
    """Replace the sandbox with a recording wrapper; `fn(snap_name, run_label, result)` may change the result."""
    calls = []

    def spy(engine, snapshot_dir, images, limits, *, run_label, n_keypoints=0, on_image=None):
        imgs = list(images)
        res = fake_run_snapshot(engine, snapshot_dir, iter(imgs), limits, run_label=run_label,
                                n_keypoints=n_keypoints, on_image=on_image)
        calls.append({"snap": snapshot_dir.name, "label": run_label, "n": len(imgs)})
        return (fn(snapshot_dir.name, run_label, res) if fn else res)
    monkeypatch.setattr(driver, "run_snapshot", spy)
    return calls


def set_ms(res, ms):
    for im in res.images:
        im.ms = ms
    return res


# ------------------------------------------------------------------------------------------------ F-03
def test_F03_latency_excluded_model_still_runs_the_final_with_its_own_gate(world, fake_clock, client):
    w = world
    live_rounds(3, fake_clock)
    slow = eid(w, "slowpoke")
    assert db.scalar("SELECT settled FROM streaks WHERE entrant_id=?", (slow,)) == 1       # excluded at the end
    set_behaviour(w, "slowpoke", {"mode": "perfect", "ms": 20.0})                           # fast in the final
    to_review(fake_clock)
    assert state_of(w) == "final_review"
    r = final_result(w, "slowpoke")
    assert r is not None and r["state"] == "ok" and r["excluded"] is None and r["category"] is None
    assert r["latency_state"] == "pass"                                                     # judged by its own run
    perfect = final_result(w, "perfect")
    assert r["score"] == pytest.approx(perfect["score"]) and r["score"] > 0
    rows, _ = final_rows(w)
    assert rows[slow]["state"] == "ok" and rows[slow]["rank"] is not None
    assert db.scalar("SELECT settled FROM streaks WHERE entrant_id=?", (slow,)) == 1       # final never changes streaks


def test_F03_excluded_model_that_is_still_slow_is_run_and_fails_the_final_gate(world, fake_clock, client):
    w = world
    live_rounds(3, fake_clock)
    assert db.scalar("SELECT settled FROM streaks WHERE entrant_id=?", (eid(w, "slowpoke"),)) == 1   # excluded in live
    to_review(fake_clock)
    r = final_result(w, "slowpoke")
    assert r is not None and r["excluded"] is None and r["state"] != "grey"                 # it did run in the final
    assert r["latency_state"] == "fail"                                                     # the gate was applied


# ------------------------------------------------------------------------------------------------ F-04
def test_F04_below_min_live_evals_the_final_still_runs_and_ranks_by_final(world, fake_clock, client):
    w = world
    live_rounds(1, fake_clock)                                                              # min_evals is 2
    snap = board.build(w["cid"])
    assert all(r["official"] is None for r in snap["rows"] if r["kind"] != "baseline")
    to_review(fake_clock)
    assert final_eval() is not None and final_eval()["state"] in ("done", "partial")
    rows, fin = final_rows(w)
    assert fin["formula"] == "final"
    assert rows[eid(w, "perfect")]["rank"] == 1 and rows[eid(w, "perfect")]["score"] == pytest.approx(60.0)
    assert rows[eid(w, "empty")]["rank"] is not None                                        # ranked without a window score


def test_F04_F10_below_min_with_blend_nobody_is_eligible(world, fake_clock, client):
    w = world
    live_rounds(1, fake_clock)
    login_teacher(client)
    assert patch_settings(client, final_formula="blend", blend_alpha=0.5).status_code == 200
    to_review(fake_clock)
    rows, fin = final_rows(w)
    assert fin["formula"] == "blend" and final_eval()["state"] in ("done", "partial")      # the final did run
    for name in ("perfect", "empty"):
        assert rows[eid(w, name)]["final"] is not None                                      # has a final score
        assert rows[eid(w, name)]["score"] is None and rows[eid(w, name)]["rank"] is None   # but no blend total


def test_F04_blend_unqualified_entrant_is_shown_below_the_line(world, fake_clock, client):
    w = world
    live_rounds(2, fake_clock)
    # "empty" has only one counted live eval (the other was a server problem) -> below the minimum of 2
    ev1 = db.scalar("SELECT id FROM evals WHERE kind='live' AND number=1")
    db.run("UPDATE eval_results SET state='grey', category='server' WHERE eval_id=? AND entrant_id=?",
           (ev1, eid(w, "empty")))
    login_teacher(client)
    assert patch_settings(client, final_formula="blend", blend_alpha=0.5).status_code == 200
    to_review(fake_clock)
    rows, fin = final_rows(w)
    assert rows[eid(w, "perfect")]["rank"] == 1
    assert rows[eid(w, "empty")]["final"] is not None and rows[eid(w, "empty")]["rank"] is None
    order = [r["entrant_id"] for r in fin["rows"]]
    ranked = [r for r in fin["rows"] if r["rank"] is not None]
    assert order[:len(ranked)] == [r["entrant_id"] for r in ranked]                         # unranked come last


# ------------------------------------------------------------------------------------------------ F-05
def _login_students(w):
    for name in ("perfect", "empty"):
        login(w["ents"][name]["client"], name)


def test_F05_commit_requested_before_the_end_is_waited_for_and_used(fake_gogs, fake_clock, client):
    w = fake_gogs
    fake_clock.set("2026-12-01T11:59:59.900000Z")
    _login_students(w)
    r = commit(w["ents"]["empty"]["client"], sha("a"))                                      # the "empty" model is replaced
    assert r.status_code == 202, r.text
    new_cid = db.scalar("SELECT id FROM commits WHERE sha=? AND entrant_id=?", (sha("a"), eid(w, "empty")))
    old_cid = db.scalar("SELECT id FROM commits WHERE sha<>? AND entrant_id=? ORDER BY id LIMIT 1",
                        (sha("a"), eid(w, "empty")))
    fake_clock.set("2026-12-01T12:00:01Z")
    scheduler.tick()                                                                        # -> ending
    assert state_of(w) == "ending"
    scheduler.tick()                                                                        # waits: fetch still running
    assert state_of(w) == "ending" and db.one("SELECT 1 FROM evals WHERE kind='final'") is None
    fake_clock.set("2026-12-01T12:01:00Z")                                                  # fetch done within 2 min
    drain()
    scheduler.tick()
    assert state_of(w) == "final_running"
    assert db.scalar("SELECT state FROM commits WHERE id=?", (new_cid,)) == "final"
    assert db.scalar("SELECT state FROM commits WHERE id=?", (old_cid,)) == "superseded"
    finish_final()
    r = final_result(w, "empty")
    assert r["commit_id"] == new_cid and r["score"] == pytest.approx(60.0)                  # the new (perfect) model


def test_F05_fetch_slower_than_two_minutes_the_previous_model_stays(fake_gogs, fake_clock, client):
    w = fake_gogs
    fake_clock.set("2026-12-01T11:59:59.900000Z")
    _login_students(w)
    assert commit(w["ents"]["empty"]["client"], sha("a")).status_code == 202
    new_cid = db.scalar("SELECT id FROM commits WHERE sha=? AND entrant_id=?", (sha("a"), eid(w, "empty")))
    old_cid = db.scalar("SELECT id FROM commits WHERE sha<>? AND entrant_id=? ORDER BY id LIMIT 1",
                        (sha("a"), eid(w, "empty")))
    fake_clock.set("2026-12-01T12:00:01Z")
    scheduler.tick()
    fake_clock.set("2026-12-01T12:01:59Z")                                                  # still inside the 2 minutes
    scheduler.tick()
    assert state_of(w) == "ending"
    fake_clock.set("2026-12-01T12:02:01Z")                                                  # grace over, fetch never finished
    scheduler.tick()
    assert state_of(w) == "final_running"
    assert db.scalar("SELECT state FROM commits WHERE id=?", (new_cid,)) == "withdrawn"
    assert db.scalar("SELECT state FROM commits WHERE id=?", (old_cid,)) == "final"        # previous model stays
    drain()                                                                                 # the late fetch job must not revive it
    scheduler.tick()
    assert db.scalar("SELECT state FROM commits WHERE id=?", (new_cid,)) == "withdrawn"
    assert state_of(w) == "final_review"
    r = final_result(w, "empty")
    assert r["commit_id"] == old_cid and r["score"] == pytest.approx(0.0)                   # empty model: score 0


def test_F05_request_after_the_end_is_refused_even_before_the_scheduler_ticks(fake_gogs, fake_clock, client):
    w = fake_gogs
    fake_clock.set("2026-12-01T12:00:00.100000Z")                                           # 0.1 s after the end
    _login_students(w)
    r = commit(w["ents"]["empty"]["client"], sha("a"))
    assert r.status_code == 409 and r.json()["error"] == "challenge_ended"
    assert db.scalar("SELECT count(*) FROM commits WHERE sha=?", (sha("a"),)) == 0


# ------------------------------------------------------------------------------------------------ F-08
def _server_fault_driver(monkeypatch, w):
    """The sandbox reports a server error for the "empty" entrant's model while the final runs."""
    faulty = {"snap": None, "on": False}
    calls = []

    def fn(snap_name, label, res):
        if faulty["on"] and snap_name == faulty["snap"]:
            calls.append(label)
            return driver.RunResult(outcome="grey", category="server", message="engine down", failed_index=None,
                                    images=[], init_ms=None, echo_ms=None, log_tail="", peak_mem_mb=None)
        return res
    spy_driver(monkeypatch, fn)
    faulty["snap"] = str(db.scalar("SELECT id FROM commits WHERE entrant_id=? AND state='active'", (eid(w, "empty"),)))
    return faulty, calls


def test_F08_server_fault_in_the_final_is_retried_twice_then_left_grey(world, fake_clock, client, monkeypatch):
    w = world
    faulty, calls = _server_fault_driver(monkeypatch, w)
    live_rounds(1, fake_clock)
    faulty["on"] = True
    go_to_end(fake_clock)
    for _ in range(12):                                                                     # the scheduler keeps retrying
        drain()
        scheduler.tick()
        if state_of(w) == "final_review":
            break
    assert state_of(w) == "final_review"
    r = final_result(w, "empty")
    assert r["state"] == "grey" and r["category"] == "server"                               # not the student's fault: no score
    assert r["score"] is None
    rid = r["id"]
    runs = db.scalar("SELECT count(*) FROM jobs WHERE kind='eval_run' AND (idem_key=? OR idem_key LIKE ?)",
                     (f"eval_run:{rid}", f"eval_run:{rid}:%"))
    assert runs == 3                                                                        # first run + 2 automatic retries
    assert final_result(w, "perfect")["state"] == "ok"                                      # the others are not affected
    rows, _ = final_rows(w)
    assert rows[eid(w, "empty")]["state"] == "grey" and rows[eid(w, "empty")]["rank"] is None


def test_F08_finalize_is_blocked_until_the_teacher_excludes(world, fake_clock, client, monkeypatch):
    w = world
    faulty, _ = _server_fault_driver(monkeypatch, w)
    live_rounds(1, fake_clock)
    faulty["on"] = True
    go_to_end(fake_clock)
    for _ in range(12):
        drain()
        scheduler.tick()
        if state_of(w) == "final_review":
            break
    login_teacher(client)
    r = finalize(client)
    assert r.status_code == 409 and r.json()["error"] == "final_server_fault" and r.json()["n"] == 1
    assert state_of(w) == "final_review"                                                    # blocked
    # the teacher excludes the entrant -> finalize is allowed again
    assert client.post(f"/api/entrants/{eid(w, 'empty')}/status",
                       json={"status": "banned", "reason": "server fault in the final"}).status_code == 200
    assert finalize(client).status_code == 200 and state_of(w) == "finalized"


def _faulty_review(w, fake_clock, monkeypatch):
    faulty, calls = _server_fault_driver(monkeypatch, w)
    live_rounds(1, fake_clock)
    faulty["on"] = True
    go_to_end(fake_clock)
    for _ in range(12):
        drain()
        scheduler.tick()
        if state_of(w) == "final_review":
            break
    assert state_of(w) == "final_review"
    return faulty


def test_F08_teacher_reruns_the_server_fault_on_the_same_final_eval(world, fake_clock, client, monkeypatch):
    w = world
    faulty = _faulty_review(w, fake_clock, monkeypatch)
    login_teacher(client)
    fin = final_eval()
    faulty["on"] = False                                                                    # the engine is back
    r = client.post("/api/challenges/fruit/final/rerun", json={})
    assert r.status_code == 202 and r.json()["requeued"] == 1
    assert finalize(client).json()["error"] == "final_pending"                              # it is running again
    drain()
    after = final_eval()
    assert after["id"] == fin["id"] and after["images"] == fin["images"]                    # same frozen eval
    assert after["state"] in ("done", "partial")
    assert final_result(w, "empty")["state"] == "ok" and final_result(w, "empty")["score"] == pytest.approx(0.0)
    assert db.one("SELECT 1 FROM audit WHERE action='final.rerun'") is not None
    assert client.post("/api/challenges/fruit/final/rerun", json={}).json()["error"] == "nothing_to_rerun"
    assert finalize(client).status_code == 200


def test_F08_rerun_and_exclude_are_teacher_only_and_final_review_only(world, fake_clock, client, monkeypatch):
    w = world
    s = w["ents"]["perfect"]["client"]
    login(s, "perfect")
    assert s.post("/api/challenges/fruit/final/rerun", json={}).status_code == 403
    assert s.post("/api/challenges/fruit/final/exclude", json={"entrant_id": 1, "reason": "x"}).status_code == 403
    login_teacher(client)
    assert client.post("/api/challenges/fruit/final/rerun", json={}).json()["error"] == "only_in_final_review"
    assert client.post("/api/challenges/fruit/final/exclude",
                       json={"entrant_id": 1, "reason": "x"}).json()["error"] == "only_in_final_review"


def test_F08_teacher_excludes_the_entrant_from_the_final(world, fake_clock, client, monkeypatch):
    w = world
    _faulty_review(w, fake_clock, monkeypatch)
    login_teacher(client)
    empty = eid(w, "empty")
    assert client.post("/api/challenges/fruit/final/exclude", json={"entrant_id": empty}).status_code == 400
    assert client.post("/api/challenges/fruit/final/exclude",
                       json={"entrant_id": empty, "reason": "  "}).status_code == 400   # reason is required
    assert client.post("/api/challenges/fruit/final/exclude",
                       json={"entrant_id": 9999, "reason": "x"}).status_code == 404
    assert finalize(client).json()["error"] == "final_server_fault"
    r = client.post("/api/challenges/fruit/final/exclude", json={"entrant_id": empty, "reason": "engine kept failing"})
    assert r.status_code == 200
    assert final_result(w, "empty")["excluded"] == "engine kept failing"
    row = db.one("SELECT * FROM audit WHERE action='final.exclude'")
    assert row is not None and row["reason"] == "engine kept failing"
    rows, _ = final_rows(w)
    assert rows[empty]["rank"] is None and rows[empty]["excluded"] == "engine kept failing"
    assert rows[eid(w, "perfect")]["rank"] == 1
    assert finalize(client).status_code == 200                                              # no longer blocked


# ------------------------------------------------------------------------------------------------ F-09
def _only(name_snap, fn):
    return lambda snap, label, res: fn(res, label) if snap == name_snap else res


def test_F09_borderline_latency_in_the_final_is_re_timed(world, fake_clock, client, monkeypatch):
    w = world
    slow_cmt = str(db.scalar("SELECT id FROM commits WHERE entrant_id=? AND state='active'", (eid(w, "slowpoke"),)))
    # first timing 105 ms (limit 100: borderline), the re-time run 80 ms
    calls = spy_driver(monkeypatch, _only(slow_cmt, lambda res, label: set_ms(res, 80.0 if label.endswith("t") else 105.0)))
    live_rounds(1, fake_clock)
    calls.clear()
    to_review(fake_clock)
    slow_calls = [c["label"] for c in calls if c["snap"] == slow_cmt]
    assert len(slow_calls) == 2 and slow_calls[1] == slow_calls[0] + "t"                    # run + re-time run
    r = final_result(w, "slowpoke")
    assert r["state"] == "ok" and r["latency_state"] == "retimed" and r["p95_ms"] == pytest.approx(80.0)
    assert r["score"] == pytest.approx(60.0)                                                # passed the gate: scored
    others = [c for c in calls if c["snap"] != slow_cmt and c["label"].endswith("t")]
    assert others == []                                                                     # fast models are not re-timed


def test_F09_too_slow_in_the_final_scores_zero_with_category_too_slow(world, fake_clock, client, monkeypatch):
    w = world
    slow_cmt = str(db.scalar("SELECT id FROM commits WHERE entrant_id=? AND state='active'", (eid(w, "slowpoke"),)))

    def too_slow(res, label):                                                               # what the real driver returns
        return driver.RunResult(outcome="own_fail", category="too_slow", message="too slow, stopped", failed_index=3,
                                images=res.images[:3], init_ms=5.0, echo_ms=0.1, log_tail="", peak_mem_mb=10)
    spy_driver(monkeypatch, _only(slow_cmt, too_slow))
    live_rounds(1, fake_clock)
    to_review(fake_clock)
    r = final_result(w, "slowpoke")
    assert r["state"] == "own_fail" and r["category"] == "too_slow" and r["score"] == 0.0
    rows, _ = final_rows(w)
    assert rows[eid(w, "slowpoke")]["final"] == 0.0 and rows[eid(w, "slowpoke")]["category"] == "too_slow"
    s = w["ents"]["slowpoke"]["client"]
    login(s, "slowpoke")
    mine = s.get("/api/challenges/fruit/evals/mine").json()["evals"]
    fin = next(x for x in mine if x["kind"] == "final")
    assert fin["category"] == "too_slow" and "after" not in fin                             # category only, no score yet


def test_F09_latency_fail_after_retime_scores_zero(world, fake_clock, client, monkeypatch):
    w = world
    slow_cmt = str(db.scalar("SELECT id FROM commits WHERE entrant_id=? AND state='active'", (eid(w, "slowpoke"),)))
    spy_driver(monkeypatch, _only(slow_cmt, lambda res, label: set_ms(res, 150.0)))        # 1.5 x limit, both timings
    live_rounds(1, fake_clock)
    to_review(fake_clock)
    r = final_result(w, "slowpoke")
    assert r["latency_state"] == "fail"                                                     # the gate did fail ...
    assert r["score"] == 0.0 and r["category"] == "too_slow"                                # ... so it scores 0, "too slow"


# ------------------------------------------------------------------------------------------------ F-11
def _crash_mid_final(w, fake_clock):
    """Final eval created, one model finished, one was mid-run (leased, result 'running') when the hub died."""
    live_rounds(1, fake_clock)
    go_to_end(fake_clock)
    assert state_of(w) == "final_running"
    fin = final_eval()
    done_job = jobs.lease(("eval",), "w1")
    jobs.run_one(done_job)
    dead = jobs.lease(("eval",), "w1")
    rid = dead.payload["result_id"]
    db.run("UPDATE eval_results SET state='running', started_at=?, attempt=attempt+1 WHERE id=?", (clock.iso(), rid))
    db.run("UPDATE evals SET state='running' WHERE id=?", (fin["id"],))
    return fin, rid


def test_F11_restart_during_the_final_resumes_on_the_same_images_and_is_safe_to_repeat(world, fake_clock, client):
    w = world
    fin, rid = _crash_mid_final(w, fake_clock)
    before = {k: fin[k] for k in ("id", "images", "label_versions", "seed", "roster")}
    n_results = db.scalar("SELECT count(*) FROM eval_results WHERE eval_id=?", (fin["id"],))
    fake_clock.advance(300)                                                                 # past the job lease, before the deadline
    scheduler.recover_on_start()
    scheduler.recover_on_start()                                                            # a second restart changes nothing
    drain()
    scheduler.tick()
    assert state_of(w) == "final_review"
    after = final_eval()
    assert {k: after[k] for k in before} == before                                          # same eval, same images, same labels
    assert db.scalar("SELECT count(*) FROM evals WHERE kind='final'") == 1
    assert db.scalar("SELECT count(*) FROM eval_results WHERE eval_id=?", (fin["id"],)) == n_results
    states = {r["state"] for r in db.all("SELECT state FROM eval_results WHERE eval_id=?", (fin["id"],))}
    assert states <= {"ok", "own_fail"}                                                     # nobody was marked as a server problem
    assert final_result(w, "perfect")["score"] == pytest.approx(60.0)
    for r in db.all("SELECT id FROM eval_results WHERE eval_id=?", (fin["id"],)):
        assert db.scalar("SELECT count(*) FROM eval_scores WHERE result_id=? AND current=1", (r["id"],)) <= 1
    # repeat again after everything is done: nothing moves
    snapshot = [dict(r) for r in db.all("SELECT * FROM eval_results WHERE eval_id=? ORDER BY id", (fin["id"],))]
    scheduler.recover_on_start()
    drain()
    scheduler.tick()
    assert [dict(r) for r in db.all("SELECT * FROM eval_results WHERE eval_id=? ORDER BY id", (fin["id"],))] == snapshot
    assert state_of(w) == "final_review" and db.scalar("SELECT count(*) FROM evals WHERE kind='final'") == 1


def test_F11_restart_after_the_final_deadline_re_runs_the_same_images(world, fake_clock, client):
    w = world
    fin, rid = _crash_mid_final(w, fake_clock)
    images = fin["images"]
    fake_clock.advance(4 * 3600)                                                            # hub was down past the 3 h deadline
    scheduler.recover_on_start()
    r = db.one("SELECT state, category FROM eval_results WHERE id=?", (rid,))
    assert r["state"] == "grey" and r["category"] == "server_restart"
    for _ in range(6):                                                                      # F-08 retries pick it up again
        scheduler.tick()
        drain()
        if state_of(w) == "final_review":
            break
    assert state_of(w) == "final_review"
    after = final_eval()
    assert after["id"] == fin["id"] and after["images"] == images                           # the same images
    assert db.scalar("SELECT state FROM eval_results WHERE id=?", (rid,)) in ("ok", "own_fail")
    assert db.scalar("SELECT count(*) FROM eval_results WHERE eval_id=? AND state='grey'", (fin["id"],)) == 0


# ------------------------------------------------------------------------------------------------ F-12
def _final_image(w):
    return db.scalar("SELECT image_id FROM challenge_images WHERE challenge_id=? AND split='final' ORDER BY image_id LIMIT 1",
                     (w["cid"],))


def _label_body(base_version, k="banana", **extra):
    return {"boxes": [{"k": k, "x1": 0.1, "y1": 0.1, "x2": 0.5, "y2": 0.5}], "base_version": base_version,
            "challenge_id": 1, **extra}


def test_F12_final_labels_are_locked_after_the_end_and_unfreezing_is_audited(world, fake_clock, client):
    w = world
    login_teacher(client)
    iid = _final_image(w)
    to_review(fake_clock)
    login_teacher(client)
    head = db.scalar("SELECT max(version) FROM labels WHERE image_id=?", (iid,))
    r = client.post(f"/api/gt/images/{iid}/labels", json=_label_body(head))
    assert r.status_code == 409 and r.json()["error"] == "final_locked"                     # locked
    assert db.scalar("SELECT max(version) FROM labels WHERE image_id=?", (iid,)) == head
    r = client.post(f"/api/gt/images/{iid}/labels", json=_label_body(head, unfreeze_reason="wrong class on the box"))
    assert r.status_code == 201, r.text                                                     # only with a reason ...
    row = db.one("SELECT * FROM audit WHERE action='gt.unfreeze' AND object_id=?", (str(iid),))
    assert row is not None and "wrong class" in (row["reason"] or "")                       # ... and it is audited
    r = client.post(f"/api/gt/images/{iid}/status", json={"action": "retire", "reason": "x"})
    assert r.status_code == 409 and r.json()["error"] == "final_locked"                     # cannot leave the pool either


def test_F12_labels_of_the_final_pool_can_still_be_edited_before_the_end(world, fake_clock, client):
    w = world
    login_teacher(client)
    iid = _final_image(w)
    head = db.scalar("SELECT max(version) FROM labels WHERE image_id=?", (iid,))
    assert client.post(f"/api/gt/images/{iid}/labels", json=_label_body(head)).status_code == 201


def test_F12_rescore_final_before_finalize_is_allowed_and_audited(world, fake_clock, client):
    w = world
    live_rounds(1, fake_clock)
    to_review(fake_clock)
    login_teacher(client)
    r = client.post("/api/challenges/fruit/rescore", json={"reason": "fixed a final label"})
    assert r.status_code == 202
    row = db.one("SELECT * FROM audit WHERE action='eval.rescore' ORDER BY id DESC LIMIT 1")
    assert row is not None and row["reason"] == "fixed a final label" and row["actor_id"] is not None
    drain()
    assert final_result(w, "perfect")["score"] == pytest.approx(60.0)                       # re-scored, same answer


def test_F12_rescore_final_after_finalize_is_refused(world, fake_clock, client):
    w = world
    live_rounds(1, fake_clock)
    to_review(fake_clock)
    login_teacher(client)
    assert finalize(client).status_code == 200
    n_jobs = db.scalar("SELECT count(*) FROM jobs WHERE kind='rescore_challenge'")
    r = client.post("/api/challenges/fruit/rescore", json={"reason": "too late"})
    assert r.status_code == 409 and r.json()["error"] == "challenge_closed"
    assert db.scalar("SELECT count(*) FROM jobs WHERE kind='rescore_challenge'") == n_jobs


def test_F12_rescore_final_uses_the_corrected_label(world, fake_clock, client):
    w = world
    live_rounds(1, fake_clock)
    to_review(fake_clock)
    login_teacher(client)
    before = final_result(w, "perfect")["score"]
    fin_images = json.loads(final_eval()["images"])
    iid = fin_images[0]
    head = db.scalar("SELECT max(version) FROM labels WHERE image_id=?", (iid,))
    cur = json.loads(db.scalar("SELECT boxes FROM labels WHERE image_id=? AND version=?", (iid, head)))
    wrong = "banana" if cur[0]["k"] == "apple" else "apple"                                 # the GT class was wrong
    r = client.post(f"/api/gt/images/{iid}/labels", json=_label_body(head, k=wrong, unfreeze_reason="wrong class"))
    assert r.status_code == 201, r.text
    r = client.post(f"/api/gt/images/{iid}/review", json={"version": head + 1, "unfreeze_reason": "wrong class"})
    assert r.status_code == 200, r.text
    assert client.post("/api/challenges/fruit/rescore", json={"reason": "label fixed"}).status_code == 202
    drain()
    assert final_result(w, "perfect")["score"] < before                                     # perfect model is now wrong on 1 image


def test_F12_save_and_review_in_one_step_with_unfreeze_reason(world, fake_clock, client):
    w = world
    to_review(fake_clock)
    login_teacher(client)
    iid = _final_image(w)
    head = db.scalar("SELECT max(version) FROM labels WHERE image_id=?", (iid,))
    r = client.post(f"/api/gt/images/{iid}/labels", json=_label_body(head, unfreeze_reason="wrong class", review=True))
    assert r.status_code == 201, r.text


# ------------------------------------------------------------------------------------------------ F-15
def test_F15_unfinalize_withdraws_the_ranking_and_images_stay_revealed(world, fake_clock, client):
    w = world
    live_rounds(1, fake_clock)
    to_review(fake_clock)
    login_teacher(client)
    perfect = w["ents"]["perfect"]["client"]
    login(perfect, "perfect")
    ids = json.loads(final_eval()["images"])
    assert all(db.scalar("SELECT revealed_at FROM images WHERE id=?", (i,)) is None for i in ids)
    assert finalize(client).status_code == 200
    assert all(db.scalar("SELECT revealed_at FROM images WHERE id=?", (i,)) for i in ids)
    fin = perfect.get("/api/challenges/fruit/board").json()["final"]
    assert fin["rows"][0]["rank"] == 1                                                      # students see the ranking
    revealed = {i: db.scalar("SELECT revealed_at FROM images WHERE id=?", (i,)) for i in ids}
    # un-finalize = re-open (typed confirmation): finalized -> final_review -> open, final superseded
    r = client.post("/api/challenges/fruit/reopen", json={"end_at": "2026-12-01T20:00:00Z", "reason": "grading error",
                                                          "confirm": "fruit"})
    assert r.status_code == 200 and state_of(w) == "open"
    assert db.scalar("SELECT finalized_at FROM challenges WHERE slug='fruit'") is None
    b = perfect.get("/api/challenges/fruit/board").json()
    assert not (b.get("final") or {}).get("rows")                                           # ranking withdrawn for students
    fake_clock.advance(31)                                                                  # (board cache is 30 s, see next test)
    assert not (client.get("/api/challenges/fruit/board").json().get("final") or {}).get("rows")   # ... and the teacher
    assert perfect.get("/api/challenges/fruit/evals/mine").json()["evals"] is not None
    assert not any(x["kind"] == "final" for x in perfect.get("/api/challenges/fruit/evals/mine").json()["evals"])
    assert {i: db.scalar("SELECT revealed_at FROM images WHERE id=?", (i,)) for i in ids} == revealed   # still revealed
    assert [x["to_state"] for x in db.all("SELECT to_state FROM challenge_state_log WHERE challenge_id=? ORDER BY id DESC "
                                           "LIMIT 2", (w["cid"],))] == ["open", "final_review"]


def test_F15_withdrawn_ranking_disappears_at_once(world, fake_clock, client):
    w = world
    live_rounds(1, fake_clock)
    to_review(fake_clock)
    login_teacher(client)
    assert finalize(client).status_code == 200
    assert client.get("/api/challenges/fruit/board").json()["final"]["rows"]
    r = client.post("/api/challenges/fruit/reopen", json={"end_at": "2026-12-01T20:00:00Z", "reason": "grading error",
                                                          "confirm": "fruit"})
    assert r.status_code == 200
    assert not (client.get("/api/challenges/fruit/board").json().get("final") or {}).get("rows")


def test_F15_refused_reopen_leaves_a_finalized_challenge_finalized(world, fake_clock, client):
    w = world
    live_rounds(1, fake_clock)
    to_review(fake_clock)
    login_teacher(client)
    assert finalize(client).status_code == 200
    r = client.post("/api/challenges/fruit/reopen", json={"end_at": "2026-12-01T12:05:00Z", "reason": "oops",
                                                          "confirm": "fruit"})
    assert r.status_code == 400 and r.json()["error"] == "end_too_soon"
    assert state_of(w) == "finalized"                                                       # validated before moving
    assert db.scalar("SELECT finalized_at FROM challenges WHERE slug='fruit'") is not None
    assert final_eval() is not None and final_eval()["state"] != "superseded"
    assert client.get("/api/challenges/fruit/board").json()["final"]["rows"]


def test_F15_unfinalize_to_final_review_hides_the_ranking_from_students_only(world, fake_clock, client):
    w = world
    live_rounds(1, fake_clock)
    to_review(fake_clock)
    login_teacher(client)
    perfect = w["ents"]["perfect"]["client"]
    login(perfect, "perfect")
    assert finalize(client).status_code == 200
    ids = json.loads(final_eval()["images"])
    challenges.transition(w["cid"], "final_review", actor=None, reason="un-finalize")      # Appendix B: finalized -> final_review
    assert perfect.get("/api/challenges/fruit/board").json()["final"] == {"hidden": True}  # students: withdrawn, no scores
    fin = perfect.get("/api/challenges/fruit/evals/final/1").json()
    assert fin["hidden"] is True and "after" not in fin["result"] and "gallery" not in fin
    assert client.get("/api/challenges/fruit/board").json()["final"]["rows"][0]["rank"] == 1   # teacher keeps working
    assert all(db.scalar("SELECT revealed_at FROM images WHERE id=?", (i,)) for i in ids)       # still revealed
    assert finalize(client).status_code == 200                                              # and it can be finalized again


# ------------------------------------------------------------------------------------------------ F-16
def test_F16_equal_final_scores_broken_by_window(world, fake_clock, client):
    """slowpoke and perfect get the same final score; slowpoke had the better window, so it ranks first (no shared
    rank). empty and crashy are equal in both: they share a rank."""
    w = world
    set_behaviour(w, "perfect", {"mode": "empty"})                                          # window 0 ...
    set_behaviour(w, "slowpoke", {"mode": "perfect", "ms": 20.0})                           # window ~60
    live_rounds(2, fake_clock)
    set_behaviour(w, "perfect", {"mode": "perfect"})                                        # ... but identical in the final
    to_review(fake_clock)
    login_teacher(client)
    b = client.get("/api/challenges/fruit/board").json()
    rows = {r["entrant_id"]: r for r in b["final"]["rows"]}
    p, s = rows[eid(w, "perfect")], rows[eid(w, "slowpoke")]
    assert p["final"] == pytest.approx(s["final"]) and p["final"] == pytest.approx(60.0)
    win = {r["entrant_id"]: r["official"] for r in b["rows"]}
    assert win[eid(w, "slowpoke")] > win[eid(w, "perfect")]
    assert (s["rank"], p["rank"]) == (1, 2)                                                 # the window breaks the tie
    e, c = rows[eid(w, "empty")], rows[eid(w, "crashy")]
    assert e["final"] == 0.0 and c["final"] == 0.0
    assert e["rank"] == c["rank"] == 3                                                      # equal in both -> shared rank
    order = [r["entrant_id"] for r in b["final"]["rows"]]
    assert order.index(eid(w, "slowpoke")) < order.index(eid(w, "perfect")) < order.index(eid(w, "empty"))


def test_F16_students_see_the_same_ranks_after_finalize(world, fake_clock, client):
    w = world
    set_behaviour(w, "perfect", {"mode": "empty"})
    set_behaviour(w, "slowpoke", {"mode": "perfect", "ms": 20.0})
    live_rounds(2, fake_clock)
    set_behaviour(w, "perfect", {"mode": "perfect"})
    to_review(fake_clock)
    login_teacher(client)
    s = w["ents"]["empty"]["client"]
    login(s, "empty")
    assert s.get("/api/challenges/fruit/board").json()["final"] == {"hidden": True}         # nothing before finalize
    assert finalize(client).status_code == 200
    rows = {r["entrant_id"]: r["rank"] for r in s.get("/api/challenges/fruit/board").json()["final"]["rows"]}
    assert rows[eid(w, "slowpoke")] == 1 and rows[eid(w, "perfect")] == 2
    assert rows[eid(w, "empty")] == rows[eid(w, "crashy")] == 3


# ------------------------------------------------------------------------------------------------ F-17
def _make_copy(w):
    """slowpoke becomes a copy of perfect: same model hash, same behaviour; the challenge is public (tie-break on)."""
    db.run("UPDATE challenges SET visibility='public' WHERE id=?", (w["cid"],))
    db.run("UPDATE commits SET model_hash='m-perfect' WHERE entrant_id=?", (eid(w, "slowpoke"),))
    set_behaviour(w, "slowpoke", {"mode": "perfect", "ms": 20.0})


def test_F17_copy_is_placed_below_its_original_in_the_final(world, fake_clock, client):
    w = world
    _make_copy(w)
    live_rounds(2, fake_clock)
    snap = board.build(w["cid"])
    live = {r["entrant_id"]: r for r in snap["rows"]}
    assert {"kind": "same_as", "entrant_id": eid(w, "perfect")} in [
        {k: c[k] for k in ("kind", "entrant_id")} for c in live[eid(w, "slowpoke")]["chips"] if c["kind"] == "same_as"]
    to_review(fake_clock)
    rows, fin = final_rows(w)
    orig, copy = rows[eid(w, "perfect")], rows[eid(w, "slowpoke")]
    assert orig["final"] == pytest.approx(copy["final"])                                    # same model, same final score
    assert orig["rank"] == 1 and copy["rank"] is not None and copy["rank"] > orig["rank"]   # the copy never shares the rank
    order = [r["entrant_id"] for r in fin["rows"]]
    assert order.index(eid(w, "slowpoke")) == order.index(eid(w, "perfect")) + 1            # right below the original


def test_F17_copy_is_excluded_from_the_final_when_the_setting_says_so(world, fake_clock, client):
    w = world
    _make_copy(w)
    login_teacher(client)
    assert patch_settings(client, copy_placement="exclude").status_code == 200
    live_rounds(2, fake_clock)
    to_review(fake_clock)
    rows, _ = final_rows(w)
    assert rows[eid(w, "perfect")]["rank"] == 1 and rows[eid(w, "slowpoke")]["rank"] is None


# ------------------------------------------------------------------------------------------------ F-18
def _theta_world(w, fake_clock, client, monkeypatch):
    calls = spy_driver(monkeypatch)
    live_rounds(1, fake_clock)
    to_review(fake_clock)
    login_teacher(client)
    return calls


def test_F18_scoring_setting_after_the_end_rescores_from_stored_predictions(world, fake_clock, client, monkeypatch):
    w = world
    calls = _theta_world(w, fake_clock, client, monkeypatch)
    n_calls, n_evals = len(calls), db.scalar("SELECT count(*) FROM evals")
    rid = final_result(w, "perfect")["id"]
    assert final_result(w, "perfect")["score"] == pytest.approx(60.0)
    r = patch_settings(client, theta=50.0)                                                  # a scoring setting (after-theta)
    assert r.status_code == 200, r.text
    assert db.scalar("SELECT count(*) FROM jobs WHERE kind='rescore_challenge' AND state='queued'") == 1
    drain()
    assert len(calls) == n_calls                                                            # no sandbox run
    assert db.scalar("SELECT count(*) FROM evals") == n_evals
    assert final_result(w, "perfect")["score"] == pytest.approx(50.0)                       # raw 100 - theta 50
    assert db.scalar("SELECT count(*) FROM eval_scores WHERE result_id=? AND current=0", (rid,)) == 1   # old row kept
    rows, _ = final_rows(w)
    assert rows[eid(w, "perfect")]["final"] == pytest.approx(50.0)
    assert state_of(w) == "final_review"                                                    # nothing re-opened


def test_F18_runtime_setting_after_the_end_re_runs_nothing(world, fake_clock, client, monkeypatch):
    w = world
    calls = _theta_world(w, fake_clock, client, monkeypatch)
    n_calls, n_evals = len(calls), db.scalar("SELECT count(*) FROM evals")
    scores = [dict(r) for r in db.all("SELECT * FROM eval_scores ORDER BY id")]
    slow_lat = final_result(w, "slowpoke")["latency_state"]
    assert slow_lat == "fail"
    r = patch_settings(client, latency_ms=2000.0, interval_min=30, cores=1)                 # runtime settings only
    assert r.status_code == 200, r.text
    assert db.scalar("SELECT count(*) FROM jobs WHERE kind='rescore_challenge'") == 0
    drain()
    scheduler.tick()
    assert len(calls) == n_calls and db.scalar("SELECT count(*) FROM evals") == n_evals     # no run, no new eval
    assert [dict(r) for r in db.all("SELECT * FROM eval_scores ORDER BY id")] == scores     # no score changed
    assert final_result(w, "slowpoke")["latency_state"] == slow_lat                         # the old verdict stands
    assert state_of(w) == "final_review"


# ------------------------------------------------------------------------------------------------ F-20
def _add_class_missing_from_final(w):
    """A third class "cherry" that appears in the live pool but never in the final pool."""
    cls = [{"key": k, "name": k} for k in ("apple", "banana", "cherry")]
    db.run("UPDATE challenges SET classes=? WHERE id=?", (json.dumps(cls), w["cid"]))
    live_img = db.scalar("SELECT image_id FROM challenge_images WHERE challenge_id=? AND split='live' ORDER BY image_id "
                         "LIMIT 1", (w["cid"],))
    db.run("UPDATE labels SET boxes=? WHERE image_id=?", (json.dumps([{"k": "cherry", "x1": 0.15625, "y1": 0.2083,
                                                                       "x2": 0.34375, "y2": 0.5417}]), live_img))


def test_F20_class_missing_from_final_pool_warns_at_open_but_does_not_block(world, fake_clock, client):
    w = world
    login_teacher(client)
    r = client.get("/api/challenges/fruit/open-check").json()
    assert not any(c.startswith("class_missing") for c in r["warnings"])                    # all classes present: no warning
    _add_class_missing_from_final(w)
    r = client.get("/api/challenges/fruit/open-check").json()
    assert "class_missing_final" in r["warnings"] and "class_missing_final" not in r["problems"]
    assert "class_missing_live" not in r["warnings"]                                        # cherry is in the live pool
    pool = client.get(f"/api/gt/pools/{w['cid']}").json()
    warn = next(x for x in pool["warnings"] if x["code"] == "class_missing_final")
    assert warn["severity"] == "warn" and warn["classes"] == ["cherry"]


def test_F20_class_missing_from_final_pool_is_left_out_of_the_final_map(world, fake_clock, client):
    w = world
    _add_class_missing_from_final(w)
    to_review(fake_clock)
    r = final_result(w, "perfect")
    assert r["state"] == "ok"
    pillars = json.loads(r["pil"])
    assert pillars["map50"] == pytest.approx(100.0)                                         # not dragged down by "cherry" = 0
    assert r["score"] == pytest.approx(60.0)
    rows, _ = final_rows(w)
    assert rows[eid(w, "perfect")]["rank"] == 1


# ------------------------------------------------------------------------------------------------ B-15
def _same_hash_pair(w):
    db.run("UPDATE commits SET model_hash='m-perfect' WHERE entrant_id=?", (eid(w, "slowpoke"),))


def _chips(c, w, name, kind):
    b = c.get("/api/challenges/fruit/board").json()
    row = next(r for r in b["rows"] if r["entrant_id"] == eid(w, name))
    return [x for x in row["chips"] if x["kind"] == kind]


def test_B15_private_mode_same_model_gives_the_teacher_a_note_nobody_else_sees(world, fake_clock, client):
    w = world
    assert challenges.get(w["cid"])["visibility"] == "private"
    _same_hash_pair(w)
    live_rounds(2, fake_clock)
    login_teacher(client)
    perfect, slow = eid(w, "perfect"), eid(w, "slowpoke")
    assert _chips(client, w, "perfect", "same_hash_note") == [{"kind": "same_hash_note", "with": [slow]}]
    assert _chips(client, w, "slowpoke", "same_hash_note") == [{"kind": "same_hash_note", "with": [perfect]}]
    assert _chips(client, w, "empty", "same_hash_note") == []                               # only the pair
    for name in ("perfect", "slowpoke", "empty"):                                           # no demotion in private mode
        assert _chips(client, w, name, "same_as") == []
    s = w["ents"]["empty"]["client"]
    login(s, "empty")
    b = s.get("/api/challenges/fruit/board").json()
    assert all(c["kind"] != "same_hash_note" for r in b["rows"] for c in r["chips"])        # students never see it
    own = w["ents"]["perfect"]["client"]
    login(own, "perfect")
    assert _chips(own, w, "perfect", "same_hash_note") == []                                # not even the owner
    snap = board.build(w["cid"])
    ranks = {r["entrant_id"]: r["rank"] for r in snap["rows"]}
    assert ranks[perfect] is not None and ranks[slow] is not None                           # nobody was demoted or hidden


def test_B15_public_mode_uses_same_as_not_the_private_note(world, fake_clock, client):
    w = world
    db.run("UPDATE challenges SET visibility='public' WHERE id=?", (w["cid"],))
    _same_hash_pair(w)
    live_rounds(1, fake_clock)
    login_teacher(client)
    assert _chips(client, w, "perfect", "same_hash_note") == [] == _chips(client, w, "slowpoke", "same_hash_note")
    assert len(_chips(client, w, "slowpoke", "same_as")) == 1
