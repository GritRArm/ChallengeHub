"""Fresh board (redesign 2026-12): card states, one synced eval-number header, wheel / Shift+wheel / drag / arrow keys,
click-vs-drag, Oldest / Newest, phone width, all themes. Real hub + seeded class (tests/ui/seed_demo.py); the web app is built
into a temp folder by teacher_build (static/app is never touched).
Run: .venv/bin/python -m pytest -q -p no:cacheprovider tests/ui/test_board_interactions.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import seed_demo  # noqa: E402
import teacher_build  # noqa: E402
from conftest_real import new_page, no_hscroll, ui_login, wait_js  # noqa: E402

SLUG = "fruit-2026"
ROOT = Path(__file__).resolve().parents[2]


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


def board(browser, demo, width=1280, height=800, name="minsu", theme=None):
    ctx, page, errors = new_page(browser, width, height)
    ui_login(page, demo.url, name, seed_demo.PASSWORD)
    page.goto(f"{demo.url}/c/{SLUG}/board" + (f"?theme={theme}" if theme else ""))
    page.wait_for_selector(".row .c")
    wait_js(page, "document.querySelectorAll('.row').length > 0 && document.querySelector('.row .strip').scrollWidth > document.querySelector('.row .strip').clientWidth")
    return ctx, page, errors


def lefts(page):
    return page.evaluate("[...document.querySelectorAll('.strip, .h-evals')].map(s => Math.round(s.scrollLeft))")


def over_first_strip(page):
    b = page.locator(".row .strip").first.bounding_box()
    page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    return b


def test_header_row_of_eval_numbers_lines_up_with_the_cards(browser, demo):
    ctx, page, errors = board(browser, demo)
    assert page.locator(".colhead .h-eval").count() >= 8
    assert page.locator(".colhead").count() == 1                         # ONE header row, not one per row
    r = page.evaluate("""() => { const h = [...document.querySelectorAll('.h-eval')].slice(0, 4).map(e => Math.round(e.getBoundingClientRect().left));
        const c = [...document.querySelectorAll('.row .strip')[0].querySelectorAll('.c')].slice(0, 4).map(e => Math.round(e.getBoundingClientRect().left));
        return { h, c, txt: document.querySelector('.h-eval').textContent }; }""")
    assert all(abs(a - b) <= 1 for a, b in zip(r["h"], r["c"])), r
    assert r["txt"].startswith("eval #")
    assert errors == []
    ctx.close()


def test_wheel_scrolls_all_rows_and_the_header_sideways_and_not_the_page(browser, demo):
    ctx, page, errors = board(browser, demo)
    over_first_strip(page)
    page.mouse.wheel(0, 360)
    wait_js(page, "[...document.querySelectorAll('.strip')].every(s => s.scrollLeft > 150)")
    page.wait_for_timeout(500)
    v = lefts(page)
    assert len(set(v)) == 1 and v[0] > 150, v                            # every row and the header moved together
    assert page.evaluate("window.scrollY") == 0                          # the page did not move
    over_first_strip(page)
    page.mouse.wheel(0, -2000)                                           # back to the start
    wait_js(page, "[...document.querySelectorAll('.strip')].every(s => s.scrollLeft < 2)")
    ctx.close()


def test_shift_wheel_scrolls_sideways_too(browser, demo):
    ctx, page, _ = board(browser, demo)
    over_first_strip(page)
    page.keyboard.down("Shift")
    page.mouse.wheel(0, 300)
    page.keyboard.up("Shift")
    wait_js(page, "document.querySelector('.row .strip').scrollLeft > 100")
    assert page.evaluate("window.scrollY") == 0
    ctx.close()


def test_page_scroll_is_not_trapped_at_either_end(browser, demo):
    ctx, page, _ = board(browser, demo, height=520)                      # short window: the page can scroll
    assert page.evaluate("document.documentElement.scrollHeight") > 700
    over_first_strip(page)
    page.mouse.wheel(0, 200)                                             # strip is at the newest end; scrolling UP must not be eaten
    page.mouse.wheel(0, -200)
    page.wait_for_timeout(200)
    assert page.evaluate("window.scrollY") == 0
    page.click("button[aria-label='Scroll to older evals']")             # jump to the oldest end
    wait_js(page, "(() => { const s = document.querySelector('.row .strip'); return s.scrollLeft >= s.scrollWidth - s.clientWidth - 2; })()")
    page.wait_for_timeout(300)
    over_first_strip(page)
    page.mouse.wheel(0, 500)                                             # at the oldest end: the page scrolls instead
    wait_js(page, "window.scrollY > 100")
    ctx.close()


def test_drag_scrolls_and_does_not_open_the_eval_but_a_plain_click_does(browser, demo):
    ctx, page, errors = board(browser, demo)
    row = page.locator(".row.me .strip")
    b = row.bounding_box()
    y = b["y"] + b["height"] / 2
    page.mouse.move(b["x"] + 520, y)
    page.mouse.down()
    page.mouse.move(b["x"] + 420, y, steps=4)
    page.mouse.move(b["x"] + 220, y, steps=6)
    page.mouse.up()
    page.wait_for_timeout(450)
    assert page.evaluate("document.querySelector('.row .strip').scrollLeft") > 150
    assert "/evals/" not in page.url                                      # the click after a drag is swallowed
    # a click without movement still opens that eval
    page.locator(".row.me a.cell").nth(1).click()
    page.wait_for_url("**/evals/**")
    assert page.url.rstrip("/").split("/")[-1].isdigit()
    assert errors == []
    ctx.close()


def test_a_tiny_mouse_wobble_is_still_a_click(browser, demo):
    ctx, page, _ = board(browser, demo)
    c = page.locator(".row.me a.cell").first.bounding_box()
    x, y = c["x"] + c["width"] / 2, c["y"] + c["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 3, y + 1)                                         # under the 6 px threshold
    page.mouse.up()
    page.wait_for_url("**/evals/**")
    ctx.close()


def test_arrow_keys_oldest_newest_buttons(browser, demo):
    ctx, page, _ = board(browser, demo)
    page.focus(".panel")
    page.keyboard.press("ArrowRight")
    wait_js(page, "document.querySelector('.row .strip').scrollLeft > 100")
    page.keyboard.press("ArrowLeft")
    wait_js(page, "document.querySelector('.row .strip').scrollLeft < 2")
    page.click("button:has-text('Oldest')")
    wait_js(page, "(() => { const s = document.querySelector('.row .strip'); return s.scrollLeft >= s.scrollWidth - s.clientWidth - 2; })()")
    v = lefts(page)
    assert len(set(v)) == 1, v
    page.click("button:has-text('Newest')")
    wait_js(page, "document.querySelector('.row .strip').scrollLeft < 2")
    # the tabs keep their own arrow keys: the board must not steal them
    page.focus("[role=tab][aria-selected=true]")
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(300)
    assert page.evaluate("document.querySelector('.row .strip').scrollLeft") < 2
    ctx.close()


def test_card_states_best_counted_failed_not_counted(browser, demo):
    ctx, page, errors = new_page(browser)
    ui_login(page, demo.url, "minsu", seed_demo.PASSWORD)

    def patch(route):
        resp = route.fetch()
        j = resp.json()
        cards = j["rows"][1]["cards"]
        keys = sorted(cards, key=int)
        cards[keys[0]].update(outcome="own_fail", after=None, raw=None, pillars=None, reason="crash", top=False)
        cards[keys[1]].update(outcome="grey", after=None, raw=None, pillars=None, reason="server", top=False)
        route.fulfill(response=resp, json=j)
    page.route(f"**/api/challenges/{SLUG}/board", patch)
    page.goto(f"{demo.url}/c/{SLUG}/board")
    page.wait_for_selector(".row .c.own_fail")
    fail = page.locator(".row .c.own_fail").first
    assert "Crashed" in fail.inner_text() and "0.00" in fail.inner_text()
    grey = page.locator(".row .c.grey").first
    assert "not counted" in grey.inner_text().lower() and "Server problem" in grey.inner_text()
    st = page.evaluate("""() => { const g = e => getComputedStyle(document.querySelector(e));
        return { top: g('.row .c.top').borderTopColor, ok: g('.row .c.ok').borderTopColor, fail: g('.row .c.own_fail').borderTopColor,
                 grey: g('.row .c.grey').borderTopStyle, ok_style: g('.row .c.ok').borderTopStyle, glow: g('.row .c.top').boxShadow }; }""")
    assert len({st["top"], st["ok"], st["fail"]}) == 3, st
    assert st["grey"] == "dashed" and st["ok_style"] == "solid" and st["glow"] != "none"
    # a normal card: score, "from raw", two bars with numbers, one latency dot
    ok = page.locator(".row .c.ok").first
    assert ok.locator(".after").count() == 1 and ok.locator(".from").inner_text().startswith("from ")
    assert ok.locator(".bar").count() == 2 and ok.locator(".m b").count() == 2 and ok.locator(".ldot").count() == 1
    assert errors == []
    ctx.close()


def test_the_same_model_chip_and_unranked_divider_and_leader_row_stay(browser, demo):
    ctx, page, _ = board(browser, demo)
    assert page.locator(".divider").count() == 1
    assert page.locator(".row.lead").count() == 1
    assert page.locator(".row.me").count() == 1
    ctx.close()


def test_title_area_has_state_students_interval_evals_ends_and_progress_line(browser, demo):
    ctx, page, _ = board(browser, demo)
    sub = page.locator(".titlebar .sub").inner_text()
    assert "Open" in sub and "students" in sub and "every" in sub and "evals" in sub and "ends" in sub
    assert page.locator(".pline[role=progressbar]").count() == 1
    assert page.locator(".panel .legend, .legend").count() >= 1 and page.locator("button:has-text('Oldest')").count() == 1
    ctx.close()


def test_phone_390_no_sideways_page_scroll_and_cards_scroll(browser, demo):
    ctx, page, errors = board(browser, demo, width=390, height=844)
    w = no_hscroll(page)
    assert w[0] <= w[1], w
    assert page.locator(".colhead").is_hidden()
    first = page.locator(".row .c").first
    assert first.locator(".en").is_visible()                              # no header row on phones: the number is on the card
    box = first.bounding_box()
    assert box["width"] <= 150
    page.evaluate("document.querySelector('.row .strip').scrollLeft = 200")
    page.wait_for_timeout(200)
    assert len(set(page.evaluate("[...document.querySelectorAll('.strip')].map(s => Math.round(s.scrollLeft))"))) == 1   # the hidden header does not count
    w = no_hscroll(page)
    assert w[0] <= w[1], w
    assert errors == []
    ctx.close()


def test_all_nine_themes_draw_readable_cards(browser, demo):
    themes = json.loads((ROOT / "static/themes/index.json").read_text())["themes"]
    assert len(themes) >= 9
    ctx, page, errors = board(browser, demo, 1280, 800)
    for th in themes:
        page.goto(f"{demo.url}/c/{SLUG}/board?theme={th}")
        page.wait_for_selector(".row .c")
        page.wait_for_timeout(120)
        d = page.evaluate("""() => { const rgb = s => (s.match(/[\\d.]+/g) || []).slice(0, 3).map(Number);
            const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
            const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
            const bg = rgb(getComputedStyle(document.documentElement).getPropertyValue('--s1').trim().startsWith('#') ? (() => { const h = getComputedStyle(document.documentElement).getPropertyValue('--s1').trim(); return `${parseInt(h.slice(1, 3), 16)},${parseInt(h.slice(3, 5), 16)},${parseInt(h.slice(5, 7), 16)}`; })() : 'rgb(0,0,0)');
            const c = document.querySelector('.row .c.ok'); const q = s => rgb(getComputedStyle(c.querySelector(s)).color);
            return { after: ratio(q('.after'), bg), from: ratio(q('.from'), bg), num: ratio(q('.m b'), bg) }; }""")
        assert d["after"] >= 4.5 and d["from"] >= 3 and d["num"] >= 4.5, (th, d)
    assert errors == []
    ctx.close()


def test_revisiting_the_board_draws_from_the_cache_at_once(browser, demo):
    """Cache-first: coming back to the board shows the rows in the first frames, before the refresh answer is needed."""
    ctx, page, errors = board(browser, demo)
    page.click("a.tab[href='/']")
    page.wait_for_selector(".page.home")
    page.evaluate("""() => { const f = window.fetch.bind(window);          // the refresh is slow: the cached rows must not wait for it
        window.fetch = (u, ...r) => String(u).includes('/board') ? new Promise((ok) => setTimeout(ok, 1500)).then(() => f(u, ...r)) : f(u, ...r); }""")
    t0 = page.evaluate("performance.now()")
    page.click("a.tab[href='/c/fruit-2026/board']")
    page.wait_for_selector(".row .c", timeout=900)                        # well before the 1.2 s answer
    t1 = page.evaluate("performance.now()")
    assert t1 - t0 < 900
    assert errors == []
    ctx.close()
