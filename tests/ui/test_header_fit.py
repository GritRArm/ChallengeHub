"""O-59: the top bar fits the screen at every width from 861 px up.

Found by the whole-site crawl (teacher, 1280 px, a group-mode challenge, unread chat): the bar was 1298 px wide, so the whole
page scrolled sideways. With the Groups tab and a Chat badge the bar needs more room than the old breakpoints left (it
overflowed at every width between 861 and about 1210 px).

Run: .venv/bin/python -m pytest -q -p no:cacheprovider tests/ui/test_header_fit.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import seed_demo  # noqa: E402
import teacher_build  # noqa: E402
from conftest_real import ui_login  # noqa: E402


@pytest.fixture(scope="module")
def hub(tmp_path_factory):
    from hub import app as hub_app
    old = hub_app.STATIC_DIR
    hub_app.STATIC_DIR = teacher_build.build(tmp_path_factory.mktemp("hdr"))
    try:
        with seed_demo.start_demo() as d:
            yield d
    finally:
        hub_app.STATIC_DIR = old


def test_O59_top_bar_never_scrolls_the_page_sideways_for_a_group_teacher_with_unread_chat(hub):
    # a student writes in #general: the teacher gets a Chat badge
    s = hub.login("aiko")
    ch = [c for c in s.get("/api/channels").json()["channels"] if c["kind"] == "general"][0]
    assert s.post(f"/api/channels/{ch['id']}/messages", json={"body": "hello everybody"}).status_code in (200, 201)
    from hub import db
    db.set_setting("site_name", "Challenge Hub · Demo school")              # the demo's long name: the brand must give way
    with sync_playwright() as p:
        b = p.chromium.launch()
        for width in (861, 900, 1000, 1100, 1101, 1200, 1241, 1280, 1366):
            ctx = b.new_context(viewport={"width": width, "height": 800})
            page = ctx.new_page()
            ui_login(page, hub.url, *seed_demo.TEACHER)
            page.goto(hub.url + "/c/signs-groups/board")                  # group mode: the Groups tab is there
            page.wait_for_selector("nav.tabs a.tab")
            page.wait_for_selector("[data-testid=chat-badge]", timeout=15000)
            assert page.locator("nav.tabs a.tab", has_text="Groups").count() == 1
            sw, cw = page.evaluate("[document.scrollingElement.scrollWidth, document.scrollingElement.clientWidth]")
            assert sw <= cw, f"{width}px: the page is {sw}px wide"
            ctx.close()
        b.close()
