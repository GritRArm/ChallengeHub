"""O-36: the sandbox engine's data-root — measured, cleaned safely when low, evals paused when still full."""
from __future__ import annotations

import pytest

from hub import app_state, db, machine
from hub.sandbox.engine import Engine
from tests.api.conftest import app, cfg, client, fake_clock, new_client, setup_teacher  # noqa: F401
from tests.api.test_challenges_groups import force_state, new_challenge


class FakeEngine:
    """free space drops/rises on demand; prune_space frees `prune_gives` bytes."""
    def __init__(self, free, prune_gives=0):
        self.free, self.prune_gives, self.pruned = free, prune_gives, 0

    def ping(self):
        return True

    def data_root_free(self):
        return self.free

    def prune_space(self):
        self.pruned += 1
        self.free += self.prune_gives
        return 3


@pytest.fixture
def eng(monkeypatch):
    holder = {}

    def use(free, prune_gives=0):
        holder["e"] = FakeEngine(free, prune_gives)
        monkeypatch.setattr(app_state, "engine", lambda: holder["e"])
        return holder["e"]
    return use


def test_O36_plenty_of_space_no_prune_state_ok(client, cfg, eng):
    e = eng(40e9)
    assert machine.check_engine_disk() == "ok" and e.pruned == 0
    assert db.get_setting("engine_disk")["free_gb"] == 40.0


def test_O36_low_space_prunes_first_and_recovers_without_alert(client, cfg, eng):
    e = eng(3e9, prune_gives=10e9)
    assert machine.check_engine_disk() == "ok" and e.pruned == 1
    assert db.get_setting("engine_disk")["pruned"] == 3


def test_O36_still_low_after_prune_alerts_the_teacher(client, cfg, eng):
    setup_teacher(client, cfg)
    eng(3e9, prune_gives=0)
    assert machine.check_engine_disk() == "low"
    alerts = client.get("/api/home").json()["alerts"]
    a = [x for x in alerts if x["kind"] == "engine_disk_low"]
    assert a and a[0]["free_gb"] == 3.0 and a[0]["paused"] is False
    assert db.one("SELECT 1 FROM audit WHERE action='machine.engine_disk_low'") is not None
    assert client.get("/api/admin/health").json()["engine_disk"]["state"] == "low"


def test_O36_full_pauses_live_evals_and_run_now_then_resumes(client, cfg, eng):
    setup_teacher(client, cfg)
    new_challenge(client, "fruit-2026")
    force_state("fruit-2026", "open")
    db.set_setting("sandbox_ok", True)
    e = eng(1e9)
    assert machine.check_engine_disk() == "full"
    r = client.post("/api/challenges/fruit-2026/run-now", json={})
    assert r.status_code == 507 and r.json()["error"] == "engine_disk_low"
    e.free = 30e9                                         # the teacher freed space
    assert machine.check_engine_disk() == "ok"
    assert not [x for x in client.get("/api/home").json()["alerts"] if x["kind"] == "engine_disk_low"]
    assert client.post("/api/challenges/fruit-2026/run-now", json={}).status_code != 507


def test_O36_unknown_free_space_never_blocks(client, cfg, eng):
    eng(None)
    assert machine.check_engine_disk() == "ok"


def test_O36_prune_space_removes_only_finished_sandbox_containers_and_untagged_layers(monkeypatch):
    calls = []

    def fake_docker(self, *args, timeout=30, input=None, check=False):
        calls.append(args)
        class CP:
            returncode = 0
            stdout = (b"c1\nc2\n" if "status=exited" in args else b"")
            stderr = b""
        return CP()
    monkeypatch.setattr(Engine, "_docker", fake_docker)
    n = Engine().prune_space()
    assert n == 2
    ps = [a for a in calls if a[0] == "ps"]
    assert ps and all("label=chub.run" in a for a in ps)                         # only the hub's own containers
    assert all("status=running" not in a for a in ps)                            # never a running one
    assert ("rm", "-f", "c1", "c2") in calls
    assert ("image", "prune", "-f") in calls and not any("-a" in a for a in calls if a[:2] == ("image", "prune"))
