"""Rule tests for accounts, Gogs links, enrollment, files, audit and ops rows that had no test yet.

One test (or more) per rule ID of docs/edge-cases.md: P-12 P-15 P-16 P-25 P-26 P-28, G-05 G-12 G-31,
E-04 E-05 E-07 E-08, S-06 S-09 S-10, A-06 A-09 A-12, O-34 O-41 O-46 O-48.

A test marked `xfail(strict=True, reason="BUG: ...")` checks the rule EXACTLY as written and the code does not
follow it yet. When the code is fixed the strict xfail turns red, so the marker must then be removed.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from hub import (app_state, audit, board, challenges, clock, commits, config, db, entrants, gogs, ops, scheduler,
                 security, users, watch)
from tests.api.conftest import setup_teacher, signup
from tests.api.test_accounts import _png, approve, login
from tests.api.test_challenges_groups import PW, force_state, make_student, new_challenge
from tests.api.test_eval_cycle import drain, world  # noqa: F401  (fixture)
from tests.api.test_rules_more import _to_final, fake_gogs, sha  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parents[2]


def teacher_login(c):
    r = c.post("/api/login", json={"username": "teacher1", "password": PW})
    assert r.status_code == 200, r.text


def audit_rows(action: str) -> list[dict]:
    return [dict(r) for r in db.all("SELECT * FROM audit WHERE action=? ORDER BY id", (action,))]


def open_challenge(slug="fruit-2026"):
    """new_challenge + a real draft -> open transition (writes challenge_state_log like the app does)."""
    ch = challenges.by_slug(slug)
    challenges.transition(ch["id"], "open", actor=None)
    return challenges.by_slug(slug)


# =================================================================================================== P-12
def test_P12_year_and_class_picked_from_teacher_lists_stored_as_cohort(client, cfg, new_client, fake_clock):
    setup_teacher(client, cfg)
    assert client.post("/api/classes", json={"cohort": 2027, "name": "10A"}).status_code == 201
    cid = db.scalar("SELECT id FROM school_classes WHERE name='10A'")
    s = new_client()
    assert s.get("/api/state").json()["classes"] == [{"id": cid, "cohort": 2027, "name": "10A"}]   # the list shown
    r = s.post("/api/signup", json={"username": "minsu", "password": "Good-Pass-123", "name": "Kim Minsu",
                                    "nickname": "Minsu", "gogs_url": "x", "class_id": cid})
    assert r.status_code == 201, r.text
    u = users.by_username("minsu")
    assert u["class_id"] == cid and u["cohort"] == 2027                       # the class carries its cohort
    # moving up a grade needs no edits: the stored value is the cohort (graduation year), never the grade
    fake_clock.advance(366 * 86400)
    u2 = users.by_username("minsu")
    assert (u2["cohort"], u2["class_id"]) == (2027, cid)
    assert s.get("/api/state").json()["classes"][0]["cohort"] == 2027


def test_P12_values_outside_the_teacher_lists_are_refused(client, cfg, new_client):
    setup_teacher(client, cfg)
    client.post("/api/classes", json={"cohort": 2027, "name": "10A"})
    cid = db.scalar("SELECT id FROM school_classes WHERE name='10A'")

    def go(n, **extra):
        return new_client().post("/api/signup", json={"username": f"user{n}", "password": "Good-Pass-123",
                                                      "name": "Kim", "nickname": f"Nick{n}", "gogs_url": "x", **extra})
    assert go(1, class_id=9999).json()["error"] == "class_invalid"            # not in the list
    assert go(2, class_id=cid, cohort=2026).json()["error"] == "class_invalid"   # year does not match the class
    assert go(3, cohort=1850).json()["error"] == "cohort_invalid"
    assert go(4, cohort="abc").json()["error"] == "cohort_invalid"
    client.patch(f"/api/classes/{cid}", json={"active": False})               # teacher retires the class
    assert go(5, class_id=cid).json()["error"] == "class_invalid"
    assert s_state_classes(new_client()) == []                                # and it leaves the picker


def s_state_classes(c):
    return c.get("/api/state").json()["classes"]


# =================================================================================================== P-15
def test_P15_no_avatar_means_initials_and_reset_is_audited(client, cfg, new_client):
    setup_teacher(client, cfg)
    s = new_client()
    uid = signup(s, "minsu", "Minsu").json()["user"]["id"]
    approve(client, uid)
    assert s.get("/api/me").json()["user"]["avatar"] is None                   # no picture: the browser draws initials
    url = s.post("/api/me/avatar", content=_png(), headers={"X-CHUB": "1"}).json()["avatar"]
    assert s.get(url).status_code == 200
    r = client.post(f"/api/users/{uid}/avatar-reset", json={})                 # a rude one: teacher resets
    assert r.status_code == 200
    assert s.get("/api/me").json()["user"]["avatar"] is None                   # back to initials
    assert s.get(url).status_code == 404                                       # the old picture is gone
    row = audit_rows("user.avatar_reset")[-1]
    assert row["actor_role"] == "teacher" and row["object_id"] == str(uid)     # audited with the teacher as actor


def test_P15_teacher_avatar_reset_notifies_the_student(client, cfg, new_client):
    setup_teacher(client, cfg)
    s = new_client()
    uid = signup(s, "minsu", "Minsu").json()["user"]["id"]
    approve(client, uid)
    s.post("/api/me/avatar", content=_png(), headers={"X-CHUB": "1"})
    before = s.get("/api/notifications").json()["notifications"]
    client.post(f"/api/users/{uid}/avatar-reset", json={})
    after = s.get("/api/notifications").json()["notifications"]
    assert len(after) == len(before) + 1 and after[0]["kind"] == "avatar_reset"


# =================================================================================================== P-16
class FakeGogs:
    """Stands in for the Gogs client: owners = {name: (id, kind)}."""

    def __init__(self, owners):
        self.owners = owners

    def resolve_owner(self, name):
        if name not in self.owners:
            raise gogs.NotFound(name)
        uid, kind = self.owners[name]
        return gogs.Owner(kind, uid, name)


@pytest.fixture
def gogs_world(client, cfg, monkeypatch):
    setup_teacher(client, cfg)
    cfg.gogs_base_url = "http://gogs.lan:3000"
    fake = FakeGogs({"alice": (101, "user"), "bob": (102, "user"), "carol": (103, "user")})
    monkeypatch.setattr(commits, "client", lambda: fake)
    return fake


def link(c, owner):
    return c.post("/api/me/gogs/link", json={"url": f"http://gogs.lan:3000/{owner}"})


def test_P16_duplicate_gogs_user_refused(client, cfg, new_client, gogs_world):
    a = new_client()
    uid_a = signup(a, "alice1", "Alice").json()["user"]["id"]
    assert link(a, "alice").status_code == 200
    db.run("UPDATE users SET gogs_state='verified', gogs_uid=101, gogs_user='alice' WHERE id=?", (uid_a,))
    b = new_client()                                                         # a second account for the same person
    signup(b, "alice2", "Alice2")
    r = link(b, "alice")
    assert r.status_code == 409 and r.json()["error"] == "gogs_uid_taken"
    assert users.by_username("alice2")["gogs_uid"] is None                   # nothing was linked
    assert link(b, "bob").status_code == 200                                 # a different Gogs user is fine


def test_P16_possible_duplicate_chip_for_the_teacher(client, cfg, new_client):
    setup_teacher(client, cfg)
    client.post("/api/classes", json={"cohort": 2027, "name": "10A"})
    cid = db.scalar("SELECT id FROM school_classes")
    for i, uname in enumerate(("minsu1", "minsu2", "other")):
        who = "Kim Other" if uname == "other" else "Kim Minsu"
        r = new_client().post("/api/signup", json={"username": uname, "password": "Good-Pass-123", "name": who,
                                                   "nickname": f"Nick{i}", "gogs_url": "x", "class_id": cid})
        assert r.status_code == 201
    chips = {u["username"]: u["possible_duplicate"] for u in client.get("/api/users").json()["users"]
             if u["role"] != "teacher"}
    assert chips == {"minsu1": True, "minsu2": True, "other": False}


def test_P16_chip_is_teacher_only(client, cfg, new_client):
    setup_teacher(client, cfg)
    s = new_client()
    uid = signup(s, "minsu", "Minsu").json()["user"]["id"]
    approve(client, uid)
    assert s.get("/api/users").status_code == 404                            # students never see the list (S-05)


# =================================================================================================== P-25
def _promote_demote(client, new_client, username="senior"):
    s, uid = make_student(client, new_client, username, username.capitalize())
    assert client.post(f"/api/users/{uid}/role", json={"role": "validator"}).status_code == 200
    return s, uid


def test_P25_validator_cannot_join_challenge_opened_while_validator(client, cfg, new_client, fake_clock):
    setup_teacher(client, cfg)
    new_challenge(client)
    s, uid = _promote_demote(client, new_client)
    fake_clock.advance(60)
    open_challenge()                                                        # opens while they hold validator access
    fake_clock.advance(60)
    assert client.post(f"/api/users/{uid}/role", json={"role": "student"}).status_code == 200
    r = s.post("/api/challenges/fruit-2026/join", json={})
    assert r.status_code == 403 and r.json()["error"] == "was_validator_here"
    assert client.post("/api/challenges/fruit-2026/entrants", json={"user_id": uid}).status_code == 403   # teacher too


def test_P25_validator_cannot_join_challenge_that_was_already_open(client, cfg, new_client, fake_clock):
    setup_teacher(client, cfg)
    new_challenge(client)
    open_challenge()                                                        # open first ...
    fake_clock.advance(60)
    s, uid = _promote_demote(client, new_client)                            # ... validator later (can view it)
    fake_clock.advance(60)
    client.post(f"/api/users/{uid}/role", json={"role": "student"})
    r = s.post("/api/challenges/fruit-2026/join", json={})
    assert r.status_code == 403 and r.json()["error"] == "was_validator_here"


def test_P25_validator_cannot_join_group_mode_challenge_either(client, cfg, new_client, fake_clock):
    setup_teacher(client, cfg)
    new_challenge(client, mode="group")
    s, uid = _promote_demote(client, new_client)
    fake_clock.advance(60)
    open_challenge()
    fake_clock.advance(60)
    client.post(f"/api/users/{uid}/role", json={"role": "student"})
    _, other = make_student(client, new_client, "buddy", "Buddy")
    r = client.post("/api/challenges/fruit-2026/groups", json={"name": "Team", "members": [uid, other]})
    assert r.status_code in (403, 409) and r.json()["error"] == "was_validator_here"


# =================================================================================================== P-26
def _second_teacher(client, new_client, username="teacher2", nickname="MrKim"):
    s = new_client()
    uid = signup(s, username, nickname).json()["user"]["id"]
    approve(client, uid)
    assert client.post(f"/api/users/{uid}/role", json={"role": "teacher", "password": PW}).status_code == 200
    return s, uid


def test_P26_demote_teacher_needs_password_and_is_audited(client, cfg, new_client):
    setup_teacher(client, cfg)
    t2, uid2 = _second_teacher(client, new_client)
    r = client.post(f"/api/users/{uid2}/role", json={"role": "student"})
    assert r.status_code == 403 and r.json()["error"] == "password_wrong"        # no password
    r = client.post(f"/api/users/{uid2}/role", json={"role": "student", "password": "not-my-password"})
    assert r.status_code == 403 and r.json()["error"] == "password_wrong"
    assert users.get(uid2)["role"] == "teacher"                                  # nothing happened yet
    r = client.post(f"/api/users/{uid2}/role", json={"role": "student", "password": PW})
    assert r.status_code == 200 and r.json()["user"]["role"] == "student"
    row = audit_rows("user.role")[-1]
    assert (row["actor_name"], row["object_id"]) == ("MsLee", str(uid2))
    assert json.loads(row["before"]) == {"role": "teacher"} and json.loads(row["after"]) == {"role": "student"}
    assert t2.get("/api/users").status_code == 404                               # takes effect at once (P-23)


def test_P26_P04_last_teacher_still_protected_when_demoting(client, cfg, new_client):
    t = setup_teacher(client, cfg)
    r = client.post(f"/api/users/{t['id']}/role", json={"role": "student", "password": PW})
    assert r.status_code == 409 and r.json()["error"] == "last_teacher"
    assert users.get(t["id"])["role"] == "teacher"
    _, uid2 = _second_teacher(client, new_client)
    # with two teachers one cannot demote oneself away from the screen they are on
    r = client.post(f"/api/users/{t['id']}/role", json={"role": "student", "password": PW})
    assert r.status_code in (403, 409) and users.get(t["id"])["role"] == "teacher"
    # the other one can demote the first while a second teacher remains
    t2c = new_client()
    assert login(t2c, "teacher2").status_code == 200
    assert t2c.post(f"/api/users/{t['id']}/role", json={"role": "student", "password": "Good-Pass-123"}).status_code == 200
    # ... and now the remaining teacher is the last one
    r = t2c.post(f"/api/users/{uid2}/role", json={"role": "student", "password": "Good-Pass-123"})
    assert r.status_code == 409 and r.json()["error"] == "last_teacher"


# =================================================================================================== P-28
def _finalize_with_results(w, fake_clock):
    _to_final(w, fake_clock)
    teacher_login(w["teacher"])
    assert w["teacher"].post("/api/challenges/fruit/finalize", json={"confirm": "fruit"}).status_code == 200


def test_P28_removed_user_frozen_under_anonymous_name_in_finalized_results(world, fake_clock):
    w = world
    t = w["teacher"]
    _finalize_with_results(w, fake_clock)
    p = w["ents"]["perfect"]
    before = board.build(w["cid"])
    rank_before = next(r for r in before["final"]["rows"] if r["entrant_id"] == p["eid"])
    assert rank_before["rank"] == 1
    assert t.post(f"/api/users/{p['uid']}/remove", json={"password": PW}).status_code == 200
    anon = f"Removed user #{p['uid']}"
    view = t.get("/api/challenges/fruit/board").json()
    row = next(r for r in view["rows"] if r["entrant_id"] == p["eid"])
    assert row["entrant"]["name"] == anon and row["entrant"]["avatar"] is None
    after = board.build(w["cid"])
    assert next(r for r in after["final"]["rows"] if r["entrant_id"] == p["eid"]) == rank_before    # frozen result
    csv = t.get("/api/challenges/fruit/export.csv").text
    assert anon in csv and "Kim perfect" not in csv and "Perfect" not in csv
    s2 = w["ents"]["empty"]["client"]
    s2.post("/api/login", json={"username": "empty", "password": "Good-Pass-123"})
    names = [r["entrant"]["name"] for r in s2.get("/api/challenges/fruit/board").json()["rows"]]
    assert anon in names and "Perfect" not in names


def test_P28_teacher_is_asked_to_export_csv_before_removing():
    texts = json.loads((ROOT / "static/texts/en.teacher.json").read_text(encoding="utf-8"))
    remove_texts = [v for k, v in texts.items() if k.startswith("users.remove")]
    assert any(re.search(r"csv|export", v, re.I) for v in remove_texts)


# =================================================================================================== G-05
def test_G05_uid_already_on_another_account_refused_at_link(client, cfg, new_client, gogs_world):
    a, b = new_client(), new_client()
    uid_a = signup(a, "alice1", "Alice").json()["user"]["id"]
    signup(b, "alice2", "Alice2")
    db.run("UPDATE users SET gogs_state='verified', gogs_uid=101, gogs_user='alice' WHERE id=?", (uid_a,))
    r = link(b, "alice")
    assert r.status_code == 409 and r.json()["error"] == "gogs_uid_taken"
    assert db.scalar("SELECT count(*) FROM verify_codes WHERE subject_id<>?", (uid_a,)) == 0   # no code was issued


def test_G05_uid_taken_is_also_refused_when_verifying(client, cfg, new_client, gogs_world, monkeypatch):
    a, b = new_client(), new_client()
    signup(a, "alice1", "Alice")
    signup(b, "alice2", "Alice2")
    assert link(a, "alice").status_code == 200 and link(b, "alice").status_code == 200   # neither verified yet
    monkeypatch.setattr(gogs, "check_verify_file", lambda *a_, **k: gogs.VerifyResult(True, "verify.ok"))
    r = a.post("/api/me/gogs/verify", json={})
    assert r.status_code == 200 and users.by_username("alice1")["gogs_uid"] == 101
    r = b.post("/api/me/gogs/verify", json={})
    assert r.status_code == 409 and r.json()["error"] == "gogs_uid_taken"
    assert users.by_username("alice2")["gogs_uid"] is None


def test_G05_teacher_can_unlink_and_the_uid_can_then_be_linked_again(client, cfg, new_client, gogs_world):
    a, b = new_client(), new_client()
    uid_a = signup(a, "alice1", "Alice").json()["user"]["id"]
    signup(b, "alice2", "Alice2")
    approve(client, uid_a)
    db.run("UPDATE users SET gogs_state='verified', gogs_uid=101, gogs_user='alice' WHERE id=?", (uid_a,))
    assert link(b, "alice").json()["error"] == "gogs_uid_taken"
    assert a.post(f"/api/users/{uid_a}/gogs-unlink", json={"password": "Good-Pass-123"}).status_code == 403   # teacher only
    assert client.post(f"/api/users/{uid_a}/gogs-unlink", json={}).json()["error"] == "password_wrong"
    assert users.get(uid_a)["gogs_uid"] == 101                                 # nothing changed yet
    r = client.post(f"/api/users/{uid_a}/gogs-unlink", json={"password": PW})
    assert r.status_code == 200 and r.json()["user"]["gogs_state"] == "unlinked"
    u = users.get(uid_a)
    assert (u["gogs_uid"], u["gogs_user"], u["gogs_state"]) == (None, "", "unlinked")
    row = audit_rows("user.gogs_unlink")[-1]
    assert row["actor_role"] == "teacher" and json.loads(row["before"])["gogs_uid"] == 101
    assert link(b, "alice").status_code == 200                                 # the uid is free again
    assert client.post("/api/users/99999/gogs-unlink", json={"password": PW}).status_code == 404


# =================================================================================================== G-12
def test_G12_verify_check_one_per_10_seconds(client, cfg, new_client, gogs_world, fake_clock):
    s = new_client()
    signup(s, "alice1", "Alice")
    r = s.post("/api/me/gogs/verify", json={})
    assert r.status_code == 409 and r.json()["error"] == "verify_no_code"        # a real check ran
    r = s.post("/api/me/gogs/verify", json={})
    assert r.status_code == 429 and r.json()["error"] == "cooldown" and r.json()["seconds"] == 10
    fake_clock.advance(9)
    assert s.post("/api/me/gogs/verify", json={}).status_code == 429
    fake_clock.advance(2)                                                        # 11 s after the first one
    assert s.post("/api/me/gogs/verify", json={}).status_code == 409             # allowed again


def test_G12_verify_check_30_per_hour(client, cfg, new_client, gogs_world, fake_clock):
    s = new_client()
    signup(s, "alice1", "Alice")
    for i in range(30):
        assert s.post("/api/me/gogs/verify", json={}).status_code == 409, i
        fake_clock.advance(11)
    r = s.post("/api/me/gogs/verify", json={})                                   # 31st check inside one hour
    assert r.status_code == 429
    fake_clock.advance(3600)
    assert s.post("/api/me/gogs/verify", json={}).status_code == 409


def test_G12_link_requests_30_per_hour(client, cfg, new_client, gogs_world, fake_clock):
    s = new_client()
    signup(s, "alice1", "Alice")
    for i in range(30):
        assert link(s, "alice").status_code == 200, i
    r = link(s, "alice")
    assert r.status_code == 429 and r.json()["error"] == "too_many_tries"
    fake_clock.advance(3601)
    assert link(s, "alice").status_code == 200


# =================================================================================================== G-31
class OwnerChangedGogs:
    """Gogs after a reinstall: every repo exists again but the owner ids are new."""

    class _Me:
        name = "challenge-bot"

    def __init__(self, new_owner_ids):
        self.new_owner_ids = new_owner_ids                  # owner name -> id Gogs reports now

    def whoami(self):
        return self._Me()

    def heads(self, owner, name, info=None):
        return []

    def get_repo(self, owner, name):
        return gogs.RepoInfo(id=900, name=name, owner_id=self.new_owner_ids[owner], owner_name=owner, private=True,
                             empty=False, fork=False, parent=None, mirror=False, default_branch="master", size=1,
                             can_pull=True, can_push=False, can_admin=False)


def _linked_class(client, new_client, n):
    """n students, each with an entrant linked to their own repo (owner id 1000+i)."""
    new_challenge(client)
    open_challenge()
    cid = challenges.by_slug("fruit-2026")["id"]
    eids = {}
    for i in range(n):
        s, uid = make_student(client, new_client, f"stud{i:02d}", f"Stud{i:02d}")
        eids[f"stud{i:02d}"] = db.insert(
            "INSERT INTO entrants(challenge_id, kind, user_id, joined_at, repo_owner_id, repo_owner_name, repo_id,"
            " repo_name, repo_state) VALUES(?, 'user', ?, ?, ?, ?, ?, 'tv-fruit-2026', 'ok')",
            (cid, uid, clock.iso(), 1000 + i, f"stud{i:02d}", 5000 + i))
    return eids


def _poll(cfg, changed: int, n: int):
    ids = {f"stud{i:02d}": (1000 + i) + (777 if i < changed else 0) for i in range(n)}

    class C(OwnerChangedGogs):
        def get_repo(self, owner, name):
            info = super().get_repo(owner, name)
            return gogs.RepoInfo(**{**info.__dict__, "id": 5000 + int(owner[4:])})
    w = watch.Watcher(C(ids), cfg.path("stores"), sleep=lambda s: None, jitter_s=0)
    return w.poll_once()


def test_G31_few_mismatches_are_still_flagged_one_by_one(client, cfg, new_client):
    setup_teacher(client, cfg)
    eids = _linked_class(client, new_client, 10)
    _poll(cfg, changed=2, n=10)                                              # 20% is not "more than 20%"
    broken = [n for n, e in eids.items() if entrants.get(e)["repo_state"] == "broken"]
    assert broken == ["stud00", "stud01"]


def test_G31_mass_mismatch_blocks_nobody_and_raises_one_teacher_alert(client, cfg, new_client):
    setup_teacher(client, cfg)
    eids = _linked_class(client, new_client, 10)
    _poll(cfg, changed=10, n=10)                                             # Gogs was reinstalled: ids all changed
    states = {n: entrants.get(e)["repo_state"] for n, e in eids.items()}
    assert "broken" not in states.values(), states                           # nobody auto-blocked
    assert db.scalar("SELECT count(*) FROM flags WHERE kind='repo_owner_changed'") == 0
    alert = db.get_setting("gogs.ids_reset")                                 # one alert for the teacher instead
    assert alert["kind"] == "gogs_ids_reset" and (alert["mismatched"], alert["checked"]) == (10, 10)
    assert len(audit_rows("gogs.ids_reset")) == 1
    _poll(cfg, changed=10, n=10)                                             # still reset: no second audit row
    assert len(audit_rows("gogs.ids_reset")) == 1
    _poll(cfg, changed=0, n=10)                                              # a clean poll clears the alert
    assert db.get_setting("gogs.ids_reset") is None


# =================================================================================================== E-04
def test_E04_late_join_allowed_and_board_has_the_banner_numbers(client, cfg, new_client, fake_clock):
    setup_teacher(client, cfg)
    new_challenge(client)
    open_challenge()
    early, _ = make_student(client, new_client, "early", "Early")
    assert early.post("/api/challenges/fruit-2026/join", json={}).status_code == 201
    late, _ = make_student(client, new_client, "late", "Late")
    fake_clock.advance(5 * 86400)                                           # days into the challenge
    late.post("/api/login", json={"username": "late", "password": "Good-Pass-123"})
    r = late.post("/api/challenges/fruit-2026/join", json={})
    assert r.status_code == 201
    b = late.get("/api/challenges/fruit-2026/board").json()
    row = next(x for x in b["rows"] if x["mine"])
    ch = b["challenge"]
    assert row["evals_counted"] == 0                                        # "K needed" = min_evals - counted
    assert ch["min_evals"] >= 1 and ch["end_at"] and ch["interval_min"]     # "N evals left" = (end - now) / interval


def test_E04_banner_text_exists():
    texts = json.loads((ROOT / "static/texts/en.json").read_text(encoding="utf-8"))
    assert any(re.search(r"\{\w+\} evals? left.*\{\w+\} (more )?needed", v, re.I | re.S) for v in texts.values())


# =================================================================================================== E-05
def _filter_challenge(client, new_client):
    new_challenge(client)
    rv = challenges.by_slug("fruit-2026")["row_version"]
    client.patch("/api/challenges/fruit-2026", json={"row_version": rv, "settings": {
        "join_filter": {"cohorts": [2025], "class_ids": []}}})
    open_challenge()
    s, uid = make_student(client, new_client, "minsu", "Minsu", cohort=2025)
    t, tid = make_student(client, new_client, "tariq", "Tariq", cohort=2026)
    assert s.post("/api/challenges/fruit-2026/join", json={}).status_code == 201
    assert t.post("/api/challenges/fruit-2026/join", json={}).json()["error"] == "join_filter"
    return s, uid, tid


def test_E05_filter_changed_after_joining_members_stay(client, cfg, new_client):
    setup_teacher(client, cfg)
    s, uid, _ = _filter_challenge(client, new_client)
    rv = challenges.by_slug("fruit-2026")["row_version"]
    r = client.patch("/api/challenges/fruit-2026", json={"row_version": rv, "settings": {
        "join_filter": {"cohorts": [2026], "class_ids": []}}})
    assert r.status_code == 200
    me = s.get("/api/challenges/fruit-2026/me").json()
    assert me["entrant"]["status"] == "active"                               # still a member
    board.build(challenges.by_slug("fruit-2026")["id"])                      # the cached board may predate the join
    assert s.get("/api/challenges/fruit-2026/board").json()["rows"][0]["mine"] is True
    names = [e["name"] for e in client.get("/api/challenges/fruit-2026/entrants").json()["entrants"]]
    assert names == ["Minsu"]


def test_E05_teacher_sees_who_no_longer_matches(client, cfg, new_client):
    setup_teacher(client, cfg)
    s, uid, tid = _filter_challenge(client, new_client)
    _, uid2 = make_student(client, new_client, "ok2025", "Ok2025", cohort=2026)
    rv = challenges.by_slug("fruit-2026")["row_version"]
    client.patch("/api/challenges/fruit-2026", json={"row_version": rv, "settings": {
        "join_filter": {"cohorts": [2026], "class_ids": []}}})
    client.post("/api/challenges/fruit-2026/entrants", json={"user_id": uid2})   # matches the new filter
    rows = {e["name"]: e for e in client.get("/api/challenges/fruit-2026/entrants").json()["entrants"]}
    assert {n: e["filter_mismatch"] for n, e in rows.items()} == {"Minsu": True, "Ok2025": False}


# =================================================================================================== E-07
def _open_second_challenge(client):
    r = client.post("/api/challenges", json={"slug": "fruit2", "title": "Fruit Two"})
    ch = r.json()["challenge"]
    r = client.patch("/api/challenges/fruit2", json={
        "row_version": ch["row_version"], "classes": ["apple", "banana"], "end_at": "2026-12-01T12:00:00Z",
        "repo_name": "second-repo"})
    assert r.status_code == 200, r.text
    db.run("UPDATE challenges SET state='open', start_at=? WHERE slug='fruit2'", (clock.iso(),))


def test_E07_several_challenges_limits_model_ban_and_repo_are_per_challenge(fake_gogs, client):
    w = fake_gogs
    s = w["ents"]["perfect"]["client"]
    eid1 = w["ents"]["perfect"]["eid"]
    _open_second_challenge(client)
    r = s.post("/api/challenges/fruit2/join", json={})
    assert r.status_code == 201, r.text
    eid2 = r.json()["entrant"]["id"]
    assert eid1 != eid2

    def commit_to(slug, ch, idem=None):
        return s.post(f"/api/challenges/{slug}/commits", json={"sha": sha(ch), "idem": idem or ch * 4})

    # repo link: per challenge (each entrant copies its challenge's repo name)
    assert db.scalar("SELECT repo_name FROM entrants WHERE id=?", (eid1,)) == "tv-fruit"
    assert db.scalar("SELECT repo_name FROM entrants WHERE id=?", (eid2,)) == "second-repo"
    # limits: 1 commit a day in fruit only
    ch1 = challenges.by_slug("fruit")
    client.patch("/api/challenges/fruit", json={"row_version": ch1["row_version"],
                                                "settings": {"commits_per_day": 1}})
    assert commit_to("fruit", "1").status_code == 202
    drain()
    assert commit_to("fruit", "2").json()["error"] == "daily_limit"
    assert commit_to("fruit2", "2").status_code == 202                      # the other challenge has its own budget
    drain()
    # active model: one per challenge, not shared
    a1 = db.scalar("SELECT sha FROM commits WHERE entrant_id=? AND state='active'", (eid1,))
    a2 = db.scalar("SELECT sha FROM commits WHERE entrant_id=? AND state='active'", (eid2,))
    assert (a1, a2) == (sha("1"), sha("2"))
    # ban: per challenge
    client.post(f"/api/entrants/{eid1}/status", json={"status": "banned", "reason": "copied"})
    assert commit_to("fruit", "3").json()["error"] == "entrant_banned"
    assert commit_to("fruit2", "3").status_code == 202
    drain()
    assert db.scalar("SELECT sha FROM commits WHERE entrant_id=? AND state='active'", (eid2,)) == sha("3")
    st1 = {e["id"]: e["status"] for e in client.get("/api/challenges/fruit/entrants").json()["entrants"]}
    st2 = {e["id"]: e["status"] for e in client.get("/api/challenges/fruit2/entrants").json()["entrants"]}
    assert st1[eid1] == "banned" and st2[eid2] == "active"


# =================================================================================================== E-08
class RepoNames:
    """Gogs client that remembers which repo names the hub asked for."""

    def __init__(self):
        self.asked = []

    def get_repo(self, owner, name):
        self.asked.append((owner, name))
        uid = {"minsu": 1001, "tariq": 1002}.get(owner, 1)
        return gogs.RepoInfo(id=7000 + uid, name=name, owner_id=db.scalar(
            "SELECT gogs_uid FROM users WHERE gogs_user=?", (owner,)), owner_name=owner, private=True, empty=False,
            fork=False, parent=None, mirror=False, default_branch="master", size=1, can_pull=True, can_push=False,
            can_admin=False)

    def heads(self, owner, name, info=None):
        return []


def test_E08_repo_name_change_keeps_links_and_applies_to_new_joiners_only(client, cfg, new_client, monkeypatch):
    setup_teacher(client, cfg)
    new_challenge(client)
    open_challenge()
    fake = RepoNames()
    monkeypatch.setattr(commits, "client", lambda: fake)
    a, uid_a = make_student(client, new_client, "minsu", "Minsu")
    assert a.post("/api/challenges/fruit-2026/join", json={}).status_code == 201
    assert a.get("/api/challenges/fruit-2026/repo").status_code == 200       # link made: repo id recorded
    ea = db.one("SELECT * FROM entrants WHERE user_id=?", (uid_a,))
    assert (ea["repo_name"], ea["repo_id"]) == ("tv-fruit-2026", 8001)
    rv = challenges.by_slug("fruit-2026")["row_version"]
    r = client.patch("/api/challenges/fruit-2026", json={"row_version": rv, "repo_name": "renamed-repo"})
    assert r.status_code == 200
    b, uid_b = make_student(client, new_client, "tariq", "Tariq")
    assert b.post("/api/challenges/fruit-2026/join", json={}).status_code == 201
    ea2 = db.one("SELECT * FROM entrants WHERE user_id=?", (uid_a,))
    eb = db.one("SELECT * FROM entrants WHERE user_id=?", (uid_b,))
    assert (ea2["repo_name"], ea2["repo_id"]) == ("tv-fruit-2026", 8001)     # old member keeps name and id link
    assert eb["repo_name"] == "renamed-repo"                                 # new joiner gets the new name
    fake.asked.clear()
    a.get("/api/challenges/fruit-2026/repo")
    b.get("/api/challenges/fruit-2026/repo")
    assert fake.asked == [("minsu", "tv-fruit-2026"), ("tariq", "renamed-repo")]


# =================================================================================================== S-06
def _relogin_all(w):
    for name, e in w["ents"].items():
        e["client"].post("/api/login", json={"username": name, "password": "Good-Pass-123"})
    teacher_login(w["teacher"])


def test_S06_eval_images_addressed_per_eval_and_final_never_to_students_before_finalize(world, fake_clock):
    w = world
    _to_final(w, fake_clock)
    _relogin_all(w)
    live = db.one("SELECT * FROM evals WHERE kind='live' ORDER BY id LIMIT 1")
    final = db.one("SELECT * FROM evals WHERE kind='final'")
    perfect, empty = w["ents"]["perfect"]["client"], w["ents"]["empty"]["client"]
    # live gallery: URLs carry the eval and a position only - never an image id, hash or file name
    gal = perfect.get("/api/challenges/fruit/evals/live/1").json()["gallery"]
    shas = [db.scalar("SELECT sha FROM images WHERE id=?", (i,)) for i in json.loads(live["images"])]
    assert len(gal) == 6
    for i, item in enumerate(gal):
        assert item["url"] == f"/api/evals/{live['id']}/images/{i}"
        assert not any(sh[:12] in item["url"] for sh in shas)
        assert perfect.get(item["url"]).status_code == 200
    assert perfect.get(f"/api/evals/{live['id']}/images/6").status_code == 404           # nothing beyond the eval
    big = db.scalar("SELECT max(id) FROM images")
    assert perfect.get(f"/api/evals/{live['id']}/images/{big}").status_code == 404      # an image id is not an address
    # final images: before finalize no student can address any of them (members included)
    n_final = len(json.loads(final["images"]))
    assert n_final == 5
    for c in (perfect, empty):
        for i in range(n_final):
            assert c.get(f"/api/evals/{final['id']}/images/{i}").status_code == 404, i
    assert w["teacher"].get(f"/api/evals/{final['id']}/images/0").status_code == 200


def test_S06_final_images_stay_hidden_after_finalize_when_reveal_is_off(world, fake_clock):
    w = world
    _to_final(w, fake_clock)
    _relogin_all(w)
    ch = challenges.by_slug("fruit")
    challenges.update({"id": 1, "role": "teacher", "nickname": "t"}, ch["id"], {"settings": {"reveal_final_after": False}},
                      row_version=ch["row_version"])
    assert w["teacher"].post("/api/challenges/fruit/finalize", json={"confirm": "fruit"}).status_code == 200
    final = db.one("SELECT * FROM evals WHERE kind='final'")
    for name in ("perfect", "empty", "crashy"):
        assert w["ents"][name]["client"].get(f"/api/evals/{final['id']}/images/0").status_code == 404
    assert w["teacher"].get(f"/api/evals/{final['id']}/images/0").status_code == 200


# =================================================================================================== S-09
def _commit_with_files(client, new_client, files: dict[str, bytes]):
    new_challenge(client)
    ch = challenges.by_slug("fruit-2026")
    s, uid = make_student(client, new_client, "minsu", "Minsu")
    eid = db.insert("INSERT INTO entrants(challenge_id, kind, user_id, joined_at) VALUES(?, 'user', ?, ?)",
                    (ch["id"], uid, clock.iso()))
    blobs = app_state.blobs()
    listing = [{"path": p, "size": len(b), "sha256": blobs.put_bytes(b)} for p, b in files.items()]
    cid = db.insert("INSERT INTO commits(challenge_id, entrant_id, sha, state, requested_at, files) VALUES(?,?,?,?,?,?)",
                    (ch["id"], eid, "a" * 40, "active", clock.iso(), json.dumps(listing)))
    return s, cid


def test_S09_avatar_hashed_name_fixed_type_nosniff(client, cfg, new_client):
    setup_teacher(client, cfg)
    s = new_client()
    uid = signup(s, "minsu", "Minsu").json()["user"]["id"]
    approve(client, uid)
    url = s.post("/api/me/avatar", content=_png(), headers={"X-CHUB": "1"}).json()["avatar"]
    digest = url.rsplit("/", 1)[1]
    assert re.fullmatch(r"[0-9a-f]{64}", digest)                              # named by its hash, not by the user
    r = s.get(url)
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    assert "nosniff" in r.headers["x-content-type-options"]
    assert r.content[:4] == b"RIFF" and r.content[8:12] == b"WEBP"            # the re-encoded file, not the upload
    for bad in ("..%2f..%2fconfig.toml", "%2e%2e%2f%2e%2e%2fhub.sqlite", "0" * 64, "G" * 64):
        assert s.get(f"/api/blob/avatar/{bad}").status_code == 404, bad


def test_S09_code_files_are_plain_text_nosniff_and_paths_are_not_user_supplied(client, cfg, new_client):
    setup_teacher(client, cfg)
    s, cid = _commit_with_files(client, new_client, {"miner.py": b"print(1)\n",
                                                     "evil.html": b"<script>alert(1)</script>"})
    r = s.get(f"/api/commits/{cid}/files/evil.html")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")   # never text/html
    assert "nosniff" in r.headers["x-content-type-options"]
    assert r.headers["content-disposition"] == "inline" and r.text == "<script>alert(1)</script>"
    for p in ("../../../etc/passwd", "..%2f..%2fconfig.toml", "/etc/passwd", "model.onnx"):
        assert s.get(f"/api/commits/{cid}/files/{p}").status_code == 404, p    # only recorded files can be read


def test_S09_downloads_are_attachments(client, cfg):
    setup_teacher(client, cfg)
    new_challenge(client)
    for url in ("/api/admin/audit.csv", "/api/challenges/fruit-2026/export.csv"):
        r = client.get(url)
        assert r.status_code == 200, url
        assert r.headers["content-disposition"].startswith("attachment;"), url
        assert r.headers["x-content-type-options"] == "nosniff"


def test_S09_eval_image_has_fixed_content_type(world, fake_clock):
    w = world
    fake_clock.advance(15 * 60)
    scheduler.tick()
    drain()
    ev = db.one("SELECT id FROM evals WHERE kind='live'")
    r = w["ents"]["perfect"]["client"].get(f"/api/evals/{ev['id']}/images/0")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert r.headers["x-content-type-options"] == "nosniff"


# =================================================================================================== S-10
class LongMessages:
    def get_repo(self, owner, name):
        return gogs.RepoInfo(id=7001, name=name, owner_id=db.scalar("SELECT gogs_uid FROM users WHERE gogs_user=?",
                                                                    (owner,)), owner_name=owner, private=True,
                             empty=False, fork=False, parent=None, mirror=False, default_branch="master", size=1,
                             can_pull=True, can_push=False, can_admin=False)

    def heads(self, owner, name, info=None):
        return [gogs.Branch("master", "a" * 40, "x" * 500), gogs.Branch("dev", "b" * 40, "<b>" + "é" * 199 + "</b>"),
                gogs.Branch("short", "c" * 40, "fix: typo")]


def test_S10_commit_messages_cut_at_200_characters(client, cfg, new_client, monkeypatch):
    setup_teacher(client, cfg)
    new_challenge(client)
    open_challenge()
    monkeypatch.setattr(commits, "client", lambda: LongMessages())
    s, _ = make_student(client, new_client, "minsu", "Minsu")
    s.post("/api/challenges/fruit-2026/join", json={})
    r = s.get("/api/challenges/fruit-2026/repo")
    assert r.status_code == 200
    msgs = {b["name"]: b["message"] for b in r.json()["branches"]}
    assert msgs["master"] == "x" * 200
    assert len(msgs["dev"]) == 200 and msgs["short"] == "fix: typo"          # short ones are untouched


def test_S10_user_text_is_data_never_html(client, cfg, new_client):
    """The server only ever sends user text inside JSON (never in an HTML page) and the front end has no raw-HTML
    sink, so a name like <img onerror=...> is shown as text."""
    setup_teacher(client, cfg)
    evil = "<img src=x onerror=alert(1)>"
    s = new_client()
    r = s.post("/api/signup", json={"username": "minsu", "password": "Good-Pass-123", "name": evil,
                                    "nickname": "Minsu", "gogs_url": "x"})
    assert r.status_code == 201
    me = s.get("/api/me")
    assert me.headers["content-type"].startswith("application/json") and me.headers["x-content-type-options"] == "nosniff"
    assert me.json()["user"]["name"] == evil                                   # stored as typed, escaped on display
    sinks = []
    for f in (ROOT / "web" / "src").rglob("*"):
        if f.suffix in (".svelte", ".ts") and "mock" not in f.name:
            text = f.read_text(encoding="utf-8")
            if re.search(r"\{@html|\.innerHTML\s*=|outerHTML\s*=|insertAdjacentHTML|document\.write", text):
                sinks.append(str(f.relative_to(ROOT)))
    assert sinks == []


# =================================================================================================== A-06
def test_A06_irreversible_actions_are_not_offered_for_revert(client, cfg, new_client):
    setup_teacher(client, cfg)
    s = new_client()
    uid = signup(s, "minsu", "Minsu").json()["user"]["id"]
    approve(client, uid)
    client.patch("/api/admin/settings", json={"site_name": "Robotics Club"})
    client.post(f"/api/users/{uid}/remove", json={"password": PW})
    rows = client.get("/api/admin/audit").json()["rows"]
    by_action = {r["action"]: r for r in rows}
    assert by_action["site.setting"]["revertable"] == 1                      # can be reverted
    assert by_action["user.remove"]["revertable"] == 0                       # cannot be


def test_A06_revert_of_irreversible_action_is_refused_as_irreversible(client, cfg):
    setup_teacher(client, cfg)
    batch = audit.new_batch()
    audit.log("eval.delete", object_kind="eval", object_id=1, batch_id=batch, revertable=False)
    r = client.post("/api/admin/audit/revert", json={"batch_id": batch, "password": PW})
    assert r.status_code == 409 and r.json()["error"] == "audit_irreversible"
    r = client.post("/api/admin/audit/revert", json={"batch_id": "no-such-batch", "password": PW})
    assert r.status_code == 404                                              # an unknown batch is still a 404


def test_A06_irreversible_error_text_says_cannot_be_reverted():
    texts = json.loads((ROOT / "static/texts/en.json").read_text(encoding="utf-8"))
    assert re.search(r"cannot be reverted", texts.get("errors.audit_irreversible", ""), re.I)


# =================================================================================================== A-09
def _start_twice(app, cfg, edit):
    with TestClient(app, base_url="http://127.0.0.1"):
        pass                                                                  # first start records the config hash
    edit()
    with TestClient(app, base_url="http://127.0.0.1"):
        pass                                                                  # second start compares


def test_A09_config_edited_by_hand_is_logged_at_start(app, cfg):
    _start_twice(app, cfg, lambda: config.set_value(cfg, "site", "timezone", "Asia/Tokyo"))
    rows = audit_rows("config.changed_outside_site")
    assert len(rows) == 1 and rows[0]["actor_role"] == "system"
    with TestClient(app, base_url="http://127.0.0.1"):
        pass
    assert len(audit_rows("config.changed_outside_site")) == 1                # an unchanged restart logs nothing


def test_A09_config_change_is_diffed(app, cfg):
    _start_twice(app, cfg, lambda: config.set_value(cfg, "site", "timezone", "Asia/Tokyo"))
    row = audit_rows("config.changed_outside_site")[-1]
    shown = (row["before"] or "") + (row["after"] or "")
    assert "timezone" in shown and "Asia/Tokyo" in shown


def test_A09_token_never_reaches_the_log(app, cfg):
    secret = "tok-SECRET-0123456789"

    def edit():
        config.set_value(cfg, "gogs", "bot_token", secret)
        config.set_value(cfg, "site", "timezone", "Asia/Tokyo")
    _start_twice(app, cfg, edit)
    assert audit_rows("config.changed_outside_site")
    for r in db.all("SELECT * FROM audit"):
        assert secret not in json.dumps(dict(r))


# =================================================================================================== A-12
def test_A12_nothing_is_deleted_by_age_audit_and_results_kept_forever(world, fake_clock, cfg):
    w = world
    _to_final(w, fake_clock)
    teacher_login(w["teacher"])
    w["teacher"].post("/api/challenges/fruit/finalize", json={"confirm": "fruit"})
    tables = ("audit", "evals", "eval_results", "eval_scores", "commits", "entrants", "messages", "users",
              "challenge_state_log", "challenges")
    before = {t: db.scalar(f"SELECT count(*) FROM {t}") for t in tables}
    first_audit = db.one("SELECT * FROM audit ORDER BY id LIMIT 1")
    assert before["audit"] > 5 and before["eval_scores"] > 0
    fake_clock.advance(5 * 365 * 86400)                                       # five years later
    from hub.gt import store as gt_store
    security.purge_expired()
    users.purge_stale()
    gt_store.purge_expired(app_state.blobs())
    ops.retention(cfg)                                                        # the only age-based cleanup job
    after = {t: db.scalar(f"SELECT count(*) FROM {t}") for t in tables}
    assert after["audit"] >= before["audit"] and all(
        after[t] == before[t] for t in tables if t != "audit"), (before, after)
    assert dict(db.one("SELECT * FROM audit WHERE id=?", (first_audit["id"],))) == dict(first_audit)
    assert audit.verify_chain() == (True, None)


def test_A12_audit_rows_cannot_be_deleted_or_edited(client, cfg):
    setup_teacher(client, cfg)
    with pytest.raises(Exception, match="(?i)append|audit|abort|constraint|trigger"):
        db.run("DELETE FROM audit WHERE id=1")
    with pytest.raises(Exception, match="(?i)append|audit|abort|constraint|trigger"):
        db.run("UPDATE audit SET action='x' WHERE id=1")
    csv = client.get("/api/admin/audit.csv").text
    assert "system.start" in csv and "user.create_teacher" in csv


# =================================================================================================== O-34
def test_O34_whole_class_behind_one_address_only_the_account_is_throttled(client, cfg, new_client):
    setup_teacher(client, cfg)
    db.set_setting("per_ip_limits", False)                                    # what the installer sets for a NAT
    cl = []
    for i in range(25):                                                       # more than the 20/hour per-address cap
        c = new_client()
        assert signup(c, f"stud{i:02d}", f"Stud{i:02d}").status_code == 201, i
        cl.append(c)
    for i in range(50):                                                       # one student mistypes a lot
        assert login(new_client(), "stud00", "wrong-pass-x").json()["error"] == "login_wrong"
    assert login(new_client(), "stud00", "Good-Pass-123").status_code == 429  # that account is throttled ...
    for i in range(1, 25):                                                    # ... the other 24 are not
        assert login(new_client(), f"stud{i:02d}", "Good-Pass-123").status_code == 200, i


def test_O34_with_per_address_limits_on_one_mistyping_student_does_not_lock_the_others(client, cfg, new_client):
    setup_teacher(client, cfg)
    for i in range(4):
        signup(new_client(), f"stud{i:02d}", f"Stud{i:02d}")
    for _ in range(5):
        login(new_client(), "stud00", "wrong-pass-x")
    assert login(new_client(), "stud00", "Good-Pass-123").status_code == 429
    for i in range(1, 4):
        assert login(new_client(), f"stud{i:02d}", "Good-Pass-123").status_code == 200
    assert login(new_client(), "teacher1", PW).status_code == 200


# =================================================================================================== O-41
def test_O41_backup_file_is_private_to_its_owner(client, cfg, tmp_path):
    setup_teacher(client, cfg)
    r = ops.backup(cfg, tmp_path / "bk")
    p = Path(r["path"])
    assert p.suffix == ".chubbak" and (p.stat().st_mode & 0o777) == 0o600     # it holds the token and hidden labels
    import tarfile
    with tarfile.open(p) as t:
        assert "config/config.toml" in t.getnames()
    from hub.api import all_routes
    served = [x for x in all_routes() if "backup" in getattr(x, "path", "")
              and not getattr(x, "path", "").endswith("/backup-passphrase")]  # that one answers {set: bool} only
    assert not served                                                         # no web download of backups


def test_O41_backup_is_audited(client, cfg, tmp_path):
    setup_teacher(client, cfg)
    ops.backup(cfg, tmp_path / "bk")
    assert [r for r in db.all("SELECT action FROM audit") if r["action"].startswith(("ops.backup", "backup"))]


def test_O41_backup_optional_passphrase(client, cfg, tmp_path):
    from hub import cli
    setup_teacher(client, cfg)
    dest = tmp_path / "enc.chubbak"
    try:
        rc = cli.main(["--data", str(cfg.data_dir), "backup", str(dest), "--passphrase", "s3cret-phrase"])
    except SystemExit:
        pytest.fail("--passphrase is not accepted")
    import tarfile
    assert rc == 0 and not tarfile.is_tarfile(dest)                           # encrypted: not readable as a plain tar


# =================================================================================================== O-46
def test_O46_run_logs_are_capped_at_64_kb():
    from hub.sandbox.driver import _LogTail
    t = _LogTail()
    for _ in range(300):                                                      # ~20 MB of miner chatter
        t.feed(b"x" * 65536)
    out = t.text().encode()
    assert len(out) <= 64 * 1024 and b"truncated" in out
    small = _LogTail()
    small.feed(b"hello")
    assert small.text() == "hello"


def test_O46_hub_logs_rotate_5_files_of_5_mb():
    inst = (ROOT / "bundle/linux/install.sh").read_text()
    block = re.search(r"cat > /etc/logrotate\.d/challenge-hub <<LR\n(.*?)\nLR\n", inst, re.S).group(1)
    assert "$INSTALL/logs/*.log" in block
    assert re.search(r"^\s*size 5M\s*$", block, re.M) and re.search(r"^\s*rotate 5\s*$", block, re.M)
    unit = (ROOT / "bundle/linux/systemd/challenge-hub.service").read_text()
    assert "StandardOutput=append:/opt/challenge-hub/logs/hub.log" in unit   # the hub log is inside the rotated glob


# =================================================================================================== O-48
def test_O48_site_timezone_setting_then_os_default_and_label(client, cfg, monkeypatch):
    from hub import app as app_mod
    cfg.timezone = "Asia/Tokyo"
    assert app_mod.site_timezone(cfg) == "Asia/Tokyo"                          # explicit setting wins
    cfg.timezone = ""
    real_read = Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **k: "Europe/Berlin\n" if str(self) == "/etc/timezone"
                        else real_read(self, *a, **k))
    assert app_mod.site_timezone(cfg) == "Europe/Berlin"                       # default from the OS
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **k: (_ for _ in ()).throw(OSError())
                        if str(self) == "/etc/timezone" else real_read(self, *a, **k))
    monkeypatch.setattr(app_mod.os, "readlink", lambda p: "/usr/share/zoneinfo/America/Chicago")
    assert app_mod.site_timezone(cfg) == "America/Chicago"
    monkeypatch.setattr(app_mod.os, "readlink", lambda p: (_ for _ in ()).throw(OSError()))
    assert app_mod.site_timezone(cfg) == "UTC"
    setup_teacher(client, cfg)
    assert client.get("/api/state").json()["timezone"] == client.get("/api/admin/health").json()["timezone"]


def test_O48_label_shown_is_the_configured_zone(tmp_path, fake_clock):
    cfg2 = config.load(tmp_path / "d2")
    config.set_value(cfg2, "site", "timezone", "Asia/Tokyo")
    cfg2 = config.load(tmp_path / "d2")
    from hub.app import create_app
    a = create_app(cfg2, start_background=False)
    with TestClient(a, base_url="http://127.0.0.1") as c:
        assert c.get("/api/state").json()["timezone"] == "Asia/Tokyo"
    db.close_thread()


def test_O48_dst_safe_day_boundary_and_eval_hours(client, cfg, fake_clock):
    from hub.schedule import in_hours, tz
    setup_teacher(client, cfg)
    cfg.timezone = "America/New_York"                                         # DST starts 2026-03-08 02:00 local
    new_challenge(client)
    ch = challenges.by_slug("fruit-2026")
    for iso, day in (("2026-03-08T04:59:00Z", "2026-03-07"), ("2026-03-08T05:00:00Z", "2026-03-08"),   # 00:00 EST
                     ("2026-03-09T03:59:00Z", "2026-03-08"),                  # 23:59 EDT (a 23-hour day)
                     ("2026-03-09T04:00:00Z", "2026-03-09"),
                     ("2026-11-01T03:59:00Z", "2026-10-31"), ("2026-11-01T04:00:00Z", "2026-11-01"),
                     ("2026-11-02T04:59:00Z", "2026-11-01"),                  # 23:59 EST (a 25-hour day)
                     ("2026-11-02T05:00:00Z", "2026-11-02")):
        fake_clock.set(iso)
        assert commits._local_day(ch) == day, iso
    hours = {"enabled": True, "days": list(range(7)), "start": "08:00", "end": "18:00"}
    zone = tz("America/New_York")
    ts = lambda s: clock.to_ts(s)                                             # noqa: E731
    assert not in_hours(ts("2026-03-09T11:59:00Z"), hours, zone)              # 07:59 EDT
    assert in_hours(ts("2026-03-09T12:00:00Z"), hours, zone)                  # 08:00 EDT (07:00 if DST were ignored)
    assert in_hours(ts("2026-03-06T13:00:00Z"), hours, zone)                  # 08:00 EST before the change


# ============================================================================== avatars on the TV board (no sign-in)
def test_S09_avatar_readable_without_sign_in_but_only_for_current_users(client, cfg, new_client):
    setup_teacher(client, cfg)
    s = new_client()
    uid = signup(s, "minsu", "Minsu").json()["user"]["id"]
    approve(client, uid)
    url = s.post("/api/me/avatar", content=_png(), headers={"X-CHUB": "1"}).json()["avatar"]
    anon = new_client()                                                       # the TV screen: no cookie at all
    r = anon.get(url)
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    assert "nosniff" in r.headers["x-content-type-options"] and r.headers["cache-control"].startswith("public")
    assert anon.get("/api/blob/avatar/" + "0" * 64).status_code == 404       # random digest
    assert anon.get("/api/blob/avatar/..%2f..%2fconfig.toml").status_code == 404
    client.post(f"/api/users/{uid}/avatar-reset", json={})                    # picture gone -> no longer served
    assert anon.get(url).status_code == 404
    url = s.post("/api/me/avatar", content=_png(), headers={"X-CHUB": "1"}).json()["avatar"]
    client.post(f"/api/users/{uid}/remove", json={"password": PW})            # removed user -> 404
    assert anon.get(url).status_code == 404


# ------------------------------------------------------------------------- O-41 passphrase: restore and site setting
def test_O41_encrypted_backup_restores_only_with_the_passphrase(client, cfg, tmp_path):
    from hub import ops
    setup_teacher(client, cfg)
    out = ops.backup(cfg, tmp_path, tag="t", passphrase="correct horse 9")
    assert out["encrypted"] and ops.verify_backup(out["path"])["ok"] is False                 # cannot check without it
    assert ops.verify_backup(out["path"], "correct horse 9", tmp_path)["ok"] is True
    assert ops.verify_backup(out["path"], "wrong horse 99", tmp_path).get("wrong_passphrase") is True
    db.close_thread() if hasattr(db, "close_thread") else None
    with pytest.raises(ops.OpsError, match="encrypted"):
        ops.restore(cfg, out["path"])
    with pytest.raises(ops.OpsError, match="Wrong passphrase"):
        ops.restore(cfg, out["path"], passphrase="wrong horse 99")
    assert not list(cfg.path("tmp").glob("restore-*"))                                      # no plain copy left behind


def test_O41_site_setting_is_write_only_and_used_by_backups(client, cfg, tmp_path):
    from hub import ops
    setup_teacher(client, cfg)
    assert client.get("/api/admin/backup-passphrase").json() == {"set": False}
    r = client.put("/api/admin/backup-passphrase", json={"password": "wrong", "passphrase": "correct horse 9"})
    assert r.status_code in (401, 403)
    r = client.put("/api/admin/backup-passphrase", json={"password": "Correct-Horse-9", "passphrase": "short"})
    assert r.status_code == 400 and r.json()["error"] == "backup_passphrase_invalid"
    r = client.put("/api/admin/backup-passphrase", json={"password": "Correct-Horse-9", "passphrase": "correct horse 9"})
    assert r.status_code == 200 and r.json() == {"set": True}
    assert "correct horse 9" not in client.get("/api/admin/backup-passphrase").text
    assert "correct horse 9" not in json.dumps([dict(x) for x in db.all("SELECT * FROM audit")])
    assert oct(cfg.path("config.toml").stat().st_mode & 0o777) == "0o600"
    from hub import config
    c2 = config.load(cfg.data_dir)
    assert c2.backup_passphrase == "correct horse 9"
    import tarfile
    out = ops.backup(c2, tmp_path, tag="nightly-like")                                       # no passphrase given → config's
    assert out["encrypted"] and not tarfile.is_tarfile(out["path"])
    r = client.put("/api/admin/backup-passphrase", json={"password": "Correct-Horse-9", "passphrase": ""})
    assert r.json() == {"set": False} and config.load(cfg.data_dir).backup_passphrase == ""


def test_O41_encrypted_backup_restores_with_the_right_passphrase(client, cfg, tmp_path):
    from hub import ops
    setup_teacher(client, cfg)
    out = ops.backup(cfg, tmp_path, tag="t", passphrase="correct horse 9")
    db.run("UPDATE users SET nickname='Changed' WHERE role='teacher'")        # a change made after the backup
    r = ops.restore(cfg, out["path"], passphrase="correct horse 9")
    assert r["restored_from"] == out["path"]
    db.init(cfg.db_path)
    assert db.scalar("SELECT nickname FROM users WHERE role='teacher'") == "MsLee"           # the backup's state is back
    assert not list(cfg.path("tmp").glob("restore-*"))                                      # the plain copy is gone
    assert not [p for p in cfg.data_dir.rglob("*.chubbak") if p.parent.name.startswith("restore-")]
