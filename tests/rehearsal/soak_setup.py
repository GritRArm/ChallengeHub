"""Before the overnight run, as the teacher would after seeing many speed fails on a slow / busy hub PC:
Control: speed limit 1000 ms, an eval every 15 min, end +14 h (Save, review, announce);
Advanced: Re-judge latency (past evals against the new limit, from the stored timings: L-19)."""
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import rehearsal as R  # noqa: E402
from playwright.sync_api import expect, sync_playwright  # noqa: E402

P = R.load(R.PEOPLE, {})
slug = P["slug"]
with sync_playwright() as pw:
    br = R.Browsers(pw)
    ctx, p, t = R.teacher(br)
    p.goto(R.HUB + f"/c/{slug}/control")
    p.wait_for_selector("#f-latency_ms")
    end_local = p.evaluate("(() => { const d = new Date(Date.now() + 14 * 3600000); const z = n => String(n).padStart(2, '0');"
                           " return `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())}T${z(d.getHours())}:${z(d.getMinutes())}`; })()")
    ch0 = p.evaluate(f"fetch('/api/challenges/{slug}').then(r => r.json())")["challenge"]
    if ch0["settings"].get("latency_ms") != 1000:                 # (a re-run: already saved and announced)
        p.fill("#f-end_at", end_local); p.locator("#f-end_at").dispatch_event("change")
        p.fill("#f-interval_min", "15")
        p.fill("#f-latency_ms", "1000")
        p.locator(".savebar").get_by_role("button", name="Save").click()
        p.get_by_role("dialog").get_by_role("button", name="Apply").click()
        expect(p.get_by_role("dialog").get_by_text("Announce the change")).to_be_visible()
        R.shot(p, "50-announce-speed-limit")
        p.get_by_role("dialog").get_by_role("button", name="Post to announcements").click()
        expect(p.get_by_text("Saved and announced.")).to_be_visible()
    # Advanced: find the group with "Re-judge latency"
    for row in p.locator("button.row").all():
        if row.get_attribute("aria-expanded") != "true":
            row.click()
        item = p.locator(".rr", has_text=re.compile("Re-judge latency"))
        if item.count() and item.first.is_visible():
            item.first.get_by_role("button").first.click()            # "Start…"
            break
    d = p.get_by_role("dialog")
    expect(d).to_be_visible()
    R.shot(p, "51-rejudge-confirm")
    if d.locator("textarea").count():
        d.locator("textarea").first.fill("Speed limit raised to 1000 ms for this hub PC; judge past evals again.")
    if d.locator("input").count():
        d.locator("input").last.fill(slug)
    d.locator("button.primary, button.danger").last.click()
    p.wait_for_timeout(4000)
    ch = p.evaluate(f"fetch('/api/challenges/{slug}').then(r => r.json())")["challenge"]
    b = p.evaluate(f"fetch('/api/challenges/{slug}/board').then(r => r.json())")
    excl = sum(1 for r in b["rows"] if any(c["kind"] == "excluded_latency" for c in r["chips"]))
    print("settings:", {k: ch["settings"].get(k) for k in ("latency_ms", "interval_min")}, "end", ch["end_at"], "| still excluded:", excl)
    R.shot(p, "52-control-after-rejudge")
    print("errors:", br.errors[:5])
    br.close()
