"""Which computer is this? (T-11, O-42, O-56)

A fingerprint of machine-id + CPU model + core count is stored in meta.machine_id. When the hub starts on a
different machine (after a USB move or a restore), latency numbers are no longer comparable: building latency
streaks reset to 0, settled exclusions stay (the teacher can re-check them), and live evals wait until the
teacher runs a calibration (Admin › Health › Calibrate) — the scheduler skips slots with reason "calibration".
"""
from __future__ import annotations

import hashlib
import os
import platform
from pathlib import Path

import logging
import statistics

from . import app_state, audit, clock, db

log = logging.getLogger("chub.machine")
RECAL_EVERY = 20            # O-56: recalibrate after this many finished live evals
DRIFT_ALERT = 0.15          # O-56: banner when the sandbox echo time drifted more than 15 % from the baseline


def fingerprint() -> str:
    parts = []
    for f in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        try:
            parts.append(Path(f).read_text().strip())
            break
        except OSError:
            continue
    cpu = ""
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    except OSError:
        cpu = platform.processor()
    parts += [cpu, str(os.cpu_count())]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:24]


def check_on_start() -> bool:
    """Returns True if the machine changed (and marks calibration as needed)."""
    fp = fingerprint()
    r = db.one("SELECT value FROM meta WHERE key='machine_id'")
    if r is None:
        db.run("INSERT INTO meta(key, value) VALUES('machine_id', ?)", (fp,))
        return False
    if r["value"] == fp:
        return False
    with db.tx():
        db.run("UPDATE meta SET value=? WHERE key='machine_id'", (fp,))
        db.run("UPDATE streaks SET count=0, updated_at=? WHERE settled=0", (clock.iso(),))
        db.set_setting("needs_calibration", True)
        db.set_setting("sandbox_ok", False)
        audit.log("machine.changed", object_kind="machine", object_id=fp, before={"machine_id": r["value"]},
                  after={"machine_id": fp})
    return True


# ------------------------------------------------------------------------------------------- engine (O-18)
def check_engine() -> bool | None:
    """O-18: ping the container engine and keep `sandbox_ok` honest. Engine down → sandbox_ok=false ("Sandbox down"
    banner, live evals skipped). Engine back → sandbox_ok restored, but only if the engine outage was what closed it
    (a failed selftest stays closed until the teacher calibrates). Returns the ping result, None if it cannot ping."""
    try:
        ping = getattr(app_state.engine(), "ping", None)
        alive = bool(ping()) if ping else None
    except Exception:
        log.exception("engine ping")
        alive = False
    if alive is None:
        return None
    ok_now = bool(db.get_setting("sandbox_ok", False))
    if not alive and ok_now:
        db.set_setting("sandbox_ok", False)
        db.set_setting("sandbox_engine_down", True)
        audit.log("machine.engine_down", object_kind="machine", object_id="engine")
    elif alive and db.get_setting("sandbox_engine_down", False):
        db.set_setting("sandbox_engine_down", False)
        if not ok_now:
            db.set_setting("sandbox_ok", True)
            audit.log("machine.engine_back", object_kind="machine", object_id="engine")
    return alive


# ------------------------------------------------------------------------------------------- engine disk (O-36)
ENGINE_LOW_BYTES = 5 * 10 ** 9          # below: clean up finished sandbox containers + unused image layers, alert
ENGINE_FULL_BYTES = 2 * 10 ** 9         # below (after the clean-up): live evals pause (skip reason engine_disk_low)


def engine_disk_state() -> str:
    """'ok', 'low' or 'full' from the last check (O-36). Unknown counts as ok: never block on a guess."""
    return (db.get_setting("engine_disk", None) or {}).get("state", "ok")


def check_engine_disk() -> str:
    """O-36: measure the engine's data-root; under 5 GB first free space safely (Engine.prune_space), then record
    the state for the scheduler (skip under 2 GB), the Home alert and the Health page. State changes are audited."""
    eng = app_state.engine()
    free_fn = getattr(eng, "data_root_free", None)
    if free_fn is None:
        return engine_disk_state()
    try:
        free = free_fn()
        pruned = 0
        if free is not None and free < ENGINE_LOW_BYTES:
            pruned = eng.prune_space()
            free = free_fn()
    except Exception:
        log.exception("engine disk check")
        return engine_disk_state()
    if free is None:
        return engine_disk_state()
    state = "ok" if free >= ENGINE_LOW_BYTES else "low" if free >= ENGINE_FULL_BYTES else "full"
    prev = engine_disk_state()
    db.set_setting("engine_disk", {"state": state, "free_gb": round(free / 1e9, 1), "at": clock.iso(),
                                   "pruned": pruned})
    if state != prev:
        audit.log(f"machine.engine_disk_{state}", object_kind="machine", object_id="engine",
                  before={"state": prev}, after={"state": state, "free_gb": round(free / 1e9, 1), "pruned": pruned})
    return state


# ------------------------------------------------------------------------------------------- drift (O-56)
def finished_live_evals() -> int:
    return db.scalar("SELECT count(*) FROM evals WHERE kind='live' AND state IN ('done','partial','not_counted')", (), 0)


def echo_drift() -> float | None:
    """Relative change of the sandbox echo overhead in the latest finished live eval against the calibrated baseline
    (0.2 = 20 % slower). None when there is no baseline or no measurement yet."""
    base = db.get_setting("echo_baseline_ms")
    if not base:
        return None
    ev = db.one("SELECT id FROM evals WHERE kind='live' AND state IN ('done','partial') ORDER BY id DESC LIMIT 1")
    if ev is None:
        return None
    ms = [r["echo_ms"] for r in db.all("SELECT echo_ms FROM eval_results WHERE eval_id=? AND echo_ms IS NOT NULL",
                                       (ev["id"],))]
    return (statistics.median(ms) - base) / base if ms else None


def drift_alert() -> dict | None:
    d = echo_drift()
    return {"kind": "echo_drift", "percent": round(d * 100, 1)} if d is not None and d > DRIFT_ALERT else None


def recalibrate_if_due(cfg) -> bool:
    """O-56: every 20 finished live evals run the calibration again (new echo baseline). Never while an eval runs."""
    done = finished_live_evals()
    if done - int(db.get_setting("recal_at_eval_count", 0)) < RECAL_EVERY:
        return False
    if db.scalar("SELECT count(*) FROM evals WHERE state IN ('created','running')", (), 0) or \
            db.scalar("SELECT count(*) FROM jobs WHERE kind='eval_run' AND state='running'", (), 0):
        return False
    db.set_setting("recal_at_eval_count", done)             # even a failed attempt waits for the next 20
    from . import ops
    try:
        res = ops.selftest(cfg, calibrate=True)
        audit.log("machine.recalibrate", object_kind="machine", object_id="selftest", after={"ok": bool(res.get("ok"))})
    except Exception:
        log.exception("recalibration")
    return True
