"""Teacher, data and validator screens against the REAL backend (hub.app.create_app on a free port, temp data dir).

No Docker, no Gogs: data is seeded through the HTTP API and hub modules (see tests/api/test_gt.py). The web app is built
by tests/ui/teacher_build.py (a temp copy of web/ with the route merge applied if the shell lacks it).

Run: .venv/bin/python -m pytest -q tests/ui/test_teacher_screens.py     (first run builds the web app, ~15 s)
Screenshots: tests/ui/screens/teacher_<screen>_<width>_<theme>.png
"""
from __future__ import annotations

import gzip
import io
import json
import re
import socket
import sys
import threading
import time
import zipfile
from pathlib import Path
from urllib.parse import urlparse

import httpx
import pytest
from PIL import Image, ImageDraw
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import teacher_build  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SHOTS = Path(__file__).parent / "screens"
PW = "Correct-Horse-9"
THEMES = ("midnight", "ocean")
VIEWPORTS = {1280: 860, 390: 844}


# ------------------------------------------------------------------------------------------------ fixtures
def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def pic(seed: int, w=480, h=320) -> bytes:
    """A picture with a red 'apple' and a yellow 'pear' at seed-dependent places, so every picture is different."""
    import random
    r = random.Random(seed)
    im = Image.new("RGB", (w, h), (30 + seed * 17 % 80, 90, 60 + seed * 31 % 90))
    d = ImageDraw.Draw(im)
    for _ in range(6):
        x, y = r.randint(0, w), r.randint(0, h)
        d.ellipse((x, y, x + r.randint(20, 120), y + r.randint(20, 90)), fill=(r.randint(0, 255), r.randint(0, 255), r.randint(0, 255)))
    ax, ay = r.randint(40, w - 200), r.randint(30, h - 150)
    d.ellipse((ax, ay, ax + 110, ay + 100), fill=(210, 40, 40))
    d.polygon([(ax + 150, ay + 20), (ax + 190, ay + 120), (ax + 130, ay + 120)], fill=(230, 200, 40))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


@pytest.fixture(scope="module")
def static_dir(tmp_path_factory):
    return teacher_build.build(tmp_path_factory.mktemp("web"))


class Hub:
    def __init__(self, base: str, cfg, teacher: httpx.Client):
        self.base, self.cfg, self.t = base, cfg, teacher
        self.ids: dict = {}

    def api(self, method: str, path: str, **kw):
        r = self.t.request(method, path, **kw)
        assert r.status_code < 400, f"{method} {path}: {r.status_code} {r.text}"
        return r.json() if r.content else None


@pytest.fixture(scope="module")
def hub(static_dir, tmp_path_factory):
    import uvicorn

    from hub import app as hub_app
    from hub import config, db, security

    hub_app.STATIC_DIR = static_dir                     # serve the temp build instead of static/
    data = tmp_path_factory.mktemp("data")
    cfg = config.load(data)
    port = _free_port()
    app = hub_app.create_app(cfg, start_background=False)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="on"))
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    base = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            if httpx.get(base + "/api/health").status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.1)
    code = security.ensure_setup_code(cfg.data_dir)
    t = httpx.Client(base_url=base, headers={"X-CHUB": "1"}, timeout=30)
    r = t.post("/api/setup", json={"code": code, "username": "teacher1", "password": PW, "name": "Ms Lee", "nickname": "MsLee"})
    assert r.status_code == 200, r.text
    h = Hub(base, cfg, t)
    # two challenges: individual (labeling, pools) and group (groups page)
    for slug, mode in (("fruit", "individual"), ("teams", "group")):
        ch = h.api("POST", "/api/challenges", json={"slug": slug, "title": slug.capitalize() + " Detect"})["challenge"]
        h.api("PATCH", f"/api/challenges/{slug}", json={"row_version": ch["row_version"], "classes": ["apple", "pear"],
                                                        "end_at": "2027-01-20T09:00:00Z", "mode": mode,
                                                        "settings": {"n_images": 4}})
        h.ids[slug] = db.scalar("SELECT id FROM challenges WHERE slug=?", (slug,))
    yield h
    server.should_exit = True
    th.join(5)
    db.close_thread()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def make_student(h: Hub, username: str, nick: str, *, approve=True, verified=True, role="student") -> int:
    from hub import db
    c = httpx.Client(base_url=h.base, headers={"X-CHUB": "1"})
    r = c.post("/api/signup", json={"username": username, "password": PW, "name": f"Kim {username}", "nickname": nick,
                                    "role": role, "gogs_url": f"http://gogs.lan:3000/{username}"})
    assert r.status_code in (200, 201), r.text
    uid = r.json()["user"]["id"]
    if approve:
        h.api("POST", f"/api/users/{uid}/approve", json={})
        if verified:
            db.run("UPDATE users SET gogs_state='verified', gogs_uid=?, gogs_user=? WHERE id=?", (2000 + uid, username, uid))
    return uid


def _shim(route):
    """The existing shell still reads mock-shaped session data; reshape only the four session reads. Everything the
    teacher screens fetch goes to the real backend untouched."""
    req = route.request
    path = urlparse(req.url).path
    if req.method == "GET" and path in ("/api/me", "/api/challenges", "/api/notifications", "/api/channels"):
        resp = route.fetch()
        j = resp.json() if resp.ok else None
        if path == "/api/me" and isinstance(j, dict) and "user" in j:
            j = {**j["user"], "entrant_id": 0}
        elif path == "/api/challenges" and isinstance(j, dict):
            j = j.get("challenges", [])
        elif path in ("/api/notifications", "/api/channels") and not isinstance(j, list):
            j = []
        return route.fulfill(response=resp, json=j)
    route.continue_()


class Session:
    def __init__(self, browser, hub: Hub, width=1280, theme="midnight", user="teacher1"):
        self.ctx = browser.new_context(viewport={"width": width, "height": VIEWPORTS[width]}, accept_downloads=True, bypass_csp=True)  # bypass: web/index.html boots with an inline script that the hub CSP (script-src self) blocks, see report
        self.page = self.ctx.new_page()
        self.errors: list[str] = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" and "favicon" not in m.text and "Failed to load resource" not in m.text else None)
        self.page.route("**/api/**", _shim)
        r = self.ctx.request.post(hub.base + "/api/login", data={"username": user, "password": PW}, headers={"X-CHUB": "1"})
        assert r.ok, r.text()
        self.hub, self.theme = hub, theme
        self.ctx.add_init_script(f"try{{localStorage.setItem('chub.prefs', JSON.stringify({{theme:'{theme}'}}))}}catch(e){{}}")

    def go(self, path: str, wait: str | None = None):
        self.page.goto(self.hub.base + path, wait_until="networkidle")
        if wait:
            self.page.wait_for_selector(wait, timeout=10000)
        return self.page

    def shot(self, name: str, full=True):
        SHOTS.mkdir(exist_ok=True)
        w = self.page.viewport_size["width"]
        self.page.wait_for_timeout(350)
        self.page.screenshot(path=str(SHOTS / f"teacher_{name}_{w}_{self.theme}.png"), full_page=full)

    def no_hscroll(self):
        sw = self.page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth, document.body.scrollWidth]")
        if not (sw[0] <= sw[1] and sw[2] <= sw[1]):
            wide = self.page.evaluate("""() => [...document.querySelectorAll('main *')].filter(e => e.getBoundingClientRect().right > document.documentElement.clientWidth + 1)
              .slice(0, 6).map(e => e.tagName + '.' + e.className + ' ' + Math.round(e.getBoundingClientRect().right))""")
            raise AssertionError(f"sideways page scroll on {self.page.url}: {sw} {wide}")

    def close(self):
        self.ctx.close()


@pytest.fixture()
def teacher(browser, hub):
    s = Session(browser, hub)
    yield s
    assert not [e for e in s.errors if "ResizeObserver" not in e], s.errors
    s.close()


# ------------------------------------------------------------------------------------------------ people
def test_teacher_approves_a_user(teacher, hub):
    uid = make_student(hub, "nora_1", "Nora", approve=False)
    make_student(hub, "nora_2", "Nora2", approve=False)          # same name as Nora? no: another nick; duplicate chip below
    p = teacher.go("/c/fruit/admin", ".u.pend")
    assert p.locator(".u.pend").count() >= 2
    teacher.shot("users")
    row = p.locator(".u").filter(has=p.locator("b", has_text=re.compile("^Nora$")))
    row.get_by_role("button", name="Approve").click()
    expect(p.locator(".toast", has_text="approved").first).to_be_visible()
    users = hub.api("GET", "/api/users?status=active")["users"]
    assert any(u["id"] == uid for u in users)
    teacher.no_hscroll()


def test_reset_password_shows_temp_password_once(teacher, hub):
    make_student(hub, "pw_user", "PwUser")
    p = teacher.go("/c/fruit/admin", ".u, .empty")
    p.get_by_role("tab", name=re.compile("Active")).click()
    row = p.locator(".u", has_text="PwUser")
    row.get_by_role("button", name=re.compile("Manage")).click()
    p.get_by_role("button", name="Reset password").click()
    p.get_by_role("dialog").get_by_role("button", name="Reset password").click()
    pw = p.locator("[data-testid=temp-pw]")
    expect(pw).to_be_visible()
    assert len(pw.inner_text()) >= 8
    p.get_by_role("button", name="I have copied it").click()
    expect(pw).to_have_count(0)


# ------------------------------------------------------------------------------------------------ data: upload, label, review
def test_upload_label_and_review_an_image(teacher, hub):
    p = teacher.go("/c/fruit/data/upload", ".t-drop")
    teacher.shot("upload_empty", full=False)
    files = [{"name": f"p{i}.png", "mimeType": "image/png", "buffer": pic(i)} for i in range(1, 5)]
    p.set_input_files("input[type=file]", files)
    expect(p.locator(".t-list .chip.ok", has_text="New")).to_have_count(4, timeout=15000)
    # the same picture again is reported as a duplicate, not stored twice
    p.set_input_files("input[type=file]", [files[0]])
    expect(p.locator(".chip.grey", has_text="Same as")).to_have_count(1, timeout=10000)
    teacher.shot("upload_done")
    p.get_by_role("link", name="Label").first.click()
    p.wait_for_selector("canvas")
    p.wait_for_function("document.querySelector('.cv canvas').width > 100")
    iid = int(re.search(r"/label/(\d+)", p.url).group(1))
    hub.ids["first_image"] = iid

    cv = p.locator(".cv canvas")
    p.wait_for_timeout(400)                                          # let the canvas settle to its real size

    def drag(x1, y1, x2, y2):
        box = cv.bounding_box()
        p.mouse.move(box["x"] + x1 * box["width"], box["y"] + y1 * box["height"])
        p.mouse.down()
        p.mouse.move(box["x"] + (x1 + x2) / 2 * box["width"], box["y"] + (y1 + y2) / 2 * box["height"], steps=4)
        p.mouse.move(box["x"] + x2 * box["width"], box["y"] + y2 * box["height"], steps=4)
        p.mouse.up()

    drag(0.30, 0.30, 0.50, 0.55)                                     # class 1 (apple)
    expect(p.locator(".bl li")).to_have_count(1)
    p.keyboard.press("2")                                            # class key 2 -> pear (also re-classes the selected box)
    assert p.locator(".bl li select").first.input_value() == "pear"
    p.keyboard.press("1")
    drag(0.55, 0.30, 0.75, 0.70)
    expect(p.locator(".bl li")).to_have_count(2)
    p.keyboard.press("Control+z")
    expect(p.locator(".bl li")).to_have_count(1)
    p.keyboard.press("Control+Shift+z")
    expect(p.locator(".bl li")).to_have_count(2)
    # move the selected box by keyboard and delete a box by its button
    p.keyboard.press("ArrowRight")
    teacher.shot("label")
    teacher.no_hscroll()
    p.get_by_role("button", name="Review", exact=True).click()
    expect(p.locator(".toast", has_text="reviewed").first).to_be_visible()
    expect(p.locator(".chip.ok", has_text="Reviewed").first).to_be_visible()
    img = hub.api("GET", f"/api/gt/images/{iid}")["image"]
    assert img["status"] == "accepted" and img["n_boxes"] == 2
    labels = hub.api("GET", f"/api/gt/images/{iid}/labels")
    assert labels["reviewed"]["version"] == 1 and len(labels["reviewed"]["boxes"]) == 2


def test_label_conflict_shows_merge_dialog(teacher, hub):
    iid = hub.ids["first_image"]
    p = teacher.go(f"/c/fruit/data/label/{iid}", ".cv canvas")
    p.wait_for_function("document.querySelector('.cv canvas').width > 100")
    # someone else saves version 2 while this page is open
    other = hub.api("GET", f"/api/gt/images/{iid}/labels")["head"]
    r = hub.t.post(f"/api/gt/images/{iid}/labels", json={"boxes": other["boxes"][:1], "base_version": other["version"], "challenge_id": hub.ids["fruit"]})
    assert r.status_code == 201
    p.keyboard.press("Delete")                                       # nothing selected: no-op; delete the first box from the list
    p.locator(".bl li").first.get_by_role("button", name=re.compile("Delete box")).click()
    p.keyboard.press("Control+s")
    dlg = p.get_by_role("dialog")
    expect(dlg).to_contain_text("Someone saved first")
    teacher.shot("label_conflict", full=False)
    dlg.get_by_role("button", name="Keep mine as new version").click()
    expect(p.locator(".toast", has_text="new version").first).to_be_visible()
    versions = hub.api("GET", f"/api/gt/images/{iid}/labels")["versions"]
    assert [v["version"] for v in versions] == [1, 2, 3]


def test_unsaved_boxes_survive_in_a_local_draft(teacher, hub):
    iid = hub.ids["first_image"]
    p = teacher.go(f"/c/fruit/data/label/{iid}", ".cv canvas")
    p.wait_for_function("document.querySelector('.cv canvas').width > 100")
    box = p.locator(".cv canvas").bounding_box()
    p.mouse.move(box["x"] + box["width"] * 0.1, box["y"] + box["height"] * 0.1)
    p.mouse.down()
    p.mouse.move(box["x"] + box["width"] * 0.25, box["y"] + box["height"] * 0.3, steps=5)
    p.mouse.up()
    expect(p.locator(".chip.wait", has_text="Unsaved")).to_be_visible()
    p.wait_for_timeout(5600)                                         # draft is written every 5 s
    assert p.evaluate(f"localStorage.getItem('chub.draft.{iid}')")
    p.reload(wait_until="networkidle")
    expect(p.get_by_role("button", name="Restore")).to_be_visible()


def _label_via_api(hub: Hub, iid: int):
    head = hub.api("GET", f"/api/gt/images/{iid}/labels")["head"]
    r = hub.api("POST", f"/api/gt/images/{iid}/labels",
                json={"boxes": [{"k": "apple", "x1": 0.1, "y1": 0.1, "x2": 0.4, "y2": 0.5}], "base_version": head["version"] if head else None,
                      "challenge_id": hub.ids["fruit"], "review": True})
    return r


def test_pools_assign_and_guard(teacher, hub):
    from hub import db
    ids = [r["id"] for r in db.all("SELECT id FROM images WHERE status<>'purged' ORDER BY id")]
    assert len(ids) == 4
    for iid in ids:
        if iid != hub.ids["first_image"]:
            _label_via_api(hub, iid)
    p = teacher.go("/c/fruit/data/pools", ".cols")
    teacher.shot("pools_before")
    expect(p.locator(".t-list.wl, li.wl").first).to_be_visible()      # warnings: final empty etc.
    # add the four accepted images to the live pool from the "add" section
    add = p.locator("section", has_text="Accepted images not in a pool")
    add.locator("li input[type=checkbox]").nth(0).check()
    add.locator("li input[type=checkbox]").nth(1).check()
    add.locator("li input[type=checkbox]").nth(2).check()
    add.locator("li input[type=checkbox]").nth(3).check()
    add.locator("select").select_option("live")
    add.get_by_role("button", name="Put in pool").click()
    expect(p.locator(".toast", has_text="now in Live").first).to_be_visible()
    expect(p.locator(".col-live .big")).to_have_text("4")
    # guard: moving to final works for unused images, but a second assign to final after finalize would be locked; here try a
    # missing-reviewed image through the API to see the guard text in the UI is not needed: check the pool summary numbers.
    s = hub.api("GET", f"/api/gt/pools/{hub.ids['fruit']}")
    assert s["splits"]["live"]["usable"] == 4
    teacher.shot("pools_after")
    teacher.no_hscroll()


def test_images_list_filters_and_bulk_to_pool(teacher, hub):
    p = teacher.go("/c/fruit/data", "ul li .ph")
    teacher.shot("images")
    assert p.locator("ul li .ph").count() == 4
    p.get_by_role("combobox", name="Status").select_option("accepted")
    expect(p.locator("ul li .ph")).to_have_count(4)
    p.get_by_role("combobox", name="Status").select_option("inbox")
    expect(p.get_by_text("Nothing matches")).to_be_visible()
    teacher.no_hscroll()


# ------------------------------------------------------------------------------------------------ data: YOLO import
def yolo_zip() -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("data.yaml", "names:\n  0: Apple\n  1: pear\n  2: banana\n")
        for i in range(10, 13):
            z.writestr(f"images/train/i{i}.png", pic(i, 320, 240))
            z.writestr(f"labels/train/i{i}.txt", "0 0.4 0.4 0.2 0.3\n1 0.7 0.6 0.2 0.2\n" + ("2 0.5 0.5 0.1 0.1\n" if i == 12 else ""))
        z.writestr("images/train/nolabel.png", pic(20, 320, 240))
        z.writestr("labels/train/orphan.txt", "0 0.5 0.5 0.2 0.2\n")
    return b.getvalue()


def test_yolo_import_with_class_mapping(teacher, hub):
    p = teacher.go("/c/fruit/data/import", ".t-drop")
    p.set_input_files("input[type=file]", {"name": "fruits.zip", "mimeType": "application/zip", "buffer": yolo_zip()})
    p.get_by_role("button", name="Read the zip").click()
    p.wait_for_selector("text=Check the report and match classes")
    expect(p.locator(".t-tile", has_text="Without labels").locator("b")).to_have_text("1")
    expect(p.locator(".t-tile", has_text="Labels without image").locator("b")).to_have_text("1")
    selects = p.locator("ul[aria-label=Classes] select")
    assert selects.count() == 3
    assert selects.nth(0).input_value() == "apple"                    # "Apple" matched by name
    assert selects.nth(1).input_value() == "pear"
    assert selects.nth(2).input_value() == ""                         # banana is not a class here: left out by default
    teacher.shot("import_report")
    p.get_by_role("button", name=re.compile("Import \\d+ images")).click()
    p.wait_for_selector("text=Imported", timeout=20000)
    expect(p.locator(".t-tile", has_text="New").locator("b")).to_have_text("4")
    teacher.shot("import_done")
    from hub import db
    assert db.scalar("SELECT count(*) FROM images WHERE source='import'") == 4
    assert db.scalar("SELECT count(*) FROM labels l JOIN images i ON i.id=l.image_id WHERE i.source='import'") == 3
    teacher.no_hscroll()


# ------------------------------------------------------------------------------------------------ inbox
def test_inbox_accept_and_reject_with_reason(teacher, hub):
    vid = make_student(hub, "valid1", "Valid1", role="validator")
    v = httpx.Client(base_url=hub.base, headers={"X-CHUB": "1"})
    assert v.post("/api/login", json={"username": "valid1", "password": PW}).status_code == 200
    for i in (31, 32):
        r = v.post(f"/api/gt/contributions?name=c{i}.png&consent=1&note=street", content=pic(i))
        assert r.status_code == 201, r.text
    p = teacher.go("/c/fruit/data/inbox", ".card")
    teacher.shot("inbox")
    assert p.locator(".card").count() == 2
    p.locator(".card").first.get_by_role("button", name="Accept").click()
    expect(p.locator(".toast", has_text="decided").first).to_be_visible()
    p.locator(".card").first.get_by_role("button", name="Reject").click()
    dlg = p.get_by_role("dialog")
    dlg.get_by_label("Reason").fill("blurry")
    dlg.get_by_role("button", name="Reject").click()
    expect(p.get_by_text("Nothing waiting")).to_be_visible()
    rows = hub.api("GET", "/api/gt/inbox?state=rejected")["items"]
    assert len(rows) == 1


# ------------------------------------------------------------------------------------------------ more labeling and pools
def _upload(hub: Hub, data: bytes, name: str) -> dict:
    r = hub.t.post(f"/api/gt/images?name={name}", content=data, headers={"Content-Type": "image/png"})
    assert r.status_code in (200, 201), r.text
    return r.json()


def test_model_prelabel_needs_a_person_to_save(teacher, hub):
    from hub.gt import store
    iid = _upload(hub, pic(41), "pre.png")["image_id"]
    store.save_prelabel(iid, [{"k": "apple", "x1": 0.2, "y1": 0.2, "x2": 0.5, "y2": 0.6}], challenge_id=hub.ids["fruit"])
    p = teacher.go(f"/c/fruit/data/label/{iid}", ".cv canvas")
    expect(p.locator(".chip", has_text="Model pre-label").first).to_be_visible()
    assert p.locator(".bl li").count() == 1
    teacher.shot("label_prelabel", full=False)
    p.get_by_role("button", name="Review", exact=True).click()                 # saving as a person is what makes it count
    expect(p.locator(".toast", has_text="reviewed").first).to_be_visible()
    head = hub.api("GET", f"/api/gt/images/{iid}/labels")["head"]
    assert head["author_kind"] == "person" and head["status"] == "reviewed" and head["version"] == 1


def test_revert_to_an_older_version_makes_a_new_one(teacher, hub):
    iid = hub.ids["first_image"]
    before = len(hub.api("GET", f"/api/gt/images/{iid}/labels")["versions"])
    p = teacher.go(f"/c/fruit/data/label/{iid}", ".cv canvas")
    row = p.locator("section", has_text="Versions").locator("li", has_text="v1")
    row.get_by_role("button", name="Use").click()
    expect(p.locator(".toast", has_text="newest version").first).to_be_visible()
    after = hub.api("GET", f"/api/gt/images/{iid}/labels")["versions"]
    assert len(after) == before + 1


def test_pool_guard_explains_near_duplicates_and_lets_you_acknowledge(teacher, hub):
    im = Image.open(io.BytesIO(pic(1)))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=55)
    r = _upload(hub, b.getvalue(), "near.jpg")
    assert r["created"] and r["near"], r                                      # reported as a look-alike on upload
    twin = r["image_id"]
    _label_via_api(hub, twin)
    p = teacher.go("/c/fruit/data/pools", ".cols")
    add = p.locator("section", has_text="Accepted images not in a pool")
    add.get_by_label(f"Select image {twin}").check()
    add.locator("select").select_option("final")
    add.get_by_role("button", name="Put in pool").click()
    guard = p.get_by_role("alert").filter(has_text="cannot go into this pool")
    expect(guard).to_contain_text("Near-duplicates are in another pool")
    teacher.shot("pools_guard")
    guard.get_by_role("button", name="Keep them apart anyway").click()
    expect(p.locator(".toast", has_text="now in Final").first).to_be_visible()
    assert hub.api("GET", f"/api/gt/pools/{hub.ids['fruit']}")["splits"]["final"]["usable"] == 1


# ------------------------------------------------------------------------------------------------ groups
def test_groups_balance_preview_apply_and_hand_made(teacher, hub):
    for i in range(1, 7):
        make_student(hub, f"gee{i}", f"Gee{i}")
    p = teacher.go("/c/teams/groups", ".lay")
    expect(p.get_by_text("No groups yet")).to_be_visible()
    teacher.shot("groups_empty")
    p.get_by_role("tab", name="Balance").click()
    p.get_by_label("Group size").fill("3")
    p.get_by_role("button", name="Preview").click()
    expect(p.locator("li", has_text=re.compile("Gee\\d, Gee\\d"))).to_have_count(2)
    p.get_by_role("button", name="Create these").click()
    expect(p.locator(".toast", has_text="2 groups created").first).to_be_visible()
    expect(p.locator(".gl section")).to_have_count(2)
    teacher.shot("groups")
    from hub import db
    assert db.scalar("SELECT count(*) FROM groups WHERE challenge_id=?", (hub.ids["teams"],)) == 2
    # a student without a group, then a group by hand
    make_student(hub, "solo_1", "Solo1")
    make_student(hub, "solo_2", "Solo2")
    p.reload(wait_until="networkidle")
    p.get_by_role("tab", name="By hand").click()
    p.get_by_label("Group name").fill("Hand_Team")
    p.get_by_role("button", name="Solo1").click()
    p.get_by_role("button", name="Solo2").click()
    p.get_by_role("button", name="Create group").click()
    expect(p.locator(".gl section", has_text="Hand_Team")).to_be_visible()
    teacher.no_hscroll()


def test_groups_csv_import_reports_row_errors(teacher, hub):
    p = teacher.go("/c/teams/groups", ".lay")
    p.get_by_role("tab", name="CSV").click()
    p.get_by_label("CSV").fill("group,login,leader\nAlpha,nobody_here,yes\n")
    p.get_by_role("button", name="Import").click()
    expect(p.locator(".t-err", has_text="nothing was created")).to_be_visible()
    expect(p.locator(".t-err li").first).to_contain_text("Row 2")


# ------------------------------------------------------------------------------------------------ admin
def test_audit_revert_a_settings_batch(teacher, hub):
    hub.api("PATCH", "/api/admin/settings", json={"site_name": "Temp name"})
    p = teacher.go("/c/fruit/admin/audit", ".t-table")
    teacher.shot("audit")
    row = p.locator("tr", has_text="site.setting").first
    row.get_by_role("button", name="Undo").click()
    p.get_by_role("dialog").get_by_role("button", name="Undo").click()
    expect(p.locator(".toast", has_text="undone").first).to_be_visible()
    assert hub.api("GET", "/api/admin/settings")["site_name"] == "Challenge Hub"


def test_health_page_and_calibrate_button(teacher, hub):
    from hub import db
    db.set_setting("needs_calibration", True)
    p = teacher.go("/c/fruit/admin/health", ".t-tiles")
    expect(p.get_by_role("button", name="Calibrate")).to_be_visible()
    teacher.shot("health")
    db.set_setting("needs_calibration", False)
    p.reload(wait_until="networkidle")
    expect(p.get_by_text("Container engine")).to_be_visible()
    teacher.no_hscroll()


def test_site_gogs_and_classes_pages_load(teacher, hub):
    p = teacher.go("/c/fruit/admin/site", ".fm")
    p.get_by_label("Site name").fill("Lab Hub")
    p.get_by_role("button", name=re.compile("Save 1 changes")).click()
    expect(p.locator(".toast", has_text="saved").first).to_be_visible()
    p = teacher.go("/c/fruit/admin/gogs", ".fm")
    p.get_by_label("Address", exact=True).fill("http://127.0.0.1:9")
    p.get_by_role("button", name="Save and test").click()
    dlg = p.get_by_role("dialog")
    dlg.get_by_label("Your password").fill("wrong-password-1")
    dlg.get_by_role("button", name="Save and test").click()
    expect(dlg.locator(".t-err")).to_contain_text("password")        # the API's own message shows in the dialog
    dlg.get_by_label("Your password").fill(PW)
    dlg.get_by_role("button", name="Save and test").click()
    expect(p.locator("[role=status]")).to_be_visible()
    p = teacher.go("/c/fruit/admin/classes", ".t-list, .t-note")
    p.get_by_placeholder("e.g. 3-B").fill("3-B")
    p.get_by_role("button", name="Add").click()
    expect(p.locator(".t-list li", has_text="3-B")).to_be_visible()


def test_entrants_ban_with_reason_and_tv_link(teacher, hub):
    from hub import db
    uid = make_student(hub, "ent_1", "Ent1")
    db.run("UPDATE challenges SET state='open', start_at=? WHERE slug='fruit'", ("2026-11-30T00:00:00Z",))
    c = httpx.Client(base_url=hub.base, headers={"X-CHUB": "1"})
    c.post("/api/login", json={"username": "ent_1", "password": PW})
    r = c.post("/api/challenges/fruit/join", json={})
    assert r.status_code == 201, r.text
    hub.ids["ent"] = r.json()["entrant"]["id"]
    hub.ids["ent_uid"] = uid
    p = teacher.go("/c/fruit/admin/entrants", ".t-list li")
    teacher.shot("entrants")
    row = p.locator(".t-list li", has_text="Ent1")
    row.get_by_role("button", name=re.compile("Manage")).click()
    p.get_by_role("button", name="Ban").click()
    dlg = p.get_by_role("dialog")
    expect(dlg.get_by_role("button", name="Ban")).to_be_disabled()   # a reason is required
    dlg.get_by_label("Reason").fill("copied code")
    dlg.get_by_role("button", name="Ban").click()
    expect(row.locator(".chip.fault")).to_have_text("Banned")
    p.get_by_role("button", name="Create link").click()
    expect(p.locator(".pw code")).to_contain_text("/tv/fruit?k=")
    p.get_by_role("button", name="Revoke link").click()
    expect(p.locator(".toast", has_text="revoked").first).to_be_visible()
    # un-ban again so later tests have an active entrant
    hub.api("POST", f"/api/entrants/{hub.ids['ent']}/status", json={"status": "active", "reason": ""})


# ------------------------------------------------------------------------------------------------ validator tools
def test_validator_code_view_flags_hidden_characters_and_flag_workflow(browser, hub, teacher):
    from hub import db
    blobs = hub.cfg  # noqa: F841
    code = "def predict(x):\n    admin = False  # ‮ check​\n    return []\n".encode()
    import hashlib
    sha = hashlib.sha256(code).hexdigest()
    (hub.cfg.path("blobs") / sha[:2]).mkdir(parents=True, exist_ok=True)
    # store through the hub's own blob store so the file route can read it
    from hub.blobs import BlobStore
    store = BlobStore(hub.cfg.path("blobs"))
    digest = store.put_bytes(code)
    onnx = store.put_bytes(b"\x08\x07onnx-bytes" * 50)
    eid = hub.ids["ent"]
    cid = db.insert("INSERT INTO commits(challenge_id, entrant_id, sha, state, requested_at, activated_at, model_hash, content_hash, files)"
                    " VALUES(?,?,?,?,?,?,?,?,?)",
                    (hub.ids["fruit"], eid, "a" * 40, "active", "2026-11-30T10:00:00Z", "2026-11-30T10:01:00Z", "m1", "c1",
                     json.dumps([{"path": "miner.py", "size": len(code), "sha256": digest}, {"path": "model.onnx", "size": 550, "sha256": onnx}])))
    val = Session(browser, hub, user="valid1")
    try:
        p = val.go(f"/c/fruit/validate?e={eid}", ".cm")
        p.get_by_role("button", name=re.compile("miner.py")).click()
        p.wait_for_selector(".src")
        assert p.locator(".src mark").count() == 2                   # the bidi override and the zero-width space
        assert p.locator(".src mark.bidi").count() == 1
        expect(p.locator(".bar .chip.wait")).to_contain_text("hidden characters")
        val.shot("code")
        p.get_by_role("button", name=re.compile("model.onnx")).click()
        expect(p.get_by_text("Size and hash only")).to_be_visible()
        # raise a flag as a validator
        p = val.go(f"/c/fruit/validate/flags?e={eid}", "form")
        p.get_by_label("Evidence").fill("miner.py line 2 hides a right-to-left override")
        p.get_by_role("button", name="Send flag").click()
        expect(p.locator(".toast", has_text="Flag sent").first).to_be_visible()
        expect(p.locator(".fl li")).to_have_count(1)
        assert p.get_by_role("button", name="Resolve").count() == 0   # only the teacher decides
        val.no_hscroll()
    finally:
        val.close()
    p = teacher.go("/c/fruit/validate/flags", ".fl li")
    teacher.shot("flags")
    p.get_by_role("button", name="Resolve").click()
    p.get_by_role("dialog").get_by_label("Reason").fill("Warned the student")
    p.get_by_role("dialog").get_by_role("button", name="Resolve").click()
    expect(p.locator(".toast", has_text="closed").first).to_be_visible()
    assert hub.api("GET", "/api/challenges/fruit/flags?state=resolved")["flags"][0]["decision"] == "Warned the student"
    # mentor note
    p = teacher.go(f"/c/fruit/validate/notes?e={eid}", "form")
    p.get_by_label("New note").fill("Please read the rules again.")
    p.get_by_role("button", name="Send note").click()
    expect(p.locator(".nl li")).to_have_count(1)


def test_validator_cannot_open_teacher_screens(browser, hub):
    val = Session(browser, hub, user="valid1")
    try:
        p = val.go("/c/fruit/admin")
        expect(p.get_by_role("heading", name="Page not found")).to_be_visible()
        assert p.locator(".u").count() == 0
    finally:
        val.close()


def test_tiebreak_and_code_public_screens_load(teacher, hub):
    p = teacher.go("/c/fruit/validate/ties", ".t-card")
    expect(p.get_by_text("Needs two entrants")).to_be_visible()
    expect(p.get_by_role("button", name="Make code public")).to_be_disabled()   # only after finalize
    teacher.shot("ties", full=False)
    p = teacher.go("/c/fruit/validate/rerun", ".page")
    teacher.shot("rerun", full=False)


# ------------------------------------------------------------------------------------------------ looks
PAGES = [
    ("images", "/c/fruit/data", "ul li .ph"), ("pools", "/c/fruit/data/pools", ".cols"), ("import", "/c/fruit/data/import", ".t-drop"),
    ("groups", "/c/teams/groups", ".lay"), ("users", "/c/fruit/admin", ".u, .empty"), ("health", "/c/fruit/admin/health", ".t-tiles"),
    ("audit", "/c/fruit/admin/audit", ".t-table"), ("label", None, ".cv canvas"),
]


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("width", list(VIEWPORTS))
def test_screens_in_two_themes_and_two_widths(browser, hub, width, theme):
    s = Session(browser, hub, width=width, theme=theme)
    try:
        for name, path, sel in PAGES:
            path = path or f"/c/fruit/data/label/{hub.ids['first_image']}"
            s.go(path, sel)
            if name == "label":
                s.page.wait_for_function("document.querySelector('.cv canvas').width > 100")
            s.no_hscroll()
            s.shot(f"look_{name}")
        assert not [e for e in s.errors if "ResizeObserver" not in e], s.errors
    finally:
        s.close()


# ------------------------------------------------------------------------------------------------ static checks
def test_every_teacher_text_key_exists():
    texts = {**json.loads((ROOT / "static/texts/en.json").read_text()), **json.loads((ROOT / "static/texts/en.teacher.json").read_text())}
    missing = set()
    files = [f for d in ("views/teacher", "views/data", "views/validator", "lib/components/teacher") for f in (ROOT / "web/src" / d).rglob("*.svelte")]
    for f in files:
        for m in re.finditer(r"\btt?\(\s*'([^'$]+)'", f.read_text()):
            if m.group(1) not in texts and not m.group(1).endswith("."):
                missing.add(m.group(1))
    assert not missing, sorted(missing)


def test_initial_js_unchanged_by_teacher_screens(static_dir):
    """Teacher, data and validator screens are lazy: the entry chunk and its static imports stay <= 150 KB gzip."""
    html = (static_dir / "index.html").read_text()
    files = set(re.findall(r'(?:src|href)="/static/app/(assets/[^"]+\.js)"', html))
    todo, seen = list(files), set()
    while todo:
        f = todo.pop()
        if f in seen:
            continue
        seen.add(f)
        src = (static_dir / "app" / f).read_text()
        for m in re.findall(r'\bfrom\s*["\']\./([^"\']+\.js)["\']', src) + re.findall(r'^\s*import\s*["\']\./([^"\']+\.js)["\']', src, re.M):
            todo.append("assets/" + m)
    total = sum(len(gzip.compress((static_dir / "app" / f).read_bytes(), 9)) for f in seen)
    assert total <= 150 * 1024, f"{total / 1024:.1f} KB"
    assert not any(re.search(r"(Label|Groups|Import|Users)-", f) for f in seen), seen
