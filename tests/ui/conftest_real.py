"""Shared helpers for the real-backend UI tests (not a pytest conftest: imported explicitly)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from playwright.sync_api import Browser, Page  # noqa: E402

ALLOWED_NOISE = ("Failed to load resource",)     # deliberate 4xx answers (wrong password, 409...) are logged by Chromium


def new_page(browser: Browser, width: int = 1280, height: int = 800):
    ctx = browser.new_context(viewport={"width": width, "height": height})
    ctx.add_init_script("try { if (!localStorage.getItem('chub.slug')) localStorage.setItem('chub.slug', 'fruit-2026'); } catch (e) {}")
    page = ctx.new_page()
    errors: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and not m.text.startswith(ALLOWED_NOISE) else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    return ctx, page, errors


def ui_login(page: Page, base: str, username: str, password: str) -> None:
    page.goto(base + "/signin")
    page.fill("#si-user", username)
    page.fill("#si-pw", password)
    page.click("button.primary")
    page.wait_for_selector("header.hdr", timeout=15000)


def no_hscroll(page: Page) -> list[int]:
    return page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")


def wait_js(page: Page, expr: str, timeout: float = 10.0) -> None:
    """Poll a JS expression from Python. (Playwright's own wait_for_function evals a string in the page, which the
    hub's content-security policy forbids, and we want to keep that policy on in the tests.)"""
    import time
    end = time.time() + timeout
    while time.time() < end:
        if page.evaluate(expr):
            return
        time.sleep(0.15)
    raise AssertionError(f"timed out waiting for: {expr}")
