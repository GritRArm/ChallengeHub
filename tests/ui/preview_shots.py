"""Design-preview screenshots: board, my evals, eval detail, control panel, chat, TV, appearance.

Midnight Glass and one light theme (Ocean) get every screen; the other themes get board + eval detail.
Sizes: 1280x800 and 390x844. Output: tests/ui/screens/<screen>_<theme>_<w>.png (gitignored).
Run: .venv/bin/python tests/ui/preview_shots.py [--themes midnight,ocean] [--screens board,chat]
"""
import argparse
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
from static_server import ROOT, serve  # noqa: E402

OUT = Path(__file__).parent / "screens"
THEMES = json.loads((ROOT / "static/themes/index.json").read_text())["themes"]
SIZES = {1280: 800, 390: 844}
FULL = ["midnight", "ocean"]
Q = "mock=1&static=1"

# screen -> (path, role, selector to wait for, optional action name)
SCREENS = {
    "board": ("/c/fruit-2026/board", "student", ".row .c", None),
    "chart": ("/c/fruit-2026/board?view=chart", "student", ".uplot canvas", None),
    "group": ("/c/fruit-2026/board", "student", ".row .c", "group"),
    "home": ("/", "teacher", ".item", None),
    "evals": ("/c/fruit-2026/evals", "student", ".tr b", None),
    "eval": ("/c/fruit-2026/evals/31", "student", ".tile img", None),
    "gallery": ("/c/fruit-2026/evals/31", "student", ".tile img", "lightbox"),
    "control": ("/c/fruit-2026/control", "teacher", ".f", "dirty"),
    "announce": ("/c/fruit-2026/control", "teacher", ".f", "announce"),
    "chat": ("/c/fruit-2026/board", "student", ".msg", "chat"),
    "tv": ("/tv/fruit-2026", "teacher", ".row .c", None),
    "tv_update": ("/tv/fruit-2026", "teacher", ".row .c", "tv_update"),
    "appearance": ("/settings/appearance", "student", ".pv", None),
}
LIGHT_SET = ["board", "eval"]


def shoot(browser, base, screen, theme, width, out):
    path, role, wait_sel, action = SCREENS[screen]
    sep = "&" if "?" in path else "?"
    ctx = browser.new_context(viewport={"width": width, "height": SIZES[width]}, device_scale_factor=1)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    if action == "chat" and width >= 1024:
        page.add_init_script("localStorage.setItem('chub.chatOpen','1')")
    mode = "&mode=group" if action == "group" else ""
    page.goto(f"{base}{path}{sep}{Q}&role={role}&theme={theme}{mode}", wait_until="networkidle")
    page.wait_for_selector("nav.bar" if action == "chat" and width < 1024 else wait_sel, timeout=8000)
    page.evaluate("document.fonts.ready")
    if action == "chat" and width < 1024:
        page.click("nav.bar >> text=Chat")
        page.wait_for_selector(".msg")
    elif action == "dirty" or action == "announce":
        page.fill("#f-interval_min", "20")
        page.fill("#f-images_per_eval", "24")
        if action == "announce":
            page.click(".savebar button.primary")
            page.click("text=Apply")
            page.wait_for_selector("textarea")
    elif action == "lightbox":
        page.click(".tile >> nth=0")
        page.wait_for_selector(".lb img")
    elif action == "tv_update":
        page.evaluate("window.__chub_mock.finishEval()")
        page.wait_for_timeout(500)
    page.wait_for_timeout(900 if action != "tv_update" else 300)
    page.screenshot(path=str(out / f"{screen}_{theme}_{width}.png"))
    ctx.close()
    return errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--themes", default=",".join(THEMES))
    ap.add_argument("--screens", default="")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    themes = a.themes.split(",")
    only = [s for s in a.screens.split(",") if s]
    n, errs = 0, []
    with serve() as base, sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in themes:
            screens = list(SCREENS) if theme in FULL else LIGHT_SET
            for screen in only or screens:
                for w in SIZES:
                    if screen.startswith("tv") and w == 390:
                        continue
                    errs += [f"{screen}/{theme}/{w}: {e}" for e in shoot(browser, base, screen, theme, w, OUT)]
                    n += 1
        browser.close()
    print(f"{n} screenshots in {OUT}")
    if errs:
        print("console errors:\n" + "\n".join(errs[:20]))
        sys.exit(1)


if __name__ == "__main__":
    main()
