"""Overnight run on the offline LAN (part C): the rehearsal challenge keeps running for hours with evals every 10 min.

Every 5 minutes it records, into $STATE/soak.jsonl:
  hub PC: CPU, memory, hub process RSS, data folder size, journal size; board API time; evals done; per-eval outcome
  counts (ok / own_fail / grey); backup status; and for three pages left open all night (the classroom TV board, the
  teacher's Control page, a student's board) the JS heap and DOM size, so a page that grows without limit shows up.
Planned faults (each logged with what happened next):
  +2 h   kill -9 the hub process (systemd brings it back; a running eval resumes or turns grey "server restart")
  +4 h   restart the sandbox engine during an eval (one retry, then grey; never a student's fault)
  +6 h   run the nightly backup service now (the timer fires at 02:30, outside this window) and check its status
Run:  .venv/bin/python tests/rehearsal/soak.py <hours>
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import rehearsal as R  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

HOURS = float(sys.argv[1]) if len(sys.argv) > 1 else 12
OUT = R.STATE / "soak.jsonl"


def log(rec: dict) -> None:
    rec = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), **rec}
    with OUT.open("a") as f:
        f.write(json.dumps(rec) + "\n")
    print(json.dumps(rec)[:300], flush=True)


def wait_health(limit=180) -> float:
    t0 = time.time()
    while time.time() - t0 < limit:
        try:
            urllib.request.urlopen(R.HUB + "/api/health", timeout=3)
            return round(time.time() - t0, 1)
        except Exception:  # noqa: BLE001
            time.sleep(1)
    return -1.0


def main() -> int:
    people = R.load(R.PEOPLE, {})
    slug, t = people["slug"], people["teacher"]
    get = R.api_as(t["user"], t["pw"])
    start = time.time()
    faults = {2.0: "kill_hub", 4.0: "restart_engine", 6.0: "backup_now"}
    done_faults: set[str] = set()
    with sync_playwright() as pw:
        br = R.Browsers(pw)
        tctx = br.context(who="teacher")
        tp = br.page(tctx, "teacher")
        R.signin(tp, t["user"], t["pw"])
        tp.goto(R.HUB + f"/c/{slug}/control")
        tv_url = people.get("tv_url")
        if not tv_url:
            tp.get_by_role("button", name="Show on TV").click()
            tp.get_by_role("dialog").get_by_role("button", name=__import__("re").compile(r"Create|New")).first.click()
            tv_url = tp.get_by_role("dialog").locator("code").inner_text().strip()
            tp.keyboard.press("Escape")
            people["tv_url"] = tv_url
            R.save(R.PEOPLE, people)
        tvp = br.page(br.context("chromium", width=1920, height=1080, who="tv"), "tv")
        tvp.goto(tv_url)
        s = people["students"]["ana"]
        sctx = br.context("chromium", who="ana")
        sp = br.page(sctx, "ana")
        R.signin_any(sp, s)
        sp.goto(R.HUB + f"/c/{slug}/board")
        pages = {"tv": tvp, "teacher": tp, "student": sp}
        seen_evals: set[int] = set()
        while time.time() - start < HOURS * 3600:
            hrs = (time.time() - start) / 3600
            for at, name in faults.items():
                if hrs >= at and name not in done_faults:
                    done_faults.add(name)
                    if name == "kill_hub":
                        R.hubpc("systemctl kill -s KILL challenge-hub")
                        log({"fault": name, "back_after_s": wait_health()})
                        get = R.api_as(t["user"], t["pw"])
                    elif name == "restart_engine":
                        R.hubpc("systemctl restart chub-engine")
                        log({"fault": name, "hub_after_s": wait_health()})
                    elif name == "backup_now":
                        out = R.hubpc("systemctl start chub-backup.service; systemctl is-active chub-backup.timer; chub status | grep -i backup")
                        log({"fault": name, "out": out.strip()[-300:]})
            rec: dict = {"h": round(hrs, 2)}
            try:
                b, dt = get(f"/api/challenges/{slug}/board")
                rec.update(board_s=round(dt, 3), evals=b["challenge"].get("evals_total"), state=b["challenge"]["state"])
                for col in b.get("columns", []):
                    n = col["number"]
                    if n in seen_evals or col.get("state") in ("running", "queued", "created"):
                        continue
                    seen_evals.add(n)
                    states: dict[str, int] = {}
                    for r in b["rows"]:
                        c = (r.get("cards") or {}).get(str(n)) or (r.get("cards") or {}).get(n)
                        if c:
                            k = c.get("outcome", "?") + (f":{c['reason']}" if c.get("reason") else "")
                            states[k] = states.get(k, 0) + 1
                    log({"eval": n, "eval_state": col.get("state"), "cards": states})
            except Exception as e:  # noqa: BLE001
                rec["board_error"] = str(e)[:150]
                get = R.api_as(t["user"], t["pw"])
            rec.update(R.hub_stats())
            rec["journal_mb"] = R.hubpc("journalctl --disk-usage 2>/dev/null | grep -o '[0-9.]*[MG]' | head -1").strip()
            for name, p in pages.items():
                try:
                    rec[f"{name}_heap_mb"] = p.evaluate("Math.round((performance.memory?.usedJSHeapSize || 0) / 1048576)")
                    rec[f"{name}_dom"] = p.evaluate("document.getElementsByTagName('*').length")
                except Exception as e:  # noqa: BLE001
                    rec[f"{name}_error"] = str(e)[:100]
            rec["page_errors"] = len(br.errors)
            log(rec)
            time.sleep(300)
        log({"end": True, "page_errors": br.errors[:20], "blocked": br.blocked[:10]})
        br.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
