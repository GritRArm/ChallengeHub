"""Creating and duplicating a challenge from the site (GR-01 "duplicate the challenge to change the mode"),
and the About fields (title, spec, classes, repo names) the control panel edits."""
from __future__ import annotations

from hub import db
from tests.api.conftest import setup_teacher
from tests.api.test_challenges_groups import force_state, make_student, new_challenge


def test_GR01_duplicate_copies_setup_into_a_new_draft(client, new_client, cfg):
    setup_teacher(client, cfg)
    src = new_challenge(client, "fruit-2026", mode="individual")
    r = client.patch("/api/challenges/fruit-2026", json={
        "row_version": src["row_version"], "spec_md": "## Task\nFind fruit.", "visibility": "public",
        "repo_name": "tv-fruit", "settings": {"theta": 45, "interval_min": 20}})
    assert r.status_code == 200, r.text
    s, uid = make_student(client, new_client, "aiko", "Aiko")
    force_state("fruit-2026", "open")
    assert s.post("/api/challenges/fruit-2026/join", json={}).status_code in (200, 201)

    r = client.post("/api/challenges/fruit-2026/duplicate", json={"slug": "fruit-2027", "title": "Fruit Detect 2027"})
    assert r.status_code == 201, r.text
    ch = r.json()["challenge"]
    assert ch["state"] == "draft" and ch["title"] == "Fruit Detect 2027"
    assert [c["key"] for c in ch["classes"]] == ["apple", "banana", "orange"]
    assert ch["spec_md"] == "## Task\nFind fruit." and ch["visibility"] == "public" and ch["repo_name"] == "tv-fruit"
    assert ch["settings"]["theta"] == 45 and ch["settings"]["interval_min"] == 20
    assert ch["start_at"] is None and ch["end_at"] is None                       # dates are not copied
    cid = ch["id"]
    assert db.scalar("SELECT count(*) FROM entrants WHERE challenge_id=?", (cid,), 0) == 0
    assert db.scalar("SELECT count(*) FROM challenge_images WHERE challenge_id=?", (cid,), 0) == 0
    assert db.scalar("SELECT count(*) FROM channels WHERE challenge_id=?", (cid,), 0) == 1
    # the reason to duplicate: the copy is a draft, so the entry mode can change there (frozen on the source)
    r = client.patch("/api/challenges/fruit-2027", json={"row_version": ch["row_version"], "mode": "group"})
    assert r.status_code == 200 and r.json()["challenge"]["mode"] == "group"
    src_now = client.get("/api/challenges/fruit-2026").json()["challenge"]
    r = client.patch("/api/challenges/fruit-2026", json={"row_version": src_now["row_version"], "mode": "group"})
    assert r.status_code == 409 and r.json()["error"] == "frozen_after_open"
    a = db.one("SELECT * FROM audit WHERE action='challenge.duplicate'")
    assert a is not None and '"fruit-2026"' in a["after"]


def test_GR01_duplicate_refuses_taken_or_bad_slug_and_non_teachers(client, new_client, cfg):
    setup_teacher(client, cfg)
    new_challenge(client, "fruit-2026")
    assert client.post("/api/challenges/fruit-2026/duplicate", json={"slug": "fruit-2026"}).status_code == 409
    assert client.post("/api/challenges/fruit-2026/duplicate", json={"slug": "Bad Slug!"}).status_code == 400
    s, _ = make_student(client, new_client, "aiko", "Aiko")
    force_state("fruit-2026", "open")
    assert s.post("/api/challenges/fruit-2026/duplicate", json={"slug": "x-copy"}).status_code in (403, 404)
    assert client.post("/api/challenges/no-such/duplicate", json={"slug": "x-copy"}).status_code == 404


def test_I17_about_fields_classes_lock_after_open_but_title_spec_repo_stay_editable(client, cfg):
    setup_teacher(client, cfg)
    ch = new_challenge(client, "fruit-2026")
    r = client.patch("/api/challenges/fruit-2026", json={
        "row_version": ch["row_version"], "classes": [{"key": "apple", "name": "Apple"}, {"key": "pear", "name": "Pear"}]})
    assert r.status_code == 200 and [c["name"] for c in r.json()["challenge"]["classes"]] == ["Apple", "Pear"]
    force_state("fruit-2026", "open")
    ch = client.get("/api/challenges/fruit-2026").json()["challenge"]
    r = client.patch("/api/challenges/fruit-2026", json={"row_version": ch["row_version"], "classes": ["apple"]})
    assert r.status_code == 409 and r.json()["error"] == "frozen_after_open"
    r = client.patch("/api/challenges/fruit-2026", json={"row_version": ch["row_version"], "title": "Fruit 2026 (v2)",
                                                         "spec_md": "new rules", "repo_name": "tv-fruit-v2"})
    assert r.status_code == 200, r.text
    got = r.json()["challenge"]
    assert (got["title"], got["spec_md"], got["repo_name"]) == ("Fruit 2026 (v2)", "new rules", "tv-fruit-v2")


# ------------------------------------------------------------------------------------------- G-21 private repo
import json  # noqa: E402

import pytest  # noqa: E402

from hub import commits, fetch, gogs  # noqa: E402
from tests.api.test_eval_cycle import drain, world  # noqa: E402,F401  (fixture)


@pytest.mark.parametrize("visibility,private,expected", [
    ("public", True, "rejected"),       # public track: everyone's code is public, so a private repo is refused
    ("public", False, "active"),
    ("private", True, "active"),        # private mode: a private repo (bot as collaborator) is normal
])
def test_G21_public_mode_blocks_a_private_repo_at_commit(world, monkeypatch, visibility, private, expected):
    monkeypatch.setattr(commits, "client", lambda: object())
    monkeypatch.setattr(commits, "_gogs_health_blocks", lambda: None)

    def fake_fetch(client, owner, repo, sha, *, expected_owner_id, expected_repo_id=None, blobs=None,
                   snapshots_dir=None, commit_id=None, limits=None, tmp_dir=None):
        snap = snapshots_dir / str(commit_id)
        snap.mkdir(parents=True, exist_ok=True)
        (snap / "miner.py").write_text("# fake miner " + sha)
        (snap / "behaviour.json").write_text(json.dumps({"mode": "perfect"}))
        info = gogs.RepoInfo.__new__(gogs.RepoInfo)
        object.__setattr__(info, "private", private)
        return fetch.SnapshotResult(True, files=[{"path": "miner.py", "size": 10, "sha256": "x" * 64}],
                                    model_hash=f"m-{sha[:6]}", content_hash=f"c-{sha[:6]}", snapshot_dir=snap,
                                    commit_sha=sha, repo=info)
    monkeypatch.setattr(fetch, "fetch_snapshot", fake_fetch)
    from hub import db as _db
    _db.run("UPDATE challenges SET visibility=? WHERE slug='fruit'", (visibility,))
    s = world["ents"]["perfect"]["client"]
    r = s.post("/api/challenges/fruit/commits", json={"sha": "9" * 40, "idem": "g21"})
    assert r.status_code in (200, 201, 202), r.text
    drain()
    row = _db.one("SELECT state, reason_code FROM commits WHERE sha=?", ("9" * 40,))
    assert row["state"] == expected, dict(row)
    if expected == "rejected":
        assert row["reason_code"] == "repo_must_be_public"


# ------------------------------------------------------------------------------------------- G-31 re-link all
def test_G31_relink_all_takes_new_ids_by_name_after_gogs_reinstall(client, new_client, cfg, monkeypatch):
    from types import SimpleNamespace as NS
    setup_teacher(client, cfg)
    new_challenge(client, "fruit-2026")
    s1, u1 = make_student(client, new_client, "aiko", "Aiko", gogs_uid=11)
    s2, u2 = make_student(client, new_client, "lucas", "Lucas", gogs_uid=12)
    force_state("fruit-2026", "open")
    assert s1.post("/api/challenges/fruit-2026/join", json={}).status_code in (200, 201)
    db.run("UPDATE entrants SET repo_owner_name='aiko', repo_owner_id=11, repo_id=501 WHERE challenge_id="
           "(SELECT id FROM challenges WHERE slug='fruit-2026')")
    db.set_setting("gogs.ids_reset", {"kind": "gogs_ids_reset", "mismatched": 2, "checked": 2})

    class FakeGogs:                         # the reinstalled Gogs: same names, new ids; lucas was not re-created
        def resolve_owner(self, name):
            if name == "aiko":
                return NS(kind="user", id=901, name="aiko")
            raise gogs.NotFound(name)

        def get_repo(self, owner, repo):
            return NS(id=7001, owner_id=901, private=False)
    monkeypatch.setattr(commits, "client", lambda: FakeGogs())

    assert client.post("/api/admin/gogs/relink-all", json={"password": "wrong"}).status_code in (401, 403)
    r = client.post("/api/admin/gogs/relink-all", json={"password": "Correct-Horse-9"})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["users"] == {"ok": 1, "missing": ["lucas"]} and out["repos"]["ok"] == 1
    assert db.one("SELECT gogs_uid, gogs_state FROM users WHERE id=?", (u1,))["gogs_uid"] == 901
    assert db.one("SELECT gogs_uid FROM users WHERE id=?", (u2,))["gogs_uid"] == 12          # never guessed
    e = db.one("SELECT repo_id, repo_owner_id FROM entrants WHERE repo_owner_name='aiko'")
    assert (e["repo_id"], e["repo_owner_id"]) == (7001, 901)
    assert not db.get_setting("gogs.ids_reset")
    assert db.one("SELECT 1 FROM audit WHERE action='gogs.relink_all'") is not None


def test_L01_open_check_explains_with_numbers(client, cfg):
    """The control panel's 'Ready to open?' list: problems block, warnings advise, details carry the numbers."""
    import json as _json
    setup_teacher(client, cfg)
    new_challenge(client, "fruit-2026")
    r = client.get("/api/challenges/fruit-2026/open-check").json()
    assert "final_empty" in r["problems"] and any(c in r["problems"] for c in ("live_below_n", "pool_small"))
    code = "live_below_n" if "live_below_n" in r["problems"] else "pool_small"
    assert r["details"][code]["have"] == 0 and r["details"][code]["need"] >= 1
    assert r["details"]["final_empty"] == {"have": 0, "need": 1}
    texts = _json.load(open("static/texts/en.json"))
    for c in r["problems"] + r["warnings"]:
        assert f"control.problem.{c.split(':')[0]}" in texts, c                 # every item has plain words


def test_G25_save_and_test_records_the_real_result(client, cfg, monkeypatch):
    """Admin › Gogs "Save and test": a refused token must show "Token refused" (and block commits, like the repo
    watch does), not keep an old "Connected"; a good token sets "Connected" again; Gogs down shows "Not reachable"."""
    from types import SimpleNamespace as NS
    from hub import commits, gogs
    setup_teacher(client, cfg)
    answer = {"e": None}

    class FakeGogs:
        def whoami(self):
            if answer["e"]:
                raise answer["e"]
            return NS(name="challenge-bot", id=5)
    monkeypatch.setattr(commits, "client", lambda: FakeGogs())
    body = {"password": "Correct-Horse-9", "base_url": "http://gogs.lan:3000", "bot_user": "challenge-bot", "token": "a" * 40}
    r = client.put("/api/admin/gogs", json=body).json()
    assert r["whoami"] == "challenge-bot" and db.get_setting("gogs.health")["state"] == "ok"
    answer["e"] = gogs.Unauthorized("401", status=401)
    r = client.put("/api/admin/gogs", json={**body, "token": "b" * 40}).json()
    assert r["test_error"] == "Unauthorized"
    assert client.get("/api/admin/gogs").json()["health"]["state"] == "token_rejected"
    try:
        commits._gogs_health_blocks()
        raise AssertionError("commits must be blocked while the token is refused")
    except Exception as e:
        assert "gogs_token_rejected" in str(getattr(e, "code", e))
    answer["e"] = gogs.Unreachable("connection refused")
    client.put("/api/admin/gogs", json=body)
    assert db.get_setting("gogs.health")["state"] == "unreachable"
    answer["e"] = None
    client.put("/api/admin/gogs", json=body)
    assert db.get_setting("gogs.health")["state"] == "ok"
    import json as _json
    for f, prefix in (("static/texts/en.teacher.json", "gogs.state."), ("static/texts/en.json", "gogs_state.")):
        texts = _json.load(open(f))
        for st in ("ok", "unknown", "token_rejected", "forbidden", "unreachable"):     # every state the hub writes has words
            assert prefix + st in texts, prefix + st
