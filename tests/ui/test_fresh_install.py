"""P-30: a fresh install with no challenge yet, the first thing a teacher sees at school.

Found while making the bot-token guide: with no challenge every Admin link was /c//admin ("Page not found"), so the
teacher could not connect Gogs, calibrate or add classes on day one; Board/Control pointed at /c//board and Home showed
loading shapes forever. The whole-site crawl never saw this state (the demo always has challenges).

Run: .venv/bin/python -m pytest -q -p no:cacheprovider tests/ui/test_fresh_install.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import seed_demo  # noqa: E402
import teacher_build  # noqa: E402
from conftest_real import new_page, no_hscroll, ui_login  # noqa: E402

PW = seed_demo.PASSWORD
TEACHER = ("mrnew", "Teach-fresh-2026")


@pytest.fixture(scope="module")
def static_dir(tmp_path_factory):
    return teacher_build.build(tmp_path_factory.mktemp("web"))


@pytest.fixture(scope="module")
def hub(static_dir):
    from hub import app as hub_app
    hub_app.STATIC_DIR = static_dir
    with seed_demo.start_demo(seed=False) as d:                          # no teacher, no challenge, nothing seeded
        r = httpx.post(d.url + "/api/setup", headers={"X-CHUB": "1"},
                       json={"code": d.setup_code, "username": TEACHER[0], "password": TEACHER[1], "name": "Mr New", "nickname": "MrNew"})
        assert r.status_code == 200, r.text
        yield d


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def teacher_page(browser, hub, width=1280):
    ctx, page, errors = new_page(browser, width, 800)
    ctx.add_init_script("try { localStorage.removeItem('chub.slug') } catch (e) {}")   # new_page pre-selects the demo slug
    ui_login(page, hub.url, *TEACHER)
    return ctx, page, errors


def hrefs(page) -> list[str]:
    return page.eval_on_selector_all("a[href]", "els => els.map(e => e.getAttribute('href'))")


def test_P30_teacher_home_first_steps_and_no_broken_links(browser, hub):
    ctx, p, errors = teacher_page(browser, hub)
    p.wait_for_selector(".first ol li")
    assert p.locator(".first ol li").count() == 5
    assert [h for h in hrefs(p) if "/c//" in h] == []                    # no link into a challenge that does not exist
    assert p.locator(".kpis, .lead").count() == 0                        # no next-eval / leaders boxes waiting forever
    p.wait_for_timeout(600)
    assert p.locator("main .sk, main .skeleton").count() == 0
    tabs = dict(zip(p.eval_on_selector_all("nav.tabs a.tab", "els => els.map(e => e.textContent.trim().replace(/[0-9+]+$/, ''))"),
                    p.eval_on_selector_all("nav.tabs a.tab", "els => els.map(e => e.getAttribute('href'))")))
    assert tabs["Board"] == "/challenges" and tabs["Control"] == "/challenges/new"
    assert p.locator("header.hdr .tvbtn").count() == 0                   # TV needs a challenge
    p.click(".first a[href='/admin/gogs']")
    p.wait_for_selector("text=Gogs connection")
    assert p.url.endswith("/admin/gogs")
    assert errors == []
    ctx.close()


def test_P30_P32_admin_pages_without_a_challenge(browser, hub):
    ctx, p, errors = teacher_page(browser, hub)
    for path, text in (("/admin", "People"), ("/admin/classes", "Classes"), ("/admin/gogs", "Gogs connection"),
                       ("/admin/site", "Site settings"), ("/admin/health", "Health"), ("/admin/audit", "Audit")):
        p.goto(hub.url + path)
        p.wait_for_selector(f"main :text('{text}')")
        assert p.locator("text=Page not found").count() == 0, path
        tabs = p.eval_on_selector_all("main nav.tabs a.tab", "els => els.map(e => e.getAttribute('href'))")
        assert "/admin/entrants" not in " ".join(tabs) and not any("/c//" in t for t in tabs), (path, tabs)
    # nobody is waiting: People opens on Active, not on an empty Waiting list (rehearsal finding)
    p.goto(hub.url + "/admin")
    expect_tab = p.get_by_role("tab", name=re.compile("^Active"))
    expect_tab.wait_for()
    p.wait_for_function("() => document.querySelector('[role=tab][aria-selected=true]')?.textContent.trim().startsWith('Active')")
    # the account menu's Admin link
    p.goto(hub.url + "/")
    p.wait_for_selector(".first ol li")
    p.click("header.hdr button.trig[aria-label='Account']")
    p.click("a.mi:has-text('Admin')")
    p.wait_for_url("**/admin")
    p.wait_for_selector("main :text('People')")
    assert errors == []
    ctx.close()


def test_P30_ticks_follow_the_real_state(browser, hub):
    t = httpx.Client(base_url=hub.url, headers={"X-CHUB": "1"})
    assert t.post("/api/login", json={"username": TEACHER[0], "password": TEACHER[1]}).status_code == 200
    assert t.put("/api/admin/gogs", json={"password": TEACHER[1], "base_url": "http://gogs.lan:3000", "bot_user": "challenge-bot",
                                           "token": "f" * 40}).json().get("whoami")
    assert t.post("/api/classes", json={"cohort": 2026, "name": "1-A"}).status_code in (200, 201)
    ctx, p, errors = teacher_page(browser, hub)
    p.wait_for_selector(".first li.ok")
    done = p.eval_on_selector_all(".first li", "els => els.map(e => e.classList.contains('ok'))")
    assert done == [True, False, True, False, False], done               # Gogs and classes done; sandbox, images, challenge not
    assert errors == []
    ctx.close()


def test_P30_phone_and_needs_you_admin_link(browser, hub):
    ctx, p, errors = teacher_page(browser, hub, width=390)
    p.wait_for_selector(".first ol li")
    sw, cw = no_hscroll(p)
    assert sw <= cw, (sw, cw)                                            # no sideways scroll at 390 px
    btn = p.locator(".need button:has-text('Open admin')")
    if btn.count():                                                     # the sandbox alert (no engine calibrated yet)
        btn.first.click()
        p.wait_for_url("**/admin/**")
        assert "/c//" not in p.url and p.locator("text=Page not found").count() == 0
    assert [h for h in hrefs(p) if "/c//" in h] == []
    assert errors == []
    ctx.close()


def test_P30_validator_sees_no_challenge_yet(browser, hub):
    r = httpx.post(hub.url + "/api/signup", headers={"X-CHUB": "1"}, json={"username": "vera", "password": PW, "name": "Vera Lim", "nickname": "Vera",
                                                                         "role": "validator", "gogs_url": "http://gogs.lan:3000/vera"})
    assert r.status_code in (200, 201), r.text
    t = httpx.Client(base_url=hub.url, headers={"X-CHUB": "1"})
    t.post("/api/login", json={"username": TEACHER[0], "password": TEACHER[1]})
    assert t.post(f"/api/users/{r.json()['user']['id']}/approve", json={}).status_code == 200
    ctx, p, errors = new_page(browser)
    ctx.add_init_script("try { localStorage.removeItem('chub.slug') } catch (e) {}")
    ui_login(p, hub.url, "vera", PW)
    p.wait_for_selector(".nonech:has-text('No challenge yet')")
    assert [h for h in hrefs(p) if "/c//" in h] == []
    p.click(".nonech a.btn")
    p.wait_for_url("**/challenges")
    assert errors == []
    ctx.close()


def test_P30_admin_audit_on_a_fresh_hub_asks_for_no_challenge(browser, hub):
    """Found by the whole-site crawl: /admin/audit asked /api/challenges/ (404) because it has no challenge in its address."""
    ctx, p, errors = teacher_page(browser, hub)
    failed = []
    p.on("response", lambda r: failed.append(f"{r.status} {r.url}") if r.status >= 400 else None)
    p.goto(hub.url + "/admin/audit")
    p.wait_for_selector("text=Log intact")
    p.wait_for_selector("table tbody tr")
    p.wait_for_timeout(500)
    assert failed == []
    assert p.locator("input[type=checkbox]").count() == 0                # "This challenge only" needs a challenge
    assert errors == []
    ctx.close()
