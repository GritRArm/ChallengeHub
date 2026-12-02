"""Click through the real actions of every role on a demo hub, like a person would, in one browser engine.

Each flow signs in through the API, works only through the page (clicks, typing, uploads), then checks the result through
the API. Records page errors, failed requests (>= 500) and a screenshot per flow. Flows change data (they approve people,
create challenges, delete an eval): run them on a COPY of the demo, never on the live one. The first flow also checks the
page really is an insecure origin. Passwords come from the environment (see common.py and README.md).

Run: python flows.py --base http://172.17.0.1:8097 --engine webkit --out DIR [flow names...]
"""
from __future__ import annotations

import io
import json
import re
import sys
import time
import traceback
from pathlib import Path

from PIL import Image
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import common as C  # noqa: E402

_ap = C.base_args(__doc__.split("\n")[0])
_ap.add_argument("only", nargs="*", help="flow names to run (default: all)")
_a = _ap.parse_args()
BASE, OUT, ENGINE = C.check_base(_a.base), Path(_a.out), _a.engine
ONLY = set(_a.only)
PW_T, PW = C.env("CHUB_SITECHECK_TEACHER_PW"), C.env("CHUB_SITECHECK_PW")
OUT.mkdir(parents=True, exist_ok=True)
RESULTS: list[dict] = []
expect.set_options(timeout=15000)


class Ctx:
    def __init__(self, browser, who, pwd, width=1280):
        self.ctx = browser.new_context(viewport={"width": width, "height": 860})
        self.who = who
        if who:
            r = self.ctx.request.post(BASE + "/api/login", data={"username": who, "password": pwd}, headers={"X-CHUB": "1"})
            assert r.status == 200, f"login {who}: {r.status} {r.text()[:200]}"
        self.page = self.ctx.new_page()
        self.errors: list[str] = []
        self.page.on("pageerror", lambda e: None if C.nav_noise(str(e)) else self.errors.append(f"pageerror: {e}"[:300]))
        self.page.on("response", lambda r: self.errors.append(f"http {r.status} {r.request.method} {r.url.replace(BASE, '')}"[:200])
                     if r.status >= 500 else None)

    def go(self, path):
        self.page.goto(BASE + path, wait_until="networkidle")
        return self.page

    def api(self, method, path, data=None):
        r = self.ctx.request.fetch(BASE + path, method=method, data=data, headers={"X-CHUB": "1"})
        try:
            return r.status, r.json()
        except Exception:  # noqa: BLE001
            return r.status, {}

    def close(self):
        self.ctx.close()


def flow(name):
    def deco(fn):
        fn.flow_name = name
        FLOWS.append(fn)
        return fn
    return deco


FLOWS = []


# ----------------------------------------------------------------------------------------------- teacher
@flow("home_review_link_opens_users")
def f_review(b):
    c = Ctx(b, "msrivera", PW_T)
    p = c.go("/")
    item = p.locator(".item", has_text="Sign-ups waiting")
    item.get_by_role("button", name="Review").click()
    p.wait_for_url(re.compile(r"/c/[\w-]+/admin$"))
    expect(p.get_by_text("jonas", exact=False).first).to_be_visible()
    return c


@flow("home_approve_all_then_leave_at_once")
def f_approve(b):
    c = Ctx(b, "msrivera", PW_T)
    p = c.go("/")
    p.locator(".item", has_text="Sign-ups waiting").get_by_role("button", name="Approve all").click()
    p.get_by_role("link", name="Board").first.click()                 # leave Home before the 10 s undo window ends
    p.wait_for_timeout(1500)
    st, r = c.api("GET", "/api/users?status=pending")
    assert st == 200 and len(r["users"]) == 0, f"still pending: {[u['username'] for u in r['users']]}"
    return c


@flow("home_group_proposal_approve")
def f_group(b):
    c = Ctx(b, "msrivera", PW_T)
    p = c.go("/")
    p.locator(".item", has_text="Pandas").get_by_role("button", name="Approve").click()
    p.wait_for_timeout(10_800)                                         # the undo window
    st, r = c.api("GET", "/api/challenges/team-vision/groups")
    g = [x for x in r["groups"] if x["name"] == "Pandas"][0]
    assert g["status"] == "approved", g["status"]
    return c


@flow("control_save_and_announce")
def f_control(b):
    c = Ctx(b, "msrivera", PW_T)
    p = c.go("/c/fruit-2026/control")
    p.locator("#f-interval_min").fill("12")
    p.locator(".savebar").get_by_role("button", name="Save").click()
    dlg = p.get_by_role("dialog")
    expect(dlg.get_by_text("Review changes")).to_be_visible()
    dlg.get_by_role("button", name="Apply").click()
    expect(p.get_by_role("dialog").get_by_text("Announce the change")).to_be_visible()
    p.get_by_role("dialog").get_by_role("button", name="Post to announcements").click()
    expect(p.get_by_text("Saved and announced.")).to_be_visible()
    st, ch = c.api("GET", "/api/challenges/fruit-2026")
    assert ch["challenge"]["settings"]["interval_min"] == 12
    return c


@flow("new_challenge_wizard_three_steps_with_auto_split")
def f_new(b):
    c = Ctx(b, "msrivera", PW_T)
    p = c.go("/challenges")
    p.get_by_role("link", name="New challenge").first.click()
    p.wait_for_url(re.compile(r"/challenges/new"))
    p.locator("#nc-title").fill("Pets Cup 2027")
    p.get_by_role("button", name="Next").click()
    cls = p.locator("#nc-class")
    for k in ("cat", "dog"):
        cls.fill(k); cls.press("Enter")
    p.get_by_role("button", name="Next").click()
    p.get_by_role("radio", name=re.compile("2 weeks")).click()
    val = p.locator("#nc-folder").evaluate("s => [...s.options].find(o => o.textContent.includes('Fruit photos'))?.value || ''")
    assert val, "no 'Fruit photos' folder offered"
    p.locator("#nc-folder").select_option(val)
    expect(p.locator("#est-live")).not_to_have_text(re.compile(r"^0$"))
    p.get_by_role("button", name="Create challenge").click()
    expect(p.get_by_text(re.compile("Pets Cup 2027 is ready as a draft"))).to_be_visible(timeout=30000)
    st, ch = c.api("GET", "/api/challenges/pets-cup-2027")
    assert [x["key"] for x in ch["challenge"]["classes"]] == ["cat", "dog"], ch["challenge"]["classes"]
    assert ch["challenge"]["state"] == "draft" and ch["challenge"].get("end_at"), ch["challenge"].get("end_at")
    st, f = c.api("GET", "/api/library/folders")
    pools = {x["id"]: x["count"] for x in f["folders"] if x["id"].startswith("p:pets-cup-2027:")}
    assert pools.get("p:pets-cup-2027:live", 0) > 0 and pools.get("p:pets-cup-2027:final", 0) > 0, pools
    return c


@flow("duplicate_to_group_mode")
def f_dup(b):
    c = Ctx(b, "msrivera", PW_T)
    p = c.go("/c/fruit-2026/control")
    p.get_by_role("link", name="Duplicate").click()
    p.wait_for_url(re.compile(r"/challenges/new\?from=fruit-2026"))
    expect(p.locator("#nc-title")).to_have_value("Fruit Detect 2026 (copy)")
    p.locator("#nc-title").fill("Fruit Teams 2027")
    p.get_by_role("radio", name=re.compile("Teams")).click()
    p.get_by_role("button", name="Next").click()
    p.get_by_role("button", name="Next").click()
    p.get_by_role("button", name="Create challenge").click()
    expect(p.get_by_text(re.compile("Fruit Teams 2027 is ready as a draft"))).to_be_visible(timeout=30000)
    st, ch = c.api("GET", "/api/challenges/fruit-teams-2027")
    st2, src = c.api("GET", "/api/challenges/fruit-2026")
    assert ch["challenge"]["mode"] == "group" and ch["challenge"]["state"] == "draft"
    assert ch["challenge"]["settings"]["theta"] == src["challenge"]["settings"]["theta"]
    assert [x["key"] for x in ch["challenge"]["classes"]] == [x["key"] for x in src["challenge"]["classes"]]
    return c


@flow("library_label_window_draw_undo_save")
def f_label(b):
    c = Ctx(b, "msrivera", PW_T)
    p = c.go("/images?f=unsorted")
    p.locator(".tile .main").first.click()                                  # nothing selected: a click opens the labeling window
    dlg = p.get_by_role("dialog")
    cv = dlg.locator("canvas").first
    expect(cv).to_be_visible()
    iid = int(re.search(r"label=(\d+)", p.url).group(1))
    st, r0 = c.api("GET", f"/api/gt/images/{iid}/labels")
    before = len((r0.get("head") or {}).get("boxes") or [])
    p.keyboard.press("2")                                              # class 2
    bb = cv.bounding_box()
    def box(x, y):
        x0, y0 = bb["x"] + bb["width"] * x, bb["y"] + bb["height"] * y
        p.mouse.move(x0, y0); p.mouse.down(); p.mouse.move(x0 + 110, y0 + 80, steps=8); p.mouse.up()
    box(0.30, 0.30); box(0.55, 0.50)
    p.keyboard.press("Control+z")                                      # undo the second box
    p.keyboard.press("Control+s")
    p.wait_for_timeout(1500)
    st, r1 = c.api("GET", f"/api/gt/images/{iid}/labels")
    after = len((r1.get("head") or {}).get("boxes") or [])
    assert after == before + 1, (before, after)
    name0 = p.get_by_role("dialog").first.get_attribute("aria-label")
    p.keyboard.press("ArrowRight")
    p.wait_for_timeout(1200)
    assert p.get_by_role("dialog").first.get_attribute("aria-label") != name0, "→ did not move to the next image"
    p.keyboard.press("Escape")
    expect(p.get_by_role("dialog")).to_have_count(0)
    return c


@flow("library_select_and_send_to_pool")
def f_lib(b):
    c = Ctx(b, "msrivera", PW_T)
    st, f = c.api("GET", "/api/library/folders")
    fruit = [x for x in f["folders"] if x["name"] == "Fruit photos"][0]
    p = c.go(f"/images?f={fruit['id']}&s=reviewed")
    tiles = p.locator(".chk")
    expect(tiles.first).to_be_visible()
    tiles.nth(0).click()
    p.locator(".tile .main").nth(1).click()                                  # once one is selected, a click anywhere adds
    expect(p.get_by_text("2 selected")).to_be_visible()
    bar = p.get_by_role("toolbar")
    slug = bar.locator("select").first.evaluate("s => [...s.options].map(o => o.value).find(v => v === 'pets-cup-2027' || v === 'spring-2027') || ''")
    assert slug, "no draft challenge offered"
    bar.locator("select").first.select_option(slug)
    bar.locator("select").nth(1).select_option("live")
    def live():
        st, ff = c.api("GET", "/api/library/folders")
        return {x["id"]: x["count"] for x in ff["folders"]}.get(f"p:{slug}:live", 0)
    n0 = live()
    bar.get_by_role("button", name="Send").click()
    p.wait_for_timeout(2000)
    assert live() >= n0 + 1, (n0, live())
    return c


@flow("tv_link_create_and_watch")
def f_tv(b):
    c = Ctx(b, "msrivera", PW_T)
    p = c.go("/c/fruit-2026/control")
    p.get_by_role("button", name="Show on TV").click()
    p.get_by_role("dialog").get_by_role("button", name=re.compile(r"Create|New")).first.click()
    code = p.get_by_role("dialog").locator("code")
    expect(code).to_contain_text("/tv/fruit-2026?k=")
    url = code.inner_text().strip()
    anon = Ctx(b, None, None, width=1366)
    anon.page.goto(url, wait_until="networkidle")
    expect(anon.page.locator(".slot").first).to_be_visible()
    imgs = anon.page.locator(".tv img")
    broken = anon.page.evaluate("() => [...document.querySelectorAll('.tv img')].filter(i => i.complete && i.naturalWidth === 0).length")
    anon.page.screenshot(path=str(OUT / "tv_with_link.png"))
    c.errors += [f"anon {e}" for e in anon.errors]
    assert broken == 0, f"{broken} broken images on the TV board (of {imgs.count()})"
    anon.close()
    return c


# ----------------------------------------------------------------------------------------------- chat
@flow("chat_page_mention_photo_and_search")
def f_chat(b):
    c = Ctx(b, "msrivera", PW_T)
    p = c.go("/chat")
    p.get_by_text("general", exact=True).first.click()
    box = p.get_by_placeholder(re.compile("Message #general"))
    box.fill("Great work today @aiko — check eval 52")
    box.press("Enter")
    expect(p.locator(".msg", has_text="Great work today").first).to_be_visible()
    p.locator("input[type=file]").first.set_input_files({"name": "desk.png", "mimeType": "image/png", "buffer": _png()})
    p.wait_for_timeout(1500)
    box.fill("Our lab desk")
    box.press("Enter")
    msg = p.locator(".msg", has_text="Our lab desk").first
    expect(msg).to_be_visible()
    expect(msg.locator("img").first).to_be_visible(timeout=15000)
    p.keyboard.press("Control+k")
    q = p.get_by_label("Search text")
    q.fill("great work")
    hit = p.locator("mark", has_text=re.compile("great work", re.I)).first
    expect(hit).to_be_visible()
    hit.click()
    s = Ctx(b, "aiko", PW)
    st, r = s.api("GET", "/api/notifications?limit=10")
    assert any(n["kind"] in ("mention", "chat_mention") for n in r["notifications"]), [n["kind"] for n in r["notifications"]]
    s.close()
    return c


@flow("control_more_tools_reach_admin_and_code")
def f_tools(b):
    c = Ctx(b, "msrivera", PW_T)
    p = c.go("/c/fruit-2026/control")
    tools = p.get_by_role("region", name="More tools")
    tools.get_by_role("link", name="Health").click()
    p.wait_for_url(re.compile(r"/admin/health$"))
    p.goto(BASE + "/c/fruit-2026/control", wait_until="networkidle")
    p.get_by_role("region", name="More tools").get_by_role("link", name="Code", exact=True).click()
    p.wait_for_url(re.compile(r"/validate$"))
    for tab in ("Home", "Board", "Chat", "Images", "Control"):
        expect(p.locator("nav.tabs").get_by_role("link", name=re.compile(tab))).to_have_count(1)
    expect(p.locator("nav.tabs").get_by_role("link", name=re.compile("Groups"))).to_have_count(0)    # not group mode
    return c


# ----------------------------------------------------------------------------------------------- student
@flow("student_board_card_opens_eval_with_images")
def f_card(b):
    c = Ctx(b, "aiko", PW)
    p = c.go("/c/fruit-2026/board")
    p.locator(".row.me a.cell.go").first.click()
    p.wait_for_url(re.compile(r"/c/fruit-2026/evals/\d+$"))
    expect(p.locator(".kpi").first).to_be_visible()
    p.wait_for_timeout(1200)
    n = p.evaluate("() => [...document.querySelectorAll('img')].filter(i => i.complete && i.naturalWidth > 0 && i.src.includes('/api/evals/')).length")
    assert n > 0, "no eval images shown"
    return c


@flow("student_final_eval_after_finalize")
def f_final(b):
    c = Ctx(b, "aiko", PW)
    p = c.go("/c/starter-round/evals")
    p.get_by_role("link", name=re.compile("Final eval")).click()
    p.wait_for_url(re.compile(r"/c/starter-round/evals/final/\d+$"))
    expect(p.get_by_role("heading", name="Final eval")).to_be_visible()
    p.go_back(wait_until="networkidle")
    p.goto(BASE + "/c/starter-round/board?view=final", wait_until="networkidle")
    p.locator(".final a.open").first.click()
    p.wait_for_url(re.compile(r"/evals/final/\d+"))
    return c


@flow("student_themes_all")
def f_themes(b):
    c = Ctx(b, "aiko", PW)
    p = c.go("/settings/appearance")
    names = [x for x in p.locator("button.tc").evaluate_all("els => els.map(e => e.getAttribute('aria-label'))")]
    assert len(names) >= 9, names
    for nm in names:
        p.goto(BASE + "/settings/appearance", wait_until="networkidle")
        p.locator(f"button.tc[aria-label='{nm}']").click()
        p.wait_for_timeout(300)
        p.goto(BASE + "/c/fruit-2026/board", wait_until="networkidle")
        p.wait_for_timeout(600)
        p.screenshot(path=str(OUT / f"theme_{re.sub(r'[^a-z0-9]+', '_', nm.lower())}.png"))
    return c


@flow("student_check_repo_and_commit")
def f_commit(b):
    c = Ctx(b, "kenji", PW)
    p = c.go("/c/fruit-2026/model")
    p.get_by_role("button", name="Check repo").first.click()
    p.wait_for_url(re.compile(r"/model/check\?"))
    expect(p.locator(".why, .muted").filter(has_text=re.compile("pass|fail|Pass|Fail|ready|Ready|works|problem", re.I)).first).to_be_visible(timeout=60000)
    p.goto(BASE + "/c/fruit-2026/model", wait_until="networkidle")
    btn = p.get_by_role("button", name="Commit", exact=True).and_(p.locator(":enabled")).first
    if not btn.count():
        return c                                                       # every branch active already, or daily limit
    btn.click()
    p.get_by_role("dialog").get_by_role("button", name="Commit", exact=True).click()
    expect(p.get_by_role("dialog").get_by_role("button", name="Close")).to_be_visible(timeout=60000)
    return c


# ----------------------------------------------------------------------------------------------- validator
@flow("validator_contribute_photo_with_label")
def f_contrib(b):
    c = Ctx(b, "hana", PW)
    p = c.go("/c/fruit-2026/validate/contribute")
    img = Image.new("RGB", (640, 480), (90, 140, 60))
    for i in range(0, 640, 40):
        img.paste((200 - i // 4, 60 + i // 5, 30 + i // 6), (i, 100, i + 30, 380))
    buf = io.BytesIO(); img.save(buf, "JPEG", quality=92)
    p.locator("label.check input").check()
    p.locator("input[type=file]").set_input_files([
        {"name": "kitchen_apples.jpg", "mimeType": "image/jpeg", "buffer": buf.getvalue()},
        {"name": "kitchen_apples.txt", "mimeType": "text/plain", "buffer": b"0 0.5 0.5 0.2 0.3\n"},
    ])
    expect(p.locator(".t-list .chip.ok", has_text="Received")).to_be_visible(timeout=30000)
    expect(p.locator(".mine .row", has_text="kitchen_apples.jpg")).to_be_visible()
    t = Ctx(b, "msrivera", PW_T)
    st, r = t.api("GET", "/api/gt/inbox?state=pending")
    assert any(x.get("orig_name") == "kitchen_apples.jpg" for x in r["items"]), "not in the teacher's inbox"
    t.close()
    return c


@flow("validator_raise_flag")
def f_flag(b):
    c = Ctx(b, "hana", PW)
    p = c.go("/c/fruit-2026/validate/flags")
    p.get_by_role("button", name=re.compile("Raise a flag")).first.click()
    form = p.locator("form").last
    sel = form.locator("select").first
    opts = sel.locator("option").evaluate_all("els => els.map(e => e.value).filter(Boolean)")
    sel.select_option(opts[0])
    form.locator("textarea").first.fill("Predictions look identical to another entrant on eval 50.")
    form.get_by_role("button", name=re.compile("Send|Raise")).last.click()
    expect(p.get_by_text("Predictions look identical")).to_be_visible()
    return c


@flow("validator_home_and_nav")
def f_vnav(b):
    c = Ctx(b, "hana", PW)
    p = c.go("/")
    expect(p.get_by_text("Validator desk")).to_be_visible()
    p.get_by_role("link", name="Data").first.click()
    p.wait_for_url(re.compile(r"/validate$"))
    p.goto(BASE + "/c/fruit-2026/control", wait_until="networkidle")
    expect(p.get_by_text("Page not found")).to_be_visible()
    return c


@flow("teacher_delete_eval")
def f_del(b):
    c = Ctx(b, "msrivera", PW_T)
    st, r = c.api("GET", "/api/challenges/fruit-2026/board")
    n = max(col["number"] for col in r["columns"])
    p = c.go(f"/c/fruit-2026/evals/{n}?entrant={r['rows'][0]['entrant']['id']}")
    p.get_by_role("button", name="Delete eval").first.click()
    box = p.locator(".delbox")
    box.locator("input").nth(0).fill("Bad image in this eval")
    box.locator("input").nth(1).fill("fruit-2026")
    box.get_by_role("button", name="Delete eval").click()
    p.wait_for_url(re.compile(r"/c/fruit-2026/board"))
    st, r2 = c.api("GET", "/api/challenges/fruit-2026/board")
    assert n not in [col["number"] for col in r2["columns"]], "deleted eval still on the board"
    return c


@flow("teacher_invalidate_commit_notifies_student")
def f_inv(b):
    c = Ctx(b, "msrivera", PW_T)
    st, r = c.api("GET", "/api/challenges/fruit-2026/entrants")
    tom = [e for e in r["entrants"] if "Tom" in (e.get("name") or "")][0]
    p = c.go(f"/c/fruit-2026/validate?e={tom['id']}")
    p.get_by_role("button", name="Invalidate (score 0)").first.click()
    dlg = p.get_by_role("dialog")
    dlg.locator("textarea, input").first.fill("Copied another student's model")
    dlg.get_by_role("button", name=re.compile("Invalidate|Confirm|OK")).last.click()
    expect(p.get_by_text("Commit invalidated")).to_be_visible()
    s = Ctx(b, "tom", PW)
    st, n = s.api("GET", "/api/notifications?limit=10")
    assert any(x["kind"] == "commit_invalidated" for x in n["notifications"]), [x["kind"] for x in n["notifications"]]
    s.close()
    return c


@flow("teacher_rescore_from_control")
def f_rescore(b):
    c = Ctx(b, "msrivera", PW_T)
    p = c.go("/c/fruit-2026/control")
    p.get_by_role("button", name=re.compile("Repair tools")).click()
    p.locator(".rr", has_text="Re-score").get_by_role("button").click()
    p.get_by_placeholder(re.compile("reason|Reason")).first.fill("Fixed two labels")
    p.locator("input.mono, input[placeholder='fruit-2026']").last.fill("fruit-2026")
    p.get_by_role("button", name=re.compile("^Re-score$|Confirm")).last.click()
    expect(p.get_by_text("Re-score queued.")).to_be_visible()
    return c


@flow("teacher_challenge_page_and_finished_challenge")
def f_chpage(b):
    c = Ctx(b, "msrivera", PW_T)
    p = c.go("/c/starter-round")
    expect(p.get_by_text("You run this challenge")).to_be_visible()
    s = Ctx(b, "zoe", PW)
    s.go("/c/starter-round")
    expect(s.page.get_by_text("This challenge has ended")).to_be_visible()
    s.close()
    return c


def _png():
    img = Image.new("RGB", (300, 300), (40, 120, 200))
    for i in range(0, 300, 30):
        img.paste((220, 80 + i // 3, 60), (i, i, i + 30, i + 30))
    buf = io.BytesIO(); img.save(buf, "PNG")
    return buf.getvalue()


@flow("student_avatar_upload_on_account_page")
def f_avatar(b):
    c = Ctx(b, "mia", PW)
    p = c.go("/settings/gogs")
    p.locator("#ac-av").set_input_files({"name": "me.png", "mimeType": "image/png", "buffer": _png()})
    expect(p.get_by_text("Picture saved.")).to_be_visible()
    st, r = c.api("GET", "/api/me")
    assert r["user"].get("avatar"), r["user"]
    return c


@flow("signup_with_avatar_keeps_the_picture")
def f_signup(b):
    c = Ctx(b, None, None)
    p = c.go("/signup")
    p.locator("#sg-name").fill("Nina Park")
    p.locator("#sg-nick").fill("NinaP")
    p.locator("#sg-gogs").fill("http://192.168.45.220:3000/nina")
    p.locator("#sg-user").fill("ninapark")
    p.locator("#sg-pw").fill("Kiwi-Lamp-4821")
    p.locator("#sg-pw2").fill("Kiwi-Lamp-4821")
    opts = p.locator("#sg-class option").evaluate_all("els => els.map(e => e.value).filter(Boolean)")
    if opts:
        p.locator("#sg-class").select_option(opts[0])
    p.locator("#sg-av").set_input_files({"name": "me.png", "mimeType": "image/png", "buffer": _png()})
    p.get_by_role("button", name=re.compile("Create|Sign up|Send", re.I)).last.click()
    p.wait_for_timeout(2500)
    t = Ctx(b, "msrivera", PW_T)
    st, r = t.api("GET", "/api/users?status=pending&q=ninapark")
    u = [x for x in r["users"] if x["username"] == "ninapark"]
    assert u, "sign-up not created"
    assert u[0].get("avatar"), "the picture chosen at sign-up was lost"
    t.close()
    return c


def main():
    with sync_playwright() as pw:
        b = C.launch(pw, ENGINE)
        _probe = b.new_context().new_page()
        C.assert_insecure(_probe, BASE)
        _probe.context.close()
        for fn in FLOWS:
            if ONLY and fn.flow_name not in ONLY:
                continue
            t0 = time.time()
            res = {"flow": fn.flow_name, "ok": False, "errors": [], "secs": 0}
            c = None
            try:
                c = fn(b)
                res["ok"] = True
            except Exception as e:  # noqa: BLE001
                res["fail"] = f"{type(e).__name__}: {e}".splitlines()[0][:400]
                res["trace"] = traceback.format_exc()[-1500:]
            finally:
                res["secs"] = round(time.time() - t0, 1)
                try:
                    pages = [pg for cx in b.contexts for pg in cx.pages]
                    if pages:
                        pages[-1].screenshot(path=str(OUT / f"flow_{fn.flow_name}.png"))
                except Exception:  # noqa: BLE001
                    pass
                if c:
                    res["errors"] = c.errors
                for cx in list(b.contexts):
                    cx.close()
            RESULTS.append(res)
            print(("PASS " if res["ok"] and not res["errors"] else "FAIL ") + fn.flow_name, res.get("fail", ""), res["errors"][:3], flush=True)
        b.close()
    (OUT / f"flows_{ENGINE}.json").write_text(json.dumps(RESULTS, indent=1))
    sys.exit(1 if any(not r["ok"] or r["errors"] for r in RESULTS) else 0)


if __name__ == "__main__":
    main()
