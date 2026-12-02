"""V-15: the Contribute page is the validators' own; a teacher gets no tab and no half-working page.

Found by the whole-site crawl on a fresh hub: the teacher's Validator tools showed a Contribute tab whose page said a red
"Not found." (the photo API is for validators only) above a form that could not work.

Run: .venv/bin/python -m pytest -q -p no:cacheprovider tests/ui/test_validator_contribute.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import seed_demo  # noqa: E402
import teacher_build  # noqa: E402
from conftest_real import new_page, ui_login  # noqa: E402

SLUG = "fruit-2026"


@pytest.fixture(scope="module")
def hub(tmp_path_factory):
    from hub import app as hub_app
    old = hub_app.STATIC_DIR
    hub_app.STATIC_DIR = teacher_build.build(tmp_path_factory.mktemp("contrib"))
    try:
        with seed_demo.start_demo() as d:
            yield d
    finally:
        hub_app.STATIC_DIR = old


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def test_V15_teacher_has_no_contribute_tab_and_its_address_is_not_found(browser, hub):
    ctx, page, errors = new_page(browser)
    ui_login(page, hub.url, *seed_demo.TEACHER)
    page.goto(f"{hub.url}/c/{SLUG}/validate")
    page.wait_for_selector(".seg a.tab")
    tabs = page.eval_on_selector_all(".seg a.tab", "els => els.map(e => e.textContent.trim())")
    assert "Flags" in tabs and "Contribute" not in tabs, tabs
    page.goto(f"{hub.url}/c/{SLUG}/validate/contribute")
    page.wait_for_selector("text=Page not found")
    assert page.locator("text=Not found.").count() == 0
    ctx.close()


def test_V15_validator_still_has_the_contribute_tab_and_page(browser, hub):
    ctx, page, errors = new_page(browser)
    ui_login(page, hub.url, "tariq", seed_demo.PASSWORD)
    page.goto(f"{hub.url}/c/{SLUG}/validate/contribute")
    page.wait_for_selector("text=Drop photos here")
    tabs = page.eval_on_selector_all(".seg a.tab", "els => els.map(e => e.textContent.trim())")
    assert "Contribute" in tabs, tabs
    assert page.locator("text=Not found.").count() == 0
    assert errors == []
    ctx.close()
