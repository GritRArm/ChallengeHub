"""Visit every page of a demo hub as every kind of user, at 1280 and 390 px, in one browser engine, and list problems.

Problems per page: JS exceptions, console errors, HTTP >= 400, sideways scrolling, raw text keys or {placeholders},
'undefined'/'NaN'/'[object Object]' in text, links like /c//..., loading skeletons that never go away, "Page not found".
The page list comes from the hub itself (challenges, last eval, an image id are asked through the teacher's API), so it
works on any demo copy. Passwords come from the environment (see common.py). Empty and part-filled hubs are covered by
empty_states.py.

Run: CHUB_SITECHECK_TEACHER_PW=... CHUB_SITECHECK_PW=... python crawl.py --base http://172.17.0.1:8097 --engine firefox --out DIR
     [--worker I N]   split the roles over N processes (keep N <= 2 on a shared machine)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import common as C  # noqa: E402

TEACHER = "msrivera"
DRAFTS: set[str] = set()                       # draft challenges: a 404 for everybody but the teacher
GLOBAL = ["/", "/challenges", "/chat", "/settings/appearance", "/settings/password", "/settings/gogs"]
TEACHER_G = ["/images", "/images?f=unsorted", "/images?f=validator", "/images?f=c:{slug0}", "/images?f=p:{slug0}:live",
             "/challenges/new", "/challenges/new?from={slug0}"]
STUDENT_C = ["", "/board", "/board?view=chart", "/board?view=final", "/evals", "/evals/{last}", "/evals/1", "/model",
             "/model/check", "/kit", "/group"]
STAFF_ONLY = ["/control", "/data", "/groups", "/admin"]          # students/validators must get a clean refusal
TEACHER_C = STUDENT_C + ["/control", "/data", "/data/upload", "/data/import", "/data/label/{img}", "/data/pools",
                         "/data/inbox", "/data/export", "/groups", "/admin", "/admin/classes", "/admin/gogs",
                         "/admin/site", "/admin/audit", "/admin/health", "/admin/entrants", "/validate",
                         "/validate/flags", "/validate/notes", "/validate/rerun", "/validate/ties"]
VALIDATOR_C = STUDENT_C + ["/validate", "/validate/flags", "/validate/notes", "/validate/rerun"] + STAFF_ONLY


def build_jobs(base: str, ctx) -> list[tuple[str, str | None, list[str]]]:
    """(who, password, paths) for the demo accounts. Challenge facts are read from the hub through the teacher."""
    pw_t, pw = C.env("CHUB_SITECHECK_TEACHER_PW"), C.env("CHUB_SITECHECK_PW")
    tv = __import__("os").environ.get("CHUB_SITECHECK_TV", "")
    r = C.login(ctx, base, TEACHER, pw_t)
    assert r.status == 200, f"teacher login {r.status}"
    chs = ctx.request.get(base + "/api/challenges").json()["challenges"]
    slugs = [c["slug"] for c in chs]
    last, img = {}, {}
    for c in chs:
        b = ctx.request.get(f"{base}/api/challenges/{c['slug']}/board")
        if b.status == 200 and b.json().get("columns"):
            last[c["slug"]] = max(col["number"] for col in b.json()["columns"])
        im = ctx.request.get(f"{base}/api/gt/images?challenge_id={c['id']}&limit=1").json().get("images") or []
        if im:
            img[c["slug"]] = im[0]["id"]
    DRAFTS.update(c["slug"] for c in chs if c["state"] == "draft")
    ctx.clear_cookies()

    def cpaths(paths, which=slugs):
        out = []
        for s in which:
            for p in paths:
                if "{last}" in p and s not in last or "{img}" in p and s not in img:
                    continue
                out.append(f"/c/{s}" + p.replace("{last}", str(last.get(s, 1))).replace("{img}", str(img.get(s, 1))))
        return out

    s0 = slugs[0] if slugs else "none"
    some = slugs[:2]
    tv_paths = [tv] if tv else []
    teacher_g = [p.replace("{slug0}", s0) for p in TEACHER_G]
    return [
        ("anon", None, ["/", "/signin", "/signup", "/setup", "/pending", f"/tv/{s0}", f"/tv/{s0}?k=wrong", f"/c/{s0}/board", "/nope"] + tv_paths),
        ("jonas", pw, ["/", "/pending", "/settings/gogs", f"/c/{s0}/board", "/challenges"]),
        ("xx_gamer", pw, ["/", "/pending"]),
        (TEACHER, pw_t, GLOBAL + teacher_g + cpaths(TEACHER_C) + tv_paths + ["/c/no-such/board", "/nope"]),
        ("hana", pw, GLOBAL + cpaths(VALIDATOR_C)),
        ("aiko", pw, GLOBAL + ["/images", "/challenges/new"] + cpaths(STUDENT_C + STAFF_ONLY + ["/validate"])),
        ("zoe", pw, GLOBAL + cpaths(STUDENT_C, some)),
        ("tom", pw, cpaths(STUDENT_C, slugs[:1])),
        ("ivan", pw, cpaths(STUDENT_C, some)),
        ("yuna", pw, cpaths(STUDENT_C, some)),
        ("max", pw, GLOBAL[:2] + cpaths(STUDENT_C, some)),
        ("amara", pw, cpaths(STUDENT_C, slugs[-2:])),
        ("lina", pw, cpaths(STUDENT_C, slugs[-3:])),
    ]



def main() -> None:
    ap = C.base_args(__doc__.split("\n")[0])
    ap.add_argument("--shots", choices=("problems", "all", "none"), default="problems", help="which pages get a screenshot")
    ap.add_argument("--who", help="comma-separated account names to visit (default: all), e.g. anon,msrivera,aiko")
    ap.add_argument("--worker", nargs=2, type=int, metavar=("I", "N"), default=[0, 1])
    a = ap.parse_args()
    base, out = C.check_base(a.base), Path(a.out)
    wi, wn = a.worker
    (out / "shots").mkdir(parents=True, exist_ok=True)
    results = []
    with sync_playwright() as pw:
        br = C.launch(pw, a.engine)
        boot = br.new_context()
        jobs = build_jobs(base, boot)
        slugs_known = {m.group(1) for _, _, ps in jobs for p in ps if (m := __import__("re").match(r"^/c/([^/]+)/", p)) and m.group(1) != "no-such"}
        boot.close()
        first = True
        if a.who:
            jobs = [j for j in jobs if j[0] in a.who.split(",")]
        units = sorted(((who, pwd, paths, wh) for who, pwd, paths in jobs for wh in ((1280, 800), (390, 844))), key=lambda u: -len(u[2]))
        for i, (who, pwd, paths, (width, height)) in enumerate(units):       # biggest first, dealt out round-robin
            if i % wn != wi:
                continue
            if True:
                ctx = br.new_context(viewport={"width": width, "height": height})
                if pwd:
                    r = C.login(ctx, base, who, pwd)
                    if r.status != 200:
                        results.append({"who": who, "path": "LOGIN", "w": width, "problems": [f"login {r.status}"]})
                        ctx.close()
                        continue
                page = ctx.new_page()
                if first:
                    C.assert_insecure(page, base)
                    first = False
                watch = C.Watch(page, base)
                for path in paths:
                    info = C.visit(page, base, path, watch)
                    probs = info["problems"]
                    if C.expected_refusal("teacher" if who == TEACHER else "anon" if who == "anon" else "pending" if who in ("jonas", "xx_gamer")
                                          else "validator" if who == "hana" else "student", path, slugs_known, DRAFTS):
                        probs = [x for x in probs if x != "NOT-FOUND view" and not x.startswith("http 40")]
                    shot = ""
                    if a.shots == "all" or (a.shots == "problems" and probs):
                        shot = str(out / "shots" / C.fname(who, path, width))
                        try:
                            page.screenshot(path=shot, full_page=True)
                        except Exception:  # noqa: BLE001
                            shot = ""
                    results.append({"who": who, "path": path, "w": width, "final": info["url"], "h": info["h"],
                                    "problems": probs, "shot": shot})
                ctx.close()
                (out / f"result_{a.engine}_{wi}.json").write_text(json.dumps(results, indent=1))     # partial results survive a kill
        br.close()
    (out / f"result_{a.engine}_{wi}.json").write_text(json.dumps(results, indent=1))
    bad = [r for r in results if r["problems"]]
    print(f"[{a.engine} worker {wi}/{wn}] {len(results)} page visits, {len(bad)} with problems")
    for r in bad[:80]:
        print(f"  {r['who']:9} {r['w']:5} {r['path']}: {'; '.join(r['problems'])[:230]}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
