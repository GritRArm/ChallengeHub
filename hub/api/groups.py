"""Group-mode endpoints (§5a, GR-01…GR-30). Group data is visible to members, teacher and validators;
everyone else gets 404 (GR-30)."""
from __future__ import annotations

from starlette.requests import Request
from starlette.routing import Route

from .. import avatars, challenges, db, groups
from ..webutil import ApiError, api, body, fields, not_found, ok, path_int, raw_body
from .challenges import load


def _group_visible(request: Request, gid: int) -> dict:
    g = groups.get(gid)
    if g is None:
        raise not_found()
    u = request.state.user
    if u["role"] in ("teacher", "validator"):
        return g
    if db.one("SELECT 1 FROM group_members WHERE group_id=? AND user_id=? AND state IN ('active','invited')",
              (gid, u["id"])):
        return g
    raise not_found()


def _public_group(g: dict, viewer: dict) -> dict:
    staff = viewer["role"] in ("teacher", "validator")
    ms = groups.members(g["id"], ("active", "invited"))
    return {"id": g["id"], "name": g["name"], "status": g["status"], "leader_user_id": g["leader_user_id"],
            "org_name": g["org_name"], "org_state": g["org_state"], "reject_reason": g["reject_reason"],
            "avatar": f"/api/blob/avatar/{g['avatar_blob']}" if g["avatar_blob"] else None,
            "members": [{"user_id": m["user_id"], "nickname": m["nickname"], "state": m["state"],
                         "joined_at": m["joined_at"], "left_at": m["left_at"]} for m in ms]
            if staff or any(m["user_id"] == viewer["id"] for m in ms) else []}


@api(auth="user")
def list_(request: Request):
    ch = load(request)
    u = request.state.user
    rows = [dict(r) for r in db.all("SELECT * FROM groups WHERE challenge_id=? ORDER BY name", (ch["id"],))]
    if u["role"] not in ("teacher", "validator"):
        mine = {r[0] for r in db.all("SELECT group_id FROM group_members WHERE user_id=? AND challenge_id=? AND "
                                     "state IN ('active','invited')", (u["id"], ch["id"]))}
        rows = [r for r in rows if r["id"] in mine or r["status"] == "approved"]
    return ok({"groups": [_public_group(g, u) for g in rows]})


@api(auth="teacher")
def create(request: Request):
    ch = load(request)
    data = fields(body(request), ("name", "members", "leader"), ("name", "members"))
    g = groups.create(request.state.user, ch, data["name"], data["members"], data.get("leader"))
    return ok({"group": _public_group(g, request.state.user)}, status=201)


@api(auth="teacher")
def auto(request: Request):
    ch = load(request)
    data = fields(body(request), ("size", "seed", "preview", "rebuild"), ("size",))
    res = groups.auto_balance(request.state.user, ch, size=int(data["size"]), seed=int(data.get("seed", 1)),
                              preview=bool(data.get("preview", True)), rebuild=bool(data.get("rebuild", False)))
    return ok(res)


@api(auth="teacher")
def import_csv(request: Request):
    ch = load(request)
    data = fields(body(request), ("csv",), ("csv",))
    return ok(groups.import_csv(request.state.user, ch, str(data["csv"])[:500_000]))


@api(auth="teacher")
def copy(request: Request):
    ch = load(request)
    data = fields(body(request), ("from",), ("from",))
    src = challenges.by_slug(str(data["from"]))
    if src is None:
        raise not_found()
    return ok({"created": groups.copy_from(request.state.user, ch, src["id"])})


@api(auth="student")
def propose(request: Request):
    ch = load(request)
    data = fields(body(request), ("name", "invites"), ("name",))
    g = groups.propose(request.state.user, ch, data["name"], data.get("invites") or [])
    return ok({"group": _public_group(g, request.state.user)}, status=201)


@api(auth="student")
def invite_response(request: Request):
    gid = path_int(request, "gid")
    data = fields(body(request), ("accept",), ("accept",))
    g = groups.respond_invite(request.state.user, gid, bool(data["accept"]))
    return ok({"group": _public_group(g, request.state.user)})


@api(auth="teacher")
def decide(request: Request):
    gid = path_int(request, "gid")
    data = fields(body(request), ("approve", "reason"), ("approve",))
    g = groups.decide(request.state.user, gid, bool(data["approve"]), data.get("reason", ""))
    return ok({"group": _public_group(g, request.state.user)})


@api(auth="user")
def leader(request: Request):
    gid = path_int(request, "gid")
    _group_visible(request, gid)
    data = fields(body(request), ("user_id",), ("user_id",))
    u = request.state.user
    g = groups.set_leader(u, gid, int(data["user_id"]), by_teacher=u["role"] == "teacher")
    return ok({"group": _public_group(g, u)})


@api(auth="teacher")
def remove_member(request: Request):
    gid = path_int(request, "gid")
    data = fields(body(request), ("user_id", "reason"), ("user_id",))
    g = groups.remove_member(request.state.user, gid, int(data["user_id"]), data.get("reason", ""))
    return ok({"group": _public_group(g, request.state.user)})


@api(auth="teacher")
def move(request: Request):
    gid = path_int(request, "gid")
    data = fields(body(request), ("user_id", "to"), ("user_id", "to"))
    g = groups.move_member(request.state.user, int(data["user_id"]), gid, int(data["to"]))
    return ok({"group": _public_group(g, request.state.user)})


@api(auth="user")
def avatar(request: Request):
    gid = path_int(request, "gid")
    g = _group_visible(request, gid)
    u = request.state.user
    if u["role"] != "teacher" and u["id"] != g["leader_user_id"]:
        raise ApiError("leader_only", 403)
    try:
        webp = avatars.process(raw_body(request, avatars.MAX_BYTES + 1024))
    except avatars.AvatarError as e:
        raise ApiError(str(e))
    digest = request.app.state.blobs.put_bytes(webp)
    db.run("UPDATE groups SET avatar_blob=? WHERE id=?", (digest, gid))
    return ok({"avatar": f"/api/blob/avatar/{digest}"})


@api(auth="user")
def classmates(request: Request):
    """Students a student may invite to a group proposal (GR-07): active, verified, not yet in a group here."""
    ch = load(request)
    rows = db.all("SELECT id, nickname, avatar_blob FROM users WHERE role='student' AND status='active' AND "
                  "gogs_state='verified' AND id<>? AND id NOT IN (SELECT user_id FROM group_members WHERE "
                  "challenge_id=? AND state IN ('active','invited')) ORDER BY nickname",
                  (request.state.user["id"], ch["id"]))
    return ok({"students": [{"id": r["id"], "nickname": r["nickname"],
                             "avatar": f"/api/blob/avatar/{r['avatar_blob']}" if r["avatar_blob"] else None}
                            for r in rows]})


@api(auth="teacher")
def ungrouped(request: Request):
    ch = load(request)
    return ok({"students": groups.ungrouped(ch), "small_groups": groups.warn_small_groups(ch)})


routes = [
    Route("/api/challenges/{slug}/groups", list_, methods=["GET"]),
    Route("/api/challenges/{slug}/groups", create, methods=["POST"]),
    Route("/api/challenges/{slug}/groups/auto", auto, methods=["POST"]),
    Route("/api/challenges/{slug}/groups/import", import_csv, methods=["POST"]),
    Route("/api/challenges/{slug}/groups/copy", copy, methods=["POST"]),
    Route("/api/challenges/{slug}/groups/propose", propose, methods=["POST"]),
    Route("/api/challenges/{slug}/ungrouped", ungrouped, methods=["GET"]),
    Route("/api/challenges/{slug}/classmates", classmates, methods=["GET"]),
    Route("/api/groups/{gid:int}/invite-response", invite_response, methods=["POST"]),
    Route("/api/groups/{gid:int}/decide", decide, methods=["POST"]),
    Route("/api/groups/{gid:int}/leader", leader, methods=["POST"]),
    Route("/api/groups/{gid:int}/remove-member", remove_member, methods=["POST"]),
    Route("/api/groups/{gid:int}/move", move, methods=["POST"]),
    Route("/api/groups/{gid:int}/avatar", avatar, methods=["POST"]),
]
