"""Group mode (§5a, GR-01…GR-30, Appendix B "Group").

Groups belong to one challenge. Formed by the teacher (by hand, auto-balanced, CSV, copied) and — if the
challenge allows — proposed by students and approved by the teacher. Exactly one leader per approved group;
only the leader commits (GR-12). An approved group gets an entrant row (kind='group') and a private channel.
The hub's roster is the official membership (Gogs has no non-admin member list).
"""
from __future__ import annotations

import csv
import io
import random
from typing import Any

from . import audit, challenges, clock, db, security
from .webutil import ApiError

INVITE_DAYS = 7


def get(gid: int) -> dict | None:
    r = db.one("SELECT * FROM groups WHERE id=?", (gid,))
    return dict(r) if r else None


def members(gid: int, states=("active",)) -> list[dict]:
    q = ",".join("?" * len(states))
    return [dict(r) for r in db.all(f"SELECT gm.*, u.nickname, u.role, u.status AS user_status FROM group_members gm "
                                    f"JOIN users u ON u.id=gm.user_id WHERE gm.group_id=? AND gm.state IN ({q}) "
                                    f"ORDER BY gm.id", (gid, *states))]


def group_of(cid: int, uid: int) -> dict | None:
    r = db.one("SELECT g.* FROM groups g JOIN group_members gm ON gm.group_id=g.id WHERE g.challenge_id=? AND "
               "gm.user_id=? AND gm.state='active'", (cid, uid))
    return dict(r) if r else None


def _check_name(cid: int, name: str, exclude: int | None = None) -> tuple[str, str]:
    p = security.nickname_problem(name, set(db.get_setting("nickname_scripts", ["LATIN"])))
    if p:
        raise ApiError(p.replace("nickname", "group_name"))                       # GR-09
    skel = security.nickname_skeleton(name)
    r = db.one("SELECT id FROM groups WHERE challenge_id=? AND name_skel=? AND status<>'rejected'", (cid, skel))
    if r and r["id"] != exclude:
        raise ApiError("group_name_taken", 409)
    return name, skel


def _member_ok(cid: int, uid: int) -> dict:
    u = db.one("SELECT * FROM users WHERE id=?", (uid,))
    if u is None or u["status"] != "active":
        raise ApiError("member_not_active", 409, user_id=uid)
    if u["role"] != "student":
        raise ApiError("validators_cannot_join", 409, user_id=uid)               # GR-26
    from . import entrants
    if entrants.was_validator_here(dict(u), challenges.get(cid)):
        raise ApiError("was_validator_here", 403, user_id=uid)                   # P-25
    if db.one("SELECT 1 FROM group_members WHERE challenge_id=? AND user_id=? AND state IN ('active','invited')",
              (cid, uid)):
        raise ApiError("already_in_group", 409, user_id=uid)                     # GR-02
    return dict(u)


def _require_group_mode(ch: dict) -> dict:
    if ch["mode"] != "group":
        raise ApiError("not_group_mode", 409)
    if ch["state"] in ("finalized", "archived"):
        raise ApiError("challenge_closed", 409)
    return challenges.settings_of(ch)


def _activate(c, ch: dict, gid: int, actor: dict | None) -> None:
    """Approved group → entrant row + private channel (GR-24)."""
    s = challenges.settings_of(ch)
    if not c.execute("SELECT 1 FROM entrants WHERE challenge_id=? AND group_id=?", (ch["id"], gid)).fetchone():
        c.execute("INSERT INTO entrants(challenge_id, kind, group_id, joined_at, repo_name) VALUES(?,?,?,?,?)",
                  (ch["id"], "group", gid, clock.iso(), ch["repo_name"]))
    if not c.execute("SELECT 1 FROM channels WHERE group_id=?", (gid,)).fetchone():
        g = c.execute("SELECT name FROM groups WHERE id=?", (gid,)).fetchone()
        c.execute("INSERT INTO channels(challenge_id, group_id, kind, name, validators_read, created_at)"
                  " VALUES(?,?,?,?,?,?)", (ch["id"], gid, "group", f"group-{g['name']}",
                                           1 if s["group_channel_validators"] else 0, clock.iso()))


def create(actor: dict, ch: dict, name: str, member_ids: list[int], leader_id: int | None) -> dict:
    """Teacher creates an approved group directly."""
    s = _require_group_mode(ch)
    name, skel = _check_name(ch["id"], name)
    member_ids = list(dict.fromkeys(int(m) for m in member_ids))
    if not s["group_min"] <= len(member_ids) <= s["group_max"]:
        raise ApiError("group_size", 409, min=s["group_min"], max=s["group_max"])  # GR-03
    for m in member_ids:
        _member_ok(ch["id"], m)
    leader_id = leader_id or member_ids[0]
    if leader_id not in member_ids:
        raise ApiError("leader_not_member", 409)
    now = clock.iso()
    with db.tx() as c:
        gid = c.execute("INSERT INTO groups(challenge_id, name, name_skel, status, leader_user_id, created_at,"
                        " approved_at, approved_by) VALUES(?,?,?,?,?,?,?,?)",
                        (ch["id"], name, skel, "approved", leader_id, now, now, actor["id"])).lastrowid
        for m in member_ids:
            c.execute("INSERT INTO group_members(group_id, challenge_id, user_id, state, joined_at) VALUES(?,?,?,?,?)",
                      (gid, ch["id"], m, "active", now))
        _activate(c, ch, gid, actor)
        audit.log("group.create", actor=actor, object_kind="group", object_id=gid, challenge_id=ch["id"],
                  after={"name": name, "members": member_ids, "leader": leader_id})
    return get(gid)


def auto_balance(actor: dict, ch: dict, *, size: int, seed: int, preview: bool, rebuild: bool = False) -> dict:
    """GR-05: seeded, repeatable; balances size, class and year; existing groups kept unless rebuild."""
    s = _require_group_mode(ch)
    if not s["group_min"] <= size <= s["group_max"]:
        raise ApiError("group_size", 409, min=s["group_min"], max=s["group_max"])
    if rebuild and ch["state"] != "draft":
        raise ApiError("rebuild_only_in_draft", 409)
    taken = set() if rebuild else {r[0] for r in db.all(
        "SELECT user_id FROM group_members WHERE challenge_id=? AND state IN ('active','invited')", (ch["id"],))}
    from . import entrants
    pool = [dict(r) for r in db.all("SELECT id, nickname, cohort, class_id FROM users WHERE role='student' AND "
                                    "status='active' AND gogs_state='verified' ORDER BY id")]
    flt = s["join_filter"]
    pool = [u for u in pool if u["id"] not in taken and entrants._filter_ok(u, s)] if flt else \
        [u for u in pool if u["id"] not in taken]
    if not pool:
        return {"groups": [], "left_over": []}
    rng = random.Random(seed)
    # Keep each (cohort, class) bucket together, then deal the list round-robin across the groups:
    # consecutive students of one bucket land in different groups, so every group mixes classes and years.
    buckets: dict[tuple, list[dict]] = {}
    for u in pool:
        buckets.setdefault((u["cohort"], u["class_id"]), []).append(u)
    keys = sorted(buckets, key=lambda k: (str(k[0]), str(k[1])))
    for k in keys:
        rng.shuffle(buckets[k])
    order: list[dict] = [u for k in keys for u in buckets[k]]
    n_groups = max(1, round(len(order) / size))
    plan: list[list[dict]] = [[] for _ in range(n_groups)]
    for i, u in enumerate(order):
        plan[i % n_groups].append(u)
    left = [u for g in plan if len(g) < s["group_min"] for u in g]
    plan = [g for g in plan if len(g) >= s["group_min"]]
    result = {"groups": [[{"id": u["id"], "nickname": u["nickname"]} for u in g] for g in plan],
              "left_over": [{"id": u["id"], "nickname": u["nickname"]} for u in left], "seed": seed}
    if preview:
        return result
    batch = audit.new_batch()
    if rebuild:
        with db.tx():
            for g in db.all("SELECT id FROM groups WHERE challenge_id=?", (ch["id"],)):
                db.run("UPDATE group_members SET state='left', left_at=? WHERE group_id=? AND state IN "
                       "('active','invited')", (clock.iso(), g["id"]))
                db.run("UPDATE groups SET status='frozen' WHERE id=?", (g["id"],))
    existing = db.scalar("SELECT count(*) FROM groups WHERE challenge_id=?", (ch["id"],), 0)
    for i, g in enumerate(plan):
        create(actor, ch, f"Team{existing + i + 1}", [u["id"] for u in g], g[0]["id"])
    audit.log("group.auto_balance", actor=actor, object_kind="challenge", object_id=ch["id"], challenge_id=ch["id"],
              after={"size": size, "seed": seed, "groups": len(plan), "rebuild": rebuild}, batch_id=batch)
    return result


def import_csv(actor: dict, ch: dict, text: str) -> dict:
    """GR-06: columns group, login, leader(yes/no). All-or-nothing with a row error report."""
    _require_group_mode(ch)
    rows = list(csv.DictReader(io.StringIO(text.lstrip("﻿"))))
    errors: list[dict] = []
    groups_map: dict[str, dict[str, Any]] = {}
    seen: set[int] = set()
    for i, row in enumerate(rows, start=2):
        g, login = (row.get("group") or "").strip(), (row.get("login") or "").strip()
        leader = (row.get("leader") or "").strip().lower() in ("yes", "y", "1", "true", "leader")
        u = db.one("SELECT id FROM users WHERE username=?", (login,)) if login else None
        if not g or u is None:
            errors.append({"row": i, "error": "unknown_login" if g else "group_missing"})
            continue
        if u["id"] in seen:
            errors.append({"row": i, "error": "duplicate_member"})
            continue
        seen.add(u["id"])
        e = groups_map.setdefault(g, {"members": [], "leader": None})
        e["members"].append(u["id"])
        if leader:
            if e["leader"]:
                errors.append({"row": i, "error": "two_leaders"})
            e["leader"] = u["id"]
    for name, e in groups_map.items():
        if not e["leader"]:
            errors.append({"group": name, "error": "no_leader"})
    if errors:
        return {"ok": False, "errors": errors}
    created = []
    try:
        with db.tx():
            for name, e in groups_map.items():
                created.append(create(actor, ch, name, e["members"], e["leader"])["id"])
    except ApiError as e:
        return {"ok": False, "errors": [{"error": e.code, **e.extra}]}
    return {"ok": True, "groups": created}


def propose(user: dict, ch: dict, name: str, invite_ids: list[int]) -> dict:
    """GR-07: a student proposes a group; proposer = leader; invitees must accept; then pending."""
    s = _require_group_mode(ch)
    if not s["group_proposals"]:
        raise ApiError("proposals_off", 403)
    if user["gogs_state"] != "verified":
        raise ApiError("gogs_not_verified", 409)
    _member_ok(ch["id"], user["id"])
    name, skel = _check_name(ch["id"], name)
    invite_ids = [int(i) for i in dict.fromkeys(invite_ids) if int(i) != user["id"]]
    if len(invite_ids) + 1 > s["group_max"]:
        raise ApiError("group_size", 409, min=s["group_min"], max=s["group_max"])
    for m in invite_ids:
        _member_ok(ch["id"], m)
    now = clock.iso()
    with db.tx() as c:
        gid = c.execute("INSERT INTO groups(challenge_id, name, name_skel, status, leader_user_id, proposed_by,"
                        " created_at) VALUES(?,?,?,?,?,?,?)",
                        (ch["id"], name, skel, "proposed", user["id"], user["id"], now)).lastrowid
        c.execute("INSERT INTO group_members(group_id, challenge_id, user_id, state, joined_at) VALUES(?,?,?,?,?)",
                  (gid, ch["id"], user["id"], "active", now))
        for m in invite_ids:
            c.execute("INSERT INTO group_members(group_id, challenge_id, user_id, state, invited_at) VALUES(?,?,?,?,?)",
                      (gid, ch["id"], m, "invited", now))
            c.execute("INSERT INTO notifications(user_id, kind, payload, created_at) VALUES(?,?,?,?)",
                      (m, "group_invite", db.dumps({"group_id": gid, "name": name, "from": user["nickname"],
                                                    "challenge": ch["slug"]}), now))
        audit.log("group.propose", actor=user, object_kind="group", object_id=gid, challenge_id=ch["id"],
                  after={"name": name, "invites": invite_ids})
    _maybe_pending(gid)
    return get(gid)


def respond_invite(user: dict, gid: int, accept: bool) -> dict:
    g = get(gid)
    if g is None:
        raise ApiError("not_found", 404)
    row = db.one("SELECT * FROM group_members WHERE group_id=? AND user_id=? AND state='invited'", (gid, user["id"]))
    if row is None:
        raise ApiError("not_found", 404)
    if clock.ts() - clock.to_ts(row["invited_at"]) > INVITE_DAYS * 86400:
        db.run("UPDATE group_members SET state='expired' WHERE id=?", (row["id"],))
        raise ApiError("invite_expired", 409)
    with db.tx():
        db.run("UPDATE group_members SET state=?, joined_at=? WHERE id=?",
               ("active" if accept else "declined", clock.iso() if accept else None, row["id"]))
        audit.log("group.invite_" + ("accept" if accept else "decline"), actor=user, object_kind="group",
                  object_id=gid, challenge_id=g["challenge_id"])
    _maybe_pending(gid)
    return get(gid)


def _maybe_pending(gid: int) -> None:
    """When nobody is still invited and the size fits, a proposal waits for the teacher."""
    g = get(gid)
    if g["status"] != "proposed":
        return
    if db.scalar("SELECT count(*) FROM group_members WHERE group_id=? AND state='invited'", (gid,), 0):
        return
    ch = challenges.get(g["challenge_id"])
    s = challenges.settings_of(ch)
    n = db.scalar("SELECT count(*) FROM group_members WHERE group_id=? AND state='active'", (gid,), 0)
    if n >= s["group_min"]:
        db.run("UPDATE groups SET status='pending' WHERE id=?", (gid,))


def decide(actor: dict, gid: int, approve: bool, reason: str = "") -> dict:
    """GR-07/GR-08: teacher approves or rejects a pending proposal."""
    g = get(gid)
    if g is None or g["status"] not in ("pending", "proposed"):
        raise ApiError("not_pending", 409)
    ch = challenges.get(g["challenge_id"])
    s = challenges.settings_of(ch)
    if approve:
        n = db.scalar("SELECT count(*) FROM group_members WHERE group_id=? AND state='active'", (gid,), 0)
        if not s["group_min"] <= n <= s["group_max"]:
            raise ApiError("group_size", 409, min=s["group_min"], max=s["group_max"])
        with db.tx() as c:
            c.execute("UPDATE group_members SET state='expired' WHERE group_id=? AND state='invited'", (gid,))
            c.execute("UPDATE groups SET status='approved', approved_at=?, approved_by=? WHERE id=?",
                      (clock.iso(), actor["id"], gid))
            _activate(c, ch, gid, actor)
            audit.log("group.approve", actor=actor, object_kind="group", object_id=gid, challenge_id=ch["id"])
    else:
        if not (reason or "").strip():
            raise ApiError("reason_required")
        with db.tx():
            db.run("UPDATE groups SET status='rejected', reject_reason=? WHERE id=?", (reason.strip()[:300], gid))
            db.run("UPDATE group_members SET state='left', left_at=? WHERE group_id=? AND state IN ('active','invited')",
                   (clock.iso(), gid))                                           # members back to ungrouped
            audit.log("group.reject", actor=actor, object_kind="group", object_id=gid, challenge_id=ch["id"],
                      reason=reason)
    return get(gid)


def set_leader(actor: dict, gid: int, new_leader: int, *, by_teacher: bool) -> dict:
    """GR-10 (handover by the leader) and GR-11 (teacher picks a new leader)."""
    g = get(gid)
    if g is None or g["status"] not in ("approved", "pending", "proposed"):
        raise ApiError("not_found", 404)
    if not by_teacher and actor["id"] != g["leader_user_id"]:
        raise ApiError("leader_only", 403)
    if not db.one("SELECT 1 FROM group_members WHERE group_id=? AND user_id=? AND state='active'", (gid, new_leader)):
        raise ApiError("leader_not_member", 409)
    with db.tx():
        db.run("UPDATE groups SET leader_user_id=? WHERE id=?", (new_leader, gid))
        audit.log("group.leader", actor=actor, object_kind="group", object_id=gid, challenge_id=g["challenge_id"],
                  before={"leader": g["leader_user_id"]}, after={"leader": new_leader})
        for m in members(gid):
            db.insert("INSERT INTO notifications(user_id, kind, payload, created_at) VALUES(?,?,?,?)",
                      (m["user_id"], "group_leader", db.dumps({"group_id": gid, "leader": new_leader}), clock.iso()))
    return get(gid)


def remove_member(actor: dict, gid: int, uid: int, reason: str = "") -> dict:
    """Teacher removes a member (GR-11 if leader, GR-14 when last)."""
    g = get(gid)
    if g is None:
        raise ApiError("not_found", 404)
    row = db.one("SELECT * FROM group_members WHERE group_id=? AND user_id=? AND state IN ('active','invited')",
                 (gid, uid))
    if row is None:
        raise ApiError("not_found", 404)
    with db.tx():
        db.run("UPDATE group_members SET state='left', left_at=? WHERE id=?", (clock.iso(), row["id"]))
        if g["leader_user_id"] == uid:
            db.run("UPDATE groups SET leader_user_id=NULL WHERE id=?", (gid,))   # commits blocked until set
        left = db.scalar("SELECT count(*) FROM group_members WHERE group_id=? AND state='active'", (gid,), 0)
        if left == 0:
            db.run("UPDATE groups SET status='frozen' WHERE id=?", (gid,))
            db.run("UPDATE entrants SET status='frozen', status_reason='no members' WHERE group_id=?", (gid,))
        audit.log("group.remove_member", actor=actor, object_kind="group", object_id=gid,
                  challenge_id=g["challenge_id"], before={"member": uid}, reason=reason)
    return get(gid)


def move_member(actor: dict, uid: int, from_gid: int, to_gid: int) -> dict:
    """GR-13: teacher moves a student; membership periods are kept."""
    a, b = get(from_gid), get(to_gid)
    if a is None or b is None or a["challenge_id"] != b["challenge_id"] or b["status"] != "approved":
        raise ApiError("not_found", 404)
    ch = challenges.get(b["challenge_id"])
    s = challenges.settings_of(ch)
    n = db.scalar("SELECT count(*) FROM group_members WHERE group_id=? AND state='active'", (to_gid,), 0)
    if n + 1 > s["group_max"]:
        raise ApiError("group_size", 409, min=s["group_min"], max=s["group_max"])
    with db.tx():
        remove_member(actor, from_gid, uid, reason=f"moved to group {to_gid}")
        db.insert("INSERT INTO group_members(group_id, challenge_id, user_id, state, joined_at) VALUES(?,?,?,?,?)",
                  (to_gid, b["challenge_id"], uid, "active", clock.iso()))
        audit.log("group.move_member", actor=actor, object_kind="group", object_id=to_gid,
                  challenge_id=b["challenge_id"], after={"member": uid, "from": from_gid})
    return get(to_gid)


def copy_from(actor: dict, ch: dict, source_cid: int) -> list[int]:
    _require_group_mode(ch)
    made = []
    for g in db.all("SELECT * FROM groups WHERE challenge_id=? AND status='approved'", (source_cid,)):
        ms = [m["user_id"] for m in members(g["id"])]
        try:
            made.append(create(actor, ch, g["name"], ms, g["leader_user_id"] if g["leader_user_id"] in ms else None)["id"])
        except ApiError:
            continue
    return made


def open_problems(ch: dict, s: dict) -> list[str]:
    """L-01 for group mode: every approved group valid; nobody ungrouped is reported separately (GR-04)."""
    out = []
    gs = db.all("SELECT * FROM groups WHERE challenge_id=? AND status='approved'", (ch["id"],))
    if not gs:
        out.append("no_groups")
    for g in gs:
        n = db.scalar("SELECT count(*) FROM group_members WHERE group_id=? AND state='active'", (g["id"],), 0)
        if not s["group_min"] <= n <= s["group_max"]:
            out.append(f"group_size:{g['name']}")
        if not g["leader_user_id"]:
            out.append(f"no_leader:{g['name']}")
    return out


def ungrouped(ch: dict) -> list[dict]:
    """GR-04: active verified students not in any group of this challenge."""
    return [dict(r) for r in db.all(
        "SELECT id, nickname FROM users WHERE role='student' AND status='active' AND id NOT IN "
        "(SELECT user_id FROM group_members WHERE challenge_id=? AND state='active') ORDER BY nickname", (ch["id"],))]


def warn_small_groups(ch: dict) -> list[str]:
    s = challenges.settings_of(ch)
    out = []
    for g in db.all("SELECT * FROM groups WHERE challenge_id=? AND status='approved'", (ch["id"],)):
        n = db.scalar("SELECT count(*) FROM group_members WHERE group_id=? AND state='active'", (g["id"],), 0)
        if 0 < n < s["group_min"]:
            out.append(g["name"])                                                 # GR-03 mid-challenge warning
    return out
