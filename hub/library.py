"""The image library: folders, listing and bulk actions on top of the ground-truth store (D-49 ... D-58).

Why this module exists: the teacher wants one place for every photo. Images keep their one global row in `images`;
this module only adds *views* (virtual folders), the teacher's own folders (membership rows) and bulk helpers that
call the existing store functions, so every guard of the GT rules (pools, final lock, D-33 delete) stays in one place.

Folder ids used by the API:
  all | unsorted | validator | f:<folder id> | c:<challenge slug> | p:<challenge slug>:<sample|live|final>
"""
from __future__ import annotations

import re

from . import audit, db
from .gt import store
from .webutil import ApiError

MAX_FOLDERS = 200                                                         # D-50
MAX_NAME = 60
MAX_BULK = 5000                                                           # ids per request
HIDDEN = ("purged", "retired", "rejected", "quarantine")                  # D-49
LABEL_STATES = ("not_labeled", "needs_review", "reviewed")                # D-54
ID_CAP = 20000                                                            # ids returned for the labeling sequence

# The newest label version of every image and what it means for the library (D-54).
_FROM = ("FROM images i"
         " LEFT JOIN (SELECT image_id, MAX(version) v FROM labels GROUP BY image_id) h ON h.image_id=i.id"
         " LEFT JOIN labels l ON l.image_id=h.image_id AND l.version=h.v")
LSTATE = ("(CASE WHEN l.id IS NULL OR l.author_kind='model' THEN 'not_labeled'"
          " WHEN l.status IN ('reviewed','frozen') THEN 'reviewed' ELSE 'needs_review' END)")
_PENDING = "EXISTS (SELECT 1 FROM contributions c WHERE c.image_id=i.id AND c.state='pending' AND c.merged=0)"
_IN_POOL = "EXISTS (SELECT 1 FROM challenge_images ci WHERE ci.image_id=i.id AND ci.removed_at IS NULL)"


# ------------------------------------------------------------------------------------------------ folders
def clean_folder_name(name) -> str:
    """D-50: trimmed, printable, 1..60 characters."""
    if not isinstance(name, str):
        raise ApiError("bad_name", 400)
    name = re.sub(r"\s+", " ", "".join(ch for ch in name if ch.isprintable())).strip()
    if not name or len(name) > MAX_NAME:
        raise ApiError("bad_name", 400)
    return name


def _folder(folder_id: int) -> dict:
    r = db.one("SELECT * FROM library_folders WHERE id=?", (folder_id,))
    if r is None:
        raise ApiError("not_found", 404)
    return dict(r)


def create_folder(name, actor: dict) -> dict:
    name = clean_folder_name(name)
    if db.scalar("SELECT count(*) FROM library_folders", (), 0) >= MAX_FOLDERS:
        raise ApiError("too_many_folders", 409, limit=MAX_FOLDERS)
    if db.one("SELECT 1 FROM library_folders WHERE name_key=?", (name.lower(),)):
        raise ApiError("folder_exists", 409)
    with db.tx():
        fid = db.insert("INSERT INTO library_folders(name, name_key, created_by, created_at) VALUES(?,?,?,?)",
                        (name, name.lower(), actor["id"], store.now()))
        audit.log("library.folder_create", actor=actor, object_kind="folder", object_id=fid, after={"name": name})
    return {"id": f"f:{fid}", "folder_id": fid, "name": name, "kind": "folder", "count": 0}


def rename_folder(folder_id: int, name, actor: dict) -> dict:
    old = _folder(folder_id)
    name = clean_folder_name(name)
    other = db.one("SELECT id FROM library_folders WHERE name_key=?", (name.lower(),))
    if other and other["id"] != folder_id:
        raise ApiError("folder_exists", 409)
    with db.tx():
        db.run("UPDATE library_folders SET name=?, name_key=? WHERE id=?", (name, name.lower(), folder_id))
        audit.log("library.folder_rename", actor=actor, object_kind="folder", object_id=folder_id,
                  before={"name": old["name"]}, after={"name": name})
    return {"id": f"f:{folder_id}", "folder_id": folder_id, "name": name, "kind": "folder"}


def delete_folder(folder_id: int, actor: dict) -> dict:
    """D-52: only the membership goes; the images stay."""
    old = _folder(folder_id)
    with db.tx():
        n = db.scalar("SELECT count(*) FROM library_folder_images WHERE folder_id=?", (folder_id,), 0)
        db.run("DELETE FROM library_folder_images WHERE folder_id=?", (folder_id,))
        db.run("DELETE FROM library_folders WHERE id=?", (folder_id,))
        audit.log("library.folder_delete", actor=actor, object_kind="folder", object_id=folder_id,
                  before={"name": old["name"], "images": n})
    return {"deleted": folder_id, "images_kept": n}


def _usable_ids(image_ids) -> tuple[list[int], list[dict]]:
    """Split a request list into ids that exist and are visible, and skipped ones with a code (D-53)."""
    if not isinstance(image_ids, list) or not image_ids or len(image_ids) > MAX_BULK \
            or not all(isinstance(i, int) and not isinstance(i, bool) for i in image_ids):
        raise ApiError("bad_request", 400)
    ids, skipped = [], []
    for i in dict.fromkeys(image_ids):
        r = db.one("SELECT status FROM images WHERE id=?", (i,))
        if r is None or r["status"] == "purged":
            skipped.append({"image_id": i, "code": "not_found"})
        elif r["status"] in HIDDEN:
            skipped.append({"image_id": i, "code": "not_in_library"})
        else:
            ids.append(i)
    return ids, skipped


def add_to_folder(folder_id: int, image_ids, actor: dict) -> dict:
    _folder(folder_id)
    ids, skipped = _usable_ids(image_ids)
    added = 0
    with db.tx() as c:
        for i in ids:
            added += c.execute("INSERT OR IGNORE INTO library_folder_images(folder_id, image_id, added_at, added_by)"
                               " VALUES(?,?,?,?)", (folder_id, i, store.now(), actor["id"])).rowcount
        audit.log("library.folder_add", actor=actor, object_kind="folder", object_id=folder_id, after={"images": ids})
    return {"added": added, "already": len(ids) - added, "skipped": skipped}


def remove_from_folder(folder_id: int, image_ids, actor: dict) -> dict:
    _folder(folder_id)
    if not isinstance(image_ids, list) or not all(isinstance(i, int) for i in image_ids) or len(image_ids) > MAX_BULK:
        raise ApiError("bad_request", 400)
    removed = 0
    with db.tx() as c:
        for i in dict.fromkeys(image_ids):
            removed += c.execute("DELETE FROM library_folder_images WHERE folder_id=? AND image_id=?", (folder_id, i)).rowcount
        audit.log("library.folder_remove", actor=actor, object_kind="folder", object_id=folder_id, after={"images": image_ids})
    return {"removed": removed}


def move_to_folder(to_id: int, image_ids, actor: dict, from_id: int | None = None) -> dict:
    """D-53: add to the target, then drop from the source folder (when the move started in a folder)."""
    res = add_to_folder(to_id, image_ids, actor)
    if from_id is not None and from_id != to_id:
        res["removed"] = remove_from_folder(from_id, image_ids, actor)["removed"]
    return res


# ------------------------------------------------------------------------------------------------ virtual folders
def _challenge(slug: str) -> dict:
    r = db.one("SELECT id, slug, title, state FROM challenges WHERE slug=?", (slug,))
    if r is None:
        raise ApiError("not_found", 404)
    return dict(r)


def parse_folder(folder: str) -> dict:
    """'f:3' -> {kind:'folder', folder_id:3}; unknown or malformed -> 404/400 (D-51)."""
    folder = folder or "all"
    if folder in ("all", "unsorted", "validator"):
        return {"kind": folder}
    if folder.startswith("f:") and folder[2:].isdigit():
        _folder(int(folder[2:]))
        return {"kind": "folder", "folder_id": int(folder[2:])}
    if folder.startswith("c:") and len(folder) > 2:
        return {"kind": "challenge", "challenge": _challenge(folder[2:])}
    if folder.startswith("p:"):
        parts = folder.split(":")
        if len(parts) != 3 or parts[2] not in store.SPLITS:
            raise ApiError("bad_folder", 400)
        return {"kind": "pool", "challenge": _challenge(parts[1]), "split": parts[2]}
    raise ApiError("bad_folder", 400)


def _where(f: dict) -> tuple[str, list]:
    """The predicate of one folder on alias i (images). Validator photos are the only place pending photos show."""
    k = f["kind"]
    if k == "validator":
        return _PENDING, []
    base, args = f"i.status NOT IN ({','.join('?' * len(HIDDEN))}) AND NOT {_PENDING}", list(HIDDEN)
    if k == "unsorted":
        base += (" AND NOT EXISTS (SELECT 1 FROM library_folder_images f WHERE f.image_id=i.id)"
                 f" AND NOT {_IN_POOL}")
    elif k == "folder":
        base += " AND EXISTS (SELECT 1 FROM library_folder_images f WHERE f.image_id=i.id AND f.folder_id=?)"
        args.append(f["folder_id"])
    elif k == "challenge":
        base += (" AND EXISTS (SELECT 1 FROM challenge_images ci WHERE ci.image_id=i.id AND ci.challenge_id=?"
                 " AND ci.removed_at IS NULL)")
        args.append(f["challenge"]["id"])
    elif k == "pool":
        base += (" AND EXISTS (SELECT 1 FROM challenge_images ci WHERE ci.image_id=i.id AND ci.challenge_id=?"
                 " AND ci.removed_at IS NULL AND ci.split=?)")
        args += [f["challenge"]["id"], f["split"]]
    return base, args


def _count(f: dict) -> int:
    where, args = _where(f)
    return db.scalar(f"SELECT count(*) FROM images i WHERE {where}", tuple(args), 0)


def folders() -> list[dict]:
    """The folder tree for the left column: fixed folders, each challenge with its three pools, then the teacher's own."""
    out = [
        {"id": "all", "name": "All images", "kind": "all", "count": _count({"kind": "all"})},
        {"id": "unsorted", "name": "Unsorted", "kind": "unsorted", "count": _count({"kind": "unsorted"})},
    ]
    pend = _count({"kind": "validator"})
    out.append({"id": "validator", "name": "Validator photos", "kind": "validator", "count": pend, "new": pend})
    for ch in db.all("SELECT id, slug, title, state FROM challenges ORDER BY id"):
        c = {"id": f"c:{ch['slug']}", "name": ch["title"], "kind": "challenge", "slug": ch["slug"],
             "challenge_id": ch["id"], "state": ch["state"],
             "count": _count({"kind": "challenge", "challenge": dict(ch)})}
        out.append(c)
        locked = store.final_locked(ch["id"])
        for sp in store.SPLITS:
            out.append({"id": f"p:{ch['slug']}:{sp}", "name": sp, "kind": "pool", "slug": ch["slug"], "split": sp,
                        "challenge_id": ch["id"], "parent": c["id"], "locked": sp == "final" and locked,
                        "hidden": sp == "final",
                        "count": _count({"kind": "pool", "challenge": dict(ch), "split": sp})})
    for fo in db.all("SELECT f.id, f.name, (SELECT count(*) FROM library_folder_images m JOIN images i ON i.id=m.image_id"
                     f" WHERE m.folder_id=f.id AND i.status NOT IN ({','.join('?' * len(HIDDEN))})) n"
                     " FROM library_folders f ORDER BY f.name_key", HIDDEN):
        out.append({"id": f"f:{fo['id']}", "folder_id": fo["id"], "name": fo["name"], "kind": "folder", "count": fo["n"]})
    return out


# ------------------------------------------------------------------------------------------------ listing
def _filters(f: dict, status: str | None, q: str) -> tuple[str, list]:
    where, args = _where(f)
    if status:
        if status not in LABEL_STATES:
            raise ApiError("bad_status", 400)
        where += f" AND {LSTATE}=?"
        args.append(status)
    q = (q or "").strip()[:60]
    if q:
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        where += " AND (i.orig_name LIKE ? ESCAPE '\\' OR i.tags LIKE ? ESCAPE '\\' OR CAST(i.id AS TEXT)=?)"
        args += [like, like, q]
    return where, args


def counts(f: dict, q: str = "") -> dict:
    """Images per label status in a folder (ignores the status filter, honours the search)."""
    where, args = _filters(f, None, q)
    out = {s: 0 for s in LABEL_STATES}
    for r in db.all(f"SELECT {LSTATE} s, count(*) n {_FROM} WHERE {where} GROUP BY s", tuple(args)):
        out[r["s"]] = r["n"]
    out["all"] = sum(out[s] for s in LABEL_STATES)
    return out


def list_ids(folder: str, status: str | None = None, q: str = "") -> dict:
    """Every id of a filtered folder in display order: the sequence of the labeling window."""
    f = parse_folder(folder)
    where, args = _filters(f, status, q)
    rows = db.all(f"SELECT i.id {_FROM} WHERE {where} ORDER BY i.id DESC LIMIT ?", tuple(args) + (ID_CAP,))
    return {"ids": [r["id"] for r in rows], "total": len(rows)}


def list_images(folder: str, *, status: str | None = None, q: str = "", offset: int = 0, limit: int = 60,
                actor: dict | None = None, ip: str = "") -> dict:
    f = parse_folder(folder)
    if f["kind"] == "pool" and f["split"] == "final" and offset == 0:      # A-07: final pool views are logged
        audit.log("gt.final_view", actor=actor, ip=ip, challenge_id=f["challenge"]["id"], object_kind="challenge",
                  object_id=f["challenge"]["id"])
    where, args = _filters(f, status, q)
    cnt = counts(f, q)
    total = cnt[status] if status else cnt["all"]
    rows = db.all(f"SELECT i.*, {LSTATE} lstate, l.version head_version, l.author_kind head_kind,"
                  f" json_array_length(COALESCE(l.boxes,'[]')) n_boxes {_FROM} WHERE {where}"
                  " ORDER BY i.id DESC LIMIT ? OFFSET ?", tuple(args) + (limit, offset))
    ids = [r["id"] for r in rows]
    pools: dict[int, list] = {}
    folders_of: dict[int, list] = {}
    contribs: dict[int, dict] = {}
    if ids:
        marks = ",".join("?" * len(ids))
        for r in db.all(f"SELECT ci.image_id, c.slug, ci.split FROM challenge_images ci JOIN challenges c ON c.id=ci.challenge_id"
                        f" WHERE ci.removed_at IS NULL AND ci.image_id IN ({marks})", tuple(ids)):
            pools.setdefault(r["image_id"], []).append({"slug": r["slug"], "split": r["split"]})
        for r in db.all(f"SELECT image_id, folder_id FROM library_folder_images WHERE image_id IN ({marks})", tuple(ids)):
            folders_of.setdefault(r["image_id"], []).append(r["folder_id"])
        if f["kind"] == "validator":
            for r in db.all(f"SELECT c.id, c.image_id, c.note, c.consent, c.created_at, c.label_errors, u.nickname"
                            f" FROM contributions c LEFT JOIN users u ON u.id=c.contributor_id"
                            f" WHERE c.state='pending' AND c.merged=0 AND c.image_id IN ({marks}) ORDER BY c.id", tuple(ids)):
                contribs.setdefault(r["image_id"], {"contribution_id": r["id"], "contributor": r["nickname"],
                                                    "note": r["note"], "consent": bool(r["consent"]),
                                                    "created_at": r["created_at"],
                                                    "label_errors": len(db.loads(r["label_errors"], []))})
    items = []
    for r in rows:
        warns = [w for w in db.loads(r["warnings"], []) if w.get("code") != "exif_transposed"]
        it = {"id": r["id"], "name": r["orig_name"] or f"image {r['id']}", "status": r["lstate"], "image_status": r["status"],
              "n_boxes": r["n_boxes"] if r["lstate"] != "not_labeled" else 0, "w": r["w"], "h": r["h"], "source": r["source"],
              "thumb_url": f"/api/gt/blob/{r['thumb_s'] or r['sha']}",            # old rows without a thumbnail: the picture
              "thumb_m_url": f"/api/gt/blob/{r['thumb_m'] or r['sha']}",
              "sha": r["sha"], "pools": pools.get(r["id"], []), "folders": folders_of.get(r["id"], []),
              "warnings": len(warns), "head_version": r["head_version"], "model_prelabel": r["head_kind"] == "model"}
        it.update(contribs.get(r["id"], {}))
        items.append(it)
    return {"images": items, "total": total, "counts": cnt, "offset": offset, "limit": limit}


# ------------------------------------------------------------------------------------------------ bulk actions
def mark_reviewed(image_ids, actor: dict) -> dict:
    """D-55: review the newest version of each image that has a person or import version."""
    ids, skipped = _usable_ids(image_ids)
    done = []
    for i in ids:
        head = store._head(i)
        if head is None:
            skipped.append({"image_id": i, "code": "no_labels"})
            continue
        if head["status"] in ("reviewed", "frozen"):
            done.append(i)                                                # already reviewed counts as done
            continue
        try:
            store.review_labels(i, head["version"], actor=actor)
            done.append(i)
        except ApiError as e:
            skipped.append({"image_id": i, "code": e.code})
    return {"reviewed": done, "skipped": skipped}


def send_to_pool(slug: str, split: str, image_ids, actor: dict, *, with_cluster=False, override_reason="",
                 ack_near_dup=False) -> dict:
    """D-56: the store's own guarded assignment (all or nothing). A refusal is a 409 `pool_guard` with failures[]."""
    ch = _challenge(slug)
    if split not in store.SPLITS:
        raise ApiError("bad_split", 400)
    res = store.assign_pool(ch["id"], image_ids, split, actor, with_cluster=with_cluster,
                            override_reason=override_reason, ack_near_dup=ack_near_dup)
    return {**res, "warnings": store.pool_warnings(ch["id"]), "challenge_id": ch["id"]}


def remove_from_pool(slug: str, image_ids, actor: dict, split: str | None = None) -> dict:
    ch = _challenge(slug)
    if not isinstance(image_ids, list) or not all(isinstance(i, int) for i in image_ids) or len(image_ids) > MAX_BULK:
        raise ApiError("bad_request", 400)
    if split:
        image_ids = [i for i in image_ids if db.one(
            "SELECT 1 FROM challenge_images WHERE challenge_id=? AND image_id=? AND split=? AND removed_at IS NULL",
            (ch["id"], i, split))]
    return store.remove_from_pool(ch["id"], image_ids, actor) if image_ids else {"removed": []}


def delete_images(blobs, image_ids, actor: dict, reason: str = "") -> dict:
    """D-57: D-33 per image; one failure never blocks the others."""
    ids, skipped = _usable_ids(image_ids)
    results = []
    for i in ids:
        try:
            outcome = store.delete_image(blobs, i, actor, reason)
            if outcome == "purged":
                db.run("DELETE FROM library_folder_images WHERE image_id=?", (i,))
            results.append({"image_id": i, "result": outcome})
        except ApiError as e:
            skipped.append({"image_id": i, "code": e.code})
    return {"results": results, "skipped": skipped,
            "purged": sum(1 for r in results if r["result"] == "purged"),
            "retired": sum(1 for r in results if r["result"] == "retired")}
