"""Image library API (D-49 ... D-58). Teacher only. Logic lives in hub/library.py; the guards of pools, reviews and
deletes stay in hub/gt/store.py, so the library cannot bypass a rule.

GET  /api/library/folders                       folder tree [{id, name, kind, count, new?, ...}]
GET  /api/library/images?folder=&status=&q=&offset=&limit=   one page + counts per label status
GET  /api/library/ids?folder=&status=&q=        every id of the filtered list (the labeling sequence)
POST /api/library/folders {name}  PATCH/DELETE /api/library/folders/<id>
POST /api/library/folders/<id>/add|remove {image_ids}
POST /api/library/move {image_ids, to, from?}   to/from are user folder ids
POST /api/library/review {image_ids}            mark reviewed
POST /api/library/send {image_ids, slug, split, with_cluster?, override_reason?, ack_near_dup?}   409 pool_guard
POST /api/library/unsend {image_ids, slug, split?}   remove from a pool
POST /api/library/delete {image_ids, reason?}
"""
from __future__ import annotations

from starlette.requests import Request
from starlette.routing import Route

from .. import library
from ..webutil import ApiError, api, body, client_ip, fields, int_arg, ok, path_int


@api(auth="teacher")
def folders_get(request: Request):
    return ok({"folders": library.folders()})


@api(auth="teacher")
def folder_create(request: Request):
    data = fields(body(request), ("name",), ("name",))
    return ok({"folder": library.create_folder(data["name"], request.state.user)}, status=201)


@api(auth="teacher")
def folder_rename(request: Request):
    data = fields(body(request), ("name",), ("name",))
    return ok({"folder": library.rename_folder(path_int(request, "fid"), data["name"], request.state.user)})


@api(auth="teacher")
def folder_delete(request: Request):
    return ok(library.delete_folder(path_int(request, "fid"), request.state.user))


@api(auth="teacher")
def folder_add(request: Request):
    data = fields(body(request), ("image_ids",), ("image_ids",))
    return ok(library.add_to_folder(path_int(request, "fid"), data["image_ids"], request.state.user))


@api(auth="teacher")
def folder_remove(request: Request):
    data = fields(body(request), ("image_ids",), ("image_ids",))
    return ok(library.remove_from_folder(path_int(request, "fid"), data["image_ids"], request.state.user))


@api(auth="teacher")
def move(request: Request):
    data = fields(body(request), ("image_ids", "to", "from"), ("image_ids", "to"))
    to, frm = data["to"], data.get("from")
    if not isinstance(to, int) or isinstance(to, bool) or (frm is not None and (not isinstance(frm, int) or isinstance(frm, bool))):
        raise ApiError("bad_request", 400)
    return ok(library.move_to_folder(to, data["image_ids"], request.state.user, frm))


@api(auth="teacher")
def images(request: Request):
    q = request.query_params
    return ok(library.list_images(q.get("folder") or "all", status=q.get("status") or None, q=q.get("q", ""),
                                  offset=int_arg(request, "offset", 0, 0), limit=int_arg(request, "limit", 60, 1, 200),
                                  actor=request.state.user, ip=client_ip(request)))


@api(auth="teacher")
def ids(request: Request):
    q = request.query_params
    return ok(library.list_ids(q.get("folder") or "all", q.get("status") or None, q.get("q", "")))


@api(auth="teacher")
def review(request: Request):
    data = fields(body(request), ("image_ids",), ("image_ids",))
    return ok(library.mark_reviewed(data["image_ids"], request.state.user))


@api(auth="teacher")
def send(request: Request):
    data = fields(body(request), ("image_ids", "slug", "split", "with_cluster", "override_reason", "ack_near_dup"),
                  ("image_ids", "slug", "split"))
    return ok(library.send_to_pool(str(data["slug"]), str(data["split"]), data["image_ids"], request.state.user,
                                   with_cluster=bool(data.get("with_cluster")),
                                   override_reason=str(data.get("override_reason", "")),
                                   ack_near_dup=bool(data.get("ack_near_dup"))))


@api(auth="teacher")
def unsend(request: Request):
    data = fields(body(request), ("image_ids", "slug", "split"), ("image_ids", "slug"))
    return ok(library.remove_from_pool(str(data["slug"]), data["image_ids"], request.state.user, data.get("split")))


@api(auth="teacher")
def delete(request: Request):
    data = fields(body(request), ("image_ids", "reason"), ("image_ids",))
    return ok(library.delete_images(request.app.state.blobs, data["image_ids"], request.state.user,
                                    str(data.get("reason", ""))))


routes = [
    Route("/api/library/folders", folders_get, methods=["GET"]),
    Route("/api/library/folders", folder_create, methods=["POST"]),
    Route("/api/library/folders/{fid:int}", folder_rename, methods=["PATCH"]),
    Route("/api/library/folders/{fid:int}", folder_delete, methods=["DELETE"]),
    Route("/api/library/folders/{fid:int}/add", folder_add, methods=["POST"]),
    Route("/api/library/folders/{fid:int}/remove", folder_remove, methods=["POST"]),
    Route("/api/library/move", move, methods=["POST"]),
    Route("/api/library/images", images, methods=["GET"]),
    Route("/api/library/ids", ids, methods=["GET"]),
    Route("/api/library/review", review, methods=["POST"]),
    Route("/api/library/send", send, methods=["POST"]),
    Route("/api/library/unsend", unsend, methods=["POST"]),
    Route("/api/library/delete", delete, methods=["POST"]),
]
