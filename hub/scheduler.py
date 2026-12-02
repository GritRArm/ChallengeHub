"""The scheduler: one background loop that moves challenges through time (L-xx, F-xx).

Every tick (≈2 s) for each challenge:
  scheduled  → open when start_at passes.
  open       → ending at end_at (L-11); otherwise create the due live eval for the latest slot (no backfill),
               skip it if an eval of this challenge is still running (L-22 skip-when-busy) or the teacher asked to
               skip it (L-23), or it falls outside eval hours (L-24).
  paused     → ending if end_at passes while paused.
  ending     → waits for the running live eval (F-06) and in-flight commits (≤ 2 min, C-14/F-05), marks active
               commits 'final', creates the final eval → final_running. No final pool → final_review.
  final_running → final_review when the final eval is finished; server-failed finals are retried twice (F-08).
At start-up: expired leases are recovered; evals whose deadline passed while the hub was down are closed with
GREY 'server_restart' (L-29, O-22); a challenge whose end passed while down is ended at end_at (L-28).
"""
from __future__ import annotations

import logging
import threading

from . import app_state, audit, challenges, clock, db, disk, evals, jobs, machine
from .schedule import anchor_for, in_hours, latest_due_slot, next_slot, tz

log = logging.getLogger("chub.scheduler")
TICK_S = 2.0
ENGINE_PING_S = 30.0
RECOVER_S = 30.0                    # dead-job sweep while running (O-22); leases last 120 s
ENGINE_DISK_S = 300.0                    # O-36: engine data-root check (cheap; prunes only when low)
COMMIT_GRACE_S = 120
FINAL_RETRIES = 2


def _ts(s: str | None) -> float | None:
    return clock.to_ts(s) if s else None


def site_zone():
    try:
        from .app_state import cfg
        from .app import site_timezone
        return tz(site_timezone(cfg()))
    except Exception:
        return tz("UTC")


def _last_resume(cid: int) -> float | None:
    r = db.one("SELECT at FROM challenge_state_log WHERE challenge_id=? AND from_state='paused' AND to_state='open' "
               "ORDER BY id DESC LIMIT 1", (cid,))
    return _ts(r["at"]) if r else None


def _last_interval_change(cid: int) -> float | None:
    r = db.one("SELECT at FROM audit WHERE challenge_id=? AND action='challenge.setting' AND after LIKE '%interval_min%' "
               "ORDER BY id DESC LIMIT 1", (cid,))
    return _ts(r["at"]) if r else None


def _last_live(cid: int) -> dict | None:
    r = db.one("SELECT * FROM evals WHERE challenge_id=? AND kind='live' ORDER BY number DESC LIMIT 1", (cid,))
    return dict(r) if r else None


def _running_eval(cid: int, kind: str | None = None) -> dict | None:
    sql = "SELECT * FROM evals WHERE challenge_id=? AND state IN ('created','running')"
    args: tuple = (cid,)
    if kind:
        sql += " AND kind=?"
        args += (kind,)
    r = db.one(sql + " LIMIT 1", args)
    return dict(r) if r else None


def grid(ch: dict) -> tuple[float, float]:
    """(anchor, interval seconds) of the live-eval slot grid."""
    s = challenges.settings_of(ch)
    last = _last_live(ch["id"])
    anchor = anchor_for(_ts(ch["start_at"]) or clock.ts(), _last_resume(ch["id"]), _last_interval_change(ch["id"]),
                        _ts(last["created_at"]) if last else None)
    return anchor, s["interval_min"] * 60.0


def next_eval_at(ch: dict) -> float | None:
    """For the countdown ring (board header)."""
    if ch["state"] not in ("open", "scheduled"):
        return None
    s = challenges.settings_of(ch)
    anchor, x = grid(ch)
    return next_slot(anchor, x, clock.ts(), s["eval_hours"], site_zone(), _ts(ch["end_at"]))


def _skip_flag_key(cid: int) -> str:
    return f"skip_next_slot:{cid}"


def toggle_skip_next(actor: dict, ch: dict) -> bool:
    key = _skip_flag_key(ch["id"])
    on = not db.get_setting(key, False)
    db.set_setting(key, on)
    audit.log("eval.skip_next" if on else "eval.skip_next_cancel", actor=actor, object_kind="challenge",
              object_id=ch["id"], challenge_id=ch["id"])
    return on


def run_now(actor: dict, ch: dict) -> dict:
    """L-21/L-22: a normal counted eval now; refused while one runs."""
    from .webutil import ApiError
    if ch["state"] != "open":
        raise ApiError("challenge_not_open", 409)
    if _running_eval(ch["id"]):
        raise ApiError("eval_running", 409)
    if not db.get_setting("sandbox_ok", False):
        raise ApiError("sandbox_not_ready", 409)                     # O-18
    if disk.level() != "ok":
        raise ApiError("disk_low", 507)                              # O-35
    if machine.engine_disk_state() == "full":
        raise ApiError("engine_disk_low", 507)                       # O-36
    ev = evals.create_eval(ch, "live", slot_utc=None, created_by=f"teacher:{actor['id']}")
    if ev is None:
        raise ApiError("eval_skipped", 409)
    audit.log("eval.run_now", actor=actor, object_kind="eval", object_id=ev["id"], challenge_id=ch["id"])
    return ev


# ------------------------------------------------------------------------------------------- tick
def tick() -> None:
    now = clock.ts()
    for row in db.all("SELECT * FROM challenges WHERE state IN ('scheduled','open','paused','ending','final_running')"):
        ch = dict(row)
        try:
            _tick_one(ch, now)
        except Exception:
            log.exception("scheduler tick for challenge %s", ch["id"])
    try:
        machine.recalibrate_if_due(app_state.cfg())                  # O-56
    except Exception:
        log.exception("recalibration check")


def _tick_one(ch: dict, now: float) -> None:
    st = ch["state"]
    end = _ts(ch["end_at"])
    if st == "scheduled":
        if end is not None and now >= end:
            challenges.transition(ch["id"], "ending", actor=None, reason="end time passed before start",
                                  extra={"ended_at": ch["end_at"]})
        elif _ts(ch["start_at"]) is not None and now >= _ts(ch["start_at"]):
            challenges.transition(ch["id"], "open", actor=None, reason="start time")
        return
    if st in ("open", "paused"):
        if end is not None and now >= end:
            challenges.transition(ch["id"], "ending", actor=None, reason="end time",
                                  extra={"ended_at": ch["end_at"]})                      # L-11, L-28
            return
        if st == "open":
            _maybe_live_eval(ch, now)
        return
    if st == "ending":
        _maybe_start_final(ch, now)
        return
    if st == "final_running":
        _maybe_final_done(ch)


def _maybe_live_eval(ch: dict, now: float) -> None:
    s = challenges.settings_of(ch)
    anchor, x = grid(ch)
    last = _last_live(ch["id"])
    after = _ts(last["slot_utc"]) if last and last["slot_utc"] else None
    if last and last["slot_utc"] is None:                            # a "run now" eval: grid continues from it
        after = max(after or 0, _ts(last["created_at"]))
    skipped_key = f"last_skipped_slot:{ch['id']}"
    sk = db.get_setting(skipped_key)
    if sk is not None:
        after = max(after or 0, sk)
    slot = latest_due_slot(anchor, x, now, after)
    if slot is None:
        return
    end = _ts(ch["end_at"])
    if end is not None and slot >= end:
        return
    reason = None
    if db.get_setting("needs_calibration", False):
        reason = "calibration"                                       # O-42 / T-11: new machine, calibrate first
    elif not db.get_setting("sandbox_ok", False):
        reason = "sandbox_down"                                      # O-18: engine down / selftest failed: skip, never zeros
    elif disk.level() != "ok":
        reason = "disk_low"                                          # O-35: < 5 GB free
    elif machine.engine_disk_state() == "full":
        reason = "engine_disk_low"                                   # O-36: engine data-root < 2 GB after clean-up
    elif not in_hours(slot, s["eval_hours"], site_zone()):
        reason = "outside_hours"
    elif db.get_setting(_skip_flag_key(ch["id"]), False):
        reason = "teacher"
        db.set_setting(_skip_flag_key(ch["id"]), False)
    elif _running_eval(ch["id"]):
        reason = "busy"
    if reason:
        db.set_setting(skipped_key, slot)
        if reason != "outside_hours":
            audit.log("eval.skipped", object_kind="challenge", object_id=ch["id"], challenge_id=ch["id"],
                      after={"slot": clock.iso(slot), "reason": reason})
        return
    ev = evals.create_eval(ch, "live", slot_utc=clock.iso(slot))
    if ev is None:
        db.set_setting(skipped_key, slot)                            # no models / small pool: logged by create_eval


def _maybe_start_final(ch: dict, now: float) -> None:
    if _running_eval(ch["id"], "live") or _running_eval(ch["id"], "quick"):
        return                                                       # F-06
    ended = _ts(ch["ended_at"]) or _ts(ch["end_at"]) or now
    inflight = db.scalar("SELECT count(*) FROM commits WHERE challenge_id=? AND state IN "
                         "('requested','fetching','checking','load_test') AND requested_at < ?",
                         (ch["id"], clock.iso(ended)), 0)
    if inflight and now < ended + COMMIT_GRACE_S:
        return                                                       # C-14 / F-05
    with db.tx():
        db.run("UPDATE commits SET state='withdrawn', reason_code='after_end' WHERE challenge_id=? AND state IN "
               "('requested','fetching','checking','load_test')", (ch["id"],))
        db.run("UPDATE commits SET state='final' WHERE challenge_id=? AND state='active' AND entrant_id IN "
               "(SELECT id FROM entrants WHERE challenge_id=? AND kind<>'baseline')", (ch["id"], ch["id"]))
    ev = evals.create_eval(ch, "final", created_by="system")
    if ev is None:
        challenges.transition(ch["id"], "final_review", actor=None, reason="no final eval (no models or empty pool)")
        return
    challenges.transition(ch["id"], "final_running", actor=None, reason=f"final eval {ev['id']}")


def _maybe_final_done(ch: dict) -> None:
    ev = db.one("SELECT * FROM evals WHERE challenge_id=? AND kind='final' AND state<>'superseded' ORDER BY id DESC "
                "LIMIT 1", (ch["id"],))
    if ev is None:
        challenges.transition(ch["id"], "final_review", actor=None, reason="no final eval")
        return
    if ev["state"] in ("created", "running"):
        return
    # F-08: retry server-failed finals up to twice, then leave them for the teacher (finalize blocked).
    retried = 0
    for r in db.all("SELECT * FROM eval_results WHERE eval_id=? AND state='grey' AND category IN "
                    "('server','server_restart','scoring_error') AND excluded IS NULL", (ev["id"],)):
        tries = db.scalar("SELECT count(*) FROM jobs WHERE idem_key LIKE ?", (f"eval_run:{r['id']}%",), 0)
        if tries <= FINAL_RETRIES:
            db.run("UPDATE eval_results SET state='queued', category=NULL, finished_at=NULL WHERE id=?", (r["id"],))
            db.run("UPDATE evals SET state='running' WHERE id=?", (ev["id"],))
            jobs.enqueue("eval_run", f"eval_run:{r['id']}:retry{tries}", {"result_id": r["id"]}, lane="eval",
                         priority=evals.LANE_PRIORITY["final"])
            retried += 1
    if retried:
        return
    challenges.transition(ch["id"], "final_review", actor=None, reason="final eval finished")


def recover_dead_jobs() -> int:
    """O-22/L-29 while the hub runs: a worker that died (kill -9, crash, power) leaves its jobs 'running' with a lease
    that runs out ~2 min later. systemd restarts the hub within seconds - BEFORE the lease ends - so the start-up
    recovery alone never saw them, the eval stayed 'running' and every later slot was skipped as busy (found in the
    offline rehearsal). Checked every RECOVER_S: a dead eval job past its eval's deadline turns GREY 'server
    restart' (L-29) and the eval closes; any other dead job is re-queued (resume on the same images) or fails."""
    now = clock.iso()
    n = 0
    for j in db.all("SELECT * FROM jobs WHERE state='running' AND kind='eval_run' AND lease_until < ?", (now,)):
        rid = db.loads(j["payload"], {}).get("result_id")
        r = db.one("SELECT r.id, r.eval_id, e.deadline_at FROM eval_results r JOIN evals e ON e.id=r.eval_id "
                   "WHERE r.id=?", (rid,))
        if r and r["deadline_at"] and r["deadline_at"] < now:
            db.run("UPDATE eval_results SET state='grey', category='server_restart', finished_at=? WHERE id=? AND "
                   "state IN ('queued','running')", (now, r["id"]))
            db.run("UPDATE jobs SET state='cancelled', lease_until=NULL, finished_at=? WHERE id=? AND state='running'",
                   (now, j["id"]))
            evals.finish_if_complete(r["eval_id"])
            n += 1
    return n + jobs.recover_expired()


def recover_on_start() -> None:
    """O-22/L-29: close evals whose deadline passed while the hub was down."""
    recover_dead_jobs()
    now = clock.iso()
    for ev in db.all("SELECT * FROM evals WHERE state IN ('created','running') AND deadline_at < ?", (now,)):
        db.run("UPDATE eval_results SET state='grey', category='server_restart', finished_at=? WHERE eval_id=? AND "
               "state IN ('queued','running')", (now, ev["id"]))
        db.run("UPDATE jobs SET state='cancelled' WHERE kind='eval_run' AND state IN ('queued','running') AND "
               "idem_key IN (SELECT 'eval_run:' || id FROM eval_results WHERE eval_id=?)", (ev["id"],))
        evals.finish_if_complete(ev["id"])


JUMP_S = 120


def check_clock_jump(last_wall: float, last_mono: float, wall: float, mono: float) -> float | None:
    """L-26/L-27/O-49: wall time moved differently from monotonic time by more than 2 minutes → a clock jump.
    A forward jump that skips over a challenge's end time pauses that challenge and asks the teacher
    (instead of ending it early by accident). Returns the jump in seconds, or None."""
    delta = (wall - last_wall) - (mono - last_mono)
    if abs(delta) <= JUMP_S:
        return None
    audit.log("clock.jump", object_kind="clock", object_id="wall", after={"delta_s": round(delta, 1),
                                                                         "from": clock.iso(last_wall), "to": clock.iso(wall)})
    db.set_setting("clock_jump", {"at": clock.iso(wall), "delta_s": round(delta, 1)})
    if delta > 0:
        for ch in db.all("SELECT * FROM challenges WHERE state IN ('open','paused') AND end_at IS NOT NULL"):
            end = clock.to_ts(ch["end_at"])
            if last_wall < end <= wall:
                if ch["state"] == "open":
                    challenges.transition(ch["id"], "paused", actor=None, reason="clock_jump_past_end",
                                          extra={"paused_at": clock.iso(wall)})
                db.run("UPDATE challenges SET end_at=? WHERE id=?", (clock.iso(wall + 7 * 86400), ch["id"]))
                for t in db.all("SELECT id FROM users WHERE role='teacher' AND status='active'"):
                    db.insert("INSERT INTO notifications(user_id, kind, payload, created_at) VALUES(?,?,?,?)",
                              (t["id"], "clock_jump_paused", db.dumps({"challenge": ch["slug"],
                                                                        "old_end": ch["end_at"]}), clock.iso()))
    return delta


class Scheduler:
    def __init__(self, stop: threading.Event):
        self.stop = stop
        self.thread = threading.Thread(target=self._loop, daemon=True, name="scheduler")

    def start(self) -> None:
        try:
            recover_on_start()
        except Exception:
            log.exception("recover_on_start")
        self.thread.start()

    def _loop(self) -> None:
        last_wall, last_mono = clock.ts(), clock.monotonic()
        last_ping = last_mono
        last_disk = last_mono - ENGINE_DISK_S + 20.0                 # first engine-disk check ~20 s after start
        last_recover = last_mono
        while not self.stop.wait(TICK_S):
            try:
                wall, mono = clock.ts(), clock.monotonic()
                if mono - last_recover >= RECOVER_S:                 # O-22: jobs of a worker that died (fast restart)
                    last_recover = mono
                    recover_dead_jobs()
                if mono - last_ping >= ENGINE_PING_S:                # O-18: notice the engine going down / coming back
                    last_ping = mono
                    machine.check_engine()
                if mono - last_disk >= ENGINE_DISK_S:                # O-36: engine disk; frees space when low
                    last_disk = mono
                    machine.check_engine_disk()
                check_clock_jump(last_wall, last_mono, wall, mono)
                last_wall, last_mono = wall, mono
                tick()
            except Exception:
                log.exception("scheduler")
        db.close_thread()
