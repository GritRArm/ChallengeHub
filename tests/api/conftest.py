"""API test fixtures: a fresh data folder + app per test, a fake clock, and helper clients."""
from __future__ import annotations

import pytest
from starlette.testclient import TestClient

from hub import clock, config, db
from hub.app import create_app


class Client:
    """TestClient wrapper that always sends the CSRF header (S-03) unless told not to."""

    def __init__(self, tc: TestClient):
        self.tc = tc

    def get(self, url, **kw):
        return self.tc.get(url, **kw)

    def post(self, url, json=None, csrf=True, **kw):
        h = kw.pop("headers", {})
        if csrf:
            h["X-CHUB"] = "1"
        return self.tc.post(url, json=json, headers=h, **kw)

    def patch(self, url, json=None, csrf=True, **kw):
        h = kw.pop("headers", {})
        if csrf:
            h["X-CHUB"] = "1"
        return self.tc.patch(url, json=json, headers=h, **kw)

    def put(self, url, json=None, csrf=True, **kw):
        h = kw.pop("headers", {})
        if csrf:
            h["X-CHUB"] = "1"
        return self.tc.put(url, json=json, headers=h, **kw)

    def delete(self, url, csrf=True, **kw):
        h = kw.pop("headers", {})
        if csrf:
            h["X-CHUB"] = "1"
        return self.tc.delete(url, headers=h, **kw)


@pytest.fixture
def fake_clock():
    fc = clock.FakeClock("2026-12-01T09:00:00Z")
    clock.use(fc)
    yield fc
    clock.reset()


@pytest.fixture
def cfg(tmp_path):
    return config.load(tmp_path / "data")


@pytest.fixture
def app(cfg, fake_clock):
    a = create_app(cfg, start_background=False)
    yield a
    db.close_thread()


@pytest.fixture
def client(app):
    with TestClient(app, base_url="http://127.0.0.1") as tc:
        yield Client(tc)


@pytest.fixture
def new_client(app):
    """Factory for extra independent browsers (separate cookie jars)."""
    made = []

    def make():
        tc = TestClient(app, base_url="http://127.0.0.1")
        tc.__enter__()
        made.append(tc)
        return Client(tc)
    yield make
    for tc in made:
        tc.__exit__(None, None, None)


def setup_teacher(client, cfg, username="teacher1", password="Correct-Horse-9", nickname="MsLee"):
    from hub import security
    code = security.ensure_setup_code(cfg.data_dir)
    r = client.post("/api/setup", json={"code": code, "username": username, "password": password,
                                         "name": "Ms Lee", "nickname": nickname})
    assert r.status_code == 200, r.text
    return r.json()["user"]


def signup(client, username, nickname, password="Good-Pass-123", role="student", gogs="http://gogs.lan:3000/x"):
    r = client.post("/api/signup", json={"username": username, "password": password, "name": "Kim " + username,
                                          "nickname": nickname, "role": role, "gogs_url": gogs})
    return r
