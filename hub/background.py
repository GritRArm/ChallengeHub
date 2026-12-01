"""Background services started with the web app.

  housekeeping  hourly: expired sessions, stale sign-ups, tmp files
  job workers   per lane: eval (sandbox runs; one worker per free core slot), check (fetch/check/load test),
                quick (preflight / quick checks), default (imports, rescore, pre-labels)
  scheduler     every 2 s: challenge states, eval slots, finals (hub/scheduler.py)
  repo watch    every 5 min: Gogs branch heads, first-seen records (hub/watch.py, when configured)
All threads stop when app.state.stop is set.
"""
from __future__ import annotations

import logging
import threading

from . import db, jobs, runslots, security, users

log = logging.getLogger("chub.bg")


def _housekeeping(app) -> None:
    """Hourly cleanup: sessions, stale sign-ups (P-20), GT tmp files (D-31), quarantined/rejected uploads after
    30 days (V-11), unsent chat photos after a day (H-33), and resume of imports interrupted by a restart (D-30)."""
    stop = app.state.stop
    first = True
    while first or not stop.wait(3600):
        first = False
        try:
            security.purge_expired()
            users.purge_stale()
            from .gt import store as gt_store, yolo_io
            gt_store.clean_tmp(app.state.cfg.path("tmp"))
            gt_store.purge_expired(app.state.blobs)
            from . import channel
            channel.purge_pending_photos()                     # H-33: chat photos never sent, after a day
            for imp in yolo_io.stuck_imports():
                try:
                    yolo_io.commit(imp, None, cfg=app.state.cfg, blobs=app.state.blobs, actor=None)
                except Exception:
                    log.exception("resume import %s", imp)
        except Exception:
            log.exception("housekeeping")
        finally:
            db.close_thread()


def _register_handlers() -> None:
    """Importing a module registers its @jobs.handler functions."""
    import importlib
    for name in ("evals", "commits", "integrity", "gt.jobs", "watch"):
        try:
            importlib.import_module(f"hub.{name}")
        except ModuleNotFoundError as e:
            if e.name != f"hub.{name}":
                raise


def start(app) -> None:
    app.state.threads = []
    from . import machine
    if machine.check_on_start():
        log.warning("This is a different computer than before: run Admin › Health › Calibrate before evals.")
    _register_handlers()
    t = threading.Thread(target=_housekeeping, args=(app,), daemon=True, name="housekeeping")
    t.start()
    app.state.threads.append(t)
    per_run = int(db.get_setting("default_cores_per_run", 2))
    eval_workers = runslots.allocator().capacity(per_run)
    pool = jobs.WorkerPool([(("eval",), eval_workers), (("check",), 2), (("quick",), 1), (("default",), 2)],
                           app.state.stop)
    pool.start()
    app.state.pool = pool
    from .scheduler import Scheduler
    sch = Scheduler(app.state.stop)
    sch.start()
    app.state.threads.append(sch.thread)
    try:
        from . import watch
        if hasattr(watch, "start"):
            app.state.threads += watch.start(app.state.stop) or []
    except ImportError:
        pass
    log.info("background: %d eval workers, scheduler running", eval_workers)


def stop(app) -> None:
    pool = getattr(app.state, "pool", None)
    if pool:
        pool.join(timeout=5)
    for t in getattr(app.state, "threads", []):
        t.join(timeout=5)
