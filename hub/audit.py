"""Append-only audit log with a hash chain (A-01…A-13).

Every state-changing action writes one row: who, when, what, before/after (JSON), reason, batch.
Rows cannot be updated or deleted (DB triggers). Each row stores sha256(prev_hash + canonical row), so
`verify_chain()` (diagnostics) detects edits made outside the program.

Settings changes are written with `revertable=1` so the announcement composer and "revert" can find them
(A-02, A-03, H-19, H-21). The scheduler writes as actor "system".
"""
from __future__ import annotations

import hashlib
import json
import threading
import uuid
from typing import Any

from . import clock, db

GENESIS = "0" * 64
_chain_lock = threading.Lock()


def _canon(row: dict) -> str:
    keys = ("at", "actor_id", "actor_name", "actor_role", "ip", "action", "object_kind", "object_id",
            "challenge_id", "before", "after", "reason", "batch_id", "request_id", "revertable")
    return json.dumps({k: row.get(k) for k in keys}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def new_batch() -> str:
    return uuid.uuid4().hex[:16]


def log(action: str, *, actor: dict | None = None, ip: str = "", object_kind: str = "", object_id: Any = "",
        challenge_id: int | None = None, before: Any = None, after: Any = None, reason: str = "",
        batch_id: str | None = None, request_id: str | None = None, revertable: bool = False) -> int:
    """Write one audit row inside the caller's transaction if there is one. Returns the row id."""
    row = dict(
        at=clock.iso(),
        actor_id=(actor or {}).get("id"),
        actor_name=(actor or {}).get("nickname") or (actor or {}).get("username") or ("system" if actor is None else ""),
        actor_role=(actor or {}).get("role", "system" if actor is None else ""),
        ip=ip, action=action, object_kind=object_kind, object_id=str(object_id),
        challenge_id=challenge_id,
        before=None if before is None else db.dumps(before),
        after=None if after is None else db.dumps(after),
        reason=reason, batch_id=batch_id, request_id=request_id, revertable=1 if revertable else 0,
    )
    with _chain_lock, db.tx() as c:
        prev = c.execute("SELECT hash FROM audit ORDER BY id DESC LIMIT 1").fetchone()
        prev_hash = prev[0] if prev else GENESIS
        h = hashlib.sha256((prev_hash + _canon(row)).encode("utf-8")).hexdigest()
        cur = c.execute(
            "INSERT INTO audit(at, actor_id, actor_name, actor_role, ip, action, object_kind, object_id, challenge_id,"
            " before, after, reason, batch_id, request_id, revertable, prev_hash, hash)"
            " VALUES(:at,:actor_id,:actor_name,:actor_role,:ip,:action,:object_kind,:object_id,:challenge_id,"
            " :before,:after,:reason,:batch_id,:request_id,:revertable,:prev_hash,:hash)",
            {**row, "prev_hash": prev_hash, "hash": h})
        return cur.lastrowid


def verify_chain() -> tuple[bool, int | None]:
    """(True, None) if intact, else (False, id of the first bad row) (A-08)."""
    prev = GENESIS
    for r in db.all("SELECT * FROM audit ORDER BY id"):
        d = dict(r)
        if d["prev_hash"] != prev:
            return False, d["id"]
        h = hashlib.sha256((prev + _canon(d)).encode("utf-8")).hexdigest()
        if h != d["hash"]:
            return False, d["id"]
        prev = h
    return True, None


def mark_announced(ids: list[int]) -> None:
    if ids:
        db.run(f"UPDATE audit SET announced=1 WHERE id IN ({','.join('?' * len(ids))})", tuple(ids))


def unannounced_settings(challenge_id: int | None) -> list[dict]:
    """Settings changes not yet announced, oldest first (H-21: the composer collects all of them)."""
    rows = db.all("SELECT * FROM audit WHERE revertable=1 AND announced=0 AND challenge_id IS ? ORDER BY id",
                  (challenge_id,))
    return [dict(r) for r in rows]
