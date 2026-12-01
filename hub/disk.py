"""Free-space guard for the data folder (O-35).

  < 5 GB free   uploads refused (507 `disk_low`) and live evals skipped (reason `disk_low`)
  < 1 GB free   read-only: every write request is refused (507 `disk_full`), reading and sign-in still work
Everything asks `free_bytes()`, which calls `shutil.disk_usage` each time, so tests can monkeypatch it.
"""
from __future__ import annotations

import shutil

LOW_BYTES = 5 * 10 ** 9
READONLY_BYTES = 1 * 10 ** 9


def free_bytes() -> int | None:
    """Free bytes on the data folder's disk, or None before the app has started (no guard then)."""
    from . import app_state
    try:
        folder = app_state.cfg().data_dir
    except RuntimeError:
        return None
    try:
        return shutil.disk_usage(folder).free
    except OSError:
        return None


def level() -> str:
    """'ok', 'low' (< 5 GB) or 'readonly' (< 1 GB)."""
    free = free_bytes()
    if free is None or free >= LOW_BYTES:
        return "ok"
    return "readonly" if free < READONLY_BYTES else "low"
