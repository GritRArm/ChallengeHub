"""Validator image contributions (V-01…V-14).

A validator uploads images (optionally with YOLO labels); they land in the teacher's global inbox (V-10).
The contributor only ever learns: received, accepted, rejected (with the reason), withdrawn. Never which pool an
image is in, and never that it duplicated an existing image (V-05, V-06).
"""
from __future__ import annotations

import sqlite3
from datetime import timedelta

from .. import audit, clock, db
from ..blobs import BlobStore
from ..webutil import ApiError
from . import store, yolo_io

PER_DAY = 200                       # V-01
MAX_FILE = 40 * 1024 * 1024
MAX_PENDING = 1000


def visible_state(row) -> dict:
    """What the contributor may see (V-05, V-06). Quarantine looks like a rejection without a reason."""
    s = row["state"]
    if s == "pending":
        s = "received"
    elif s == "quarantine":
        s = "rejected"
    out = {"id": row["id"], "state": s, "batch_id": row["batch_id"], "orig_name": row["orig_name"],
           "created_at": row["created_at"], "decided_at": row["decided_at"]}
    if s == "rejected" and row["state"] == "rejected":
        out["reason"] = row["reason"]
    return out


def check_limits(user_id: int, n: int = 1) -> None:
    """V-01: 200 per rolling day, 1000 pending. Over → 429 with the time the limit frees up."""
    since = clock.iso(clock.ts() - 86400)
    day = db.scalar("SELECT count(*) FROM contributions WHERE contributor_id=? AND created_at>?", (user_id, since), 0)
    if day + n > PER_DAY:
        oldest = db.scalar("SELECT min(created_at) FROM contributions WHERE contributor_id=? AND created_at>?",
                           (user_id, since))
        reset = clock.iso(clock.parse(oldest) + timedelta(days=1)) if oldest else None
        raise ApiError("rate_limited", 429, reset_at=reset, limit=PER_DAY)
    pending = db.scalar("SELECT count(*) FROM contributions WHERE contributor_id=? AND state='pending' AND merged=0",
                        (user_id,), 0)
    if pending + n > MAX_PENDING:
        raise ApiError("too_many_pending", 429, limit=MAX_PENDING)


def _suggested(challenge_id) -> dict | None:
    """V-10: a challenge the validator cannot see is ignored; the image just goes to the global inbox."""
    if not challenge_id:
        return None
    ch = db.one("SELECT id, classes, state FROM challenges WHERE id=?", (challenge_id,))
    return dict(ch) if ch and ch["state"] != "draft" else None


def submit(blobs: BlobStore, user: dict, data: bytes, *, name: str, consent: bool, note: str = "",
           challenge_id: int | None = None, batch_id: str, label_text: str | None = None, tmp_dir=None) -> dict:
    """One image from a validator. Idempotent by (contributor, original sha) (V-13). Returns the contributor view
    plus `label_errors` (V-03)."""
    if not consent:
        raise ApiError("consent_required", 400)
    if len(data) > MAX_FILE:
        raise ApiError("image_too_large", 413)
    uid = user["id"]
    orig_sha = store.images.sha256(data)
    ex = db.one("SELECT * FROM contributions WHERE contributor_id=? AND orig_sha=?", (uid, orig_sha))
    if ex is not None and ex["state"] != "withdrawn":
        return {**visible_state(ex), "replayed": True, "label_errors": db.loads(ex["label_errors"], [])}
    check_limits(uid)
    sug = _suggested(challenge_id)
    ing = store.ingest_image(blobs, data, source="validator", contributor_id=uid, consent=True, orig_name=name,
                             tags=["contribution"], tmp_dir=tmp_dir)
    merged = 0 if ing.created else 1                                         # V-05
    label_errors: list = []
    if ing.created and label_text is not None:
        if sug is None:
            label_errors = [{"code": "labels_need_challenge"}]
        else:
            classes = db.loads(sug["classes"], [])
            row = store.get_image_row(ing.image_id)
            lp = yolo_io.parse_label_text(label_text, valid_ids=set(range(len(classes))), size=(row["w"], row["h"]))
            label_errors = lp.problems
            boxes_ = [{"k": classes[c]["key"], "x1": a, "y1": b, "x2": x, "y2": y} for c, a, b, x, y in lp.boxes]
            store.add_import_labels(ing.image_id, boxes_, actor=user, problems=lp.problems, advance=False,
                                    warnings=[dict(w, source="contribution") for w in lp.warnings])
    try:
        with db.tx() as c:
            if ex is not None:                                               # re-submission after a withdrawal
                c.execute("UPDATE contributions SET state='pending', reason='', decided_at=NULL, decided_by=NULL,"
                          " image_id=?, merged=?, label_errors=?, suggested_challenge_id=? WHERE id=?",
                          (ing.image_id, merged, db.dumps(label_errors), sug["id"] if sug else None, ex["id"]))
                cid = ex["id"]
            else:
                cid = c.execute(
                    "INSERT INTO contributions(image_id, contributor_id, batch_id, orig_sha, suggested_challenge_id, note,"
                    " consent, state, created_at, merged, orig_name, label_errors) VALUES(?,?,?,?,?,?,1,'pending',?,?,?,?)",
                    (ing.image_id, uid, batch_id, orig_sha, sug["id"] if sug else None, note[:500], clock.iso(), merged,
                     store.clean_name(name), db.dumps(label_errors))).lastrowid
    except sqlite3.IntegrityError:                                           # lost a race with a double click (V-13)
        ex = db.one("SELECT * FROM contributions WHERE contributor_id=? AND orig_sha=?", (uid, orig_sha))
        return {**visible_state(ex), "replayed": True, "label_errors": []}
    if not merged:
        store.notify_teachers("gt_inbox_new", {"n_new": 1}, coalesce_key="gt_inbox:" + clock.iso()[:13])   # V-12
    row = db.one("SELECT * FROM contributions WHERE id=?", (cid,))
    return {**visible_state(row), "replayed": False, "label_errors": label_errors}


def list_own(user_id: int, limit: int = 200, offset: int = 0) -> list[dict]:
    rows = db.all("SELECT c.*, i.thumb_s, i.contributor_id AS owner FROM contributions c JOIN images i ON i.id=c.image_id"
                  " WHERE c.contributor_id=? ORDER BY c.id DESC LIMIT ? OFFSET ?", (user_id, limit, offset))
    out = []
    for r in rows:
        v = visible_state(r)
        v["note"] = r["note"]
        v["thumb"] = r["thumb_s"] if r["owner"] == user_id and r["state"] != "withdrawn" else None
        v["label_errors"] = db.loads(r["label_errors"], [])
        out.append(v)
    return out


def withdraw(blobs: BlobStore, user: dict, contribution_id: int) -> dict:
    """V-14: only while pending. The image is removed when nobody else has a claim on it."""
    with db.tx() as c:
        r = c.execute("SELECT * FROM contributions WHERE id=? AND contributor_id=?", (contribution_id, user["id"])).fetchone()
        if r is None:
            raise ApiError("not_found", 404)
        if r["state"] != "pending":
            raise ApiError("not_pending", 409)
        c.execute("UPDATE contributions SET state='withdrawn', decided_at=? WHERE id=?", (clock.iso(), r["id"]))
        img = c.execute("SELECT * FROM images WHERE id=?", (r["image_id"],)).fetchone()
        others = c.execute("SELECT 1 FROM contributions WHERE image_id=? AND id<>? AND state IN ('pending','accepted')",
                           (r["image_id"], r["id"])).fetchone()
        if (img["contributor_id"] == user["id"] and not r["merged"] and not others
                and img["status"] in ("inbox", "labeling", "review")):
            store.purge(blobs, img["id"], user, "withdrawn by contributor")
        audit.log("gt.contribution_withdraw", actor=user, object_kind="contribution", object_id=r["id"])
    return visible_state(db.one("SELECT * FROM contributions WHERE id=?", (r["id"],)))


# ------------------------------------------------------------------------------------------------ teacher side
def list_inbox(state: str = "pending", limit: int = 100, offset: int = 0) -> tuple[list[dict], int]:
    total = db.scalar("SELECT count(*) FROM contributions WHERE merged=0 AND state=?", (state,), 0)
    rows = db.all("SELECT c.*, u.nickname, i.thumb_s, i.thumb_m, i.w, i.h, i.warnings, i.status image_status"
                  " FROM contributions c JOIN images i ON i.id=c.image_id LEFT JOIN users u ON u.id=c.contributor_id"
                  " WHERE c.merged=0 AND c.state=? ORDER BY c.id LIMIT ? OFFSET ?", (state, limit, offset))
    out = []
    for r in rows:
        out.append({"id": r["id"], "image_id": r["image_id"], "contributor_id": r["contributor_id"],
                    "contributor": r["nickname"], "batch_id": r["batch_id"], "orig_name": r["orig_name"], "note": r["note"],
                    "consent": bool(r["consent"]), "suggested_challenge_id": r["suggested_challenge_id"], "state": r["state"],
                    "created_at": r["created_at"], "thumb_s": r["thumb_s"], "thumb_m": r["thumb_m"], "w": r["w"], "h": r["h"],
                    "warnings": db.loads(r["warnings"], []), "label_errors": db.loads(r["label_errors"], []),
                    "has_labels": store._head(r["image_id"]) is not None, "image_status": r["image_status"]})
    return out, total


def decide(blobs: BlobStore, actor: dict, ids: list[int], action: str, reason: str = "") -> dict:
    """V-04: accept / reject (reason required) / quarantine (V-11). Merged duplicates follow their image.
    The contributor gets one notification per batch (V-12)."""
    if action not in ("accept", "reject", "quarantine"):
        raise ApiError("bad_action", 400)
    if action == "reject" and not reason.strip():
        raise ApiError("reason_required", 400)
    done, skipped = [], []
    batch = audit.new_batch()
    for cid in ids:
        r = db.one("SELECT * FROM contributions WHERE id=?", (cid,))
        if r is None or r["state"] != "pending" or r["merged"]:
            skipped.append(cid)
            continue
        iid = r["image_id"]
        with db.tx() as c:
            state = {"accept": "accepted", "reject": "rejected", "quarantine": "quarantine"}[action]
            img = store.get_image_row(iid)
            if action == "accept":
                if img["status"] == "inbox":
                    has = store._head(iid)
                    dropped = has is not None and any(w.get("dropped") for w in has["warnings"])
                    c.execute("UPDATE images SET status=? WHERE id=?", ("review" if has is not None and not dropped else "labeling", iid))
                    if dropped:
                        store.add_image_warning(iid, {"code": "needs_review"})
            elif img["status"] in ("inbox", "labeling", "review"):
                store.set_status(iid, "reject" if action == "reject" else "quarantine", actor, reason)
            c.execute("UPDATE contributions SET state=?, reason=?, decided_at=?, decided_by=? WHERE id=?",
                      (state, reason if action == "reject" else "", clock.iso(), actor["id"], cid))
            c.execute("UPDATE contributions SET state=?, decided_at=?, decided_by=? WHERE image_id=? AND merged=1 AND state='pending'",
                      (state, clock.iso(), actor["id"], iid))
            audit.log(f"gt.contribution_{action}", actor=actor, object_kind="contribution", object_id=cid, reason=reason,
                      batch_id=batch)
        for who in {r["contributor_id"], *[m["contributor_id"] for m in db.all(
                "SELECT contributor_id FROM contributions WHERE image_id=? AND merged=1", (iid,))]}:
            key = "n_accepted" if action == "accept" else "n_rejected"
            batch_of = db.scalar("SELECT batch_id FROM contributions WHERE image_id=? AND contributor_id=? ORDER BY id LIMIT 1",
                                 (iid, who), r["batch_id"])
            store.notify(who, "gt_decision", {"batch_id": batch_of, key: 1}, coalesce_key=f"gt_decision:{batch_of}")
        done.append(cid)
    return {"done": done, "skipped": skipped}


def add_labels(user: dict, contribution_id: int, label_text: str) -> dict:
    """V-03: optional YOLO labels for a pending contribution, parsed by the same parser as the zip import.
    Class ids index the classes of the challenge the validator suggested. Errors come back with line numbers."""
    r = db.one("SELECT * FROM contributions WHERE id=? AND contributor_id=?", (contribution_id, user["id"]))
    if r is None:
        raise ApiError("not_found", 404)
    if r["state"] != "pending" or r["merged"]:
        raise ApiError("not_pending", 409)
    sug = _suggested(r["suggested_challenge_id"])
    if sug is None:
        raise ApiError("labels_need_challenge", 400)
    if store._head(r["image_id"]) is not None:
        raise ApiError("labels_exist", 409)
    classes = db.loads(sug["classes"], [])
    row = store.get_image_row(r["image_id"])
    lp = yolo_io.parse_label_text(label_text, valid_ids=set(range(len(classes))), size=(row["w"], row["h"]))
    boxes_ = [{"k": classes[c]["key"], "x1": a, "y1": b, "x2": x, "y2": y} for c, a, b, x, y in lp.boxes]
    store.add_import_labels(r["image_id"], boxes_, actor=user, problems=lp.problems, advance=False,
                            warnings=[dict(w, source="contribution") for w in lp.warnings])
    db.run("UPDATE contributions SET label_errors=? WHERE id=?", (db.dumps(lp.problems), r["id"]))
    return {"boxes": len(boxes_), "label_errors": lp.problems, "warnings": lp.warnings}
