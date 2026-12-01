"""Notifications and the single poll endpoint (H-15, H-26)."""
from __future__ import annotations

from starlette.requests import Request
from starlette.routing import Route

from .. import channel, notify
from ..webutil import ApiError, api, body, fields, int_arg, ok


@api(auth="user")
def poll(request: Request):
    """GET /api/poll?cursor=…&visible=1 → {changed:false,…} when idle, else messages/unread/notifications/boards."""
    q = request.query_params
    return ok(channel.poll(request.state.user, q.get("cursor"), q.get("visible", "1") != "0"),
              headers={"Cache-Control": "no-store"})


@api(auth="user")
def list_(request: Request):
    u = request.state.user
    items = notify.list_for(u["id"], limit=int_arg(request, "limit", 50, 1, notify.KEEP),
                            before=int_arg(request, "before"),
                            unread_only=request.query_params.get("unread") == "1")
    return ok({"notifications": items, "unread": notify.unread_count(u["id"])})


@api(auth="user")
def read(request: Request):
    """Body: {"ids": [..]} or {"all": true}."""
    u = request.state.user
    data = fields(body(request), ("ids", "all", "up_to"))
    if data.get("all"):
        n = notify.mark_read(u["id"])
    elif isinstance(data.get("ids"), list) and all(isinstance(i, int) for i in data["ids"]):
        n = notify.mark_read(u["id"], data["ids"])
    elif isinstance(data.get("up_to"), int):
        n = notify.mark_read(u["id"], up_to=data["up_to"])
    else:
        raise ApiError("bad_request")
    return ok({"marked": n, "unread": notify.unread_count(u["id"])})


routes = [
    Route("/api/poll", poll, methods=["GET"]),
    Route("/api/notifications", list_, methods=["GET"]),
    Route("/api/notifications/read", read, methods=["POST"]),
]
