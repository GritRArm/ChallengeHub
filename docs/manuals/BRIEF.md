# Brief for everyone working on the Challenge Hub manuals (read with STYLE.md, OUTLINES.md, CATALOGUE.md)

Project: `/home/ubuntu/challenge_hub` (read `CLAUDE.md` first). The manuals live in `docs/manuals/`. The product is
finished and tested; you document what exists. You never change product code (`hub/`, `web/`, `static/`, `bundle/`,
`tests/`) — if you find a bug or a gap while documenting, write it under "Problems found" in your final report.

## Sources of truth (read them, do not guess)
- The code: `hub/` (Python, Starlette, SQLite), `hub/api/*.py` (every route), `hub/migrations/*.sql` (schema),
  `web/src/` (Svelte pages; file header comments say what each page shows and which API it uses), `static/texts/en.json`
  and `en.teacher.json` (every on-screen text and message), `bundle/` (installers, USB folder), `student_kit/`.
- Specs: `docs/plan.md` (approved plan), `docs/architecture.md`, `docs/edge-cases.md` (every rule with an ID — the
  requirements), `docs/CODE-GUIDE.md`, `docs/EDITING.md`, `docs/teacher-guide.md`, `docs/student-guide.md`,
  `docs/validator-guide.md`, `docs/offline-install.md`, `docs/it-request-gogs.md`, `docs/gogs-facts.md`.
- Tests: `tests/` (unit, api, e2e, escape, fault, ui, bundle, sitecheck, rehearsal). Test names carry rule IDs.
- Test evidence: `git log`; the offline rehearsal state in `/var/tmp/chub-rehearsal/` (`findings.jsonl`,
  `metrics.json`, `soak.jsonl`, `shots/`); `bundle/out/*.log` (air-gap install logs).

## Running things for screenshots and examples
- Python: `/home/ubuntu/challenge_hub/.venv/bin/python`; Playwright with Chromium is installed for it.
- The user's live demo runs on port 8090 from `/home/ubuntu/challenge_hub_demo` — NEVER touch, restart or write to it.
  Make your own copy: `sqlite3`-safe copy of the data folder (e.g. `cp -a` while it runs is acceptable; or
  `python -m hub --data <newdir> demo --rebuild --port <port>` to build a fresh demo copy) and serve it on YOUR port:
  `cd /home/ubuntu/challenge_hub && .venv/bin/python -m hub --data <copy> demo --port <port>`.
  Accounts: `<copy>/DEMO-ACCOUNTS.txt` (never copy a password into a document).
- A fresh empty hub: data dir with `config.toml` (`[server] host = "127.0.0.1"`, `port = <port>`), then
  `.venv/bin/python -m hub --data <dir> serve`; setup code in `<dir>/SETUP_CODE.txt`; POST `/api/setup` with header
  `X-CHUB: 1`.
- Gogs 0.14.4 test container: `tests/e2e/gogs_dev.py` (`GogsDev().start()`), or reuse `static/preview/gogs/*.png`.
- Ports: screens-1 uses 8097 (demo copy) and 8096 (fresh hub); screens-2 uses 8099 and 8095; writers who need a live
  server use 8094 / 8093 (one each, say which in your report). Stop only your own processes, by explicit PID.
- The machine is shared with other heavy work: at most 2 browser contexts at a time; no load tests.
- Do NOT touch: docker containers named `chub-lan-*`, `/var/tmp/chub-rehearsal` (read only), port 8090, `bundle/`.

## Building and checking a document
`bash /home/ubuntu/challenge_hub/docs/manuals/tools/build.sh CHUB-XXX` (Docker image `chub-docs:1`). It must end with
the checker's `OK` and pass the Word schema check. Missing pictures are reported by the checker: when your document
references a picture from CATALOGUE.md that does not exist yet, that is expected while the screens agents work;
report the list. Look at `build/pages/<ID>/p-N.png` (Read tool) for pages with pictures, tables and note boxes.

## Final report (short)
What you wrote (sections, approximate pages), the build result, pictures referenced that are missing, problems found
in the product or the specs (with file/line), and anything you could not verify.
