"""Speed rules of the whole app (redesign 2026-12), measured in a real browser against the real hub (temp build):
- a page change is applied at once (no View Transition that waits a frame and blocks clicks)
- skeletons stay invisible for the first 150 ms, so a fast load never flashes them
- pointing at a tab downloads that screen's file before the click; idle time downloads the rest
- coming back to a screen shows its data at once (cache)
- a write forgets the short-lived caches (nobody sees an old answer after a change)
Run: .venv/bin/python -m pytest -q -p no:cacheprovider tests/ui/test_board_speed.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import seed_demo  # noqa: E402
import teacher_build  # noqa: E402
from conftest_real import new_page, ui_login, wait_js  # noqa: E402

SLUG = "fruit-2026"


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    from hub import app as hub_app
    hub_app.STATIC_DIR = teacher_build.build(tmp_path_factory.mktemp("web"))
    with seed_demo.start_demo() as d:
        yield d


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def test_tab_click_changes_the_page_in_the_same_task_without_a_view_transition(browser, demo):
    ctx, page, errors = new_page(browser)
    ui_login(page, demo.url, "minsu", seed_demo.PASSWORD)
    page.wait_for_selector(".page.home")
    r = page.evaluate("""() => new Promise((res) => {
        const a = document.querySelector("a.tab[href$='/board']"); let vt = 0;
        const orig = document.startViewTransition; if (orig) document.startViewTransition = (...x) => { vt++; return orig.apply(document, x); };
        a.click();
        queueMicrotask(() => setTimeout(() => res({ path: location.pathname, vt, on: !!document.querySelector('.board, .titlebar') }), 0));
    })""")
    assert r["path"].endswith("/board") and r["vt"] == 0, r
    assert errors == []
    ctx.close()


def test_skeleton_is_invisible_for_the_first_150ms(browser, demo):
    ctx, page, _ = new_page(browser)
    ui_login(page, demo.url, "minsu", seed_demo.PASSWORD)
    page.wait_for_selector(".page.home")
    page.evaluate("""() => { const f = window.fetch.bind(window);          // a slow answer, so the loading skeleton stays on screen
        window.fetch = (u, ...r) => String(u).includes('/evals/mine') ? new Promise((ok) => setTimeout(ok, 1500)).then(() => f(u, ...r)) : f(u, ...r); }""")
    page.evaluate("""() => { window.__sk = null; new MutationObserver(() => { const e = document.querySelector('main .sk');
        if (e && !window.__sk) window.__sk = { t: performance.now(), first: parseFloat(getComputedStyle(e).opacity) }; }).observe(document.body, { childList: true, subtree: true });
        history.pushState(null, '', '/c/fruit-2026/evals'); dispatchEvent(new PopStateEvent('popstate')); }""")
    wait_js(page, "window.__sk !== null", 3)
    assert page.evaluate("window.__sk.first") < 0.05                      # a skeleton exists in the page but cannot be seen yet
    page.wait_for_timeout(350)
    assert page.evaluate("parseFloat(getComputedStyle(document.querySelector('main .sk')).opacity)") > 0.5   # after about 150 ms it shows
    ctx.close()


def test_hover_on_a_tab_downloads_its_screen_before_the_click(browser, demo):
    ctx, page, _ = new_page(browser)
    ui_login(page, demo.url, "minsu", seed_demo.PASSWORD)
    page.wait_for_selector(".page.home")
    page.hover("a.tab[href$='/evals']")
    wait_js(page, "performance.getEntriesByType('resource').some(e => e.name.includes('/evals/mine'))", 4)   # the data is on its way before any click
    page.click("a.tab[href$='/evals']")
    page.wait_for_selector(".tr")
    ctx.close()


def test_idle_time_downloads_the_other_screens(browser, demo):
    ctx, page, _ = new_page(browser)
    ui_login(page, demo.url, "minsu", seed_demo.PASSWORD)
    page.wait_for_selector(".page.home")
    wait_js(page, "performance.getEntriesByType('resource').some(e => e.name.includes('EvalDetail'))", 10)   # nobody asked for it yet
    assert page.url.endswith("/") or "/board" not in page.url
    ctx.close()


def _nav(page, path):
    page.evaluate("p => { history.pushState(null, '', p); dispatchEvent(new PopStateEvent('popstate')); }", path)


def test_a_recent_answer_is_reused_and_a_write_forgets_it(browser, demo):
    """The eval list is kept for 15 s (revisits are instant). Any POST/PATCH/DELETE through the client drops it."""
    ctx, page, errors = new_page(browser)
    ui_login(page, demo.url, "minsu", seed_demo.PASSWORD)
    page.wait_for_selector(".page.home")
    count = {"n": 0}
    page.on("request", lambda r: count.__setitem__("n", count["n"] + 1) if "/evals/mine" in r.url else None)
    _nav(page, f"/c/{SLUG}/evals")
    page.wait_for_selector(".tr")
    first = count["n"]                                                    # 0 when the idle prefetch already fetched it, else 1
    _nav(page, "/")
    page.wait_for_selector(".page.home")
    _nav(page, f"/c/{SLUG}/evals")
    page.wait_for_selector(".tr")
    page.wait_for_timeout(300)
    assert count["n"] == first                                           # served from the cache: no new request
    _nav(page, "/settings/appearance")
    page.wait_for_selector(".pv")
    page.click(".tc[aria-label='Ocean']")                                # a write (PATCH /api/me) through the client
    page.wait_for_timeout(500)
    _nav(page, f"/c/{SLUG}/evals")
    page.wait_for_selector(".tr")
    page.wait_for_timeout(300)
    assert count["n"] > first                                            # the write dropped the cached list: it was asked for again
    assert errors == []
    ctx.close()
