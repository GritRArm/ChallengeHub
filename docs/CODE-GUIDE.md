# Challenge Hub — code guide (plain English)

This guide explains how the program works, where each part lives, and how to change things safely.
You do not need to read all the code. Read this page first, then open only the file you need.

Words used here:
- **hub** = the web program (Python). It runs on the school server.
- **sandbox** = a locked box (a Docker container) where a student's `miner.py` runs. No network, no files.
- **entrant** = one student (individual mode) or one group (group mode) in a challenge.
- **commit** = the entrant chooses a Gogs commit (SHA) as their "active model".
- **eval** = one scoring round: N images, every active model, the same images for everyone.
- **rule ID** = a code like `C-08` from `docs/edge-cases.md`. Every rule has a test with the same ID.

---

## 1. The big picture

```
 Students / teacher / validators (browser)
        │  HTTP (the web page + /api/…)
        ▼
 ┌──────────────────────────── hub (Python) ────────────────────────────┐
 │  web API (hub/api/*.py)          background (hub/background.py)       │
 │   accounts, challenges, groups,   ├ scheduler  – opens/ends challenges,│
 │   commits, evals, board, GT,      │              starts evals          │
 │   channel, admin                  ├ job workers – fetch, check, run    │
 │                                   ├ repo watch – polls Gogs every 5 min│
 │  database: data/hub.sqlite        └ housekeeping – hourly cleanup      │
 │  files:    data/blobs, data/snapshots                                  │
 └───────────────┬──────────────────────────────────┬────────────────────┘
                 │ reads repos (bot account)          │ runs models
                 ▼                                    ▼
          school Gogs server                  sandbox (Docker engine "chub-engine")
```

The hub never runs student code itself. It only copies the files and gives them to the sandbox.

---

## 2. Folder map

| Folder / file | What is inside | When you touch it |
|---|---|---|
| `hub/` | the Python program | to change behaviour |
| `hub/api/` | one file per area of the web API (URLs) | to add or change an endpoint |
| `hub/scoring/` | pure math: parsing outputs, mAP, FP, window, latency, tie-break | to change how scores work |
| `hub/sandbox/` | starts the sandbox container and talks to it | rarely |
| `hub/gt/` | ground-truth images, labels, pools, YOLO import | to change label/pool rules |
| `hub/migrations/` | database tables (`001_initial.sql`, `002_gt.sql`, …) | add a NEW numbered file for a new column |
| `sandbox_image/` | the sandbox's Dockerfile, the Python packages allowed for students, `harness.py` | to allow a new package |
| `web/` | the web page source (Svelte) | to change a screen (needs the dev kit to rebuild) |
| `static/texts/en.json` | **every text on the screen** | to change wording — no rebuild |
| `static/fonts/` + `static/themes/*/theme.css` | **fonts, colours, sizes** | to change look — no rebuild |
| `student_kit/` | template `miner.py`, `local_check.py`, student README | to change what students get |
| `bundle/` | builds the USB folder (installers, offline parts) | when you make a new release |
| `docs/` | this guide, the plan, the rule list, install and teacher guides | — |
| `tests/` | automatic checks (named after rule IDs) | run before and after every change |
| `data/` (on the server) | database, files, config, backups — **never in git** | only via the web page or `chub` |

---

## 3. The life of a commit (student presses "Commit")

1. **Check if allowed** — `hub/commits.py` `can_commit()`: enrolled, not banned, challenge open, Gogs verified,
   leader in group mode, daily limit (`C-01`, `C-08`, `GR-12`).
2. **Save a row** in table `commits` with state `requested`, and put a job in the queue (`hub/jobs.py`).
3. **Fetch** — job `commit_fetch` (`hub/commits.py` → `hub/fetch.py`): downloads exactly that SHA from Gogs with
   the bot account, checks the owner did not change (`C-17`), checks every file rule (`C-18`…`C-32`), stores the
   files by their hash in `data/blobs/` and makes `data/snapshots/<commit id>/`.
4. **Load test** — `commits.load_test()`: starts the sandbox, loads `Miner`, runs 2 public sample images (`C-33`).
5. **Active** — `commits.activate()`: the old active commit becomes `superseded`; group members get a notice.

If anything fails, the commit ends as `rejected` (with a reason the student sees) or `fetch_failed` (try again).
Failed commits are not counted in the daily limit.

## 4. The life of an eval

1. **Slot due** — `hub/scheduler.py` (every 2 s) uses `hub/schedule.py` (pure time math) to see if a slot is due.
   Busy, outside eval hours, skipped by the teacher, or "new machine, calibrate first" → the slot is skipped.
2. **Create** — `hub/evals.py` `create_eval()` in one database transaction picks the images
   (`sample_live`: least-used first, keeps positives/negatives, one per near-duplicate cluster), **freezes** the
   label versions, the seed and the list `{entrant: commit}` (so a new commit cannot change a running eval).
3. **Run** — one job `eval_run` per entrant: `evals.run_result()` takes free CPU cores (`hub/runslots.py`),
   runs the sandbox (`hub/sandbox/driver.py`), and sends images **one at a time** after the model is loaded.
   The hub measures time per image from outside the box.
4. **Score** — `evals.score_predictions()` uses `hub/scoring/`: parse each answer (`parse.py`), compute the
   pillars (`sn44.py` or `coco_map.py`), then `compose.score()`: `raw = Σ weight × pillar`, `after = β·max(raw−θ,0)`.
5. **Finish** — `evals.finish_if_complete()`: marks the eval done / partial / not counted, counts image use,
   marks shown images "revealed", rebuilds the board (`hub/board.py`).
6. **End of challenge** — the scheduler moves the challenge to `ending`, freezes active commits as `final`, runs
   one **final eval** on the hidden final pool, then `final_review`. The teacher presses Finalize.

Outcome colours: green = ok, **red = the student's own fault** (crash, bad output, too slow),
**grey = not counted** (server problem, everyone failed on the same image…). Table §R in `docs/edge-cases.md`.

## 5. The leaderboard

`hub/board.py` `build()` reads all results and computes, per entrant: the cards (last 30 evals), latency dots,
the window score (`hub/scoring/window.py`), ranks with shared ties, and the tie-break groups in public mode
(`hub/scoring/similarity.py`). The result is saved as one JSON row (`board_snapshots`) so the page loads fast.
`board.view()` hides what a viewer may not see (real names, test entries, others' details).

## 6. Where the rules live

Open `docs/edge-cases.md`, find the rule (e.g. `W-03`), then search the code and tests for that ID:

```
grep -rn "W-03" hub tests
```

Tests are named after rules (`test_W03_…`), so you can run just one rule: `pytest -k W03`.

---

## 7. Module reference (hub/)

| File | Job (one line) | Main functions |
|---|---|---|
| `app.py` | builds the web app: security headers, host check, static files, start/stop | `create_app()` |
| `cli.py` | command line `python -m hub …` | `serve`, `reset-teacher`, `setup-code`, `check-audit` |
| `config.py` | reads `data/config.toml` (port, Gogs address, bot token, engine) | `load()`, `set_value()` |
| `db.py` | SQLite connection, transactions, migrations | `one/all/run/insert`, `tx()`, `get_setting/set_setting` |
| `clock.py` | the only place for "now" (tests use a fake clock) | `now()`, `ts()`, `iso()` |
| `audit.py` | append-only history of every change, with a hash chain | `log()`, `verify_chain()` |
| `security.py` | passwords, sessions, sign-in limits, setup code, nickname rules | `new_session()`, `login_blocked()` |
| `webutil.py` | the `@api(auth=…)` wrapper, errors, CSRF header | `api`, `ApiError`, `fields()` |
| `users.py` | sign-up, approve, roles, remove (anonymize) | `signup()`, `approve()`, `change_role()` |
| `avatars.py` | makes safe 256 px avatars | `process()` |
| `challenges.py` | settings list (§6a), safe edits, the state machine, create / duplicate | `SETTINGS`, `update()`, `transition()`, `duplicate()` |
| `entrants.py` | join / leave / ban; who an entrant is | `join()`, `for_user()`, `display()` |
| `groups.py` | group mode: create, auto-balance, CSV, proposals, leaders | `create()`, `auto_balance()` |
| `gogs.py` | talks to Gogs (API) with the bot token | `GogsClient`, `parse_gogs_url()` |
| `fetch.py` | downloads a commit and checks the file rules | `fetch_snapshot()`, `snapshot_from_zip()` |
| `watch.py` | polls all repos, records "first seen" of each model | `Watcher` |
| `commits.py` | Gogs verification + commit flow + preflight + teacher upload | see §3 |
| `jobs.py` | the durable job queue (survives restarts) | `enqueue()`, `@handler` |
| `schedule.py` | pure time math for slots, eval hours, DST | `latest_due_slot()`, `in_hours()` |
| `scheduler.py` | the 2-second loop that drives challenges | `tick()`, `run_now()` |
| `evals.py` | create, run, score and finish evals; rescore | see §4 |
| `board.py` | the leaderboard JSON | `build()`, `view()` |
| `gallery.py` | marks correct / wrong / missed boxes per image | `mark()` |
| `integrity.py` | flags, mentor comments, audit re-run, baselines | `raise_flag()`, `audit_rerun()` |
| `machine.py` | detects a move to another computer; engine ping; recalibration every 20 evals | `check_on_start()`, `check_engine()`, `recalibrate_if_due()` |
| `disk.py` | free-space checks (uploads stop under 5 GB, read-only under 1 GB) | `free_bytes()`, `level()` |
| `backup_crypt.py` | the optional backup passphrase: encrypt / decrypt a `.chubbak` (AES-256-GCM, scrypt) | `encrypt_file()`, `decrypt_file()` |
| `runslots.py` | gives each sandbox run its own CPU cores; when busy, waiting runs go by rank (final first) | `CoreAllocator.take(kind=…)` |
| `images.py` + `images_worker.py` | cleans uploaded photos (rotation, colour, size) safely | `normalize()` |
| `gt/store.py` | images, label versions, pools, reveal rules | `save_labels()`, `assign_pool()` |
| `gt/yolo_io.py` | YOLO zip import/export | `analyze()`, `commit()` |
| `library.py` | the image library: folders, filtered image lists, move / review / send to a pool (calls `gt/store.assign_pool`) | `folders()`, `list_images()`, `send_to_pool()` |
| `pools_auto.py` | the automatic Sample / Live / Final split used by the new-challenge wizard | `auto_split()` |
| `channel.py` | chat: channels, messages, photos, reactions, pins, mutes, search | `post_message()`, `search()` |
| `sandbox/engine.py` | Docker command wrapper | `Engine` |
| `sandbox/driver.py` | runs one model on a list of images | `run_snapshot()` |
| `scoring/*.py` | math only (no database) | see file headers |

Every file starts with a comment block that says what it does and which rules it follows.

---

## 8. Common changes (recipes)

**Change a text on the screen** — edit `static/texts/en.json`, save, reload the page. See `docs/EDITING.md`.

**Change a font or colour** — edit `static/themes/<theme>/theme.css` (fonts at the top). See `docs/EDITING.md`.

**Change a default setting for new challenges** (e.g. images per eval) — `hub/challenges.py`, the `SETTINGS`
table: change the first value of `Spec(…)`. Existing challenges keep their values.

**Add a new challenge setting** — add a line to `SETTINGS` (type, limits), use it with
`challenges.settings_of(ch)["your_key"]`, add a label in `static/texts/en.json`, add a test.

**Change scoring weights or θ** — no code: Control panel › Scoring. The hub re-scores old evals from saved
answers automatically.

**Allow a new Python package for students** — add it to `sandbox_image/requirements.in`, rebuild the lock and
the image (`sandbox_image/build.sh <out.tar>`; `bundle/build.sh` does it when `sandbox_image/` is newer than the tar),
then build a new USB folder and install it (the installer loads the new image). Tell students.

**Add a database column** — never edit `001_initial.sql`. Add `hub/migrations/00N_what.sql` with
`ALTER TABLE … ADD COLUMN …`. It runs automatically at the next start.

**Run the tests** — `tools/dev.sh test` (all), or `.venv/bin/python -m pytest -q -k C08` (one rule).
Run them before and after every change.

---

## 9. Operations, demo and the USB bundle

| Command (on the server) | What it does |
|---|---|
| `chub status` | is everything running? (hub, engine, disk, last backup) |
| `chub selftest` | checks the sandbox limits for real and runs a tiny model; sets "sandbox ready" |
| `chub backup` / `chub restore --latest` | consistent backup while running / restore (hub stopped) |
| `chub upgrade <USB folder>` / `chub rollback` | upgrade with an automatic backup first / go back |
| `chub diagnostics` | a zip for help, without passwords or tokens |
| `chub reset-teacher <name>` | temporary password for a teacher who forgot theirs |
| `python -m hub demo` | the demo hub with a simulated class (no Gogs, no Docker needed) |

`chub` calls `python -m hub …`; the code is `hub/ops.py` (operations) and `hub/demo/` (demo only — it is never
active in a normal installation).

The USB folder is made by `bundle/build.sh` (needs internet, on the dev machine). Without internet,
`tools/repack.sh` makes a new USB folder from the old one plus your changed code. The dev kit
(`devkit/` on the USB) lets you run tests and rebuild the UI offline: `tools/dev.sh test`, `tools/dev.sh build`.

## 10. Safety rules (do not break these)

1. Never `import`, `exec`, or open a student's `.onnx` with ONNX tools on the hub itself. Only the sandbox runs
   student files.
2. Never mount label files, the database, or the Gogs token into the sandbox.
3. Never use `time.time()` in logic — use `hub.clock` (tests need the fake clock).
4. Never put a secret in a URL, a log, or git.
5. Every change of state writes an audit row (`audit.log`).
6. Change the rule in `docs/edge-cases.md` first, then the code, then the test.
