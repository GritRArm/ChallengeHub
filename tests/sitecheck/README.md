# sitecheck: look at the whole site the way the school does

The normal UI tests run in Chromium only, on `http://127.0.0.1` (browsers call that a secure context), on the rich demo
data. The school opens `http://<LAN-IP>:8090` on plain HTTP, in whatever browser a PC has, and the first thing a teacher
meets is an empty hub. These tools cover that gap. Two bugs (chat send needing `crypto.randomUUID`; `/c//admin` links on a
fresh hub) passed ~1,600 green tests for exactly these reasons.

What every run does
- Engines: `chromium`, `firefox`, `webkit` (`--engine`).
- Origin: refuses a loopback `--base`; asserts `isSecureContext === false` before looking at anything.
- Widths 1280 and 390 px, roles: signed-out, waiting user, student, validator, teacher, plus the TV link (no login).
- Per page it records: JS exceptions, console errors, HTTP >= 400 (a deliberate refusal for the wrong role is allowed),
  sideways scroll, raw text keys, `undefined` / `NaN` / `[object Object]` / `{placeholder}`, links to `/c//...`,
  loading shapes that never go away, missing icons, and "Page not found" where the page should exist.

Files
- `crawl.py`   every page of a demo hub (page list comes from the hub through the teacher API).
- `flows.py`   24 real click-through flows (approve people, wizard, control save, labeling, chat, TV link, commit, flags ...).
               They CHANGE data: use a copy.
- `empty_states.py`   starts its own hub (fake Gogs/sandbox, nothing seeded) and walks it through six states:
               fresh (setup page), nothing, classes only, draft challenge, open challenge with no entrants, student joined.
- `run.sh`, `copy_demo.py`, `common.py`   glue.
- `tests/ui/test_sitecheck_empty.py` runs `empty_states.py` in Chromium inside pytest.

Passwords are never stored here. For `crawl.py` and `flows.py` set
`CHUB_SITECHECK_TEACHER_PW` (teacher msrivera), `CHUB_SITECHECK_PW` (all other demo accounts) and, optionally,
`CHUB_SITECHECK_TV` (`/tv/<slug>?k=<key>`); `run.sh demo` reads them from `<data>/DEMO-ACCOUNTS.txt` when unset.

Run against a demo copy (never the live demo: it is copied with SQLite's backup call and the copy is served on its own port)

    OUT=/tmp/sitecheck PORT=8197 tests/sitecheck/run.sh demo /home/ubuntu/challenge_hub_demo            # 3 engines
    OUT=/tmp/sitecheck tests/sitecheck/run.sh demo /home/ubuntu/challenge_hub_demo firefox

By hand: copy with `copy_demo.py SRC DST`, serve with `python -m hub --data DST demo --port 8197` (no `--rebuild`!), then
`python crawl.py --base http://172.17.0.1:8197 --engine webkit --out OUT` and `python flows.py ...` (same arguments).

Run against fresh and part-filled hubs

    OUT=/tmp/sitecheck tests/sitecheck/run.sh fresh                # 3 engines
    .venv/bin/python tests/sitecheck/empty_states.py --engine firefox --out /tmp/sitecheck/fresh-firefox

The built app in `static/app` is what is served: run `npm run build` in `web/` first. Use at most two browser processes at a
time on a shared machine. Results: `*.json` per run, screenshots in `shots/` (empty_states keeps shots only of problem pages).
Exit code is 1 when any problem is left. Expected leftovers on a demo copy: none known; add a reason here if one appears.

Known engine noise (not counted): WebKit reports every fetch cancelled by a navigation as a page error ending in
"due to access control checks." even when the page catches it (reproduced with a bare page; Firefox and Chromium are silent).
Firefox also prints "downloadable font ... Noto Color Emoji" on chat pages: it cannot use the bundled bitmap (CBDT) emoji font
as a web font, so it falls back to the computer's own emoji font (not counted; Chromium draws the bundled one).
