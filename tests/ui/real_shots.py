"""Screenshots of the REAL hub with seeded data (no mock layer): tests/ui/screens/real_<screen>_<theme>_<width>.png.

Midnight Glass and Ocean, 1280x800 and 390x844. Run: .venv/bin/python tests/ui/real_shots.py [--themes midnight,ocean]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import seed_demo  # noqa: E402
from conftest_real import new_page, ui_login  # noqa: E402

OUT = Path(__file__).parent / "screens"
SIZES = {1280: 800, 390: 844}
SLUG = "fruit-2026"


def shoot(browser, d, name, theme, w, user, path, *, act=None, wait=None, pw=seed_demo.PASSWORD):
    ctx, page, errors = new_page(browser, w, SIZES[w])
    if user:
        ui_login(page, d.url, user, pw)
    page.goto(f"{d.url}{path}{'&' if '?' in path else '?'}theme={theme}")
    if wait:
        page.wait_for_selector(wait, timeout=15000)
    page.wait_for_timeout(700)
    if act:
        act(page)
        page.wait_for_timeout(700)
    page.screenshot(path=str(OUT / f"real_{name}_{theme}_{w}.png"))
    ctx.close()
    return [f"{name}/{theme}/{w}: {e}" for e in errors]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--themes", default="midnight,ocean")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    errs: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        with seed_demo.start_demo(seed=False) as d0:
            for theme in a.themes.split(","):
                for w in SIZES:
                    errs += shoot(browser, d0, "setup", theme, w, None, "/setup", wait="#su-code")
        with seed_demo.start_demo() as d:
            d.teacher.post(f"/api/challenges/{SLUG}/tv-link", json={})
            for theme in a.themes.split(","):
                for w in SIZES:
                    S = lambda name, user, path, **k: errs.extend(shoot(browser, d, name, theme, w, user, path, **k))  # noqa: E731
                    S("signin", None, "/signin", wait="#si-user")
                    S("signup", None, "/signup", wait="#sg-name")
                    S("home_student", "minsu", "/", wait=".kpi")
                    S("home_teacher", seed_demo.TEACHER[0], "/", wait=".item", pw=seed_demo.TEACHER[1])
                    S("board", "minsu", f"/c/{SLUG}/board", wait=".row .c")
                    S("evals", "minsu", f"/c/{SLUG}/evals", wait=".tr")
                    S("eval", "minsu", f"/c/{SLUG}/evals/10", wait=".tile img")
                    S("control", seed_demo.TEACHER[0], f"/c/{SLUG}/control", wait=".f", pw=seed_demo.TEACHER[1],
                      act=lambda pg: pg.fill("#f-interval_min", "20"))
                    S("chat", "minsu", f"/c/{SLUG}/board", wait=".row .c",
                      act=lambda pg: (pg.click("button[aria-label='Chat']") if w >= 1024 and pg.locator(".chat").count() == 0 else None if w >= 1024 else pg.click("nav.bar >> text=Chat"), pg.wait_for_selector(".msg")))
                    S("model", "minsu", f"/c/{SLUG}/model", wait=".br")
                    S("commit_dialog", "minsu", f"/c/{SLUG}/model", wait=".br", act=lambda pg: pg.click(".br:has-text('tiny-model') button.primary"))
                    S("challenge", "minsu", f"/c/{SLUG}", wait=".spec h2")
                    S("challenges", "minsu", "/challenges", wait="a.c")
                    S("group", "minsu", "/c/signs-groups/group", wait=".members")
                    S("kit", "minsu", f"/c/{SLUG}/kit", wait="a[download]")
                    S("account", "minsu", "/settings/gogs", wait=".gl, .done")
                    S("appearance", "minsu", "/settings/appearance", wait=".pv")
                    S("notifications", "minsu", f"/c/{SLUG}/board", wait=".row .c",
                      act=lambda pg: (pg.click("button[aria-label='Notifications']"), pg.wait_for_selector(".notif")))
                    S("tv", None, d.teacher.post(f"/api/challenges/{SLUG}/tv-link", json={}).json()["url"], wait=".tv .row .c") if w == 1280 else None
                # a repo check result needs a job run: do it once per theme at 1280 (desktop) and 390
                for w in SIZES:
                    ctx, page, errors = new_page(browser, w, SIZES[w])
                    ui_login(page, d.url, "priya", seed_demo.PASSWORD)
                    page.goto(f"{d.url}/c/{SLUG}/model?theme={theme}")
                    page.wait_for_selector(".br")
                    page.click(".br:has-text('main') button:has-text('Check repo')")
                    page.wait_for_selector("text=Repo check")
                    d.fake_clock.advance(120)
                    d.drain()
                    page.wait_for_selector(".tile img", timeout=15000)
                    page.wait_for_timeout(1200)
                    page.screenshot(path=str(OUT / f"real_check_{theme}_{w}.png"))
                    errs += [f"check/{theme}/{w}: {e}" for e in errors]
                    ctx.close()
                    # a waiting account with the Gogs steps open
                    ctx, page, errors = new_page(browser, w, SIZES[w])
                    nick = f"Wait{theme[0]}{w}"
                    page.goto(f"{d.url}/signup?theme={theme}")
                    page.fill("#sg-name", "Wait Student"); page.fill("#sg-nick", nick); page.fill("#sg-gogs", f"http://gogs.lan:3000/{nick.lower()}")
                    page.fill("#sg-user", nick.lower()); page.fill("#sg-pw", "Quite-Long-Pass-79"); page.fill("#sg-pw2", "Quite-Long-Pass-79")
                    page.click("button.primary")
                    page.wait_for_selector("#gl-url")
                    page.fill("#gl-url", f"http://gogs.lan:3000/{nick.lower()}")
                    page.click("text=Get my code")
                    page.wait_for_selector("code.big")
                    page.wait_for_timeout(600)
                    page.screenshot(path=str(OUT / f"real_pending_{theme}_{w}.png"))
                    errs += [f"pending/{theme}/{w}: {e}" for e in errors]
                    ctx.close()
        browser.close()
    print("real screenshots in", OUT)
    if errs:
        print("console errors:\n" + "\n".join(errs[:20]))
        sys.exit(1)


if __name__ == "__main__":
    main()
