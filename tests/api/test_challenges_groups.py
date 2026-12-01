"""Challenge lifecycle (L-xx without the scheduler), enrollment (E-xx), groups (GR-xx), settings audit (A-xx)."""
from __future__ import annotations

from hub import audit, challenges, clock, db
from tests.api.conftest import setup_teacher, signup

PW = "Correct-Horse-9"


def make_student(client, new_client, username, nickname, *, cohort=None, verified=True, gogs_uid=None):
    s = new_client()
    uid = signup(s, username, nickname).json()["user"]["id"]
    client.post(f"/api/users/{uid}/approve", json={})
    if verified:
        db.run("UPDATE users SET gogs_state='verified', gogs_uid=?, gogs_user=?, cohort=? WHERE id=?",
               (gogs_uid or 1000 + uid, username, cohort, uid))
    return s, uid


def new_challenge(client, slug="fruit-2026", mode="individual"):
    r = client.post("/api/challenges", json={"slug": slug, "title": "Fruit Detect 2026"})
    assert r.status_code == 201, r.text
    ch = r.json()["challenge"]
    patch = {"row_version": ch["row_version"], "classes": ["apple", "banana", "orange"],
             "end_at": "2026-12-20T09:00:00Z", "mode": mode}
    r = client.patch(f"/api/challenges/{slug}", json=patch)
    assert r.status_code == 200, r.text
    return r.json()["challenge"]


def force_state(slug, state):
    db.run("UPDATE challenges SET state=? WHERE slug=?", (state, slug))


# ------------------------------------------------------------------------------------------- settings
def test_A02_settings_change_is_one_batch_and_composer_collects(client, cfg):
    setup_teacher(client, cfg)
    ch = new_challenge(client)
    r = client.patch("/api/challenges/fruit-2026", json={"row_version": ch["row_version"],
                                                         "settings": {"n_images": 30, "interval_min": 20}})
    assert r.status_code == 200
    rows = db.all("SELECT batch_id FROM audit WHERE action='challenge.setting' AND object_id=?", (str(ch["id"]),))
    batches = {r["batch_id"] for r in rows}
    assert len(batches) >= 2                      # create-time patch + this one
    draft = client.get("/api/challenges/fruit-2026/announcement-draft").json()["items"]
    keys = [i["key"] for i in draft]
    assert "n_images" in keys and "interval_min" in keys


def test_H19_announce_marks_rows_cancel_keeps_them(client, cfg):
    setup_teacher(client, cfg)
    ch = new_challenge(client)
    client.patch("/api/challenges/fruit-2026", json={"row_version": ch["row_version"], "settings": {"n_images": 30}})
    items = client.get("/api/challenges/fruit-2026/announcement-draft").json()["items"]
    assert items                                                                   # cancel = nothing posted
    ids = [i["audit_id"] for i in items]
    r = client.post("/api/challenges/fruit-2026/announce", json={"text": "Images per eval: 50 → 30", "audit_ids": ids})
    assert r.status_code == 200
    assert client.get("/api/challenges/fruit-2026/announcement-draft").json()["items"] == []


def test_L33_row_version_conflict(client, cfg):
    setup_teacher(client, cfg)
    ch = new_challenge(client)
    r = client.patch("/api/challenges/fruit-2026", json={"row_version": ch["row_version"] - 1, "title": "X"})
    assert r.status_code == 409 and r.json()["error"] == "changed_reload"


def test_M06_theta_below_empty_model_blocked(client, cfg):
    setup_teacher(client, cfg)
    ch = new_challenge(client)
    r = client.patch("/api/challenges/fruit-2026", json={"row_version": ch["row_version"], "settings": {"theta": 36.25}})
    assert r.json()["error"] == "theta_below_empty_model" and r.json()["minimum"] == 40.0
    rv = challenges.by_slug("fruit-2026")["row_version"]
    r = client.patch("/api/challenges/fruit-2026", json={"row_version": rv, "settings": {
        "weights": {"map50": 1.0}, "theta": 10.0}})
    assert r.status_code == 200                                                   # no FP pillar → empty model raw 0


def test_M09_weights_must_sum_to_one(client, cfg):
    setup_teacher(client, cfg)
    ch = new_challenge(client)
    r = client.patch("/api/challenges/fruit-2026", json={"row_version": ch["row_version"],
                                                         "settings": {"weights": {"map50": 0.7, "fp": 0.4}}})
    assert r.json()["error"] == "setting_weights_sum"


def test_W02_min_evals_cannot_exceed_window(client, cfg):
    setup_teacher(client, cfg)
    ch = new_challenge(client)
    r = client.patch("/api/challenges/fruit-2026", json={"row_version": ch["row_version"],
                                                         "settings": {"min_evals": 40, "window_k": 30}})
    assert r.json()["error"] == "min_evals_gt_window"


def test_L03_end_before_start_rejected(client, cfg):
    setup_teacher(client, cfg)
    ch = new_challenge(client)
    r = client.patch("/api/challenges/fruit-2026", json={"row_version": ch["row_version"],
                                                         "start_at": "2026-12-21T00:00:00Z"})
    assert r.json()["error"] == "end_before_start"


def test_I17_GR01_classes_and_mode_frozen_after_open(client, cfg):
    setup_teacher(client, cfg)
    ch = new_challenge(client)
    force_state("fruit-2026", "open")
    rv = challenges.by_slug("fruit-2026")["row_version"]
    r = client.patch("/api/challenges/fruit-2026", json={"row_version": rv, "classes": ["a"]})
    assert r.json()["error"] == "frozen_after_open"
    r = client.patch("/api/challenges/fruit-2026", json={"row_version": rv, "mode": "group"})
    assert r.json()["error"] == "frozen_after_open"


def test_L05_start_frozen_and_end_must_stay_ahead(client, cfg, fake_clock):
    setup_teacher(client, cfg)
    new_challenge(client)
    force_state("fruit-2026", "open")
    rv = challenges.by_slug("fruit-2026")["row_version"]
    assert client.patch("/api/challenges/fruit-2026", json={"row_version": rv, "start_at": "2026-12-02T00:00:00Z"}
                         ).json()["error"] == "frozen_after_open"
    too_soon = clock.iso(clock.ts() + 60)
    assert client.patch("/api/challenges/fruit-2026", json={"row_version": rv, "end_at": too_soon}
                        ).json()["error"] == "end_too_soon"


def test_L17_score_change_bumps_config_version_and_queues_rescore(client, cfg):
    setup_teacher(client, cfg)
    new_challenge(client)
    force_state("fruit-2026", "open")
    ch = challenges.by_slug("fruit-2026")
    r = client.patch("/api/challenges/fruit-2026", json={"row_version": ch["row_version"], "settings": {"theta": 45.0}})
    assert r.json()["challenge"]["score_config_version"] == ch["score_config_version"] + 1
    assert db.scalar("SELECT count(*) FROM jobs WHERE kind='rescore_challenge'") == 1


# ------------------------------------------------------------------------------------------- lifecycle
def test_L01_open_blocked_with_problems(client, cfg):
    setup_teacher(client, cfg)
    new_challenge(client)
    r = client.post("/api/challenges/fruit-2026/open", json={})
    assert r.status_code == 409 and r.json()["error"] == "cannot_open"
    assert "sandbox_not_ready" in r.json()["problems"]


def test_L09_pause_resume_rules_and_extend(client, cfg, fake_clock):
    setup_teacher(client, cfg)
    ch = new_challenge(client)
    client.patch("/api/challenges/fruit-2026", json={"row_version": ch["row_version"],
                                                     "settings": {"extend_on_pause": True}})
    force_state("fruit-2026", "open")
    assert client.post("/api/challenges/fruit-2026/resume", json={}).json()["error"] == "bad_transition"
    assert client.post("/api/challenges/fruit-2026/pause", json={}).status_code == 200
    end0 = challenges.by_slug("fruit-2026")["end_at"]
    fake_clock.advance(3600)
    assert client.post("/api/challenges/fruit-2026/resume", json={}).status_code == 200
    end1 = challenges.by_slug("fruit-2026")["end_at"]
    assert clock.to_ts(end1) - clock.to_ts(end0) == 3600                          # L-08
    force_state("fruit-2026", "ending")
    assert client.post("/api/challenges/fruit-2026/pause", json={}).json()["error"] == "bad_transition"


def test_L10_stop_now_needs_typed_slug(client, cfg):
    setup_teacher(client, cfg)
    new_challenge(client)
    force_state("fruit-2026", "open")
    r = client.post("/api/challenges/fruit-2026/stop", json={"reason": "done early", "confirm": "nope"})
    assert r.json()["error"] == "confirm_slug"
    r = client.post("/api/challenges/fruit-2026/stop", json={"reason": "done early", "confirm": "fruit-2026"})
    assert r.json()["challenge"]["state"] == "ending"


def test_L34_back_to_draft_only_without_commits(client, cfg, new_client):
    setup_teacher(client, cfg)
    new_challenge(client)
    force_state("fruit-2026", "open")
    assert client.post("/api/challenges/fruit-2026/draft", json={}).status_code == 200
    force_state("fruit-2026", "open")
    _, uid = make_student(client, new_client, "minsu", "Minsu")
    ch = challenges.by_slug("fruit-2026")
    eid = db.insert("INSERT INTO entrants(challenge_id, kind, user_id, joined_at) VALUES(?, 'user', ?, ?)",
                    (ch["id"], uid, clock.iso()))
    db.insert("INSERT INTO commits(challenge_id, entrant_id, sha, state, requested_at) VALUES(?,?,?,?,?)",
              (ch["id"], eid, "a" * 40, "active", clock.iso()))
    assert client.post("/api/challenges/fruit-2026/draft", json={}).json()["error"] == "has_commits"


def test_L14_F13_F14_finalize_reopen(client, cfg, fake_clock):
    setup_teacher(client, cfg)
    new_challenge(client)
    force_state("fruit-2026", "final_review")
    r = client.post("/api/challenges/fruit-2026/finalize", json={"confirm": "fruit-2026"})
    assert r.json()["challenge"]["state"] == "finalized"
    assert client.post("/api/challenges/fruit-2026/finalize", json={"confirm": "fruit-2026"}).status_code == 200
    r = client.post("/api/challenges/fruit-2026/reopen", json={"end_at": clock.iso(clock.ts() + 86400),
                                                               "reason": "label fix", "confirm": "fruit-2026"})
    assert r.json()["challenge"]["state"] == "open"
    states = [r["to_state"] for r in db.all("SELECT to_state FROM challenge_state_log ORDER BY id")]
    assert states[-2:] == ["final_review", "open"]


def test_draft_hidden_from_students(client, cfg, new_client):
    setup_teacher(client, cfg)
    new_challenge(client)
    s, _ = make_student(client, new_client, "minsu", "Minsu")
    assert s.get("/api/challenges/fruit-2026").status_code == 404
    assert s.get("/api/challenges").json()["challenges"] == []


# ------------------------------------------------------------------------------------------- enrollment
def test_E01_E09_join_rules(client, cfg, new_client):
    setup_teacher(client, cfg)
    new_challenge(client)
    force_state("fruit-2026", "open")
    s, uid = make_student(client, new_client, "minsu", "Minsu")
    assert s.post("/api/challenges/fruit-2026/join", json={}).status_code == 201
    assert s.post("/api/challenges/fruit-2026/join", json={}).json()["error"] == "already_joined"
    v, vid = make_student(client, new_client, "senior", "Senior")
    client.post(f"/api/users/{vid}/role", json={"role": "validator"})
    assert v.post("/api/challenges/fruit-2026/join", json={}).status_code == 403            # E-09
    n, _ = make_student(client, new_client, "noverify", "NoVerify", verified=False)
    assert n.post("/api/challenges/fruit-2026/join", json={}).json()["error"] == "gogs_not_verified"


def test_E02_E03_filter_and_closed(client, cfg, new_client):
    setup_teacher(client, cfg)
    ch = new_challenge(client)
    client.patch("/api/challenges/fruit-2026", json={"row_version": ch["row_version"] + 0 if False else
                                                     challenges.by_slug("fruit-2026")["row_version"],
                                                     "settings": {"join_filter": {"cohorts": [2025], "class_ids": []}}})
    force_state("fruit-2026", "open")
    s, _ = make_student(client, new_client, "minsu", "Minsu", cohort=2024)
    assert s.post("/api/challenges/fruit-2026/join", json={}).json()["error"] == "join_filter"
    rv = challenges.by_slug("fruit-2026")["row_version"]
    client.patch("/api/challenges/fruit-2026", json={"row_version": rv, "settings": {"join_open": False,
                                                     "join_filter": {"cohorts": [], "class_ids": []}}})
    assert s.post("/api/challenges/fruit-2026/join", json={}).json()["error"] == "join_closed"
    _, uid = make_student(client, new_client, "late", "Late")
    assert client.post("/api/challenges/fruit-2026/entrants", json={"user_id": uid}).status_code == 201   # E-03


def test_E06_leave_only_before_first_commit(client, cfg, new_client):
    setup_teacher(client, cfg)
    new_challenge(client)
    force_state("fruit-2026", "open")
    s, uid = make_student(client, new_client, "minsu", "Minsu")
    eid = s.post("/api/challenges/fruit-2026/join", json={}).json()["entrant"]["id"]
    db.insert("INSERT INTO commits(challenge_id, entrant_id, sha, state, requested_at) VALUES(?,?,?,?,?)",
              (challenges.by_slug("fruit-2026")["id"], eid, "b" * 40, "active", clock.iso()))
    assert s.post("/api/challenges/fruit-2026/leave", json={}).json()["error"] == "ask_teacher_to_leave"


def test_E11_ban_withdraws_active_commit(client, cfg, new_client):
    setup_teacher(client, cfg)
    new_challenge(client)
    force_state("fruit-2026", "open")
    s, uid = make_student(client, new_client, "minsu", "Minsu")
    eid = s.post("/api/challenges/fruit-2026/join", json={}).json()["entrant"]["id"]
    db.insert("INSERT INTO commits(challenge_id, entrant_id, sha, state, requested_at) VALUES(?,?,?,?,?)",
              (challenges.by_slug("fruit-2026")["id"], eid, "c" * 40, "active", clock.iso()))
    assert client.post(f"/api/entrants/{eid}/status", json={"status": "banned"}).json()["error"] == "reason_required"
    client.post(f"/api/entrants/{eid}/status", json={"status": "banned", "reason": "copied"})
    assert db.scalar("SELECT state FROM commits WHERE entrant_id=?", (eid,)) == "withdrawn"


# ------------------------------------------------------------------------------------------- groups
def test_GR02_GR03_GR26_teacher_creates_group(client, cfg, new_client):
    setup_teacher(client, cfg)
    new_challenge(client, mode="group")
    ids = [make_student(client, new_client, f"stu{i}", f"Stu{i}")[1] for i in range(5)]
    r = client.post("/api/challenges/fruit-2026/groups", json={"name": "Apples", "members": ids[:1]})
    assert r.json()["error"] == "group_size"                                                   # GR-03 (min 2)
    r = client.post("/api/challenges/fruit-2026/groups", json={"name": "Apples", "members": ids[:3],
                                                               "leader": ids[1]})
    assert r.status_code == 201
    r = client.post("/api/challenges/fruit-2026/groups", json={"name": "Pears", "members": [ids[0], ids[3]]})
    assert r.json()["error"] == "already_in_group"                                             # GR-02
    _, vid = make_student(client, new_client, "senior", "Senior")
    client.post(f"/api/users/{vid}/role", json={"role": "validator"})
    r = client.post("/api/challenges/fruit-2026/groups", json={"name": "Pears", "members": [ids[3], vid]})
    assert r.json()["error"] == "validators_cannot_join"                                       # GR-26
    assert db.scalar("SELECT count(*) FROM channels WHERE kind='group'") == 1                  # GR-24


def test_GR05_auto_balance_is_seeded_and_mixes_classes(client, cfg, new_client):
    setup_teacher(client, cfg)
    new_challenge(client, mode="group")
    for i in range(9):
        make_student(client, new_client, f"stu{i}", f"Stu{i}", cohort=2024 + i % 3)
    a = client.post("/api/challenges/fruit-2026/groups/auto", json={"size": 3, "seed": 7, "preview": True}).json()
    b = client.post("/api/challenges/fruit-2026/groups/auto", json={"size": 3, "seed": 7, "preview": True}).json()
    assert a == b and len(a["groups"]) == 3
    for g in a["groups"]:
        cohorts = {db.scalar("SELECT cohort FROM users WHERE id=?", (m["id"],)) for m in g}
        assert len(cohorts) == 3
    client.post("/api/challenges/fruit-2026/groups/auto", json={"size": 3, "seed": 7, "preview": False})
    assert db.scalar("SELECT count(*) FROM groups WHERE status='approved'") == 3


def test_GR06_csv_all_or_nothing(client, cfg, new_client):
    setup_teacher(client, cfg)
    new_challenge(client, mode="group")
    for i in range(4):
        make_student(client, new_client, f"stu{i}", f"Stu{i}")
    bad = "group,login,leader\nA,stu0,yes\nA,stu1,\nB,stu2,\nB,ghost,\n"
    r = client.post("/api/challenges/fruit-2026/groups/import", json={"csv": bad}).json()
    assert r["ok"] is False and db.scalar("SELECT count(*) FROM groups") == 0
    good = "﻿group,login,leader\nApples,stu0,yes\nApples,stu1,\nPears,stu2,yes\nPears,stu3,\n"
    r = client.post("/api/challenges/fruit-2026/groups/import", json={"csv": good}).json()
    assert r["ok"] is True and db.scalar("SELECT count(*) FROM groups") == 2


def test_GR07_GR08_proposal_flow(client, cfg, new_client):
    setup_teacher(client, cfg)
    ch = new_challenge(client, mode="group")
    force_state("fruit-2026", "scheduled")              # students cannot see drafts (S-05)
    a, aid = make_student(client, new_client, "stua", "StuA")
    b, bid = make_student(client, new_client, "stub", "StuB")
    r = a.post("/api/challenges/fruit-2026/groups/propose", json={"name": "Bananas", "invites": [bid]})
    assert r.json()["error"] == "proposals_off"
    client.patch("/api/challenges/fruit-2026", json={"row_version": challenges.by_slug("fruit-2026")["row_version"],
                                                     "settings": {"group_proposals": True}})
    gid = a.post("/api/challenges/fruit-2026/groups/propose", json={"name": "Bananas", "invites": [bid]}
                 ).json()["group"]["id"]
    assert db.scalar("SELECT status FROM groups WHERE id=?", (gid,)) == "proposed"
    b.post(f"/api/groups/{gid}/invite-response", json={"accept": True})
    assert db.scalar("SELECT status FROM groups WHERE id=?", (gid,)) == "pending"
    r = client.post(f"/api/groups/{gid}/decide", json={"approve": False})
    assert r.json()["error"] == "reason_required"
    client.post(f"/api/groups/{gid}/decide", json={"approve": False, "reason": "pick a nicer name"})
    assert db.scalar("SELECT count(*) FROM group_members WHERE group_id=? AND state='active'", (gid,)) == 0


def test_GR10_GR11_GR14_leader_and_last_member(client, cfg, new_client):
    setup_teacher(client, cfg)
    new_challenge(client, mode="group")
    (a, aid), (b, bid) = make_student(client, new_client, "stua", "StuA"), make_student(client, new_client, "stub", "StuB")
    gid = client.post("/api/challenges/fruit-2026/groups", json={"name": "Kiwis", "members": [aid, bid],
                                                                 "leader": aid}).json()["group"]["id"]
    assert b.post(f"/api/groups/{gid}/leader", json={"user_id": bid}).json()["error"] == "leader_only"
    assert a.post(f"/api/groups/{gid}/leader", json={"user_id": bid}).status_code == 200      # GR-10
    client.post(f"/api/groups/{gid}/remove-member", json={"user_id": bid})
    assert db.scalar("SELECT leader_user_id FROM groups WHERE id=?", (gid,)) is None           # GR-11
    client.post(f"/api/groups/{gid}/remove-member", json={"user_id": aid})
    assert db.scalar("SELECT status FROM groups WHERE id=?", (gid,)) == "frozen"               # GR-14
    assert db.scalar("SELECT status FROM entrants WHERE group_id=?", (gid,)) == "frozen"


def test_GR30_group_data_hidden_from_outsiders(client, cfg, new_client):
    setup_teacher(client, cfg)
    new_challenge(client, mode="group")
    force_state("fruit-2026", "open")
    (a, aid), (b, bid) = make_student(client, new_client, "stua", "StuA"), make_student(client, new_client, "stub", "StuB")
    out, _ = make_student(client, new_client, "stuc", "StuC")
    gid = client.post("/api/challenges/fruit-2026/groups", json={"name": "Kiwis", "members": [aid, bid]}
                      ).json()["group"]["id"]
    groups_seen = out.get("/api/challenges/fruit-2026/groups").json()["groups"]
    assert groups_seen[0]["members"] == []
    assert out.post(f"/api/groups/{gid}/leader", json={"user_id": aid}).status_code == 404
