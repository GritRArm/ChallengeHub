"""Walk a brand-new hub through its first hours and look at every page in every state, as every kind of user.

A real hub (tests/ui/seed_demo.py: fake Gogs and sandbox, nothing seeded) is started on a NON-loopback address and driven
through the states a school meets before the demo data exists:

  s0 fresh      no teacher yet (setup page), only signed-out visitors
  s1 nothing    teacher exists, nothing else; plus a student, a validator and a waiting sign-up
  s2 classes    school classes exist, still no challenge
  s3 draft      a draft challenge with no pictures, no entrants
  s4 open       the same challenge open, no entrants
  s5 joined     a student has joined (no commit yet)

In every state each role (signed-out, waiting, student, validator, teacher) opens every page at 1280 and 390 px. Problems
are the same as in crawl.py: JS errors, HTTP 4xx/5xx on API calls, loading shapes that never go, raw text keys, "undefined",
links like /c//..., sideways scroll, "Page not found" where the page should exist (a refusal for the wrong role is fine).

Run: python empty_states.py --engine firefox --out DIR [--ip 172.17.0.1]   (starts and stops its own hub)
"""
from __future__ import annotations

import argparse
import json
import socket
import sys
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "ui"))
import common as C  # noqa: E402
import seed_demo  # noqa: E402

TEACHER = ("mrfresh", "Teach-fresh-2026")
PW = seed_demo.PASSWORD
GLOBAL = ["/", "/challenges", "/chat", "/settings/appearance", "/settings/password", "/settings/gogs"]
LIBRARY = ["/images", "/images?f=unsorted", "/images?f=validator", "/challenges/new"]
ADMIN = ["/admin", "/admin/classes", "/admin/gogs", "/admin/site", "/admin/audit", "/admin/health"]       # people lists are per challenge: /admin/entrants needs /c/<slug>
STUDENT_C = ["", "/board", "/board?view=chart", "/board?view=final", "/evals", "/evals/1", "/model", "/model/check", "/kit", "/group"]
TEACHER_C = STUDENT_C + ["/control", "/data", "/data/upload", "/data/import", "/data/pools", "/data/inbox", "/data/export", "/groups",
                         "/admin", "/admin/classes", "/admin/gogs", "/admin/site", "/admin/audit", "/admin/health", "/admin/entrants",
                         "/validate", "/validate/flags", "/validate/notes", "/validate/rerun", "/validate/ties"]   # contribute: validators only (V-15)
VALIDATOR_C = STUDENT_C + ["/validate", "/validate/flags", "/validate/notes", "/validate/rerun", "/validate/contribute", "/control", "/data", "/admin"]


def lan_ip() -> str:
    """The first non-loopback IPv4 address of this machine (the one a classroom PC would use)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))                       # no packet is sent: this only picks the route
            ip = s.getsockname()[0]
        except OSError:
            ip = "127.0.0.1"
    return ip


def cpaths(paths, slugs):
    return [f"/c/{s}{p}" for s in slugs for p in paths]


def pages(state: str, role: str, slugs: list[str]) -> list[str]:
    ghost = "/c/no-such/board"
    if role == "anon":
        out = ["/", "/signin", "/signup", "/setup", "/pending", "/nope"]
        return out + ([f"/tv/{slugs[0]}", f"/c/{slugs[0]}/board"] if slugs else ["/tv/none", "/c/none/board"])
    if role == "pending":
        return ["/", "/pending", "/settings/gogs", "/challenges"] + cpaths(["/board"], slugs[:1])
    if role == "teacher":
        base = GLOBAL + LIBRARY + ADMIN + [ghost]
        return base + cpaths(TEACHER_C, slugs)
    if role == "validator":
        return GLOBAL + LIBRARY + ADMIN[:2] + cpaths(VALIDATOR_C, slugs)
    return GLOBAL + LIBRARY[:1] + cpaths(STUDENT_C + ["/validate", "/control"], slugs)           # student


class Walk:
    def __init__(self, browser, base: str, out: Path, widths=((1280, 800), (390, 844))):
        self.br, self.base, self.out, self.widths = browser, base, out, widths
        self.results: list[dict] = []
        self.first = True

    def look(self, state: str, role: str, user: tuple[str, str] | None, slugs: list[str], draft: tuple[str, ...] = ()) -> None:
        for width, height in self.widths:
            ctx = self.br.new_context(viewport={"width": width, "height": height})
            if user:
                r = C.login(ctx, self.base, *user)
                if r.status != 200:
                    self.results.append({"state": state, "role": role, "path": "LOGIN", "w": width, "problems": [f"login {r.status}"]})
                    ctx.close()
                    continue
            page = ctx.new_page()
            if self.first:
                C.assert_insecure(page, self.base)
                self.first = False
            watch = C.Watch(page, self.base)
            for path in pages(state, role, slugs):
                info = C.visit(page, self.base, path, watch)
                probs = info["problems"]
                if C.expected_refusal(role, path, slugs, draft) or path in ("/nope", "/c/no-such/board"):
                    probs = [x for x in probs if x != "NOT-FOUND view"]
                    probs = [x for x in probs if not x.startswith("http 40")]             # a refusal is a 4xx on purpose
                else:
                    probs = [x for x in probs if not (x.startswith("http 404") and "/tv/" in path)]
                shot = ""
                if probs:
                    shot = str(self.out / "shots" / f"{state}__{role}__{C.fname('x', path, width)[3:]}")
                    try:
                        page.screenshot(path=shot, full_page=True)
                    except Exception:  # noqa: BLE001
                        shot = ""
                self.results.append({"state": state, "role": role, "path": path, "w": width, "final": info["url"], "h": info["h"],
                                     "problems": probs, "shot": shot})
            ctx.close()
            (self.out / "partial.json").write_text(json.dumps(self.results))        # a stopped run still leaves its findings


def run(engine: str, out: Path, ip: str | None = None, widths=((1280, 800), (390, 844))) -> list[dict]:
    from hub import db
    ip = ip or lan_ip()
    assert not ip.startswith("127."), "no non-loopback address on this machine"
    (out / "shots").mkdir(parents=True, exist_ok=True)
    with seed_demo.start_demo(seed=False, host=ip) as hub, sync_playwright() as pw:
        base = hub.url
        hub.fake_clock.set(time.time())
        br = C.launch(pw, engine)
        walk = Walk(br, base, out, widths)
        H = {"X-CHUB": "1"}
        walk.look("s0-fresh", "anon", None, [])
        r = httpx.post(base + "/api/setup", headers=H, json={"code": hub.setup_code, "username": TEACHER[0], "password": TEACHER[1],
                                                              "name": "Mr Fresh", "nickname": "MrFresh"})
        assert r.status_code == 200, r.text
        t = hub.login(*TEACHER)
        for un, role in (("stu", "student"), ("val", "validator"), ("wait", "student")):
            c = hub.client()
            r = c.post("/api/signup", json={"username": un, "password": PW, "name": f"{un.title()} Person", "nickname": un.title(),
                                            "role": role, "gogs_url": f"http://gogs.lan:3000/{un}"})
            assert r.status_code == 201, r.text
            if un != "wait":
                t.post(f"/api/users/{r.json()['user']['id']}/approve", json={})
                db.run("UPDATE users SET gogs_state='verified', gogs_uid=?, gogs_user=? WHERE id=?", (1000 + sum(map(ord, un)), un, r.json()["user"]["id"]))
        users = {"anon": None, "pending": ("wait", PW), "student": ("stu", PW), "validator": ("val", PW), "teacher": TEACHER}

        def all_roles(state: str, slugs: list[str], draft: tuple[str, ...] = ()) -> None:
            for role, u in users.items():
                walk.look(state, role, u, slugs, draft)

        all_roles("s1-nothing", [])
        for n in ("10A", "10B"):
            assert t.post("/api/classes", json={"cohort": 2026, "name": n}).status_code in (200, 201)
        all_roles("s2-classes", [])
        ch = t.post("/api/challenges", json={"slug": "first-cup", "title": "First Cup"})
        assert ch.status_code in (200, 201), ch.text
        all_roles("s3-draft", ["first-cup"], draft=("first-cup",))       # a draft is hidden (404) from everybody but the teacher
        db.run("UPDATE challenges SET state='open', start_at=? WHERE slug='first-cup'", (db.scalar("SELECT datetime('now')"),))
        all_roles("s4-open", ["first-cup"])
        sc = hub.login("stu", PW)
        j = sc.post("/api/challenges/first-cup/join", json={})
        walk.results.append({"state": "s5-joined", "role": "student", "path": "JOIN", "w": 0, "problems": [] if j.status_code in (200, 201) else [f"join {j.status_code} {j.text[:100]}"]})
        all_roles("s5-joined", ["first-cup"])
        br.close()
    (out / f"empty_{engine}.json").write_text(json.dumps(walk.results, indent=1))
    return walk.results


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--engine", choices=C.ENGINES, default="chromium")
    ap.add_argument("--out", required=True)
    ap.add_argument("--ip", help="address to listen on and browse (default: this machine's LAN address)")
    a = ap.parse_args()
    res = run(a.engine, Path(a.out), a.ip)
    bad = [r for r in res if r["problems"]]
    print(f"[{a.engine}] {len(res)} page visits in 6 states, {len(bad)} with problems")
    for r in bad[:100]:
        print(f"  {r['state']:11} {r['role']:9} {r['w']:5} {r['path']}: {'; '.join(r['problems'])[:230]}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
