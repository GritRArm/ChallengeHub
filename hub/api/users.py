"""Teacher user management and blob serving (P-04…P-29, S-05, S-09, S-13)."""
from __future__ import annotations

from starlette.requests import Request
from starlette.responses import FileResponse, Response
from starlette.routing import Route

from .. import db, notify, security, users
from ..webutil import ApiError, api, body, fields, not_found, ok, path_int, require_password


@api(auth="teacher")
def list_users(request: Request):
    status = request.query_params.get("status")
    q = (request.query_params.get("q") or "").strip()
    sql, args = "SELECT * FROM users WHERE status<>'removed'", []
    if status in users.STATUSES:
        sql, args = "SELECT * FROM users WHERE status=?", [status]
    if q:
        sql += " AND (username LIKE ? OR nickname LIKE ? OR name LIKE ? OR gogs_user LIKE ?)"
        like = f"%{q[:40]}%"
        args += [like] * 4
    sql += " ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END, created_at DESC LIMIT 1000"
    me = request.state.user
    rows = [users.public(dict(r), me) for r in db.all(sql, tuple(args))]
    for r, raw in zip(rows, db.all(sql, tuple(args))):
        dup = db.scalar("SELECT count(*) FROM users WHERE id<>? AND name=? AND cohort IS ? AND class_id IS ? "
                        "AND status<>'removed'", (raw["id"], raw["name"], raw["cohort"], raw["class_id"]), 0)
        r["possible_duplicate"] = bool(dup)                           # P-16
    return ok({"users": rows})


def _user_or_404(request: Request) -> dict:
    u = users.get(path_int(request, "uid"))
    if u is None:
        raise not_found()
    return u


@api(auth="teacher")
def approve(request: Request):
    data = fields(body(request), ("role",))
    u = users.approve(request.state.user, _user_or_404(request)["id"], role=data.get("role"))
    return ok({"user": users.public(u, request.state.user)})


@api(auth="teacher")
def reject(request: Request):
    data = fields(body(request), ("reason",), ("reason",))
    u = users.reject(request.state.user, _user_or_404(request)["id"], data["reason"])
    return ok({"user": users.public(u, request.state.user)})


@api(auth="teacher")
def disable(request: Request):
    u = users.set_disabled(request.state.user, _user_or_404(request)["id"], True)
    return ok({"user": users.public(u, request.state.user)})


@api(auth="teacher")
def enable(request: Request):
    u = users.set_disabled(request.state.user, _user_or_404(request)["id"], False)
    return ok({"user": users.public(u, request.state.user)})


@api(auth="teacher")
def reset_password(request: Request):
    target = _user_or_404(request)
    data = fields(body(request), ("password",))
    if target["role"] == "teacher":
        require_password(request.state.user, data.get("password"))       # S-13
    pw = users.reset_password(request.state.user, target["id"])
    return ok({"temp_password": pw})


@api(auth="teacher")
def set_role(request: Request):
    data = fields(body(request), ("role", "password"), ("role",))
    target = _user_or_404(request)
    if data["role"] == "teacher" or target["role"] == "teacher":
        require_password(request.state.user, data.get("password"))       # P-03, P-26
    u = users.change_role(request.state.user, target["id"], data["role"])
    return ok({"user": users.public(u, request.state.user)})


@api(auth="teacher")
def remove(request: Request):
    data = fields(body(request), ("password",))
    require_password(request.state.user, data.get("password"))
    users.remove(request.state.user, _user_or_404(request)["id"])
    return ok()


@api(auth="teacher")
def reset_avatar(request: Request):
    target = _user_or_404(request)
    had = bool(target.get("avatar_blob"))
    users.set_avatar(request.state.user, target["id"], None)
    if had:                                                           # P-15: the student is told
        notify.notify(target["id"], "avatar_reset", {"by": request.state.user["nickname"]})
    return ok()


@api(auth="teacher")
def gogs_unlink(request: Request):
    """G-05: the teacher frees a Gogs link (wrong or duplicate account) so the uid can be linked again."""
    data = fields(body(request), ("password",))
    require_password(request.state.user, data.get("password"))
    target = _user_or_404(request)
    users.unlink_gogs(request.state.user, target["id"])
    return ok({"user": users.public(users.get(target["id"]), request.state.user)})


@api(auth="teacher")
def classes(request: Request):
    if request.method == "GET":
        return ok({"classes": [dict(r) for r in db.all("SELECT * FROM school_classes ORDER BY cohort DESC, name")]})
    data = fields(body(request), ("cohort", "name"), ("cohort", "name"))
    try:
        cohort = int(data["cohort"])
        name = security.clean_text(str(data["name"]), max_len=30)
    except (TypeError, ValueError):
        raise ApiError("class_invalid")
    if db.one("SELECT 1 FROM school_classes WHERE cohort=? AND name=?", (cohort, name)):
        raise ApiError("class_exists", 409)
    cid = db.insert("INSERT INTO school_classes(cohort, name) VALUES(?, ?)", (cohort, name))
    return ok({"id": cid}, status=201)


@api(auth="teacher")
def class_toggle(request: Request):
    cid = path_int(request, "cid")
    data = fields(body(request), ("active",), ("active",))
    if db.run("UPDATE school_classes SET active=? WHERE id=?", (1 if data["active"] else 0, cid)) == 0:
        raise not_found()
    return ok()


@api(auth=None)
def avatar_blob(request: Request):
    """Avatars need no sign-in (the TV board has none); the 64-hex hash is the only address, it must belong to a
    current user or group (removed users have none, P-27), and the type is fixed (S-09)."""
    digest = request.path_params["digest"]
    if not db.one("SELECT 1 FROM users WHERE avatar_blob=? UNION SELECT 1 FROM groups WHERE avatar_blob=?",
                  (digest, digest)):
        raise not_found()
    try:
        p = request.app.state.blobs.path(digest)
    except ValueError:
        raise not_found()
    if not p.exists():
        raise not_found()
    return FileResponse(p, media_type="image/webp",
                        headers={"Cache-Control": "public, max-age=31536000, immutable",
                                 "X-Content-Type-Options": "nosniff"})


routes = [
    Route("/api/users", list_users, methods=["GET"]),
    Route("/api/users/{uid:int}/approve", approve, methods=["POST"]),
    Route("/api/users/{uid:int}/reject", reject, methods=["POST"]),
    Route("/api/users/{uid:int}/disable", disable, methods=["POST"]),
    Route("/api/users/{uid:int}/enable", enable, methods=["POST"]),
    Route("/api/users/{uid:int}/reset-password", reset_password, methods=["POST"]),
    Route("/api/users/{uid:int}/role", set_role, methods=["POST"]),
    Route("/api/users/{uid:int}/remove", remove, methods=["POST"]),
    Route("/api/users/{uid:int}/avatar-reset", reset_avatar, methods=["POST"]),
    Route("/api/users/{uid:int}/gogs-unlink", gogs_unlink, methods=["POST"]),
    Route("/api/classes", classes, methods=["GET", "POST"]),
    Route("/api/classes/{cid:int}", class_toggle, methods=["PATCH"]),
    Route("/api/blob/avatar/{digest}", avatar_blob, methods=["GET"]),
]
