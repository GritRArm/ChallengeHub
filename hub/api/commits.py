"""Commit, preflight, teacher upload, re-activate, invalidate; job status for the browser."""
from __future__ import annotations

from starlette.requests import Request
from starlette.routing import Route

from .. import challenges, commits, db, entrants
from ..webutil import ApiError, api, body, fields, not_found, ok, path_int, raw_body
from .challenges import load


def _commit_public(c: dict) -> dict:
    return {"id": c["id"], "sha": c["sha"], "sha7": c["sha"][:7], "state": c["state"], "source": c["source"],
            "reason_code": c["reason_code"], "reason_detail": c["reason_detail"], "requested_at": c["requested_at"],
            "activated_at": c["activated_at"], "ended_at": c["ended_at"], "counted": bool(c["counted"]),
            "files": db.loads(c["files"], []), "message": c["message"]}


@api(auth="user")
def repo(request: Request):
    ch = load(request)
    u = request.state.user
    e = entrants.for_user(ch["id"], u["id"])
    if e is None:
        raise commits.not_enrolled_error(ch)
    out = commits.repo_status(ch, e)
    out["daily_used"] = commits.daily_used(e, ch)
    out["daily_limit"] = challenges.settings_of(ch)["commits_per_day"]
    return ok(out)


@api(auth="user")
def history(request: Request):
    ch = load(request)
    u = request.state.user
    eid = request.query_params.get("entrant")
    if eid and u["role"] in ("teacher", "validator"):
        e = entrants.get(int(eid)) if eid.isdigit() else None
    else:
        e = entrants.for_user(ch["id"], u["id"])
    if e is None or e["challenge_id"] != ch["id"]:
        raise not_found()
    rows = db.all("SELECT * FROM commits WHERE entrant_id=? ORDER BY id DESC LIMIT 200", (e["id"],))
    return ok({"commits": [_commit_public(dict(r)) for r in rows]})


@api(auth="user")
def create(request: Request):
    ch = load(request)
    data = fields(body(request), ("sha", "idem"), ("sha", "idem"))
    c = commits.request_commit(request.state.user, ch, str(data["sha"]), str(data["idem"]))
    return ok({"commit": _commit_public(c)}, status=202)


@api(auth="user")
def one(request: Request):
    c = db.one("SELECT * FROM commits WHERE id=?", (path_int(request, "cid"),))
    if c is None:
        raise not_found()
    u = request.state.user
    e = entrants.get(c["entrant_id"])
    if u["role"] not in ("teacher", "validator") and entrants.for_user(e["challenge_id"], u["id"]) != e:
        raise not_found()
    return ok({"commit": _commit_public(dict(c))})


@api(auth="user")
def reactivate(request: Request):
    ch = load(request)
    c = commits.reactivate(request.state.user, ch, path_int(request, "cid"))
    return ok({"commit": _commit_public(c)})


@api(auth="teacher")
def invalidate(request: Request):
    data = fields(body(request), ("reason", "policy"), ("reason", "policy"))
    c = commits.invalidate(request.state.user, path_int(request, "cid"), data["reason"], data["policy"])
    return ok({"commit": _commit_public(c)})


@api(auth="teacher")
def upload(request: Request):
    ch = load(request)
    e = entrants.get(path_int(request, "eid"))
    if e is None or e["challenge_id"] != ch["id"]:
        raise not_found()
    reason = request.query_params.get("reason", "")
    data = raw_body(request, 200 * 1024 * 1024)
    c = commits.teacher_upload(request.state.user, ch, e, data, reason)
    return ok({"commit": _commit_public(c)}, status=201)


@api(auth="user")
def preflight(request: Request):
    ch = load(request)
    data = fields(body(request), ("sha",), ("sha",))
    jid = commits.preflight(request.state.user, ch, str(data["sha"]))
    return ok({"job_id": jid}, status=202)


@api(auth="user")
def job_status(request: Request):
    """The owner of a preflight (or a teacher) reads its state/result."""
    j = db.one("SELECT * FROM jobs WHERE id=?", (path_int(request, "jid"),))
    if j is None:
        raise not_found()
    payload = db.loads(j["payload"], {})
    u = request.state.user
    if u["role"] != "teacher" and u["id"] not in (payload.get("user_id"), payload.get("actor_id")):
        raise not_found()
    return ok({"state": j["state"], "result": db.loads(j["result"], None), "error": (j["error"] or "")[:200]
               if u["role"] == "teacher" else None})


routes = [
    Route("/api/challenges/{slug}/repo", repo, methods=["GET"]),
    Route("/api/challenges/{slug}/commits", history, methods=["GET"]),
    Route("/api/challenges/{slug}/commits", create, methods=["POST"]),
    Route("/api/challenges/{slug}/commits/{cid:int}/reactivate", reactivate, methods=["POST"]),
    Route("/api/challenges/{slug}/entrants/{eid:int}/upload", upload, methods=["POST"]),
    Route("/api/challenges/{slug}/preflight", preflight, methods=["POST"]),
    Route("/api/commits/{cid:int}", one, methods=["GET"]),
    Route("/api/commits/{cid:int}/invalidate", invalidate, methods=["POST"]),
    Route("/api/jobs/{jid:int}", job_status, methods=["GET"]),
]
