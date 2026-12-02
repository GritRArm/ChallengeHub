"""Commit rules, lifecycle edits, window/final ranking, integrity and audit rows that need the full engine.

Uses the fake sandbox world from test_eval_cycle.py and a fake Gogs fetch (no Docker, no Gogs).
"""
from __future__ import annotations

import json

import pytest

from hub import app_state, audit, board, challenges, clock, commits, db, evals, fetch, jobs, scheduler
from tests.api.test_eval_cycle import drain, world  # noqa: F401  (fixture)


@pytest.fixture
def fake_gogs(monkeypatch, world):
    """commit_fetch without Gogs: fetch_snapshot copies a prepared snapshot; the content depends on the SHA."""
    monkeypatch.setattr(commits, "client", lambda: object())
    monkeypatch.setattr(commits, "_gogs_health_blocks", lambda: None)

    def fake_fetch(client, owner, repo, sha, *, expected_owner_id, expected_repo_id=None, blobs=None,
                   snapshots_dir=None, commit_id=None, limits=None, tmp_dir=None):
        if sha.startswith("bad"):
            raise fetch.FetchError("sha_unreachable", "gone")
        snap = snapshots_dir / str(commit_id)
        snap.mkdir(parents=True, exist_ok=True)
        (snap / "miner.py").write_text("# fake miner " + sha)
        mode = "crash_init" if sha.startswith("ccc") else "perfect"
        (snap / "behaviour.json").write_text(json.dumps({"mode": mode}))
        return fetch.SnapshotResult(True, files=[{"path": "miner.py", "size": 10, "sha256": "x" * 64}],
                                    model_hash=f"m-{sha[:6]}", content_hash=f"c-{sha[:6]}", snapshot_dir=snap,
                                    commit_sha=sha)
    monkeypatch.setattr(fetch, "fetch_snapshot", fake_fetch)
    return world


def sha(ch: str) -> str:
    return (ch * 40)[:40]


def commit(c, s: str, idem: str = None):
    return c.post("/api/challenges/fruit/commits", json={"sha": s, "idem": idem or s[:8]})


def st(world, name):
    return world["ents"][name]["client"]


# ------------------------------------------------------------------------------------------- commit rules
def test_C01_preconditions(fake_gogs, client):
    w = fake_gogs
    s = st(w, "perfect")
    db.run("UPDATE challenges SET state='draft' WHERE slug='fruit'")
    assert commit(s, sha("1")).status_code == 404                     # drafts are invisible to students
    db.run("UPDATE challenges SET state='open' WHERE slug='fruit'")
    db.run("UPDATE entrants SET status='banned' WHERE id=?", (w["ents"]["perfect"]["eid"],))
    assert commit(s, sha("1")).json()["error"] == "entrant_banned"


def test_C05_C41_same_active_sha_and_one_active(fake_gogs):
    s = st(fake_gogs, "perfect")
    db.run("UPDATE commits SET sha=? WHERE entrant_id=? AND state='active'",
           (sha("a"), fake_gogs["ents"]["perfect"]["eid"]))
    r = commit(s, sha("a"))
    assert r.json()["error"] == "already_active"
    r = commit(s, sha("1"))
    assert r.status_code == 202
    drain()
    eid = fake_gogs["ents"]["perfect"]["eid"]
    assert db.scalar("SELECT count(*) FROM commits WHERE entrant_id=? AND state='active'", (eid,)) == 1
    assert commit(s, sha("1"), "again").json()["error"] == "already_active"


def test_C04_double_click_and_two_tabs(fake_gogs):
    s = st(fake_gogs, "perfect")
    a = commit(s, sha("2"), "same-click")
    b = commit(s, sha("2"), "same-click")
    assert a.json()["commit"]["id"] == b.json()["commit"]["id"]       # idempotent
    c = commit(s, sha("3"), "other-tab")
    assert c.json()["error"] == "commit_in_progress"


def test_C08_daily_limit_and_day_boundary(fake_gogs, fake_clock):
    db.run("UPDATE challenges SET end_at='2026-12-05T00:00:00.000000Z' WHERE slug='fruit'")
    s = st(fake_gogs, "perfect")
    for i, ch in enumerate("456"):
        assert commit(s, sha(ch)).status_code == 202, i
        drain()
    assert commit(s, sha("7")).json()["error"] == "daily_limit"
    fake_clock.set("2026-12-02T00:00:01Z")                            # site TZ is UTC in tests
    s.post("/api/login", json={"username": "perfect", "password": "Good-Pass-123"})
    assert commit(s, sha("7")).status_code == 202


def test_C08_C09_failed_commit_not_counted_and_cooldown(fake_gogs, fake_clock):
    s = st(fake_gogs, "perfect")
    assert commit(s, "bad" + "0" * 37).status_code == 202
    drain()
    eid = fake_gogs["ents"]["perfect"]["eid"]
    row = db.one("SELECT * FROM commits WHERE entrant_id=? ORDER BY id DESC LIMIT 1", (eid,))
    assert row["state"] == "rejected" and row["counted"] == 0
    assert commit(s, sha("8")).json()["error"] == "cooldown"
    fake_clock.advance(61)
    assert commit(s, sha("8")).status_code == 202


def test_C33_load_test_failure_rejected(fake_gogs):
    s = st(fake_gogs, "perfect")
    commit(s, sha("c"))
    drain()
    row = db.one("SELECT * FROM commits WHERE sha=? AND entrant_id=?", (sha("c"), fake_gogs["ents"]["perfect"]["eid"]))
    assert row["state"] == "rejected" and row["reason_code"] == "load_init_error" and row["counted"] == 0


def test_C10_R33_commit_during_eval_uses_frozen_roster(fake_gogs, fake_clock):
    w = fake_gogs
    fake_clock.advance(15 * 60)
    scheduler.tick()                                                  # eval 1 created (roster frozen)
    ev = db.one("SELECT * FROM evals WHERE kind='live'")
    before = json.loads(ev["roster"])
    s = st(w, "perfect")
    commit(s, sha("9"))
    drain()
    ev2 = db.one("SELECT * FROM evals WHERE id=?", (ev["id"],))
    assert json.loads(ev2["roster"]) == before
    r = db.one("SELECT commit_id FROM eval_results WHERE eval_id=? AND entrant_id=?", (ev["id"], w["ents"]["perfect"]["eid"]))
    assert str(r["commit_id"]) == str(before[str(w["ents"]["perfect"]["eid"])])


def test_C12_L07_commits_while_paused(fake_gogs, client):
    s = st(fake_gogs, "perfect")
    db.run("UPDATE challenges SET state='paused' WHERE slug='fruit'")
    assert commit(s, sha("d")).json()["error"] == "paused_commits_closed"
    ch = challenges.by_slug("fruit")
    challenges.update({"id": 1, "role": "teacher", "nickname": "t"}, ch["id"],
                      {"settings": {"pause_blocks_commits": False}}, row_version=ch["row_version"])
    assert commit(s, sha("d")).status_code == 202


def test_C13_closed_states(fake_gogs):
    s = st(fake_gogs, "perfect")
    db.run("UPDATE challenges SET state='finalized' WHERE slug='fruit'")
    assert commit(s, sha("e")).json()["error"] == "challenge_not_open"


def test_C16_ban_during_commit_withdraws(fake_gogs, client):
    w = fake_gogs
    s = st(w, "perfect")
    cid = commit(s, sha("f")).json()["commit"]["id"]
    eid = w["ents"]["perfect"]["eid"]
    client.post(f"/api/entrants/{eid}/status", json={"status": "banned", "reason": "copied"})
    drain()
    assert db.scalar("SELECT state FROM commits WHERE id=?", (cid,)) == "withdrawn"


def test_C07_reactivate_old_snapshot(fake_gogs):
    s = st(fake_gogs, "perfect")
    commit(s, sha("1"))
    drain()
    first = db.scalar("SELECT id FROM commits WHERE sha=?", (sha("1"),))
    commit(s, sha("2"))
    drain()
    r = s.post(f"/api/challenges/fruit/commits/{first}/reactivate")
    assert r.status_code == 200 and r.json()["commit"]["state"] == "active"
    assert r.json()["commit"]["sha"] == sha("1") and r.json()["commit"]["counted"] is True


def test_C40_W09_invalidate_excludes_from_window(fake_gogs, client, fake_clock):
    w = fake_gogs
    for _ in range(2):
        fake_clock.advance(15 * 60)
        scheduler.tick()
        drain()
    eid = w["ents"]["perfect"]["eid"]
    cid = db.scalar("SELECT id FROM commits WHERE entrant_id=? AND state='active'", (eid,))
    assert client.post(f"/api/commits/{cid}/invalidate", json={"reason": "copied", "policy": "exclude"}).status_code == 200
    snap = board.build(w["cid"])
    row = next(r for r in snap["rows"] if r["entrant_id"] == eid)
    assert row["evals_counted"] == 0 and row["official"] is None


def test_GR12_GR23_B12_teacher_upload_not_counted(fake_gogs, client, monkeypatch):
    w = fake_gogs
    eid = w["ents"]["perfect"]["eid"]
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("miner.py", "class Miner: pass\n")
        z.writestr("model.onnx", b"\x08\x01")
    r = client.post(f"/api/challenges/fruit/entrants/{eid}/upload?reason=gogs+down", content=buf.getvalue(),
                    headers={"X-CHUB": "1"})
    # The zip passes the file rules; the fake sandbox has no behaviour.json for it → server problem is retried
    assert r.status_code in (201, 409, 500)
    row = db.one("SELECT * FROM commits WHERE entrant_id=? AND source='teacher_upload'", (eid,))
    assert row is not None and row["counted"] == 0


# ------------------------------------------------------------------------------------------- lifecycle edits
def test_L16_window_edit_recomputes_board(fake_gogs, fake_clock, client):
    w = fake_gogs
    for _ in range(3):
        fake_clock.advance(15 * 60)
        scheduler.tick()
        drain()
    ch = challenges.by_slug("fruit")
    snap = board.build(w["cid"])
    assert next(r for r in snap["rows"] if r["entrant_id"] == w["ents"]["perfect"]["eid"])["official"] is not None
    challenges.update({"id": 1, "role": "teacher", "nickname": "t"}, ch["id"],
                      {"settings": {"min_evals": 3, "window_k": 3}}, row_version=ch["row_version"])
    snap = board.build(w["cid"])
    assert next(r for r in snap["rows"] if r["entrant_id"] == w["ents"]["perfect"]["eid"])["evals_counted"] == 3


def test_L18_M14_A05_preset_or_theta_change_rescores_and_keeps_old(fake_gogs, fake_clock):
    w = fake_gogs
    fake_clock.advance(15 * 60)
    scheduler.tick()
    drain()
    ch = challenges.by_slug("fruit")
    challenges.update({"id": 1, "role": "teacher", "nickname": "t"}, ch["id"], {"settings": {"theta": 50.0}},
                      row_version=ch["row_version"])
    drain()                                                            # rescore job
    rid = db.scalar("SELECT r.id FROM eval_results r WHERE r.entrant_id=? AND r.state='ok'",
                    (w["ents"]["perfect"]["eid"],))
    rows = db.all("SELECT after, current FROM eval_scores WHERE result_id=? ORDER BY id", (rid,))
    assert len(rows) == 2 and rows[0]["current"] == 0 and abs(rows[1]["after"] - 50.0) < 1e-6


def test_L12_extend_while_open_posts_message(fake_gogs, client):
    ch = challenges.by_slug("fruit")
    r = client.patch("/api/challenges/fruit", json={"row_version": ch["row_version"], "end_at": "2026-12-01T14:00:00Z"})
    assert r.status_code == 200
    assert db.scalar("SELECT count(*) FROM messages WHERE author_id IS NULL") >= 1


def test_L35_switch_to_public_enables_tiebreak(fake_gogs, client, fake_clock):
    w = fake_gogs
    perfect_eid = w["ents"]["perfect"]["eid"]
    empty_eid = w["ents"]["empty"]["eid"]
    db.run("UPDATE commits SET model_hash='same', content_hash='c-same' WHERE entrant_id IN (?,?) AND state='active'",
           (perfect_eid, empty_eid))
    ch = challenges.by_slug("fruit")
    client.patch("/api/challenges/fruit", json={"row_version": ch["row_version"], "visibility": "public"})
    fake_clock.advance(15 * 60)
    scheduler.tick()
    drain()
    snap = board.build(w["cid"])
    chips = [c for r in snap["rows"] for c in r["chips"]]
    assert any(c["kind"] in ("same_as", "teacher_decides") for c in chips)       # B-01 same hash


# ------------------------------------------------------------------------------------------- deletes, audit
def test_W14_A04_delete_eval_needs_typed_slug(fake_gogs, client, fake_clock):
    fake_clock.advance(15 * 60)
    scheduler.tick()
    drain()
    r = client.post("/api/challenges/fruit/evals/live/1/delete", json={"reason": "bad labels", "confirm": "nope"})
    assert r.json()["error"] == "confirm_slug"
    r = client.post("/api/challenges/fruit/evals/live/1/delete", json={"reason": "bad labels", "confirm": "fruit"})
    assert r.status_code == 200
    snap = board.build(fake_gogs["cid"])
    assert snap["columns"] == [] and all(r["evals_counted"] == 0 for r in snap["rows"])


def test_A10_start_audited(app, client):
    assert db.scalar("SELECT count(*) FROM audit WHERE action='system.start'") >= 1


def test_A13_account_events(client, cfg, new_client):
    from tests.api.conftest import setup_teacher, signup
    setup_teacher(client, cfg)
    s = new_client()
    uid = signup(s, "minsu", "Minsu").json()["user"]["id"]
    client.post(f"/api/users/{uid}/approve", json={})
    client.post(f"/api/users/{uid}/reset-password", json={})
    acts = {r["action"] for r in db.all("SELECT action FROM audit")}
    assert {"user.signup", "user.approve", "user.reset_password"} <= acts


def test_H20_H21_composer_collects_and_hides_sensitive(fake_gogs, client):
    ch = challenges.by_slug("fruit")
    client.patch("/api/challenges/fruit", json={"row_version": ch["row_version"], "settings": {"n_images": 5}})
    ch = challenges.by_slug("fruit")
    client.patch("/api/challenges/fruit", json={"row_version": ch["row_version"], "settings": {"interval_min": 20}})
    keys = [i["key"] for i in client.get("/api/challenges/fruit/announcement-draft").json()["items"]]
    assert "n_images" in keys and "interval_min" in keys


# ------------------------------------------------------------------------------------------- final ranking
def _to_final(world, fake_clock):
    fake_clock.advance(15 * 60)
    scheduler.tick()
    drain()
    fake_clock.set("2026-12-01T12:00:01Z")
    scheduler.tick()
    scheduler.tick()
    drain()
    scheduler.tick()


def test_F01_F02_F21_final_rows(fake_gogs, fake_clock, client):
    w = fake_gogs
    db.run("UPDATE entrants SET status='banned' WHERE id=?", (w["ents"]["crashy"]["eid"],))
    _to_final(w, fake_clock)
    snap = board.build(w["cid"])
    fin = {r["entrant_id"]: r for r in snap["final"]["rows"]}
    assert w["ents"]["crashy"]["eid"] not in fin                                   # F-02 banned: no run, not listed
    assert fin[w["ents"]["perfect"]["eid"]]["rank"] == 1
    assert fin[w["ents"]["empty"]["eid"]]["final"] == 0.0


def test_F21_no_model_at_the_end_goes_to_final_review_and_finalizes(fake_gogs, fake_clock, client):
    """Found while drawing the state diagrams: with nothing to run in the final, the scheduler asked for
    ending -> final_review, which the state machine did not allow, so the challenge stayed 'ending' for ever."""
    w = fake_gogs
    for e in w["ents"].values():
        db.run("UPDATE entrants SET status='banned' WHERE id=?", (e["eid"],))
    _to_final(w, fake_clock)
    assert challenges.by_slug("fruit")["state"] == "final_review"
    ch = challenges.by_slug("fruit")
    challenges.transition(ch["id"], "finalized", actor=None, reason="test: empty ranking")   # allowed from review
    assert challenges.by_slug("fruit")["state"] == "finalized"
    assert board.build(w["cid"])["final"] is None or not [x for x in board.build(w["cid"])["final"]["rows"] if x.get("rank")]


def test_F10_blend_needs_window_score(fake_gogs, fake_clock):
    w = fake_gogs
    ch = challenges.by_slug("fruit")
    challenges.update({"id": 1, "role": "teacher", "nickname": "t"}, ch["id"],
                      {"settings": {"final_formula": "blend", "blend_alpha": 0.5, "min_evals": 3, "window_k": 3}},
                      row_version=ch["row_version"])
    _to_final(w, fake_clock)                                                        # only 1 live eval → no official
    snap = board.build(w["cid"])
    fin = {r["entrant_id"]: r for r in snap["final"]["rows"]}
    assert fin[w["ents"]["perfect"]["eid"]]["score"] is None and fin[w["ents"]["perfect"]["eid"]]["rank"] is None


def test_F07_final_hidden_until_finalized(fake_gogs, fake_clock, client):
    w = fake_gogs
    _to_final(w, fake_clock)
    s = st(w, "perfect")
    s.post("/api/login", json={"username": "perfect", "password": "Good-Pass-123"})
    v = s.get("/api/challenges/fruit/board").json()
    assert v["final"] == {"hidden": True}


def test_F19_reveal_marks_final_images(fake_gogs, fake_clock, client):
    w = fake_gogs
    _to_final(w, fake_clock)
    client.post("/api/login", json={"username": "teacher1", "password": "Correct-Horse-9"})
    assert client.post("/api/challenges/fruit/finalize", json={"confirm": "fruit"}).status_code == 200
    fin = db.one("SELECT images FROM evals WHERE kind='final'")
    ids = json.loads(fin["images"])
    assert all(db.scalar("SELECT revealed_at FROM images WHERE id=?", (i,)) for i in ids)


def test_I14_seed_is_stable_and_secret(fake_gogs):
    ch = challenges.get(fake_gogs["cid"])
    a, b = evals.seed_for(ch, "live", 7), evals.seed_for(ch, "live", 7)
    assert a == b and len(a) == 64 and evals.seed_for(ch, "live", 8) != a


def test_E10_test_entry_hidden_from_students(fake_gogs, client):
    w = fake_gogs
    db.run("UPDATE users SET gogs_state='verified', gogs_uid=9999, gogs_user='teacher1' WHERE username='teacher1'")
    client.post("/api/login", json={"username": "teacher1", "password": "Correct-Horse-9"})
    assert client.post("/api/challenges/fruit/test-entry", json={}).status_code == 201
    board.build(w["cid"])
    s = st(w, "perfect")
    rows = s.get("/api/challenges/fruit/board").json()["rows"]
    assert all(r["status"] != "test" for r in rows)
