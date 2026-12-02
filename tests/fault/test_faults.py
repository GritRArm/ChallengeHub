"""Fault tests for the Operations rules O-18 O-19 O-20 O-22 O-23 O-24 O-25 O-35 O-36 O-37 O-38 O-56.

Real faults where practical: the hub runs as a subprocess (`python -m hub serve`) on a free port with a temp data
folder; processes are killed with SIGKILL; a SQLite file is corrupted on disk; a write lock is held by another
connection; the disk-usage function is patched; a container really runs out of memory (docker, skipped without it).
Each test checks the rule exactly as written in docs/edge-cases.md.
"""
from __future__ import annotations

import dataclasses
import http.client
import json
import os
import re
import shutil
import signal
import socket
import sqlite3
import stat
import subprocess
import sys
import threading
import time
import uuid
from collections import namedtuple
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from hub import app_state, challenges, clock, config, db, evals, jobs, machine, ops, scheduler
from hub.app import create_app
from hub.blobs import BlobStore
from hub.sandbox import Engine, Limits, driver, run_snapshot
from hub.sandbox.engine import RunSpec
# fixtures from the API suite (fresh data folder + app + fake clock + eval world), reused as they are
from tests.api.conftest import app, cfg, client, fake_clock, new_client, setup_teacher  # noqa: F401
from tests.api.test_eval_cycle import drain, world  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
REAL_RUN_SNAPSHOT = driver.run_snapshot              # captured before any test patches it
UNITS = ROOT / "bundle" / "linux" / "systemd"
GB = 10 ** 9


# ======================================================================================== subprocess helpers
def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    assert port not in (8090, 8091)
    return port


def hub_env(home: Path, **extra) -> dict:
    env = dict(os.environ, CHUB_HOME=str(home), PYTHONUNBUFFERED="1")
    env.pop("CHUB_DATA", None)
    env.update({k: str(v) for k, v in extra.items()})
    return env


def prepare_data(data: Path, port: int, **engine_kw) -> Path:
    """A data folder whose config.toml listens on 127.0.0.1:<port> (never the real ports)."""
    c = config.load(data)
    config.set_value(c, "server", "host", "127.0.0.1")
    config.set_value(c, "server", "port", port)
    for k, v in engine_kw.items():
        config.set_value(c, "engine", k, v)
    return data


def cli(data: Path, home: Path, *args, timeout=60, **env) -> subprocess.CompletedProcess:
    return subprocess.run([PY, "-m", "hub", "--data", str(data), *args], cwd=ROOT, env=hub_env(home, **env),
                          capture_output=True, text=True, timeout=timeout)


def http_call(port: int, method: str, path: str, body=None, cookie: str | None = None, timeout=10):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        headers = {"X-CHUB": "1"} if method != "GET" else {}
        if cookie:
            headers["Cookie"] = cookie
        data = None
        if body is not None:
            data = json.dumps(body)
            headers["Content-Type"] = "application/json"
        c.request(method, path, body=data, headers=headers)
        r = c.getresponse()
        raw = r.read()
        cookies = "; ".join(h.split(";")[0] for k, h in r.getheaders() if k.lower() == "set-cookie")
        try:
            js = json.loads(raw)
        except ValueError:
            js = None
        return r.status, js, cookies
    finally:
        c.close()


class Hub:
    """One `python -m hub serve` subprocess; stdout/stderr go to files so a full pipe can never block it."""

    def __init__(self, data: Path, home: Path, port: int, tmp: Path, **env):
        self.data, self.home, self.port = data, home, port
        self.out = tmp / f"hub-{uuid.uuid4().hex[:6]}.log"
        self.f = open(self.out, "wb")
        self.proc = subprocess.Popen([PY, "-m", "hub", "--data", str(data), "serve"], cwd=ROOT,
                                     env=hub_env(home, **env), stdout=self.f, stderr=subprocess.STDOUT)

    def log(self) -> str:
        self.f.flush()
        return self.out.read_text(errors="replace")

    def up(self) -> bool:
        try:
            return http_call(self.port, "GET", "/api/health", timeout=2)[0] == 200
        except OSError:
            return False

    def wait_up(self, timeout=40) -> None:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self.proc.poll() is not None:
                raise AssertionError(f"the hub exited with {self.proc.returncode}:\n{self.log()}")
            if self.up():
                return
            time.sleep(0.15)
        raise AssertionError(f"the hub did not come up:\n{self.log()}")

    def wait_up_or_exit(self, timeout=20) -> str:
        """'up' or 'exited' — whichever happens first (a refusing hub must exit, a healthy one must serve)."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self.proc.poll() is not None:
                return "exited"
            if self.up():
                return "up"
            time.sleep(0.15)
        return "neither"

    def kill9(self) -> None:
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGKILL)
        self.proc.wait(timeout=20)

    def stop(self) -> None:
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGTERM)
            try:
                self.proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=20)
        self.f.close()


@pytest.fixture
def hubs(tmp_path):
    made: list[Hub] = []

    def start(data, home, port, **env) -> Hub:
        h = Hub(data, home, port, tmp_path, **env)
        made.append(h)
        return h
    yield start
    for h in made:
        with_suppress = h.proc.poll() is None
        if with_suppress:
            h.proc.kill()
            h.proc.wait(timeout=20)
        h.f.close()


def create_teacher_http(hub: Hub, username="teacher1", password="Correct-Horse-9") -> str:
    code = (hub.data / "SETUP_CODE.txt").read_text().strip().splitlines()[-1].strip()
    st, js, cookie = http_call(hub.port, "POST", "/api/setup", {
        "code": code, "username": username, "password": password, "name": "Ms Lee", "nickname": "MsLee"})
    assert st == 200, js
    return cookie


# ======================================================================================== a ready-made world
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """A data folder (+ CHUB_HOME) with a teacher and one backup, made by a real hub. Tests copy it."""
    base = tmp_path_factory.mktemp("built")
    data, home = base / "data", base / "home"
    home.mkdir()
    port = free_port()
    prepare_data(data, port)
    hub = Hub(data, home, port, base)
    try:
        hub.wait_up()
        create_teacher_http(hub)
        r = cli(data, home, "backup", str(home / "backups"))
        assert r.returncode == 0, r.stderr
    finally:
        hub.stop()
    assert list((home / "backups").glob("*.chubbak"))
    return base


def clone(built: Path, tmp_path: Path) -> tuple[Path, Path, int]:
    dst = tmp_path / "w"
    shutil.copytree(built, dst, symlinks=True)
    port = free_port()
    prepare_data(dst / "data", port)
    return dst / "data", dst / "home", port


# ======================================================================================== O-18 start order
def test_O18_unit_orders_hub_after_engine_but_does_not_require_it():
    unit = (UNITS / "challenge-hub.service").read_text()
    after = " ".join(re.findall(r"^After=(.*)$", unit, re.M)).split()
    assert "chub-engine.service" in after                                  # engine first
    assert re.search(r"^Wants=.*chub-engine\.service", unit, re.M)         # pulled in, but ...
    assert not re.search(r"^(Requires|BindsTo|PartOf)=.*chub-engine", unit, re.M)   # ... engine down never blocks the hub


def test_O18_engine_down_hub_starts_and_shows_sandbox_banner(tmp_path, hubs):
    home = tmp_path / "home"
    home.mkdir()
    port = free_port()
    data = prepare_data(tmp_path / "data", port, docker="/nonexistent/docker-for-O18")
    hub = hubs(data, home, port)
    hub.wait_up()                                                         # the hub starts although the engine is down
    cookie = create_teacher_http(hub)
    st, js, _ = http_call(port, "GET", "/api/admin/health", cookie=cookie)
    assert st == 200 and js["engine_ok"] is False
    st, js, _ = http_call(port, "GET", "/api/home", cookie=cookie)
    assert st == 200 and any(a["kind"] == "sandbox_not_ready" for a in js["alerts"])


def test_O18_engine_down_banner_even_if_last_run_was_fine(tmp_path, hubs):
    home = tmp_path / "home"
    home.mkdir()
    port = free_port()
    data = prepare_data(tmp_path / "data", port, docker="/nonexistent/docker-for-O18")
    assert cli(data, home, "setup-code").returncode == 0                   # creates the database
    c = sqlite3.connect(data / "hub.sqlite")
    c.execute("INSERT INTO settings(key, value) VALUES('sandbox_ok', 'true')")      # the engine was fine yesterday
    c.commit()
    c.close()
    hub = hubs(data, home, port)
    hub.wait_up()
    cookie = create_teacher_http(hub)
    st, js, _ = http_call(port, "GET", "/api/home", cookie=cookie)
    assert st == 200 and any(a["kind"] == "sandbox_not_ready" for a in js["alerts"])


def test_O18_engine_down_evals_are_skipped_never_zeros(world, fake_clock, monkeypatch):
    monkeypatch.setattr(driver, "run_snapshot", REAL_RUN_SNAPSHOT)
    app_state.set_engine(Engine(docker_bin="/nonexistent/docker-for-O18"))
    db.set_setting("sandbox_ok", False)                                    # what the hub holds while the engine is down
    fake_clock.advance(15 * 60)                                            # first slot is due
    scheduler.tick()
    drain()
    assert db.scalar("SELECT count(*) FROM evals") == 0                    # skipped, not run
    assert db.scalar("SELECT count(*) FROM eval_scores") == 0              # and never a zero score


def test_O18_engine_back_reopens_the_sandbox_only_if_the_outage_closed_it(cfg, monkeypatch):
    db.init(cfg.db_path)
    state = {"alive": False}

    class E:
        def ping(self):
            return state["alive"]
    app_state.init(cfg, None, E())
    db.set_setting("sandbox_ok", True)
    assert machine.check_engine() is False and db.get_setting("sandbox_ok") is False
    state["alive"] = True
    assert machine.check_engine() is True and db.get_setting("sandbox_ok") is True
    db.set_setting("sandbox_ok", False)                                    # closed by a failed selftest, not by the engine
    assert machine.check_engine() is True and db.get_setting("sandbox_ok") is False
    db.close_thread()


# ======================================================================================== O-19 config error
BAD_CONFIGS = {
    "toml_syntax": "[server\nport = 1\n",
    "port_not_a_number": '[server]\nport = "abc"\n',
    "port_out_of_range": "[server]\nport = 70000\n",
    "log_level": '[server]\nlog_level = "loud"\n',
    "gogs_url": '[gogs]\nbase_url = "ftp://somewhere"\n',
    "cores_not_a_list": "[engine]\neval_cores = 3\n",
}


@pytest.mark.parametrize("name", sorted(BAD_CONFIGS))
def test_O19_config_error_exits_3_with_a_message(name, tmp_path):
    data, home = tmp_path / "data", tmp_path / "home"
    data.mkdir()
    home.mkdir()
    (data / "config.toml").write_text(BAD_CONFIGS[name])
    cp = cli(data, home, "serve", timeout=30)
    assert cp.returncode == 3, cp.stderr
    assert "Configuration error" in cp.stderr and "Traceback" not in cp.stderr


def test_O19_systemd_does_not_restart_after_exit_3():
    unit = (UNITS / "challenge-hub.service").read_text()
    assert re.search(r"^Restart=on-failure", unit, re.M)
    prevent = " ".join(re.findall(r"^RestartPreventExitStatus=(.*)$", unit, re.M)).split()
    assert "3" in prevent


def test_O19_supervisor_script_does_not_restart_after_exit_3(tmp_path):
    """The no-systemd supervisor (CHUB_SUPERVISE=1) must stop at exit 3 instead of looping every 3 s."""
    home = tmp_path / "chubhome"
    (home / "current" / "python" / "bin").mkdir(parents=True)
    py3 = home / "current" / "python" / "bin" / "python3"
    py3.write_text(f'#!/bin/sh\nexec "{PY}" "$@"\n')
    py3.chmod(py3.stat().st_mode | stat.S_IXUSR)
    (home / "current" / "app").symlink_to(ROOT)
    (home / "home").mkdir()
    (home / "data").mkdir()
    (home / "data" / "config.toml").write_text(BAD_CONFIGS["port_out_of_range"])
    t0 = time.monotonic()
    cp = subprocess.run(["bash", str(ROOT / "bundle" / "linux" / "bin" / "chub-hub-run"), "serve"],
                        env=dict(os.environ, CHUB_HOME=str(home), CHUB_SUPERVISE="1"),
                        capture_output=True, text=True, timeout=30)
    assert cp.returncode == 3, cp.stderr
    assert cp.stderr.count("Configuration error") == 1 and "restarting" not in cp.stderr
    assert time.monotonic() - t0 < 20


# ======================================================================================== O-20 two hubs
def test_O20_second_hub_on_same_data_exits(tmp_path, hubs):
    home = tmp_path / "home"
    home.mkdir()
    port = free_port()
    data = prepare_data(tmp_path / "data", port)
    first = hubs(data, home, port)
    first.wait_up()
    cp = cli(data, home, "serve", timeout=30)
    assert cp.returncode == 4
    assert "already running" in cp.stderr and "Traceback" not in cp.stderr
    assert first.proc.poll() is None and first.up()                       # the first hub is untouched


def test_O20_second_hub_with_another_port_also_exits(tmp_path, hubs):
    """The lock belongs to the data folder, not to the port."""
    home = tmp_path / "home"
    home.mkdir()
    port = free_port()
    data = prepare_data(tmp_path / "data", port)
    first = hubs(data, home, port)
    first.wait_up()
    other = tmp_path / "data-view"                        # same folder through another path
    other.symlink_to(data, target_is_directory=True)
    cp = cli(other, home, "serve", timeout=30)
    assert cp.returncode == 4 and "already running" in cp.stderr


def test_O20_lock_is_released_when_the_first_hub_is_killed(tmp_path, hubs):
    home = tmp_path / "home"
    home.mkdir()
    port = free_port()
    data = prepare_data(tmp_path / "data", port)
    first = hubs(data, home, port)
    first.wait_up()
    first.kill9()                                                          # no clean shutdown: lock file stays on disk
    assert (data / "hub.lock").exists()
    second = hubs(data, home, port)                                        # a stale lock must not lock the school out
    second.wait_up()


# ======================================================================================== O-22 reboot during an eval
CHILD_LEASE = """
import sys, time
from hub import clock, db, jobs
clock.use(clock.FakeClock(float(sys.argv[2])))
db.init(sys.argv[1])
j = jobs.lease(("eval",), "child-worker")
print("leased", j.id if j else None, flush=True)
time.sleep(600)
"""


def crash_while_leased(cfg_, fake_clock) -> int:
    """A separate process takes one eval job (a lease) and is killed with SIGKILL = a reboot mid-eval."""
    p = subprocess.Popen([PY, "-c", CHILD_LEASE, str(cfg_.db_path), str(clock.ts())], cwd=ROOT,
                         stdout=subprocess.PIPE, text=True)
    try:
        line = p.stdout.readline().split()
        assert line[:1] == ["leased"] and line[1] != "None", line
        job_id = int(line[1])
    finally:
        p.kill()
        p.wait(timeout=20)
    return job_id


def result_of_job(job_id: int):
    payload = db.loads(db.scalar("SELECT payload FROM jobs WHERE id=?", (job_id,)))
    return db.one("SELECT * FROM eval_results WHERE id=?", (payload["result_id"],))


def test_O22_reboot_during_eval_resumes_the_job(world, cfg, fake_clock):
    fake_clock.advance(15 * 60)
    scheduler.tick()
    ev = db.one("SELECT * FROM evals WHERE kind='live'")
    job_id = crash_while_leased(cfg, fake_clock)
    assert db.scalar("SELECT state FROM jobs WHERE id=?", (job_id,)) == "running"
    fake_clock.advance(130)                                                # the lease (120 s) is over after the reboot
    scheduler.recover_on_start()                                           # what a start does
    assert db.scalar("SELECT state FROM jobs WHERE id=?", (job_id,)) == "queued"      # resume
    drain()
    r = result_of_job(job_id)
    assert r["state"] in ("ok", "own_fail") and r["category"] != "server"
    assert db.scalar("SELECT state FROM evals WHERE id=?", (ev["id"],)) in ("done", "partial")


def test_O22_fast_restart_with_a_valid_lease_is_recovered_by_the_running_hub(world, cfg, fake_clock):
    """Found in the offline rehearsal: systemd restarts the hub ~3 s after kill -9, while the dead worker's lease is
    still valid, so the start-up recovery sees nothing. The running hub's sweep must pick the job up later."""
    fake_clock.advance(15 * 60)
    scheduler.tick()
    ev = db.one("SELECT * FROM evals WHERE kind='live'")
    job_id = crash_while_leased(cfg, fake_clock)
    fake_clock.advance(3)                                                  # restarted 3 s later: lease still valid
    scheduler.recover_on_start()
    assert db.scalar("SELECT state FROM jobs WHERE id=?", (job_id,)) == "running"
    fake_clock.advance(130)                                                # the lease runs out while the hub runs
    scheduler.recover_dead_jobs()                                          # the 30 s sweep
    assert db.scalar("SELECT state FROM jobs WHERE id=?", (job_id,)) == "queued"      # resume on the same images
    drain()
    r = result_of_job(job_id)
    assert r["state"] in ("ok", "own_fail") and r["category"] != "server"
    assert db.scalar("SELECT state FROM evals WHERE id=?", (ev["id"],)) in ("done", "partial")


def test_L29_fast_restart_past_the_deadline_goes_grey_and_the_next_slot_runs(world, cfg, fake_clock):
    fake_clock.advance(15 * 60)
    scheduler.tick()
    ev = db.one("SELECT * FROM evals WHERE kind='live'")
    job_id = crash_while_leased(cfg, fake_clock)
    fake_clock.advance(3)
    scheduler.recover_on_start()
    drain()                                                                # the other models finish
    fake_clock.set(clock.to_ts(ev["deadline_at"]) + 5)                     # the dead job's lease and the deadline pass
    scheduler.recover_dead_jobs()
    r = result_of_job(job_id)
    assert (r["state"], r["category"]) == ("grey", "server_restart")
    assert db.scalar("SELECT state FROM evals WHERE id=?", (ev["id"],)) in ("done", "partial")
    n0 = db.scalar("SELECT count(*) FROM evals WHERE kind='live'")
    fake_clock.advance(15 * 60)
    scheduler.tick()                                                       # not skipped as busy any more
    assert db.scalar("SELECT count(*) FROM evals WHERE kind='live'") == n0 + 1


def test_O22_second_crash_of_the_same_job_goes_grey(world, cfg, fake_clock):
    fake_clock.advance(15 * 60)
    scheduler.tick()
    ev = db.one("SELECT * FROM evals WHERE kind='live'")
    ids = []
    for _ in range(2):                                                     # two reboots in a row (max_attempts is 2)
        ids.append(crash_while_leased(cfg, fake_clock))
        fake_clock.advance(130)
        scheduler.recover_on_start()
    assert ids[0] == ids[1]
    assert db.scalar("SELECT state FROM jobs WHERE id=?", (ids[0],)) == "failed"
    r = result_of_job(ids[0])
    assert (r["state"], r["category"]) == ("grey", "server")               # GREY, not a student failure
    assert db.scalar("SELECT count(*) FROM eval_scores WHERE result_id=?", (r["id"],)) == 0     # never a zero score
    drain()
    assert db.scalar("SELECT state FROM evals WHERE id=?", (ev["id"],)) in ("done", "partial")
    assert result_of_job(ids[0])["state"] == "grey"                        # the others finished, this stays GREY


def test_O22_deadline_passed_while_down_closes_the_eval_grey(world, cfg, fake_clock):
    fake_clock.advance(15 * 60)
    scheduler.tick()
    ev = db.one("SELECT * FROM evals WHERE kind='live'")
    crash_while_leased(cfg, fake_clock)
    fake_clock.advance(20 * 60)                                            # the machine was off past the eval deadline
    scheduler.recover_on_start()
    rows = db.all("SELECT * FROM eval_results WHERE eval_id=? AND excluded IS NULL", (ev["id"],))
    assert rows and all((r["state"], r["category"]) == ("grey", "server_restart") for r in rows)
    assert db.scalar("SELECT count(*) FROM jobs WHERE state IN ('queued','running')") == 0
    assert db.scalar("SELECT state FROM evals WHERE id=?", (ev["id"],)) == "not_counted"
    assert db.scalar("SELECT count(*) FROM eval_scores") == 0              # never zeros


def test_O22_start_runs_lease_recovery(cfg, fake_clock, monkeypatch):
    calls = []
    monkeypatch.setattr(jobs, "recover_expired", lambda: calls.append("jobs") or 0)
    monkeypatch.setattr(scheduler, "recover_on_start", lambda: calls.append("scheduler"))
    monkeypatch.setattr(machine, "check_engine", lambda: None)             # never touch the system docker from a test
    with TestClient(create_app(cfg), base_url="http://127.0.0.1"):
        pass
    assert "jobs" in calls and "scheduler" in calls


# ======================================================================================== O-23 power loss
def test_O23_every_connection_uses_full_sync(cfg):
    db.init(cfg.db_path)
    assert db.conn().execute("PRAGMA synchronous").fetchone()[0] == 2     # 2 = FULL
    seen = []
    t = threading.Thread(target=lambda: seen.append(db.conn().execute("PRAGMA synchronous").fetchone()[0]))
    t.start()
    t.join()
    assert seen == [2]
    db.close_thread()


def record_fs(monkeypatch) -> list:
    events: list = []
    real_fsync, real_replace = os.fsync, os.replace

    def fsync(fd):
        try:
            events.append(("fsync", os.readlink(f"/proc/self/fd/{fd}")))
        except OSError:
            events.append(("fsync", "?"))
        return real_fsync(fd)

    def replace(a, b, *args, **kw):
        events.append(("replace", str(a), str(b)))
        return real_replace(a, b, *args, **kw)
    monkeypatch.setattr(os, "fsync", fsync)
    monkeypatch.setattr(os, "replace", replace)
    return events


def test_O23_blob_is_written_tmp_fsync_rename(tmp_path, monkeypatch):
    store = BlobStore(tmp_path / "blobs")
    events = record_fs(monkeypatch)
    digest = store.put_bytes(b"some image bytes")
    kinds = [e[0] for e in events]
    assert kinds == ["fsync", "replace"]                                   # data on disk BEFORE the rename
    assert events[0][1] == events[1][1]                                    # the fsynced file is the one renamed
    assert Path(events[1][1]).parent == store.tmp and events[1][2] == str(store.path(digest))
    assert store.read(digest) == b"some image bytes"


def test_O23_stream_blob_is_written_tmp_fsync_rename(tmp_path, monkeypatch):
    import io
    store = BlobStore(tmp_path / "blobs")
    events = record_fs(monkeypatch)
    digest, n = store.put_stream(io.BytesIO(b"x" * 3_000_000))
    assert [e[0] for e in events] == ["fsync", "replace"] and events[0][1] == events[1][1]
    assert n == 3_000_000 and store.has(digest)


def test_O23_crash_before_rename_leaves_no_half_file_under_the_final_name(tmp_path, monkeypatch):
    import io
    store = BlobStore(tmp_path / "blobs")
    digest = __import__("hashlib").sha256(b"payload").hexdigest()

    def die(*a, **k):
        raise KeyboardInterrupt("power cut")                               # BaseException, like a hard stop
    monkeypatch.setattr(os, "replace", die)
    with pytest.raises(KeyboardInterrupt):
        store.put_bytes(b"payload")
    assert not store.has(digest) and not list(store.tmp.iterdir())

    class Broken(io.RawIOBase):                                           # the upload stream dies half way
        def __init__(self):
            self.n = 0

        def read(self, size=-1):
            self.n += 1
            if self.n > 2:
                raise ConnectionResetError("cable pulled")
            return b"y" * 1000
    monkeypatch.undo()
    with pytest.raises(ConnectionResetError):
        store.put_stream(Broken())
    assert list(store.iter_digests()) == [] and not list(store.tmp.iterdir())


@pytest.mark.parametrize("writer", ["config.toml", "state.json"])
def test_O23_small_file_writers_fsync_before_rename(writer, tmp_path, monkeypatch):
    monkeypatch.setenv("CHUB_HOME", str(tmp_path / "home"))
    c = config.load(tmp_path / "data")
    events = record_fs(monkeypatch)
    if writer == "config.toml":
        config.set_value(c, "gogs", "bot_token", "tok")
    else:
        ops.write_state({"current": "x"})
    kinds = [e[0] for e in events]
    assert "replace" in kinds and "fsync" in kinds[:kinds.index("replace")]


CHILD_WRITER = """
import sys, time
from hub import db
db.init(sys.argv[1])
c = db.conn()
c.execute("CREATE TABLE IF NOT EXISTS o23(id INTEGER PRIMARY KEY, a INT, b INT)")
n = 0
while True:
    with db.tx() as t:                       # two rows per transaction: a power cut must never leave one
        t.execute("INSERT INTO o23(a, b) VALUES(?, 1)", (n,))
        t.execute("INSERT INTO o23(a, b) VALUES(?, 2)", (n,))
    n += 1
    print("committed", n, flush=True)
    if n == 3:
        t.execute("BEGIN IMMEDIATE")          # an open, never-committed transaction when the process dies
        t.execute("INSERT INTO o23(a, b) VALUES(-1, -1)")
        print("open-tx", flush=True)
        time.sleep(600)
"""


def test_O23_kill9_mid_write_keeps_committed_rows_and_a_sane_file(tmp_path):
    data = prepare_data(tmp_path / "data", free_port())
    cfg_ = config.load(data)
    db.init(cfg_.db_path)                                                  # schema first
    db.close_thread()
    p = subprocess.Popen([PY, "-c", CHILD_WRITER, str(cfg_.db_path)], cwd=ROOT, stdout=subprocess.PIPE, text=True)
    try:
        last = 0
        for line in p.stdout:
            if line.startswith("committed"):
                last = int(line.split()[1])
            if line.startswith("open-tx"):
                break
    finally:
        p.kill()
        p.wait(timeout=20)
    c = sqlite3.connect(cfg_.db_path)
    try:
        assert c.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        assert c.execute("SELECT count(*) FROM o23").fetchone()[0] == 2 * last          # all acked rows, in pairs
        assert c.execute("SELECT count(*) FROM o23 WHERE a=-1").fetchone()[0] == 0      # the open tx vanished
    finally:
        c.close()


def zero_page_of(db_file: Path, table: str) -> None:
    c = sqlite3.connect(db_file)
    root = c.execute("SELECT rootpage FROM sqlite_master WHERE name=?", (table,)).fetchone()[0]
    psize = c.execute("PRAGMA page_size").fetchone()[0]
    c.close()
    with open(db_file, "r+b") as f:
        f.seek((root - 1) * psize)
        f.write(b"\x00" * psize)
    for suffix in ("-wal", "-shm"):
        Path(str(db_file) + suffix).unlink(missing_ok=True)


def test_O23_quick_check_runs_at_start(built, tmp_path, hubs):
    data, home, port = clone(built, tmp_path)
    zero_page_of(data / "hub.sqlite", "flags")                             # a table the start-up never touches
    c = sqlite3.connect(data / "hub.sqlite")
    with pytest.raises(sqlite3.DatabaseError):
        c.execute("PRAGMA quick_check").fetchall()                         # the damage is real
    c.close()
    hub = hubs(data, home, port)
    assert hub.wait_up_or_exit() == "exited"                               # caught at start, not served


# ======================================================================================== O-24 sleep and clock drift
def clock_jump_rows():
    return [db.loads(r["after"]) for r in db.all("SELECT after FROM audit WHERE action='clock.jump' ORDER BY id")]


def test_O24_gap_between_wall_and_monotonic_clock_is_logged(cfg, fake_clock):
    db.init(cfg.db_path)
    w, m = clock.ts(), clock.monotonic()
    fake_clock.jump(3600)                                                  # a laptop slept: wall moved, monotonic did not
    assert scheduler.check_clock_jump(w, m, clock.ts(), clock.monotonic()) == pytest.approx(3600)
    w, m = clock.ts(), clock.monotonic()
    fake_clock.jump(-900)                                                  # WSL clock drift backwards
    assert scheduler.check_clock_jump(w, m, clock.ts(), clock.monotonic()) == pytest.approx(-900)
    rows = clock_jump_rows()
    assert [round(r["delta_s"]) for r in rows] == [3600, -900]
    db.close_thread()


def test_O24_small_wobble_is_not_logged(cfg, fake_clock):
    db.init(cfg.db_path)
    w, m = clock.ts(), clock.monotonic()
    fake_clock.jump(60)
    assert scheduler.check_clock_jump(w, m, clock.ts(), clock.monotonic()) is None
    assert clock_jump_rows() == []
    db.close_thread()


def test_O24_running_scheduler_loop_logs_the_gap(cfg, fake_clock, monkeypatch):
    db.init(cfg.db_path)
    monkeypatch.setattr(scheduler, "TICK_S", 0.02)
    monkeypatch.setattr(scheduler, "tick", lambda: None)
    stop = threading.Event()
    sch = scheduler.Scheduler(stop)
    sch.thread.start()
    try:
        time.sleep(0.2)                                                    # the loop took its first wall/monotonic sample
        fake_clock.jump(1800)
        end = time.monotonic() + 5
        while time.monotonic() < end and not clock_jump_rows():
            time.sleep(0.05)
    finally:
        stop.set()
        sch.thread.join(timeout=5)
    assert [round(r["delta_s"]) for r in clock_jump_rows()] == [1800]
    db.close_thread()


def test_O24_windows_installer_sets_never_sleep_on_ac():
    """Only the shipped installer text can be checked here (it runs on Windows, not on this box)."""
    ps = (ROOT / "bundle" / "windows" / "install.ps1").read_text()
    assert re.search(r"powercfg\.exe /change standby-timeout-ac 0", ps)
    assert re.search(r"powercfg\.exe /change hibernate-timeout-ac 0", ps)


# ======================================================================================== O-25 out of memory (docker)
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))


@pytest.fixture(scope="module")
def docker_engine():
    e = Engine(docker_host=os.environ.get("CHUB_TEST_DOCKER_HOST"))
    if not e.ping():
        pytest.skip("docker is not available")
    if not e.image_present():
        pytest.skip("image chub-sandbox:1 missing: run sandbox_image/build.sh")
    return e


@pytest.fixture(scope="module")
def two_cores():
    forced = os.environ.get("CHUB_TEST_CPUSET")
    if forced:
        return forced
    n = os.cpu_count() or 1
    return f"{n - 2},{n - 1}" if n >= 3 else "0"


def containers_with_label(engine, label) -> list[str]:
    cp = subprocess.run([engine.docker_bin, "ps", "-aq", "--filter", f"label=chub.run={label}"],
                        capture_output=True, env=engine._env())
    return cp.stdout.decode().split()


def test_O25_memory_hog_is_killed_in_its_own_container_and_the_host_goes_on(docker_engine, two_cores, tmp_path):
    from sandbox_helpers import make_jpegs, stage_miner
    label = f"test-O25-{uuid.uuid4().hex[:6]}"
    snap = stage_miner("mem_bomb", tmp_path)
    avail_before = int(re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text()).group(1))
    res = run_snapshot(docker_engine, snap, make_jpegs(2), Limits(cpuset=two_cores, memory_mb=256, tmpfs_mb=64,
                                                                  init_timeout_s=30, image_timeout_s=10), run_label=label)
    assert (res.outcome, res.category) == ("own_fail", "oom")              # the CONTAINER was the OOM victim
    assert containers_with_label(docker_engine, label) == []              # and nothing is left behind
    assert docker_engine.ping()                                           # the engine and this process are alive
    avail_after = int(re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text()).group(1))
    assert avail_after > avail_before * 0.5                                # no host-wide memory collapse


def unit_value(name: str, key: str) -> int:
    return int(re.search(rf"^{key}=(-?\d+)", (UNITS / name).read_text(), re.M).group(1))


def test_O25_containers_have_a_higher_oom_score_than_hub_and_engine(docker_engine, two_cores, tmp_path):
    from sandbox_helpers import stage_miner
    hub_adj = unit_value("challenge-hub.service", "OOMScoreAdjust")
    engine_adj = unit_value("chub-engine.service", "OOMScoreAdjust")
    assert hub_adj < 0 and engine_adj < 0                                  # protected by the shipped units
    snap = stage_miner("hang", tmp_path)
    name, label = docker_engine.new_name(), f"test-O25-adj-{uuid.uuid4().hex[:6]}"
    with docker_engine.stage_submission(snap) as sub:
        proc = docker_engine.run(RunSpec(name, label, two_cores, 256, 128, 32, sub, 2))
        try:
            pid = 0
            for _ in range(150):
                st = docker_engine.inspect_host_config(name)
                if st.get("State", {}).get("Running"):
                    pid = st["State"]["Pid"]
                    break
                time.sleep(0.1)
            assert pid, "the container did not start"
            container_adj = int(Path(f"/proc/{pid}/oom_score_adj").read_text())
        finally:
            proc.kill()
            docker_engine.kill_by_label(label)
    assert container_adj > hub_adj and container_adj > engine_adj          # the kernel picks the container first


# ======================================================================================== O-35 disk full
Usage = namedtuple("Usage", "total used free")


def fake_free(monkeypatch, free_bytes: float) -> None:
    monkeypatch.setattr(shutil, "disk_usage", lambda p: Usage(500 * GB, int(500 * GB - free_bytes), int(free_bytes)))


def jpeg_bytes() -> bytes:
    import io

    import numpy as np
    from PIL import Image
    small = np.random.default_rng(5).integers(0, 255, (6, 8, 3), dtype="uint8")
    b = io.BytesIO()
    Image.fromarray(small).resize((160, 120)).save(b, "JPEG")
    return b.getvalue()


def test_O35_control_plenty_of_disk_allows_upload_and_eval(world, fake_clock, monkeypatch):
    fake_free(monkeypatch, 100 * GB)
    r = world["teacher"].post("/api/gt/images?name=a.jpg", content=jpeg_bytes())
    assert r.status_code == 201
    fake_clock.advance(15 * 60)
    scheduler.tick()
    assert db.scalar("SELECT count(*) FROM evals") == 1


def test_O35_below_5gb_uploads_stop(world, monkeypatch):
    fake_free(monkeypatch, 4 * GB)
    before = db.scalar("SELECT count(*) FROM images")
    r = world["teacher"].post("/api/gt/images?name=a.jpg", content=jpeg_bytes())
    assert (r.status_code, r.json()["error"]) == (507, "disk_low")
    assert db.scalar("SELECT count(*) FROM images") == before


def test_O35_below_5gb_evals_stop(world, fake_clock, monkeypatch):
    fake_free(monkeypatch, 4 * GB)
    fake_clock.advance(15 * 60)
    scheduler.tick()
    assert db.scalar("SELECT count(*) FROM evals") == 0
    assert db.one("SELECT after FROM audit WHERE action='eval.skipped' ORDER BY id DESC LIMIT 1")["after"].find("disk_low") > 0


def test_O35_below_1gb_the_hub_is_read_only(world, monkeypatch):
    t = world["teacher"]
    fake_free(monkeypatch, 0.5 * GB)
    assert t.get("/api/home").status_code == 200                          # reading still works
    r = t.patch("/api/admin/settings", json={"site_name": "Changed while disk is nearly full"})
    assert (r.status_code, r.json()["error"]) == (507, "disk_full")
    assert db.get_setting("site_name", "Challenge Hub") == "Challenge Hub"


def test_O35_read_only_still_allows_sign_in(client, cfg, monkeypatch):
    setup_teacher(client, cfg)
    fake_free(monkeypatch, 0.5 * GB)
    r = client.post("/api/login", json={"username": "teacher1", "password": "Correct-Horse-9"})
    assert r.status_code == 200


def alt_db_path(cfg_) -> str:
    """The same file under another spelling, so every thread's cached connection is replaced by a new one."""
    return f"{cfg_.data_dir}/./hub.sqlite"


def test_O35_sqlite_full_answers_507(client, cfg, monkeypatch):
    setup_teacher(client, cfg)
    real_connect = db._connect

    def capped(path):
        c = real_connect(path)
        pages = c.execute("PRAGMA page_count").fetchone()[0]
        c.execute(f"PRAGMA max_page_count={pages}")                       # the file cannot grow: SQLITE_FULL
        return c
    monkeypatch.setattr(db, "_connect", capped)
    db.init(alt_db_path(cfg))
    with pytest.raises(sqlite3.OperationalError, match="full"):           # the fault is real
        db.run("INSERT INTO settings(key, value) VALUES('big', ?)", ("x" * 2_000_000,))
    r = client.patch("/api/admin/settings", json={"site_name": "x" * 900_000})
    assert r.status_code == 507


# ======================================================================================== O-36 engine data-root full
FAKE_DOCKER = r'''#!/usr/bin/env python3
import json, os, sys
st_path = os.environ["FAKE_DOCKER_STATE"]
st = json.load(open(st_path))
args = sys.argv[1:]
st["calls"].append(args)
rc = 0
if args[:1] == ["version"]:
    print("27.0.0")
elif args[:1] == ["ps"]:
    if "label=chub.run" in args:
        print("\n".join(st["containers"]))
elif args[:2] == ["rm", "-f"]:
    st["containers"] = [c for c in st["containers"] if c not in args[2:]]
elif args[:2] == ["image", "inspect"]:
    print("sha256:fake")
elif args[:1] == ["run"] and st.get("run_error"):
    sys.stderr.write(st["run_error"] + "\n")
    rc = 125
elif args[:1] == ["inspect"] and st.get("run_error"):
    rc = 1
json.dump(st, open(st_path, "w"))
sys.exit(rc)
'''


def make_fake_docker(tmp: Path, **state) -> tuple[Path, Path]:
    exe, st = tmp / "fake-docker", tmp / "fake-docker-state.json"
    exe.write_text(FAKE_DOCKER)
    exe.chmod(0o755)
    st.write_text(json.dumps({"containers": [], "calls": [], **state}))
    return exe, st


def test_O36_no_space_on_the_engine_is_grey_not_the_students_fault(tmp_path):
    from sandbox_helpers import make_jpegs, stage_miner
    exe, st = make_fake_docker(tmp_path, run_error="docker: Error response from daemon: write /var/lib/docker: "
                                                   "no space left on device.")
    eng = Engine(docker_bin=str(exe))
    os.environ["FAKE_DOCKER_STATE"] = str(st)
    try:
        res = run_snapshot(eng, stage_miner("good", tmp_path), make_jpegs(2),
                           Limits(cpuset="0", memory_mb=256, tmpfs_mb=32), run_label="test-O36-full")
    finally:
        os.environ.pop("FAKE_DOCKER_STATE", None)
    assert res.outcome == "grey"                                           # server problem, never RED / zero


def test_O36_start_removes_orphan_containers(tmp_path, hubs):
    exe, st = make_fake_docker(tmp_path, containers=["orphan000001", "orphan000002"])
    home = tmp_path / "home"
    home.mkdir()
    port = free_port()
    data = prepare_data(tmp_path / "data", port, docker=str(exe))
    hub = hubs(data, home, port, FAKE_DOCKER_STATE=st)
    hub.wait_up()
    end = time.monotonic() + 8
    while time.monotonic() < end and json.loads(st.read_text())["containers"]:
        time.sleep(0.2)
    assert json.loads(st.read_text())["containers"] == []


def test_O36_prune_removes_every_sandbox_container_and_nothing_else(tmp_path, monkeypatch):
    exe, st = make_fake_docker(tmp_path, containers=["orphan000001", "orphan000002"])
    monkeypatch.setenv("FAKE_DOCKER_STATE", str(st))
    assert Engine(docker_bin=str(exe)).prune_leftovers() == 2
    state = json.loads(st.read_text())
    assert state["containers"] == []
    assert ["ps", "-aq", "--filter", "label=chub.run"] in state["calls"]   # only containers carrying the hub's label
    assert all(c[0] in ("ps", "rm") for c in state["calls"])


# ======================================================================================== O-37 SQLite locked
def test_O37_busy_timeout_is_30_seconds(cfg):
    db.init(cfg.db_path)
    assert db.conn().execute("PRAGMA busy_timeout").fetchone()[0] == 30000
    db.close_thread()


def test_O37_a_writer_waits_for_the_lock_instead_of_failing(cfg):
    db.init(cfg.db_path)
    other = sqlite3.connect(cfg.db_path, isolation_level=None, timeout=30, check_same_thread=False)
    other.execute("BEGIN IMMEDIATE")                                       # someone else holds the write lock
    threading.Timer(1.5, lambda: other.execute("COMMIT")).start()
    t0 = time.monotonic()
    db.run("INSERT INTO settings(key, value) VALUES('waited', '1')")       # must wait ~1.5 s, then succeed
    waited = time.monotonic() - t0
    other.close()
    assert 1.2 < waited < 10
    assert db.get_setting("waited") == 1
    db.close_thread()


def test_O37_no_write_transaction_spans_a_sandbox_run(world, fake_clock, monkeypatch):
    from tests.api.test_eval_cycle import fake_run_snapshot
    seen = []

    def watching(engine, snapshot_dir, images, limits, **kw):
        probe = sqlite3.connect(db.conn().execute("PRAGMA database_list").fetchone()[2], isolation_level=None,
                                timeout=0.3)
        try:
            probe.execute("BEGIN IMMEDIATE")                               # fails if ANY connection holds the write lock
            probe.execute("ROLLBACK")
            seen.append(("free", db.conn().in_transaction))
        except sqlite3.OperationalError as e:
            seen.append((str(e), db.conn().in_transaction))
        finally:
            probe.close()
        return fake_run_snapshot(engine, snapshot_dir, images, limits, **kw)
    monkeypatch.setattr(driver, "run_snapshot", watching)
    fake_clock.advance(15 * 60)
    scheduler.tick()
    drain()
    assert len(seen) >= 4                                                  # every entrant's run was watched
    assert seen == [("free", False)] * len(seen)


def test_O37_locked_database_answers_503_with_retry_after(client, cfg, monkeypatch):
    setup_teacher(client, cfg)
    real_connect = db._connect

    def impatient(path):                       # keep the 30 s rule test above; here we only need the timeout to end
        c = real_connect(path)
        c.execute("PRAGMA busy_timeout=300")
        return c
    monkeypatch.setattr(db, "_connect", impatient)
    db.init(alt_db_path(cfg))
    other = sqlite3.connect(cfg.db_path, isolation_level=None)
    other.execute("BEGIN IMMEDIATE")
    try:
        r = client.patch("/api/admin/settings", json={"site_name": "Locked out"})
    finally:
        other.execute("ROLLBACK")
        other.close()
    assert r.status_code == 503
    assert int(r.headers["Retry-After"]) >= 1


# ======================================================================================== O-38 SQLite corrupt
def corrupt_header(data: Path) -> bytes:
    junk = os.urandom(120_000)
    (data / "hub.sqlite").write_bytes(junk)
    for suffix in ("-wal", "-shm"):
        Path(str(data / "hub.sqlite") + suffix).unlink(missing_ok=True)
    return junk


@pytest.mark.parametrize("damage", [
    "garbage_file",
    "damaged_page",
])
def test_O38_corrupt_database_wont_start(damage, built, tmp_path, hubs):
    data, home, port = clone(built, tmp_path)
    if damage == "garbage_file":
        corrupt_header(data)
    else:
        zero_page_of(data / "hub.sqlite", "flags")
    hub = hubs(data, home, port)
    assert hub.wait_up_or_exit() == "exited"
    assert hub.proc.returncode != 0


def test_O38_bad_file_is_moved_aside(built, tmp_path, hubs):
    data, home, port = clone(built, tmp_path)
    junk = corrupt_header(data)
    hub = hubs(data, home, port)
    assert hub.wait_up_or_exit() == "exited"
    assert not (data / "hub.sqlite").exists()                              # a fresh/restored file can take its place
    kept = [p for p in data.rglob("*") if p.is_file() and p.read_bytes() == junk]
    assert kept, "the damaged file was not kept anywhere"                  # moved, not deleted


def test_O38_message_names_restore_latest(built, tmp_path):
    data, home, _ = clone(built, tmp_path)
    corrupt_header(data)
    cp = cli(data, home, "serve", timeout=30)
    assert cp.returncode != 0
    assert "restore --latest" in cp.stderr + cp.stdout and "Traceback" not in cp.stderr


def test_O38_restore_latest_brings_the_hub_back(built, tmp_path, hubs):
    data, home, port = clone(built, tmp_path)
    corrupt_header(data)
    cp = cli(data, home, "restore", "--latest", timeout=120)
    assert cp.returncode == 0, cp.stderr
    assert list(data.glob("before-restore-*"))                             # the old data was kept, not deleted
    prepare_data(data, port)
    hub = hubs(data, home, port)
    hub.wait_up()
    st, js, _ = http_call(port, "POST", "/api/login", {"username": "teacher1", "password": "Correct-Horse-9"})
    assert st == 200 and js["user"]["username"] == "teacher1"             # the teacher from the backup is back


# ======================================================================================== O-56 thermal / load drift
@pytest.fixture
def eval_runner(world, monkeypatch):
    """Runs complete live evals with a fake sandbox whose echo overhead is set per test."""
    from tests.api.test_eval_cycle import fake_run_snapshot
    echo = {"ms": 10.0}

    def run(engine, snapshot_dir, images, limits, **kw):
        res = fake_run_snapshot(engine, snapshot_dir, images, limits, **kw)
        return dataclasses.replace(res, echo_ms=echo["ms"])
    monkeypatch.setattr(driver, "run_snapshot", run)
    db.set_setting("echo_baseline_ms", 10.0)
    selftests = []
    monkeypatch.setattr(ops, "selftest", lambda *a, **k: selftests.append(1) or
                        {"ok": True, "sandbox_ok": True, "checks": [], "echo_baseline_ms": echo["ms"]})

    def one_eval():
        ch = challenges.get(world["cid"])
        assert evals.create_eval(ch, "live", created_by="test") is not None
        drain()
        scheduler.tick()                                                   # the scheduler's housekeeping runs the trigger

    def recalibrated() -> bool:
        return bool(selftests) or bool(db.get_setting("needs_calibration", False)) or \
            db.scalar("SELECT count(*) FROM audit WHERE action IN ('machine.calibrate','machine.recalibrate')", (), 0) > 0
    return dict(echo=echo, one_eval=one_eval, recalibrated=recalibrated, teacher=world["teacher"])


def test_O56_recalibrate_every_20_evals(eval_runner):
    for _ in range(19):
        eval_runner["one_eval"]()
    assert not eval_runner["recalibrated"]()                               # not yet
    eval_runner["one_eval"]()                                              # the 20th
    assert eval_runner["recalibrated"]()


def test_O56_banner_above_15_percent_drift(eval_runner):
    t = eval_runner["teacher"]

    def drift_alerts():
        return [a for a in t.get("/api/home").json()["alerts"] if "drift" in a["kind"]]
    eval_runner["echo"]["ms"] = 11.4                                       # +14% of the 10 ms baseline: no banner
    eval_runner["one_eval"]()
    assert drift_alerts() == []
    eval_runner["echo"]["ms"] = 11.6                                       # +16%: banner
    eval_runner["one_eval"]()
    assert drift_alerts()
