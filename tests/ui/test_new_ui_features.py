"""Browser tests for four screens that had a server endpoint but no UI: chat moderation (H-09 H-10 H-12 H-25), group avatar
(GR-09), model pre-label (D-41 D-42) and unlink Gogs (G-05); plus keyboard drawing in the labeling tool (O-53).

A real hub (tests/ui/seed_demo.py) serves a TEMP build of web/ (vite build into a temp folder; static/app is never touched).
Every click is asserted through the API as well, and every page must have 0 page errors.
Run: .venv/bin/python -m pytest -q -p no:cacheprovider tests/ui/test_new_ui_features.py
"""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from PIL import Image
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import seed_demo  # noqa: E402
from conftest_real import ALLOWED_NOISE, ui_login, wait_js  # noqa: E402

ROOT = seed_demo.ROOT
SLUG = "fruit-2026"
GSLUG = "signs-groups"
PW = seed_demo.PASSWORD
NODE_BIN = ROOT / ".tools" / "node" / "bin"


# ------------------------------------------------------------------------------------------------ fixtures
@pytest.fixture(scope="module")
def site(tmp_path_factory):
    import hub.app as hub_app
    tmp = tmp_path_factory.mktemp("newui")
    out = tmp / "build"
    env = {**os.environ, "PATH": f"{NODE_BIN}:{os.environ['PATH']}"}
    r = subprocess.run([str(ROOT / "web/node_modules/.bin/vite"), "build", "--outDir", str(out), "--emptyOutDir"], cwd=ROOT / "web",
                       env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    static = tmp / "static"
    shutil.copytree(ROOT / "static", static, ignore=shutil.ignore_patterns("app", "index.html"))
    shutil.copytree(out, static / "app", ignore=shutil.ignore_patterns("index.html"))
    shutil.copy2(out / "index.html", static / "index.html")
    old = hub_app.STATIC_DIR
    hub_app.STATIC_DIR = static
    try:
        with seed_demo.start_demo() as demo:
            yield demo
    finally:
        hub_app.STATIC_DIR = old


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


class Page:
    """One signed-in browser page that collects page errors and console errors."""

    def __init__(self, browser, demo, who: str, width=1280, height=860, chat=False):
        self.ctx = browser.new_context(viewport={"width": width, "height": height})
        self.ctx.add_init_script("try { localStorage.setItem('chub.slug', 'fruit-2026'); %s } catch (e) {}"
                                 % ("localStorage.setItem('chub.chatOpen','1');" if chat else ""))
        self.page = self.ctx.new_page()
        self.errors: list[str] = []
        self.page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" and not m.text.startswith(ALLOWED_NOISE) else None)
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        user, pw = seed_demo.TEACHER if who == "teacher" else (who, PW)
        ui_login(self.page, demo.url, user, pw)
        self.demo = demo

    def close(self):
        assert self.errors == [], self.errors
        self.ctx.close()


def chat_channel(demo, client) -> dict:
    """The channel the chat panel opens first (same rule as ChatPanel.load)."""
    chans = client.get("/api/channels").json()["channels"]
    return next((c for c in chans if c["kind"] == "challenge"), None) or next(c for c in chans if c["kind"] == "general")


def hscroll(page) -> list[int]:
    return page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")


# ------------------------------------------------------------------------------------------------ 1. chat moderation
def test_chat_teacher_pins_and_unpins_and_students_only_see_pins(browser, site):
    demo = site
    t = demo.teacher
    cid = chat_channel(demo, t)["id"]
    s = demo.login("minsu")
    text = f"pin me {int(time.time())}"
    mid = s.post(f"/api/channels/{cid}/messages", json={"body": text}).json()["message"]["id"]
    tp = Page(browser, demo, "teacher", chat=True)
    p = tp.page
    p.wait_for_selector(f".chat .msg:has-text('{text}')")
    assert p.locator("[data-testid=chat-mod]").count() == 1                          # the teacher menu exists
    msg = p.locator(f".chat .msg:has-text('{text}')")
    msg.hover()
    msg.locator("[data-testid=msg-pin]").click()
    p.wait_for_selector(f".chat .msg.pinned:has-text('{text}')")
    assert mid in [m["id"] for m in t.get(f"/api/channels/{cid}/pins").json()["messages"]]         # through the API
    assert p.locator("[data-testid=pinned-mark]").count() >= 1
    # a student sees the mark and the Pinned view, but none of the teacher controls
    sp = Page(browser, demo, "minsu", chat=True)
    sp.page.wait_for_selector(f".chat .msg.pinned:has-text('{text}')")
    assert sp.page.locator("[data-testid=chat-mod], [data-testid=msg-pin], [data-testid=msg-mute], [data-testid=msg-history]").count() == 0
    sp.page.locator("[data-testid=chat-pins]").click()
    sp.page.wait_for_selector(f".pinlist .pin:has-text('{text}')")
    assert sp.page.locator(".pinlist button[aria-label='Unpin message']").count() == 0
    sp.close()
    # the teacher's Pinned view: click jumps to the message (loaded) and flashes it; then bury it and jump to an unloaded one
    p.locator("[data-testid=chat-pins]").click()
    p.wait_for_selector(f".pinlist .pin:has-text('{text}')")
    p.locator(f".pinlist .pin:has-text('{text}') .pj").click()
    p.wait_for_selector(f".chat .msg.flash:has-text('{text}')")
    for i in range(55):
        assert t.post(f"/api/channels/{cid}/messages", json={"body": f"filler {i} {int(time.time())}"}).status_code == 201   # teacher: no flood limit
        demo.fake_clock.advance(2)
    p.reload()
    p.wait_for_selector(".chat .composer textarea")
    assert p.locator(f".chat .msg:has-text('{text}')").count() == 0                  # not among the last 50
    p.locator("[data-testid=chat-pins]").click()
    p.locator(f".pinlist .pin:has-text('{text}') .pj").click()
    p.wait_for_selector(f".chat .msg:has-text('{text}')")                            # loaded around it
    p.wait_for_selector(".chat .latest")
    p.click(".chat .latest")
    p.wait_for_selector(".chat .latest", state="detached")
    # unpin from the Pinned view
    p.locator("[data-testid=chat-pins]").click()
    p.locator(f".pinlist .pin:has-text('{text}') button[aria-label='Unpin message']").click()
    p.wait_for_selector(f".pinlist .pin:has-text('{text}')", state="detached")
    assert t.get(f"/api/channels/{cid}/pins").json()["messages"] == []
    tp.close()


def test_chat_teacher_sees_edit_history(browser, site):
    demo = site
    t = demo.teacher
    cid = chat_channel(demo, t)["id"]
    a = demo.login("aiko")
    old, new = f"first draft {int(time.time())}", f"final text {int(time.time())}"
    mid = a.post(f"/api/channels/{cid}/messages", json={"body": old}).json()["message"]["id"]
    assert a.patch(f"/api/messages/{mid}", json={"body": new}).status_code == 200
    tp = Page(browser, demo, "teacher", chat=True)
    p = tp.page
    p.wait_for_selector(f".chat .msg:has-text('{new}')")
    assert p.locator(".chat .msg:has-text('%s') .edmark" % new).count() == 1          # everyone sees the mark
    plain = Page(browser, demo, "minsu", chat=True)
    plain.page.wait_for_selector(f".chat .msg:has-text('{new}') .edmark")
    assert plain.page.locator("[data-testid=msg-history]").count() == 0 and plain.page.locator("button.edmark").count() == 0
    plain.close()
    msg = p.locator(f".chat .msg:has-text('{new}')")
    msg.hover()
    msg.locator("[data-testid=msg-history]").click()
    p.wait_for_selector("[data-testid=history-list]")
    assert old in p.inner_text("[data-testid=history-list]")
    assert [h["body"] for h in t.get(f"/api/messages/{mid}/history").json()["history"]] == [old]
    p.keyboard.press("Escape")
    tp.close()


def test_chat_lock_slow_mode_and_mute_with_lift(browser, site):
    demo = site
    t = demo.teacher
    ch = chat_channel(demo, t)
    cid = ch["id"]
    tp = Page(browser, demo, "teacher", chat=True)
    sp = Page(browser, demo, "omar", chat=True)
    p, q = tp.page, sp.page
    p.wait_for_selector(".chat .composer textarea")
    q.wait_for_selector(".chat .composer textarea")
    assert q.locator(".chat .composer textarea").is_enabled()
    # lock: the student's composer is switched off and a "Locked" chip shows to everyone, through the shared poll
    p.locator("[data-testid=chat-mod]").click()
    p.click(".chat .mi:has-text('Lock channel')")
    p.wait_for_selector("[data-testid=chat-locked]")
    assert [c["locked"] for c in t.get("/api/channels").json()["channels"] if c["id"] == cid] == [True]
    q.wait_for_selector("[data-testid=chat-locked]", timeout=20000)
    wait_js(q, "document.querySelector('.chat .composer textarea').disabled")
    assert "locked" in q.get_attribute(".chat .composer textarea", "placeholder").lower()
    assert q.locator("[data-testid=chat-mod]").count() == 0
    assert not demo.login("omar").post(f"/api/channels/{cid}/messages", json={"body": "x"}).is_success    # also refused by the server
    assert p.locator(".chat .composer textarea").is_enabled()                         # the teacher can still write
    p.locator("[data-testid=chat-mod]").click()
    p.click(".chat .mi:has-text('Unlock channel')")
    p.wait_for_selector("[data-testid=chat-locked]", state="detached")
    q.wait_for_selector("[data-testid=chat-locked]", state="detached", timeout=20000)
    wait_js(q, "!document.querySelector('.chat .composer textarea').disabled")
    # slow mode 30 s: shown to the student, and set on the server
    p.locator("[data-testid=chat-mod]").click()
    p.click(".chat .sl:has-text('30 s')")
    p.wait_for_selector("[data-testid=chat-slow]:has-text('30')")
    assert [c["slow_mode_s"] for c in t.get("/api/channels").json()["channels"] if c["id"] == cid] == [30]
    q.wait_for_selector("[data-testid=chat-slow]:has-text('30')", timeout=20000)
    assert "30" in q.inner_text(".chat .slownote")
    p.locator("[data-testid=chat-mod]").click()
    p.click(".chat .sl:has-text('Off')")
    p.wait_for_selector("[data-testid=chat-slow]", state="detached")
    assert [c["slow_mode_s"] for c in t.get("/api/channels").json()["channels"] if c["id"] == cid] == [0]
    # mute the author of a message for 1 hour, list the mute, lift it
    text = f"please mute me {int(time.time())}"
    q.fill(".chat textarea", text)
    q.keyboard.press("Enter")
    p.wait_for_selector(f".chat .msg:has-text('{text}')", timeout=20000)
    msg = p.locator(f".chat .msg:has-text('{text}')")
    msg.hover()
    msg.locator("[data-testid=msg-mute]").click()
    p.select_option("#mu-d", "1h")
    p.click("[role=dialog] button:has-text('Mute')")
    p.wait_for_selector("[role=dialog]", state="detached")
    mutes = t.get(f"/api/channels/{cid}/mutes").json()["mutes"]
    assert len(mutes) == 1 and mutes[0]["scope"] == "channel" and mutes[0]["until"]
    r = demo.login("omar").post(f"/api/channels/{cid}/messages", json={"body": "muted?"})
    assert r.status_code == 403 and r.json()["error"] == "muted"
    q.fill(".chat textarea", "still here?")
    q.keyboard.press("Enter")
    q.wait_for_selector(".chat .senderr:has-text('muted')")                          # the student gets the server's text
    q.wait_for_selector(".chat .composer textarea[disabled]")
    p.locator("[data-testid=chat-mod]").click()
    p.click(".chat .mi:has-text('Muted people')")
    p.wait_for_selector("[data-testid=mute-list] li:has-text('Omar')")
    p.click("[data-testid=mute-list] li:has-text('Omar') button:has-text('Lift')")
    p.wait_for_selector("[data-testid=mute-list]", state="detached")                  # list is empty now
    assert t.get(f"/api/channels/{cid}/mutes").json()["mutes"] == []
    assert demo.login("omar").post(f"/api/channels/{cid}/messages", json={"body": "back again"}).status_code == 201
    sp.close()
    tp.close()


def test_chat_moderation_menu_fits_a_phone(browser, site):
    demo = site
    tp = Page(browser, demo, "teacher", width=390, height=844)
    p = tp.page
    p.click("nav.bar button:has-text('Chat')")
    p.wait_for_selector(".chat.sheet .composer textarea")
    p.locator("[data-testid=chat-mod]").click()
    p.wait_for_selector(".chat .sl")
    assert hscroll(p)[0] <= hscroll(p)[1]
    box = p.locator(".chat .menu").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 390
    p.click(".chat .mi:has-text('Lock channel')")
    p.wait_for_selector("[data-testid=chat-locked]")
    assert hscroll(p)[0] <= hscroll(p)[1]
    p.locator("[data-testid=chat-mod]").click()
    p.click(".chat .mi:has-text('Unlock channel')")
    tp.close()


# ------------------------------------------------------------------------------------------------ 2. group avatar
def _png(color=(200, 40, 40)) -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (300, 200), color).save(b, "PNG")
    return b.getvalue()


def test_group_leader_uploads_and_replaces_the_group_picture(browser, site):
    demo = site
    # a plain member cannot (no control), the leader (Aiko) can
    mp = Page(browser, demo, "minsu")
    mp.page.goto(f"{demo.url}/c/{GSLUG}/group")
    mp.page.wait_for_selector(".members")
    assert mp.page.locator("[data-testid=group-avatar]").count() == 0
    mp.close()
    lp = Page(browser, demo, "aiko")
    p = lp.page
    p.goto(f"{demo.url}/c/{GSLUG}/group")
    p.wait_for_selector("[data-testid=group-avatar]", state="attached")
    api = demo.login("aiko")
    gid = next(g["id"] for g in api.get(f"/api/challenges/{GSLUG}/groups").json()["groups"] if g["name"] == "Falcon")
    assert next(g for g in api.get(f"/api/challenges/{GSLUG}/groups").json()["groups"] if g["id"] == gid)["avatar"] is None
    p.set_input_files("[data-testid=group-avatar]", {"name": "falcon.png", "mimeType": "image/png", "buffer": _png()})
    p.wait_for_selector("text=Group picture updated")
    first = next(g for g in api.get(f"/api/challenges/{GSLUG}/groups").json()["groups"] if g["id"] == gid)["avatar"]
    assert first and first.startswith("/api/blob/avatar/")
    wait_js(p, "!!document.querySelector('.grp header img')")
    # replace it with another picture
    p.set_input_files("[data-testid=group-avatar]", {"name": "falcon2.png", "mimeType": "image/png", "buffer": _png((20, 60, 200))})
    wait_js(p, f"document.querySelector('.grp header img') && !document.querySelector('.grp header img').src.endsWith({json.dumps(first)})")
    second = next(g for g in api.get(f"/api/challenges/{GSLUG}/groups").json()["groups"] if g["id"] == gid)["avatar"]
    assert second and second != first
    # a refusal shows the server's text
    p.set_input_files("[data-testid=group-avatar]", {"name": "notes.png", "mimeType": "image/png", "buffer": b"this is not a picture"})
    p.wait_for_selector(".banner[role=alert]")
    assert p.inner_text(".banner[role=alert]").strip() in ("This picture could not be read. Try another file.", "Use a PNG, JPG, WebP or GIF picture.")
    assert next(g for g in api.get(f"/api/challenges/{GSLUG}/groups").json()["groups"] if g["id"] == gid)["avatar"] == second
    lp.close()


# ------------------------------------------------------------------------------------------------ 3. model pre-label
@pytest.fixture(scope="module")
def prelabel_world(site):
    """A baseline model, one image without labels, a controllable sandbox and a thread that runs the queued jobs."""
    from hub import app_state, clock, db
    from hub.sandbox import driver
    demo = site
    cid = demo.cid
    eid = db.insert("INSERT INTO entrants(challenge_id, kind, baseline_name, joined_at) VALUES(?,?,?,?)", (cid, "baseline", "yolo-base", clock.iso()))
    cmt = db.insert("INSERT INTO commits(challenge_id, entrant_id, sha, state, requested_at, activated_at, model_hash, content_hash) VALUES(?,?,?,?,?,?,?,?)",
                    (cid, eid, "e" * 40, "active", clock.iso(), clock.iso(), "m-base", "c-base"))
    snap = demo.cfg.path("snapshots", str(cmt))
    snap.mkdir(parents=True, exist_ok=True)
    (snap / "miner.py").write_text("# fake")
    blobs = app_state.blobs()
    ids = []
    for color in ((90, 140, 60), (60, 90, 140)):
        b = io.BytesIO()
        Image.new("RGB", (640, 480), color).save(b, "PNG")
        sha = blobs.put_bytes(b.getvalue())
        ids.append(db.insert("INSERT INTO images(sha, orig_sha, w, h, bytes, source, status, created_at) VALUES(?,?,?,?,?,?,?,?)",
                             (sha, sha, 640, 480, len(b.getvalue()), "teacher", "inbox", clock.iso())))
    state = {"mode": "crash"}

    def run(engine, snapshot_dir, images, limits, *, run_label, **kw):
        imgs = list(images)
        if state["mode"] == "crash":
            return driver.RunResult("own_fail", "crash", "crash at image 1", 0, [driver.ImageOut(imgs[0].ref, None, None, "crash")], 5.0, 0.1, "", 10)
        outs = [driver.ImageOut(i.ref, {"frame_id": 0, "boxes": [{"x1": 100, "y1": 80, "x2": 300, "y2": 260, "cls_id": 1, "conf": 0.9}]}, 20.0, None) for i in imgs]
        return driver.RunResult("ok", None, "", None, outs, 5.0, 0.1, "", 10)

    orig = driver.run_snapshot
    driver.run_snapshot = run
    stop = threading.Event()

    def worker():
        while not stop.is_set():
            try:
                demo.drain()
            except Exception:                                                   # noqa: BLE001 - a test thread must not die
                pass
            time.sleep(0.2)

    th = threading.Thread(target=worker, daemon=True)
    th.start()
    yield {"ids": ids, "state": state}
    stop.set()
    th.join(3)
    driver.run_snapshot = orig


def test_prelabel_failure_shows_category_and_retry_then_saves_v0_model(browser, site, prelabel_world):
    demo = site
    t = demo.teacher
    iid = prelabel_world["ids"][0]
    prelabel_world["state"]["mode"] = "crash"
    tp = Page(browser, demo, "teacher")
    p = tp.page
    p.goto(f"{demo.url}/c/{SLUG}/data/label/{iid}")
    p.wait_for_selector("button:has-text('Pre-label with a model')")
    p.click("button:has-text('Pre-label with a model')")
    p.wait_for_selector(".pre .t-err", timeout=30000)
    assert "Crashed" in p.inner_text(".pre .t-err") and "Nothing was written" in p.inner_text(".pre .t-err")      # D-41: category
    assert t.get(f"/api/gt/images/{iid}/labels").json()["head"] is None                                          # nothing written
    # the problem is gone: Retry runs a new job and writes version 0 'model'
    prelabel_world["state"]["mode"] = "ok"
    p.click(".pre button:has-text('Retry')")
    p.wait_for_selector(".top .chip:has-text('Model pre-label')", timeout=30000)
    head = t.get(f"/api/gt/images/{iid}/labels").json()["head"]
    assert head["version"] == 0 and head["author_kind"] == "model" and head["status"] != "reviewed" and len(head["boxes"]) == 1
    assert "Nothing counts until you save" in p.inner_text(".t-info")                                            # D-42 stated
    assert p.locator("button:has-text('Pre-label with a model')").is_disabled()                                  # only for unlabeled images
    # a person saves: a human version 1 that can be reviewed; the pre-label itself was never reviewed
    p.click("button:has-text('Save')")
    p.wait_for_selector("text=Saved")
    head = t.get(f"/api/gt/images/{iid}/labels").json()
    assert head["head"]["version"] == 1 and head["head"]["author_kind"] != "model"
    assert head["reviewed"] is None
    tp.close()


def test_prelabel_is_refused_for_validators_by_the_server(site, prelabel_world):
    demo = site
    iid = prelabel_world["ids"][1]
    r = demo.login("tariq").post(f"/api/challenges/{SLUG}/prelabel", json={"image_ids": [iid]})
    assert r.status_code == 403                                                  # validators are refused by the server


# ------------------------------------------------------------------------------------------------ 4. unlink Gogs
def test_teacher_unlinks_gogs_with_password_reentry(browser, site):
    demo = site
    t = demo.teacher
    uid = demo.entrants["Omar"]["uid"]
    assert next(u for u in t.get("/api/users?status=active").json()["users"] if u["id"] == uid)["gogs_state"] == "verified"
    tp = Page(browser, demo, "teacher")
    p = tp.page
    p.goto(f"{demo.url}/c/{SLUG}/admin")
    p.wait_for_selector(".seg")
    p.click(".seg button:has-text('Active')")
    p.fill("input[type=search]", "Omar")
    row = p.locator(".u:has-text('Omar')")
    row.wait_for()
    row.locator("button[aria-haspopup]").click()
    row.locator(".mi:has-text('Unlink Gogs')").click()
    p.wait_for_selector("[role=dialog] #cf-p")
    p.fill("#cf-p", "definitely-wrong-password")
    p.click("[role=dialog] button[type=submit]")
    p.wait_for_selector("[role=dialog] .t-err")
    assert "password is wrong" in p.inner_text("[role=dialog] .t-err")
    assert next(u for u in t.get("/api/users?status=active").json()["users"] if u["id"] == uid)["gogs_state"] == "verified"
    p.fill("#cf-p", seed_demo.TEACHER[1])
    p.click("[role=dialog] button[type=submit]")
    p.wait_for_selector("[role=dialog]", state="detached")
    row.locator("[data-testid=gogs-unlinked]").wait_for()                       # the row shows "unlinked"
    u = next(u for u in t.get("/api/users?status=active").json()["users"] if u["id"] == uid)
    assert u["gogs_state"] == "unlinked" and not u.get("gogs_user")
    row.locator("button[aria-haspopup]").click()
    assert row.locator(".mi:has-text('Unlink Gogs')").count() == 0               # nothing left to unlink
    tp.close()


# ------------------------------------------------------------------------------------------------ 5. keyboard drawing (O-53)
def test_labeling_tool_draws_a_box_by_keyboard(browser, site):
    demo = site
    iid = 7
    tp = Page(browser, demo, "teacher")
    p = tp.page
    p.goto(f"{demo.url}/c/{SLUG}/data/label/{iid}")
    wait_js(p, "document.querySelector('.cv canvas') && document.querySelector('.cv canvas').width > 100")
    p.wait_for_selector(".bl li")
    n0 = p.locator(".bl li").count()
    canvas = p.locator(".cv canvas")
    assert canvas.get_attribute("tabindex") == "0" and canvas.get_attribute("aria-label")
    # Esc cancels
    canvas.focus()
    p.keyboard.press("n")
    p.wait_for_selector("text=arrow keys move it")
    assert p.locator(".bl li").count() == n0 + 1
    p.keyboard.press("Escape")
    assert p.locator(".bl li").count() == n0
    # N, move, resize, pick class 2, Enter keeps it
    p.keyboard.press("n")
    for k in ("ArrowRight", "ArrowRight", "ArrowDown", "Shift+ArrowRight", "Shift+ArrowDown", "2"):
        p.keyboard.press(k)
    p.keyboard.press("Enter")
    assert p.locator(".bl li").count() == n0 + 1
    p.wait_for_selector(".top .chip:has-text('Unsaved')")
    p.keyboard.press("Control+z")                                               # it is one undo step
    assert p.locator(".bl li").count() == n0
    tp.close()
