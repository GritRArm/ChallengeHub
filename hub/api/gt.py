"""Ground-truth API: image upload, YOLO import/export, labels, review, pools, validator contributions.

Teacher-only unless noted. Image ids are internal ids and only teachers ever see them; validators see their own
contributions by contribution id; students get eval images only through per-eval tokens (another module, D-47).
Uploads are raw request bodies streamed to data/tmp (2 GB cap for zips, 40 MB for one image, D-31).
"""
from __future__ import annotations

import hashlib
import os
import tempfile
import threading
import uuid

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import FileResponse, StreamingResponse
from starlette.routing import Route

from .. import audit, db
from ..gt import contrib, store, yolo_io
from ..webutil import ApiError, api, body, client_ip, fields, int_arg, not_found, ok, path_int, require_upload_space

ZIP_CAP = 2 << 30                      # D-31
IMAGE_CAP = 40 << 20                   # D-02
JPEG_CT, WEBP_CT = "image/jpeg", "image/webp"


def _blobs(request: Request):
    return request.app.state.blobs


def _cfg(request: Request):
    return request.app.state.cfg


async def _spool(request: Request, limit: int) -> tuple[str, int, str]:
    """Stream the body to data/tmp (never into memory), hashing as it goes. Cleans up on any failure (D-31).
    Refused with 507 `disk_low` when the disk is nearly full (O-35)."""
    require_upload_space()
    cl = request.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > limit:
        raise ApiError("too_large", 413)
    fd, path = tempfile.mkstemp(dir=_cfg(request).path("tmp"), prefix="up-")
    h, n = hashlib.sha256(), 0
    try:
        with os.fdopen(fd, "wb") as f:
            async for chunk in request.stream():
                n += len(chunk)
                if n > limit:
                    raise ApiError("too_large", 413)
                h.update(chunk)
                f.write(chunk)
        if n == 0:
            raise ApiError("empty_upload", 400)
    except BaseException:
        if os.path.exists(path):
            os.unlink(path)
        raise
    return path, n, h.hexdigest()


def _read_and_remove(path: str) -> bytes:
    try:
        with open(path, "rb") as f:
            return f.read()
    finally:
        os.unlink(path)


def _flag(v) -> bool:
    return str(v or "").lower() in ("1", "true", "yes", "on")


# ------------------------------------------------------------------------------------------------ images
@api(auth="teacher")
async def upload_image(request: Request):
    """POST /api/gt/images?name=<file name>&tags=a,b — raw image bytes. 201 new, 200 duplicate (D-13)."""
    path, n, _ = await _spool(request, IMAGE_CAP)
    data = await run_in_threadpool(_read_and_remove, path)
    if data[:4] == b"PK\x03\x04":
        raise ApiError("use_import", 415)
    tags = [t for t in request.query_params.get("tags", "").split(",") if t.strip()][:30]
    actor = request.state.user
    res = await run_in_threadpool(lambda: store.ingest_image(
        _blobs(request), data, source="teacher", actor_id=actor["id"], orig_name=request.query_params.get("name", ""),
        tags=tags, tmp_dir=_cfg(request).path("tmp")))
    return ok({"image_id": res.image_id, "created": res.created, "duplicate_of": res.duplicate_of,
               "warnings": res.warnings, "near": [{"image_id": i, "distance": d} for i, d in res.near]},
              status=201 if res.created else 200)


def _image_or_404(request: Request) -> dict:
    return store.get_image_row(path_int(request, "iid"))


@api(auth="teacher")
def list_images(request: Request):
    q = request.query_params
    challenge_id, split = int_arg(request, "challenge_id"), q.get("split") or None
    if split and split not in store.SPLITS:
        raise ApiError("bad_split", 400)
    if split == "final":                                          # A-07: final pool views are logged
        audit.log("gt.final_view", actor=request.state.user, ip=client_ip(request), challenge_id=challenge_id,
                  object_kind="challenge", object_id=challenge_id or "")
    rows, total = store.list_images(
        status=q.get("status") or None, source=q.get("source") or None, q=q.get("q", ""), tag=q.get("tag", ""),
        challenge_id=challenge_id, split=split, contributor_id=int_arg(request, "contributor_id"),
        needs_review=_flag(q.get("needs_review")), limit=int_arg(request, "limit", 50, 1, 200),
        offset=int_arg(request, "offset", 0, 0))
    return ok({"images": rows, "total": total})


@api(auth="teacher")
def get_image(request: Request):
    return ok({"image": store.public_image(_image_or_404(request), detail=True)})


@api(auth="teacher")
def patch_image(request: Request):
    data = fields(body(request), ("tags", "note"))
    iid = _image_or_404(request)["id"]
    return ok({"image": store.update_meta(iid, tags=data.get("tags"), note=data.get("note"))})


@api(auth="teacher")
def delete_image(request: Request):
    data = fields(body(request), ("reason",))
    iid = _image_or_404(request)["id"]
    return ok({"result": store.delete_image(_blobs(request), iid, request.state.user, data.get("reason", ""))})


@api(auth="teacher")
def image_status(request: Request):
    data = fields(body(request), ("action", "reason"), ("action",))
    iid = _image_or_404(request)["id"]
    return ok({"image": store.set_status(iid, data["action"], request.state.user, str(data.get("reason", "")))})


# ------------------------------------------------------------------------------------------------ labels
@api(auth="teacher")
def get_labels(request: Request):
    return ok(store.get_labels(_image_or_404(request)["id"]))


@api(auth="teacher")
def save_labels(request: Request):
    data = fields(body(request, 4_000_000), ("boxes", "base_version", "challenge_id", "review", "note", "unfreeze_reason"),
                  ("boxes",))
    iid = _image_or_404(request)["id"]
    bv = data.get("base_version")
    if bv is not None and (not isinstance(bv, int) or isinstance(bv, bool)):
        raise ApiError("bad_request", 400)
    lab = store.save_labels(iid, data["boxes"], actor=request.state.user, base_version=bv,
                            challenge_id=data.get("challenge_id"), review=bool(data.get("review")),
                            note=str(data.get("note", ""))[:200], unfreeze_reason=str(data.get("unfreeze_reason", "")))
    return ok({"label": lab, "image": store.public_image(store.get_image_row(iid))}, status=201)


@api(auth="teacher")
def review_labels(request: Request):
    data = fields(body(request), ("version", "unfreeze_reason"), ("version",))
    iid = _image_or_404(request)["id"]
    lab = store.review_labels(iid, data["version"], actor=request.state.user,
                              unfreeze_reason=str(data.get("unfreeze_reason", "")))
    return ok({"label": lab, "image": store.public_image(store.get_image_row(iid))})


@api(auth="teacher")
def revert_labels(request: Request):
    data = fields(body(request), ("to_version", "base_version", "unfreeze_reason"), ("to_version",))
    iid = _image_or_404(request)["id"]
    lab = store.revert_labels(iid, data["to_version"], actor=request.state.user, base_version=data.get("base_version"),
                              unfreeze_reason=str(data.get("unfreeze_reason", "")))
    return ok({"label": lab}, status=201)


@api(auth="teacher")
def transform_labels(request: Request):
    data = fields(body(request), ("op", "base_version", "unfreeze_reason"), ("op",))
    iid = _image_or_404(request)["id"]
    lab = store.transform_labels(iid, data["op"], actor=request.state.user, base_version=data.get("base_version"),
                                 unfreeze_reason=str(data.get("unfreeze_reason", "")))
    return ok({"label": lab}, status=201)


# ------------------------------------------------------------------------------------------------ zip import
@api(auth="teacher")
async def import_analyze(request: Request):
    """POST /api/gt/imports?name=&challenge_id= — raw zip body. Returns the report and a proposed class mapping."""
    path, n, sha = await _spool(request, ZIP_CAP)
    cid = int_arg(request, "challenge_id")
    name = request.query_params.get("name", "import.zip")
    imp = await run_in_threadpool(lambda: yolo_io.start_import(_cfg(request), path, sha, name=name, challenge_id=cid,
                                                               actor=request.state.user))
    return ok({"import": imp}, status=201)


@api(auth="teacher")
def import_get(request: Request):
    return ok({"import": yolo_io.get_import(path_int(request, "iid"))})


@api(auth="teacher")
def import_commit(request: Request):
    """POST /api/gt/imports/<id>/commit {mapping?, wait?}. Runs in the background unless wait=true."""
    data = fields(body(request), ("mapping", "wait"))
    iid, actor, cfg, blobs = path_int(request, "iid"), request.state.user, _cfg(request), _blobs(request)
    ctx = yolo_io.prepare_commit(iid, data.get("mapping"))
    if ctx["done"]:
        return ok({"import": yolo_io.get_import(iid)})
    if data.get("wait"):
        return ok({"import": yolo_io.run_commit(iid, ctx, cfg=cfg, blobs=blobs, actor=actor)})

    def work():
        try:
            yolo_io.run_commit(iid, ctx, cfg=cfg, blobs=blobs, actor=actor)
        except Exception:
            yolo_io.log.exception("import %s failed", iid)
        finally:
            db.close_thread()
    threading.Thread(target=work, name=f"gt-import-{iid}", daemon=True).start()
    return ok({"import": yolo_io.get_import(iid)}, status=202)


@api(auth="teacher")
def import_cancel(request: Request):
    yolo_io.cancel_import(_cfg(request), path_int(request, "iid"))
    return ok()


# ------------------------------------------------------------------------------------------------ pools
def _challenge_id(request: Request) -> int:
    cid = path_int(request, "cid")
    if db.one("SELECT 1 FROM challenges WHERE id=?", (cid,)) is None:
        raise not_found()
    return cid


@api(auth="teacher")
def pool_get(request: Request):
    cid = _challenge_id(request)
    return ok(store.pool_summary(cid, int_arg(request, "n")))


@api(auth="teacher")
def pool_assign(request: Request):
    data = fields(body(request), ("image_ids", "split", "with_cluster", "override_reason", "ack_near_dup"),
                  ("image_ids", "split"))
    cid = _challenge_id(request)
    res = store.assign_pool(cid, data["image_ids"], data["split"], request.state.user,
                            with_cluster=bool(data.get("with_cluster")), override_reason=str(data.get("override_reason", "")),
                            ack_near_dup=bool(data.get("ack_near_dup")))
    return ok({**res, "warnings": store.pool_warnings(cid)})


@api(auth="teacher")
def pool_remove(request: Request):
    data = fields(body(request), ("image_ids",), ("image_ids",))
    cid = _challenge_id(request)
    if not isinstance(data["image_ids"], list):
        raise ApiError("bad_request", 400)
    return ok(store.remove_from_pool(cid, data["image_ids"], request.state.user))


# ------------------------------------------------------------------------------------------------ export
@api(auth="teacher")
def export(request: Request):
    """GET /api/gt/export?challenge_id=&split=&version=reviewed|head|<n> — streamed YOLO zip (D-32)."""
    cid = int_arg(request, "challenge_id")
    split = request.query_params.get("split", "live")
    v = request.query_params.get("version", "reviewed")
    version = int(v) if v.isdigit() else v
    ch = db.one("SELECT slug FROM challenges WHERE id=?", (cid,)) if cid else None
    if ch is None:
        raise not_found()
    plan, info = yolo_io.export_plan(cid, split, version, _blobs(request))
    audit.log("gt.export", actor=request.state.user, ip=client_ip(request), object_kind="challenge", object_id=cid,
              challenge_id=cid, after={"split": split, "version": version, **info})                # D-32, A-07
    gen = yolo_io.export_stream(cid, split, version, _blobs(request), plan)
    return StreamingResponse(gen, media_type="application/zip", headers={
        "Content-Disposition": f'attachment; filename="{ch["slug"]}-{split}.zip"', "Cache-Control": "no-store"})


@api(auth="teacher")
def storage(request: Request):
    return ok(store.storage_stats(_cfg(request), _blobs(request)))


# ------------------------------------------------------------------------------------------------ inbox
@api(auth="teacher")
def inbox_list(request: Request):
    state = request.query_params.get("state", "pending")
    rows, total = contrib.list_inbox(state, int_arg(request, "limit", 100, 1, 500), int_arg(request, "offset", 0, 0))
    return ok({"items": rows, "total": total})


@api(auth="teacher")
def inbox_decide(request: Request):
    data = fields(body(request), ("ids", "action", "reason"), ("ids", "action"))
    if not isinstance(data["ids"], list) or not all(isinstance(i, int) for i in data["ids"]):
        raise ApiError("bad_request", 400)
    return ok(contrib.decide(_blobs(request), request.state.user, data["ids"], data["action"], str(data.get("reason", ""))))


# ------------------------------------------------------------------------------------------------ validators
@api(auth="validator")
async def contribute(request: Request):
    """POST /api/gt/contributions?name=&consent=1&note=&challenge_id= — raw image bytes. 201 new, 200 replay (V-13)."""
    q = request.query_params
    if not _flag(q.get("consent")):
        raise ApiError("consent_required", 400)
    path, n, _ = await _spool(request, IMAGE_CAP)
    data = await run_in_threadpool(_read_and_remove, path)
    cid = int(q["challenge_id"]) if q.get("challenge_id", "").isdigit() else None
    user = request.state.user
    res = await run_in_threadpool(lambda: contrib.submit(
        _blobs(request), user, data, name=q.get("name", ""), consent=True, note=q.get("note", ""), challenge_id=cid,
        batch_id=q.get("batch") or uuid.uuid4().hex[:16], tmp_dir=_cfg(request).path("tmp")))
    return ok(res, status=200 if res["replayed"] else 201)


@api(auth="validator")
def contributions_mine(request: Request):
    return ok({"items": contrib.list_own(request.state.user["id"], int_arg(request, "limit", 200, 1, 500),
                                         int_arg(request, "offset", 0, 0))})


@api(auth="validator")
def contribution_withdraw(request: Request):
    return ok(contrib.withdraw(_blobs(request), request.state.user, path_int(request, "cid")))


@api(auth="validator")
async def contribution_labels(request: Request):
    """POST /api/gt/contributions/<id>/labels — body: YOLO label text (V-03)."""
    raw = await request.body()
    if len(raw) > 2 << 20:
        raise ApiError("too_large", 413)
    text = yolo_io.decode_label_bytes(raw)
    cid, user = path_int(request, "cid"), request.state.user
    return ok(await run_in_threadpool(lambda: contrib.add_labels(user, cid, text)))


# ------------------------------------------------------------------------------------------------ blobs
@api(auth="staff")
def blob(request: Request):
    """GET /api/gt/blob/<sha> — full image (JPEG) or thumbnail (WebP), fixed content types (S-09). Teachers: any
    stored image; validators: only their own uploads. Everyone else gets 404 (D-47)."""
    digest = request.path_params["digest"]
    row = db.one("SELECT id, sha, thumb_s, thumb_m, status, contributor_id FROM images WHERE (sha=? OR thumb_s=? OR thumb_m=?)"
                 " AND status<>'purged' LIMIT 1", (digest, digest, digest))
    if row is None:
        raise not_found()
    user = request.state.user
    if user["role"] != "teacher":
        if row["contributor_id"] != user["id"] or row["status"] in ("quarantine", "purged"):
            raise not_found()
        if not db.one("SELECT 1 FROM contributions WHERE image_id=? AND contributor_id=? AND state<>'withdrawn' AND merged=0",
                      (row["id"], user["id"])):
            raise not_found()
    try:
        p = request.app.state.blobs.path(digest)
    except ValueError:
        raise not_found()
    if not p.exists():
        raise not_found()
    return FileResponse(p, media_type=JPEG_CT if digest == row["sha"] else WEBP_CT,
                        headers={"Cache-Control": "private, max-age=31536000, immutable"})


routes = [
    Route("/api/gt/images", upload_image, methods=["POST"]),
    Route("/api/gt/images", list_images, methods=["GET"]),
    Route("/api/gt/images/{iid:int}", get_image, methods=["GET"]),
    Route("/api/gt/images/{iid:int}", patch_image, methods=["PATCH"]),
    Route("/api/gt/images/{iid:int}", delete_image, methods=["DELETE"]),
    Route("/api/gt/images/{iid:int}/status", image_status, methods=["POST"]),
    Route("/api/gt/images/{iid:int}/labels", get_labels, methods=["GET"]),
    Route("/api/gt/images/{iid:int}/labels", save_labels, methods=["POST"]),
    Route("/api/gt/images/{iid:int}/review", review_labels, methods=["POST"]),
    Route("/api/gt/images/{iid:int}/revert", revert_labels, methods=["POST"]),
    Route("/api/gt/images/{iid:int}/transform", transform_labels, methods=["POST"]),
    Route("/api/gt/imports", import_analyze, methods=["POST"]),
    Route("/api/gt/imports/{iid:int}", import_get, methods=["GET"]),
    Route("/api/gt/imports/{iid:int}", import_cancel, methods=["DELETE"]),
    Route("/api/gt/imports/{iid:int}/commit", import_commit, methods=["POST"]),
    Route("/api/gt/pools/{cid:int}", pool_get, methods=["GET"]),
    Route("/api/gt/pools/{cid:int}/assign", pool_assign, methods=["POST"]),
    Route("/api/gt/pools/{cid:int}/remove", pool_remove, methods=["POST"]),
    Route("/api/gt/export", export, methods=["GET"]),
    Route("/api/gt/storage", storage, methods=["GET"]),
    Route("/api/gt/inbox", inbox_list, methods=["GET"]),
    Route("/api/gt/inbox/decide", inbox_decide, methods=["POST"]),
    Route("/api/gt/contributions", contribute, methods=["POST"]),
    Route("/api/gt/contributions", contributions_mine, methods=["GET"]),
    Route("/api/gt/contributions/{cid:int}/withdraw", contribution_withdraw, methods=["POST"]),
    Route("/api/gt/contributions/{cid:int}/labels", contribution_labels, methods=["POST"]),
    Route("/api/gt/blob/{digest}", blob, methods=["GET"]),
]
