"""UI smoke tests (design preview, mock data): console errors, horizontal scroll, first paint, bundle budget, layout shift,
text keys, theme tokens, and a few real interactions. Run: .venv/bin/python -m pytest -q tests/ui
Requires a built app: cd web && npm run build.
"""
import gzip
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
from static_server import ROOT, STATIC, serve  # noqa: E402

JS_BUDGET_KB = 150
WIDTHS = {390: 844, 1024: 768, 1280: 800}
ROUTES = [  # (path, role, selector that proves it rendered)
    ("/c/fruit-2026/board", "student", ".row .c"),
    ("/c/fruit-2026/board?view=chart", "student", ".uplot canvas"),
    ("/c/fruit-2026/evals", "student", ".tr b"),
    ("/c/fruit-2026/evals/31", "student", ".tile img"),
    ("/c/fruit-2026/control", "teacher", ".f"),
    ("/", "teacher", ".item"),
    ("/", "student", ".lr"),
    ("/settings/appearance", "student", ".pv"),
    ("/tv/fruit-2026", "teacher", ".row .c"),
    ("/images", "teacher", "main h1"),
    ("/chat", "student", ".msg"),
    ("/challenges/new", "teacher", "h1"),
]


@pytest.fixture(scope="module")
def base():
    if not (STATIC / "index.html").exists():
        pytest.skip("run `npm run build` in web/ first")
    with serve() as b:
        yield b


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def open_page(browser, base, width, path, role="student", extra=""):
    ctx = browser.new_context(viewport={"width": width, "height": WIDTHS[width]})
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("requestfailed", lambda r: errors.append("request failed: " + r.url))
    sep = "&" if "?" in path else "?"
    page.goto(f"{base}{path}{sep}mock=1&static=1&role={role}{extra}", wait_until="networkidle")
    return ctx, page, errors


@pytest.mark.parametrize("width", list(WIDTHS))
@pytest.mark.parametrize("path,role,sel", ROUTES)
def test_route_no_errors_no_hscroll(browser, base, width, path, role, sel):
    ctx, page, errors = open_page(browser, base, width, path, role)
    page.wait_for_selector(sel, timeout=8000)
    page.wait_for_timeout(300)
    sw = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth, document.body.scrollWidth]")
    assert sw[0] <= sw[1] and sw[2] <= sw[1], f"horizontal page scroll at {width}px on {path}: {sw}"
    assert errors == []
    ctx.close()


def test_first_contentful_paint_under_1s(browser, base):
    ctx, page, errors = open_page(browser, base, 1280, "/c/fruit-2026/board")
    page.wait_for_selector(".row .c")
    fcp = page.evaluate("performance.getEntriesByName('first-contentful-paint')[0].startTime")
    assert fcp < 1000, f"FCP {fcp:.0f} ms"
    ctx.close()


def test_layout_shift_small(browser, base):
    ctx, page, _ = open_page(browser, base, 1280, "/c/fruit-2026/board")
    page.wait_for_selector(".row .c")
    page.wait_for_timeout(600)
    cls = page.evaluate("""() => new Promise(res => { let v = 0;
      new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) v += e.value; }).observe({type: 'layout-shift', buffered: true});
      setTimeout(() => res(v), 300); })""")
    assert cls < 0.1, f"CLS {cls:.3f}"
    ctx.close()


def _gz(p: Path) -> int:
    return len(gzip.compress(p.read_bytes(), 9))


def test_initial_js_budget_from_build_output():
    """Entry chunk plus everything it imports statically (modulepreload) must be <= 150 KB gzip."""
    html = (STATIC / "index.html").read_text()
    files = set(re.findall(r'(?:src|href)="/static/app/(assets/[^"]+\.js)"', html))
    assert files, "no script found in static/index.html"
    # follow static imports inside the entry chunk
    todo, seen = list(files), set()
    while todo:
        f = todo.pop()
        if f in seen:
            continue
        seen.add(f)
        src = (STATIC / "app" / f).read_text()
        for m in re.findall(r'(?:^|[;}])\s*import\s*(?:[^"\']*?from\s*)?["\']\./([^"\']+\.js)["\']', src):
            todo.append("assets/" + m)
        for m in re.findall(r'\bfrom\s*["\']\./([^"\']+\.js)["\']', src):
            todo.append("assets/" + m)
    total = sum(_gz(STATIC / "app" / f) for f in seen)
    assert total <= JS_BUDGET_KB * 1024, f"initial JS {total / 1024:.1f} KB gzip > {JS_BUDGET_KB} KB ({sorted(seen)})"


def test_loaded_js_on_first_board_view_within_budget(browser, base):
    """Real network: all JS fetched until the board is on screen (mock layer included, charts excluded) <= 150 KB gzip."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    page = ctx.new_page()
    urls = []
    page.on("response", lambda r: urls.append(r.url) if r.url.endswith(".js") else None)
    page.goto(f"{base}/c/fruit-2026/board?mock=1&static=1", wait_until="commit")
    page.wait_for_selector(".row .c")
    urls = list(urls)                       # what the first board view needed; the idle prefetch of other screens (lib/prefetch.ts) comes later
    total = sum(_gz(STATIC / "app" / u.split("/static/app/")[1]) for u in urls if "/static/app/" in u)
    assert total <= JS_BUDGET_KB * 1024, f"{total / 1024:.1f} KB gzip: {urls}"
    assert not any("LineChart" in u for u in urls), "chart library must be lazy"
    ctx.close()


def test_every_static_text_key_exists():
    texts = json.loads((STATIC / "texts/en.json").read_text())
    missing = set()
    for f in (ROOT / "web/src").rglob("*"):
        if f.suffix in (".svelte", ".ts"):
            for m in re.finditer(r"\bt\(\s*'([^'$]+)'", f.read_text()):
                if m.group(1) not in texts:
                    missing.add(m.group(1))
    assert not missing, sorted(missing)


def test_theme_check_passes():
    r = subprocess.run([sys.executable, str(ROOT / "tests/ui/theme_check.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_all_themes_load_without_errors(browser, base):
    themes = json.loads((STATIC / "themes/index.json").read_text())["themes"]
    for theme in themes:
        ctx, page, errors = open_page(browser, base, 1280, "/c/fruit-2026/board", extra=f"&theme={theme}")
        page.wait_for_selector(".row .c")
        assert page.evaluate("document.documentElement.getAttribute('data-theme')") == theme
        # the theme really applied: surface token resolves to a colour
        assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--s0').trim()").startswith("#")
        assert errors == [], (theme, errors)
        ctx.close()


def test_board_strips_scroll_together(browser, base):
    ctx, page, _ = open_page(browser, base, 1280, "/c/fruit-2026/board")
    page.wait_for_selector(".row .c")
    page.evaluate("document.querySelectorAll('.strip')[0].scrollLeft = 240")
    page.wait_for_timeout(300)
    lefts = page.evaluate("[...document.querySelectorAll('.strip')].map(s => Math.round(s.scrollLeft))")
    assert len(set(lefts)) == 1 and lefts[0] > 100, lefts
    ctx.close()


def test_control_panel_save_bar_and_diff(browser, base):
    ctx, page, errors = open_page(browser, base, 1280, "/c/fruit-2026/control", "teacher")
    page.wait_for_selector(".f")
    assert page.locator(".savebar").count() == 0
    page.fill("#f-interval_min", "20")
    page.wait_for_selector(".savebar")
    page.click(".savebar button.primary")
    page.wait_for_selector(".diff li")
    page.click("text=Apply")
    page.wait_for_selector("textarea")
    assert "interval" in page.input_value("[role=dialog] textarea").lower()      # the composer, not the About fields
    assert errors == []
    ctx.close()


def test_chat_phone_page_and_send(browser, base):
    """The chat is a full page (no side panel, no sheet): the bottom bar's Chat tab opens /chat; the channel list is a drawer."""
    ctx, page, errors = open_page(browser, base, 390, "/c/fruit-2026/board")
    page.wait_for_selector("nav.bar")
    assert page.locator(".chat").count() == 0
    page.click("nav.bar >> text=Chat")
    page.wait_for_selector(".chat .msg")
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    page.click("button[aria-label='Channels']")
    page.wait_for_selector(".side.l.open .chan")
    page.click(".side.l .chan >> nth=1")
    page.fill(".chat .composer textarea", "hello from the test")
    page.keyboard.press("Enter")
    page.wait_for_selector("text=hello from the test")
    assert errors == []
    ctx.close()


def test_tv_update_animation_runs(browser, base):
    ctx, page, errors = open_page(browser, base, 1280, "/tv/fruit-2026", "teacher", "&autoscroll=0")
    page.wait_for_selector(".row .c")
    first_before = page.inner_text(".slot >> nth=0 >> .repo")
    page.evaluate("window.__chub_mock.finishEval()")
    page.wait_for_selector(".banner")
    page.wait_for_timeout(900)
    assert errors == []
    assert page.locator(".c.fresh").count() > 0 or page.locator(".banner").count() > 0
    assert first_before
    ctx.close()


def test_reduced_motion_setting_stops_background(browser, base):
    ctx, page, _ = open_page(browser, base, 1280, "/c/fruit-2026/board", extra="&theme=aurora&motion=off")
    page.wait_for_selector(".row .c")
    name = page.evaluate("getComputedStyle(document.body, '::before').animationName")
    assert name == "none"
    ctx.close()
