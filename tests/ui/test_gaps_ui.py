"""Browser tests for rules that had no UI test yet: D-38 H-18 O-32 O-33 O-45 O-51 O-52 O-53 (and T-14 dot colours).

A real hub (tests/ui/seed_demo.py) serves a TEMP COPY of static/, so texts, themes and fonts can be broken here without
touching the shipped files. Every test also asserts: 0 page errors and 0 unexpected failed requests.
Run: .venv/bin/python -m pytest -q -p no:cacheprovider tests/ui/test_gaps_ui.py
"""
from __future__ import annotations

import contextlib
import json
import re
import shutil
import sys
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import seed_demo  # noqa: E402
from conftest_real import ALLOWED_NOISE, ui_login, wait_js  # noqa: E402

ROOT = seed_demo.ROOT
SLUG = "fruit-2026"
PW = seed_demo.PASSWORD
SHOTS = Path("/tmp/claude-0/-home-ubuntu/faa6d8d5-585e-495c-a937-eff59f0e882d/scratchpad/gaps_ui")
SHOTS.mkdir(parents=True, exist_ok=True)


# ------------------------------------------------------------------------------------------------ fixtures
class Site:
    def __init__(self, demo, static: Path):
        self.demo, self.url, self.static = demo, demo.url, static

    @contextlib.contextmanager
    def patched(self, rel: str, content: str | bytes | None):
        """Temporarily replace (or delete, when content is None) one file of the static COPY."""
        p = self.static / rel
        old = p.read_bytes() if p.exists() else None
        try:
            if content is None:
                p.unlink(missing_ok=True)
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(content if isinstance(content, bytes) else content.encode())
            yield p
        finally:
            if old is None:
                p.unlink(missing_ok=True)
            else:
                p.write_bytes(old)


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    if not (ROOT / "static/index.html").exists():
        pytest.skip("run `npm run build` in web/ first")
    import hub.app as hub_app
    copy = tmp_path_factory.mktemp("static") / "static"
    shutil.copytree(ROOT / "static", copy)
    old = hub_app.STATIC_DIR
    hub_app.STATIC_DIR = copy
    try:
        with seed_demo.start_demo() as demo:
            yield Site(demo, copy)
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
    """Signed-in browser states (cookies) for a student and the teacher, made once."""
    out = {}
    for key, (user, pw) in {"student": ("minsu", PW), "teacher": seed_demo.TEACHER}.items():
        ctx = browser.new_context()
        page = ctx.new_page()
        ui_login(page, site.url, user, pw)
        out[key] = ctx.storage_state()
        ctx.close()
    return out


class Watch:
    """Collects page errors, console errors and failed requests of one page."""

    def __init__(self, page, expect_failed: tuple[str, ...] = ()):
        self.errors: list[str] = []
        self.failed: list[str] = []
        self.expect_failed = expect_failed
        page.on("pageerror", lambda e: self.errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: self._console(m))
        # a request cut off because the page navigated away (net::ERR_ABORTED) is not a failure
        page.on("requestfailed", lambda r: self._fail(f"{r.method} {r.url} {r.failure}", r.url) if "ERR_ABORTED" not in (r.failure or "") else None)
        page.on("response", lambda r: self._fail(f"{r.status} {r.url}", r.url) if r.status >= 400 else None)

    def _console(self, m):
        if m.type == "error" and not m.text.startswith(ALLOWED_NOISE) and not any(x in m.text for x in self.expect_failed):
            self.errors.append(f"console: {m.text}")

    def _fail(self, text, url):
        if not any(x in url for x in self.expect_failed):
            self.failed.append(text)

    def assert_clean(self):
        assert self.errors == [], self.errors
        assert self.failed == [], self.failed


def open_page(browser, site, states, who: str | None = "student", width=1280, height=800, dsf=1.0, expect_failed=(), **ctx_kw):
    kw = dict(viewport={"width": width, "height": height}, device_scale_factor=dsf, **ctx_kw)
    if who:
        kw["storage_state"] = states[who]
    ctx = browser.new_context(**kw)
    ctx.add_init_script("try { if (!localStorage.getItem('chub.slug')) localStorage.setItem('chub.slug', 'fruit-2026'); } catch (e) {}")
    page = ctx.new_page()
    return ctx, page, Watch(page, expect_failed)


def shot(page, name: str) -> str:
    p = SHOTS / f"{name}.png"
    page.screenshot(path=str(p))
    return str(p)


# ------------------------------------------------------------------------------------------------ helpers
def sideways(page) -> dict:
    """How far the page can be scrolled sideways: scrollWidth vs clientWidth, and whether scrollTo(x>0) actually moves."""
    return page.evaluate("""() => { window.scrollTo(300, 0);
        const r = { sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
                    bw: document.body.scrollWidth, iw: window.innerWidth, x: window.scrollX }; window.scrollTo(0, 0); return r; }""")


def platform_fonts(page, selector: str) -> list[dict]:
    """The fonts the engine really used to paint a node (CDP), so 'falls back to system fonts' is checked on pixels' source."""
    cdp = page.context.new_cdp_session(page)
    cdp.send("DOM.enable")
    cdp.send("CSS.enable")
    root = cdp.send("DOM.getDocument", {"depth": 0})["root"]["nodeId"]
    node = cdp.send("DOM.querySelector", {"nodeId": root, "selector": selector})["nodeId"]
    return cdp.send("CSS.getPlatformFontsForNode", {"nodeId": node})["fonts"]


def theme_signature(page) -> dict:
    return page.evaluate("""() => { const cs = getComputedStyle(document.documentElement), b = getComputedStyle(document.body);
        return { theme: document.documentElement.getAttribute('data-theme'), s0: cs.getPropertyValue('--s0').trim().toLowerCase(),
                 scheme: cs.colorScheme, font: b.fontFamily, color: b.color }; }""")


@pytest.fixture(scope="module")
def tv_url(site):
    return site.url + site.demo.teacher.post(f"/api/challenges/{SLUG}/tv-link", json={}).json()["url"]


# ================================================================================================ O-33
SCREENS = [("board", "student", "/c/fruit-2026/board", ".row .c"), ("evals", "student", "/c/fruit-2026/evals", ".tr"),
           ("tv", None, "TV", ".tv .row .c"), ("control", "teacher", "/c/fruit-2026/control", ".f")]
# 1024x768 projector; "150% zoom" of that screen = 683x512 CSS px at devicePixelRatio 1.5
SIZES = [(1024, 768, 1.0), (683, 512, 1.5)]
CASES = [pytest.param(*s, w, h, d, id=f"{s[0]}-{w}x{h}")
         for s in SCREENS for (w, h, d) in SIZES if not (s[0] == "control" and w == 683)]      # zoomed control panel: own test below


@pytest.mark.parametrize("name,who,path,ready,w,h,dsf", CASES)
def test_O33_projector_1024x768_and_150pct_zoom_no_sideways_scroll(browser, site, states, tv_url, name, who, path, ready, w, h, dsf):
    ctx, page, watch = open_page(browser, site, states, who, w, h, dsf)
    page.goto(tv_url if path == "TV" else site.url + path)
    page.wait_for_selector(ready)
    page.wait_for_timeout(700)                                              # fonts, entry animations
    m = sideways(page)
    shot(page, f"O33_{name}_{w}")
    assert m["sw"] <= m["cw"] and m["bw"] <= m["iw"] and m["x"] == 0, m
    watch.assert_clean()
    ctx.close()


def test_O33_control_panel_at_150pct_zoom_no_sideways_scroll(browser, site, states):
    ctx, page, watch = open_page(browser, site, states, "teacher", 683, 512, 1.5)
    page.goto(f"{site.url}/c/{SLUG}/control")
    page.wait_for_selector(".f")
    page.wait_for_timeout(700)
    m = sideways(page)
    assert m["sw"] <= m["cw"] and m["bw"] <= m["iw"] and m["x"] == 0, m
    watch.assert_clean()
    ctx.close()


# ================================================================================================ O-51
def _divider_text(page) -> str:
    return (page.locator(".divider").first.text_content() or "").strip()      # textContent: CSS upper-casing does not matter


def _board_with_texts(browser, site, states):
    ctx, page, watch = open_page(browser, site, states, "student")
    page.goto(f"{site.url}/c/{SLUG}/board")
    page.wait_for_selector(".row .c")
    page.wait_for_timeout(300)
    return ctx, page, watch


def test_O51_missing_text_key_falls_back(browser, site, states):
    """A key removed from (a copy of) en.json shows the shipped default or the humanized key: never the raw key, never 'undefined'."""
    texts = json.loads((ROOT / "static/texts/en.json").read_text(encoding="utf-8"))
    gone = ("board.not_ranked", "board.entrants", "board.refresh")
    assert all(k in texts for k in gone)
    broken = {k: v for k, v in texts.items() if k not in gone}
    with site.patched("texts/en.json", json.dumps(broken)):
        ctx, page, watch = _board_with_texts(browser, site, states)
        div = _divider_text(page)
        default = texts["board.not_ranked"].replace("{n}", "8")
        assert div in (default, "Not ranked"), div        # shipped default, or the humanized key
        assert "board.not_ranked" not in div and "{n}" not in div and "undefined" not in div
        sub = (page.locator(".sub").first.text_content() or "")
        assert "board.entrants" not in sub and "undefined" not in sub and "{n}" not in sub
        assert page.locator("[aria-label='Refresh']").count() == 1                       # humanized "board.refresh" (= shipped default)
        body = page.inner_text("body")
        assert not re.search(r"\bboard\.[a-z_.]+\b", body), re.findall(r"\bboard\.[a-z_.]+\b", body)
        watch.assert_clean()
        ctx.close()


def test_O51_missing_teacher_text_file_does_not_break_screens(browser, site, states):
    with site.patched("texts/en.teacher.json", None):
        ctx, page, watch = open_page(browser, site, states, "teacher", expect_failed=("en.teacher.json",))
        page.goto(f"{site.url}/c/{SLUG}/control")
        page.wait_for_selector(".f")
        body = page.inner_text("body")
        assert "undefined" not in body and "[object" not in body
        watch.assert_clean()
        ctx.close()


def test_O51_bad_json_page_still_works(browser, site, states):
    good = (ROOT / "static/texts/en.json").read_text(encoding="utf-8")
    with site.patched("texts/en.json", good[: len(good) // 2]):          # cut in the middle of a line = invalid JSON
        ctx, page, watch = _board_with_texts(browser, site, states)
        assert page.locator(".row .c").count() > 3
        watch.assert_clean()
        ctx.close()


def test_O51_bad_json_shows_shipped_defaults(browser, site, states):
    good_text = (ROOT / "static/texts/en.json").read_text(encoding="utf-8")
    texts = json.loads(good_text)
    with site.patched("texts/en.json", good_text[: len(good_text) // 2]):
        ctx, page, watch = _board_with_texts(browser, site, states)
        shot(page, "O51_bad_json")
        assert _divider_text(page) == texts["board.not_ranked"].replace("{n}", "8")
        assert page.locator(".sub").first.inner_text().count(texts["board.entrants"].replace("{n}", "12")) == 1
        watch.assert_clean()
        ctx.close()


def test_O51_bad_json_shows_a_banner(browser, site, states):
    good_text = (ROOT / "static/texts/en.json").read_text(encoding="utf-8")
    with site.patched("texts/en.json", good_text[: len(good_text) // 2]):
        ctx, page, watch = _board_with_texts(browser, site, states)
        banners = page.evaluate("""() => [...document.querySelectorAll('[role=alert], [role=status], .banner')]
            .filter(e => e.offsetParent !== null && e.textContent.trim().length > 10).map(e => e.textContent.trim())""")
        assert any(re.search(r"text|json|file|wording|default", b, re.I) for b in banners), banners
        watch.assert_clean()
        ctx.close()


# ================================================================================================ O-45
def test_O45_assets_are_versioned_and_html_revalidates(site):
    import httpx
    html = httpx.get(site.url + "/").text
    js = re.findall(r'/static/app/assets/[\w.-]+-[\w-]{6,}\.(?:js|css)', html)
    assert js, "the page must load content-hashed assets"
    for u in js:
        r = httpx.get(site.url + u)
        assert r.status_code == 200 and "immutable" in r.headers["cache-control"], (u, r.headers)
    r = httpx.get(site.url + "/")
    assert "no-cache" in r.headers["cache-control"]                          # the page that names the hashes always revalidates
    assert r.headers.get("x-chub-version")                                   # the server announces its version on every answer
    assert httpx.get(site.url + "/api/health").json()["version"] == r.headers["x-chub-version"]


def test_O45_server_version_change_reloads_the_page(browser, site, states):
    ctx, page, watch = open_page(browser, site, states, "student")
    loads: list[str] = []
    page.on("load", lambda: loads.append(page.url))
    state = {"v": None}

    def handler(route):
        resp = route.fetch()
        if state["v"] is None:
            return route.fulfill(response=resp)
        headers = {**resp.headers, "x-chub-version": state["v"]}
        body = resp.body()
        if route.request.url.endswith("/api/health"):
            body = json.dumps({**json.loads(body), "version": state["v"]}).encode()
        route.fulfill(response=resp, headers=headers, body=body)

    page.route("**/api/**", handler)
    page.goto(f"{site.url}/c/{SLUG}/board")
    page.wait_for_selector(".row .c")
    n0 = len(loads)
    assert n0 >= 1
    state["v"] = "99.0.0-newer"                                              # the teacher upgraded the hub while this tab was open
    page.click("button[aria-label='Refresh']")                               # any API answer carries the new version
    for _ in range(12):                                                      # the board/poll loops get a few seconds
        page.wait_for_timeout(500)
        if len(loads) > n0:
            break
    assert len(loads) > n0, "the page did not reload after the server version changed"
    watch.assert_clean()
    ctx.close()


# ================================================================================================ O-32
UNSUPPORTED = {
    "chrome89": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/89.0.4389.90 Safari/537.36",
    "edge85": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/85.0.4183.121 Safari/537.36 Edg/85.0.564.70",
    "firefox102": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:102.0) Gecko/20100101 Firefox/102.0",
    "safari14": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.1.2 Safari/605.1.15",
    "ie11": "Mozilla/5.0 (Windows NT 10.0; WOW64; Trident/7.0; rv:11.0) like Gecko",
}
SUPPORTED = {
    "chrome90": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/90.0.4430.93 Safari/537.36",
    "edge90": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/90.0.4430.93 Safari/537.36 Edg/90.0.818.51",
    "firefox115": "Mozilla/5.0 (X11; Linux x86_64; rv:115.0) Gecko/20100101 Firefox/115.0",
    "safari15": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.0 Safari/605.1.15",
}


@pytest.mark.parametrize("ua", [pytest.param(u, id=k) for k, u in SUPPORTED.items()])
def test_O32_supported_browsers_get_the_app(browser, site, ua):
    ctx = browser.new_context(user_agent=ua)
    page = ctx.new_page()
    watch = Watch(page)
    page.goto(site.url + "/signin")
    page.wait_for_selector("#si-user")
    assert not re.search(r"not supported|unsupported|update your browser", page.inner_text("body"), re.I)
    watch.assert_clean()
    ctx.close()


@pytest.mark.parametrize("ua", [pytest.param(u, id=k) for k, u in UNSUPPORTED.items()])
def test_O32_old_browsers_get_a_static_unsupported_page(browser, site, ua):
    ctx = browser.new_context(user_agent=ua)
    page = ctx.new_page()
    page.goto(site.url + "/signin")
    page.wait_for_timeout(1500)
    text = page.inner_text("body")
    assert re.search(r"not supported|unsupported|update your browser|newer browser", text, re.I), text[:200]
    assert page.locator("#si-user").count() == 0 and page.locator("header.hdr").count() == 0     # the app did not start
    ctx.close()


# ================================================================================================ O-52
def _default_signature(browser, site, states) -> dict:
    ctx, page, _ = open_page(browser, site, states, None)
    page.goto(site.url + "/signin")
    page.wait_for_selector("#si-user")
    sig = theme_signature(page)
    ctx.close()
    return sig


def _fresh_user_page(browser, site, user: str, prefs_init: str | None):
    """A new browser context signed in as `user`; prefs_init (JSON) is written to localStorage before every page script runs."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    if prefs_init:
        ctx.add_init_script(f"try {{ localStorage.setItem('chub.prefs', {json.dumps(prefs_init)}); }} catch (e) {{}}")
    return ctx, ctx.new_page()




@pytest.mark.parametrize("how,user", [("url", "lucas"), ("local_prefs", "priya"), ("server_prefs", "omar")])
def test_O52_missing_theme_falls_back_to_default_theme(browser, site, states, how, user):
    base = _default_signature(browser, site, states)
    assert base["theme"] == "midnight"
    gone = "lagoon-gone"
    ctx, page = _fresh_user_page(browser, site, user, json.dumps({"theme": gone, "accent": ""}) if how == "local_prefs" else None)
    watch = Watch(page, expect_failed=(f"/static/themes/{gone}/",))
    c = None
    try:
        if how == "server_prefs":
            c = site.demo.login(user)
            assert c.patch("/api/me", json={"prefs": {"theme": gone}}).status_code == 200
        ui_login(page, site.url, user, PW)
        page.goto(f"{site.url}/c/{SLUG}/board" + (f"?theme={gone}" if how == "url" else ""))
        page.wait_for_selector(".row .c")
        page.wait_for_timeout(600)
        shot(page, f"O52_theme_{how}")
        assert theme_signature(page) == base
        watch.assert_clean()
    finally:
        if c is not None:
            c.patch("/api/me", json={"prefs": {"theme": "midnight"}})
        ctx.close()


def test_O52_deleted_theme_folder_falls_back_to_default_theme(browser, site, states):
    base = _default_signature(browser, site, states)
    shutil.move(str(site.static / "themes/sakura"), str(site.static / "themes/_sakura_off"))      # before the browser ever sees it
    ctx, page = _fresh_user_page(browser, site, "sofia", json.dumps({"theme": "sakura", "accent": ""}))
    try:
        watch = Watch(page, expect_failed=("/static/themes/sakura/",))
        ui_login(page, site.url, "sofia", PW)
        page.goto(f"{site.url}/c/{SLUG}/board")
        page.wait_for_selector(".row .c")
        page.wait_for_timeout(600)
        shot(page, "O52_deleted_theme_folder")
        assert theme_signature(page) == base
        watch.assert_clean()
    finally:
        shutil.move(str(site.static / "themes/_sakura_off"), str(site.static / "themes/sakura"))
        ctx.close()


def test_O52_appearance_page_survives_a_missing_theme_folder(browser, site, states):
    ctx, page, watch = open_page(browser, site, states, "student")
    page.goto(f"{site.url}/settings/appearance")
    page.wait_for_selector(".tc")
    n_all = page.locator(".tc").count()
    assert n_all == 9                                                        # control: the shipped gallery has nine themes
    ctx.close()
    shutil.move(str(site.static / "themes/sakura"), str(site.static / "themes/_sakura_off"))
    ctx, page, watch = open_page(browser, site, states, "student", expect_failed=("/static/themes/sakura/",))
    try:
        page.goto(f"{site.url}/settings/appearance")
        page.wait_for_timeout(2000)
        shot(page, "O52_appearance_missing_theme")
        assert page.locator(".tc").count() == n_all - 1, page.locator(".tc").count()     # the other themes are still offered
        watch.assert_clean()
    finally:
        shutil.move(str(site.static / "themes/_sakura_off"), str(site.static / "themes/sakura"))
        ctx.close()


def test_O52_missing_font_files_fall_back_to_system_fonts(browser, site, states):
    fonts = sorted((site.static / "fonts").glob("*.woff2"))
    assert len(fonts) >= 5
    saved = {f: f.read_bytes() for f in fonts}
    ctx, page, watch = open_page(browser, site, states, "student", expect_failed=("/static/fonts/",))
    try:
        for f in fonts:
            f.unlink()
        page.goto(f"{site.url}/c/{SLUG}/board")
        page.wait_for_selector(".row .c")
        page.wait_for_timeout(800)
        shot(page, "O52_no_font_files")
        for sel in ("header.hdr a.brand", ".row .repo", ".divider"):
            used = platform_fonts(page, sel)
            assert used, f"{sel}: no font painted the text"
            assert not any(u["isCustomFont"] for u in used), (sel, used)         # only system/OS fonts
        m = sideways(page)
        assert m["sw"] <= m["cw"]
        watch.assert_clean()
    finally:
        for f, data in saved.items():
            f.write_bytes(data)
        ctx.close()


def test_O52_missing_fonts_css_and_unknown_font_name_fall_back_to_system_fonts(browser, site, states):
    css_path = site.static / "themes/midnight/theme.css"
    css = css_path.read_text(encoding="utf-8")
    assert '--font-ui:' in css
    broken_css = re.sub(r'(?m)^(\s*)--font-ui:\s*"[^;]*;', r'\1--font-ui: "No Such Font Zzz", system-ui, sans-serif;', css, count=1)
    assert broken_css != css
    with site.patched("fonts/fonts.css", None), site.patched("themes/midnight/theme.css", broken_css):
        ctx, page, watch = open_page(browser, site, states, "student", expect_failed=("/static/fonts/fonts.css",))
        page.goto(f"{site.url}/c/{SLUG}/board")
        page.wait_for_selector(".row .c")
        page.wait_for_timeout(600)
        used = platform_fonts(page, ".row .repo")
        assert used and not any(u["isCustomFont"] for u in used), used
        assert page.locator(".row .repo").first.bounding_box()["width"] > 20       # text really painted
        watch.assert_clean()
        ctx.close()


# ================================================================================================ H-18
def _chat_page(browser, site, states, width=1280):
    ctx, page, watch = open_page(browser, site, states, "student", width, 800)
    ctx.add_init_script("try { localStorage.setItem('chub.chatOpen', '1'); } catch (e) {}")
    return ctx, page, watch


def _post(site, user: str, body: str, kind: str = "general") -> int:
    c = site.demo.login(user)
    chans = c.get("/api/channels").json()["channels"]
    ch = next(x for x in chans if x["kind"] == "challenge" and x["name"] == SLUG)          # the channel the chat panel opens on
    r = c.post(f"/api/channels/{ch['id']}/messages", json={"body": body})
    assert r.status_code in (200, 201), r.text
    return r.json()["message"]["id"]


def test_H18_every_glyph_comes_from_the_hub_no_outside_requests(browser, site, states, tv_url):
    ctx, page, watch = _chat_page(browser, site, states)
    urls: list[str] = []
    page.on("request", lambda r: urls.append(r.url))
    page.goto(f"{site.url}/c/{SLUG}/board")
    page.wait_for_selector(".row .c")
    page.wait_for_timeout(800)
    fonts = [u for u in urls if u.endswith(".woff2")]
    assert fonts and all(u.startswith(site.url + "/static/fonts/") for u in fonts), fonts          # bundled Latin fonts, served by the hub
    outside = [u for u in urls if not u.startswith((site.url, "data:", "blob:"))]
    assert outside == [], outside
    used = platform_fonts(page, ".row .repo")
    assert any(u["isCustomFont"] and u["familyName"] == "Inter" for u in used), used                # Latin text really is set in the bundled Inter
    for css in ("fonts/fonts.css", "themes/midnight/theme.css", "themes/ocean/theme.css"):
        assert not re.search(r"url\(\s*['\"]?https?://", (site.static / css).read_text(encoding="utf-8")), css
    watch.assert_clean()
    ctx.close()


def test_H18_teacher_added_script_font_is_used_for_its_script_and_others_stay_bundled(browser, site, states):
    """The documented recipe (static/fonts/README.md): copy a .woff2, add an @font-face block with a unicode-range, name it in a theme.
    Stand-in script = capital Latin letters (we ship no Hangul font): they must be painted by the added font, the rest by Inter."""
    fonts_css = (site.static / "fonts/fonts.css").read_text(encoding="utf-8")
    theme_css = (site.static / "themes/midnight/theme.css").read_text(encoding="utf-8")
    block = '\n@font-face{font-family:"Added Script";src:url("/static/fonts/added-script.woff2") format("woff2");unicode-range:U+0041-005A;font-display:swap}\n'
    new_theme = re.sub(r'(?m)^(\s*)--font-ui:\s*(?=")', r'\1--font-ui: "Added Script", ', theme_css, count=1)
    assert new_theme != theme_css
    with site.patched("fonts/fonts.css", fonts_css + block), site.patched("themes/midnight/theme.css", new_theme), \
            site.patched("fonts/added-script.woff2", (site.static / "fonts/newsreader.woff2").read_bytes()):
        ctx, page, watch = _chat_page(browser, site, states)
        reqs: list[tuple[str, int]] = []
        page.on("response", lambda r: reqs.append((r.url, r.status)))
        mid = _post(site, "aiko", "QQQ lowercase text")
        page.goto(f"{site.url}/c/{SLUG}/board")
        page.wait_for_selector(".row .c")
        page.wait_for_selector(".msg .txt")
        page.wait_for_timeout(800)
        assert (site.url + "/static/fonts/added-script.woff2", 200) in reqs
        txt = page.locator(".msg .txt").filter(has_text="QQQ lowercase text").last
        txt.evaluate("e => e.id = 'h18-msg'")
        used = platform_fonts(page, "#h18-msg")
        names = {(u["familyName"], u["isCustomFont"]) for u in used}
        assert any(n.startswith("Newsreader") and c for n, c in names) and ("Inter", True) in names, names     # capitals: added font; lowercase: bundled Inter
        watch.assert_clean()
        ctx.close()


def test_H18_unknown_script_falls_back_to_os_fonts_without_errors(browser, site, states):
    _post(site, "aiko", "안녕하세요 Привет мир")                                     # scripts we ship no font for
    ctx, page, watch = _chat_page(browser, site, states)
    page.goto(f"{site.url}/c/{SLUG}/board")
    page.wait_for_selector(".msg .txt")
    page.wait_for_timeout(500)
    txt = page.locator(".msg .txt").filter(has_text="안녕하세요").last
    txt.evaluate("e => e.id = 'h18-ko'")
    used = platform_fonts(page, "#h18-ko")
    assert not any(u["isCustomFont"] and u["familyName"] not in ("Inter", "Manrope", "Nunito", "Space Grotesk", "Newsreader", "JetBrains Mono") for u in used), used
    assert page.locator("#h18-ko").bounding_box()["width"] > 20
    watch.assert_clean()
    ctx.close()


def test_H18_reactions_are_svg_not_emoji(browser, site, states):
    mid = _post(site, "aiko", "reaction target")
    c = site.demo.login("minsu")
    kinds = ["thumbs_up", "heart", "laugh", "wow", "thanks", "check", "eyes", "fire"]
    for k in kinds:
        assert c.post(f"/api/messages/{mid}/reactions", json={"kind": k}).status_code in (200, 201), k
    emoji = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️]")
    ctx, page, watch = _chat_page(browser, site, states)
    page.goto(f"{site.url}/c/{SLUG}/board")
    msg = page.locator(".msg").filter(has_text="reaction target").last
    msg.wait_for()
    pills = msg.locator(".rpill")
    assert pills.count() == 8, pills.count()
    for i in range(8):
        p = pills.nth(i)
        assert p.locator("svg").count() == 1 and not emoji.search(p.inner_text() + (p.get_attribute("aria-label") or "")), p.inner_html()[:120]
    msg.hover()
    msg.get_by_role("button", name="React").first.click()
    picker = msg.locator(".picker button")
    assert picker.count() == 8
    for i in range(8):
        assert picker.nth(i).locator("svg").count() == 1 and not emoji.search(picker.nth(i).inner_text())
    assert not emoji.search(page.locator(".msg").filter(has_text="reaction target").last.inner_text())
    watch.assert_clean()
    ctx.close()


# ================================================================================================ T-14
def _hue_family(rgb: tuple[int, int, int]) -> str:
    import colorsys
    r, g, b = (x / 255 for x in rgb)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    if s < 0.18:
        return "neutral"
    deg = h * 360
    return "red" if deg < 15 or deg > 340 else "yellow" if 35 <= deg <= 65 else "green" if 100 <= deg <= 160 else f"other{int(deg)}"


def _rgb(css: str) -> tuple[int, int, int]:
    nums = re.findall(r"[\d.]+", css)
    return tuple(int(float(x)) for x in nums[:3])  # type: ignore[return-value]


def test_T14_latency_dot_colours_green_white_yellow_red_redx_grey_in_every_theme(browser, site, states):
    themes = json.loads((ROOT / "static/themes/index.json").read_text())["themes"]
    ctx, page, watch = open_page(browser, site, states, "student")
    for th in themes:
        page.goto(f"{site.url}/c/{SLUG}/board?theme={th}")
        page.wait_for_selector(".row .c")
        page.wait_for_timeout(250)
        d = page.evaluate("""() => { const o = {}; for (const c of ['pass','l1','l2','l3','bad','nm']) {
            const e = document.querySelector('.legend .ldot.' + c); const s = getComputedStyle(e), p = getComputedStyle(e, '::before');
            o[c] = { bg: s.backgroundColor, border: s.borderTopColor, x: p.content, xbg: p.backgroundColor, w: e.getBoundingClientRect().width }; } return o; }""")
        assert all(v["w"] > 0 for v in d.values()), (th, d)
        fam = {c: _hue_family(_rgb(d[c]["border"])) for c in d}
        assert fam == {"pass": "green", "l1": "neutral", "l2": "yellow", "l3": "red", "bad": "red", "nm": "neutral"}, (th, fam, d)
        assert d["bad"]["x"] == '""' and _hue_family(_rgb(d["bad"]["xbg"])) == "red", (th, d["bad"])        # red dot with an X mark on it
        assert d["l3"]["x"] == "none"                                                                        # plain red has no X
        assert d["nm"]["bg"].endswith(", 0)") or d["nm"]["bg"] == "rgba(0, 0, 0, 0)"                         # grey = hollow ring
        assert _rgb(d["l1"]["border"]) != _rgb(d["nm"]["border"])                                           # "white" and "grey" are not the same neutral
        if th in ("midnight", "aurora", "carbon", "sunset", "forest", "projector"):                          # dark themes: white is really white
            assert min(_rgb(d["l1"]["border"])) >= 230, (th, d["l1"])
            assert _rgb(d["l2"]["border"])[0] >= 240 and _rgb(d["l2"]["border"])[2] <= 60
    shot(page, "T14_board")
    # the dots on real eval cards use exactly these classes
    used = page.evaluate("[...new Set([...document.querySelectorAll('.row .ldot')].flatMap(e => [...e.classList].filter(c => ['pass','l1','l2','l3','bad','nm'].includes(c))))]")
    assert set(used) >= {"pass", "l1", "l2", "l3", "nm"}, used
    watch.assert_clean()
    ctx.close()


# ================================================================================================ O-53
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


def test_O53_keyboard_navigates_header_and_board_tabs_with_visible_focus(browser, site, states):
    ctx, page, watch = open_page(browser, site, states, "student")
    page.goto(f"{site.url}/c/{SLUG}/board")
    page.wait_for_selector(".row .c")
    first = tab_walk(page, 1)[0]
    assert first["name"] == "Skip to content" and first["shown"] and first["ring"], first
    page.keyboard.press("Enter")                                                       # skip link jumps to the main area
    assert page.evaluate("(document.activeElement.id || (document.activeElement.closest('#main') || {}).id || location.hash)").endswith("main")
    page.goto(f"{site.url}/c/{SLUG}/board")
    page.wait_for_selector(".row .c")
    walk = tab_walk(page, 30)
    bad = [f for f in walk if f and not (f["shown"] and f["ring"])]
    assert bad == [], bad                                                              # every stop shows a focus ring
    assert {"Home", "Board", "Evals", "Refresh"} <= {f["name"] for f in walk if f}
    # header tab by keyboard: focus "Evals" and press Enter
    page.goto(f"{site.url}/c/{SLUG}/board")
    page.wait_for_selector(".row .c")
    tab_until(page, lambda f: f["name"] == "Evals")
    page.keyboard.press("Enter")
    page.wait_for_selector(".tr")
    assert page.url.endswith("/evals")
    # board view tabs (role=tab): Chart, then Board again, by keyboard only
    page.goto(f"{site.url}/c/{SLUG}/board")
    page.wait_for_selector(".row .c")
    f = tab_until(page, lambda f: f["role"] == "tab" and f["name"] == "Chart")
    assert f["ring"]
    page.keyboard.press("Enter")
    page.wait_for_selector("[role=tab][aria-selected=true]:has-text('Chart')")
    assert "view=chart" in page.url
    tab_until(page, lambda f: f["role"] == "tab" and f["name"] == "Board")
    page.keyboard.press("Space")
    page.wait_for_selector("[role=tab][aria-selected=true]:has-text('Board')")
    watch.assert_clean()
    ctx.close()


LABEL_IMG = 5          # a 'live' image with 5 boxes, labelled by the seed (the tests below never save anything on the ones they share)


def _open_label(browser, site, states, iid: int, *, who="teacher"):
    ctx, page, watch = open_page(browser, site, states, who, 1280, 900)
    page.goto(f"{site.url}/c/{SLUG}/data/label/{iid}")
    page.wait_for_selector(".cv canvas")
    wait_js(page, "document.querySelector('.cv canvas').width > 100")
    page.wait_for_selector(".bl li")
    page.wait_for_timeout(400)
    return ctx, page, watch


def _open_label_own_session(browser, site, iid: int, expect_failed=()):
    """Like _open_label but with a session of its own (for tests that sign out / expire it, which would kill the shared one)."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    watch = Watch(page, expect_failed)
    ui_login(page, site.url, *seed_demo.TEACHER)
    page.goto(f"{site.url}/c/{SLUG}/data/label/{iid}")
    page.wait_for_selector(".cv canvas")
    wait_js(page, "document.querySelector('.cv canvas').width > 100")
    page.wait_for_selector(".bl li")
    page.wait_for_timeout(400)
    return ctx, page, watch


def test_O53_labeling_tool_works_by_keyboard_with_visible_focus(browser, site, states):
    iid = 6
    ctx, page, watch = _open_label(browser, site, states, iid)
    n0 = page.locator(".bl li").count()
    assert n0 >= 2
    walk = tab_walk(page, 45)
    assert [f for f in walk if f and not (f["shown"] and f["ring"])] == []
    names = {f["name"] for f in walk if f}
    assert {"Zoom in", "Fit", "Select box 1", "Delete box 1", "Class of box 1"} <= names, names
    # select box 1 with Tab + Enter, change its class with the 1-9 keys, nudge it, delete it, undo, save: no pointer involved
    page.goto(f"{site.url}/c/{SLUG}/data/label/{iid}")
    page.wait_for_selector(".bl li")
    tab_until(page, lambda f: f["name"] == "Select box 1")
    page.keyboard.press("Enter")
    assert page.locator(".bl li").first.locator("button.pick").get_attribute("aria-pressed") == "true"
    before = page.locator(".bl li select").first.input_value()
    page.keyboard.press("2" if before != "banana" else "3")
    after = page.locator(".bl li select").first.input_value()
    assert after != before
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Shift+ArrowDown")
    page.keyboard.press("Delete")
    assert page.locator(".bl li").count() == n0 - 1
    page.keyboard.press("Control+z")
    assert page.locator(".bl li").count() == n0
    page.keyboard.press("?")                                                           # the shortcut list opens from the keyboard
    page.get_by_role("dialog").wait_for()
    assert "Draw a box" in page.get_by_role("dialog").inner_text()
    page.keyboard.press("Escape")
    page.keyboard.press("Control+s")                                                   # Ctrl+S saves
    page.locator(".toast").first.wait_for()
    head = site.demo.teacher.get(f"/api/gt/images/{iid}/labels").json()["head"]
    assert head["version"] >= 2 and head["boxes"][0]["k"] == after, head
    watch.assert_clean()
    ctx.close()


def test_O53_labeling_tool_can_draw_a_new_box_by_keyboard(browser, site, states):
    ctx, page, watch = _open_label(browser, site, states, 7)
    page.keyboard.press("?")
    row = page.get_by_role("dialog").locator("li", has_text="Draw a box")
    key_text = row.locator(".t-kbd").inner_text().strip().lower()
    assert key_text not in ("drag", ""), key_text                                      # a documented non-pointer way to draw
    page.keyboard.press("Escape")
    f = tab_until(page, lambda f: f["tag"] == "CANVAS", limit=60)                      # and the drawing surface can take focus
    assert f["ring"]
    watch.assert_clean()
    ctx.close()


def test_O53_board_has_a_live_region_that_announces_updates(browser, site, states):
    ctx, page, watch = open_page(browser, site, states, "student")
    page.goto(f"{site.url}/c/{SLUG}/board")
    page.wait_for_selector(".row .c")
    regions = page.evaluate("""() => [...document.querySelectorAll('[aria-live], [role=status], [role=log]')]
        .filter(e => !e.classList.contains('toasts')).map(e => ({ live: e.getAttribute('aria-live') || e.getAttribute('role'), text: e.textContent.trim() }))""")
    assert regions, "no aria-live / role=status region on the board besides the toast box"
    assert all(r["live"] in ("polite", "assertive", "status", "log") for r in regions)
    # a new eval changes what the region says
    before = page.evaluate("[...document.querySelectorAll('[aria-live], [role=status], [role=log]')].filter(e => !e.classList.contains('toasts')).map(e => e.textContent.trim()).join('|')")
    site.demo.run_eval()
    page.click("button[aria-label='Refresh']")
    page.wait_for_timeout(1500)
    after = page.evaluate("[...document.querySelectorAll('[aria-live], [role=status], [role=log]')].filter(e => !e.classList.contains('toasts')).map(e => e.textContent.trim()).join('|')")
    assert after != before
    watch.assert_clean()
    ctx.close()


def test_O53_tp_fp_fn_are_not_shown_by_colour_alone(browser, site, states):
    ctx, page, watch = open_page(browser, site, states, "student", 1280, 900)
    for n in range(16, 0, -1):                                                         # newest eval whose gallery shows hits, false alarms AND misses
        page.goto(f"{site.url}/c/{SLUG}/evals/{n}")
        page.wait_for_selector(".tile img")
        if all(page.locator(f".tile .ov g.{k}").count() for k in ("tp", "fp", "fn")):
            break
    wait_js(page, "[...document.images].filter(i => i.closest('.tile')).every(i => i.complete && i.naturalWidth > 0)")
    # legend: each kind has a word, an icon AND its own line style
    leg = page.evaluate("""() => Object.fromEntries(['gt','tp','fp','fn'].map(k => { const e = document.querySelector('.legend .lg.' + k);
        return [k, { text: e.textContent.trim(), icon: !!e.querySelector('.gi svg'), dash: getComputedStyle(e.querySelector('svg .s')).strokeDasharray }]; }))""")
    assert all(v["text"] for v in leg.values()), leg
    assert all(leg[k]["icon"] for k in ("tp", "fp", "fn")), leg
    assert len({v["dash"] for v in leg.values()}) == 4, leg                                # solid / dotted / dash-dot / dashed
    # overlay on the pictures: line style + corner glyph differ per kind
    ov = page.evaluate("""() => { const o = {}; for (const k of ['gt','tp','fp','fn']) { const r = document.querySelector('.tile .ov g.' + k + ' rect.line');
        if (!r) continue; const g = document.querySelector('.tile .ov g.' + k + ' .gl path');
        o[k] = { dash: getComputedStyle(r).strokeDasharray, glyph: g ? g.getAttribute('d') : '' }; } return o; }""")
    assert {"tp", "fp", "fn"} <= set(ov), f"the gallery does not show all three kinds: {sorted(ov)}"
    assert len({ov[k]["dash"] for k in ov}) == len(ov), ov
    assert len({ov[k]["glyph"] for k in ("tp", "fp", "fn")}) == 3 and all(ov[k]["glyph"] for k in ("tp", "fp", "fn")), ov
    # the per-image counters carry an icon too, not only a colour
    cap = page.evaluate("[...document.querySelectorAll('.tile .cap .c')].slice(0, 3).map(e => ({cls: e.className, svg: !!e.querySelector('svg')}))")
    assert cap and all(c["svg"] for c in cap), cap
    # grey-scale screenshot of the legend: the four chips still differ in shape (dash pattern), checked above; keep one for the record
    page.emulate_media(color_scheme="dark")
    page.locator(".gal .legend").screenshot(path=str(SHOTS / "O53_tpfpfn_legend.png"))
    watch.assert_clean()
    ctx.close()


def test_O53_prefers_reduced_motion_is_honoured_in_every_theme(browser, site):
    themes = json.loads((ROOT / "static/themes/index.json").read_text())["themes"]

    def infinite(page):
        return page.evaluate("""() => ({ m: document.documentElement.getAttribute('data-motion'), d3: getComputedStyle(document.documentElement).getPropertyValue('--d3').trim(),
            inf: document.getAnimations().filter(a => a.effect.getComputedTiming().iterations === Infinity && a.playState === 'running')
                   .map(a => (a.animationName || '') + ' ' + (a.effect.pseudoElement || '')) })""")

    # control: without the OS setting at least one theme really animates (otherwise the check below proves nothing)
    ctx = browser.new_context(reduced_motion="no-preference", viewport={"width": 1280, "height": 800})
    page = ctx.new_page()
    ui_login(page, site.url, "minsu", PW)
    seen = {}
    for th in themes:
        page.goto(f"{site.url}/c/{SLUG}/board?theme={th}")
        page.wait_for_selector(".row .c")
        page.wait_for_timeout(300)
        seen[th] = infinite(page)
    assert any(v["inf"] for v in seen.values()), seen
    assert {v["m"] for v in seen.values()} == {"full"}
    ctx.close()
    # OS asks for reduced motion
    ctx = browser.new_context(reduced_motion="reduce", viewport={"width": 1280, "height": 800})
    page = ctx.new_page()
    watch = Watch(page)
    ui_login(page, site.url, "minsu", PW)
    for th in themes:
        page.goto(f"{site.url}/c/{SLUG}/board?theme={th}")
        page.wait_for_selector(".row .c")
        page.wait_for_timeout(300)
        r = infinite(page)
        assert r["m"] == "reduced" and r["inf"] == [], (th, r)
        assert float(r["d3"].rstrip("s")) <= 0.15, (th, r)                             # transitions shortened to ~0.12 s
    watch.assert_clean()
    ctx.close()


def test_O53_prefers_reduced_motion_on_the_tv_board(browser, site, tv_url):
    ctx, page, watch = open_page(browser, site, {}, None, reduced_motion="reduce")
    page.goto(tv_url)
    page.wait_for_selector(".tv .row .c")
    page.wait_for_timeout(800)
    r = page.evaluate("""() => ({ m: document.documentElement.getAttribute('data-motion'),
        inf: document.getAnimations().filter(a => a.effect.getComputedTiming().iterations === Infinity && a.playState === 'running').length })""")
    assert r == {"m": "reduced", "inf": 0}, r
    watch.assert_clean()
    ctx.close()


# ================================================================================================ D-38
def _draw(page, x1=0.03, y1=0.03, x2=0.14, y2=0.16):
    cv = page.locator(".cv canvas")
    box = cv.bounding_box()
    page.mouse.move(box["x"] + x1 * box["width"], box["y"] + y1 * box["height"])
    page.mouse.down()
    page.mouse.move(box["x"] + (x1 + x2) / 2 * box["width"], box["y"] + (y1 + y2) / 2 * box["height"], steps=4)
    page.mouse.move(box["x"] + x2 * box["width"], box["y"] + y2 * box["height"], steps=4)
    page.mouse.up()


def _draft(page, iid):
    raw = page.evaluate(f"localStorage.getItem('chub.draft.{iid}')")
    return json.loads(raw) if raw else None


def _wait_draft(page, iid, n_boxes, timeout=9.0):
    import time
    end = time.time() + timeout
    while time.time() < end:
        d = _draft(page, iid)
        if d and len(d["boxes"]) == n_boxes:
            return d
        time.sleep(0.2)
    raise AssertionError(f"draft with {n_boxes} boxes never reached localStorage: {_draft(page, iid)}")


def test_D38_unsaved_boxes_are_kept_in_localstorage_as_a_draft(browser, site, states):
    iid = 8
    ctx, page, watch = _open_label(browser, site, states, iid)
    n0 = page.locator(".bl li").count()
    assert _draft(page, iid) is None                                                  # nothing unsaved yet, nothing stored
    _draw(page)
    assert page.locator(".bl li").count() == n0 + 1
    d = _wait_draft(page, iid, n0 + 1)                                                # written by the 5-second timer
    assert d["at"] > 0 and all({"k", "x1", "y1", "x2", "y2"} <= set(b) for b in d["boxes"])
    watch.assert_clean()
    ctx.close()


def test_D38_closing_or_reloading_with_unsaved_boxes_asks_first(browser, site, states):
    iid = 9
    ctx, page, watch = _open_label(browser, site, states, iid)
    seen: list[str] = []
    page.on("dialog", lambda d: (seen.append(d.type), d.dismiss()))                   # dismiss = "stay on this page"
    page.reload()                                                                     # clean page: nothing to ask
    page.wait_for_selector(".bl li")
    assert seen == []
    _draw(page)
    n = page.locator(".bl li").count()
    try:
        page.reload()
    except Exception:
        pass                                                                          # navigation was cancelled by the prompt
    page.wait_for_timeout(500)
    assert seen == ["beforeunload"], seen
    assert page.locator(".bl li").count() == n                                        # we stayed: the unsaved box is still there
    assert _draft(page, iid) is not None                                              # and the prompt also flushed the draft
    watch.assert_clean()
    ctx.close()


def test_D38_leaving_the_page_with_unsaved_boxes_asks_first_and_accepting_keeps_the_draft(browser, site, states):
    iid = 13
    ctx, page, watch = _open_label(browser, site, states, iid)
    n0 = page.locator(".bl li").count()
    _draw(page)
    seen: list[str] = []
    page.on("dialog", lambda d: (seen.append(d.type), d.accept()))                    # "Leave" in the browser's prompt
    page.goto(f"{site.url}/signin")                                                   # typing another address / closing the tab ask the same question
    assert seen == ["beforeunload"], seen
    assert _draft(page, iid) is not None and len(_draft(page, iid)["boxes"]) == n0 + 1      # nothing is lost by leaving
    watch.assert_clean()
    ctx.close()


def test_D38_draft_survives_sign_out_and_sign_in_again(browser, site, states):
    iid = 10
    ctx, page, watch = _open_label_own_session(browser, site, iid)
    n0 = page.locator(".bl li").count()
    _draw(page)
    _wait_draft(page, iid, n0 + 1)
    page.on("dialog", lambda d: d.accept())
    assert page.evaluate("fetch('/api/logout', {method: 'POST', headers: {'X-CHUB': '1'}}).then(r => r.status)") == 200
    page.goto(f"{site.url}/signin")
    page.wait_for_selector("#si-user")
    assert _draft(page, iid) is not None                                              # sign-out does not wipe it
    ui_login(page, site.url, *seed_demo.TEACHER)
    page.goto(f"{site.url}/c/{SLUG}/data/label/{iid}")
    page.wait_for_selector(".bl li")
    restore = page.get_by_role("button", name="Restore")
    restore.wait_for()
    assert page.locator(".bl li").count() == n0                                       # the saved version is shown...
    restore.click()
    assert page.locator(".bl li").count() == n0 + 1                                   # ...and the draft puts the new box back
    watch.assert_clean()
    ctx.close()


def test_D38_draft_survives_session_expiry(browser, site, states):
    iid = 11
    ctx, page, watch = _open_label_own_session(browser, site, iid)
    n0 = page.locator(".bl li").count()
    _draw(page)
    _wait_draft(page, iid, n0 + 1)
    ctx.clear_cookies()                                                               # the session is gone (idle expiry looks the same to the page)
    page.on("dialog", lambda d: d.accept())
    page.reload()
    page.wait_for_selector("#si-user")
    ui_login(page, site.url, *seed_demo.TEACHER)
    page.goto(f"{site.url}/c/{SLUG}/data/label/{iid}")
    page.get_by_role("button", name="Restore").wait_for()
    page.get_by_role("button", name="Restore").click()
    assert page.locator(".bl li").count() == n0 + 1
    ctx.close()


def test_D38_save_after_expiry_keeps_the_page_the_boxes_and_the_draft(browser, site, states):
    iid = 12
    ctx, page, watch = _open_label_own_session(browser, site, iid, expect_failed=(f"/api/gt/images/{iid}/labels", "/api/poll"))
    n0 = page.locator(".bl li").count()
    _draw(page)
    _wait_draft(page, iid, n0 + 1)
    _draw(page, 0.2, 0.03, 0.3, 0.16)
    assert page.locator(".bl li").count() == n0 + 2
    ctx.clear_cookies()                                                               # session expires while the teacher is working
    page.keyboard.press("Control+s")                                                  # the save is refused (401)
    page.locator("p.t-err[role=alert]").wait_for()                                    # a message, not a crash or a silent loss
    assert page.locator(".bl li").count() == n0 + 2                                   # nothing was thrown away
    _wait_draft(page, iid, n0 + 2)                                                    # and every box reaches the draft
    watch.assert_clean()                                                              # only the expected 401 on the save
    ctx.close()


