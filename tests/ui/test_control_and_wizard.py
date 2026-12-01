"""Simple + Advanced control panel and the 3-step "New challenge" wizard, in a real browser against the REAL backend.

Rules covered: L-36…L-41 (auto-split, through the wizard), L-03/L-05/L-12 (end checks), M-09 (weights), I-17 (classes lock).
Each test builds nothing itself: a module fixture builds a temp copy of web/ (teacher_build) and serves that, so the live
static/app is never touched.   Run: .venv/bin/python -m pytest -q -p no:cacheprovider tests/ui/test_control_and_wizard.py
"""
from __future__ import annotations

import socket
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import teacher_build  # noqa: E402
from conftest_real import no_hscroll, new_page, ui_login  # noqa: E402

PW = "Correct-Horse-9"
BOX = {"k": "apple", "x1": 0.1, "y1": 0.1, "x2": 0.5, "y2": 0.6}


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def static_dir(tmp_path_factory):
    return teacher_build.build(tmp_path_factory.mktemp("web"))


@pytest.fixture(scope="module")
def hub(static_dir, tmp_path_factory):
    import uvicorn

    from hub import app as hub_app, config, db, library, security
    from tests.api.test_gt import mk_image

    hub_app.STATIC_DIR = static_dir
    cfg = config.load(tmp_path_factory.mktemp("data"))
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(hub_app.create_app(cfg, start_background=False), host="127.0.0.1", port=port,
                                           log_level="warning", lifespan="on"))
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
    assert t.post("/api/setup", json={"code": code, "username": "teacher1", "password": PW, "name": "Ms Lee", "nickname": "MsLee"}).status_code == 200
    teacher = db.one("SELECT * FROM users WHERE username='teacher1'")
    # a library folder with 60 reviewed images (30 of them look-alikes in clusters of 3) and 4 not reviewed
    ids = [mk_image(1000 + k, boxes=({**BOX, "k": "apple" if k % 2 else "pear"},)) for k in range(60)]
    for k in range(0, 30, 3):
        db.run("UPDATE images SET cluster_id=? WHERE id IN (?,?)", (ids[k], ids[k + 1], ids[k + 2]))
    raw = [mk_image(2000 + k, boxes=None, status="inbox") for k in range(4)]
    fid = library.create_folder("Beverage photos", dict(teacher))["folder_id"]
    library.add_to_folder(fid, ids + raw, dict(teacher))
    h = type("Hub", (), {})()
    h.base, h.t, h.db, h.ids = base, t, db, ids
    # an existing draft with classes and a one-week end, and an open one for the lifecycle tests
    for slug in ("fruit", "live"):
        ch = t.post("/api/challenges", json={"slug": slug, "title": slug.capitalize() + " Detect"}).json()["challenge"]
        t.patch(f"/api/challenges/{slug}", json={"row_version": ch["row_version"], "classes": ["apple", "pear"],
                                                 "end_at": "2031-01-20T09:00:00Z", "settings": {"n_images": 4}})
    db.run("UPDATE challenges SET state='open', start_at='2030-01-01T00:00:00Z' WHERE slug='live'")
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


@pytest.fixture()
def page(browser, hub):
    ctx, pg, errors = new_page(browser, 1280, 900)
    ui_login(pg, hub.base, "teacher1", PW)
    pg.hub = hub
    yield pg
    assert not [e for e in errors if "ResizeObserver" not in e], errors
    ctx.close()


def phone(browser, hub, theme="midnight"):
    ctx, pg, errors = new_page(browser, 390, 844)
    ctx.add_init_script(f"try{{localStorage.setItem('chub.prefs', JSON.stringify({{theme:'{theme}'}}))}}catch(e){{}}")
    ui_login(pg, hub.base, "teacher1", PW)
    return ctx, pg, errors


# ------------------------------------------------------------------------------------------------ control panel
def test_control_simple_layout_draft(page, hub):
    page.goto(f"{hub.base}/c/fruit/control")
    page.wait_for_selector(".f")
    expect(page.locator("h1")).to_have_text("Fruit Detect")
    assert page.locator("section[aria-label='Everyday settings'] .f").count() >= 6
    assert page.locator("section[aria-label='Everyday settings'] input.switch").count() == 4
    assert page.locator(".adv .grp").count() == 9                       # individual mode: no Groups line
    assert page.locator("section[aria-label='Setup checklist'] li").count() >= 3
    assert page.locator("button:has-text('Open')").first.is_disabled()   # blockers (no images, no sandbox) disable Open
    assert page.locator(".savebar").count() == 0
    assert no_hscroll(page)[0] <= no_hscroll(page)[1]


def test_everyday_end_buttons_and_hints(page, hub):
    page.goto(f"{hub.base}/c/fruit/control")
    page.wait_for_selector("#f-end_at")
    before = page.input_value("#f-end_at")
    page.click("button:has-text('+ 1 week')")
    assert page.input_value("#f-end_at") != before
    page.wait_for_selector(".savebar")
    assert page.locator(".savebar .cnt b").inner_text() == "1"
    page.fill("#f-interval_min", "10")
    assert "evals before the end" in page.inner_text("section[aria-label='Everyday settings']")
    page.click(".savebar button:has-text('Undo')")
    expect(page.locator(".savebar")).to_have_count(0)                    # it flies out
    assert page.input_value("#f-end_at") == before


def test_advanced_one_line_open_at_a_time_and_live_summary(page, hub):
    page.goto(f"{hub.base}/c/fruit/control")
    page.wait_for_selector(".adv")
    assert page.locator(".adv .panel").count() == 0
    page.click("#g-scoring .row")
    page.wait_for_selector("#p-scoring #f-theta")
    page.click("#g-limits .row")
    assert page.locator(".adv .panel").count() == 1                      # the first one closed
    page.click("#g-limits .row")
    page.click("#g-scoring .row")
    page.fill("#f-theta", "45")
    assert "θ 45" in page.inner_text("#g-scoring .sum")                  # the summary follows the typing
    page.click("#g-hours .row")
    page.click("#f-eh_enabled")
    assert "08:00" in page.inner_text("#g-hours .sum")
    page.click(".savebar button:has-text('Undo')")
    assert "θ 40" in page.inner_text("#g-scoring .sum")


def test_invalid_value_blocks_save_with_a_plain_message(page, hub):
    page.goto(f"{hub.base}/c/fruit/control")
    page.wait_for_selector("#f-n_images")
    page.fill("#f-n_images", "0")
    page.wait_for_selector(".prob")
    assert page.locator(".savebar button.primary").is_disabled()
    page.fill("#f-n_images", "6")
    assert page.locator(".savebar button.primary").is_enabled()
    page.click("#g-scoring .row")
    page.fill("#f-w_map50", "0.7")                                        # M-09: the weights must add up to 1
    assert "add up to 1" in page.inner_text("#p-scoring")
    assert page.locator(".savebar button.primary").is_disabled()
    page.click(".savebar button:has-text('Undo')")


def test_save_everyday_and_announce_through_the_new_layout(page, hub):
    page.goto(f"{hub.base}/c/fruit/control")
    page.wait_for_selector("#f-commits_per_day")
    page.fill("#f-commits_per_day", "7")
    page.click("#f-join_open")                                           # a switch
    page.click("button:has-text('Real names')")                          # a segmented value
    page.click(".savebar button.primary")
    page.wait_for_selector(".diff li")
    assert page.locator(".diff li").count() == 3
    page.click("text=Apply")
    page.wait_for_selector("[role=dialog] textarea")
    assert "commits per day" in page.input_value("[role=dialog] textarea").lower()
    page.click("text=Post to announcements")
    page.wait_for_selector(".toast")
    s = hub.t.get("/api/challenges/fruit").json()["challenge"]["settings"]
    assert s["commits_per_day"] == 7 and s["join_open"] is False and s["names"] == "name"


def test_fix_link_opens_the_advanced_line(page, hub):
    hub.t.post("/api/challenges", json={"slug": "bare", "title": "Bare"})
    page.goto(f"{hub.base}/c/bare/control")
    page.wait_for_selector("section[aria-label='Setup checklist'] .fix")
    page.locator("section[aria-label='Setup checklist'] li", has_text="No classes").locator("button.fix").click()
    page.wait_for_selector("#p-spec #f-classes")


def test_lifecycle_buttons_follow_the_state(page, hub):
    page.goto(f"{hub.base}/c/live/control")
    page.wait_for_selector(".f")
    for label in ("Run eval now", "Skip next", "Pause", "Stop now…"):
        assert page.locator(f"section[aria-label='State'] button:has-text('{label}')").count() == 1, label
    page.click("section[aria-label='State'] button:has-text('Pause')")
    page.wait_for_selector("section[aria-label='State'] button:has-text('Resume')")
    assert "Paused" in page.inner_text("section[aria-label='State']")
    page.click("section[aria-label='State'] button:has-text('Resume')")
    page.wait_for_selector("section[aria-label='State'] button:has-text('Pause')")
    # Stop needs the typed short name and a reason
    page.click("section[aria-label='State'] button:has-text('Stop now…')")
    assert page.locator("[role=dialog] button.danger").is_disabled()
    page.keyboard.press("Escape")
    # the checklist of an open challenge is the ticked state; repair tools list the tools
    assert page.locator("section[aria-label='Setup checklist'] li.ok").count() >= 2
    page.click("#g-repair .row")
    assert page.locator("#p-repair .rr").count() >= 3
    assert hub.t.get("/api/challenges/live").json()["challenge"]["state"] == "open"


def test_show_on_tv_dialog_makes_and_revokes_a_link(page, hub):
    page.goto(f"{hub.base}/c/live/control")
    page.click("button:has-text('Show on TV')")
    page.wait_for_selector("[role=dialog]")
    page.click("[role=dialog] button:has-text('Create TV link')")
    page.wait_for_selector("[role=dialog] code")
    assert "/tv/live" in page.inner_text("[role=dialog] code")
    page.click("[role=dialog] button:has-text('Revoke')")
    page.wait_for_selector(".toast")


@pytest.mark.parametrize("theme", ["midnight", "paper"])
def test_control_phone_no_sideways_scroll_and_savebar_fits(browser, hub, theme):
    ctx, page, errors = phone(browser, hub, theme)
    page.goto(f"{hub.base}/c/live/control")
    page.wait_for_selector(".f")
    page.click("#g-scoring .row")
    page.fill("#f-theta", "41")
    page.wait_for_selector(".savebar")
    sw, cw = no_hscroll(page)
    assert sw <= cw, (sw, cw)
    box = page.locator(".savebar").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 390
    save = page.locator(".savebar button.primary").bounding_box()
    assert save["x"] + save["width"] <= 390
    assert not errors
    ctx.close()


# ------------------------------------------------------------------------------------------------ wizard
def type_class(page, text):
    page.fill("#nc-class", text)
    page.keyboard.press("Enter")


def test_wizard_validation_per_step(page, hub):
    page.goto(f"{hub.base}/challenges/new")
    page.wait_for_selector("#nc-title")
    assert page.locator("button:has-text('Next')").is_disabled()          # no name yet
    page.fill("#nc-title", "Fruit Detect")                                # slug "fruit-detect" is free
    page.fill("#nc-title", "Live")                                        # slug "live" is taken
    assert "already used" in page.inner_text(".ff")
    assert page.locator("button:has-text('Next')").is_disabled()
    page.fill("#nc-title", "Wizard Zero")
    page.click("button:has-text('Next')")
    assert page.locator("button:has-text('Next')").is_disabled()          # step 2 needs a class
    type_class(page, "cup")
    type_class(page, "CUP")                                               # same class, other case
    assert "already in the list" in page.inner_text(".box + .prob")
    type_class(page, "has/slash")
    assert "letters, digits" in page.inner_text(".box + .prob")
    type_class(page, "traffic light")                                     # a space becomes _ in the key, the name stays
    assert page.locator(".chipx").count() == 2
    page.click("button:has-text('Next')")
    page.click("button:has-text('Pick a date')")
    page.fill("input[type=date]", "2020-01-01")
    page.wait_for_selector("text=Pick a day in the future")
    assert page.locator("button:has-text('Create challenge')").is_disabled()
    page.click("button:has-text('Back')")
    assert page.locator(".chipx").count() == 2                            # going back keeps the entries


def test_wizard_classes_chip_input_remove_reorder_and_drag(page, hub):
    page.goto(f"{hub.base}/challenges/new")
    page.fill("#nc-title", "Chips Test")
    page.click("button:has-text('Next')")
    for c in ("a", "b", "c"):
        type_class(page, c)
    ids = lambda: page.eval_on_selector_all(".chipx", "els => els.map(e => e.innerText.replace(/\\s+/g, ' ').trim())")
    assert ids() == ["0 a", "1 b", "2 c"]
    page.click("button[aria-label='Move a later']")
    assert ids() == ["0 b", "1 a", "2 c"]                                 # the number is the class id
    page.click("button[aria-label='Remove b']")
    assert ids() == ["0 a", "1 c"]
    page.locator(".chipx >> nth=1").drag_to(page.locator(".chipx >> nth=0"))
    assert ids() == ["0 c", "1 a"]
    page.fill("#nc-class", "pending")                                     # text left in the box is kept when Next is pressed
    page.click("button:has-text('Next')")
    page.click("button:has-text('Back')")
    assert page.locator(".chipx").count() == 3


def test_wizard_creates_a_draft_with_split_and_done_screen(page, hub):
    page.goto(f"{hub.base}/challenges/new")
    page.fill("#nc-title", "Beverage Detect 2027")
    assert "/c/beverage-detect-2027" in page.inner_text(".addr")
    page.click("button:has-text('Teams')")
    page.click("button:has-text('Next')")
    for c in ("cup", "can", "bottle"):
        type_class(page, c)
    page.fill("#nc-spec", "Find every cup.")
    page.click("button:has-text('Next')")
    page.click("button:has-text('1 month')")
    page.wait_for_selector("#nc-folder")
    page.select_option("#nc-folder", label="Beverage photos (64)")
    page.wait_for_selector("#est-live")
    assert [page.inner_text(f"#est-{k}") for k in ("sample", "live", "final")] == ["10", "30", "20"]
    assert "60 labeled and reviewed" in page.inner_text(".folder")
    page.click("button:has-text('Create challenge')")
    page.wait_for_selector("text=is ready as a draft")
    txt = page.inner_text(".done")
    assert "3 classes" in txt and "1 month" in txt and "Sample 10 / Live 30 / Final 20" in txt
    ch = hub.t.get("/api/challenges/beverage-detect-2027").json()["challenge"]
    assert ch["state"] == "draft" and ch["mode"] == "group" and ch["spec_md"] == "Find every cup."
    assert [c["key"] for c in ch["classes"]] == ["cup", "can", "bottle"]
    assert 27 <= (time.mktime(time.strptime(ch["end_at"][:10], "%Y-%m-%d")) - time.time()) / 86400 <= 32
    cid = ch["id"]
    rows = hub.db.all("SELECT split, count(*) n FROM challenge_images WHERE challenge_id=? AND removed_at IS NULL GROUP BY split", (cid,))
    assert {r["split"]: r["n"] for r in rows} == {"sample": 10, "live": 30, "final": 20}
    sp = {r["image_id"]: r["split"] for r in hub.db.all("SELECT image_id, split FROM challenge_images WHERE challenge_id=?", (cid,))}
    for k in range(0, 30, 3):                                             # look-alike photos stay together (L-37)
        assert len({sp[hub.ids[k]], sp[hub.ids[k + 1]], sp[hub.ids[k + 2]]}) == 1
    page.click("text=Look at the control panel first")
    page.wait_for_selector("section[aria-label='Setup checklist']")
    assert "Draft" in page.inner_text(".page-head")


def test_wizard_open_it_now_reports_what_blocks_it(page, hub):
    page.goto(f"{hub.base}/challenges/new")
    page.fill("#nc-title", "No Images Yet")
    page.click("button:has-text('Next')")
    type_class(page, "cup")
    page.click("button:has-text('Next')")
    page.click("button:has-text('Create challenge')")                     # no folder chosen: still a valid draft
    page.wait_for_selector("text=is ready as a draft")
    assert "no images yet" in page.inner_text(".done")
    page.click("button:has-text('Open it now')")                          # no pools / no sandbox: refused with a reason
    page.wait_for_selector(".done .err")
    assert "cannot open yet" in page.inner_text(".done .err")
    assert hub.t.get("/api/challenges/no-images-yet").json()["challenge"]["state"] == "draft"


def test_wizard_copy_prefills_classes_and_keeps_existing_data(page, hub):
    page.goto(f"{hub.base}/challenges/new?from=fruit")
    page.wait_for_selector("#nc-title")
    assert page.input_value("#nc-title") == "Fruit Detect (copy)"
    page.click("button:has-text('Next')")
    page.wait_for_selector(".chipx")
    assert page.locator(".chipx").count() == 2                            # classes of the source


def test_wizard_failure_after_create_can_be_resumed(page, hub):
    """If the second call fails the draft exists; pressing Create again continues instead of making a duplicate (slug_taken)."""
    calls = {"n": 0}

    def flaky(route):
        calls["n"] += 1
        if calls["n"] == 1:
            return route.fulfill(status=500, json={"error": "server"})
        route.continue_()
    page.goto(f"{hub.base}/challenges/new")
    page.fill("#nc-title", "Retry Me")
    page.click("button:has-text('Next')")
    type_class(page, "cup")
    page.click("button:has-text('Next')")
    page.route("**/api/challenges/retry-me", flaky)
    page.click("button:has-text('Create challenge')")
    page.wait_for_selector("text=a later step failed")
    assert "control panel" in page.inner_text(".err")
    page.click("button:has-text('Create challenge')")
    page.wait_for_selector("text=is ready as a draft")
    assert hub.t.get("/api/challenges/retry-me").json()["challenge"]["classes"][0]["key"] == "cup"


@pytest.mark.parametrize("theme", ["midnight", "paper"])
def test_wizard_phone_all_steps_fit(browser, hub, theme):
    ctx, page, errors = phone(browser, hub, theme)
    page.goto(f"{hub.base}/challenges/new")
    page.fill("#nc-title", "Phone Wizard " + theme)
    assert no_hscroll(page)[0] <= no_hscroll(page)[1]
    page.click("button:has-text('Next')")
    for c in ("a-very-long-class-name-for-testing", "second", "third class here"):
        type_class(page, c)
    assert no_hscroll(page)[0] <= no_hscroll(page)[1]
    page.click("button:has-text('Next')")
    page.wait_for_selector("#nc-folder")
    page.select_option("#nc-folder", label="Beverage photos (64)")
    page.wait_for_selector("#est-live")
    sw, cw = no_hscroll(page)
    assert sw <= cw, (sw, cw)
    assert not errors
    ctx.close()
