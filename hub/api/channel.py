"""Channel endpoints (H-xx). All handlers answer 404 for channels/messages the user cannot read (S-05)."""
from __future__ import annotations

from starlette.requests import Request
from starlette.routing import Route

from .. import channel as ch
from .. import db
from ..webutil import ApiError, api, body, client_ip, fields, int_arg, ok, path_int


def _rid(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def _one_message(user: dict, mid: int) -> dict:
    row = dict(db.one("SELECT * FROM messages WHERE id=?", (mid,)))
    msgs, users = ch.render([row], user)
    return {"message": msgs[0], "users": users}


@api(auth="user")
def list_channels(request: Request):
    return ok({"channels": ch.list_channels(request.state.user)})


@api(auth="user")
def messages(request: Request):
    u, cid = request.state.user, path_int(request, "id")
    if request.method == "GET":
        return ok(ch.page(u, cid, before=int_arg(request, "before"), after=int_arg(request, "after"),
                          around=int_arg(request, "around"), limit=int_arg(request, "limit", ch.PAGE, 1, ch.PAGE)))
    data = fields(body(request), ("body", "reply_to", "client_msg_id"))
    row, dup = ch.post_message(u, cid, data.get("body", ""), reply_to=data.get("reply_to"),
                               client_msg_id=data.get("client_msg_id"))
    return ok({**_one_message(u, row["id"]), "duplicate": dup}, status=200 if dup else 201)


@api(auth="user")
def message(request: Request):
    u, mid = request.state.user, path_int(request, "id")
    if request.method == "PATCH":
        data = fields(body(request), ("body",))
        row = ch.edit_message(u, mid, data.get("body", ""))
    else:
        data = fields(body(request), ("reason",))
        row = ch.delete_message(u, mid, str(data.get("reason") or "")[:300], ip=client_ip(request),
                                request_id=_rid(request))
    return ok(_one_message(u, row["id"]))


@api(auth="user")
def reactions(request: Request):
    u, mid = request.state.user, path_int(request, "id")
    data = fields(body(request), ("kind",), ("kind",))
    on, summary = ch.toggle_reaction(u, mid, data["kind"])
    return ok({"on": on, "reactions": summary})


@api(auth="teacher")
def pin(request: Request):
    u, mid = request.state.user, path_int(request, "id")
    data = fields(body(request), ("pinned",))
    row = ch.set_pin(u, mid, bool(data.get("pinned", True)), ip=client_ip(request), request_id=_rid(request))
    return ok(_one_message(u, row["id"]))


@api(auth="teacher")
def history(request: Request):
    u, mid = request.state.user, path_int(request, "id")
    ch._load(u, mid)
    return ok({"history": ch.history(mid)})


@api(auth="user")
def pins(request: Request):
    return ok(ch.pins(request.state.user, path_int(request, "id")))


@api(auth="user")
def read(request: Request):
    data = fields(body(request), ("last_read_id",))
    return ok(ch.mark_read(request.state.user, path_int(request, "id"), data.get("last_read_id")))


@api(auth="teacher")
def mute(request: Request):
    data = fields(body(request), ("user_id", "duration", "scope", "reason"), ("user_id", "duration"))
    if not isinstance(data["user_id"], int):
        raise ApiError("bad_request")
    cid = path_int(request, "id")
    return ok(ch.mute_user(request.state.user, cid, data["user_id"], str(data["duration"]),
                           scope=data.get("scope", "channel"), reason=str(data.get("reason") or "")[:300],
                           ip=client_ip(request), request_id=_rid(request)))


@api(auth="teacher")
def mutes(request: Request):
    cid = path_int(request, "id")
    if ch.get(cid) is None:
        raise ApiError("not_found", 404)
    return ok({"mutes": ch.list_mutes(cid)})


@api(auth="teacher")
def lock(request: Request):
    data = fields(body(request), ("locked",), ("locked",))
    c = ch.set_locked(request.state.user, path_int(request, "id"), bool(data["locked"]), ip=client_ip(request),
                      request_id=_rid(request))
    return ok({"locked": bool(c["locked"])})


@api(auth="teacher")
def slowmode(request: Request):
    data = fields(body(request), ("seconds",), ("seconds",))
    c = ch.set_slow_mode(request.state.user, path_int(request, "id"), data["seconds"], ip=client_ip(request),
                         request_id=_rid(request))
    return ok({"slow_mode_s": c["slow_mode_s"]})


routes = [
    Route("/api/channels", list_channels, methods=["GET"]),
    Route("/api/channels/{id}/messages", messages, methods=["GET", "POST"]),
    Route("/api/channels/{id}/pins", pins, methods=["GET"]),
    Route("/api/channels/{id}/read", read, methods=["POST"]),
    Route("/api/channels/{id}/mute", mute, methods=["POST"]),
    Route("/api/channels/{id}/mutes", mutes, methods=["GET"]),
    Route("/api/channels/{id}/lock", lock, methods=["POST"]),
    Route("/api/channels/{id}/slowmode", slowmode, methods=["POST"]),
    Route("/api/messages/{id}", message, methods=["PATCH", "DELETE"]),
    Route("/api/messages/{id}/reactions", reactions, methods=["POST"]),
    Route("/api/messages/{id}/pin", pin, methods=["POST"]),
    Route("/api/messages/{id}/history", history, methods=["GET"]),
]
