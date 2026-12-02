"""P-31 / O-58: the pending page of a student who has just signed up.

Found by the offline rehearsal (all browsers): the "Gogs profile address" field was empty although the student typed the
address at sign-up (the card copied the value before the session arrived), and its hint showed the teacher's admin wording
because a key lived in both text files.

Run: .venv/bin/python -m pytest -q -p no:cacheprovider tests/ui/test_pending_page.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import seed_demo  # noqa: E402
import teacher_build  # noqa: E402
from conftest_real import new_page  # noqa: E402

TEACHER = ("mrpend", "Teach-pend-2026")
URL = "http://192.168.45.220:3000/nina"


@pytest.fixture(scope="module")
def hub(tmp_path_factory):
    from hub import app as hub_app
    old = hub_app.STATIC_DIR
    hub_app.STATIC_DIR = teacher_build.build(tmp_path_factory.mktemp("pend"))
    try:
        with seed_demo.start_demo(seed=False) as d:
            r = httpx.post(d.url + "/api/setup", headers={"X-CHUB": "1"},
                           json={"code": d.setup_code, "username": TEACHER[0], "password": TEACHER[1], "name": "Mr Pend", "nickname": "MrPend"})
            assert r.status_code == 200, r.text
            r = httpx.post(d.url + "/api/signup", headers={"X-CHUB": "1"},
                           json={"username": "nina", "password": seed_demo.PASSWORD, "name": "Nina Park", "nickname": "NinaP",
                                 "role": "student", "gogs_url": URL})
            assert r.status_code == 201, r.text
            yield d
    finally:
        hub_app.STATIC_DIR = old


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def test_P31_pending_page_shows_the_address_typed_at_signup_and_the_student_hint(browser, hub):
    ctx, page, errors = new_page(browser)
    page.goto(hub.url + "/signin")                                        # a waiting account has no header yet
    page.fill("#si-user", "nina")
    page.fill("#si-pw", seed_demo.PASSWORD)
    page.click("button.primary")
    page.wait_for_selector("#gl-url", timeout=15000)
    field = page.locator("#gl-url")
    expect(field).to_have_value(URL)                                      # no second typing
    hint = page.locator("body").inner_text()
    assert "Example: http://192.168.0.10:3000/yourname" in hint           # the student hint, not the admin one (O-58)
    assert "How the hub reaches Gogs" not in hint
    field.fill("http://192.168.45.220:3000/other")                        # what the person types is never overwritten
    page.wait_for_timeout(800)
    expect(field).to_have_value("http://192.168.45.220:3000/other")
    assert errors == []
    ctx.close()
