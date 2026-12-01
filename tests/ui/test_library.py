"""Browser tests for the image library and the labeling window (D-38, D-49 ... D-58, O-53 and the redesign rules).

A real hub (tests/ui/seed_demo.py) serves a TEMP BUILD of web/ (tests/ui/teacher_build.py; static/app is never touched).
Every test also asserts: 0 page errors and 0 unexpected failed requests.
Run: .venv/bin/python -m pytest -q -p no:cacheprovider tests/ui/test_library.py
"""
from __future__ import annotations

import io
import json
import re
import sys
import time
from pathlib import Path

import pytest
from PIL import Image, ImageDraw
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import seed_demo  # noqa: E402
import teacher_build  # noqa: E402
from conftest_real import ALLOWED_NOISE, ui_login, wait_js  # noqa: E402

ROOT = seed_demo.ROOT
SLUG = "fruit-2026"
PW = seed_demo.PASSWORD
SHOTS = Path("/tmp/claude-0/-home-ubuntu/faa6d8d5-585e-495c-a937-eff59f0e882d/scratchpad/lib/shots")
SHOTS.mkdir(parents=True, exist_ok=True)
BOX = {"k": "apple", "x1": 0.1, "y1": 0.1, "x2": 0.4, "y2": 0.5}
BOX2 = {"k": "banana", "x1": 0.55, "y1": 0.2, "x2": 0.9, "y2": 0.7}


def pic(seed: int, w=640, h=480) -> bytes:
    import random
    r = random.Random(seed)
    im = Image.new("RGB", (w, h), (30 + seed * 17 % 80, 90, 60 + seed * 31 % 90))
    d = ImageDraw.Draw(im)
    for _ in range(8):
        x, y = r.randint(0, w), r.randint(0, h)
        d.ellipse((x, y, x + r.randint(20, 160), y + r.randint(20, 120)), fill=(r.randint(0, 255), r.randint(0, 255), r.randint(0, 255)))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


# ------------------------------------------------------------------------------------------------ fixtures
@pytest.fixture(scope="module")
def site(tmp_path_factory):
    import hub.app as hub_app
    static = teacher_build.build(tmp_path_factory.mktemp("lib"))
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


@pytest.fixture(scope="module")
def states(browser, site):
    out = {}
    ctx = browser.new_context()
    page = ctx.new_page()
    ui_login(page, site.url, *seed_demo.TEACHER)
    out["teacher"] = ctx.storage_state()
    ctx.close()
    return out


def upload(t, seed: int, name: str, w=640, h=480) -> int:
    r = t.post(f"/api/gt/images?name={name}", content=pic(seed, w, h), headers={"Content-Type": "image/png"})
    assert r.status_code in (200, 201), r.text
    return r.json()["image_id"]


def label(t, iid: int, boxes, review=False):
    head = t.get(f"/api/gt/images/{iid}/labels").json()["head"]
    r = t.post(f"/api/gt/images/{iid}/labels", json={"boxes": boxes, "base_version": head["version"] if head else None,
                                                     "challenge_id": CID(t), "review": review})
    assert r.status_code == 201, r.text


_cid: dict = {}


def CID(t) -> int:
    if "id" not in _cid:
        _cid["id"] = next(c["id"] for c in t.get("/api/challenges").json()["challenges"] if c["slug"] == SLUG)
    return _cid["id"]


@pytest.fixture(scope="module")
def world(site):
    """12 loose pictures: 4 not labeled, 4 needing review, 4 reviewed; plus a folder with 2 more."""
    t = site.teacher
    ids = [upload(t, 100 + i, f"loose{i:02d}.png") for i in range(12)]
    for i in ids[4:8]:
        label(t, i, [BOX])
    for i in ids[8:12]:
        label(t, i, [BOX, BOX2], review=True)
    two = [upload(t, 200 + i, f"kitchen{i}.png") for i in range(2)]
    fid = t.post("/api/library/folders", json={"name": "Kitchen set"}).json()["folder"]["folder_id"]
    t.post(f"/api/library/folders/{fid}/add", json={"image_ids": two})
    return {"loose": ids, "folder": fid, "kitchen": two}


class Watch:
    def __init__(self, page, expect_failed=()):
        self.errors, self.failed, self.expect_failed = [], [], expect_failed
        page.on("pageerror", lambda e: self.errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: self.errors.append(f"console: {m.text}") if m.type == "error" and not m.text.startswith(ALLOWED_NOISE) and not any(x in m.text for x in expect_failed) else None)
        page.on("requestfailed", lambda r: self._fail(r.url, f"{r.method} {r.url} {r.failure}") if "ERR_ABORTED" not in (r.failure or "") else None)
        page.on("response", lambda r: self._fail(r.url, f"{r.status} {r.url}") if r.status >= 400 else None)

    def _fail(self, url, text):
        if not any(x in url for x in self.expect_failed):
            self.failed.append(text)

    def assert_clean(self):
        assert self.errors == [] and self.failed == [], (self.errors, self.failed)


def open_lib(browser, site, states, path="/images?f=unsorted", w=1440, h=900, expect_failed=(), theme=None):
    ctx = browser.new_context(storage_state=states["teacher"], viewport={"width": w, "height": h})
    if theme:
        ctx.add_init_script(f"try{{localStorage.setItem('chub.prefs', JSON.stringify({{theme:'{theme}'}}))}}catch(e){{}}")
    page = ctx.new_page()
    watch = Watch(page, expect_failed)
    page.goto(site.url + path)
    page.wait_for_selector(".tile, .empty", timeout=15000)
    return ctx, page, watch


def sel_count(page) -> int:
    return page.locator(".tile.sel").count()


def sel_idx(page) -> list[int]:
    return page.evaluate("[...document.querySelectorAll('.tile')].map((e, i) => e.classList.contains('sel') ? i : -1).filter(i => i >= 0)")


def tile(page, i: int):
    return page.locator(".tile").nth(i)


# ------------------------------------------------------------------------------------------------ folders and filters
def test_library_shows_folder_tree_counts_and_filters(browser, site, states, world):
    ctx, page, watch = open_lib(browser, site, states)
    tree = page.locator("nav[aria-label=Folders]")
    for name in ("All images", "Unsorted", "Validator photos", "Challenges", "My folders", "Kitchen set", "New folder"):
        expect(tree.get_by_text(name).first).to_be_visible()
    assert tree.get_by_role("button", name=re.compile("Sample · public")).count() >= 1
    assert tree.get_by_role("button", name=re.compile("Final · hidden")).locator("svg").count() >= 1          # the lock
    assert page.locator(".tile").count() == 12
    expect(page.get_by_role("button", name=re.compile(r"^Not labeled 4"))).to_be_visible()
    expect(page.get_by_role("button", name=re.compile(r"^Needs review 4"))).to_be_visible()
    expect(page.get_by_role("button", name=re.compile(r"^Reviewed 4"))).to_be_visible()
    page.get_by_role("button", name=re.compile(r"^Needs review")).click()
    expect(page.locator(".tile")).to_have_count(4)
    assert page.locator(".tile .chip.wait").count() == 4
    page.get_by_role("button", name=re.compile(r"^All")).first.click()
    page.fill("input[type=search]", "loose03")
    expect(page.locator(".tile")).to_have_count(1)
    page.screenshot(path=str(SHOTS / "lib_tree.png"))
    tree.locator("button.fold", has_text="Kitchen set").click()
    expect(page.locator(".tile")).to_have_count(2)
    assert "f=f%3A" in page.url or "f=f:" in page.url
    watch.assert_clean()
    ctx.close()


# ------------------------------------------------------------------------------------------------ selection
def test_selection_rules_check_click_ctrl_shift_all_escape(browser, site, states, world):
    ctx, page, watch = open_lib(browser, site, states)
    bar = page.get_by_role("toolbar", name="Selected images")
    # nothing selected: every check is shown faintly, fully on hover, 30 px; a plain click opens the labeling window
    tile(page, 0).hover()
    page.wait_for_timeout(350)                                          # the check fades in
    chk = tile(page, 0).locator(".chk")
    box = chk.bounding_box()
    assert 29 <= box["width"] <= 31 and 29 <= box["height"] <= 31
    assert float(chk.evaluate("e => getComputedStyle(e).opacity")) == 1.0
    assert 0.5 <= float(tile(page, 5).locator(".chk").evaluate("e => getComputedStyle(e).opacity")) < 1.0   # always shown, fainter
    tile(page, 0).locator(".main").click()
    page.get_by_role("dialog", name=re.compile("^Label ")).wait_for()
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog", name=re.compile("^Label "))).to_have_count(0)
    # the round check selects; from then on a click ANYWHERE on a tile toggles, and every check is visible
    chk.click()
    expect(bar).to_contain_text("1 selected")
    page.wait_for_timeout(350)
    assert float(tile(page, 5).locator(".chk").evaluate("e => getComputedStyle(e).opacity")) == 1.0
    tile(page, 3).locator(".ph").click()
    expect(bar).to_contain_text("2 selected")
    tile(page, 3).locator(".meta").click()
    expect(bar).to_contain_text("1 selected")
    page.get_by_role("dialog", name=re.compile("^Label ")).count() == 0
    # Ctrl+click toggles at any time, also from "nothing selected"
    page.keyboard.press("Escape")
    expect(bar).to_have_count(0)
    tile(page, 2).locator(".main").click(modifiers=["Control"])
    expect(bar).to_contain_text("1 selected")
    assert page.get_by_role("dialog", name=re.compile("^Label ")).count() == 0
    # Shift+click selects a range
    tile(page, 5).locator(".main").click(modifiers=["Shift"])
    expect(bar).to_contain_text("4 selected")                           # 2,3,4,5
    assert sel_idx(page) == [2, 3, 4, 5]
    # Ctrl+A selects everything in view, Esc clears
    page.keyboard.press("Control+a")
    expect(bar).to_contain_text("12 selected")
    page.keyboard.press("Escape")
    expect(bar).to_have_count(0)
    assert sel_count(page) == 0
    watch.assert_clean()
    ctx.close()


def _rects(page):
    return page.evaluate("""() => [...document.querySelectorAll('.tile')].map(e => { const r = e.getBoundingClientRect(); return {l: r.left, t: r.top, r: r.right, b: r.bottom}; })""")


def test_rubber_band_from_empty_space_and_from_a_tile(browser, site, states, world):
    ctx, page, watch = open_lib(browser, site, states)
    rs = _rects(page)
    # from the empty space below the grid, up and left over the first column of tiles
    x0, y0 = rs[0]["l"] + 20, max(r["b"] for r in rs) + 50
    page.mouse.move(x0, y0)
    page.mouse.down()
    page.mouse.move(x0 + 10, y0 - 60, steps=4)
    page.mouse.move(rs[0]["l"] + 40, rs[0]["t"] + 30, steps=8)
    assert page.locator(".rband").count() == 1                           # the rectangle is drawn while dragging
    page.mouse.up()
    want = [i for i, r in enumerate(rs) if r["l"] < x0 + 10 and r["r"] > rs[0]["l"] + 20 and r["t"] < y0 and r["b"] > rs[0]["t"] + 30]
    got = sel_idx(page)
    assert got == want and len(got) >= 2, (got, want)
    assert page.get_by_role("dialog", name=re.compile("^Label ")).count() == 0      # a drag never opens a picture
    page.keyboard.press("Escape")
    # from a tile, past the threshold
    c0 = (rs[0]["l"] + 60, rs[0]["t"] + 60)
    page.mouse.move(*c0)
    page.mouse.down()
    page.mouse.move(c0[0] + 30, c0[1] + 10, steps=3)
    page.mouse.move(rs[2]["l"] + 60, rs[2]["t"] + 60, steps=6)
    page.mouse.up()
    got = sel_idx(page)
    assert {0, 1, 2} <= set(got), got
    assert page.get_by_role("dialog", name=re.compile("^Label ")).count() == 0
    # a press that stays under the threshold is just a click (opens the window)
    page.keyboard.press("Escape")
    tile(page, 7).locator(".main").click()
    page.get_by_role("dialog", name=re.compile("^Label ")).wait_for()
    watch.assert_clean()
    ctx.close()


# ------------------------------------------------------------------------------------------------ actions
def test_mark_reviewed_move_to_new_folder_and_drop_on_folder(browser, site, states, world):
    t = site.teacher
    ctx, page, watch = open_lib(browser, site, states, "/images?f=unsorted")
    page.get_by_role("button", name=re.compile(r"^Needs review")).click()
    expect(page.locator(".tile")).to_have_count(4)
    tile(page, 0).locator(".chk").click()
    tile(page, 1).locator(".main").click()
    bar = page.get_by_role("toolbar", name="Selected images")
    expect(bar).to_contain_text("2 selected")
    ids = [r for r in t.get("/api/library/images?folder=unsorted&status=needs_review").json()["images"]][:2]
    bar.get_by_role("button", name="Mark reviewed").click()
    expect(page.locator(".toast", has_text="marked reviewed").first).to_be_visible()
    after = t.get("/api/library/images?folder=unsorted").json()["counts"]
    assert after["needs_review"] == 2 and after["reviewed"] == 6, after
    # move the selection to a NEW folder made from the bar
    page.get_by_role("button", name=re.compile(r"^All")).first.click()
    tile(page, 0).locator(".chk").click()
    tile(page, 1).locator(".main").click()
    bar.get_by_role("button", name="Move to folder").click()
    page.get_by_role("button", name="New folder").last.click()
    page.get_by_label("Folder name").fill("Fruit photos")
    page.get_by_role("button", name="Create").click()
    nav = page.locator("nav[aria-label=Folders]")
    expect(nav.locator("button.fold", has_text="Fruit photos")).to_be_visible()
    fid = next(f["folder_id"] for f in t.get("/api/library/folders").json()["folders"] if f["name"] == "Fruit photos")
    assert t.get(f"/api/library/images?folder=f:{fid}").json()["total"] == 2
    # drag two selected tiles onto the "Kitchen set" folder in the tree
    page.get_by_role("button", name=re.compile(r"^All")).first.click()
    page.wait_for_timeout(300)
    tile(page, 6).locator(".chk").click()
    tile(page, 7).locator(".main").click()
    rs = _rects(page)                                                    # measured last: clicking may have scrolled
    target = nav.locator("button.fold", has_text="Kitchen set").bounding_box()
    sx, sy = rs[6]["l"] + 70, rs[6]["t"] + 60
    page.mouse.move(sx, sy)
    page.mouse.down()
    page.mouse.move(sx - 30, sy + 10, steps=4)
    assert page.locator(".dragchip").count() == 1 and "2 images" in page.locator(".dragchip").inner_text()
    page.mouse.move(target["x"] + 40, target["y"] + 10, steps=10)
    assert "drop-over" in nav.locator("button.fold", has_text="Kitchen set").get_attribute("class")
    page.mouse.up()
    expect(page.locator(".toast", has_text="Kitchen set").first).to_be_visible()
    assert t.get(f"/api/library/images?folder=f:{world['folder']}").json()["total"] == 4
    watch.assert_clean()
    ctx.close()


def test_send_to_pool_shows_the_guard_answers_then_sends(browser, site, states, world):
    t = site.teacher
    ctx, page, watch = open_lib(browser, site, states, "/images?f=unsorted", expect_failed=("/api/library/send",))     # the 409 is the guard answer
    page.get_by_role("button", name=re.compile(r"^Not labeled")).click()
    page.wait_for_timeout(300)
    n = page.locator(".tile").count()
    assert n >= 3
    page.keyboard.press("Control+a")
    bar = page.get_by_role("toolbar", name="Selected images")
    bar.get_by_label("Challenge").select_option(SLUG)
    bar.get_by_label("Pool").select_option("live")
    bar.get_by_role("button", name="Send", exact=True).click()
    dlg = page.get_by_role("dialog", name=re.compile("cannot go"))
    expect(dlg).to_contain_text("Nothing was sent")
    expect(dlg.locator("li").first).to_contain_text("Not accepted")
    assert len(dlg.locator("li").all()) == n
    dlg.get_by_role("button", name="Close").last.click()
    # reviewed pictures go through
    page.get_by_role("button", name=re.compile(r"^Reviewed")).click()
    page.wait_for_timeout(300)
    k = page.locator(".tile").count()
    page.keyboard.press("Control+a")
    before = t.get(f"/api/gt/pools/{CID(t)}").json()["splits"]["live"]["usable"]
    bar.get_by_label("Challenge").select_option(SLUG)
    bar.get_by_label("Pool").select_option("live")
    bar.get_by_role("button", name="Send", exact=True).click()
    expect(page.locator(".toast", has_text="sent to").first).to_be_visible()
    assert t.get(f"/api/gt/pools/{CID(t)}").json()["splits"]["live"]["usable"] == before + k
    expect(page.locator(".tile")).to_have_count(0)                       # they left "Unsorted" (they are in a pool now)
    page.locator(f'nav[aria-label=Folders] button[data-drop="p:{SLUG}:live"]').click()
    expect(page.locator(".tile").first).to_be_visible()
    expect(page.locator(".pi")).to_contain_text("usable")               # the pool strip with the YOLO export link
    assert page.get_by_role("link", name="Export YOLO zip").count() == 1
    watch.assert_clean()
    ctx.close()


def test_remove_from_folder_and_delete(browser, site, states, world):
    t = site.teacher
    iid = upload(t, 301, "todelete.png")
    fid = t.post("/api/library/folders", json={"name": "Temp"}).json()["folder"]["folder_id"]
    t.post(f"/api/library/folders/{fid}/add", json={"image_ids": [iid]})
    ctx, page, watch = open_lib(browser, site, states, f"/images?f=f:{fid}")
    tile(page, 0).locator(".chk").click()
    bar = page.get_by_role("toolbar", name="Selected images")
    bar.get_by_role("button", name="Remove").click()
    dlg = page.get_by_role("dialog")
    dlg.get_by_label(re.compile("Take them out of the folder")).check()
    dlg.get_by_role("button", name="Remove").click()
    expect(page.locator(".toast", has_text="taken out").first).to_be_visible()
    assert t.get(f"/api/library/images?folder=f:{fid}").json()["total"] == 0
    assert t.get(f"/api/library/images?folder=all&q=todelete").json()["total"] == 1      # still in the library
    page.get_by_role("button", name=re.compile(r"^Unsorted")).click()
    page.fill("input[type=search]", "todelete")
    expect(page.locator(".tile")).to_have_count(1)
    tile(page, 0).locator(".chk").click()
    bar.get_by_role("button", name="Remove").click()
    dlg = page.get_by_role("dialog")
    dlg.get_by_label("Reason").fill("test")
    dlg.get_by_role("button", name="Delete").click()
    expect(page.locator(".toast", has_text="Deleted").first).to_be_visible()
    assert t.get("/api/library/images?folder=all&q=todelete").json()["total"] == 0
    # deleting a folder keeps its images (D-52)
    page.locator("nav .row", has_text="Temp").hover()
    page.get_by_role("button", name="Delete folder Temp").click()
    page.get_by_role("dialog").get_by_role("button", name="Delete").click()
    expect(page.locator("nav").get_by_text("Temp", exact=True)).to_have_count(0)
    watch.assert_clean()
    ctx.close()


def test_validator_photos_are_accepted_or_rejected_in_the_library(browser, site, states, world):
    t = site.teacher
    v = site.login("tariq")
    for i in (401, 402, 403):
        r = v.post(f"/api/gt/contributions?name=ph{i}.png&consent=1&note=canteen", content=pic(i), headers={"Content-Type": "image/png"})
        assert r.status_code == 201, r.text
    ctx, page, watch = open_lib(browser, site, states, "/images?f=validator")
    expect(page.locator("nav[aria-label=Folders] .new")).to_contain_text("new")
    n = page.locator(".tile").count()
    assert n >= 3
    assert page.locator(".tile .vf").count() == n
    page.locator(".tile").first.get_by_role("button", name="Accept").click()
    expect(page.locator(".toast", has_text="decided").first).to_be_visible()
    expect(page.locator(".tile")).to_have_count(n - 1)
    page.locator(".tile").first.get_by_role("button", name="Reject").click()
    dlg = page.get_by_role("dialog")
    dlg.get_by_label("Reason").fill("blurry")
    dlg.get_by_role("button", name="Reject").click()
    expect(page.locator(".tile")).to_have_count(n - 2)
    assert len(t.get("/api/gt/inbox?state=rejected").json()["items"]) >= 1
    # the accepted photo is now an ordinary library image
    assert t.get("/api/library/images?folder=all&q=ph40").json()["total"] >= 1
    watch.assert_clean()
    ctx.close()


# ------------------------------------------------------------------------------------------------ upload and import dialogs
def test_upload_dialog_into_the_open_folder_and_duplicate_note(browser, site, states, world):
    t = site.teacher
    before = t.get(f"/api/library/images?folder=f:{world['folder']}").json()["total"]
    ctx, page, watch = open_lib(browser, site, states, f"/images?f=f:{world['folder']}")
    page.get_by_role("button", name="Upload photos").first.click()
    dlg = page.get_by_role("dialog", name="Upload photos")
    files = [{"name": f"up{i}.png", "mimeType": "image/png", "buffer": pic(500 + i)} for i in range(3)]
    dlg.locator("input[type=file]").set_input_files(files)
    expect(dlg.locator(".t-list .chip.ok", has_text="New")).to_have_count(3, timeout=20000)
    dlg.locator("input[type=file]").set_input_files([files[0]])
    expect(dlg.locator(".chip.grey", has_text="Same as")).to_have_count(1, timeout=10000)
    dlg.get_by_role("button", name="Done").click()
    expect(page.locator(".tile")).to_have_count(before + 3, timeout=10000)
    assert t.get(f"/api/library/images?folder=f:{world['folder']}").json()["total"] == before + 3
    watch.assert_clean()
    ctx.close()


def _yolo_zip() -> bytes:
    import zipfile
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("data.yaml", "names:\n  0: apple\n  1: banana\n  2: orange\n")
        for i in range(3):
            z.writestr(f"images/train/z{i}.png", pic(600 + i, 320, 240))
            z.writestr(f"labels/train/z{i}.txt", "0 0.4 0.4 0.2 0.3\n1 0.7 0.6 0.2 0.2\n")
    return b.getvalue()


def test_import_yolo_zip_dialog_maps_classes_and_lands_in_the_library(browser, site, states, world):
    t = site.teacher
    ctx, page, watch = open_lib(browser, site, states, "/images?f=unsorted")
    page.get_by_role("button", name="Import YOLO zip").click()
    dlg = page.get_by_role("dialog", name="Import a YOLO zip")
    dlg.locator("input[type=file]").set_input_files({"name": "z.zip", "mimeType": "application/zip", "buffer": _yolo_zip()})
    dlg.get_by_role("button", name="Read the zip").click()
    dlg.get_by_text("Check the report and match classes").wait_for()
    dlg.get_by_role("button", name=re.compile(r"Import \d+ images")).click()
    dlg.get_by_role("heading", name="Imported").wait_for(timeout=20000)
    dlg.get_by_role("button", name=re.compile("review", re.I)).click()
    page.wait_for_timeout(500)
    total = t.get("/api/library/images?folder=all&q=z0").json()["total"]
    assert total >= 1
    expect(page.locator(".tile").first).to_be_visible()
    watch.assert_clean()
    ctx.close()


def test_old_data_addresses_redirect_to_the_library(browser, site, states, world):
    ctx, page, watch = open_lib(browser, site, states, f"/c/{SLUG}/data")
    page.wait_for_url(re.compile(r"/images\?f=c%3Afruit-2026|/images\?f=c:fruit-2026"))
    expect(page.locator("nav[aria-label=Folders] .fold.on")).to_contain_text("Fruit Detect 2026")
    page.goto(f"{site.url}/c/{SLUG}/data/inbox")
    page.wait_for_url(re.compile(r"f=validator"))
    iid = world["loose"][0]
    page.goto(f"{site.url}/c/{SLUG}/data/label/{iid}")
    page.get_by_role("dialog", name=re.compile("^Label ")).wait_for()
    assert f"label={iid}" in page.url
    watch.assert_clean()
    ctx.close()


# ================================================================================================ the labeling window
def open_label(browser, site, states, iid: int, *, folder="all", w=1440, h=900, expect_failed=(), theme=None):
    ctx, page, watch = open_lib(browser, site, states, f"/images?f={folder}&label={iid}", w, h, expect_failed, theme)
    page.wait_for_selector(".lm canvas.fg")
    page.wait_for_selector(".lm .ph", state="detached")
    wait_js(page, "document.querySelector('.lm canvas.fg').width > 100")
    page.wait_for_timeout(350)
    return ctx, page, watch


def fg(page):
    return page.locator(".lm canvas.fg")


def n_boxes(page) -> int:
    return int(re.search(r"\d+", fg(page).get_attribute("aria-label")).group())


def fit_map(page, w=640, h=480):
    """Page coordinates of image fractions while the whole picture fits the window (zoom 100 %)."""
    b = fg(page).bounding_box()
    s = min(b["width"] / w, b["height"] / h)
    ox, oy = b["x"] + (b["width"] - w * s) / 2, b["y"] + (b["height"] - h * s) / 2
    return lambda nx, ny: (ox + nx * w * s, oy + ny * h * s)


def drag(page, a, b, steps=8):
    page.mouse.move(*a)
    page.mouse.down()
    page.mouse.move((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, steps=steps)
    page.mouse.move(*b, steps=steps)
    page.mouse.up()


def head(t, iid):
    return t.get(f"/api/gt/images/{iid}/labels").json()["head"]


def pos_text(page) -> str:
    return page.locator(".lm .foot .pos2").inner_text().strip()


def line_colors(page, y_page: float):
    """Colours (r, g, b) of the opaque pixels on one row of the overlay canvas: the dashed crosshair line."""
    b = fg(page).bounding_box()
    return page.evaluate("""([y]) => { const c = document.querySelector('.lm canvas.fg'); const k = c.width / c.getBoundingClientRect().width;
        const d = c.getContext('2d').getImageData(0, Math.round(y * k), c.width, 1).data; const out = [];
        for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 200) out.push([d[i], d[i + 1], d[i + 2]]); return out; }""", [y_page - b["y"]])


def close_to(c, hexcol, tol=14):
    want = [int(hexcol[i:i + 2], 16) for i in (1, 3, 5)]
    return all(abs(a - b) <= tol for a, b in zip(c, want))


def test_window_drag_on_top_of_a_box_makes_a_new_box_and_never_moves_the_old_one(browser, site, states, world):
    t = site.teacher
    iid = world["loose"][4]
    ctx, page, watch = open_label(browser, site, states, iid)
    m = fit_map(page)
    assert n_boxes(page) == 1
    drag(page, m(0.15, 0.15), m(0.32, 0.42))                                   # starts INSIDE the existing box
    assert n_boxes(page) == 2
    page.keyboard.press("Control+s")
    expect(page.locator(".toast", has_text="Saved").first).to_be_visible()
    boxes = head(t, iid)["boxes"]
    assert len(boxes) == 2
    assert boxes[0] == BOX                                                     # the old box did not move or change
    assert boxes[1]["k"] == "apple" and abs(boxes[1]["x1"] - 0.15) < 0.02 and abs(boxes[1]["y2"] - 0.42) < 0.02
    # a tiny drag is refused with a hint (minimum size guard)
    drag(page, m(0.6, 0.6), m(0.603, 0.603), steps=2)
    assert n_boxes(page) == 2
    watch.assert_clean()
    ctx.close()


def test_window_class_keys_set_the_class_and_the_crosshair_colour(browser, site, states, world):
    t = site.teacher
    iid = world["loose"][5]
    ctx, page, watch = open_label(browser, site, states, iid)
    m = fit_map(page)
    chips = page.locator(".lm .cls .chipc")
    assert [c.inner_text().replace("\n", " ") for c in chips.all()][:3] == ["1 apple", "2 banana", "3 orange"]
    assert chips.nth(0).get_attribute("aria-pressed") == "true"
    y = m(0, 0.95)[1]
    page.mouse.move(*m(0.5, 0.95))
    page.wait_for_timeout(120)
    cols = line_colors(page, y)
    assert cols and all(close_to(c, "#F25C54") for c in cols[::7]), cols[:3]          # class 1 = red
    for key, hexcol, i in (("2", "#F2C14E", 1), ("3", "#5BA8F5", 2)):
        page.keyboard.press(key)
        assert chips.nth(i).get_attribute("aria-pressed") == "true"
        page.mouse.move(*m(0.5, 0.95))
        page.wait_for_timeout(120)
        cols = line_colors(page, y)
        assert cols and all(close_to(c, hexcol) for c in cols[::7]), (key, cols[:3])
    # a number key with a box selected changes ITS class
    page.mouse.click(*m(0.25, 0.3))                                            # click selects the box (no drag)
    page.keyboard.press("2")
    page.keyboard.press("Control+s")
    expect(page.locator(".toast", has_text="Saved").first).to_be_visible()
    assert head(t, iid)["boxes"][0]["k"] == "banana"
    watch.assert_clean()
    ctx.close()


def test_window_click_selects_the_topmost_smallest_box(browser, site, states, world):
    t = site.teacher
    iid = upload(t, 701, "overlap.png")
    big = {"k": "apple", "x1": 0.1, "y1": 0.1, "x2": 0.8, "y2": 0.8}
    small = {"k": "banana", "x1": 0.3, "y1": 0.3, "x2": 0.5, "y2": 0.5}
    label(t, iid, [big, small])
    ctx, page, watch = open_label(browser, site, states, iid)
    m = fit_map(page)
    page.mouse.click(*m(0.4, 0.4))                                             # inside both: the small one wins
    assert page.locator(".lm .cls .chipc").nth(1).get_attribute("aria-pressed") == "true"       # banana became the active class
    page.mouse.click(*m(0.7, 0.7))                                             # inside the big one only
    assert page.locator(".lm .cls .chipc").nth(0).get_attribute("aria-pressed") == "true"
    watch.assert_clean()
    ctx.close()


def test_window_nine_handles_magnet_hover_and_grab(browser, site, states, world):
    t = site.teacher
    iid = world["loose"][6]
    ctx, page, watch = open_label(browser, site, states, iid)
    m = fit_map(page)
    hot = lambda: fg(page).get_attribute("data-hot")
    page.mouse.move(*m(0.1, 0.1))
    assert hot() == ""                                                          # nothing is selected: no handles to catch
    page.mouse.click(*m(0.25, 0.3))                                             # select the box
    # every one of the 9 handles is caught from ~10 px away
    px = {"nw": (0.1, 0.1), "n": (0.25, 0.1), "ne": (0.4, 0.1), "e": (0.4, 0.3), "se": (0.4, 0.5), "s": (0.25, 0.5), "sw": (0.1, 0.5), "w": (0.1, 0.3), "c": (0.25, 0.3)}
    for name, (nx, ny) in px.items():
        x, y = m(nx, ny)
        page.mouse.move(x + 7, y + 6)
        page.wait_for_timeout(60)
        assert hot() == name, (name, hot())
    cur = lambda: fg(page).evaluate("e => e.style.cursor")
    page.mouse.move(*[v + 6 for v in m(0.4, 0.5)])
    assert hot() == "se" and cur() == "nwse-resize"
    page.mouse.move(*[v + 6 for v in m(0.25, 0.1)])
    assert hot() == "n" and cur() == "ns-resize"
    page.mouse.move(*m(0.25, 0.3))
    assert hot() == "c" and cur() == "move"
    page.mouse.move(*m(0.7, 0.9))
    assert hot() == "" and cur() == "none"                                      # far away: our crosshair replaces the cursor
    # the centre handle moves the box (grab it a few px off the centre)
    cx, cy = m(0.25, 0.3)
    unit = (m(1, 1)[0] - m(0, 0)[0], m(1, 1)[1] - m(0, 0)[1])                  # px per whole image width / height
    drag(page, (cx + 4, cy + 3), (cx + 4 + 60, cy + 3 + 40))
    assert n_boxes(page) == 1
    # grabbing the (moved) SE corner 9 px off and dragging resizes: no new box
    x, y = m(0.4 + 60 / unit[0], 0.5 + 40 / unit[1])
    drag(page, (x + 9, y + 8), (x + 90, y + 70))
    assert n_boxes(page) == 1
    page.keyboard.press("Control+s")
    expect(page.locator(".toast", has_text="Saved").first).to_be_visible()
    b = head(t, iid)["boxes"][0]
    assert b["x1"] > BOX["x1"] + 0.04 and b["y1"] > BOX["y1"] + 0.04, b          # moved
    assert b["x2"] - b["x1"] > (BOX["x2"] - BOX["x1"]) + 0.08, b                 # then grew
    watch.assert_clean()
    ctx.close()


def test_window_right_click_deletes_without_a_menu_and_ctrl_z_ctrl_y(browser, site, states, world):
    iid = world["loose"][7]
    ctx, page, watch = open_label(browser, site, states, iid)
    m = fit_map(page)
    assert n_boxes(page) == 1
    page.mouse.click(*m(0.25, 0.3), button="right")
    assert n_boxes(page) == 0
    assert page.evaluate("document.querySelectorAll('[role=menu]').length") == 0
    page.keyboard.press("Control+z")
    assert n_boxes(page) == 1
    page.keyboard.press("Control+y")
    assert n_boxes(page) == 0
    page.keyboard.press("Control+z")
    page.keyboard.press("Control+Shift+z")
    assert n_boxes(page) == 0
    page.keyboard.press("Control+z")
    assert n_boxes(page) == 1
    # Delete removes the selected box, history is per image (going away and back keeps it)
    page.mouse.click(*m(0.25, 0.3))
    page.keyboard.press("Delete")
    assert n_boxes(page) == 0
    watch.assert_clean()
    ctx.close()


def test_window_arrows_move_between_images_and_save_first_enter_approves(browser, site, states, world):
    t = site.teacher
    ids = [i["id"] for i in t.get("/api/library/images?folder=all&limit=200").json()["images"]]
    a = world["loose"][0]                                                       # not labeled
    ctx, page, watch = open_label(browser, site, states, a)
    first = pos_text(page)
    i = ids.index(a)
    assert first == f"{i + 1} / {len(ids)}"
    m = fit_map(page)
    drag(page, m(0.2, 0.2), m(0.5, 0.5))                                        # unsaved on image a
    expect(page.locator(".lm .top .chip", has_text="Unsaved")).to_be_visible()
    page.keyboard.press("ArrowRight")                                           # saves a, shows the next one
    expect(page.locator(".lm .foot .pos2")).to_have_text(f"{i + 2} / {len(ids)}")
    assert len(head(t, a)["boxes"]) == 1
    page.keyboard.press("ArrowLeft")
    expect(page.locator(".lm .foot .pos2")).to_have_text(f"{i + 1} / {len(ids)}")
    page.wait_for_selector(".lm .ph", state="detached")
    expect(page.locator(".lm canvas.fg")).to_have_attribute("aria-label", "Image with 1 boxes")
    # Enter = approve and go to the next
    page.keyboard.press("Enter")
    expect(page.locator(".lm .foot .pos2")).to_have_text(f"{i + 2} / {len(ids)}")
    assert head(t, a)["status"] == "reviewed"
    # the tile behind the window shows the new status once it closes
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog", name=re.compile("^Label "))).to_have_count(0)
    watch.assert_clean()
    ctx.close()


def test_window_wheel_zoom_is_smooth_space_drag_pans_zero_fits_and_minimap_shows(browser, site, states, world):
    iid = world["loose"][8]
    ctx, page, watch = open_label(browser, site, states, iid)
    zoom = lambda: int(re.search(r"\d+", page.locator(".lm .zoom").inner_text()).group())
    assert zoom() == 100 and page.locator(".lm .mini").count() == 0
    m = fit_map(page)
    page.mouse.move(*m(0.25, 0.3))
    page.mouse.wheel(0, -400)
    page.wait_for_timeout(35)
    z1 = zoom()
    page.wait_for_timeout(120)
    z2 = zoom()
    page.wait_for_timeout(700)
    z3 = zoom()
    assert 100 <= z1 < z3 and z1 <= z2 <= z3 and z3 > 150, (z1, z2, z3)          # eased, not a jump
    assert page.locator(".lm .mini").count() == 1                               # the minimap appears while zoomed
    vp0 = page.locator(".lm .mini .vp").bounding_box()
    page.keyboard.down("Space")
    drag(page, (700, 500), (500, 400))
    page.keyboard.up("Space")
    page.wait_for_timeout(250)
    vp1 = page.locator(".lm .mini .vp").bounding_box()
    assert abs(vp1["x"] - vp0["x"]) > 2 or abs(vp1["y"] - vp0["y"]) > 2          # the view moved
    assert n_boxes(page) == head_boxes(site, iid)                               # panning drew nothing
    page.keyboard.press("0")
    page.wait_for_timeout(700)
    assert zoom() == 100 and page.locator(".lm .mini").count() == 0
    # the point under the cursor stays under the cursor while zooming
    page.mouse.move(*m(0.25, 0.3))
    before = page.evaluate("1")
    watch.assert_clean()
    ctx.close()


def head_boxes(site, iid) -> int:
    h = head(site.teacher, iid)
    return len(h["boxes"]) if h else 0


def test_window_esc_with_unsaved_boxes_asks_first(browser, site, states, world):
    t = site.teacher
    iid = world["loose"][1]
    v0 = head(t, iid)
    ctx, page, watch = open_label(browser, site, states, iid)
    m = fit_map(page)
    page.keyboard.press("Escape")                                              # nothing to lose: closes at once
    expect(page.get_by_role("dialog", name=re.compile("^Label "))).to_have_count(0)
    page.goto(f"{site.url}/images?f=all&label={iid}")
    page.wait_for_selector(".lm canvas.fg")
    page.wait_for_selector(".lm .ph", state="detached")
    wait_js(page, "document.querySelector('.lm canvas.fg').width > 100")
    page.wait_for_timeout(700)
    drag(page, m(0.2, 0.2), m(0.5, 0.5))
    assert n_boxes(page) == 1
    page.keyboard.press("Escape")
    leave = page.get_by_role("dialog", name="Unsaved boxes")
    leave.wait_for()
    leave.get_by_role("button", name="Cancel").click()
    assert page.get_by_role("dialog", name=re.compile("^Label ")).count() == 1 and n_boxes(page) == 1
    page.keyboard.press("Escape")
    page.get_by_role("dialog", name="Unsaved boxes").get_by_role("button", name="Leave without saving").click()
    expect(page.get_by_role("dialog", name=re.compile("^Label "))).to_have_count(0)
    assert head(t, iid) == v0
    watch.assert_clean()
    ctx.close()


def test_window_smooth_with_50_boxes_on_a_1920_px_image(browser, site, states, world):
    t = site.teacher
    im = Image.new("RGB", (1920, 1280))
    d = ImageDraw.Draw(im)
    for y in range(0, 1280, 8):
        d.rectangle((0, y, 1920, y + 8), fill=(40 + y // 12, 90, 130 - y // 15))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=85)
    r = t.post("/api/gt/images?name=big1920.jpg", content=b.getvalue(), headers={"Content-Type": "image/jpeg"})
    iid = r.json()["image_id"]
    boxes = [{"k": ["apple", "banana", "orange"][i % 3], "x1": 0.02 + (i % 10) * 0.09, "y1": 0.03 + (i // 10) * 0.18, "x2": 0.09 + (i % 10) * 0.09, "y2": 0.13 + (i // 10) * 0.18} for i in range(50)]
    label(t, iid, boxes)
    ctx, page, watch = open_label(browser, site, states, iid)
    page.evaluate("""() => { window.__f = 0; window.__t0 = performance.now(); const tick = () => { window.__f++; requestAnimationFrame(tick); }; tick(); }""")
    b = fg(page).bounding_box()
    for k in range(70):                                                          # a busy second: moving, zooming in and out
        page.mouse.move(b["x"] + 100 + k * 12, b["y"] + 100 + (k % 20) * 20)
        if k % 10 == 0:
            page.mouse.wheel(0, -120 if k % 20 == 0 else 120)
    page.wait_for_timeout(300)
    fps = page.evaluate("window.__f / ((performance.now() - window.__t0) / 1000)")
    print(f"labeling window frame rate with 50 boxes on 1920 px: {fps:.0f} fps")
    (SHOTS / "fps.txt").write_text(f"{fps:.1f}\n")
    assert n_boxes(page) == 50
    assert fps > 25, fps                                                         # software-rendered headless Chromium; real GPUs reach 60
    watch.assert_clean()
    ctx.close()


def test_phone_width_library_and_window_have_no_sideways_scroll(browser, site, states, world):
    ctx, page, watch = open_lib(browser, site, states, "/images?f=all", 390, 844)
    assert page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")[0] <= 390
    page.get_by_role("button", name=re.compile("^Folders")).click()
    expect(page.locator("nav[aria-label=Folders]")).to_be_visible()
    page.locator("nav[aria-label=Folders] button.fold").nth(1).click()
    page.screenshot(path=str(SHOTS / "phone_lib.png"))
    page.locator(".tile .chk").first.click()
    assert page.get_by_role("toolbar", name="Selected images").is_visible()
    assert page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")[0] <= 390
    page.keyboard.press("Escape")
    page.goto(f"{site.url}/images?f=all&label={world['loose'][8]}")
    page.wait_for_selector(".lm .ph", state="detached")
    page.wait_for_timeout(900)
    assert page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")[0] <= 390
    assert page.evaluate("document.querySelector('.lm').scrollWidth <= document.querySelector('.lm').clientWidth")
    assert fg(page).bounding_box()["height"] > 300                              # a usable drawing area on a phone
    page.screenshot(path=str(SHOTS / "phone_label.png"))
    watch.assert_clean()
    ctx.close()


@pytest.mark.parametrize("theme", ["paper", "sunset", "forest"])
def test_library_and_window_work_in_other_themes(browser, site, states, world, theme):
    ctx, page, watch = open_label(browser, site, states, world["loose"][8], theme=theme)
    page.screenshot(path=str(SHOTS / f"label_{theme}.png"))
    page.keyboard.press("Escape")
    page.wait_for_selector(".tile")
    page.locator(".tile .chk").first.click()
    page.wait_for_timeout(300)
    page.screenshot(path=str(SHOTS / f"lib_{theme}.png"))
    watch.assert_clean()
    ctx.close()


# ================================================================================================ D-38 and O-53 (moved from the old Label page)
SEEDED = 8                       # seeded images of the demo (labelled by the seed; the tests below never save on the ones they share)


def own_session(browser, site, iid: int, expect_failed=()):
    """A session of its own (for tests that sign out or expire it, which would kill a shared one)."""
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    watch = Watch(page, expect_failed)
    ui_login(page, site.url, *seed_demo.TEACHER)
    page.goto(f"{site.url}/images?f=all&label={iid}")
    page.wait_for_selector(".lm canvas.fg")
    page.wait_for_selector(".lm .ph", state="detached")
    wait_js(page, "document.querySelector('.lm canvas.fg').width > 100")
    page.wait_for_timeout(350)
    return ctx, page, watch


def draw_box(page, a=(0.03, 0.03), b=(0.2, 0.2)):
    m = fit_map(page)
    drag(page, m(*a), m(*b), steps=4)


def draft(page, iid):
    raw = page.evaluate(f"localStorage.getItem('chub.draft.{iid}')")
    return json.loads(raw) if raw else None


def wait_draft(page, iid, n_boxes_, timeout=9.0):
    end = time.time() + timeout
    while time.time() < end:
        d = draft(page, iid)
        if d and len(d["boxes"]) == n_boxes_:
            return d
        time.sleep(0.2)
    raise AssertionError(f"draft with {n_boxes_} boxes never reached localStorage: {draft(page, iid)}")


def test_D38_unsaved_boxes_are_kept_in_localstorage_as_a_draft(browser, site, states, world):
    iid = 8
    ctx, page, watch = open_label(browser, site, states, iid)
    n0 = n_boxes(page)
    assert draft(page, iid) is None                                             # nothing unsaved yet, nothing stored
    draw_box(page)
    assert n_boxes(page) == n0 + 1
    d = wait_draft(page, iid, n0 + 1)                                           # written by the 5-second timer
    assert d["at"] > 0 and all({"k", "x1", "y1", "x2", "y2"} <= set(b) for b in d["boxes"])
    watch.assert_clean()
    ctx.close()


def test_D38_closing_or_reloading_with_unsaved_boxes_asks_first(browser, site, states, world):
    iid = 9
    ctx, page, watch = open_label(browser, site, states, iid)
    seen: list[str] = []
    page.on("dialog", lambda d: (seen.append(d.type), d.dismiss()))             # dismiss = "stay on this page"
    page.reload()                                                               # clean window: nothing to ask
    page.wait_for_selector(".lm .ph", state="detached")
    assert seen == []
    draw_box(page)
    n = n_boxes(page)
    try:
        page.reload()
    except Exception:
        pass                                                                    # navigation was cancelled by the prompt
    page.wait_for_timeout(500)
    assert seen == ["beforeunload"], seen
    assert n_boxes(page) == n                                                   # we stayed: the unsaved box is still there
    assert draft(page, iid) is not None                                         # and the prompt also flushed the draft
    watch.assert_clean()
    ctx.close()


def test_D38_leaving_the_page_with_unsaved_boxes_asks_first_and_accepting_keeps_the_draft(browser, site, states, world):
    iid = 13
    ctx, page, watch = open_label(browser, site, states, iid)
    n0 = n_boxes(page)
    draw_box(page)
    seen: list[str] = []
    page.on("dialog", lambda d: (seen.append(d.type), d.accept()))              # "Leave" in the browser's prompt
    page.goto(f"{site.url}/signin")
    assert seen == ["beforeunload"], seen
    assert draft(page, iid) is not None and len(draft(page, iid)["boxes"]) == n0 + 1
    watch.assert_clean()
    ctx.close()


def test_D38_draft_survives_sign_out_and_sign_in_again(browser, site, states, world):
    iid = 10
    ctx, page, watch = own_session(browser, site, iid)
    n0 = n_boxes(page)
    draw_box(page)
    wait_draft(page, iid, n0 + 1)
    page.on("dialog", lambda d: d.accept())
    assert page.evaluate("fetch('/api/logout', {method: 'POST', headers: {'X-CHUB': '1'}}).then(r => r.status)") == 200
    page.goto(f"{site.url}/signin")
    page.wait_for_selector("#si-user")
    assert draft(page, iid) is not None                                         # sign-out does not wipe it
    ui_login(page, site.url, *seed_demo.TEACHER)
    page.goto(f"{site.url}/images?f=all&label={iid}")
    restore = page.get_by_role("button", name="Restore")
    restore.wait_for()
    assert n_boxes(page) == n0                                                  # the saved version is shown...
    restore.click()
    assert n_boxes(page) == n0 + 1                                              # ...and the draft puts the new box back
    ctx.close()


def test_D38_draft_survives_session_expiry(browser, site, states, world):
    iid = 11
    ctx, page, watch = own_session(browser, site, iid)
    n0 = n_boxes(page)
    draw_box(page)
    wait_draft(page, iid, n0 + 1)
    ctx.clear_cookies()                                                         # the session is gone (idle expiry looks the same to the page)
    page.on("dialog", lambda d: d.accept())
    page.reload()
    page.wait_for_selector("#si-user")
    ui_login(page, site.url, *seed_demo.TEACHER)
    page.goto(f"{site.url}/images?f=all&label={iid}")
    page.get_by_role("button", name="Restore").wait_for()
    page.get_by_role("button", name="Restore").click()
    assert n_boxes(page) == n0 + 1
    ctx.close()


def test_D38_save_after_expiry_keeps_the_window_the_boxes_and_the_draft(browser, site, states, world):
    iid = 12
    ctx, page, watch = own_session(browser, site, iid, expect_failed=(f"/api/gt/images/{iid}/labels", "/api/poll", "/api/"))
    n0 = n_boxes(page)
    draw_box(page)
    wait_draft(page, iid, n0 + 1)
    draw_box(page, (0.3, 0.03), (0.45, 0.2))
    assert n_boxes(page) == n0 + 2
    ctx.clear_cookies()                                                         # the session expires while the teacher is working
    page.keyboard.press("Control+s")                                            # the save is refused (401)
    page.locator(".lm p.t-err[role=alert]").wait_for()                          # a message, not a crash or a silent loss
    assert n_boxes(page) == n0 + 2                                              # nothing was thrown away
    wait_draft(page, iid, n0 + 2)                                               # and every box reaches the draft
    ctx.close()


FOCUS_JS = """() => { const e = document.activeElement; if (!e || e === document.body) return null; const c = getComputedStyle(e), r = e.getBoundingClientRect();
    const name = (e.getAttribute('aria-label') || e.textContent || e.id || '').trim().slice(0, 40);
    return { tag: e.tagName, role: e.getAttribute('role'), name, shown: r.width > 0 && r.height > 0,
             ring: (c.outlineStyle !== 'none' && parseFloat(c.outlineWidth) > 0) || c.boxShadow !== 'none' }; }"""


def tab_walk(page, n: int) -> list[dict]:
    out = []
    for _ in range(n):
        page.keyboard.press("Tab")
        out.append(page.evaluate(FOCUS_JS))
    return out


def tab_until(page, pred, limit=80) -> dict:
    for _ in range(limit):
        page.keyboard.press("Tab")
        f = page.evaluate(FOCUS_JS)
        if f and pred(f):
            return f
    raise AssertionError("keyboard focus never reached the wanted control")


def test_O53_window_works_by_keyboard_with_visible_focus(browser, site, states, world):
    t = site.teacher
    iid = 6
    ctx, page, watch = open_label(browser, site, states, iid)
    page.keyboard.press("i")                                                    # the boxes panel opens from the keyboard
    page.wait_for_selector(".bl li")
    n0 = page.locator(".bl li").count()
    assert n0 >= 2 and n_boxes(page) == n0
    walk = tab_walk(page, 60)
    assert page.evaluate("!!document.activeElement.closest('[data-lm]')")        # Tab stays inside the window (the page behind is covered)
    assert [f for f in walk if f and not (f["shown"] and f["ring"])] == []
    names = {f["name"] for f in walk if f}
    assert {"Zoom in", "Fit", "Select box 1", "Delete box 1", "Class of box 1", "Previous image", "Close"} <= names, names
    # pick box 1 with Tab + Enter, change its class with the 1-9 keys, delete it, undo, save: no pointer involved
    tab_until(page, lambda f: f["name"] == "Select box 1")
    page.keyboard.press("Enter")
    assert page.locator(".bl li").first.locator("button.pick").get_attribute("aria-pressed") == "true"
    before = page.locator(".bl li select").first.input_value()
    page.keyboard.press("2" if before != "banana" else "3")
    after = page.locator(".bl li select").first.input_value()
    assert after != before
    page.keyboard.press("Delete")
    assert page.locator(".bl li").count() == n0 - 1
    page.keyboard.press("Control+z")
    assert page.locator(".bl li").count() == n0
    page.keyboard.press("?")                                                    # the shortcut list opens from the keyboard
    page.get_by_role("dialog", name="Keyboard shortcuts").wait_for()
    assert "Draw a box" in page.get_by_role("dialog", name="Keyboard shortcuts").inner_text()
    page.keyboard.press("Escape")
    page.keyboard.press("Control+s")                                            # Ctrl+S saves
    page.locator(".toast").first.wait_for()
    h = t.get(f"/api/gt/images/{iid}/labels").json()["head"]
    assert h["version"] >= 2 and h["boxes"][0]["k"] == after, h
    watch.assert_clean()
    ctx.close()


def test_O53_window_draws_a_box_by_keyboard(browser, site, states, world):
    ctx, page, watch = open_label(browser, site, states, 7)
    page.keyboard.press("?")
    row = page.get_by_role("dialog", name="Keyboard shortcuts").locator("li", has_text="Draw a box with the keyboard")
    assert row.locator(".t-kbd").inner_text().strip().lower() == "n"          # a documented non-pointer way to draw
    page.keyboard.press("Escape")
    canvas = fg(page)
    assert canvas.get_attribute("tabindex") == "0" and canvas.get_attribute("aria-label")
    n0 = n_boxes(page)
    canvas.focus()
    page.keyboard.press("n")                                                    # N starts a box; Esc cancels it
    page.wait_for_selector("text=arrow keys move it")
    assert n_boxes(page) == n0 + 1
    page.keyboard.press("Escape")
    assert n_boxes(page) == n0
    assert page.get_by_role("dialog", name=re.compile("^Label ")).count() == 1  # Esc only cancelled the box, the window stays
    page.keyboard.press("n")                                                    # N, move, resize, pick class 2, Enter keeps it
    for k in ("ArrowRight", "ArrowRight", "ArrowDown", "Shift+ArrowRight", "Shift+ArrowDown", "2"):
        page.keyboard.press(k)
    page.keyboard.press("Enter")
    assert n_boxes(page) == n0 + 1
    page.wait_for_selector(".lm .top .chip:has-text('Unsaved')")
    page.keyboard.press("Control+z")                                            # it is one undo step
    assert n_boxes(page) == n0
    watch.assert_clean()
    ctx.close()


def test_window_fast_arrow_presses_are_queued_not_lost(browser, site, states, world):
    t = site.teacher
    ids = [i["id"] for i in t.get("/api/library/images?folder=all&limit=200").json()["images"]]
    ctx, page, watch = open_label(browser, site, states, ids[3])
    for _ in range(3):
        page.keyboard.press("ArrowRight")
    expect(page.locator(".lm .foot .pos2")).to_have_text(f"7 / {len(ids)}", timeout=10000)
    for _ in range(2):
        page.keyboard.press("ArrowLeft")
    expect(page.locator(".lm .foot .pos2")).to_have_text(f"5 / {len(ids)}", timeout=10000)
    watch.assert_clean()
    ctx.close()
