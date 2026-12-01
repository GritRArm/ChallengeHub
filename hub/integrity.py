"""Validator and teacher integrity tools: flags, mentor comments, audit re-run, tie-break overrides, baselines.

* Flags (§6 Validator): anyone staff raises a flag with evidence; only the teacher resolves/dismisses.
* Comments: mentor notes on an entrant (optionally an eval or commit) — visible to the entrant's members + staff.
* Audit re-run (R-26): re-run one stored result in the sandbox on the same images and compare predictions with
  the stored ones (same-class IoU matching); mean IoU ≥ 0.95 and ≥ 95 % matched → "consistent", else a
  'nondeterministic' flag. The score never changes from an audit run.
* Tie-break overrides (B-14): teacher decides "same" / "different" for a hash pair; survives recomputes.
* Baselines (B-13): a teacher-registered model that runs as a shadow entrant in every eval; never ranked.
"""
from __future__ import annotations

from . import audit, challenges, clock, db, entrants, jobs
from .webutil import ApiError

FLAG_KINDS = ("copy", "rule_break", "suspicious_code", "nondeterministic", "label_problem", "other")


def raise_flag(actor: dict, ch: dict, entrant_id: int | None, kind: str, detail: str,
               commit_id: int | None = None) -> int:
    if kind not in FLAG_KINDS:
        raise ApiError("bad_request")
    detail = (detail or "").strip()
    if not detail:
        raise ApiError("evidence_required")
    with db.tx():
        fid = db.insert("INSERT INTO flags(challenge_id, entrant_id, commit_id, kind, detail, raised_by, created_at)"
                        " VALUES(?,?,?,?,?,?,?)", (ch["id"], entrant_id, commit_id, kind, detail[:4000], actor["id"],
                                                   clock.iso()))
        audit.log("flag.raise", actor=actor, object_kind="flag", object_id=fid, challenge_id=ch["id"],
                  after={"kind": kind, "entrant": entrant_id})
        for t in db.all("SELECT id FROM users WHERE role='teacher' AND status='active'"):
            db.insert("INSERT INTO notifications(user_id, kind, payload, coalesce_key, created_at) VALUES(?,?,?,?,?)",
                      (t["id"], "flag_raised", db.dumps({"challenge": ch["slug"], "flag_id": fid, "kind": kind}),
                       f"flags:{ch['id']}", clock.iso()))
    return fid


def resolve_flag(actor: dict, fid: int, decision: str, dismiss: bool) -> None:
    f = db.one("SELECT * FROM flags WHERE id=?", (fid,))
    if f is None or f["state"] != "open":
        raise ApiError("not_found", 404)
    if not (decision or "").strip():
        raise ApiError("reason_required")
    with db.tx():
        db.run("UPDATE flags SET state=?, decision=?, resolved_by=?, resolved_at=? WHERE id=?",
               ("dismissed" if dismiss else "resolved", decision[:2000], actor["id"], clock.iso(), fid))
        audit.log("flag.dismiss" if dismiss else "flag.resolve", actor=actor, object_kind="flag", object_id=fid,
                  challenge_id=f["challenge_id"], reason=decision)


def add_comment(actor: dict, ch: dict, entrant_id: int, body: str, eval_id: int | None = None,
                commit_id: int | None = None) -> int:
    body = (body or "").strip()
    if not body or len(body) > 4000:
        raise ApiError("message_length")
    e = entrants.get(entrant_id)
    if e is None or e["challenge_id"] != ch["id"]:
        raise ApiError("not_found", 404)
    cid = db.insert("INSERT INTO comments(challenge_id, entrant_id, commit_id, eval_id, author_id, body, created_at)"
                    " VALUES(?,?,?,?,?,?,?)", (ch["id"], entrant_id, commit_id, eval_id, actor["id"], body, clock.iso()))
    for uid in entrants.member_ids(e):
        db.insert("INSERT INTO notifications(user_id, kind, payload, created_at) VALUES(?,?,?,?)",
                  (uid, "mentor_comment", db.dumps({"challenge": ch["slug"], "comment_id": cid,
                                                     "from": actor["nickname"]}), clock.iso()))
    return cid


def set_override(actor: dict, ch: dict, a_hash: str, b_hash: str, decision: str, reason: str) -> None:
    if decision not in ("same", "different"):
        raise ApiError("bad_request")
    if not (reason or "").strip():
        raise ApiError("reason_required")
    a, b = sorted([a_hash, b_hash])
    with db.tx():
        db.run("INSERT INTO tiebreak_overrides(challenge_id, a_hash, b_hash, decision, actor_id, reason, at) "
               "VALUES(?,?,?,?,?,?,?) ON CONFLICT(challenge_id, a_hash, b_hash) DO UPDATE SET decision=excluded.decision,"
               " actor_id=excluded.actor_id, reason=excluded.reason, at=excluded.at",
               (ch["id"], a, b, decision, actor["id"], reason[:500], clock.iso()))
        audit.log("tiebreak.override", actor=actor, object_kind="challenge", object_id=ch["id"], challenge_id=ch["id"],
                  after={"a": a, "b": b, "decision": decision}, reason=reason)
    from . import board
    board.build(ch["id"])


def audit_rerun(actor: dict, result_id: int) -> int:
    r = db.one("SELECT * FROM eval_results WHERE id=?", (result_id,))
    if r is None or r["state"] != "ok":
        raise ApiError("not_found", 404)
    return jobs.enqueue("audit_rerun", f"audit_rerun:{result_id}:{clock.ts():.0f}",
                        {"result_id": result_id, "actor_id": actor["id"]}, lane="quick", priority=65, max_attempts=1)


@jobs.handler("audit_rerun", lane="quick")
def _audit_job(payload: dict, job: jobs.Job) -> dict:
    from . import evals, runslots
    from .app_state import blobs, cfg, engine
    from .sandbox.driver import ImageIn, Limits, run_snapshot
    from .scoring import similarity
    r = db.one("SELECT * FROM eval_results WHERE id=?", (payload["result_id"],))
    ev = db.one("SELECT * FROM evals WHERE id=?", (r["eval_id"],))
    ch = challenges.get(ev["challenge_id"])
    s = challenges.settings_of(ch)
    snap = cfg().path("snapshots", str(r["commit_id"]))
    ids = db.loads(ev["images"], [])
    imgs = [ImageIn(ref=str(i), data=blobs().read(db.scalar("SELECT sha FROM images WHERE id=?", (i,)))) for i in ids]
    with runslots.allocator().take(s["cores"], kind="audit") as cpuset:
        res = run_snapshot(engine(), snap, imgs, Limits(cpuset=cpuset, memory_mb=s["memory_mb"],
                                                       init_timeout_s=float(s["load_timeout_s"]),
                                                       image_timeout_s=float(s["image_timeout_s"]) * 3),
                           run_label=f"audit{r['id']}")
    if res.outcome != "ok":
        return {"consistent": False, "reason": res.category}
    gts = evals.gt_images(ch, ids, db.loads(ev["label_versions"], {}))
    stored, _, _ = evals._parse_all(ch, gts, evals.get_json(r["preds_blob"]) or {})
    fresh, _, _ = evals._parse_all(ch, gts, {im.ref: im.frame for im in res.images})
    agree = similarity.prediction_agreement(stored, fresh)
    consistent = agree.get("mean_iou", 0) >= 0.95 and agree.get("matched_fraction", 0) >= 0.95
    if not consistent:
        e = entrants.get(r["entrant_id"])
        actor = db.one("SELECT * FROM users WHERE id=?", (payload["actor_id"],))
        raise_flag(dict(actor), ch, e["id"], "nondeterministic",
                   f"Audit re-run of eval #{ev['number']}: mean IoU {agree.get('mean_iou', 0):.3f}, "
                   f"matched {agree.get('matched_fraction', 0):.0%}", commit_id=r["commit_id"])
    return {"consistent": consistent, **{k: v for k, v in agree.items() if isinstance(v, (int, float))}}


def register_baseline(actor: dict, ch: dict, name: str, zip_bytes: bytes) -> dict:
    """B-13: the teacher uploads a baseline model (zip with miner.py + .onnx); it runs as a shadow entrant."""
    from . import commits
    name = (name or "").strip()[:40] or "baseline"
    with db.tx():
        eid = db.insert("INSERT INTO entrants(challenge_id, kind, baseline_name, joined_at) VALUES(?,?,?,?)",
                        (ch["id"], "baseline", name, clock.iso()))
    e = entrants.get(eid)
    c = commits.teacher_upload(actor, ch, e, zip_bytes, reason=f"baseline {name}")
    db.insert("INSERT INTO baselines(challenge_id, entrant_id, name, model_hash, created_at) VALUES(?,?,?,?,?)",
              (ch["id"], eid, name, c["model_hash"], clock.iso()))
    return {"entrant_id": eid, "model_hash": c["model_hash"]}


@jobs.handler("prelabel", lane="default")
def _prelabel_job(payload: dict, job: jobs.Job) -> dict:
    """D-41: a failure writes nothing (the job reports a category); D-42: boxes saved as v0 'model'."""
    from . import runslots
    from .app_state import blobs, cfg, engine
    from .gt import store as gt_store
    from .sandbox.driver import ImageIn, Limits, run_snapshot
    from .scoring import parse
    ch = challenges.get(payload["challenge_id"])
    s = challenges.settings_of(ch)
    base = db.one("SELECT c.id FROM entrants e JOIN commits c ON c.entrant_id=e.id AND c.state='active' WHERE "
                  "e.challenge_id=? AND e.kind='baseline' ORDER BY e.id LIMIT 1", (ch["id"],))
    if base is None:
        return {"ok": False, "category": "no_baseline"}
    classes = [c["key"] for c in db.loads(ch["classes"], [])]
    ids = [i for i in payload["image_ids"] if db.one("SELECT 1 FROM images WHERE id=?", (i,))]
    imgs = [ImageIn(ref=str(i), data=blobs().read(db.scalar("SELECT sha FROM images WHERE id=?", (i,)))) for i in ids]
    with runslots.allocator().take(s["cores"], kind="prelabel") as cpuset:
        r = run_snapshot(engine(), cfg().path("snapshots", str(base["id"])), imgs,
                         Limits(cpuset=cpuset, memory_mb=s["memory_mb"], init_timeout_s=float(s["load_timeout_s"]),
                                image_timeout_s=float(s["image_timeout_s"]) * 3), run_label=f"prelabel{job.id}")
    if r.outcome != "ok":
        return {"ok": False, "category": r.category}
    saved = 0
    for im in r.images:
        w, h = db.one("SELECT w, h FROM images WHERE id=?", (int(im.ref),))
        p = parse.parse_frame(im.frame or {}, w, h, len(classes), 300)
        if p.structural_error:
            continue
        boxes = [{"k": classes[b[4]], "x1": b[0] / w, "y1": b[1] / h, "x2": b[2] / w, "y2": b[3] / h}
                 for b in p.boxes if b[5] >= 0.25]
        if gt_store.save_prelabel(int(im.ref), boxes, challenge_id=ch["id"]) is not None:
            saved += 1
    return {"ok": True, "saved": saved}
