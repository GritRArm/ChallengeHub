"""Ground-truth store: images, labels, pools (D-01…D-48, I-07, I-11, I-12, I-18, V-08, V-09).

Image lifecycle (images.status):  inbox → labeling → review → accepted → (in a pool, see challenge_images)
                                   rejected | quarantine | retired → purged (only when unreferenced)
`revealed_at` is monotonic: once set it is never cleared. Pool membership is a separate table.

Labels are immutable versions: saved → reviewed → superseded | frozen. A version number is never reused.
Only a person's save (or an import) can be reviewed: a model pre-label (version 0) never counts (D-42).
Boxes are stored as normalized [0,1] coordinates with a *stable class key* (D-45); classes are mapped to
indices per challenge only when scoring (`eval_gt`, D-46).

Everything raises ApiError(code, status, …); callers (API, CLI) turn codes into texts.
"""
from __future__ import annotations

import hashlib
import logging
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from .. import audit, clock, db, images
from ..blobs import BlobStore
from ..webutil import ApiError
from . import boxes as bx

log = logging.getLogger("chub.gt")
SPLITS = ("sample", "live", "final")
USABLE_LABEL = ("reviewed", "frozen")
EDITABLE = ("inbox", "labeling", "review", "accepted")
LOCKED_STATES = ("ending", "final_running", "final_review", "finalized", "archived")
QUARANTINE_DAYS = 30                                   # V-11
SAMPLE_DEFAULT = 10                                    # plan §3 item 11
FINAL_WARN_BELOW = 150                                 # L-01
LIVE_WARN_FACTOR = 5                                   # L-01


def now() -> str:
    return clock.iso()


# ------------------------------------------------------------------------------------------------ helpers
def _chunks(seq: list, n: int = 500):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def _in(ids: list[int]) -> str:
    return ",".join("?" * len(ids))


def clean_name(name: str) -> str:
    """Display name of an upload: no path, no control characters, ≤ 200 chars."""
    name = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    return "".join(ch for ch in name if ch.isprintable())[:200]


def notify(user_id: int, kind: str, payload: dict, coalesce_key: str | None = None) -> None:
    """Plain notification row (rendered elsewhere). With a coalesce key, an unread row with the same key is
    updated instead of adding another (V-12)."""
    with db.tx() as c:
        if coalesce_key:
            r = c.execute("SELECT id, payload FROM notifications WHERE user_id=? AND coalesce_key=? AND read_at IS NULL",
                          (user_id, coalesce_key)).fetchone()
            if r:
                old = db.loads(r["payload"], {})
                for k, v in payload.items():
                    old[k] = (old.get(k, 0) + v) if isinstance(v, int) and not isinstance(v, bool) and k.startswith("n_") else v
                c.execute("UPDATE notifications SET payload=? WHERE id=?", (db.dumps(old), r["id"]))
                return
        c.execute("INSERT INTO notifications(user_id, kind, payload, coalesce_key, created_at) VALUES(?,?,?,?,?)",
                  (user_id, kind, db.dumps(payload), coalesce_key, now()))


def notify_teachers(kind: str, payload: dict, coalesce_key: str | None = None) -> None:
    for r in db.all("SELECT id FROM users WHERE role='teacher' AND status='active'"):
        notify(r["id"], kind, payload, coalesce_key)


# ------------------------------------------------------------------------------------------------ images
@dataclass
class Ingest:
    image_id: int
    created: bool
    duplicate_of: int | None = None
    warnings: list = field(default_factory=list)
    exif_orientation: int = 1
    near: list = field(default_factory=list)          # [(image_id, distance)] of cluster mates (D-14)
    w: int = 0
    h: int = 0
    revived: bool = False


def get_image_row(image_id: int, include_purged: bool = False) -> dict:
    r = db.one("SELECT * FROM images WHERE id=?", (image_id,))
    if r is None or (r["status"] == "purged" and not include_purged):
        raise ApiError("not_found", 404)
    return dict(r)


def ingest_image(blobs: BlobStore, data: bytes, *, source: str, actor_id: int | None = None,
                 contributor_id: int | None = None, consent: bool = False, orig_name: str = "",
                 tags: Iterable[str] = (), tmp_dir: str | Path | None = None) -> Ingest:
    """Normalize and store one upload. An exact duplicate (same upload bytes, or same normalized bytes) is not
    stored twice and reports `duplicate_of` (D-13). Raises ImageError with nothing stored (D-01…D-04)."""
    orig_sha = images.sha256(data)
    ex = db.one("SELECT id FROM images WHERE orig_sha=? AND status<>'purged' ORDER BY id LIMIT 1", (orig_sha,))
    if ex:
        return Ingest(ex["id"], False, duplicate_of=ex["id"])
    n = images.normalize(data, tmp_dir=tmp_dir)
    blobs.put_bytes(n.jpeg)
    blobs.put_bytes(n.thumb_s)
    blobs.put_bytes(n.thumb_m)
    thumb_s, thumb_m = hashlib.sha256(n.thumb_s).hexdigest(), hashlib.sha256(n.thumb_m).hexdigest()
    warns = [{"code": w} for w in n.warnings]
    if n.exif_orientation != 1:
        warns.append({"code": "exif_transposed", "orientation": n.exif_orientation})
    ph = images.to_signed(n.phash)
    with db.tx() as c:
        ex = c.execute("SELECT * FROM images WHERE sha=?", (n.sha,)).fetchone()
        revived = False
        if ex is not None and ex["status"] != "purged":
            return Ingest(ex["id"], False, duplicate_of=ex["id"])
        if ex is not None:                                       # purged earlier: bring the same row back
            iid, revived = ex["id"], True
            c.execute("UPDATE images SET status='inbox', phash=?, w=?, h=?, bytes=?, thumb_s=?, thumb_m=?,"
                      " exif_orientation=?, fmt=?, warnings=?, tags=?, retired_at=NULL, quarantined_at=NULL,"
                      " revealed_at=NULL WHERE id=?",
                      (ph, n.w, n.h, len(n.jpeg), thumb_s, thumb_m, n.exif_orientation, n.fmt, db.dumps(warns),
                       db.dumps(sorted(set(tags))), iid))
        else:
            iid = c.execute(
                "INSERT INTO images(sha, orig_sha, phash, w, h, bytes, source, contributor_id, consent, orig_name,"
                " status, warnings, tags, created_at, thumb_s, thumb_m, exif_orientation, fmt)"
                " VALUES(?,?,?,?,?,?,?,?,?,?, 'inbox', ?,?,?,?,?,?,?)",
                (n.sha, orig_sha, ph, n.w, n.h, len(n.jpeg), source, contributor_id, 1 if consent else 0,
                 clean_name(orig_name), db.dumps(warns), db.dumps(sorted(set(tags))), now(), thumb_s, thumb_m,
                 n.exif_orientation, n.fmt)).lastrowid
        near = _assign_cluster(c, iid, n.phash)
        if near:
            warns.append({"code": "near_duplicate", "of": [i for i, _ in near]})
            c.execute("UPDATE images SET warnings=? WHERE id=?", (db.dumps(warns), iid))
    return Ingest(iid, True, warnings=warns, exif_orientation=n.exif_orientation, near=near, w=n.w, h=n.h,
                  revived=revived)


def _assign_cluster(c, image_id: int, phash_u: int) -> list[tuple[int, int]]:
    """Near-duplicate clusters (D-14): everything within Hamming 8 is one cluster; clusters merge transitively."""
    near = []
    for r in c.execute("SELECT id, phash, cluster_id FROM images WHERE phash IS NOT NULL AND id<>? AND status<>'purged'",
                       (image_id,)):
        d = images.distance(r["phash"], phash_u)
        if d <= images.NEAR_DUP_DISTANCE:
            near.append((r["id"], d, r["cluster_id"] or r["id"]))
    if not near:
        c.execute("UPDATE images SET cluster_id=? WHERE id=?", (image_id, image_id))
        return []
    target = min(cid for _, _, cid in near)
    old = {cid for _, _, cid in near if cid != target}
    c.execute("UPDATE images SET cluster_id=? WHERE id=?", (target, image_id))
    for cid in old:
        c.execute("UPDATE images SET cluster_id=? WHERE cluster_id=?", (target, cid))
    c.execute("UPDATE images SET cluster_id=? WHERE cluster_id IS NULL AND id IN (%s)" % _in([i for i, _, _ in near]),
              (target, *[i for i, _, _ in near]))
    return sorted((i, d) for i, d, _ in near)


def cluster_mates(image_id: int) -> list[int]:
    r = db.one("SELECT cluster_id FROM images WHERE id=?", (image_id,))
    if not r or r["cluster_id"] is None:
        return []
    return [x["id"] for x in db.all("SELECT id FROM images WHERE cluster_id=? AND id<>? AND status<>'purged'",
                                    (r["cluster_id"], image_id))]


def _head(image_id: int) -> dict | None:
    r = db.one("SELECT * FROM labels WHERE image_id=? ORDER BY version DESC LIMIT 1", (image_id,))
    return _label(r) if r else None


def _reviewed(image_id: int) -> dict | None:
    r = db.one("SELECT * FROM labels WHERE image_id=? AND status IN ('reviewed','frozen') ORDER BY version DESC LIMIT 1",
               (image_id,))
    return _label(r) if r else None


def _label(r) -> dict:
    d = dict(r)
    d["boxes"] = db.loads(d["boxes"], [])
    d["warnings"] = db.loads(d.get("warnings"), [])
    return d


def public_image(row: dict, *, detail: bool = False) -> dict:
    """Teacher view of an image row (ids are internal; students never get these, D-47)."""
    iid = row["id"]
    head, rev = _head(iid), _reviewed(iid)
    out = {
        "id": iid, "status": row["status"], "source": row["source"], "w": row["w"], "h": row["h"], "bytes": row["bytes"],
        "orig_name": row["orig_name"], "tags": db.loads(row["tags"], []), "note": row["note"],
        "warnings": db.loads(row["warnings"], []), "sha": row["sha"], "thumb_s": row["thumb_s"], "thumb_m": row["thumb_m"],
        "cluster_id": row["cluster_id"], "revealed": row["revealed_at"] is not None, "created_at": row["created_at"],
        "exif_orientation": row["exif_orientation"], "contributor_id": row["contributor_id"],
        "head_version": head["version"] if head else None, "reviewed_version": rev["version"] if rev else None,
        "head_unreviewed": bool(head and head["status"] == "saved"),
        "n_boxes": len((rev or head or {}).get("boxes", [])),
        "has_labels": head is not None,
        "pools": [dict(r) for r in db.all(
            "SELECT challenge_id, split, uses, ever_used FROM challenge_images WHERE image_id=? AND removed_at IS NULL",
            (iid,))],
    }
    if detail:
        out["mates"] = cluster_mates(iid)
        out["consent"] = bool(row["consent"])
        if row["contributor_id"]:
            u = db.one("SELECT nickname FROM users WHERE id=?", (row["contributor_id"],))
            out["contributor"] = u["nickname"] if u else None
        out["contributions"] = [dict(r) for r in db.all(
            "SELECT id, contributor_id, state, merged, orig_name, note, created_at FROM contributions WHERE image_id=?", (iid,))]
    return out


def list_images(*, status: str | None = None, source: str | None = None, q: str = "", tag: str = "",
                challenge_id: int | None = None, split: str | None = None, contributor_id: int | None = None,
                needs_review: bool = False, limit: int = 50, offset: int = 0) -> tuple[list[dict], int]:
    where, args, join = ["i.status<>'purged'"], [], ""
    if status:
        where, args = ["i.status=?"], [status]
    if source:
        where.append("i.source=?")
        args.append(source)
    if q:
        where.append("(i.orig_name LIKE ? OR CAST(i.id AS TEXT)=?)")
        args += [f"%{q[:60]}%", q.strip()]
    if tag:
        where.append("i.tags LIKE ?")
        args.append('%"' + tag.replace('"', "")[:60] + '"%')
    if contributor_id:
        where.append("i.contributor_id=?")
        args.append(contributor_id)
    if challenge_id:
        join = " JOIN challenge_images ci ON ci.image_id=i.id AND ci.challenge_id=? AND ci.removed_at IS NULL"
        args.insert(0, challenge_id)
        if split:
            where.append("ci.split=?")
            args.append(split)
    if needs_review:
        where.append("i.warnings LIKE '%needs_review%'")
    sql = f"FROM images i{join} WHERE {' AND '.join(where)}"
    total = db.scalar(f"SELECT count(*) {sql}", tuple(args), 0)
    rows = db.all(f"SELECT i.* {sql} ORDER BY i.id DESC LIMIT ? OFFSET ?", tuple(args) + (limit, offset))
    return [public_image(dict(r)) for r in rows], total


def update_meta(image_id: int, *, tags: list | None = None, note: str | None = None) -> dict:
    row = get_image_row(image_id)
    if tags is not None:
        if not isinstance(tags, list) or len(tags) > 30 or not all(isinstance(t, str) and 0 < len(t) <= 40 for t in tags):
            raise ApiError("bad_tags", 400)
        db.run("UPDATE images SET tags=? WHERE id=?", (db.dumps(sorted(set(tags))), image_id))
    if note is not None:
        db.run("UPDATE images SET note=? WHERE id=?", (str(note)[:1000], image_id))
    return public_image(get_image_row(image_id), detail=True)


def add_image_warning(image_id: int, warning: dict) -> None:
    with db.tx() as c:
        r = c.execute("SELECT warnings FROM images WHERE id=?", (image_id,)).fetchone()
        ws = [w for w in db.loads(r["warnings"], []) if w.get("code") != warning["code"]]
        ws.append(warning)
        c.execute("UPDATE images SET warnings=? WHERE id=?", (db.dumps(ws), image_id))


def drop_image_warning(image_id: int, code: str) -> None:
    r = db.one("SELECT warnings FROM images WHERE id=?", (image_id,))
    ws = [w for w in db.loads(r["warnings"], []) if w.get("code") != code]
    db.run("UPDATE images SET warnings=? WHERE id=?", (db.dumps(ws), image_id))


# ------------------------------------------------------------------------------------------------ lifecycle
_TRANSITIONS = {
    "submit_review": ({"labeling"}, "review"),
    "send_back": ({"review"}, "labeling"),
    "start_labeling": ({"inbox"}, "labeling"),
    "reject": ({"inbox", "labeling", "review"}, "rejected"),
    "reconsider": ({"rejected"}, "inbox"),
    "quarantine": ({"inbox", "labeling", "review", "accepted", "rejected"}, "quarantine"),
    "release": ({"quarantine"}, "inbox"),
    "unreview": ({"accepted"}, "labeling"),                                   # I-06
    "retire": ({"inbox", "labeling", "review", "accepted", "rejected"}, "retired"),
    "restore": ({"retired"}, "inbox"),
}
_LEAVES_POOLS = {"reject", "quarantine", "retire", "unreview"}


def referenced(image_id: int) -> bool:
    """D-33: an image is kept while any eval (or a used pool row) refers to it."""
    if db.one("SELECT 1 FROM challenge_images WHERE image_id=? AND ever_used=1", (image_id,)):
        return True
    return db.one("SELECT 1 FROM evals, json_each(evals.images) j WHERE j.value=? LIMIT 1", (image_id,)) is not None


def final_locked(challenge_id: int) -> bool:
    """D-34: the final pool is locked once the challenge has ended (end time passed, or past the open states)."""
    c = db.one("SELECT state, end_at FROM challenges WHERE id=?", (challenge_id,))
    if c is None:
        return False
    if c["state"] in LOCKED_STATES:
        return True
    return bool(c["end_at"] and clock.to_ts(c["end_at"]) <= clock.ts())


def _locked_finals(image_id: int) -> list[int]:
    return [r["challenge_id"] for r in db.all(
        "SELECT challenge_id FROM challenge_images WHERE image_id=? AND split='final' AND removed_at IS NULL", (image_id,))
        if final_locked(r["challenge_id"])]


def _check_unfreeze(image_id: int, actor: dict | None, reason: str) -> None:
    """D-40: changing labels of an image in a locked final pool needs an audited "unfreeze"."""
    locked = _locked_finals(image_id)
    if not locked:
        return
    if not reason or not str(reason).strip():
        raise ApiError("final_locked", 409, challenges=locked)
    for cid in locked:
        audit.log("gt.unfreeze", actor=actor, object_kind="image", object_id=image_id, challenge_id=cid, reason=reason)


def set_status(image_id: int, action: str, actor: dict | None, reason: str = "") -> dict:
    """Move an image along its lifecycle with guards. Leaving the accepted state also leaves every pool."""
    if action not in _TRANSITIONS:
        raise ApiError("bad_action", 400)
    allowed, target = _TRANSITIONS[action]
    with db.tx() as c:
        row = get_image_row(image_id)
        if row["status"] not in allowed:
            raise ApiError("bad_transition", 409, current=row["status"], action=action)
        if action in _LEAVES_POOLS and _locked_finals(image_id):
            raise ApiError("final_locked", 409)
        if action == "reject" and not reason.strip():
            raise ApiError("reason_required", 400)
        if action == "restore":
            target = "accepted" if _reviewed(image_id) else "inbox"
        sets, args = "status=?", [target]
        if action == "quarantine":
            sets += ", quarantined_at=?"
            args.append(now())
        elif action == "release":
            sets += ", quarantined_at=NULL"
        elif action == "retire":
            sets += ", retired_at=?"
            args.append(now())
        elif action == "restore":
            sets += ", retired_at=NULL"
        c.execute(f"UPDATE images SET {sets} WHERE id=?", (*args, image_id))
        if action in _LEAVES_POOLS:
            c.execute("UPDATE challenge_images SET removed_at=? WHERE image_id=? AND removed_at IS NULL", (now(), image_id))
        audit.log(f"gt.image_{action}", actor=actor, object_kind="image", object_id=image_id,
                  before={"status": row["status"]}, after={"status": target}, reason=reason)
    return public_image(get_image_row(image_id), detail=True)


def delete_image(blobs: BlobStore, image_id: int, actor: dict | None, reason: str = "") -> str:
    """D-33: retired while referenced, purged when not. Returns 'retired' or 'purged'."""
    row = get_image_row(image_id)
    if row["status"] == "retired" and referenced(image_id):
        return "retired"
    if referenced(image_id):
        if row["status"] != "retired":
            set_status(image_id, "retire", actor, reason)
        return "retired"
    purge(blobs, image_id, actor, reason)
    return "purged"


def purge(blobs: BlobStore, image_id: int, actor: dict | None, reason: str = "") -> None:
    """Remove the bytes and labels; keep the row (provenance, unique sha). Refused while referenced (D-33)."""
    with db.tx() as c:
        row = get_image_row(image_id)
        if referenced(image_id):
            raise ApiError("still_referenced", 409)
        if _locked_finals(image_id):
            raise ApiError("final_locked", 409)
        c.execute("DELETE FROM challenge_images WHERE image_id=?", (image_id,))
        c.execute("DELETE FROM labels WHERE image_id=?", (image_id,))
        c.execute("UPDATE images SET status='purged', warnings='[]', tags='[]', note='' WHERE id=?", (image_id,))
        audit.log("gt.image_purge", actor=actor, object_kind="image", object_id=image_id,
                  before={"status": row["status"]}, reason=reason)
    for digest in (row["sha"], row["thumb_s"], row["thumb_m"]):
        if digest and not db.one("SELECT 1 FROM images WHERE status<>'purged' AND (sha=? OR thumb_s=? OR thumb_m=?)",
                                 (digest, digest, digest)):
            blobs.delete(digest)


def purge_expired(blobs: BlobStore) -> dict:
    """V-11 housekeeping: quarantined for 30 days → purged (unless an eval still refers to it)."""
    cutoff = clock.iso(clock.ts() - QUARANTINE_DAYS * 86400)
    done, kept = [], []
    for r in db.all("SELECT id FROM images WHERE status='quarantine' AND quarantined_at<=?", (cutoff,)):
        try:
            purge(blobs, r["id"], None, "quarantine expired")
            done.append(r["id"])
        except ApiError:
            kept.append(r["id"])
    return {"purged": done, "kept": kept}


# ------------------------------------------------------------------------------------------------ labels
def class_keys(challenge_id: int) -> list[str]:
    c = db.one("SELECT classes FROM challenges WHERE id=?", (challenge_id,))
    if c is None:
        raise ApiError("not_found", 404)
    return [k["key"] for k in db.loads(c["classes"], [])]


def get_labels(image_id: int) -> dict:
    get_image_row(image_id)
    versions = [_label(r) for r in db.all("SELECT * FROM labels WHERE image_id=? ORDER BY version", (image_id,))]
    return {"head": versions[-1] if versions else None,
            "reviewed": next((v for v in reversed(versions) if v["status"] in USABLE_LABEL), None),
            "versions": [{k: v[k] for k in ("version", "status", "author_kind", "author_id", "created_at", "note")} |
                         {"n_boxes": len(v["boxes"])} for v in versions]}


def _insert_version(c, image_id: int, version: int, base: int | None, boxes_: list[dict], warns: list, *,
                    author_id: int | None, author_kind: str, note: str = "") -> None:
    c.execute("INSERT INTO labels(image_id, version, base_version, boxes, status, author_id, author_kind, created_at,"
              " warnings, note) VALUES(?,?,?,?, 'saved', ?,?,?,?,?)",
              (image_id, version, base, db.dumps(boxes_), author_id, author_kind, now(), db.dumps(warns), note))
    c.execute("UPDATE labels SET status='superseded' WHERE image_id=? AND version<? AND status='saved'", (image_id, version))


def save_labels(image_id: int, raw_boxes, *, actor: dict | None, base_version: int | None,
                challenge_id: int | None = None, review: bool = False, note: str = "", unfreeze_reason: str = "",
                author_kind: str = "person", problems: list | None = None) -> dict:
    """Save a new label version. `base_version` must equal the current head (None when there is none), else 409
    with the head so the client can merge (D-36). Boxes are cleaned (D-43) and QA-checked (D-44)."""
    keys = set(class_keys(challenge_id)) if challenge_id else None
    with db.tx():
        row = get_image_row(image_id)
        if row["status"] not in EDITABLE:
            raise ApiError("image_not_editable", 409, current=row["status"])
        head = _head(image_id)
        if (head["version"] if head else None) != base_version:
            raise ApiError("stale_base", 409, head=head)
        _check_unfreeze(image_id, actor, unfreeze_reason)
        clean, warns = bx.clean_boxes(raw_boxes, (lambda k: k in keys) if keys is not None else None)
        warns = warns + bx.qa_warnings(clean, row["w"], row["h"]) + list(problems or [])
        version = head["version"] + 1 if head else (0 if author_kind == "model" else 1)
        with db.tx() as c:
            _insert_version(c, image_id, version, base_version, clean, warns,
                            author_id=(actor or {}).get("id"), author_kind=author_kind, note=note)
            if row["status"] == "inbox" and author_kind != "model":
                c.execute("UPDATE images SET status='labeling' WHERE id=?", (image_id,))
        if review:
            review_labels(image_id, version, actor=actor, unfreeze_reason=unfreeze_reason)
    return _label(db.one("SELECT * FROM labels WHERE image_id=? AND version=?", (image_id, version)))


def save_prelabel(image_id: int, raw_boxes, *, challenge_id: int | None = None) -> dict | None:
    """D-42: a model's pre-label is version 0, author_kind 'model'; it never counts as reviewed. Only written when
    the image has no labels yet (a failed job writes nothing, D-41)."""
    if _head(image_id) is not None:
        return None
    return save_labels(image_id, raw_boxes, actor=None, base_version=None, challenge_id=challenge_id,
                       author_kind="model")


def add_import_labels(image_id: int, boxes_: list[dict], *, actor: dict | None, problems: list | None = None,
                      warnings: list | None = None, advance: bool = True) -> int | None:
    """Labels that arrive with an upload (YOLO zip D-22/D-23, validator contribution V-03): version 1, author_kind
    'import', never reviewed automatically. Imported images go to `review` (or stay `labeling` with a
    needs_review warning when lines were dropped, D-23). Returns the version, or None if labels already exist."""
    with db.tx() as c:
        row = get_image_row(image_id)
        if _head(image_id) is not None:
            return None
        clean, warns = bx.clean_boxes(boxes_)
        warns = warns + bx.qa_warnings(clean, row["w"], row["h"]) + list(warnings or []) + list(problems or [])
        _insert_version(c, image_id, 1, None, clean, warns, author_id=(actor or {}).get("id"), author_kind="import")
        dropped = [p for p in (problems or []) if p.get("dropped")]
        if advance and row["status"] == "inbox":
            c.execute("UPDATE images SET status=? WHERE id=?", ("labeling" if dropped else "review", image_id))
        if dropped:
            add_image_warning(image_id, {"code": "needs_review", "lines": [{"line": p["line"], "code": p["code"]} for p in dropped][:50]})
    return 1


def review_labels(image_id: int, version: int, *, actor: dict | None, unfreeze_reason: str = "") -> dict:
    """A person confirms the head version. Blocked for model pre-labels (D-42) and for bad boxes (I-18)."""
    with db.tx() as c:
        row = get_image_row(image_id)
        head = _head(image_id)
        if head is None:
            raise ApiError("no_labels", 409)
        if head["author_kind"] == "model":
            raise ApiError("prelabel_not_reviewable", 409)                              # D-42
        if row["status"] not in ("labeling", "review", "accepted"):
            raise ApiError("image_not_editable", 409, current=row["status"])
        if head["version"] != version:
            raise ApiError("stale_base", 409, head=head)
        bad = bx.bad_indices(head["boxes"], row["w"], row["h"])
        if bad:
            raise ApiError("bad_boxes", 422, indices=bad)
        _check_unfreeze(image_id, actor, unfreeze_reason)
        if head["status"] == "saved":
            c.execute("UPDATE labels SET status='reviewed', reviewer_id=?, reviewed_at=? WHERE id=?",
                      ((actor or {}).get("id"), now(), head["id"]))
            c.execute("UPDATE labels SET status='superseded' WHERE image_id=? AND version<? AND status='reviewed'",
                      (image_id, version))
        c.execute("UPDATE images SET status='accepted' WHERE id=?", (image_id,))
        drop_image_warning(image_id, "needs_review")
        audit.log("gt.label_reviewed", actor=actor, object_kind="image", object_id=image_id,
                  after={"version": version})
    return _head(image_id)


def revert_labels(image_id: int, to_version: int, *, actor: dict | None, base_version: int | None,
                  unfreeze_reason: str = "") -> dict:
    """D-37: undo after saving = a NEW version that copies an older one. History is never rewritten."""
    old = db.one("SELECT * FROM labels WHERE image_id=? AND version=?", (image_id, to_version))
    if old is None:
        raise ApiError("not_found", 404)
    boxes_ = db.loads(old["boxes"], [])
    new = save_labels(image_id, boxes_, actor=actor, base_version=base_version, note=f"revert to v{to_version}",
                      unfreeze_reason=unfreeze_reason)
    audit.log("gt.label_revert", actor=actor, object_kind="image", object_id=image_id,
              after={"from": to_version, "new": new["version"]})
    return new


def transform_labels(image_id: int, op: str, *, actor: dict | None, base_version: int | None,
                     unfreeze_reason: str = "") -> dict:
    """The "flip" option of the import report (D-10): rotate/flip the head boxes into a new version."""
    row = get_image_row(image_id)
    head = _head(image_id)
    if head is None:
        raise ApiError("no_labels", 409)
    moved = bx.transform(head["boxes"], op, row["exif_orientation"])
    return save_labels(image_id, moved, actor=actor, base_version=base_version, note=f"transform {op}",
                       unfreeze_reason=unfreeze_reason)


def label_versions_for(challenge_id: int, image_ids: list[int]) -> dict[int, int]:
    """Latest *reviewed* version per image — what an eval freezes (D-39, I-13). Images without a reviewed version
    are left out. (challenge_id is part of the contract for future per-challenge rules; labels are global.)"""
    out: dict[int, int] = {}
    for part in _chunks(list(image_ids)):
        for r in db.all(f"SELECT image_id, MAX(version) v FROM labels WHERE image_id IN ({_in(part)})"
                        " AND status IN ('reviewed','frozen') GROUP BY image_id", tuple(part)):
            out[r["image_id"]] = r["v"]
    return out


def freeze_versions(label_versions: dict) -> None:
    """Mark the versions an eval froze (I-13); called in the eval-creation transaction."""
    with db.tx() as c:
        for iid, v in label_versions.items():
            c.execute("UPDATE labels SET status='frozen' WHERE image_id=? AND version=? AND status='reviewed'",
                      (int(iid), int(v)))


@dataclass
class EvalGt:
    w: int
    h: int
    boxes: list[tuple]                                # (x1, y1, x2, y2, class_index) in pixels of the stored image
    warnings: list[dict] = field(default_factory=list)

    def as_gt_image(self, ref: str):
        from ..scoring.types import GtBox, GtImage
        return GtImage(ref=ref, w=self.w, h=self.h, boxes=[GtBox(*b) for b in self.boxes])


def eval_gt(challenge_id: int, image_ids: list[int], label_versions: dict) -> dict[int, EvalGt]:
    """GT for scoring from frozen label versions: pixel xyxy + class index of this challenge (D-46).
    Boxes whose class is not in the challenge are ignored with a warning; invalid boxes are clipped or dropped
    here and logged (I-18). Pure read; calling it again gives the identical result (I-13)."""
    keys = {k: i for i, k in enumerate(class_keys(challenge_id))}
    lv = {int(k): int(v) for k, v in label_versions.items()}
    out = {}
    for iid in image_ids:
        img = db.one("SELECT w, h FROM images WHERE id=?", (iid,))
        lab = db.one("SELECT boxes FROM labels WHERE image_id=? AND version=?", (iid, lv.get(iid, -1)))
        if img is None or lab is None:
            raise ApiError("no_reviewed_label", 409, image_id=iid)
        w, h = img["w"], img["h"]
        raw = db.loads(lab["boxes"], [])
        warns, boxes_ = [], []
        bad = set(bx.bad_indices(raw, w, h))
        for i, b in enumerate(raw):
            if i in bad:                                            # try to repair by clipping, else drop
                try:
                    fixed, _ = bx.clean_boxes([b])
                except ApiError:
                    fixed = []
                if fixed and not bx.bad_indices(fixed, w, h):
                    b = fixed[0]
                    warns.append({"i": i, "code": "clipped_at_freeze"})
                else:
                    warns.append({"i": i, "code": "dropped_at_freeze"})
                    continue
            ci = keys.get(b["k"])
            if ci is None:
                warns.append({"i": i, "code": "unmapped_class", "key": b["k"]})
                continue
            boxes_.append((b["x1"] * w, b["y1"] * h, b["x2"] * w, b["y2"] * h, ci))
        if warns:
            log.warning("eval_gt: image %s version %s: %s", iid, lv.get(iid), warns)
        out[iid] = EvalGt(w, h, boxes_, warns)
    return out


def class_usage(challenge_id: int) -> dict[str, int]:
    """D-45: how many reviewed boxes use each class key in this challenge's pools; deleting a used class is blocked
    by the challenge module when the count is > 0."""
    use: dict[str, int] = {}
    for r in db.all("SELECT ci.image_id FROM challenge_images ci WHERE ci.challenge_id=?", (challenge_id,)):
        lab = _reviewed(r["image_id"])
        for b in (lab or {}).get("boxes", []):
            use[b["k"]] = use.get(b["k"], 0) + 1
    return use


# ------------------------------------------------------------------------------------------------ usage marks
def mark_used(challenge_id: int, image_ids: list[int]) -> None:
    """Call in the eval-creation transaction: the images are now burned for the final pool (I-07)."""
    with db.tx() as c:
        for i in image_ids:
            c.execute("UPDATE challenge_images SET ever_used=1 WHERE challenge_id=? AND image_id=?", (challenge_id, i))


def bump_uses(challenge_id: int, image_ids: list[int]) -> None:
    """I-16: only evals that end done/partial count."""
    with db.tx() as c:
        for i in image_ids:
            c.execute("UPDATE challenge_images SET uses=uses+1 WHERE challenge_id=? AND image_id=?", (challenge_id, i))


def reveal(image_ids: list[int]) -> None:
    """Monotonic: set once, never cleared (plan: revealed images can never enter a later final pool)."""
    with db.tx() as c:
        for part in _chunks(list(image_ids)):
            c.execute(f"UPDATE images SET revealed_at=? WHERE revealed_at IS NULL AND id IN ({_in(part)})", (now(), *part))


def publish_sample(challenge_id: int) -> None:
    """Scheduler calls this when the sample set becomes public (challenge opens): those images are revealed."""
    ids = [r["image_id"] for r in db.all("SELECT image_id FROM challenge_images WHERE challenge_id=? AND split='sample'"
                                         " AND removed_at IS NULL", (challenge_id,))]
    reveal(ids)


# ------------------------------------------------------------------------------------------------ pools
def participants(challenge_id: int) -> set[int]:
    """Users who compete in the challenge, directly or through a group (V-08)."""
    ids = {r[0] for r in db.all("SELECT user_id FROM entrants WHERE challenge_id=? AND kind='user' AND user_id IS NOT NULL",
                                (challenge_id,))}
    ids |= {r[0] for r in db.all("SELECT user_id FROM group_members WHERE challenge_id=? AND state IN ('active','invited')",
                                 (challenge_id,))}
    return ids


def contributors_of(image_id: int) -> set[int]:
    ids = {r[0] for r in db.all("SELECT contributor_id FROM images WHERE id=? AND contributor_id IS NOT NULL", (image_id,))}
    ids |= {r[0] for r in db.all("SELECT contributor_id FROM contributions WHERE image_id=? AND state IN ('pending','accepted')",
                                 (image_id,))}
    return ids


def conflicted(challenge_id: int, image_ids: list[int]) -> set[int]:
    """V-08: images whose contributor competes in this challenge are excluded from it, whatever the split."""
    comp = participants(challenge_id)
    if not comp:
        return set()
    return {i for i in image_ids if contributors_of(i) & comp}


def _pool_row(challenge_id: int, image_id: int):
    return db.one("SELECT * FROM challenge_images WHERE challenge_id=? AND image_id=?", (challenge_id, image_id))


def assign_pool(challenge_id: int, image_ids: list[int], split: str, actor: dict | None, *, with_cluster: bool = False,
                override_reason: str = "", ack_near_dup: bool = False) -> dict:
    """Put accepted images into a pool. All-or-nothing: if any guard fails, nothing changes and the 409 lists
    every failure. Guards: accepted+reviewed, V-08 conflict, final rules (I-07, D-34, V-09), clusters (D-14, I-12)."""
    if split not in SPLITS:
        raise ApiError("bad_split", 400)
    if not isinstance(image_ids, list) or not image_ids or not all(isinstance(i, int) for i in image_ids):
        raise ApiError("bad_request", 400)
    ch = db.one("SELECT * FROM challenges WHERE id=?", (challenge_id,))
    if ch is None:
        raise ApiError("not_found", 404)
    ids = list(dict.fromkeys(image_ids))
    with db.tx() as c:
        if with_cluster:
            for i in list(ids):
                ids += [m for m in cluster_mates(i) if m not in ids and
                        (db.one("SELECT 1 FROM images WHERE id=? AND status='accepted'", (m,)))]
        locked = final_locked(challenge_id)
        if split == "final" and locked:
            raise ApiError("final_locked", 409)
        conf = conflicted(challenge_id, ids)
        failures, todo = [], []
        for i in ids:
            row = db.one("SELECT * FROM images WHERE id=?", (i,))
            if row is None or row["status"] != "accepted" or _reviewed(i) is None:
                failures.append({"image_id": i, "code": "not_accepted"})
                continue
            if i in conf:
                failures.append({"image_id": i, "code": "contributor_conflict"})
                continue
            cur = _pool_row(challenge_id, i)
            active = cur is not None and cur["removed_at"] is None
            if active and cur["split"] == split:
                continue
            if active and cur["split"] == "final" and locked:
                failures.append({"image_id": i, "code": "final_locked"})
                continue
            if split == "final":
                used = db.one("SELECT 1 FROM challenge_images WHERE image_id=? AND ever_used=1", (i,)) is not None
                demoted = db.one("SELECT 1 FROM challenge_images WHERE image_id=? AND demoted=1", (i,)) is not None
                if used or demoted or row["revealed_at"] is not None:
                    failures.append({"image_id": i, "code": "used_or_revealed"})       # I-07
                    continue
                if row["source"] == "validator" and not override_reason.strip():
                    failures.append({"image_id": i, "code": "validator_final"})        # V-09
                    continue
            mates = [r for r in db.all(
                "SELECT ci.image_id, ci.split FROM challenge_images ci JOIN images m ON m.id=ci.image_id"
                " WHERE ci.challenge_id=? AND ci.removed_at IS NULL AND ci.split<>? AND m.cluster_id=? AND ci.image_id<>?",
                (challenge_id, split, row["cluster_id"], i))] if row["cluster_id"] is not None else []
            mates = [m for m in mates if m["image_id"] not in ids]
            if mates and not ack_near_dup:
                failures.append({"image_id": i, "code": "cluster_other_split",
                                 "mates": [{"image_id": m["image_id"], "split": m["split"]} for m in mates]})   # D-14, I-12
                continue
            todo.append((i, cur, active, row, bool(mates)))
        if failures:
            raise ApiError("pool_guard", 409, failures=failures)
        batch = audit.new_batch()
        for i, cur, active, row, acked in todo:
            demote = active and cur["split"] == "final"
            if cur is None:
                c.execute("INSERT INTO challenge_images(challenge_id, image_id, split, added_at, added_by, override_reason)"
                          " VALUES(?,?,?,?,?,?)", (challenge_id, i, split, now(), (actor or {}).get("id"), override_reason))
            else:
                c.execute("UPDATE challenge_images SET split=?, removed_at=NULL, demoted=demoted OR ?, override_reason=?,"
                          " added_by=? WHERE challenge_id=? AND image_id=?",
                          (split, 1 if demote else 0, override_reason if split == "final" else cur["override_reason"],
                           (actor or {}).get("id"), challenge_id, i))
            if split == "sample" and ch["state"] != "draft":
                reveal([i])
            if split == "final" and row["source"] == "validator":
                audit.log("gt.final_override", actor=actor, object_kind="image", object_id=i, challenge_id=challenge_id,
                          reason=override_reason, batch_id=batch)
            if acked:
                add_image_warning(i, {"code": "cluster_split_ack", "challenge_id": challenge_id})
        audit.log("gt.pool_assign", actor=actor, object_kind="challenge", object_id=challenge_id, challenge_id=challenge_id,
                  after={"split": split, "images": [t[0] for t in todo]}, batch_id=batch, reason=override_reason)
    return {"assigned": [t[0] for t in todo], "unchanged": [i for i in ids if i not in [t[0] for t in todo]]}


def remove_from_pool(challenge_id: int, image_ids: list[int], actor: dict | None) -> dict:
    """Soft remove (I-03: past evals keep the image). Final-pool changes are locked after the end (D-34)."""
    with db.tx() as c:
        locked = final_locked(challenge_id)
        done = []
        for i in dict.fromkeys(image_ids):
            r = _pool_row(challenge_id, i)
            if r is None or r["removed_at"] is not None:
                continue
            if r["split"] == "final" and locked:
                raise ApiError("final_locked", 409, image_id=i)
            c.execute("UPDATE challenge_images SET removed_at=? WHERE challenge_id=? AND image_id=?", (now(), challenge_id, i))
            done.append(i)
        audit.log("gt.pool_remove", actor=actor, object_kind="challenge", object_id=challenge_id, challenge_id=challenge_id,
                  after={"images": done})
    return {"removed": done}


def usable_pool(challenge_id: int, split: str) -> list[dict]:
    """Images an eval may use: in the pool, accepted, with a reviewed label, and not excluded by V-08.
    Each item: {id, cluster_id, uses, positive}. `positive` = at least one box of a class of this challenge."""
    keys = set(class_keys(challenge_id))
    rows = db.all(
        "SELECT ci.image_id id, i.cluster_id, ci.uses,"
        " (SELECT boxes FROM labels l WHERE l.image_id=i.id AND l.status IN ('reviewed','frozen')"
        "  ORDER BY version DESC LIMIT 1) AS boxes"
        " FROM challenge_images ci JOIN images i ON i.id=ci.image_id"
        " WHERE ci.challenge_id=? AND ci.split=? AND ci.removed_at IS NULL AND i.status='accepted' ORDER BY ci.image_id",
        (challenge_id, split))
    conf = conflicted(challenge_id, [r["id"] for r in rows])
    out = []
    for r in rows:
        if r["boxes"] is None or r["id"] in conf:
            continue
        pos = any(b["k"] in keys for b in db.loads(r["boxes"], []))
        out.append({"id": r["id"], "cluster_id": r["cluster_id"] or r["id"], "uses": r["uses"], "positive": pos})
    return out


def pool_size_check(usable: int, n: int) -> dict:
    """I-01 / D-35: use all if usable ≥ max(10, N/2) and show "n/N"; otherwise the slot is skipped (pool small)."""
    if usable >= n:
        return {"ok": True, "use": n, "of": n, "reason": None}
    if usable >= max(10, n / 2):
        return {"ok": True, "use": usable, "of": n, "reason": None, "reduced": True}
    return {"ok": False, "use": 0, "of": n, "reason": "pool_small"}


def pick_for_eval(challenge_id: int, split: str, n: int, seed: str | bytes) -> list[int]:
    """Choose images for one eval: least-used first (I-02), at most one image per near-duplicate cluster (I-11),
    the pool's positive/negative ratio kept with at least one positive (I-08), then one seeded order (I-15).
    Deterministic for a given seed and pool."""
    seed_b = seed if isinstance(seed, bytes) else str(seed).encode()

    def h(i: int) -> str:
        return hashlib.sha256(seed_b + b":" + str(i).encode()).hexdigest()
    by_cluster: dict[int, list[dict]] = {}
    for it in usable_pool(challenge_id, split):
        by_cluster.setdefault(it["cluster_id"], []).append(it)
    reps = []
    for members in by_cluster.values():
        members.sort(key=lambda it: (it["uses"], h(it["id"])))
        # prefer a positive member of the cluster when the least-used ones tie on uses
        reps.append(members[0])
    k = min(n, len(reps))
    pos = sorted([r for r in reps if r["positive"]], key=lambda r: (r["uses"], h(r["id"])))
    neg = sorted([r for r in reps if not r["positive"]], key=lambda r: (r["uses"], h(r["id"])))
    if not reps:
        return []
    want_neg = round(k * len(neg) / len(reps)) if pos else k
    if pos:
        want_neg = min(want_neg, k - 1, len(neg))
    chosen = pos[:k - want_neg] + neg[:want_neg]
    if len(chosen) < k:                                           # top up if one side ran short
        rest = [r for r in pos + neg if r not in chosen]
        chosen += rest[:k - len(chosen)]
    chosen.sort(key=lambda r: h(r["id"]))
    return [r["id"] for r in chosen]


def pool_summary(challenge_id: int, n: int | None = None) -> dict:
    ch = db.one("SELECT classes, settings FROM challenges WHERE id=?", (challenge_id,))
    if ch is None:
        raise ApiError("not_found", 404)
    keys = [k["key"] for k in db.loads(ch["classes"], [])]
    out = {"splits": {}, "per_class": {k: {s: 0 for s in SPLITS} for k in keys}, "final_locked": final_locked(challenge_id)}
    conf_all: set[int] = set()
    for s in SPLITS:
        rows = db.all("SELECT ci.image_id id, ci.uses, ci.ever_used, i.cluster_id, i.revealed_at, i.status FROM challenge_images ci"
                      " JOIN images i ON i.id=ci.image_id WHERE ci.challenge_id=? AND ci.split=? AND ci.removed_at IS NULL",
                      (challenge_id, s))
        usable = usable_pool(challenge_id, s)
        conf = conflicted(challenge_id, [r["id"] for r in rows])
        conf_all |= conf
        for u in usable:
            lab = _reviewed(u["id"])
            for b in (lab or {}).get("boxes", []):
                if b["k"] in out["per_class"]:
                    out["per_class"][b["k"]][s] += 1
        out["splits"][s] = {
            "total": len(rows), "usable": len(usable), "positives": sum(1 for u in usable if u["positive"]),
            "negatives": sum(1 for u in usable if not u["positive"]),
            "clusters": len({r["cluster_id"] for r in rows}), "revealed": sum(1 for r in rows if r["revealed_at"]),
            "used": sum(1 for r in rows if r["ever_used"]), "not_usable": len(rows) - len(usable),
            "conflicts": sum(1 for r in rows if r["id"] in conf),
        }
    out["warnings"] = pool_warnings(challenge_id, n)
    return out


def pool_warnings(challenge_id: int, n: int | None = None, *, sample_size: int | None = None) -> list[dict]:
    """Pool size and quality warnings the scheduler and the control panel can show (D-35, L-01, I-01, I-10, I-12, F-20).
    severity 'error' blocks opening (L-01); 'warn' is advice. `n` = images per eval (defaults to the challenge
    setting `images_per_eval` when present)."""
    ch = db.one("SELECT classes, settings FROM challenges WHERE id=?", (challenge_id,))
    if ch is None:
        raise ApiError("not_found", 404)
    if n is None:
        n = db.loads(ch["settings"], {}).get("images_per_eval")
    sample_size = sample_size or db.loads(ch["settings"], {}).get("sample_size") or SAMPLE_DEFAULT
    w: list[dict] = []
    live, final, sample = (len(usable_pool(challenge_id, s)) for s in ("live", "final", "sample"))
    if n:
        if live < n:
            w.append({"code": "live_below_n", "severity": "error", "have": live, "need": n})
        elif live < LIVE_WARN_FACTOR * n:
            w.append({"code": "live_small", "severity": "warn", "have": live, "need": LIVE_WARN_FACTOR * n})
        if live and not pool_size_check(live, n)["ok"]:
            w.append({"code": "pool_small", "severity": "error", "have": live, "need": max(10, n / 2)})
    if final < 1:
        w.append({"code": "final_empty", "severity": "error", "have": final, "need": 1})
    elif final < FINAL_WARN_BELOW:
        w.append({"code": "final_small", "severity": "warn", "have": final, "need": FINAL_WARN_BELOW})
    if sample < sample_size:
        w.append({"code": "sample_small", "severity": "warn", "have": sample, "need": sample_size})
    keys = [k["key"] for k in db.loads(ch["classes"], [])]
    for s in ("live", "final"):
        have: set[str] = set()
        for u in usable_pool(challenge_id, s):
            have |= {b["k"] for b in (_reviewed(u["id"]) or {}).get("boxes", [])}
        missing = [k for k in keys if k not in have]
        if missing and (live if s == "live" else final):
            w.append({"code": f"class_missing_{s}", "severity": "warn", "classes": missing})        # I-10, F-20
    rows = db.all("SELECT ci.image_id id, ci.split, i.cluster_id, i.phash FROM challenge_images ci JOIN images i ON i.id=ci.image_id"
                  " WHERE ci.challenge_id=? AND ci.removed_at IS NULL", (challenge_id,))
    by_cluster: dict[int, set[str]] = {}
    for r in rows:
        by_cluster.setdefault(r["cluster_id"] or r["id"], set()).add(r["split"])
    split_clusters = [cid for cid, ss in by_cluster.items() if len(ss) > 1]
    if split_clusters:
        w.append({"code": "cluster_split", "severity": "warn", "clusters": split_clusters})
    pairs = []
    lv = [r for r in rows if r["split"] == "live" and r["phash"] is not None]
    fn = [r for r in rows if r["split"] == "final" and r["phash"] is not None]
    for a in lv:
        for b in fn:
            if images.distance(a["phash"], b["phash"]) <= images.NEAR_DUP_DISTANCE:
                pairs.append([a["id"], b["id"]])
    if pairs:
        w.append({"code": "near_dup_live_final", "severity": "warn", "pairs": pairs[:50]})           # I-12
    conf = conflicted(challenge_id, [r["id"] for r in rows])
    if conf:
        w.append({"code": "contributor_conflict", "severity": "warn", "images": sorted(conf)[:50]})   # V-08
    unusable = [r["id"] for r in rows if r["id"] not in {u["id"] for s in SPLITS for u in usable_pool(challenge_id, s)}
                and r["id"] not in conf]
    if unusable:
        w.append({"code": "pool_unusable", "severity": "warn", "images": unusable[:50]})
    return w


# ------------------------------------------------------------------------------------------------ housekeeping
def storage_stats(cfg, blobs: BlobStore) -> dict:
    """D-48: disk and blob usage; warns at 80% disk."""
    du = shutil.disk_usage(cfg.data_dir)
    blob_bytes = n = 0
    for d in blobs.iter_digests():
        try:
            blob_bytes += blobs.path(d).stat().st_size
            n += 1
        except OSError:
            pass
    pct = du.used / du.total * 100 if du.total else 0
    return {"disk_total": du.total, "disk_used": du.used, "disk_free": du.free, "disk_pct": round(pct, 1),
            "blob_bytes": blob_bytes, "blob_count": n, "warning": pct >= 80,
            "images": db.scalar("SELECT count(*) FROM images WHERE status<>'purged'", (), 0),
            "image_bytes": db.scalar("SELECT coalesce(sum(bytes),0) FROM images WHERE status<>'purged'", (), 0)}


def clean_tmp(tmp_dir: str | Path, older_than_s: float = 3600, keep: Iterable[str] = ()) -> int:
    """D-31: remove abandoned upload files (names starting with 'up-') older than an hour."""
    n, cutoff = 0, clock.ts() - older_than_s
    p = Path(tmp_dir)
    if not p.is_dir():
        return 0
    for f in p.iterdir():
        if f.is_file() and f.name.startswith("up-") and f.name not in set(keep):
            try:
                if f.stat().st_mtime < cutoff:
                    os.unlink(f)
                    n += 1
            except OSError:
                pass
    return n
