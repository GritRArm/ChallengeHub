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

from . import audit, clock, db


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
