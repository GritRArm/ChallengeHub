"""Gogs account / organization verification and the teacher's Gogs settings (G-xx, GR-16…GR-22, O-30, O-31)."""
from __future__ import annotations

from starlette.requests import Request
from starlette.routing import Route

from .. import audit, clock, commits, config, db, groups, security
from ..webutil import ApiError, api, body, fields, not_found, ok, path_int, require_password


@api(auth="limited")
def me_link(request: Request):
    """Pending users may link too (P-18): the approval screen then shows 'Gogs verified ✓'."""
    u = request.state.user
    data = fields(body(request), ("url",), ("url",))
    if security.rate_limited(f"verify:{u['id']}", 30, 3600):
        raise ApiError("too_many_tries", 429)                                       # G-12
    return ok(commits.start_link("user", u, str(data["url"])))


@api(auth="limited")
def me_verify(request: Request):
    u = request.state.user
    if security.rate_limited(f"verifycheck:{u['id']}", 1, 10):
        raise ApiError("cooldown", 429, seconds=10)                                 # G-12
    if security.rate_limited(f"verifyhour:{u['id']}", 30, 3600):
        raise ApiError("too_many_tries", 429)
    return ok(commits.check_link("user", u))


def _group_for_leader(request: Request) -> dict:
    g = groups.get(path_int(request, "gid"))
    u = request.state.user
    if g is None:
        raise not_found()
    if u["role"] != "teacher" and g["leader_user_id"] != u["id"]:
        if db.one("SELECT 1 FROM group_members WHERE group_id=? AND user_id=? AND state='active'", (g["id"], u["id"])):
            raise ApiError("leader_only", 403)
        raise not_found()
    return g


@api(auth="user")
def group_link(request: Request):
    g = _group_for_leader(request)
    data = fields(body(request), ("url",), ("url",))
    return ok(commits.start_link("group", g, str(data["url"])))


@api(auth="user")
def group_verify(request: Request):
    g = _group_for_leader(request)
    if security.rate_limited(f"verifycheck:g{g['id']}", 1, 10):
        raise ApiError("cooldown", 429, seconds=10)
    if security.rate_limited(f"verifyhour:g{g['id']}", 30, 3600):
        raise ApiError("too_many_tries", 429)
    return ok(commits.check_link("group", g))


@api(auth="teacher")
def gogs_settings(request: Request):
    """Teacher sets the Gogs address and bot token (stored in data/config.toml, 0600; never returned)."""
    cfg = request.app.state.cfg
    if request.method == "GET":
        return ok({"base_url": cfg.gogs_base_url, "aliases": cfg.gogs_aliases, "bot_user": cfg.gogs_bot_user,
                   "token_set": bool(cfg.gogs_bot_token),
                   "token_hint": ("…" + cfg.gogs_bot_token[-4:]) if cfg.gogs_bot_token else "",
                   "health": db.get_setting("gogs.health", {"state": "unknown"})})
    data = fields(body(request), ("base_url", "aliases", "bot_user", "token", "password"), ("password",))
    require_password(request.state.user, data["password"])
    changed = {}
    for key, section_key in (("base_url", "base_url"), ("aliases", "aliases"), ("bot_user", "bot_user"),
                             ("token", "bot_token")):
        if key in data and data[key] is not None:
            v = data[key]
            if key == "base_url" and v and not str(v).startswith(("http://", "https://")):
                raise ApiError("gogs_url_bad_scheme")
            if key == "aliases" and not isinstance(v, list):
                raise ApiError("bad_request")
            config.set_value(cfg, "gogs", section_key, v)
            changed[key] = "…" if key == "token" else v
    new = config.load(cfg.data_dir)
    cfg.gogs_base_url, cfg.gogs_aliases, cfg.gogs_bot_user, cfg.gogs_bot_token = (
        new.gogs_base_url, new.gogs_aliases, new.gogs_bot_user, new.gogs_bot_token)
    audit.log("gogs.settings", actor=request.state.user, object_kind="config", object_id="gogs", after=changed)
    result = {"saved": True}
    try:
        who = commits.client().whoami()
        result["whoami"] = who.name
        db.set_setting("gogs.health", {"state": "ok", "since": clock.iso(), "failures": 0})
    except Exception as e:
        result["test_error"] = type(e).__name__
        # the same states the repo watch writes (watch.py), so the badge and the commit block agree with the test
        state = {"Unauthorized": "token_rejected", "Forbidden": "forbidden", "Unreachable": "unreachable",
                 "BadResponse": "unreachable"}.get(type(e).__name__, "unknown")
        db.set_setting("gogs.health", {"state": state, "since": clock.iso(), "failures": 0, "detail": type(e).__name__})
    return ok(result)


routes = [
    Route("/api/me/gogs/link", me_link, methods=["POST"]),
    Route("/api/me/gogs/verify", me_verify, methods=["POST"]),
    Route("/api/groups/{gid:int}/org/link", group_link, methods=["POST"]),
    Route("/api/groups/{gid:int}/org/verify", group_verify, methods=["POST"]),
    Route("/api/admin/gogs", gogs_settings, methods=["GET", "PUT"]),
]
