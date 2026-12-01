"""Clock jumps (L-26, O-49), machine moves (T-11, O-42), admin settings + audit revert (A-03), CSV guard (O-50)."""
from __future__ import annotations

from hub import challenges, clock, db, machine, scheduler
from hub.api.admin import csv_cell
from tests.api.conftest import setup_teacher
from tests.api.test_challenges_groups import force_state, new_challenge


def test_O49_jump_past_end_pauses_and_asks(client, cfg, fake_clock):
    setup_teacher(client, cfg)
    new_challenge(client)                                    # end 2026-12-20 09:00
    force_state("fruit-2026", "open")
    wall0, mono0 = clock.ts(), clock.monotonic()
    fake_clock.jump(25 * 86400)                              # wall jumps past the end, monotonic does not
    delta = scheduler.check_clock_jump(wall0, mono0, clock.ts(), clock.monotonic())
    assert delta and delta > 0
    ch = challenges.by_slug("fruit-2026")
    assert ch["state"] == "paused" and clock.to_ts(ch["end_at"]) > clock.ts()
    assert db.scalar("SELECT count(*) FROM notifications WHERE kind='clock_jump_paused'") == 1
    assert db.get_setting("clock_jump")["delta_s"] > 0


def test_L26_small_drift_is_not_a_jump(client, cfg, fake_clock):
    setup_teacher(client, cfg)
    w, m = clock.ts(), clock.monotonic()
    fake_clock.advance(3600)
    assert scheduler.check_clock_jump(w, m, clock.ts(), clock.monotonic()) is None


def test_T11_O42_machine_change_needs_calibration(client, cfg, monkeypatch):
    setup_teacher(client, cfg)
    assert machine.check_on_start() is False                 # first start records the fingerprint
    db.run("INSERT INTO streaks(entrant_id, content_hash, count, settled, updated_at) VALUES(1,'c',2,0,'x')")
    db.run("INSERT INTO streaks(entrant_id, content_hash, count, settled, updated_at) VALUES(2,'d',3,1,'x')")
    monkeypatch.setattr(machine, "fingerprint", lambda: "other-machine")
    assert machine.check_on_start() is True
    assert db.get_setting("needs_calibration") is True
    assert db.scalar("SELECT count FROM streaks WHERE entrant_id=1") == 0     # building streak reset
    assert db.scalar("SELECT settled FROM streaks WHERE entrant_id=2") == 1   # settled exclusion stays


def test_A03_site_setting_revert(client, cfg):
    setup_teacher(client, cfg)
    client.patch("/api/admin/settings", json={"site_name": "Robotics Club"})
    batch = db.scalar("SELECT batch_id FROM audit WHERE action='site.setting' ORDER BY id DESC LIMIT 1")
    r = client.post("/api/admin/audit/revert", json={"batch_id": batch, "password": "Correct-Horse-9"})
    assert r.status_code == 200 and db.get_setting("site_name") == "Challenge Hub"


def test_A03_revert_conflict(client, cfg):
    setup_teacher(client, cfg)
    client.patch("/api/admin/settings", json={"site_name": "A"})
    b1 = db.scalar("SELECT batch_id FROM audit WHERE action='site.setting' ORDER BY id DESC LIMIT 1")
    client.patch("/api/admin/settings", json={"site_name": "B"})
    r = client.post("/api/admin/audit/revert", json={"batch_id": b1, "password": "Correct-Horse-9"})
    assert r.status_code == 409 and r.json()["error"] == "revert_conflict"


def test_O50_csv_formula_guard():
    assert csv_cell("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert csv_cell("-5") == "'-5" and csv_cell("Minsu") == "Minsu" and csv_cell(None) == ""


def test_A11_audit_csv_has_bom(client, cfg):
    setup_teacher(client, cfg)
    r = client.get("/api/admin/audit.csv")
    assert r.status_code == 200 and r.content.startswith("﻿".encode())


def test_S11_inline_boot_script_allowed_by_hash_only(client, tmp_path, monkeypatch):
    import base64
    import hashlib

    from hub import app as app_mod
    idx = tmp_path / "index.html"
    boot = "document.documentElement.dataset.theme='midnight'"
    idx.write_text(f"<html><head><script>{boot}</script><script src='/static/app/x.js'></script></head></html>")
    monkeypatch.setattr(app_mod, "STATIC_DIR", tmp_path)
    app_mod._csp_cache["mtime"] = None
    v = app_mod.csp()
    h = base64.b64encode(hashlib.sha256(boot.encode()).digest()).decode()
    assert f"'sha256-{h}'" in v and "'unsafe-inline'" not in v.split("script-src")[1].split(";")[0]


def test_A03_revert_needs_password(client, cfg):
    setup_teacher(client, cfg)
    client.patch("/api/admin/settings", json={"site_name": "Robotics Club"})
    batch = db.scalar("SELECT batch_id FROM audit WHERE action='site.setting' ORDER BY id DESC LIMIT 1")
    assert client.post("/api/admin/audit/revert", json={"batch_id": batch, "password": "nope"}).status_code == 403
