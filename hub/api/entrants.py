"""Joining challenges and teacher entrant management (E-01…E-11)."""
from __future__ import annotations

from starlette.requests import Request
from starlette.routing import Route

from .. import challenges, db, entrants, users
from ..webutil import ApiError, api, body, fields, not_found, ok, path_int
from .challenges import load


@api(auth="user")
def join(request: Request):
    ch = load(request)
    e = entrants.join(request.state.user, ch)
    return ok({"entrant": e}, status=201)


@api(auth="user")
def leave(request: Request):
    ch = load(request)
    entrants.leave(request.state.user, ch)
    return ok()


@api(auth="user")
def mine(request: Request):
    """My entrant (own or group's) with role in it — drives the student's challenge page."""
    ch = load(request)
    u = request.state.user
    e = entrants.for_user(ch["id"], u["id"])
    out: dict = {"entrant": None, "group": None, "is_leader": False}
    if e:
        out["entrant"] = entrants.display(e, u, challenges.settings_of(ch)["names"]) | {
            "status": e["status"], "repo_state": e["repo_state"], "status_reason": e["status_reason"]}
        if e["kind"] == "group":
            g = db.one("SELECT * FROM groups WHERE id=?", (e["group_id"],))
            out["group"] = {"id": g["id"], "name": g["name"], "status": g["status"], "org_name": g["org_name"],
                            "org_state": g["org_state"], "leader_user_id": g["leader_user_id"]}
            out["is_leader"] = g["leader_user_id"] == u["id"]
    return ok(out)


def _filter_mismatch(e: dict, s: dict) -> bool:
    """E-05: a member who no longer matches the join filter (it changed after they joined) stays; the teacher sees it."""
    if e["kind"] == "user":
        ids = [e["user_id"]]
    elif e["kind"] == "group":
        ids = entrants.member_ids(e)
    else:
        return False
    for uid in ids:
        u = users.get(uid)
        if u is not None and not entrants._filter_ok(u, s):
            return True
    return False


@api(auth="staff")
def list_(request: Request):
    ch = load(request)
    s = challenges.settings_of(ch)
    rows = db.all("SELECT * FROM entrants WHERE challenge_id=? ORDER BY id", (ch["id"],))
    out = []
    for r in rows:
        e = dict(r)
        d = entrants.display(e, request.state.user, s["names"])
        d.update(status=e["status"], status_reason=e["status_reason"], repo_state=e["repo_state"],
                 joined_at=e["joined_at"], filter_mismatch=_filter_mismatch(e, s))
        out.append(d)
    return ok({"entrants": out})


@api(auth="teacher")
def add(request: Request):
    ch = load(request)
    data = fields(body(request), ("user_id",), ("user_id",))
    u = users.get(int(data["user_id"]))
    if u is None:
        raise not_found()
    return ok({"entrant": entrants.join(u, ch, by_teacher=request.state.user)}, status=201)


@api(auth="teacher")
def test_entry(request: Request):
    ch = load(request)
    return ok({"entrant": entrants.add_test_entry(request.state.user, ch)}, status=201)


@api(auth="teacher")
def set_status(request: Request):
    eid = path_int(request, "eid")
    data = fields(body(request), ("status", "reason"), ("status",))
    e = entrants.set_status(request.state.user, eid, data["status"], data.get("reason", ""))
    return ok({"entrant": e})


routes = [
    Route("/api/challenges/{slug}/join", join, methods=["POST"]),
    Route("/api/challenges/{slug}/leave", leave, methods=["POST"]),
    Route("/api/challenges/{slug}/me", mine, methods=["GET"]),
    Route("/api/challenges/{slug}/entrants", list_, methods=["GET"]),
    Route("/api/challenges/{slug}/entrants", add, methods=["POST"]),
    Route("/api/challenges/{slug}/test-entry", test_entry, methods=["POST"]),
    Route("/api/entrants/{eid:int}/status", set_status, methods=["POST"]),
]
