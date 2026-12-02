"""Setup, sign-up, sign-in/out, own account (P-01…P-29, S-01…S-04)."""
from __future__ import annotations

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from .. import VERSION, audit, avatars, clock, db, security, users
from ..webutil import ApiError, api, body, client_ip, fields, ok, raw_body


def _set_cookie(resp: JSONResponse, request: Request, token: str, max_age: int | None) -> None:
    resp.set_cookie(security.SESSION_COOKIE, token, max_age=max_age, httponly=True, samesite="lax",
                    secure=request.url.scheme == "https", path="/")


def _cfg(request: Request):
    return request.app.state.cfg


@api(auth=None)
def state(request: Request):
    """Bootstrap info for the page: setup needed? signed in? server time (countdowns use it)."""
    u = request.state.user
    s = request.state.session
    return ok({
        "version": VERSION,
        "server_now": clock.iso(),
        "setup_needed": db.scalar("SELECT count(*) FROM users WHERE role='teacher' AND status='active'", (), 0) == 0,
        "signup_open": bool(db.get_setting("signup_open", True)),
        "site_name": db.get_setting("site_name", "Challenge Hub"),
        "timezone": request.app.state.site_tz,
        "default_theme": db.get_setting("default_theme", "midnight"),
        "hidden_themes": db.get_setting("hidden_themes", []),
        "user": users.public(u, u) if u else None,
        "limited": bool(s and s["limited"]),
        "classes": [dict(r) for r in db.all("SELECT id, cohort, name FROM school_classes WHERE active=1 "
                                             "ORDER BY cohort DESC, name")],
    })


@api(auth=None)
def setup(request: Request):
    """Create the first teacher with the one-time code (P-01, P-02)."""
    data = fields(body(request), ("code", "username", "password", "name", "nickname"),
                  ("code", "username", "password", "name", "nickname"))
    ip = client_ip(request)
    if security.rate_limited(f"setup:{ip}", 10, 15 * 60, record=False):
        raise ApiError("too_many_tries", 429)
    cfg = _cfg(request)
    if db.scalar("SELECT count(*) FROM users WHERE role='teacher' AND status='active'", (), 0) > 0:
        raise ApiError("setup_done", 409)
    if not security.check_setup_code(cfg.data_dir, data["code"]):
        security.hit(f"setup:{ip}")
        raise ApiError("setup_code_wrong", 403)
    with request.app.state.setup_lock:
        if db.scalar("SELECT count(*) FROM users WHERE role='teacher' AND status='active'", (), 0) > 0:
            raise ApiError("setup_done", 409)
        u = users.create_teacher(username=data["username"], password=data["password"], name=data["name"],
                                 nickname=data["nickname"])
        security.consume_setup_code(cfg.data_dir)
    token, max_age = security.new_session(u["id"], remember=False, limited=False, ip=ip,
                                          agent=request.headers.get("user-agent", ""))
    resp = ok({"user": users.public(u, u)})
    _set_cookie(resp, request, token, max_age)
    return resp


@api(auth=None)
def signup(request: Request):
    data = fields(body(request), ("username", "password", "name", "nickname", "cohort", "class_id", "role",
                                  "gogs_url"), ("username", "password", "name", "nickname", "gogs_url"))
    ip = client_ip(request)
    if security.rate_limited(f"signup:{ip}" if security.per_ip_enabled() else "signup:all",
                             20 if security.per_ip_enabled() else 200, 3600):
        # P-17: the sign-up window is an hour (not the 15 minutes of sign-in). A whole class behind one address
        # (a NAT router, Windows port forwarding before the self-test) hits it: tell the teacher in "Needs you".
        if security.per_ip_enabled():
            seen = db.get_setting("signup_refused", {}) or {}
            fresh = seen.get("last_at", "") >= clock.iso(clock.ts() - 3600)
            db.set_setting("signup_refused", {"n": (seen.get("n", 0) if fresh else 0) + 1, "last_at": clock.iso()})
        raise ApiError("too_many_signups", 429)
    u = users.signup(data)
    token, max_age = security.new_session(u["id"], remember=False, limited=True, ip=ip,
                                          agent=request.headers.get("user-agent", ""))
    resp = ok({"user": users.public(u, u), "limited": True}, status=201)
    _set_cookie(resp, request, token, max_age)
    return resp


@api(auth="limited")
def edit_signup(request: Request):
    data = fields(body(request), ("name", "nickname", "cohort", "class_id", "role", "gogs_url"))
    u = users.edit_signup(request.state.user, data)
    return ok({"user": users.public(u, u)})


@api(auth=None)
def login(request: Request):
    data = fields(body(request), ("username", "password", "remember"), ("username", "password"))
    username, pw = str(data["username"])[:64], str(data["password"])[:400]
    ip = client_ip(request)
    if security.login_blocked(username, ip):
        security.burn_time(pw)
        raise ApiError("too_many_tries", 429)
    u = users.by_username(username)
    if u is None or u["status"] == "removed":
        security.burn_time(pw)
        security.login_failed(username, ip)
        raise ApiError("login_wrong", 401)
    if not security.verify_password(pw, u["pw_hash"]):
        security.login_failed(username, ip)
        if db.scalar("SELECT count(*) FROM throttle WHERE key=? AND at>?",
                     (f"login:acct:{username.lower()}", clock.ts() - 900), 0) in (10, 25, 50):
            audit.log("user.login_failures", object_kind="user", object_id=u["id"], ip=ip)
        raise ApiError("login_wrong", 401)
    if u["status"] == "disabled":
        raise ApiError("account_disabled", 403)
    limited = u["status"] in ("pending", "rejected")
    token, max_age = security.new_session(u["id"], remember=bool(data.get("remember")) and not limited,
                                          limited=limited, ip=ip, agent=request.headers.get("user-agent", ""))
    db.run("UPDATE users SET last_login=? WHERE id=?", (clock.iso(), u["id"]))
    resp = ok({"user": users.public(u, u), "limited": limited})
    _set_cookie(resp, request, token, max_age)
    return resp


@api(auth="limited")
def logout(request: Request):
    security.end_session(request.cookies.get(security.SESSION_COOKIE))
    resp = ok()
    resp.delete_cookie(security.SESSION_COOKIE, path="/")
    return resp


@api(auth="limited")
def me(request: Request):
    u = request.state.user
    if request.method == "GET":
        return ok({"user": users.public(u, u), "limited": bool(request.state.session["limited"])})
    if u["status"] != "active":
        raise ApiError("waiting_for_approval", 403)
    data = fields(body(request), ("nickname", "prefs"))
    u2 = users.update_self(u, data)
    return ok({"user": users.public(u2, u2)})


@api(auth="limited")
def me_password(request: Request):
    data = fields(body(request), ("old", "new"), ("old", "new"))
    users.change_password(request.state.user, data["old"], data["new"],
                          keep_token=request.cookies.get(security.SESSION_COOKIE))
    return ok()


@api(auth="user")
def me_logout_others(request: Request):
    security.end_all_sessions(request.state.user["id"], except_token=request.cookies.get(security.SESSION_COOKIE))
    return ok()


@api(auth="limited")
def me_avatar(request: Request):
    u = request.state.user
    if request.method == "DELETE":
        users.set_avatar(u, u["id"], None)
        return ok()
    data = raw_body(request, avatars.MAX_BYTES + 1024)
    try:
        webp = avatars.process(data)
    except avatars.AvatarError as e:
        raise ApiError(str(e))
    digest = request.app.state.blobs.put_bytes(webp)
    users.set_avatar(u, u["id"], digest)
    return ok({"avatar": f"/api/blob/avatar/{digest}"})


routes = [
    Route("/api/state", state, methods=["GET"]),
    Route("/api/setup", setup, methods=["POST"]),
    Route("/api/signup", signup, methods=["POST"]),
    Route("/api/signup/edit", edit_signup, methods=["POST"]),
    Route("/api/login", login, methods=["POST"]),
    Route("/api/logout", logout, methods=["POST"]),
    Route("/api/me", me, methods=["GET", "PATCH"]),
    Route("/api/me/password", me_password, methods=["POST"]),
    Route("/api/me/logout-others", me_logout_others, methods=["POST"]),
    Route("/api/me/avatar", me_avatar, methods=["POST", "DELETE"]),
]
