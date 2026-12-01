"""Entrants = one student (individual mode) or one group (group mode) in a challenge (E-01…E-11).

Baselines (B-13) are also entrants (kind='baseline'): shadow rows the teacher registers; never ranked.
"""
from __future__ import annotations

from . import audit, challenges, clock, db
from .webutil import ApiError

JOINABLE_STATES = ("draft", "scheduled", "open", "paused")


def get(eid: int) -> dict | None:
    r = db.one("SELECT * FROM entrants WHERE id=?", (eid,))
    return dict(r) if r else None


def for_user(cid: int, uid: int) -> dict | None:
    """The entrant a user acts for in a challenge (their own, or their group's)."""
    r = db.one("SELECT * FROM entrants WHERE challenge_id=? AND kind='user' AND user_id=?", (cid, uid))
    if r:
        return dict(r)
    r = db.one("SELECT e.* FROM entrants e JOIN group_members gm ON gm.group_id=e.group_id "
               "WHERE e.challenge_id=? AND e.kind='group' AND gm.user_id=? AND gm.state='active'", (cid, uid))
    return dict(r) if r else None


def member_ids(e: dict) -> list[int]:
    if e["kind"] == "user":
        return [e["user_id"]]
    if e["kind"] == "group":
        return [r[0] for r in db.all("SELECT user_id FROM group_members WHERE group_id=? AND state='active'",
                                     (e["group_id"],))]
    return []


def _filter_ok(user: dict, s: dict) -> bool:
    f = s["join_filter"]
    if f.get("cohorts") and user["cohort"] not in f["cohorts"]:
        return False
    if f.get("class_ids") and user["class_id"] not in f["class_ids"]:
        return False
    return True


def was_validator_here(user: dict, ch: dict) -> bool:
    """P-25: True when the challenge was not a draft at any moment while the user held validator access
    (from `validator_since` to the demotion, or now), i.e. they could have looked at it."""
    start = user.get("validator_since")
    if not start:
        return False
    end = clock.iso()
    for r in db.all("SELECT at, after FROM audit WHERE action='user.role' AND object_kind='user' AND object_id=? "
                    "ORDER BY id DESC LIMIT 1", (str(user["id"]),)):
        if (db.loads(r["after"], {}) or {}).get("role") != "validator":
            end = r["at"]
    log = db.all("SELECT at, to_state FROM challenge_state_log WHERE challenge_id=? ORDER BY id", (ch["id"],))
    if not log:
        return ch["state"] != "draft"                       # state set without a log row: assume it was visible
    state_at_start = "draft"
    for r in log:
        if r["at"] < start:
            state_at_start = r["to_state"]
    if state_at_start != "draft":
        return True
    return any(start <= r["at"] <= end and r["to_state"] != "draft" for r in log)


def join(user: dict, ch: dict, *, by_teacher: dict | None = None) -> dict:
    """E-01…E-04, E-09, P-25."""
    if ch["mode"] != "individual":
        raise ApiError("group_mode_join_via_group", 409)
    if user["role"] != "student" or user["status"] != "active":
        raise ApiError("students_only", 403)                                          # E-09
    if ch["state"] not in JOINABLE_STATES:
        raise ApiError("challenge_not_joinable", 409)
    s = challenges.settings_of(ch)
    if by_teacher is None:
        if not s["join_open"]:
            raise ApiError("join_closed", 403)                                        # E-03
        if not _filter_ok(user, s):
            raise ApiError("join_filter", 403, filter=s["join_filter"])               # E-02
    if was_validator_here(user, ch):
        raise ApiError("was_validator_here", 403)                                     # P-25
    if user["gogs_state"] != "verified" or not user["gogs_uid"]:
        raise ApiError("gogs_not_verified", 409)
    existing = for_user(ch["id"], user["id"])
    if existing:
        if existing["status"] == "withdrawn" and by_teacher is not None:
            db.run("UPDATE entrants SET status='active', status_reason='' WHERE id=?", (existing["id"],))
            return get(existing["id"])
        raise ApiError("already_joined", 409)
    with db.tx():
        eid = db.insert(
            "INSERT INTO entrants(challenge_id, kind, user_id, joined_at, repo_owner_id, repo_owner_name, repo_name)"
            " VALUES(?,?,?,?,?,?,?)",
            (ch["id"], "user", user["id"], clock.iso(), user["gogs_uid"], user["gogs_user"], ch["repo_name"]))
        audit.log("entrant.join", actor=by_teacher or user, object_kind="entrant", object_id=eid,
                  challenge_id=ch["id"], after={"user_id": user["id"]})
    return get(eid)


def leave(user: dict, ch: dict) -> None:
    """E-06: a student may leave before their first commit; afterwards only the teacher."""
    e = for_user(ch["id"], user["id"])
    if e is None or e["kind"] != "user":
        raise ApiError("not_found", 404)
    if db.scalar("SELECT count(*) FROM commits WHERE entrant_id=? AND state NOT IN ('rejected','fetch_failed')",
                 (e["id"],), 0):
        raise ApiError("ask_teacher_to_leave", 403)
    with db.tx():
        db.run("DELETE FROM entrants WHERE id=?", (e["id"],))
        audit.log("entrant.leave", actor=user, object_kind="entrant", object_id=e["id"], challenge_id=ch["id"])


def set_status(actor: dict, eid: int, status: str, reason: str) -> dict:
    """Teacher: ban / unban / withdraw (E-11, W-08, C-16)."""
    e = get(eid)
    if e is None:
        raise ApiError("not_found", 404)
    if status not in ("active", "withdrawn", "banned"):
        raise ApiError("bad_request")
    if status != "active" and not (reason or "").strip():
        raise ApiError("reason_required")
    with db.tx():
        db.run("UPDATE entrants SET status=?, status_reason=? WHERE id=?", (status, reason or "", eid))
        if status in ("banned", "withdrawn"):
            db.run("UPDATE commits SET state='withdrawn', reason_code=?, ended_at=? WHERE entrant_id=? AND "
                   "state='active'", (f"entrant_{status}", clock.iso(), eid))
            for r in db.all("SELECT idem_key FROM commits WHERE entrant_id=? AND state IN "
                            "('requested','fetching','checking','load_test')", (eid,)):
                db.run("UPDATE jobs SET state='cancelled' WHERE idem_key LIKE ? AND state IN ('queued','running')",
                       (f"%{r['idem_key']}%",))
            db.run("UPDATE commits SET state='withdrawn', reason_code='banned' WHERE entrant_id=? AND state IN "
                   "('requested','fetching','checking','load_test')", (eid,))
        audit.log(f"entrant.{status}", actor=actor, object_kind="entrant", object_id=eid,
                  challenge_id=e["challenge_id"], before={"status": e["status"]}, after={"status": status},
                  reason=reason or "")
    if status == "active" and e["status"] in ("banned", "withdrawn"):
        _restore_model(e)
    return get(eid)


def _restore_model(e: dict) -> None:
    """W-08: an unban brings back the model the ban withdrew, unless a newer one is active or commits are closed."""
    from . import commits
    from .app_state import cfg
    ch = challenges.get(e["challenge_id"])
    s = challenges.settings_of(ch)
    if ch["state"] not in ("open", "scheduled", "paused") or (ch["state"] == "paused" and s["pause_blocks_commits"]):
        return
    if ch["end_at"] and clock.ts() >= clock.to_ts(ch["end_at"]):
        return
    if db.one("SELECT 1 FROM commits WHERE entrant_id=? AND state='active'", (e["id"],)):
        return
    old = db.one("SELECT * FROM commits WHERE entrant_id=? AND state='withdrawn' AND reason_code=? AND "
                 "content_hash IS NOT NULL ORDER BY id DESC LIMIT 1", (e["id"], f"entrant_{e['status']}"))
    if old is None or not cfg().path("snapshots", str(old["id"])).is_dir():
        return
    commits.activate(old["id"], counted=bool(old["counted"]))
    db.run("UPDATE commits SET ended_at=NULL, reason_code='' WHERE id=?", (old["id"],))


def add_test_entry(actor: dict, ch: dict) -> dict:
    """E-10: a teacher's test entry — never ranked, hidden from students, ignored for first-seen."""
    if actor["gogs_state"] != "verified":
        raise ApiError("gogs_not_verified", 409)
    with db.tx():
        eid = db.insert(
            "INSERT INTO entrants(challenge_id, kind, user_id, status, joined_at, repo_owner_id, repo_owner_name,"
            " repo_name) VALUES(?,?,?,?,?,?,?,?)",
            (ch["id"], "user", actor["id"], "test", clock.iso(), actor["gogs_uid"], actor["gogs_user"],
             ch["repo_name"]))
        audit.log("entrant.test_entry", actor=actor, object_kind="entrant", object_id=eid, challenge_id=ch["id"])
    return get(eid)


def display(e: dict, viewer: dict | None, names_mode: str) -> dict:
    """Board/entrant card info. Real names only for staff or self; Gogs path hidden from students in
    nickname mode (D-09)."""
    staff = (viewer or {}).get("role") in ("teacher", "validator")
    if e["kind"] == "user":
        u = db.one("SELECT id, nickname, name, avatar_blob, status FROM users WHERE id=?", (e["user_id"],))
        me = viewer is not None and viewer.get("id") == e["user_id"]
        removed = u["status"] == "removed"
        name = u["nickname"] if removed or names_mode == "nickname" or not (staff or me) and names_mode != "name" \
            else u["name"]
        show_repo = staff or me or names_mode == "name"
        return {"id": e["id"], "kind": "user", "name": name,
                "avatar": None if removed or not u["avatar_blob"] else f"/api/blob/avatar/{u['avatar_blob']}",
                "repo": f"{e['repo_owner_name']}/{e['repo_name']}" if show_repo and e["repo_owner_name"] else None,
                "members": []}
    if e["kind"] == "group":
        g = db.one("SELECT * FROM groups WHERE id=?", (e["group_id"],))
        members = [{"id": r["id"], "nickname": r["nickname"], "leader": r["id"] == g["leader_user_id"],
                    "avatar": f"/api/blob/avatar/{r['avatar_blob']}" if r["avatar_blob"] else None}
                   for r in db.all("SELECT u.id, u.nickname, u.avatar_blob FROM group_members gm JOIN users u "
                                   "ON u.id=gm.user_id WHERE gm.group_id=? AND gm.state='active' ORDER BY u.nickname",
                                   (g["id"],))]
        return {"id": e["id"], "kind": "group", "name": g["name"],
                "avatar": f"/api/blob/avatar/{g['avatar_blob']}" if g["avatar_blob"] else None,
                "repo": f"{g['org_name']}/{e['repo_name']}" if g["org_name"] else None, "members": members}
    return {"id": e["id"], "kind": "baseline", "name": e["baseline_name"] or "baseline", "avatar": None,
            "repo": None, "members": []}
