"""Automatic split of reviewed images into the three pools of a challenge (L-36…L-41).

Why: the new-challenge wizard should not ask a teacher to move 200 images by hand. One call takes a list of image
ids and puts them into sample / live / final: sample = a small public set (default 10), final ≈ one third of all
images (hidden, scored once at the end), live = the rest (used by every eval).

It reuses the pool rules of `hub/gt/store.py` — it only *decides* the split, then calls `store.assign_pool`, so
every guard (accepted + reviewed, V-08 contributor conflict, I-07 used/revealed never final, V-09 validator images
never final without override, D-14 / I-12 near-duplicate clusters) still applies.

Decision rules:
  * a near-duplicate cluster is never split: it moves as one unit (L-37);
  * an image that may not be final (used, revealed, demoted, validator source) is never put in final, and
    its whole cluster stays out of final with it (L-38);
  * every class keeps at least one image in live, and in final when two clusters hold it (L-39);
  * the same input always gives the same split (seeded by the challenge id, L-40);
  * images already in a pool of this challenge stay where they are and count toward the targets (L-41).
"""
from __future__ import annotations

import hashlib

from . import audit, db
from .gt import store
from .webutil import ApiError

OPEN_FOR_SPLIT = ("draft", "scheduled")
MAX_IDS = 20000


def _h(seed: str, key: int) -> str:
    return hashlib.sha256(f"{seed}:{key}".encode()).hexdigest()


def _classes_of(image_id: int, keys: set[str]) -> set[str]:
    lab = store._reviewed(image_id)
    return {b["k"] for b in (lab or {}).get("boxes", []) if b["k"] in keys}


def _final_ok(row) -> bool:
    """I-07 / V-09 at decision time: the same checks `assign_pool` makes for final."""
    i = row["id"]
    if row["revealed_at"] is not None or row["source"] == "validator":
        return False
    if db.one("SELECT 1 FROM challenge_images WHERE image_id=? AND (ever_used=1 OR demoted=1)", (i,)):
        return False
    return True


def _pick(units: list[dict], target: int, remaining: dict[str, int], eligible, taken: set[int], seed: str,
          want_classes: bool) -> list[dict]:
    """Choose whole clusters for one pool until about `target` images. A cluster may not take away the last live
    holder of a class (`remaining` counts clusters per class still unassigned)."""
    chosen: list[dict] = []
    size = 0

    def allowed(u: dict) -> bool:
        return all(remaining.get(k, 0) > 1 for k in u["classes"])

    def take(u: dict) -> None:
        nonlocal size
        chosen.append(u)
        taken.add(u["cluster"])
        size += len(u["ids"])
        for k in u["classes"]:
            remaining[k] -= 1

    pool = sorted((u for u in units if u["cluster"] not in taken and eligible(u)), key=lambda u: _h(seed, u["cluster"]))
    if want_classes and target > 0:                                  # one image of every class first (rarest first)
        count = {k: sum(1 for u in pool if k in u["classes"]) for k in remaining}
        for k in sorted((k for k in count if count[k] > 1), key=lambda k: (count[k], k)):
            if size >= target or any(k in u["classes"] for u in chosen):
                continue
            for u in pool:
                if u["cluster"] not in taken and k in u["classes"] and allowed(u):
                    take(u)
                    break
    for u in pool:
        if size >= target:
            break
        if u["cluster"] in taken or not allowed(u):
            continue
        if size + len(u["ids"]) - target > target - size:             # a bigger cluster would overshoot more than it helps
            continue
        take(u)
    return chosen


def auto_split(challenge_id: int, image_ids: list[int], actor: dict | None, *, sample: int = store.SAMPLE_DEFAULT,
               final_fraction: float = 0.33) -> dict:
    """Split `image_ids` into the challenge's pools. Returns
    {"counts": {sample, live, final}, "skipped": [{image_id, reason}], "kept_out_of_final": n, "warnings": [...]}."""
    ch = db.one("SELECT * FROM challenges WHERE id=?", (challenge_id,))
    if ch is None:
        raise ApiError("not_found", 404)
    if ch["state"] not in OPEN_FOR_SPLIT:
        raise ApiError("not_draft", 409)                                   # L-36
    if not isinstance(image_ids, list) or not image_ids or len(image_ids) > MAX_IDS \
            or not all(isinstance(i, int) and not isinstance(i, bool) for i in image_ids):
        raise ApiError("bad_request", 400)
    if not isinstance(sample, int) or isinstance(sample, bool) or not 0 <= sample <= 1000:
        raise ApiError("bad_request", 400)
    if not isinstance(final_fraction, (int, float)) or isinstance(final_fraction, bool) or not 0 <= final_fraction <= 0.9:
        raise ApiError("bad_request", 400)
    if store.final_locked(challenge_id):
        raise ApiError("final_locked", 409)

    keys = set(store.class_keys(challenge_id))
    ids = list(dict.fromkeys(image_ids))
    skipped: list[dict] = []
    in_pool = {r["image_id"]: r["split"] for r in db.all(
        "SELECT image_id, split FROM challenge_images WHERE challenge_id=? AND removed_at IS NULL", (challenge_id,))}
    conf = store.conflicted(challenge_id, ids)

    cand: dict[int, object] = {}
    for i in ids:
        row = db.one("SELECT * FROM images WHERE id=?", (i,))
        if row is None:
            skipped.append({"image_id": i, "reason": "not_found"})
        elif row["status"] != "accepted" or store._reviewed(i) is None:
            skipped.append({"image_id": i, "reason": "not_reviewed"})
        elif i in conf:
            skipped.append({"image_id": i, "reason": "contributor_conflict"})              # V-08
        elif i in in_pool:
            skipped.append({"image_id": i, "reason": "already_in_pool"})                   # L-41
        else:
            cand[i] = row

    # clusters = the unit that moves together (D-14, I-12)
    units: dict[int, dict] = {}
    for i, row in cand.items():
        cid = row["cluster_id"] or i
        u = units.setdefault(cid, {"cluster": cid, "ids": [], "classes": set(), "final_ok": True, "forced": set()})
        u["ids"].append(i)
        u["classes"] |= _classes_of(i, keys)
        u["final_ok"] = u["final_ok"] and _final_ok(row)
    for cid, u in units.items():                                                           # mates already placed elsewhere
        mates = db.all("SELECT ci.split FROM challenge_images ci JOIN images m ON m.id=ci.image_id WHERE ci.challenge_id=?"
                       " AND ci.removed_at IS NULL AND m.cluster_id=?", (challenge_id, cid))
        u["forced"] = {m["split"] for m in mates}
    for cid in [c for c, u in units.items() if len(u["forced"]) > 1]:
        for i in units.pop(cid)["ids"]:
            skipped.append({"image_id": i, "reason": "cluster_in_two_pools"})

    have = {s: sum(1 for v in in_pool.values() if v == s) for s in store.SPLITS}
    plan: dict[str, list[int]] = {s: [] for s in store.SPLITS}
    free = []
    for u in units.values():
        if not u["forced"]:
            free.append(u)
            continue
        s = next(iter(u["forced"]))                                                        # follow the mates (D-14)
        if s == "final" and not u["final_ok"]:
            skipped.extend({"image_id": i, "reason": "cluster_final_blocked"} for i in u["ids"])
        else:
            plan[s] += u["ids"]
    total = sum(have.values()) + sum(len(v) for v in plan.values()) + sum(len(u["ids"]) for u in free)
    seed = f"auto:{challenge_id}"
    remaining: dict[str, int] = {k: 0 for k in keys}
    for u in free:
        for k in u["classes"]:
            remaining[k] += 1
    n_free = sum(len(u["ids"]) for u in free)
    final_target = max(0, min(round(final_fraction * total) - have["final"] - len(plan["final"]), n_free - 1))
    if final_fraction > 0 and total >= 2 and have["final"] + len(plan["final"]) == 0:
        final_target = max(1, final_target) if n_free > 1 else 0
    taken: set[int] = set()
    kept_out = sum(len(u["ids"]) for u in free if not u["final_ok"])
    fin = _pick(free, final_target, remaining, lambda u: u["final_ok"], taken, seed + ":f", True)
    n_final = sum(len(u["ids"]) for u in fin)
    sample_goal = min(sample, total // 4)                                                   # a tiny set keeps most images for live
    sample_target = max(0, min(sample_goal - have["sample"] - len(plan["sample"]), n_free - n_final - 1))
    smp = _pick(free, sample_target, remaining, lambda u: True, taken, seed + ":s", False)
    plan["final"] += [i for u in fin for i in u["ids"]]
    plan["sample"] += [i for u in smp for i in u["ids"]]
    plan["live"] += [i for u in free if u["cluster"] not in taken for i in u["ids"]]

    counts = {s: 0 for s in store.SPLITS}
    for s in ("final", "live", "sample"):
        todo = list(plan[s])
        for _ in range(2):                                                                 # one retry without failures
            if not todo:
                break
            try:
                res = store.assign_pool(challenge_id, todo, s, actor)
                counts[s] += len(res["assigned"]) + len(res["unchanged"])
                break
            except ApiError as e:
                if e.code != "pool_guard":
                    raise
                bad = {f["image_id"]: f["code"] for f in e.extra.get("failures", [])}
                skipped.extend({"image_id": i, "reason": c} for i, c in bad.items())
                todo = [i for i in todo if i not in bad]
    audit.log("gt.pool_auto_split", actor=actor, object_kind="challenge", object_id=challenge_id, challenge_id=challenge_id,
              after={"counts": counts, "skipped": len(skipped)})
    return {"counts": counts, "skipped": skipped, "kept_out_of_final": kept_out,
            "warnings": store.pool_warnings(challenge_id)}
