"""Rule tests that were missing: commits (C), groups (GR), window/board (W) and copy detection (B).

Covers C-03, C-11, C-14, C-15, C-31, C-38, GR-04, GR-09, GR-13, GR-15, GR-19, GR-25, GR-27, GR-28, GR-29,
W-08, W-13, W-15, B-10, B-11, B-15, B-20.

Everything goes through the real API, scheduler, job queue, scoring and board code. Only the sandbox, Gogs and
the watcher's poll are simulated:
* the sandbox is `fake_run_snapshot` from test_eval_cycle (plus a few extra pretend models, see `my_run`),
* Gogs is `Fx` (branch heads, repo info, a snapshot fetch that records which SHA was asked for),
* a watcher poll is a row in `model_first_seen` (that is exactly what one poll writes, see hub/watch.py).
"""
from __future__ import annotations

import csv
import io
import json
from types import SimpleNamespace

import pytest

from hub import app_state, audit, board, challenges, clock, commits, db, entrants, fetch, groups, notify, scheduler
from hub.sandbox import driver
from tests.api.conftest import setup_teacher, signup
from tests.api.test_eval_cycle import CLASSES, FakeEngine, drain, fake_run_snapshot, world  # noqa: F401  (fixture)

TEACHER_LOGIN = {"username": "teacher1", "password": "Correct-Horse-9"}
STUDENT_PW = "Good-Pass-123"


def sha(ch: str) -> str:
    return (ch * 40)[:40]


def texts() -> dict:
    from pathlib import Path
    return json.loads((Path(__file__).resolve().parents[2] / "static" / "texts" / "en.json").read_text("utf-8"))


def shown(error_key: str) -> str:
    """The sentence a user reads for an API error key."""
    return texts().get(f"errors.{error_key}", f"<missing text errors.{error_key}>")


# ------------------------------------------------------------------------------------------- simulated sandbox
def my_run(engine, snapshot_dir, images, limits, *, run_label, n_keypoints=0, on_image=None):
    """fake_run_snapshot plus: import_error (a missing package), noisy (finds everything + 5 false alarms per
    image) and clean_half (finds half of the images' objects, no false alarms)."""
    beh = json.loads((snapshot_dir / "behaviour.json").read_text())
    mode = beh["mode"]
    if mode == "import_error":
        return driver.RunResult(outcome="own_fail", category="import_error", message="import error",
                                failed_index=None, images=[], init_ms=None, echo_ms=0.1,
                                log_tail="Traceback (most recent call last):\n  File \"miner.py\", line 1\n"
                                         "ModuleNotFoundError: No module named 'ultralytics'", peak_mem_mb=None)
    if mode not in ("noisy", "clean_half"):
        return fake_run_snapshot(engine, snapshot_dir, images, limits, run_label=run_label,
                                 n_keypoints=n_keypoints, on_image=on_image)
    outs = []
    for i, im in enumerate(images):
        boxes = []
        lv = db.scalar("SELECT max(version) FROM labels WHERE image_id=?", (int(im.ref),))
        for b in json.loads(db.scalar("SELECT boxes FROM labels WHERE image_id=? AND version=?", (int(im.ref), lv))):
            boxes.append({"x1": b["x1"] * 640, "y1": b["y1"] * 480, "x2": b["x2"] * 640, "y2": b["y2"] * 480,
                          "cls_id": CLASSES.index(b["k"]), "conf": 0.9})
        if mode == "clean_half" and i % 2 == 1:
            boxes = []
        if mode == "noisy":
            for k in range(5):
                boxes.append({"x1": 400 + k * 40, "y1": 400, "x2": 430 + k * 40, "y2": 440, "cls_id": 0, "conf": 0.1})
        outs.append(driver.ImageOut(ref=im.ref, frame={"frame_id": 0, "boxes": boxes}, ms=20.0, error=None))
    return driver.RunResult(outcome="ok", category=None, message="", failed_index=None, images=outs, init_ms=5.0,
                            echo_ms=0.1, log_tail="", peak_mem_mb=50)


# ------------------------------------------------------------------------------------------- simulated Gogs
class Fx:
    """Branch heads per repo owner, and a snapshot fetch whose result depends only on the SHA asked for.

    models[sha] = model hash (default "m-" + first 6 chars), modes[sha] = pretend model behaviour (default perfect).
    on_fetch(sha) runs inside the commit job while it is fetching (to let things happen "while a commit job runs").
    """

    def __init__(self):
        self.heads: dict[str, list] = {}
        self.models: dict[str, str] = {}
        self.modes: dict[str, str] = {}
        self.fetched: list[str] = []
        self.on_fetch = None

    def push(self, owner: str, branch: str, sha_: str, message: str = "update"):
        lst = [b for b in self.heads.get(owner, []) if b.name != branch]
        lst.append(SimpleNamespace(name=branch, sha=sha_, message=message))
        self.heads[owner] = lst

    # --- the Gogs client the hub would build
    def get_repo(self, owner, name):
        e = db.one("SELECT * FROM entrants WHERE repo_owner_name=? AND repo_name=? ORDER BY id DESC LIMIT 1",
                   (owner, name))
        return SimpleNamespace(id=7000 + e["id"], owner_id=e["repo_owner_id"], owner_name=owner, private=True,
                               mirror=False, empty=False, fork=False, default_branch="master")

    def heads_of(self, owner, name, info=None):
        return list(self.heads.get(owner, []))

    def whoami(self):
        return SimpleNamespace(name="challenge-bot")


def install_fakes(monkeypatch) -> Fx:
    fx = Fx()
    client = SimpleNamespace(get_repo=fx.get_repo, heads=fx.heads_of, whoami=fx.whoami)
    monkeypatch.setattr(commits, "client", lambda: client)
    monkeypatch.setattr(commits, "_gogs_health_blocks", lambda: None)
    monkeypatch.setattr(driver, "run_snapshot", my_run)

    def fake_fetch(client_, owner, repo, sha_, *, expected_owner_id, expected_repo_id=None, blobs=None,
                   snapshots_dir=None, commit_id=None, limits=None, tmp_dir=None):
        fx.fetched.append(sha_)
        if fx.on_fetch:
            fx.on_fetch(sha_)
        if sha_.startswith("bad"):
            raise fetch.FetchError("sha_unreachable", "gone")
        mode = fx.modes.get(sha_, "perfect")
        snap = snapshots_dir / str(commit_id)
        snap.mkdir(parents=True, exist_ok=True)
        (snap / "miner.py").write_text("# fake miner " + sha_)
        (snap / "behaviour.json").write_text(json.dumps({"mode": mode}))
        mh = fx.models.get(sha_, f"m-{sha_[:6]}")
        return fetch.SnapshotResult(True, files=[{"path": "miner.py", "size": 10, "sha256": "x" * 64}],
                                    model_hash=mh, content_hash=f"c-{sha_[:6]}", snapshot_dir=snap, commit_sha=sha_)
    monkeypatch.setattr(fetch, "fetch_snapshot", fake_fetch)
    return fx


@pytest.fixture
def gx(world, monkeypatch):
    """The individual-mode world (perfect / empty / crashy / slowpoke) with simulated Gogs and sandbox."""
    world["fx"] = install_fakes(monkeypatch)
    return world


def student(w, name):
    return w["ents"][name]["client"]


def eid_of(w, name):
    return w["ents"][name]["eid"]


def relogin(c, username, password=STUDENT_PW):
    r = c.post("/api/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text


def teacher_login(client):
    relogin(client, "teacher1", "Correct-Horse-9")


def commit_to(c, slug, sha_, idem=None):
    return c.post(f"/api/challenges/{slug}/commits", json={"sha": sha_, "idem": idem or sha_[:8]})


def run_evals(clock_, n, minutes=15):
    for _ in range(n):
        clock_.advance(minutes * 60)
        scheduler.tick()
        drain()


def board_rows(c, slug="fruit"):
    return c.get(f"/api/challenges/{slug}/board").json()["rows"]


def by_entrant(rows):
    return {r["entrant_id"]: r for r in rows}


def chip_kinds(r):
    return [c["kind"] for c in r["chips"]]


def set_challenge(client, slug, **fields):
    ch = challenges.by_slug(slug)
    r = client.patch(f"/api/challenges/{slug}", json={"row_version": ch["row_version"], **fields})
    assert r.status_code == 200, r.text
    return r.json()["challenge"]


# =========================================================================================== C-03 / C-11 / C-14 / C-15
def test_C03_push_between_preview_and_confirm_uses_the_shown_sha(gx):
    w, fx = gx, gx["fx"]
    s = student(w, "perfect")
    shown_sha, pushed_later = sha("a"), sha("b")
    fx.push("perfect", "master", shown_sha, "first version")
    preview = s.get("/api/challenges/fruit/repo").json()
    head = next(b for b in preview["branches"] if b["name"] == "master")
    assert head["sha"] == shown_sha                                  # what the student sees in the dialog

    fx.push("perfect", "master", pushed_later, "oops, pushed again")  # ... a push lands before "Confirm"
    r = commit_to(s, "fruit", head["sha"])                           # the dialog sends the SHA it showed
    assert r.status_code == 202 and r.json()["commit"]["sha"] == shown_sha
    drain()

    eid = eid_of(w, "perfect")
    active = db.one("SELECT * FROM commits WHERE entrant_id=? AND state='active'", (eid,))
    assert active["sha"] == shown_sha and active["model_hash"] == f"m-{shown_sha[:6]}"
    assert fx.fetched == [shown_sha]                                 # the newer SHA was never fetched
    assert db.scalar("SELECT count(*) FROM commits WHERE entrant_id=? AND sha=?", (eid, pushed_later)) == 0
    # the next preview shows the new head, still not active
    again = s.get("/api/challenges/fruit/repo").json()
    assert next(b for b in again["branches"] if b["name"] == "master")["sha"] == pushed_later


def test_C11_commit_job_running_when_eval_starts_uses_previous_model(gx, fake_clock):
    w, fx = gx, gx["fx"]
    s = student(w, "perfect")
    eid = eid_of(w, "perfect")
    old_commit = db.scalar("SELECT id FROM commits WHERE entrant_id=? AND state='active'", (eid,))
    new_sha = sha("1")
    fx.modes[new_sha] = "empty"                                      # the new model scores 0, the old one 60
    seen = {}

    def eval_starts_while_commit_job_runs(sha_):
        seen["state_then"] = db.scalar("SELECT state FROM commits WHERE sha=?", (sha_,))
        fake_clock.advance(15 * 60)
        scheduler.tick()                                             # the eval slot arrives right now
        seen["eval_created"] = db.scalar("SELECT count(*) FROM evals WHERE kind='live'")
    fx.on_fetch = eval_starts_while_commit_job_runs

    assert commit_to(s, "fruit", new_sha).status_code == 202
    drain()                                                          # commit job finishes, then the eval runs
    assert seen["state_then"] == "fetching" and seen["eval_created"] == 1   # the job really was mid-flight
    new_commit = db.scalar("SELECT id FROM commits WHERE sha=?", (new_sha,))
    assert db.scalar("SELECT state FROM commits WHERE id=?", (new_commit,)) == "active"

    res = db.one("SELECT r.*, s.after FROM eval_results r JOIN evals e ON e.id=r.eval_id LEFT JOIN eval_scores s ON "
                 "s.result_id=r.id AND s.current=1 WHERE e.kind='live' AND e.number=1 AND r.entrant_id=?", (eid,))
    assert res["commit_id"] == old_commit                            # the previous active model was used
    assert abs(res["after"] - 60.0) < 1e-6                           # ... and it really scored like the old model

    run_evals(fake_clock, 1)                                         # the next eval is the first with the new model
    res2 = db.one("SELECT r.commit_id, s.after FROM eval_results r JOIN evals e ON e.id=r.eval_id LEFT JOIN "
                  "eval_scores s ON s.result_id=r.id AND s.current=1 WHERE e.kind='live' AND e.number=2 AND "
                  "r.entrant_id=?", (eid,))
    assert res2["commit_id"] == new_commit and abs(res2["after"]) < 1e-9


def _stage_end(fake_clock, to="2026-12-01T11:59:55Z"):
    fake_clock.set(to)


def test_C14_commit_requested_just_before_end_counts_and_final_waits_for_the_fetch(gx, fake_clock):
    w, fx = gx, gx["fx"]
    cid = w["cid"]
    s, late = student(w, "perfect"), student(w, "empty")
    new_sha = sha("d")
    fx.modes[new_sha] = "empty"
    fake_clock.set("2026-12-01T11:59:55Z")                           # 5 s before the end (12:00:00 UTC)
    relogin(s, "perfect")
    relogin(late, "empty")
    r = commit_to(s, "fruit", new_sha)
    assert r.status_code == 202                                      # request time (UTC) is before the end: accepted

    fake_clock.set("2026-12-01T12:00:01Z")                           # the end has passed, the job has not run yet
    scheduler.tick()
    assert challenges.get(cid)["state"] == "ending"
    relogin(late, "empty")
    r2 = commit_to(late, "fruit", sha("f"))
    assert r2.status_code == 409 and r2.json()["error"] in ("challenge_ended", "challenge_not_open")   # after the end

    scheduler.tick()                                                 # the final must wait for the commit (F-05)
    assert challenges.get(cid)["state"] == "ending" and db.scalar("SELECT count(*) FROM evals WHERE kind='final'") == 0
    fake_clock.advance(30)                                           # still within the 2 minutes
    scheduler.tick()
    assert challenges.get(cid)["state"] == "ending"

    drain()                                                          # the fetch finishes 31 s after the end
    eid = eid_of(w, "perfect")
    assert db.scalar("SELECT state FROM commits WHERE sha=?", (new_sha,)) == "active"
    scheduler.tick()
    assert challenges.get(cid)["state"] == "final_running"
    fin = db.one("SELECT * FROM evals WHERE kind='final'")
    res = db.one("SELECT * FROM eval_results WHERE eval_id=? AND entrant_id=?", (fin["id"], eid))
    assert db.scalar("SELECT sha FROM commits WHERE id=?", (res["commit_id"],)) == new_sha   # the final uses it


def test_C14_final_waits_at_most_two_minutes_for_a_stuck_fetch(gx, fake_clock):
    w = gx
    cid = w["cid"]
    s = student(w, "perfect")
    eid = eid_of(w, "perfect")
    old_commit = db.scalar("SELECT id FROM commits WHERE entrant_id=? AND state='active'", (eid,))
    fake_clock.set("2026-12-01T11:59:58Z")
    relogin(s, "perfect")
    stuck = commit_to(s, "fruit", sha("d")).json()["commit"]["id"]   # never drained: the fetch hangs
    fake_clock.set("2026-12-01T12:01:00Z")                           # 60 s after the end
    scheduler.tick()                                                 # -> ending
    scheduler.tick()
    assert challenges.get(cid)["state"] == "ending"                  # still waiting
    fake_clock.set("2026-12-01T12:02:01Z")                           # 2 min + 1 s after the end
    scheduler.tick()
    assert challenges.get(cid)["state"] == "final_running"
    row = db.one("SELECT * FROM commits WHERE id=?", (stuck,))
    assert row["state"] == "withdrawn" and row["reason_code"] == "after_end"
    fin = db.one("SELECT * FROM evals WHERE kind='final'")
    res = db.one("SELECT * FROM eval_results WHERE eval_id=? AND entrant_id=?", (fin["id"], eid))
    assert res["commit_id"] == old_commit                            # the previous model is the final model


def test_C15_reopen_after_early_stop_allows_commits_and_supersedes_the_early_final(gx, client, fake_clock):
    w = gx
    cid = w["cid"]
    s = student(w, "perfect")
    run_evals(fake_clock, 1)
    teacher_login(client)
    r = client.post("/api/challenges/fruit/stop", json={"reason": "class ended early", "confirm": "fruit"})
    assert r.json()["challenge"]["state"] == "ending"
    scheduler.tick()
    drain()
    scheduler.tick()
    assert challenges.get(cid)["state"] == "final_review"
    early_final = db.one("SELECT * FROM evals WHERE kind='final'")
    assert early_final["state"] in ("done", "partial")
    relogin(s, "perfect")
    r = commit_to(s, "fruit", sha("7"))
    assert r.status_code == 409                                       # commits are closed after the stop
    assert db.scalar("SELECT count(*) FROM commits WHERE state='final'") > 0

    teacher_login(client)
    new_end = clock.iso(clock.ts() + 6 * 3600)
    r = client.post("/api/challenges/fruit/reopen", json={"end_at": new_end, "reason": "more time", "confirm": "fruit"})
    assert r.status_code == 200 and r.json()["challenge"]["state"] == "open"
    assert db.scalar("SELECT state FROM evals WHERE id=?", (early_final["id"],)) == "superseded"
    assert db.scalar("SELECT count(*) FROM commits WHERE state='final'") == 0       # models are active again
    snap = board.build(cid)
    assert not snap["final"]                                          # the early final is gone from the board
    relogin(s, "perfect")
    r = commit_to(s, "fruit", sha("7"))
    assert r.status_code == 202                                       # commits allowed again
    drain()
    assert db.scalar("SELECT state FROM commits WHERE sha=?", (sha("7"),)) == "active"


def test_C31_missing_package_names_the_package_and_suggests_onnxruntime(gx):
    w, fx = gx, gx["fx"]
    s = student(w, "perfect")
    bad = sha("9")
    fx.modes[bad] = "import_error"                                   # miner.py does `import ultralytics`
    assert commit_to(s, "fruit", bad).status_code == 202
    drain()
    row = s.get("/api/challenges/fruit/commits").json()["commits"][0]
    assert row["state"] == "rejected" and row["reason_code"] == "load_import_error"
    assert row["reason_detail"] == "module=ultralytics"              # the UI turns this into "ultralytics isn't available"


def test_C31_missing_package_commit_is_rejected_and_not_counted(gx):
    """The part that works today: the commit is refused with the import_error load code and not counted (C-08)."""
    w, fx = gx, gx["fx"]
    s = student(w, "perfect")
    eid = eid_of(w, "perfect")
    bad = sha("9")
    fx.modes[bad] = "import_error"
    commit_to(s, "fruit", bad)
    drain()
    row = db.one("SELECT * FROM commits WHERE sha=?", (bad,))
    assert row["state"] == "rejected" and row["reason_code"] == "load_import_error" and row["counted"] == 0
    assert db.scalar("SELECT sha FROM commits WHERE entrant_id=? AND state='active'", (eid,)) != bad


def test_C38_sha_first_seen_in_another_repo_is_allowed_with_a_teacher_flag(gx):
    w, fx = gx, gx["fx"]
    owner, thief = eid_of(w, "perfect"), eid_of(w, "empty")
    db.run("UPDATE entrants SET repo_id=7001 WHERE id=?", (owner,))
    db.run("UPDATE entrants SET repo_id=7002 WHERE id=?", (thief,))
    shared = sha("5")
    fx.models[shared] = "m-shared"
    db.insert("INSERT INTO model_first_seen(model_hash, repo_id, sha, branch, poll_id, seen_at, source) "
              "VALUES(?,?,?,?,?,?,?)", ("m-shared", 7001, shared, "master", None, clock.iso(), "poll"))   # owner's repo
    r = commit_to(student(w, "empty"), "fruit", shared)
    assert r.status_code == 202                                       # allowed ...
    drain()
    c = db.one("SELECT * FROM commits WHERE sha=? AND entrant_id=?", (shared, thief))
    assert c["state"] == "active"
    flags = db.all("SELECT * FROM flags WHERE entrant_id=? AND state='open'", (thief,))
    assert flags, "a teacher flag must be raised for a SHA first seen in another entrant's repo"


# =========================================================================================== W-08 / W-13 / W-15
def test_W08_banned_is_hidden_runs_stop_data_kept(gx, client, fake_clock):
    w = gx
    cid = w["cid"]
    s = student(w, "perfect")
    other = student(w, "empty")
    eid = eid_of(w, "perfect")
    run_evals(fake_clock, 3)
    before = by_entrant(board_rows(other))[eid]
    assert before["evals_counted"] == 3 and before["official"] is not None
    results_before = db.scalar("SELECT count(*) FROM eval_results WHERE entrant_id=?", (eid,))

    teacher_login(client)
    r = client.post(f"/api/entrants/{eid}/status", json={"status": "banned", "reason": "shared account"})
    assert r.status_code == 200
    board.build(cid)
    relogin(other, "empty")
    assert eid not in by_entrant(board_rows(other))                   # hidden from students
    trow = by_entrant(board_rows(client))[eid]
    assert "banned" in chip_kinds(trow) and trow["official"] is None  # the teacher sees "banned"
    run_evals(fake_clock, 1)                                          # runs stop
    assert db.scalar("SELECT count(*) FROM eval_results r JOIN evals e ON e.id=r.eval_id WHERE e.number=4 AND "
                     "e.kind='live' AND r.entrant_id=?", (eid,)) == 0
    assert db.scalar("SELECT count(*) FROM eval_results WHERE entrant_id=?", (eid,)) == results_before   # data kept
    assert db.scalar("SELECT count(*) FROM commits WHERE entrant_id=?", (eid,)) >= 1
    relogin(s, "perfect")
    assert commit_to(s, "fruit", sha("1")).json()["error"] == "entrant_banned"


def test_W08_unban_restores_visibility_and_history(gx, client, fake_clock):
    w = gx
    cid = w["cid"]
    other = student(w, "empty")
    eid = eid_of(w, "perfect")
    run_evals(fake_clock, 3)
    official = by_entrant(board_rows(other))[eid]["official"]
    teacher_login(client)
    client.post(f"/api/entrants/{eid}/status", json={"status": "banned", "reason": "x"})
    client.post(f"/api/entrants/{eid}/status", json={"status": "active"})
    board.build(cid)
    relogin(other, "empty")
    row = by_entrant(board_rows(other)).get(eid)
    assert row is not None and row["evals_counted"] == 3 and row["official"] == official
    assert "banned" not in chip_kinds(row)


def test_W08_unban_restores_runs(gx, client, fake_clock):
    w = gx
    eid = eid_of(w, "perfect")
    run_evals(fake_clock, 1)
    teacher_login(client)
    client.post(f"/api/entrants/{eid}/status", json={"status": "banned", "reason": "x"})
    run_evals(fake_clock, 1)
    client.post(f"/api/entrants/{eid}/status", json={"status": "active"})
    drain()                                                          # the model's quick check after reactivation
    run_evals(fake_clock, 1)
    assert db.scalar("SELECT count(*) FROM eval_results r JOIN evals e ON e.id=r.eval_id WHERE e.number=3 AND "
                     "e.kind='live' AND r.entrant_id=?", (eid,)) == 1


def test_W13_gold_top_in_eval_every_tie_is_gold_and_grey_is_excluded(gx, fake_clock):
    w = gx
    cid = w["cid"]
    run_evals(fake_clock, 1)
    p, sl, em = eid_of(w, "perfect"), eid_of(w, "slowpoke"), eid_of(w, "empty")
    cards = {n: by_entrant(board.build(cid)["rows"])[eid]["cards"]["1"] for n, eid in
             (("perfect", p), ("slowpoke", sl), ("empty", em), ("crashy", eid_of(w, "crashy")))}
    assert cards["perfect"]["after"] == cards["slowpoke"]["after"] > 0
    assert cards["perfect"]["top"] is True and cards["slowpoke"]["top"] is True    # a tie: both gold
    assert cards["empty"]["top"] is False and cards["crashy"]["top"] is False       # lower / RED: not gold

    # A GREY result is never gold, even when its stored score is the highest of the eval.
    rid = db.scalar("SELECT r.id FROM eval_results r JOIN evals e ON e.id=r.eval_id WHERE e.number=1 AND "
                    "e.kind='live' AND r.entrant_id=?", (p,))
    db.run("UPDATE eval_scores SET after=99.0 WHERE result_id=? AND current=1", (rid,))
    db.run("UPDATE eval_results SET state='grey', category='server' WHERE id=?", (rid,))
    rows = by_entrant(board.build(cid)["rows"])
    assert rows[p]["cards"]["1"]["top"] is False
    assert rows[sl]["cards"]["1"]["top"] is True                       # the best counted score takes the gold


def _flip_setup(w):
    """perfect = noisy (high mAP, many false alarms); empty = clean_half (half the mAP, no false alarms)."""
    for name, mode in (("perfect", "noisy"), ("empty", "clean_half")):
        cmt = db.scalar("SELECT id FROM commits WHERE entrant_id=? AND state='active'", (eid_of(w, name),))
        app_state.cfg().path("snapshots", str(cmt), "behaviour.json").write_text(json.dumps({"mode": mode}))


def test_W15_rescore_recomputes_ranks_and_notifies_each_affected_entrant_once(gx, client, fake_clock):
    w = gx
    cid = w["cid"]
    _flip_setup(w)
    noisy, clean = eid_of(w, "perfect"), eid_of(w, "empty")
    run_evals(fake_clock, 3)
    rows = by_entrant(board.build(cid)["rows"])
    assert rows[noisy]["rank"] < rows[clean]["rank"]                   # mAP-heavy weights favour the noisy model
    for uid in (w["ents"]["perfect"]["uid"], w["ents"]["empty"]["uid"]):
        notify.mark_read(uid)
    unread0 = {n: notify.unread_count(w["ents"][n]["uid"]) for n in ("perfect", "empty")}
    assert unread0 == {"perfect": 0, "empty": 0}

    teacher_login(client)
    set_challenge(client, "fruit", settings={"weights": {"map50": 0.2, "fp": 0.8}, "theta": 80.0})
    drain()                                                            # the re-score job
    rows = by_entrant(board_rows(client))
    assert rows[clean]["rank"] < rows[noisy]["rank"]                   # ranks recomputed: FP-heavy weights flip them
    for n in ("perfect", "empty"):
        uid = w["ents"][n]["uid"]
        assert notify.unread_count(uid) == 1, n                        # one notification, not one per eval (3 evals)


# =========================================================================================== B-10 / B-11 / B-15 / B-20 / GR-28
def seen_row(model, repo_id, sha_, *, seen_at=None, source="poll"):
    """What one watcher poll writes when it first sees a model in a repo (hub/watch.py)."""
    return db.insert("INSERT INTO model_first_seen(model_hash, repo_id, sha, branch, poll_id, seen_at, source) "
                     "VALUES(?,?,?,?,?,?,?)", (model, repo_id, sha_, "master", None, seen_at or clock.iso(), source))


def two_of_a_kind(w, fx, client, *, visibility="public", placement="below"):
    """`perfect` (the original) and `empty` (the copier) get repo ids; both will commit the same model."""
    o, c = eid_of(w, "perfect"), eid_of(w, "empty")
    db.run("UPDATE entrants SET repo_id=7001 WHERE id=?", (o,))
    db.run("UPDATE entrants SET repo_id=7002 WHERE id=?", (c,))
    teacher_login(client)
    set_challenge(client, "fruit", visibility=visibility, settings={"copy_placement": placement})
    s_o, s_c = sha("1"), sha("2")
    fx.models[s_o] = fx.models[s_c] = "m-shared"
    return o, c, s_o, s_c


def finish_copy_case(w, fake_clock):
    run_evals(fake_clock, 3)
    return by_entrant(board.build(w["cid"])["rows"])


def assert_original_and_copy(rows, orig, copy):
    assert "same_as" not in chip_kinds(rows[orig]) and "teacher_decides" not in chip_kinds(rows[orig])
    chip = next(c for c in rows[copy]["chips"] if c["kind"] == "same_as")
    assert chip["entrant_id"] == orig and chip["rank"] == rows[orig]["rank"]
    assert rows[orig]["first_seen"] < rows[copy]["first_seen"]


def test_B11_copier_commits_first_still_demoted(gx, client, fake_clock):
    w, fx = gx, gx["fx"]
    o, c, s_o, s_c = two_of_a_kind(w, fx, client)
    # The original pushed first: a poll saw the model in the original's repo before anybody pressed Commit.
    seed = seen_row("m-shared", 7001, s_o, seen_at=clock.iso(clock.ts() - 600))
    relogin(student(w, "empty"), "empty")
    assert commit_to(student(w, "empty"), "fruit", s_c).status_code == 202       # the copier presses Commit first
    drain()
    fake_clock.advance(300)
    relogin(student(w, "perfect"), "perfect")
    assert commit_to(student(w, "perfect"), "fruit", s_o).status_code == 202     # the original commits later
    drain()
    cc = db.one("SELECT * FROM commits WHERE entrant_id=? AND sha=?", (c, s_c))
    oc = db.one("SELECT * FROM commits WHERE entrant_id=? AND sha=?", (o, s_o))
    assert cc["id"] < oc["id"] and cc["activated_at"] < oc["activated_at"]       # the copier really was first
    rows = finish_copy_case(w, fake_clock)
    assert_original_and_copy(rows, orig=o, copy=c)                               # first-seen wins, not commit order
    assert rows[o]["rank"] < rows[c]["rank"]
    assert db.scalar("SELECT count(*) FROM model_first_seen WHERE model_hash='m-shared' AND repo_id=7001") == 1


def test_B10_original_recommits_old_model_earliest_ever_first_seen_across_challenges(gx, client, fake_clock):
    w, fx = gx, gx["fx"]
    o, c, s_o, s_c = two_of_a_kind(w, fx, client)
    # Days ago, in an older challenge, the same repo showed this model (an older challenge's entrant, same repo).
    teacher_login(client)
    client.post("/api/challenges", json={"slug": "older", "title": "Older"})
    older = challenges.by_slug("older")
    db.run("INSERT INTO entrants(challenge_id, kind, user_id, joined_at, repo_owner_id, repo_owner_name, repo_name, "
           "repo_id) SELECT ?, 'user', user_id, ?, repo_owner_id, repo_owner_name, 'old-repo', 7001 FROM entrants "
           "WHERE id=?", (older["id"], clock.iso(), o))
    seq_old = seen_row("m-shared", 7001, sha("0"), seen_at=clock.iso(clock.ts() - 3 * 86400))
    relogin(student(w, "empty"), "empty")
    commit_to(student(w, "empty"), "fruit", s_c)                                 # the copier commits it first, today
    drain()
    fake_clock.advance(1800)
    relogin(student(w, "perfect"), "perfect")
    commit_to(student(w, "perfect"), "fruit", s_o)                               # the original re-commits the old model
    drain()
    rows = finish_copy_case(w, fake_clock)
    assert rows[o]["first_seen"] == seq_old                                      # earliest ever, from the older challenge
    assert_original_and_copy(rows, orig=o, copy=c)
    assert db.scalar("SELECT count(*) FROM model_first_seen WHERE model_hash='m-shared' AND repo_id=7001") == 1


def test_B20_copy_placement_below_the_original_with_a_chip(gx, client, fake_clock):
    w, fx = gx, gx["fx"]
    o, c, s_o, s_c = two_of_a_kind(w, fx, client, placement="below")
    seen_row("m-shared", 7001, s_o, seen_at=clock.iso(clock.ts() - 600))
    commit_to(student(w, "empty"), "fruit", s_c)
    commit_to(student(w, "perfect"), "fruit", s_o)
    drain()
    run_evals(fake_clock, 3)
    teacher_login(client)
    rows = board_rows(client)
    order = [r["entrant_id"] for r in rows]
    assert order.index(c) == order.index(o) + 1                                  # directly below the original
    cp = by_entrant(rows)[c]
    assert cp["rank"] is not None and cp["rank"] > by_entrant(rows)[o]["rank"]   # still ranked, but below
    assert cp["official"] is not None
    assert any(x["kind"] == "same_as" and x["entrant_id"] == o for x in cp["chips"])
    relogin(student(w, "crashy"), "crashy")
    seen_by_student = by_entrant(board_rows(student(w, "crashy")))
    assert any(x["kind"] == "same_as" for x in seen_by_student[c]["chips"])      # students see the chip too


def test_B20_copy_placement_exclude_removes_the_copy_from_the_ranking(gx, client, fake_clock):
    w, fx = gx, gx["fx"]
    o, c, s_o, s_c = two_of_a_kind(w, fx, client, placement="exclude")
    seen_row("m-shared", 7001, s_o, seen_at=clock.iso(clock.ts() - 600))
    commit_to(student(w, "empty"), "fruit", s_c)
    commit_to(student(w, "perfect"), "fruit", s_o)
    drain()
    run_evals(fake_clock, 3)
    teacher_login(client)
    snap = client.get("/api/challenges/fruit/board").json()
    rows = by_entrant(snap["rows"])
    assert rows[c]["rank"] is None and rows[o]["rank"] is not None               # excluded from the ranking
    assert snap["rows"].index(rows[c]) >= snap["unranked_from"]                  # listed in the unranked section
    assert any(x["kind"] == "same_as" and x["entrant_id"] == o for x in rows[c]["chips"])


def test_B15_private_mode_has_no_tie_break(gx, client, fake_clock):
    w, fx = gx, gx["fx"]
    o, c, s_o, s_c = two_of_a_kind(w, fx, client, visibility="private")
    seen_row("m-shared", 7001, s_o, seen_at=clock.iso(clock.ts() - 600))
    commit_to(student(w, "empty"), "fruit", s_c)
    commit_to(student(w, "perfect"), "fruit", s_o)
    drain()
    run_evals(fake_clock, 3)
    teacher_login(client)
    rows = by_entrant(board_rows(client))
    for eid in (o, c):
        assert not {"same_as", "teacher_decides"} & set(chip_kinds(rows[eid]))   # nobody is demoted or flagged as copy
    assert rows[o]["rank"] == rows[c]["rank"] == 1                               # identical scores share rank 1


def test_B15_private_mode_same_hash_gives_the_teacher_a_note(gx, client, fake_clock):
    w, fx = gx, gx["fx"]
    o, c, s_o, s_c = two_of_a_kind(w, fx, client, visibility="private")
    commit_to(student(w, "empty"), "fruit", s_c)
    commit_to(student(w, "perfect"), "fruit", s_o)
    drain()
    run_evals(fake_clock, 3)
    teacher_login(client)
    rows = by_entrant(board_rows(client))
    chips = chip_kinds(rows[o]) + chip_kinds(rows[c])
    flags = db.scalar("SELECT count(*) FROM flags WHERE entrant_id IN (?,?)", (o, c))
    assert chips or flags, "teacher must be told that two entrants run the same model"
    student_rows = by_entrant(board_rows(student(w, "crashy")))
    assert not {"same_as", "teacher_decides"} & set(chip_kinds(student_rows[c]))   # but no copy chip for students


# =========================================================================================== group world
def seed_pool(cid, teacher_id):
    blobs = app_state.blobs()
    for i in range(17):
        s_ = blobs.put_bytes(f"gimg{cid}-{i}".encode())
        iid = db.insert("INSERT INTO images(sha, orig_sha, w, h, bytes, source, status, created_at) VALUES(?,?,?,?,?,?,?,?)",
                        (s_, s_, 640, 480, 10, "teacher", "accepted", clock.iso()))
        boxes = [] if i in (8, 9, 10, 11) else [{"k": CLASSES[i % 2], "x1": 0.15625, "y1": 0.2083, "x2": 0.34375,
                                                  "y2": 0.5417}]
        db.insert("INSERT INTO labels(image_id, version, boxes, status, author_id, created_at) VALUES(?,?,?,?,?,?)",
                  (iid, 1, json.dumps(boxes), "reviewed", teacher_id, clock.iso()))
        db.insert("INSERT INTO challenge_images(challenge_id, image_id, split, added_at) VALUES(?,?,?,?)",
                  (cid, iid, "live" if i < 12 else "final", clock.iso()))


def make_student(client, new_client, username, nickname, gogs_uid):
    s = new_client()
    uid = signup(s, username, nickname).json()["user"]["id"]
    client.post(f"/api/users/{uid}/approve", json={})
    db.run("UPDATE users SET gogs_state='verified', gogs_uid=?, gogs_user=? WHERE id=?", (gogs_uid, username, uid))
    return s, uid


def make_challenge(client, slug, mode, settings=None, end="2026-12-01T12:00:00Z"):
    ch = client.post("/api/challenges", json={"slug": slug, "title": slug.title()}).json()["challenge"]
    base = {"n_images": 6, "interval_min": 15, "min_evals": 2, "window_k": 3, "latency_ms": 100.0, "theta": 40.0}
    r = client.patch(f"/api/challenges/{slug}", json={"row_version": ch["row_version"], "classes": CLASSES,
                                                      "end_at": end, "mode": mode,
                                                      "settings": {**base, **(settings or {})}})
    assert r.status_code == 200, r.text
    return challenges.by_slug(slug)["id"]


def give_model(cid, eid, name, mode="perfect", model=None):
    cmt = db.insert("INSERT INTO commits(challenge_id, entrant_id, sha, state, requested_at, activated_at, "
                    "model_hash, content_hash) VALUES(?,?,?,?,?,?,?,?)",
                    (cid, eid, (name[0] * 40)[:40], "active", clock.iso(), clock.iso(), model or f"m-{name}",
                     f"c-{name}-{eid}"))
    snap = app_state.cfg().path("snapshots", str(cmt))
    snap.mkdir(parents=True)
    (snap / "miner.py").write_text("# fake")
    (snap / "behaviour.json").write_text(json.dumps({"mode": mode}))
    return cmt


@pytest.fixture
def gw(client, cfg, new_client, monkeypatch, fake_clock):
    """Group-mode challenge `teams` (open): groups Apples, Pears, Kiwis of 2 students each, each with a model;
    plus one ungrouped student. Students are g<i>a / g<i>b ("Apples" = g0a, g0b ...)."""
    teacher = setup_teacher(client, cfg)
    fx = install_fakes(monkeypatch)
    app_state.set_engine(FakeEngine())
    db.set_setting("sandbox_ok", True)
    cid = make_challenge(client, "teams", "group", {"group_min": 2, "group_max": 3})
    seed_pool(cid, teacher["id"])
    ch = challenges.get(cid)
    out = {"cid": cid, "fx": fx, "teacher": teacher, "teacher_client": client, "members": {}, "groups": {}, "sessions": {}}
    uid_n = 6000
    for gi, gname in enumerate(("Apples", "Pears", "Kiwis")):
        ids = []
        for suffix in ("a", "b"):
            uname = f"g{gi}{suffix}"
            uid_n += 1
            s, uid = make_student(client, new_client, uname, uname.upper(), uid_n)
            out["sessions"][uname] = s
            ids.append(uid)
        out["members"][gname] = ids
        g = groups.create(teacher, ch, gname, ids, ids[0])
        db.run("UPDATE groups SET org_state='verified', org_uid=?, org_name=? WHERE id=?",
               (610000 + g["id"], f"{gname.lower()}-org", g["id"]))
        e = db.one("SELECT id FROM entrants WHERE group_id=?", (g["id"],))
        db.run("UPDATE entrants SET repo_owner_id=?, repo_owner_name=?, repo_id=? WHERE id=?",
               (610000 + g["id"], f"{gname.lower()}-org", 710000 + g["id"], e["id"]))
        out["groups"][gname] = {"gid": g["id"], "eid": e["id"]}
        give_model(cid, e["id"], gname)
    s, uid = make_student(client, new_client, "loner", "LONER", 6100)
    out["sessions"]["loner"], out["loner"] = s, uid
    db.run("UPDATE challenges SET state='open', start_at=? WHERE id=?", (clock.iso(), cid))
    return out


def run_group_evals(fake_clock, n=3):
    run_evals(fake_clock, n)


def to_final_review(fake_clock):
    fake_clock.set("2026-12-01T12:00:01Z")
    scheduler.tick()
    scheduler.tick()
    drain()
    scheduler.tick()


# =========================================================================================== GR-04 / GR-09
def test_GR04_ungrouped_students_are_listed_for_the_teacher(gw, client):
    teacher_login(client)
    r = client.get("/api/challenges/teams/ungrouped").json()
    assert [s["id"] for s in r["students"]] == [gw["loner"]]
    assert r["students"][0]["nickname"] == "LONER"


def test_GR04_ungrouped_student_cannot_commit_and_is_told_to_ask_the_teacher(gw):
    s = gw["sessions"]["loner"]
    r = commit_to(s, "teams", sha("a"))
    assert r.status_code == 403
    assert r.json()["error"] == "not_in_group"                       # text: "Ask the teacher to place you in a group."


def test_GR04_ungrouped_student_cannot_commit(gw):
    r = commit_to(gw["sessions"]["loner"], "teams", sha("a"))
    assert r.status_code == 403 and db.scalar("SELECT count(*) FROM commits WHERE sha=?", (sha("a"),)) == 0


def test_GR09_group_name_follows_the_nickname_rules_and_is_unique_per_challenge(gw, client, new_client):
    teacher_login(client)
    pool = [make_student(client, new_client, f"ex{i}", f"EX{i}", 7000 + i)[1] for i in range(4)]

    def make(name, members):
        return client.post("/api/challenges/teams/groups", json={"name": name, "members": members})

    assert make("A", pool[0:2]).json()["error"] == "group_name_length"              # 2-20 characters
    assert make("x" * 21, pool[0:2]).json()["error"] == "group_name_length"
    assert make("Red Team", pool[0:2]).json()["error"] == "group_name_chars"        # no spaces
    assert make("Red@Team", pool[0:2]).json()["error"] == "group_name_chars"        # no @
    assert make("Red#Team", pool[0:2]).json()["error"] == "group_name_chars"        # no #
    assert make("Fox\U0001F98A", pool[0:2]).json()["error"] == "group_name_chars"   # no emoji
    assert make("\u0416\u0443\u043a", pool[0:2]).json()["error"] == "group_name_script"   # Cyrillic: font missing
    assert make("admin", pool[0:2]).json()["error"] == "group_name_reserved"        # reserved
    assert make("Owls-1.x_", pool[0:2]).status_code == 201                           # letters digits . - _
    assert make("OWLS-1.X_", pool[2:4]).json()["error"] == "group_name_taken"       # unique, ignoring case
    assert make("Apples", pool[2:4]).json()["error"] == "group_name_taken"          # existing group of the challenge
    db.set_setting("nickname_scripts", ["LATIN", "CYRILLIC"])                       # now Cyrillic glyphs exist
    assert make("\u041ewls-1.x_", pool[2:4]).json()["error"] == "group_name_taken"  # Cyrillic O looks like Latin O
    # unique only within the challenge: another challenge may use the same name
    make_challenge(client, "teams2", "group", {"group_min": 2, "group_max": 3})
    r = client.post("/api/challenges/teams2/groups", json={"name": "Apples", "members": pool[2:4]})
    assert r.status_code == 201


def _png(w=64, h=64):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (w, h), (200, 30, 30)).save(b, "PNG")
    return b.getvalue()


def test_GR09_group_avatar_follows_the_avatar_rules(gw, client):
    gid = gw["groups"]["Apples"]["gid"]
    leader = gw["sessions"]["g0a"]
    h = {"X-CHUB": "1"}
    r = leader.post(f"/api/groups/{gid}/avatar", content=_png(300, 100), headers=h)       # PNG by magic bytes
    assert r.status_code == 200 and r.json()["avatar"].startswith("/api/blob/avatar/")
    blob = app_state.blobs().read(r.json()["avatar"].rsplit("/", 1)[1])
    from PIL import Image
    im = Image.open(io.BytesIO(blob))
    assert im.format == "WEBP" and im.size == (256, 256)                                  # 256^2 WebP
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"></svg>'
    assert leader.post(f"/api/groups/{gid}/avatar", content=svg, headers=h).json()["error"] == "avatar_type"
    assert leader.post(f"/api/groups/{gid}/avatar", content=b"II*\x00" + b"0" * 100, headers=h
                       ).json()["error"] == "avatar_type"                                 # TIFF
    renamed = leader.post(f"/api/groups/{gid}/avatar", content=b"<html>x</html>", headers=h)
    assert renamed.json()["error"] == "avatar_type"                                       # type from bytes, not name
    big = leader.post(f"/api/groups/{gid}/avatar", content=b"\x89PNG\r\n\x1a\n" + b"0" * (6 * 1024 * 1024), headers=h)
    assert big.status_code == 413 or big.json()["error"] == "avatar_too_large"
    member = gw["sessions"]["g0b"]
    assert member.post(f"/api/groups/{gid}/avatar", content=_png(), headers=h).json()["error"] == "leader_only"


# =========================================================================================== GR-13 / GR-15 / GR-19 / GR-25 / GR-27 / GR-28 / GR-29
def export_csv(client, slug="teams"):
    r = client.get(f"/api/challenges/{slug}/export.csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv") and "utf-8" in r.headers["content-type"]
    assert r.content.startswith(b"\xef\xbb\xbf")                                   # UTF-8 BOM for Excel
    return list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))


def adjust(client, slug, uid, points, note="note"):
    return client.post(f"/api/challenges/{slug}/adjustments", json={"user_id": uid, "points": points, "note": note})


def test_GR13_move_member_is_teacher_only_audited_keeps_periods_and_old_results(gw, client, fake_clock):
    cid = gw["cid"]
    apples, pears = gw["groups"]["Apples"], gw["groups"]["Pears"]
    mover = gw["members"]["Apples"][1]                                              # g0b
    run_group_evals(fake_clock, 3)
    old_results = db.scalar("SELECT count(*) FROM eval_results WHERE entrant_id=?", (apples["eid"],))
    assert old_results == 3
    leader = gw["sessions"]["g0a"]
    r = leader.post(f"/api/groups/{apples['gid']}/move", json={"user_id": mover, "to": pears["gid"]})
    assert r.status_code == 403                                                    # not even the leader may
    teacher_login(client)
    fake_clock.advance(600)
    r = client.post(f"/api/groups/{apples['gid']}/move", json={"user_id": mover, "to": pears["gid"]})
    assert r.status_code == 200
    a = db.one("SELECT * FROM audit WHERE action='group.move_member'")
    assert a is not None and a["actor_id"] == gw["teacher"]["id"]                  # audited
    old = db.one("SELECT * FROM group_members WHERE group_id=? AND user_id=?", (apples["gid"], mover))
    new = db.one("SELECT * FROM group_members WHERE group_id=? AND user_id=?", (pears["gid"], mover))
    assert old["state"] == "left" and old["joined_at"] and old["left_at"]          # the old period is kept
    assert new["state"] == "active" and new["joined_at"] >= old["left_at"]
    assert db.scalar("SELECT count(*) FROM eval_results WHERE entrant_id=?", (apples["eid"],)) == old_results
    assert entrants.for_user(cid, mover)["id"] == pears["eid"]                     # from now on he acts for Pears
    run_group_evals(fake_clock, 1)
    assert db.scalar("SELECT count(*) FROM eval_results WHERE entrant_id=?", (apples["eid"],)) == old_results + 1
    # the export shows both periods
    to_final_review(fake_clock)
    teacher_login(client)
    rows = [r for r in export_csv(client) if r["student_login"] == "g0b"]
    assert {r["entrant"] for r in rows} == {"Apples", "Pears"}
    ra = next(r for r in rows if r["entrant"] == "Apples")
    rp = next(r for r in rows if r["entrant"] == "Pears")
    assert ra["member_from"] and ra["member_to"] == old["left_at"]
    assert rp["member_from"] == new["joined_at"] and rp["member_to"] == ""


def test_GR15_merge_is_not_supported_teacher_makes_a_new_group_and_both_old_are_frozen(gw, client, fake_clock):
    cid = gw["cid"]
    a, p = gw["groups"]["Apples"], gw["groups"]["Pears"]
    teacher_login(client)
    set_challenge(client, "teams", settings={"group_max": 4})
    for path in ("merge", "split"):
        assert client.post(f"/api/groups/{a['gid']}/{path}", json={"other": p["gid"]}).status_code in (404, 405)
    run_group_evals(fake_clock, 2)
    teacher_login(client)
    people = gw["members"]["Apples"] + gw["members"]["Pears"]
    for uid in people:
        assert client.post(f"/api/groups/{a['gid'] if uid in gw['members']['Apples'] else p['gid']}/remove-member",
                           json={"user_id": uid, "reason": "merging"}).status_code == 200
    for g in (a, p):
        assert db.scalar("SELECT status FROM groups WHERE id=?", (g["gid"],)) == "frozen"
        assert db.scalar("SELECT status FROM entrants WHERE id=?", (g["eid"],)) == "frozen"
        assert db.scalar("SELECT count(*) FROM eval_results WHERE entrant_id=?", (g["eid"],)) == 2   # history kept
    r = client.post("/api/challenges/teams/groups", json={"name": "Merged", "members": people})
    assert r.status_code == 201
    new_eid = db.scalar("SELECT id FROM entrants WHERE group_id=?", (r.json()["group"]["id"],))
    assert db.scalar("SELECT count(*) FROM eval_results WHERE entrant_id=?", (new_eid,)) == 0   # history is separate
    assert entrants.for_user(cid, people[0])["id"] == new_eid
    board.build(cid)
    names = {x["entrant"]["name"] for x in board_rows(client, "teams")}
    assert "Merged" in names
    student_view = {x["entrant"]["name"] for x in board_rows(gw["sessions"]["g2a"], "teams")}
    assert "Apples" not in student_view and "Pears" not in student_view                    # frozen: hidden from students
    assert {x["entrant_id"]: x for x in board_rows(client, "teams")}[a["eid"]]["status"] == "frozen"


@pytest.fixture
def org_fakes(gw, monkeypatch):
    """Gogs knows an organization 'sharedorg' (id 777) and 'otherorg' (id 888); the .verify check always passes."""
    from hub import gogs
    owners = {"sharedorg": 777, "otherorg": 888}

    def resolve_owner(name):
        if name not in owners:
            raise gogs.NotFound(name)
        return gogs.Owner("org", owners[name], name)
    monkeypatch.setattr(commits, "client", lambda: SimpleNamespace(resolve_owner=resolve_owner))
    monkeypatch.setattr(gogs, "check_verify_file", lambda *a, **k: SimpleNamespace(ok=True))
    for g in gw["groups"].values():
        db.run("UPDATE groups SET org_state='unlinked', org_uid=NULL, org_name='' WHERE id=?", (g["gid"],))
    return gw


def link_and_verify(session, gid, org):
    r = session.post(f"/api/groups/{gid}/org/link", json={"url": org})
    if r.status_code != 200:
        return r
    return session.post(f"/api/groups/{gid}/org/verify", json={})


def test_GR19_org_linked_to_another_group_of_the_challenge_is_refused_other_challenges_allowed(org_fakes, client,
                                                                                               new_client):
    gw = org_fakes
    apples, pears = gw["groups"]["Apples"]["gid"], gw["groups"]["Pears"]["gid"]
    assert link_and_verify(gw["sessions"]["g0a"], apples, "sharedorg").status_code == 200
    assert db.scalar("SELECT org_uid FROM groups WHERE id=?", (apples,)) == 777
    r = gw["sessions"]["g1a"].post(f"/api/groups/{pears}/org/link", json={"url": "sharedorg"})
    assert r.status_code == 409 and r.json()["error"] == "org_taken"
    assert db.scalar("SELECT org_state FROM groups WHERE id=?", (pears,)) == "unlinked"
    # the same org in another challenge is fine
    teacher_login(client)
    make_challenge(client, "teams2", "group", {"group_min": 2, "group_max": 3})
    other_ch = challenges.by_slug("teams2")
    members = [make_student(client, new_client, f"t2{i}", f"T2{i}", 7500 + i) for i in range(2)]
    g2 = groups.create(gw["teacher"], other_ch, "Plums", [m[1] for m in members], members[0][1])
    assert link_and_verify(members[0][0], g2["id"], "sharedorg").status_code == 200
    assert db.scalar("SELECT org_uid FROM groups WHERE id=?", (g2["id"],)) == 777


def test_GR19_two_groups_racing_for_the_same_org_second_verify_is_refused(org_fakes):
    gw = org_fakes
    apples, pears = gw["groups"]["Apples"]["gid"], gw["groups"]["Pears"]["gid"]
    sa, sp = gw["sessions"]["g0a"], gw["sessions"]["g1a"]
    assert sa.post(f"/api/groups/{apples}/org/link", json={"url": "otherorg"}).status_code == 200
    assert sp.post(f"/api/groups/{pears}/org/link", json={"url": "otherorg"}).status_code == 200   # neither verified yet
    assert sa.post(f"/api/groups/{apples}/org/verify", json={}).status_code == 200
    r = sp.post(f"/api/groups/{pears}/org/verify", json={})
    assert r.status_code == 409 and r.json()["error"] == "org_taken"
    assert db.scalar("SELECT count(*) FROM groups WHERE org_uid=888") == 1


def reach_final_review(gw, fake_clock, client):
    run_group_evals(fake_clock, 3)
    to_final_review(fake_clock)
    assert challenges.get(gw["cid"])["state"] == "final_review"
    teacher_login(client)


def test_GR25_adjustment_rules_range_note_final_review_teacher_only_audited(gw, client, fake_clock):
    g0a, g0b = gw["members"]["Apples"]
    assert adjust(client, "teams", g0a, 5).json()["error"] == "only_in_final_review"      # not while the challenge runs
    reach_final_review(gw, fake_clock, client)
    leader = gw["sessions"]["g0a"]
    relogin(leader, "g0a")
    assert adjust(leader, "teams", g0a, 100).status_code == 403                           # teacher only
    assert adjust(client, "teams", g0a, 100.5).json()["error"] == "adjustment_invalid"    # range -100..+100
    assert adjust(client, "teams", g0a, -100.01).json()["error"] == "adjustment_invalid"
    assert adjust(client, "teams", g0a, 5, note="  ").json()["error"] == "adjustment_invalid"   # a note is required
    assert adjust(client, "teams", g0a, 5, note="").json()["error"] in ("adjustment_invalid", "missing_fields")
    assert db.scalar("SELECT count(*) FROM adjustments") == 0
    assert adjust(client, "teams", g0a, 100, note="carried the team").status_code == 200   # both ends are allowed
    assert adjust(client, "teams", g0b, -100, note="absent all week").status_code == 200
    rows = {r["user_id"]: r for r in db.all("SELECT * FROM adjustments")}
    assert rows[g0a]["points"] == 100 and rows[g0b]["points"] == -100 and rows[g0b]["note"] == "absent all week"
    a = db.all("SELECT * FROM audit WHERE action='grade.adjust' ORDER BY id")
    assert len(a) == 2 and a[0]["actor_id"] == gw["teacher"]["id"] and "carried the team" in a[0]["reason"]
    assert client.post("/api/challenges/teams/adjustments", json={"user_id": gw["loner"], "points": 1, "note": "x"}
                       ).status_code == 404                                               # only group members


def test_GR25_adjustment_with_a_non_number_is_a_clean_error(gw, client, fake_clock):
    reach_final_review(gw, fake_clock, client)
    r = adjust(client, "teams", gw["members"]["Apples"][0], "lots")
    assert r.status_code == 400 and r.json()["error"] == "adjustment_invalid"


def test_GR25_member_sees_only_their_own_adjustment(gw, client, fake_clock):
    g0a, g0b = gw["members"]["Apples"]
    reach_final_review(gw, fake_clock, client)
    adjust(client, "teams", g0a, 7, note="good work")
    adjust(client, "teams", g0b, -3, note="late")
    me = gw["sessions"]["g0a"]
    relogin(me, "g0a")
    r = me.get("/api/challenges/teams/adjustments")
    assert r.status_code == 200
    assert [(x["user_id"], x["points"]) for x in r.json()["adjustments"]] == [(g0a, 7.0)]   # not the team-mate's
    other = gw["sessions"]["g1a"]
    relogin(other, "g1a")
    assert other.get("/api/challenges/teams/adjustments").json().get("adjustments", []) == []


def test_GR25_other_students_cannot_read_adjustments(gw, client, fake_clock):
    g0a, _ = gw["members"]["Apples"]
    reach_final_review(gw, fake_clock, client)
    adjust(client, "teams", g0a, 7, note="good work")
    other = gw["sessions"]["g1a"]
    relogin(other, "g1a")
    r = other.get("/api/challenges/teams/adjustments")
    assert r.status_code == 200 and r.json()["adjustments"] == [] and "good work" not in r.text   # not a team-mate's
    assert "good work" not in other.get("/api/challenges/teams/board").text


def test_GR27_grade_export_has_group_members_periods_final_adjustment_grade_bom_and_is_formula_safe(gw, client,
                                                                                                    fake_clock):
    g0a, g0b = gw["members"]["Apples"]
    reach_final_review(gw, fake_clock, client)
    db.run("UPDATE groups SET name='-Pears', name_skel='pears' WHERE id=?", (gw["groups"]["Pears"]["gid"],))
    db.run("UPDATE users SET name='=HYPERLINK(\"http://evil\",\"x\")' WHERE username='g1a'")
    adjust(client, "teams", g0a, 3, note="did the labeling")
    rows = export_csv(client)
    assert list(rows[0].keys()) == ["final_rank", "window_rank", "entrant", "kind", "student_login", "student_name",
                                    "nickname", "member_from", "member_to", "window_official", "window_provisional",
                                    "final_eval_score", "final_state", "final_score", "adjustment",
                                    "adjustment_note", "grade"]
    assert len(rows) == 6                                                           # every member of every group
    final = {r["entrant_id"]: r for r in board.build(gw["cid"])["final"]["rows"]}
    apples = gw["groups"]["Apples"]
    base = final[apples["eid"]]["score"]
    assert base is not None and base > 0
    a = next(r for r in rows if r["student_login"] == "g0a")
    assert a["entrant"] == "Apples" and a["kind"] == "group" and a["member_from"] and a["member_to"] == ""
    assert float(a["final_score"]) == pytest.approx(base) and float(a["adjustment"]) == 3.0
    assert a["adjustment_note"] == "did the labeling"
    assert float(a["grade"]) == pytest.approx(base + 3.0)                           # group final + adjustment
    b = next(r for r in rows if r["student_login"] == "g0b")
    assert b["adjustment"] == "" and float(b["grade"]) == pytest.approx(base)       # no adjustment: grade = group final
    assert a["final_rank"] == str(final[apples["eid"]]["rank"])
    # formula injection: cells starting with = + - @ are defused
    evil_name = next(r for r in rows if r["student_login"] == "g1a")
    assert evil_name["student_name"].startswith("'=")
    assert all(r["entrant"].startswith("'-Pears") for r in rows if r["student_login"] in ("g1a", "g1b"))
    for r in rows:
        for v in r.values():
            assert not v[:1] in ("=", "+", "@", "\t", "\r")


def test_GR27_negative_adjustment_stays_a_number_in_the_export(gw, client, fake_clock):
    _, g0b = gw["members"]["Apples"]
    reach_final_review(gw, fake_clock, client)
    adjust(client, "teams", g0b, -5, note="missed meetings")
    b = next(r for r in export_csv(client) if r["student_login"] == "g0b")
    assert float(b["adjustment"]) == -5.0


def make_copy_pair(gw, client, fake_clock, visibility):
    teacher_login(client)
    set_challenge(client, "teams", visibility=visibility)
    a, p = gw["groups"]["Apples"], gw["groups"]["Pears"]
    db.run("UPDATE commits SET model_hash='m-same' WHERE entrant_id IN (?,?)", (a["eid"], p["eid"]))
    seen_row("m-same", 710000 + a["gid"], sha("a"), seen_at=clock.iso(clock.ts() - 900))
    seen_row("m-same", 710000 + p["gid"], sha("p"))
    run_group_evals(fake_clock, 3)
    teacher_login(client)
    return a, p, by_entrant(board_rows(client, "teams"))


def test_GR28_copying_between_groups_uses_the_tie_break_with_the_group_as_entrant(gw, client, fake_clock):
    a, p, rows = make_copy_pair(gw, client, fake_clock, "public")
    assert rows[a["eid"]]["kind"] == rows[p["eid"]]["kind"] == "group"
    assert "same_as" not in chip_kinds(rows[a["eid"]])                             # the earlier group is the original
    chip = next(c for c in rows[p["eid"]]["chips"] if c["kind"] == "same_as")
    assert chip["entrant_id"] == a["eid"] and chip["rank"] == rows[a["eid"]]["rank"]
    assert rows[a["eid"]]["rank"] < rows[p["eid"]]["rank"]
    kiwis = rows[gw["groups"]["Kiwis"]["eid"]]
    assert "same_as" not in chip_kinds(kiwis)                                      # a different model is not flagged


def test_GR28_private_group_challenge_has_no_tie_break(gw, client, fake_clock):
    a, p, rows = make_copy_pair(gw, client, fake_clock, "private")
    assert "same_as" not in chip_kinds(rows[p["eid"]]) and rows[p["eid"]]["rank"] == rows[a["eid"]]["rank"]


def test_GR29_group_in_one_challenge_individual_in_another_is_allowed(gw, client, new_client, monkeypatch):
    fx = gw["fx"]
    me = gw["sessions"]["g0a"]
    uid = gw["members"]["Apples"][0]
    teacher_login(client)
    solo = make_challenge(client, "solo", "individual")
    db.run("UPDATE challenges SET state='open', start_at=? WHERE id=?", (clock.iso(), solo))
    assert me.post("/api/challenges/teams/join", json={}).json()["error"] == "group_mode_join_via_group"
    r = me.post("/api/challenges/solo/join", json={})
    assert r.status_code == 201 and r.json()["entrant"]["kind"] == "user"
    mine_a = me.get("/api/challenges/teams/me").json()
    mine_b = me.get("/api/challenges/solo/me").json()
    assert mine_a["entrant"]["kind"] == "group" and mine_a["group"]["name"] == "Apples" and mine_a["is_leader"]
    assert mine_b["entrant"]["kind"] == "user" and mine_b["group"] is None
    fx.push("g0a", "master", sha("3"))
    assert commit_to(me, "solo", sha("3")).status_code == 202                       # commits in B ...
    drain()
    eb = entrants.for_user(solo, uid)
    assert db.scalar("SELECT state FROM commits WHERE entrant_id=?", (eb["id"],)) == "active"
    ea = gw["groups"]["Apples"]["eid"]
    assert db.scalar("SELECT count(*) FROM commits WHERE entrant_id=?", (ea,)) == 1  # ... never touch A's group entrant
    assert db.scalar("SELECT count(*) FROM commits WHERE challenge_id=?", (solo,)) == 1
    # leaving the group in A does not touch the individual entry in B
    client.post(f"/api/groups/{gw['groups']['Apples']['gid']}/remove-member", json={"user_id": uid, "reason": "x"})
    assert entrants.for_user(gw["cid"], uid) is None
    assert entrants.for_user(solo, uid)["status"] == "active"
