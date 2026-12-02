"""UI against the REAL hub (hub.app) with seeded data: no mock layer, no Docker, no Gogs.

Covers: board, my evals + eval detail + gallery, control panel save + announce, chat post + poll update, prefs that
persist across reloads, sign-up -> pending -> Gogs link, commit flow, repo check, kit, TV link, notifications.
Run: .venv/bin/python -m pytest -q tests/ui/test_real_backend.py   (needs `npm run build` in web/ first)
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import seed_demo  # noqa: E402
from conftest_real import new_page, no_hscroll, ui_login, wait_js  # noqa: E402

PW = seed_demo.PASSWORD
SLUG = "fruit-2026"


@pytest.fixture(scope="module")
def demo():
    if not (seed_demo.ROOT / "static/index.html").exists():
        pytest.skip("run `npm run build` in web/ first")
    with seed_demo.start_demo() as d:
        yield d


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def student(browser, demo, name="minsu", width=1280, height=800):
    ctx, page, errors = new_page(browser, width, height)
    ui_login(page, demo.url, name, PW)
    return ctx, page, errors


def test_board_shows_real_rows(browser, demo):
    ctx, page, errors = student(browser, demo)
    page.goto(f"{demo.url}/c/{SLUG}/board")
    page.wait_for_selector(".row .c")
    names = page.eval_on_selector_all(".row .repo", "els => els.map(e => e.textContent.trim())")
    assert "Aiko" in names and any("minsu" in n for n in names)
    assert page.locator(".row.me").count() == 1                         # my own row is marked
    assert page.locator(".divider").count() == 1                        # entrants below the minimum evals are separated
    assert page.locator(".row .c.top").count() > 0                      # gold "top in eval" cards
    assert no_hscroll(page)[0] <= no_hscroll(page)[1]
    assert errors == []
    ctx.close()


def test_my_evals_eval_detail_and_gallery(browser, demo):
    ctx, page, errors = student(browser, demo)
    page.goto(f"{demo.url}/c/{SLUG}/evals")
    page.wait_for_selector(".tr")
    assert page.locator(".tr").count() >= 10
    page.click(".tr >> nth=0")
    page.wait_for_selector(".tile img")
    wait_js(page, "[...document.images].filter(i => i.closest('.tile')).every(i => i.complete && i.naturalWidth > 0)")
    assert page.locator(".tile").count() == 8
    assert page.locator(".kpi").count() >= 4
    page.click(".tile >> nth=0")
    page.wait_for_selector(".lb img")
    assert page.eval_on_selector(".lb img", "i => i.naturalWidth") == 640
    page.keyboard.press("Escape")
    assert errors == []
    ctx.close()


def test_control_panel_save_diff_announce_and_conflict(browser, demo):
    ctx, page, errors = new_page(browser)
    ui_login(page, demo.url, *seed_demo.TEACHER)
    page.goto(f"{demo.url}/c/{SLUG}/control")
    page.wait_for_selector(".f")
    page.fill("#f-interval_min", "20")
    page.wait_for_selector(".savebar")
    # the sticky bar never hides the last row: the page keeps room under it
    pad = page.evaluate("parseFloat(getComputedStyle(document.querySelector('.ctrl')).paddingBottom)")
    assert pad >= 100
    page.click(".savebar button.primary")
    page.wait_for_selector(".diff li")
    assert "20" in page.inner_text(".diff")
    page.click("text=Apply")
    page.wait_for_selector("textarea")
    assert "interval" in page.input_value("[role=dialog] textarea").lower()      # the composer, not the About fields
    page.click("text=Post to announcements")
    page.wait_for_selector(".toast")
    t = demo.teacher
    assert t.get(f"/api/challenges/{SLUG}").json()["challenge"]["settings"]["interval_min"] == 20
    ann = next(c for c in t.get("/api/channels").json()["channels"] if c["kind"] == "announcements")
    msgs = t.get(f"/api/channels/{ann['id']}/messages").json()["messages"]
    assert any("interval" in m["body"].lower() for m in msgs)
    # a second teacher tab saved first: our save must ask for a reload (409 changed_reload)
    page.reload()
    page.wait_for_selector(".f")
    page.fill("#f-n_images", "10")
    rv = t.get(f"/api/challenges/{SLUG}").json()["challenge"]["row_version"]
    assert t.patch(f"/api/challenges/{SLUG}", json={"row_version": rv, "settings": {"n_images": 12}}).status_code == 200
    page.click(".savebar button.primary")
    page.click("text=Apply")
    page.wait_for_selector("text=Someone else saved first")
    assert errors == []
    ctx.close()


def test_chat_post_and_poll_update(browser, demo):
    ctx_a, a, err_a = student(browser, demo, "minsu")
    ctx_b, b, err_b = student(browser, demo, "aiko")
    for p in (a, b):
        p.goto(f"{demo.url}/chat")
        p.wait_for_selector(".chat .composer textarea")
    text = f"hello from the test {int(time.time())}"
    a.fill(".chat textarea", text)
    a.keyboard.press("Enter")
    a.wait_for_selector(f".chat >> text={text}")
    b.wait_for_selector(f".chat >> text={text}", timeout=15000)          # arrives through the shared poll
    assert err_a == [] and err_b == []
    ctx_a.close(); ctx_b.close()


def test_prefs_persist_across_reload_and_devices(browser, demo):
    ctx, page, errors = student(browser, demo, "priya")
    page.goto(f"{demo.url}/settings/appearance")
    page.wait_for_selector(".pv")
    page.click(".tc[aria-label='Ocean']")
    page.click("button[aria-label='L'], .seg:has-text('Aa') button >> nth=2")
    wait_js(page, "document.documentElement.getAttribute('data-theme') === 'ocean'")
    page.wait_for_timeout(600)
    page.reload()
    page.wait_for_selector(".pv")
    assert page.evaluate("document.documentElement.getAttribute('data-theme')") == "ocean"
    # another computer: no browser cache at all, the account's saved choice still applies
    page.evaluate("localStorage.clear()")
    page.reload()
    page.wait_for_selector(".pv")
    assert page.evaluate("document.documentElement.getAttribute('data-theme')") == "ocean"
    assert page.evaluate("document.documentElement.getAttribute('data-size')") == "l"
    saved = demo.login("priya").get("/api/state").json()["user"]["prefs"]
    assert saved["theme"] == "ocean" and saved["text_size"] == "l"
    assert errors == []
    ctx.close()


def test_chat_is_a_full_page_with_a_tab_and_no_side_panel(browser, demo):
    ctx, page, errors = student(browser, demo, "omar")
    page.goto(f"{demo.url}/c/{SLUG}/board")
    page.wait_for_selector(".row .c")
    assert page.locator(".chat, .aside").count() == 0                    # no chat panel next to other pages, at any width
    assert page.locator("header.hdr [aria-label='Chat'][aria-pressed]").count() == 0     # the old toggle button is gone
    page.click("nav.tabs a.tab:has-text('Chat')")                        # the Chat tab opens the page
    page.wait_for_selector(".chat .composer textarea")
    assert page.url.endswith("/chat") and page.locator(".side.l .chan").count() >= 2
    assert errors == []
    ctx.close()


def test_signup_pending_gogs_link_and_approval(browser, demo):
    ctx, page, errors = new_page(browser)
    page.goto(demo.url + "/signup")
    page.wait_for_selector("#sg-name")
    page.fill("#sg-name", "Nora Quinn")
    page.fill("#sg-nick", "Nora")
    page.select_option("#sg-class", index=1)
    page.fill("#sg-gogs", "http://gogs.lan:3000/nora")
    page.fill("#sg-user", "nora")
    page.fill("#sg-pw", "Quite-Long-Pass-77")
    page.fill("#sg-pw2", "Quite-Long-Pass-77")
    page.click("button.primary")
    page.wait_for_selector("text=Waiting for your teacher")
    # Gogs link while waiting: step 1 -> code, step 3 without the file -> hints, then with the file -> verified
    page.fill("#gl-url", "http://gogs.lan:3000/nora")
    page.click("text=Get my code")
    page.wait_for_selector("code.big")
    code = page.inner_text("code.big").strip()
    assert code.startswith("CHUB")
    page.click("button:has-text('Verify now')")
    page.wait_for_selector(".banner[role=alert]")
    demo.gogs.files[("nora", "tv-verify", ".verify")] = (code + "\n").encode()
    demo.fake_clock.advance(11)                                          # the hub allows one check per 10 s (its clock is the fake one)
    page.click("button:has-text('Verify now')")
    page.wait_for_selector("text=Gogs account verified")
    # the teacher approves; one reload and the student is in
    uid = demo.teacher.get("/api/users?status=pending").json()["users"]
    nid = next(u["id"] for u in uid if u["username"] == "nora")
    assert demo.teacher.post(f"/api/users/{nid}/approve", json={}).status_code == 200
    page.reload()
    page.wait_for_selector("header.hdr")
    assert errors == []
    ctx.close()


def test_rejected_signup_can_edit_and_apply_again(browser, demo):
    ctx, page, errors = new_page(browser)
    page.goto(demo.url + "/signup")
    page.fill("#sg-name", "Rex Ford"); page.fill("#sg-nick", "Rex"); page.fill("#sg-gogs", "http://gogs.lan:3000/rex")
    page.fill("#sg-user", "rex"); page.fill("#sg-pw", "Quite-Long-Pass-78"); page.fill("#sg-pw2", "Quite-Long-Pass-78")
    page.click("button.primary")
    page.wait_for_selector("text=Waiting for your teacher")
    rid = next(u["id"] for u in demo.teacher.get("/api/users?status=pending").json()["users"] if u["username"] == "rex")
    demo.teacher.post(f"/api/users/{rid}/reject", json={"reason": "Please use your real name"})
    page.reload()
    page.wait_for_selector("text=Please use your real name")
    page.click("text=Fix the details and apply again")
    page.fill("#sg-name", "Rex Fordham")
    page.click("button.primary")
    page.wait_for_selector("text=Waiting for your teacher")
    assert errors == []
    ctx.close()


def test_commit_flow_active_and_rejected(browser, demo):
    ctx, page, errors = student(browser, demo, "elena")
    page.goto(f"{demo.url}/c/{SLUG}/model")
    page.wait_for_selector(".br")
    assert page.locator(".br").count() == 3
    # a commit the hub accepts
    page.click(".br:has-text('tiny-model') button.primary")
    page.wait_for_selector(".modal")
    assert "cccccccccccccccccccccccccccccccccccccccc" in page.inner_text(".modal")
    page.click(".modal button.primary")
    time.sleep(1.2)
    demo.drain()
    page.wait_for_selector("text=Your model is active", timeout=10000)
    page.click(".modal button.primary")
    page.wait_for_selector("text=Try yolo11n at 416px")
    # a commit the hub rejects, with a plain reason
    demo.fetch.fail["d" * 40] = "sha_unreachable"
    page.click(".br:has-text('broken') button.primary")
    page.wait_for_selector(".modal")
    page.click(".modal button.primary")
    time.sleep(1.2)
    demo.drain()
    page.wait_for_selector("text=This commit was not accepted", timeout=10000)
    # the red cross sits on the step that failed (fetching), not on "Request sent" (found while writing CHUB-USR)
    assert page.evaluate("[...document.querySelectorAll('.modal li')].findIndex(li => li.classList.contains('bad'))") == 1
    assert "reachable" in page.inner_text(".modal").lower() or "commit" in page.inner_text(".modal").lower()
    assert errors == []
    ctx.close()


def test_repo_check_result_page(browser, demo):
    ctx, page, errors = student(browser, demo, "sofia")
    page.goto(f"{demo.url}/c/{SLUG}/model")
    page.wait_for_selector(".br")
    page.click(".br:has-text('main') button:has-text('Check repo')")
    page.wait_for_selector("text=Repo check")
    demo.drain()
    page.wait_for_selector("text=Your repo passes", timeout=15000)
    page.wait_for_selector(".tile img")
    wait_js(page, "[...document.images].filter(i => i.closest('.tile')).every(i => i.complete && i.naturalWidth > 0)")
    assert page.locator(".tile").count() == 4                            # the 4 public sample images
    assert errors == []
    ctx.close()


def test_kit_challenge_and_challenge_list_pages(browser, demo):
    ctx, page, errors = student(browser, demo, "kenji")
    page.goto(f"{demo.url}/challenges")
    page.wait_for_selector("a.c")
    assert page.locator("a.c").count() == 2
    page.click("a.c:has-text('Fruit Detect 2026')")
    page.wait_for_selector(".spec h2")
    assert "apples, bananas and oranges" in page.inner_text(".spec")
    page.goto(f"{demo.url}/c/{SLUG}/kit")
    page.wait_for_selector("a[download]")
    href = page.get_attribute("a[download]", "href")
    r = demo.login("kenji").get(href)
    assert r.status_code == 200 and r.content[:2] == b"PK"                # a real zip
    assert errors == []
    ctx.close()


def test_notifications_bell_shows_real_items(browser, demo):
    ctx, page, errors = student(browser, demo, "lucas")
    page.wait_for_selector(".hdr .badge-dot")
    page.click("button[aria-label='Notifications']")
    page.wait_for_selector(".notif")
    txt = " ".join(page.eval_on_selector_all(".notif", "els => els.map(e => e.textContent)"))
    assert "score" in txt.lower() and "{" not in txt                  # a real eval result, no unfilled placeholder
    assert errors == []
    ctx.close()


def test_tv_link_works_without_login(browser, demo):
    url = demo.teacher.post(f"/api/challenges/{SLUG}/tv-link", json={}).json()["url"]
    ctx, page, errors = new_page(browser)
    page.goto(demo.url + url)
    page.wait_for_selector(".tv .row .c")
    assert page.locator(".tv .row").count() >= 3
    assert "/tv-fruit" not in page.inner_text(".tv").lower()            # no repo names on the classroom screen
    assert errors == []
    ctx.close()


def test_phone_pages_do_not_scroll_sideways(browser, demo):
    ctx, page, errors = student(browser, demo, "hana", width=390, height=844)
    for path in ("/", f"/c/{SLUG}/board", f"/c/{SLUG}/evals", f"/c/{SLUG}/evals/9", f"/c/{SLUG}/model", f"/c/{SLUG}", f"/c/{SLUG}/kit", "/challenges", "/settings/appearance", "/settings/gogs"):
        page.goto(demo.url + path)
        page.wait_for_timeout(900)
        w = no_hscroll(page)
        assert w[0] <= w[1], (path, w)
    assert errors == []
    ctx.close()


def test_sign_out_and_back_in(browser, demo):
    ctx, page, errors = student(browser, demo, "yuna")
    page.click(".hdr .avbtn")
    page.click("text=Sign out")
    page.wait_for_selector("#si-user")
    page.goto(f"{demo.url}/c/{SLUG}/board")                              # signed out: sent to the sign-in page
    page.wait_for_selector("#si-user")
    assert "/signin" in page.url
    ui_login(page, demo.url, "yuna", PW)
    assert errors == []
    ctx.close()


GSLUG = "signs-groups"


def test_group_page_member_view_org_link_and_leader_handover(browser, demo):
    # a plain member sees the group, the leader badge, and cannot link the organization
    ctx, page, errors = student(browser, demo, "minsu")
    page.goto(f"{demo.url}/c/{GSLUG}/group")
    page.wait_for_selector(".members")
    assert "Falcon" in page.inner_text(".grp")
    assert page.locator(".members .chip:has-text('leader')").count() == 1
    assert page.locator("button:has-text('Make leader')").count() == 0
    assert "Only the leader" in page.inner_text(".org")
    ctx.close()
    # the leader links the Gogs organization (Gogs is the fake one) and hands the leadership to Lucas
    ctx, page, errors = student(browser, demo, "aiko")
    page.goto(f"{demo.url}/c/{GSLUG}/group")
    page.wait_for_selector("#gl-url")
    page.fill("#gl-url", "http://gogs.lan:3000/team-falcon")
    page.click("text=Get my code")
    page.wait_for_selector("code.big")
    code = page.inner_text("code.big").strip()
    repo = demo.login("aiko").get(f"/api/challenges/{GSLUG}").json()["challenge"]["repo_name"]
    demo.gogs.files[("team-falcon", repo, ".verify")] = (code + "\n").encode()
    page.click("button:has-text('Verify now')")
    page.wait_for_selector("text=Gogs account verified: team-falcon")
    page.click(".members li:has-text('Lucas') button:has-text('Make leader')")
    page.wait_for_selector("text=Leader changed")
    page.wait_for_selector(".members li:has-text('Lucas') .chip:has-text('leader')")
    assert errors == []
    ctx.close()


def test_group_invitation_is_accepted_by_the_invited_student(browser, demo):
    ctx, page, errors = student(browser, demo, "mateo")
    page.goto(f"{demo.url}/c/{GSLUG}/group")
    page.wait_for_selector(".inv")
    assert "Pixel" in page.inner_text(".inv")
    page.click(".inv button.primary")
    page.wait_for_selector(".grp")
    assert "Pixel" in page.inner_text(".grp")
    assert errors == []
    ctx.close()


def test_student_proposes_a_group_and_unknown_invitee_is_explained(browser, demo):
    ctx, page, errors = student(browser, demo, "kenji")
    page.goto(f"{demo.url}/c/{GSLUG}/group")
    page.wait_for_selector(".prop")
    page.fill("#gp-name", "Heron")
    page.fill("#gp-inv", "Nobody")                                        # not a known classmate: a plain message
    page.click(".prop button.primary")
    page.wait_for_selector("text=I do not know Nobody")
    page.fill("#gp-inv", "")
    page.click(".prop button.primary")
    page.wait_for_selector(".grp")
    assert "Heron" in page.inner_text(".grp")
    assert errors == []
    ctx.close()


def test_mentor_note_shows_on_my_evals(browser, demo):
    ctx, page, errors = student(browser, demo, "minsu")
    page.goto(f"{demo.url}/c/{SLUG}/evals")
    page.wait_for_selector(".notes .note")
    assert "416px" in page.inner_text(".notes")
    assert errors == []
    ctx.close()


def test_temporary_password_forces_a_change_before_anything_else(browser, demo):
    uid = demo.entrants["Tariq2"]["uid"]
    temp = demo.teacher.post(f"/api/users/{uid}/reset-password", json={}).json()["temp_password"]
    ctx, page, errors = new_page(browser)
    ui_login_raw = lambda: (page.goto(demo.url + "/signin"), page.fill("#si-user", "tariq2"), page.fill("#si-pw", temp), page.click("button.primary"))  # noqa: E731
    ui_login_raw()
    page.wait_for_selector("#pw-old")                                    # forced to the change-password page
    assert "/settings/password" in page.url
    page.goto(f"{demo.url}/c/{SLUG}/board")                               # cannot get around it
    page.wait_for_selector("#pw-old")
    page.fill("#pw-old", temp)
    page.fill("#pw-new", "Brand-New-Pass-2026")
    page.fill("#pw-new2", "Brand-New-Pass-2026")
    page.click("button.primary")
    page.wait_for_selector("header.hdr")
    assert errors == []
    ctx.close()


def test_join_and_leave_a_challenge(browser, demo):
    rid = next(u["id"] for u in demo.teacher.get("/api/users?status=pending").json()["users"] if u["username"] == "rina")
    demo.teacher.post(f"/api/users/{rid}/approve", json={})
    db_ok = demo.login("rina")
    assert db_ok.get("/api/state").json()["user"]["status"] == "active"
    seed_demo.db.run("UPDATE users SET gogs_state='verified', gogs_uid=7777, gogs_user='rina' WHERE id=?", (rid,))
    ctx, page, errors = student(browser, demo, "rina")
    page.goto(f"{demo.url}/c/{SLUG}")
    page.wait_for_selector("text=You have not joined yet")
    page.click("button:has-text('Join')")
    page.wait_for_selector("text=You are in")
    assert page.locator("a:has-text('My model')").count() >= 1
    page.click("button:has-text('Leave challenge')")
    page.click(".modal button.danger")
    page.wait_for_selector("text=You have not joined yet")
    assert errors == []
    ctx.close()
