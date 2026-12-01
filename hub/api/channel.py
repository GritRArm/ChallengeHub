"""Channel endpoints (H-xx). All handlers answer 404 for channels/messages the user cannot read (S-05)."""
from __future__ import annotations

from starlette.requests import Request
from starlette.responses import FileResponse
from starlette.routing import Route

from .. import channel as ch
from .. import db
from ..webutil import ApiError, api, body, client_ip, fields, int_arg, not_found, ok, path_int, raw_body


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
    data = fields(body(request), ("body", "reply_to", "client_msg_id", "attachments"))
    row, dup = ch.post_message(u, cid, data.get("body", ""), reply_to=data.get("reply_to"),
                               client_msg_id=data.get("client_msg_id"), attachments=data.get("attachments"))
    return ok({**_one_message(u, row["id"]), "duplicate": dup}, status=200 if dup else 201)


@api(auth="user")
def attachments(request: Request):
    """Upload one photo as the raw request body (like the avatar upload); returns its id for the next message (H-28)."""
    u, cid = request.state.user, path_int(request, "id")
    if ch.readable(u, cid) is None:
        raise not_found()                                                               # before reading the body (S-05)
    try:
        data = raw_body(request, ch.MAX_PHOTO_BYTES)
    except ApiError as e:
        raise ApiError("photo_too_large", 413, max_mb=ch.MAX_PHOTO_BYTES >> 20) if e.code == "too_large" else e
    return ok({"attachment": ch.upload_photo(u, cid, data, request.app.state.blobs)}, status=201)


@api(auth="user")
def attachment_file(request: Request):
    """The photo itself, only for readers of its channel; anybody else gets 404 (H-31). Fixed type, nosniff (S-09)."""
    digest, ctype = ch.attachment_blob(request.state.user, path_int(request, "id"), request.path_params["kind"])
    try:
        p = request.app.state.blobs.path(digest)
    except ValueError:
        raise not_found()
    if not p.exists():
        raise not_found()
    return FileResponse(p, media_type=ctype, headers={"Cache-Control": "private, max-age=86400",
                                                      "Content-Disposition": "inline"})       # nosniff comes from the app


@api(auth="user")
def members(request: Request):
    return ok({"members": ch.members(request.state.user, path_int(request, "id"))})


@api(auth="user")
def search(request: Request):
    """Message search (H-34): q, channel, from (user id), has=photo, before (message id)."""
    q = request.query_params
    return ok(ch.search(request.state.user, q.get("q", ""), channel_id=int_arg(request, "channel"),
                        from_id=int_arg(request, "from"), has_photo=q.get("has") == "photo", before=int_arg(request, "before")))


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
    Route("/api/chat/search", search, methods=["GET"]),
    Route("/api/channels", list_channels, methods=["GET"]),
    Route("/api/channels/{id}/messages", messages, methods=["GET", "POST"]),
    Route("/api/channels/{id}/pins", pins, methods=["GET"]),
    Route("/api/channels/{id}/attachments", attachments, methods=["POST"]),
    Route("/api/channels/{id}/members", members, methods=["GET"]),
    Route("/api/attachments/{id}/{kind}", attachment_file, methods=["GET"]),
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
