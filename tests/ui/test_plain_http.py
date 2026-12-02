"""S-14 / H-15: the hub on plain HTTP under a LAN name, the way school PCs open it (http://<pc-name>:8090).

Browsers switch off some functions on plain HTTP pages that are not localhost ("not a secure context"):
crypto.randomUUID, navigator.clipboard and navigator.locks are missing there. Every other UI test runs on
127.0.0.1, which browsers treat as secure, so they could not see it: chat send failed in the demo with
"crypto.randomUUID is not a function". Here Chromium maps the name school-hub.lan to 127.0.0.1, so the page is a
real insecure origin, and the hub lists the name in allowed_hosts (S-12).

Run: .venv/bin/python -m pytest -q -p no:cacheprovider tests/ui/test_plain_http.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import seed_demo  # noqa: E402
import teacher_build  # noqa: E402
from conftest_real import new_page, ui_login  # noqa: E402

PW = seed_demo.PASSWORD
SLUG = "fruit-2026"
HOST = "school-hub.lan"


@pytest.fixture(scope="module")
def static_dir(tmp_path_factory):
    return teacher_build.build(tmp_path_factory.mktemp("web"))


@pytest.fixture(scope="module")
def demo(static_dir):
    from hub import app as hub_app, db
    hub_app.STATIC_DIR = static_dir
    with seed_demo.start_demo() as d:
        db.set_setting("allowed_hosts", [HOST])
        d.lan = d.url.replace("127.0.0.1", HOST)
        yield d


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(args=[f"--host-resolver-rules=MAP {HOST} 127.0.0.1"])
        yield b
        b.close()


def signin(browser, demo, who):
    ctx, page, errors = new_page(browser)
    ui_login(page, demo.lan, *((seed_demo.TEACHER) if who == "teacher" else (who, PW)))
    assert page.evaluate("isSecureContext") is False                       # really the classroom case
    assert page.evaluate("typeof crypto.randomUUID") == "undefined"
    assert page.evaluate("typeof navigator.locks") == "undefined"
    return ctx, page, errors


def test_S14_chat_send_works_on_plain_http(browser, demo):
    ctx, p, errors = signin(browser, demo, "teacher")
    p.goto(f"{demo.lan}/chat")
    p.wait_for_selector(".chat .composer textarea:not([disabled])")
    p.wait_for_selector(".chat .list:not(:has(.sk))")
    p.fill(".chat .composer textarea", "hello, @everyone")
    p.click(".chat .composer button.send")                                   # (Enter would first pick @everyone from the list)
    p.wait_for_selector(".msg:has-text('hello, @everyone')", timeout=8000)
    assert p.locator(".chat .senderr").count() == 0                        # the red "crypto.randomUUID is not a function" line
    sent = [m for c in demo.teacher.get("/api/channels").json()["channels"]
            for m in demo.teacher.get(f"/api/channels/{c['id']}/messages").json()["messages"] if m.get("body") == "hello, @everyone"]
    assert len(sent) == 1 and len(sent[0]["client_msg_id"]) == 36          # one stored message with a UUID-shaped id
    assert errors == []
    ctx.close()


def test_S14_commit_dialog_and_copy_on_plain_http(browser, demo):
    ctx, p, errors = signin(browser, demo, "lucas")
    p.goto(f"{demo.lan}/c/{SLUG}/model")
    p.wait_for_selector(".br")
    p.click(".br:has-text('tiny-model') button.primary")
    p.wait_for_selector(".modal")
    p.click(".modal .copy")                                                  # no navigator.clipboard: the old copy path
    p.wait_for_selector(".modal .copy.done")
    p.click(".modal button.primary")
    time.sleep(1.2)
    demo.drain()
    p.wait_for_selector("text=Your model is active", timeout=10000)
    assert errors == []
    ctx.close()


def seen(page, visible: bool) -> None:
    """Headless Chromium reports every tab as visible: switch a tab the way the browser does (hidden flag + event)."""
    page.evaluate("""v => {
        Object.defineProperty(document, 'hidden', { configurable: true, get: () => !v });
        Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => (v ? 'visible' : 'hidden') });
        document.dispatchEvent(new Event('visibilitychange'));
    }""", visible)


def test_H15_one_tab_polls_the_visible_one_and_hands_over(browser, demo):
    """Two hub tabs in one browser: only one asks the hub, and it is the tab in front (a hidden leader polls every 30 s,
    so the open tab would see new chat messages late). Switching tabs moves the polling; closing the leader hands over."""
    ctx, a, errors = signin(browser, demo, "minsu")
    polls = {"a": 0, "b": 0}
    a.on("request", lambda r: polls.__setitem__("a", polls["a"] + 1) if "/api/poll" in r.url else None)
    a.goto(f"{demo.lan}/c/{SLUG}/board")
    a.wait_for_selector(".row .c")
    b = ctx.new_page()
    b.on("pageerror", lambda e: errors.append(str(e)))
    b.on("request", lambda r: polls.__setitem__("b", polls["b"] + 1) if "/api/poll" in r.url else None)
    b.goto(f"{demo.lan}/c/{SLUG}/board")
    b.wait_for_selector(".row .c")

    def window(seconds=7.5):                                                 # page waits, not time.sleep: Playwright only
        b.wait_for_timeout(3000)                                             # delivers request events while it is waiting
        polls.update(a=0, b=0)
        b.wait_for_timeout(seconds * 1000)
        return dict(polls)

    w = window()
    assert (w["a"] >= 2 and w["b"] == 0) or (w["b"] >= 2 and w["a"] == 0), w   # two visible tabs: exactly one polls
    seen(a, False); seen(b, True)
    w = window()
    assert w["b"] >= 2 and w["a"] == 0, w                                    # the tab in front polls, the hidden one is quiet
    seen(b, False); seen(a, True)
    w = window()
    assert w["a"] >= 2 and w["b"] == 0, w                                    # switching tabs moved the polling
    a.close(run_before_unload=True)                                          # closing a tab fires pagehide: lease dropped at once
    polls["b"] = 0
    t0 = time.time()
    while polls["b"] == 0 and time.time() - t0 < 4:
        b.wait_for_timeout(200)
    assert polls["b"] >= 1, "the second tab did not take over after the leader closed"
    assert time.time() - t0 < 3.0                                            # next 2 s tick, not the 6 s lease
    # a leader that stalls without pagehide (a hung tab; Chrome also freezes background tabs): its lease runs out and
    # another tab takes over
    c = ctx.new_page()
    c.on("request", lambda r: polls.__setitem__("c", polls.get("c", 0) + 1) if "/api/poll" in r.url else None)
    c.goto(f"{demo.lan}/c/{SLUG}/board")
    c.wait_for_selector(".row .c")
    seen(c, True)                                                            # c in front takes the lease from hidden b
    c.wait_for_timeout(3000)
    polls.update(b=0, c=0)
    c.wait_for_timeout(4000)
    assert polls["c"] >= 1 and polls["b"] == 0, polls
    c.evaluate("setTimeout(() => { const t = Date.now(); while (Date.now() - t < 14000) {} }, 0)")   # c hangs 14 s
    polls["b"] = 0
    t0 = time.time()
    while polls["b"] == 0 and time.time() - t0 < 11:
        b.wait_for_timeout(250)
    assert polls["b"] >= 1, (polls, b.evaluate("[Date.now(), localStorage.getItem('chub-poll-leader')]"))
    assert time.time() - t0 < 9.5                                            # 6 s lease + one 2 s tick
    assert errors == []
    ctx.close()
