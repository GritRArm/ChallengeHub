#!/usr/bin/env python
"""Screenshots for the Challenge Hub manuals, screens-2: sections A (first start, accounts), C (Gogs),
G (student, validator), H (chat), I (terminal, Windows).  Re-runnable.

    cd /home/ubuntu/challenge_hub
    .venv/bin/python docs/manuals/tools/pictures/student_shots.py            # all sections
    .venv/bin/python docs/manuals/tools/pictures/student_shots.py A G        # some sections

What it starts (all stopped again by PID at the end):
  * a fresh hub on 127.0.0.1:8095 with a throw-away Gogs 0.14.4 container (tests/e2e/gogs_dev.py)   -> A, C
  * a COPY of the demo data (/home/ubuntu/challenge_hub_demo, read only) served on 127.0.0.1:8099    -> A themes, G, H
Section I only draws text (real output of logs and `chub` read-only commands) as a terminal window.
Passwords are read from the copy's DEMO-ACCOUNTS.txt at run time and never written anywhere.
Output: docs/manuals/assets/screens/<name>.png  (desktop 1440x900 scale 1; phone 390x844 scale 2).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OUT = ROOT / "docs/manuals/assets/screens"
PY = str(ROOT / ".venv/bin/python")
DEMO_SRC = Path("/home/ubuntu/challenge_hub_demo")
FRESH_PORT, DEMO_PORT = 8095, 8099
WORK = Path(os.environ.get("CHUB_SHOTS_WORK") or tempfile.mkdtemp(prefix="chub-shots2-"))
EX_PASS = "Example-Pass-2468"           # for accounts made on the throw-away fresh hub (never a real password)
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests/e2e"))

from playwright.sync_api import sync_playwright  # noqa: E402

PIDS: list[int] = []
MANIFEST: dict[str, dict] = {}
DESK = dict(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
PHONE = dict(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)


def log(*a):
    print(*a, flush=True)


def note(name: str, shows: str, how: str):
    MANIFEST[name + ".png"] = {"shows": shows, "how": how}


# ------------------------------------------------------------------------------------------- processes
def start_hub(data: Path, port: int, demo: bool = False) -> int:
    cmd = [PY, "-m", "hub", "--data", str(data)] + (["demo", "--port", str(port)] if demo else ["serve"])
    lf = open(WORK / f"hub-{port}.log", "w")
    p = subprocess.Popen(cmd, cwd=ROOT, stdout=lf, stderr=subprocess.STDOUT, start_new_session=True)
    PIDS.append(p.pid)
    import urllib.request
    for _ in range(150):
        try:
            if urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1).status == 200:
                log(f"hub on {port}, pid {p.pid}")
                return p.pid
        except Exception:
            time.sleep(0.4)
    raise RuntimeError(f"hub on {port} did not start; see {WORK}/hub-{port}.log")


def stop_all():
    for pid in PIDS:
        try:
            os.killpg(pid, signal.SIGTERM)          # the hub was started in its own process group
        except ProcessLookupError:
            pass
    time.sleep(1.5)
    for pid in PIDS:
        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    PIDS.clear()


def make_demo_copy() -> Path:
    """Copy of the demo data folder; the live database is read with SQLite's own backup API."""
    dst = WORK / "demo-copy"
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(DEMO_SRC, dst, ignore=shutil.ignore_patterns("hub.sqlite*", "logs", "backups", "certs"))
    src = sqlite3.connect(f"file:{DEMO_SRC / 'hub.sqlite'}?mode=ro", uri=True, timeout=30)
    out = sqlite3.connect(dst / "hub.sqlite")
    src.backup(out)
    out.close(); src.close()
    cfg = (dst / "config.toml").read_text()
    cfg = re.sub(r'^host = "[^"]*"', 'host = "127.0.0.1"', cfg, count=1, flags=re.M)      # first one = [server]
    cfg = re.sub(r"^port = \d+", f"port = {DEMO_PORT}", cfg, count=1, flags=re.M)
    (dst / "config.toml").write_text(cfg)
    return dst


def demo_accounts(d: Path) -> dict:
    """Parse DEMO-ACCOUNTS.txt: teacher, validator password, student password. Kept in memory only."""
    t = (d / "DEMO-ACCOUNTS.txt").read_text()
    teacher = re.search(r"Teacher:\s+(\w+)\s*/\s*(\S+)", t)
    val = re.search(r"Validators:.*?/\s*(\S+)", t)
    return {"teacher": (teacher.group(1), teacher.group(2)), "pw": val.group(1)}


# ------------------------------------------------------------------------------------------- browser helpers
def ctx_page(browser, kind="desk", slug="fruit-2026"):
    ctx = browser.new_context(**(DESK if kind == "desk" else PHONE))
    ctx.add_init_script(f"try {{ if (!localStorage.getItem('chub.slug')) localStorage.setItem('chub.slug', '{slug}'); }} catch (e) {{}}")
    page = ctx.new_page()
    return ctx, page


def signin(page, base, user, pw, wait="header.hdr"):
    page.goto(base + "/signin")
    page.fill("#si-user", user)
    page.fill("#si-pw", pw)
    page.click("button.primary")
    if wait:
        page.wait_for_selector(wait, timeout=20000)


def shot(page, name, shows, how, full=False, settle=700, clip=None):
    page.wait_for_timeout(settle)
    page.screenshot(path=str(OUT / f"{name}.png"), full_page=full, clip=clip)
    note(name, shows, how)
    log("  shot", name)


def api(base):
    import httpx
    return httpx.Client(base_url=base, headers={"X-CHUB": "1"}, timeout=30)


# =============================================================================================== A
def section_A(browser):
    log("== A: fresh hub + Gogs")
    from gogs_dev import GogsDev
    g = GogsDev().start()
    try:
        bot = g.create_user("challenge-bot")
        nina = g.create_user("nina")
        F = WORK / "fresh"
        from hub import config
        cfg = config.load(F)
        config.set_value(cfg, "server", "host", "127.0.0.1")
        config.set_value(cfg, "server", "port", FRESH_PORT)
        config.set_value(cfg, "gogs", "base_url", g.base_url)
        config.set_value(cfg, "gogs", "bot_token", bot.token)
        start_hub(F, FRESH_PORT)
        base = f"http://127.0.0.1:{FRESH_PORT}"
        code = (F / "SETUP_CODE.txt").read_text().strip().splitlines()[-1].strip()
        _A_run(browser, g, base, code, nina)
        _A_demo(browser)
    finally:
        g.stop()


def _A_run(browser, g, base, code, nina):
    how_fresh = "fresh hub (python -m hub serve), default theme"
    # ---- first start
    ctx, page = ctx_page(browser)
    page.goto(base + "/setup")
    page.wait_for_selector("#su-code")
    for sel, val in (("#su-name", "Ana Rivera"), ("#su-nick", "MsRivera"), ("#su-user", "teacher1"), ("#su-pw", EX_PASS)):
        page.fill(sel, val)
    page.fill("#su-code", code)
    shot(page, "auth-setup", "first-start page: setup code, name, nickname, user name, password", how_fresh + "; fields filled with example values")
    page.fill("#su-code", "AAAAAA-BBBBBB-CCCCCC")
    page.click("button.primary")
    page.wait_for_selector("[role=alert]")
    shot(page, "auth-setup-wrong-code", "first-start page after a wrong setup code", how_fresh + "; wrong code submitted")
    page.fill("#su-code", code)
    page.click("button.primary")
    page.wait_for_selector("header.hdr", timeout=20000)
    ctx.close()
    # ---- teacher prepares classes and people through the API
    t = api(base)
    r = t.post("/api/login", json={"username": "teacher1", "password": EX_PASS}); assert r.status_code == 200, r.text
    for c in ({"cohort": 2026, "name": "10A"}, {"cohort": 2026, "name": "10B"}):
        assert t.post("/api/classes", json=c).status_code in (200, 201)

    def make(username, nick, name, gogs_user):
        s = api(base)
        r = s.post("/api/signup", json={"username": username, "password": EX_PASS, "name": name, "nickname": nick,
                                        "role": "student", "gogs_url": f"{g.base_url}/{gogs_user}"})
        assert r.status_code == 201, r.text
        return r.json()["user"]["id"]
    dana = make("dana", "Dana", "Dana Okafor", "dana")
    assert t.post(f"/api/users/{dana}/approve", json={}).status_code == 200
    # ---- sign-in
    ctx, page = ctx_page(browser)
    page.goto(base + "/signin")
    page.wait_for_selector("#si-user")
    shot(page, "auth-signin", "sign-in page", how_fresh)
    page.fill("#si-user", "teacher1"); page.fill("#si-pw", "Wrong-Pass-1357")
    page.click("button.primary")
    page.wait_for_selector("[role=alert]")
    shot(page, "auth-signin-wrong", "sign-in after a wrong password", how_fresh + "; one wrong password")
    # throttled: 5 wrong tries from this computer on one account, the 6th is refused
    a = api(base)
    for _ in range(5):
        a.post("/api/login", json={"username": "dana", "password": "Wrong-Pass-0000"})
    page.fill("#si-user", "dana"); page.fill("#si-pw", "Wrong-Pass-0001")
    page.click("button.primary")
    page.wait_for_selector("[role=alert]")
    shot(page, "auth-signin-throttled", "sign-in refused after too many wrong tries on one account", how_fresh + "; 6 wrong tries on account 'dana' (5 by API, the 6th in the browser)")
    ctx.close()
    # ---- sign-up
    ctx, page = ctx_page(browser)
    page.goto(base + "/signup")
    page.wait_for_selector("#sg-name")
    page.wait_for_timeout(500)
    page.select_option("#sg-class", index=1)
    shot(page, "auth-signup", "sign-up form, empty (class list filled)", how_fresh + "; two classes made by the teacher", full=True)
    page.fill("#sg-name", "Kai Lindqvist"); page.fill("#sg-nick", "Kai")
    page.fill("#sg-gogs", "kai at the school gogs")
    page.fill("#sg-user", "Kai L"); page.fill("#sg-pw", "short"); page.fill("#sg-pw2", "short")
    page.click("button.primary")
    page.wait_for_selector("[role=alert]")
    shot(page, "auth-signup-errors", "sign-up with invalid values: the message above the button", how_fresh + "; invalid user name / Gogs address / short password submitted", full=True)
    ctx.close()
    # ---- a student signs up and links Gogs while waiting (real Gogs 0.14.4)
    ctx, page = ctx_page(browser)
    page.goto(base + "/signup")
    page.wait_for_selector("#sg-name")
    page.wait_for_timeout(400)
    page.fill("#sg-name", "Nina Park"); page.fill("#sg-nick", "NinaP")
    page.select_option("#sg-class", index=1)
    page.fill("#sg-gogs", f"{g.base_url}/nina")
    page.fill("#sg-user", "nina"); page.fill("#sg-pw", EX_PASS); page.fill("#sg-pw2", EX_PASS)
    page.click("button.primary")
    page.wait_for_selector("#gl-url", timeout=20000)
    shot(page, "auth-pending", "'Waiting for approval' with the three Gogs steps (before Get my code)", how_fresh + "; student signed up in the browser, real Gogs", full=True)
    page.click("text=Get my code")
    page.wait_for_selector("code.big")
    vcode = page.inner_text("code.big").strip()
    shot(page, "auth-pending-code", "the same after Get my code: the .verify file name and the code", how_fresh + "; code issued by the real hub", full=True)
    g.create_repo(nina, "tv-verify")
    g.push(nina, "tv-verify", {".verify": vcode + "\n"})
    page.click("button:has-text('Verify now')")
    page.wait_for_selector("text=Gogs account verified", timeout=20000)
    shot(page, "auth-pending-verified", "Gogs verified while the account still waits for approval", how_fresh + "; .verify pushed to repo tv-verify in the Gogs container", full=True)
    ctx.close()
    ninaid = next(u["id"] for u in t.get("/api/users?status=pending").json()["users"] if u["username"] == "nina")
    # ---- rejected sign-up
    rex = make("rex", "Rex", "Rex F", "rex")
    assert t.post(f"/api/users/{rex}/reject", json={"reason": "Please write your full name as it is on the class list."}).status_code == 200
    ctx, page = ctx_page(browser)
    signin(page, base, "rex", EX_PASS, wait="text=Please write your full name")
    shot(page, "auth-rejected", "a rejected sign-up: the teacher's reason and 'Fix the details and apply again'", how_fresh + "; teacher rejected with a reason (API), student signed in", full=True)
    ctx.close()
    # ---- forced password change after a reset
    ben = make("ben", "Ben", "Ben Adler", "ben")
    assert t.post(f"/api/users/{ben}/approve", json={}).status_code == 200
    temp = t.post(f"/api/users/{ben}/reset-password", json={}).json()["temp_password"]
    ctx, page = ctx_page(browser)
    signin(page, base, "ben", temp, wait="#pw-old")
    page.fill("#pw-old", temp)
    shot(page, "auth-change-password", "forced password change after the teacher reset the password", how_fresh + "; teacher reset the password (API), student signed in with the temporary one", full=True)
    ctx.close()
    # ---- Settings > Gogs account (a student whose Gogs is verified)
    assert t.post(f"/api/users/{ninaid}/approve", json={}).status_code == 200
    ctx, page = ctx_page(browser)
    signin(page, base, "nina", EX_PASS)
    page.goto(base + "/settings/gogs")
    page.wait_for_selector("text=Gogs account verified")
    shot(page, "account-gogs", "Settings > Gogs account of a student whose Gogs is verified", how_fresh + "; student 'nina' approved by the teacher")
    ctx.close()


def _A_demo(browser):
    """Account menu, Appearance page and the board in four themes: the demo copy has a board with history."""
    log("== A (demo copy): menu, appearance, themes")
    base, acc = demo_ready()
    how = "demo copy (python -m hub demo)"
    ctx, page = as_user(browser, base, acc, "amara")
    page.goto(base + "/c/fruit-2026/board")
    page.wait_for_selector(".row .c", timeout=20000)
    page.click(".hdr .avbtn")
    page.wait_for_timeout(500)
    shot(page, "user-menu", "the account menu opened from the avatar, top right", how + "; student amara, default theme, on the board", settle=300)
    page.keyboard.press("Escape")
    page.goto(base + "/settings/appearance")
    page.wait_for_selector(".pv")
    shot(page, "appearance", "Settings > Appearance: theme gallery, accent, density, text size, motion", how + "; student amara, default theme (Midnight Glass)", full=True, settle=1000)
    for tid, label in (("aurora", "Aurora"), ("carbon", "Carbon"), ("paper", "Paper"), ("projector", "Projector")):
        page.goto(base + "/settings/appearance")
        page.wait_for_selector(".pv")
        page.click(f".tc[aria-label='{label}']")
        page.wait_for_timeout(900)
        page.goto(base + "/c/fruit-2026/board")
        page.wait_for_selector(".row .c", timeout=20000)
        got = page.evaluate("document.documentElement.getAttribute('data-theme')")
        assert got == tid, (got, tid)
        shot(page, f"theme-{tid}", f"the board in the {label} theme", how + f"; student amara, theme {label} chosen on Settings > Appearance", settle=1200)
    ctx.close()


# =============================================================================================== C
GOGS_COPY = {   # real screenshots of a Gogs 0.14.4 container made earlier for the product preview (static/preview/gogs)
    "g1-sign-in": ("gogs-signin", "Gogs sign-in page (token step 1)"),
    "g2-your-settings": ("gogs-your-settings", "Gogs: the account menu, Your Settings (token step 2)"),
    "g3-applications": ("gogs-applications", "Gogs: Settings > Applications (token step 3)"),
    "g4-generate-new-token": ("gogs-generate-token", "Gogs: Generate New Token (token step 4)"),
    "g5-token-name": ("gogs-token-name", "Gogs: the token name field (token step 5)"),
    "g6-copy-token": ("gogs-token-shown", "Gogs: the token shown once, to copy (token step 6; token of a throw-away container)"),
    "it-1-create-account": ("gogs-it-create-account", "Gogs Admin Panel > Create New Account (challenge-bot)"),
}
GOGS_VIEW = dict(viewport={"width": 1180, "height": 700}, device_scale_factor=1)
RING = "outline:3px solid #f5a623 !important; outline-offset:3px; border-radius:6px;"


def _ring(page, selector):
    page.evaluate("([s, css]) => { const e = document.querySelector(s); if (e) e.setAttribute('style', (e.getAttribute('style')||'') + ';' + css); }", [selector, RING])


def section_C(browser):
    log("== C: Gogs")
    for src, (dst, what) in GOGS_COPY.items():
        shutil.copyfile(ROOT / "static/preview/gogs" / f"{src}.png", OUT / f"{dst}.png")
        note(dst, what, f"copied from static/preview/gogs/{src}.png (real screenshot of the Gogs 0.14.4 container, 1180x700)")
    from gogs_dev import GogsDev
    g = GogsDev().start()
    try:
        bot = g.create_user("challenge-bot")
        nina = g.create_user("nina")
        ctx = browser.new_context(**GOGS_VIEW)
        page = ctx.new_page()

        def gogs_login(user):
            page.goto(g.base_url + "/user/login")
            page.fill("input[name=user_name]", user.name)
            page.fill("input[name=password]", user.password)
            page.click("form button.green, form .ui.green.button")
            page.wait_for_load_state()
        gogs_login(nina)
        # a student creates the repository of the challenge
        page.goto(g.base_url + "/repo/create")
        page.fill("input[name=repo_name]", "tv-fruit-2026")
        page.fill("textarea[name=description]", "My YOLO model for Fruit Detect 2026")
        if not page.evaluate("document.querySelector('input[name=private]').checked"):
            page.click("text=This repository is >> nth=0")          # the Semantic UI checkbox: click its label
        _ring(page, "form .ui.green.button, form button.green")
        shot(page, "gogs-new-repo", "Gogs: a student creating a repository (name, Private ticked)", "Gogs 0.14.4 container (tests/e2e/gogs_dev.py), signed in as a student, form filled, nothing submitted; button ringed; full page", settle=300, full=True)
        page.click("form .ui.green.button, form button.green")
        page.wait_for_load_state()
        # the .verify file in tv-verify
        g.create_repo(nina, "tv-verify")
        g.push(nina, "tv-verify", {".verify": "CHUB-E5MG-K42K\n"})
        page.goto(g.base_url + "/nina/tv-verify/src/master/.verify")
        page.wait_for_load_state()
        shot(page, "gogs-verify-file", "Gogs: the .verify file in the tv-verify repo (the code is an example)", "Gogs 0.14.4 container; .verify pushed with the example code CHUB-E5MG-K42K", settle=300)
        # the bot as a Read collaborator of the private repo
        page.goto(g.base_url + "/nina/tv-fruit-2026/settings/collaboration")
        page.wait_for_load_state()
        g.add_collaborator(nina, "nina", "tv-fruit-2026", "challenge-bot", "read")
        page.reload()
        page.wait_for_load_state()
        shot(page, "gogs-collaborator", "Gogs: Settings > Collaboration of the private repo with challenge-bot as a Read collaborator", "Gogs 0.14.4 container; collaborator added with Read permission (API call with the student's token)", settle=300)
        ctx.close()
    finally:
        g.stop()


# =============================================================================================== demo copy
def demo_up():
    d = make_demo_copy()
    start_hub(d, DEMO_PORT, demo=True)
    return d, f"http://127.0.0.1:{DEMO_PORT}", demo_accounts(d)


_DEMO: dict = {}


def demo_ready():
    if not _DEMO:
        d, base, acc = demo_up()
        _DEMO.update(d=d, base=base, acc=acc)
    return _DEMO["base"], _DEMO["acc"]


def as_user(browser, base, acc, user, kind="desk"):
    ctx, page = ctx_page(browser, kind)
    pw = acc["teacher"][1] if user == acc["teacher"][0] else acc["pw"]
    signin(page, base, user, pw)
    return ctx, page


# =============================================================================================== G
def section_G(browser):
    log("== G: student and validator (demo copy)")
    base, acc = demo_ready()
    how = "demo copy (python -m hub demo), default theme"
    SL = "/c/fruit-2026"
    # ---- student 'kenji'
    ctx, page = as_user(browser, base, acc, "kenji")
    page.wait_for_selector(".card, .kpi, h1", timeout=15000)
    shot(page, "home-student", "student Home: next eval, rank, score, counted evals, latest evals, leaders", how + "; student kenji", settle=1500)
    page.goto(base + "/challenges")
    page.wait_for_selector("a.c")
    shot(page, "challenges", "the challenge list", how + "; student kenji")
    page.goto(base + SL + "/kit")
    page.wait_for_selector("a[download]")
    shot(page, "kit", "the student kit page", how + "; student kenji")
    page.goto(base + SL + "/model")
    page.wait_for_selector(".br")
    shot(page, "model-page", "My model: active model, branches with Check repo and Commit, commit history", how + "; student kenji")
    page.click(".br:has-text('master') button:has-text('Check repo')")
    page.wait_for_selector("text=Your repo passes", timeout=30000)
    page.wait_for_selector(".tile img")
    page.wait_for_timeout(1500)
    shot(page, "model-check", "the repo check result: the files, the checks and the sample images", how + "; Check repo on branch master of kenji", full=True)
    page.goto(base + SL + "/model")
    page.wait_for_selector(".br")
    page.click(".br:has-text('improved') button.primary")
    page.wait_for_selector(".modal")
    shot(page, "x-model-commit-confirm", "the commit dialog before sending: branch, commit id, message, commits left today", how + "; branch 'improved'", settle=300)
    page.click(".modal button.primary")
    shot(page, "model-commit-dialog", "the commit dialog following the steps (requested, fetching, checking, test start-up, active)", how + "; screenshot taken right after Commit was confirmed", settle=150)
    page.wait_for_selector("text=Your model is active", timeout=40000)
    shot(page, "model-commit-active", "the commit dialog: 'Your model is active'", how + "; branch 'improved'", settle=300)
    page.click(".modal button.primary")
    page.wait_for_selector(".br")
    page.click(".br:has-text('broken') button.primary")
    page.wait_for_selector(".modal")
    page.click(".modal button.primary")
    page.wait_for_selector("text=This commit was not accepted", timeout=40000)
    shot(page, "model-commit-rejected", "a rejected commit with its reason in plain words", how + "; branch 'broken' (its miner raises an error at start-up)", settle=300)
    ctx.close()
    # ---- a student who has not joined
    ctx, page = as_user(browser, base, acc, "ben")
    page.goto(base + SL)
    page.wait_for_selector("text=You have not joined yet")
    shot(page, "challenge-page", "a challenge page before joining: Join, the rules, classes", how + "; student ben (not joined)", full=True)
    ctx.close()
    # ---- group page (group-mode challenge)
    ctx, page = as_user(browser, base, acc, "felix")
    page.goto(base + "/c/team-vision/group")
    page.wait_for_selector(".members")
    shot(page, "group-page", "the student's group page: members, leader badge, Make leader, Gogs organization link", how + "; student felix, leader of group Foxes in 'Team Vision Cup'", full=True)
    ctx.close()
    # ---- validator 'hana'
    ctx, page = as_user(browser, base, acc, "hana")
    page.wait_for_selector("text=Validator desk", timeout=15000)
    shot(page, "home-validator", "validator desk: the five tools, next eval, leaders", how + "; validator hana", settle=1500)
    page.goto(base + SL + "/validate")
    page.wait_for_selector(".pk")
    page.click(".pk:has-text('Minsu')")
    page.wait_for_selector(".chip.file")
    page.click(".chip.file:has-text('miner.py') >> nth=0")
    page.wait_for_selector("pre, .code, .cv", timeout=10000)
    shot(page, "val-code", "Validator Code: an entrant's commits and miner.py with line numbers", how + "; validator hana, entrant Minsu, miner.py opened")
    page.goto(base + SL + "/validate/flags")
    page.wait_for_selector("text=Copied code")
    shot(page, "val-flags", "Validator Flags: open flags (copied code, seen elsewhere) and Raise a flag", how + "; validator hana")
    page.goto(base + SL + "/validate/notes")
    page.wait_for_selector("select")
    page.select_option("select", label=page.eval_on_selector("select", "s => [...s.options].find(o => o.text.includes('Zoe')).text"))
    page.wait_for_selector("text=too slow", timeout=10000)
    shot(page, "val-notes", "Validator Mentor notes: notes already written for one entrant and the box for a new one", how + "; validator hana, entrant Zoe (a note by the teacher)")
    page.goto(base + SL + "/validate/rerun")
    page.wait_for_selector("button:has-text('Re-run')")
    page.click("button:has-text('Re-run') >> nth=0")
    page.wait_for_timeout(6000)
    shot(page, "val-rerun", "Validator Audit re-run: stored results with Re-run buttons and the outcome of one re-run", how + "; validator hana, first Re-run clicked", settle=500)
    page.goto(base + SL + "/validate/contribute")
    page.wait_for_selector("text=My contributions")
    shot(page, "val-contribute", "Validator Contribute photos: consent box, drop area, My contributions", how + "; validator hana")
    ctx.close()


# =============================================================================================== H
def section_H(browser):
    log("== H: chat (demo copy)")
    base, acc = demo_ready()
    how = "demo copy (python -m hub demo), default theme"
    mock = ROOT / "web/public/mock"
    ctx, page = as_user(browser, base, acc, "aiko")
    page.goto(base + "/chat")
    page.wait_for_selector(".chat .composer textarea")
    page.click(".chan:has-text('general')")
    page.wait_for_timeout(1200)
    shot(page, "chat", "the chat page: channels on the left, messages, people on the right", how + "; student aiko, channel #general", settle=800)
    # a message with two photos (demo pictures)
    page.set_input_files("input[data-testid=photo-input]", [str(mock / "scene-02.jpg"), str(mock / "scene-05.jpg")])
    page.wait_for_selector("[data-testid=photo-tray] li", timeout=10000)
    page.wait_for_timeout(1500)
    page.fill(".chat textarea", "Here are two photos of my test table, the banana is hidden in the left one.")
    page.keyboard.press("Enter")
    page.wait_for_selector(".msg .pb", timeout=20000)
    page.wait_for_timeout(1500)
    shot(page, "x-chat-photo-message", "a chat message with two photos", how + "; student aiko sent two demo pictures", settle=300)
    page.click(".msg .pb >> nth=-2")
    page.wait_for_selector("[role=dialog] img", timeout=10000)
    shot(page, "chat-photo", "the photo viewer over a chat message with photos (previous / next, open full picture, close)", how + "; student aiko, first photo clicked", settle=800)
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    # emoji picker
    page.click(".composer button[aria-label='Emoji']")
    page.wait_for_selector("[role=dialog].picker, .picker")
    shot(page, "chat-emoji", "the emoji picker next to the message box (search, categories)", how + "; student aiko", settle=500)
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    # search with Ctrl+K
    page.click(".chat textarea")
    page.keyboard.press("Control+k")
    page.wait_for_selector(".sp input")
    page.keyboard.type("model")
    page.wait_for_selector("#sp-list li, .res li", timeout=10000)
    shot(page, "chat-search", "message search opened with Ctrl+K, with results", how + "; student aiko, search word 'model'", settle=800)
    ctx.close()
    # phone
    ctx, page = as_user(browser, base, acc, "aiko", kind="phone")
    page.goto(base + "/chat")
    page.wait_for_selector(".chat .composer textarea")
    page.wait_for_timeout(1500)
    shot(page, "chat-phone", "chat on a phone (390 x 844, scale 2)", how + "; student aiko, phone viewport", settle=500)
    ctx.close()
    # teacher
    ctx, page = as_user(browser, base, acc, acc["teacher"][0])
    page.goto(base + "/chat")
    page.wait_for_selector(".chat .composer textarea")
    page.click(".chan:has-text('general')")
    page.wait_for_timeout(1200)
    msg = page.locator(".msg:has(.meta b:text-is('Kenji'))").first
    msg.scroll_into_view_if_needed()
    msg.hover()
    msg.locator(".tools .tool").first.wait_for(state="visible", timeout=5000)
    shot(page, "chat-moderation", "teacher tools on a message (react, reply, pin, history, mute author, delete)", how + "; teacher, mouse over a student's message", settle=500)
    page.mouse.move(5, 5)
    page.click("[data-testid=chat-mod]")
    page.wait_for_timeout(500)
    shot(page, "chat-channel-tools", "the shield menu of a channel: lock, slow mode, muted list", how + "; teacher, shield button of #general clicked", settle=300)
    ctx.close()


# =============================================================================================== I
import html as _html

TERM_CSS = """
body{margin:0;background:#cfd3d8;font-family:'DejaVu Sans',sans-serif}
.wrap{padding:18px;display:inline-block}
.win{width:%(w)spx;border-radius:9px;overflow:hidden;box-shadow:0 8px 28px rgba(0,0,0,.35);background:%(bg)s}
.bar{height:34px;background:%(bar)s;color:%(barfg)s;font-size:13px;display:flex;align-items:center;padding:0 12px;gap:8px}
.dots i{display:inline-block;width:12px;height:12px;border-radius:50%%;margin-right:6px}
.bar .t{flex:1;text-align:center;margin-right:48px}
pre{margin:0;padding:12px 16px 16px;font:15px/1.4 'DejaVu Sans Mono',monospace;color:%(fg)s;white-space:pre-wrap;word-break:break-word}
.pass{color:%(pass)s}.warn{color:%(warn)s}.fail{color:%(fail)s}.cyan{color:%(cyan)s}.yel{color:%(warn)s}.prompt{color:%(prompt)s;font-weight:bold}
"""
THEMES = {
    "linux": dict(bg="#2b0a22", bar="#3d3d3d", barfg="#ddd", fg="#eeeeee", pass_="#eeeeee", warn="#eeeeee", fail="#eeeeee", cyan="#eeeeee", prompt="#8ae234"),
    "win": dict(bg="#0c0c0c", bar="#ffffff", barfg="#222", fg="#cccccc", pass_="#13a10e", warn="#c19c00", fail="#e74856", cyan="#3a96dd", prompt="#cccccc"),
}


def term_html(lines, title, theme, width=1080):
    t = THEMES[theme]
    css = TERM_CSS % {"w": width, "bg": t["bg"], "bar": t["bar"], "barfg": t["barfg"], "fg": t["fg"], "pass": t["pass_"],
                      "warn": t["warn"], "fail": t["fail"], "cyan": t["cyan"], "prompt": t["prompt"]}
    body = []
    for text, cls in lines:
        e = _html.escape(text)
        body.append(f'<span class="{cls}">{e}</span>' if cls else e)
    dots = "" if theme == "win" else '<span class="dots"><i style="background:#ff5f56"></i><i style="background:#ffbd2e"></i><i style="background:#27c93f"></i></span>'
    return (f"<!doctype html><meta charset=utf-8><style>{css}</style><div class=wrap><div class=win>"
            f'<div class=bar>{dots}<span class=t>{_html.escape(title)}</span></div><pre>' + "\n".join(body) + "</pre></div></div>")


def render_term(browser, name, lines, title, theme, shows, how, width=1080):
    page = browser.new_page(viewport={"width": width + 60, "height": 600}, device_scale_factor=2)
    page.set_content(term_html(lines, title, theme, width))
    page.wait_for_timeout(300)
    page.locator(".win").screenshot(path=str(OUT / f"{name}.png"))
    page.close()
    note(name, shows, how)
    log("  shot", name)


def _plain(text, prompt=None):
    out = []
    if prompt:
        out.append((prompt, "prompt"))
    out += [(ln, "") for ln in text.rstrip("\n").split("\n")]
    return out


def _mask_codes(text):
    return re.sub(r"\b[0-9A-F]{6}-[0-9A-F]{6}-[0-9A-F]{6}\b", "XXXXXX-XXXXXX-XXXXXX", text)


def _docker_chub(cmd, timeout=300):
    r = subprocess.run(["docker", "exec", "chub-lan-hub", "bash", "-lc", f"chub {cmd}"], capture_output=True, text=True, timeout=timeout)
    return (r.stdout + r.stderr).rstrip("\n")


def _wcolor(text):
    """Colour a line of the Windows installer the way Write-Pass / Write-Warn2 / Write-Fail2 / Write-Step do."""
    st = text.lstrip()
    if st.startswith("PASS"): return (text, "pass")
    if st.startswith("WARN"): return (text, "warn")
    if st.startswith("FAIL"): return (text, "fail")
    if st.startswith("== ") or st.startswith("Challenge Hub selftest") or st.startswith("====="): return (text, "cyan")
    if st.startswith("What to do:") : return (text, "warn")
    return (text, "")


def section_I(browser):
    log("== I: terminal and Windows pictures")
    rh = Path("/var/tmp/chub-rehearsal")
    how_lin = "real text drawn as a terminal window (plain text, no colours added)"
    inst = _mask_codes((rh / "install.log").read_text())
    render_term(browser, "term-install-linux", _plain(inst, "root@hubpc:/media/usb/ChallengeHub-0.1.0-dev/linux# bash install.sh"),
                "root@hubpc: /media/usb/ChallengeHub-0.1.0-dev/linux", "linux",
                "install.sh output on a computer without a hub: five steps, all PASS, the web address and the setup code",
                how_lin + "; text = /var/tmp/chub-rehearsal/install.log (first install of the offline rehearsal), unchanged except the one-time setup code, "
                "which is shown as XXXXXX-XXXXXX-XXXXXX; the prompt line is added")
    ref = (rh / "repair2.log").read_text()
    render_term(browser, "term-install-refused", _plain(ref, "root@hubpc:/media/usb/ChallengeHub-0.1.0-dev/linux# bash install.sh"),
                "root@hubpc: /media/usb/ChallengeHub-0.1.0-dev/linux", "linux",
                "install.sh refusing to change anything while an evaluation is running: 'Not now: 1 evaluation(s) are running ...'",
                how_lin + "; text = /var/tmp/chub-rehearsal/repair2.log (the repair run that was refused during a live eval; repair.log is the successful repair), unchanged; the prompt line is added")
    for c, name, shows in (("status", "term-status", "chub status: services, web address, version, data folder, port, last selftest, latest backup"),
                           ("help", "term-help", "chub help: every chub command"),
                           ("selftest", "term-selftest", "chub selftest: the sandbox checks, all PASS, and the RESULT line")):
        out = _docker_chub(c)
        render_term(browser, name, _plain(out, f"root@hubpc:~# chub {c}"), "root@hubpc: ~", "linux", shows,
                    how_lin + f"; text = output of `docker exec chub-lan-hub bash -lc \"chub {c}\"` (the offline rehearsal hub, read-only command); the prompt line is added")
    # backup + restore: the same code `chub backup` / `chub restore` call (hub.ops), on a throw-away data folder
    tmp = Path("/tmp/chub-term")
    shutil.rmtree(tmp, ignore_errors=True)
    (tmp / "usb").mkdir(parents=True)
    env = dict(os.environ, PYTHONPATH=str(ROOT))

    def ops(*a):
        r = subprocess.run([PY, "-m", "hub.ops", "--data", str(tmp / "data"), *a], capture_output=True, text=True, cwd=ROOT, env=env)
        return (r.stdout + r.stderr).rstrip("\n")
    subprocess.run([PY, "-m", "hub", "--data", str(tmp / "data"), "setup-code"], capture_output=True, cwd=ROOT)
    b = ops("backup", str(tmp / "usb"))
    f = next((tmp / "usb").glob("*.chubbak"))
    r = ops("restore", str(f))
    lines = _plain(b, "root@hubpc:~# chub backup /tmp/chub-term/usb") + [("", "")] + _plain(r, f"root@hubpc:~# chub restore {f}")
    render_term(browser, "term-backup", lines, "root@hubpc: ~", "linux",
                "chub backup writing one .chubbak file (with the same-disk warning) and chub restore putting it back",
                how_lin + "; text = real output of `python -m hub.ops backup` and `restore`, the code that `chub backup` / `chub restore` run, on a throw-away data folder /tmp/chub-term/data "
                "(the container of the offline hub was not touched); the chub wrapper's own 'Starting the hub again ...' line is not in it; prompt lines added")
    shutil.rmtree(tmp, ignore_errors=True)
    _windows_pictures(browser)


def _windows_pictures(browser):
    ill = "Illustration (no Windows PC here): drawn as a console window from the real messages in bundle/windows/*.ps1 and *.bat; the values (Windows build, memory, disk, address) are examples; "
    inst = """\
Challenge Hub 0.1.0-dev - Windows installer

== 1. Is this PC suitable?
  PASS  running as administrator
  PASS  Windows 11 Pro (build 22631)
  PASS  CPU is x86-64
  PASS  Memory 16 GB
  PASS  412 GB free on C:
  PASS  the PC clock looks right
  PASS  virtualization is on
        checking every file of the windows part against MANIFEST.sha256 (a minute or two) ...
  PASS  all files are intact
  PASS  port 8090 is free for the hub

== 2. Windows features for WSL2
  PASS  VirtualMachinePlatform is on
  PASS  Microsoft-Windows-Subsystem-Linux is on

== 3. WSL (from the USB folder, no internet)
        installing WSL 3.0.5 (this takes a minute) ...
  PASS  WSL 3.0.5.0 installed

== 4. The Challenge Hub distro "chub"
        importing the distro (1-2 minutes) ...
  PASS  distro "chub" imported
        starting the distro ...
  PASS  the distro runs with systemd"""
    render_term(browser, "win-install", [_wcolor(x) for x in inst.split("\n")], "Administrator: C:\\Windows\\system32\\cmd.exe - install.bat", "win",
                "install.bat window: the checks 1 to 4 (PC, Windows features, WSL, the chub distro), each with PASS",
                ill + "colours as Write-Pass / Write-Step in chub-common.ps1 (green, cyan)")
    st = """\
Challenge Hub selftest for Windows
2026-12-02 09:15

== 1. This PC
  PASS  Windows version is supported: Windows 11 Pro (build 22631)
  PASS  CPU is 64-bit Intel/AMD (x86-64).
  WARN  Only 6 GB of memory: it works for small classes only (8 GB or more is better).
  PASS  CPU threads: 8.
  FAIL  Virtualization is switched OFF in the BIOS/UEFI.
        What to do: Restart the PC, press the BIOS key at start (Del, F2, F10 or Esc), switch on "Intel Virtualization Technology (VT-x)" or "SVM Mode" (AMD), save, and run this again. If your IT department locked the BIOS, ask them (O-04).
  PASS  Windows feature VirtualMachinePlatform is on.
  PASS  Windows feature Microsoft-Windows-Subsystem-Linux is on.
  PASS  WSL is installed, version 3.0.5.0 (WSL2 kernel included).
  PASS  412 GB free on C:.
  PASS  The Windows clock looks right (2026-12-02 01:15 UTC).

== 2. Challenge Hub inside WSL
  WARN  Challenge Hub is not installed yet (no WSL distro named chub). Only the PC was checked. Run install.bat next; the sandbox tests run after the installation.

RESULT: FAIL - 1 problem(s). Read the "What to do" lines above.
A copy of this report: C:\\ChallengeHub\\selftest-report.txt

The report was also saved as C:\\ChallengeHub\\selftest-report.txt
Press any key to continue . . ."""
    lines = [_wcolor(x) for x in st.split("\n")]
    lines = [(t, "fail" if t.startswith("RESULT: FAIL") else c) for t, c in lines]
    render_term(browser, "win-selftest", lines, "Administrator: C:\\Windows\\system32\\cmd.exe - selftest.bat", "win",
                "selftest.bat report with PASS, WARN and FAIL lines, the 'What to do' text and the RESULT line",
                ill + "this one shows a PC check where virtualization is off (FAIL) and 6 GB of memory (WARN), before the hub is installed")
    ok = """\
== 2. Challenge Hub inside WSL
  PASS  The chub distro is a WSL2 distro.
  PASS  The distro is running (systemd: running).
  PASS  The sandbox engine and the hub services are running.
        running the sandbox probe and a sample miner (about 30 seconds) ...
  PASS  limit_network: The container has no network.
  PASS  limit_memory_enforced: A program that eats too much memory is stopped.
  PASS  sample_miner: A sample miner ran in the sandbox and scored correctly.
        echo baseline: 0.7 ms (saved in the hub)
  PASS  The clock inside WSL matches Windows (difference 1 s).
  PASS  The hub answers on this PC (http://localhost:8090/).
  PASS  Students can reach the hub at http://192.168.1.20:8090/ (tested from this PC).
  PASS  Port forwarding detected: per-address sign-in limits are switched OFF in the hub (limits per account stay on, S-02).
  PASS  38 GB free for the data inside WSL.

RESULT: PASS - this PC can run Challenge Hub."""
    lines = [_wcolor(x) for x in ok.split("\n")]
    lines = [(t, "pass" if t.startswith("RESULT: PASS") else c) for t, c in lines]
    render_term(browser, "x-win-selftest-pass", lines, "Administrator: C:\\Windows\\system32\\cmd.exe - selftest.bat", "win",
                "selftest.bat after the installation: the hub part of the report, all PASS (shortened: the sandbox lines are a selection)",
                ill + "the sandbox lines are a selection of the ones `chub selftest` prints")
    fw = """\
== 5. Start-up task, port forwarding, firewall

The distro belongs to the Windows user SCHOOL\\teacher. To start the hub when the PC starts, BEFORE anyone signs in,
Windows needs that user's password for the task. Press Enter to skip: then the hub starts when this user signs in.
Windows password (hidden): 
  PASS  task "ChallengeHub keep-alive" starts when SCHOOL\\teacher signs in (set the PC to sign in automatically if nobody is there)
  PASS  port forwarding 0.0.0.0:8090 -> 172.24.80.5 (refreshed at every start by the task)
Allow other computers on this network (local subnet only) to open port 8090 in the Windows firewall? [Y/n] y
  PASS  firewall rule "Challenge Hub (local network)" added (local subnet only, all network types)
Stop this PC from going to sleep while it is plugged in (needed during a challenge)? [Y/n] y
  PASS  sleep and hibernate are off while on mains power (O-24)
        Antivirus: if the hub is slow to start, ask IT to exclude C:\\ChallengeHub and the process wsl.exe from scanning (O-15)."""
    lines = []
    for x in fw.split("\n"):
        c = _wcolor(x)
        if x.startswith(("The distro belongs", "Windows needs that", "Allow other", "Stop this PC")) and not x.lstrip().startswith("PASS"):
            c = (x, "warn") if x.startswith(("The distro belongs", "Windows needs that")) else (x, "")
        lines.append(c)
    render_term(browser, "win-firewall", lines, "Administrator: C:\\Windows\\system32\\cmd.exe - install.bat", "win",
                "install.bat step 5: start-up task, port forwarding, and the question about the Windows firewall rule (local subnet only)",
                ill + "the answers typed after the questions are 'y'; the installer's own wording")


# =============================================================================================== main
def main(argv):
    want = [a.upper() for a in argv] or ["A", "C", "G", "H", "I"]
    OUT.mkdir(parents=True, exist_ok=True)
    mf = OUT / "manifest-student.json"
    old = json.loads(mf.read_text()) if mf.exists() else {}
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                for s in want:
                    globals()["section_" + s](browser)
            finally:
                browser.close()
    finally:
        stop_all()
        old.update(MANIFEST)
        mf.write_text(json.dumps(dict(sorted(old.items())), indent=2, ensure_ascii=False) + "\n")
        log("manifest:", len(old), "entries; work dir", WORK)


if __name__ == "__main__":
    main(sys.argv[1:])
