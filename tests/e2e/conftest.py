"""E2E fixtures: one throw-away Gogs (docker, random port) per pytest session; skipped when docker is missing.

    gogs      the GogsDev instance (admin helpers)          bot     the 'challenge-bot' account (+ token)
    client    a GogsClient authenticated as the bot         uniq()  unique names so tests never collide
    hubenv    temp DB + BlobStore + snapshot dir, fake-free (real clock)
"""
from __future__ import annotations

import itertools
import secrets
from pathlib import Path

import pytest

from gogs_dev import GogsDev, GogsUnavailable, docker_ok
from hub import clock, db
from hub import gogs as G
from hub.blobs import BlobStore

_counter = itertools.count(1)


def pytest_collection_modifyitems(config, items):
    ok, why = docker_ok()
    if ok:
        return
    skip = pytest.mark.skip(reason=f"Gogs e2e needs docker + gogs/gogs:0.14.4 ({why})")
    for it in items:
        if "tests/e2e" in str(it.fspath).replace("\\", "/") and "gogs" in it.fixturenames:
            it.add_marker(skip)


@pytest.fixture(scope="session")
def gogs():
    g = GogsDev()
    try:
        g.start()
    except GogsUnavailable as e:
        pytest.skip(f"Gogs dev instance unavailable: {e}")
    try:
        yield g
    finally:
        g.stop()


@pytest.fixture(scope="session")
def gogs_noorg():
    """A second instance with DISABLE_REGULAR_ORG_CREATION = true (GR-21)."""
    g = GogsDev(disable_org_creation=True)
    try:
        g.start()
    except GogsUnavailable as e:
        pytest.skip(f"Gogs dev instance unavailable: {e}")
    try:
        yield g
    finally:
        g.stop()


@pytest.fixture(scope="session")
def bot(gogs):
    return gogs.create_user("challenge-bot")


@pytest.fixture()
def client(gogs, bot):
    return G.GogsClient(gogs.base_url, bot.token, sleep=lambda s: None)


@pytest.fixture()
def uniq():
    """uniq('tv') -> 'tv<run>x<n>' (letters/digits only, valid as Gogs user and repo names)."""
    run = secrets.token_hex(2)

    def make(prefix: str = "t") -> str:
        return f"{prefix}{run}x{next(_counter)}"
    return make


@pytest.fixture()
def student(gogs, uniq):
    """A fresh student account with a token."""
    return gogs.create_user(uniq("stu"))


@pytest.fixture()
def hubenv(tmp_path):
    clock.reset()
    db.init(tmp_path / "hub.sqlite")
    blobs = BlobStore(tmp_path / "blobs")
    yield type("Env", (), {"tmp": tmp_path, "blobs": blobs, "snaps": tmp_path / "snapshots",
                           "stores": tmp_path / "watch"})()
    db.close_thread()


def link_entrant(name: str, owner_id: int, owner_name: str, repo_id: int, repo_name: str, *,
                 challenge_id: int | None = None, visibility: str = "private") -> tuple[int, int]:
    """Insert a challenge (once per call unless given) + a user entrant linked to a Gogs repo.
    Returns (challenge_id, entrant_id)."""
    now = clock.iso()
    if challenge_id is None:
        challenge_id = db.insert(
            "INSERT INTO challenges(slug,title,visibility,secret,created_at) VALUES(?,?,?,?,?)",
            (f"c-{name}", name, visibility, "s", now))
    uid = db.insert(
        "INSERT INTO users(username,pw_hash,role,status,name,nickname,nickname_skel,created_at) "
        "VALUES(?,?,?,?,?,?,?,?)", (name, "x", "student", "active", name, name, name, now))
    eid = db.insert(
        "INSERT INTO entrants(challenge_id,kind,user_id,joined_at,repo_owner_id,repo_owner_name,repo_id,repo_name) "
        "VALUES(?,?,?,?,?,?,?,?)", (challenge_id, "user", uid, now, owner_id, owner_name, repo_id, repo_name))
    return challenge_id, eid
