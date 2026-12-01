"""Durable job queue in SQLite (Appendix B "Job", O-22, L-29, L-30).

* `enqueue(kind, idem_key, payload)` is idempotent: the same idem_key never creates a second job (C-04, V-13).
* Workers lease a job (`lease_until`) and heartbeat while running. A lease that expires (crash, power loss)
  is re-queued if attempts remain, else failed with category "server" — callers turn that into GREY.
* Lanes keep slow work from starving quick work: "eval" (final > live), "check" (fetch/check/load test),
  "quick" (preflight, quick check), "default" (imports, rescore, prelabel).
* Handlers are registered with @handler(kind). A handler returns a JSON-able result or raises JobError
  (permanent failure, no retry) / any other exception (retry while attempts < max_attempts).

Long work must not hold a DB transaction (O-37): handlers write results in short transactions.
"""
from __future__ import annotations

import logging
import socket
import threading
import traceback
from typing import Any, Callable

from . import clock, db

log = logging.getLogger("chub.jobs")
LEASE_S = 120
HEARTBEAT_S = 15
_handlers: dict[str, Callable[[dict, "Job"], Any]] = {}
_kind_lane: dict[str, str] = {}


class JobError(Exception):
    """Permanent failure: do not retry."""


class Job:
    def __init__(self, row: dict, worker: str):
        self.id = row["id"]
        self.kind = row["kind"]
        self.payload = db.loads(row["payload"], {})
        self.attempt = row["attempt"]
        self.worker = worker

    def heartbeat(self) -> None:
        now = clock.ts()
        db.run("UPDATE jobs SET heartbeat_at=?, lease_until=? WHERE id=? AND worker=?",
               (clock.iso(now), clock.iso(now + LEASE_S), self.id, self.worker))

    def cancelled(self) -> bool:
        return db.scalar("SELECT state FROM jobs WHERE id=?", (self.id,)) == "cancelled"


def handler(kind: str, lane: str = "default"):
    def deco(fn):
        _handlers[kind] = fn
        _kind_lane[kind] = lane
        return fn
    return deco


def enqueue(kind: str, idem_key: str, payload: dict | None = None, *, priority: int = 50, lane: str | None = None,
            max_attempts: int = 2, not_before: float | None = None) -> int:
    """Insert a job unless one with this idem_key exists; returns the job id either way."""
    lane = lane or _kind_lane.get(kind, "default")
    with db.tx() as c:
        row = c.execute("SELECT id FROM jobs WHERE idem_key=?", (idem_key,)).fetchone()
        if row:
            return row[0]
        return c.execute(
            "INSERT INTO jobs(kind, idem_key, payload, state, lane, priority, max_attempts, not_before, created_at)"
            " VALUES(?,?,?,?,?,?,?,?,?)",
            (kind, idem_key, db.dumps(payload or {}), "queued", lane, priority, max_attempts,
             clock.iso(not_before) if not_before else None, clock.iso())).lastrowid


def cancel(idem_key: str) -> bool:
    return db.run("UPDATE jobs SET state='cancelled', finished_at=? WHERE idem_key=? AND state IN ('queued','leased',"
                  "'running')", (clock.iso(), idem_key)) > 0


def state_of(idem_key: str) -> dict | None:
    r = db.one("SELECT * FROM jobs WHERE idem_key=?", (idem_key,))
    return dict(r) if r else None


def lease(lanes: tuple[str, ...], worker: str) -> Job | None:
    """Atomically take the best queued job in these lanes (priority asc = more urgent, then FIFO)."""
    now = clock.ts()
    q = ",".join("?" * len(lanes))
    with db.tx() as c:
        row = c.execute(
            f"SELECT * FROM jobs WHERE state='queued' AND lane IN ({q}) AND (not_before IS NULL OR not_before<=?)"
            f" ORDER BY priority, id LIMIT 1", (*lanes, clock.iso(now))).fetchone()
        if row is None:
            return None
        c.execute("UPDATE jobs SET state='running', worker=?, attempt=attempt+1, lease_until=?, heartbeat_at=?,"
                  " started_at=COALESCE(started_at, ?) WHERE id=?",
                  (worker, clock.iso(now + LEASE_S), clock.iso(now), clock.iso(now), row["id"]))
        row = c.execute("SELECT * FROM jobs WHERE id=?", (row["id"],)).fetchone()
    return Job(dict(row), worker)


def finish(job: Job, result: Any = None) -> None:
    db.run("UPDATE jobs SET state='done', result=?, finished_at=?, lease_until=NULL WHERE id=? AND state='running'",
           (db.dumps(result), clock.iso(), job.id))


def fail(job: Job, error: str, *, retry: bool) -> None:
    row = db.one("SELECT attempt, max_attempts FROM jobs WHERE id=?", (job.id,))
    if retry and row and row["attempt"] < row["max_attempts"]:
        db.run("UPDATE jobs SET state='queued', error=?, worker=NULL, lease_until=NULL WHERE id=? AND state='running'",
               (error[:2000], job.id))
    else:
        db.run("UPDATE jobs SET state='failed', error=?, finished_at=?, lease_until=NULL WHERE id=? AND state='running'",
               (error[:2000], clock.iso(), job.id))
        on_failed = _failure_hooks.get(job.kind)
        if on_failed:
            try:
                on_failed(job.payload, error)
            except Exception:
                log.exception("failure hook for %s", job.kind)


_failure_hooks: dict[str, Callable[[dict, str], None]] = {}


def on_final_failure(kind: str):
    """Register a callback run when a job fails for good (e.g. mark an eval result GREY 'server')."""
    def deco(fn):
        _failure_hooks[kind] = fn
        return fn
    return deco


def recover_expired() -> int:
    """Re-queue or fail jobs whose lease expired (worker died). Called at start and periodically (O-22)."""
    now = clock.iso()
    rows = db.all("SELECT * FROM jobs WHERE state='running' AND lease_until < ?", (now,))
    n = 0
    for r in rows:
        j = Job(dict(r), r["worker"] or "?")
        fail(j, "lease expired (server restart or crash)", retry=True)
        n += 1
    return n


def run_one(job: Job) -> None:
    fn = _handlers.get(job.kind)
    if fn is None:
        fail(job, f"no handler for {job.kind}", retry=False)
        return
    stop = threading.Event()

    def beat():
        while not stop.wait(HEARTBEAT_S):
            try:
                job.heartbeat()
            except Exception:
                log.exception("heartbeat")
        db.close_thread()
    t = threading.Thread(target=beat, daemon=True, name=f"hb-{job.id}")
    t.start()
    try:
        result = fn(job.payload, job)
        finish(job, result)
    except JobError as e:
        fail(job, str(e), retry=False)
    except Exception as e:
        log.warning("job %s %s failed: %s", job.id, job.kind, e)
        fail(job, f"{type(e).__name__}: {e}\n{traceback.format_exc(limit=5)}", retry=True)
    finally:
        stop.set()
        t.join(timeout=2)


class WorkerPool:
    """N threads per lane group. `slots` limits concurrent sandbox runs (one slot = one core set)."""

    def __init__(self, lanes_workers: list[tuple[tuple[str, ...], int]], stop: threading.Event):
        self.lanes_workers = lanes_workers
        self.stop = stop
        self.threads: list[threading.Thread] = []
        self.name = socket.gethostname()

    def start(self) -> None:
        recover_expired()
        for lanes, n in self.lanes_workers:
            for i in range(n):
                t = threading.Thread(target=self._loop, args=(lanes, f"{self.name}:{'+'.join(lanes)}:{i}"),
                                     daemon=True, name=f"worker-{'+'.join(lanes)}-{i}")
                t.start()
                self.threads.append(t)

    def _loop(self, lanes: tuple[str, ...], worker: str) -> None:
        idle = 0.2
        while not self.stop.is_set():
            try:
                job = lease(lanes, worker)
                if job is None:
                    self.stop.wait(idle)
                    idle = min(idle * 1.5, 2.0)
                    continue
                idle = 0.2
                run_one(job)
            except Exception:
                log.exception("worker loop")
                self.stop.wait(2)
        db.close_thread()

    def join(self, timeout: float = 5) -> None:
        for t in self.threads:
            t.join(timeout=timeout)
