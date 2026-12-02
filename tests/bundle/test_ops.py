"""Operations (hub/ops.py): backup, restore, upgrade guard, rollback, retention, diagnostics, selftest fail-closed.

IDs: O-xx from docs/edge-cases.md. These tests need no docker (the selftest tests use a fake engine);
the real-engine proof is tests/bundle/airgap_test.sh.
"""
from __future__ import annotations

import json
import sqlite3
import tarfile
from pathlib import Path

import pytest

from hub import clock, config, db, ops, users


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setenv("CHUB_HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    c = config.load(tmp_path / "data")
    db.init(c.db_path)
    yield c
    db.close_thread()


def _put_blob(cfg, data: bytes) -> str:
    from hub.blobs import BlobStore
    return BlobStore(cfg.path("blobs")).put_bytes(data)


def _make_state(cfg) -> str:
    """A DB with a teacher, a setting and one blob that the DB refers to (+ one orphan blob)."""
    users.create_teacher(username="teacher1", password="Correct-Horse-9", name="Ms Lee", nickname="MsLee")
    db.set_setting("marker", "before")
    used = _put_blob(cfg, b"referenced image bytes")
    _put_blob(cfg, b"orphan bytes nobody refers to")
    db.set_setting("blob_ref", used)
    return used


def test_O39_backup_has_manifest_db_blobs_config_and_verifies(cfg):
    used = _make_state(cfg)
    r = ops.backup(cfg, cfg.path("out"))
    p = Path(r["path"])
    assert p.suffix == ".chubbak" and (p.stat().st_mode & 0o777) == 0o600
    v = ops.verify_backup(p)
    assert v["ok"], v["problems"]
    names = tarfile.open(p).getnames()
    assert "db/hub.sqlite" in names and "config/config.toml" in names and "manifest.json" in names
    assert f"blobs/{used[:2]}/{used[2:]}" in names
    assert v["manifest"]["blobs"] == 1 and v["manifest"]["blobs_skipped_unreferenced"] == 1   # orphan not backed up


def test_O39_damaged_backup_is_detected(cfg, tmp_path):
    _make_state(cfg)
    p = Path(ops.backup(cfg, cfg.path("out"))["path"])
    data = bytearray(p.read_bytes())
    i = data.find(b"SQLite format 3")
    data[i + 2000] ^= 0xFF                               # flip a byte inside the database file
    p.write_bytes(bytes(data))
    v = ops.verify_backup(p)
    assert not v["ok"] and any("db/hub.sqlite" in x for x in v["problems"])
    with pytest.raises(ops.OpsError, match="damaged"):
        ops.restore(cfg, p)


def test_O39_backup_while_hub_writes_is_consistent(cfg):
    _make_state(cfg)
    p = Path(ops.backup(cfg, cfg.path("out"), tag="t")["path"])
    db.set_setting("marker", "after")                   # change after the backup
    ops.restore(cfg, p, keep_machine=True)
    assert db.get_setting("marker") == "before"


def test_O42_restore_keeps_old_data_resets_sessions_and_flags_new_machine(cfg):
    _make_state(cfg)
    db.run("INSERT INTO meta(key, value) VALUES('machine_id', 'some-other-machine') ON CONFLICT(key) DO UPDATE SET value=excluded.value")
    p = Path(ops.backup(cfg, cfg.path("out"))["path"])
    res = ops.restore(cfg, p)
    assert res["new_machine"] is True
    assert db.get_setting("needs_calibration") is True and db.get_setting("sandbox_ok") is False
    assert Path(res["old_data_moved_to"]).is_dir()       # nothing is deleted
    assert db.scalar("SELECT count(*) FROM sessions") == 0
    assert db.get_setting("marker") == "before"


def test_O42_restore_refused_while_hub_runs(cfg):
    import fcntl
    _make_state(cfg)
    p = Path(ops.backup(cfg, cfg.path("out"))["path"])
    lock = open(cfg.path("hub.lock"), "w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        with pytest.raises(ops.OpsError, match="running"):
            ops.restore(cfg, p)
    finally:
        lock.close()


def test_O43_backup_from_newer_version_is_refused(cfg, tmp_path):
    _make_state(cfg)
    p = Path(ops.backup(cfg, cfg.path("out"))["path"])
    # forge a newer schema inside a valid backup (rewrite manifest + db consistently)
    work = tmp_path / "forge"; work.mkdir()
    with tarfile.open(p) as t:
        t.extractall(work)
    c = sqlite3.connect(work / "db" / "hub.sqlite")
    c.execute("UPDATE meta SET value='99' WHERE key='schema_version'"); c.commit(); c.close()
    man = json.loads((work / "manifest.json").read_text())
    man["schema_version"] = 99
    man["files"]["db/hub.sqlite"] = {"sha256": ops._sha256_file(work / "db" / "hub.sqlite"), "size": 1}
    (work / "manifest.json").write_text(json.dumps(man))
    forged = tmp_path / "forged.chubbak"
    with tarfile.open(forged, "w") as t:
        for f in sorted(work.rglob("*")):
            if f.is_file():
                t.add(f, arcname=str(f.relative_to(work)))
    with pytest.raises(ops.OpsError, match="newer"):
        ops.restore(cfg, forged)


def test_O43_older_backup_is_migrated(cfg, tmp_path):
    """A backup made at schema 1 restores into this (newer) program and is migrated forward."""
    _make_state(cfg)
    p = Path(ops.backup(cfg, cfg.path("out"))["path"])
    work = tmp_path / "old"; work.mkdir()
    with tarfile.open(p) as t:
        t.extractall(work)
    newest = ops._newest_schema()
    if newest < 2:
        pytest.skip("only one migration exists")
    man = json.loads((work / "manifest.json").read_text())
    man["schema_version"] = newest - 1                  # claims to be older: restore must still apply migrations on start
    (work / "manifest.json").write_text(json.dumps(man))
    old = tmp_path / "old.chubbak"
    with tarfile.open(old, "w") as t:
        for f in sorted(work.rglob("*")):
            if f.is_file():
                t.add(f, arcname=str(f.relative_to(work)))
    ops.restore(cfg, old, keep_machine=True)
    assert db.schema_version() == newest


def test_O44_upgrade_guard_refuses_during_eval_then_backs_up(cfg):
    _make_state(cfg)
    assert ops.idle_check(cfg) == []
    uid = db.scalar("SELECT id FROM users LIMIT 1")
    db.run("INSERT INTO challenges(slug, title, state, secret, created_at) VALUES('c1','C1','open','s', ?)", (clock.iso(),))
    cid = db.scalar("SELECT id FROM challenges WHERE slug='c1'")
    db.run("INSERT INTO evals(challenge_id, number, kind, state, score_config_version, created_at) VALUES(?,1,'live','running',1,?)",
           (cid, clock.iso()))
    with pytest.raises(ops.OpsError, match="Not now"):
        ops.upgrade_guard(cfg)
    db.run("UPDATE evals SET state='done'")
    g = ops.upgrade_guard(cfg)
    assert Path(g["backup"]).is_file() and "pre-upgrade" in g["backup"]
    assert json.loads((Path(g["backup"]).parent / "pre-upgrade.json").read_text())["path"] == g["backup"]


def test_O44_a_stuck_eval_after_a_crash_does_not_block_the_upgrade(cfg):
    """Found in the offline rehearsal: after kill -9 an eval stayed 'running' past its deadline with dead jobs; the
    installer refused every upgrade ("1 evaluation(s) are running"), so the fix could never be installed."""
    _make_state(cfg)
    db.run("INSERT INTO challenges(slug, title, state, secret, created_at) VALUES('c2','C2','open','s', ?)", (clock.iso(),))
    cid = db.scalar("SELECT id FROM challenges WHERE slug='c2'")
    past, future = clock.iso(clock.ts() - 600), clock.iso(clock.ts() + 600)
    eid = db.insert("INSERT INTO evals(challenge_id, number, kind, state, score_config_version, created_at, deadline_at)"
                    " VALUES(?,1,'live','running',1,?,?)", (cid, past, past))
    db.run("INSERT INTO eval_results(eval_id, entrant_id, state, created_at) VALUES(?, 1, 'running', ?)", (eid, past))
    rid = db.scalar("SELECT id FROM eval_results WHERE eval_id=?", (eid,))
    jid = db.insert("INSERT INTO jobs(kind, idem_key, payload, state, lane, priority, max_attempts, created_at, lease_until)"
                    " VALUES('eval_run', ?, '{}', 'running', 'eval', 50, 2, ?, ?)", (f"eval_run:{rid}", past, past))
    assert ops.idle_check(cfg) == []                                     # dead lease + deadline passed: not running
    db.run("UPDATE jobs SET lease_until=? WHERE id=?", (future, jid))
    assert ops.idle_check(cfg) and "running" in ops.idle_check(cfg)[0]  # a live lease: really running


def test_O44_rollback_swaps_release_and_restores_db_when_schema_is_newer(cfg, tmp_path, monkeypatch):
    h = ops.home()
    for ver, mig in (("1.0", 2), ("2.0", 3)):
        d = h / "releases" / ver / "app" / "hub" / "migrations"
        d.mkdir(parents=True)
        for i in range(1, mig + 1):
            (d / f"{i:03d}_x.sql").write_text("-- x")
    (h / "current").symlink_to(h / "releases" / "2.0")
    (h / "previous").symlink_to(h / "releases" / "1.0")
    _make_state(cfg)
    g = ops.upgrade_guard(cfg)
    db.set_setting("marker", "after-upgrade")
    db.run("UPDATE meta SET value='3' WHERE key='schema_version'")   # the new version migrated the db to 3
    r = ops.rollback(cfg)
    assert r["now"] == "1.0" and r["restored"] is True
    assert (h / "current").resolve().name == "1.0" and (h / "previous").resolve().name == "2.0"
    db.close_thread()
    c = sqlite3.connect(cfg.db_path)                   # read it raw: rollback must not have migrated it forward again
    assert json.loads(c.execute("SELECT value FROM settings WHERE key='marker'").fetchone()[0]) == "before"
    c.close()
    assert Path(g["backup"]).is_file()


def test_O44_rollback_without_previous_release_is_refused(cfg):
    with pytest.raises(ops.OpsError, match="no previous"):
        ops.rollback(cfg)


def test_O01_manifest_names_the_bad_file(tmp_path):
    root = tmp_path / "usb"; (root / "linux").mkdir(parents=True)
    (root / "linux" / "a.txt").write_text("hello"); (root / "linux" / "b.txt").write_text("world")
    import hashlib
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  linux/{p.name}" for p in sorted((root / "linux").iterdir())]
    (root / "MANIFEST.sha256").write_text("\n".join(lines) + "\n")
    assert ops.verify_manifest(root, "linux/") == []
    (root / "linux" / "b.txt").write_text("worlD")
    (root / "linux" / "a.txt").unlink()
    bad = ops.verify_manifest(root, "linux/")
    assert any("a.txt (missing)" in b for b in bad) and any("b.txt (damaged)" in b for b in bad)


def test_O40_prune_keeps_7_daily_and_4_weekly_but_never_pre_upgrade(tmp_path):
    import os
    d = tmp_path / "b"; d.mkdir()
    base = 1_790_000_000
    for i in range(60):
        p = d / f"chub-backup-{i:03d}-nightly.chubbak"
        p.write_text("x")
        os.utime(p, (base + i * 86400, base + i * 86400))
    pu = d / "chub-backup-x-pre-upgrade.chubbak"; pu.write_text("x"); os.utime(pu, (base, base))
    ops.prune_backups(d)
    left = sorted(d.glob("*.chubbak"))
    assert pu in left
    assert 7 + 1 <= len(left) <= 7 + 4 + 1


def test_O47_retention_clears_old_predictions_only(cfg):
    from hub.blobs import BlobStore
    _make_state(cfg)
    blobs = BlobStore(cfg.path("blobs"))
    old_blob, new_blob = blobs.put_bytes(b"old preds"), blobs.put_bytes(b"new preds")
    now = clock.ts()
    for slug, fin, blob in (("old", clock.iso(now - 200 * 86400), old_blob), ("new", clock.iso(now - 10 * 86400), new_blob)):
        db.run("INSERT INTO challenges(slug, title, state, secret, created_at, finalized_at) VALUES(?,?,?,?,?,?)",
               (slug, slug, "finalized", "s", clock.iso(), fin))
        cid = db.scalar("SELECT id FROM challenges WHERE slug=?", (slug,))
        db.run("INSERT INTO evals(challenge_id, number, kind, state, score_config_version, created_at) VALUES(?,1,'live','done',1,?)", (cid, clock.iso()))
        eid = db.scalar("SELECT max(id) FROM evals")
        db.run("INSERT INTO eval_results(eval_id, entrant_id, state, preds_blob, created_at) VALUES(?,1,'ok',?,?)", (eid, blob, clock.iso()))
    out = ops.retention(cfg)
    assert out["predictions_cleared"] == 1 and out["blobs_deleted"] == 1
    assert not blobs.has(old_blob) and blobs.has(new_blob)


def test_O57_diagnostics_has_no_secrets(cfg, tmp_path):
    _make_state(cfg)
    config.set_value(cfg, "gogs", "bot_token", "SUPERSECRETTOKEN123")
    db.set_setting("some_api_token", "ANOTHERSECRET456")
    r = ops.diagnostics(cfg, tmp_path / "d.zip")
    import zipfile
    z = zipfile.ZipFile(r["path"])
    text = " ".join(z.read(n).decode("utf8", "replace") for n in z.namelist())
    assert "SUPERSECRETTOKEN123" not in text and "ANOTHERSECRET456" not in text
    assert "status.json" in z.namelist() and "table_counts.json" in z.namelist()
    assert "hub.sqlite" not in " ".join(z.namelist())


def test_O29_https_off_moves_certs_aside_and_clears_config(cfg):
    cfg.path("certs", "cert.pem").write_text("c"); cfg.path("certs", "key.pem").write_text("k")
    config.set_value(cfg, "server", "https_cert", "/x/cert.pem")
    r = ops.https_off(cfg)
    assert sorted(r["moved"]) == ["cert.pem", "key.pem"]
    assert not cfg.path("certs", "cert.pem").exists()
    assert config.load(cfg.data_dir).https_cert == ""


def test_S02_only_allowed_settings_can_be_set_from_the_command_line(cfg):
    assert ops.set_setting_cli(cfg, "per_ip_limits", "false") == {"per_ip_limits": False}
    assert db.get_setting("per_ip_limits") is False
    with pytest.raises(ops.OpsError):
        ops.set_setting_cli(cfg, "sandbox_ok", "true")


# ---- selftest: fail closed (O-08) with a fake engine ---------------------------------------------------------------
class DeadEngine:
    def __init__(self, *a, **k): pass
    def ping(self): return False
    def image_id(self): return None


def test_O08_selftest_fails_closed_when_engine_is_down(cfg, monkeypatch):
    from hub import sandbox
    monkeypatch.setattr(sandbox, "Engine", DeadEngine)
    db.set_setting("sandbox_ok", True)
    res = ops.selftest(cfg)
    assert res["ok"] is False and res["sandbox_ok"] is False
    assert db.get_setting("sandbox_ok") is False
    assert any(c["name"] == "engine" and not c["ok"] for c in res["checks"])
    assert "FAIL" in ops.format_report(res)


class NoImageEngine(DeadEngine):
    loaded = None
    def ping(self): return True
    def load_image(self, tar): NoImageEngine.loaded = tar; raise RuntimeError("boom")


def test_O54_missing_image_triggers_reload_from_bundled_tar(cfg, monkeypatch, tmp_path):
    from hub import sandbox
    tar = tmp_path / "chub-sandbox-1.tar"; tar.write_bytes(b"x")
    monkeypatch.setenv("CHUB_IMAGE_TAR", str(tar))
    monkeypatch.setattr(sandbox, "Engine", NoImageEngine)
    res = ops.selftest(cfg)
    assert NoImageEngine.loaded == tar
    img = next(c for c in res["checks"] if c["name"] == "sandbox_image")
    assert not img["ok"] and "reload failed" in img["detail"]
    assert res["sandbox_ok"] is False


def test_O16_clock_before_bundle_date_is_a_failed_check(cfg, monkeypatch):
    from hub import sandbox
    monkeypatch.setattr(sandbox, "Engine", DeadEngine)
    fc = clock.FakeClock("2020-01-01T00:00:00Z"); clock.use(fc)
    try:
        res = ops.selftest(cfg)
    finally:
        clock.reset()
    assert next(c for c in res["checks"] if c["name"] == "clock")["ok"] is False
