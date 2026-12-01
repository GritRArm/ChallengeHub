"""Notifications (H-26): one small row per thing a user should hear about.

* `notify()` coalesces: an unread row with the same `coalesce_key` is replaced by one new row whose payload carries
  `count` (so the bell shows "5 new messages", not five rows). The replacement is a delete + insert on purpose: ids
  only grow, so the poll cursor ("notifications with id > n") never misses an update.
* The newest 200 rows per user are kept.
* Rows written directly by other modules (group_invite, commit_active, gt/store.py …) are rendered generically as
  {kind, payload}; nothing here needs to know their kinds.
* Final-eval notices never carry a score before finalize: `eval_done()` strips it when writing and `render()` strips it
  again when reading, so even a row written by another path cannot leak (defence in depth).
"""
from __future__ import annotations

from typing import Any, Iterable

from . import clock, db

KEEP = 200
SCORE_KEYS = ("score", "official", "provisional", "rank", "raw", "after", "pillars", "map50", "map50_95", "fp",
              "precision", "recall", "f1", "per_class", "ci")
FINAL_KINDS = ("final_done", "final_eval", "eval_final")


# ------------------------------------------------------------------------------------------- write
def notify(user_id: int, kind: str, payload: dict | None = None, coalesce_key: str | None = None) -> int:
    """Create (or coalesce into) a notification. Returns the row id."""
    payload = dict(payload or {})
    now = clock.iso()
    with db.tx() as c:
        if coalesce_key:
            old = c.execute("SELECT id, payload FROM notifications WHERE user_id=? AND coalesce_key=? "
                            "AND read_at IS NULL ORDER BY id DESC LIMIT 1", (user_id, coalesce_key)).fetchone()
            if old:
                prev = db.loads(old["payload"], {})
                payload["count"] = int(prev.get("count", 1)) + 1
                c.execute("DELETE FROM notifications WHERE user_id=? AND coalesce_key=? AND read_at IS NULL",
                          (user_id, coalesce_key))
        nid = c.execute("INSERT INTO notifications(user_id, kind, payload, coalesce_key, created_at) VALUES(?,?,?,?,?)",
                        (user_id, kind, db.dumps(payload), coalesce_key, now)).lastrowid
        _trim(c, user_id)
    return nid


def notify_many(user_ids: Iterable[int], kind: str, payload: dict | None = None,
                coalesce_key: str | None = None) -> int:
    n = 0
    with db.tx():
        for uid in dict.fromkeys(user_ids):
            notify(uid, kind, payload, coalesce_key)
            n += 1
    return n


def _trim(c, user_id: int) -> None:
    edge = c.execute("SELECT id FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 1 OFFSET ?",
                     (user_id, KEEP)).fetchone()
    if edge:
        c.execute("DELETE FROM notifications WHERE user_id=? AND id<=?", (user_id, edge["id"]))


def eval_done(user_id: int, challenge: dict, eval_number: int, *, final: bool = False,
              score: float | None = None, extra: dict | None = None) -> int:
    """'Your eval finished' notice. For the final eval the score is dropped unless the challenge is finalized (H-26)."""
    payload: dict[str, Any] = {"challenge": challenge["slug"], "eval_number": eval_number, "final": bool(final)}
    payload.update({k: v for k, v in (extra or {}).items() if k not in SCORE_KEYS})
    if final:
        if challenge["state"] == "finalized" and score is not None:
            payload["score"] = score
        return notify(user_id, "final_done", payload, coalesce_key=f"final_done:{challenge['slug']}")
    if score is not None:
        payload["score"] = score
    return notify(user_id, "eval_done", payload, coalesce_key=f"eval_done:{challenge['slug']}")


# ------------------------------------------------------------------------------------------- read
def unread_count(user_id: int) -> int:
    return db.scalar("SELECT count(*) FROM notifications WHERE user_id=? AND read_at IS NULL", (user_id,), 0)


def render(row) -> dict:
    """Any row → {id, kind, payload, created_at, read}. Generic: unknown kinds pass through."""
    payload = db.loads(row["payload"], {}) or {}
    if not isinstance(payload, dict):
        payload = {"value": payload}
    if row["kind"] in FINAL_KINDS or payload.get("final"):
        slug = payload.get("challenge")
        state = db.scalar("SELECT state FROM challenges WHERE slug=?", (slug,)) if slug else None
        if state != "finalized":
            payload = {k: v for k, v in payload.items() if k not in SCORE_KEYS}
    return {"id": row["id"], "kind": row["kind"], "payload": payload, "created_at": row["created_at"],
            "read": row["read_at"] is not None}


def list_for(user_id: int, *, limit: int = 50, before: int | None = None, after: int | None = None,
             unread_only: bool = False) -> list[dict]:
    sql, args = "SELECT * FROM notifications WHERE user_id=?", [user_id]
    if before:
        sql += " AND id<?"
        args.append(before)
    if after:
        sql += " AND id>?"
        args.append(after)
    if unread_only:
        sql += " AND read_at IS NULL"
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(max(1, min(limit, KEEP)))
    return [render(r) for r in db.all(sql, tuple(args))]


def max_id(user_id: int) -> int:
    return db.scalar("SELECT max(id) FROM notifications WHERE user_id=?", (user_id,), 0)


def mark_read(user_id: int, ids: list[int] | None = None, *, up_to: int | None = None) -> int:
    """Mark given ids (or everything, or everything up to an id) read. Returns the number changed."""
    now = clock.iso()
    if ids is not None:
        ids = [int(i) for i in ids][:KEEP]
        if not ids:
            return 0
        return db.run(f"UPDATE notifications SET read_at=? WHERE user_id=? AND read_at IS NULL AND id IN "
                      f"({','.join('?' * len(ids))})", (now, user_id, *ids))
    if up_to is not None:
        return db.run("UPDATE notifications SET read_at=? WHERE user_id=? AND read_at IS NULL AND id<=?",
                      (now, user_id, int(up_to)))
    return db.run("UPDATE notifications SET read_at=? WHERE user_id=? AND read_at IS NULL", (now, user_id))
