"""Offline school rehearsal: one real challenge through the screens, on the no-internet LAN from lan.sh.

Everything a person does goes through the web pages (Playwright: Chromium, Firefox and WebKit mixed), on plain HTTP
at the school addresses (hub http://192.168.45.10:8090, Gogs http://192.168.45.220:3000). Only what happens outside
the hub is scripted: IT creating Gogs accounts (Gogs admin API), and students pushing their code with git.
Every browser is FENCED: a request to any host other than the hub and Gogs is aborted and counted as a failure.

    .venv/bin/python tests/rehearsal/rehearsal.py [phase ...]       (no phase: continue from where it stopped)

Phases (each one records itself in $STATE/progress.json; a failed phase can be fixed and run again):
  it, setup, gogs, sandbox, classes, challenge, images, signup, approve, verify, join, validators, live, final, report
State, passwords and screenshots: $CHUB_REHEARSAL_STATE (default /var/tmp/chub-rehearsal), never in git.
"""
from __future__ import annotations

import base64
import json
import os
import re
import secrets
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
STATE = Path(os.environ.get("CHUB_REHEARSAL_STATE", "/var/tmp/chub-rehearsal"))
ASSETS = ROOT / ".tools/rehearsal/assets"
HUB, GOGS = "http://192.168.45.10:8090", "http://192.168.45.220:3000"
ALLOWED = {"192.168.45.10:8090", "192.168.45.220:3000"}
HUBPC = "chub-lan-hub"
SHOTS = STATE / "shots"
PROGRESS = STATE / "progress.json"
PEOPLE = STATE / "people.json"
FINDINGS = STATE / "findings.jsonl"
expect.set_options(timeout=20000)
SLUG_TITLE = "Everyday Objects 2026"


# ------------------------------------------------------------------------------------------------ small helpers
def env() -> dict:
    out = {}
    for ln in (STATE / "secrets.env").read_text().splitlines():
        if "=" in ln:
            k, v = ln.split("=", 1)
            out[k] = v
    return out


def load(p: Path, default):
    return json.loads(p.read_text()) if p.exists() else default


def save(p: Path, data) -> None:
    p.write_text(json.dumps(data, indent=1))
    os.chmod(p, 0o600)


def finding(kind: str, text: str, **extra) -> None:
    """Something a teacher or student would trip over. Collected for the report (and fixed afterwards)."""
    with FINDINGS.open("a") as f:
        f.write(json.dumps({"at": time.strftime("%H:%M:%S"), "kind": kind, "text": text, **extra}) + "\n")
    print(f"   !! {kind}: {text}")


def gogs_api(method: str, path: str, body=None, auth: tuple[str, str] | None = None, token: str | None = None):
    req = urllib.request.Request(GOGS + "/api/v1" + path, method=method, data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Content-Type", "application/json")
    if auth:
        req.add_header("Authorization", "Basic " + base64.b64encode(f"{auth[0]}:{auth[1]}".encode()).decode())
    if token:
        req.add_header("Authorization", f"token {token}")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf8", "replace")[:300]


def git_push(user: str, pw: str, repo: str, files: dict[str, bytes | Path], message: str) -> str:
    """What a student does on their own PC: clone (or init), add files, commit, push. Returns the new sha."""
    work = STATE / "git" / user / repo
    hdr = "Authorization: Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()
    g = ["git", "-c", f"http.extraHeader={hdr}", "-c", "user.name=" + user, "-c", f"user.email={user}@school.lan"]
    if not (work / ".git").exists():
        work.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init", "-q", "-b", "master", str(work)], check=True)
        subprocess.run(["git", "-C", str(work), "remote", "add", "origin", f"{GOGS}/{user}/{repo}.git"], check=True)
    for name, data in files.items():
        dst = work / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data.read_bytes() if isinstance(data, Path) else data)
    subprocess.run(g + ["-C", str(work), "add", "-A"], check=True, capture_output=True)
    dirty = subprocess.run(["git", "-C", str(work), "status", "--porcelain"], capture_output=True, text=True).stdout.strip()
    if dirty:                                       # a re-run with the same files has nothing new to commit
        r = subprocess.run(g + ["-C", str(work), "commit", "-q", "-m", message], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(f"git commit {user}/{repo} failed: {r.stdout[-200:]} {r.stderr[-200:]}")
    r = subprocess.run(g + ["-C", str(work), "push", "-q", "origin", "master"], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"git push {user}/{repo}: {r.stderr[-300:]}")
    return subprocess.run(["git", "-C", str(work), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()


class Browsers:
    """One instance per engine; every context is fenced to the LAN and records page errors."""
    def __init__(self, pw):
        self.b = {"chromium": pw.chromium.launch(), "firefox": pw.firefox.launch(), "webkit": pw.webkit.launch()}
        self.blocked: list[str] = []
        self.errors: list[str] = []

    def context(self, engine="chromium", width=1280, height=860, who=""):
        ctx = self.b[engine].new_context(viewport={"width": width, "height": height}, accept_downloads=True)

        def fence(route):
            host = route.request.url.split("/")[2] if "://" in route.request.url else ""
            if host in ALLOWED:
                return route.continue_()
            self.blocked.append(f"{who}@{engine}: {route.request.url[:120]}")
            return route.abort()
        ctx.route("**/*", fence)
        return ctx

    def page(self, ctx, who="", engine="chromium"):
        p = ctx.new_page()
        p.on("pageerror", lambda e: self.errors.append(f"{who}@{engine} pageerror: {str(e)[:200]} @ {p.url}"))
        p.on("console", lambda m: self.errors.append(f"{who}@{engine} console: {m.text[:200]} @ {p.url}") if m.type == "error" else None)
        p.on("response", lambda r: self.errors.append(f"{who}@{engine} http {r.status} {r.request.method} {r.url[:120]}")
             if r.status >= 500 else None)
        return p

    def close(self):
        for b in self.b.values():
            b.close()


def shot(page, name: str) -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    page.wait_for_timeout(300)
    page.screenshot(path=str(SHOTS / f"{name}.png"))


def signin(page, user: str, pw: str) -> None:
    page.goto(HUB + "/signin")
    page.fill("#si-user", user)
    page.fill("#si-pw", pw)
    page.click("button.primary")
    page.wait_for_selector("header.hdr", timeout=30000)


def hubpc(cmd: str) -> str:
    return subprocess.run(["docker", "exec", HUBPC, "bash", "-lc", cmd], capture_output=True, text=True).stdout


# ------------------------------------------------------------------------------------------------ phases
def ph_it(br):
    """School IT (outside the hub): Gogs accounts for challenge-bot, every student and the validators."""
    e = env()
    admin = (e["GOGS_ADMIN"], e["GOGS_ADMIN_PW"])
    plan = json.loads((ASSETS / "plan.json").read_text())
    people = load(PEOPLE, {})
    people.setdefault("teacher", {"user": "msrivera", "pw": "Teach-" + secrets.token_hex(4), "name": "Maria Rivera", "nick": "MsRivera"})
    people.setdefault("bot", {"user": "challenge-bot", "pw": "Bot-" + secrets.token_hex(6)})
    people.setdefault("students", {})
    for i, s in enumerate(plan["students"]):
        people["students"].setdefault(s["student"], {"user": s["student"], "pw": "Stud-" + secrets.token_hex(4),
                                                     "engine": ("chromium", "firefox", "webkit")[i % 3], "role": s["role"],
                                                     "name": s["student"].capitalize() + " Example", "class": "1-A" if i % 2 else "1-B"})
    people.setdefault("validators", {})
    for v in ("hana", "david", "sara"):
        people["validators"].setdefault(v, {"user": v, "pw": "Val-" + secrets.token_hex(4), "name": v.capitalize() + " Senior"})
    save(PEOPLE, people)
    accounts = [people["bot"]] + list(people["students"].values()) + list(people["validators"].values())
    made = 0
    for a in accounts:
        st, _ = gogs_api("GET", f"/users/{a['user']}")
        if st == 404:
            st, body = gogs_api("POST", "/admin/users", {"username": a["user"], "email": f"{a['user']}@school.lan",
                                                         "password": a["pw"], "send_notify": False, "source_id": 0,
                                                         "login_name": a["user"]}, auth=admin)
            assert st == 201, (a["user"], st, body)
            made += 1
    print(f"   Gogs accounts: {len(accounts)} ({made} new)")


def ph_setup(br):
    """Teacher, first time: the setup code from the server window, then the teacher account."""
    people = load(PEOPLE, {})
    t = people["teacher"]
    code = hubpc("tail -1 /opt/challenge-hub/data/SETUP_CODE.txt").strip()
    ctx = br.context(who="teacher")
    p = br.page(ctx, "teacher")
    p.goto(HUB + "/")
    p.wait_for_url(re.compile(r"/setup"), timeout=20000)
    shot(p, "01-setup-page")
    p.fill("#su-code", code)
    p.fill("#su-name", t["name"])
    p.fill("#su-nick", t["nick"])
    p.fill("#su-user", t["user"])
    p.fill("#su-pw", t["pw"])
    for sel in ("#su-pw2",):
        if p.locator(sel).count():
            p.fill(sel, t["pw"])
    p.locator("form button.primary, button[type=submit]").first.click()
    p.wait_for_selector("header.hdr", timeout=30000)
    p.wait_for_selector(".first ol li")
    shot(p, "02-first-steps")
    ctx.close()


def ph_gogs(br):
    """Teacher in Gogs (as challenge-bot): make the token. Then in the hub: Admin > Gogs, Save and test."""
    people = load(PEOPLE, {})
    t, bot = people["teacher"], people["bot"]
    ctx = br.context(who="teacher")
    g = br.page(ctx, "teacher")
    g.goto(GOGS + "/user/login")
    g.fill("#user_name", bot["user"]); g.fill("#password", bot["pw"]); g.click("form button.ui.green.button")
    g.wait_for_load_state("networkidle")
    g.goto(GOGS + "/user/settings/applications")
    g.locator(".show-panel.button, .button:has-text('Generate New Token')").first.click()
    g.fill("#name", "challenge-hub")
    g.locator("#access-token-panel button.ui.green.button, form button:has-text('Generate Token')").first.click()
    g.wait_for_load_state("networkidle")
    token = g.locator("text=/^\\s*[0-9a-f]{40}\\s*$/").first.inner_text().strip()
    assert len(token) == 40
    h = br.page(ctx, "teacher")
    signin(h, t["user"], t["pw"])
    h.click(".first a[href='/admin/gogs']")
    h.wait_for_selector("#g-url")
    h.fill("#g-url", GOGS)
    h.fill("#g-bot", bot["user"])
    h.fill("#g-tok", token)
    h.click("main button:has-text('Save and test')")
    h.fill("[role=dialog] input[type=password]", t["pw"])
    h.click("[role=dialog] button[type=submit]")
    h.wait_for_selector("text=The bot signed in as challenge-bot", timeout=30000)
    shot(h, "03-gogs-connected")
    ctx.close()


def teacher(br, width=1280):
    t = load(PEOPLE, {})["teacher"]
    ctx = br.context(who="teacher", width=width)
    p = br.page(ctx, "teacher")
    signin(p, t["user"], t["pw"])
    return ctx, p, t


def ph_sandbox(br):
    """First steps > Check the sandbox: Admin > Health > Calibrate (tests the sandbox and measures this PC)."""
    ctx, p, t = teacher(br)
    p.click(".first a[href='/admin/health']")
    p.wait_for_selector("main :text('Health')")
    btn = p.locator("main button:has-text('Calibrate')")
    print("   calibrate buttons:", btn.count(), "| needs_calibration:", p.evaluate("fetch('/api/admin/health').then(r => r.json()).then(h => [h.needs_calibration, h.sandbox_ok])"))
    if btn.count():
        t0 = time.time()
        with p.expect_response(lambda r: "/api/admin/calibrate" in r.url, timeout=15 * 60 * 1000) as resp:
            btn.first.click()
        print(f"   calibration answered {resp.value.status} after {time.time() - t0:.0f} s: {str(resp.value.json())[:200]}")
    shot(p, "04-health-after-calibrate")
    p.goto(HUB + "/")
    p.wait_for_selector(".first ol li")
    done = p.eval_on_selector_all(".first li", "els => els.map(e => e.classList.contains('ok'))")
    if not done[1]:
        finding("bug", f"after Calibrate the sandbox step is not ticked (ticks {done})", health=p.evaluate("fetch('/api/admin/health').then(r => r.json())"))
    ctx.close()


def ph_classes(br):
    ctx, p, t = teacher(br)
    p.click(".first a[href='/admin/classes']")
    p.wait_for_selector("main input[aria-label]")
    for name in ("1-A", "1-B"):
        p.locator("main input.num").first.fill("2026")
        p.locator("main input.grow").first.fill(name)
        p.locator("main button.primary:has-text('Add')").click()
        p.wait_for_selector(f"main :text('{name}')")
    shot(p, "05-classes")
    ctx.close()


def ph_challenge(br):
    """New challenge in 3 steps, no image folder yet (the labelled zip needs the class list first), then the schedule."""
    ctx, p, t = teacher(br)
    p.goto(HUB + "/")
    p.click(".first a[href='/challenges/new']")
    p.wait_for_selector("#nc-title")
    p.fill("#nc-title", SLUG_TITLE)
    if p.get_by_role("radio", name=re.compile("Public", re.I)).count():
        p.get_by_role("radio", name=re.compile("Public", re.I)).first.check()
    shot(p, "06-wizard-1")
    p.get_by_role("button", name="Next").click()
    for k in ("person", "car", "chair", "cup"):
        p.fill("#nc-class", k); p.press("#nc-class", "Enter")
    shot(p, "07-wizard-2")
    p.get_by_role("button", name="Next").click()
    shot(p, "08-wizard-3")
    p.get_by_role("button", name="Create challenge").click()
    p.wait_for_selector(f"text={SLUG_TITLE} is ready as a draft", timeout=30000)
    slug = p.evaluate("location.pathname").split("/")[2] if "/c/" in p.url else ""
    if not slug:
        st = p.evaluate("fetch('/api/challenges').then(r => r.json())")
        slug = [c["slug"] for c in st["challenges"] if c["title"] == SLUG_TITLE][0]
    people = load(PEOPLE, {}); people["slug"] = slug; save(PEOPLE, people)
    print("   slug", slug)
    ctx.close()


PHASES = {"it": ph_it, "setup": ph_setup, "gogs": ph_gogs, "sandbox": ph_sandbox, "classes": ph_classes, "challenge": ph_challenge}


def ph_images(br):
    """Images > Import (the labelled zip, matched to the challenge's classes) > review > send to the three pools.
    Done the way a teacher has to do it today: select in the library, Mark reviewed, Send to a pool."""
    slug = load(PEOPLE, {})["slug"]
    ctx, p, t = teacher(br)
    p.goto(HUB + "/images")
    p.wait_for_selector("#main h1")
    pre = {f["id"]: f["count"] for f in p.evaluate("fetch('/api/library/folders').then(r => r.json())")["folders"]}
    if pre.get("all", 0) < 128:
        p.locator("#main button:has-text('Import')").first.click()
        dlg = p.get_by_role("dialog")
        dlg.locator("input[type=file]").set_input_files(str(ASSETS / "rehearsal-photos.zip"))
        dlg.locator("button.primary").filter(has_text=re.compile("Analy|Check|Read", re.I)).first.click()
        commit = dlg.locator("button.primary").filter(has_text=re.compile("Import|Commit|Add", re.I)).first
        expect(commit).to_be_enabled(timeout=120000)
        shot(p, "09-import-report")
        commit.click()
        done = dlg.locator("button.primary").filter(has_text=re.compile("review|Review|Open", re.I)).first
        expect(done).to_be_visible(timeout=300000)
        shot(p, "10-import-done")
        done.click()
        p.wait_for_timeout(1500)
    folders = p.evaluate("fetch('/api/library/folders').then(r => r.json())")["folders"]
    counts = {f["id"]: f["count"] for f in folders}
    print("   folders after import:", {k: v for k, v in counts.items() if v})
    shot(p, "11-library-after-import")
    # review everything: open the folder that holds the new photos, Ctrl+A, Mark reviewed
    src = "unsorted" if counts.get("unsorted") else ("all")
    p.goto(HUB + f"/images?f={src}")
    p.wait_for_selector(".tile")
    p.locator("#main h1").first.click()                                     # focus the library, not a photo
    p.keyboard.press("Control+a")
    bar = p.get_by_role("toolbar")
    expect(bar).to_be_visible()
    sel = bar.inner_text()
    print("   selected:", sel.splitlines()[0] if sel else sel)
    bar.get_by_role("button", name=re.compile("Mark reviewed|Reviewed", re.I)).first.click()
    p.wait_for_timeout(2500)
    shot(p, "12-reviewed")
    def n(status):
        return p.evaluate(f"fetch('/api/library/ids?folder={src}&status={status}').then(r => r.json())")["total"]
    def chip(label):                          # the status filter buttons above the photos ("Needs review 32")
        p.locator("button.fl", has_text=re.compile("^" + label, re.I)).first.click()
        p.wait_for_timeout(1200)
    if n("needs_review"):                    # the workaround a teacher needs today: filter "Needs review", select all again
        finding("bug", f"after Ctrl+A > Mark reviewed, {n('needs_review')} of {counts.get(src)} photos still need review")
        p.goto(HUB + f"/images?f={src}")
        p.wait_for_selector(".tile")
        chip("Needs review")
        p.locator("#main h1").first.click()
        p.keyboard.press("Control+a")
        p.get_by_role("toolbar").get_by_role("button", name=re.compile("Mark reviewed|Reviewed", re.I)).first.click()
        p.wait_for_timeout(2500)
    print("   reviewed:", n("reviewed"), "needs review:", n("needs_review"))
    # send to the pools: 10 Sample, 40 Final, the rest Live (select a range: click the first check, Shift+click the last)
    def send(count, split):
        p.goto(HUB + f"/images?f={src}")
        try:
            p.wait_for_selector(".tile", timeout=30000)
        except Exception:
            shot(p, f"debug-library-{split}")
            finding("bug", f"library folder {src} showed no photos within 30 s", text=p.locator("#main").inner_text()[:500])
            raise
        chip("Reviewed")
        chk = p.locator(".tile .chk")
        if count is None:
            p.locator("#main h1").first.click(); p.keyboard.press("Control+a")
        else:
            chk.nth(0).click()
            chk.nth(count - 1).click(modifiers=["Shift"])
        bar = p.get_by_role("toolbar")
        print(f"   {split}: {bar.inner_text().splitlines()[0]}")
        bar.locator("select").first.select_option(slug)
        bar.locator("select").nth(1).select_option(split)
        bar.get_by_role("button", name="Send").click()
        p.wait_for_timeout(2500)
        dlg = p.get_by_role("dialog")
        if dlg.count():                       # refused photos are listed: read it, close it
            shot(p, f"13-send-{split}-dialog")
            print("   dialog:", dlg.inner_text()[:200].replace("\n", " | "))
            p.keyboard.press("Escape")
            p.wait_for_timeout(800)
    def pools():
        f = p.evaluate("fetch('/api/library/folders').then(r => r.json())")["folders"]
        return {x["id"].split(":")[-1]: x["count"] for x in f if x["id"].startswith(f"p:{slug}:")}
    pl = pools()
    if not pl.get("sample"):
        send(10, "sample")
    if not pl.get("final"):
        send(40, "final")
    if not pl.get("live"):
        send(None, "live")
    pl = pools()
    print("   pools:", pl, "| unsorted left:", {x["id"]: x["count"] for x in p.evaluate("fetch('/api/library/folders').then(r => r.json())")["folders"]}.get("unsorted"))
    shot(p, "14-pools")
    if pl.get("sample", 0) < 5 or pl.get("final", 0) < 20 or pl.get("live", 0) < 40:
        finding("bug", f"pools after sending: {pl}")
    ctx.close()

PHASES["images"] = ph_images


def ph_open(br):
    """Control: the everyday settings (end, interval, images per eval), Advanced > Leaderboard window, then Open."""
    slug = load(PEOPLE, {})["slug"]
    ctx, p, t = teacher(br)
    p.goto(HUB + f"/c/{slug}/control")
    p.wait_for_selector("#f-interval_min")
    end_local = p.evaluate("(() => { const d = new Date(Date.now() + 115 * 60000); d.setSeconds(0, 0);"
                           " const z = n => String(n).padStart(2, '0');"
                           " return `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())}T${z(d.getHours())}:${z(d.getMinutes())}`; })()")
    p.fill("#f-end_at", end_local); p.locator("#f-end_at").dispatch_event("change")
    p.fill("#f-interval_min", "5")
    p.fill("#f-n_images", "20")
    p.locator("button.row", has_text=re.compile("Leaderboard window", re.I)).first.click()
    for k, v in (("min_evals", "3"), ("window_k", "8"), ("drop_zeros", "0")):
        loc = p.locator(f"#f-{k}")
        if loc.count():
            loc.fill(v)
        else:
            finding("script", f"no field #f-{k} under Advanced > Leaderboard window")
    shot(p, "15-control-edited")
    p.locator(".savebar").get_by_role("button", name="Save").click()
    dlg = p.get_by_role("dialog")
    expect(dlg.get_by_text("Review changes")).to_be_visible()
    shot(p, "16-review-changes")
    dlg.get_by_role("button", name="Apply").click()
    expect(p.get_by_role("dialog").get_by_text("Announce the change")).to_be_visible()
    p.get_by_role("dialog").get_by_role("button", name="Post to announcements").click()
    expect(p.get_by_text("Saved and announced.")).to_be_visible()
    ch = p.evaluate(f"fetch('/api/challenges/{slug}').then(r => r.json())")["challenge"]
    print("   settings:", {k: ch["settings"].get(k) for k in ("interval_min", "n_images", "min_evals", "window_k", "drop_zeros")}, "end", ch.get("end_at"))
    openb = p.locator("button.btn", has_text=re.compile("^Open$"))
    if openb.first.is_disabled():
        finding("blocked", "Open is disabled", checklist=p.locator("main").inner_text()[:800])
        shot(p, "17-open-blocked")
        raise RuntimeError("cannot open: see checklist")
    openb.first.click()
    d2 = p.get_by_role("dialog")
    if d2.count():
        shot(p, "17-open-confirm")
        d2.locator("button.primary").first.click()
    p.wait_for_function(f"fetch('/api/challenges/{slug}').then(r => r.json()).then(j => j.challenge.state === 'open')", timeout=30000)
    p.reload(); p.wait_for_selector("#f-interval_min")
    shot(p, "18-open")
    ctx.close()


def student_page(br, s, width=1280):
    eng = s.get("engine", "chromium")
    ctx = br.context(eng, width=width, who=s["user"])
    return ctx, br.page(ctx, s["user"], eng)


def ph_signup(br):
    """Every student and validator signs up on the hub, links Gogs with the .verify code, and checks it."""
    people = load(PEOPLE, {})
    everyone = [("student", x) for x in people["students"].values()] + [("validator", x) for x in people["validators"].values()]
    for role, s in everyone:
        if s.get("verified"):
            continue
        ctx, p = student_page(br, s)
        if not s.get("signed_up"):
            p.goto(HUB + "/signup")
            p.wait_for_selector("#sg-name")
            p.fill("#sg-name", s["name"])
            p.fill("#sg-nick", s["user"].capitalize() + "X")
            if role == "student":
                opt = p.locator("#sg-class option").evaluate_all(f"(els, c) => (els.find(e => e.textContent.includes(c)) || {{}}).value || ''", s.get("class", "1-A"))
                if opt:
                    p.locator("#sg-class").select_option(opt)
            if role == "validator":
                p.get_by_role("radio", name=re.compile("Validator", re.I)).click()
            p.fill("#sg-gogs", f"{GOGS}/{s['user']}")
            p.fill("#sg-user", s["user"])
            p.fill("#sg-pw", s["pw"]); p.fill("#sg-pw2", s["pw"])
            p.get_by_role("button", name=re.compile("Create|Sign up|Send", re.I)).last.click()
            p.wait_for_url(re.compile(r"/pending"), timeout=30000)
            s["signed_up"] = True
            save(PEOPLE, people)
        else:
            signin_any(p, s)
        # Gogs: get the code, put it in .verify in the tv-verify repo, press Verify
        p.goto(HUB + "/pending")
        p.wait_for_selector("text=/verify|Gogs/i")
        p.wait_for_timeout(800)
        if p.locator("#gl-url").count() and p.locator("#gl-url").input_value() == "":
            if s["user"] == "ana":
                finding("bug", "pending page: the Gogs address typed at sign-up is not filled in (student types it again)")
            p.fill("#gl-url", f"{GOGS}/{s['user']}")
        getc = p.locator("button", has_text=re.compile("Get .*code", re.I))
        if getc.count() and getc.first.is_enabled():
            getc.first.click()
        code_el = p.locator(".code code.big")
        expect(code_el).to_be_visible(timeout=20000)
        code = code_el.inner_text().strip()
        repo_txt = p.locator("body").inner_text()
        m = re.search(r"\b(tv-verify|[a-z0-9-]*verify[a-z0-9-]*)\b", repo_txt)
        vrepo = m.group(1) if m else "tv-verify"
        e = env()                                   # IT/admin makes the empty repo (students push with git)
        st, _ = gogs_api("POST", f"/admin/users/{s['user']}/repos", {"name": vrepo, "private": False}, auth=(e["GOGS_ADMIN"], e["GOGS_ADMIN_PW"]))
        assert st in (201, 409, 422), st
        git_push(s["user"], s["pw"], vrepo, {".verify": (code + "\n").encode()}, "verify for the hub")
        p.locator("button", has_text=re.compile("^\\s*(Verify|Check)", re.I)).first.click()
        expect(p.get_by_text(re.compile("verified", re.I)).first).to_be_visible(timeout=30000)
        if s["user"] in ("ana", "hana"):
            shot(p, f"19-pending-verified-{s.get('engine', 'chromium')}")
        s["verified"] = True
        save(PEOPLE, people)
        ctx.close()
    print(f"   signed up and verified: {sum(1 for _, x in everyone if x.get('verified'))}/{len(everyone)}")


def signin_any(p, s):
    p.goto(HUB + "/signin")
    p.fill("#si-user", s["user"]); p.fill("#si-pw", s["pw"])
    p.click("button.primary")
    p.wait_for_url(lambda u: "/signin" not in u, timeout=30000)        # signed in (Home, or /pending for a new account)
    p.wait_for_load_state("networkidle")


PHASES["open"] = ph_open
PHASES["signup"] = ph_signup


def ph_shared_address(br):
    """The whole class reaches the hub from one address here (like Windows port forwarding or a NAT router):
    Admin > Site > 'Limits per computer address' off, as the Site page hint says."""
    ctx, p, t = teacher(br)
    p.goto(HUB + "/admin/site")
    sw = p.locator("label.sw", has_text=re.compile("computer address", re.I)).locator("input")
    expect(sw).to_be_visible()
    if sw.is_checked():
        sw.uncheck()
        p.locator("#main button.primary", has_text=re.compile("Save")).click()
        p.wait_for_timeout(1500)
    shot(p, "19-site-per-address-off")
    st = p.evaluate("fetch('/api/admin/settings').then(r => r.ok ? r.json() : r.status)")
    print("   per_ip_limits now:", (st or {}).get("per_ip_limits") if isinstance(st, dict) else st)
    ctx.close()


PHASES["shared_address"] = ph_shared_address


def ph_approve(br):
    """Teacher: Home > Needs you > Approve all (students as students, validators with the role they asked for)."""
    ctx, p, t = teacher(br)
    p.goto(HUB + "/")
    item = p.locator(".item", has_text=re.compile("Sign-ups waiting|sign-ups", re.I))
    expect(item.first).to_be_visible()
    shot(p, "20-needs-you-signups")
    item.first.get_by_role("button", name="Approve all").click()
    p.get_by_role("link", name="Board").first.click()                 # leaving Home does the waiting action at once
    p.wait_for_timeout(2500)
    users = p.evaluate("fetch('/api/users?status=active').then(r => r.json())")["users"]
    roles = {}
    for u in users:
        roles[u["role"]] = roles.get(u["role"], 0) + 1
    pend = p.evaluate("fetch('/api/users?status=pending').then(r => r.json())")["users"]
    print("   active by role:", roles, "| still pending:", [u["username"] for u in pend])
    vals = [u for u in users if u["username"] in load(PEOPLE, {})["validators"]]
    if any(u["role"] != "validator" for u in vals):
        finding("bug", "Approve all made validator sign-ups students: " + ", ".join(f"{u['username']}={u['role']}" for u in vals))
    ctx.close()


def ph_join(br):
    """Each student: sign in, Join, push their code to Gogs (repo name shown by the hub), Commit, read the result."""
    people = load(PEOPLE, {})
    slug = people["slug"]
    order = sorted(people["students"].values(), key=lambda x: (x["role"] == "copy", x["user"] != "ana"))   # ana first, copier last
    for s in order:
        if s.get("committed"):
            continue
        ctx, p = student_page(br, s)
        signin_any(p, s)
        p.goto(HUB + f"/c/{slug}")
        joinb = p.get_by_role("button", name=re.compile("^Join", re.I))
        joined = p.get_by_text(re.compile("You are in|joined|Leave", re.I))
        expect(joinb.or_(joined).first).to_be_visible()
        if joinb.count():
            joinb.first.click()
            expect(p.get_by_role("button", name=re.compile("^Join", re.I))).to_have_count(0)
        ch = p.evaluate(f"fetch('/api/challenges/{slug}').then(r => r.json())")["challenge"]
        repo = ch.get("repo_name") or ch.get("settings", {}).get("repo_name")
        e = env()
        st, _ = gogs_api("POST", f"/admin/users/{s['user']}/repos", {"name": repo, "private": False}, auth=(e["GOGS_ADMIN"], e["GOGS_ADMIN_PW"]))
        src = ASSETS / "repos" / s["user"]
        sha = git_push(s["user"], s["pw"], repo, {f.name: f for f in src.iterdir()}, "my model")
        s["sha"] = sha
        res = commit_ui(p, slug, s, "master")
        if s["role"] == "importerr":
            if "not accepted" not in res.lower():
                finding("bug", f"{s['user']}: a miner that imports ultralytics was not rejected by the load test: {res[:200]}")
            fixed = ASSETS / "repos-fixed" / s["user"]
            git_push(s["user"], s["pw"], repo, {f.name: f for f in fixed.iterdir()}, "use onnxruntime only")
            time.sleep(65)                                  # C-09: 60 s cooldown after a failed commit
            res = commit_ui(p, slug, s, "master", shot_name="21-commit-fixed")
        s["commit_result"] = res[:300]
        s["committed"] = True
        save(PEOPLE, people)
        print(f"   {s['user']:7s} {s['engine']:8s} {s['role']:9s} -> {res.splitlines()[0][:70] if res else '?'}")
        ctx.close()


def commit_ui(p, slug, s, branch, shot_name=""):
    p.goto(HUB + f"/c/{slug}/model")
    p.wait_for_selector(".br", timeout=30000)
    row = p.locator(".br", has_text=branch).first
    btn = row.get_by_role("button", name="Commit", exact=True)
    expect(btn).to_be_enabled(timeout=30000)
    btn.click()
    dlg = p.get_by_role("dialog")
    dlg.get_by_role("button", name="Commit", exact=True).click()
    done = dlg.get_by_text(re.compile("Your model is active|was not accepted|not accepted", re.I))
    try:
        expect(done.first).to_be_visible(timeout=240000)
    except AssertionError:
        shot(p, f"debug-commit-{s['user']}")
        finding("commit", f"{s['user']}: commit dialog gave no result: {dlg.inner_text()[:400]}")
        raise
    text = dlg.inner_text()
    if shot_name or s["user"] in ("ana", "yara"):
        shot(p, shot_name or f"21-commit-{s['user']}")
    dlg.get_by_role("button", name=re.compile("Close|Done|OK", re.I)).first.click()
    return text


PHASES["approve"] = ph_approve


def ph_roles(br):
    """Admin > People > (person's menu) > Change role: the three seniors become validators."""
    people = load(PEOPLE, {})
    ctx, p, t = teacher(br)
    for v in people["validators"].values():
        p.goto(HUB + "/admin")
        p.wait_for_selector("#main :text('People')")
        p.get_by_role("tab", name=re.compile("^Active")).click()
        p.locator("#main input[type=search]").fill(v["user"])
        p.wait_for_timeout(900)
        row = p.locator("#main li.u").filter(has_text=v["user"].capitalize() + "X").first
        expect(row).to_be_visible()
        row.locator("button.trig").first.click()
        p.get_by_role("menuitem", name="Change role").or_(p.locator("button.mi", has_text="Change role")).first.click()
        dlg = p.get_by_role("dialog")
        if v["user"] == "hana":
            shot(p, "22-change-role")
        dlg.locator("button.primary").last.click()
        p.wait_for_timeout(1200)
    users = p.evaluate("fetch('/api/users?status=active').then(r => r.json())")["users"]
    roles = {u["username"]: u["role"] for u in users if u["username"] in people["validators"]}
    print("   validator roles:", roles)
    if any(r != "validator" for r in roles.values()):
        finding("bug", f"Change role did not make validators: {roles}")
    ctx.close()


PHASES["roles"] = ph_roles
PHASES["join"] = ph_join


def api_as(user: str, pw: str):
    """A plain HTTP session (cookie) for reading results; every ACTION stays in the browser."""
    import http.cookiejar
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    req = urllib.request.Request(HUB + "/api/login", data=json.dumps({"username": user, "password": pw}).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "X-CHUB": "1"})
    op.open(req, timeout=20).read()

    def get(path):
        t0 = time.time()
        with op.open(HUB + path, timeout=60) as r:
            return json.loads(r.read()), time.time() - t0
    return get


def hub_stats() -> dict:
    out = subprocess.run(["docker", "stats", "--no-stream", "--format", "{{.CPUPerc}} {{.MemUsage}}", HUBPC], capture_output=True, text=True).stdout.split()
    rss = hubpc("ps -o rss= -C python3 | sort -n | tail -1").strip()
    du = hubpc("du -sm /opt/challenge-hub/data | cut -f1").strip()
    return {"cpu": out[0] if out else "?", "mem": out[1] if len(out) > 1 else "?", "hub_rss_mb": int(rss or 0) // 1024, "data_mb": int(du or 0)}


def ph_live(br):
    """The class at work: 30 students, the teacher, 3 validators and the TV board open at once for several evals.
    Students chat; a validator flags the copy; the teacher extends the end; the hub is killed (-9) during an eval."""
    people = load(PEOPLE, {})
    slug = people["slug"]
    t = people["teacher"]
    get = api_as(t["user"], t["pw"])
    metrics = load(STATE / "metrics.json", {"samples": [], "restart": None})
    pages = []
    # teacher: Control (and the TV link for the classroom screen)
    tctx = br.context(who="teacher")
    tp = br.page(tctx, "teacher")
    signin(tp, t["user"], t["pw"])
    tp.goto(HUB + f"/c/{slug}/control")
    tp.get_by_role("button", name="Show on TV").click()
    tp.get_by_role("dialog").get_by_role("button", name=re.compile(r"Create|New")).first.click()
    tv_url = tp.get_by_role("dialog").locator("code").inner_text().strip()
    tp.keyboard.press("Escape")
    tvctx = br.context("chromium", width=1920, height=1080, who="tv")
    tvp = br.page(tvctx, "tv")
    tvp.goto(tv_url)
    pages.append(("tv", tvp))
    # extend the end by 40 minutes from Control (a real teacher action, announced)
    ch = get(f"/api/challenges/{slug}")[0]["challenge"]
    if not people.get("extended"):
        tp.goto(HUB + f"/c/{slug}/control"); tp.wait_for_selector("#f-end_at")
        new_end = tp.evaluate("(iso => { const d = new Date(Date.parse(iso) + 40 * 60000); const z = n => String(n).padStart(2, '0');"
                              " return `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())}T${z(d.getHours())}:${z(d.getMinutes())}`; })", ch["end_at"])
        tp.fill("#f-end_at", new_end); tp.locator("#f-end_at").dispatch_event("change")
        tp.locator(".savebar").get_by_role("button", name="Save").click()
        tp.get_by_role("dialog").get_by_role("button", name="Apply").click()
        expect(tp.get_by_role("dialog").get_by_text("Announce the change")).to_be_visible()
        tp.get_by_role("dialog").get_by_role("button", name="Post to announcements").click()
        people["extended"] = True; save(PEOPLE, people)
    pages.append(("teacher", tp))
    # students on Board (phones for some), five on Chat
    for i, s in enumerate(people["students"].values()):
        width = 390 if i % 5 == 0 else 1280
        ctx = br.context(s["engine"], width=width, height=844 if width == 390 else 860, who=s["user"])
        p = br.page(ctx, s["user"], s["engine"])
        signin_any(p, s)
        p.goto(HUB + (f"/c/{slug}/board" if i % 6 else "/chat"))
        pages.append((s["user"], p))
    for v in people["validators"].values():
        ctx = br.context("chromium", who=v["user"])
        p = br.page(ctx, v["user"])
        signin_any(p, v)
        p.goto(HUB + f"/c/{slug}/board")
        pages.append((v["user"], p))
    print(f"   {len(pages)} pages open")
    # validator hana flags the copy (the same files as ana)
    hana = dict(pages)["hana"]
    hana.goto(HUB + f"/c/{slug}/validate/flags")
    hana.get_by_role("button", name=re.compile("Raise a flag")).first.click()
    form = hana.locator("form").last
    opt = form.locator("select").first.locator("option").evaluate_all("els => (els.find(e => /abel/i.test(e.textContent)) || {}).value || ''")
    if opt:
        form.locator("select").first.select_option(opt)
    else:
        finding("ux", "Raise a flag: entrant abel not in the list")
    form.locator("textarea").first.fill("abel's model gives exactly the same boxes as ana's on every image I checked.")
    form.get_by_role("button", name=re.compile("Send|Raise")).last.click()
    shot(hana, "30-validator-flag")
    # run the class: sample every 20 s, students chat, kill the hub once during a running eval
    start_evals = ch.get("evals_total", 0)
    deadline = time.time() + 40 * 60
    chatters = [p for who, p in pages if p.url.endswith("/chat")]
    k = 0
    while time.time() < deadline:
        k += 1
        try:
            b, dt = get(f"/api/challenges/{slug}/board")
        except Exception as e:  # noqa: BLE001
            metrics["samples"].append({"t": time.strftime("%H:%M:%S"), "error": str(e)[:120]})
            time.sleep(5)
            continue
        cur = b.get("current") or (b.get("challenge") or {}).get("current_eval")
        done = (b.get("challenge") or {}).get("evals_total", 0)
        sample = {"t": time.strftime("%H:%M:%S"), "board_s": round(dt, 3), "evals": done, "running": bool(cur), **hub_stats()}
        metrics["samples"].append(sample)
        if k % 3 == 1:
            print("   ", sample)
        if chatters and k % 2 == 0:
            cp = chatters[k % len(chatters)]
            try:
                cp.fill(".chat .composer textarea", f"eval check {k}: how is your mAP?")
                cp.click(".chat .composer button.send")
            except Exception as e:  # noqa: BLE001
                finding("chat", f"could not post: {str(e)[:150]}")
        if cur and not metrics["restart"] and done >= start_evals + 1:
            t0 = time.time()
            hubpc("systemctl kill -s KILL challenge-hub")
            for _ in range(120):
                time.sleep(1)
                try:
                    urllib.request.urlopen(HUB + "/api/health", timeout=2)
                    break
                except Exception:  # noqa: BLE001
                    pass
            metrics["restart"] = {"at": time.strftime("%H:%M:%S"), "eval": cur, "back_after_s": round(time.time() - t0, 1)}
            print("   KILLED the hub during", cur, "-> back after", metrics["restart"]["back_after_s"], "s")
            get = api_as(t["user"], t["pw"])
        if done >= start_evals + 6 and not cur:
            break
        save(STATE / "metrics.json", metrics)
        time.sleep(20)
    save(STATE / "metrics.json", metrics)
    for who, p in pages:
        if who in ("teacher", "tv", "ana", "abel", "vera", "wen", "xavi", "zane", "umar"):
            try:
                p.reload(); p.wait_for_timeout(2500)
                shot(p, f"31-live-{who}")
            except Exception as e:  # noqa: BLE001
                finding("page", f"{who}: {str(e)[:120]}")
    for who, p in pages:
        try:
            p.context.close()
        except Exception:  # noqa: BLE001
            pass


def ph_check(br):
    """Outcomes per student as expected from their model (board JSON = what every screen shows)."""
    people = load(PEOPLE, {})
    slug, t = people["slug"], people["teacher"]
    get = api_as(t["user"], t["pw"])
    b = get(f"/api/challenges/{slug}/board")[0]
    rows = {r["entrant"].get("username") or r["entrant"].get("name", "").lower(): r for r in b["rows"]}
    print("   board rows:", len(rows), "| columns:", len(b.get("columns", [])))
    by_user = {}
    for s in people["students"].values():
        r = next((r for k, r in rows.items() if s["user"] in (k or "") or s["user"] in json.dumps(r["entrant"]).lower()), None)
        by_user[s["user"]] = r
    def cards(r):
        return list((r or {}).get("cards", {}).values())
    summary = {}
    for u, r in by_user.items():
        cs = cards(r)
        summary[u] = {"official": (r or {}).get("official"), "prov": (r or {}).get("provisional"), "rank": (r or {}).get("rank"),
                      "states": sorted({c.get("outcome") for c in cs if c}), "reasons": sorted({c.get("reason") for c in cs if c and c.get("reason")}),
                      "chips": [c["kind"] for c in (r or {}).get("chips", [])]}
    save(STATE / "outcomes.json", summary)
    role = {s["user"]: s["role"] for s in people["students"].values()}
    expect_role = {"crash": lambda x: "own_fail" in x["states"], "frames": lambda x: "own_fail" in x["states"],
                   "empty": lambda x: (x["prov"] or 0) == 0, "copy": lambda x: "same_as" in x["chips"],
                   "slow": lambda x: x["chips"] or "own_fail" in x["states"] or x["prov"] is not None}
    for u, x in summary.items():
        ok = expect_role.get(role[u], lambda x: x["prov"] is not None)(x)
        print(f"   {u:7s} {role[u]:9s} prov={x['prov']} official={x['official']} rank={x['rank']} states={x['states']} reasons={x['reasons']} chips={x['chips']}  {'OK' if ok else 'UNEXPECTED'}")
        if not ok:
            finding("outcome", f"{u} ({role[u]}): {x}")
    good = [x["prov"] for u, x in summary.items() if role[u] == "good" and x["prov"] is not None]
    nomap = [x["prov"] for u, x in summary.items() if role[u] == "nomap"]
    if good and nomap and nomap[0] is not None and nomap[0] >= max(good):
        finding("outcome", f"the model without class mapping scored as high as the best good model ({nomap[0]} vs {max(good)})")


PHASES["live"] = ph_live
PHASES["check"] = ph_check


def typed_confirm(p, slug):
    dlg = p.get_by_role("dialog")
    if dlg.locator("textarea").count():                       # a reason for the audit log, when the dialog asks for one
        dlg.locator("textarea").first.fill("End of the rehearsal challenge.")
    dlg.locator("input").last.fill(slug)
    dlg.locator("button.primary, button.danger").last.click()


def ph_final(br):
    """Teacher: Stop now (type the short name) > the final eval on the hidden final pool > Board > Final > Finalize."""
    people = load(PEOPLE, {})
    slug, t = people["slug"], people["teacher"]
    get = api_as(t["user"], t["pw"])
    ctx, p, _ = teacher(br)
    state = get(f"/api/challenges/{slug}")[0]["challenge"]["state"]
    if state in ("open", "paused"):
        p.goto(HUB + f"/c/{slug}/control")
        p.get_by_role("button", name=re.compile("Stop now")).click()
        shot(p, "40-stop-confirm")
        typed_confirm(p, slug)
    t0 = time.time()
    while time.time() - t0 < 60 * 60:
        ch = get(f"/api/challenges/{slug}")[0]["challenge"]
        if ch["state"] in ("final_review", "finalized"):
            break
        time.sleep(15)
    print(f"   final eval finished after {time.time() - t0:.0f} s, state {ch['state']}")
    p.goto(HUB + f"/c/{slug}/board?view=final")
    p.wait_for_timeout(2500)
    shot(p, "41-final-review")
    if ch["state"] == "final_review":
        p.goto(HUB + f"/c/{slug}/control")
        fin = p.get_by_role("button", name=re.compile("Finalize"))
        if fin.first.is_disabled():
            finding("blocked", "Finalize is disabled after the final eval", page=p.locator("#main").inner_text()[:600])
            shot(p, "42-finalize-blocked")
        else:
            fin.first.click()
            typed_confirm(p, slug)
            p.wait_for_timeout(3000)
    ch = get(f"/api/challenges/{slug}")[0]["challenge"]
    print("   state:", ch["state"])
    p.goto(HUB + f"/c/{slug}/board?view=final")
    p.wait_for_timeout(2500)
    shot(p, "43-final-ranking-teacher")
    # grades CSV (no button in individual mode - finding - so fetched the way the Groups page link does)
    with p.expect_download() as dl:
        p.evaluate(f"(() => {{ const a = document.createElement('a'); a.href = '/api/challenges/{slug}/export.csv'; a.download = ''; document.body.appendChild(a); a.click(); }})()")
    path = STATE / "grades.csv"
    dl.value.save_as(str(path))
    rows = path.read_text(encoding="utf-8-sig").splitlines()
    print(f"   grades.csv: {len(rows) - 1} rows; header: {rows[0][:160]}")
    # a student sees the final ranking
    s = people["students"]["ana"]
    sctx, sp = student_page(br, s, width=390)
    signin_any(sp, s)
    sp.goto(HUB + f"/c/{slug}/board?view=final")
    sp.wait_for_timeout(2500)
    shot(sp, "44-final-ranking-student-phone")
    sctx.close()
    ctx.close()


def ph_report(br):
    fs = [json.loads(x) for x in FINDINGS.read_text().splitlines()] if FINDINGS.exists() else []
    m = load(STATE / "metrics.json", {"samples": []})
    smp = [x for x in m["samples"] if "board_s" in x]
    lines = ["# Offline rehearsal report", "", f"Findings: {len(fs)}", ""]
    for f in fs:
        lines.append(f"- [{f['kind']}] {f['text']}")
    if smp:
        lines += ["", f"Samples: {len(smp)}; board API max {max(x['board_s'] for x in smp):.2f} s, "
                      f"median {sorted(x['board_s'] for x in smp)[len(smp) // 2]:.2f} s; hub RSS max {max(x['hub_rss_mb'] for x in smp)} MB; "
                      f"data {smp[0]['data_mb']} -> {smp[-1]['data_mb']} MB", f"Restart: {m.get('restart')}"]
    (STATE / "report.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


PHASES["final"] = ph_final
PHASES["report"] = ph_report


def main(argv: list[str]) -> int:
    STATE.mkdir(parents=True, exist_ok=True)
    progress = load(PROGRESS, {"done": []})
    todo = argv or [k for k in PHASES if k not in progress["done"]]
    with sync_playwright() as pw:
        br = Browsers(pw)
        try:
            for name in todo:
                print(f"== {name}")
                t0 = time.time()
                try:
                    PHASES[name](br)
                except Exception as e:  # noqa: BLE001
                    traceback.print_exc()
                    finding("phase_failed", f"{name}: {type(e).__name__}: {str(e)[:300]}")
                    return 1
                if name not in progress["done"]:
                    progress["done"].append(name)
                save(PROGRESS, progress)
                print(f"   ok ({time.time() - t0:.0f} s)  blocked={len(br.blocked)} errors={len(br.errors)}")
                for x in br.errors[-10:]:
                    print("   err:", x)
                br.errors.clear()
        finally:
            if br.blocked:
                finding("fence", f"{len(br.blocked)} request(s) to hosts outside the LAN", sample=br.blocked[:10])
            br.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
