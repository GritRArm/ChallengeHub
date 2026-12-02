"""D-59: Ctrl+A in the image library selects every picture of the folder and filter, not only the 96 tiles on screen.

Found by the offline rehearsal: a folder of 128 imported photos said "96 selected" after Ctrl+A, and "Mark reviewed"
then reviewed only 96. The library loads pictures in pages of 96 while scrolling; "select all" must ask the hub for all ids.

Run: .venv/bin/python -m pytest -q -p no:cacheprovider tests/ui/test_library_select_all.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import seed_demo  # noqa: E402
import teacher_build  # noqa: E402
from conftest_real import new_page, ui_login  # noqa: E402
from test_library import pic  # noqa: E402

TEACHER = ("mrall", "Teach-all-2026")
N = 130


@pytest.fixture(scope="module")
def hub(tmp_path_factory):
    import hub.app as hub_app
    old = hub_app.STATIC_DIR
    hub_app.STATIC_DIR = teacher_build.build(tmp_path_factory.mktemp("sel"))
    try:
        with seed_demo.start_demo(seed=False) as d:
            r = httpx.post(d.url + "/api/setup", headers={"X-CHUB": "1"},
                           json={"code": d.setup_code, "username": TEACHER[0], "password": TEACHER[1], "name": "Mr All", "nickname": "MrAll"})
            assert r.status_code == 200, r.text
            t = d.login(*TEACHER)
            d.ids = []
            for i in range(N):
                r = t.post(f"/api/gt/images?name=p{i:03d}.png", content=pic(1000 + i, 96, 72), headers={"Content-Type": "image/png"})
                assert r.status_code in (200, 201), r.text
                d.ids.append(r.json()["image_id"])
            d.t = t
            ch = t.post("/api/challenges", json={"slug": "sel-all", "title": "Select all"}).json()["challenge"]
            t.patch("/api/challenges/sel-all", json={"row_version": ch["row_version"], "classes": ["apple", "banana"]})
            d.cid = ch["id"]
            yield d
    finally:
        hub_app.STATIC_DIR = old


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def test_D59_ctrl_a_selects_every_picture_of_the_folder_not_only_the_loaded_page(browser, hub):
    ctx, page, errors = new_page(browser, 1440, 900)
    ui_login(page, hub.url, *TEACHER)
    page.goto(hub.url + "/images?f=unsorted")
    page.wait_for_selector(".tile")
    assert page.locator(".tile").count() == 96                           # the first page only: 130 exist
    bar = page.get_by_role("toolbar", name="Selected images")
    page.keyboard.press("Control+a")
    expect(bar).to_contain_text(f"{N} selected")
    # a bulk action reaches the pictures that were never on screen: move them all into a new folder
    bar.get_by_role("button", name="Move to folder").click()
    page.get_by_role("button", name="New folder").last.click()
    page.get_by_label("Folder name").fill("Everything")
    page.get_by_role("button", name="Create").click()
    expect(page.locator("nav[aria-label=Folders] button.fold", has_text="Everything")).to_be_visible()
    fid = next(f["folder_id"] for f in hub.t.get("/api/library/folders").json()["folders"] if f["name"] == "Everything")
    assert hub.t.get(f"/api/library/images?folder=f:{fid}").json()["total"] == N
    assert errors == []
    ctx.close()


def test_D59_select_all_follows_the_filter_and_the_search_and_escape_clears(browser, hub):
    t = hub.t
    for i in hub.ids[:110]:                                              # 110 pictures with a person's label, 20 without
        head = t.get(f"/api/gt/images/{i}/labels").json()["head"]
        r = t.post(f"/api/gt/images/{i}/labels", json={"boxes": [{"k": "apple", "x1": 0.1, "y1": 0.1, "x2": 0.4, "y2": 0.5}],
                                                      "base_version": head["version"] if head else None, "challenge_id": hub.cid, "review": False})
        assert r.status_code == 201, r.text
    ctx, page, errors = new_page(browser, 1440, 900)
    ui_login(page, hub.url, *TEACHER)
    page.goto(hub.url + "/images?f=all")
    page.wait_for_selector(".tile")
    bar = page.get_by_role("toolbar", name="Selected images")
    page.get_by_role("button", name=re.compile(r"^Needs review")).click()
    expect(page.locator(".tile")).to_have_count(96)
    page.keyboard.press("Control+a")
    expect(bar).to_contain_text("110 selected")                          # only the filtered list, all of it
    page.keyboard.press("Escape")
    expect(bar).to_have_count(0)
    page.get_by_role("button", name=re.compile(r"^All")).first.click()
    page.fill("input[type=search]", "p12")                               # p120 .. p129
    expect(page.locator(".tile")).to_have_count(10)
    page.locator("main h1").click()                                      # leave the search box: Ctrl+A there selects its text
    page.keyboard.press("Control+a")
    expect(bar).to_contain_text("10 selected")
    assert errors == []
    ctx.close()
