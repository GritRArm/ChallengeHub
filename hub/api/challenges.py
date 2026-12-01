"""Challenge endpoints: list/create/edit, lifecycle buttons, open check, announcement composer (§6a, L-xx, H-19…H-22)."""
from __future__ import annotations

from starlette.requests import Request
from starlette.routing import Route

from .. import audit, challenges, clock, db
from ..webutil import ApiError, api, body, client_ip, fields, not_found, ok


def load(request: Request, slug: str | None = None) -> dict:
    """Challenge visible to this viewer, else 404 (drafts are teacher-only, S-05)."""
    ch = challenges.by_slug(slug or request.path_params["slug"])
    u = request.state.user
    if ch is None:
        raise not_found()
    if ch["state"] == "draft" and (u is None or u["role"] != "teacher"):
        raise not_found()
    return ch


@api(auth="user")
def list_(request: Request):
    u = request.state.user
    rows = db.all("SELECT * FROM challenges ORDER BY CASE state WHEN 'open' THEN 0 WHEN 'paused' THEN 1 "
                  "WHEN 'scheduled' THEN 2 WHEN 'draft' THEN 3 ELSE 4 END, created_at DESC")
    out = [challenges.public(dict(r), u) for r in rows if r["state"] != "draft" or u["role"] == "teacher"]
    return ok({"challenges": out})


@api(auth="teacher")
def create(request: Request):
    data = fields(body(request), ("slug", "title"), ("slug", "title"))
    ch = challenges.create(request.state.user, slug=data["slug"], title=data["title"])
    return ok({"challenge": challenges.public(ch, request.state.user)}, status=201)


@api(auth="teacher")
def duplicate(request: Request):
    """POST /api/challenges/<slug>/duplicate {slug, title} — a new draft with this challenge's setup (GR-01)."""
    src = load(request)
    data = fields(body(request), ("slug", "title"), ("slug",))
    ch = challenges.duplicate(request.state.user, src, slug=data["slug"], title=data.get("title", ""))
    return ok({"challenge": challenges.public(ch, request.state.user)}, status=201)


@api(auth="user")
def one(request: Request):
    ch = load(request)
    u = request.state.user
    if request.method == "GET":
        return ok({"challenge": challenges.public(ch, u), "server_now": clock.iso()})
    if u["role"] != "teacher":
        raise ApiError("forbidden", 403)
    data = body(request)
    rv = data.pop("row_version", None)
    if not isinstance(rv, int):
        raise ApiError("missing_fields", 400, fields=["row_version"])
    ch2, diff = challenges.update(u, ch["id"], data, row_version=rv, ip=client_ip(request))
    warnings = ["needs_calibration"] if ch["state"] != "draft" and any(
        d["key"] in ("cores", "memory_mb") for d in diff) else []                    # L-20
    return ok({"challenge": challenges.public(ch2, u), "diff": diff, "warnings": warnings})


def _action(fn_name: str):
    @api(auth="teacher")
    def handler(request: Request):
        ch = load(request)
        u = request.state.user
        data = body(request)
        if fn_name == "open":
            ch2 = challenges.open_now(u, ch["id"])
        elif fn_name == "pause":
            ch2 = challenges.pause(u, ch["id"])
        elif fn_name == "resume":
            ch2 = challenges.resume(u, ch["id"])
        elif fn_name == "stop":
            fields(data, ("reason", "confirm"), ("reason", "confirm"))
            if data["confirm"] != ch["slug"]:
                raise ApiError("confirm_slug", 400)                                   # A-04
            ch2 = challenges.stop_now(u, ch["id"], data["reason"])
        elif fn_name == "draft":
            ch2 = challenges.back_to_draft(u, ch["id"])
        elif fn_name == "reopen":
            fields(data, ("end_at", "reason", "confirm"), ("end_at", "reason", "confirm"))
            if data["confirm"] != ch["slug"]:
                raise ApiError("confirm_slug", 400)
            ch2 = challenges.reopen(u, ch["id"], data["end_at"], data["reason"])
        elif fn_name == "finalize":
            fields(data, ("confirm",), ("confirm",))
            if data["confirm"] != ch["slug"]:
                raise ApiError("confirm_slug", 400)
            if ch["state"] == "finalized":
                return ok({"challenge": challenges.public(ch, u)})                    # F-13 no-op
            pending = db.scalar("SELECT count(*) FROM eval_results r JOIN evals e ON e.id=r.eval_id WHERE "
                                "e.challenge_id=? AND e.kind='final' AND e.state<>'superseded' AND "
                                "r.state IN ('queued','running')", (ch["id"],), 0)
            if pending:
                raise ApiError("final_pending", 409)                                  # F-14
            from .. import evals
            faults = [r for e in db.all("SELECT id FROM evals WHERE challenge_id=? AND kind='final' AND "
                                        "state NOT IN ('superseded','deleted')", (ch["id"],))
                      for r in evals.server_fault_results(e["id"])]
            if faults:
                raise ApiError("final_server_fault", 409, n=len(faults))              # F-08
            ch2 = challenges.transition(ch["id"], "finalized", actor=u, extra={"finalized_at": clock.iso()})
            if challenges.settings_of(ch2)["reveal_final_after"]:                     # F-19
                from ..gt import store as gt_store
                ids = [i for r in db.all("SELECT images FROM evals WHERE challenge_id=? AND kind='final' AND "
                                         "state<>'superseded'", (ch["id"],)) for i in db.loads(r["images"], [])]
                gt_store.reveal(ids)
        elif fn_name == "archive":
            ch2 = challenges.transition(ch["id"], "archived", actor=u)
        else:
            raise not_found()
        return ok({"challenge": challenges.public(ch2, u)})
    handler.__name__ = f"action_{fn_name}"
    return handler


@api(auth="teacher")
def open_check(request: Request):
    """L-01: what blocks opening / what is advice, plus the numbers behind each pool item (have / need / classes),
    so the control panel can say exactly what to add."""
    ch = load(request)
    blocks, warns = challenges.open_problems(ch)
    details: dict = {}
    try:
        from ..gt import store as gt_store
        for w in gt_store.pool_warnings(ch["id"], challenges.settings_of(ch)["n_images"]):
            d = {k: v for k, v in w.items() if k not in ("code", "severity")}
            for k in ("classes", "clusters", "pairs", "images"):
                if isinstance(d.get(k), list):
                    d["n"] = len(d[k])
                    d[k] = d[k][:8] if k == "classes" else None
            details[w["code"]] = {k: v for k, v in d.items() if v is not None}
    except (ImportError, AttributeError):
        pass
    return ok({"problems": blocks, "warnings": warns, "details": details})


@api(auth="teacher")
def announcement_draft(request: Request):
    """Collect unannounced, non-sensitive settings changes for the composer (H-19…H-21)."""
    ch = load(request)
    rows = audit.unannounced_settings(ch["id"])
    items = []
    for r in rows:
        before, after = db.loads(r["before"], {}), db.loads(r["after"], {})
        for k in after:
            items.append({"audit_id": r["id"], "key": k, "before": before.get(k), "after": after[k], "at": r["at"],
                          "by": r["actor_name"]})
    return ok({"items": items})


@api(auth="teacher")
def announce(request: Request):
    """Post the composed announcement in #announcements and mark the audit rows announced.
    Cancel = no call; the audit rows stay (H-19)."""
    ch = load(request)
    data = fields(body(request), ("text", "audit_ids", "channel"), ("text",))
    text = str(data["text"]).strip()
    if not text or len(text) > 4000:
        raise ApiError("message_length")
    try:
        from .. import channel as chmod                      # built in parallel
        msg = chmod.post_system_or_user(request.state.user, chmod.announcements_channel_id(), text)
    except ImportError:
        cid = db.scalar("SELECT id FROM channels WHERE kind='announcements'")
        if cid is None:
            cid = db.insert("INSERT INTO channels(kind, name, validators_read, created_at) VALUES('announcements',"
                            "'announcements',1,?)", (clock.iso(),))
        msg = {"id": db.insert("INSERT INTO messages(channel_id, author_id, body, created_at) VALUES(?,?,?,?)",
                               (cid, request.state.user["id"], text, clock.iso()))}
    ids = [int(i) for i in (data.get("audit_ids") or []) if isinstance(i, int)]
    valid = [r[0] for r in db.all(f"SELECT id FROM audit WHERE challenge_id=? AND revertable=1 AND id IN "
                                  f"({','.join('?' * len(ids)) or 'NULL'})", (ch["id"], *ids))] if ids else []
    audit.mark_announced(valid)
    return ok({"message_id": msg["id"]})


@api(auth="teacher")
def pools_auto_split(request: Request):
    """POST /api/challenges/<slug>/pools/auto-split {image_ids, sample?, final_fraction?} — L-36…L-41.
    Puts reviewed images into sample / live / final (sample 10, final ≈ 1/3, rest live) keeping near-duplicate
    clusters together. Returns the counts and the skipped images with reasons."""
    ch = load(request)
    data = fields(body(request), ("image_ids", "sample", "final_fraction"), ("image_ids",))
    from .. import pools_auto
    res = pools_auto.auto_split(ch["id"], data["image_ids"], request.state.user,
                                sample=data.get("sample", 10), final_fraction=data.get("final_fraction", 0.33))
    return ok(res)


routes = [
    Route("/api/challenges", list_, methods=["GET"]),
    Route("/api/challenges", create, methods=["POST"]),
    Route("/api/challenges/{slug}", one, methods=["GET", "PATCH"]),
    Route("/api/challenges/{slug}/duplicate", duplicate, methods=["POST"]),
    Route("/api/challenges/{slug}/open-check", open_check, methods=["GET"]),
    Route("/api/challenges/{slug}/announcement-draft", announcement_draft, methods=["GET"]),
    Route("/api/challenges/{slug}/announce", announce, methods=["POST"]),
    Route("/api/challenges/{slug}/pools/auto-split", pools_auto_split, methods=["POST"]),
] + [Route(f"/api/challenges/{{slug}}/{a}", _action(a), methods=["POST"])
     for a in ("open", "pause", "resume", "stop", "draft", "reopen", "finalize", "archive")]
