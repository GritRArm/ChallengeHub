"""Board, My evals, eval detail with the gallery, eval images, teacher eval controls, TV link.

Reveal rules (§3 A3, F-07, F-19, S-05, S-06, D-47):
* live evals: entrant members see everything the challenge reveals (images / GT / logs flags); other students
  only if students_see_others (no logs); staff always.
* final eval before finalize: members see only the error category and latency rounded to 10 ms — no score,
  no images, no logs. After finalize, members and validators see the scores (the final ranking shows them
  anyway); the final pool's images, GT and logs only if reveal_final_after (the teacher always).
* images are addressed by (eval, position), never by image id or file name.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets

from starlette.requests import Request
from starlette.responses import FileResponse, Response
from starlette.routing import Route

from .. import audit, board, challenges, clock, db, entrants, evals, gallery, scheduler
from ..webutil import ApiError, api, body, fields, not_found, ok, path_int
from .challenges import load


def _is_member(viewer: dict, e: dict) -> bool:
    if e["kind"] == "user":
        return e["user_id"] == viewer["id"]
    if e["kind"] == "group":
        return bool(db.one("SELECT 1 FROM group_members WHERE group_id=? AND user_id=? AND state='active'",
                           (e["group_id"], viewer["id"])))
    return False


def access(viewer: dict, ch: dict, ev: dict, e: dict) -> str | None:
    """'full' | 'others' | 'hidden' | None (404)."""
    s = challenges.settings_of(ch)
    role = viewer["role"]
    finalized = ch["state"] in ("finalized", "archived")
    if role == "teacher":
        return "full"
    if ev["kind"] == "final":
        if not finalized:                                                       # F-07
            return "hidden" if _is_member(viewer, e) else None
        return "full" if role == "validator" or _is_member(viewer, e) else None  # pool content: final_pool_ok
    if role == "validator":
        return "full"
    if _is_member(viewer, e):
        return "full"
    if s["students_see_others"] and ev["kind"] == "live":
        return "others"
    return None


def final_pool_ok(viewer: dict, ch: dict, ev: dict) -> bool:
    """May this viewer see the images, GT and logs of this eval? Live/quick: yes (the reveal flags decide the rest).
    Final: the teacher always; everyone else only after finalize with reveal_final_after on (F-19)."""
    if ev["kind"] != "final" or viewer["role"] == "teacher":
        return True
    return ch["state"] in ("finalized", "archived") and bool(challenges.settings_of(ch)["reveal_final_after"])


def _eval_or_404(ch: dict, kind: str, number: int) -> dict:
    ev = db.one("SELECT * FROM evals WHERE challenge_id=? AND kind=? AND number=? AND state<>'deleted'",
                (ch["id"], kind, number))
    if ev is None:
        raise not_found()
    return dict(ev)


@api(auth="user")
def board_(request: Request):
    ch = load(request)
    snap = board.get(ch["id"])
    return ok(board.view(snap, request.state.user, ch))


def _rank_of(rows) -> dict[int, tuple[int, float]]:
    vals = sorted(((r["after"], r["entrant_id"]) for r in rows), key=lambda x: -x[0])
    out, prev, rank = {}, None, 0
    for i, (a, eid) in enumerate(vals):
        if prev is None or a < prev - 1e-9:
            rank = i + 1
        prev = a
        out[eid] = (rank, vals[0][0] if vals else 0.0)
    return out


def _rank_in_eval(eval_id: int) -> dict[int, tuple[int, float]]:
    return _rank_of(db.all("SELECT r.entrant_id, s.after FROM eval_results r JOIN eval_scores s ON s.result_id=r.id AND "
                           "s.current=1 WHERE r.eval_id=? AND r.state IN ('ok','own_fail')", (eval_id,)))


def _ranks_in_evals(eval_ids: list[int]) -> dict[int, dict[int, tuple[int, float]]]:
    """Same as _rank_in_eval for many evals in ONE query (the "my evals" page used one query per eval: 55 evals = 55 queries)."""
    if not eval_ids:
        return {}
    marks = ",".join("?" * len(eval_ids))
    by: dict[int, list] = {i: [] for i in eval_ids}
    for r in db.all(f"SELECT r.eval_id, r.entrant_id, s.after FROM eval_results r JOIN eval_scores s ON s.result_id=r.id AND "
                    f"s.current=1 WHERE r.eval_id IN ({marks}) AND r.state IN ('ok','own_fail')", tuple(eval_ids)):
        by[r["eval_id"]].append(r)
    return {i: _rank_of(rs) for i, rs in by.items()}


@api(auth="user")
def mine(request: Request):
    """My evals table (§6 student): one row per eval of my entrant."""
    ch = load(request)
    u = request.state.user
    e = entrants.for_user(ch["id"], u["id"])
    if e is None:
        return ok({"evals": [], "entrant": None})
    rows = db.all("SELECT r.*, ev.number, ev.kind, ev.created_at AS ev_at, ev.images, ev.state AS ev_state, s.raw, "
                  "s.after, s.pillars, s.per_class, c.sha FROM eval_results r JOIN evals ev ON ev.id=r.eval_id "
                  "LEFT JOIN eval_scores s ON s.result_id=r.id AND s.current=1 LEFT JOIN commits c ON c.id=r.commit_id "
                  "WHERE r.entrant_id=? AND ev.state NOT IN ('deleted','superseded') ORDER BY ev.created_at DESC",
                  (e["id"],))
    out = []
    ranks = _ranks_in_evals([r["eval_id"] for r in rows])
    for r in rows:
        ev = {"kind": r["kind"]}
        mode = access(u, ch, ev, e)
        if mode is None:
            continue
        item = {"kind": r["kind"], "number": r["number"], "at": r["ev_at"], "n_images": len(db.loads(r["images"], [])),
                "state": r["state"], "category": r["category"], "sha7": (r["sha"] or "")[:7]}
        if mode == "hidden":
            item["p95_ms"] = round(r["p95_ms"] / 10) * 10 if r["p95_ms"] else None
            item["hidden"] = True
        else:
            rk = ranks.get(r["eval_id"], {}).get(e["id"])
            item.update(raw=r["raw"], after=r["after"], pillars=db.loads(r["pillars"], {}) if r["pillars"] else {},
                        p95_ms=r["p95_ms"], latency=r["latency_state"], rank=rk[0] if rk else None,
                        best=rk[1] if rk else None, message=r["message"])
        out.append(item)
    return ok({"evals": out, "entrant": entrants.display(e, u, challenges.settings_of(ch)["names"])})


@api(auth="user")
def detail(request: Request):
    """Eval detail for one entrant: per-class AP, latency, logs, gallery."""
    ch = load(request)
    u = request.state.user
    kind = request.path_params["kind"]
    if kind not in ("live", "final", "quick"):
        raise not_found()
    ev = _eval_or_404(ch, kind, path_int(request, "number"))
    eid = request.query_params.get("entrant")
    if eid:
        e = entrants.get(int(eid)) if eid.isdigit() else None
    else:
        e = entrants.for_user(ch["id"], u["id"])
    if e is None or e["challenge_id"] != ch["id"]:
        raise not_found()
    mode = access(u, ch, ev, e)
    if mode is None:
        raise not_found()
    r = db.one("SELECT * FROM eval_results WHERE eval_id=? AND entrant_id=?", (ev["id"], e["id"]))
    if r is None:
        raise not_found()
    base = {"eval": {"kind": kind, "number": ev["number"], "at": ev["created_at"], "state": ev["state"],
                     "n_images": len(db.loads(ev["images"], []))},
            "result": {"state": r["state"], "category": r["category"]}}
    if mode == "hidden":
        base["result"]["p95_ms"] = round(r["p95_ms"] / 10) * 10 if r["p95_ms"] else None
        base["hidden"] = True
        return ok(base)
    s = challenges.settings_of(ch)
    staff = u["role"] in ("teacher", "validator")
    sc = db.one("SELECT * FROM eval_scores WHERE result_id=? AND current=1", (r["id"],))
    classes = db.loads(ch["classes"], [])
    base["result"].update(
        message=r["message"], failed_index=r["failed_index"], raw=sc["raw"] if sc else None,
        after=sc["after"] if sc else None, pillars=db.loads(sc["pillars"], {}) if sc else {},
        per_class=db.loads(sc["per_class"], {}) if sc else {}, counts=db.loads(sc["counts"], {}) if sc else {},
        latency={"state": r["latency_state"], "p50": r["p50_ms"], "p95": r["p95_ms"], "max": r["max_ms"],
                 "init": r["init_ms"]})
    base["classes"] = classes
    rk = _rank_in_eval(ev["id"]).get(e["id"])
    base["result"]["rank"] = rk[0] if rk else None
    base["result"]["sha7"] = (db.scalar("SELECT sha FROM commits WHERE id=?", (r["commit_id"],), "") or "")[:7]
    pool_ok = final_pool_ok(u, ch, ev)
    show_logs = pool_ok and (staff or (mode == "full" and (s["reveal_live_logs"] or kind == "final")))
    if show_logs and r["log_blob"]:
        base["log"] = request.app.state.blobs.read(r["log_blob"]).decode("utf-8", "replace")
    show_images = pool_ok and (staff or (mode in ("full", "others") and (s["reveal_live_images"] or kind == "final")))
    show_gt = pool_ok and (staff or (mode in ("full", "others") and (s["reveal_live_gt"] or kind == "final")))
    if show_images:
        image_ids = db.loads(ev["images"], [])
        gts = evals.gt_images(ch, image_ids, db.loads(ev["label_versions"], {}))
        frames = evals.get_json(r["preds_blob"]) or {}
        timings = (evals.get_json(r["timings_blob"]) or {}).get("ms", [])
        preds, _, _ = evals._parse_all(ch, gts, frames) if r["state"] == "ok" else ({}, {}, None)
        items = []
        for i, g in enumerate(gts):
            m = gallery.mark(g, preds.get(g.ref, []))
            item = {"idx": i, "w": g.w, "h": g.h, "pred": m["pred"], "tp": m["tp"], "fp": m["fp"],
                    "ms": timings[i] if i < len(timings) else None,
                    "url": f"/api/evals/{ev['id']}/images/{i}"}
            if show_gt:
                item.update(gt=m["gt"], fn=m["fn"])
            items.append(item)
        base["gallery"] = items
    return ok(base)


@api(auth="user")
def eval_image(request: Request):
    """S-06/D-47: image by (eval, position) with the same access rule as the detail page."""
    u = request.state.user
    ev = db.one("SELECT * FROM evals WHERE id=?", (path_int(request, "eval_id"),))
    if ev is None:
        raise not_found()
    ev = dict(ev)
    ch = challenges.get(ev["challenge_id"])
    idx = path_int(request, "idx")
    ids = db.loads(ev["images"], [])
    if not 0 <= idx < len(ids):
        raise not_found()
    s = challenges.settings_of(ch)
    allowed = False
    if u["role"] == "teacher":
        allowed = True
    elif not final_pool_ok(u, ch, ev):
        allowed = False                                                         # F-19: final pool stays hidden
    else:
        for e in db.all("SELECT e.* FROM eval_results r JOIN entrants e ON e.id=r.entrant_id WHERE r.eval_id=?",
                        (ev["id"],)):
            mode = access(u, ch, ev, dict(e))
            if mode in ("full", "others") and (u["role"] == "validator" or s["reveal_live_images"]
                                               or ev["kind"] == "final"):
                allowed = True
                break
    if not allowed:
        raise not_found()
    sha = db.scalar("SELECT sha FROM images WHERE id=?", (ids[idx],))
    p = request.app.state.blobs.path(sha)
    if not p.exists():
        raise not_found()
    return FileResponse(p, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@api(auth="teacher")
def run_now(request: Request):
    ch = load(request)
    ev = scheduler.run_now(request.state.user, ch)
    return ok({"eval": {"number": ev["number"], "kind": ev["kind"]}}, status=201)


@api(auth="teacher")
def skip_next(request: Request):
    ch = load(request)
    return ok({"skip_next": scheduler.toggle_skip_next(request.state.user, ch)})


@api(auth="teacher")
def delete_eval(request: Request):
    """W-14/A-04: soft delete (reason + typed slug). Removed from windows, tie-break and streak displays."""
    ch = load(request)
    kind = request.path_params["kind"]
    ev = _eval_or_404(ch, kind, path_int(request, "number"))
    data = fields(body(request), ("reason", "confirm"), ("reason", "confirm"))
    if data["confirm"] != ch["slug"]:
        raise ApiError("confirm_slug", 400)
    if ev["state"] in ("created", "running"):
        raise ApiError("eval_running", 409)
    with db.tx():
        db.run("UPDATE evals SET state='deleted', reason=? WHERE id=?", (str(data["reason"])[:300], ev["id"]))
        audit.log("eval.delete", actor=request.state.user, object_kind="eval", object_id=ev["id"],
                  challenge_id=ch["id"], before={"state": ev["state"]}, after={"state": "deleted"},
                  reason=str(data["reason"]))
    board.build(ch["id"])
    return ok()


@api(auth="teacher")
def rescore(request: Request):
    """A-05/L-17/F-12: full re-score of every finished eval from stored predictions, using the latest reviewed
    label version of each image (old score rows are kept). Not after finalize: the published ranking is closed."""
    ch = load(request)
    if ch["state"] in ("finalized", "archived"):
        raise ApiError("challenge_closed", 409)
    data = fields(body(request), ("reason",), ("reason",))
    from .. import jobs
    jid = jobs.enqueue("rescore_challenge", f"rescore:{ch['id']}:manual:{clock.ts():.0f}",
                       {"challenge_id": ch["id"], "labels": True}, priority=40)
    audit.log("eval.rescore", actor=request.state.user, object_kind="challenge", object_id=ch["id"],
              challenge_id=ch["id"], reason=str(data["reason"]))
    return ok({"job_id": jid}, status=202)


@api(auth="teacher")
def rejudge_latency(request: Request):
    """L-19 "Re-judge latency": after changing latency_ms / latency_q, judge the past live evals again from their
    stored timings (no sandbox run) and rebuild the streaks. Audited."""
    ch = load(request)
    data = fields(body(request), ("reason",), ())
    out = evals.rejudge_latency(ch["id"])
    audit.log("eval.rejudge_latency", actor=request.state.user, object_kind="challenge", object_id=ch["id"],
              challenge_id=ch["id"], after=out, reason=str(data.get("reason", ""))[:300])
    return ok(out)


# ------------------------------------------------------------------------------------------- final: server faults
def _final_eval(ch: dict) -> dict | None:
    r = db.one("SELECT * FROM evals WHERE challenge_id=? AND kind='final' AND state NOT IN ('superseded','deleted') "
               "ORDER BY id DESC LIMIT 1", (ch["id"],))
    return dict(r) if r else None


@api(auth="teacher")
def final_rerun(request: Request):
    """F-08: re-run the final results that ended GREY with a server problem, on the SAME frozen final eval
    (same images, labels and roster). Only in final review."""
    ch = load(request)
    if ch["state"] != "final_review":
        raise ApiError("only_in_final_review", 409)
    ev = _final_eval(ch)
    rows = evals.server_fault_results(ev["id"]) if ev else []
    if not rows:
        raise ApiError("nothing_to_rerun", 409)
    from .. import jobs
    with db.tx():
        for r in rows:
            n = db.scalar("SELECT count(*) FROM jobs WHERE idem_key=? OR idem_key LIKE ?",
                          (f"eval_run:{r['id']}", f"eval_run:{r['id']}:%"), 0)
            db.run("UPDATE eval_results SET state='queued', category=NULL, message='', finished_at=NULL WHERE id=?",
                   (r["id"],))
            jobs.enqueue("eval_run", f"eval_run:{r['id']}:rerun{n}", {"result_id": r["id"]}, lane="eval",
                         priority=evals.LANE_PRIORITY["final"])
        db.run("UPDATE evals SET state='running', finished_at=NULL WHERE id=?", (ev["id"],))
        audit.log("final.rerun", actor=request.state.user, object_kind="eval", object_id=ev["id"],
                  challenge_id=ch["id"], after={"results": [r["id"] for r in rows]})
    return ok({"requeued": len(rows)}, status=202)


@api(auth="teacher")
def final_exclude(request: Request):
    """F-08: leave one entrant out of the final (e.g. after a server problem that keeps coming back). The reason is
    required and audited; the entrant's final row stays visible to the teacher as 'excluded'."""
    ch = load(request)
    if ch["state"] != "final_review":
        raise ApiError("only_in_final_review", 409)
    data = fields(body(request), ("entrant_id", "reason"), ("entrant_id", "reason"))
    reason = str(data["reason"] or "").strip()
    if not reason:
        raise ApiError("reason_required", 400)
    ev = _final_eval(ch)
    r = db.one("SELECT * FROM eval_results WHERE eval_id=? AND entrant_id=?",
               (ev["id"], int(data["entrant_id"]))) if ev and isinstance(data["entrant_id"], int) else None
    if r is None:
        raise not_found()
    if r["state"] in ("queued", "running"):
        raise ApiError("final_pending", 409)
    db.run("UPDATE eval_results SET excluded=? WHERE id=?", (reason[:200], r["id"]))
    audit.log("final.exclude", actor=request.state.user, object_kind="entrant", object_id=r["entrant_id"],
              challenge_id=ch["id"], before={"excluded": r["excluded"]}, after={"excluded": reason[:200]}, reason=reason)
    board.build(ch["id"])
    return ok()


# ------------------------------------------------------------------------------------------- TV link
def _tv_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@api(auth="teacher")
def tv_link(request: Request):
    ch = load(request)
    if request.method == "GET":
        return ok({"exists": bool(ch["tv_token_hash"])})                       # the token itself is never stored
    if request.method == "DELETE":
        db.run("UPDATE challenges SET tv_token_hash=NULL WHERE id=?", (ch["id"],))
        audit.log("tv.revoke", actor=request.state.user, object_kind="challenge", object_id=ch["id"],
                  challenge_id=ch["id"])
        return ok()
    token = secrets.token_urlsafe(24)
    db.run("UPDATE challenges SET tv_token_hash=? WHERE id=?", (_tv_hash(token), ch["id"]))
    audit.log("tv.create", actor=request.state.user, object_kind="challenge", object_id=ch["id"], challenge_id=ch["id"])
    return ok({"url": f"/tv/{ch['slug']}?k={token}"})


@api(auth=None)
def tv_board(request: Request):
    """Read-only board for the classroom screen: nickname mode, no repos, no final data (§6d)."""
    ch = challenges.by_slug(request.path_params["slug"])
    token = request.query_params.get("k", "")
    if ch is None or not ch["tv_token_hash"] or not hmac.compare_digest(ch["tv_token_hash"], _tv_hash(token)):
        raise not_found()
    snap = board.get(ch["id"])
    viewer = {"id": -1, "role": "student"}
    snap = dict(snap)
    snap["challenge"] = dict(snap["challenge"], names="nickname", students_see_others=False)
    out = board.view(snap, viewer, ch)
    for r in out["rows"]:
        r["entrant"]["repo"] = None
        r["can_open"] = False
        r["cards"] = {k: {kk: vv for kk, vv in v.items() if kk != "result_id"} for k, v in r["cards"].items()}
    return ok(out)


routes = [
    Route("/api/challenges/{slug}/board", board_, methods=["GET"]),
    Route("/api/challenges/{slug}/evals/mine", mine, methods=["GET"]),
    Route("/api/challenges/{slug}/evals/{kind}/{number:int}", detail, methods=["GET"]),
    Route("/api/evals/{eval_id:int}/images/{idx:int}", eval_image, methods=["GET"]),
    Route("/api/challenges/{slug}/run-now", run_now, methods=["POST"]),
    Route("/api/challenges/{slug}/evals/{kind}/{number:int}/delete", delete_eval, methods=["POST"]),
    Route("/api/challenges/{slug}/rescore", rescore, methods=["POST"]),
    Route("/api/challenges/{slug}/rejudge-latency", rejudge_latency, methods=["POST"]),
    Route("/api/challenges/{slug}/final/rerun", final_rerun, methods=["POST"]),
    Route("/api/challenges/{slug}/final/exclude", final_exclude, methods=["POST"]),
    Route("/api/challenges/{slug}/skip-next", skip_next, methods=["POST"]),
    Route("/api/challenges/{slug}/tv-link", tv_link, methods=["GET", "POST", "DELETE"]),
    Route("/api/tv/{slug}", tv_board, methods=["GET"]),
]
