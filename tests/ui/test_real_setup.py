"""First start of an empty hub: setup code -> first teacher -> home -> sign out -> sign in. Real backend."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import seed_demo  # noqa: E402
from conftest_real import new_page, ui_login  # noqa: E402


def test_setup_then_sign_in():
    if not (seed_demo.ROOT / "static/index.html").exists():
        pytest.skip("run `npm run build` in web/ first")
    with seed_demo.start_demo(seed=False) as d, sync_playwright() as p:
        b = p.chromium.launch()
        ctx, page, errors = new_page(b)
        page.goto(d.url + "/")
        page.wait_for_selector("#su-code")                               # an empty hub sends everyone to /setup
        assert page.url.endswith("/setup")
        page.fill("#su-code", "WRONG-CODE-000000")
        page.fill("#su-name", "Ms Reyes"); page.fill("#su-nick", "MsReyes"); page.fill("#su-user", "teacher1")
        page.fill("#su-pw", "Correct-Horse-9")
        page.click("button.primary")
        page.wait_for_selector(".banner[role=alert]")                    # wrong code: a plain message
        page.fill("#su-code", d.setup_code)
        page.click("button.primary")
        page.wait_for_selector("header.hdr", timeout=15000)
        assert page.url.rstrip("/") == d.url
        page.click(".hdr .avbtn")
        page.click("text=Sign out")
        page.wait_for_selector("#si-user")
        ui_login(page, d.url, "teacher1", "Correct-Horse-9")
        assert errors == []
        ctx.close()
        b.close()
