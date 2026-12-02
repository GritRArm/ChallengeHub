"""Eval cycles: create (freeze everything), run each entrant in the sandbox, score, finish.

create_eval() is one transaction that freezes: ordered image ids, label versions, seed, the roster
{entrant: commit} and the score config version (I-13, I-15, C-10, R-33). Each roster entry becomes one
eval_result and one job ("eval_run"). A result ends as ok / own_fail (RED) / grey (not counted) — the
classification table is docs/edge-cases.md §R. When every result is final the eval is finished:
done | partial | not_counted, image usage counted (I-16), the board rebuilt.

No DB transaction ever spans a sandbox run (O-37).
"""
from __future__ import annotations

import gzip
import hashlib
import hmac
import json
import logging
import random
from typing import Any

from . import audit, challenges, clock, db, jobs
from .scoring import compose, latency, parse
from .scoring.types import GtImage

log = logging.getLogger("chub.evals")

LANE_PRIORITY = {"final": 10, "live": 30, "quick": 60}
GREY_CATEGORIES = {"server", "image_problem", "init_timeout_mass", "server_restart", "excluded_latency",
                   "excluded", "scoring_error", "no_gt"}


# ------------------------------------------------------------------------------------------- helpers
def _blobs():
    from .app_state import blobs
    return blobs()


def _put_json(obj: Any) -> str:
    return _blobs().put_bytes(gzip.compress(json.dumps(obj, separators=(",", ":")).encode(), mtime=0))


def get_json(digest: str | None) -> Any:
    if not digest:
        return None
    return json.loads(gzip.decompress(_blobs().read(digest)))


def seed_for(ch: dict, kind: str, number: int) -> str:
    """I-14: HMAC(challenge secret, eval) — stored, unpredictable for students."""
    return hmac.new(ch["secret"].encode(), f"{kind}:{number}".encode(), hashlib.sha256).hexdigest()


def gt_images(ch: dict, image_ids: list[int], label_versions: dict) -> list[GtImage]:
    """GT for scoring in pixel xyxy + class index, from the eval's frozen label versions (hub.gt.store)."""
    from .gt import store as gt_store
    got = gt_store.eval_gt(ch["id"], image_ids, label_versions)
    return [got[iid].as_gt_image(str(iid)) for iid in image_ids]


def _label_versions(ch: dict, image_ids: list[int]) -> dict[str, int]:
    from .gt import store as gt_store
    return {str(k): v for k, v in gt_store.label_versions_for(ch["id"], image_ids).items()}


# ------------------------------------------------------------------------------------------- sampling
def _pool(ch: dict, split: str) -> list[dict]:
    """Usable images of a pool: accepted, reviewed label, no contributor conflict (hub.gt.store, V-08, I-06)."""
    from .gt import store as gt_store
    return [{"image_id": p["id"], "uses": p["uses"], "cluster_id": p["cluster_id"]}
            for p in gt_store.usable_pool(ch["id"], split)]


def sample_live(ch: dict, number: int, seed: str) -> tuple[list[int], str | None]:
    """Least-used first with seeded ties, keep the pool's positive/negative ratio (≥ 1 positive, I-08),
    never two images of one near-duplicate cluster (I-11). Returns (ordered ids, skip reason)."""
    s = challenges.settings_of(ch)
    n_target = s["n_images"]
    pool = _pool(ch, "live")
    if len(pool) < n_target and len(pool) < max(10, n_target // 2):
        return [], "pool_small"                                                  # I-01
    rng = random.Random(int(seed[:16], 16))
    gts = {g.ref: g for g in gt_images(ch, [p["image_id"] for p in pool],
                                       _label_versions(ch, [p["image_id"] for p in pool]))}
    pos = [p for p in pool if gts[str(p["image_id"])].boxes]
    neg = [p for p in pool if not gts[str(p["image_id"])].boxes]
    if not pos:
        return [], "no_gt"                                                       # I-09
    n = min(n_target, len(pool))
    want_pos = max(1, round(n * len(pos) / len(pool)))
    for lst in (pos, neg):
        rng.shuffle(lst)
        lst.sort(key=lambda p: p["uses"])                                        # stable: seeded ties
    chosen, clusters = [], set()

    def take(lst, k):
        got = 0
        for p in lst:
            if got >= k:
                break
            c = p["cluster_id"]
            if c is not None and c in clusters:
                continue
            chosen.append(p["image_id"])
            if c is not None:
                clusters.add(c)
            got += 1
        return got

    got_pos = take(pos, want_pos)
    take(neg, n - got_pos)
    if len(chosen) < n:                                                          # top up from whichever is left
        take([p for p in pos + neg if p["image_id"] not in chosen], n - len(chosen))
    rng.shuffle(chosen)                                                          # I-15 one seeded order
    return chosen, None


def sample_final(ch: dict, seed: str) -> list[int]:
    ids = [p["image_id"] for p in _pool(ch, "final")]
    rng = random.Random(int(seed[:16], 16))
    rng.shuffle(ids)
    return ids


# ------------------------------------------------------------------------------------------- roster
def _roster(ch: dict, kind: str) -> tuple[dict[str, int], dict[str, str]]:
    """{entrant_id: commit_id} for entrants with an active (or final) commit; plus exclusions (T-13)."""
    states = ("final",) if kind == "final" else ("active",)
    rows = db.all(f"SELECT e.id AS eid, e.status, c.id AS cid, c.content_hash FROM entrants e JOIN commits c "
                  f"ON c.entrant_id=e.id AND c.state IN ({','.join('?' * len(states))}) WHERE e.challenge_id=? AND "
                  f"e.status IN ('active','test') ORDER BY e.id", (*states, ch["id"]))
    roster, excluded = {}, {}
    for r in rows:
        if kind == "live":
            st = db.one("SELECT settled FROM streaks WHERE entrant_id=? AND content_hash=?", (r["eid"], r["content_hash"]))
            if st and st["settled"]:
                excluded[str(r["eid"])] = "excluded_latency"
                roster[str(r["eid"])] = r["cid"]
                continue
        roster[str(r["eid"])] = r["cid"]
    for b in db.all("SELECT e.id AS eid, c.id AS cid FROM entrants e JOIN commits c ON c.entrant_id=e.id AND "
                    "c.state='active' WHERE e.challenge_id=? AND e.kind='baseline' AND e.status='active'", (ch["id"],)):
        roster.setdefault(str(b["eid"]), b["cid"])                               # B-13 shadow entrants
    return roster, excluded


def create_eval(ch: dict, kind: str, *, slot_utc: str | None = None, created_by: str = "system",
                only_entrant: int | None = None) -> dict | None:
    """Create and enqueue an eval. Returns the eval row, or None with an audit 'eval.skipped' (L-32, I-01)."""
    s = challenges.settings_of(ch)
    with db.tx() as c:
        number = (c.execute("SELECT max(number) FROM evals WHERE challenge_id=? AND kind=?", (ch["id"], kind))
                  .fetchone()[0] or 0) + 1
        seed = seed_for(ch, kind, number)
        if kind == "final":
            images = sample_final(ch, seed)
            reason = None if images else "pool_empty"
        elif kind == "quick":
            last = c.execute("SELECT images FROM evals WHERE challenge_id=? AND kind='live' AND state IN "
                             "('done','partial','running') ORDER BY number DESC LIMIT 1", (ch["id"],)).fetchone()
            images, reason = (db.loads(last["images"], []), None) if last else sample_live(ch, number, seed)
        else:
            images, reason = sample_live(ch, number, seed)
        roster, excluded = _roster(ch, kind)
        if only_entrant is not None:
            roster = {k: v for k, v in roster.items() if int(k) == only_entrant}
        if reason or not roster:
            why = reason or "no_models"
            audit.log("eval.skipped", object_kind="challenge", object_id=ch["id"], challenge_id=ch["id"],
                      after={"kind": kind, "slot": slot_utc, "reason": why})
            return None
        versions = _label_versions(ch, images)
        from .gt import store as gt_store
        gt_store.freeze_versions(versions)                               # I-13: versions used by an eval are frozen
        if kind == "live":
            gt_store.mark_used(ch["id"], images)                         # I-07: never final after a live use
        now = clock.ts()
        deadline = now + (s["interval_min"] * 60 if kind == "live" else 3 * 3600)
        eid = c.execute(
            "INSERT INTO evals(challenge_id, number, kind, slot_utc, state, images, label_versions, seed, roster,"
            " score_config_version, n_target, created_at, deadline_at, created_by)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (ch["id"], number, kind, slot_utc, "created", db.dumps(images), db.dumps(versions), seed,
             db.dumps(roster), ch["score_config_version"], s["n_images"] if kind == "live" else len(images),
             clock.iso(now), clock.iso(deadline), created_by)).lastrowid
        result_ids = []
        for ent, commit_id in roster.items():
            ex = excluded.get(ent)
            rid = c.execute(
                "INSERT INTO eval_results(eval_id, entrant_id, commit_id, state, category, excluded, created_at,"
                " finished_at) VALUES(?,?,?,?,?,?,?,?)",
                (eid, int(ent), commit_id, "grey" if ex else "queued", ex, ex, clock.iso(now),
                 clock.iso(now) if ex else None)).lastrowid
            if not ex:
                result_ids.append(rid)
        for rid in result_ids:
            jobs.enqueue("eval_run", f"eval_run:{rid}", {"result_id": rid}, lane="eval",
                         priority=LANE_PRIORITY[kind], max_attempts=2)
    ev = dict(db.one("SELECT * FROM evals WHERE id=?", (eid,)))
    if not result_ids:
        finish_if_complete(ev["id"])
    return ev


# ------------------------------------------------------------------------------------------- run one result
def _limits(ch: dict, cpuset: str):
    from .sandbox.driver import Limits
    s = challenges.settings_of(ch)
    return Limits(cpuset=cpuset, memory_mb=s["memory_mb"], init_timeout_s=float(s["load_timeout_s"]),
                  image_timeout_s=float(s["image_timeout_s"]), latency_limit_ms=float(s["latency_ms"]))


def score_predictions(ch: dict, gts: list[GtImage], preds: dict[str, list], cfg: dict) -> dict:
    """Pillars (0–100) for the preset, then compose → raw/after (M-xx)."""
    from .scoring import coco_map, sn44
    n_classes = len(db.loads(ch["classes"], []))
    if cfg["preset"] == "coco":
        cm = coco_map.evaluate(gts, preds, n_classes)
        sp = sn44.pillars(gts, preds, n_classes)
        pillars = {"map50_95": cm["map50_95"], "map50": cm["map50"], "fp": sp["fp"], "precision": sp["precision"],
                   "recall": sp["recall"], "f1": sp["f1"]}
        per_class = cm.get("per_class", {})
        grey = bool(cm.get("grey"))
    else:
        sp = sn44.pillars(gts, preds, n_classes)
        pillars = {k: sp[k] for k in ("map50", "fp", "precision", "recall", "f1")}
        per_class = sp.get("per_class", {})
        grey = not sp.get("map_defined", True) and "map50" in cfg["weights"]
    raw, after = compose.score(pillars, cfg["weights"], cfg["theta"], cfg["beta"], cfg["floor"])
    return {"pillars": pillars, "raw": raw, "after": after, "per_class": per_class, "grey": grey}


def _parse_all(ch: dict, gts: list[GtImage], frames: dict[str, dict | None]) -> tuple[dict, dict, str | None]:
    s = challenges.settings_of(ch)
    n_classes = len(db.loads(ch["classes"], []))
    preds, counts = {}, {"invalid": 0, "bad_class": 0, "truncated": 0, "conf_missing": 0}
    for g in gts:
        raw = frames.get(g.ref)
        if raw is None:
            continue
        p = parse.parse_frame(raw, g.w, g.h, n_classes, s["max_boxes"])
        if p.structural_error:
            return {}, counts, p.structural_error                                # R-12 → RED bad_output
        preds[g.ref] = list(p.boxes)
        counts["invalid"] += p.invalid
        counts["bad_class"] += p.bad_class
        counts["truncated"] += p.truncated
        counts["conf_missing"] += p.conf_missing
    return preds, counts, None


@jobs.handler("eval_run", lane="eval")
def run_result(payload: dict, job: jobs.Job) -> dict:
    from . import runslots
    from .app_state import engine
    from .sandbox.driver import ImageIn, run_snapshot
    rid = payload["result_id"]
    r = db.one("SELECT * FROM eval_results WHERE id=?", (rid,))
    if r is None or r["state"] not in ("queued", "running"):
        return {"skipped": True}
    ev = dict(db.one("SELECT * FROM evals WHERE id=?", (r["eval_id"],)))
    ch = challenges.get(ev["challenge_id"])
    s = challenges.settings_of(ch)
    commit = db.one("SELECT * FROM commits WHERE id=?", (r["commit_id"],))
    snap = _snapshot_dir(commit["id"])
    if snap is None:
        _write_result(rid, state="grey", category="server", message="snapshot missing")       # R-02
        finish_if_complete(ev["id"])
        return {"grey": "snapshot"}
    image_ids = db.loads(ev["images"], [])
    versions = db.loads(ev["label_versions"], {})
    gts = gt_images(ch, image_ids, versions)
    db.run("UPDATE eval_results SET state='running', started_at=?, attempt=attempt+1 WHERE id=?", (clock.iso(), rid))
    if ev["state"] == "created":
        db.run("UPDATE evals SET state='running', started_at=? WHERE id=? AND state='created'", (clock.iso(), ev["id"]))
    blobs = _blobs()

    def images():
        for iid in image_ids:
            sha = db.scalar("SELECT sha FROM images WHERE id=?", (iid,))
            yield ImageIn(ref=str(iid), data=blobs.read(sha))
    with runslots.allocator().take(s["cores"], kind=ev["kind"]) as cpuset:
        result = run_snapshot(engine(), snap, images(), _limits(ch, cpuset), run_label=f"r{rid}",
                              n_keypoints=0)
    if result.outcome == "grey" and job.attempt < 2:
        db.run("UPDATE eval_results SET state='queued' WHERE id=?", (rid,))
        raise RuntimeError(f"sandbox server problem: {result.message}")                     # R-01 one retry
    frames = {im.ref: im.frame for im in result.images}
    ms = [im.ms for im in result.images if im.ms is not None]
    timings_blob = _put_json({"ms": [im.ms for im in result.images], "errors": [im.error for im in result.images]})
    log_blob = blobs.put_bytes(result.log_tail.encode("utf-8", "replace")) if result.log_tail else None
    preds_blob = _put_json(frames)
    lat_state, p95 = _latency(result, ms, s)
    if lat_state == "borderline" and result.outcome == "ok":
        # T-05: re-time the same images in a second short run and keep the lower p95.
        if clock.ts() < clock.to_ts(ev["deadline_at"]) - 60:
            with runslots.allocator().take(s["cores"], kind=ev["kind"]) as cpuset:
                again = run_snapshot(engine(), snap, (im for i, im in enumerate(images()) if i < 23),
                                     _limits(ch, cpuset), run_label=f"r{rid}t", n_keypoints=0)
            ms2 = [im.ms for im in again.images if im.ms is not None]
            p2 = latency.percentile(ms2, s["latency_q"], warmup=warmup_for(len(ms2))) if again.outcome == "ok" else None
            p95 = min(p95, p2) if p2 is not None else p95
            lat_state = "retimed" if p95 <= s["latency_ms"] else "fail"
        else:
            lat_state = "not_measured"
    common = dict(p50_ms=latency.percentile(ms, 0.5, warmup=warmup_for(len(ms))) if ms else None, p95_ms=p95,
                  max_ms=max(ms) if ms else None, init_ms=result.init_ms, echo_ms=result.echo_ms,
                  peak_mem_mb=result.peak_mem_mb, preds_blob=preds_blob, timings_blob=timings_blob,
                  log_blob=log_blob, failed_index=result.failed_index)
    if result.outcome == "own_fail" and result.category == "too_slow" and _host_busy(result):
        # R-10 + R-31: stopped as too slow while the hub PC itself was busy - not the student's fault, not counted
        _write_result(rid, state="grey", category="server_busy", message="server busy", **common)
    elif result.outcome == "grey":
        _write_result(rid, state="grey", category=result.category or "server", message=result.message, **common)
    elif result.outcome == "own_fail":
        lat = "fail" if result.category in ("timeout", "too_slow") else lat_state
        _write_result(rid, state="own_fail", category=result.category, message=result.message,
                      latency_state=lat, **common)
        _write_score(rid, ev, {"pillars": {}, "raw": 0.0, "after": 0.0, "per_class": {}}, {})
        _streak(r, commit, "own_fail_hang" if result.category in ("timeout", "too_slow") else "own_fail_crash", ev)
    elif ev["kind"] == "final" and lat_state == "fail":
        # F-09: the final uses the same gate (with the re-time above); a fail scores 0, "too slow".
        # Predictions and timings are kept (common) so the teacher can still look at them.
        _write_result(rid, state="own_fail", category="too_slow", message="too slow", latency_state="fail", **common)
        _write_score(rid, ev, {"pillars": {}, "raw": 0.0, "after": 0.0, "per_class": {}}, {})
    else:
        preds, counts, structural = _parse_all(ch, gts, frames)
        if structural:
            _write_result(rid, state="own_fail", category="bad_output", message=structural, latency_state=lat_state,
                          **common)
            _write_score(rid, ev, {"pillars": {}, "raw": 0.0, "after": 0.0, "per_class": {}}, counts)
            _streak(r, commit, "own_fail_crash", ev)
        else:
            try:
                sc = score_predictions(ch, gts, preds, _score_cfg(ch))
            except Exception:
                log.exception("scoring")
                _write_result(rid, state="grey", category="scoring_error", message="", **common)   # R-03
                finish_if_complete(ev["id"])
                return {"grey": "scoring"}
            if sc["grey"]:                                                       # I-09: no class has GT in this sample
                _write_result(rid, state="grey", category="no_gt", message="", latency_state=lat_state, **common)
                finish_if_complete(ev["id"])
                return {"grey": "no_gt"}
            _write_result(rid, state="ok", category=None, message="", latency_state=lat_state, **common)
            _write_score(rid, ev, sc, counts)
            _streak(r, commit, {"pass": "pass", "retimed": "pass", "fail": "fail"}.get(lat_state, "not_measured"), ev)
    finish_if_complete(ev["id"])
    return {"outcome": result.outcome}


SERVER_FAULT_CATEGORIES = ("server", "server_restart", "scoring_error")


def server_fault_results(eval_id: int) -> list[dict]:
    """F-08: results of an eval that ended GREY with a server-type problem, are not excluded, and whose entrant is
    still active. They are retried automatically twice; after that they block finalize until re-run or excluded."""
    q = ",".join("?" * len(SERVER_FAULT_CATEGORIES))
    return [dict(r) for r in db.all(
        f"SELECT r.* FROM eval_results r JOIN entrants e ON e.id=r.entrant_id WHERE r.eval_id=? AND r.state='grey' AND "
        f"r.category IN ({q}) AND r.excluded IS NULL AND e.status='active' AND e.kind<>'baseline' ORDER BY r.id",
        (eval_id, *SERVER_FAULT_CATEGORIES))]


def warmup_for(n: int) -> int:
    """T-04: the first 3 images warm the model up and are not timed — fewer when an eval has very few images,
    so latency is always measured (at least 3 timed images when possible)."""
    return max(0, min(3, n - 3))


def _host_busy(result) -> bool:
    """R-31: the driver's echo round-trips were more than 5 ms slower than at calibration: the hub PC was busy."""
    base = db.get_setting("echo_baseline_ms")
    echo = getattr(result, "echo_max_ms", None)                                  # slowest of the echoes = p95 (R-31)
    echo = result.echo_ms if echo is None else max(echo, result.echo_ms or 0.0)
    return base is not None and echo is not None and echo > base + 5


def _latency(result, ms: list[float], s: dict) -> tuple[str, float | None]:
    """(pass | fail | borderline | not_measured, p95). p95 == limit passes (T-03)."""
    p95 = latency.percentile(ms, s["latency_q"], warmup=warmup_for(len(ms)))
    if p95 is None or _host_busy(result):
        return "not_measured", p95                                               # R-31 host busy
    return latency.classify(p95, s["latency_ms"]), p95


def _score_cfg(ch: dict) -> dict:
    s = challenges.settings_of(ch)
    return {k: s[k] for k in ("preset", "weights", "theta", "beta", "floor")}


def _write_result(rid: int, *, state: str, category: str | None, message: str, **fields_: Any) -> None:
    sets = ["state=?", "category=?", "message=?", "finished_at=?"]
    args: list[Any] = [state, category, (message or "")[:500], clock.iso()]
    for k, v in fields_.items():
        sets.append(f"{k}=?")
        args.append(v)
    db.run(f"UPDATE eval_results SET {', '.join(sets)} WHERE id=?", (*args, rid))


def _write_score(rid: int, ev: dict, sc: dict, counts: dict) -> None:
    ch = challenges.get(ev["challenge_id"])
    with db.tx():
        db.run("UPDATE eval_scores SET current=0 WHERE result_id=? AND current=1", (rid,))
        db.insert("INSERT INTO eval_scores(result_id, score_config_version, pillars, raw, after, per_class, counts,"
                  " current, created_at) VALUES(?,?,?,?,?,?,?,1,?)",
                  (rid, ch["score_config_version"], db.dumps(sc["pillars"]), sc["raw"], sc["after"],
                   db.dumps(sc.get("per_class", {})), db.dumps(counts), clock.iso()))


def _streak(r, commit, observation: str, ev: dict) -> None:
    """T-01…T-13: per (entrant, content hash); quick/final evals never count (T-08)."""
    if ev["kind"] != "live" or not commit["content_hash"]:
        return
    from .scoring.latency import StreakState, update_streak
    ch = challenges.get(ev["challenge_id"])
    limit = challenges.settings_of(ch)["streak_len"]
    row = db.one("SELECT * FROM streaks WHERE entrant_id=? AND content_hash=?", (r["entrant_id"], commit["content_hash"]))
    st = StreakState(streak=row["count"] if row else 0, content_hash=commit["content_hash"])
    if row and row["settled"]:
        return
    st = update_streak(st, observation, commit["content_hash"])
    settled = 1 if st.streak >= limit else 0
    db.run("INSERT INTO streaks(entrant_id, content_hash, count, settled, last_eval_id, updated_at) VALUES(?,?,?,?,?,?)"
           " ON CONFLICT(entrant_id, content_hash) DO UPDATE SET count=excluded.count, settled=excluded.settled,"
           " last_eval_id=excluded.last_eval_id, updated_at=excluded.updated_at",
           (r["entrant_id"], commit["content_hash"], st.streak, settled, ev["id"], clock.iso()))


def _snapshot_dir(commit_id: int):
    """The commit's snapshot folder; rebuilt from the stored files when it is missing (after a restore, O-42)."""
    from . import fetch
    from .app_state import blobs, cfg
    p = cfg().path("snapshots", str(commit_id))
    if p.is_dir() and (p / "miner.py").exists():
        return p
    row = db.one("SELECT files FROM commits WHERE id=?", (commit_id,))
    files = db.loads(row["files"], []) if row else []
    try:
        return fetch.rebuild_snapshot(files, blobs(), cfg().path("snapshots"), str(commit_id))
    except OSError:
        return None


@jobs.on_final_failure("eval_run")
def _run_failed(payload: dict, error: str) -> None:
    """A job that failed for good (lease expired twice, crash in the driver) is GREY 'server'."""
    rid = payload.get("result_id")
    r = db.one("SELECT * FROM eval_results WHERE id=?", (rid,))
    if r and r["state"] in ("queued", "running"):
        _write_result(rid, state="grey", category="server", message="server problem")
        finish_if_complete(r["eval_id"])


# ------------------------------------------------------------------------------------------- finish
def finish_if_complete(eval_id: int, *, bump: bool = True) -> bool:
    with db.tx():
        ev = db.one("SELECT * FROM evals WHERE id=?", (eval_id,))
        if ev is None or ev["state"] not in ("created", "running"):
            return False
        pending = db.scalar("SELECT count(*) FROM eval_results WHERE eval_id=? AND state IN ('queued','running')",
                            (eval_id,), 0)
        if pending:
            return False
        rows = [dict(x) for x in db.all("SELECT * FROM eval_results WHERE eval_id=? AND excluded IS NULL", (eval_id,))]
        state, reason = "done", ""
        own = [x for x in rows if x["state"] == "own_fail"]
        # R-32: every model failed on the same image → the image is the problem, not the students.
        if len(rows) >= 2 and len(own) == len(rows) and len({x["failed_index"] for x in own}) == 1 \
                and own[0]["failed_index"] is not None:
            db.run("UPDATE eval_results SET state='grey', category='image_problem' WHERE eval_id=? AND state='own_fail'",
                   (eval_id,))
            state, reason = "not_counted", "image_problem"
        # R-06: ≥ 50% init timeouts → likely the server.
        inits = [x for x in own if x["category"] == "init_timeout"]
        if rows and len(inits) * 2 >= len(rows) and state == "done":
            db.run("UPDATE eval_results SET state='grey', category='init_timeout_mass' WHERE eval_id=? AND "
                   "category='init_timeout'", (eval_id,))
        counted = db.scalar("SELECT count(*) FROM eval_results WHERE eval_id=? AND state IN ('ok','own_fail')",
                            (eval_id,), 0)
        if state == "done" and counted == 0:
            state, reason = "not_counted", "all_grey"
        elif state == "done" and counted < len(rows):
            state = "partial"
        db.run("UPDATE evals SET state=?, reason=?, finished_at=? WHERE id=?", (state, reason, clock.iso(), eval_id))
        if state in ("done", "partial") and ev["kind"] == "live":
            from .gt import store as gt_store
            ids = db.loads(ev["images"], [])
            if bump:                                                                            # not again after a repair
                gt_store.bump_uses(ev["challenge_id"], ids)                                     # I-16
            if challenges.settings_of(challenges.get(ev["challenge_id"]))["reveal_live_images"]:
                gt_store.reveal(ids)                                                            # §3 A3
    _after_eval(ev["challenge_id"], eval_id)
    return True


def _notify_members(challenge_id: int, eval_id: int) -> None:
    """H-26: one coalesced "eval done" notice per member; final notices carry no score before finalize."""
    from . import entrants, notify
    ev = db.one("SELECT * FROM evals WHERE id=?", (eval_id,))
    if ev is None or ev["kind"] == "quick":
        return
    ch = challenges.get(challenge_id)
    for r in db.all("SELECT r.entrant_id, r.state, s.after FROM eval_results r LEFT JOIN eval_scores s ON "
                    "s.result_id=r.id AND s.current=1 WHERE r.eval_id=?", (eval_id,)):
        e = entrants.get(r["entrant_id"])
        if e is None or e["kind"] == "baseline":
            continue
        for uid in entrants.member_ids(e):
            notify.eval_done(uid, ch, ev["number"], final=ev["kind"] == "final",
                             score=r["after"] if r["state"] == "ok" else None, extra={"state": r["state"]})


def _after_eval(challenge_id: int, eval_id: int) -> None:
    """Board rebuild, member notifications — each isolated so one failure never blocks the others."""
    try:
        _notify_members(challenge_id, eval_id)
    except Exception:
        log.exception("notify members")
    for name in ("board",):
        try:
            mod = __import__(f"hub.{name}", fromlist=["on_eval_finished"])
        except ImportError:
            continue
        fn = getattr(mod, "on_eval_finished", None)
        if fn:
            try:
                fn(challenge_id, eval_id)
            except Exception:
                log.exception("%s.on_eval_finished", name)


# ------------------------------------------------------------------------------------------- rescore
@jobs.handler("rescore_challenge", lane="default")
def rescore_challenge(payload: dict, job: jobs.Job) -> dict:
    """L-17/L-18/F-18: recompute scores from stored predictions with the current config; no sandbox runs.
    Old score rows are kept (current=0) so a revert can restore them (A-05).

    A settings-driven re-score (θ, β, weights, preset) keeps each eval's frozen labels (I-13). A manual full
    re-score (payload "labels": true, F-12 / I-04 / D-40) first moves every eval to the latest REVIEWED label
    version of its images, so a corrected label reaches the scores; the new versions are frozen again."""
    ch = challenges.get(payload["challenge_id"])
    cfg = _score_cfg(ch)
    n = 0
    broken = {r["eval_id"] for r in db.all(
        "SELECT r.eval_id FROM eval_results r JOIN evals e ON e.id=r.eval_id WHERE e.challenge_id=? AND "
        "r.state='grey' AND r.category='scoring_error' AND r.preds_blob IS NOT NULL", (ch["id"],))}
    for ev in db.all("SELECT * FROM evals WHERE challenge_id=? AND state IN ('done','partial','not_counted') "
                     "ORDER BY id", (ch["id"],)):
        ev = dict(ev)
        if ev["state"] == "not_counted" and ev["id"] not in broken:
            continue
        image_ids = db.loads(ev["images"], [])
        versions = db.loads(ev["label_versions"], {})
        if payload.get("labels"):
            from .gt import store as gt_store
            latest = {str(k): v for k, v in gt_store.label_versions_for(ch["id"], image_ids).items()}
            versions = {**versions, **latest}
            gt_store.freeze_versions(versions)
            db.run("UPDATE evals SET label_versions=? WHERE id=?", (db.dumps(versions), ev["id"]))
        gts = gt_images(ch, image_ids, versions)
        repaired = 0
        for r in db.all("SELECT * FROM eval_results WHERE eval_id=? AND (state='ok' OR (state='grey' AND "
                        "category='scoring_error' AND preds_blob IS NOT NULL))", (ev["id"],)):
            frames = get_json(r["preds_blob"]) or {}
            preds, counts, structural = _parse_all(ch, gts, frames)
            if structural:
                continue                                                         # outcome class never changes
            sc = score_predictions(ch, gts, preds, cfg)
            if r["state"] == "grey":                                             # R-03: the hub bug is fixed now
                if sc["grey"]:
                    continue
                db.run("UPDATE eval_results SET state='ok', category=NULL, message='' WHERE id=?", (r["id"],))
                repaired += 1
            _write_score(r["id"], ev, sc, counts)
            n += 1
        if repaired:
            was_counted = ev["state"] in ("done", "partial")
            db.run("UPDATE evals SET state='running' WHERE id=?", (ev["id"],))
            finish_if_complete(ev["id"], bump=not was_counted)
        else:
            _after_eval(ch["id"], ev["id"])
    return {"rescored": n}


# ------------------------------------------------------------------------------------------- re-judge latency (L-19)
def rejudge_latency(challenge_id: int) -> dict:
    """L-19 "Re-judge latency": after the teacher changed latency_ms / latency_q, judge the PAST live evals again from
    the stored timings (no sandbox run), then rebuild every streak from those verdicts (T-01…T-07 rules).
    Host-busy results (not_measured) and RED hangs keep their verdict. A result the re-time had rescued keeps
    its stored (re-timed) p95 when the first timing is only borderline. Returns counts."""
    ch = challenges.get(challenge_id)
    s = challenges.settings_of(ch)
    changed = 0
    live = [dict(e) for e in db.all("SELECT * FROM evals WHERE challenge_id=? AND kind='live' AND state IN "
                                    "('done','partial') ORDER BY number", (challenge_id,))]
    for ev in live:
        for r in db.all("SELECT * FROM eval_results WHERE eval_id=? AND state='ok' AND timings_blob IS NOT NULL AND "
                        "latency_state IN ('pass','fail','retimed')", (ev["id"],)):
            ms = [x for x in (get_json(r["timings_blob"]) or {}).get("ms", []) if x is not None]
            p95 = latency.percentile(ms, s["latency_q"], warmup=warmup_for(len(ms)))
            if p95 is None:
                continue
            kind = latency.classify(p95, s["latency_ms"])
            if kind == "borderline":
                best = min(p95, r["p95_ms"]) if r["p95_ms"] is not None else p95
                new, p95 = ("retimed" if best <= s["latency_ms"] else "fail"), best
            else:
                new = kind
            if new != r["latency_state"] or abs((r["p95_ms"] or 0) - p95) > 1e-9:
                db.run("UPDATE eval_results SET latency_state=?, p95_ms=? WHERE id=?", (new, p95, r["id"]))
                changed += new != r["latency_state"]
    _rebuild_streaks(ch, live)
    _after_board(challenge_id)
    return {"changed": changed}


def _rebuild_streaks(ch: dict, live: list[dict]) -> None:
    from .scoring.latency import StreakState, update_streak
    limit = challenges.settings_of(ch)["streak_len"]
    states: dict[int, StreakState] = {}
    last: dict[tuple, int] = {}
    for ev in live:
        for r in db.all("SELECT r.*, c.content_hash FROM eval_results r JOIN commits c ON c.id=r.commit_id WHERE "
                        "r.eval_id=? AND r.excluded IS NULL ORDER BY r.entrant_id", (ev["id"],)):
            if r["state"] == "ok":
                obs = {"pass": "pass", "retimed": "pass", "fail": "fail"}.get(r["latency_state"], "not_measured")
            elif r["state"] == "own_fail":
                obs = "own_fail_hang" if r["category"] in ("timeout", "too_slow") else "own_fail_crash"
            else:
                continue
            if not r["content_hash"]:
                continue
            key = r["entrant_id"]
            st = update_streak(states.get(key, StreakState(content_hash=r["content_hash"])), obs, r["content_hash"])
            states[key] = st
            last[(key, r["content_hash"])] = (st.streak, ev["id"])
    for (eid, chash), (count, ev_id) in last.items():
        db.run("INSERT INTO streaks(entrant_id, content_hash, count, settled, last_eval_id, updated_at) VALUES(?,?,?,?,?,?)"
               " ON CONFLICT(entrant_id, content_hash) DO UPDATE SET count=excluded.count, settled=excluded.settled,"
               " last_eval_id=excluded.last_eval_id, updated_at=excluded.updated_at",
               (eid, chash, count, 1 if count >= limit else 0, ev_id, clock.iso()))


def _after_board(challenge_id: int) -> None:
    try:
        from . import board
        board.build(challenge_id)
    except Exception:
        log.exception("board rebuild after re-judge")
