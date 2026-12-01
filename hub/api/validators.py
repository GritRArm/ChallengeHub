"""Validator/teacher endpoints: flags, comments, audit re-run, overrides, baselines, code view, calibration."""
from __future__ import annotations

from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from .. import challenges, db, entrants, integrity
from ..webutil import ApiError, api, body, fields, not_found, ok, path_int, raw_body
from .challenges import load


@api(auth="staff")
def flags(request: Request):
    ch = load(request)
    if request.method == "GET":
        st = request.query_params.get("state", "open")
        rows = db.all("SELECT f.*, u.nickname AS raised_by_name FROM flags f LEFT JOIN users u ON u.id=f.raised_by "
                      "WHERE f.challenge_id=? AND f.state=? ORDER BY f.id DESC", (ch["id"], st))
        return ok({"flags": [dict(r) for r in rows]})
    data = fields(body(request), ("entrant_id", "kind", "detail", "commit_id"), ("kind", "detail"))
    fid = integrity.raise_flag(request.state.user, ch, data.get("entrant_id"), data["kind"], data["detail"],
                               data.get("commit_id"))
    return ok({"id": fid}, status=201)


@api(auth="teacher")
def resolve(request: Request):
    data = fields(body(request), ("decision", "dismiss"), ("decision",))
    integrity.resolve_flag(request.state.user, path_int(request, "fid"), data["decision"], bool(data.get("dismiss")))
    return ok()


@api(auth="user")
def comments(request: Request):
    ch = load(request)
    u = request.state.user
    eid = int(request.query_params.get("entrant") or 0) if request.method == "GET" else None
    if request.method == "GET":
        e = entrants.get(eid) if eid else entrants.for_user(ch["id"], u["id"])
        if e is None or e["challenge_id"] != ch["id"]:
            raise not_found()
        if u["role"] not in ("teacher", "validator") and u["id"] not in entrants.member_ids(e):
            raise not_found()
        rows = db.all("SELECT c.*, u.nickname AS author FROM comments c JOIN users u ON u.id=c.author_id WHERE "
                      "c.entrant_id=? AND c.deleted_at IS NULL ORDER BY c.id", (e["id"],))
        return ok({"comments": [dict(r) for r in rows]})
    if u["role"] not in ("teacher", "validator"):
        raise ApiError("forbidden", 403)
    data = fields(body(request), ("entrant_id", "body", "eval_id", "commit_id"), ("entrant_id", "body"))
    cid = integrity.add_comment(u, ch, int(data["entrant_id"]), data["body"], data.get("eval_id"),
                                data.get("commit_id"))
    return ok({"id": cid}, status=201)


@api(auth="staff")
def rerun(request: Request):
    jid = integrity.audit_rerun(request.state.user, path_int(request, "rid"))
    return ok({"job_id": jid}, status=202)


@api(auth="teacher")
def override(request: Request):
    ch = load(request)
    data = fields(body(request), ("a_hash", "b_hash", "decision", "reason"), ("a_hash", "b_hash", "decision", "reason"))
    integrity.set_override(request.state.user, ch, data["a_hash"], data["b_hash"], data["decision"], data["reason"])
    return ok()


@api(auth="teacher")
def baseline(request: Request):
    ch = load(request)
    name = request.query_params.get("name", "baseline")
    return ok(integrity.register_baseline(request.state.user, ch, name, raw_body(request, 200 * 1024 * 1024)),
              status=201)


@api(auth="user")
def commit_file(request: Request):
    """Code view: staff always; the entrant's members; everyone after finalize if the teacher made code public."""
    c = db.one("SELECT * FROM commits WHERE id=?", (path_int(request, "cid"),))
    if c is None:
        raise not_found()
    u = request.state.user
    e = entrants.get(c["entrant_id"])
    ch = challenges.get(c["challenge_id"])
    allowed = u["role"] in ("teacher", "validator") or u["id"] in entrants.member_ids(e) or (
        ch["state"] in ("finalized", "archived") and db.get_setting(f"code_public:{ch['id']}", False))
    if not allowed:
        raise not_found()
    path = request.path_params["path"]
    f = next((x for x in db.loads(c["files"], []) if x["path"] == path), None)
    if f is None:
        raise not_found()
    if path.lower().endswith(".onnx"):
        return ok({"path": path, "size": f["size"], "sha256": f["sha256"], "binary": True})
    data = request.app.state.blobs.read(f["sha256"])
    return Response(data, media_type="text/plain; charset=utf-8",
                    headers={"Content-Disposition": "inline", "X-Content-Type-Options": "nosniff"})


@api(auth="teacher")
def code_public(request: Request):
    ch = load(request)
    if request.method == "GET":
        return ok({"public": bool(db.get_setting(f"code_public:{ch['id']}", False))})
    data = fields(body(request), ("public",), ("public",))
    if ch["state"] not in ("finalized", "archived") and data["public"]:
        raise ApiError("only_after_finalize", 409)
    db.set_setting(f"code_public:{ch['id']}", bool(data["public"]))
    return ok()


@api(auth="teacher")
def prelabel(request: Request):
    """D-41/D-42: run the challenge's baseline model on unlabeled images and save its boxes as version 0
    (author 'model'). They must be saved by a person before they can be reviewed."""
    ch = load(request)
    data = fields(body(request), ("image_ids",), ("image_ids",))
    ids = [int(i) for i in data["image_ids"]][:500]
    from .. import jobs
    n_press = db.scalar("SELECT count(*) FROM jobs WHERE kind='prelabel'", (), 0)   # D-41: every press is a new job
    jid = jobs.enqueue("prelabel", f"prelabel:{ch['id']}:{abs(hash(tuple(ids)))}:{n_press}", {"challenge_id": ch["id"],
                       "image_ids": ids}, lane="default", priority=60, max_attempts=1)
    return ok({"job_id": jid}, status=202)


routes = [
    Route("/api/challenges/{slug}/flags", flags, methods=["GET", "POST"]),
    Route("/api/flags/{fid:int}/resolve", resolve, methods=["POST"]),
    Route("/api/challenges/{slug}/comments", comments, methods=["GET", "POST"]),
    Route("/api/results/{rid:int}/rerun", rerun, methods=["POST"]),
    Route("/api/challenges/{slug}/tiebreak-override", override, methods=["POST"]),
    Route("/api/challenges/{slug}/baselines", baseline, methods=["POST"]),
    Route("/api/commits/{cid:int}/files/{path:path}", commit_file, methods=["GET"]),
    Route("/api/challenges/{slug}/code-public", code_public, methods=["GET", "POST"]),
    Route("/api/challenges/{slug}/prelabel", prelabel, methods=["POST"]),
]
