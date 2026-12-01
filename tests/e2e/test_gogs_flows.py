"""Gogs flows against the real dev instance (docker gogs/gogs:0.14.4). IDs of docs/edge-cases.md in the names."""
from __future__ import annotations

import threading

import pytest

from conftest import link_entrant
from gitbuild_e2e import GOOD_MINER, ONNX, good
from hub import clock, db
from hub import fetch as F
from hub import gogs as G
from hub import watch as W


# ----------------------------------------------------------------------------------------- facts
def test_facts_default_branch_and_repo_json(gogs, client, student):
    gogs.create_repo(student, "tv")
    info = client.get_repo(student.name, "tv")
    assert info.empty and info.default_branch == "master" and not info.fork and not info.mirror
    assert info.owner_id == student.id and info.owner_name == student.name and info.id > 0
    gogs.push(student, "tv", good())
    info = client.get_repo(student.name, "tv")
    assert not info.empty and info.size > 0 and info.parent is None
    assert info.can_pull and not info.can_push


def test_G27_header_token_only_query_token_ignored(gogs, bot, student):
    gogs.create_repo(student, "priv", private=True)
    gogs.push(student, "priv", good())
    path = f"/api/v1/repos/{student.name}/priv"
    assert gogs.raw("GET", path, token=student.token).status == 200
    assert gogs.raw("GET", path + f"?token={student.token}").status == 404          # query token = anonymous
    assert gogs.raw("GET", path + f"?access_token={student.token}").status == 404
    assert gogs.raw("GET", "/api/v1/user", headers={"Authorization": f"Bearer {student.token}"}).status == 401


def test_G25_bad_token_is_401_on_login_only_endpoints_404_on_private_repo(gogs, client, student):
    gogs.create_repo(student, "priv2", private=True)
    bad = G.GogsClient(gogs.base_url, "0" * 40, sleep=lambda s: None)
    with pytest.raises(G.Unauthorized):
        bad.whoami()
    h = bad.health()
    assert h["reachable"] and not h["token_ok"] and h["error"] == "unauthorized"
    with pytest.raises(G.NotFound):                      # a rejected token looks like "no access" here
        bad.get_repo(student.name, "priv2")
    assert bad.get_user(student.name).id == student.id   # public data still answers


def test_G27_real_error_text_has_no_token(gogs, bot, student):
    c = G.GogsClient(gogs.base_url, bot.token, sleep=lambda s: None)
    with pytest.raises(G.NotFound) as e:
        c.get_repo(student.name, "does-not-exist")
    assert bot.token not in str(e.value) and bot.token not in repr(e.value)


# ------------------------------------------------------------------------------------------ G-01..G-04
def test_G02_letter_case_resolved_to_canonical(client, student):
    o = client.resolve_owner(student.name.upper())
    assert (o.kind, o.id, o.name) == ("user", student.id, student.name)


def test_G03_user_not_found(client):
    with pytest.raises(G.NotFound):
        client.resolve_owner("no-such-user-xyz")


def test_G04_org_entered_in_individual_mode_is_detected(gogs, client, student, uniq):
    org = gogs.create_org(student, uniq("org"))
    o = client.resolve_owner(org.name)
    assert o.kind == "org" and o.id == org.id


def test_GR16_user_entered_as_org(gogs, client, student, uniq):
    with pytest.raises(G.NotFound):
        client.get_org(student.name)
    org = gogs.create_org(student, uniq("org"))
    assert client.get_org(org.name).id == org.id


def test_G20_wrong_owner_type_is_visible_on_the_repo_owner(gogs, client, student, uniq):
    org = gogs.create_org(student, uniq("org"))
    gogs.create_repo(student, "tv", org=org.name)
    assert client.get_repo(org.name, "tv").owner_id == org.id
    assert client.resolve_owner(org.name).kind == "org" and client.resolve_owner(student.name).kind == "user"


# ------------------------------------------------------------------------------------- verify G-06…G-11
def verify(client, owner, repo, claimed, code, **kw):
    return G.check_verify_file(client, owner, repo, expected_code=code, claimed_id=claimed, **kw)


def test_G07_correct_wrong_and_replaced_code(gogs, client, student):
    gogs.create_repo(student, "v")
    code, old = G.generate_code(), G.generate_code()
    gogs.push(student, "v", {".verify": old + "\n"})
    r = verify(client, student.name, "v", student.id, code, old_codes=[old])
    assert not r.ok and r.key == G.V_REPLACED_CODE and r.params["current"] == code        # G-07 shows current code
    gogs.push(student, "v", {".verify": "CHUB-ZZZZ-YYYY\n"})
    r = verify(client, student.name, "v", student.id, code)
    assert r.key == G.V_WRONG_CODE and r.params["current"] == code
    gogs.push(student, "v", {".verify": "﻿" + code.lower() + "\r\n"})
    r = verify(client, student.name, "v", student.id, code)
    assert r.ok and r.key == G.V_OK and r.used_code == code                                # G-06 case/BOM/CRLF


def test_G08_expired_code_is_reported(gogs, client, student):
    gogs.create_repo(student, "v")
    code = G.generate_code()
    gogs.push(student, "v", {".verify": code})
    assert verify(client, student.name, "v", student.id, code, code_expired=True).key == G.V_EXPIRED


def test_G09_wrong_place_lists_branch_path_and_near_misses(gogs, client, student):
    gogs.create_repo(student, "v")
    code = G.generate_code()
    gogs.push(student, "v", {"verify.txt": code, "docs/.verify": code, "README.md": "x"})
    gogs.push_new_branch(student, "v", "dev", {".verify": code})
    r = verify(client, student.name, "v", student.id, code)
    assert not r.ok and r.key == G.V_FILE_MISSING
    assert r.params == {"branch": "master", "path": ".verify"}
    hints = {(k, tuple(sorted(p.items()))) for k, p in r.hints}
    assert (G.H_WRONG_NAME, (("path", "verify.txt"),)) in hints
    assert (G.H_SUBFOLDER, (("path", "docs/.verify"),)) in hints
    assert (G.H_OTHER_BRANCH, (("branch", "dev"),)) in hints


def test_G10_404_private_without_bot_access(gogs, client, student):
    gogs.create_repo(student, "secret", private=True)
    gogs.push(student, "secret", {".verify": "x"})
    r = verify(client, student.name, "secret", student.id, "CHUB-AAAA-BBBB")
    assert r.key == G.V_REPO_NOT_FOUND and (G.H_PRIVATE_NO_ACCESS, {}) in r.hints
    r = verify(client, student.name, "nonexistent", student.id, "CHUB-AAAA-BBBB")
    assert r.key == G.V_REPO_NOT_FOUND
    gogs.add_collaborator(student, student.name, "secret", "challenge-bot")
    assert verify(client, student.name, "secret", student.id, "CHUB-AAAA-BBBB").key == G.V_NO_CODE


def test_G11_code_placed_by_a_collaborator_does_not_count(gogs, client, student, uniq):
    other = gogs.create_user(uniq("oth"))
    gogs.create_repo(student, "v")
    gogs.add_collaborator(student, student.name, "v", other.name, "write")
    code = G.generate_code()
    gogs.push(other, "v", {".verify": code}, owner=student.name)         # the collaborator pushes into alice's repo
    r = verify(client, student.name, "v", other.id, code)                # ...and claims to be 'other'
    assert not r.ok and r.key == G.V_OWNER_MISMATCH and r.params["repo_owner"] == student.name


def test_G17_empty_repo(gogs, client, student):
    gogs.create_repo(student, "e")
    assert client.heads(student.name, "e") == []                         # Gogs answers 500 on /branches
    with pytest.raises(G.BadResponse):
        client.list_branches(student.name, "e")
    assert verify(client, student.name, "e", student.id, "CHUB-AAAA-BBBB").key == G.V_REPO_EMPTY
    gogs.push(student, "e", good())
    assert client.heads(student.name, "e")[0].name == "master"


def test_G18_default_branch_is_master_and_branches_are_listed(gogs, client, student):
    gogs.create_repo(student, "b")
    s1 = gogs.push(student, "b", good())
    s2 = gogs.push_new_branch(student, "b", "feature/x", {"a.txt": "1"})
    heads = {b.name: b.sha for b in client.heads(student.name, "b")}
    assert heads == {"master": s1, "feature/x": s2}                       # branches API commit.id = head SHA
    assert client.get_branch(student.name, "b", "feature/x").sha == s2
    gogs.set_default_branch(student, student.name, "b", "feature/x")
    assert client.get_repo(student.name, "b").default_branch == "feature/x"


def test_G18_raw_by_branch_and_by_sha(gogs, client, student):
    gogs.create_repo(student, "r")
    s1 = gogs.push(student, "r", {".verify": "one"})
    gogs.push(student, "r", {".verify": "two"})
    assert client.get_raw(student.name, "r", "master", ".verify") == b"two"
    assert client.get_raw(student.name, "r", s1, ".verify") == b"one"
    with pytest.raises(G.NotFound):
        client.get_raw(student.name, "r", "nope", ".verify")
    with pytest.raises(G.NotFound):
        client.get_raw(student.name, "r", "master", "missing")
    gogs.push(student, "r", {"d/x": "1"})
    with pytest.raises(G.BadResponse):                                    # a directory is a 500
        client.get_raw(student.name, "r", "master", "d")
    gogs.push(student, "r", {"big": "x" * 5000})
    with pytest.raises(G.TooLarge):
        client.get_raw(student.name, "r", "master", "big", max_bytes=1000)


# ----------------------------------------------------------------------------- G-13…G-16, G-19…G-23
def test_G13_repo_rename_keeps_the_id_and_user_rename_keeps_the_uid(gogs, client, student, uniq):
    gogs.create_repo(student, "old")
    rid = client.get_repo(student.name, "old").id
    gogs.rename_repo(student, student.name, "old", "new")
    with pytest.raises(G.NotFound):
        client.get_repo(student.name, "old")
    assert client.get_repo(student.name, "new").id == rid
    uid, old = student.id, student.name
    new = uniq("ren")
    gogs.rename_user_web(student, new)
    assert client.get_user(new).id == uid
    with pytest.raises(G.NotFound):
        client.get_user(old)


def test_G14_account_deleted_and_name_reused_gets_a_new_uid(gogs, client, uniq):
    n = uniq("gone")
    u = gogs.create_user(n)
    gogs.delete_user(n)
    with pytest.raises(G.NotFound):
        client.get_user(n)
    u2 = gogs.create_user(n)
    assert client.get_user(n).id == u2.id != u.id


def test_G15_repo_transferred_owner_id_changes(gogs, client, student, uniq):
    new_owner = gogs.create_user(uniq("new"))
    gogs.create_repo(student, "t")
    gogs.push(student, "t", good())
    info = client.get_repo(student.name, "t")
    gogs.transfer_repo(student, student.name, "t", new_owner.name)
    with pytest.raises(G.NotFound):
        client.get_repo(student.name, "t")
    moved = client.get_repo(new_owner.name, "t")
    assert moved.id == info.id and moved.owner_id == new_owner.id != info.owner_id


def test_G16_repo_deleted_then_recreated_has_a_new_id(gogs, client, student):
    gogs.create_repo(student, "d")
    rid = client.get_repo(student.name, "d").id
    gogs.delete_repo(student, student.name, "d")
    with pytest.raises(G.NotFound):
        client.get_repo(student.name, "d")
    gogs.create_repo(student, "d")
    assert client.get_repo(student.name, "d").id != rid


def test_G19_fork_has_parent_and_mirror_is_flagged(gogs, client, student, uniq):
    gogs.create_repo(student, "src")
    gogs.push(student, "src", good())
    forker = gogs.create_user(uniq("fk"))
    rid = client.get_repo(student.name, "src").id
    r = gogs._web_post(forker, f"/repo/fork/{rid}", {"user_id": str(forker.id), "repo_name": "copy"})
    assert r.status == 302
    f = client.get_repo(forker.name, "copy")
    assert f.fork and f.parent and f.parent["full_name"] == f"{student.name}/src" and f.parent["id"] == rid
    m = gogs.raw("POST", "/api/v1/repos/migrate", token=student.token,
                 json_body={"clone_addr": f"http://127.0.0.1:3000/{student.name}/src.git", "uid": student.id,
                            "repo_name": "mir", "mirror": True})
    assert m.status == 201
    assert client.get_repo(student.name, "mir").mirror is True


def test_G19_mirror_is_refused_by_fetch(gogs, client, student, hubenv):
    gogs.create_repo(student, "src")
    sha = gogs.push(student, "src", good())
    gogs.raw("POST", "/api/v1/repos/migrate", token=student.token,
             json_body={"clone_addr": f"http://127.0.0.1:3000/{student.name}/src.git", "uid": student.id,
                        "repo_name": "mir2", "mirror": True})
    info = client.get_repo(student.name, "mir2")
    with pytest.raises(F.FetchError) as e:
        F.fetch_snapshot(client, student.name, "mir2", sha, expected_owner_id=student.id,
                         expected_repo_id=info.id)
    assert e.value.code == "mirror_repo"


def test_G21_G22_visibility_flip_is_seen_in_repo_json(gogs, client, student):
    gogs.create_repo(student, "vis", private=False)
    gogs.push(student, "vis", good())
    assert client.get_repo(student.name, "vis").private is False
    gogs.set_private(student, student.name, "vis", True)
    with pytest.raises(G.NotFound):                  # private + bot has no access: invisible
        client.get_repo(student.name, "vis")
    gogs.add_collaborator(student, student.name, "vis", "challenge-bot")
    assert client.get_repo(student.name, "vis").private is True


def test_G23_bot_removed_as_collaborator(gogs, client, student):
    gogs.create_repo(student, "p", private=True)
    gogs.push(student, "p", good())
    gogs.add_collaborator(student, student.name, "p", "challenge-bot")
    assert client.get_repo(student.name, "p").can_pull
    gogs.remove_collaborator(student, student.name, "p", "challenge-bot")
    with pytest.raises(G.NotFound):
        client.get_repo(student.name, "p")


def test_G26_check_collaborator_needs_repo_admin_bot_gets_403(gogs, client, student):
    gogs.create_repo(student, "p", private=True)
    gogs.add_collaborator(student, student.name, "p", "challenge-bot")
    with pytest.raises(G.Forbidden):
        client.check_collaborator(student.name, "p", "challenge-bot")
    owner_client = G.GogsClient(gogs.base_url, student.token, sleep=lambda s: None)
    assert owner_client.check_collaborator(student.name, "p", "challenge-bot") is True
    assert owner_client.check_collaborator(student.name, "p", student.name + "-nobody") is False   # 422 unknown user
    assert owner_client.check_collaborator(student.name, "p", "challenge-bot") is True


def test_G26_git_over_http_probe(gogs, client, student):
    gogs.create_repo(student, "h")
    gogs.push(student, "h", good())
    assert client.git_http_ok(student.name, "h") is True
    assert client.git_http_ok(student.name, "nope") is False
    h = client.health(probe_repo=(student.name, "h"))
    assert h["token_ok"] and h["git_http"] is True and h["bot"] == "challenge-bot"


# ------------------------------------------------------------------------------------------------ groups
def test_GR17_org_verification_uses_org_id_and_org_repo(gogs, client, student, uniq):
    org = gogs.create_org(student, uniq("grp"))
    gogs.create_repo(student, "tv", org=org.name, private=False)
    code = G.generate_code()
    gogs.push(student, "tv", {".verify": code}, owner=org.name)
    r = verify(client, org.name, "tv", org.id, code)
    assert r.ok
    r = verify(client, org.name, "tv", student.id, code)                   # claiming the leader's id: no
    assert r.key == G.V_OWNER_MISMATCH


def test_GR18_org_renamed_deleted_recreated_by_id(gogs, client, student, uniq):
    n = uniq("grp")
    org = gogs.create_org(student, n)
    assert client.resolve_owner(n).id == org.id
    gogs.delete_org(student, n)
    with pytest.raises(G.NotFound):
        client.resolve_owner(n)
    org2 = gogs.create_org(student, n)
    assert client.resolve_owner(n).id == org2.id != org.id


def test_GR20_only_public_org_memberships_are_listed(gogs, client, student, uniq):
    org = gogs.create_org(student, uniq("grp"))
    assert client.list_user_orgs(student.name) == []                       # private by default
    gogs._web_post(student, f"/org/{org.name}/members/action/public?uid={student.id}", {})
    assert [o.id for o in client.list_user_orgs(student.name)] == [org.id]


def test_GR21_org_creation_disabled_only_blocks_the_web_form(gogs_noorg):
    g = gogs_noorg
    u = g.create_user("leader")
    r = g._web_post(u, "/org/create", {"org_name": "viaweb"})
    assert r.status == 404                                                  # the UI route is gone
    api = g.raw("POST", "/api/v1/user/orgs", token=u.token, json_body={"username": "viaapi"})
    assert api.status == 201                                                # the API still creates orgs


def test_GR22_private_org_repo_needs_bot_as_collaborator_or_read_team(gogs, bot, client, student, uniq):
    org = gogs.create_org(student, uniq("grp"))
    gogs.create_repo(student, "tv", org=org.name, private=True)
    gogs.push(student, "tv", good(), owner=org.name)
    with pytest.raises(G.NotFound):
        client.get_repo(org.name, "tv")
    assert gogs.add_collaborator(student, org.name, "tv", "challenge-bot").status == 204      # collaborators work on org repos
    assert client.get_repo(org.name, "tv").can_pull
    gogs.remove_collaborator(student, org.name, "tv", "challenge-bot")
    with pytest.raises(G.NotFound):
        client.get_repo(org.name, "tv")
    # the read-team way
    gogs._web_post(student, f"/org/{org.name}/teams/new", {"team_name": "readers", "permission": "read"})
    cookies, csrf = gogs._web_login(student)
    ck = "; ".join(f"{k}={v}" for k, v in cookies.items())
    import urllib.parse as up
    hdr = {"Content-Type": "application/x-www-form-urlencoded", "Cookie": ck}
    gogs.raw("POST", f"/org/{org.name}/teams/readers/action/add",
             data=up.urlencode({"_csrf": csrf, "uid": bot.id, "uname": "challenge-bot"}).encode(), headers=hdr)
    gogs.raw("POST", f"/org/{org.name}/teams/readers/action/repo/add?action=add",
             data=up.urlencode({"_csrf": csrf, "repo_name": "tv"}).encode(), headers=hdr)
    assert client.get_repo(org.name, "tv").can_pull


# ---------------------------------------------------------------------------------------- fetch (C-17…)
def fetch_ok(client, student, repo, sha, hubenv, cid=1, **kw):
    info = client.get_repo(student.name, repo)
    return F.fetch_snapshot(client, student.name, repo, sha, expected_owner_id=student.id,
                            expected_repo_id=info.id, blobs=hubenv.blobs, snapshots_dir=hubenv.snaps,
                            commit_id=cid, **kw)


def test_fetch_snapshot_end_to_end_private_repo_with_basic_auth(gogs, client, student, hubenv):
    gogs.create_repo(student, "tv", private=True)
    gogs.add_collaborator(student, student.name, "tv", "challenge-bot")
    sha = gogs.push(student, "tv", good(**{"README.md": "hi", ".gitignore": "*.pyc\n"}))
    res = fetch_ok(client, student, "tv", sha, hubenv, cid=11)
    assert res.ok, res.rejection
    assert [f["path"] for f in res.files] == ["README.md", "miner.py", "model.onnx"]
    assert (hubenv.snaps / "11" / "model.onnx").read_bytes() == ONNX
    assert res.commit_sha == sha and res.repo.private and "fork" not in res.flags
    assert res.model_hash == F.model_hash_of([F.sha256(ONNX)])


def test_C02_fetch_old_sha_shallow_and_unreachable_sha(gogs, client, student, hubenv):
    gogs.create_repo(student, "tv")
    s1 = gogs.push(student, "tv", good())
    s2 = gogs.push(student, "tv", {"README.md": "two"})
    res = fetch_ok(client, student, "tv", s1, hubenv, cid=1)                # an older, still reachable SHA
    assert res.ok and "README.md" not in [f["path"] for f in res.files]
    res = fetch_ok(client, student, "tv", s2, hubenv, cid=2)
    assert res.ok and "README.md" in [f["path"] for f in res.files]
    with pytest.raises(F.FetchError) as e:
        fetch_ok(client, student, "tv", "1" * 40, hubenv, cid=3)
    assert e.value.code == "sha_unreachable"


def test_C37_force_pushed_away_sha_cannot_be_fetched(gogs, client, student, hubenv):
    gogs.create_repo(student, "tv")
    s1 = gogs.push(student, "tv", good())
    gogs.push(student, "tv", good(**{"README.md": "rewritten"}), fresh=True, force=True)
    with pytest.raises(F.FetchError) as e:
        fetch_ok(client, student, "tv", s1, hubenv)
    assert e.value.code == "sha_unreachable"


def test_C17_owner_changes_during_the_fetch_aborts(gogs, client, student, hubenv, uniq, monkeypatch):
    new_owner = gogs.create_user(uniq("new"))
    gogs.create_repo(student, "tv")
    sha = gogs.push(student, "tv", good())
    real = F.git_fetch

    def transfer_then_fetch(*a, **k):
        out = real(*a, **k)
        gogs.transfer_repo(student, student.name, "tv", new_owner.name)     # mid-flight
        return out
    monkeypatch.setattr(F, "git_fetch", transfer_then_fetch)
    with pytest.raises(F.FetchError) as e:
        fetch_ok(client, student, "tv", sha, hubenv)
    assert e.value.code == "repo_gone"          # the old path is gone; had it stayed, owner_changed would fire


def test_C17_owner_mismatch_before_fetch_G15_G16(gogs, client, student, hubenv, uniq):
    gogs.create_repo(student, "tv")
    sha = gogs.push(student, "tv", good())
    info = client.get_repo(student.name, "tv")
    with pytest.raises(F.FetchError) as e:
        F.fetch_snapshot(client, student.name, "tv", sha, expected_owner_id=student.id + 999,
                         expected_repo_id=info.id)
    assert e.value.code == "owner_changed"
    with pytest.raises(F.FetchError) as e:
        F.fetch_snapshot(client, student.name, "tv", sha, expected_owner_id=student.id,
                         expected_repo_id=info.id + 999)
    assert e.value.code == "repo_replaced"


def test_C21_C23_rules_through_a_real_fetch(gogs, client, student, hubenv):
    gogs.create_repo(student, "tv")
    sha = gogs.push(student, "tv", good(**{"w.pt": "x"}))
    res = fetch_ok(client, student, "tv", sha, hubenv)
    assert not res.ok and res.rejection.reason_code == "banned_ext" and res.rejection.path == "w.pt"
    sha = gogs.push(student, "tv", {}, delete=("w.pt",), symlinks={"link": "miner.py"})
    res = fetch_ok(client, student, "tv", sha, hubenv)
    assert res.rejection.reason_code == "symlink"
    sha = gogs.push(student, "tv", {}, delete=("link",), gitlinks={"sub": "1" * 40})
    res = fetch_ok(client, student, "tv", sha, hubenv)
    assert res.rejection.reason_code == "submodule"
    assert list(hubenv.blobs.iter_digests()) == []            # nothing stored for rejected commits


def test_G19_fork_is_allowed_with_a_flag(gogs, client, student, hubenv, uniq):
    gogs.create_repo(student, "src")
    sha = gogs.push(student, "src", good())
    forker = gogs.create_user(uniq("fk"))
    rid = client.get_repo(student.name, "src").id
    gogs._web_post(forker, f"/repo/fork/{rid}", {"user_id": str(forker.id), "repo_name": "copy"})
    info = client.get_repo(forker.name, "copy")
    res = F.fetch_snapshot(client, forker.name, "copy", sha, expected_owner_id=forker.id, expected_repo_id=info.id,
                           blobs=hubenv.blobs, snapshots_dir=hubenv.snaps, commit_id=5)
    assert res.ok and res.flags == ["fork"]


def test_G29_history_over_three_times_the_cap_is_aborted(gogs, client, student, hubenv):
    gogs.create_repo(student, "tv")
    import os
    sha = None
    for i in range(3):                                         # 3 x 60 KB of incompressible data
        sha = gogs.push(student, "tv", good(**{f"w{i}.json": os.urandom(60_000).hex()}))
    tiny = F.Limits(max_file_bytes=100_000, max_total_bytes=100_000, history_factor=1)
    info = client.get_repo(student.name, "tv")
    with pytest.raises(F.FetchError) as e:
        F.fetch_snapshot(client, student.name, "tv", sha, expected_owner_id=student.id,
                         expected_repo_id=info.id, limits=tiny)
    assert e.value.code == "history_too_large"


# ----------------------------------------------------------------------------------------------- watch
def make_watcher(gogs, bot, hubenv, **kw):
    c = G.GogsClient(gogs.base_url, bot.token, sleep=lambda s: None)
    kw.setdefault("jitter_s", 0)
    return W.Watcher(c, hubenv.stores, sleep=lambda s: None, **kw)


def link(gogs, student, repo, **kw):
    info = G.GogsClient(gogs.base_url, "", sleep=lambda s: None).get_repo(student.name, repo)
    return link_entrant(student.name, student.id, student.name, info.id, repo, **kw), info


def client_for(gogs):
    return G.GogsClient(gogs.base_url, "", sleep=lambda s: None)


def models(repo_id):
    return db.all("SELECT * FROM model_first_seen WHERE repo_id=? ORDER BY seq", (repo_id,))


def test_C36_several_pushes_between_polls_and_other_branches(gogs, bot, student, hubenv):
    gogs.create_repo(student, "tv")
    gogs.push(student, "tv", good())
    (cid, eid), info = link(gogs, student, "tv")
    w = make_watcher(gogs, bot, hubenv)
    r1 = w.poll_once()
    assert r1.ok and r1.repos == 1 and len(models(info.id)) == 1
    m_a, m_b, m_c = b"model-A" * 20, b"model-B" * 20, b"model-C" * 20
    gogs.push(student, "tv", {"model.onnx": m_a}, message="two")                       # three pushes, one poll
    sha_b = gogs.push(student, "tv", {"model.onnx": m_b}, message="three")
    sha_c = gogs.push_new_branch(student, "tv", "other", {"model.onnx": m_c})        # a second branch
    gogs.push(student, "tv", {"model.onnx": ONNX}, message="back to the first model")
    r2 = w.poll_once()
    rows = {F.model_hash_of([F.sha256(m)]): r for m, r in zip((m_a, m_b, m_c), range(3))}
    seen = {r["model_hash"]: r for r in models(info.id)}
    assert set(rows) <= set(seen), "every model on every branch is recorded (C-36)"
    assert seen[F.model_hash_of([F.sha256(m_b)])]["sha"] == sha_b
    assert seen[F.model_hash_of([F.sha256(m_c)])]["branch"] == "other"
    assert len(seen) == 4 and len(r2.new_models) == 3
    heads = {r["branch"]: r["sha"] for r in db.all("SELECT * FROM repo_heads WHERE repo_id=?", (info.id,))}
    assert set(heads) == {"master", "other"} and heads["other"] == sha_c


def test_C35_first_seen_is_poll_time_not_git_time_and_G32(gogs, bot, student, hubenv):
    gogs.create_repo(student, "tv")
    gogs.push(student, "tv", good())
    (cid, eid), info = link(gogs, student, "tv")
    w = make_watcher(gogs, bot, hubenv)
    w.poll_once()
    first = models(info.id)[0]
    poll = db.one("SELECT * FROM watch_polls WHERE id=?", (first["poll_id"],))
    assert first["source"] == "poll" and poll["started_at"] <= first["seen_at"] <= poll["finished_at"]
    assert db.scalar("SELECT COUNT(*) FROM watch_polls WHERE ok=1") == 1


def test_G28_unchanged_repo_is_not_fetched_again(gogs, bot, student, hubenv, monkeypatch):
    gogs.create_repo(student, "tv")
    gogs.push(student, "tv", good())
    link(gogs, student, "tv")
    w = make_watcher(gogs, bot, hubenv)
    calls = []
    real = F.git_fetch
    monkeypatch.setattr(F, "git_fetch", lambda *a, **k: calls.append(1) or real(*a, **k))
    w.poll_once()
    assert len(calls) == 1
    w.poll_once()
    assert len(calls) == 1                                    # same heads: one branches call, no fetch
    gogs.push(student, "tv", {"README.md": "x"})
    w.poll_once()
    assert len(calls) == 2


def test_G28_at_most_four_repos_at_once(gogs, bot, student, hubenv, uniq):
    cid = None
    for i in range(7):
        gogs.create_repo(student, f"r{i}")
        gogs.push(student, f"r{i}", good(**{"README.md": str(i)}))
        info = client_for(gogs).get_repo(student.name, f"r{i}")
        cid, _e = link_entrant(f"{student.name}-{i}", student.id, student.name, info.id, f"r{i}", challenge_id=cid)
    w = make_watcher(gogs, bot, hubenv, max_workers=16)
    gate = threading.Event()
    real = w._work_inner
    w._work_inner = lambda *a: (gate.wait(0.3), real(*a))[1]
    r = w.poll_once()
    assert r.ok and r.repos == 7 and 1 <= w.max_seen_concurrent <= 4


def test_C37_force_push_keeps_first_seen_rows_and_marks_gone(gogs, bot, student, hubenv):
    gogs.create_repo(student, "tv")
    gogs.push(student, "tv", good())
    old = gogs.push(student, "tv", {"model.onnx": b"old-model" * 30})
    (cid, eid), info = link(gogs, student, "tv")
    w = make_watcher(gogs, bot, hubenv)
    w.poll_once()
    before = {r["model_hash"]: r for r in models(info.id)}
    assert len(before) == 2 and all(r["gone_at"] is None for r in before.values())   # whole history walked once
    gogs.push(student, "tv", good(**{"model.onnx": b"new-model" * 30}), fresh=True, force=True)
    w.poll_once()
    rows = models(info.id)
    assert len(rows) == 3                                                    # old rows kept, new row added
    gone = [r for r in rows if r["gone_at"] is not None]
    assert len(gone) == 2 and old in [r["sha"] for r in gone]                # rewritten-away SHAs are "gone"
    assert [r for r in rows if r["gone_at"] is None][0]["model_hash"] == F.model_hash_of([F.sha256(b"new-model" * 30)])
    assert all(r["seq"] == before[r["model_hash"]]["seq"] for r in rows if r["model_hash"] in before)


def test_B09_same_poll_first_seen_in_two_repos_raises_a_flag(gogs, bot, student, hubenv, uniq):
    other = gogs.create_user(uniq("cp"))
    for u in (student, other):
        gogs.create_repo(u, "tv")
        gogs.push(u, "tv", good(**{"model.onnx": b"same-model" * 40}))
    cid, e1 = link_entrant(student.name, student.id, student.name,
                           G.GogsClient(gogs.base_url, "").get_repo(student.name, "tv").id, "tv")
    _c, e2 = link_entrant(other.name, other.id, other.name,
                          G.GogsClient(gogs.base_url, "").get_repo(other.name, "tv").id, "tv", challenge_id=cid)
    w = make_watcher(gogs, bot, hubenv)
    r = w.poll_once()
    assert r.ok and len(r.new_models) == 2
    flags = db.all("SELECT * FROM flags WHERE kind='first_seen_same_poll' ORDER BY entrant_id")
    assert [f["entrant_id"] for f in flags] == [e1, e2]
    assert db.loads(flags[0]["detail"])["poll_id"] == r.poll_id
    w.poll_once()
    assert db.scalar("SELECT COUNT(*) FROM flags WHERE kind='first_seen_same_poll'") == 2    # no duplicates


def test_B09_later_poll_is_not_a_tie_first_come_wins(gogs, bot, student, hubenv, uniq):
    other = gogs.create_user(uniq("cp"))
    gogs.create_repo(student, "tv")
    gogs.push(student, "tv", good(**{"model.onnx": b"orig-model" * 40}))
    gogs.create_repo(other, "tv")
    gogs.push(other, "tv", good(**{"model.onnx": b"x" * 99}))
    cid, e1 = link_entrant(student.name, student.id, student.name,
                           G.GogsClient(gogs.base_url, "").get_repo(student.name, "tv").id, "tv")
    _c, e2 = link_entrant(other.name, other.id, other.name,
                          G.GogsClient(gogs.base_url, "").get_repo(other.name, "tv").id, "tv", challenge_id=cid)
    w = make_watcher(gogs, bot, hubenv)
    w.poll_once()
    gogs.push(other, "tv", {"model.onnx": b"orig-model" * 40})                      # copier pushes later
    w.poll_once()
    mh = F.model_hash_of([F.sha256(b"orig-model" * 40)])
    rows = db.all("SELECT * FROM model_first_seen WHERE model_hash=? ORDER BY seq", (mh,))
    assert len(rows) == 2 and rows[0]["poll_id"] < rows[1]["poll_id"]
    assert db.scalar("SELECT COUNT(*) FROM flags WHERE kind='first_seen_same_poll'") == 0


def test_G24_O30_gogs_down_then_back_records_gap_and_recovers(gogs, bot, student, hubenv):
    gogs.create_repo(student, "tv")
    gogs.push(student, "tv", good())
    link(gogs, student, "tv")
    w = make_watcher(gogs, bot, hubenv)
    assert w.poll_once().ok
    dead = G.GogsClient("http://127.0.0.1:9", bot.token, sleep=lambda s: None)       # nothing listens there
    w.client = dead
    r = w.poll_once()
    assert not r.ok and "gogs_unreachable" in r.note and w.failures == 1
    assert db.get_setting(W.HEALTH_KEY)["state"] == "unreachable"
    assert w.next_delay() >= 60                                                       # back-off (G-24)
    w.poll_once()
    assert w.failures == 2 and w.next_delay() >= 120
    w.client = G.GogsClient(gogs.base_url, bot.token, sleep=lambda s: None)
    r = w.poll_once()
    assert r.ok and w.failures == 0 and db.get_setting(W.HEALTH_KEY)["state"] == "ok"
    assert db.scalar("SELECT COUNT(*) FROM watch_polls WHERE ok=0") == 2


def test_O31_G25_token_rejected_stops_the_poll_with_a_banner_state(gogs, bot, student, hubenv):
    gogs.create_repo(student, "tv")
    gogs.push(student, "tv", good())
    link(gogs, student, "tv")
    w = make_watcher(gogs, bot, hubenv)
    w.client = G.GogsClient(gogs.base_url, "f" * 40, sleep=lambda s: None)
    r = w.poll_once()
    assert not r.ok and "token_rejected" in r.note and r.repos == 0
    assert db.get_setting(W.HEALTH_KEY)["state"] == "token_rejected"
    assert db.scalar("SELECT COUNT(*) FROM model_first_seen") == 0


def test_G16_G22_repo_deleted_or_made_private_is_recorded_on_the_entrant(gogs, bot, student, hubenv):
    gogs.create_repo(student, "tv", private=False)
    gogs.push(student, "tv", good())
    (cid, eid), info = link(gogs, student, "tv", visibility="public")
    w = make_watcher(gogs, bot, hubenv)
    w.poll_once()
    row = db.one("SELECT repo_state, repo_private, default_branch FROM entrants WHERE id=?", (eid,))
    assert (row["repo_state"], row["repo_private"], row["default_branch"]) == ("ok", 0, "master")
    gogs.add_collaborator(student, student.name, "tv", "challenge-bot")
    gogs.set_private(student, student.name, "tv", True)
    w.poll_once()
    row = db.one("SELECT repo_state, repo_private FROM entrants WHERE id=?", (eid,))
    assert (row["repo_state"], row["repo_private"]) == ("wrong_visibility", 1)        # public mode + private repo
    assert db.scalar("SELECT COUNT(*) FROM flags WHERE kind='visibility_changed' AND entrant_id=?", (eid,)) == 1
    gogs.delete_repo(student, student.name, "tv")
    w.poll_once()
    assert db.scalar("SELECT repo_state FROM entrants WHERE id=?", (eid,)) == "missing"
    assert db.scalar("SELECT COUNT(*) FROM model_first_seen WHERE repo_id=?", (info.id,)) == 1       # kept (G-16)


def test_G15_owner_change_seen_by_the_watch(gogs, bot, student, hubenv, uniq):
    gogs.create_repo(student, "tv")
    gogs.push(student, "tv", good())
    (cid, eid), info = link(gogs, student, "tv")
    w = make_watcher(gogs, bot, hubenv)
    w.poll_once()
    # the repo is deleted and a different one with the same name appears (G-16: new id)
    gogs.delete_repo(student, student.name, "tv")
    gogs.create_repo(student, "tv")
    gogs.push(student, "tv", good(**{"README.md": "again"}))
    r = w.poll_once()
    assert db.scalar("SELECT repo_state FROM entrants WHERE id=?", (eid,)) == "broken"
    assert db.scalar("SELECT COUNT(*) FROM flags WHERE kind='repo_recreated' AND entrant_id=?", (eid,)) == 1
    assert r.errors == 1


def test_G29_watch_falls_back_to_tips_when_history_is_over_the_cap(gogs, bot, student, hubenv):
    import os
    gogs.create_repo(student, "tv")
    gogs.push(student, "tv", good())
    (cid, eid), info = link(gogs, student, "tv")
    lim = F.Limits(max_file_bytes=200_000, max_total_bytes=50_000, history_factor=1)       # history cap 200 KB
    w = make_watcher(gogs, bot, hubenv, limits=lim)
    w.poll_once()
    for i in range(3):
        gogs.push(student, "tv", {"model.onnx": os.urandom(100_000), f"n{i}.json": "x"})
    r = w.poll_once()
    assert r.ok and any("tips_only" in n for o in r.outcomes for n in o.notes)
    assert len(models(info.id)) == 2                          # first model + the tip; history models were skipped
    assert info.id in w._tips_only
