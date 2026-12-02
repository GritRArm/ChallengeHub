"""Small fixes found in the offline school rehearsal (tests/rehearsal): the screens, on the real backend.

L-42  Images › Send to › "Split automatically" (draft challenge only) for photos added after the wizard.
D-60  a refused send offers "Send the N others".
F-22  Control › More tools › Grades (CSV) downloads the grade file (individual mode had no button).
O-48  Control names both time zones when this computer's differs from the hub PC's.
T-15  Control shows what this hub PC measured and suggests a speed limit ("Use N ms").
Run: .venv/bin/python -m pytest -q -p no:cacheprovider tests/ui/test_rehearsal_fixes_ui.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import seed_demo  # noqa: E402
import teacher_build  # noqa: E402
from conftest_real import ui_login  # noqa: E402
from test_library import BOX, pic  # noqa: E402

SLUG, DRAFT = "fruit-2026", "pets-2027"


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    import hub.app as hub_app
    static = teacher_build.build(tmp_path_factory.mktemp("rfix"))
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
def state(browser, site):
    ctx = browser.new_context()
    page = ctx.new_page()
    ui_login(page, site.url, *seed_demo.TEACHER)
    s = ctx.storage_state()
    ctx.close()
    return s


@pytest.fixture(scope="module")
def world(site):
    """A draft challenge with the same classes, 12 reviewed photos for it and 4 unlabeled ones, all in Unsorted."""
    t = site.teacher
    ch = t.post("/api/challenges", json={"slug": DRAFT, "title": "Pets 2027"}).json()["challenge"]
    classes = [c["key"] for c in t.get(f"/api/challenges/{SLUG}").json()["challenge"]["classes"]]
    r = t.patch(f"/api/challenges/{DRAFT}", json={"row_version": ch["row_version"], "classes": classes})
    assert r.status_code == 200, r.text
    cid = r.json()["challenge"]["id"]
    ids = []
    for i in range(16):
        r = t.post(f"/api/gt/images?name=pet{i:02d}.png", content=pic(500 + i), headers={"Content-Type": "image/png"})
        assert r.status_code in (200, 201), r.text
        ids.append(r.json()["image_id"])
    for iid in ids[:12]:
        r = t.post(f"/api/gt/images/{iid}/labels", json={"boxes": [BOX], "base_version": None, "challenge_id": cid, "review": True})
        assert r.status_code == 201, r.text
    return {"reviewed": ids[:12], "raw": ids[12:], "cid": cid}


def pools(t, slug):
    f = t.get("/api/library/folders").json()["folders"]
    return {x["id"].split(":")[-1]: x["count"] for x in f if x["id"].startswith(f"p:{slug}:")}


def lib(browser, site, state, chip=None):
    ctx = browser.new_context(storage_state=state, viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(site.url + "/images?f=unsorted")
    page.wait_for_selector(".tile", timeout=15000)
    if chip:
        page.get_by_role("button", name=re.compile("^" + chip)).click()
        page.wait_for_timeout(400)
    return ctx, page, errors


def test_D60_send_the_others_after_a_refusal(browser, site, state, world):
    t = site.teacher
    ctx, page, errors = lib(browser, site, state)
    # 2 unlabeled + 4 reviewed: the server refuses the 2, nothing is sent, the dialog offers the other 4
    names = [f"pet{i:02d}" for i in (12, 13, 0, 1, 2, 3)]
    for n in names:
        page.locator(".tile", has_text=n).locator(".chk").click()
    bar = page.get_by_role("toolbar", name="Selected images")
    expect(bar).to_contain_text("6 selected")
    bar.get_by_label("Challenge").select_option(DRAFT)
    bar.get_by_label("Pool").select_option("live")
    bar.get_by_role("button", name="Send", exact=True).click()
    dlg = page.get_by_role("dialog", name=re.compile("cannot go"))
    expect(dlg).to_contain_text("Nothing was sent")
    # the dialog sits on <body>, fully inside the window (it was trapped and clipped in the glass action bar)
    assert page.evaluate("document.querySelector('[role=dialog]').closest('.scrim').parentElement === document.body")
    box = dlg.bounding_box()
    assert box and box["y"] >= 0 and box["y"] + box["height"] <= 900 and box["x"] > 200, box
    assert pools(t, DRAFT).get("live", 0) == 0
    dlg.get_by_role("button", name="Send the 4 others").click()
    expect(page.locator(".toast", has_text="sent to").first).to_be_visible()
    assert pools(t, DRAFT).get("live", 0) == 4
    assert errors == []
    ctx.close()


def test_L42_split_automatically_for_a_draft_only(browser, site, state, world):
    t = site.teacher
    ctx, page, errors = lib(browser, site, state, chip="Reviewed")
    page.locator("#main h1").first.click()
    page.keyboard.press("Control+a")
    bar = page.get_by_role("toolbar", name="Selected images")
    pool = bar.get_by_label("Pool")
    bar.get_by_label("Challenge").select_option(SLUG)                      # open: hand-picked pools only (L-36)
    assert pool.locator("option[value=auto]").count() == 0
    bar.get_by_label("Challenge").select_option(DRAFT)
    pool.select_option("auto")
    bar.get_by_role("button", name="Send", exact=True).click()
    expect(page.locator(".toast", has_text="split into").first).to_be_visible()
    p = pools(t, DRAFT)
    assert p.get("sample", 0) >= 1 and p.get("final", 0) >= 1 and p.get("live", 0) > 4, p
    assert errors == []
    ctx.close()


def test_F22_grades_csv_from_more_tools(browser, site, state):
    ctx = browser.new_context(storage_state=state, viewport={"width": 1440, "height": 900}, accept_downloads=True)
    page = ctx.new_page()
    page.goto(f"{site.url}/c/{SLUG}/control")
    tools = page.get_by_role("region", name="More tools")
    link = tools.get_by_role("link", name="Grades (CSV)")
    expect(link).to_have_attribute("href", f"/api/challenges/{SLUG}/export.csv")
    with page.expect_download() as dl:
        link.click()
    text = Path(dl.value.path()).read_text(encoding="utf-8-sig")
    assert text.splitlines()[0].startswith("final_rank,window_rank,entrant")
    ctx.close()


def control(browser, site, state, tz):
    ctx = browser.new_context(storage_state=state, viewport={"width": 1440, "height": 900}, timezone_id=tz)
    page = ctx.new_page()
    page.goto(f"{site.url}/c/{SLUG}/control")
    page.wait_for_selector("#f-latency_ms")
    return ctx, page


def test_O48_time_zone_note_only_when_the_zones_differ(browser, site, state):
    hub_tz = site.teacher.get("/api/state").json().get("timezone") or "UTC"
    ctx, page = control(browser, site, state, hub_tz)
    assert page.locator(".hint.tz").count() == 0
    ctx.close()
    other = "Asia/Tokyo" if hub_tz not in ("Asia/Tokyo", "Asia/Seoul") else "America/Lima"
    ctx, page = control(browser, site, state, other)
    note = page.locator(".hint.tz")
    expect(note).to_be_visible()
    expect(note).to_contain_text(hub_tz)
    expect(note).to_contain_text("eval hours")
    ctx.close()


def test_T15_speed_limit_hint_and_use_button(browser, site, state):
    from hub import clock, db
    cid = db.scalar("SELECT id FROM challenges WHERE slug=?", (SLUG,))
    top = db.scalar("SELECT max(number) FROM evals WHERE challenge_id=?", (cid,)) or 0
    for k in range(3):                                                    # three recent live evals measured on "this PC"
        eid = db.insert("INSERT INTO evals(challenge_id, number, kind, state, score_config_version, created_at) "
                        "VALUES(?,?,'live','done',1,?)", (cid, top + 1 + k, clock.iso()))
        for i, p95 in enumerate((240.0, 260.0, 300.0)):
            db.run("INSERT INTO eval_results(eval_id, entrant_id, state, created_at, p95_ms, latency_state) "
                   "VALUES(?,?,'ok',?,?,'fail')", (eid, 90000 + i, clock.iso(), p95))
    ctx, page = control(browser, site, state, "UTC")
    hint = page.locator(".hint.seen")
    expect(hint).to_contain_text("typical 260 ms")
    expect(hint).to_contain_text("Suggested limit: 550 ms")
    hint.get_by_role("button", name="Use 550 ms").click()
    expect(page.locator("#f-latency_ms")).to_have_value("550")
    ctx.close()


def test_O45_a_page_file_that_fails_to_load_is_retried_then_explained(browser, site, state):
    """Screenshot run finding: one failed lazy load showed "Page not found" for a page that exists."""
    for fails, expect_text in ((1, "Health"), (99, "This page could not be loaded")):
        ctx = browser.new_context(storage_state=state, viewport={"width": 1280, "height": 800})
        page = ctx.new_page()
        left = {"n": fails}

        def flaky(route):
            if left["n"] > 0:
                left["n"] -= 1
                return route.abort()
            return route.continue_()
        page.route(re.compile(r".*/assets/Health-[^/]*\.js$"), flaky)
        page.goto(f"{site.url}/admin/health")
        expect(page.locator("main").get_by_text(expect_text).first).to_be_visible(timeout=15000)
        assert page.get_by_text("Page not found").count() == 0
        if fails > 1:
            expect(page.get_by_role("button", name="Reload")).to_be_visible()
        ctx.close()
