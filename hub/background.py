"""Background threads started with the web app (scheduler, job workers, repo watch, housekeeping).

Each service registers itself here as it is built; `start()` launches daemon threads that stop when
app.state.stop is set.
"""
from __future__ import annotations

import logging
import threading

from . import db, security, users

log = logging.getLogger("chub.bg")


def _housekeeping(app) -> None:
    stop = app.state.stop
    while not stop.wait(3600):
        try:
            security.purge_expired()
            users.purge_stale()
        except Exception:
            log.exception("housekeeping")
        finally:
            db.close_thread()


def start(app) -> None:
    app.state.threads = []
    t = threading.Thread(target=_housekeeping, args=(app,), daemon=True, name="housekeeping")
    t.start()
    app.state.threads.append(t)


def stop(app) -> None:
    for t in getattr(app.state, "threads", []):
        t.join(timeout=5)
