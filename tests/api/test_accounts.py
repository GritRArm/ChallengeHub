"""Accounts & web security: P-xx and S-xx rows of docs/edge-cases.md."""
from __future__ import annotations

import io
import threading

from PIL import Image

from hub import clock, db, security, users
from tests.api.conftest import setup_teacher, signup


def login(c, username, password="Good-Pass-123", remember=False):
    return c.post("/api/login", json={"username": username, "password": password, "remember": remember})


def approve(teacher_client, uid, role=None):
    r = teacher_client.post(f"/api/users/{uid}/approve", json={"role": role} if role else {})
    assert r.status_code == 200, r.text
    return r.json()["user"]


# ------------------------------------------------------------------------------------------- setup
def test_P01_setup_once_then_409(client, cfg, new_client):
    setup_teacher(client, cfg)
    assert not security.setup_code_path(cfg.data_dir).exists()
    other = new_client()
    r = other.post("/api/setup", json={"code": "X", "username": "t2", "password": "Correct-Horse-9",
                                       "name": "T", "nickname": "Tee"})
    assert r.status_code == 409 and r.json()["error"] == "setup_done"


def test_P01_parallel_setup_creates_one_teacher(app, cfg, new_client):
    clients = [new_client() for _ in range(4)]          # start the app first (lifespan opens the DB)
    code = security.ensure_setup_code(cfg.data_dir)
    results = []

    def go(i):
        r = clients[i].post("/api/setup", json={"code": code, "username": f"teach{i}",
                                                "password": "Correct-Horse-9", "name": "T", "nickname": f"Teach{i}"})
        results.append(r.status_code)
    threads = [threading.Thread(target=go, args=(i,)) for i in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert results.count(200) == 1
    assert db.scalar("SELECT count(*) FROM users WHERE role='teacher'") == 1


def test_P02_wrong_setup_code_throttled(client, cfg):
    security.ensure_setup_code(cfg.data_dir)
    for _ in range(10):
        r = client.post("/api/setup", json={"code": "WRONG", "username": "t1", "password": "Correct-Horse-9",
                                            "name": "T", "nickname": "Tee"})
        assert r.status_code == 403
    r = client.post("/api/setup", json={"code": "WRONG", "username": "t1", "password": "Correct-Horse-9",
                                        "name": "T", "nickname": "Tee"})
    assert r.status_code == 429


def test_P03_signup_cannot_choose_teacher(client, cfg, new_client):
    setup_teacher(client, cfg)
    s = new_client()
    r = signup(s, "sneaky", "Sneaky", role="teacher")
    assert r.status_code == 201
    u = users.by_username("sneaky")
    assert u["role"] == "student" and u["requested_role"] == "student" and u["status"] == "pending"


def test_P04_last_teacher_protected(client, cfg):
    t = setup_teacher(client, cfg)
    r = client.post(f"/api/users/{t['id']}/disable")
    assert r.status_code == 409 and r.json()["error"] == "last_teacher"
    r = client.post(f"/api/users/{t['id']}/role", json={"role": "student", "password": "Correct-Horse-9"})
    assert r.status_code == 409


def test_P05_reset_teacher_cli(client, cfg, capsys):
    setup_teacher(client, cfg)
    from hub import cli
    assert cli.main(["--data", str(cfg.data_dir), "reset-teacher", "teacher1"]) == 0
    out = capsys.readouterr().out
    pw = out.split(": ", 1)[1].split()[0]
    assert users.by_username("teacher1")["must_change"] == 1
    assert security.verify_password(pw, users.by_username("teacher1")["pw_hash"])


def test_P06_teacher_resets_student_password(client, cfg, new_client):
    setup_teacher(client, cfg)
    s = new_client()
    uid = signup(s, "minsu", "Minsu").json()["user"]["id"]
    approve(client, uid)
    r = client.post(f"/api/users/{uid}/reset-password", json={})
    temp = r.json()["temp_password"]
    assert len(temp) == 12
    assert s.get("/api/me").status_code == 401                     # sessions ended
    s2 = new_client()
    assert login(s2, "minsu", temp).status_code == 200
    r = s2.get("/api/state")
    assert r.json()["user"]["must_change"] is True
    assert s2.patch("/api/me", json={"nickname": "Other"}).json()["error"] == "must_change_password"


def test_P07_password_rules():
    assert security.password_problem("short") == "password_short"
    assert security.password_problem("x" * 201) == "password_long"
    assert security.password_problem("password123") == "password_weak"
    assert security.password_problem("aaaaaaaaaa") == "password_weak"
    assert security.password_problem("minsu-is-great", "minsu") == "password_contains_name"
    assert security.password_problem("  Good-Pass-123  ") is None       # never trimmed


def test_P08_username_rules(client, cfg, new_client):
    setup_teacher(client, cfg)
    s = new_client()
    assert signup(s, "ab", "Abby").json()["error"] == "username_invalid"
    assert signup(s, "admin", "Admin2").json()["error"] == "username_reserved"
    assert signup(s, "Minsu", "Minsu").status_code == 201
    s2 = new_client()
    assert signup(s2, "minsu", "Minsu2").json()["error"] == "username_taken"   # case-insensitive


def test_P09_real_name_rejects_bidi(client, cfg, new_client):
    setup_teacher(client, cfg)
    s = new_client()
    r = s.post("/api/signup", json={"username": "evil1", "password": "Good-Pass-123", "name": "Kim‮evil",
                                    "nickname": "Evil", "gogs_url": "x"})
    assert r.json()["error"] == "name_text_bad_chars"


def test_P10_nickname_confusables_and_reserved(client, cfg, new_client):
    setup_teacher(client, cfg)
    a = new_client()
    assert signup(a, "user_a", "Minsu").status_code == 201
    b = new_client()
    assert signup(b, "user_b", "minsu").json()["error"] == "nickname_taken"
    db.set_setting("nickname_scripts", ["LATIN", "CYRILLIC"])
    c = new_client()
    assert signup(c, "user_c", "Мinsu").json()["error"] == "nickname_taken"   # Cyrillic М
    d = new_client()
    assert signup(d, "user_d", "every-one").json()["error"] == "nickname_reserved"
    assert security.nickname_problem("a b") == "nickname_chars"
    assert security.nickname_problem("x@y") == "nickname_chars"
    assert security.nickname_problem("\U0001F600ok") == "nickname_chars"


def test_P11_nickname_script_limited_to_fonts():
    assert security.nickname_problem("민수") == "nickname_script"
    assert security.nickname_problem("민수", {"LATIN", "HANGUL"}) is None


def _png(w=600, h=400, mode="RGB", exif_orientation=None):
    im = Image.new(mode, (w, h), (200, 50, 50) if mode == "RGB" else None)
    out = io.BytesIO()
    if exif_orientation:
        ex = Image.Exif()
        ex[0x0112] = exif_orientation
        ex[0x8825] = {1: "N"}                       # GPS block
        im.save(out, "JPEG", exif=ex.tobytes())
    else:
        im.save(out, "PNG")
    return out.getvalue()


def test_P13_avatar_type_by_magic_bytes(client, cfg):
    setup_teacher(client, cfg)
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    r = client.post("/api/me/avatar", content=svg, headers={"X-CHUB": "1"})
    assert r.json()["error"] == "avatar_type"
    r = client.post("/api/me/avatar", content=b"x" * (6 * 1024 * 1024), headers={"X-CHUB": "1"})
    assert r.status_code == 413 or r.json()["error"] == "avatar_too_large"


def test_P14_avatar_processed_and_metadata_stripped(client, cfg, app):
    setup_teacher(client, cfg)
    r = client.post("/api/me/avatar", content=_png(800, 300, exif_orientation=6), headers={"X-CHUB": "1"})
    assert r.status_code == 200, r.text
    url = r.json()["avatar"]
    img = client.get(url)
    assert img.status_code == 200 and img.headers["content-type"] == "image/webp"
    im = Image.open(io.BytesIO(img.content))
    assert im.size == (256, 256)
    assert not im.getexif()


def test_P17_signup_closed(client, cfg, new_client):
    setup_teacher(client, cfg)
    db.set_setting("signup_open", False)
    assert signup(new_client(), "late1", "Late").json()["error"] == "signup_closed"


def test_P18_pending_user_limited_session(client, cfg, new_client):
    setup_teacher(client, cfg)
    s = new_client()
    r = signup(s, "minsu", "Minsu")
    assert r.json()["limited"] is True
    assert s.get("/api/me").status_code == 200
    assert s.get("/api/users").status_code == 403
    assert s.patch("/api/me", json={"nickname": "Zed"}).json()["error"] == "waiting_for_approval"
    uid = r.json()["user"]["id"]
    approve(client, uid)
    me = s.get("/api/me").json()
    assert me["limited"] is False and me["user"]["status"] == "active"     # upgraded in place


def test_P19_reject_and_reapply_max_three(client, cfg, new_client):
    setup_teacher(client, cfg)
    s = new_client()
    uid = signup(s, "minsu", "Minsu").json()["user"]["id"]
    for i in range(3):
        r = client.post(f"/api/users/{uid}/reject", json={"reason": "Use your real name"})
        assert r.json()["user"]["reject_reason"] == "Use your real name"
        r = s.post("/api/signup/edit", json={"name": f"Kim Minsu {i}"})
        assert r.json()["user"]["status"] == "pending"
    client.post(f"/api/users/{uid}/reject", json={"reason": "again"})
    assert s.post("/api/signup/edit", json={"name": "Kim"}).json()["error"] == "reapply_limit"


def test_P20_stale_pending_deleted(client, cfg, new_client, fake_clock):
    setup_teacher(client, cfg)
    signup(new_client(), "ghost", "Ghost")
    fake_clock.advance(31 * 86400)
    assert users.purge_stale() == 1
    assert users.by_username("ghost") is None
    assert signup(new_client(), "ghost2", "Ghost").status_code == 201     # nickname freed


def test_P21_disable_kills_sessions(client, cfg, new_client):
    setup_teacher(client, cfg)
    s = new_client()
    uid = signup(s, "minsu", "Minsu").json()["user"]["id"]
    approve(client, uid)
    assert s.get("/api/me").status_code == 200
    client.post(f"/api/users/{uid}/disable")
    assert s.get("/api/me").status_code == 401
    assert login(new_client(), "minsu").json()["error"] == "account_disabled"


def test_P22_idle_timeout_and_remember(client, cfg, new_client, fake_clock):
    setup_teacher(client, cfg)
    s = new_client()
    uid = signup(s, "minsu", "Minsu").json()["user"]["id"]
    approve(client, uid)
    a, b = new_client(), new_client()
    assert login(a, "minsu").status_code == 200
    assert login(b, "minsu", remember=True).status_code == 200
    fake_clock.advance(3 * 3600)
    assert a.get("/api/me").status_code == 401
    assert b.get("/api/me").status_code == 200
    b.post("/api/me/logout-others")
    assert s.get("/api/me").status_code == 401


def test_P23_role_change_applies_at_once(client, cfg, new_client):
    setup_teacher(client, cfg)
    s = new_client()
    uid = signup(s, "minsu", "Minsu").json()["user"]["id"]
    approve(client, uid)
    client.post(f"/api/users/{uid}/role", json={"role": "validator"})
    assert s.get("/api/me").json()["user"]["role"] == "validator"


def test_P24_student_to_validator_blocked_with_open_entry(client, cfg, new_client):
    setup_teacher(client, cfg)
    s = new_client()
    uid = signup(s, "minsu", "Minsu").json()["user"]["id"]
    approve(client, uid)
    now = clock.iso()
    cid = db.insert("INSERT INTO challenges(slug, title, state, secret, created_at) VALUES('c1','C','open','s',?)",
                    (now,))
    db.insert("INSERT INTO entrants(challenge_id, kind, user_id, joined_at) VALUES(?, 'user', ?, ?)", (cid, uid, now))
    r = client.post(f"/api/users/{uid}/role", json={"role": "validator"})
    assert r.status_code == 409 and r.json()["error"] == "has_open_entries"


def test_P27_remove_anonymizes(client, cfg, new_client):
    setup_teacher(client, cfg)
    s = new_client()
    uid = signup(s, "minsu", "Minsu").json()["user"]["id"]
    approve(client, uid)
    db.insert("INSERT INTO channels(kind, name, created_at) VALUES('general','general',?)", (clock.iso(),))
    db.insert("INSERT INTO messages(channel_id, author_id, body, created_at) VALUES(1, ?, 'hi', ?)", (uid, clock.iso()))
    assert client.post(f"/api/users/{uid}/remove", json={"password": "Correct-Horse-9"}).status_code == 200
    u = users.get(uid)
    assert u["status"] == "removed" and u["nickname"] == f"Removed user #{uid}" and u["gogs_uid"] is None
    assert db.scalar("SELECT count(*) FROM messages WHERE author_id=?", (uid,)) == 1


def test_P27_remove_pending_hard_deletes(client, cfg, new_client):
    setup_teacher(client, cfg)
    uid = signup(new_client(), "minsu", "Minsu").json()["user"]["id"]
    client.post(f"/api/users/{uid}/remove", json={"password": "Correct-Horse-9"})
    assert users.get(uid) is None


def test_P29_nickname_once_per_week(client, cfg, new_client, fake_clock):
    setup_teacher(client, cfg)
    s = new_client()
    uid = signup(s, "minsu", "Minsu").json()["user"]["id"]
    approve(client, uid)
    assert s.patch("/api/me", json={"nickname": "Minsu2"}).status_code == 200
    assert s.patch("/api/me", json={"nickname": "Minsu3"}).json()["error"] == "nickname_once_a_week"
    fake_clock.advance(8 * 86400)
    assert login(s, "minsu").status_code == 200
    assert s.patch("/api/me", json={"nickname": "Minsu3"}).status_code == 200


# ------------------------------------------------------------------------------------------- security
def test_S01_bruteforce_throttled_and_same_error(client, cfg, new_client):
    setup_teacher(client, cfg)
    s = new_client()
    for _ in range(5):
        assert login(s, "teacher1", "wrong-password").json()["error"] == "login_wrong"
    assert login(s, "teacher1", "Correct-Horse-9").status_code == 429
    assert login(s, "nobody-here", "x").json()["error"] == "login_wrong"


def test_S02_per_ip_off_uses_account_limit(client, cfg, new_client):
    setup_teacher(client, cfg)
    db.set_setting("per_ip_limits", False)
    s = new_client()
    for _ in range(6):
        login(s, "teacher1", "wrong-password")
    assert login(s, "teacher1", "Correct-Horse-9").status_code == 200     # 5/IP rule off; 50/account not hit


def test_S03_csrf_header_required(client, cfg):
    setup_teacher(client, cfg)
    r = client.post("/api/logout", csrf=False)
    assert r.status_code == 403 and r.json()["error"] == "csrf"


def test_S04_new_token_each_login(client, cfg, new_client):
    setup_teacher(client, cfg)
    a = new_client()
    login(a, "teacher1", "Correct-Horse-9")
    t1 = a.tc.cookies.get(security.SESSION_COOKIE)
    login(a, "teacher1", "Correct-Horse-9")
    assert a.tc.cookies.get(security.SESSION_COOKIE) != t1


def test_S05_forbidden_reads_are_404(client, cfg, new_client):
    setup_teacher(client, cfg)
    s = new_client()
    uid = signup(s, "minsu", "Minsu").json()["user"]["id"]
    approve(client, uid)
    assert s.get("/api/users").status_code == 404


def test_S07_role_cannot_be_written(client, cfg, new_client):
    setup_teacher(client, cfg)
    s = new_client()
    uid = signup(s, "minsu", "Minsu").json()["user"]["id"]
    approve(client, uid)
    r = s.patch("/api/me", json={"role": "teacher"})
    assert r.status_code == 400 and r.json()["error"] == "unknown_fields"
    assert users.get(uid)["role"] == "student"


def test_S08_unknown_fields_rejected(client, cfg):
    security.ensure_setup_code(cfg.data_dir)
    r = client.post("/api/signup", json={"username": "x1x", "password": "p", "name": "n", "nickname": "n",
                                         "gogs_url": "u", "status": "active"})
    assert r.status_code == 400 and r.json()["fields"] == ["status"]


def test_S11_security_headers(client):
    r = client.get("/api/state")
    assert r.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"


def test_S12_unknown_host_refused(client):
    r = client.get("/api/state", headers={"Host": "evil.example.com"})
    assert r.status_code == 421
    assert client.get("/api/state", headers={"Host": "192.168.45.10:8090"}).status_code == 200
    db.set_setting("allowed_hosts", ["hub.school.lan"])
    assert client.get("/api/state", headers={"Host": "hub.school.lan"}).status_code == 200


def test_S13_teacher_promotion_needs_password(client, cfg, new_client):
    setup_teacher(client, cfg)
    s = new_client()
    uid = signup(s, "minsu", "Minsu").json()["user"]["id"]
    approve(client, uid)
    r = client.post(f"/api/users/{uid}/role", json={"role": "teacher"})
    assert r.json()["error"] == "password_wrong"
    r = client.post(f"/api/users/{uid}/role", json={"role": "teacher", "password": "Correct-Horse-9"})
    assert r.status_code == 200


def test_A08_audit_chain_intact_and_detects_tamper(client, cfg, new_client):
    from hub import audit
    setup_teacher(client, cfg)
    signup(new_client(), "minsu", "Minsu")
    assert audit.verify_chain() == (True, None)
    db.run("DROP TRIGGER audit_no_update")
    db.run("UPDATE audit SET reason='edited' WHERE id=1")
    good, bad = audit.verify_chain()
    assert not good and bad == 1
