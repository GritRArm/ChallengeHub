"""Teacher screenshots for the Challenge Hub manuals (screens-1): CATALOGUE.md sections B, D, E, F.

Re-runnable. It builds its own servers, takes every picture, and stops what it started (by PID):
  * a demo copy of /home/ubuntu/challenge_hub_demo on port 8097 (the live demo on 8090 is only READ, via a SQLite backup);
  * a fresh hub on port 8096 connected to a throw-away Gogs 0.14.4 container (tests/e2e/gogs_dev.py).

    .venv/bin/python docs/manuals/tools/pictures/teacher_shots.py [--phase fresh|demo|all] [--only name,name]

Pictures go to docs/manuals/assets/screens/ (desktop 1440x900 scale 1, phone 390x844 scale 2, TV 1920x1080).
No passwords or tokens are typed into a picture except throw-away ones: the demo copy and the fresh hub are deleted
after the run, the Gogs container is removed, and the one "wrong token" is a made-up string.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[4]
OUT = ROOT / "docs/manuals/assets/screens"
PY = ROOT / ".venv/bin/python"
DEMO_SRC = Path("/home/ubuntu/challenge_hub_demo")
DEMO_PORT, FRESH_PORT = 8097, 8096
DEMO = f"http://127.0.0.1:{DEMO_PORT}"
FRESH = f"http://127.0.0.1:{FRESH_PORT}"
WORK = Path(os.environ.get("CHUB_SHOTS_WORK", tempfile.gettempdir())) / "chub-teacher-shots"
FRESH_TEACHER = ("mreyes", "Example-Pass-2468", "Maria Reyes", "MsReyes")
sys.path.insert(0, str(ROOT / "tests/e2e"))

MANIFEST: dict[str, dict] = {}
PIDS: list[int] = []
CLEANUP: list = []


# ----------------------------------------------------------------------------------------------- processes
def start_hub(cmd: list[str], port: int, log: Path) -> int:
    """Start a hub process detached from our process group; remember its PID; wait for /api/health."""
    f = open(log, "wb")
    p = subprocess.Popen(cmd, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
    PIDS.append(p.pid)
    for _ in range(120):
        try:
            if httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=1).status_code == 200:
                return p.pid
        except Exception:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"hub on {port} did not start, see {log}")


def stop_all() -> None:
    for pid in PIDS:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    for pid in PIDS:
        for _ in range(40):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.25)
        else:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    PIDS.clear()
    for fn in CLEANUP:
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            print("cleanup:", e)


def build_demo_copy() -> Path:
    """A consistent copy of the user's demo data folder (SQLite backup API, never writes to the source)."""
    dst = WORK / "demo"
    shutil.rmtree(dst, ignore_errors=True)
    dst.mkdir(parents=True)
    for n in os.listdir(DEMO_SRC):
        if n.startswith("hub.sqlite"):
            continue
        p = DEMO_SRC / n
        (shutil.copytree if p.is_dir() else shutil.copy2)(p, dst / n)
    a = sqlite3.connect(f"file:{DEMO_SRC}/hub.sqlite?mode=ro", uri=True)
    b = sqlite3.connect(dst / "hub.sqlite")
    a.backup(b)
    a.close()
    b.close()
    return dst


def demo_accounts(d: Path) -> dict:
    txt = (d / "DEMO-ACCOUNTS.txt").read_text()
    import re
    return {"teacher_pw": re.search(r"Teach-[0-9a-f]+", txt).group(0), "pw": re.search(r"Demo-[0-9a-f]+", txt).group(0)}


# ----------------------------------------------------------------------------------------------- browser helpers
class Shooter:
    def __init__(self, pw):
        self.browser = pw.chromium.launch()
        self.ctx = None
        self.page = None
        self.errors: list[str] = []

    def open(self, base: str, user: str, password: str, *, w=1440, h=900, scale=1, mobile=False, slug: str | None = None,
             theme: str | None = None):
        """New context + sign in through the real form. Only one context is alive at a time."""
        self.close()
        kw = dict(viewport={"width": w, "height": h}, device_scale_factor=scale)
        if mobile:
            kw.update(is_mobile=True, has_touch=True)
        self.ctx = self.browser.new_context(**kw)
        if slug:
            self.ctx.add_init_script(f"try {{ localStorage.setItem('chub.slug', '{slug}'); }} catch (e) {{}}")
        self.page = self.ctx.new_page()
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
        if user:
            self.login(base, user, password)
        return self.page

    def login(self, base, user, password):
        p = self.page
        p.goto(base + "/signin")
        p.fill("#si-user", user)
        p.fill("#si-pw", password)
        p.click("button.primary")
        p.wait_for_selector("header.hdr", timeout=20000)

    def close(self):
        if self.ctx:
            self.ctx.close()
            self.ctx = None

    def shot(self, name: str, what: str, how: str, *, full=False, settle=600, clip=None, element=None, keep_mouse=False):
        """Take OUT/<name>.png from the current page; no loading skeleton may be on screen."""
        p = self.page
        if not keep_mouse:
            p.mouse.move(2, 2)
        p.wait_for_timeout(settle)
        for _ in range(40):
            if not p.query_selector(".skel, .skeleton, [aria-busy='true']"):
                break
            p.wait_for_timeout(250)
        path = OUT / f"{name}.png"
        if element:
            p.locator(element).first.screenshot(path=str(path))
        else:
            p.screenshot(path=str(path), full_page=full, clip=clip)
        MANIFEST[name + ".png"] = {"shows": what, "how": how, "size": self.size(path)}
        print("  shot", name)

    @staticmethod
    def size(path: Path) -> str:
        from PIL import Image
        with Image.open(path) as im:
            return f"{im.width}x{im.height}"

    def scroll_modal(self, to_end=True):
        """Scroll the inner scroll area of the open dialog to its end (or start)."""
        self.page.evaluate("""(end) => { for (const e of document.querySelectorAll('[role=dialog] *')) {
            if (e.scrollHeight > e.clientHeight + 20 && /(auto|scroll)/.test(getComputedStyle(e).overflowY)) e.scrollTop = end ? e.scrollHeight : 0; } }""", to_end)
        self.page.wait_for_timeout(300)

    def goto(self, base: str, path: str, wait: str | None = None):
        """Open a path. Once in a while a cold load of a lazy teacher page shows "Page not found" (seen 2026-12-02, reported);
        a reload fixes it, and a picture of that error is never kept."""
        for attempt in range(3):
            self.page.goto(base + path)
            self.page.wait_for_timeout(500)
            if self.page.query_selector("text=Page not found") is None:
                break
            print("  (page not found on", path, "- reloading)")
        if wait:
            self.page.wait_for_selector(wait, timeout=20000)
        self.page.wait_for_timeout(400)


def api_client(base: str, user: str, password: str) -> httpx.Client:
    c = httpx.Client(base_url=base, headers={"X-CHUB": "1"}, timeout=30)
    r = c.post("/api/login", json={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return c


# ================================================================================================ fresh hub phase
def phase_fresh(S: Shooter) -> None:
    """Fresh hub on 8096: First steps (empty), connect to a real Gogs 0.14.4 container, wrong token, classes."""
    from gogs_dev import GogsDev
    print("fresh hub: starting Gogs dev container")
    g = GogsDev().start()
    CLEANUP.append(g.stop)
    bot = g.create_user("challenge-bot")
    d = WORK / "fresh"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    (d / "config.toml").write_text(f'[server]\nhost = "127.0.0.1"\nport = {FRESH_PORT}\n')
    start_hub([str(PY), "-m", "hub", "--data", str(d), "serve"], FRESH_PORT, WORK / "fresh.log")
    code = (d / "SETUP_CODE.txt").read_text().strip().splitlines()[-1].strip()
    r = httpx.post(FRESH + "/api/setup", headers={"X-CHUB": "1"},
                   json={"code": code, "username": FRESH_TEACHER[0], "password": FRESH_TEACHER[1],
                         "name": FRESH_TEACHER[2], "nickname": FRESH_TEACHER[3]})
    assert r.status_code == 200, r.text
    S.open(FRESH, FRESH_TEACHER[0], FRESH_TEACHER[1])
    S.goto(FRESH, "/", ".first ol")
    S.shot("home-first-steps", "Teacher Home on a fresh hub: the five First steps (none done) and an empty Needs you queue",
           "fresh hub (python -m hub serve) with only the first teacher created; nothing else done")

    # ---- Admin > Gogs: a wrong token first (the hub tests the token when it saves)
    S.goto(FRESH, "/admin/gogs", "#g-url")
    S.page.fill("#g-url", g.base_url)
    S.page.fill("#g-bot", "challenge-bot")
    S.page.fill("#g-tok", "0123456789abcdef0123456789abcdef01234567")      # made-up wrong token (example style)
    S.page.click("button:has-text('Save and test')")
    S.page.wait_for_selector("dialog input[type=password], .modal input[type=password], input[type=password] >> nth=1")
    S.page.locator("input[type=password]").last.fill(FRESH_TEACHER[1])
    S.page.click("[role=dialog] button.primary, dialog button.primary, .modal button.primary")
    S.page.wait_for_selector(".t-warn, .t-info", timeout=20000)
    S.shot("admin-gogs-refused", "Admin > Gogs after saving a wrong bot token: the warning that Gogs refused the token",
           "fresh hub + real Gogs 0.14.4 container; saved a made-up token with the teacher password; shows the hub's test result")

    # ---- the right token: connected
    S.goto(FRESH, "/admin/gogs", "#g-url")
    S.page.fill("#g-tok", bot.token)
    S.page.click("button:has-text('Save and test')")
    S.page.locator("input[type=password]").last.fill(FRESH_TEACHER[1])
    S.page.click("[role=dialog] button.primary, dialog button.primary, .modal button.primary")
    S.page.wait_for_selector(".t-info", timeout=20000)
    S.goto(FRESH, "/admin/gogs", "#g-url")
    S.page.wait_for_selector(".chip.ok")
    S.shot("admin-gogs", "Admin > Gogs, connected: address, bot user, write-only token (only its last four characters are hinted)",
           "fresh hub + real Gogs 0.14.4 container; saved the challenge-bot token of the throw-away container (deleted after the run)")

    # ---- classes, then First steps with Gogs and classes ticked
    c = api_client(FRESH, FRESH_TEACHER[0], FRESH_TEACHER[1])
    for cohort, name in ((2026, "10A"), (2026, "10B")):
        assert c.post("/api/classes", json={"cohort": cohort, "name": name}).status_code in (200, 201)
    S.goto(FRESH, "/", ".first li.ok")
    S.shot("home-first-steps-ticked", "First steps with Connect Gogs and Add your classes ticked (Done); the next step is highlighted",
           "same fresh hub after connecting the Gogs container and adding classes 10A and 10B")


# ================================================================================================ demo phase
def phase_demo(S: Shooter, acc: dict, only: set[str]) -> None:
    """The demo copy on 8097: sections B (admin), D (images), E (challenge), F (board). Order matters: later sections
    use photos and challenges that earlier ones add to the COPY (never to the live demo)."""
    ctx = {"acc": acc, "t": ("msrivera", acc["teacher_pw"])}
    for name, fn in (("B", sec_b), ("D", sec_d), ("E", sec_e), ("F", sec_f)):
        if not only or name in only:
            print("section", name)
            try:
                fn(S, ctx)
            except Exception:
                if S.page:
                    S.page.screenshot(path=str(WORK / f"fail-{name}.png"))
                raise


def T(S: Shooter, ctx, *, slug="fruit-2026", w=1440, h=900, scale=1, mobile=False):
    """Open a browser signed in as the demo teacher."""
    return S.open(DEMO, ctx["t"][0], ctx["t"][1], w=w, h=h, scale=scale, mobile=mobile, slug=slug)


# ------------------------------------------------------------------------------------------------ B
def sec_b(S: Shooter, ctx) -> None:
    T(S, ctx)
    S.goto(DEMO, "/", ".item")
    S.page.wait_for_selector(".lr")
    S.shot("home-teacher", "Teacher Home with a running challenge (Fruit Detect 2026): next eval, counters, Needs you, leaders",
           "demo copy, signed in as the demo teacher, challenge Fruit Detect 2026 selected; full page (taller than one screen)",
           full=True)
    T(S, ctx, slug="team-vision")
    S.goto(DEMO, "/", ".item")
    S.page.wait_for_selector(".lr")
    S.shot("home-needs-you", "The Needs you queue: sign-ups waiting, a group proposal, validator photos, flags, an alert",
           "demo copy, challenge Team Vision Cup; element screenshot of the whole Needs you card (it is taller than one screen)",
           element="section.need")
    T(S, ctx)
    S.goto(DEMO, "/admin", ".ul")
    S.page.click("[role=tab]:has-text('Active')")
    S.page.wait_for_selector("li.u:has-text('Aiko')")
    S.shot("admin-people", "Admin > People, Active tab: every active account with Gogs, role and Manage", "demo copy")
    S.page.click("[role=tab]:has-text('Waiting')")
    S.page.wait_for_selector("li.u.pend")
    S.shot("admin-people-pending", "People, Waiting tab: sign-ups with the role select, Approve and Reject",
           "demo copy; the demo has three waiting sign-ups")
    S.page.click("[role=tab]:has-text('Active')")
    row = S.page.locator("li.u", has=S.page.locator("b", has_text="Priya")).first
    row.scroll_into_view_if_needed()
    row.get_by_role("button", name="Manage").click()
    S.page.wait_for_selector(".mi")
    S.shot("admin-people-menu", "A person's Manage menu: reset password, change role, unlink Gogs, disable, remove",
           "demo copy, Active tab, Manage clicked on the row of Priya")
    S.page.keyboard.press("Escape")
    S.goto(DEMO, "/admin/audit", ".page")
    S.shot("admin-audit", "Admin > Audit log", "demo copy, taken before any change of this session; the row 'Config changed outside site: server.port 8090 -> 8097' comes from serving the copy on port 8097")
    S.goto(DEMO, "/admin", ".ul")
    S.page.click("[role=tab]:has-text('Active')")
    row = S.page.locator("li.u", has=S.page.locator("b", has_text="Ben")).first
    row.get_by_role("button", name="Manage").click()
    S.page.click(".mi:has-text('Reset password')")
    S.page.click("[role=dialog] button.primary")
    S.page.wait_for_selector("[data-testid=temp-pw]")
    S.shot("admin-temp-password", "The temporary password shown once after a reset",
           "demo copy; reset the password of the demo student Ben (a throw-away password of a throw-away copy)")
    S.page.click("button:has-text('I have copied it')")
    S.goto(DEMO, "/admin/classes", ".t-list")
    S.shot("admin-classes", "Admin > Classes: add a year and class, switch classes on or off", "demo copy")
    S.goto(DEMO, "/admin/site", "main, .page")
    S.shot("admin-site", "Admin > Site settings", "demo copy")
    S.goto(DEMO, "/admin/health", ".page")
    S.page.wait_for_selector("text=Calibrate again")
    S.shot("admin-health", "Admin > Health: engine, sandbox, Gogs, disk, clock, jobs, audit chain, calibrate, backups", "demo copy")
    S.goto(DEMO, "/c/fruit-2026/admin/entrants", ".page")
    S.page.wait_for_selector("text=Baseline")
    S.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    S.shot("admin-entrants", "Admin > Entrants, scrolled to the end of the list: baseline, test entry and the banned student, with Manage", "demo copy, challenge Fruit Detect 2026; page scrolled to the bottom")


def imgs_ready(S: Shooter, sel="img") -> None:
    """Wait until every picture on the page has really loaded (no half-drawn grid in a screenshot)."""
    for _ in range(60):
        if S.page.evaluate("[...document.querySelectorAll('%s')].every(i => i.complete && i.naturalWidth > 0)" % sel):
            return
        S.page.wait_for_timeout(250)


def make_fresh_photos(n: int, seed_base: int, folder: Path) -> list[tuple[Path, list[list[int]]]]:
    """Generated fruit photos (hub/demo/scenes.py, the same generator as the demo) with seeds the demo never used."""
    sys.path.insert(0, str(ROOT))
    from hub.demo.scenes import scene
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for i in range(n):
        img, boxes = scene(i, seed_base)
        path = folder / f"table-{seed_base + i}.jpg"
        img.save(path, "JPEG", quality=88)
        out.append((path, boxes))
    return out


def make_yolo_zip(path: Path, photos, w=640, h=480) -> None:
    """A YOLO zip: images/train, labels/train, data.yaml with class names. One image has no label file, one label has no image,
    one image has an empty label (a negative), one box uses class 3 'pear' that the challenge does not have."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("data.yaml", "path: .\ntrain: images/train\nnames:\n  0: apple\n  1: banana\n  2: orange\n  3: pear\n")
        for k, (p, boxes) in enumerate(photos):
            z.write(p, f"images/train/{p.name}")
            if k == len(photos) - 1:
                continue                                               # an image without a label file
            lines = []
            for j, b in enumerate(boxes):
                x1, y1, x2, y2, c = b
                if k == 1 and j == 0:
                    c = 3                                              # a pear
                lines.append(f"{c} {(x1 + x2) / 2 / w:.6f} {(y1 + y2) / 2 / h:.6f} {(x2 - x1) / w:.6f} {(y2 - y1) / h:.6f}")
            if k == 2:
                lines = []                                             # an empty label file = a picture with no fruit
            z.writestr(f"labels/train/{p.stem}.txt", "\n".join(lines) + ("\n" if lines else ""))
        z.writestr("labels/train/table-orphan.txt", "0 0.5 0.5 0.2 0.2\n")   # a label without a picture


def sec_d(S: Shooter, ctx) -> None:
    work = WORK / "photos"
    shutil.rmtree(work, ignore_errors=True)
    T(S, ctx)
    S.goto(DEMO, "/images", ".tile")
    imgs_ready(S, ".tile img")
    S.shot("lib-overview", "Images: folder tree with the pools of each challenge, status filters, search and the photo grid",
           "demo copy, All images")

    for i in range(3):
        S.page.locator(".tile .chk").nth(i + 1).click()
    S.page.wait_for_selector(".bar")
    S.shot("lib-selected", "Three photos selected: the bar with Label them, Mark reviewed, Send to, Move to",
           "demo copy, All images; the check circle of three photos clicked")
    S.page.keyboard.press("Escape")

    S.page.click(".side :text('Validator photos')")
    S.page.wait_for_selector(".tile .vf")
    imgs_ready(S, ".tile img")
    S.shot("lib-validator-photos", "The Validator photos inbox: photos sent by validators or students with Accept and Reject",
           "demo copy, folder Validator photos (8 photos waiting)")

    # ---- the labeling window
    S.goto(DEMO, "/images", ".tile")
    imgs_ready(S, ".tile img")
    S.page.locator(".tile .main").first.click()
    S.page.wait_for_selector("[data-lm]")
    S.page.wait_for_selector("[data-lm] canvas, [data-lm] .cv img", timeout=15000)
    S.page.wait_for_timeout(1200)
    box = S.page.locator("[data-lm] .cv").bounding_box()
    S.page.keyboard.press("1")
    S.page.mouse.move(box["x"] + box["width"] * 0.46, box["y"] + box["height"] * 0.40)
    S.page.wait_for_timeout(300)
    S.shot("label-window", "The labeling window: class chips with keys, boxes, crosshair, footer with shortcuts",
           "demo copy, first photo of All images (reviewed, with boxes), key 1 pressed, mouse over the picture", settle=300, keep_mouse=True)
    S.page.mouse.move(2, 2)
    if S.page.query_selector("[data-lm] button[aria-label='Boxes and versions'][aria-pressed=false]"):
        S.page.click("[data-lm] button[aria-label='Boxes and versions']")
    S.page.wait_for_timeout(500)
    S.shot("label-window-drawer", "The labeling window with the side panel: boxes list, warnings, versions, pre-label",
           "demo copy, same window, side panel open", settle=300)
    S.page.keyboard.press("Escape")

    # ---- upload dialog: 5 fresh generated photos + one the demo already has (a near duplicate)
    ups = make_fresh_photos(5, 77100, work / "up")
    from hub.demo.scenes import scene
    img0, _ = scene(0, 9100)
    dup = work / "up" / "table-again.jpg"
    img0.save(dup, "JPEG", quality=90)
    S.goto(DEMO, "/images", ".tile")
    S.page.click("button:has-text('Upload photos')")
    S.page.wait_for_selector("[role=dialog] input[type=file]", state="attached")
    S.page.set_input_files("[role=dialog] input[type=file]", [str(p) for p, _ in ups] + [str(dup)])
    S.page.wait_for_selector("[role=dialog] .chip:has-text('new')", timeout=30000)
    for _ in range(60):
        if not S.page.query_selector("[role=dialog] [role=progressbar]"):
            break
        S.page.wait_for_timeout(300)
    S.shot("lib-upload", "The upload dialog after choosing six photos: each row says new, duplicate or near-duplicate",
           "demo copy; five new generated photos and one regenerated copy of a demo photo chosen with the file chooser")
    S.page.click("[role=dialog] button:has-text('Done')")

    # ---- YOLO zip import
    zp = work / "fruit-labelled.zip"
    make_yolo_zip(zp, make_fresh_photos(8, 77300, work / "zip"))
    S.goto(DEMO, "/images", ".tile")
    S.page.click("button:has-text('Import YOLO zip')")
    S.page.wait_for_selector("[role=dialog] input[type=file]", state="attached")
    S.page.set_input_files("[role=dialog] input[type=file]", str(zp))
    S.page.wait_for_selector("[role=dialog] button:has-text('Read the zip')")
    S.shot("lib-import-1", "Import YOLO zip, step 1: the zip is chosen, ready to read", "demo copy; zip made by the script from generated photos")
    S.page.click("[role=dialog] button:has-text('Read the zip')")
    S.page.wait_for_selector("[role=dialog] .t-tiles")
    S.page.wait_for_timeout(500)
    S.scroll_modal()
    S.shot("lib-import-2", "Import step 2: the report (images, with labels, without labels, labels without image, empty labels), the class matching (pear is left out) and the Import button; the dialog is scrolled to its end",
           "demo copy; the zip has a label without picture, a picture without label, an empty label and a class (pear) the challenge lacks")
    S.page.click("[role=dialog] button:has-text('Import 7 images'), [role=dialog] button:has-text('Import 8 images')")
    S.page.wait_for_selector("[role=dialog] h2:has-text('Imported')", timeout=60000)
    S.page.wait_for_timeout(1200)
    S.scroll_modal()
    S.shot("lib-import-3", "Import step 3: done, with the result tiles (new, duplicates, labeled, negatives, to review)", "demo copy, after Import")
    S.page.keyboard.press("Escape")

    # ---- Send to: unreviewed + reviewed photos. A small folder keeps the list on one row, so the dialog fits on the screen
    # (the dialog opens inside the sticky action bar: with a long grid it would sit below the bottom edge of the window).
    api = api_client(DEMO, *ctx["t"])
    def lib_ids(q, status=""):
        return [i["id"] for i in api.get("/api/library/images", params={"folder": "all", "q": q, "status": status, "limit": 20}).json()["images"]]
    unrev = lib_ids("table-7710")[:2] + lib_ids("table-773")[:1]
    rev = lib_ids("fruit-27")[:2]
    fid = api.post("/api/library/folders", json={"name": "Mixed photos"}).json()["folder"]["folder_id"]
    assert api.post(f"/api/library/folders/{fid}/add", json={"image_ids": unrev + rev}).status_code == 200
    S.goto(DEMO, "/images", ".tile")
    S.page.click(".side :text('Mixed photos')")
    S.page.wait_for_selector(".tile")
    S.page.wait_for_timeout(600)
    imgs_ready(S, ".tile img")
    S.page.keyboard.press("Control+a")
    S.page.wait_for_selector(".bar")
    S.page.locator(".bar select[aria-label='Challenge']").select_option(label="Fruit Detect 2026")
    S.page.locator(".bar select[aria-label='Pool']").select_option(value="sample")
    S.page.click(".bar button:has-text('Send')")
    S.page.wait_for_selector("[role=dialog]")
    S.page.evaluate("window.scrollTo(0, 0)")
    S.page.wait_for_timeout(600)
    S.shot("x-lib-send-refused-actual", "PRODUCT PROBLEM, as the product really draws it: the refusal dialog opens inside the sticky action bar "
           "(its backdrop-filter becomes the containing block of the fixed dialog), so it is not centred and runs off the bottom of the window",
           "same state as lib-send-refused, no changes. Use lib-send-refused for the manual")
    # The dialog is drawn inside the action bar, whose backdrop-filter makes it the containing block of the fixed dialog. The
    # script only switches that filter off in the browser (no product file is touched) so the dialog is centred as intended.
    S.page.add_style_tag(content=".bar { backdrop-filter: none !important; -webkit-backdrop-filter: none !important; }")
    S.page.wait_for_timeout(500)
    S.shot("lib-send-refused", "Send to: the dialog listing the photos that cannot go into the pool, with the reason for each (dialog centred as intended; see the x- picture and the report for the real clipping problem)",
           "demo copy; a folder 'Mixed photos' with three photos that are not reviewed and two reviewed ones, all selected (Ctrl+A), Send to Fruit Detect 2026 / Sample; only the unreviewed ones are listed")
    S.page.keyboard.press("Escape")

    T(S, ctx)
    S.goto(DEMO, "/c/fruit-2026/data/export", ".page")
    S.page.wait_for_selector("#ex-s option:has-text('·')", state="attached")
    S.page.wait_for_selector(".t-tiles")
    S.shot("data-export", "The YOLO export page", "demo copy, challenge Fruit Detect 2026")

    T(S, ctx, w=390, h=844, scale=2, mobile=True)
    first_id = lib_ids("fruit-278")[0]
    S.goto(DEMO, f"/images?label={first_id}", "[data-lm]")
    S.page.wait_for_timeout(1800)
    S.shot("label-phone", "The labeling window on a phone (390x844, scale 2) with boxes", "demo copy, photo fruit-278.jpg opened through ?label=<id>, phone viewport", settle=300)


def sec_e(S: Shooter, ctx) -> None:
    T(S, ctx)
    # ---- the wizard (makes a new draft "Spring Fruit Cup" in the copy, with the photos of the folder "Fruit photos")
    S.goto(DEMO, "/challenges/new", "#nc-title")
    S.page.fill("#nc-title", "Spring Fruit Cup")
    S.page.wait_for_timeout(300)
    S.shot("newch-1", "New challenge, step 1: name and type (each student alone or teams, start from empty or a copy)",
           "demo copy, /challenges/new, name typed")
    S.page.click("button:has-text('Next')")
    S.page.wait_for_selector("#nc-class")
    for c in ("apple", "banana", "orange"):
        S.page.fill("#nc-class", c)
        S.page.keyboard.press("Enter")
    S.page.fill("#nc-spec", "Find every apple, banana and orange on the table.\n\n- Push miner.py and model.onnx to your Gogs repository.\n- Evals run every 15 minutes.")
    S.page.wait_for_timeout(300)
    S.shot("newch-2", "New challenge, step 2: classes as chips (the number is the class id) and the optional task text",
           "demo copy; classes apple, banana, orange typed with Enter; task text typed")
    S.page.click("button:has-text('Next')")
    S.page.wait_for_selector("#nc-folder")
    S.page.wait_for_timeout(500)
    S.page.locator("#nc-folder").select_option(label=S.page.locator("#nc-folder option", has_text="Fruit photos").first.inner_text())
    S.page.wait_for_timeout(1200)
    S.shot("newch-3", "New challenge, step 3: how long, the library folder and the automatic Sample / Live / Final split estimate",
           "demo copy; 2 weeks (default); the folder Fruit photos chosen")
    S.page.click("button:has-text('Create challenge')")
    S.page.wait_for_selector("text=Open it now", timeout=60000)
    S.page.wait_for_timeout(800)
    S.shot("newch-done", "New challenge done: ready as a draft, with the split result and the buttons Open it now / Look at the control panel first",
           "demo copy; after Create challenge")

    # ---- Control (running challenge Fruit Detect 2026, and the draft Spring 2027 for the checklist)
    S.goto(DEMO, "/c/fruit-2026/control", ".glass.status, .ctrl")
    S.page.wait_for_selector("text=Setup checklist")
    S.page.wait_for_selector("text=Run eval now")
    S.shot("control-overview", "Control: status card with the lifecycle buttons, Everyday settings and the setup checklist, Advanced below",
           "demo copy, running challenge Fruit Detect 2026")
    S.goto(DEMO, "/c/spring-2027/control", ".ctrl")
    S.page.wait_for_selector("text=Setup checklist")
    S.page.wait_for_selector("a:has-text('Fix'), button:has-text('Fix')")
    S.shot("control-checklist", "The setup checklist of a draft with red and orange items and a Fix link on each; Open is disabled until the red items are fixed",
           "demo copy, draft challenge Spring 2027 (no images in its pools)")
    S.goto(DEMO, "/c/fruit-2026/control", ".ctrl")
    S.page.wait_for_selector("text=Setup checklist")
    S.page.click("button:has-text('Scoring'), [role=button]:has-text('Scoring')")
    S.page.wait_for_timeout(700)
    S.page.locator("text=Good defaults are set").first.evaluate("e => window.scrollTo(0, e.getBoundingClientRect().top + window.scrollY - 100)")
    S.page.wait_for_timeout(600)
    S.shot("control-advanced", "Control > Advanced with the Scoring group open", "demo copy, Fruit Detect 2026, Advanced > Scoring clicked and scrolled into view")
    S.page.click("button:has-text('Scoring'), [role=button]:has-text('Scoring')")      # close it again
    S.page.wait_for_timeout(500)
    S.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    S.page.wait_for_timeout(500)
    S.shot("control-tools", "Control > More tools: links to entrants, code, flags, ties, notes, re-run, export, grades CSV and the school pages",
           "demo copy, Fruit Detect 2026, scrolled to the end of Control")
    S.goto(DEMO, "/c/fruit-2026/control", ".ctrl")
    S.page.wait_for_selector("text=Setup checklist")
    S.page.click("button:has-text('Show on TV')")
    S.page.click("[role=dialog] button:has-text('Create TV link')")
    S.page.wait_for_selector("[role=dialog] code")
    S.shot("control-tv-link", "The Show on TV dialog with the read-only link (copy, open, replace, revoke)",
           "demo copy; Show on TV, link created (the key belongs to the throw-away copy)")
    S.page.keyboard.press("Escape")
    # ---- stop: type the short name
    S.page.click("button:has-text('Stop now')")
    S.page.wait_for_selector("[role=dialog] input")
    S.shot("control-confirm-stop", "Stop now: the dialog asks for the challenge short name (fruit-2026) before it ends the challenge",
           "demo copy; Stop now... clicked, nothing typed or confirmed")
    S.page.keyboard.press("Escape")
    # ---- save bar, review, announcement (changes the copy, never the live demo)
    S.page.fill("#f-interval_min", "15")
    S.page.wait_for_selector(".savebar")
    S.shot("control-savebar", "A changed setting (Eval every 10 -> 15 min): the save bar at the bottom with Undo and Save & announce",
           "demo copy, Fruit Detect 2026, Eval every changed to 15, not saved yet")
    S.page.click(".savebar button.primary")
    S.page.wait_for_selector("[role=dialog] .diff")
    S.shot("control-review", "Review changes: every changed setting with old and new value before it is saved",
           "demo copy; Save & announce clicked")
    S.page.click("[role=dialog] button.primary")
    S.page.wait_for_selector("[role=dialog] textarea")
    S.page.wait_for_timeout(600)
    S.shot("control-announce", "The announcement composer, pre-filled from the change: audience chips, text, preview, Skip and Post",
           "demo copy; after Apply on the review dialog")
    S.page.click("[role=dialog] button:has-text('Skip')")


def scroll_to_text(S: Shooter, text: str, top: int = 90) -> None:
    S.page.locator(f"text={text}").first.evaluate(f"e => window.scrollTo(0, e.getBoundingClientRect().top + window.scrollY - {top})")
    S.page.wait_for_timeout(500)


def sec_f(S: Shooter, ctx) -> None:
    T(S, ctx, slug="team-vision")
    S.goto(DEMO, "/c/team-vision/groups", ".page")
    S.page.wait_for_selector("text=Without a group")
    S.shot("groups", "Groups page of a group-mode challenge (Team Vision Cup): groups with members, leader crown, move and remove, students without a group, add groups",
           "demo copy, Team Vision Cup > Groups")
    scroll_to_text(S, "Pandas", 110)
    S.shot("groups-proposal", "A student group proposal waiting for the teacher (Pandas) with Approve and Reject", "demo copy, Team Vision Cup > Groups, scrolled to the proposal")

    T(S, ctx)
    S.goto(DEMO, "/c/fruit-2026/board", ".row .c")
    S.page.wait_for_timeout(1500)
    S.shot("board", "The board (teacher view): header with countdown, legend, eval header row, ranked rows with eval cards",
           "demo copy, Fruit Detect 2026 > Board")
    S.shot("board-legend", "The legend bar (card colours, latency dots, how to read a card, Newest / Oldest) with the header row and the first two rows",
           "demo copy, Fruit Detect 2026 > Board; region 1440x300 at the top of the legend (the legend is a bar of the page)",
           clip={"x": 0, "y": 56, "width": 1440, "height": 420})
    # a red card: hover shows the reason
    S.page.evaluate("document.querySelectorAll('.row')[12].scrollIntoView({block: 'center'})")
    S.page.wait_for_timeout(500)
    card = S.page.locator(".row:has-text('Ravi') .c.own_fail").first
    card.hover()
    S.page.wait_for_timeout(900)
    S.shot("board-card-hover", "Hovering a red card (own fault): the tip with the eval number, the reason and the image where it failed",
           "demo copy, row of Ravi, mouse over a red card", keep_mouse=True, settle=200)
    S.page.mouse.move(2, 2)
    S.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    S.page.wait_for_timeout(700)
    S.shot("board-chips", "Rows with chips below the ranked list: Too slow (excluded for latency), Banned, the baseline and the teacher test entry; they have no rank",
           "demo copy, Fruit Detect 2026 > Board scrolled to the end (teacher-only rows included)")
    S.goto(DEMO, "/c/fruit-2026/board", ".row .c")
    S.page.click("button:has-text('Chart'), a:has-text('Chart')")
    S.page.wait_for_selector("svg, canvas")
    S.page.wait_for_timeout(1500)
    S.shot("board-chart", "Board > Chart: score over evals per entrant with the commit lines", "demo copy, Fruit Detect 2026 > Board > Chart tab")

    T(S, ctx, slug="starter-round")
    S.goto(DEMO, "/c/starter-round/board", "text=Final ranking")
    S.page.wait_for_timeout(800)
    S.shot("board-final", "Board > Final ranking of the finalized challenge Starter Round: final eval, window and total (blend)",
           "demo copy, the demo's finalized challenge Starter Round (groups)")

    T(S, ctx, w=390, h=844, scale=2, mobile=True)
    S.goto(DEMO, "/c/fruit-2026/board", ".row .c")
    S.page.wait_for_timeout(1500)
    S.shot("board-phone", "The board on a phone (390x844, scale 2)", "demo copy, Fruit Detect 2026 > Board, phone viewport")

    # ---- TV: a read-only link made in Control, opened without signing in at 1920x1080
    api = api_client(DEMO, *ctx["t"])
    tv = api.post("/api/challenges/fruit-2026/tv-link", json={}).json()["url"]
    S.open(DEMO, "", "", w=1920, h=1080)
    S.page.goto(DEMO + tv)
    S.page.wait_for_selector(".tv .row .c", timeout=20000)
    S.page.wait_for_timeout(2500)
    S.shot("tv-board", "The TV board at 1920x1080 opened with a read-only TV link (no sign-in)", "demo copy; link made with Show on TV > Create TV link, opened in a fresh browser without login", settle=300)

    # ---- student pages: My evals, an eval detail, the gallery
    S.open(DEMO, "aiko", ctx["acc"]["pw"], slug="fruit-2026")
    S.goto(DEMO, "/c/fruit-2026/evals", ".tr")
    S.page.wait_for_timeout(1200)
    S.shot("evals-mine", "A student's My evals: summary tiles, score chart and the table of evals", "demo copy, signed in as the demo student Aiko")
    S.page.locator(".tr").first.click()
    S.page.wait_for_selector(".tile img")
    imgs_ready(S, ".tile img")
    S.page.wait_for_timeout(800)
    S.shot("eval-detail", "One eval: score tiles, per-class AP, latency and logs", "demo copy, Aiko, first row of My evals")
    scroll_to_text(S, "Ground truth", 150) if S.page.query_selector("text=Ground truth") else S.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    S.page.wait_for_timeout(600)
    imgs_ready(S, ".tile img")
    S.shot("eval-gallery", "The eval gallery with ground truth, hits, false alarms and misses", "demo copy, Aiko, eval detail scrolled to the gallery")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", default="all")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(Path(__file__).parent))
    manifest_path = OUT / "manifest-teacher.json"
    if manifest_path.exists() and a.phase != "all":
        MANIFEST.update(json.loads(manifest_path.read_text()))
    try:
        with sync_playwright() as pw:
            S = Shooter(pw)
            if a.phase in ("fresh", "all"):
                phase_fresh(S)
            if a.phase in ("demo", "all"):
                d = build_demo_copy()
                start_hub([str(PY), "-m", "hub", "--data", str(d), "demo", "--port", str(DEMO_PORT)], DEMO_PORT, WORK / "demo.log")
                phase_demo(S, demo_accounts(d), set(filter(None, a.only.upper().split(','))))
            S.close()
    finally:
        stop_all()
        manifest_path.write_text(json.dumps(dict(sorted(MANIFEST.items())), indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
