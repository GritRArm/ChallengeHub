---
id: CHUB-SDD
title: Software Design Document
subtitle: Modules, data, algorithms, interfaces and errors of Challenge Hub (IEEE 1016)
version: 1.0
date: 2026-12-02
status: Issued for review
audience: Developers who will read, change or test the code
history:
  - 1.0 | 2026-12-02 | Challenge Hub project | First issue
---

# Code organisation {#sec:code}

This chapter says where every source file lives and what it is for. Developers read it first, before they open a file.
The structure and the reasons behind it are in the Software Architecture Document (CHUB-SAD); this document goes
down to the module, table, formula and error code. Rule IDs such as `C-08` are defined in `docs/edge-cases.md`.
The program version reads `0.1.0-dev` in `hub/__init__.py` at the time of writing; the documents are version 1.0.

## The folder tree {#sec:code-tree}

```
challenge_hub/
  hub/                  the Python program (Starlette, SQLite, threads)
    api/                one route module per area of the web API
    gt/                 ground truth: images, labels, pools, YOLO import and export
    scoring/            pure scoring functions (no database, no clock)
    sandbox/            the docker wrapper and the host side of the sandbox protocol
    migrations/         numbered SQL files (001 to 005)
    demo/               demo hub (simulated sandbox and Gogs), never active in a normal install
  sandbox_image/        Dockerfile, harness.py, pinned package list of the sandbox image
  web/                  Svelte 5 + Vite source; builds into static/app/
    src/                shell/, lib/ (api, components), views/ (one folder per area)
  static/               index.html, boot.js, app/ (built), themes/, fonts/, texts/, preview/
  student_kit/          miner.py template, local_check.py, README
  bundle/               builds the USB folder: installers, systemd units, Windows scripts, locks
  tools/                dev.sh, repack.sh, rule_coverage.py
  tests/                unit, api, e2e, escape, fault, ui, sitecheck, rehearsal, bundle, fixtures
  docs/                 plan, rules, architecture, guides, manuals (docs/manuals/src/*.md)
  data/                 database, blobs, snapshots, config (never in git)
```

## The `hub/` package {#sec:code-hub}

Every module starts with a comment block that says what it does and which rules it follows. @tbl:files-1 to
@tbl:files-11 list all files of the package with their size and their job. Chapter 3 describes each module in detail.

@tbl:files-1 lists the files of the group "Start-up and web layer".

Table: Files of the group Start-up and web layer {#tbl:files-1 widths=34,8,58}

| File | Lines | Job |
|---|---|---|
| `hub/__init__.py` | 2 | Holds the package docstring and the `VERSION` string. |
| `hub/__main__.py` | 4 | Entry point of `python -m hub`: calls `cli.main`. |
| `hub/cli.py` | 206 | The command line `python -m hub <command>`: `serve`, `setup-code`, `reset-teacher USERNAME`, `make-teacher`, `check-audit`, `demo [--rebuild] [--port N]`, and every command registered by `ops` … |
| `hub/app.py` | 258 | Builds the Starlette application: the lifespan (database, blob store, engine check, orphan-container clean-up, services), the `Headers` wrapper (Host allow-list, security headers, gzip), static files … |
| `hub/app_state.py` | 43 | Process-wide handles (config, blob store, sandbox engine) for code that runs outside a request: job workers, the scheduler and the command line. |
| `hub/background.py` | 90 | Starts and stops the long-lived threads: housekeeping (hourly: expired sessions, stale sign-ups, temporary files, quarantined uploads, unsent chat photos, resume of interrupted imports), job workers … |
| `hub/webutil.py` | 227 | Shared helpers of every API handler: the `@api(auth=...)` decorator, `ApiError`, the CSRF header check, the "pending users may call only these routes" rule, the disk guard (507), JSON and raw body … |
| `hub/api/admin.py` | 391 | Teacher administration: site settings, audit log (list, CSV, revert), health data, grade export, group adjustments, latency-exclusion clearing, calibration, the Home "Needs you" queue, Gogs re-link … |
| `hub/api/auth.py` | 189 | Bootstrap state, first-teacher setup, sign-up, sign-in and sign-out, the own account, password change, avatar. |
| `hub/api/challenges.py` | 205 | Challenge list, create, edit, duplicate, the lifecycle actions, the open check, the announcement composer and the automatic pool split. |
| `hub/api/channel.py` | 179 | Chat channels, messages, photos, reactions, pins, read state, search and moderation. |
| `hub/api/commits.py` | 125 | Repository status, commit history, commit request, re-activation, invalidation, teacher upload, "Check repo" and job status. |
| `hub/api/entrants.py` | 106 | Joining and leaving challenges, "my entrant", teacher management of entrants and test entries. |
| `hub/api/evals.py` | 417 | Board, "my evals", eval detail with the gallery, eval images, teacher eval controls (run now, skip, delete, re-score, re-judge, final re-run and exclude) and the TV link. |
| `hub/api/gogs_link.py` | 106 | Linking a Gogs account or organization, the `.verify` check, and the teacher's Gogs settings (address, bot token, aliases). |
| `hub/api/groups.py` | 183 | Group-mode endpoints: list, create, auto-balance, CSV import, copy, proposals, invitations, decisions, leader, members, avatar. |
| `hub/api/gt.py` | 400 | Ground-truth API: image upload (raw body, 40 MB), image list and status, labels, YOLO import and export, pools, validator contributions, blob download. |
| `hub/api/kit.py` | 83 | The student kit downloads: the public sample set as a zip (images, labels, `data.yaml`, `settings.json`) and single sample images. |
| `hub/api/library.py` | 124 | The image library: folders, filtered lists, move, review, send to pools, unsend, delete. |
| `hub/api/notify.py` | 48 | The single poll endpoint and the notification list. |
| `hub/api/users.py` | 172 | Teacher user management (approve, reject, disable, reset password, role, remove, unlink Gogs), school classes, and avatar blobs. |
| `hub/api/validators.py` | 138 | Flags, mentor comments, audit re-run, tie-break overrides, baselines, code view, "make the code public", and model pre-labels. |

@tbl:files-2 lists the files of the group "Foundation".

Table: Files of the group Foundation {#tbl:files-2 widths=34,8,58}

| File | Lines | Job |
|---|---|---|
| `hub/clock.py` | 96 | The single source of time (`ts`, `monotonic`, `now`, `iso`, `parse`, `to_ts`) with a real clock and a test clock whose `advance()` moves both clocks and `jump()` moves only the wall clock. |
| `hub/config.py` | 209 | Reads and checks `data/config.toml`, writes single values back without losing comments (`set_value`), and writes files safely (`atomic_write`: temporary file, fsync, rename, fsync of the folder). |
| `hub/db.py` | 197 | SQLite access: one connection per thread, WAL, `synchronous=FULL`, foreign keys on, busy timeout 30 s; `tx()` transactions (`BEGIN IMMEDIATE`, nesting joins); migrations; JSON helpers; the `settings` … |
| `hub/blobs.py` | 111 | The content-addressed file store `data/blobs/ab/cdef…` (write to a temporary file, fsync, rename; read; stream; hard-link into another folder; delete). |
| `hub/audit.py` | 85 | Appends audit rows with the hash chain and verifies the chain; finds settings changes that are not yet announced. |
| `hub/security.py` | 309 | Passwords (scrypt), sessions (only the token hash is stored), sign-in throttling, the generic rate limiter, the setup code, and the rules for user names, nicknames (NFKC, case folding, confusable … |
| `hub/logsafe.py` | 37 | Removes secrets from the access log: the classroom TV link carries its read-only key in the address (`/tv/<slug>?k=...`), and this logging filter replaces the values of query parameters named `k`, … |
| `hub/disk.py` | 33 | Free-space levels of the data folder: `ok`, `low` (under 5 GB), `readonly` (under 1 GB). |
| `hub/machine.py` | 167 | Knows which computer this is (fingerprint in `meta.machine_id`); marks calibration as needed after a move; pings the engine and keeps `sandbox_ok` honest; checks the engine disk and frees space; … |

@tbl:files-3 lists the files of the group "People and entry".

Table: Files of the group People and entry {#tbl:files-3 widths=34,8,58}

| File | Lines | Job |
|---|---|---|
| `hub/users.py` | 387 | Accounts: setup of the first teacher, sign-up, edit of a rejected sign-up, approve and reject, disable, password reset and change, role change, removal (hard delete for pending or rejected, anonymize … |
| `hub/avatars.py` | 68 | Makes safe 256 px WebP avatars from PNG, JPEG, WebP or GIF uploads (format by signature, at most 5 MB and 25 megapixels, first frame, EXIF rotation, centre crop, metadata dropped). |
| `hub/entrants.py` | 204 | Entrants: join and leave, ban/unban/withdraw (and the restore of a model after an unban), teacher test entries, and the card data of an entrant for a viewer (real names only for staff or the owner). |
| `hub/groups.py` | 399 | Group mode: groups made by hand, auto-balanced (seeded, round-robin over class and year buckets), by CSV (all or nothing) or copied; student proposals and invitations; leaders; moves; and the … |

@tbl:files-4 lists the files of the group "Challenge life".

Table: Files of the group Challenge life {#tbl:files-4 widths=34,8,58}

| File | Lines | Job |
|---|---|---|
| `hub/challenges.py` | 575 | Challenges: the settings schema (`SETTINGS`), edits with audit diffs and an optimistic lock, create and duplicate, the state machine (`TRANSITIONS`, `transition`), the open check, pause, resume, … |
| `hub/schedule.py` | 95 | Pure time arithmetic for slots: the latest due slot, the next allowed slot, the slot-grid anchor, eval-hour windows (overnight windows, weekday mask, time zone) and the count of possible evals. |
| `hub/scheduler.py` | 348 | The scheduler loop (tick every 2 s): scheduled to open, open to ending, live evals for due slots, the final eval, retries of server-failed finals, recovery of dead jobs (start and every 30 s), the … |
| `hub/pools_auto.py` | 197 | Decides the automatic split of reviewed images into sample, live and final and then calls `store.assign_pool`, so every pool guard still applies (@sec:alg-autosplit). |
| `hub/runslots.py` | 76 | Gives each sandbox run its own whole cores and orders waiting runs by rank (@sec:alg-slots). |

@tbl:files-5 lists the files of the group "Models and evals".

Table: Files of the group Models and evals {#tbl:files-5 widths=34,8,58}

| File | Lines | Job |
|---|---|---|
| `hub/gogs.py` | 671 | The Gogs API v1 client (standard library only, no environment proxies, timeouts 3 s and 20 s), address parsing, the `.verify` check with its hints, code generation and the back-off schedule after … |
| `hub/fetch.py` | 813 | Fetches one SHA with dulwich, pre-scans the git pack for bombs, walks the tree, applies the file rules C-18 to C-32, computes the hashes, and builds the snapshot. |
| `hub/watch.py` | 506 | The repo watch: polls the branch heads of every linked repository, fetches new history into a per-repository bare store, computes model hashes parents-first, and records first-seen rows and the … |
| `hub/commits.py` | 598 | Gogs verification (start and check), the commit preconditions, the commit request, the `commit_fetch` job, load test, activation, re-activation, teacher upload, invalidation, "Check repo" … |
| `hub/jobs.py` | 210 | The durable job queue: idempotent enqueue, leasing by lane and priority, heartbeat, finish and fail with retry, failure hooks, recovery of expired leases and the worker pool. |
| `hub/evals.py` | 640 | Eval cycles: sampling, roster, creation in one transaction, running one result in the sandbox, latency judging, scoring, streak updates, closing an eval, member notifications, re-score and re-judge. |
| `hub/gallery.py` | 46 | Marks each box of an image as true positive, false positive or false negative for the gallery (display only; a test checks it against `sn44.analyze`). |
| `hub/board.py` | 409 | Builds the board snapshot (cards, latency dots, window scores, ranks, tie-break chips, final ranking) and filters it per viewer. |
| `hub/integrity.py` | 175 | Flags, mentor comments, audit re-run (compares stored and new predictions; mean IoU at least 0.95 and at least 95 percent matched is "consistent"), tie-break overrides, baselines and pre-labels. |

@tbl:files-6 lists the files of the group "Images and labels".

Table: Files of the group Images and labels {#tbl:files-6 widths=34,8,58}

| File | Lines | Job |
|---|---|---|
| `hub/images.py` | 132 | Normalizes an upload by running `images_worker.py` in a helper process with a 20 s timeout; pHash helpers and near-duplicate clusters. |
| `hub/images_worker.py` | 249 | The helper process: magic-byte format check, size limits (100 megapixels, 40 MB, minimum side 32 px, aspect at most 8), first frame, 8-bit sRGB, EXIF once, long side at most 1920 px, JPEG quality 95 … |
| `hub/library.py` | 356 | The image library: the folder tree (fixed folders, challenges with pools, the teacher's folders), filtered lists, bulk review, send to pool and delete on top of `gt/store`. |
| `hub/gt/store.py` | 969 | The ground-truth store: ingest, clusters, image lifecycle, label versions (save, review, revert, transform, pre-label), pools and their guards, frozen versions, reveal, usable pool, pool warnings, … |
| `hub/gt/yolo_io.py` | 875 | YOLO label parsing, the two-phase zip import (`analyze_zip`, `start_import`, `commit`, resumable) and the streamed export. |
| `hub/gt/boxes.py` | 131 | Box geometry for labels: cleaning, QA warnings, hard checks at review and dihedral transforms. |
| `hub/gt/contrib.py` | 223 | Validator contributions: limits (200 per day, 1000 pending), submit, withdraw, inbox, decisions, optional labels. |

@tbl:files-7 lists the files of the group "Chat".

Table: Files of the group Chat {#tbl:files-7 widths=34,8,58}

| File | Lines | Job |
|---|---|---|
| `hub/channel.py` | 1058 | Channels, messages, photos, mentions, emoji reactions, read state, search, moderation (pin, mute, lock, slow mode, delete), the system messages of challenge transitions, and the poll. |
| `hub/notify.py` | 126 | Notifications with coalescing, trimming to 200 per user, and removal of scores from final notices before finalize. |

@tbl:files-8 lists the files of the group "Scoring".

Table: Files of the group Scoring {#tbl:files-8 widths=34,8,58}

| File | Lines | Job |
|---|---|---|
| `hub/scoring/__init__.py` | 1 | Package docstring. |
| `hub/scoring/types.py` | 64 | The plain data types: `PredBox`, `GtBox`, `GtImage`, `Parsed`. |
| `hub/scoring/parse.py` | 121 | Turns one raw miner frame into clean boxes and counts what was thrown away (@sec:alg-parse). |
| `hub/scoring/sn44.py` | 238 | The SN44 pillars: adaptive-IoU mAP50, FP score, precision, recall and F1 (@sec:alg-sn44). |
| `hub/scoring/coco_map.py` | 134 | COCO mAP50-95 and mAP50 with the arithmetic of pycocotools (@sec:alg-coco). |
| `hub/scoring/compose.py` | 60 | Raw and after-θ scores, the empty-model rule and weight checks (@sec:alg-compose). |
| `hub/scoring/window.py` | 146 | The leaderboard window and the ranking (@sec:alg-window). |
| `hub/scoring/latency.py` | 96 | Percentile, classification and the streak state machine (@sec:alg-latency). |
| `hub/scoring/similarity.py` | 236 | The score-based copy test, anchored grouping and prediction agreement (@sec:alg-tiebreak). |
| `hub/scoring/bootstrap.py` | 137 | The bootstrap interval of the final score (@sec:alg-bootstrap). |

@tbl:files-9 lists the files of the group "Sandbox".

Table: Files of the group Sandbox {#tbl:files-9 widths=34,8,58}

| File | Lines | Job |
|---|---|---|
| `hub/sandbox/__init__.py` | 5 | Re-exports `Engine`, `EngineError`, `ImageIn`, `ImageOut`, `Limits`, `RunResult` and `run_snapshot`. |
| `hub/sandbox/engine.py` | 265 | The docker CLI wrapper: ping, image check and load, container list, kill, remove, inspect, staging of a snapshot, the `docker run` command line, engine disk and space clean-up (@tbl:docker-flags). |
| `hub/sandbox/driver.py` | 485 | The host side of the protocol: starts the container, waits for `hello`, measures the echo, sends `init`, sends images one by one with deadlines, times each, classifies every failure, keeps the log … |
| `sandbox_image/harness.py` | 256 | Runs inside the container: moves the protocol to private descriptors, redirects prints to stderr, imports `miner.py`, builds `Miner(path)`, answers `echo`, `init`, `predict`, `bye`. |

@tbl:files-10 lists the files of the group "Operations".

Table: Files of the group Operations {#tbl:files-10 widths=34,8,58}

| File | Lines | Job |
|---|---|---|
| `hub/ops.py` | 1252 | The operations module behind `chub` and the Admin pages: self-test (limit probes, tiny model, echo baseline), backup, restore, nightly backup with pruning, upgrade guard and upgrade, rollback, … |
| `hub/backup_crypt.py` | 138 | Optional encryption of backups (AES-256-GCM in 1 MB chunks, scrypt key; the header and the chunk number and last-chunk mark are authenticated). |

@tbl:files-11 lists the files of the group "Demo only".

Table: Files of the group Demo only {#tbl:files-11 widths=34,8,58}

| File | Lines | Job |
|---|---|---|
| `hub/demo/__init__.py` | 1 | Package docstring. |
| `hub/demo/build.py` | 551 | Builds the demo hub: a simulated 8-hour school day produced by the real modules under a fake clock, with several challenges (individual, group, finalized, paused, draft). |
| `hub/demo/scenes.py` | 86 | Draws synthetic "fruit on a table" photos with their boxes (no real photos, no licences). |
| `hub/demo/sim.py` | 201 | Simulated sandbox (`run_snapshot`) and Gogs: models answer like a pretend model of a given skill and speed, deterministic per image. |


## Other source folders {#sec:code-other}

@tbl:other-files lists the files outside `hub/` and `web/` that make up the product.

Table: Other source files {#tbl:other-files widths=34,66}

| File or folder | Job |
|---|---|
| `hub/migrations/001_initial.sql` | Schema version 1: all main tables, indexes and the triggers that make the audit log append-only. |
| `hub/migrations/002_gt.sql` | Version 2: thumbnails and ingest facts, label warnings, pool demotion, contribution merging, the table `gt_imports`, provenance triggers. |
| `hub/migrations/003_channel.sql` | Version 3: message meta, the change log `channel_events`, mute lifting, indexes for the poll. |
| `hub/migrations/004_library.sql` | Version 4: the library folders and their images. |
| `hub/migrations/005_chat_attachments.sql` | Version 5: chat photos (`message_attachments`) and the rename of the old reaction names to emoji. |
| `sandbox_image/Dockerfile` | The sandbox image: `python:3.12-slim-bookworm`, hash-locked packages, no pip, no setuid files, user 65534, entry point `python -I /opt/chub/harness.py`. |
| `sandbox_image/harness.py` | The program inside the container (chapter 3, chapter 7). |
| `sandbox_image/requirements.in`, `requirements.lock` | The five packages students may use (numpy, opencv-python-headless, onnxruntime, pillow, pydantic) and their pinned, hashed versions. |
| `sandbox_image/build.sh` | Builds the image and saves it as `bundle/out/chub-sandbox-1.tar`. |
| `student_kit/miner.py` | Template miner for YOLO11 and YOLO26 ONNX models with the SN44 contract. |
| `student_kit/local_check.py` | Computes on the student's PC the same score the board would give on the sample set. |
| `student_kit/README.md` | Short instructions for students. |
| `bundle/build.sh` | Builds `ChallengeHub-<version>/` (chapter 9). |
| `bundle/build-devkit.sh`, `build-student-kit.sh` | Build the `devkit/` and `student-kit/` parts. |
| `bundle/versions.env` | Pinned downloads with SHA-256. |
| `bundle/locks/*.lock`, `*.in`, `relock.sh` | Hash-locked Python packages for runtime, dev kit and student kit; `relock.sh` refreshes them. |
| `bundle/linux/install.sh`, `uninstall.sh` | Installer and uninstaller for Linux. |
| `bundle/linux/preflight.py` | Install checks that are awkward in bash: free disk, file system type, clock, who uses the port. |
| `bundle/linux/bin/chub` | The one command for the teacher (@tbl:cli-chub). |
| `bundle/linux/bin/chub-hub-run`, `chub-engine-run` | Start the hub and the private engine. |
| `bundle/linux/systemd/*` | `chub-engine.service`, `challenge-hub.service`, `chub-backup.service`, `chub-backup.timer`. |
| `bundle/windows/*` | `install.bat`/`install.ps1`, `selftest.bat`/`selftest.ps1`, `uninstall.bat`, `chub-boot.ps1` (keep-alive task), `chub-common.ps1` (helpers), `build-wsl.sh`, `wsl/Dockerfile`, `wsl/wsl.conf`, `README-WINDOWS.txt`. |
| `bundle/lib/cgroup-nest.sh` | Lets a test container run its own engine; used only by build and test scripts. |
| `bundle/devkit/setup.sh`, `README.md` | Creates a working copy of the project from the USB dev kit with no internet. |
| `tools/dev.sh` | `setup-check`, `ui`, `ui-watch`, `test`, `serve`, `shell` for developers. |
| `tools/repack.sh` | Makes a new USB folder from an old one and the changed code, offline. |
| `tools/rule_coverage.py` | Lists which rule IDs of `docs/edge-cases.md` appear in a test. |
| `tests/unit`, `tests/api` | Fast tests of pure functions and of the API with a temporary database and a fake clock. |
| `tests/e2e` | Tests with a real Gogs 0.14.4 container and the real sandbox (`gogs_dev.py` starts Gogs). |
| `tests/escape` | Tests that prove the container limits by trying to break them. |
| `tests/fault` | Tests of faults: engine down, disk full, kill and restart, locked database. |
| `tests/ui`, `tests/sitecheck` | Browser tests (Playwright) and the crawl of every role, page and width. |
| `tests/rehearsal` | The offline school rehearsal: 30 students, three browser engines, overnight soak run. |
| `tests/bundle` | Install, upgrade, rollback and air-gap tests of the USB folder, and `test_ops.py` for `hub/ops.py`. |
| `tests/fixtures` | Sample miners and helpers shared by the tests. |

## The static files {#sec:code-static}

`static/index.html` is the page shell. It loads `static/boot.js` synchronously from the head; this small file applies the
saved theme before the first paint and shows a plain page to browsers that are too old (O-32). It is a separate file
because the Content-Security-Policy does not allow inline scripts. `static/app/` holds the built, hashed
JavaScript and CSS. `static/themes/<name>/` holds `theme.css` and `theme.json` for the nine themes (`midnight`,
`aurora`, `carbon`, `sunset`, `forest`, `ocean`, `sakura`, `paper`, `projector`) and `index.json` lists them.
`static/fonts/` holds the bundled fonts (Inter, JetBrains Mono, Manrope, Newsreader, Nunito, Space Grotesk, Noto Color
Emoji) and `fonts.css`. `static/texts/` holds `en.json` and `en.teacher.json`. These are the files a teacher edits
without a rebuild.

## The web source {#sec:code-web}

The web source has 150 files under `web/src/`: Svelte components (`.svelte`), TypeScript (`.ts`), one CSS file for the
shell and one for the teacher screens, and two JSON data files (`lib/api/scenes.json` for the mock layer and `views/chat/emoji-data.json`
for the emoji picker). Every Svelte file starts with a comment that says what it shows and which API it uses. The tables
below list them by folder.

@tbl:web-root lists the files of `web/src/`.

Table: Files of `web/src/` {#tbl:web-root widths=30,8,62}

| File | Lines | Job |
|---|---|---|
| `App.svelte` | 148 | The page frame. Decides what to show from the sign-in phase (first-time setup, sign-in, waiting for approval, must change password, or the app) and the address: the header, the bottom bar … |
| `app.css` | 136 | Global styles. Everything visual comes from theme tokens (static/themes/<name>/theme.css). |
| `main.ts` | 22 | Entry point: picks the API (real or mock), loads the texts, starts the app. |
| `routes.teacher.ts` | 55 | Routes of the teacher, data and validator screens. |
| `typings.d.ts` | 6 | Type declarations for imports of non-code files. |

@tbl:web-shell lists the files of `web/src/shell/`.

Table: Files of `web/src/shell/` {#tbl:web-shell widths=30,8,62}

| File | Lines | Job |
|---|---|---|
| `BottomBar.svelte` | 72 | Phone-only bottom bar: the same tabs as the top bar for the role (Group and Groups move to More), with an unread badge on Chat, and a More sheet (kit, group, challenges, appearance … |
| `Header.svelte` | 149 | Top bar: logo, challenge switcher, role tabs (teacher: Home, Board, Chat, Images, [Groups], Control; student: Home, Board, Evals, My model, Chat, [Group]; validator: Home, Board, Chat … |
| `MockBar.svelte` | 33 | Preview-only controls in the corner (switch role, individual/group mode, finish the running eval). |
| `Popover.svelte` | 30 | Small dropdown used by the header menus: a trigger button plus a floating panel that closes on outside click or Escape. |
| `tabs.ts` | 31 | The main navigation tabs per role, shared by the top bar (Header) and the phone bottom bar (BottomBar). |

@tbl:web-lib lists the files of `web/src/lib/`.

Table: Files of `web/src/lib/` {#tbl:web-lib widths=30,8,62}

| File | Lines | Job |
|---|---|---|
| `boardstore.svelte.ts` | 51 | Loads the board snapshot, keeps it live and marks the eval that just arrived so its cards can animate. |
| `clock.svelte.ts` | 13 | One shared 1-second clock for countdowns. |
| `commitText.ts` | 24 | Turns a commit's reason code into words: errors.fetch_<code> (repo files), errors.load_<code> (sandbox start), or errors.<code>; the optional detail from the server follows in brackets. |
| `controlSchema.ts` | 159 | The control panel's fields, one entry per teacher setting, with the real setting keys of the backend (hub/challenges.py SETTINGS). |
| `controlView.ts` | 129 | The Simple + Advanced layout of the control panel: which fields are Everyday and which sit in the Advanced lines, the one-line summaries, input checks and small helpers. |
| `extRoutes.ts` | 31 | Route table for screens that live in their own files (teacher, data, validator). |
| `format.ts` | 30 | Small formatting helpers: 2-decimal scores, clock times, mm:ss, hue from a name. |
| `i18n.svelte.ts` | 58 | Tiny i18n: all user-facing strings come from /static/texts/<lang>.json (editable without a rebuild, O-51). |
| `icons.ts` | 226 | Lucide (ISC) icon nodes, imported one by one so unused icons never reach the bundle. |
| `md.ts` | 62 | A tiny, safe Markdown reader for challenge specs: headings, paragraphs, bullet and numbered lists, code blocks, **bold**, *italic* and `code`. |
| `motion.ts` | 14 | Shared motion helpers: easing curves and the spring used when rows change rank. |
| `notif.ts` | 32 | Turns a notification row {kind, payload} into a sentence (texts notif.kind.<kind>) and a link. |
| `optimistic.ts` | 16 | Optimistic update for safe toggles and buttons: the screen changes at once, the request runs after, and if it fails the screen goes back and a toast says why. |
| `paths.ts` | 10 | Links that must also work before the first challenge exists (a fresh install). |
| `poll.svelte.ts` | 208 | The one cheap poll for chat, unread counts, notifications and board changes. |
| `prefetch.ts` | 89 | Makes the next click instant. |
| `prefs.svelte.ts` | 137 | Personal options: theme, accent, density, text size, motion. |
| `router.svelte.ts` | 80 | Client-side router on the history API. |
| `scrollsync.ts` | 128 | Every strip on the board (the eval-number header and each row of cards) scrolls together; the page itself never scrolls sideways. |
| `session.svelte.ts` | 122 | Who is signed in (and in which phase: setup, sign-in, waiting for approval, must change password, normal), which challenges exist and which one is selected, notifications, chat panel width … |
| `teacherTexts.svelte.ts` | 47 | Texts of the teacher, data and validator screens live in static/texts/en.teacher.json (editable without a rebuild, same rules as en.json). |
| `tip.ts` | 51 | One global tooltip for every [data-tip]: it lives outside scroll containers, so nothing clips it (grey-card reasons, latency dots, disabled-button reasons). |
| `toast.svelte.ts` | 16 | Toast messages (optionally with Undo) shown at the bottom of the screen. |
| `tz.ts` | 21 | The time-zone note (O-48). |
| `uid.ts` | 15 | A random id for idempotency keys (chat client_msg_id, commit idem). |
| `version.ts` | 20 | O-45 — every hub answer carries `x-chub-version`. |

@tbl:web-lib-api lists the files of `web/src/lib/api/`.

Table: Files of `web/src/lib/api/` {#tbl:web-lib-api widths=30,8,62}

| File | Lines | Job |
|---|---|---|
| `client.ts` | 549 | The real fetch client. Sends X-CHUB: 1 on every non-GET (CSRF guard). |
| `index.ts` | 19 | Swappable API: the real fetch client, or (preview and UI tests) the mock data layer, loaded on demand. |
| `mock.ts` | 330 | Mock data layer: realistic data in exactly the documented shapes, for the design preview and UI tests. |
| `mockdata.ts` | 156 | Seeded generators for the mock layer: entrants, scores, eval detail, chat. |
| `teacher.ts` | 103 | Small fetch client for the teacher, data and validator screens. |
| `types.ts` | 357 | Wire shapes. Board follows docs/architecture.md "Board snapshot JSON" exactly; the rest is the planned API. |

@tbl:web-lib-components lists the files of `web/src/lib/components/`.

Table: Files of `web/src/lib/components/` {#tbl:web-lib-components widths=30,8,62}

| File | Lines | Job |
|---|---|---|
| `Avatar.svelte` | 27 | Round avatar: picture if the API gives one, otherwise a coloured monogram from the name. |
| `CopyBtn.svelte` | 34 | Small copy button with a "Copied" tooltip (used for commit ids and logs). |
| `Countdown.svelte` | 30 | Circular countdown to the next eval with mm:ss and the word NEXT. |
| `EvalCard.svelte` | 108 | One eval card, built to be read in a glance: the score big ("from <raw>" small), the two pillars (mAP, FP) as tiny bars with their numbers, a corner dot for latency. |
| `FormField.svelte` | 23 | A label, an input (text, password, select-like slot) and an optional hint or error line under it. |
| `Icon.svelte` | 23 | Draws a Lucide line icon by name (one stroke width, one colour). |
| `LineChart.svelte` | 90 | Line chart (uPlot) with focus-on-hover, tooltip and dotted vertical commit lines. |
| `Markdown.svelte` | 31 | A challenge spec written in simple Markdown, drawn with our own styles (no raw HTML is ever inserted). |
| `Modal.svelte` | 41 | Centered dialog with a title, close button, Escape to close and focus return. |
| `Num.svelte` | 27 | A number that counts smoothly to its new value (respects the motion setting). |
| `Ring.svelte` | 34 | Thin circular progress ring, optionally pulsing or sweeping. |
| `Skeleton.svelte` | 16 | Grey shimmer block shown instead of a spinner while data loads, sized to avoid layout shift. |

@tbl:web-lib-components-teacher lists the files of `web/src/lib/components/teacher/`.

Table: Files of `web/src/lib/components/teacher/` {#tbl:web-lib-components-teacher widths=30,8,62}

| File | Lines | Job |
|---|---|---|
| `AssignBar.svelte` | 118 | "Send to [challenge] [pool] [Send]" for the selected pictures, and the guard answers when the server refuses: which pictures cannot go in and why, near-duplicate choices (move the whole … |
| `CodeView.svelte` | 54 | Source text with line numbers. |
| `Confirm.svelte` | 50 | One dialog for every destructive or audited action: a short sentence, then only the inputs the API asks for (reason, own password, typed word) and the server's own error if it refuses. |
| `ExtHost.svelte` | 34 | Loads one lazy screen from the extra route table (teacher, data, validator), checks the role, and shows a skeleton meanwhile. |
| `ImageGrid.svelte` | 156 | The grid of library pictures with the whole selection behaviour: a big round check on every tile; once one picture is selected a plain click ANYWHERE on a tile toggles it; Ctrl/Cmd+click … |
| `ImageTile.svelte` | 63 | One picture of the library grid: lazy thumbnail, a big round check (30 px, shown on hover and always while selecting), the name, the label status badge and the pools it is in. |
| `SectionTabs.svelte` | 57 | Page title and the tab strip of one area (Data, Admin or Validator tools); the strip scrolls sideways on phones. |
| `icons.ts` | 50 | Extra Lucide icons for the teacher screens. |
| `teacher.css` | 50 | Shared look of the teacher, data and validator screens (loaded with them, never with the student screens). |

@tbl:web-views lists the files of `web/src/views/`.

Table: Files of `web/src/views/` {#tbl:web-views widths=30,8,62}

| File | Lines | Job |
|---|---|---|
| `Account.svelte` | 46 | My account: Gogs link status (link and verify any time), avatar, link to change password and sign out. |
| `Appearance.svelte` | 108 | Appearance settings: gallery of 9 live-preview theme cards, accent colours, density, text size and motion. |
| `Board.svelte` | 213 | The leaderboard: big title with a state chip and "students · interval · evals · ends", a thin progress line that fills until the next eval, the round countdown, a compact legend with Oldest … |
| `BoardChart.svelte` | 64 | Chart tab of the board: one line per entrant, your line, top-ranked line, BEST line and dotted commit lines. |
| `BoardFinal.svelte` | 137 | The final ranking after the challenge ends (F-01…F-21): rank, entrant, the final-eval score, the window score and — when the teacher chose the blend formula — the blended total. |
| `BoardLegend.svelte` | 56 | The compact legend bar above the board: card border colours, latency dots, how to read a card (score from raw, the two bars), and the Oldest / Newest buttons that move all rows together. |
| `BoardRow.svelte` | 106 | One leaderboard row: rank, avatar (or stacked group members with leader badge), name, short commit with copy button, evals counted (or "same model as #1"), score official/provisional, and … |
| `Boxes.svelte` | 57 | Draws the boxes of one gallery image as an SVG over the picture. |
| `Chat.svelte` | 108 | The full-page chat (Discord style). |
| `Control.svelte` | 285 | The teacher control panel in two levels. |
| `EvalDetail.svelte` | 171 | One eval: score tiles, per-class AP, latency stats, logs (copyable) and the image gallery. |
| `Evals.svelte` | 170 | My evals: summary tiles, the final eval (locked until Finalize, then a link to its detail), score chart (raw, after, window mean, commit lines) and a filterable table that opens the eval … |
| `Gallery.svelte` | 132 | Image gallery of an eval: ground truth (white dashed), hits (green solid), false alarms (red dotted), misses (orange dash-dot), each also with an icon. |
| `Home.svelte` | 189 | Home. Teacher: next-eval countdown, counters and the "Needs you" queue with one-click actions and a 10 s undo. |
| `Soon.svelte` | 20 | The "page not found" message for unknown addresses and screens the viewer may not open, with a Home button. |
| `Tv.svelte` | 115 | TV / projector board: full screen, big type, countdown, auto-scrolling pages of rows. |

@tbl:web-views-auth lists the files of `web/src/views/auth/`.

Table: Files of `web/src/views/auth/` {#tbl:web-views-auth widths=30,8,62}

| File | Lines | Job |
|---|---|---|
| `AuthLayout.svelte` | 37 | The centered card used by setup, sign-in, sign-up, waiting-for-approval and change-password pages (no header, because nobody is signed in yet or the account is limited). |
| `ChangePassword.svelte` | 51 | Change-password form. A teacher-reset temporary password forces this page before anything else (must_change). |
| `GogsLink.svelte` | 113 | Linking a Gogs account (or, in group mode, a Gogs organization) in three steps: paste the profile address, create a repo and commit a ".verify" file holding a one-time code, then press … |
| `Pending.svelte` | 55 | The page a limited (not yet approved) or rejected account sees: status, the data given at sign-up, the Gogs verification steps (they can be done while waiting), and for rejected accounts … |
| `Setup.svelte` | 42 | First start of a new hub: create the first teacher account with the one-time setup code. |
| `SignIn.svelte` | 43 | Sign-in form with "remember me" and a link to sign up. |
| `SignUp.svelte` | 18 | Sign-up form: name, nickname, year/class, role request, Gogs profile address, username, password, optional avatar. |
| `SignupForm.svelte` | 97 | The shared form for creating an account (mode "new") or fixing a rejected one (mode "edit"). |

@tbl:web-views-chat lists the files of `web/src/views/chat/`.

Table: Files of `web/src/views/chat/` {#tbl:web-views-chat widths=30,8,62}

| File | Lines | Job |
|---|---|---|
| `ChannelList.svelte` | 72 | The channels, grouped: "Whole school" (announcements, general), then one block per challenge (its channel and its group channels). |
| `ChatHeader.svelte` | 70 | The top of the message column: channel name and "challenge · N people", Locked / Slow mode / Archived marks, the Pinned messages button with its count, a search button, and (teacher) the … |
| `Composer.svelte` | 225 | The message box at the bottom of the chat page: photo tray (add by button, paste or drag and drop; up to 4, 10 MB each), emoji button (full picker), @mention suggestions (arrow keys, Tab or … |
| `EmojiPicker.svelte` | 125 | The full emoji picker: search by name or keyword, nine categories plus "Frequent" (kept in this browser), colour glyphs from the bundled Noto Color Emoji font. |
| `MessageItem.svelte` | 141 | One chat line: avatar, name and role, time, "edited" mark, the reply quote, the text (bold, code, links, @mentions), photos, reaction pills with "+" (full emoji picker), and the hover … |
| `MessageList.svelte` | 110 | The scrolling message area of the open channel: "show earlier messages", day dividers, grouped messages, system lines, the Pinned view (click a pin to jump to it), the "back to the latest" … |
| `ModDialogs.svelte` | 82 | The dialogs of the chat page: edit history of a message (teacher), mute a person (10 min, 1 h, 1 day, until lifted; this channel or all), the list of muted people with Lift, and the "Delete … |
| `People.svelte` | 46 | The people who can read the open channel, in sections (Teacher, Validators, Students) with avatars; a long list shows the first twelve of a section and "+ N more". |
| `Photos.svelte` | 77 | The photos of one message (a single photo at its own shape, 2 to 4 as a small grid). |
| `PinnedBanner.svelte` | 30 | A gold strip under the channel header with the newest pinned message ("Pinned · Ms Rivera: …"); a click jumps to it. |
| `SearchPanel.svelte` | 128 | Message search. A text field, chips (This channel / All channels, From person, Has photo), the results (author, time, channel name in All mode, a snippet with the match marked), "Load … |
| `state.svelte.ts` | 345 | All state and server calls of the chat page in one place (the components only draw and call methods): channels, the open channel's messages (latest page, older pages, a "jumped to" page) … |
| `text.ts` | 108 | Small pure helpers of the chat page: safe message formatting (bold, code, links, @mentions), emoji-only detection, day labels, grouping, size text. |

@tbl:web-views-control lists the files of `web/src/views/control/`.

Table: Files of `web/src/views/control/` {#tbl:web-views-control widths=30,8,62}

| File | Lines | Job |
|---|---|---|
| `Advanced.svelte` | 84 | The "Advanced" card: one line per group of rarely changed settings, each with a one-line live summary of the current values; a click opens that group's fields (one open at a time). |
| `Checklist.svelte` | 115 | The "Setup checklist" card. |
| `Everyday.svelte` | 111 | The "Everyday settings" card: End (with +1 day / +1 week), eval every, images per eval, commits per student per day, speed limit per image, names on the board, and four switches. |
| `FieldInput.svelte` | 66 | One settings field of the Advanced card (label + the right input for its type, a lock when frozen, a reset button when changed, a plain-words problem line when the value is not acceptable). |
| `StatusCard.svelte` | 81 | The status card at the top of the control panel: a countdown ring (or a state icon), one plain sentence ("Running · next eval #53 in 6 min"), when it ends, evals done, sandbox and disk, and … |
| `Tools.svelte` | 65 | The "More tools" card at the bottom of Control: one-click links to the pages that have no tab of their own. |
| `TvLink.svelte` | 48 | The "Show on TV" dialog: open the board on this screen at once (you are signed in), or make a read-only link (no login) for another screen, copy it, replace it, revoke it. |

@tbl:web-views-data lists the files of `web/src/views/data/`.

Table: Files of `web/src/views/data/` {#tbl:web-views-data widths=30,8,62}

| File | Lines | Job |
|---|---|---|
| `Export.svelte` | 64 | Download a pool as a YOLO zip (split + label version), with the number of images that will be in it; shows disk use. |
| `Import.svelte` | 183 | YOLO zip import as three steps (inside the library's Import dialog): 1 choose the zip, 2 read the report and match class names, 3 commit with progress and a result list. |

@tbl:web-views-home lists the files of `web/src/views/home/`.

Table: Files of `web/src/views/home/` {#tbl:web-views-home widths=30,8,62}

| File | Lines | Job |
|---|---|---|
| `FirstSteps.svelte` | 72 | Teacher Home before the first challenge exists (a fresh install): the five "first time" steps from the teacher guide, each a link to the page where it is done, with a tick when the hub … |

@tbl:web-views-library lists the files of `web/src/views/library/`.

Table: Files of `web/src/views/library/` {#tbl:web-views-library widths=30,8,62}

| File | Lines | Job |
|---|---|---|
| `ActionBar.svelte` | 57 | The bar at the bottom while pictures are selected: "N selected", Label them, Mark reviewed, Send to [challenge] [pool] Send, Move to folder, Remove and Clear. |
| `FolderTree.svelte` | 71 | The left column of the library: All images, Unsorted, Validator photos (with the "N new" badge), Challenges with their Sample / Live / Final pools (Final shows a lock), My folders with … |
| `ImportDialog.svelte` | 30 | "Import YOLO zip" in a dialog over the library: pick the challenge whose classes the zip's class ids map to, then the three import steps. |
| `LabelCanvas.svelte` | 333 | The drawing surface of the labeling window. |
| `LabelDrawer.svelte` | 155 | The side panel of the labeling window: the list of boxes (pick, change class, delete), QA warnings, the version history with revert, image status actions (reject, quarantine, retire ...) … |
| `LabelModal.svelte` | 377 | The labeling window over the library (like Ultralytics): class chips with the keys 1-9, the picture with the crosshair in the active class colour, 9-handle boxes, undo/redo, <- -> for the … |
| `Library.svelte` | 353 | The image library for all challenges: folder tree on the left (All, Unsorted, Validator photos, challenges with Sample/Live/Final, My folders), a grid of pictures with easy selection (big … |
| `NameDialog.svelte` | 34 | A small dialog to type a folder name (new folder or rename). |
| `PoolInfo.svelte` | 47 | Above the grid of a challenge or pool folder: how many pictures are usable in each pool, the pool warnings (too few images, a class missing, split near-duplicates ...) and a link to … |
| `Redirect.svelte` | 25 | Nothing. Old Data addresses (/c/<slug>/data, .../upload, .../import, .../inbox, .../pools, .../label/<id>) land here and are sent on to the image library: /images?f=c:<slug> (and ?upload=1 … |
| `RemoveDialog.svelte` | 61 | What "Remove" does for the selected pictures: take them out of the open folder or pool, or delete them (kept while an eval used them, D-33). |
| `UploadDialog.svelte` | 105 | Upload photos in a dialog over the library: drag and drop or choose many files; each goes up as its own request with a progress bar (3 at a time); new, duplicate and near-duplicate results … |
| `editor.svelte.ts` | 175 | The editing state of the labeling window for ONE image at a time: the image and its label versions, the boxes, undo/redo (one history per image for the whole session), the unsaved flag … |
| `labelmath.ts` | 148 | Geometry and bookkeeping for the labeling window. |
| `types.ts` | 30 | Shapes of the answers of /api/library/* used by the library screens and the labeling window. |

@tbl:web-views-student lists the files of `web/src/views/student/`.

Table: Files of `web/src/views/student/` {#tbl:web-views-student widths=30,8,62}

| File | Lines | Job |
|---|---|---|
| `ChallengePage.svelte` | 112 | One challenge for a student: rules in numbers, the teacher's spec, and my status with Join / Leave. |
| `Challenges.svelte` | 56 | Every challenge the student may see as a card (state, mode, dates, joined or not) with a link to its page. |
| `CommitDialog.svelte` | 88 | "Use this model": confirm the branch head (sha, message), send the commit request, then follow it live (requested, fetching files, checking, test start-up) until it is active or rejected … |
| `GroupPage.svelte` | 149 | The student side of group mode: my group (members, leader badge, leader handover, Gogs organization link), group invitations to accept or decline, and a form to propose a new group with … |
| `Kit.svelte` | 58 | The student kit in plain steps: download the sample set (images, labels, class list, scoring settings), run local_check.py on your own PC to get the same score the board would give, then … |
| `Model.svelte` | 141 | "My model": my Gogs repo and its branches (head sha + message) with Commit and Check-repo buttons, the model that is active now, how many commits are left today, and the commit history with … |
| `PreflightResult.svelte` | 125 | The result of "Check repo": the sandbox run on the public sample images. |

@tbl:web-views-teacher lists the files of `web/src/views/teacher/`.

Table: Files of `web/src/views/teacher/` {#tbl:web-views-teacher widths=30,8,62}

| File | Lines | Job |
|---|---|---|
| `Audit.svelte` | 114 | The audit log: who did what and when, with filters, older pages, CSV export, the tamper-check result, and one-click revert of a settings batch (with the list of values that changed again … |
| `Classes.svelte` | 48 | School classes students pick when they sign up: add one (year + name) and switch classes on or off. |
| `Entrants.svelte` | 125 | Everyone competing in this challenge: ban, unban or withdraw (with a reason), clear a latency exclusion, upload a model zip for a student, add a test entry; baseline models; the classroom … |
| `Gogs.svelte` | 75 | The Gogs connection: address, other addresses students may paste, bot account, bot token (write-only), and the test result after saving. |
| `Groups.svelte` | 222 | Groups of one challenge: approve or reject proposals, move/remove members, set the leader; make groups by hand, auto-balance with a preview, CSV import with a row error report, copy from … |
| `Health.svelte` | 107 | Is the machine fit to run evals: engine, sandbox, Gogs, disk, clock, job queue, audit chain, and a Calibrate button when the machine needs it. |
| `NewChallenge.svelte` | 285 | "New challenge" in three small steps. |
| `Site.svelte` | 65 | Whole-site settings: site name, sign-ups open, default theme and hidden themes, allowed name scripts, allowed host names, per-address limits, default verify repository. |
| `Users.svelte` | 160 | People: pending sign-ups first (approve with a role, reject with a reason, Gogs verified tick, possible-duplicate chip), then everyone with disable/enable, reset password (temporary … |

@tbl:web-views-teacher-newch lists the files of `web/src/views/teacher/newch/`.

Table: Files of `web/src/views/teacher/newch/` {#tbl:web-views-teacher-newch widths=30,8,62}

| File | Lines | Job |
|---|---|---|
| `ClassChips.svelte` | 82 | A chip input for the classes of a challenge. |

@tbl:web-views-validator lists the files of `web/src/views/validator/`.

Table: Files of `web/src/views/validator/` {#tbl:web-views-validator widths=30,8,62}

| File | Lines | Job |
|---|---|---|
| `Code.svelte` | 122 | Pick an entrant, see their commits, open miner.py with line numbers and hidden-character badges; .onnx files show size and hash only. |
| `Contribute.svelte` | 166 | Validators send photos that may become ground truth (V-01…V-14). |
| `Flags.svelte` | 97 | Integrity flags: raise one (who, what kind, the evidence) and read open / resolved / dismissed ones; the teacher decides (resolve or dismiss) with a written decision. |
| `Notes.svelte` | 67 | Mentor comments for one entrant: read what was written so far and add a note (optionally tied to one eval). |
| `Rerun.svelte` | 89 | Audit re-run: pick one stored result, run the same model again on the same images, and see whether the predictions agree. |
| `Ties.svelte` | 78 | Tie-break override (is this pair of models the same or different?) and "make the code public" after the challenge is finalized. |



# Conventions {#sec:conv}

This chapter lists the habits that every module follows. A developer who follows them writes code that fits. It is
short on purpose: each habit has a reason, and the reason is given.

## API handlers {#sec:conv-api}

Every route handler is a plain function wrapped by `@api(auth=...)` from `hub/webutil.py`. The wrapper loads the user
and session from the cookie, refuses a missing or wrong role, checks the CSRF header on every write, refuses writes when
the disk is nearly full, and turns `ApiError` into JSON. A handler returns `ok(data, status=200)`.

```
@api(auth="teacher")
def pools_auto_split(request: Request):
    ch = load(request)                                   # 404 if the viewer may not see it
    data = fields(body(request), ("image_ids", "sample", "final_fraction"), ("image_ids",))
    res = pools_auto.auto_split(ch["id"], data["image_ids"], request.state.user)
    return ok(res)
```

Rules for handlers:

- Declare the role in `auth=` (`None`, `limited`, `user`, `student`, `validator`, `teacher`, `staff`). The default is `user`.
- Read the body only through `body()` (JSON object, at most 1 MB), `raw_body()` (uploads) or `fields()`, which refuses unknown keys (S-08).
- A read the viewer may not do raises `not_found()` (404), never 403 (S-05). A write the role may never do raises `ApiError("forbidden", 403)`.
- Business rules live in the domain modules, not in the handler. The handler checks the role, parses the input, calls one function and returns.
- Sensitive teacher actions call `require_password(user, given)` (S-13).

## Errors {#sec:conv-errors}

`ApiError(code, status=400, **extra)` carries a machine code. The code is also the text key `errors.<code>`. The extra
fields become `{placeholders}` in the text. Lower layers raise their own typed errors with a `.code`
(`GogsError`, `ImageError`, `AvatarError`, `ScoringConfigError`) and the caller turns them into an `ApiError`. A code
that has no text shows a readable form of the key, so add the text when you add the code (chapter 8 lists the codes).

## Text keys {#sec:conv-texts}

Everything a user reads is a key in `static/texts/en.json`, or in `en.teacher.json` for the teacher, data and validator
screens. A key exists in exactly one of the two files (O-58). Group names are the first word of the key (`board.`,
`control.`, `errors.`, ...). Never build a sentence from pieces in code; use placeholders.

## Time {#sec:conv-time}

Use `hub.clock` (`now()`, `ts()`, `monotonic()`, `iso()`, `parse()`, `to_ts()`). Stored times are UTC ISO strings with a
`Z` suffix and microseconds; they sort as text. Pure functions (`schedule`, `scoring`) take times as arguments. The one
exception is `sandbox/driver.py`, which uses `time.perf_counter()` for real durations.

## Database {#sec:conv-db}

Use `db.one`, `db.all`, `db.scalar`, `db.run`, `db.insert` with `?` placeholders; never put values into the SQL text.
Wrap every change that must be atomic in `with db.tx():`. Keep a transaction short and never hold one across a sandbox
run, a Gogs call or a file fetch (O-37). Store JSON with `db.dumps` and read it with `db.loads`. Add a column or table
only through a new numbered file in `hub/migrations/`; never edit an old one. Every change of state calls
`audit.log(...)` in the same transaction.

## Jobs {#sec:conv-jobs}

A function that is slow or must survive a restart is a job: `@jobs.handler("kind", lane="check")`, started by
`jobs.enqueue(kind, idem_key, payload)`. The idempotency key must name the thing being done (for example
`commit_fetch:<commit id>`) so that a repeated request cannot make a second job. A handler raises `JobError` for a
failure that a retry cannot fix.

@tbl:lanes lists the lanes, the job kinds and their priorities.

Table: Job kinds, lanes and priorities {#tbl:lanes widths=14,20,18,48}

| Kind | Handler | Lane and priority | Idempotency key |
|---|---|---|---|
| `eval_run` | `evals.run_result` | `eval`; final 10, live 30, quick 60; 2 attempts | `eval_run:<result id>`; the final retry adds `:retry<n>`, a teacher re-run `:rerun<n>` |
| `commit_fetch` | `commits.commit_job` | `check`; 40; 2 attempts | `commit_fetch:<commit id>` |
| `preflight` | `commits.preflight_job` | `quick`; 70; 1 attempt | `preflight:<entrant id>:<epoch second>` |
| `audit_rerun` | `integrity._audit_job` | `quick`; 65; 1 attempt | `audit_rerun:<result id>:<epoch second>` |
| `rescore_challenge` | `evals.rescore_challenge` | `default`; 40; 2 attempts | `rescore:<challenge id>:<config version>`; a manual re-score uses `rescore:<id>:manual:<epoch second>` |
| `prelabel` | `integrity._prelabel_job` | `default`; 60; 1 attempt | `prelabel:<challenge id>:<hash of the image ids>:<press count>` |

## Rule IDs, tests and file headers {#sec:conv-rules}

- Every behaviour rule has an ID in `docs/edge-cases.md`. The test that covers it carries the ID in its name (`test_C08_day_boundary`); `tools/rule_coverage.py` lists rules without a test. Change the rule row first, then the code, then the test.
- A comment that mentions a rule puts the ID in brackets: `# C-08`. Search with `grep -rn "W-03" hub tests`.
- Every module starts with a comment block that says what it does and why, and which rules it follows. Every Svelte file starts with a comment that says what it shows and which API it uses.
- Names are plain: small modules, clear verbs, docstrings that explain why, standard library first.

## Safety rules for code {#sec:conv-safety}

1. Never `import`, `exec`, unpickle or open a student's `.onnx` with ONNX tools on the hub. Only the sandbox runs student files.
2. Never mount labels, the database or the Gogs token into the sandbox.
3. Never call `time.time()` in logic.
4. Never put a secret in a URL, a log or git. Error texts from Gogs go through `gogs.redact`.
5. Every change of state writes an audit row.
6. Never copy code from the TurboVision repository; reimplement published formulas.
7. Student-controlled text (run logs, commit messages, file names) is shown only escaped, and logs of hidden runs are never shown to students.


# Module designs {#sec:modules}

This chapter describes every Python module of the product: what it is responsible for, which tables it reads and writes,
which error codes it raises, and its public constants, classes and functions. Developers read the section of the module they
are about to change. The sections follow the groups of @sec:code-hub. The lists of tables and error codes were collected
from the source by a script, so they are complete; the sentences about responsibility, limits and threads were written
from the code. A function whose name starts with an underscore is private and is listed only where it matters for the
design (the algorithms are in chapter 5).

All modules run in one process. Request handlers run in the thread pool of Starlette; the long-lived threads are the
scheduler, the job workers, the repo watch and the housekeeping thread (@sec:conv-jobs). Every thread uses its own database
connection (`db.conn()`).

## Start-up and web layer {#sec:g-1}

These modules start the process, build the web application and wrap every request.

### `hub/__init__.py` {#sec:m-init}

Holds the package docstring and the `VERSION` string. The module has 2 lines.

- **Data:** no table is read or written.

@tbl:m-init lists the public constants, classes and functions.

Table: Public names of `hub/__init__.py` {#tbl:m-init widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `VERSION` | constant | `'0.1.0-dev'` | Version string of the program (`0.1.0-dev` at the time of writing); read by `app`, `cli`, `ops` and the build scripts. |

### `hub/__main__.py` {#sec:m-main}

Entry point of `python -m hub`: calls `cli.main`. The module has 4 lines.

- **Data:** no table is read or written.

### `hub/cli.py` {#sec:m-cli}

The command line `python -m hub <command>`: `serve`, `setup-code`, `reset-teacher USERNAME`, `make-teacher`, `check-audit`, `demo [--rebuild] [--port N]`, and every command registered by `ops` (@tbl:cli). It checks the database with `PRAGMA quick_check` before opening it (a bad file is moved aside, exit 3), refuses a second copy by a file lock on `data/hub.lock` (exit 4), and loads HTTPS certificates from `config.toml` or `data/certs/`. The module has 206 lines.

- **Changes the tables (and reads them):** `users`.
- **Exit codes:** 0 success, 1 problem, 2 audit chain changed, 3 bad configuration or database, 4 another hub holds the lock.

@tbl:m-cli lists the public constants, classes and functions.

Table: Public names of `hub/cli.py` {#tbl:m-cli widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `cmd_serve` | function | `cmd_serve(args) -> int` | Runs the web server; takes `data/hub.lock` (exit 4 if taken), checks the database, loads HTTPS files. |
| `cmd_setup_code` | function | `cmd_setup_code(args) -> int` | Prints the first-teacher setup code. |
| `cmd_reset_teacher` | function | `cmd_reset_teacher(args) -> int` | Gives a teacher a temporary password. |
| `cmd_make_teacher` | function | `cmd_make_teacher(args) -> int` | Creates another teacher interactively. |
| `cmd_demo` | function | `cmd_demo(args) -> int` | Build (once) and serve the demo hub: realistic data, simulated sandbox and Gogs. |
| `cmd_check_audit` | function | `cmd_check_audit(args) -> int` | Verifies the audit hash chain; exit 2 if it was changed. |
| `main` | function | `main(argv=None) -> int` | Builds the argument parser (including the commands of `ops`) and runs the chosen command. |

### `hub/app.py` {#sec:m-app}

Builds the Starlette application: the lifespan (database, blob store, engine check, orphan-container clean-up, services), the `Headers` wrapper (Host allow-list, security headers, gzip), static files with cache rules, the page route that serves `index.html`, and the logging of every start and of changes to `config.toml` made outside the site (A-09, A-10). The module has 258 lines.

- **Changes the tables (and reads them):** `meta`.
- **Threads:** starts `background` in the lifespan; a request runs in the thread pool.

@tbl:m-app lists the public constants, classes and functions.

Table: Public names of `hub/app.py` {#tbl:m-app widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `CSP_TEMPLATE` | constant | `"default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; script-src 'self'{hashes};…` | Content-Security-Policy text with a slot for script hashes. |
| `csp` | function | `csp() -> str` | Strict CSP. The page's small inline boot script (applies the saved theme before the first paint) is allowed by its sha256 hash only — no 'unsafe-inline' for scripts. |
| `CSP` | constant | `CSP_TEMPLATE.format(hashes='')` | The policy without hashes. |
| `NO_GZIP` | constant | `('/api/blob/', '/api/attachments/', '/api/admin/backup')` | JPEG/WebP and encrypted zips gain nothing |
| `Headers` | class | `class` | ASGI wrapper: Host check, security headers, gzip (except for images and backups). |
| `AppStatic` | class | `class(StaticFiles)` | Hashed build assets are immutable; everything else revalidates (O-45). |
| `spa` | function | `spa(request)` | Serves `index.html` for every page address. |
| `health` | function | `health(request)` | Plain liveness answer: version and uptime. |
| `site_timezone` | function | `site_timezone(cfg: Config) -> str` | The site time zone: `config.toml` value, else the OS zone, else UTC. |
| `SECRET_WORDS` | constant | `('token', 'secret', 'password', 'passphrase')` | Key-name parts that make `config.toml` values secret in change logs. |
| `create_app` | function | `create_app(cfg: Config, *, start_background: bool=True) -> Starlette` | Builds the Starlette app and its lifespan: opens the database, starts the services, logs the start (A-10). |

### `hub/app_state.py` {#sec:m-app-state}

Process-wide handles (config, blob store, sandbox engine) for code that runs outside a request: job workers, the scheduler and the command line. The module has 43 lines.

- **Data:** no table is read or written.

@tbl:m-app-state lists the public constants, classes and functions.

Table: Public names of `hub/app_state.py` {#tbl:m-app-state widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `init` | function | `init(cfg: Config, blob_store: BlobStore \| None=None, engine=None) -> None` | Sets the process-wide config, blob store and engine. |
| `cfg` | function | `cfg() -> Config` | The config (error if not initialised). |
| `blobs` | function | `blobs() -> BlobStore` | The blob store. |
| `engine` | function | `engine()` | The sandbox engine (created on first use from the config). |
| `set_engine` | function | `set_engine(engine) -> None` | Replaces the engine (tests, demo). |

### `hub/background.py` {#sec:m-background}

Starts and stops the long-lived threads: housekeeping (hourly: expired sessions, stale sign-ups, temporary files, quarantined uploads, unsent chat photos, resume of interrupted imports), job workers per lane, the scheduler and the repo watch. It also checks whether the PC changed (`machine.check_on_start`) and imports the modules that register job handlers. The module has 90 lines.

- **Data:** no table is read or written.
- **Workers:** eval lane = number of core slots; `check` 2; `quick` 1; `default` 2.

@tbl:m-background lists the public constants, classes and functions.

Table: Public names of `hub/background.py` {#tbl:m-background widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `start` | function | `start(app) -> None` | Starts the housekeeping thread, the job workers, the scheduler and the repo watch. |
| `stop` | function | `stop(app) -> None` | Joins the threads at shutdown. |

### `hub/webutil.py` {#sec:m-webutil}

Shared helpers of every API handler: the `@api(auth=...)` decorator, `ApiError`, the CSRF header check, the "pending users may call only these routes" rule, the disk guard (507), JSON and raw body readers with limits, field allow-lists, and the translation of SQLite "locked" and "full" into 503 and 507. The module has 227 lines.

- **Data:** no table is read or written.
- **Error codes raised:** `bad_request`, `csrf`, `db_busy`, `disk_full`, `disk_low`, `forbidden`, `missing_fields`, `must_change_password`, `not_found`, `password_wrong`, `signed_out`, `too_large`, `unknown_fields`, `waiting_for_approval`.

@tbl:m-webutil lists the public constants, classes and functions.

Table: Public names of `hub/webutil.py` {#tbl:m-webutil widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `SAFE_METHODS` | constant | `('GET', 'HEAD', 'OPTIONS')` | GET, HEAD, OPTIONS: no CSRF header needed. |
| `LIMITED_ALLOWED` | constant | `('/api/me', '/api/logout', '/api/signup', '/api/me/gogs', '/api/state', '/api/texts')` | Routes a pending user may call. |
| `MUST_CHANGE_ALLOWED` | constant | `('/api/me', '/api/me/password', '/api/logout', '/api/state')` | Routes allowed while a password change is forced. |
| `ROLE_SETS` | constant | `{'user': {'student', 'validator', 'teacher'}, 'student': {'student'}, 'validator': {'validator'}, 'teacher':…` | Roles that each `auth=` value admits. |
| `ApiError` | class | `class(Exception)` | Exception with `code`, `status` and extra fields; becomes the JSON error. |
| `not_found` | function | `not_found() -> ApiError` | The 404 error used for forbidden reads. |
| `client_ip` | function | `client_ip(request: Request) -> str` | Client address. |
| `ok` | function | `ok(data: Any=None, status: int=200, headers: dict \| None=None) -> JSONResponse` | JSON success response. |
| `NO_DISK_GUARD` | constant | `('/api/login', '/api/logout')` | sign-in must still work when the disk is almost full |
| `require_upload_space` | function | `require_upload_space() -> None` | O-35: below 5 GB free no new uploads (images, zips, models). |
| `db_error_to_api` | function | `db_error_to_api(e: sqlite3.OperationalError) -> ApiError \| None` | O-37 / O-35: SQLite 'locked' (busy timeout over) → 503 + Retry-After; SQLITE_FULL → 507. |
| `api` | function | `api(auth: str \| None='user')` | Decorator: loads the user, checks role and CSRF, guards the disk, maps errors. |
| `body` | function | `body(request: Request, limit: int=1000000) -> dict` | Parsed JSON object body from a sync handler. |
| `parse_body` | function | `parse_body(raw: bytes, limit: int=1000000) -> dict` | Parses a JSON object body with a size limit. |
| `raw_body` | function | `raw_body(request: Request, limit: int) -> bytes` | Reads a raw body with a limit. |
| `fields` | function | `fields(data: dict, allowed: Iterable[str], required: Iterable[str]=()) -> dict` | Allow-list of body keys (S-08): unknown keys → 400; missing required → 400. |
| `int_arg` | function | `int_arg(request: Request, name: str, default: int \| None=None, lo: int \| None=None, hi: int \| None=None) -> i…` | Integer query parameter with limits. |
| `path_int` | function | `path_int(request: Request, name: str) -> int` | Integer path parameter. |
| `require_password` | function | `require_password(user: dict, given: str \| None) -> None` | Sensitive teacher actions need the password again (S-13, P-03, P-26). |

### `hub/api/admin.py` {#sec:m-api-admin}

Teacher administration: site settings, audit log (list, CSV, revert), health data, grade export, group adjustments, latency-exclusion clearing, calibration, the Home "Needs you" queue, Gogs re-link after a reinstall, and the backup passphrase. The module has 391 lines.

- **Only reads the tables:** `audit`, `challenges`, `contributions`, `flags`, `group_members`, `groups`, `jobs`, `users`.
- **Changes the tables (and reads them):** `adjustments`, `streaks`.
- **Error codes raised:** `adjustment_invalid`, `audit_irreversible`, `backup_passphrase_invalid`, `forbidden`, `not_group_mode`, `only_in_final_review`, `revert_conflict`, `setting_type`, `unknown_fields`.

@tbl:m-api-admin lists every route of the module with the role that may call it.

Table: Routes of `hub/api/admin.py` {#tbl:m-api-admin widths=7,27,17,8,41}

| Method | Path | Handler | Who | What it does |
|---|---|---|---|---|
| GET, PUT | `/api/admin/backup-passphrase` | `backup_passphrase` | teacher | O-41: GET → {set: bool}; PUT {password, passphrase} sets it ("" clears it). |
| POST | `/api/admin/gogs/relink-all` | `gogs_relink_all` | teacher | G-31: POST /api/admin/gogs/relink-all {password} — new Gogs ids for every linked name (after a reinstall). |
| GET | `/api/home` | `home` | staff | Teacher Home "Needs you" queue (§6d): counts + small lists with one-click targets. |
| POST | `/api/admin/calibrate` | `calibrate` | teacher | O-42/T-11/O-56: run the sandbox selftest on this machine (limits probe, echo baseline, tiny miner run). |
| GET, PATCH | `/api/admin/settings` | `site_settings` | teacher | GET returns, PATCH changes site settings; each change is audited and revertable. |
| GET | `/api/admin/audit` | `audit_list` | teacher | Pages the audit log with filters; the same handler serves the CSV export. |
| GET | `/api/admin/audit.csv` | `audit_list` | teacher | Pages the audit log with filters; the same handler serves the CSV export. |
| POST | `/api/admin/audit/revert` | `audit_revert` | teacher | A-03: restore a settings batch's before-values if no later change touched the same keys. |
| GET | `/api/admin/health` | `health` | teacher | Teacher Health page data: version, engine, sandbox, Gogs, disk, queue, clock jump, backup, audit-chain check. |
| GET, POST | `/api/challenges/{slug}/adjustments` | `adjustments` | user | GR-25: per-member adjustment in final review (group mode). |
| GET | `/api/challenges/{slug}/export.csv` | `export_grades` | teacher | GR-27: one row per student (group mode: per member with periods + adjustment). |
| POST | `/api/entrants/{eid:int}/clear-latency` | `clear_latency` | teacher | T-12: teacher clears a settled latency exclusion; streak → 0, audited and announced. |

### `hub/api/auth.py` {#sec:m-api-auth}

Bootstrap state, first-teacher setup, sign-up, sign-in and sign-out, the own account, password change, avatar. The module has 189 lines.

- **Only reads the tables:** `school_classes`, `throttle`.
- **Changes the tables (and reads them):** `users`.
- **Error codes raised:** `account_disabled`, `login_wrong`, `setup_code_wrong`, `setup_done`, `too_many_signups`, `too_many_tries`, `waiting_for_approval`.

@tbl:m-api-auth lists every route of the module with the role that may call it.

Table: Routes of `hub/api/auth.py` {#tbl:m-api-auth widths=7,27,17,8,41}

| Method | Path | Handler | Who | What it does |
|---|---|---|---|---|
| GET | `/api/state` | `state` | anyone | Bootstrap info for the page: setup needed? |
| POST | `/api/setup` | `setup` | anyone | Create the first teacher with the one-time code (P-01, P-02). |
| POST | `/api/signup` | `signup` | anyone | Creates a pending account and a limited session (rate-limited per address). |
| POST | `/api/signup/edit` | `edit_signup` | limited | A pending or rejected user corrects the sign-up data; a rejected one goes back to pending (P-19). |
| POST | `/api/login` | `login` | anyone | Password check with throttling; creates the session cookie. |
| POST | `/api/logout` | `logout` | limited | Ends the session. |
| GET, PATCH | `/api/me` | `me` | limited | GET: the signed-in user with preferences; PATCH: nickname (once per 7 days) and preferences (P-29). |
| POST | `/api/me/password` | `me_password` | limited | Changes the own password (old password required); ends the other sessions. |
| POST | `/api/me/logout-others` | `me_logout_others` | user | Ends every session except the current one. |
| POST, DELETE | `/api/me/avatar` | `me_avatar` | limited | POST uploads and DELETE removes the own avatar. |

### `hub/api/challenges.py` {#sec:m-api-challenges}

Challenge list, create, edit, duplicate, the lifecycle actions, the open check, the announcement composer and the automatic pool split. The module has 205 lines.

- **Only reads the tables:** `audit`, `challenges`, `eval_results`, `evals`.
- **Changes the tables (and reads them):** `channels`, `messages`.
- **Error codes raised:** `confirm_slug`, `final_pending`, `final_server_fault`, `forbidden`, `message_length`, `missing_fields`.

@tbl:m-api-challenges lists every route of the module with the role that may call it.

Table: Routes of `hub/api/challenges.py` {#tbl:m-api-challenges widths=7,27,17,8,41}

| Method | Path | Handler | Who | What it does |
|---|---|---|---|---|
| GET | `/api/challenges` | `list_` | user | Challenges the viewer may see (drafts only for the teacher). |
| POST | `/api/challenges` | `create` | teacher | New draft challenge (short name and title). |
| GET, PATCH | `/api/challenges/{slug}` | `one` | user | GET one challenge (public or teacher view); PATCH saves changes with the row version (L-33). |
| POST | `/api/challenges/{slug}/duplicate` | `duplicate` | teacher | POST /api/challenges/<slug>/duplicate {slug, title} — a new draft with this challenge's setup (GR-01). |
| GET | `/api/challenges/{slug}/open-check` | `open_check` | teacher | L-01: what blocks opening / what is advice, plus the numbers behind each pool item (have / need / classes), so the control panel can say exactly what to add. |
| GET | `/api/challenges/{slug}/announcement-draft` | `announcement_draft` | teacher | Collect unannounced, non-sensitive settings changes for the composer (H-19…H-21). |
| POST | `/api/challenges/{slug}/announce` | `announce` | teacher | Post the composed announcement in #announcements and mark the audit rows announced. |
| POST | `/api/challenges/{slug}/pools/auto-split` | `pools_auto_split` | teacher | POST /api/challenges/<slug>/pools/auto-split {image_ids, sample?, final_fraction?} — L-36…L-41. |
| POST | `/api/challenges/{slug}/open` | `action_open` | teacher | Opens (or schedules) the challenge after the open check (L-01, L-02). |
| POST | `/api/challenges/{slug}/pause` | `action_pause` | teacher | Pauses an open challenge (L-09). |
| POST | `/api/challenges/{slug}/resume` | `action_resume` | teacher | Resumes a paused challenge (L-08). |
| POST | `/api/challenges/{slug}/stop` | `action_stop` | teacher | Stop now: body needs `reason` and `confirm` (the short name, A-04) (L-10). |
| POST | `/api/challenges/{slug}/draft` | `action_draft` | teacher | Back to draft; only with no commits (L-34). |
| POST | `/api/challenges/{slug}/reopen` | `action_reopen` | teacher | Re-open after the end or after finalize with a new end, reason and `confirm` (L-13, L-14). |
| POST | `/api/challenges/{slug}/finalize` | `action_finalize` | teacher | Finalize: needs `confirm`; blocked while results are pending (F-14) or server-failed (F-08); no-op if already final (F-13); reveals the final pool when the setting is on (F-19). |
| POST | `/api/challenges/{slug}/archive` | `action_archive` | teacher | Archives a finalized challenge. |

### `hub/api/channel.py` {#sec:m-api-channel}

Chat channels, messages, photos, reactions, pins, read state, search and moderation. Every handler answers 404 for a channel or message the user cannot read (S-05). The module has 179 lines.

- **Only reads the tables:** `messages`.
- **Error codes raised:** `bad_request`, `not_found`, `photo_too_large`.

@tbl:m-api-channel lists every route of the module with the role that may call it.

Table: Routes of `hub/api/channel.py` {#tbl:m-api-channel widths=7,27,17,8,41}

| Method | Path | Handler | Who | What it does |
|---|---|---|---|---|
| GET | `/api/chat/search` | `search` | user | Message search (H-34): q, channel, from (user id), has=photo, before (message id). |
| GET | `/api/channels` | `list_channels` | user | Channels the user may read, with unread and mention counts. |
| GET, POST | `/api/channels/{id}/messages` | `messages` | user | GET a page of messages (before, after or around an id); POST a message. |
| GET | `/api/channels/{id}/pins` | `pins` | user | Pinned messages of a channel. |
| POST | `/api/channels/{id}/attachments` | `attachments` | user | Upload one photo as the raw request body (like the avatar upload); returns its id for the next message (H-28). |
| GET | `/api/channels/{id}/members` | `members` | user | People who can read the channel. |
| GET | `/api/attachments/{id}/{kind}` | `attachment_file` | user | The photo itself, only for readers of its channel; anybody else gets 404 (H-31). |
| POST | `/api/channels/{id}/read` | `read` | user | Marks a channel read up to a message id. |
| POST | `/api/channels/{id}/mute` | `mute` | teacher | Mutes a user (teacher). |
| GET | `/api/channels/{id}/mutes` | `mutes` | teacher | Lists mutes (teacher). |
| POST | `/api/channels/{id}/lock` | `lock` | teacher | Locks or unlocks a channel (teacher). |
| POST | `/api/channels/{id}/slowmode` | `slowmode` | teacher | Sets the seconds between posts (teacher). |
| PATCH, DELETE | `/api/messages/{id}` | `message` | user | PATCH edits (author, 15 min) and DELETE removes a message (author or teacher). |
| POST | `/api/messages/{id}/reactions` | `reactions` | user | Toggles an emoji reaction. |
| POST | `/api/messages/{id}/pin` | `pin` | teacher | Pins or unpins a message (teacher). |
| GET | `/api/messages/{id}/history` | `history` | teacher | Edit and delete history of a message (teacher). |

### `hub/api/commits.py` {#sec:m-api-commits}

Repository status, commit history, commit request, re-activation, invalidation, teacher upload, "Check repo" and job status. The module has 125 lines.

- **Only reads the tables:** `commits`, `jobs`.

@tbl:m-api-commits lists every route of the module with the role that may call it.

Table: Routes of `hub/api/commits.py` {#tbl:m-api-commits widths=7,27,17,8,41}

| Method | Path | Handler | Who | What it does |
|---|---|---|---|---|
| GET | `/api/challenges/{slug}/repo` | `repo` | user | Branch heads and visibility check for the commit dialog. |
| GET | `/api/challenges/{slug}/commits` | `history` | user | The entrant's commits with state and reason. |
| POST | `/api/challenges/{slug}/commits` | `create` | user | Requests a commit (idempotent, rate-limited). |
| POST | `/api/challenges/{slug}/commits/{cid:int}/reactivate` | `reactivate` | user | Re-activates an earlier snapshot without Gogs (C-07). |
| POST | `/api/challenges/{slug}/entrants/{eid:int}/upload` | `upload` | teacher | Teacher uploads a zip as an entrant's model (C-39). |
| POST | `/api/challenges/{slug}/preflight` | `preflight` | user | Starts "Check repo" (fetch, rules, sample images; never counted). |
| GET | `/api/commits/{cid:int}` | `one` | user | One commit with its state, for the follow-the-progress dialog. |
| POST | `/api/commits/{cid:int}/invalidate` | `invalidate` | teacher | Teacher invalidates a commit with policy zero or exclude (C-40). |
| GET | `/api/jobs/{jid:int}` | `job_status` | user | The owner of a preflight (or a teacher) reads its state/result. |

### `hub/api/entrants.py` {#sec:m-api-entrants}

Joining and leaving challenges, "my entrant", teacher management of entrants and test entries. The module has 106 lines.

- **Only reads the tables:** `entrants`, `groups`.

@tbl:m-api-entrants lists every route of the module with the role that may call it.

Table: Routes of `hub/api/entrants.py` {#tbl:m-api-entrants widths=7,27,17,8,41}

| Method | Path | Handler | Who | What it does |
|---|---|---|---|---|
| POST | `/api/challenges/{slug}/join` | `join` | user | Student joins a challenge (checks state, filter, mode). |
| POST | `/api/challenges/{slug}/leave` | `leave` | user | Student leaves before the first commit (E-06). |
| GET | `/api/challenges/{slug}/me` | `mine` | user | My entrant (own or group's) with role in it — drives the student's challenge page. |
| GET | `/api/challenges/{slug}/entrants` | `list_` | staff | Entrants of a challenge for staff. |
| POST | `/api/challenges/{slug}/entrants` | `add` | teacher | Teacher adds a student to a challenge. |
| POST | `/api/challenges/{slug}/test-entry` | `test_entry` | teacher | Teacher adds a test entry (never ranked, hidden). |
| POST | `/api/entrants/{eid:int}/status` | `set_status` | teacher | Teacher bans, unbans or withdraws an entrant with a reason. |

### `hub/api/evals.py` {#sec:m-api-evals}

Board, "my evals", eval detail with the gallery, eval images, teacher eval controls (run now, skip, delete, re-score, re-judge, final re-run and exclude) and the TV link. It holds the reveal rules: what a member, a classmate, a validator and the teacher may see of a live or final eval. The module has 417 lines.

- **Only reads the tables:** `commits`, `entrants`, `eval_scores`, `group_members`, `images`, `jobs`.
- **Changes the tables (and reads them):** `challenges`, `eval_results`, `evals`.
- **Error codes raised:** `challenge_closed`, `confirm_slug`, `eval_running`, `final_pending`, `nothing_to_rerun`, `only_in_final_review`, `reason_required`.

@tbl:m-api-evals lists every route of the module with the role that may call it.

Table: Routes of `hub/api/evals.py` {#tbl:m-api-evals widths=7,27,17,8,41}

| Method | Path | Handler | Who | What it does |
|---|---|---|---|---|
| GET | `/api/challenges/{slug}/board` | `board_` | user | The board for the viewer: snapshot plus per-viewer filter. |
| GET | `/api/challenges/{slug}/evals/mine` | `mine` | user | My evals table (§6 student): one row per eval of my entrant. |
| GET | `/api/challenges/{slug}/evals/{kind}/{number:int}` | `detail` | user | Eval detail for one entrant: per-class AP, latency, logs, gallery. |
| GET | `/api/evals/{eval_id:int}/images/{idx:int}` | `eval_image` | user | S-06/D-47: image by (eval, position) with the same access rule as the detail page. |
| POST | `/api/challenges/{slug}/run-now` | `run_now` | teacher | Teacher starts a counted eval now. |
| POST | `/api/challenges/{slug}/evals/{kind}/{number:int}/delete` | `delete_eval` | teacher | W-14/A-04: soft delete (reason + typed slug). |
| POST | `/api/challenges/{slug}/rescore` | `rescore` | teacher | A-05/L-17/F-12: full re-score of every finished eval from stored predictions, using the latest reviewed label version of each image (old score rows are kept). |
| POST | `/api/challenges/{slug}/rejudge-latency` | `rejudge_latency` | teacher | L-19 "Re-judge latency": after changing latency_ms / latency_q, judge the past live evals again from their stored timings (no sandbox run) and rebuild the streaks. |
| POST | `/api/challenges/{slug}/final/rerun` | `final_rerun` | teacher | F-08: re-run the final results that ended GREY with a server problem, on the SAME frozen final eval (same images, labels and roster). |
| POST | `/api/challenges/{slug}/final/exclude` | `final_exclude` | teacher | F-08: leave one entrant out of the final (e.g. |
| POST | `/api/challenges/{slug}/skip-next` | `skip_next` | teacher | Teacher toggles "skip the next slot". |
| GET, POST, DELETE | `/api/challenges/{slug}/tv-link` | `tv_link` | teacher | GET, POST and DELETE: the read-only TV link (token stored as a hash). |
| GET | `/api/tv/{slug}` | `tv_board` | anyone | Read-only board for the classroom screen: nickname mode, no repos, no final data (§6d). |

### `hub/api/gogs_link.py` {#sec:m-api-gogs-link}

Linking a Gogs account or organization, the `.verify` check, and the teacher's Gogs settings (address, bot token, aliases). The module has 106 lines.

- **Only reads the tables:** `group_members`.
- **Error codes raised:** `bad_request`, `cooldown`, `gogs_url_bad_scheme`, `leader_only`, `too_many_tries`.

@tbl:m-api-gogs-link lists every route of the module with the role that may call it.

Table: Routes of `hub/api/gogs_link.py` {#tbl:m-api-gogs-link widths=7,27,17,8,41}

| Method | Path | Handler | Who | What it does |
|---|---|---|---|---|
| POST | `/api/me/gogs/link` | `me_link` | limited | Pending users may link too (P-18): the approval screen then shows 'Gogs verified ✓'. |
| POST | `/api/me/gogs/verify` | `me_verify` | limited | Checks the `.verify` file for the signed-in user (rate-limited). |
| POST | `/api/groups/{gid:int}/org/link` | `group_link` | user | The group leader links the group's Gogs organization. |
| POST | `/api/groups/{gid:int}/org/verify` | `group_verify` | user | Checks the `.verify` file for a group. |
| GET, PUT | `/api/admin/gogs` | `gogs_settings` | teacher | Teacher sets the Gogs address and bot token (stored in data/config.toml, 0600; never returned). |

### `hub/api/groups.py` {#sec:m-api-groups}

Group-mode endpoints: list, create, auto-balance, CSV import, copy, proposals, invitations, decisions, leader, members, avatar. Group data is visible to members, the teacher and validators (GR-30). The module has 183 lines.

- **Only reads the tables:** `group_members`, `users`.
- **Changes the tables (and reads them):** `groups`.
- **Error codes raised:** `leader_only`.

@tbl:m-api-groups lists every route of the module with the role that may call it.

Table: Routes of `hub/api/groups.py` {#tbl:m-api-groups widths=7,27,17,8,41}

| Method | Path | Handler | Who | What it does |
|---|---|---|---|---|
| GET | `/api/challenges/{slug}/groups` | `list_` | user | Groups of a challenge visible to the viewer. |
| POST | `/api/challenges/{slug}/groups` | `create` | teacher | Teacher creates an approved group. |
| POST | `/api/challenges/{slug}/groups/auto` | `auto` | teacher | Teacher auto-balances groups (preview or apply). |
| POST | `/api/challenges/{slug}/groups/import` | `import_csv` | teacher | Teacher imports groups from CSV (all or nothing). |
| POST | `/api/challenges/{slug}/groups/copy` | `copy` | teacher | Teacher copies the groups of another challenge. |
| POST | `/api/challenges/{slug}/groups/propose` | `propose` | student | Student proposes a group and invites classmates. |
| GET | `/api/challenges/{slug}/ungrouped` | `ungrouped` | teacher | Students without a group (teacher). |
| GET | `/api/challenges/{slug}/classmates` | `classmates` | user | Students a student may invite to a group proposal (GR-07): active, verified, not yet in a group here. |
| POST | `/api/groups/{gid:int}/invite-response` | `invite_response` | student | Invited student accepts or declines. |
| POST | `/api/groups/{gid:int}/decide` | `decide` | teacher | Teacher approves or rejects a proposal. |
| POST | `/api/groups/{gid:int}/leader` | `leader` | user | Leader hands over, or teacher picks a leader. |
| POST | `/api/groups/{gid:int}/remove-member` | `remove_member` | teacher | Teacher removes a member. |
| POST | `/api/groups/{gid:int}/move` | `move` | teacher | Teacher moves a student to another group. |
| POST | `/api/groups/{gid:int}/avatar` | `avatar` | user | Group avatar upload. |

### `hub/api/gt.py` {#sec:m-api-gt}

Ground-truth API: image upload (raw body, 40 MB), image list and status, labels, YOLO import and export, pools, validator contributions, blob download. The module has 400 lines.

- **Only reads the tables:** `challenges`, `contributions`, `images`.
- **Error codes raised:** `bad_request`, `bad_split`, `consent_required`, `empty_upload`, `too_large`, `use_import`.
- **Limits:** zip upload 2 GB, one image 40 MB.

@tbl:m-api-gt lists every route of the module with the role that may call it.

Table: Routes of `hub/api/gt.py` {#tbl:m-api-gt widths=7,27,17,8,41}

| Method | Path | Handler | Who | What it does |
|---|---|---|---|---|
| POST | `/api/gt/images` | `upload_image` | teacher | POST /api/gt/images?name=<file name>&tags=a,b — raw image bytes. |
| GET | `/api/gt/images` | `list_images` | teacher | Filtered list of images (teacher). |
| GET | `/api/gt/images/{iid:int}` | `get_image` | teacher | One image row with labels and cluster mates. |
| PATCH | `/api/gt/images/{iid:int}` | `patch_image` | teacher | Changes tags and note. |
| DELETE | `/api/gt/images/{iid:int}` | `delete_image` | teacher | Retires or purges an image (D-33). |
| POST | `/api/gt/images/{iid:int}/status` | `image_status` | teacher | Moves an image along its lifecycle. |
| GET | `/api/gt/images/{iid:int}/labels` | `get_labels` | teacher | Label versions of an image. |
| POST | `/api/gt/images/{iid:int}/labels` | `save_labels` | teacher | Saves a new label version (409 on a stale base). |
| POST | `/api/gt/images/{iid:int}/review` | `review_labels` | teacher | Marks a version reviewed. |
| POST | `/api/gt/images/{iid:int}/revert` | `revert_labels` | teacher | Creates a new version from an older one. |
| POST | `/api/gt/images/{iid:int}/transform` | `transform_labels` | teacher | Flips or rotates the head boxes into a new version. |
| POST | `/api/gt/imports` | `import_analyze` | teacher | POST /api/gt/imports?name=&challenge_id= — raw zip body. |
| GET | `/api/gt/imports/{iid:int}` | `import_get` | teacher | State of an import. |
| DELETE | `/api/gt/imports/{iid:int}` | `import_cancel` | teacher | Cancels an import that has not started to commit. |
| POST | `/api/gt/imports/{iid:int}/commit` | `import_commit` | teacher | POST /api/gt/imports/<id>/commit {mapping?, wait?}. |
| GET | `/api/gt/pools/{cid:int}` | `pool_get` | teacher | Counts and warnings of the pools of a challenge. |
| POST | `/api/gt/pools/{cid:int}/assign` | `pool_assign` | teacher | Puts images into a pool (all or nothing). |
| POST | `/api/gt/pools/{cid:int}/remove` | `pool_remove` | teacher | Removes images from a pool. |
| GET | `/api/gt/export` | `export` | teacher | GET /api/gt/export?challenge_id=&split=&version=reviewed\|head\|<n> — streamed YOLO zip (D-32). |
| GET | `/api/gt/storage` | `storage` | teacher | Disk and blob usage. |
| GET | `/api/gt/inbox` | `inbox_list` | teacher | The validator photo inbox. |
| POST | `/api/gt/inbox/decide` | `inbox_decide` | teacher | Accept, reject or quarantine contributions. |
| POST | `/api/gt/contributions` | `contribute` | validator | POST /api/gt/contributions?name=&consent=1&note=&challenge_id= — raw image bytes. |
| GET | `/api/gt/contributions` | `contributions_mine` | validator | The validator's own contributions. |
| POST | `/api/gt/contributions/{cid:int}/withdraw` | `contribution_withdraw` | validator | Validator withdraws a pending contribution. |
| POST | `/api/gt/contributions/{cid:int}/labels` | `contribution_labels` | validator | POST /api/gt/contributions/<id>/labels — body: YOLO label text (V-03). |
| GET | `/api/gt/blob/{digest}` | `blob` | staff | GET /api/gt/blob/<sha> — full image (JPEG) or thumbnail (WebP), fixed content types (S-09). |

### `hub/api/kit.py` {#sec:m-api-kit}

The student kit downloads: the public sample set as a zip (images, labels, `data.yaml`, `settings.json`) and single sample images. The module has 83 lines.

- **Only reads the tables:** `images`, `labels`.

@tbl:m-api-kit lists every route of the module with the role that may call it.

Table: Routes of `hub/api/kit.py` {#tbl:m-api-kit widths=7,27,17,8,41}

| Method | Path | Handler | Who | What it does |
|---|---|---|---|---|
| GET | `/api/challenges/{slug}/sample.zip` | `sample_zip` | user | The public sample set as a zip for `local_check.py`. |
| GET | `/api/sample-image/{slug}/{idx:int}` | `sample_image` | user | Sample image by position (used by the preflight result page). |

### `hub/api/library.py` {#sec:m-api-library}

The image library: folders, filtered lists, move, review, send to pools, unsend, delete. Logic lives in `hub/library.py`; guards stay in `gt/store.py`. The module has 124 lines.

- **Data:** no table is read or written.
- **Error codes raised:** `bad_request`.

@tbl:m-api-library lists every route of the module with the role that may call it.

Table: Routes of `hub/api/library.py` {#tbl:m-api-library widths=7,27,17,8,41}

| Method | Path | Handler | Who | What it does |
|---|---|---|---|---|
| GET | `/api/library/folders` | `folders_get` | teacher | Folder tree with counts. |
| POST | `/api/library/folders` | `folder_create` | teacher | New folder. |
| PATCH | `/api/library/folders/{fid:int}` | `folder_rename` | teacher | Rename a folder. |
| DELETE | `/api/library/folders/{fid:int}` | `folder_delete` | teacher | Delete a folder (images stay). |
| POST | `/api/library/folders/{fid:int}/add` | `folder_add` | teacher | Add images to a folder. |
| POST | `/api/library/folders/{fid:int}/remove` | `folder_remove` | teacher | Remove images from a folder. |
| POST | `/api/library/move` | `move` | teacher | Move images between folders. |
| GET | `/api/library/images` | `images` | teacher | One page of a filtered folder with counts per label status. |
| GET | `/api/library/ids` | `ids` | teacher | Every id of the filtered folder (labeling sequence). |
| POST | `/api/library/review` | `review` | teacher | Mark the newest person or import version reviewed. |
| POST | `/api/library/send` | `send` | teacher | Send images to a pool (409 `pool_guard` with the list of failures). |
| POST | `/api/library/unsend` | `unsend` | teacher | Remove images from a pool. |
| POST | `/api/library/delete` | `delete` | teacher | Delete images (retired while referenced). |

### `hub/api/notify.py` {#sec:m-api-notify}

The single poll endpoint and the notification list. The module has 48 lines.

- **Data:** no table is read or written.
- **Error codes raised:** `bad_request`.

@tbl:m-api-notify lists every route of the module with the role that may call it.

Table: Routes of `hub/api/notify.py` {#tbl:m-api-notify widths=7,27,17,8,41}

| Method | Path | Handler | Who | What it does |
|---|---|---|---|---|
| GET | `/api/poll` | `poll` | user | GET /api/poll?cursor=…&visible=1 → {changed:false,…} when idle, else messages/unread/notifications/boards. |
| GET | `/api/notifications` | `list_` | user | Notifications of the user. |
| POST | `/api/notifications/read` | `read` | user | Body: {"ids": [..]} or {"all": true}. |

### `hub/api/users.py` {#sec:m-api-users}

Teacher user management (approve, reject, disable, reset password, role, remove, unlink Gogs), school classes, and avatar blobs. The module has 172 lines.

- **Only reads the tables:** `groups`, `users`.
- **Changes the tables (and reads them):** `school_classes`.
- **Error codes raised:** `class_exists`, `class_invalid`.

@tbl:m-api-users lists every route of the module with the role that may call it.

Table: Routes of `hub/api/users.py` {#tbl:m-api-users widths=7,27,17,8,41}

| Method | Path | Handler | Who | What it does |
|---|---|---|---|---|
| GET | `/api/users` | `list_users` | teacher | People list with filters (teacher). |
| POST | `/api/users/{uid:int}/approve` | `approve` | teacher | Approve a sign-up with a role. |
| POST | `/api/users/{uid:int}/reject` | `reject` | teacher | Reject a sign-up with a reason. |
| POST | `/api/users/{uid:int}/disable` | `disable` | teacher | Disable an account. |
| POST | `/api/users/{uid:int}/enable` | `enable` | teacher | Enable an account. |
| POST | `/api/users/{uid:int}/reset-password` | `reset_password` | teacher | Temporary password, shown once (own password required). |
| POST | `/api/users/{uid:int}/role` | `set_role` | teacher | Change a role (own password required). |
| POST | `/api/users/{uid:int}/remove` | `remove` | teacher | Remove an account (anonymize or delete). |
| POST | `/api/users/{uid:int}/avatar-reset` | `reset_avatar` | teacher | Remove a person's avatar. |
| POST | `/api/users/{uid:int}/gogs-unlink` | `gogs_unlink` | teacher | G-05: the teacher frees a Gogs link (wrong or duplicate account) so the uid can be linked again. |
| GET, POST | `/api/classes` | `classes` | teacher | GET or POST the class list. |
| PATCH | `/api/classes/{cid:int}` | `class_toggle` | teacher | Switch a class on or off. |
| GET | `/api/blob/avatar/{digest}` | `avatar_blob` | anyone | Avatars need no sign-in (the TV board has none); the 64-hex hash is the only address, it must belong to a current user or group (removed users have none, P-27), and the type is fixed (S-09). |

### `hub/api/validators.py` {#sec:m-api-validators}

Flags, mentor comments, audit re-run, tie-break overrides, baselines, code view, "make the code public", and model pre-labels. The module has 138 lines.

- **Only reads the tables:** `comments`, `commits`, `flags`, `jobs`, `users`.
- **Error codes raised:** `forbidden`, `only_after_finalize`.

@tbl:m-api-validators lists every route of the module with the role that may call it.

Table: Routes of `hub/api/validators.py` {#tbl:m-api-validators widths=7,27,17,8,41}

| Method | Path | Handler | Who | What it does |
|---|---|---|---|---|
| GET, POST | `/api/challenges/{slug}/flags` | `flags` | staff | GET list, POST raise an integrity flag. |
| POST | `/api/flags/{fid:int}/resolve` | `resolve` | teacher | Teacher resolves or dismisses a flag. |
| GET, POST | `/api/challenges/{slug}/comments` | `comments` | user | GET and POST mentor notes. |
| POST | `/api/results/{rid:int}/rerun` | `rerun` | staff | Starts an audit re-run of one stored result. |
| POST | `/api/challenges/{slug}/tiebreak-override` | `override` | teacher | Tie-break override for a pair of model hashes. |
| POST | `/api/challenges/{slug}/baselines` | `baseline` | teacher | Registers a baseline model from a zip. |
| GET | `/api/commits/{cid:int}/files/{path:path}` | `commit_file` | user | Code view: staff always; the entrant's members; everyone after finalize if the teacher made code public. |
| GET, POST | `/api/challenges/{slug}/code-public` | `code_public` | teacher | GET or POST: make the code public after finalize. |
| POST | `/api/challenges/{slug}/prelabel` | `prelabel` | teacher | D-41/D-42: run the challenge's baseline model on unlabeled images and save its boxes as version 0 (author 'model'). |

## Foundation {#sec:g-2}

These modules have no knowledge of challenges. Everything else is built on them.

### `hub/clock.py` {#sec:m-clock}

The single source of time (`ts`, `monotonic`, `now`, `iso`, `parse`, `to_ts`) with a real clock and a test clock whose `advance()` moves both clocks and `jump()` moves only the wall clock. The module has 96 lines.

- **Data:** no table is read or written.

@tbl:m-clock lists the public constants, classes and functions.

Table: Public names of `hub/clock.py` {#tbl:m-clock widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `UTC` | constant | `_dt.timezone.utc` | The UTC time zone object. |
| `RealClock` | class | `class` | The real clock. Methods: ts, monotonic. |
| `FakeClock` | class | `class` | Manually driven clock for tests. Methods: ts, monotonic, advance, jump, set. |
| `use` | function | `use(clock: RealClock \| FakeClock) -> None` | Installs a clock (a test clock). |
| `reset` | function | `reset() -> None` | Back to the real clock. |
| `ts` | function | `ts() -> float` | Epoch seconds (float), wall clock. |
| `monotonic` | function | `monotonic() -> float` | Monotonic seconds. |
| `now` | function | `now() -> _dt.datetime` | Current UTC datetime. |
| `iso` | function | `iso(t: float \| _dt.datetime \| None=None) -> str` | UTC ISO string with a Z suffix and microseconds (sorts correctly as text). |
| `parse` | function | `parse(s: str) -> _dt.datetime` | Parse an ISO string (Z or offset). |
| `to_ts` | function | `to_ts(s: str \| None) -> float \| None` | ISO string to epoch seconds (None stays None). |

### `hub/config.py` {#sec:m-config}

Reads and checks `data/config.toml`, writes single values back without losing comments (`set_value`), and writes files safely (`atomic_write`: temporary file, fsync, rename, fsync of the folder). The module has 209 lines.

- **Data:** no table is read or written.
- **Errors:** `ConfigError` becomes exit code 3 with a plain message (O-19).

@tbl:m-config lists the public constants, classes and functions.

Table: Public names of `hub/config.py` {#tbl:m-config widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `ROOT` | constant | `Path(__file__).resolve().parent.parent` | Folder of the program. |
| `STATIC_DIR` | constant | `ROOT / 'static'` | `static/` folder. |
| `MIGRATIONS_DIR` | constant | `Path(__file__).resolve().parent / 'migrations'` | Folder of the migration files. |
| `EXIT_CONFIG` | constant | `3` | Exit code 3 for a bad configuration. |
| `TEMPLATE` | constant | `'# Challenge Hub settings that need a restart. Everything else is in the web page (Admin > Settings).\n# Line…` | Text of a new `config.toml` with comments. |
| `Config` | class | `class` | The settings as a dataclass with `path()`, `db_path` and `ensure_dirs()`. Methods: path, db_path, ensure_dirs. |
| `ConfigError` | class | `class(Exception)` | A wrong value in `config.toml`. |
| `load` | function | `load(data_dir: str \| Path \| None=None) -> Config` | Reads (or creates) `config.toml` and checks the values. |
| `set_value` | function | `set_value(cfg: Config, section: str, key: str, value) -> None` | Change one value in config.toml, keeping comments and layout (used by Admin > Gogs for the token). |
| `atomic_write` | function | `atomic_write(path: Path, text: str, *, private: bool=False) -> None` | tmp → fsync → rename (O-23): after a power cut the file is either the old one or the new one, never empty. |
| `load_or_exit` | function | `load_or_exit(data_dir=None) -> Config` | Same, but prints the message and exits with code 3. |

### `hub/db.py` {#sec:m-db}

SQLite access: one connection per thread, WAL, `synchronous=FULL`, foreign keys on, busy timeout 30 s; `tx()` transactions (`BEGIN IMMEDIATE`, nesting joins); migrations; JSON helpers; the `settings` table accessors; online backup. The module has 197 lines.

- **Only reads the tables:** `users`.
- **Changes the tables (and reads them):** `meta`, `settings`.

@tbl:m-db lists the public constants, classes and functions.

Table: Public names of `hub/db.py` {#tbl:m-db widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `SchemaTooNew` | class | `class(Exception)` | The database is from a newer program (O-43). |
| `init` | function | `init(path: str \| Path) -> None` | Open (or create) the database and apply pending migrations. |
| `conn` | function | `conn() -> sqlite3.Connection` | This thread's connection (opened on first use). |
| `close_thread` | function | `close_thread() -> None` | Closes this thread's connection. |
| `migrations` | function | `migrations() -> list[tuple[int, Path]]` | Numbered migration files in order. |
| `schema_version` | function | `schema_version() -> int` | The version recorded in `meta`. |
| `migrate` | function | `migrate() -> int` | Applies the missing migrations, one transaction each. |
| `one` | function | `one(sql: str, args: tuple \| dict=()) -> sqlite3.Row \| None` | First row or None. |
| `all` | function | `all(sql: str, args: tuple \| dict=()) -> list[sqlite3.Row]` | All rows. |
| `scalar` | function | `scalar(sql: str, args: tuple \| dict=(), default: Any=None) -> Any` | First column of the first row, or a default. |
| `run` | function | `run(sql: str, args: tuple \| dict=()) -> int` | Execute one statement in autocommit mode; returns rowcount. |
| `insert` | function | `insert(sql: str, args: tuple \| dict=()) -> int` | Executes an INSERT and returns the new row id. |
| `tx` | function | `tx() -> Iterator[sqlite3.Connection]` | BEGIN IMMEDIATE transaction (takes the write lock at once, so no upgrade deadlocks). |
| `dumps` | function | `dumps(v: Any) -> str` | Compact JSON with sorted keys. |
| `loads` | function | `loads(s: str \| None, default: Any=None) -> Any` | Parses JSON text (None or empty gives the default). |
| `get_setting` | function | `get_setting(key: str, default: Any=None) -> Any` | A value from table `settings`. |
| `set_setting` | function | `set_setting(key: str, value: Any) -> None` | Writes a value to table `settings`. |
| `backup_to` | function | `backup_to(dest: str \| Path) -> None` | Consistent online copy while the hub runs (O-39). |

### `hub/blobs.py` {#sec:m-blobs}

The content-addressed file store `data/blobs/ab/cdef…` (write to a temporary file, fsync, rename; read; stream; hard-link into another folder; delete). The module has 111 lines.

- **Data:** no table is read or written.

@tbl:m-blobs lists the public constants, classes and functions.

Table: Public names of `hub/blobs.py` {#tbl:m-blobs widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `CHUNK` | constant | `1 << 20` | Read and write chunk size (1 MB). |
| `BlobStore` | class | `class` | Content-addressed store; methods `path`, `has`, `put_bytes`, `put_stream`, `read`, `open`, `link_into`, `iter_digests`, `delete`. Methods: path, has, put_bytes, put_stream, read, open, link_into, iter_digests, delete. |

### `hub/audit.py` {#sec:m-audit}

Appends audit rows with the hash chain and verifies the chain; finds settings changes that are not yet announced. The module has 85 lines.

- **Changes the tables (and reads them):** `audit`.

@tbl:m-audit lists the public constants, classes and functions.

Table: Public names of `hub/audit.py` {#tbl:m-audit widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `GENESIS` | constant | `'0' * 64` | Hash used before the first row (64 zeros). |
| `new_batch` | function | `new_batch() -> str` | A fresh batch id for rows saved together. |
| `log` | function | `log(action: str, *, actor: dict \| None=None, ip: str='', object_kind: str='', object_id: Any='', challenge_id…` | Write one audit row inside the caller's transaction if there is one. |
| `verify_chain` | function | `verify_chain() -> tuple[bool, int \| None]` | (True, None) if intact, else (False, id of the first bad row) (A-08). |
| `mark_announced` | function | `mark_announced(ids: list[int]) -> None` | Marks audit rows as shown in an announcement. |
| `unannounced_settings` | function | `unannounced_settings(challenge_id: int \| None) -> list[dict]` | Settings changes not yet announced, oldest first (H-21: the composer collects all of them). |

### `hub/security.py` {#sec:m-security}

Passwords (scrypt), sessions (only the token hash is stored), sign-in throttling, the generic rate limiter, the setup code, and the rules for user names, nicknames (NFKC, case folding, confusable skeleton, allowed scripts) and plain text. The module has 309 lines.

- **Changes the tables (and reads them):** `sessions`, `throttle`, `users`.

@tbl:m-security lists the public constants, classes and functions.

Table: Public names of `hub/security.py` {#tbl:m-security widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `SESSION_COOKIE` | constant | `'chub_session'` | Cookie name `chub_session`. |
| `IDLE_S` | constant | `2 * 3600` | Idle timeout (2 h). |
| `REMEMBER_S` | constant | `14 * 86400` | Lifetime with "Remember me" (14 days). |
| `LIMITED_S` | constant | `7 * 86400` | Lifetime of a pending user's session (7 days). |
| `FAIL_WINDOW` | constant | `15 * 60` | Window of the sign-in counters (15 min). |
| `USERNAME_RE` | constant | `re.compile('^[A-Za-z0-9][A-Za-z0-9._-]{2,31}$')` | Pattern of a user name. |
| `RESERVED` | constant | `{'everyone', 'students', 'validators', 'teacher', 'teachers', 'admin', 'here', 'system', 'challenge-bot', 'al…` | Names nobody may take (`teacher`, `everyone`, `challenge-bot` and so on). |
| `COMMON` | constant | `set('password password1 password123 12345678 123456789 1234567890 qwertyuiop qwerty123 11111111 00000000\nilo…` | Passwords that are refused as too common. |
| `hash_password` | function | `hash_password(pw: str) -> str` | scrypt hash with a random salt. |
| `verify_password` | function | `verify_password(pw: str, stored: str) -> bool` | Constant-time check of a password against a stored hash. |
| `burn_time` | function | `burn_time(pw: str) -> None` | Same work as a real check, so unknown user names and wrong passwords take equally long (S-01). |
| `password_problem` | function | `password_problem(pw: str, *names: str) -> str \| None` | None if acceptable, else an error code (P-07). |
| `temp_password` | function | `temp_password() -> str` | A random temporary password. |
| `username_problem` | function | `username_problem(name: str) -> str \| None` | Error code for a bad user name, or None. |
| `clean_text` | function | `clean_text(s: str, *, max_len: int, min_len: int=1) -> str` | Trim, NFC, reject control/bidi/zero-width characters (P-09, H-03). |
| `script_of` | function | `script_of(ch: str) -> str` | Unicode script name of a character. |
| `nickname_skeleton` | function | `nickname_skeleton(nick: str) -> str` | NFKC, case-folded, confusable-mapped form of a nickname. |
| `nickname_problem` | function | `nickname_problem(nick: str, allowed_scripts: set[str] \| None=None) -> str \| None` | P-10/P-11: 2–20 chars, letters (allowed scripts) + digits + _ - . |
| `new_session` | function | `new_session(user_id: int, *, remember: bool, limited: bool, ip: str, agent: str) -> tuple[str, int \| None]` | Create a session; returns (token, cookie max-age or None for a browser-session cookie). |
| `session_user` | function | `session_user(token: str \| None) -> tuple[dict, dict] \| None` | (user, session) for a cookie and refresh its idle timer, or None. |
| `end_session` | function | `end_session(token: str \| None) -> None` | Deletes one session. |
| `end_all_sessions` | function | `end_all_sessions(user_id: int, except_token: str \| None=None) -> None` | Deletes all sessions of a user except one. |
| `purge_expired` | function | `purge_expired() -> None` | Deletes expired sessions. |
| `hit` | function | `hit(key: str) -> None` | Records one event for a limiter key. |
| `per_ip_enabled` | function | `per_ip_enabled() -> bool` | True unless the setting `per_ip_limits` is off. |
| `login_blocked` | function | `login_blocked(username: str, ip: str) -> bool` | True after too many failures for the account or the account and address. |
| `login_failed` | function | `login_failed(username: str, ip: str) -> None` | Records a failed sign-in. |
| `rate_limited` | function | `rate_limited(key: str, limit: int, window: float, *, record: bool=True) -> bool` | Generic limiter (G-12 verify spam, C-09 failure spam, H-05 flood…). |
| `setup_code_path` | function | `setup_code_path(data_dir: Path) -> Path` | Path of `SETUP_CODE.txt`. |
| `ensure_setup_code` | function | `ensure_setup_code(data_dir: Path) -> str \| None` | Create the one-time setup code while no teacher exists (P-01). |
| `check_setup_code` | function | `check_setup_code(data_dir: Path, given: str) -> bool` | Compares a given code with the file. |
| `consume_setup_code` | function | `consume_setup_code(data_dir: Path) -> None` | Deletes the file after setup. |

### `hub/logsafe.py` {#sec:m-logsafe}

Removes secrets from the access log: the classroom TV link carries its read-only key in the address (`/tv/<slug>?k=...`), and this logging filter replaces the values of query parameters named `k`, `key`, `token`, `password` and `secret` with `<hidden>` in every log line of uvicorn (G-27, O-46, O-57). The module has 37 lines.

- **Data:** no table is read or written.

@tbl:m-logsafe lists the public constants, classes and functions.

Table: Public names of `hub/logsafe.py` {#tbl:m-logsafe widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `QUERY_SECRET` | constant | `regular expression` | Pattern of a secret query parameter. |
| `hide` | function | `hide(text: str) -> str` | Replaces the secret values in a text with `<hidden>`. |
| `HideSecrets` | class | `class(logging.Filter)` | A `logging.Filter` that applies `hide` to the message and its arguments. Methods: filter. |
| `uvicorn_log_config` | function | `uvicorn_log_config() -> dict` | uvicorn's own logging set-up with the filter on its access handler. |

### `hub/disk.py` {#sec:m-disk}

Free-space levels of the data folder: `ok`, `low` (under 5 GB), `readonly` (under 1 GB). The module has 33 lines.

- **Data:** no table is read or written.

@tbl:m-disk lists the public constants, classes and functions.

Table: Public names of `hub/disk.py` {#tbl:m-disk widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `LOW_BYTES` | constant | `5 * 10 ** 9` | Free-space limit for "low" (5 GB). |
| `READONLY_BYTES` | constant | `1 * 10 ** 9` | Free-space limit for read-only (1 GB). |
| `free_bytes` | function | `free_bytes() -> int \| None` | Free bytes on the data folder's disk, or None before the app has started (no guard then). |
| `level` | function | `level() -> str` | 'ok', 'low' (< 5 GB) or 'readonly' (< 1 GB). |

### `hub/machine.py` {#sec:m-machine}

Knows which computer this is (fingerprint in `meta.machine_id`); marks calibration as needed after a move; pings the engine and keeps `sandbox_ok` honest; checks the engine disk and frees space; measures echo drift and runs a recalibration every 20 finished live evals. The module has 167 lines.

- **Only reads the tables:** `eval_results`, `evals`, `jobs`.
- **Changes the tables (and reads them):** `meta`, `streaks`.

@tbl:m-machine lists the public constants, classes and functions.

Table: Public names of `hub/machine.py` {#tbl:m-machine widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `RECAL_EVERY` | constant | `20` | O-56: recalibrate after this many finished live evals |
| `DRIFT_ALERT` | constant | `0.15` | O-56: banner when the sandbox echo time drifted more than 15 % from the baseline |
| `fingerprint` | function | `fingerprint() -> str` | Hash of machine id, CPU model and core count. |
| `check_on_start` | function | `check_on_start() -> bool` | Returns True if the machine changed (and marks calibration as needed). |
| `check_engine` | function | `check_engine() -> bool \| None` | O-18: ping the container engine and keep `sandbox_ok` honest. |
| `ENGINE_LOW_BYTES` | constant | `5 * 10 ** 9` | below: clean up finished sandbox containers + unused image layers, alert |
| `ENGINE_FULL_BYTES` | constant | `2 * 10 ** 9` | below (after the clean-up): live evals pause (skip reason engine_disk_low) |
| `engine_disk_state` | function | `engine_disk_state() -> str` | 'ok', 'low' or 'full' from the last check (O-36). |
| `check_engine_disk` | function | `check_engine_disk() -> str` | O-36: measure the engine's data-root; under 5 GB first free space safely (Engine.prune_space), then record the state for the scheduler (skip under 2 GB), the Home alert and the Health page. |
| `finished_live_evals` | function | `finished_live_evals() -> int` | Number of finished live evals. |
| `echo_drift` | function | `echo_drift() -> float \| None` | Relative change of the sandbox echo overhead in the latest finished live eval against the calibrated baseline (0.2 = 20 % slower). |
| `drift_alert` | function | `drift_alert() -> dict \| None` | True if the echo overhead drifted more than 15 percent. |
| `recalibrate_if_due` | function | `recalibrate_if_due(cfg) -> bool` | O-56: every 20 finished live evals run the calibration again (new echo baseline). |

## People and entry {#sec:g-3}

Accounts, avatars and the way students and groups enter a challenge.

### `hub/users.py` {#sec:m-users}

Accounts: setup of the first teacher, sign-up, edit of a rejected sign-up, approve and reject, disable, password reset and change, role change, removal (hard delete for pending or rejected, anonymize for others), unlink Gogs, own preferences, and the 30-day clean-up of stale sign-ups. The module has 387 lines.

- **Only reads the tables:** `challenges`, `entrants`, `group_members`, `messages`, `school_classes`.
- **Changes the tables (and reads them):** `sessions`, `users`, `verify_codes`.
- **Error codes raised:** `bad_prefs`, `bad_request`, `class_invalid`, `cohort_invalid`, `gogs_url_required`, `has_open_entries`, `last_teacher`, `nickname_once_a_week`, `nickname_taken`, `not_allowed`, `not_found`, `not_pending`, `password_wrong`, `reapply_limit`, `reason_required`, `role_invalid`, `signup_closed`, `signup_full`, `username_taken`.

@tbl:m-users lists the public constants, classes and functions.

Table: Public names of `hub/users.py` {#tbl:m-users widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `STATUSES` | constant | `('pending', 'active', 'rejected', 'disabled', 'removed')` | Account states. |
| `ROLES` | constant | `('student', 'validator', 'teacher')` | Roles. |
| `MAX_REAPPLY` | constant | `3` | Re-applications allowed (3). |
| `MAX_PENDING` | constant | `200` | Most waiting sign-ups (200). |
| `OPEN_STATES` | constant | `('scheduled', 'open', 'paused', 'ending', 'final_running', 'final_review')` | Challenge states that count as "running" for role changes and removals. |
| `get` | function | `get(uid: int) -> dict \| None` | User row by id. |
| `by_username` | function | `by_username(name: str) -> dict \| None` | User row by login name. |
| `allowed_scripts` | function | `allowed_scripts() -> set[str]` | Alphabets allowed for nicknames (site setting). |
| `public` | function | `public(u: dict, viewer: dict \| None=None) -> dict` | What the browser may see about a user. |
| `create_teacher` | function | `create_teacher(*, username: str, password: str, name: str, nickname: str, actor: dict \| None=None) -> dict` | Setup (P-01) and CLI make-teacher (P-03). |
| `signup` | function | `signup(data: dict) -> dict` | New account: always pending, role student or validator only (P-03, P-16, P-17). |
| `edit_signup` | function | `edit_signup(u: dict, data: dict) -> dict` | Pending or rejected users may fix their sign-up; a rejected one goes back to pending (P-19). |
| `approve` | function | `approve(actor: dict, uid: int, *, role: str \| None=None) -> dict` | Pending to active with a role. |
| `reject` | function | `reject(actor: dict, uid: int, reason: str) -> dict` | Pending to rejected with a reason. |
| `set_disabled` | function | `set_disabled(actor: dict, uid: int, disabled: bool) -> dict` | Active to disabled and back. |
| `reset_password` | function | `reset_password(actor: dict \| None, uid: int) -> str` | Temporary password shown once; must change at next sign-in; all sessions end (P-05, P-06). |
| `change_password` | function | `change_password(u: dict, old: str, new: str, keep_token: str \| None) -> None` | Checks the old password and sets the new one. |
| `change_role` | function | `change_role(actor: dict, uid: int, role: str) -> dict` | P-24, P-25, P-26, P-04 (Appendix B 'User role'). |
| `remove` | function | `remove(actor: dict, uid: int) -> None` | Pending/rejected → hard delete; others → anonymized, history kept (P-27, P-28). |
| `set_avatar` | function | `set_avatar(actor: dict, uid: int, blob: str \| None) -> None` | Stores an avatar blob and audits it. |
| `unlink_gogs` | function | `unlink_gogs(actor: dict, uid: int) -> dict` | G-05: teacher clears a user's Gogs link; the uid can then be linked to another account. |
| `update_self` | function | `update_self(u: dict, data: dict) -> dict` | Self-edit: nickname once per 7 days, prefs (P-29). |
| `purge_stale` | function | `purge_stale() -> int` | Pending/rejected with no activity for 30 days are deleted (P-20). |

### `hub/avatars.py` {#sec:m-avatars}

Makes safe 256 px WebP avatars from PNG, JPEG, WebP or GIF uploads (format by signature, at most 5 MB and 25 megapixels, first frame, EXIF rotation, centre crop, metadata dropped). The module has 68 lines.

- **Data:** no table is read or written.

@tbl:m-avatars lists the public constants, classes and functions.

Table: Public names of `hub/avatars.py` {#tbl:m-avatars widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `MAX_BYTES` | constant | `5 * 1024 * 1024` | Largest upload (5 MB). |
| `MAX_PIXELS` | constant | `25000000` | Largest picture (25 megapixels). |
| `SIZE` | constant | `256` | Output size in pixels (256). |
| `MAGIC` | constant | `{b'\x89PNG\r\n\x1a\n': 'PNG', b'\xff\xd8\xff': 'JPEG', b'GIF87a': 'GIF', b'GIF89a': 'GIF'}` | File signatures that are accepted. |
| `AvatarError` | class | `class(ValueError)` | Rejected picture; `.code` is a text key. |
| `sniff` | function | `sniff(data: bytes) -> str \| None` | Format of the bytes by signature. |
| `process` | function | `process(data: bytes) -> bytes` | Return 256×256 WebP bytes or raise AvatarError(code). |

### `hub/entrants.py` {#sec:m-entrants}

Entrants: join and leave, ban/unban/withdraw (and the restore of a model after an unban), teacher test entries, and the card data of an entrant for a viewer (real names only for staff or the owner). The module has 204 lines.

- **Only reads the tables:** `audit`, `challenge_state_log`, `group_members`, `groups`, `users`.
- **Changes the tables (and reads them):** `commits`, `entrants`, `jobs`.
- **Error codes raised:** `already_joined`, `ask_teacher_to_leave`, `bad_request`, `challenge_not_joinable`, `gogs_not_verified`, `group_mode_join_via_group`, `join_closed`, `join_filter`, `not_found`, `reason_required`, `students_only`, `was_validator_here`.

@tbl:m-entrants lists the public constants, classes and functions.

Table: Public names of `hub/entrants.py` {#tbl:m-entrants widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `JOINABLE_STATES` | constant | `('draft', 'scheduled', 'open', 'paused')` | Challenge states in which a student may join. |
| `get` | function | `get(eid: int) -> dict \| None` | Entrant row by id. |
| `for_user` | function | `for_user(cid: int, uid: int) -> dict \| None` | The entrant a user acts for in a challenge (their own, or their group's). |
| `member_ids` | function | `member_ids(e: dict) -> list[int]` | User ids behind an entrant (the student, or the active group members). |
| `was_validator_here` | function | `was_validator_here(user: dict, ch: dict) -> bool` | P-25: True when the challenge was not a draft at any moment while the user held validator access (from `validator_since` to the demotion, or now), i.e. |
| `join` | function | `join(user: dict, ch: dict, *, by_teacher: dict \| None=None) -> dict` | E-01…E-04, E-09, P-25. |
| `leave` | function | `leave(user: dict, ch: dict) -> None` | E-06: a student may leave before their first commit; afterwards only the teacher. |
| `set_status` | function | `set_status(actor: dict, eid: int, status: str, reason: str) -> dict` | Teacher: ban / unban / withdraw (E-11, W-08, C-16). |
| `add_test_entry` | function | `add_test_entry(actor: dict, ch: dict) -> dict` | E-10: a teacher's test entry — never ranked, hidden from students, ignored for first-seen. |
| `display` | function | `display(e: dict, viewer: dict \| None, names_mode: str) -> dict` | Board/entrant card info. |

### `hub/groups.py` {#sec:m-groups}

Group mode: groups made by hand, auto-balanced (seeded, round-robin over class and year buckets), by CSV (all or nothing) or copied; student proposals and invitations; leaders; moves; and the open-check of groups. The module has 399 lines.

- **Only reads the tables:** `users`.
- **Changes the tables (and reads them):** `channels`, `entrants`, `group_members`, `groups`, `notifications`.
- **Error codes raised:** `already_in_group`, `challenge_closed`, `gogs_not_verified`, `group_name_taken`, `group_size`, `invite_expired`, `leader_not_member`, `leader_only`, `member_not_active`, `not_found`, `not_group_mode`, `not_pending`, `proposals_off`, `reason_required`, `rebuild_only_in_draft`, `validators_cannot_join`, `was_validator_here`.

@tbl:m-groups lists the public constants, classes and functions.

Table: Public names of `hub/groups.py` {#tbl:m-groups widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `INVITE_DAYS` | constant | `7` | Validity of a group invitation (7 days). |
| `get` | function | `get(gid: int) -> dict \| None` | Group row by id. |
| `members` | function | `members(gid: int, states=('active',)) -> list[dict]` | Members of a group in given states. |
| `group_of` | function | `group_of(cid: int, uid: int) -> dict \| None` | The group of a user in a challenge. |
| `create` | function | `create(actor: dict, ch: dict, name: str, member_ids: list[int], leader_id: int \| None) -> dict` | Teacher creates an approved group directly. |
| `auto_balance` | function | `auto_balance(actor: dict, ch: dict, *, size: int, seed: int, preview: bool, rebuild: bool=False) -> dict` | GR-05: seeded, repeatable; balances size, class and year; existing groups kept unless rebuild. |
| `import_csv` | function | `import_csv(actor: dict, ch: dict, text: str) -> dict` | GR-06: columns group, login, leader(yes/no). |
| `propose` | function | `propose(user: dict, ch: dict, name: str, invite_ids: list[int]) -> dict` | GR-07: a student proposes a group; proposer = leader; invitees must accept; then pending. |
| `respond_invite` | function | `respond_invite(user: dict, gid: int, accept: bool) -> dict` | An invited student accepts or declines. |
| `decide` | function | `decide(actor: dict, gid: int, approve: bool, reason: str='') -> dict` | GR-07/GR-08: teacher approves or rejects a pending proposal. |
| `set_leader` | function | `set_leader(actor: dict, gid: int, new_leader: int, *, by_teacher: bool) -> dict` | GR-10 (handover by the leader) and GR-11 (teacher picks a new leader). |
| `remove_member` | function | `remove_member(actor: dict, gid: int, uid: int, reason: str='') -> dict` | Teacher removes a member (GR-11 if leader, GR-14 when last). |
| `move_member` | function | `move_member(actor: dict, uid: int, from_gid: int, to_gid: int) -> dict` | GR-13: teacher moves a student; membership periods are kept. |
| `copy_from` | function | `copy_from(actor: dict, ch: dict, source_cid: int) -> list[int]` | Copies the approved groups of another challenge. |
| `open_problems` | function | `open_problems(ch: dict, s: dict) -> list[str]` | L-01 for group mode: every approved group valid; nobody ungrouped is reported separately (GR-04). |
| `ungrouped` | function | `ungrouped(ch: dict) -> list[dict]` | GR-04: active verified students not in any group of this challenge. |
| `warn_small_groups` | function | `warn_small_groups(ch: dict) -> list[str]` | Groups smaller than the minimum size. |

## Challenge life {#sec:g-4}

The state machine of a challenge, the time arithmetic of eval slots and the loop that drives both.

### `hub/challenges.py` {#sec:m-challenges}

Challenges: the settings schema (`SETTINGS`), edits with audit diffs and an optimistic lock, create and duplicate, the state machine (`TRANSITIONS`, `transition`), the open check, pause, resume, stop, re-open, and the public view of a challenge. The module has 575 lines.

- **Only reads the tables:** `entrants`, `eval_results`.
- **Changes the tables (and reads them):** `challenge_state_log`, `challenges`, `channels`, `commits`, `evals`.
- **Error codes raised:** `bad_request`, `bad_transition`, `cannot_open`, `challenge_closed`, `changed_reload`, `classes_invalid`, `end_before_start`, `end_required`, `end_too_soon`, `frozen_after_open`, `group_size_invalid`, `has_commits`, `min_evals_gt_window`, `not_found`, `repo_name_invalid`, `setting_choice`, `setting_range`, `setting_type`, `setting_unknown_pillar`, `slug_invalid`, `slug_taken`, `spec_too_long`, `theta_below_empty_model`, `time_invalid`, `title_required`, `unknown_fields`, `unknown_setting`, `use_reopen`.

@tbl:m-challenges lists the public constants, classes and functions.

Table: Public names of `hub/challenges.py` {#tbl:m-challenges widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `STATES` | constant | `('draft', 'scheduled', 'open', 'paused', 'ending', 'final_running', 'final_review', 'finalized', 'archived')` | All challenge states in lifecycle order. |
| `LIVE_STATES` | constant | `('open', 'paused')` | States in which evals can run or be paused: `open`, `paused`. |
| `RUNNING_STATES` | constant | `('scheduled', 'open', 'paused', 'ending', 'final_running', 'final_review')` | States of a challenge that has been opened and not finalized. |
| `SLUG_RE` | constant | `re.compile('^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$')` | Pattern of a short name. |
| `REPO_RE` | constant | `re.compile('^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$')` | Pattern of a Gogs repository name. |
| `Spec` | class | `class` | One setting: default, type, limits, choices, frozen-after-open, sensitive, extra check. Fields: default, typ, lo, hi, choices, frozen_after_open, sensitive, check. |
| `SCORE_KEYS` | constant | `{'preset', 'weights', 'theta', 'beta', 'floor'}` | change → score_config_version + rescore |
| `WINDOW_KEYS` | constant | `{'window_mode', 'window_k', 'window_hours', 'min_evals', 'drop_zeros', 'warmup_zeros', 'final_formula', 'blen…` | Window and tie-break setting names (defined, not used by other code). |
| `COLUMN_FIELDS` | constant | `{'title', 'spec_md', 'classes', 'mode', 'visibility', 'repo_name', 'verify_repo', 'start_at', 'end_at'}` | Fields saved in columns, not in the JSON settings. |
| `defaults` | function | `defaults() -> dict` | All settings with their default values. |
| `settings_of` | function | `settings_of(ch: dict) -> dict` | The effective settings of a challenge: defaults plus the stored JSON. |
| `get` | function | `get(cid: int) -> dict \| None` | Challenge row by id. |
| `by_slug` | function | `by_slug(slug: str) -> dict \| None` | Challenge row by short name. |
| `create` | function | `create(actor: dict, *, slug: str, title: str) -> dict` | New draft with its challenge channel (H-23). |
| `duplicate` | function | `duplicate(actor: dict, src: dict, *, slug: str, title: str) -> dict` | A new draft with the source's spec, classes, mode, visibility, repo names and settings (GR-01: "duplicate the challenge to change the mode"). |
| `update` | function | `update(actor: dict, cid: int, changes: dict, *, row_version: int, ip: str='') -> tuple[dict, list[dict]]` | Apply column + settings changes atomically. |
| `TRANSITIONS` | constant | `{('draft', 'scheduled'), ('draft', 'open'), ('scheduled', 'open'), ('scheduled', 'draft'), ('open', 'draft'),…` | The set of allowed (from, to) state pairs (@tbl:states-challenge). |
| `transition` | function | `transition(cid: int, to: str, *, actor: dict \| None, reason: str='', extra: dict \| None=None) -> dict` | Move a challenge to a new state if allowed; logs state + audit. |
| `open_problems` | function | `open_problems(ch: dict) -> tuple[list[str], list[str]]` | L-01: (blocking problems, warnings) before Open. |
| `open_now` | function | `open_now(actor: dict, cid: int) -> dict` | Checks the open problems and opens the challenge (or schedules it); publishes the sample pool. |
| `pause` | function | `pause(actor: dict, cid: int) -> dict` | Open to paused (L-09). |
| `resume` | function | `resume(actor: dict, cid: int) -> dict` | Paused to open; keeps the paused time and may extend the end (L-08). |
| `stop_now` | function | `stop_now(actor: dict, cid: int, reason: str) -> dict` | Moves to `ending` now (L-10). |
| `back_to_draft` | function | `back_to_draft(actor: dict, cid: int) -> dict` | Only with no commits (L-34). |
| `reopen` | function | `reopen(actor: dict, cid: int, new_end: str, reason: str) -> dict` | L-13/L-14/C-15: back to open; the final is marked superseded. |
| `public` | function | `public(ch: dict, viewer: dict \| None) -> dict` | The challenge as the viewer may see it (students see no teacher-only settings). |
| `latency_seen` | function | `latency_seen(challenge_id: int, s: dict) -> dict \| None` | T-15: what this hub PC really measured in the last 3 live evals (results with a latency verdict), so the teacher can choose a speed limit that fits the PC: the typical (median) p95 and a suggestion of 2x it, rounded up t |

### `hub/schedule.py` {#sec:m-schedule}

Pure time arithmetic for slots: the latest due slot, the next allowed slot, the slot-grid anchor, eval-hour windows (overnight windows, weekday mask, time zone) and the count of possible evals. The module has 95 lines.

- **Data:** no table is read or written.

@tbl:m-schedule lists the public constants, classes and functions.

Table: Public names of `hub/schedule.py` {#tbl:m-schedule widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `MAX_LOOKAHEAD_SLOTS` | constant | `20000` | Search limit for slots (20,000). |
| `tz` | function | `tz(name: str) -> dt.tzinfo` | Time zone object by name (UTC if unknown). |
| `in_hours` | function | `in_hours(t: float, hours: dict, zone: dt.tzinfo) -> bool` | True if UTC epoch t falls inside the eval-hours window (or hours are disabled). |
| `latest_due_slot` | function | `latest_due_slot(anchor: float, interval_s: float, now: float, after: float \| None) -> float \| None` | The latest slot `anchor + k·X` (k ≥ 1) with slot ≤ now and slot > `after` (last created slot). |
| `next_slot` | function | `next_slot(anchor: float, interval_s: float, now: float, hours: dict, zone: dt.tzinfo, end: float \| None=None)…` | The next allowed slot strictly after now (for the countdown, L-24). |
| `anchor_for` | function | `anchor_for(start_at: float, last_resume_at: float \| None, last_interval_change_at: float \| None, last_eval_st…` | Where the slot grid starts now: start → resume time (L-08) → last eval start after an interval edit (L-15). |
| `max_possible_evals` | function | `max_possible_evals(start: float, end: float, interval_s: float, hours: dict, zone: dt.tzinfo) -> int` | L-04: how many evals can still happen before the end (for the 'min evals unreachable' warning). |

### `hub/scheduler.py` {#sec:m-scheduler}

The scheduler loop (tick every 2 s): scheduled to open, open to ending, live evals for due slots, the final eval, retries of server-failed finals, recovery of dead jobs (start and every 30 s), the clock-jump check, engine pings and the engine-disk check. The module has 348 lines.

- **Only reads the tables:** `audit`, `challenge_state_log`, `entrants`, `users`.
- **Changes the tables (and reads them):** `challenges`, `commits`, `eval_results`, `evals`, `jobs`, `notifications`.
- **Error codes raised:** `challenge_not_open`, `disk_low`, `engine_disk_low`, `eval_running`, `eval_skipped`, `sandbox_not_ready`.
- **Thread:** one daemon thread named `scheduler`.

@tbl:m-scheduler lists the public constants, classes and functions.

Table: Public names of `hub/scheduler.py` {#tbl:m-scheduler widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `TICK_S` | constant | `2.0` | Seconds between ticks (2). |
| `ENGINE_PING_S` | constant | `30.0` | Engine ping interval (30 s). |
| `RECOVER_S` | constant | `30.0` | dead-job sweep while running (O-22); leases last 120 s |
| `ENGINE_DISK_S` | constant | `300.0` | O-36: engine data-root check (cheap; prunes only when low) |
| `COMMIT_GRACE_S` | constant | `120` | Wait for commits in flight after the end (120 s). |
| `FINAL_RETRIES` | constant | `2` | Automatic retries of server-failed finals (2). |
| `site_zone` | function | `site_zone()` | The site time zone object. |
| `grid` | function | `grid(ch: dict) -> tuple[float, float]` | (anchor, interval seconds) of the live-eval slot grid. |
| `next_eval_at` | function | `next_eval_at(ch: dict) -> float \| None` | For the countdown ring (board header). |
| `toggle_skip_next` | function | `toggle_skip_next(actor: dict, ch: dict) -> bool` | Switches "skip the next slot" and audits it. |
| `run_now` | function | `run_now(actor: dict, ch: dict) -> dict` | L-21/L-22: a normal counted eval now; refused while one runs. |
| `tick` | function | `tick() -> None` | One pass over all running challenges, then the recalibration check. |
| `recover_dead_jobs` | function | `recover_dead_jobs() -> int` | O-22/L-29 while the hub runs: a worker that died (kill -9, crash, power) leaves its jobs 'running' with a lease that runs out ~2 min later. |
| `recover_on_start` | function | `recover_on_start() -> None` | O-22/L-29: close evals whose deadline passed while the hub was down. |
| `JUMP_S` | constant | `120` | Wall-versus-monotonic difference that counts as a clock jump (120 s). |
| `check_clock_jump` | function | `check_clock_jump(last_wall: float, last_mono: float, wall: float, mono: float) -> float \| None` | L-26/L-27/O-49: wall time moved differently from monotonic time by more than 2 minutes → a clock jump. |
| `Scheduler` | class | `class` | The scheduler thread: recovery, loop with pings, sweeps, clock-jump check and ticks. Methods: start. |

### `hub/pools_auto.py` {#sec:m-pools-auto}

Decides the automatic split of reviewed images into sample, live and final and then calls `store.assign_pool`, so every pool guard still applies (@sec:alg-autosplit). The module has 197 lines.

- **Only reads the tables:** `challenge_images`, `challenges`, `images`.
- **Error codes raised:** `bad_request`, `final_locked`, `not_draft`, `not_found`.

@tbl:m-pools-auto lists the public constants, classes and functions.

Table: Public names of `hub/pools_auto.py` {#tbl:m-pools-auto widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `OPEN_FOR_SPLIT` | constant | `('draft', 'scheduled')` | States in which an auto-split is allowed: draft, scheduled. |
| `MAX_IDS` | constant | `20000` | Most images in one call (20,000). |
| `auto_split` | function | `auto_split(challenge_id: int, image_ids: list[int], actor: dict \| None, *, sample: int=store.SAMPLE_DEFAULT,…` | Split `image_ids` into the challenge's pools. |

### `hub/runslots.py` {#sec:m-runslots}

Gives each sandbox run its own whole cores and orders waiting runs by rank (@sec:alg-slots). The module has 76 lines.

- **Data:** no table is read or written.

@tbl:m-runslots lists the public constants, classes and functions.

Table: Public names of `hub/runslots.py` {#tbl:m-runslots widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `PRIORITY` | constant | `{'final': 0, 'live': 1, 'quick': 2, 'selftest': 2, 'commit': 3, 'audit': 4, 'prelabel': 4, 'preflight': 5}` | Rank of each run kind (lower first). |
| `CoreAllocator` | class | `class` | Whole-core slots with an ordered wait list; `capacity()`, `waiting()`, `take()`. Methods: capacity, waiting, take. |
| `init` | function | `init(cores: list[int] \| None) -> CoreAllocator` | Creates the allocator. |
| `allocator` | function | `allocator() -> CoreAllocator` | The allocator (created with defaults if needed). |

## Models and evals {#sec:g-5}

Everything between a student's repository and a score on the board.

### `hub/gogs.py` {#sec:m-gogs}

The Gogs API v1 client (standard library only, no environment proxies, timeouts 3 s and 20 s), address parsing, the `.verify` check with its hints, code generation and the back-off schedule after failures. The token is removed from every error text. The module has 671 lines.

- **Data:** no table is read or written.
- **Backoff (s):** 60, 120, 300, 600, 900 after consecutive failures.

@tbl:m-gogs lists the public constants, classes and functions.

Table: Public names of `hub/gogs.py` {#tbl:m-gogs widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `CONNECT_TIMEOUT` | constant | `3.0` | Connect timeout (3 s). |
| `READ_TIMEOUT` | constant | `20.0` | Read timeout (20 s). |
| `RETRY_PAUSE` | constant | `0.5` | Pause before the single retry. |
| `MAX_JSON_BYTES` | constant | `8 * 1024 * 1024` | Largest JSON answer read (8 MB). |
| `GogsError` | class | `class(Exception)` | Base class. `code` is a stable machine key; `status` the HTTP status when there was one. |
| `NotFound` | class | `class(GogsError)` | Gogs answered 404. |
| `Unauthorized` | class | `class(GogsError)` | Gogs answered 401 (token rejected, G-25). |
| `Forbidden` | class | `class(GogsError)` | Gogs answered 403 (G-26). |
| `Unreachable` | class | `class(GogsError)` | No connection or timeout (O-30). |
| `BadResponse` | class | `class(GogsError)` | Gogs answered something the client cannot read. |
| `TooLarge` | class | `class(GogsError)` | The answer is larger than allowed. |
| `redact` | function | `redact(text: str, token: str='') -> str` | Remove the bot token (and anything shaped like a Gogs token) from a text (G-27). |
| `mask_token` | function | `mask_token(token: str) -> str` | What the UI may show: '…ab12' (G-27). |
| `GogsUser` | class | `class` | User data from Gogs. Fields: id, name, full_name, avatar_url. |
| `Owner` | class | `class` | Resolved owner: kind (user or org), id, name. Fields: kind, id, name. |
| `RepoInfo` | class | `class` | Repository data: ids, owner, privacy, default branch, mirror, empty. |
| `Branch` | class | `class` | Branch name, head SHA, message. Fields: name, sha, message, timestamp. |
| `GogsClient` | class | `class` | One Gogs server. Thread-safe: no state is shared between calls (a connection per request). Methods: request, whoami, get_user, is_org, get_org, resolve_owner, list_user_orgs, get_repo, list_branches, heads, get_branch, get_raw, list_dir, check_collaborator, health, git_http_ok. |
| `BACKOFF_STEPS` | constant | `(60, 120, 300, 600, 900)` | Seconds to wait after the 1st, 2nd, ... failure: 60, 120, 300, 600, 900 (G-24). |
| `backoff_delay` | function | `backoff_delay(failures: int) -> float` | Seconds to wait after `failures` consecutive Gogs failures (0 -> no wait). |
| `GogsUrlError` | class | `class(ValueError)` | `code` is a text key suffix: errors.gogs_url.<code>. |
| `ParsedUrl` | class | `class` | Owner and optional repository from a pasted address. Fields: owner, repo. |
| `known_hosts` | function | `known_hosts(base_url: str, aliases: Iterable[str]=()) -> set[str]` | Host names that count as the school Gogs. |
| `parse_gogs_url` | function | `parse_gogs_url(text: str, base_url: str, aliases: Iterable[str]=()) -> ParsedUrl` | What a student types -> (owner, optional repo). |
| `CODE_ALPHABET` | constant | `'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'` | Letters and digits of a code; no `0`, `O`, `1`, `I` (G-06). |
| `CODE_VALID_DAYS` | constant | `7` | Validity of a code (7 days). |
| `generate_code` | function | `generate_code(rng=None) -> str` | `CHUB-XXXX-XXXX` from a 32-letter alphabet (40 bits). |
| `normalize` | function | `normalize(text: str) -> str` | Case, whitespace, BOM and CRLF do not matter (G-06): upper-case, no space/zero-width characters. |
| `find_codes` | function | `find_codes(text: str) -> list[str]` | All `CHUB-XXXX-XXXX` codes in a file, after normalisation. |
| `V_OK` | constant | `'verify.ok'` | Result key `verify.ok`. |
| `V_REPO_NOT_FOUND` | constant | `'verify.repo_not_found'` | G-10 params: owner, repo |
| `V_OWNER_MISMATCH` | constant | `'verify.owner_mismatch'` | G-11/GR-17 params: repo_owner, claimed |
| `V_REPO_EMPTY` | constant | `'verify.repo_empty'` | Result key `verify.repo_empty` (G-17). |
| `V_FILE_MISSING` | constant | `'verify.file_missing'` | G-09 params: branch, path |
| `V_FILE_EMPTY` | constant | `'verify.file_empty'` | Result key `verify.file_empty`. |
| `V_FILE_TOO_BIG` | constant | `'verify.file_too_big'` | Result key `verify.file_too_big`. |
| `V_NO_CODE` | constant | `'verify.no_code_in_file'` | file exists but holds no CHUB-… code |
| `V_WRONG_CODE` | constant | `'verify.wrong_code'` | Result key `verify.wrong_code`, with the current code as a parameter (G-07). |
| `V_REPLACED_CODE` | constant | `'verify.replaced_code'` | G-07 (an older code of this subject) params: current |
| `V_EXPIRED` | constant | `'verify.expired'` | Result key `verify.expired` (G-08). |
| `V_NO_ACTIVE_CODE` | constant | `'verify.no_active_code'` | Result key `verify.no_active_code`. |
| `V_GOGS_DOWN` | constant | `'verify.gogs_unreachable'` | Result key `verify.gogs_unreachable` (O-30). |
| `V_TOKEN_BAD` | constant | `'verify.token_rejected'` | Result key `verify.token_rejected` (G-25). |
| `V_FORBIDDEN` | constant | `'verify.bot_forbidden'` | Result key `verify.bot_forbidden` (G-26). |
| `V_NOT_ENTRANT_KIND` | constant | `'verify.owner_kind_mismatch'` | org entered as user (G-04) / user as org (GR-16) |
| `H_WRONG_NAME` | constant | `'hint.wrong_file_name'` | Hint key `hint.wrong_file_name` (parameter: the path found). |
| `H_SUBFOLDER` | constant | `'hint.in_subfolder'` | Hint key `hint.in_subfolder` (parameter: the path). |
| `H_OTHER_BRANCH` | constant | `'hint.on_other_branch'` | Hint key `hint.on_other_branch` (parameter: the branch). |
| `H_PRIVATE_NO_ACCESS` | constant | `'hint.private_needs_bot'` | Hint key `hint.private_needs_bot`: the repository is private and the bot is not a collaborator (G-10). |
| `VerifyResult` | class | `class` | Outcome of the `.verify` check: ok, key, params, hints. Fields: ok, key, params, hints, repo, used_code. |
| `check_verify_file` | function | `check_verify_file(client: GogsClient, owner: str, repo: str, *, expected_code: str, claimed_id: int, old_code…` | Read `<path>` from the default branch of owner/repo and decide (G-06…G-11, GR-17). |

### `hub/fetch.py` {#sec:m-fetch}

Fetches one SHA with dulwich, pre-scans the git pack for bombs, walks the tree, applies the file rules C-18 to C-32, computes the hashes, and builds the snapshot. Also reads the teacher's zip upload with the same rules. The module has 813 lines.

- **Data:** no table is read or written.
- **Default limits:** 200 files, depth 4, path 200 bytes, `miner.py` 256 KB, total and per file `max_model_mb` (default 50 MB), fetch deadline 180 s, history up to 3 times the cap.

@tbl:m-fetch lists the public constants, classes and functions.

Table: Public names of `hub/fetch.py` {#tbl:m-fetch widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `MB` | constant | `1024 * 1024` | One megabyte. |
| `Limits` | class | `class` | Teacher-tunable caps (C-25, C-28, G-29). Methods: max_history_bytes. Fields: max_file_bytes, max_total_bytes, max_files, max_depth, max_path_bytes, max_miner_bytes, history_factor, fetch_deadline_s. |
| `OPTIONAL_EXT` | constant | `{'.md', '.json', '.yaml', '.yml', '.txt', '.labels', '.csv'}` | Extensions allowed as extra files. |
| `IGNORED_NAMES` | constant | `{'.gitignore', '.gitattributes', '.gitkeep', '.editorconfig', '.verify', '.ds_store'}` | File names that are ignored. |
| `IGNORED_PREFIXES` | constant | `('license', 'licence', 'copying')` | LICENSE, LICENSE.txt, COPYING … |
| `BANNED_EXT` | constant | `{'.pt', '.pth', '.bin', '.safetensors', '.ckpt', '.h5', '.keras', '.pb', '.tflite', '.gguf', '.so', '.dll', '…` | Extensions that are rejected. |
| `EXTERNAL_DATA_SUFFIXES` | constant | `('.onnx.data', '.onnx_data', '.onnx.weights', '.onnx.external')` | Suffixes of ONNX external-weight files (rejected). |
| `WINDOWS_RESERVED` | constant | `{'con', 'prn', 'aux', 'nul', *(f'com{i}' for i in range(1, 10)), *(f'lpt{i}' for i in range(1, 10))}` | Names that Windows cannot use as a file name. |
| `LFS_MAGIC` | constant | `b'version https://git-lfs.github.com/spec/v1'` | First bytes of a Git LFS pointer file. |
| `BAD_CHARS` | constant | `set('<>:"\|?*\\')` | Characters not allowed in a file name. |
| `BIDI_CHARS` | constant | `set('\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\u200e\u200f\u061c')` | Bidirectional control characters. |
| `INVISIBLE_CHARS` | constant | `{'\u200b', '\u200c', '\u200d', '\u2060', '\ufeff', '\xad', '\u180e', '\u2028', '\u2029'}` | Zero-width and similar characters. |
| `PRIORITY` | constant | `['symlink', 'submodule', 'lfs', 'bad_name', 'name_clash', 'too_many_files', 'too_deep', 'path_too_long', 'zip…` | Order in which several problems are reported (the first wins). |
| `Problem` | class | `class` | One rule violation: code, path, detail. Fields: code, path, detail. |
| `Rejection` | class | `class` | The reported violation with all problems. Methods: as_dict. Fields: reason_code, detail, path, problems. |
| `Warning_` | class | `class` | A warning that does not reject the commit. Fields: code, detail, path, line. |
| `SnapshotResult` | class | `class` | Outcome of a fetch: files, hashes, snapshot folder, warnings or a rejection. Fields: ok, files, model_hash, content_hash, warnings, rejection, ignored, snapshot_dir, commit_sha, repo, flags, onnx_hashes. |
| `FetchError` | class | `class(Exception)` | Transport/ownership failure (not a file-rule failure). |
| `Entry` | class | `class` | One path of a snapshot candidate, source-agnostic (git tree or zip). Fields: path, kind, read, size. |
| `Checked` | class | `class` | Result of `check_entries`: accepted bytes and warnings, or a rejection. Fields: accepted, warnings, rejection, ignored. |
| `check_entries` | function | `check_entries(entries: Iterable[Entry], limits: Limits \| None=None) -> Checked` | Apply C-18…C-29 to a list of entries and return the accepted bytes, warnings, or a Rejection. |
| `contract_warnings` | function | `contract_warnings(tree: ast.AST) -> list[Warning_]` | C-30: a static look for `class Miner` with `predict_batch(batch_images, offset, n_keypoints)`. |
| `invisible_char_warnings` | function | `invisible_char_warnings(text: str, limit: int=20) -> list[Warning_]` | C-32: bidi controls and zero-width characters, with line numbers, for the validator code view. |
| `sha256` | function | `sha256(b: bytes) -> str` | SHA-256 hex of bytes. |
| `model_hash_of` | function | `model_hash_of(onnx_hashes: Iterable[str]) -> str` | Model hash from the `.onnx` file hashes. |
| `content_hash_of` | function | `content_hash_of(miner_sha: str, model_hash: str) -> str` | Content hash from the `miner.py` hash and the model hash. |
| `hashes_of` | function | `hashes_of(accepted: dict[str, bytes]) -> tuple[list[dict], list[str], str, str]` | Both hashes for a set of accepted files. |
| `finalize` | function | `finalize(checked: Checked, blobs: BlobStore \| None, snapshots_dir: Path \| None, commit_id: int \| str \| None,…` | Accepted files -> BlobStore -> `snapshots_dir/<commit_id>/` (hard links), built beside and renamed in. |
| `materialize` | function | `materialize(accepted: dict[str, bytes], files: list[dict], blobs: BlobStore, snapshots_dir: Path, commit_id:…` | C-34: temp folder, size/hash check, then one rename. |
| `entries_from_tree` | function | `entries_from_tree(repo, tree_sha: bytes, limits: Limits) -> list[Entry]` | Walk a tree object (any depth, bounded by limits) into entries. |
| `snapshot_from_repo` | function | `snapshot_from_repo(repo, commit_sha: str, limits: Limits \| None=None, *, blobs: BlobStore \| None=None, snapsh…` | Rules + storage for a commit that is already in a local dulwich repo (used by tests and by fetch). |
| `PackTooLarge` | class | `class(Exception)` | A git pack is larger than allowed. |
| `scan_pack` | function | `scan_pack(f, *, max_object: int, max_total: int) -> tuple[int, int]` | Walk a git pack stream WITHOUT keeping what it inflates, to refuse bombs before dulwich unpacks them. |
| `git_fetch` | function | `git_fetch(client: gogs_mod.GogsClient, owner: str, repo: str, target, wants: list[str] \| Callable, *, depth:…` | Fetch `wants` (40-hex SHAs, or a callable(refs)->shas) of owner/repo into the dulwich repo `target`. |
| `fetch_snapshot` | function | `fetch_snapshot(client: gogs_mod.GogsClient, owner: str, repo: str, sha: str, *, expected_owner_id: int, expec…` | Fetch exactly `sha` of owner/repo and snapshot it. |
| `ZipRejected` | class | `class(Exception)` | A zip upload is unsafe. |
| `snapshot_from_zip` | function | `snapshot_from_zip(src, limits: Limits \| None=None, *, blobs: BlobStore \| None=None, snapshots_dir: Path \| Non…` | C-39: the teacher's zip upload. |

### `hub/watch.py` {#sec:m-watch}

The repo watch: polls the branch heads of every linked repository, fetches new history into a per-repository bare store, computes model hashes parents-first, and records first-seen rows and the same-poll flag (rules C-35 to C-37 and B-09). The module has 506 lines.

- **Only reads the tables:** `challenges`.
- **Changes the tables (and reads them):** `entrants`, `flags`, `model_first_seen`, `repo_heads`, `watch_polls`.
- **Thread:** one daemon thread; at most 4 repositories at a time; poll every 300 s.

@tbl:m-watch lists the public constants, classes and functions.

Table: Public names of `hub/watch.py` {#tbl:m-watch widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `MAX_CONCURRENT` | constant | `4` | Repositories fetched at the same time (4). |
| `DEFAULT_INTERVAL_S` | constant | `300.0` | Seconds between polls (300). |
| `DEFAULT_JITTER_S` | constant | `20.0` | Random start delay per repository (20 s). |
| `GONE_CHECK_MAX_COMMITS` | constant | `50000` | Largest history checked for vanished SHAs (50,000). |
| `HEALTH_KEY` | constant | `'gogs.health'` | Settings key `gogs.health` that holds the Gogs health shown in the banner. |
| `LinkedRepo` | class | `class` | A watched repository with its entrants. Fields: repo_id, owner_id, owner_name, repo_name, entrants, last_private. |
| `RepoOutcome` | class | `class` | What one repository check found. Fields: repo, observed_at, ok, state, error, info, heads, heads_read, changed, models, reachable, notes, flag_kinds, skipped_fetch. |
| `PollResult` | class | `class` | Counts of one poll. Fields: poll_id, started_at, ok, repos, errors, note, new_models, outcomes. |
| `linked_repos` | function | `linked_repos() -> list[LinkedRepo]` | Distinct repos linked to real entrants (test entries and baselines are ignored, E-10). |
| `onnx_hash_of_tree` | function | `onnx_hash_of_tree(repo, tree_sha: bytes, blob_cache: dict[bytes, str], tree_cache: dict[bytes, str], max_entr…` | Model hash of a tree ('' when it has no usable .onnx). |
| `Watcher` | class | `class` | The poller: `run_forever`, `poll_once`, `prune_stores` and helpers. Methods: next_delay, run_forever, poll_once, prune_stores. |
| `start` | function | `start(stop: threading.Event) -> list[threading.Thread]` | Started by hub/background.py: one daemon thread polling every linked repo (when Gogs is configured). |

### `hub/commits.py` {#sec:m-commits}

Gogs verification (start and check), the commit preconditions, the commit request, the `commit_fetch` job, load test, activation, re-activation, teacher upload, invalidation, "Check repo" (`preflight`) and the Gogs re-link after a reinstall. The module has 598 lines.

- **Only reads the tables:** `challenges`, `images`.
- **Changes the tables (and reads them):** `commits`, `entrants`, `eval_results`, `eval_scores`, `flags`, `groups`, `model_first_seen`, `notifications`, `users`, `verify_codes`.
- **Error codes raised:** `already_active`, `bad_request`, `challenge_ended`, `challenge_not_open`, `commit_in_progress`, `cooldown`, `daily_limit`, `gogs_is_org`, `gogs_is_user`, `gogs_not_configured`, `gogs_not_verified`, `gogs_uid_taken`, `gogs_unreachable`, `gogs_user_not_found`, `group_no_leader`, `leader_only`, `mirror_repo`, `not_found`, `not_in_group`, `org_not_verified`, `org_taken`, `paused_commits_closed`, `reason_required`, `repo_empty`, `repo_not_found`, `repo_owner_changed`, `sha_invalid`, `students_only`, `too_many_failures`, `verify_expired`, `verify_no_code`.

@tbl:m-commits lists the public constants, classes and functions.

Table: Public names of `hub/commits.py` {#tbl:m-commits widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `INFLIGHT` | constant | `('requested', 'fetching', 'checking', 'load_test')` | The four states of a commit that is still being processed. |
| `VERIFY_DAYS` | constant | `7` | Validity of a Gogs verification code (7 days). |
| `client` | function | `client()` | A Gogs client built from the config. |
| `start_link` | function | `start_link(subject_kind: str, subject: dict, url_text: str) -> dict` | Resolve the Gogs owner from a URL and issue a code (G-01…G-06, GR-16). |
| `check_link` | function | `check_link(subject_kind: str, subject: dict) -> dict` | Read `.verify` with the bot and finish the link (G-06…G-11, GR-17). |
| `not_enrolled_error` | function | `not_enrolled_error(ch: dict) -> ApiError` | GR-04: in a group-mode challenge a student without a group is told to ask the teacher. |
| `can_commit` | function | `can_commit(user: dict, ch: dict) -> dict` | C-01 + GR-12: returns the entrant or raises the specific reason. |
| `repo_status` | function | `repo_status(ch: dict, e: dict) -> dict` | Branch heads + visibility check for the commit dialog (C-02, G-17, G-18, G-21). |
| `daily_used` | function | `daily_used(e: dict, ch: dict) -> int` | Counted commits of the entrant today (local day). |
| `request_commit` | function | `request_commit(user: dict, ch: dict, sha: str, idem: str) -> dict` | C-02…C-09, C-41. Returns the commit row (state requested) — the job does the rest. |
| `commit_job` | job handler | `commit_job(payload: dict, job: jobs.Job) -> dict` | Job handler `commit_fetch`: fetch, checks, load test, activation (@sec:st-commit). |
| `load_test` | function | `load_test(ch: dict, snapshot_dir: Path) -> tuple[str, str] \| None` | C-33: init + up to 2 public sample images in the sandbox. |
| `activate` | function | `activate(cid: int, *, counted: bool) -> dict` | Makes a commit active and the previous one superseded; records first-seen when needed. |
| `reactivate` | function | `reactivate(user: dict, ch: dict, old_id: int) -> dict` | C-07: re-activate an earlier snapshot without Gogs. |
| `teacher_upload` | function | `teacher_upload(actor: dict, ch: dict, e: dict, zip_bytes: bytes, reason: str) -> dict` | C-39: teacher uploads a zip for an entrant (Gogs down, etc.). |
| `invalidate` | function | `invalidate(actor: dict, cid: int, reason: str, policy: str) -> dict` | C-40: teacher invalidates a commit; its evals are flagged; policy 'zero' (cheating) or 'exclude'. |
| `relink_all` | function | `relink_all(actor: dict) -> dict` | G-31 "Re-link all": after Gogs was reinstalled every numeric id changed. |
| `preflight` | function | `preflight(user: dict, ch: dict, sha: str) -> int` | 'Check repo': fetch + rules + sandbox on the public sample images; never counted (T-08). |
| `preflight_job` | job handler | `preflight_job(payload: dict, job: jobs.Job) -> dict` | Job handler `preflight`: the "Check repo" run. |

### `hub/jobs.py` {#sec:m-jobs}

The durable job queue: idempotent enqueue, leasing by lane and priority, heartbeat, finish and fail with retry, failure hooks, recovery of expired leases and the worker pool. The module has 210 lines.

- **Changes the tables (and reads them):** `jobs`.

@tbl:m-jobs lists the public constants, classes and functions.

Table: Public names of `hub/jobs.py` {#tbl:m-jobs widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `LEASE_S` | constant | `120` | Lease length (120 s). |
| `HEARTBEAT_S` | constant | `15` | Heartbeat interval (15 s). |
| `JobError` | class | `class(Exception)` | Permanent failure: do not retry. |
| `Job` | class | `class` | A leased job: id, kind, payload, attempt; `heartbeat()` and `cancelled()`. Methods: heartbeat, cancelled. |
| `handler` | function | `handler(kind: str, lane: str='default')` | Decorator that registers a job kind with a lane. |
| `enqueue` | function | `enqueue(kind: str, idem_key: str, payload: dict \| None=None, *, priority: int=50, lane: str \| None=None, max_…` | Insert a job unless one with this idem_key exists; returns the job id either way. |
| `cancel` | function | `cancel(idem_key: str) -> bool` | Cancels queued or running jobs by key. |
| `state_of` | function | `state_of(idem_key: str) -> dict \| None` | Job row by key. |
| `lease` | function | `lease(lanes: tuple[str, ...], worker: str) -> Job \| None` | Atomically take the best queued job in these lanes (priority asc = more urgent, then FIFO). |
| `finish` | function | `finish(job: Job, result: Any=None) -> None` | Marks a job done with a result. |
| `fail` | function | `fail(job: Job, error: str, *, retry: bool) -> None` | Requeues or fails a job; calls the failure hook. |
| `on_final_failure` | function | `on_final_failure(kind: str)` | Register a callback run when a job fails for good (e.g. |
| `recover_expired` | function | `recover_expired() -> int` | Re-queue or fail jobs whose lease expired (worker died). |
| `run_one` | function | `run_one(job: Job) -> None` | Runs a job with a heartbeat thread. |
| `WorkerPool` | class | `class` | N threads per lane group. Methods: start, join. |

### `hub/evals.py` {#sec:m-evals}

Eval cycles: sampling, roster, creation in one transaction, running one result in the sandbox, latency judging, scoring, streak updates, closing an eval, member notifications, re-score and re-judge. The module has 640 lines.

- **Only reads the tables:** `commits`, `entrants`, `images`.
- **Changes the tables (and reads them):** `eval_results`, `eval_scores`, `evals`, `streaks`.

@tbl:m-evals lists the public constants, classes and functions.

Table: Public names of `hub/evals.py` {#tbl:m-evals widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `LANE_PRIORITY` | constant | `{'final': 10, 'live': 30, 'quick': 60}` | Job priority by eval kind (final 10, live 30, quick 60). |
| `GREY_CATEGORIES` | constant | `{'server', 'image_problem', 'init_timeout_mass', 'server_restart', 'excluded_latency', 'excluded', 'scoring_e…` | Categories that make a result GREY. |
| `get_json` | function | `get_json(digest: str \| None) -> Any` | Reads a gzip-JSON blob. |
| `seed_for` | function | `seed_for(ch: dict, kind: str, number: int) -> str` | I-14: HMAC(challenge secret, eval) — stored, unpredictable for students. |
| `gt_images` | function | `gt_images(ch: dict, image_ids: list[int], label_versions: dict) -> list[GtImage]` | GT for scoring in pixel xyxy + class index, from the eval's frozen label versions (hub.gt.store). |
| `sample_live` | function | `sample_live(ch: dict, number: int, seed: str) -> tuple[list[int], str \| None]` | Least-used first with seeded ties, keep the pool's positive/negative ratio (≥ 1 positive, I-08), never two images of one near-duplicate cluster (I-11). |
| `sample_final` | function | `sample_final(ch: dict, seed: str) -> list[int]` | All usable images of the final pool in one seeded order. |
| `create_eval` | function | `create_eval(ch: dict, kind: str, *, slot_utc: str \| None=None, created_by: str='system', only_entrant: int \|…` | Create and enqueue an eval. |
| `score_predictions` | function | `score_predictions(ch: dict, gts: list[GtImage], preds: dict[str, list], cfg: dict) -> dict` | Pillars (0–100) for the preset, then compose → raw/after (M-xx). |
| `run_result` | job handler | `run_result(payload: dict, job: jobs.Job) -> dict` | Job handler `eval_run`: run one result (@sec:alg-outcome). |
| `SERVER_FAULT_CATEGORIES` | constant | `('server', 'server_restart', 'scoring_error')` | GREY categories treated as server faults (retried, F-08). |
| `server_fault_results` | function | `server_fault_results(eval_id: int) -> list[dict]` | F-08: results of an eval that ended GREY with a server-type problem, are not excluded, and whose entrant is still active. |
| `warmup_for` | function | `warmup_for(n: int) -> int` | T-04: the first 3 images warm the model up and are not timed — fewer when an eval has very few images, so latency is always measured (at least 3 timed images when possible). |
| `finish_if_complete` | function | `finish_if_complete(eval_id: int, *, bump: bool=True) -> bool` | Closes an eval when no result is queued or running. |
| `rescore_challenge` | job handler | `rescore_challenge(payload: dict, job: jobs.Job) -> dict` | L-17/L-18/F-18: recompute scores from stored predictions with the current config; no sandbox runs. |
| `rejudge_latency` | function | `rejudge_latency(challenge_id: int) -> dict` | L-19 "Re-judge latency": after the teacher changed latency_ms / latency_q, judge the PAST live evals again from the stored timings (no sandbox run), then rebuild every streak from those verdicts (T-01…T-07 rules). |

### `hub/gallery.py` {#sec:m-gallery}

Marks each box of an image as true positive, false positive or false negative for the gallery (display only; a test checks it against `sn44.analyze`). The module has 46 lines.

- **Data:** no table is read or written.

@tbl:m-gallery lists the public constants, classes and functions.

Table: Public names of `hub/gallery.py` {#tbl:m-gallery widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `mark` | function | `mark(gt: GtImage, preds: list) -> dict` | {"pred": [{x1,y1,x2,y2,cls,conf,tp,iou}], "gt": [{x1,y1,x2,y2,cls,matched}], "tp","fp","fn"} |

### `hub/board.py` {#sec:m-board}

Builds the board snapshot (cards, latency dots, window scores, ranks, tie-break chips, final ranking) and filters it per viewer. The module has 409 lines.

- **Only reads the tables:** `commits`, `entrants`, `eval_results`, `eval_scores`, `evals`, `group_members`, `model_first_seen`, `streaks`, `tiebreak_overrides`.
- **Changes the tables (and reads them):** `board_snapshots`.

@tbl:m-board lists the public constants, classes and functions.

Table: Public names of `hub/board.py` {#tbl:m-board widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `COLUMNS` | constant | `30` | Number of newest evals shown as card columns (30). |
| `PILLAR_LABELS` | constant | `{'map50': 'mAP', 'map50_95': 'mAP50-95', 'fp': 'FP', 'precision': 'P', 'recall': 'R', 'f1': 'F1'}` | Short names of the pillars on cards. |
| `build` | function | `build(cid: int) -> dict` | Computes the full board for a challenge, stores it as a new snapshot version and returns it. |
| `on_eval_finished` | function | `on_eval_finished(challenge_id: int, eval_id: int) -> None` | Hook called by `evals`: rebuilds the board. |
| `get` | function | `get(cid: int, rebuild_if_older_than: float=30.0) -> dict` | Returns the stored snapshot, or builds it when none exists or it is older than 30 s. |
| `view` | function | `view(snap: dict, viewer: dict, ch: dict) -> dict` | Per-viewer filter (S-05, D-09, E-10, E-11). |

### `hub/integrity.py` {#sec:m-integrity}

Flags, mentor comments, audit re-run (compares stored and new predictions; mean IoU at least 0.95 and at least 95 percent matched is "consistent"), tie-break overrides, baselines and pre-labels. The module has 175 lines.

- **Only reads the tables:** `commits`, `eval_results`, `evals`, `images`, `users`.
- **Changes the tables (and reads them):** `baselines`, `comments`, `entrants`, `flags`, `notifications`, `tiebreak_overrides`.
- **Error codes raised:** `bad_request`, `evidence_required`, `message_length`, `not_found`, `reason_required`.

@tbl:m-integrity lists the public constants, classes and functions.

Table: Public names of `hub/integrity.py` {#tbl:m-integrity widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `FLAG_KINDS` | constant | `('copy', 'rule_break', 'suspicious_code', 'nondeterministic', 'label_problem', 'other')` | Kinds of flags people can raise. |
| `raise_flag` | function | `raise_flag(actor: dict, ch: dict, entrant_id: int \| None, kind: str, detail: str, commit_id: int \| None=None)…` | Raises a flag with evidence. |
| `resolve_flag` | function | `resolve_flag(actor: dict, fid: int, decision: str, dismiss: bool) -> None` | Teacher resolves or dismisses a flag. |
| `add_comment` | function | `add_comment(actor: dict, ch: dict, entrant_id: int, body: str, eval_id: int \| None=None, commit_id: int \| Non…` | Adds a mentor note and notifies the members. |
| `set_override` | function | `set_override(actor: dict, ch: dict, a_hash: str, b_hash: str, decision: str, reason: str) -> None` | Stores a "same" or "different" decision for a hash pair. |
| `audit_rerun` | function | `audit_rerun(actor: dict, result_id: int) -> int` | Queues a re-run of a stored result. |
| `register_baseline` | function | `register_baseline(actor: dict, ch: dict, name: str, zip_bytes: bytes) -> dict` | B-13: the teacher uploads a baseline model (zip with miner.py + .onnx); it runs as a shadow entrant. |

## Images and labels {#sec:g-6}

Photos, labels and pools: the ground truth side of the hub.

### `hub/images.py` {#sec:m-images}

Normalizes an upload by running `images_worker.py` in a helper process with a 20 s timeout; pHash helpers and near-duplicate clusters. The module has 132 lines.

- **Data:** no table is read or written.

@tbl:m-images lists the public constants, classes and functions.

Table: Public names of `hub/images.py` {#tbl:m-images widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `WORKER` | constant | `Path(__file__).with_name('images_worker.py')` | Path of the helper script. |
| `TIMEOUT_S` | constant | `20.0` | Time allowed for the helper process (20 s, D-01). |
| `NEAR_DUP_DISTANCE` | constant | `8` | Largest Hamming distance of two near-duplicates (8, D-14). |
| `ImageError` | class | `class(ApiError)` | Upload refused. `code` is a text key (errors.<code>); nothing was stored (D-01). |
| `Normalized` | class | `class` | Result of normalization: JPEG, thumbnails, size, hashes, pHash, warnings. Fields: jpeg, thumb_s, thumb_m, w, h, sha, orig_sha, phash, warnings, exif_orientation, fmt, orig_w, orig_h. |
| `to_signed` | function | `to_signed(u: int) -> int` | Unsigned 64-bit pHash to the signed form SQLite stores. |
| `to_unsigned` | function | `to_unsigned(s: int) -> int` | Back to unsigned. |
| `distance` | function | `distance(a: int, b: int) -> int` | Hamming distance between two pHashes (signed or unsigned both work). |
| `sha256` | function | `sha256(data: bytes) -> str` | SHA-256 hex of bytes. |
| `normalize` | function | `normalize(data: bytes, *, timeout: float=TIMEOUT_S, heif: bool=True, tmp_dir: str \| Path \| None=None) -> Norm…` | Decode and normalize in a helper process. |
| `clusters` | function | `clusters(items: list[tuple[int, int]], threshold: int=NEAR_DUP_DISTANCE) -> list[list[int]]` | Pure helper: group (id, phash) pairs into connected components with Hamming ≤ threshold (D-14). |

### `hub/images_worker.py` {#sec:m-images-worker}

The helper process: magic-byte format check, size limits (100 megapixels, 40 MB, minimum side 32 px, aspect at most 8), first frame, 8-bit sRGB, EXIF once, long side at most 1920 px, JPEG quality 95 without metadata, two WebP thumbnails, 64-bit DCT pHash. Uses only the standard library at import time. The module has 249 lines.

- **Data:** no table is read or written.

@tbl:m-images-worker lists the public constants, classes and functions.

Table: Public names of `hub/images_worker.py` {#tbl:m-images-worker widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `MAX_PIXELS` | constant | `100000000` | Most pixels of an upload (100 megapixels, D-02). |
| `MAX_BYTES` | constant | `40 * 1024 * 1024` | Most bytes of an upload (40 MB, D-02). |
| `MIN_SIDE` | constant | `32` | Shortest allowed side (32 px, D-03). |
| `WARN_SIDE` | constant | `64` | A side below this gives a warning (64 px, D-03). |
| `MAX_ASPECT` | constant | `8.0` | Largest ratio of long to short side (8, D-03). |
| `LONG_SIDE` | constant | `1920` | Long side after normalization (1920 px, D-12). |
| `JPEG_QUALITY` | constant | `95` | JPEG quality of the stored image (95, D-12). |
| `THUMB_SIZES` | constant | `(320, 640)` | Thumbnail sizes (320 and 640). |
| `ORIENT_OPS` | constant | `{2: 'FLIP_LEFT_RIGHT', 3: 'ROTATE_180', 4: 'FLIP_TOP_BOTTOM', 5: 'TRANSPOSE', 6: 'ROTATE_270', 7: 'TRANSVERSE…` | EXIF orientation to PIL operation. |
| `Fail` | class | `class(Exception)` | Decoder refusal with a code. |
| `detect_format` | function | `detect_format(head: bytes) -> str \| None` | Format from magic bytes only; the file name is never trusted (D-01). |
| `hamming` | function | `hamming(a: int, b: int) -> int` | Hamming distance of two hashes. |
| `phash64` | function | `phash64(gray32) -> int` | 64-bit DCT perceptual hash of a 32x32 grayscale array: 2-D DCT-II, keep the 8x8 low frequencies, bit i = coefficient i above the median (DC term excluded from the median). |
| `run` | function | `run(in_path: str, out_dir: str, heif: bool=True) -> dict` | Decodes and writes the outputs. |
| `main` | function | `main(argv: list[str]) -> int` | Command-line entry of the worker. |

### `hub/library.py` {#sec:m-library}

The image library: the folder tree (fixed folders, challenges with pools, the teacher's folders), filtered lists, bulk review, send to pool and delete on top of `gt/store`. The module has 356 lines.

- **Only reads the tables:** `challenge_images`, `challenges`, `contributions`, `images`, `labels`, `users`.
- **Changes the tables (and reads them):** `library_folder_images`, `library_folders`.
- **Error codes raised:** `bad_folder`, `bad_name`, `bad_request`, `bad_split`, `bad_status`, `folder_exists`, `not_found`, `too_many_folders`.

@tbl:m-library lists the public constants, classes and functions.

Table: Public names of `hub/library.py` {#tbl:m-library widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `MAX_FOLDERS` | constant | `200` | Most teacher folders (200, D-50). |
| `MAX_NAME` | constant | `60` | Longest folder name (60). |
| `MAX_BULK` | constant | `5000` | Most image ids in one bulk request (5000). |
| `HIDDEN` | constant | `('purged', 'retired', 'rejected', 'quarantine')` | Image states that do not appear in the library lists (D-49). |
| `LABEL_STATES` | constant | `('not_labeled', 'needs_review', 'reviewed')` | The three label states of a list filter: `not_labeled`, `needs_review`, `reviewed` (D-54). |
| `ID_CAP` | constant | `20000` | ids returned for the labeling sequence |
| `LSTATE` | constant | `"(CASE WHEN l.id IS NULL OR l.author_kind='model' THEN 'not_labeled' WHEN l.status IN ('reviewed','frozen') T…` | SQL expression that computes the label state of an image. |
| `clean_folder_name` | function | `clean_folder_name(name) -> str` | D-50: trimmed, printable, 1..60 characters. |
| `create_folder` | function | `create_folder(name, actor: dict) -> dict` | New folder. |
| `rename_folder` | function | `rename_folder(folder_id: int, name, actor: dict) -> dict` | Rename. |
| `delete_folder` | function | `delete_folder(folder_id: int, actor: dict) -> dict` | D-52: only the membership goes; the images stay. |
| `add_to_folder` | function | `add_to_folder(folder_id: int, image_ids, actor: dict) -> dict` | Adds images. |
| `remove_from_folder` | function | `remove_from_folder(folder_id: int, image_ids, actor: dict) -> dict` | Removes images. |
| `move_to_folder` | function | `move_to_folder(to_id: int, image_ids, actor: dict, from_id: int \| None=None) -> dict` | D-53: add to the target, then drop from the source folder (when the move started in a folder). |
| `parse_folder` | function | `parse_folder(folder: str) -> dict` | 'f:3' -> {kind:'folder', folder_id:3}; unknown or malformed -> 404/400 (D-51). |
| `folders` | function | `folders() -> list[dict]` | The folder tree for the left column: fixed folders, each challenge with its three pools, then the teacher's own. |
| `counts` | function | `counts(f: dict, q: str='') -> dict` | Images per label status in a folder (ignores the status filter, honours the search). |
| `list_ids` | function | `list_ids(folder: str, status: str \| None=None, q: str='') -> dict` | Every id of a filtered folder in display order: the sequence of the labeling window. |
| `list_images` | function | `list_images(folder: str, *, status: str \| None=None, q: str='', offset: int=0, limit: int=60, actor: dict \| N…` | One page of a folder with counts. |
| `mark_reviewed` | function | `mark_reviewed(image_ids, actor: dict) -> dict` | D-55: review the newest version of each image that has a person or import version. |
| `send_to_pool` | function | `send_to_pool(slug: str, split: str, image_ids, actor: dict, *, with_cluster=False, override_reason='', ack_ne…` | D-56: the store's own guarded assignment (all or nothing). |
| `remove_from_pool` | function | `remove_from_pool(slug: str, image_ids, actor: dict, split: str \| None=None) -> dict` | Takes images out of a pool. |
| `delete_images` | function | `delete_images(blobs, image_ids, actor: dict, reason: str='') -> dict` | D-57: D-33 per image; one failure never blocks the others. |

### `hub/gt/store.py` {#sec:m-gt-store}

The ground-truth store: ingest, clusters, image lifecycle, label versions (save, review, revert, transform, pre-label), pools and their guards, frozen versions, reveal, usable pool, pool warnings, deletion and purge. The module has 969 lines.

- **Only reads the tables:** `challenges`, `contributions`, `entrants`, `evals`, `group_members`, `users`.
- **Changes the tables (and reads them):** `challenge_images`, `images`, `labels`, `notifications`.
- **Error codes raised:** `bad_action`, `bad_boxes`, `bad_request`, `bad_split`, `bad_tags`, `bad_transition`, `final_locked`, `image_not_editable`, `no_labels`, `no_reviewed_label`, `not_found`, `pool_guard`, `prelabel_not_reviewable`, `reason_required`, `stale_base`, `still_referenced`.

@tbl:m-gt-store lists the public constants, classes and functions.

Table: Public names of `hub/gt/store.py` {#tbl:m-gt-store widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `SPLITS` | constant | `('sample', 'live', 'final')` | The three pools. |
| `USABLE_LABEL` | constant | `('reviewed', 'frozen')` | Label states an eval may use: reviewed, frozen. |
| `EDITABLE` | constant | `('inbox', 'labeling', 'review', 'accepted')` | Image states in which labels can change. |
| `LOCKED_STATES` | constant | `('ending', 'final_running', 'final_review', 'finalized', 'archived')` | Challenge states in which the final pool is locked. |
| `QUARANTINE_DAYS` | constant | `30` | Days an image stays in quarantine before it is purged (30, V-11). |
| `SAMPLE_DEFAULT` | constant | `10` | plan §3 item 11 |
| `FINAL_WARN_BELOW` | constant | `150` | A final pool with fewer images gets a warning (150, L-01). |
| `LIVE_WARN_FACTOR` | constant | `5` | A live pool smaller than this times N gets a warning (5, L-01). |
| `now` | function | `now() -> str` | Current time as ISO text. |
| `clean_name` | function | `clean_name(name: str) -> str` | Display name of an upload: no path, no control characters, ≤ 200 chars. |
| `notify` | function | `notify(user_id: int, kind: str, payload: dict, coalesce_key: str \| None=None) -> None` | Plain notification row (rendered elsewhere). |
| `notify_teachers` | function | `notify_teachers(kind: str, payload: dict, coalesce_key: str \| None=None) -> None` | Notification to every teacher (coalesced). |
| `Ingest` | class | `class` | Result of storing an upload: row, new or duplicate, near duplicates. Fields: image_id, created, duplicate_of, warnings, exif_orientation, near, w, h, revived. |
| `get_image_row` | function | `get_image_row(image_id: int, include_purged: bool=False) -> dict` | Image row by id. |
| `ingest_image` | function | `ingest_image(blobs: BlobStore, data: bytes, *, source: str, actor_id: int \| None=None, contributor_id: int \|…` | Normalize and store one upload. |
| `cluster_mates` | function | `cluster_mates(image_id: int) -> list[int]` | Other images of the same cluster. |
| `public_image` | function | `public_image(row: dict, *, detail: bool=False) -> dict` | Teacher view of an image row (ids are internal; students never get these, D-47). |
| `list_images` | function | `list_images(*, status: str \| None=None, source: str \| None=None, q: str='', tag: str='', challenge_id: int \|…` | Filtered image list. |
| `update_meta` | function | `update_meta(image_id: int, *, tags: list \| None=None, note: str \| None=None) -> dict` | Tags and note. |
| `add_image_warning` | function | `add_image_warning(image_id: int, warning: dict) -> None` | Adds an ingest warning. |
| `drop_image_warning` | function | `drop_image_warning(image_id: int, code: str) -> None` | Removes one. |
| `referenced` | function | `referenced(image_id: int) -> bool` | D-33: an image is kept while any eval (or a used pool row) refers to it. |
| `final_locked` | function | `final_locked(challenge_id: int) -> bool` | D-34: the final pool is locked once the challenge has ended (end time passed, or past the open states). |
| `set_status` | function | `set_status(image_id: int, action: str, actor: dict \| None, reason: str='') -> dict` | Move an image along its lifecycle with guards. |
| `delete_image` | function | `delete_image(blobs: BlobStore, image_id: int, actor: dict \| None, reason: str='') -> str` | D-33: retired while referenced, purged when not. |
| `purge` | function | `purge(blobs: BlobStore, image_id: int, actor: dict \| None, reason: str='') -> None` | Remove the bytes and labels; keep the row (provenance, unique sha). |
| `purge_expired` | function | `purge_expired(blobs: BlobStore) -> dict` | V-11 housekeeping: quarantined for 30 days → purged (unless an eval still refers to it). |
| `class_keys` | function | `class_keys(challenge_id: int) -> list[str]` | Class keys of a challenge in order. |
| `get_labels` | function | `get_labels(image_id: int) -> dict` | Label versions of an image. |
| `save_labels` | function | `save_labels(image_id: int, raw_boxes, *, actor: dict \| None, base_version: int \| None, challenge_id: int \| No…` | Save a new label version. |
| `save_prelabel` | function | `save_prelabel(image_id: int, raw_boxes, *, challenge_id: int \| None=None) -> dict \| None` | D-42: a model's pre-label is version 0, author_kind 'model'; it never counts as reviewed. |
| `add_import_labels` | function | `add_import_labels(image_id: int, boxes_: list[dict], *, actor: dict \| None, problems: list \| None=None, warni…` | Labels that arrive with an upload (YOLO zip D-22/D-23, validator contribution V-03): version 1, author_kind 'import', never reviewed automatically. |
| `review_labels` | function | `review_labels(image_id: int, version: int, *, actor: dict \| None, unfreeze_reason: str='') -> dict` | A person confirms the head version. |
| `revert_labels` | function | `revert_labels(image_id: int, to_version: int, *, actor: dict \| None, base_version: int \| None, unfreeze_reaso…` | D-37: undo after saving = a NEW version that copies an older one. |
| `transform_labels` | function | `transform_labels(image_id: int, op: str, *, actor: dict \| None, base_version: int \| None, unfreeze_reason: st…` | The "flip" option of the import report (D-10): rotate/flip the head boxes into a new version. |
| `label_versions_for` | function | `label_versions_for(challenge_id: int, image_ids: list[int]) -> dict[int, int]` | Latest *reviewed* version per image — what an eval freezes (D-39, I-13). |
| `freeze_versions` | function | `freeze_versions(label_versions: dict) -> None` | Mark the versions an eval froze (I-13); called in the eval-creation transaction. |
| `EvalGt` | class | `class` | Ground truth of one image for scoring (`as_gt_image`). Methods: as_gt_image. Fields: w, h, boxes, warnings. |
| `eval_gt` | function | `eval_gt(challenge_id: int, image_ids: list[int], label_versions: dict) -> dict[int, EvalGt]` | GT for scoring from frozen label versions: pixel xyxy + class index of this challenge (D-46). |
| `class_usage` | function | `class_usage(challenge_id: int) -> dict[str, int]` | D-45: how many reviewed boxes use each class key in this challenge's pools; deleting a used class is blocked by the challenge module when the count is > 0. |
| `mark_used` | function | `mark_used(challenge_id: int, image_ids: list[int]) -> None` | Call in the eval-creation transaction: the images are now burned for the final pool (I-07). |
| `bump_uses` | function | `bump_uses(challenge_id: int, image_ids: list[int]) -> None` | I-16: only evals that end done/partial count. |
| `reveal` | function | `reveal(image_ids: list[int]) -> None` | Monotonic: set once, never cleared (plan: revealed images can never enter a later final pool). |
| `publish_sample` | function | `publish_sample(challenge_id: int) -> None` | Scheduler calls this when the sample set becomes public (challenge opens): those images are revealed. |
| `participants` | function | `participants(challenge_id: int) -> set[int]` | Users who compete in the challenge, directly or through a group (V-08). |
| `contributors_of` | function | `contributors_of(image_id: int) -> set[int]` | Who contributed an image. |
| `conflicted` | function | `conflicted(challenge_id: int, image_ids: list[int]) -> set[int]` | V-08: images whose contributor competes in this challenge are excluded from it, whatever the split. |
| `assign_pool` | function | `assign_pool(challenge_id: int, image_ids: list[int], split: str, actor: dict \| None, *, with_cluster: bool=Fa…` | Put accepted images into a pool. |
| `remove_from_pool` | function | `remove_from_pool(challenge_id: int, image_ids: list[int], actor: dict \| None) -> dict` | Soft remove (I-03: past evals keep the image). |
| `usable_pool` | function | `usable_pool(challenge_id: int, split: str) -> list[dict]` | Images an eval may use: in the pool, accepted, with a reviewed label, and not excluded by V-08. |
| `pool_size_check` | function | `pool_size_check(usable: int, n: int) -> dict` | I-01 / D-35: use all if usable ≥ max(10, N/2) and show "n/N"; otherwise the slot is skipped (pool small). |
| `pick_for_eval` | function | `pick_for_eval(challenge_id: int, split: str, n: int, seed: str \| bytes) -> list[int]` | Choose images for one eval: least-used first (I-02), at most one image per near-duplicate cluster (I-11), the pool's positive/negative ratio kept with at least one positive (I-08), then one seeded order (I-15). |
| `pool_summary` | function | `pool_summary(challenge_id: int, n: int \| None=None) -> dict` | Counts per pool and class. |
| `pool_warnings` | function | `pool_warnings(challenge_id: int, n: int \| None=None, *, sample_size: int \| None=None) -> list[dict]` | Pool size and quality warnings the scheduler and the control panel can show (D-35, L-01, I-01, I-10, I-12, F-20). |
| `storage_stats` | function | `storage_stats(cfg, blobs: BlobStore) -> dict` | D-48: disk and blob usage; warns at 80% disk. |
| `clean_tmp` | function | `clean_tmp(tmp_dir: str \| Path, older_than_s: float=3600, keep: Iterable[str]=()) -> int` | D-31: remove abandoned upload files (names starting with 'up-') older than an hour. |

### `hub/gt/yolo_io.py` {#sec:m-gt-yolo-io}

YOLO label parsing, the two-phase zip import (`analyze_zip`, `start_import`, `commit`, resumable) and the streamed export. The module has 875 lines.

- **Only reads the tables:** `challenge_images`, `challenges`, `images`, `labels`.
- **Changes the tables (and reads them):** `gt_imports`.
- **Error codes raised:** `bad_mapping`, `bad_split`, `bad_transition`, `bad_version`, `blob_missing`, `import_running`, `import_zip_missing`, `mapping_incomplete`, `mapping_required`, `member_too_large`, `not_found`.
- **Zip limits:** 50,000 entries, 4 GB unpacked, ratio 100 for entries over 1 KB, label file 2 MB.

@tbl:m-gt-yolo-io lists the public constants, classes and functions.

Table: Public names of `hub/gt/yolo_io.py` {#tbl:m-gt-yolo-io widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `MAX_ENTRIES` | constant | `50000` | Most entries in a zip (50,000, D-17). |
| `MAX_TOTAL` | constant | `4 << 30` | Most unpacked bytes of a zip (4 GB, D-17). |
| `MAX_RATIO` | constant | `100` | Highest compression ratio of an entry over 1 KB (100, D-17). |
| `RATIO_MIN_SIZE` | constant | `1024` | tiny members can have silly ratios; bombs are big |
| `MAX_LABEL_BYTES` | constant | `2 << 20` | Largest label file (2 MB). |
| `MAX_IMAGE_BYTES` | constant | `images.MAX_BYTES` | Largest image in a zip. |
| `IMAGE_EXT` | constant | `{'.jpg', '.jpeg', '.jpe', '.png', '.bmp', '.gif', '.webp', '.tif', '.tiff', '.heic', '.heif', '.avif'}` | Image file extensions read from a zip. |
| `YAML_NAMES` | constant | `{'data.yaml', 'data.yml', 'dataset.yaml', 'dataset.yml'}` | Names of class-list YAML files. |
| `CLASS_FILES` | constant | `{'classes.txt', 'obj.names', 'names.txt', 'classes.names'}` | Names of class-list text files. |
| `JUNK_NAMES` | constant | `{'.ds_store', 'thumbs.db', 'desktop.ini'}` | Files ignored (`.DS_Store` and so on). |
| `SUBSETS` | constant | `{'train': 'train', 'training': 'train', 'val': 'val', 'valid': 'val', 'validation': 'val', 'test': 'test'}` | Folder names that tag train, val or test. |
| `LIST_CAP` | constant | `100` | Longest list in a report (100). |
| `ZipRefused` | class | `class(ApiError)` | The whole import stops and nothing is committed (D-17). |
| `LabelParse` | class | `class` | Result of parsing one label file: boxes, problems, warnings. Methods: needs_review, empty. Fields: boxes, problems, warnings, lines. |
| `CLIP_TOL` | constant | `0.01` | A label box that exceeds the image by less than this fraction is clipped, not refused (0.01, D-26). |
| `decode_label_bytes` | function | `decode_label_bytes(b: bytes) -> str` | BOM and CRLF are accepted (D-28); odd encodings fall back to latin-1 (digits are ASCII anyway). |
| `parse_label_text` | function | `parse_label_text(text: str, *, valid_ids: set[int] \| None=None, size: tuple[int, int] \| None=None) -> LabelPa…` | Parse one YOLO label file (D-22…D-28). |
| `parse_yaml_names` | function | `parse_yaml_names(text: str) -> list[str] \| None` | The `names:` entry of a YOLO data.yaml, without a YAML library (list, dict and block forms). |
| `propose_mapping` | function | `propose_mapping(source_names: list[str] \| None, used: dict[int, int], classes: list[dict]) -> dict[int, str \|…` | D-29: map source class ids to challenge class keys by name (case-insensitive, `_`/`-` ignored). |
| `normalize_mapping` | function | `normalize_mapping(mapping, classes: list[dict]) -> dict[int, str \| None]` | Accept {"0": "apple", "1": null} or ["apple", null, …]; keys must be class keys of the challenge. |
| `Entry` | class | `class` | One zip member (path parts, size, index). Methods: dir, base, stem, ext. Fields: idx, name, key, size, kind, info. |
| `decode_name` | function | `decode_name(info: zipfile.ZipInfo) -> str` | D-20: UTF-8 flag → as is. |
| `safe_name` | function | `safe_name(name: str) -> tuple[str \| None, str \| None]` | (clean name, None) or (None, reason). |
| `open_zip` | function | `open_zip(path: str \| Path) -> zipfile.ZipFile` | Opens a zip file safely. |
| `guard_zip` | function | `guard_zip(zf: zipfile.ZipFile) -> list[zipfile.ZipInfo]` | D-17: whole-zip refusals before reading any content. |
| `scan` | function | `scan(zf: zipfile.ZipFile) -> tuple[list[Entry], list[dict], int]` | Entries worth looking at, skipped entries with reasons (D-16), and the number of ignored junk files (D-19). |
| `read_member` | function | `read_member(zf: zipfile.ZipFile, e: Entry, cap: int) -> bytes` | Read one entry by index into memory with a hard cap; CRC and format errors stop the import (D-17). |
| `hash_member` | function | `hash_member(zf: zipfile.ZipFile, e: Entry) -> str` | Stream an entry through sha256 (CRC is verified at its end); never holds more than one chunk. |
| `subset_tag` | function | `subset_tag(e: Entry) -> str \| None` | Train, val or test tag of an entry. |
| `pair_entries` | function | `pair_entries(entries: list[Entry]) -> dict` | D-18: pair images with labels by `images/ ↔ labels/` substitution, else the same folder and stem, else a stem that is unique in the whole zip. |
| `read_names` | function | `read_names(zf: zipfile.ZipFile, entries: list[Entry]) -> tuple[str \| None, list[str] \| None]` | Class names from data.yaml (preferred) or classes.txt; the shallowest file wins. |
| `analyze_zip` | function | `analyze_zip(path: str \| Path, classes: list[dict] \| None=None) -> dict` | Phase 1 (D-29). Reads every member once (CRC check, content hashes for D-15) and builds the report. |
| `imports_dir` | function | `imports_dir(cfg) -> Path` | Folder that keeps zips during an import. |
| `get_import` | function | `get_import(import_id: int) -> dict` | Import row as the API shows it. |
| `start_import` | function | `start_import(cfg, tmp_zip: str \| Path, sha: str, *, name: str, challenge_id: int \| None, actor: dict \| None)…` | Phase 1 entry point. `tmp_zip` is the uploaded file (already streamed to data/tmp, D-31); it is moved into data/tmp/imports/<sha>.zip. |
| `cancel_import` | function | `cancel_import(cfg, import_id: int) -> None` | Cancels an import. |
| `stuck_imports` | function | `stuck_imports() -> list[int]` | Imports that were `committing` when the process stopped (D-30); the job runner calls commit() again. |
| `prepare_commit` | function | `prepare_commit(import_id: int, mapping) -> dict` | Validate the mapping and mark the import `committing` (the API calls this synchronously, then runs `run_commit` in the background so a bad mapping is reported to the teacher at once). |
| `commit` | function | `commit(import_id: int, mapping, *, cfg, blobs: BlobStore, actor: dict \| None, fail_after: int \| None=None) ->…` | prepare + run in the calling thread. |
| `run_commit` | function | `run_commit(import_id: int, ctx: dict, *, cfg, blobs: BlobStore, actor: dict \| None, fail_after: int \| None=No…` | Phase 2: ingest images and labels. |
| `export_plan` | function | `export_plan(challenge_id: int, split: str, version, blobs: BlobStore \| None=None) -> tuple[list[tuple[int, in…` | Which (image, label version) pairs an export contains. |
| `export_stream` | function | `export_stream(challenge_id: int, split: str, version, blobs: BlobStore, plan: list[tuple[int, int]]) -> Itera…` | Streaming YOLO zip (D-32). |

### `hub/gt/boxes.py` {#sec:m-gt-boxes}

Box geometry for labels: cleaning, QA warnings, hard checks at review and dihedral transforms. The module has 131 lines.

- **Data:** no table is read or written.
- **Error codes raised:** `bad_box`, `bad_boxes`, `bad_op`, `too_many_boxes`, `unknown_class`.

@tbl:m-gt-boxes lists the public constants, classes and functions.

Table: Public names of `hub/gt/boxes.py` {#tbl:m-gt-boxes widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `MAX_BOXES` | constant | `1000` | Most boxes on one image (1000). |
| `MIN_PX` | constant | `2` | D-27, I-18: smaller than this is not a usable box |
| `TINY_PX` | constant | `8` | D-44: QA warning below this |
| `DUP_IOU` | constant | `0.9` | IoU above which two boxes of one class are reported as duplicates (0.9, D-44). |
| `iou` | function | `iou(a: dict, b: dict) -> float` | IoU of two boxes in fractions. |
| `clean_boxes` | function | `clean_boxes(raw: Any, key_ok=None) -> tuple[list[dict], list[dict]]` | Validate and clean boxes sent by a person or a parser. |
| `qa_warnings` | function | `qa_warnings(boxes: list[dict], w: int, h: int) -> list[dict]` | D-44: duplicates, tiny boxes, boxes that cannot be scored. |
| `bad_indices` | function | `bad_indices(boxes: list[dict], w: int, h: int) -> list[int]` | I-18: boxes that must block review (not finite, outside [0,1], empty, under 2 px). |
| `EXIF_OP` | constant | `{2: 'flip_h', 3: 'rot180', 4: 'flip_v', 5: 'transpose', 6: 'rot90', 7: 'transverse', 8: 'rot270'}` | EXIF orientation number to flip or rotate operation. |
| `OPS` | constant | `tuple(_OPS) + ('exif',)` | Names of the label transforms. |
| `transform` | function | `transform(boxes: list[dict], op: str, exif_orientation: int=1) -> list[dict]` | Flips or rotates boxes (the dihedral operations). |

### `hub/gt/contrib.py` {#sec:m-gt-contrib}

Validator contributions: limits (200 per day, 1000 pending), submit, withdraw, inbox, decisions, optional labels. The module has 223 lines.

- **Only reads the tables:** `challenges`, `users`.
- **Changes the tables (and reads them):** `contributions`, `images`.
- **Error codes raised:** `bad_action`, `consent_required`, `image_too_large`, `labels_exist`, `labels_need_challenge`, `not_found`, `not_pending`, `rate_limited`, `reason_required`, `too_many_pending`.

@tbl:m-gt-contrib lists the public constants, classes and functions.

Table: Public names of `hub/gt/contrib.py` {#tbl:m-gt-contrib widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `PER_DAY` | constant | `200` | Contributions per validator per rolling day (200, V-01). |
| `MAX_FILE` | constant | `40 * 1024 * 1024` | Largest contribution (40 MB). |
| `MAX_PENDING` | constant | `1000` | Most pending contributions per validator (1000). |
| `visible_state` | function | `visible_state(row) -> dict` | What the contributor may see (V-05, V-06). |
| `check_limits` | function | `check_limits(user_id: int, n: int=1) -> None` | V-01: 200 per rolling day, 1000 pending. |
| `submit` | function | `submit(blobs: BlobStore, user: dict, data: bytes, *, name: str, consent: bool, note: str='', challenge_id: in…` | One image from a validator. |
| `list_own` | function | `list_own(user_id: int, limit: int=200, offset: int=0) -> list[dict]` | The contributor's own list with what they may see. |
| `withdraw` | function | `withdraw(blobs: BlobStore, user: dict, contribution_id: int) -> dict` | V-14: only while pending. |
| `list_inbox` | function | `list_inbox(state: str='pending', limit: int=100, offset: int=0) -> tuple[list[dict], int]` | The teacher's inbox. |
| `decide` | function | `decide(blobs: BlobStore, actor: dict, ids: list[int], action: str, reason: str='') -> dict` | V-04: accept / reject (reason required) / quarantine (V-11). |
| `add_labels` | function | `add_labels(user: dict, contribution_id: int, label_text: str) -> dict` | V-03: optional YOLO labels for a pending contribution, parsed by the same parser as the zip import. |

## Chat {#sec:g-7}

The built-in channel and the notifications.

### `hub/channel.py` {#sec:m-channel}

Channels, messages, photos, mentions, emoji reactions, read state, search, moderation (pin, mute, lock, slow mode, delete), the system messages of challenge transitions, and the poll. The module has 1058 lines.

- **Only reads the tables:** `board_snapshots`, `challenges`, `entrants`, `group_members`, `groups`, `users`.
- **Changes the tables (and reads them):** `channel_events`, `channels`, `mentions`, `message_attachments`, `message_history`, `messages`, `mutes`, `reactions`, `read_state`, `settings`.
- **Error codes raised:** `attachment_invalid`, `bad_request`, `cannot_mute_teacher`, `channel_frozen`, `client_msg_id_reused`, `duplicate_message`, `edit_window`, `flood`, `forbidden`, `message_deleted`, `message_empty`, `message_length`, `muted`, `photo_too_large`, `pin_limit`, `reaction_invalid`, `reaction_limit`, `reply_invalid`, `search_query`, `search_rate`, `slow_mode`, `too_many_photos`, `user_not_found`.
- **Limits:** message 4000 characters, edit within 15 min, 50 pins, 4 photos of 10 MB per message, 20 different emoji per message, search text 2 to 100 characters.

@tbl:m-channel lists the public constants, classes and functions.

Table: Public names of `hub/channel.py` {#tbl:m-channel widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `MAX_REACTION_KINDS` | constant | `20` | H-13 (distinct emoji per message) |
| `MAX_PHOTO_BYTES` | constant | `10 * 1024 * 1024` | Largest chat photo (10 MB, H-28). |
| `MAX_PHOTOS` | constant | `4` | Photos per message (4, H-29). |
| `UPLOAD_LIMIT` | constant | `(10, 60)` | H-30 (uploads per user per window s) |
| `PENDING_KEEP_S` | constant | `24 * 3600` | How long an unsent photo waits in the composer (one day, H-33). |
| `SEARCH_PAGE` | constant | `25` | Search results per page (25, H-34). |
| `SEARCH_LEN` | constant | `(2, 100)` | H-34 (query length after trim) |
| `SEARCH_LIMIT` | constant | `(30, 60)` | H-34 (searches per user per window s) |
| `MAX_LEN` | constant | `4000` | Longest message (4000 characters, H-04). |
| `EDIT_WINDOW_S` | constant | `15 * 60` | How long an author may edit (15 minutes, H-09). |
| `MAX_PINS` | constant | `50` | Pins per channel (50, H-12). |
| `MAX_USER_MENTIONS` | constant | `20` | Named mentions per message (20, H-07). |
| `PAGE` | constant | `50` | Messages per history page (50, H-27). |
| `BROADCAST` | constant | `('everyone', 'students', 'validators')` | Group mentions: `@everyone`, `@students`, `@validators` (H-06). |
| `STUDENT_OPEN` | constant | `('open', 'paused', 'ending', 'final_running', 'final_review')` | Challenge states in which a student may use the challenge channel. |
| `MUTE_SECONDS` | constant | `{'10m': 600, '1h': 3600, '1d': 86400, 'until_lifted': None}` | Mute durations: 10 min, 1 h, 1 day, or until lifted (H-25). |
| `EVENTS_KEEP` | constant | `20000` | How many rows of `channel_events` are kept (20,000). |
| `sanitize` | function | `sanitize(text: Any) -> str` | NFC, strip bidi/zero-width/control characters, trim (H-03). |
| `parse_mention_tokens` | function | `parse_mention_tokens(text: str) -> list[str]` | Finds `@name` tokens in a text. |
| `normalize_reaction` | function | `normalize_reaction(kind: Any) -> str` | A reaction is one emoji (a single grapheme: a symbol, a skin tone, a ZWJ family, a flag, a keycap). |
| `ensure_global` | function | `ensure_global() -> None` | #announcements and #general are created on demand (once). |
| `announcements_channel_id` | function | `announcements_channel_id() -> int` | Id of `#announcements` (created on demand). |
| `general_channel_id` | function | `general_channel_id() -> int` | Id of `#general`. |
| `get` | function | `get(cid: int) -> dict \| None` | Channel row by id. |
| `challenge_channel_id` | function | `challenge_channel_id(challenge_id: int) -> int \| None` | Channel of a challenge. |
| `frozen` | function | `frozen(ch: dict) -> bool` | Archived = frozen for everybody (H-12, H-23). |
| `readable_channels` | function | `readable_channels(user: dict) -> list[dict]` | Channels a user may read (one access query). |
| `readable` | function | `readable(user: dict, cid: int) -> dict \| None` | The channel row if `user` may read it, else None (callers answer 404, S-05). |
| `can_read` | function | `can_read(user: dict, channel: dict) -> bool` | True if the user may read the channel. |
| `post_block_reason` | function | `post_block_reason(user: dict, ch: dict) -> str \| None` | Why `user` may not post in a channel they can read (None = may post). |
| `can_post` | function | `can_post(user: dict, channel: dict) -> bool` | True if the user may post. |
| `reader_ids` | function | `reader_ids(ch: dict) -> list[tuple[int, str]]` | (user id, role) of every active user who can read the channel — used to expand @everyone etc. |
| `active_mute` | function | `active_mute(uid: int, cid: int) -> dict \| None` | The active mute of a user in a channel, if any. |
| `post_message` | function | `post_message(user: dict, cid: int, text: Any, *, reply_to: Any=None, client_msg_id: Any=None, attachments: An…` | Returns (raw message row as dict, duplicate?). |
| `post_system` | function | `post_system(channel_id: int, text_key: str, params: dict \| None=None) -> dict` | System message (author NULL). |
| `post_system_or_user` | function | `post_system_or_user(actor: dict \| None, channel_id: int, text: str) -> dict` | Announcements from the composer (H-19): a user post by `actor` (no flood limits), or a system text. |
| `edit_message` | function | `edit_message(user: dict, mid: int, text: Any) -> dict` | Edits a message (author, within 15 min); keeps the old text in the history. |
| `delete_message` | function | `delete_message(user: dict, mid: int, reason: str='', ip: str='', request_id: str \| None=None) -> dict` | Author: tombstone. Teacher on someone else's message: 'removed by teacher', content kept in the audit (H-10). |
| `history` | function | `history(mid: int) -> list[dict]` | Edit/delete history for the teacher (H-09). |
| `set_pin` | function | `set_pin(user: dict, mid: int, pinned: bool, ip: str='', request_id: str \| None=None) -> dict` | Pins or unpins (at most 50 per channel). |
| `toggle_reaction` | function | `toggle_reaction(user: dict, mid: int, kind: Any) -> tuple[bool, dict]` | Returns (now_on, reaction summary for the message). |
| `upload_photo` | function | `upload_photo(user: dict, cid: int, data: bytes, blobs) -> dict` | Normalize one uploaded photo and keep it waiting for the next message (H-28). |
| `purge_pending_photos` | function | `purge_pending_photos(uid: int \| None=None) -> int` | Photos never sent with a message vanish after a day (rows only, H-33). |
| `attachment_blob` | function | `attachment_blob(user: dict, aid: int, kind: str) -> tuple[str, str]` | (blob digest, content type) when `user` may see this photo, else raises 404 (H-31, S-05). |
| `members` | function | `members(user: dict, cid: int) -> list[dict]` | People who can read the channel, for the right-hand list (H-32). |
| `search` | function | `search(user: dict, q: Any, *, channel_id: int \| None=None, from_id: int \| None=None, has_photo: bool=False, b…` | Search messages of the channels `user` may read now (H-34). |
| `mark_read` | function | `mark_read(user: dict, cid: int, last_id: int \| None) -> dict` | Server keeps max(last_read_id); it never goes back (H-14). |
| `unread_counts` | function | `unread_counts(user: dict, channel_ids: list[int]) -> tuple[dict[int, int], dict[int, int]]` | Unread (capped at 100) and mention counts per channel. |
| `users_for` | function | `users_for(ids: set[int]) -> dict[int, dict]` | Public data of the users in a set of messages. |
| `render` | function | `render(rows: list[dict], viewer: dict) -> tuple[list[dict], dict[int, dict]]` | Message rows → API messages (+ the author map). |
| `channel_public` | function | `channel_public(user: dict, ch: dict, unread: dict, mentions: dict) -> dict` | A channel as the API shows it (name, flags, unread, mentions). |
| `list_channels` | function | `list_channels(user: dict) -> list[dict]` | All channels of a user with counts. |
| `page` | function | `page(user: dict, cid: int, *, before: int \| None=None, after: int \| None=None, around: int \| None=None, limit…` | History paged by id, 50 per page, with a jump-to-message mode (H-27). |
| `pins` | function | `pins(user: dict, cid: int) -> dict` | Pinned messages of a channel. |
| `mute_user` | function | `mute_user(actor: dict, cid: int, user_id: int, duration: str, *, scope: str='channel', reason: str='', ip: st…` | Mutes a user for 10 min, 1 h, 1 day or until lifted. |
| `list_mutes` | function | `list_mutes(cid: int) -> list[dict]` | Mutes of a channel. |
| `set_locked` | function | `set_locked(actor: dict, cid: int, locked: bool, *, ip: str='', request_id: str \| None=None) -> dict` | Locks or unlocks (teacher). |
| `set_slow_mode` | function | `set_slow_mode(actor: dict, cid: int, seconds: Any, *, ip: str='', request_id: str \| None=None) -> dict` | Sets the slow-mode seconds. |
| `on_challenge_transition` | function | `on_challenge_transition(challenge_id: int, from_state: str \| None, to_state: str, reason: str='') -> None` | Automatic system message in the challenge channel + a notification to enrolled students (H-22). |
| `on_challenge_extended` | function | `on_challenge_extended(challenge_id: int, old_end: str \| None, new_end: str \| None) -> None` | Call after the end time is moved (H-22 'extend'). |
| `next_poll_ms` | function | `next_poll_ms(visible: bool, load: int) -> int` | The delay the server asks the browser to wait before the next poll. |
| `poll` | function | `poll(user: dict, cursor: str \| None, visible: bool) -> dict` | Everything the UI needs in one cheap call. |

### `hub/notify.py` {#sec:m-notify}

Notifications with coalescing, trimming to 200 per user, and removal of scores from final notices before finalize. The module has 126 lines.

- **Only reads the tables:** `challenges`.
- **Changes the tables (and reads them):** `notifications`.

@tbl:m-notify lists the public constants, classes and functions.

Table: Public names of `hub/notify.py` {#tbl:m-notify widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `KEEP` | constant | `200` | Notifications kept per user (200). |
| `SCORE_KEYS` | constant | `('score', 'official', 'provisional', 'rank', 'raw', 'after', 'pillars', 'map50', 'map50_95', 'fp', 'precision…` | Payload keys removed from final notices. |
| `FINAL_KINDS` | constant | `('final_done', 'final_eval', 'eval_final')` | Notification kinds that count as final. |
| `notify` | function | `notify(user_id: int, kind: str, payload: dict \| None=None, coalesce_key: str \| None=None) -> int` | Create (or coalesce into) a notification. |
| `notify_many` | function | `notify_many(user_ids: Iterable[int], kind: str, payload: dict \| None=None, coalesce_key: str \| None=None) ->…` | Notifies several users. |
| `eval_done` | function | `eval_done(user_id: int, challenge: dict, eval_number: int, *, final: bool=False, score: float \| None=None, ex…` | 'Your eval finished' notice. |
| `unread_count` | function | `unread_count(user_id: int) -> int` | Unread notifications of a user. |
| `render` | function | `render(row) -> dict` | Any row → {id, kind, payload, created_at, read}. |
| `list_for` | function | `list_for(user_id: int, *, limit: int=50, before: int \| None=None, after: int \| None=None, unread_only: bool=F…` | Notifications of a user, paged. |
| `max_id` | function | `max_id(user_id: int) -> int` | Newest notification id. |
| `mark_read` | function | `mark_read(user_id: int, ids: list[int] \| None=None, *, up_to: int \| None=None) -> int` | Mark given ids (or everything, or everything up to an id) read. |

## Scoring {#sec:g-8}

Pure functions. They read no database and no clock.

### `hub/scoring/__init__.py` {#sec:m-scoring-init}

Package docstring. The module has 1 lines.

- **Data:** no table is read or written.

### `hub/scoring/types.py` {#sec:m-scoring-types}

The plain data types: `PredBox`, `GtBox`, `GtImage`, `Parsed`. The module has 64 lines.

- **Data:** no table is read or written.

@tbl:m-scoring-types lists the public constants, classes and functions.

Table: Public names of `hub/scoring/types.py` {#tbl:m-scoring-types widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `PredBox` | class | `class(NamedTuple)` | Predicted box: x1, y1, x2, y2, class, confidence. Fields: x1, y1, x2, y2, cls, conf. |
| `GtBox` | class | `class(NamedTuple)` | Ground-truth box: x1, y1, x2, y2, class. Fields: x1, y1, x2, y2, cls. |
| `GtImage` | class | `class` | One image: ref, width, height, ground-truth boxes. Fields: ref, w, h, boxes. |
| `Parsed` | class | `class` | Result of parsing one raw miner frame. Methods: invalid, ok. Fields: boxes, structural_error, n_raw, nonfinite, swapped, zero_area, bad_class, bad_conf, truncated, conf_missing, clipped. |

### `hub/scoring/parse.py` {#sec:m-scoring-parse}

Turns one raw miner frame into clean boxes and counts what was thrown away (@sec:alg-parse). The module has 121 lines.

- **Data:** no table is read or written.

@tbl:m-scoring-parse lists the public constants, classes and functions.

Table: Public names of `hub/scoring/parse.py` {#tbl:m-scoring-parse widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `COORD_KEYS` | constant | `('x1', 'y1', 'x2', 'y2')` | The four coordinate keys. |
| `parse_frame` | function | `parse_frame(raw, w: int, h: int, n_classes: int, max_boxes: int, expected_frame_id=None) -> Parsed` | Parse the miner's frame dict ``{"frame_id": .., "boxes": [{x1,y1,x2,y2,cls_id,conf}, ..], ...}``. |

### `hub/scoring/sn44.py` {#sec:m-scoring-sn44}

The SN44 pillars: adaptive-IoU mAP50, FP score, precision, recall and F1 (@sec:alg-sn44). The module has 238 lines.

- **Data:** no table is read or written.

@tbl:m-scoring-sn44 lists the public constants, classes and functions.

Table: Public names of `hub/scoring/sn44.py` {#tbl:m-scoring-sn44 widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `ADAPTIVE_ANCHORS` | constant | `((0.0005, 0.3), (0.01, 0.5), (0.05, 0.5), (0.25, 0.7))` | Anchor points (box area ratio, IoU bar): (0.0005, 0.30), (0.01, 0.50), (0.05, 0.50), (0.25, 0.70). |
| `F1_IOU_THRESHOLDS` | constant | `(0.3, 0.5)` | IoU values 0.3 and 0.5 of the F1 pillar. |
| `FPPI_ZERO_AT` | constant | `10.0` | FP pillar reaches 0 at this many false positives per image |
| `adaptive_iou_threshold` | function | `adaptive_iou_threshold(ratio) -> np.ndarray \| float` | Required IoU for a GT whose area is `ratio` of the image area (scalar or array). |
| `Analysis` | class | `class` | Per-prediction match flags plus per-image tables; the bootstrap reuses these instead of re-matching. Methods: pillars. Fields: n_images, n_classes, gt_counts, f1_img, cls, img, box, conf, tp. |
| `PreparedGts` | class | `class` | GT side of an eval, prepared once and reused for every entrant (arrays, adaptive thresholds, counts). |
| `analyze` | function | `analyze(gts, preds: dict, n_classes: int) -> Analysis` | Match every prediction of one entrant. |
| `average_precision` | function | `average_precision(tp_sorted: np.ndarray, n_gt: int) -> float` | All-point (VOC) interpolated AP of one class from TP flags already in rank order. |
| `fp_pillar` | function | `fp_pillar(fp_count: float, n_images: float) -> float` | M-04: 100 * max(0, 1 - FPPI/10); no images -> 0 (nothing was measured). |
| `pillars` | function | `pillars(gts: list[GtImage], preds: dict, n_classes: int) -> dict` | Score one entrant's predictions (`preds`: image ref -> list[PredBox]) on one eval's frozen images. |

### `hub/scoring/coco_map.py` {#sec:m-scoring-coco-map}

COCO mAP50-95 and mAP50 with the arithmetic of pycocotools (@sec:alg-coco). The module has 134 lines.

- **Data:** no table is read or written.

@tbl:m-scoring-coco-map lists the public constants, classes and functions.

Table: Public names of `hub/scoring/coco_map.py` {#tbl:m-scoring-coco-map widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `IOU_THRS` | constant | `np.linspace(0.5, 0.95, int(np.round((0.95 - 0.5) / 0.05)) + 1, endpoint=True)` | IoU thresholds 0.50 to 0.95 in steps of 0.05. |
| `REC_THRS` | constant | `np.linspace(0.0, 1.0, int(np.round((1.0 - 0.0) / 0.01)) + 1, endpoint=True)` | 101 recall points 0.00 to 1.00. |
| `MAX_DETS` | constant | `100` | Detections kept per image and class (100). |
| `evaluate` | function | `evaluate(gts: list[GtImage], preds: dict, n_classes: int) -> dict` | `preds`: image ref -> list of (x1, y1, x2, y2, cls, conf). |

### `hub/scoring/compose.py` {#sec:m-scoring-compose}

Raw and after-θ scores, the empty-model rule and weight checks (@sec:alg-compose). The module has 60 lines.

- **Data:** no table is read or written.

@tbl:m-scoring-compose lists the public constants, classes and functions.

Table: Public names of `hub/scoring/compose.py` {#tbl:m-scoring-compose widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `WEIGHT_TOL` | constant | `1e-09` | Tolerance of the weight sum (1e-9). |
| `ScoringConfigError` | class | `class(ValueError)` | `.code` is a text key (static/texts/en.json -> errors.<code>), never shown raw. |
| `check_weights` | function | `check_weights(weights: dict) -> None` | Weights must be finite, not negative, and sum to 1. |
| `raw_score` | function | `raw_score(pillars: dict, weights: dict) -> float` | Weighted sum of pillars. |
| `after_theta` | function | `after_theta(raw: float, theta: float, beta: float, floor: float) -> float` | Applies θ, floor and β. |
| `score` | function | `score(pillars: dict, weights: dict, theta: float, beta: float, floor: float) -> tuple[float, float]` | Return (raw, after). Full float64 precision; rounding is for display only (M-13). |
| `empty_model_pillars` | function | `empty_model_pillars() -> dict` | What a model that predicts nothing scores: no false positives, nothing found (M-06). |
| `empty_model_raw` | function | `empty_model_raw(weights: dict) -> float` | M-06: raw score of the built-in empty model, i.e. |
| `check_theta` | function | `check_theta(theta: float, weights: dict) -> None` | Reject a theta the empty model would already beat (it would then score above 0 by doing nothing). |

### `hub/scoring/window.py` {#sec:m-scoring-window}

The leaderboard window and the ranking (@sec:alg-window). The module has 146 lines.

- **Data:** no table is read or written.

@tbl:m-scoring-window lists the public constants, classes and functions.

Table: Public names of `hub/scoring/window.py` {#tbl:m-scoring-window widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `ZERO_EPS` | constant | `1e-12` | A score at or below this counts as zero. |
| `TIE_DECIMALS` | constant | `9` | scores closer than this are one score (float noise must not split a shared rank) |
| `Point` | class | `class` | One finished eval of one entrant. Fields: key, t, after, grey. |
| `WindowResult` | class | `class` | Official, provisional, counted, used, dropped zeros and the eval keys involved. Fields: official, provisional, counted, used, dropped_zeros, keys, dropped_keys. |
| `check_window_settings` | function | `check_window_settings(k: int, min_evals: int) -> None` | W-02: a minimum above K could never be reached, so saving is blocked. |
| `compute` | function | `compute(points, *, k: int, min_evals: int, drop_zeros: int=2, warmup_zeros: int=0, mode: str='last_k', hours:…` | Window mean for one entrant. |
| `RankRow` | class | `class` | Input of `rank`: key, official, first-seen, provisional. Fields: key, official, first_seen, provisional. |
| `Ranked` | class | `class` | Output of `rank`: key, rank (None = unranked), display position. Fields: key, rank, position. |
| `rank` | function | `rank(rows) -> list[Ranked]` | W-07: shared ranks (1, 1, 3) on the full-precision official score; display order by first-seen. |

### `hub/scoring/latency.py` {#sec:m-scoring-latency}

Percentile, classification and the streak state machine (@sec:alg-latency). The module has 96 lines.

- **Data:** no table is read or written.

@tbl:m-scoring-latency lists the public constants, classes and functions.

Table: Public names of `hub/scoring/latency.py` {#tbl:m-scoring-latency widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `EXCLUDE_AT` | constant | `3` | Streak length that excludes a model (3). |
| `percentile` | function | `percentile(ms: list, q: float=0.95, warmup: int=3) -> float \| None` | T-04: sorted[ceil(q*n)-1] after dropping the first `warmup` measurements; n < 1 -> None. |
| `classify` | function | `classify(p95: float \| None, limit: float \| None, borderline: float=1.1) -> str` | 'pass' (p95 <= limit, T-03), 'borderline' (<= 1.1 x limit: re-time, T-05), 'fail', or 'not_measured'. |
| `best_of` | function | `best_of(timings: list) -> float \| None` | T-05: after a re-time keep the lower value; None entries (no time left) are ignored. |
| `PASS` | constant | `'pass'` | Observation name `pass`; the other observation names are `fail`, `not_measured`, `grey`, `own_fail_crash`, `own_fail_hang`, `new_content`, `preflight`, `pause`, `limit_changed`, `machine_moved`, `teacher_clear`. |
| `FAIL` | constant | `'fail'` | latency fail after the borderline re-time |
| `NOT_MEASURED` | constant | `'not_measured'` | host busy / no time left / n < 1 (T-05, T-06, R-31) |
| `GREY` | constant | `'grey'` | server fault, not the model's doing (T-06) |
| `OWN_FAIL_CRASH` | constant | `'own_fail_crash'` | RED crash / bad output / init error / OOM (T-07) |
| `OWN_FAIL_HANG` | constant | `'own_fail_hang'` | RED hang or too slow, also counts as a latency fail (T-07, R-09, R-10) |
| `NEW_CONTENT` | constant | `'new_content'` | a commit with a different content hash (T-01) |
| `PREFLIGHT` | constant | `'preflight'` | preflight / quick checks are shown, never counted (T-08) |
| `PAUSE` | constant | `'pause'` | Observation `pause` (no effect, T-09). |
| `LIMIT_CHANGED` | constant | `'limit_changed'` | T-10: affects future evals only |
| `MACHINE_MOVED` | constant | `'machine_moved'` | Observation `machine_moved` (T-11). |
| `TEACHER_CLEAR` | constant | `'teacher_clear'` | Observation `teacher_clear` (T-12). |
| `StreakState` | class | `class` | Frozen state: content hash, streak 0 to 3, recheck flag; `excluded` is true at 3. Methods: excluded. Fields: content_hash, streak, recheck. |
| `update_streak` | function | `update_streak(state: StreakState, observation: str, content_hash: str \| None=None) -> StreakState` | Pure transition. If `content_hash` is given and differs from the state's, the state restarts at 0 first (T-01: new content starts clean, same content keeps its streak so re-committing cannot launder it). |

### `hub/scoring/similarity.py` {#sec:m-scoring-similarity}

The score-based copy test, anchored grouping and prediction agreement (@sec:alg-tiebreak). The module has 236 lines.

- **Data:** no table is read or written.

@tbl:m-scoring-similarity lists the public constants, classes and functions.

Table: Public names of `hub/scoring/similarity.py` {#tbl:m-scoring-similarity widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `ZERO_EPS` | constant | `1e-09` | A score at or below this is zero. |
| `PROFILE_THRESHOLDS` | constant | `{1: 0.039, 2: 0.041, 3: 0.05}` | SN44 thresholds 0.039, 0.041, 0.05 for profiles 1, 2, 3. |
| `threshold_for_profile` | function | `threshold_for_profile(profile: int, scale: float=100.0) -> float` | Threshold on the 0 to 100 scale. |
| `TieConfig` | class | `class` | Parameters of the score test (threshold, sample sizes, minimums, difference counts, seed). Fields: threshold, recent_n, recent_min, recent_diffs, hist_n, hist_min, hist_diffs, seed. |
| `Verdict` | class | `class` | Result of a comparison: similar or not, stage, counts. Fields: similar, stage, recent_compared, recent_diffs, hist_compared, hist_diffs. |
| `compare` | function | `compare(a_scores: dict, b_scores: dict, cfg: TieConfig \| None=None) -> Verdict` | B-02 ... B-04. `similar=True` only with enough evidence in both samples; missing evidence never demotes. |
| `TieEntrant` | class | `class` | Input of the grouping: id, model hash, first-seen, scores. Fields: id, model_hash, first_seen, scores. |
| `Override` | class | `class` | B-14: teacher decision for a pair of model hashes. Fields: kind, original_hash, original_id. |
| `Group` | class | `class` | One group: anchor, members, original, teacher-decides flag, verdicts. Fields: anchor, members, original, teacher_decides, verdicts. |
| `GroupResult` | class | `class` | Groups, demotions (copy to original) and baseline chips. Fields: groups, demotions, baseline_chips. |
| `group` | function | `group(entrants: list, cfg: TieConfig \| None=None, overrides: dict \| None=None, baselines: list \| None=None) -…` | Anchored grouping in rank order (`entrants` must already be sorted best first). |
| `prediction_agreement` | function | `prediction_agreement(a_preds: dict, b_preds: dict, min_iou: float=0.5) -> dict` | How alike two models' outputs are on the same images (used to confirm a score-based match). |

### `hub/scoring/bootstrap.py` {#sec:m-scoring-bootstrap}

The bootstrap interval of the final score (@sec:alg-bootstrap). The module has 137 lines.

- **Data:** no table is read or written.

@tbl:m-scoring-bootstrap lists the public constants, classes and functions.

Table: Public names of `hub/scoring/bootstrap.py` {#tbl:m-scoring-bootstrap widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `MIN_IMAGES` | constant | `30` | Fewest images for an interval (30). |
| `DEFAULT_B` | constant | `1000` | Number of resamples (1000). |
| `ci` | function | `ci(per_image, b: int=DEFAULT_B, seed: int=0, level: float=0.95) -> tuple[float, float] \| None` | CI of the mean of per-image values (for statistics that really are per-image means). |
| `statistically_tied` | function | `statistically_tied(a: tuple \| None, b: tuple \| None) -> bool` | M-15: overlapping intervals are shown as "statistically tied". |
| `score_ci` | function | `score_ci(gts: list[GtImage], preds: dict, n_classes: int, *, weights: dict, theta: float, beta: float=1.0, fl…` | 95% interval of the final `after` score; None below 30 images. |

## Sandbox {#sec:g-9}

The only code that starts or talks to student programs.

### `hub/sandbox/__init__.py` {#sec:m-sandbox-init}

Re-exports `Engine`, `EngineError`, `ImageIn`, `ImageOut`, `Limits`, `RunResult` and `run_snapshot`. The module has 5 lines.

- **Data:** no table is read or written.

### `hub/sandbox/engine.py` {#sec:m-sandbox-engine}

The docker CLI wrapper: ping, image check and load, container list, kill, remove, inspect, staging of a snapshot, the `docker run` command line, engine disk and space clean-up (@tbl:docker-flags). The module has 265 lines.

- **Data:** no table is read or written.

@tbl:m-sandbox-engine lists the public constants, classes and functions.

Table: Public names of `hub/sandbox/engine.py` {#tbl:m-sandbox-engine widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `IMAGE` | constant | `'chub-sandbox:1'` | Default image name `chub-sandbox:1`. |
| `LABEL_KEY` | constant | `'chub.run'` | Label `chub.run` on every container. |
| `count_cpus` | function | `count_cpus(cpuset: str) -> int` | Number of cores in a cpuset string such as "2,3" or "4-7" (validated: digits, commas, dashes only). |
| `EngineError` | class | `class(RuntimeError)` | The engine (docker daemon, CLI, image) is unusable. |
| `RunSpec` | class | `class` | Everything the engine needs to start one container. Fields: name, label, cpuset, memory_mb, pids, tmpfs_mb, submission_dir, threads. |
| `Engine` | class | `class` | Wrapper of the docker CLI (@tbl:engine-methods). Methods: ping, image_id, image_present, load_image, kill_by_label, prune_leftovers, data_root, data_root_free, prune_space, kill, remove, inspect_state, inspect_host_config, stage_submission, new_name, run_args, run. |

### `hub/sandbox/driver.py` {#sec:m-sandbox-driver}

The host side of the protocol: starts the container, waits for `hello`, measures the echo, sends `init`, sends images one by one with deadlines, times each, classifies every failure, keeps the log tail, and always cleans up (@sec:if-sandbox). The module has 485 lines.

- **Data:** no table is read or written.
- **Timer:** `time.perf_counter`, not `hub.clock`, on purpose.

@tbl:m-sandbox-driver lists the public constants, classes and functions.

Table: Public names of `hub/sandbox/driver.py` {#tbl:m-sandbox-driver widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `FRAME_MAX` | constant | `16 * 1024 * 1024` | the harness never sends more; a larger length means the stream is corrupted |
| `LOG_MAX` | constant | `64 * 1024` | Log size kept (64 KB). |
| `ECHO_PAYLOAD_MAX` | constant | `4 * 1024 * 1024` | Largest echo payload (4 MB). |
| `Limits` | class | `class` | Limits of one run (cores, memory, pids, tmpfs, timeouts, warm-up, early stop, echo samples). Fields: cpuset, memory_mb, pids, tmpfs_mb, init_timeout_s, image_timeout_s, warmup, early_stop_after, early_stop_factor, latency_limit_ms, start_timeout_s, echo_samples. |
| `ImageIn` | class | `class` | An image to send: opaque ref and JPEG bytes. Fields: ref, data. |
| `ImageOut` | class | `class` | Result for one image: raw frame, milliseconds, error. Fields: ref, frame, ms, error. |
| `RunResult` | class | `class` | Outcome, category, message, failed index, images, times, log tail, peak memory. Fields: outcome, category, message, failed_index, images, init_ms, echo_ms, log_tail, peak_mem_mb, echo_max_ms, start_ms, detail. |
| `run_snapshot` | function | `run_snapshot(engine, snapshot_dir: Path, images: Iterable[ImageIn], limits: Limits, *, run_label: str, n_keyp…` | Run one snapshot over `images` in a fresh sandbox container and return what happened. |

### `sandbox_image/harness.py` {#sec:m-harness}

Runs inside the container: moves the protocol to private descriptors, redirects prints to stderr, imports `miner.py`, builds `Miner(path)`, answers `echo`, `init`, `predict`, `bye`. The module has 256 lines.

- **Data:** no table is read or written.

@tbl:m-harness lists the public constants, classes and functions.

Table: Public names of `sandbox_image/harness.py` {#tbl:m-harness widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `MAX_IN_FRAME` | constant | `64 * 1024 * 1024` | an image is <= a few MB; anything bigger is a driver bug |
| `MAX_OUT_FRAME` | constant | `16 * 1024 * 1024` | one frame's JSON; the driver enforces the same cap |
| `SUBMISSION` | constant | `Path(os.environ.get('CHUB_SUBMISSION', '/submission'))` | Folder of the student files (`/submission`). |
| `THREADS` | constant | `max(1, int(os.environ.get('CHUB_THREADS', '1') or 1))` | Threads the miner may use (`CHUB_THREADS`). |
| `read_frame` | function | `read_frame()` | Reads one frame from the protocol input. |
| `write_frame` | function | `write_frame(payload)` | Writes one frame. |
| `reply` | function | `reply(seq, **fields)` | Writes a JSON reply with the sequence number. |
| `log` | function | `log(text)` | Diagnostics go to stderr only; the driver keeps head+tail and the hub decides who sees it. |
| `log_exception` | function | `log_exception(where)` | Writes a traceback to stderr only. |
| `main` | function | `main()` | The request loop: hello, echo, init, predict, bye. |

## Operations {#sec:g-10}

Self-test, backup, upgrade and the files around them.

### `hub/ops.py` {#sec:m-ops}

The operations module behind `chub` and the Admin pages: self-test (limit probes, tiny model, echo baseline), backup, restore, nightly backup with pruning, upgrade guard and upgrade, rollback, retention, status, diagnostics, HTTPS off, and the commands of @tbl:cli-ops. The module has 1252 lines.

- **Only reads the tables:** `challenges`, `contributions`, `evals`, `images`, `jobs`, `meta`, `settings`.
- **Changes the tables (and reads them):** `eval_results`, `sessions`, `throttle`.
- **Rule:** it never starts or stops services; it only checks (it refuses to restore or roll back while the hub holds `data/hub.lock`).

@tbl:m-ops lists the public constants, classes and functions.

Table: Public names of `hub/ops.py` {#tbl:m-ops widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `FORMAT` | constant | `1` | Backup format number (1). |
| `BACKUP_SUFFIX` | constant | `'.chubbak'` | `.chubbak`. |
| `IMAGE_TAR_NAME` | constant | `'chub-sandbox-1.tar'` | File name of the sandbox image tar. |
| `HEX64` | constant | `re.compile('\\b[0-9a-f]{64}\\b')` | Pattern of a SHA-256 hex string. |
| `SECRET_KEY` | constant | `re.compile('token\|secret\|password\|passwd\|hash\|key\|cookie\|session\|code', re.I)` | Key names whose values are removed from diagnostics. |
| `SECRET_VALUE` | constant | `re.compile('(token\|password\|secret)(\\s*[=:]\\s*)\\"?[^\\s\\",]+', re.I)` | Value patterns removed from diagnostics. |
| `FALLBACK_BUILD_EPOCH` | constant | `1796083200` | 2026-12-01; used when VERSION has no BUILD_EPOCH |
| `PER_IP_SETTING_ALLOWED` | constant | `{'per_ip_limits': bool}` | `chub set-setting` accepts only these (S-02) |
| `OpsError` | class | `class(Exception)` | A problem the teacher can fix. |
| `home` | function | `home() -> Path` | The install folder (`CHUB_HOME`, default `/opt/challenge-hub`). |
| `state_path` | function | `state_path() -> Path` | Path of `state.json`. |
| `read_state` | function | `read_state() -> dict` | Reads the release names. |
| `write_state` | function | `write_state(d: dict) -> None` | Writes them. |
| `release_dir` | function | `release_dir() -> Path \| None` | Folder of the running release. |
| `build_epoch` | function | `build_epoch() -> int` | Seconds since 1970 when the installed bundle was built (clock sanity, O-16). |
| `PROBE_MINER` | constant | `'\nimport os, socket, threading\ndef _read(p):\n try:\n with open(p) as f: return f.read().strip()\n except E…` | Source of the probe miner that checks the container limits. |
| `HOG_MINER` | constant | `'\nclass Miner:\n def __init__(self, path): self.keep = []\n def predict_batch(self, batch_images, offset, n_…` | Source of the memory hog used to test the memory limit. |
| `TINY_MINER` | constant | `'\nimport numpy as np\nclass Miner:\n def __init__(self, path): pass\n def predict_batch(self, batch_images,…` | Source of the tiny miner for the timing test. |
| `make_selftest_images` | function | `make_selftest_images(n: int=8)` | (images, gts): grey noise-free pictures with one red rectangle each; the same every time. |
| `find_image_tar` | function | `find_image_tar() -> Path \| None` | Finds the bundled sandbox image tar. |
| `selftest` | function | `selftest(cfg: config.Config, *, reload_image: bool=True, calibrate: bool=False, log=None) -> dict` | Prove this machine can run student code safely, then store the result in the DB settings. |
| `format_report` | function | `format_report(result: dict) -> str` | Self-test result as plain text. |
| `default_backup_dir` | function | `default_backup_dir(cfg: config.Config) -> Path` | Where backups go by default. |
| `backup` | function | `backup(cfg: config.Config, dest: str \| Path \| None=None, *, tag: str='manual', actor: dict \| None=None, passp…` | Online backup into ONE file (.chubbak = tar): consistent DB copy, referenced blobs, config, hash manifest. |
| `verify_backup` | function | `verify_backup(path: str \| Path, passphrase: str \| None=None, tmp_dir: str \| Path \| None=None) -> dict` | Check every file against the manifest and run PRAGMA integrity_check on the contained database. |
| `latest_backup` | function | `latest_backup(cfg: config.Config \| None=None, dirs: list[Path] \| None=None) -> Path \| None` | Newest backup file. |
| `restore` | function | `restore(cfg: config.Config, src: str \| Path, *, keep_machine: bool=False, migrate: bool=True, passphrase: str…` | O-41: an encrypted backup is first decrypted into data/tmp (never moved aside by the restore, and removed afterwards); the passphrase is the given one, else this machine's `[backup] passphrase`. |
| `prune_backups` | function | `prune_backups(dir_: Path, daily: int=7, weekly: int=4) -> list[str]` | Keep the newest `daily` days and, beyond them, one backup per week for `weekly` weeks (O-40). |
| `nightly` | function | `nightly(cfg: config.Config) -> dict` | What the nightly timer runs: backup, prune, remember the outcome for the Admin banner (O-40). |
| `idle_check` | function | `idle_check(cfg: config.Config) -> list[str]` | What is running right now that an upgrade must not interrupt. |
| `upgrade_guard` | function | `upgrade_guard(cfg: config.Config, *, force: bool=False) -> dict` | Run before files are replaced: refuse during an eval or the final, then take a backup (O-44). |
| `verify_manifest` | function | `verify_manifest(root: str \| Path, prefix: str='', manifest: str='MANIFEST.sha256') -> list[str]` | Names of damaged or missing files (O-01). |
| `upgrade` | function | `upgrade(cfg: config.Config, bundle: str \| Path, *, force: bool=False) -> dict` | Upgrade from a newer USB folder: verify it, guard (idle + backup), then let its install.sh swap the files. |
| `rollback` | function | `rollback(cfg: config.Config) -> dict` | Go back to the previous release (hub must be stopped). |
| `retention` | function | `retention(cfg: config.Config) -> dict` | Predictions 180 days after finalize, rejected inbox 30 days; audit and summaries are kept forever. |
| `status` | function | `status(cfg: config.Config) -> dict` | Status facts for `chub status`. |
| `https_off` | function | `https_off(cfg: config.Config) -> dict` | Switch HTTPS off after a bad certificate (O-29): certificates are moved aside, never deleted. |
| `set_setting_cli` | function | `set_setting_cli(cfg: config.Config, key: str, value: str) -> dict` | Only settings that the Windows selftest or the teacher need to change from outside (S-02). |
| `diagnostics` | function | `diagnostics(cfg: config.Config, dest: str \| Path \| None=None) -> dict` | A zip the teacher can send for help. |
| `register` | function | `register(sub: argparse._SubParsersAction) -> None` | Add the operations commands to the `python -m hub` parser (called once from hub/cli.py main()). |
| `main` | function | `main(argv: list[str] \| None=None) -> int` | `python -m hub.ops <command>`: the same commands as `python -m hub <command>` once register() is called from hub/cli.py. |

### `hub/backup_crypt.py` {#sec:m-backup-crypt}

Optional encryption of backups (AES-256-GCM in 1 MB chunks, scrypt key; the header and the chunk number and last-chunk mark are authenticated). The module has 138 lines.

- **Data:** no table is read or written.

@tbl:m-backup-crypt lists the public constants, classes and functions.

Table: Public names of `hub/backup_crypt.py` {#tbl:m-backup-crypt widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `MAGIC` | constant | `b'CHUBENC1'` | First bytes of an encrypted backup (`CHUBENC1`). |
| `CHUNK` | constant | `1 << 20` | Chunk size (1 MB). |
| `SCRYPT` | constant | `{'n': 2 ** 15, 'r': 8, 'p': 1}` | Key-derivation cost (n=2^15, r=8, p=1). |
| `BackupCryptError` | class | `class(Exception)` | A problem a person can act on; the message says what to do. |
| `WrongPassphrase` | class | `class(BackupCryptError)` | The passphrase does not open the file. |
| `check_passphrase` | function | `check_passphrase(p: str) -> str` | 8–200 characters, one line (it is stored in config.toml for the nightly backup). |
| `is_encrypted` | function | `is_encrypted(path: str \| Path) -> bool` | True if a file starts with the magic bytes. |
| `encrypt_file` | function | `encrypt_file(src: str \| Path, dst: str \| Path, passphrase: str) -> None` | Stream-encrypt src into dst (memory stays at one chunk, so a 20 GB backup is fine). |
| `decrypt_file` | function | `decrypt_file(src: str \| Path, dst: str \| Path, passphrase: str) -> None` | Decrypts a file to a new file. |
| `verify_passphrase_and_integrity` | function | `verify_passphrase_and_integrity(path: str \| Path, passphrase: str) -> None` | Decrypt everything without writing it anywhere: proves the passphrase works and no part is damaged. |

## Demo only {#sec:g-11}

Never loaded in a normal installation. `python -m hub demo` uses the real modules and replaces only the sandbox and Gogs.

### `hub/demo/__init__.py` {#sec:m-demo-init}

Package docstring. The module has 1 lines.

- **Data:** no table is read or written.

### `hub/demo/build.py` {#sec:m-demo-build}

Builds the demo hub: a simulated 8-hour school day produced by the real modules under a fake clock, with several challenges (individual, group, finalized, paused, draft). The module has 551 lines.

- **Only reads the tables:** `commits`, `evals`.
- **Changes the tables (and reads them):** `adjustments`, `challenges`, `entrants`, `groups`, `school_classes`, `users`.

@tbl:m-demo-build lists the public constants, classes and functions.

Table: Public names of `hub/demo/build.py` {#tbl:m-demo-build widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `PASSWORD_TEACHER` | constant | `'Teacher-Demo-2026'` | Fixed demo teacher password for tests only. |
| `PASSWORD_ALL` | constant | `'Demo-Pass-2026'` | Fixed demo password for everybody else, tests only. |
| `HOURS` | constant | `8` | Length of the simulated school day. |
| `MINER_PY` | constant | `'"""Demo miner (simulated). In a real challenge this file loads model.onnx with onnxruntime."""\nfrom pathlib…` | Text of the simulated miner file. |
| `STUDENTS` | constant | `[('Aiko', 'Aiko Tanaka', 2025, 0, dict(skill=0.93, lat=95, model='aiko-v3')), ('Lucas', 'Lucas Martin', 2025,…` | nickname, real name, cohort, class index, behaviour |
| `VALIDATORS` | constant | `[('Hana', 'Hana Mori'), ('David', 'David Brown'), ('Sara', 'Sara Lind')]` | Names of the demo validators. |
| `write_snapshot` | function | `write_snapshot(snapshots_dir: Path, commit_id: str, behaviour: dict)` | A demo snapshot: miner.py + model.onnx placeholder + behaviour.json (read by the simulator). |
| `Demo` | class | `class` | Helper class that drives the real modules to build the demo. Methods: u, drain, advance, say, people, images, gt_extra, library_demo, challenge, pools, branches, commit, join, run. |
| `choose_passwords` | function | `choose_passwords(fixed: bool, keep: tuple[str, str] \| None) -> tuple[str, str]` | (teacher, everyone else): kept from the previous build, the fixed test ones, or new random ones (the demo may be reachable from other computers, so never a well-known password by default). |
| `read_kept_passwords` | function | `read_kept_passwords(accounts_text: str) -> tuple[str, str] \| None` | The passwords written in an old DEMO-ACCOUNTS.txt, so `demo --rebuild` keeps people's sign-ins working. |
| `build` | function | `build(cfg, log=print, fixed_passwords: bool=False, passwords: tuple[str, str] \| None=None) -> dict` | Create a fresh demo in cfg.data_dir (which must be empty of a database). |
| `guide` | function | `guide(info: dict) -> str` | Text of the demo guide printed at the end. |

### `hub/demo/scenes.py` {#sec:m-demo-scenes}

Draws synthetic "fruit on a table" photos with their boxes (no real photos, no licences). The module has 86 lines.

- **Data:** no table is read or written.

@tbl:m-demo-scenes lists the public constants, classes and functions.

Table: Public names of `hub/demo/scenes.py` {#tbl:m-demo-scenes widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `CLASSES` | constant | `['apple', 'banana', 'orange']` | Class names of the demo. |
| `BASE` | constant | `{'apple': (196, 38, 46), 'banana': (240, 205, 60), 'orange': (243, 140, 30)}` | Base colour of each fruit. |
| `lerp` | function | `lerp(a, b, t)` | Linear mix of two colours. |
| `background` | function | `background(rng, kind)` | Draws a table-top background. |
| `draw_fruit` | function | `draw_fruit(img, cls, cx, cy, size, rng)` | Draws one fruit. |
| `scene` | function | `scene(i, seed_base=9100)` | A synthetic fruit-on-a-table photo + GT boxes [x1, y1, x2, y2, class_index] in pixels. |

### `hub/demo/sim.py` {#sec:m-demo-sim}

Simulated sandbox (`run_snapshot`) and Gogs: models answer like a pretend model of a given skill and speed, deterministic per image. The module has 201 lines.

- **Only reads the tables:** `challenges`, `entrants`, `images`, `labels`.
- **Changes the tables (and reads them):** `groups`, `users`.

@tbl:m-demo-sim lists the public constants, classes and functions.

Table: Public names of `hub/demo/sim.py` {#tbl:m-demo-sim widths=19,9,32,40}

| Name | Kind | Signature or value | What it does |
|---|---|---|---|
| `DemoEngine` | class | `class` | Stands in for the Docker engine. Methods: ping, image_present, kill_by_label, prune_leftovers. |
| `run_snapshot` | function | `run_snapshot(engine, snapshot_dir, images, limits, *, run_label='', n_keypoints=0, on_image=None) -> RunResult` | Stands in for `sandbox.driver.run_snapshot`: answers like a model of the skill in `behaviour.json`. |
| `install` | function | `install() -> None` | Swap the sandbox and Gogs for the simulator (demo process only). |
| `DemoGogs` | class | `class` | Branches come from settings['demo.branches'][entrant_id] = [{name, sha, message, behaviour}]. Methods: get_repo, heads, whoami. |
| `demo_fetch` | function | `demo_fetch(client, owner, repo, sha, *, expected_owner_id, expected_repo_id=None, blobs=None, snapshots_dir=N…` | Stands in for `fetch.fetch_snapshot` with demo snapshots. |


# Data design {#sec:data}

This chapter describes everything the hub stores: the 46 database tables with every column, the files under `data/`,
the keys of `config.toml`, the site settings and the 50 challenge settings with their defaults and ranges. Developers
who add a column, a setting or a file read it first. The schema is the sum of the five migration files in
`hub/migrations/`.

## Overview {#sec:data-overview}

@fig:er shows the main tables and their relations. A challenge owns groups, entrants, evals, pools and a chat channel.
An entrant has commits. An eval has one result per entrant, and a result has one or more score rows.

![Main tables and relations of the database](../assets/diagrams/dg-er-database.png){#fig:er width=95%}

Conventions of the schema:

- Primary keys are integer ids, except where a natural key is better (`meta.key`, `settings.key`, `sessions.token_hash`, `streaks` and `challenge_images` with composite keys).
- Times are UTC ISO-8601 text with a `Z` suffix, for example `2026-12-03T05:45:00.000000Z`. They sort correctly as text. The table `throttle` uses epoch seconds (float) because it is only counted by range.
- JSON columns (`settings`, `classes`, `boxes`, `roster`, `payload`, `prefs`, ...) hold compact JSON with sorted keys written by `db.dumps`.
- A column named `*_blob`, `sha`, `thumb_*` or `avatar_blob` holds the SHA-256 hex digest of a file in the blob store.
- `status` and `state` columns that have a fixed set of values carry a `CHECK` constraint; the allowed values are shown in the tables below.
- Rows that are history are never rewritten: commits, label versions, audit rows and score rows. A change adds a row.
- Foreign keys are enabled. Most references to people (`actor_id`, `created_by`) are plain ids without a constraint so that removing an account (anonymizing it) never breaks history.

## The tables {#sec:data-tables}

### System and settings {#sec:db-g1}

#### Table `meta`

Key/value facts about the database itself: `schema_version`, `machine_id` (fingerprint of the hub PC, T-11), `config_hash` and `config_view` (change detection of `config.toml`, A-09). @tbl:db-meta lists its columns.

Table: Columns of `meta` {#tbl:db-meta widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `key` | TEXT | primary key | Fact name. |
| `value` | TEXT | not null | Fact value as text. |

#### Table `settings`

Site settings and runtime state as JSON values (see @tbl:site-settings and @tbl:state-keys). @tbl:db-settings lists its columns.

Table: Columns of `settings` {#tbl:db-settings widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `key` | TEXT | primary key | Setting name. |
| `value` | TEXT | not null | JSON value. |

#### Table `audit`

The append-only audit log with its hash chain. @tbl:db-audit lists its columns.

Table: Columns of `audit` {#tbl:db-audit widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `at` | TEXT | not null | Time of the event (UTC). |
| `actor_id` | INTEGER | - | Id of the actor. |
| `actor_name` | TEXT | not null; default '' | Nickname or user name at the time. |
| `actor_role` | TEXT | not null; default '' | Role at the time (`system` for the hub). |
| `ip` | TEXT | not null; default '' | Address. |
| `action` | TEXT | not null | Action name such as `challenge.setting`. |
| `object_kind` | TEXT | not null; default '' | Kind of the object. |
| `object_id` | TEXT | not null; default '' | Id of the object as text. |
| `challenge_id` | INTEGER | - | The challenge. |
| `before` | TEXT | - | JSON before. |
| `after` | TEXT | - | JSON after. |
| `reason` | TEXT | not null; default '' | Reason text given by the actor. |
| `batch_id` | TEXT | - | Groups one save. |
| `request_id` | TEXT | - | Request id. |
| `revertable` | INTEGER | not null; default 0 | 1 = can be reverted. |
| `reverted_by` | INTEGER | - | Audit id of the revert. |
| `announced` | INTEGER | not null; default 0 | 1 = shown in an announcement. |
| `prev_hash` | TEXT | not null | Hash of the previous row (genesis is 64 zeros). |
| `hash` | TEXT | not null | SHA-256 of the previous hash and the canonical row. |

Indexes: `audit_challenge`. Triggers: `audit_no_update`, `audit_no_delete` (they stop the changes the name says).

#### Table `jobs`

The durable job queue. @tbl:db-jobs lists its columns.

Table: Columns of `jobs` {#tbl:db-jobs widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `kind` | TEXT | not null | Job kind (@tbl:lanes). |
| `idem_key` | TEXT | not null | Unique key; the same key never makes a second job. |
| `payload` | TEXT | not null; default '{}' | JSON arguments. |
| `state` | TEXT | not null; one of queued, leased, running, done, failed, cancelled | `queued`, `leased` (unused), `running`, `done`, `failed` or `cancelled`. |
| `lane` | TEXT | not null; default 'default' | `eval`, `check`, `quick` or `default`. |
| `priority` | INTEGER | not null; default 50 | Lower runs first. |
| `attempt` | INTEGER | not null; default 0 | Attempts so far. |
| `max_attempts` | INTEGER | not null; default 2 | Default 2. |
| `lease_until` | TEXT | - | Lease end. |
| `heartbeat_at` | TEXT | - | Last heartbeat. |
| `worker` | TEXT | - | Worker name. |
| `result` | TEXT | - | JSON result. |
| `error` | TEXT | - | Last error (at most 2000 characters). |
| `not_before` | TEXT | - | Earliest start. |
| `created_at` | TEXT | not null | Creation time (UTC). |
| `started_at` | TEXT | - | Time (UTC): started. |
| `finished_at` | TEXT | - | Time (UTC): finished. |

Indexes: `jobs_queue`.

#### Table `throttle`

Event log for the rate limiter: one row per counted event (failed sign-in, sign-up, verify check, commit failure, flood). Old rows are not read once outside the window. @tbl:db-throttle lists its columns.

Table: Columns of `throttle` {#tbl:db-throttle widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `key` | TEXT | not null | Counter name such as `login:acct:<name>`. |
| `at` | REAL | not null | Event time as epoch seconds (float). |

Indexes: `throttle_key`.

### People {#sec:db-g2}

#### Table `school_classes`

Classes a student can pick at sign-up (teacher-made list, P-12). One row per (cohort year, name). @tbl:db-school_classes lists its columns.

Table: Columns of `school_classes` {#tbl:db-school_classes widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `cohort` | INTEGER | not null | Year of entry (a number). |
| `name` | TEXT | not null | Class name. |
| `active` | INTEGER | not null; default 1 | 1 = offered at sign-up. |

#### Table `users`

Every account: student, validator and teacher, with its status and Gogs link. @tbl:db-users lists its columns.

Table: Columns of `users` {#tbl:db-users widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `username` | TEXT | not null | Login name, unique, case-insensitive (P-08). |
| `pw_hash` | TEXT | not null | `scrypt$n$r$p$salt$hash` (P-07). |
| `role` | TEXT | not null; one of student, validator, teacher | Role; students and validators come from sign-up, teachers from setup or the console. |
| `status` | TEXT | not null; one of pending, active, rejected, disabled, removed | Account state (Appendix B of the rules). |
| `must_change` | INTEGER | not null; default 0 | 1 = must choose a new password (after a reset). |
| `name` | TEXT | not null | Real name (P-09), shown only to staff and the owner. |
| `nickname` | TEXT | not null | Public name (P-10). |
| `nickname_skel` | TEXT | not null | Confusable-safe skeleton of the nickname; unique (P-11). |
| `cohort` | INTEGER | - | Year of entry. |
| `class_id` | INTEGER | refers to school_classes.id | Class chosen at sign-up. |
| `requested_role` | TEXT | not null; default 'student' | Role asked for at sign-up. |
| `avatar_blob` | TEXT | - | SHA-256 of the 256 px WebP avatar. |
| `gogs_url_given` | TEXT | not null; default '' | Profile address typed by the student. |
| `gogs_uid` | INTEGER | - | Numeric Gogs user id, set only when verified; unique (G-05). |
| `gogs_user` | TEXT | not null; default '' | Gogs user name found at link time. |
| `gogs_state` | TEXT | not null; default 'unlinked'; one of unlinked, code_issued, expired, verified, broken | State of the Gogs link. `broken` is allowed by the table but the code never sets it for users (it sets `entrants.repo_state`). |
| `gogs_full_name` | TEXT | not null; default '' | Full name from Gogs, if any. |
| `reapply_count` | INTEGER | not null; default 0 | How often a rejected sign-up was sent again (limit 3). |
| `reject_reason` | TEXT | not null; default '' | Teacher's reason for a rejection. |
| `prefs` | TEXT | not null; default '{}' | JSON: theme, accent, density, text size, motion. |
| `created_at` | TEXT | not null | Creation time (UTC). |
| `approved_by` | INTEGER | - | Teacher who approved. |
| `approved_at` | TEXT | - | Time (UTC): approved. |
| `last_login` | TEXT | - | Last sign-in. |
| `last_seen` | TEXT | - | Last request. |
| `nickname_changed_at` | TEXT | - | For the once-per-7-days rule. |
| `removed_at` | TEXT | - | When the account was anonymized. |
| `validator_since` | TEXT | - | Start of validator access (P-25). |

Indexes: `users_status`.

#### Table `sessions`

Sign-in sessions. Only the SHA-256 of the cookie token is stored. @tbl:db-sessions lists its columns.

Table: Columns of `sessions` {#tbl:db-sessions widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `token_hash` | TEXT | primary key | SHA-256 of the cookie token. |
| `user_id` | INTEGER | not null; refers to users.id | The user. |
| `created_at` | TEXT | not null | Creation time (UTC). |
| `last_seen` | TEXT | not null | Last request; the idle timeout counts from here. |
| `expires_at` | TEXT | not null | Hard expiry; idle timeout is checked with `last_seen`. |
| `remember` | INTEGER | not null; default 0 | 1 = "Remember me" (14 days). |
| `limited` | INTEGER | not null; default 0 | 1 = session of a pending user (P-18). |
| `ip` | TEXT | not null; default '' | Client address at sign-in. |
| `agent` | TEXT | not null; default '' | Browser name at sign-in. |

Indexes: `sessions_user`.

#### Table `verify_codes`

One-time codes for linking a Gogs account or organization (`CHUB-XXXX-XXXX`, valid 7 days). @tbl:db-verify_codes lists its columns.

Table: Columns of `verify_codes` {#tbl:db-verify_codes widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `subject_kind` | TEXT | not null; one of user, group | `user` or `group`. |
| `subject_id` | INTEGER | not null | User id or group id. |
| `gogs_id` | INTEGER | not null | Numeric Gogs id claimed. |
| `gogs_name` | TEXT | not null | Gogs name claimed. |
| `code` | TEXT | not null | The code `CHUB-XXXX-XXXX`. |
| `issued_at` | TEXT | not null | Time (UTC): issued. |
| `expires_at` | TEXT | not null | Time (UTC): expires. |
| `state` | TEXT | not null; one of active, used, replaced, expired | `active`, `used`, `replaced` or `expired`. |

Indexes: `verify_codes_subject`.

### Challenges, groups and entrants {#sec:db-g3}

#### Table `challenges`

One competition: its text, classes, mode, visibility, dates, state, and all settings as JSON. @tbl:db-challenges lists its columns.

Table: Columns of `challenges` {#tbl:db-challenges widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `slug` | TEXT | not null | Short name in addresses (3 to 40 lowercase letters, digits, dashes). |
| `title` | TEXT | not null | Title (at most 80 characters). |
| `spec_md` | TEXT | not null; default '' | Task text in simple Markdown (at most 50,000 characters). |
| `classes` | TEXT | not null; default '[]' | JSON list of `{key, name}`; the position is the class id the model must output (frozen at open, I-17). |
| `state` | TEXT | not null; default 'draft'; one of draft, scheduled, open, paused, ending, final_running, final_review, finalized, archived | Lifecycle state (@tbl:states-challenge). |
| `mode` | TEXT | not null; default 'individual'; one of individual, group | `individual` or `group` (frozen at open, GR-01). |
| `visibility` | TEXT | not null; default 'private'; one of private, public | `private` (no tie-break) or `public`. |
| `repo_name` | TEXT | not null; default '' | Repository name students use in Gogs. |
| `verify_repo` | TEXT | not null; default '' | Repository that holds `.verify`. |
| `settings` | TEXT | not null; default '{}' | JSON of all settings that differ from the default (@sec:db-challenge-settings). |
| `score_config_version` | INTEGER | not null; default 1 | Increases when preset, weights, θ, β or floor change. |
| `row_version` | INTEGER | not null; default 1 | Optimistic lock (L-33). |
| `start_at` | TEXT | - | Start (UTC); frozen after the draft. |
| `end_at` | TEXT | - | End (UTC). |
| `ended_at` | TEXT | - | When the end was reached or Stop now was pressed. |
| `paused_at` | TEXT | - | Set while paused. |
| `paused_total_s` | REAL | not null; default 0 | Total paused seconds. |
| `finalized_at` | TEXT | - | When the ranking was published. |
| `secret` | TEXT | not null | 64 hex characters: HMAC key for eval seeds (I-14). |
| `tv_token_hash` | TEXT | - | SHA-256 of the TV link token. |
| `created_by` | INTEGER | - | Teacher who created it. |
| `created_at` | TEXT | not null | Creation time (UTC). |

#### Table `challenge_state_log`

History of state changes of a challenge (who, from, to, why). @tbl:db-challenge_state_log lists its columns.

Table: Columns of `challenge_state_log` {#tbl:db-challenge_state_log widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `challenge_id` | INTEGER | not null | The challenge. |
| `from_state` | TEXT | - | Previous state (null at creation). |
| `to_state` | TEXT | not null | New state. |
| `actor_id` | INTEGER | - | Who did it (null = system). |
| `reason` | TEXT | not null; default '' | Free text. |
| `at` | TEXT | not null | Time of the event (UTC). |

#### Table `groups`

Teams of group mode, one challenge each. @tbl:db-groups lists its columns.

Table: Columns of `groups` {#tbl:db-groups widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `challenge_id` | INTEGER | not null; refers to challenges.id | The challenge. |
| `name` | TEXT | not null | Group name (2 to 20 characters). |
| `name_skel` | TEXT | not null | Skeleton for uniqueness. |
| `avatar_blob` | TEXT | - | SHA-256 of the group avatar. |
| `status` | TEXT | not null; one of proposed, pending, approved, rejected, frozen | `proposed`, `pending`, `approved`, `rejected` or `frozen`. |
| `leader_user_id` | INTEGER | refers to users.id | The one member who commits. |
| `proposed_by` | INTEGER | - | Student who proposed it (null if made by the teacher). |
| `reject_reason` | TEXT | not null; default '' | Teacher's reason for rejecting a proposal. |
| `org_uid` | INTEGER | - | Numeric Gogs organization id (unique per challenge, GR-19). |
| `org_name` | TEXT | not null; default '' | Gogs organization name. |
| `org_state` | TEXT | not null; default 'unlinked'; one of unlinked, code_issued, expired, verified, broken | State of the organization link. |
| `created_at` | TEXT | not null | Creation time (UTC). |
| `approved_at` | TEXT | - | Time (UTC): approved. |
| `approved_by` | INTEGER | - | Teacher who approved. |

Indexes: `groups_org`.

#### Table `group_members`

Membership periods of a group (a student may leave and be moved; periods are kept for grades). @tbl:db-group_members lists its columns.

Table: Columns of `group_members` {#tbl:db-group_members widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `group_id` | INTEGER | not null; refers to groups.id | The group. |
| `challenge_id` | INTEGER | not null | The challenge. |
| `user_id` | INTEGER | not null; refers to users.id | The user. |
| `state` | TEXT | not null; one of invited, active, left, declined, expired | `invited`, `active`, `left`, `declined` or `expired`. |
| `invited_at` | TEXT | - | Invitation time (valid 7 days). |
| `joined_at` | TEXT | - | Acceptance time. |
| `left_at` | TEXT | - | End of the membership period. |

Indexes: `group_members_one`; `group_members_group`.

#### Table `entrants`

Who competes in a challenge: a student, a group, or a baseline model. Holds the repository link. @tbl:db-entrants lists its columns.

Table: Columns of `entrants` {#tbl:db-entrants widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `challenge_id` | INTEGER | not null; refers to challenges.id | The challenge. |
| `kind` | TEXT | not null; one of user, group, baseline | `user`, `group` or `baseline`. |
| `user_id` | INTEGER | refers to users.id | Set when kind is `user`. |
| `group_id` | INTEGER | refers to groups.id | Set when kind is `group`. |
| `baseline_name` | TEXT | - | Set when kind is `baseline`. |
| `status` | TEXT | not null; default 'active'; one of active, withdrawn, banned, frozen, test | `active`, `withdrawn`, `banned`, `frozen` or `test` (teacher test entry). |
| `joined_at` | TEXT | not null | Time (UTC): joined. |
| `status_reason` | TEXT | not null; default '' | Reason for a ban or withdrawal. |
| `repo_owner_id` | INTEGER | - | Numeric Gogs owner id (user or organization). |
| `repo_owner_name` | TEXT | not null; default '' | Gogs owner name. |
| `repo_id` | INTEGER | - | Numeric Gogs repository id (seen at the first check). |
| `repo_name` | TEXT | not null; default '' | Repository name. |
| `repo_state` | TEXT | not null; default 'unknown'; one of unknown, ok, missing, no_access, broken, wrong_visibility | Result of the last repository check. |
| `repo_private` | INTEGER | - | 1 if the repository is private. |
| `default_branch` | TEXT | not null; default '' | Default branch name. |

Indexes: `entrants_user`; `entrants_group`.

### Images, labels and pools {#sec:db-g4}

#### Table `images`

Every picture in the library (one global row per normalized image). @tbl:db-images lists its columns.

Table: Columns of `images` {#tbl:db-images widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `sha` | TEXT | not null | SHA-256 of the stored (normalized) JPEG; identity of the image. |
| `orig_sha` | TEXT | not null | SHA-256 of the uploaded bytes. |
| `phash` | INTEGER | - | 64-bit perceptual hash (stored signed). |
| `cluster_id` | INTEGER | - | Near-duplicate cluster (Hamming distance at most 8). |
| `w` | INTEGER | not null | Width in pixels. |
| `h` | INTEGER | not null | Height in pixels. |
| `bytes` | INTEGER | not null | Size of the stored JPEG. |
| `source` | TEXT | not null; one of teacher, validator, import | `teacher`, `validator` or `import`. |
| `contributor_id` | INTEGER | - | Validator who sent it. |
| `consent` | INTEGER | not null; default 0 | 1 = contributor ticked the consent box. |
| `orig_name` | TEXT | not null; default '' | Cleaned display name of the upload. |
| `status` | TEXT | not null; one of inbox, labeling, review, accepted, rejected, quarantine, retired, purged | Lifecycle state of the image. |
| `warnings` | TEXT | not null; default '[]' | JSON list of ingest warnings. |
| `tags` | TEXT | not null; default '[]' | JSON list of tags. |
| `note` | TEXT | not null; default '' | Free note. |
| `revealed_at` | TEXT | - | Set once a student could see it; never cleared. |
| `retired_at` | TEXT | - | When it was retired. |
| `created_at` | TEXT | not null | Upload time. |
| `thumb_s` | TEXT | - | SHA-256 of the 320 px WebP. |
| `thumb_m` | TEXT | - | SHA-256 of the 640 px WebP. |
| `exif_orientation` | INTEGER | not null; default 1 | Orientation found in the upload. |
| `fmt` | TEXT | not null; default '' | Format of the upload (by magic bytes). |
| `quarantined_at` | TEXT | - | Start of the 30-day quarantine (V-11). |

Indexes: `images_orig`; `images_cluster`. Triggers: `images_provenance_immutable` (they stop the changes the name says).

#### Table `labels`

Immutable label versions of an image. @tbl:db-labels lists its columns.

Table: Columns of `labels` {#tbl:db-labels widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `image_id` | INTEGER | not null; refers to images.id | The image. |
| `version` | INTEGER | not null | Version number, never reused. |
| `base_version` | INTEGER | - | Version this one was edited from. |
| `boxes` | TEXT | not null; default '[]' | JSON list of `{k, x1, y1, x2, y2}` in fractions 0..1 with the stable class key (D-45). |
| `status` | TEXT | not null; one of saved, reviewed, superseded, frozen | `saved`, `reviewed`, `superseded` or `frozen`. |
| `author_id` | INTEGER | - | Person who saved it. |
| `author_kind` | TEXT | not null; default 'person'; one of person, model, import | `person`, `model` (pre-label, version 0) or `import`. |
| `reviewer_id` | INTEGER | - | Person who reviewed it. |
| `created_at` | TEXT | not null | Creation time (UTC). |
| `reviewed_at` | TEXT | - | Review time. |
| `warnings` | TEXT | not null; default '[]' | JSON list of QA warnings (D-44). |
| `note` | TEXT | not null; default '' | Free note such as "revert of v3". |

#### Table `challenge_images`

Pool membership: which image is in which pool (sample, live or final) of which challenge. @tbl:db-challenge_images lists its columns.

Table: Columns of `challenge_images` {#tbl:db-challenge_images widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `challenge_id` | INTEGER | primary key; refers to challenges.id | The challenge. |
| `image_id` | INTEGER | primary key; refers to images.id | The image. |
| `split` | TEXT | not null; one of sample, live, final | `sample`, `live` or `final`. |
| `added_at` | TEXT | not null | When it joined the pool. |
| `removed_at` | TEXT | - | Soft removal (I-03). |
| `uses` | INTEGER | not null; default 0 | Number of finished evals that used it (I-16). |
| `ever_used` | INTEGER | not null; default 0 | 1 once any eval used it; blocks later use in final (I-07). |
| `demoted` | INTEGER | not null; default 0 | 1 if it was moved from final to live (one-way, D-34). |
| `override_reason` | TEXT | not null; default '' | Teacher's reason to put a validator image into final (V-09). |
| `added_by` | INTEGER | - | Who added it. |

#### Table `contributions`

Photos sent by validators and the teacher's decision about them. @tbl:db-contributions lists its columns.

Table: Columns of `contributions` {#tbl:db-contributions widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `image_id` | INTEGER | not null; refers to images.id | The image. |
| `contributor_id` | INTEGER | not null | Validator. |
| `batch_id` | TEXT | not null | Upload batch. |
| `orig_sha` | TEXT | not null | SHA-256 of the uploaded bytes (with contributor: unique). |
| `suggested_challenge_id` | INTEGER | - | Challenge the validator suggested. |
| `note` | TEXT | not null; default '' | Validator's note. |
| `consent` | INTEGER | not null; default 0 | Consent flag. |
| `label_version` | INTEGER | - | Label version sent with it. |
| `state` | TEXT | not null; one of pending, accepted, rejected, withdrawn, quarantine | `pending`, `accepted`, `rejected`, `withdrawn` or `quarantine`. |
| `reason` | TEXT | not null; default '' | Teacher's reason. |
| `created_at` | TEXT | not null | Creation time (UTC). |
| `decided_at` | TEXT | - | Time (UTC): decided. |
| `decided_by` | INTEGER | - | Teacher who decided. |
| `merged` | INTEGER | not null; default 0 | 1 = duplicate merged into another contribution (invisible to the contributor, V-05). |
| `orig_name` | TEXT | not null; default '' | File name of the upload (cleaned). |
| `label_errors` | TEXT | not null; default '[]' | JSON list of problems found in the labels sent. |

Indexes: `contributions_state`; `contributions_image`. Triggers: `contributions_immutable` (they stop the changes the name says).

#### Table `gt_imports`

YOLO zip imports (two phases, idempotent by the zip hash). @tbl:db-gt_imports lists its columns.

Table: Columns of `gt_imports` {#tbl:db-gt_imports widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `zip_sha` | TEXT | not null | SHA-256 of the zip; unique (idempotent import). |
| `name` | TEXT | not null; default '' | File name. |
| `size` | INTEGER | not null; default 0 | Zip size. |
| `challenge_id` | INTEGER | - | The challenge. |
| `status` | TEXT | not null; one of ready, refused, committing, done, failed, cancelled | `ready`, `refused`, `committing`, `done`, `failed` or `cancelled`. |
| `report` | TEXT | not null; default '{}' | JSON analysis report. |
| `mapping` | TEXT | not null; default '{}' | JSON class mapping. |
| `result` | TEXT | not null; default '{}' | JSON result counts. |
| `progress` | INTEGER | not null; default 0 | Images done. |
| `total` | INTEGER | not null; default 0 | Images to do. |
| `error` | TEXT | not null; default '' | Error text. |
| `zip_path` | TEXT | not null; default '' | Where the zip is kept while importing. |
| `created_by` | INTEGER | - | Teacher who started the import. |
| `created_at` | TEXT | not null | Creation time (UTC). |
| `committed_at` | TEXT | - | Finish time. |

#### Table `library_folders`

The teacher's own folders in the image library (an image can be in many folders). @tbl:db-library_folders lists its columns.

Table: Columns of `library_folders` {#tbl:db-library_folders widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `name` | TEXT | not null | Display name (1 to 60 characters). |
| `name_key` | TEXT | not null | Lower-case name; unique (D-50). |
| `created_by` | INTEGER | - | Teacher who made the folder. |
| `created_at` | TEXT | not null | Creation time (UTC). |

#### Table `library_folder_images`

Which images are in which teacher folder. @tbl:db-library_folder_images lists its columns.

Table: Columns of `library_folder_images` {#tbl:db-library_folder_images widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `folder_id` | INTEGER | primary key; refers to library_folders.id | The folder. |
| `image_id` | INTEGER | primary key; refers to images.id | The image. |
| `added_at` | TEXT | not null | Time (UTC): added. |
| `added_by` | INTEGER | - | Teacher who added the image. |

Indexes: `library_folder_images_image`.

### Repositories and commits {#sec:db-g5}

#### Table `watch_polls`

One row per repo-watch poll with its outcome. @tbl:db-watch_polls lists its columns.

Table: Columns of `watch_polls` {#tbl:db-watch_polls widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `started_at` | TEXT | not null | Poll start. |
| `finished_at` | TEXT | - | Poll end. |
| `ok` | INTEGER | - | 1 if the poll completed. |
| `repos` | INTEGER | not null; default 0 | Repositories checked. |
| `errors` | INTEGER | not null; default 0 | Repositories with an error. |
| `note` | TEXT | not null; default '' | Failure reason. |

#### Table `repo_heads`

The last seen head SHA of every branch of every watched repository. @tbl:db-repo_heads lists its columns.

Table: Columns of `repo_heads` {#tbl:db-repo_heads widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `repo_id` | INTEGER | primary key | Gogs repository id. |
| `branch` | TEXT | primary key | Branch name. |
| `sha` | TEXT | not null | Head SHA. |
| `seen_at` | TEXT | not null | When it was seen. |

#### Table `model_first_seen`

The first poll that saw a model hash in a repository (copy detection, C-35 to C-37). @tbl:db-model_first_seen lists its columns.

Table: Columns of `model_first_seen` {#tbl:db-model_first_seen widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `seq` | INTEGER | primary key | Increasing sequence number = order of first sight. |
| `model_hash` | TEXT | not null | Model hash. |
| `repo_id` | INTEGER | not null | Repository. |
| `sha` | TEXT | not null | First commit that showed it. |
| `branch` | TEXT | not null; default '' | Branch where it was seen. |
| `poll_id` | INTEGER | - | Poll that saw it. |
| `seen_at` | TEXT | not null | Time. |
| `source` | TEXT | not null; default 'poll' | `poll`, or an upload source. |
| `gone_at` | TEXT | - | Set when the SHA is no longer reachable (force-push, C-37). |

Indexes: `model_first_seen_hash`.

#### Table `commits`

Every commit request of every entrant, with its state and file list. Rows are never edited after they end; a re-activation creates a new row. @tbl:db-commits lists its columns.

Table: Columns of `commits` {#tbl:db-commits widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | DB sequence = ordering |
| `challenge_id` | INTEGER | not null; refers to challenges.id | The challenge. |
| `entrant_id` | INTEGER | not null; refers to entrants.id | The entrant. |
| `repo_id` | INTEGER | - | Gogs repository id at commit time. |
| `sha` | TEXT | not null | The 40-character commit id. |
| `branch` | TEXT | not null; default '' | Branch shown to the student. |
| `message` | TEXT | not null; default '' | Commit message (cut at 200 characters). |
| `files` | TEXT | not null; default '[]' | JSON list of `{path, size, sha256}` of the accepted files. |
| `model_hash` | TEXT | - | SHA-256 of the sorted `.onnx` file hashes. |
| `content_hash` | TEXT | - | SHA-256 of `miner.py` hash + model hash; streak identity. |
| `state` | TEXT | not null; one of requested, fetching, checking, load_test, active, superseded, invalidated, withdrawn, final, rejected, fetch_failed | Commit state (Appendix B). |
| `reason_code` | TEXT | not null; default '' | Why it ended as rejected, fetch_failed or withdrawn; maps to `errors.<code>`. |
| `reason_detail` | TEXT | not null; default '' | Extra text for the reason (path, line, module). |
| `source` | TEXT | not null; default 'gogs'; one of gogs, teacher_upload, reactivation | `gogs`, `teacher_upload` or `reactivation`. |
| `pressed_by` | INTEGER | - | User who pressed Commit. |
| `requested_at` | TEXT | not null | Request time. |
| `activated_at` | TEXT | - | When it became active. |
| `ended_at` | TEXT | - | When it stopped being active or failed. |
| `counted` | INTEGER | not null; default 0 | 1 if it counts toward the daily limit (set at activation). |
| `idem_key` | TEXT | - | Idempotency key against double clicks (C-04). |
| `local_day` | TEXT | - | Local day (site time zone) for the daily limit (C-08). |
| `invalid_policy` | TEXT | - | `zero` or `exclude` after an invalidation (C-40). |

Indexes: `commits_one_active`; `commits_one_inflight`; `commits_entrant`.

#### Table `baselines`

Teacher-registered reference models that run as shadow entrants. @tbl:db-baselines lists its columns.

Table: Columns of `baselines` {#tbl:db-baselines widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `challenge_id` | INTEGER | not null | The challenge. |
| `entrant_id` | INTEGER | not null; refers to entrants.id | Its shadow entrant. |
| `name` | TEXT | not null | Name shown to the teacher. |
| `model_hash` | TEXT | not null | Hash of the baseline model. |
| `created_at` | TEXT | not null | Creation time (UTC). |

### Evals and scores {#sec:db-g6}

#### Table `evals`

One eval: live, quick (check) or final, with everything it froze. @tbl:db-evals lists its columns.

Table: Columns of `evals` {#tbl:db-evals widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `challenge_id` | INTEGER | not null; refers to challenges.id | The challenge. |
| `number` | INTEGER | not null | Counts up per challenge and kind. |
| `kind` | TEXT | not null; one of live, final, quick | `live`, `final` or `quick`. |
| `slot_utc` | TEXT | - | The planned slot (null for Run now and for final/quick); unique per challenge (L-27). |
| `state` | TEXT | not null; one of created, running, done, partial, not_counted, cancelled, deleted, rescoring, superseded | Eval state (Appendix B). |
| `reason` | TEXT | not null; default '' | Why it is not_counted. |
| `images` | TEXT | not null; default '[]' | JSON ordered list of image ids (the frozen order). |
| `label_versions` | TEXT | not null; default '{}' | JSON map image id to label version. |
| `seed` | TEXT | not null; default '' | HMAC hex of the challenge secret and the eval number. |
| `roster` | TEXT | not null; default '{}' | JSON map entrant id to commit id. |
| `score_config_version` | INTEGER | not null | Version of preset, weights, θ, β and floor at creation. |
| `n_target` | INTEGER | not null; default 0 | Images wanted (N for live, pool size for final). |
| `created_at` | TEXT | not null | Creation time (UTC). |
| `started_at` | TEXT | - | First run start. |
| `finished_at` | TEXT | - | When the last result ended. |
| `deadline_at` | TEXT | - | Latest end: slot + interval for live, +3 h for final. |
| `created_by` | TEXT | not null; default 'system' | `system`, or `teacher:<id>` for Run now. |

Indexes: `evals_slot`.

#### Table `eval_results`

The result of one entrant in one eval. @tbl:db-eval_results lists its columns.

Table: Columns of `eval_results` {#tbl:db-eval_results widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `eval_id` | INTEGER | not null; refers to evals.id | The eval. |
| `entrant_id` | INTEGER | not null | The entrant. |
| `commit_id` | INTEGER | - | The commit that ran. |
| `state` | TEXT | not null; one of queued, running, ok, own_fail, grey | `queued`, `running`, `ok`, `own_fail` (red) or `grey`. |
| `category` | TEXT | - | Failure category (see @tbl:categories). |
| `message` | TEXT | not null; default '' | Safe short text (at most 500 characters). |
| `failed_index` | INTEGER | - | 0-based index of the image that failed. |
| `attempt` | INTEGER | not null; default 0 | Run attempts so far. |
| `excluded` | TEXT | - | Reason flag (for example `excluded_latency`), separate from the outcome. |
| `latency_state` | TEXT | one of pass, fail, retimed, not_measured | `pass`, `fail`, `retimed` or `not_measured`. |
| `p50_ms` | REAL | - | Median time per timed image. |
| `p95_ms` | REAL | - | The latency statistic (p95 by default). |
| `max_ms` | REAL | - | Slowest image. |
| `init_ms` | REAL | - | Time of `Miner()`. |
| `echo_ms` | REAL | - | Median echo overhead subtracted. |
| `peak_mem_mb` | REAL | - | Peak memory read by the harness. |
| `preds_blob` | TEXT | - | Blob of gzip JSON: the raw frames of the miner. |
| `timings_blob` | TEXT | - | Blob of gzip JSON: per-image times and errors. |
| `log_blob` | TEXT | - | Blob: head and tail of stderr (64 KB). |
| `created_at` | TEXT | not null | Creation time (UTC). |
| `started_at` | TEXT | - | Time (UTC): started. |
| `finished_at` | TEXT | - | Time (UTC): finished. |

Indexes: `eval_results_entrant`.

#### Table `eval_scores`

Score rows of a result, one per score configuration version. @tbl:db-eval_scores lists its columns.

Table: Columns of `eval_scores` {#tbl:db-eval_scores widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `result_id` | INTEGER | not null; refers to eval_results.id | The result. |
| `score_config_version` | INTEGER | not null | Configuration version the row was computed with. |
| `pillars` | TEXT | not null | JSON pillar values (0 to 100). |
| `raw` | REAL | not null | Weighted sum of pillars. |
| `after` | REAL | not null | Score after θ, β and floor. |
| `per_class` | TEXT | not null; default '{}' | JSON per class: AP, ground-truth, predictions, TP, FP. |
| `counts` | TEXT | not null; default '{}' | JSON parse counters (invalid, bad class, truncated, confidence missing). |
| `ci_lo` | REAL | - | Lower end of the 95 percent interval (final). |
| `ci_hi` | REAL | - | Upper end. |
| `current` | INTEGER | not null; default 1 | 1 for the row the board uses; one per result. |
| `created_at` | TEXT | not null | Creation time (UTC). |

Indexes: `eval_scores_current`.

#### Table `streaks`

Latency streak per (entrant, content hash). @tbl:db-streaks lists its columns.

Table: Columns of `streaks` {#tbl:db-streaks widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `entrant_id` | INTEGER | primary key | Id of the entrant. |
| `content_hash` | TEXT | primary key | Content hash of the commit the streak belongs to. |
| `count` | INTEGER | not null; default 0 | Consecutive failures 0 to 3. |
| `settled` | INTEGER | not null; default 0 | 1 once the count reached the limit (excluded). |
| `last_eval_id` | INTEGER | - | Last eval that changed it. |
| `updated_at` | TEXT | not null | Time (UTC): updated. |

#### Table `board_snapshots`

The precomputed board JSON of each challenge. @tbl:db-board_snapshots lists its columns.

Table: Columns of `board_snapshots` {#tbl:db-board_snapshots widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `challenge_id` | INTEGER | primary key | The challenge. |
| `version` | INTEGER | not null | Increases at every build; the poll reports it. |
| `json` | TEXT | not null | The teacher view of the board. |
| `built_at` | TEXT | not null | Build time. |

#### Table `similarity`

Reserved for cached score-similarity verdicts. Created by the first migration; no code reads or writes it (the tie-break is computed in `board.build`). @tbl:db-similarity lists its columns.

Table: Columns of `similarity` {#tbl:db-similarity widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `challenge_id` | INTEGER | not null | The challenge. |
| `a_entrant` | INTEGER | not null | First entrant. |
| `b_entrant` | INTEGER | not null | Second entrant. |
| `a_hash` | TEXT | not null | Model hash of the first. |
| `b_hash` | TEXT | not null | Model hash of the second. |
| `verdict` | TEXT | not null | Stage name of the verdict. |
| `detail` | TEXT | not null; default '{}' | JSON counts. |
| `computed_at` | TEXT | not null | Time. |

### Integrity {#sec:db-g7}

#### Table `tiebreak_overrides`

The teacher's decision "same" or "different" for a pair of model hashes. @tbl:db-tiebreak_overrides lists its columns.

Table: Columns of `tiebreak_overrides` {#tbl:db-tiebreak_overrides widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `challenge_id` | INTEGER | not null | The challenge. |
| `a_hash` | TEXT | not null | First model hash. |
| `b_hash` | TEXT | not null | Second model hash. |
| `decision` | TEXT | not null | `same` or `different`. |
| `actor_id` | INTEGER | not null | Teacher. |
| `reason` | TEXT | not null | Written reason. |
| `at` | TEXT | not null | Time of the event (UTC). |

#### Table `flags`

Integrity flags (raised by people or by the hub). @tbl:db-flags lists its columns.

Table: Columns of `flags` {#tbl:db-flags widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `challenge_id` | INTEGER | - | The challenge. |
| `entrant_id` | INTEGER | - | Id of the entrant. |
| `commit_id` | INTEGER | - | Id of the commit. |
| `kind` | TEXT | not null | `copy`, `rule_break`, `suspicious_code`, `nondeterministic`, `label_problem`, `other`; or set by the hub: `fork`, `seen_elsewhere`, `first_seen_same_poll`. |
| `detail` | TEXT | not null; default '' | Evidence (text or JSON). |
| `raised_by` | INTEGER | - | Who raised it (null = hub). |
| `state` | TEXT | not null; default 'open'; one of open, resolved, dismissed | `open`, `resolved` or `dismissed`. |
| `decision` | TEXT | not null; default '' | Teacher's written decision. |
| `resolved_by` | INTEGER | - | Teacher. |
| `created_at` | TEXT | not null | Creation time (UTC). |
| `resolved_at` | TEXT | - | Time (UTC): resolved. |

Indexes: `flags_open`.

#### Table `comments`

Mentor notes on an entrant. @tbl:db-comments lists its columns.

Table: Columns of `comments` {#tbl:db-comments widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `challenge_id` | INTEGER | not null | The challenge. |
| `entrant_id` | INTEGER | not null | The entrant it is about. |
| `commit_id` | INTEGER | - | Optional commit. |
| `eval_id` | INTEGER | - | Optional eval. |
| `author_id` | INTEGER | not null | Author. |
| `body` | TEXT | not null | Text. |
| `created_at` | TEXT | not null | Creation time (UTC). |
| `edited_at` | TEXT | - | Edit time. |
| `deleted_at` | TEXT | - | Soft delete. |

#### Table `adjustments`

Per-member grade adjustment in group mode (GR-25). @tbl:db-adjustments lists its columns.

Table: Columns of `adjustments` {#tbl:db-adjustments widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `challenge_id` | INTEGER | not null | The challenge. |
| `group_id` | INTEGER | not null | The member's group. |
| `user_id` | INTEGER | not null | The member. |
| `points` | REAL | not null | -100 to +100. |
| `note` | TEXT | not null | Required reason. |
| `actor_id` | INTEGER | not null | Teacher. |
| `at` | TEXT | not null | Time of the event (UTC). |

### Chat {#sec:db-g8}

#### Table `channels`

Chat channels. @tbl:db-channels lists its columns.

Table: Columns of `channels` {#tbl:db-channels widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `challenge_id` | INTEGER | - | The challenge. |
| `group_id` | INTEGER | - | Id of the group. |
| `kind` | TEXT | not null; one of announcements, general, challenge, group | `announcements`, `general`, `challenge` or `group`. |
| `name` | TEXT | not null | Channel name. |
| `archived` | INTEGER | not null; default 0 | 1 = frozen for everybody (H-12). |
| `locked` | INTEGER | not null; default 0 | 1 = only the teacher posts. |
| `slow_mode_s` | INTEGER | not null; default 0 | Seconds between a user's posts. |
| `validators_read` | INTEGER | not null; default 1 | 1 = validators may read. |
| `created_at` | TEXT | not null | Creation time (UTC). |

Indexes: `channels_global`; `channels_challenge`; `channels_group`.

#### Table `messages`

Chat messages. @tbl:db-messages lists its columns.

Table: Columns of `messages` {#tbl:db-messages widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | NULL = system |
| `channel_id` | INTEGER | not null; refers to channels.id | The channel. |
| `author_id` | INTEGER | - | Null for a system message. |
| `body` | TEXT | not null | Raw text, normalized (H-03). |
| `reply_to` | INTEGER | - | Message replied to. |
| `client_msg_id` | TEXT | - | Idempotency id from the browser; unique per author. |
| `created_at` | TEXT | not null | Creation time (UTC). |
| `edited_at` | TEXT | - | Edit time. |
| `deleted_kind` | TEXT | one of author, teacher | `author` or `teacher` when removed. |
| `pinned` | INTEGER | not null; default 0 | 1 = pinned. |
| `meta` | TEXT | not null; default '{}' | JSON: mentions, broadcast, system `{key, params}`. |

Indexes: `messages_channel`; `messages_author`; `messages_author_all`; `messages_pinned`.

#### Table `message_history`

Earlier texts of edited or removed messages. @tbl:db-message_history lists its columns.

Table: Columns of `message_history` {#tbl:db-message_history widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `message_id` | INTEGER | not null | The message. |
| `body` | TEXT | not null | Earlier text. |
| `changed_at` | TEXT | not null | When it changed. |
| `kind` | TEXT | not null; default 'edit' | `edit` or removal. |

#### Table `mentions`

Who is mentioned in which message. @tbl:db-mentions lists its columns.

Table: Columns of `mentions` {#tbl:db-mentions widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `message_id` | INTEGER | primary key | The message. |
| `user_id` | INTEGER | primary key | The mentioned user. |

Indexes: `mentions_user`.

#### Table `reactions`

Emoji reactions (one row per message, user and emoji). @tbl:db-reactions lists its columns.

Table: Columns of `reactions` {#tbl:db-reactions widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `message_id` | INTEGER | primary key | Id of the message. |
| `user_id` | INTEGER | primary key | Id of the user. |
| `kind` | TEXT | primary key | One emoji. |

#### Table `read_state`

How far each user has read each channel. @tbl:db-read_state lists its columns.

Table: Columns of `read_state` {#tbl:db-read_state widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `user_id` | INTEGER | primary key | Id of the user. |
| `channel_id` | INTEGER | primary key | Id of the channel. |
| `last_read_id` | INTEGER | not null | Newest message id read (never goes back, H-14). |

#### Table `mutes`

Mutes of users in a channel or everywhere. @tbl:db-mutes lists its columns.

Table: Columns of `mutes` {#tbl:db-mutes widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `user_id` | INTEGER | not null | Id of the user. |
| `channel_id` | INTEGER | - | Null = every channel. |
| `until` | TEXT | - | End of the mute (null = until lifted). |
| `actor_id` | INTEGER | not null | Teacher. |
| `reason` | TEXT | not null; default '' | Teacher's reason. |
| `created_at` | TEXT | not null | Creation time (UTC). |
| `lifted_at` | TEXT | - | Set when lifted. |
| `lifted_by` | INTEGER | - | Who lifted it. |

Indexes: `mutes_user`.

#### Table `notifications`

The bell: one row per thing a user should hear about. @tbl:db-notifications lists its columns.

Table: Columns of `notifications` {#tbl:db-notifications widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `user_id` | INTEGER | not null | Id of the user. |
| `kind` | TEXT | not null | Kind such as `eval_done`, `group_invite`, `commit_active`. |
| `payload` | TEXT | not null; default '{}' | JSON (never contains a final score before finalize). |
| `coalesce_key` | TEXT | - | Same key and unread: replaced by one row with a count. |
| `created_at` | TEXT | not null | Creation time (UTC). |
| `read_at` | TEXT | - | Read time. |

Indexes: `notifications_user`; `notifications_unread`.

#### Table `channel_events`

Change log of the chat for the poll: one row per new, edited, deleted, reacted or pinned message. @tbl:db-channel_events lists its columns.

Table: Columns of `channel_events` {#tbl:db-channel_events widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `seq` | INTEGER | primary key | Autoincrement; the poll cursor. |
| `channel_id` | INTEGER | not null | Id of the channel. |
| `message_id` | INTEGER | not null | Id of the message. |
| `kind` | TEXT | not null | `new`, `edit`, `delete`, `react` or `pin`. |

#### Table `message_attachments`

Photos of chat messages. @tbl:db-message_attachments lists its columns.

Table: Columns of `message_attachments` {#tbl:db-message_attachments widths=17,10,23,50}

| Column | Type | Constraints and default | Meaning |
|---|---|---|---|
| `id` | INTEGER | primary key | Primary key. |
| `channel_id` | INTEGER | not null | Id of the channel. |
| `uploader_id` | INTEGER | not null | Who uploaded it. |
| `message_id` | INTEGER | - | Null while waiting in the composer. |
| `blob` | TEXT | not null | Normalized JPEG blob. |
| `thumb_blob` | TEXT | not null | 640 px WebP blob. |
| `w` | INTEGER | not null | Width. |
| `h` | INTEGER | not null | Height. |
| `bytes` | INTEGER | not null | Size. |
| `created_at` | TEXT | not null | Creation time (UTC). |

Indexes: `attachments_message`; `attachments_pending`.


## The values of the outcome columns {#sec:data-values}

@tbl:categories lists the values of `eval_results.category`, the `message` text the student sees, and the colour.

Table: Values of `eval_results.category` {#tbl:categories widths=18,10,52,20}

| Category | State | Meaning | Rule |
|---|---|---|---|
| (empty) | ok | The run finished and was scored. | |
| `import_error` | own_fail | `miner.py` could not be imported, or has no class `Miner`. | R-04 |
| `init_error` | own_fail | `Miner()` raised, or the process died during init. | R-05 |
| `init_timeout` | own_fail | `init` took longer than `load_timeout_s`. | R-06 |
| `oom` | own_fail | The container was killed for memory. | R-07, R-34 |
| `crash` | own_fail | The miner raised or died on an image. | R-08 |
| `timeout` | own_fail | An image took longer than `image_timeout_s` (three times as long for the first three). Also counts as a latency fail. | R-09 |
| `too_slow` | own_fail | The run was stopped because p90 of the first 20 images exceeded twice the limit, or a final run failed the latency gate. | R-10, F-09 |
| `bad_output` | own_fail | The result is not a list of one frame with `frame_id` 0, or a frame has a wrong structure; `message` carries the path such as `boxes[3].x1`. | R-11, R-12 |
| `protocol` | own_fail | The miner damaged the protocol channel. | R-22 |
| `exited` | own_fail | The miner process ended with exit code 0 before the last image. | R-25 |
| `server` | grey | Engine, snapshot or harness problem; retried once. | R-01, R-02 |
| `server_busy` | grey | Stopped as too slow while the hub PC was busy (echo check). | R-10, R-31 |
| `server_restart` | grey | The eval's deadline passed while the hub was down or the worker died. | L-29 |
| `scoring_error` | grey | A bug in the hub's scoring; predictions are kept so a re-score repairs it. | R-03 |
| `no_gt` | grey | No class has ground truth in this sample. | I-09, M-12 |
| `image_problem` | grey | Every model failed on the same image. | R-32 |
| `init_timeout_mass` | grey | At least half of the results of the eval timed out in init. | R-06 |
| `excluded_latency` | grey | Created at once for an entrant whose commit has a settled latency exclusion; `excluded` is set too. | T-13 |

The column `excluded` is separate from the outcome. It is `excluded_latency` (created with the result), `invalidated`
(the commit was invalidated, C-40), or the teacher's reason (the entrant was left out of the final, F-08). A result
with `excluded` set is not counted anywhere.

## Files under `data/` {#sec:data-files}

Table: Files and folders under the data folder {#tbl:data-files widths=26,14,60}

| Path | Mode | Content |
|---|---|---|
| `hub.sqlite`, `hub.sqlite-wal`, `-shm` | normal | The database. |
| `hub.lock` | normal | Lock file; a second hub on the same folder exits with code 4 (O-20). |
| `config.toml` | 0600 | Settings that need a restart and the Gogs bot token. |
| `SETUP_CODE.txt` | normal | One-time first-teacher code; deleted after setup. |
| `blobs/ab/cdef…` | normal | Content-addressed files (images, thumbnails, avatars, chat photos, predictions, timings, logs). |
| `snapshots/<commit id>/` | normal | The accepted files of one commit (read-only copy; hard links into `blobs/`). |
| `tmp/` | normal | Uploads in progress (names start with `up-`), staging, the decrypted copy during a restore; cleaned hourly after one hour. `tmp/imports/` keeps the zip of a YOLO import until it is done. |
| `backups/` | 0600 | Fallback backup folder (the normal one is `/opt/challenge-hub/backups`). |
| `certs/` | normal | `cert.pem` and `key.pem` for HTTPS. |
| `logs/` | normal | Created by `ensure_dirs`; the hub's log is written by systemd to `/opt/challenge-hub/logs/hub.log`. |
| `watch/` | normal | Per-repository bare stores of the repo watch (`<repo id>.git`, objects only). |

## `config.toml` {#sec:data-config}

The file has four sections and one more for backups. The hub creates it with comments on first start and reads it only at
start. A wrong value exits with code 3 and a message that names the key (O-19).

Table: Keys of `config.toml` {#tbl:config-keys widths=22,14,14,50}

| Section and key | Type | Default | Meaning and check |
|---|---|---|---|
| `[server] host` | text | `0.0.0.0` | Address to listen on (all network cards). |
| `[server] port` | integer | `8090` | Must be 1 to 65535. |
| `[server] https_cert`, `https_key` | text | empty | Paths of the certificate and key; when empty, `data/certs/cert.pem` and `key.pem` are used if both exist. A bad certificate exits with code 3. |
| `[server] log_level` | text | `info` | One of `debug`, `info`, `warning`, `error`. |
| `[site] timezone` | text | empty | Site time zone (for example `Asia/Tokyo`); empty means the OS zone, else UTC. Decides eval hours and the daily commit limit. |
| `[gogs] base_url` | text | empty | Address of the school Gogs; must start with `http://` or `https://`; a trailing slash is removed. |
| `[gogs] aliases` | list of text | `[]` | Other addresses of the same Gogs that students may paste. |
| `[gogs] bot_user` | text | `challenge-bot` | Name of the bot account. |
| `[gogs] bot_token` | text | empty | The bot token. Set from Admin › Gogs; never returned by the API. |
| `[engine] docker` | text | `docker` | Path of the docker command. |
| `[engine] host` | text | empty | Engine address such as `unix:///run/chub-engine.sock`; empty means the docker default. |
| `[engine] sandbox_image` | text | `chub-sandbox:1` | Name of the sandbox image. |
| `[engine] eval_cores` | list of integers | `[]` | Cores the sandbox may use; empty means all but core 0. |
| `[backup] passphrase` | text | empty | Optional backup passphrase (8 to 200 characters, one line); losing it makes encrypted backups useless. |

## Site settings {#sec:data-site}

Site settings are rows of the table `settings`, changed by **Admin › Site settings** (`PATCH /api/admin/settings`); every
change is audited and revertable.

Table: Site settings {#tbl:site-settings widths=22,12,16,50}

| Key | Type | Default | Meaning |
|---|---|---|---|
| `site_name` | text | `Challenge Hub` | Name in the header and on the sign-in page. |
| `signup_open` | true/false | `true` | When false, sign-up is refused (`signup_closed`). |
| `default_theme` | text | `midnight` | Theme of users who chose none. |
| `hidden_themes` | list of text | `[]` | Themes removed from the gallery. |
| `nickname_scripts` | list of text | `["LATIN"]` | Alphabets allowed in nicknames and group names (they must exist in the fonts). |
| `allowed_hosts` | list of text | `[]` | Host names accepted besides IP addresses and `localhost` (DNS-rebinding guard). |
| `per_ip_limits` | true/false | `true` | Per-address limits on sign-in and sign-up; the Windows self-test switches it off behind the port proxy (S-02). |
| `verify_repo_default` | text | `tv-verify` | Repository that holds `.verify` for students. |

## Runtime state in `settings` {#sec:data-state}

The same table keeps state that the code writes itself. These keys are not edited by hand.

Table: State keys in the table `settings` {#tbl:state-keys widths=26,22,52}

| Key | Written by | Meaning |
|---|---|---|
| `sandbox_ok` | `ops.selftest`, `machine` | True when the last self-test passed and the engine answers; evals are skipped when false. |
| `sandbox_engine_down` | `machine.check_engine` | True while the engine does not answer (banner "Sandbox down"). |
| `needs_calibration` | `machine`, `challenges.update`, `ops.restore` | True after a move to another PC or a change of `cores` or `memory_mb`; live evals wait. |
| `echo_baseline_ms` | `ops.selftest` | The echo overhead measured at calibration; the baseline of the host-busy check (+5 ms). |
| `recal_at_eval_count` | `machine.recalibrate_if_due` | Number of live evals at the last recalibration (every 20). |
| `selftest_last` | `ops.selftest` | Time, result and failed checks of the last self-test. |
| `sandbox_image_id` | `ops.selftest` | Id of the loaded sandbox image. |
| `engine_disk` | `machine.check_engine_disk` | State (`ok`, `low`, `full`), free GB and time of the last engine-disk check. |
| `default_cores_per_run` | (read only) | Cores per run assumed when sizing the worker pool at start (default 2). |
| `gogs.health` | `watch` | State of the Gogs link for the banner: ok, unreachable, token_rejected, forbidden. |
| `clock_jump` | `scheduler.check_clock_jump` | Time and size of the last clock jump. |
| `backup_status` | `ops.nightly` | Result of the last nightly backup (ok, time, path, warnings or error). |
| `backup_dir` | (read only) | Optional backup folder chosen by the teacher. |
| `signup_refused` | `api.auth.signup` | Count and time of refused sign-ups from one address (shown in Needs you). |
| `skip_next_slot:<challenge id>` | `scheduler.toggle_skip_next` | True when the next slot is to be skipped. |
| `last_skipped_slot:<challenge id>` | `scheduler` | Time of the last skipped slot, so a skipped slot is not tried again. |
| `code_public:<challenge id>` | `api.validators.code_public` | True when the teacher made the code public after finalize. |
| `chan_events_floor` | `channel` | Oldest event number still kept in `channel_events`; an older poll cursor gets a reset. |
| `demo.branches` | `demo` only | Branches of the simulated Gogs. |

The table `meta` holds `schema_version`, `machine_id`, `config_hash` and `config_view`.

## Challenge settings {#sec:db-challenge-settings}

A challenge has columns and a JSON document of settings. The columns are `title`, `spec_md`, `classes`, `mode`,
`visibility`, `repo_name`, `verify_repo`, `start_at` and `end_at` (the fields of `COLUMN_FIELDS`); everything else is
one of the 50 settings below. Only values that differ from the default are stored. `challenges.update` validates every
key against its `Spec` (type, range, choices, extra check) and answers `unknown_setting`, `setting_type`,
`setting_range`, `setting_choice` or `setting_<problem>`. Cross-checks refuse a save when `end_at` is not after
`start_at` (L-03), the end is closer than the next eval (L-05, L-12), `min_evals` exceeds `window_k` in `last_k` mode
(W-02), `group_min` exceeds `group_max`, the weights name a pillar the preset does not have, or θ is below the
empty-model raw score (M-06).

Rules for the columns: `classes` (1 to 100 unique keys of letters, digits, `.`, `_`, `-`) and `mode` cannot change after
the draft (I-17, GR-01); `start_at` cannot change after the draft (L-05); the short name is 3 to 40 lowercase letters,
digits and dashes; repository names match `[A-Za-z0-9][A-Za-z0-9._-]{0,99}`; the task text is at most 50,000 characters.

### Period settings

@tbl:cs-period lists the 2 settings of this group.

Table: Challenge settings, group Period {#tbl:cs-period widths=17,10,10,14,10,39}

| Key and label | Type | Default | Range or choices | Effect of a change | Meaning |
|---|---|---|---|---|---|
| `pause_blocks_commits` (Pause blocks commits) | true/false | `true` | - | - | While paused, commit requests are refused with `paused_commits_closed` (L-07, C-12). Check repo still works. |
| `extend_on_pause` (Pause extends end time) | true/false | `false` | - | - | On resume the paused time is added to `end_at` (L-08). |

### Eval cycle settings

@tbl:cs-eval-cycle lists the 4 settings of this group.

Table: Challenge settings, group Eval cycle {#tbl:cs-eval-cycle widths=17,10,10,14,10,39}

| Key and label | Type | Default | Range or choices | Effect of a change | Meaning |
|---|---|---|---|---|---|
| `interval_min` (Interval X in minutes) | integer | `15` | 2 to 1440 | - | Distance of eval slots. A change affects future slots only; the slot grid restarts from the last eval (L-15). Also the live-eval deadline. |
| `n_images` (Images per eval N) | integer | `50` | 1 to 2000 | - | Target size of a live eval. A pool smaller than N but at least max(10, N/2) is used whole (I-01). |
| `eval_hours` (Eval hours) | JSON object | `{"enabled":false,"days":[0,1,2,3,4],"start":"08:00","end":"18:00"}` | checked by a rule (see meaning) | - | JSON `{enabled, days[0-6, Monday 0], start, end}`; slots outside the window are skipped (L-24). Times use the site time zone. |
| `quick_check` (Quick check) | true/false | `true` | - | - | After a commit becomes active, a quick eval on the images of the last live eval is allowed (never counted, T-08). |

### Entry settings

@tbl:cs-entry lists the 7 settings of this group.

Table: Challenge settings, group Entry {#tbl:cs-entry widths=17,10,10,14,10,39}

| Key and label | Type | Default | Range or choices | Effect of a change | Meaning |
|---|---|---|---|---|---|
| `group_min` (Group size minimum) | integer | `2` | 1 to 20 | - | Smallest approved group; must not exceed `group_max`. |
| `group_max` (Group size maximum) | integer | `4` | 1 to 20 | - | Largest group. |
| `group_proposals` (Students may propose groups) | true/false | `false` | - | - | Switches student proposals on (GR-07). |
| `allow_leader_repo` (Allow leader repo) | true/false | `false` | - | - | Declared (fallback "leader's own repo", off by default); no code reads it at the time of writing. |
| `join_open` (Joining open) | true/false | `true` | - | - | When off, students cannot join (E-02). |
| `join_filter` (Join filter) | JSON object | `{"cohorts":[],"class_ids":[]}` | checked by a rule (see meaning) | - | JSON `{cohorts[], class_ids[]}`; empty lists mean everybody (E-03). |
| `group_channel_validators` (Validators read group channels) | true/false | `true` | - | - | Whether validators may read group channels (H-23). |

### Leaderboard settings

@tbl:cs-leaderboard lists the 10 settings of this group.

Table: Challenge settings, group Leaderboard {#tbl:cs-leaderboard widths=17,10,10,14,10,39}

| Key and label | Type | Default | Range or choices | Effect of a change | Meaning |
|---|---|---|---|---|---|
| `window_mode` (Window by) | text | `last_k` | `last_k` or `last_hours` | - | `last_k` or `last_hours` (W-06). |
| `window_k` (Window K) | integer | `30` | 1 to 1000 | - | Number of counted evals in the window. |
| `window_hours` (Window hours D) | integer | `24` | 1 to 1440 | - | Used when `window_mode` is `last_hours`. |
| `min_evals` (Minimum evals) | integer | `30` | 1 to 1000 | - | Counted evals needed before the score is official; must not exceed K in `last_k` mode (W-02). |
| `drop_zeros` (Drop up to Z zeros) | integer | `2` | 0 to 100 | - | Oldest zeros dropped from the mean, never below the minimum (W-03). |
| `warmup_zeros` (Warm-up leading zeros) | integer | `0` | 0 to 100 | - | Leading zeros (oldest) dropped first. |
| `final_formula` (Final formula) | text | `final` | `final` or `blend` | - | `final` = final eval score; `blend` = α·window + (1-α)·final (F-10). |
| `blend_alpha` (Blend alpha) | number | `0.5` | 0.0 to 1.0 | - | Weight α of the window score in the blend. |
| `names` (Show) | text | `nickname` | `nickname` or `name` | - | `nickname` or `name` on the board (names are never shown to students in nickname mode). |
| `students_see_others` (Students open others' cards) | true/false | `false` | - | - | Lets classmates open other entrants' results (no logs). |

### Limits settings

@tbl:cs-limits lists the 9 settings of this group.

Table: Challenge settings, group Limits {#tbl:cs-limits widths=17,10,10,14,10,39}

| Key and label | Type | Default | Range or choices | Effect of a change | Meaning |
|---|---|---|---|---|---|
| `commits_per_day` (Commits per day) | integer | `3` | 1 to 100 | - | Counted commits per entrant per local day (C-08). |
| `cores` (CPU cores per run) | integer | `2` | 1 to 64 | - | Whole cores of one slot. A change after open forces calibration (L-20). |
| `memory_mb` (Memory per run (MB)) | integer | `4096` | 512 to 65536 | - | Container memory limit; swap equals memory. A change after open forces calibration. |
| `latency_ms` (Latency limit (ms)) | number | `200.0` | 1 to 60000 | - | Limit for the latency statistic per image. Future evals only, unless re-judged (L-19). |
| `latency_q` (Latency percentile) | number | `0.95` | 0.5 to 1.0 | - | Quantile of the timed images (default 0.95). |
| `load_timeout_s` (Load timeout (s)) | integer | `60` | 5 to 600 | - | Time allowed for `init` (importing `miner.py` and building `Miner`). |
| `image_timeout_s` (Image timeout (s)) | number | `5.0` | 0.5 to 120 | - | Hard limit per image; three times as long for warm-up images. The load test uses three times this value. |
| `max_model_mb` (Model size cap (MB)) | integer | `50` | 1 to 1024 | - | Cap for one file and for the total of a repository commit. |
| `max_boxes` (Max boxes per image) | integer | `300` | 1 to 10000 | - | More boxes are cut to the most confident ones (R-18). |

### Scoring settings

@tbl:cs-scoring lists the 6 settings of this group.

Table: Challenge settings, group Scoring {#tbl:cs-scoring widths=17,10,10,14,10,39}

| Key and label | Type | Default | Range or choices | Effect of a change | Meaning |
|---|---|---|---|---|---|
| `preset` (Preset) | text | `sn44` | `sn44` or `coco` | re-score | `sn44` or `coco`. A change re-scores (L-18). |
| `weights` (Pillar weights) | JSON object | `{"map50":0.6,"fp":0.4}` | checked by a rule (see meaning) | re-score | JSON `{pillar: weight}` with pillars `map50`, `map50_95` (coco only), `fp`, `precision`, `recall`, `f1`; must sum to 1 (M-09). |
| `theta` (θ (theta)) | number | `40.0` | 0 to 100 | re-score | Subtracted from the raw score. Not below the empty-model raw score (M-06); the default 40.0 equals it for the default weights. |
| `beta` (β (beta)) | number | `1.0` | 0 to 100 | re-score | Multiplier of the part above θ. |
| `floor` (Floor) | number | `0.0` | 0 to 100 | re-score | Minimum of the part above θ before β (default 0). |
| `streak_len` (Latency streak length) | integer | `3` | 1 to 3 | - | Failures in a row that exclude a model (1 to 3, default 3). |

### Reveal settings

@tbl:cs-reveal lists the 4 settings of this group.

Table: Challenge settings, group Reveal {#tbl:cs-reveal widths=17,10,10,14,10,39}

| Key and label | Type | Default | Range or choices | Effect of a change | Meaning |
|---|---|---|---|---|---|
| `reveal_live_images` (Live: images) | true/false | `true` | - | - | Members may see the images of live evals; shown images are marked revealed. |
| `reveal_live_gt` (Live: ground truth) | true/false | `true` | - | - | Members may see ground-truth boxes of live evals. |
| `reveal_live_logs` (Live: logs) | true/false | `true` | - | - | Members may read the run log of live evals. |
| `reveal_final_after` (Reveal final after finalize) | true/false | `true` | - | - | After finalize, members see the final pool images, boxes and logs; those images become revealed (F-19). |

### Integrity settings

@tbl:cs-integrity lists the 8 settings of this group.

Table: Challenge settings, group Integrity {#tbl:cs-integrity widths=17,10,10,14,10,39}

| Key and label | Type | Default | Range or choices | Effect of a change | Meaning |
|---|---|---|---|---|---|
| `tiebreak_threshold` (Tie threshold (score points)) | number | `3.9` | 0 to 100 | - | Largest score difference counted as "within" (default 3.9 = SN44 0.039 × 100, B-04). |
| `tiebreak_recent_n` (Recent sample size) | integer | `10` | 1 to 100 | - | Most recent common evals compared. |
| `tiebreak_recent_min` (Recent minimum) | integer | `8` | 1 to 100 | - | Common evals needed in the recent sample. |
| `tiebreak_recent_diffs` (Recent differences) | integer | `2` | 1 to 100 | - | Differing evals that make the models different. |
| `tiebreak_hist_n` (Historical sample size) | integer | `10` | 1 to 100 | - | Older common evals compared (hash-ordered). |
| `tiebreak_hist_min` (Historical minimum) | integer | `8` | 1 to 100 | - | Common older evals needed. |
| `tiebreak_hist_diffs` (Historical differences) | integer | `3` | 1 to 100 | - | Differing evals that make the models different. |
| `copy_placement` (Copy placement) | text | `below` | `below` or `exclude` | - | `below` = copy ranked right under the original with a chip; `exclude` = copy left out of the ranking (B-20). |



# Algorithms {#sec:alg}

This chapter explains every calculation that decides a score, a rank, a latency verdict, a slot or a pool, with the
formulas and the order of the steps. Developers need it to change scoring safely; teachers and reviewers can use it to
check a number on the board. Every statement is taken from the code named in the section and from the rule IDs of
`docs/edge-cases.md`. All formulas were implemented from scratch from the published SN44 description; no TurboVision
code is used (AD-11 in the Software Architecture Document, CHUB-SAD).

## The scoring pipeline {#sec:alg-pipeline}

@fig:scoring shows the order: parse the answer of the miner, match boxes to ground truth, compute the pillars, combine
them into the raw score, apply θ, β and the floor, and finally put the scores of many evals into a window.

![Scoring: parse, match, mAP and FP pillars, raw score, θ and β, window](../assets/diagrams/dg-scoring.png){#fig:scoring width=95%}

Everything in this chapter up to the window is a pure function of its arguments. All scores are floating-point numbers on
a scale of 0 to 100, stored with full precision. Two decimals are only for display; ranks use the full value (M-13).

## Parsing a miner answer {#sec:alg-parse}

`scoring.parse.parse_frame(raw, w, h, n_classes, max_boxes)` turns the frame the harness returned into clean boxes. The
harness has already checked that the miner returned a list with exactly one item, that the item is a dictionary and that
`frame_id` is 0; otherwise the run is red `bad_output` with a fixed detail word (`not_list`, `wrong_length`, `not_dict`,
`bad_frame_id`). Then the parser checks, in this order:

1. **Structure.** `raw` must be a dictionary and `raw["boxes"]` a list or tuple. Every box must be a dictionary with the keys `x1`, `y1`, `x2`, `y2` and `cls_id`; the four coordinates must be real numbers (a boolean is not a number); `conf`, when present, must be a number. Any violation makes the whole frame a *structural error* with the path of the first problem, such as `boxes[3].x1`. The run becomes red `bad_output` and the message carries the path (R-11, R-12).
2. **Value rules**, per box. A box that breaks one of them is dropped and counted; the run is not failed (R-13 to R-18):

Table: Value rules of the parser {#tbl:parse-rules widths=18,44,38}

| Order | Condition | Result |
|---|---|---|
| 1 | A coordinate is NaN or infinite (huge integers count as infinite) | dropped, counted as `nonfinite` (R-13) |
| 2 | `x2 < x1` or `y2 < y1` | dropped, counted as `swapped` (R-15) |
| 3 | `x2 == x1` or `y2 == y1` | dropped, counted as `zero_area` (R-14) |
| 4 | The box is clipped to `[0, w] x [0, h]`; if the clipped width or height is zero | dropped, `zero_area`; otherwise kept and counted as `clipped` (R-14) |
| 5 | `cls_id` is not an integer or an integral float (1.0 becomes 1), is a boolean or string, or is outside `0 .. n_classes-1` | dropped, counted as `bad_class` (R-16) |
| 6 | `conf` missing | set to 1.0, counted as `conf_missing` (R-17) |
| 7 | `conf` is NaN or infinite | dropped, counted as `bad_conf` (R-17). Other finite values, including negative and above 1, are kept. |
| 8 | More than `max_boxes` boxes remain | the `max_boxes` with the highest `conf` are kept (ties keep the earlier box), the rest counted as `truncated`; the original order is restored (R-18) |

Extra keys, polygons and keypoints are ignored (R-20). An empty list of boxes is valid and is scored (R-19). The counters
`invalid` (nonfinite, swapped, zero_area, bad_conf), `bad_class`, `truncated` and `conf_missing` are stored in
`eval_scores.counts` and shown as warnings in **Check repo** (R-15, R-17).

## SN44 pillars {#sec:alg-sn44}

`scoring.sn44.pillars(gts, preds, n_classes)` computes, for one entrant on one eval, these values (all 0 to 100):
`map50`, `fp`, `precision`, `recall` and `f1`, plus per-class numbers and counters. The default preset uses `map50` and
`fp`.

### Adaptive IoU threshold {#sec:alg-adaptive}

A prediction matches a ground-truth (GT) box only if its IoU reaches a bar that depends on the size of that GT box. Let
`r` be the area of the GT box divided by the area of the (normalized) image. The bar `T(r)` is piecewise linear in
`log10(r)` between four anchors and is flat outside them:

```
anchors (r, T):   (0.0005, 0.30)   (0.01, 0.50)   (0.05, 0.50)   (0.25, 0.70)
r' = clamp(r, 0.0005, 0.25)
T(r) = linear interpolation of T over log10(r') between the two neighbouring anchors
```

@tbl:adaptive gives values computed by the code. Small boxes need less overlap, boxes of 1 to 5 percent of the image
need 0.50, large boxes need more.

Table: Required IoU by GT size {#tbl:adaptive widths=34,22,44}

| GT area / image area | Required IoU | Remark |
|---|---|---|
| 0.0005 or smaller | 0.3000 | lower anchor |
| 0.001 | 0.3463 | |
| 0.003 | 0.4196 | |
| 0.01 to 0.05 | 0.5000 | flat part |
| 0.1 | 0.5861 | |
| 0.15 | 0.6365 | |
| 0.25 or larger | 0.7000 | upper anchor |

### Matching {#sec:alg-match}

Matching never crosses images. For each image the steps are:

1. Rank predictions by `(-conf, box index)`. Across the whole eval the global order is `(-conf, image index, box index)` (M-10); the sort is stable.
2. For each prediction in that order, look at the unmatched GT boxes of the same class whose IoU is at least 0.30 (the lowest bar). Take the one with the highest IoU; on equal IoU the lowest GT index wins (M-11).
3. The prediction is a true positive (TP) only if that IoU reaches the bar `T` of that chosen GT box. If not, the prediction is a false positive (FP) and the GT box stays free for a later prediction. The code does not try a second GT box for the same prediction.

### mAP50 {#sec:alg-map}

For every class `c` that has at least one GT box in the eval:

```
sort the predictions of class c by (-conf, image index, box index) and keep the TP flags
precision_k = (number of TP among the first k) / k
envelope_k  = max over j >= k of precision_j            (running maximum from the right)
AP_c = (sum of envelope_k over every k that is a TP) / (number of GT boxes of class c)
mAP50 = 100 x mean of AP_c over the classes with GT
```

A class with GT boxes but no predictions has AP 0 and is included (M-02). A class with predictions but no GT is left out
of the mean, and its predictions still count as false positives (M-03, I-10). If no class has GT, the eval is not
scoreable: the result is GREY `no_gt` (M-12, I-09).

### FP pillar {#sec:alg-fp}

```
FP_count = number of predictions that are not TP, over all images and classes
FPPI     = FP_count / number of images
FP pillar = 100 x max(0, 1 - FPPI / 10)
```

The pillar is 100 with no false positives and reaches 0 at ten false positives per image (`FPPI_ZERO_AT = 10`). With no
images the pillar is 0 (M-04). A model that predicts nothing has FP pillar 100, which is why θ is limited (see
@sec:alg-compose).

### Precision, recall and F1 {#sec:alg-prf}

```
precision = 100 x TP / (TP + FP)          shown as "-" when TP + FP = 0 (M-05)
recall    = 100 x TP / (total GT boxes)   shown as "-" when there is no GT (M-05)
F1 pillar = 100 x mean over images of  mean over t in {0.3, 0.5} of  2 x hits_t / (n + m)
```

For the F1 pillar, per image the predictions (`n`) and GT boxes (`m`) are paired one-to-one by the Hungarian method on
the IoU matrix, ignoring class. `hits_t` counts pairs with IoU at least `t`. An image with no GT and no predictions
scores 1.0, and an image with only one side scores 0 (M-01).

### A worked example {#sec:alg-example}

Two images of 100 by 100 pixels. Image `a` has GT box A1 (class 0, area 0.16, bar about 0.64) and A2 (class 1, area 0.09,
bar about 0.57). Image `b` has GT box B1 (class 0, area 0.16). The miner returns:

Table: Example predictions and their result {#tbl:example-pred widths=10,12,12,12,54}

| Image | Class | Confidence | Result | Why |
|---|---|---|---|---|
| a | 0 | 0.9 | TP | IoU with A1 is 0.95, above 0.64 |
| a | 0 | 0.8 | FP | the only class-0 GT box of the image is taken; box lies where A2 (class 1) is |
| a | 1 | 0.3 | FP | no overlap with A2 |
| b | 0 | 0.7 | TP | IoU 1.0 with B1 |
| b | 0 | 0.6 | FP | no GT left |

Class 0: ranked flags are TP, FP, TP, FP (by confidence 0.9, 0.8, 0.7, 0.6), precision 1, 0.5, 0.667, 0.5, envelope 1,
0.667, 0.667, 0.5, so `AP_0 = (1 + 0.667) / 2 = 83.33`. Class 1: `AP_1 = 0`. Then `map50 = 41.67`. There are 3 false
positives in 2 images, so `FPPI = 1.5` and the FP pillar is `100 x (1 - 0.15) = 85`. Precision is 40, recall 66.67 and F1
73.33 (the code returns exactly these numbers). With weights 0.6 and 0.4: `raw = 0.6 x 41.67 + 0.4 x 85 = 59.0`, and
with θ = 40, `after = 19.0`.

## The COCO preset {#sec:alg-coco}

The preset `coco` is for classes that want the standard COCO number. `scoring.coco_map.evaluate` returns `map50_95`,
`map50` and per-class values and reproduces the arithmetic of pycocotools' `COCOeval(bbox)` exactly; pycocotools is
not imported at run time (only parity tests use it). Its quirks, all on purpose:

- boxes are converted to `x, y, w, h` first, and the right edge is `x + (x2 - x1)`;
- per image and class, detections are sorted by score with a stable sort and cut to 100 (`MAX_DETS`);
- IoU thresholds are 0.50, 0.55, ..., 0.95; a detection takes, among the unmatched GT boxes whose IoU is at least `min(t, 1 - 1e-10)`, the one with the highest IoU, and on equal IoU the *last* such GT box (this differs from the SN44 preset, which prefers the lowest index);
- precision is sampled at 101 recall points (0.00 to 1.00) with the running maximum from the right;
- classes without GT are left out; if no class has GT the result is 0 and the eval is GREY (M-12).

With preset `coco` the hub computes the COCO values for `map50_95` and `map50` and takes `fp`, `precision`, `recall` and
`f1` from the SN44 functions (`evals.score_predictions`). Weights may then use `map50_95`; with preset `sn44` a weight on
`map50_95` is refused (`setting_unknown_pillar`).

## Raw score, θ, β and floor {#sec:alg-compose}

`scoring.compose.score(pillars, weights, theta, beta, floor)` returns `(raw, after)`:

```
raw   = sum over pillars of  weight_i x pillar_i      (weights >= 0, sum = 1 within 1e-9)
after = beta x max( max(raw - theta, 0), floor )
```

Defaults: weights `map50` 0.6 and `fp` 0.4, θ 40, β 1, floor 0. The board card shows `raw → after`. If `raw` is not above
θ the result is `floor` times β, which is 0 by default (M-07, M-08). A weight of 0 means the pillar is not used and not
required. A missing pillar with a positive weight is a configuration error (`pillar_missing`).

**The empty-model rule (M-06).** A model that outputs nothing has FP pillar 100 and mAP 0, so its raw score is
`w_FP x 100`. For the default weights that is 40, which is why the default θ is 40. `compose.check_theta` refuses to
save a θ below `w_FP x 100` (error `theta_below_empty_model` with the minimum), because otherwise doing nothing would
score points. Example: the SN44 board that inspired the hub fits weights 0.6 and 0.4 with θ = 36.25: mAP 75 and FP 100 give
`raw = 85` and `after = 48.75`. The hub refuses θ = 36.25 for these weights, because the minimum is 40; with θ = 40
the same model gets `after = 45`.

**Changing the configuration.** A change of `preset`, `weights`, `theta`, `beta` or `floor` adds 1 to
`challenges.score_config_version` and queues the job `rescore_challenge`. The job recomputes every finished eval from the
stored predictions with the frozen label versions and writes new rows in `eval_scores` (the old rows get `current = 0`
and stay for a revert). Results that are red keep score 0; a result that was GREY because of a scoring error is repaired
if the new computation works (R-03). A manual full re-score (**Re-score**) first moves each eval to the latest
reviewed label version of its images (F-12, I-04), freezes those versions and then re-scores.

## Latency {#sec:alg-latency}

Latency is a gate and never part of the score (M-16). It is judged per run from the host-measured time of each image.

### Timing {#sec:alg-timing}

For each image the driver measures the round trip from sending the image to receiving the answer with
`time.perf_counter` and subtracts the median echo overhead measured before any student code ran:
`ms = max(round_trip - echo_median, 0)`. The first images are warm-up and not timed:

```
warmup_for(n) = max(0, min(3, n - 3))     # n = measured images; 3 normally, fewer if tiny
timed = measurements after the first warmup_for(n)
```

### The percentile {#sec:alg-percentile}

```
p = sorted(timed)[ ceil(q x n_timed) - 1 ]          q = latency_q (default 0.95), n_timed >= 1
```

The rounding `round(q x n, 9)` before `ceil` protects against floating-point noise (0.95 x 20 is 19.000000000000004).
With no timed image the verdict is "not measured". Example: 50 images, 3 warm-up, 47 timed, `ceil(0.95 x 47) = 45`, so p95
is the 45th smallest time.

### Classification {#sec:alg-latclass}

`latency.classify(p, limit, borderline=1.1)` gives:

- `pass` when `p <= limit` (equal passes, T-03);
- `borderline` when `limit < p <= 1.1 x limit`: the same images are run again in a second short run (the first 23 images) and the lower p is kept; `retimed` if the lower value passes, otherwise `fail`. If less than 60 s remain before the eval deadline the verdict is `not_measured` (T-05);
- `fail` above 1.1 x limit;
- `not_measured` when the hub PC was busy: the slowest echo of the run is more than 5 ms above `echo_baseline_ms` (R-31). The score is kept in that case.

The result is stored in `eval_results` as `latency_state` (`pass`, `fail`, `retimed`, `not_measured`) with `p50_ms`,
`p95_ms` (the chosen percentile) and `max_ms`.

### Hard stops during a run {#sec:alg-stops}

- An image that takes longer than `image_timeout_s` (three times as long for the first three) kills the container: red `timeout`, which also counts as a latency fail and a streak step (R-09).
- After 20 images, if images are still left and the p90 of the timed images exceeds twice the limit, the run stops: red `too_slow`. If the hub PC was busy (echo check), the result is GREY `server_busy` instead (R-10, R-31).
- In the final eval, a latency `fail` after the re-time scores 0 with category `too_slow`; predictions and timings are kept (F-09).

### The streak {#sec:alg-streak}

The streak counts consecutive failures of one `(entrant, content hash)` in live evals (T-01). Quick and final evals never
change it (T-08). `latency.update_streak(state, observation, content_hash)` is a pure transition:

Table: Streak transitions {#tbl:streak widths=30,40,30}

| Observation | Effect | Rule |
|---|---|---|
| A different content hash | The state restarts at 0 before anything else; the same content keeps its streak, so committing the same files again cannot clear it | T-01 |
| `pass` (also `retimed`) | Streak to 0 unless already 3 (a settled exclusion stays) | T-02 |
| `fail`, or a red hang (`timeout`, `too_slow`) | Streak plus 1, at most 3 | T-07 |
| a red crash, bad output, init error, out of memory | Streak to 0 unless already 3 | T-07 |
| `not_measured`, GREY, preflight, pause, limit changed | No change | T-06, T-08, T-09, T-10 |
| machine moved | A settled exclusion stays and gets a recheck flag; a building streak goes to 0 | T-11 |
| teacher clears | Streak 0, no recheck | T-12 |

`evals._streak` stores the state in the table `streaks`: `count` and `settled = count >= streak_len`. A settled
streak is final until the teacher clears it or new content arrives. A settled commit is not run in live evals: the roster
gives it an immediate GREY result `excluded_latency` (T-13). **Re-judge latency** (`evals.rejudge_latency`) judges every past
live result again from `timings_blob` with the current limit and percentile and rebuilds every streak with the same rules
(L-19).

### The latency dots {#sec:alg-dots}

The corner dot of a card (`board._latency_dots`, T-14) is computed per entrant by walking the results in eval order
and restarting a counter whenever the content hash changes:

- a GREY result or a result with no verdict is `not_measured`, except a red `bad_output`, which is `bad_output` and resets the counter;
- a `fail` raises the counter by 1 (at most 3) and the dot shows `1`, `2` or `3`;
- another red result resets the counter and shows `not_measured`;
- a pass resets a counter below 3 and shows `pass`; at 3 it stays `3`.

## The window and the ranking {#sec:alg-window}

`scoring.window.compute(points, k, min_evals, drop_zeros, warmup_zeros, mode, hours, now)` gives the window score of one
entrant. A point is one finished live eval with its after-θ score. In `board.build` the points are the entrant's results
that are not `excluded`; a red result counts with `after = 0`; a GREY result is marked grey and skipped.

1. Remove grey points and points without a finite score (W-04). Sort by start time, then by eval number.
2. Mode `last_k`: keep the last `k` points. Mode `hours`: keep the points that started within `hours` hours before `now` (W-06). In `last_k` mode `min_evals` larger than `k` is refused (W-02).
3. Let `n` be the number of points kept and `budget = max(0, n - max(1, min_evals))`.
4. Drop leading zeros: from the oldest point, drop zeros up to `warmup_zeros`, while the dropped count is below `budget`.
5. Drop more zeros: scanning from the oldest, drop up to `drop_zeros` further zero points, never beyond `budget` in total (W-03). A zero is a score within 1e-12 of 0.
6. `provisional` = the mean of the points that remain (none left: no score). `official` = the same mean if `n >= min_evals`, otherwise none (shown as "-", W-01).

Example: scores oldest first `0, 0, 0, 40, 45, 50, 35, 0` with `min_evals = 3`, `drop_zeros = 2`: `n = 8`, budget 5, the
two oldest zeros are dropped, and the mean of `0, 40, 45, 50, 35, 0` is 28.33 (the other zeros stay). With scores 10, 20,
30 and `min_evals = 5` the provisional score is 20 and there is no official score.

The window spans commits: a new commit does not reset it (W-05). A late joiner is counted from the first commit; missed
evals are not zeros (W-10). A latency-excluded, banned, test, frozen or baseline entrant has no official score (W-12,
W-08).

**Ranking** (`window.rank`, W-07). Entrants with an official score are sorted by `-round(official, 9)`, then by
first-seen (earlier first, unknown last), then by key; rank numbers are shared (1, 1, 3). Entrants without an official
score are listed after them, by provisional score, with no rank. The gold border "top in this eval" goes to every
entrant tied for the highest after score in that eval; GREY results are not counted (W-13).

**Copy placement.** With `copy_placement = below`, `board.build` moves each copy right under its original and renumbers
so that a copy never shares a rank with or ranks above its original; with `exclude` the copy has no official score and is
left out of the ranking (B-20).

**Final ranking** (`board._final_ranking`, F-01 to F-21). The score of an entrant is the `after` score of the final eval
(a red result counts as 0; no model, GREY or excluded results give no score). With `final_formula = blend` the score is
`alpha x window_official + (1 - alpha) x final`; an entrant without an official window score is not eligible and is shown
below the line (F-10). Sort by score, then by window score (F-16); ties share a rank. Copies follow the groups that stood at
the end (F-17).

## The tie-break {#sec:alg-tiebreak}

The tie-break applies in public challenges only (B-15). It decides which of two entrants with the same or nearly the
same model is the original. @fig:tiebreak shows the steps.

![Tie-break: same hash, recent and historical samples, first-seen, anchors](../assets/diagrams/dg-tiebreak.png){#fig:tiebreak width=95%}

### Comparing two entrants {#sec:alg-tie-compare}

`similarity.compare(a_scores, b_scores, cfg)` uses the after-θ scores of the evals in which both results came from the model each entrant has now
(B-16) and in which both scores are above 0. Let `common` be those evals sorted from newest to oldest.

1. **Recent sample.** Take the newest `recent_n` evals (default 10). If fewer than `recent_min` (default 8) exist, the verdict is "not enough evidence": not similar (B-03). Count the evals where `|a - b| > threshold`. If the count is at least `recent_diffs` (default 2), the models are different.
2. **Historical sample.** From the rest of `common`, take `hist_n` evals (default 10) ordered by `sha256(seed:eval key)`, with a fixed seed per challenge so that the sample never changes (B-17). If fewer than `hist_min` (default 8) exist, the verdict is "not enough evidence". If at least `hist_diffs` (default 3) differ, the models are different.
3. Otherwise the verdict is **same**.

The threshold is on the hub's 0 to 100 scale: SN44's 0.039, 0.041 and 0.05 times 100, default **3.9**
(`threshold_for_profile`). A difference exactly equal to the threshold counts as within (B-04); the code adds 1e-9 so float
noise cannot flip it. About 18 common evals are needed before a score-based match is possible.

The model hash shortcut: two commits with the same model hash are the same model at once (B-01) and need no further proof.

### Confirmation by predictions {#sec:alg-tie-confirm}

A score-based match counts only if the predictions agree, because honest models of similar skill can score alike for
many evals (found in the demo, B-02). `board._predictions_agree` takes the last three evals in which both entrants have an
`ok` result and compares the stored predictions image by image with `similarity.prediction_agreement`: boxes are paired
one-to-one by the Hungarian method on IoU (same class only), a pair is matched at IoU 0.5 or more, and

```
matched_fraction = 2 x matched / (boxes of A + boxes of B)
mean_iou         = mean IoU of the matched pairs
agree            = mean_iou >= 0.95 and matched_fraction >= 0.95  in every one of the three evals
```

Two models that both output nothing agree perfectly. A pair with the same model hash needs no confirmation.

### Groups and anchors {#sec:alg-tie-groups}

`similarity.group(entrants, cfg, overrides, baselines)` takes the entrants in rank order, best first:

1. An entrant whose verdict against a **baseline** is similar gets a `baseline` chip and takes no part in grouping; it is never flagged as a copy (B-13).
2. For each other entrant: if its model hash equals the hash of any member of an existing group, it joins that group (a copy of a copy, B-07). Otherwise it is compared with the **anchor** (the first member) of each group in turn and joins the first group where the verdict is similar; if none, it starts a new group. Comparing only with anchors means that A~B and B~C with A not similar to C leaves C outside A's group (B-06).
3. Inside a group the members are ordered by **first-seen** (B-08): the earliest `model_first_seen.seq` of that model hash in that entrant's repository, at any time and in any challenge (B-10); unknown sorts last. For a teacher upload, first-seen is the upload time (B-12). The first member is the original.
4. If two or more members share the earliest first-seen (the same poll) or all are unknown, nobody is demoted and the group shows a `teacher_decides` chip until the teacher stores an override (B-09, B-14).
5. Every member except the original is demoted: it gets a chip "same as #N" and is ranked below the original (or excluded).

A teacher override is stored per pair of model hashes as `same` or `different` and overrides the score test; it survives
recomputation (B-14). The grouping is recomputed after every eval, re-score and θ or β change, and a changed chip is
notified (B-18).

### First-seen from polling {#sec:alg-firstseen}

The repo watch polls every linked repository every 300 s. For each repository it fetches the new history of all branches,
walks the new commits parents-first (never using Git dates, G-32) and hashes their `.onnx` files into model hashes. The
first poll that sees a hash in a repository writes `model_first_seen(model_hash, repo_id)` with the next sequence number;
the row is unique and a force-push never deletes it (C-37). When two repositories show the same hash in the same poll,
a flag `first_seen_same_poll` is raised for the teacher (B-09). The model hash is the SHA-256 of the sorted `.onnx` file
hashes joined with newlines; file names do not matter. The content hash is the SHA-256 of `miner_sha256 + "\n" +
model_hash` and is used for the latency streak (optional files do not count, C-06).

## The bootstrap interval {#sec:alg-bootstrap}

`scoring.bootstrap.score_ci` gives the 95 percent interval of the final `after` score. It is hidden below 30 images
(`MIN_IMAGES`, M-15).

1. Draw `B = 1000` samples of the images with replacement, with a fixed seed so that the interval never flickers. A sample is the count of each image.
2. For the SN44 preset the TP and FP flags of each prediction are computed once (`sn44.analyze`); a sample only changes how many times each image appears. A prediction is repeated by the count of its image, GT counts are scaled the same way, and `map50`, FP pillar, precision, recall and F1 are recomputed with numpy. Equal-confidence copies sit next to each other (rank order: confidence, original image, box, copy). For the COCO preset the whole evaluation is run on each resample.
3. `raw` and `after` are computed for each sample with the entrant's weights, θ, β and floor.
4. The interval is the 2.5th and 97.5th percentile of the 1000 `after` values.

`statistically_tied(a, b)` is true when two intervals overlap; the board then shows "statistically tied" (M-15).

## Choosing the images of an eval {#sec:alg-sampler}

`evals.sample_live(ch, number, seed)` chooses the N images of a live eval (I-01 to I-15):

1. The **seed** is `HMAC-SHA256(challenge secret, "live:<number>")` in hex; the random generator is `random.Random(int(seed[:16], 16))`. The secret is stored per challenge and students cannot predict it (I-14).
2. The **usable pool** is the live pool: images that are accepted, have a reviewed label and are not excluded by a contributor conflict (V-08).
3. If the pool has fewer than `n_images` images and fewer than `max(10, n_images // 2)`, the slot is skipped as `pool_small` (I-01). Otherwise `n = min(n_images, pool size)` (the card shows "n/N").
4. Split the pool into images with GT boxes (positive) and without (negative). With no positive image the slot is skipped as `no_gt` (I-09). `want_pos = max(1, round(n x positives / pool))` (I-08).
5. Shuffle each list with the seeded generator and sort it (stably) by `uses`, the number of earlier finished evals that used the image: least used first, seeded order among equals (I-02).
6. Take `want_pos` positive images and then `n - taken` negative images, never taking a second image of a near-duplicate cluster (I-11). If fewer than `n` were taken, top up from what is left, still one per cluster.
7. Shuffle the chosen ids once: one seeded order, the same for everybody (I-15).

For the final eval (`sample_final`) every usable image of the final pool is used, in one seeded order of
`HMAC(secret, "final:<number>")`. `gt/store.pick_for_eval` is an older, similar implementation that only the tests call
(see technical debt in CHUB-SAD).

At creation, the transaction reads the latest reviewed label version of every chosen image (`label_versions_for`), marks
those versions frozen, and marks the images `ever_used` for live evals (I-07, I-13). When the eval ends as `done` or
`partial`, `uses` is increased (I-16) and, if the live reveal setting is on, the images become revealed.

### Perceptual hash and clusters {#sec:alg-phash}

The helper process computes a 64-bit hash for every image: convert to grayscale, resize to 32 by 32 pixels (Lanczos), take the
two-dimensional DCT-II, keep the 8 by 8 block of low frequencies, and set bit `i` when coefficient `i` is above the median of
the 63 coefficients without the DC term. The distance of two hashes is the Hamming distance. Two images with a distance of 8
or less are near-duplicates; `gt/store._assign_cluster` gives them one `cluster_id` (the smallest id of the group) and
merges clusters transitively (D-14). Exact duplicates (same stored bytes) are not stored twice (D-13).

## Slots, eval hours and core slots {#sec:alg-slots}

### Slot arithmetic {#sec:alg-slot-math}

`schedule.py` is pure. With `X = interval_min x 60` seconds and an `anchor`:

```
slot_k = anchor + k x X          for k >= 1
latest_due_slot(now) = anchor + floor((now - anchor) / X) x X      if now >= anchor + X, else none
```

The slot is used only if it is later than the last slot already created or skipped (`after`). Missed slots are never run
later: after a long outage only the latest due slot is considered (L-02, L-26). The anchor is the start time; after a
resume it moves to the resume time, so there is no burst (L-08); after an interval change it moves to the start of the last
eval (L-15). Example: start 09:00, X = 15 minutes. At 09:47 the latest due slot is 09:45; at 09:50 it is still 09:45
and, if that slot already ran, nothing happens until 10:00.

`next_slot` finds the next allowed slot after `now` for the countdown, skipping slots outside the eval hours, and gives
none at or after the end (L-24).

### Eval hours {#sec:alg-hours}

The setting `eval_hours` is `{enabled, days, start, end}` in the site time zone. `in_hours(t)` converts the UTC time to local
time and checks the weekday mask (Monday is 0) and the window `start <= time < end`. When `start > end` the window is
overnight and the part after midnight belongs to the previous day's window. `start == end` means the whole day. Slots are
UTC instants, so daylight-saving changes are safe; a repeated hour is deduplicated by the unique key
`(challenge, slot_utc)` (L-25, L-27).

### What the scheduler does with a due slot {#sec:alg-slot-decision}

For an `open` challenge `scheduler._maybe_live_eval` checks, in this order, and skips the slot (remembering it in
`last_skipped_slot`) for the first reason that applies:

Table: Skip reasons in order {#tbl:skip widths=8,18,54,20}

| Order | Reason | Condition | Audit row |
|---|---|---|---|
| 1 | `calibration` | `needs_calibration` is set | yes |
| 2 | `sandbox_down` | `sandbox_ok` is false | yes |
| 3 | `disk_low` | less than 5 GB free | yes |
| 4 | `engine_disk_low` | the engine disk is `full` (under 2 GB after clean-up) | yes |
| 5 | `outside_hours` | the slot is outside the eval hours | no |
| 6 | `teacher` | "skip next" was set (the flag is cleared) | yes |
| 7 | `busy` | an eval of this challenge is still created or running | yes |

If `create_eval` finds no active model or too few images it returns nothing and the slot is skipped as well (L-32, I-01).
No slot at or after `end_at` is used. **Run eval now** creates a counted eval without a slot (`slot_utc` empty) and the
grid continues from it.

### Core slots {#sec:alg-cores}

`runslots.CoreAllocator` holds the eval cores (`engine.eval_cores`, default every core except core 0). A run asks for
`cores` whole cores (challenge setting), waits until it is the best-ranked waiter and enough cores are free, takes the lowest
free core numbers, and returns them when it ends. The wait order is the rank of the run kind and then arrival:

```
final 0 < live 1 < quick check, calibration 2 < commit load test 3
  < audit re-run, pre-label 4 < repository check 5
```

A smaller, lower-ranked run never jumps ahead of a bigger, better-ranked one that is waiting (L-31). The number of parallel
eval workers is `len(cores) // cores` at least 1. The container gets `--cpuset-cpus` with those cores, `--cpus` equal to their
number, and thread environment variables (`OMP_NUM_THREADS` and others) set to the same number (R-30).

## Automatic split of images into pools {#sec:alg-autosplit}

`pools_auto.auto_split(challenge_id, image_ids, actor, sample=10, final_fraction=0.33)` decides and then calls
`store.assign_pool`, so all pool guards still apply. It is allowed only in `draft` or `scheduled` (`not_draft`, L-36).

1. **Candidates.** Skip, with a reason, images that do not exist, are not accepted and reviewed (`not_reviewed`), belong to a contributor who competes (`contributor_conflict`, V-08) or are already in a pool of this challenge (`already_in_pool`, L-41).
2. **Units.** Group candidates by `cluster_id`. A cluster moves as one unit and is never split (L-37). If mates of a cluster are already in two different pools, the cluster is skipped (`cluster_in_two_pools`); if they are in one pool, the new images follow them (`cluster_final_blocked` if that pool is final and the new images may not go to final).
3. **Final eligibility.** An image that was used, revealed, demoted or comes from a validator may not go to final, and neither may its cluster (L-38, I-07, V-09).
4. **Targets.** With `total` = images already in pools, planned and free:

```
final_target  = max(0, min(round(final_fraction x total) - already_final, free_images - 1))
sample_goal   = min(sample, total // 4)
sample_target = max(0, min(sample_goal - already_sample, free_images - final_images - 1))
live          = everything else
```

   If no final image exists yet and there is more than one free image, `final_target` is at least 1.
5. **Picking** (`_pick`). Units are sorted by `sha256("auto:<challenge id>:f" or ":s" + ":" + cluster id)`, so the same ids always give the same split (L-40). For final, one image of every class is taken first, rarest class first. A unit is taken only if it does not remove the last unit that holds a class from live (every class stays in live, L-39); a unit that would overshoot the target by more than it helps is skipped.
6. **Assign** in the order final, live, sample. If a guard refuses some images, they are skipped with the guard's code and the rest is assigned once more.

Example: 150 reviewed images give sample 10, final `round(0.33 x 150) = 50` (with the default 0.33) and live 90.
With 30 images: sample `min(10, 30 // 4) = 7`, final `round(9.9) = 10`, live 13.

## Automatic balancing of groups {#sec:alg-groups}

`groups.auto_balance(actor, ch, size, seed, preview)` (GR-05): take active, verified students who are not in a group (and
match the join filter). Put them in buckets by `(cohort, class)`, shuffle each bucket with `random.Random(seed)`, concatenate
the buckets in sorted key order, and deal the list round-robin into `round(students / size)` groups, so that neighbours of one
class land in different groups. Groups smaller than `group_min` are dissolved and their students are reported as left over.
The first student of each group becomes its leader and the groups are named `Team<n>`. The same seed always gives the same
result; `preview` changes nothing.

## Outcome of a run {#sec:alg-outcome}

`evals.run_result` turns the `RunResult` of the sandbox into a result row in this order:

1. No snapshot folder: GREY `server` (R-02).
2. Sandbox outcome `grey` on the first attempt: the job is queued again once (R-01); on the second attempt the result is GREY with the driver's category.
3. Latency is judged and, for a borderline result, re-timed (@sec:alg-latclass).
4. `own_fail` and category `too_slow` while the host was busy: GREY `server_busy`.
5. `own_fail`: red, score 0, streak step (a hang adds 1, any other category resets a building streak).
6. A final eval whose latency verdict is `fail`: red `too_slow`, score 0.
7. Otherwise all frames are parsed; a structural error is red `bad_output` with score 0; else the pillars and the composite score are computed. A scoring exception is GREY `scoring_error`; an eval with no class in the GT is GREY `no_gt`; else the result is `ok` with the score row and a streak step from the latency verdict.

When no result is queued or running, `finish_if_complete` closes the eval: if every result is red and all failed on the same
image index the results become GREY `image_problem` and the eval is `not_counted` (R-32); if at least half of the results are
red `init_timeout`, those become GREY `init_timeout_mass` (R-06); then the eval is `not_counted` when nothing was counted,
`partial` when some results are GREY, otherwise `done`.


# State machines {#sec:states}

This chapter lists every state machine of the hub with the transitions the code allows. Appendix B of
`docs/edge-cases.md` is the rule; where the code allows less or more than the appendix, the table follows the code and
says so. Any other transition raises an error (for a challenge `bad_transition`, 409) and is audited where it is an action.
Developers who add a state change must change the table here, the appendix and the test.

## User, role and Gogs link {#sec:st-user}

@fig:states-user shows the user states. @tbl:st-user lists the transitions of `users.status`.

![User states: pending, active, rejected, disabled, removed](../assets/diagrams/dg-states-user.png){#fig:states-user width=75%}

Table: Transitions of `users.status` {#tbl:st-user widths=22,22,36,20}

| From | To | Trigger | Rule |
|---|---|---|---|
| (none) | `pending` | `users.signup` (role student or validator only) | P-03, P-17 |
| `pending` | `active` | Teacher approves, with a role | P-18 |
| `pending` | `rejected` | Teacher rejects with a reason | P-19 |
| `rejected` | `pending` | The user fixes the data and applies again; at most 3 times | P-19 |
| `pending`, `rejected` | deleted | `purge_stale` after 30 days without activity, or the teacher removes the person | P-20, P-27 |
| `active` | `disabled`, and back | Teacher disables or enables | P-21 |
| `active`, `disabled` | `removed` | Teacher removes: the account is anonymized, history stays | P-27, P-28 |

The role changes with `users.change_role` (P-24 to P-26): student to validator only with no open entries; validator to student only if the
person saw no challenge as a validator; any role to teacher needs the actor's password; the last active teacher can never
be demoted, disabled or removed (`last_teacher`, P-04).

The Gogs link (`users.gogs_state`, `groups.org_state`) goes `unlinked` to `code_issued` (a code is issued), to `verified`
(the `.verify` file matched); `code_issued` to `expired` after 7 days and back to `code_issued` with a new code; the teacher
sets it back to `unlinked`. The value `broken` exists in the schema but the code never sets it for users or groups; the
watch records a broken repository in `entrants.repo_state` (`ok`, `missing`, `no_access`, `broken`, `wrong_visibility`,
`unknown`). The table `verify_codes` has its own states: `active`, `used`, `replaced`, `expired`.

## Group and membership {#sec:st-group}

@fig:states-group shows the group states.

![Group states](../assets/diagrams/x-states-group.png){#fig:states-group width=75%}

Table: Transitions of `groups.status` and `group_members.state` {#tbl:st-group widths=26,24,34,16}

| From | To | Trigger | Rule |
|---|---|---|---|
| (none) | `proposed` | A student proposes a group | GR-07 |
| `proposed` | `pending` | Nobody is still invited and the size fits | GR-07 |
| (none) | `approved` | The teacher creates a group (by hand, auto, CSV, copy): the entrant row and the group channel are made | GR-24 |
| `pending` | `approved` or `rejected` | Teacher decides | GR-08 |
| `approved` | `frozen` | No member is left, or a rebuild in draft | GR-14 |
| member `invited` | `active`, `declined` or `expired` | The student answers; an invitation lasts 7 days | GR-07 |
| member `active` | `left` | The member is removed or moved (the period is kept) | GR-13, GR-14 |

An approved group always has one leader; with no leader commits are blocked (`group_no_leader`, GR-11). Only the leader commits
(GR-12). At most one `active` or `invited` row per student and challenge exists (unique index, GR-02).

## Challenge {#sec:st-challenge}

@fig:states-challenge shows the lifecycle. @tbl:states-challenge lists the 19 pairs of `challenges.TRANSITIONS`.

![Challenge states and transitions](../assets/diagrams/dg-states-challenge.png){#fig:states-challenge width=95%}

Table: Allowed transitions of a challenge {#tbl:states-challenge widths=15,15,50,20}

| From | To | Trigger | Rule |
|---|---|---|---|
| `draft` | `scheduled` | Open, start time in the future | L-02 |
| `draft` | `open` | Open, start time now or past | L-02 |
| `scheduled` | `open` | The scheduler at `start_at` | L-02 |
| `scheduled` | `draft` | Back to draft (only with no commits) | L-34 |
| `open` | `draft` | Back to draft (only with no commits) | L-34 |
| `open` | `paused` | Pause | L-09 |
| `paused` | `open` | Resume | L-08 |
| `open` | `ending` | The end time, or Stop now | L-10, L-11 |
| `paused` | `ending` | The end time passes while paused | L-11 |
| `scheduled` | `ending` | The end passes before the start, or Stop now | L-10 |
| `ending` | `final_running` | The scheduler, after the running eval and in-flight commits | F-05, F-06 |
| `ending` | `final_review` | Nothing to run in the final (no models or empty pool) | F-21 |
| `final_running` | `final_review` | The final eval is finished (after at most two retries of server faults) | F-08 |
| `final_review` | `finalized` | Finalize | F-13, F-14 |
| `finalized` | `archived` | Archive | |
| `ending`, `final_running`, `final_review` | `open` | Re-open with a new end; the final eval is marked `superseded` and final commits become `active` again | L-13 |
| `finalized` | `final_review` | Un-finalize, the first step of a re-open from finalized | L-14, F-15 |

The row with three `From` states stands for three pairs, so the table covers all 19 pairs. Forbidden: `ended` to `paused`; `finalized` to `open` directly; back to draft with
commits; changing `start_at` after the draft. Every transition writes a row in `challenge_state_log` and an audit row,
posts a system message in the challenge channel (where a message exists for it) and rebuilds the board when the
entered or left state changes what the board shows.

## Commit {#sec:st-commit}

@fig:states-commit shows the commit states.

![Commit states](../assets/diagrams/dg-states-commit.png){#fig:states-commit width=95%}

Table: Transitions of `commits.state` {#tbl:st-commit widths=20,20,44,16}

| From | To | Trigger | Rule |
|---|---|---|---|
| (none) | `requested` | `request_commit` (also the row of a teacher upload and of a re-activation, which start as `active`) | C-02 |
| `requested` | `fetching` | The job starts | C-02 |
| `requested`, `fetching`, `checking`, `load_test` | `withdrawn` | The entrant was banned or withdrawn (`entrant_<status>`), or the challenge ended before the commit finished (`after_end`) | C-14, C-16 |
| `fetching` | `rejected` | A rule violation, a transport failure that is a `FetchError`, or a private repository in a public challenge; the reason code is stored | C-17 to C-32, G-21 |
| `fetching` | `fetch_failed` | A Gogs transport error raised outside `fetch` (`gogs_unreachable`) | C-02 |
| `fetching` | `checking` | The snapshot is built; hashes and file list stored | C-34 |
| `checking` | `load_test` | Hashes and file list are stored and the "seen elsewhere" flag is checked | C-38 |
| `load_test` | `rejected` | The sandbox start failed for a student reason (`load_<category>`) | C-33 |
| `load_test` | `active` | `activate`; the previous active commit becomes `superseded` | C-07 |
| `active` | `superseded` | A newer commit became active | C-41 |
| `active` | `invalidated` | Teacher invalidates, policy `zero` or `exclude` | C-40 |
| `active` | `withdrawn` | Ban or withdrawal of the entrant; an unban brings the model back as a new row | W-08, E-11 |
| `active` | `final` | The scheduler at the end of the challenge | F-05 |
| `final` | `active` | Re-open | L-13 |

A commit row is never edited after it ended; a re-activation creates a new row (source `reactivation`, counted). At most one
`active` commit and one in-flight commit per entrant exist (unique partial indexes, C-41, C-04). A failed commit is not
counted for the daily limit, because `counted` is set only at activation (C-08).

## Eval and result {#sec:st-eval}

@fig:states-eval shows the eval states and @fig:states-result the states of one result.

![Eval states](../assets/diagrams/dg-states-eval.png){#fig:states-eval width=95%}

![States of one eval result](../assets/diagrams/x-states-result.png){#fig:states-result width=75%}

Table: Transitions of `evals.state` {#tbl:st-eval widths=18,18,48,16}

| From | To | Trigger | Rule |
|---|---|---|---|
| (slot) | skipped | The scheduler records `eval.skipped(reason)` in the audit log; no row is made | L-22 to L-24 |
| (none) | `created` | `create_eval`, one transaction | I-13 |
| `created` | `running` | The first result starts | |
| `running` | `done` | Every result is final, none is GREY | |
| `running` | `partial` | Every result is final and some are GREY | |
| `running` | `not_counted` | Nothing was counted (`all_grey`), or every model failed on one image (`image_problem`) | R-32 |
| `done`, `partial`, `not_counted` | `running` | Final re-run of server-failed results, or a re-score that repaired a scoring error | F-08, R-03 |
| any | `deleted` | Teacher deletes with a reason and the typed short name (soft delete) | W-14, A-04 |
| `done`, `partial`, `not_counted` (final) | `superseded` | Re-open | L-13 |

The schema also allows `cancelled` and `rescoring`; the code never sets them. A re-score changes no eval state: it adds score
rows. The idle check of an upgrade counts `rescoring` and `running` evals that still have a live job or a deadline ahead.
The unique keys are `(challenge, kind, number)` and `(challenge, slot_utc)`.

Table: Transitions of `eval_results.state` {#tbl:st-result widths=18,18,48,16}

| From | To | Trigger | Rule |
|---|---|---|---|
| (none) | `queued` | `create_eval` for each roster entry | |
| (none) | `grey` | `create_eval` for a latency-excluded entrant (`excluded_latency`) | T-13 |
| `queued` | `running` | A worker takes the job; `attempt` plus 1 | |
| `running` | `queued` | A sandbox server problem on the first attempt | R-01 |
| `running` | `ok`, `own_fail` or `grey` | The run is judged (@sec:alg-outcome) | |
| `ok`, `own_fail`, `grey` | `queued` | Final re-run (server-faults only) | F-08 |
| `queued`, `running` | `grey` (`server_restart`) | The deadline passed and no live job is left | L-29 |

Scoring a result never changes its outcome class; a re-score only adds a score row (A-05).

## Images, labels and pools {#sec:st-image}

@fig:states-image shows the image states and @fig:states-label the label versions.

![Image states](../assets/diagrams/dg-states-image.png){#fig:states-image width=95%}

![Label version states](../assets/diagrams/x-states-label.png){#fig:states-label width=75%}

Table: Image actions (`gt/store.set_status`) {#tbl:st-image widths=20,34,22,24}

| Action | From states | To | Remark |
|---|---|---|---|
| `start_labeling` | `inbox` | `labeling` | A save of labels does this too |
| `submit_review` | `labeling` | `review` | |
| `send_back` | `review` | `labeling` | |
| (review of labels) | any editable | `accepted` | A person reviews the newest version (I-18 checks) |
| `unreview` | `accepted` | `labeling` | Leaves every pool (I-06) |
| `reject` | `inbox`, `labeling`, `review` | `rejected` | Leaves every pool |
| `reconsider` | `rejected` | `inbox` | |
| `quarantine` | not retired | `quarantine` | 30 days, then purged (V-11) |
| `release` | `quarantine` | `inbox` | |
| `retire` | not quarantined | `retired` | Kept while an eval refers to it (D-33) |
| `restore` | `retired` | `inbox` | |
| (purge) | `retired` or unreferenced | `purged` | Bytes and labels removed, the row stays for provenance |

`revealed_at` is monotonic: once set it is never cleared. Pool membership is the row in `challenge_images` (`split`, `uses`,
`ever_used`, `demoted`). An image may go into the final pool only if it is accepted and reviewed, was never used or revealed,
is not demoted, is not from a validator without an override, has no contributor conflict, and its cluster is not in another
pool; it can never go back into final after being used (one way), and the final pool is locked from the end time on
(I-07, D-34, V-08, V-09).

A label version has the states `saved`, `reviewed`, `superseded`, `frozen` (the word `draft` exists only in the editor of the
browser). Version 0 with `author_kind = 'model'` is a pre-label and can never be reviewed (D-42). A save on an outdated base
answers 409 `stale_base`. An eval marks the versions it uses `frozen`; changing labels of a locked final pool needs an audited
unfreeze (D-40). A revert creates a new version (D-37).

## Chat message, job and other small machines {#sec:st-other}

![States of a chat message](../assets/diagrams/x-states-message.png){#fig:states-message width=75%}

![States of a job](../assets/diagrams/x-states-job.png){#fig:states-job width=75%}

Table: Other state machines {#tbl:st-other widths=18,36,46}

| Entity | States | Transitions |
|---|---|---|
| Message | posted, edited, deleted (author) or removed (teacher), pinned | An author may edit within 15 minutes; deleting keeps a tombstone, and a teacher removal keeps the text in the audit log; a channel that is archived is frozen for everybody (H-09, H-10, H-12) |
| Job | `queued`, `running`, `done`, `failed`, `cancelled` | `queued` to `running` when leased; `running` to `done`, to `queued` (retry while `attempt < max_attempts`) or to `failed`; a dead worker's job is found by its expired lease; `queued` or `running` to `cancelled` by `cancel` or by the recovery of a late eval (O-22). The state `leased` of the schema is not used |
| Entrant | `active`, `withdrawn`, `banned`, `frozen`, `test` | Teacher sets `active`, `withdrawn` or `banned`; a ban or withdrawal withdraws the active commit; an unban restores it (W-08); `frozen` follows an empty group; `test` is a test entry |
| Verify code | `active`, `used`, `replaced`, `expired` | A new code replaces the active one; a check after 7 days expires it |
| Flag | `open`, `resolved`, `dismissed` | Anyone on the staff raises; only the teacher resolves or dismisses (the hub raises `fork`, `seen_elsewhere` and `first_seen_same_poll` itself) |
| Contribution | `pending`, `accepted`, `rejected`, `withdrawn`, `quarantine` | A validator submits; the teacher decides; the validator may withdraw only while pending (V-04, V-14) |
| YOLO import | `ready`, `refused`, `committing`, `done`, `failed`, `cancelled` | Analysis gives `ready` or `refused`; commit gives `committing` then `done` or `failed`; a restart runs `committing` imports again (D-30) |


# Interfaces {#sec:interfaces}

This chapter describes the interfaces of the hub: the web API in summary, the poll, the board document, the sandbox
protocol, the Gogs interface and the command lines. Developers who write a client, a test or a new module read it. The
complete route reference with examples is the API Reference (CHUB-API).

## The web API in summary {#sec:if-api}

The API is JSON over HTTP under `/api`. The rules for every route:

- A request that is not GET, HEAD or OPTIONS must carry the header `X-CHUB: 1` (S-03); otherwise the answer is 403 `csrf`.
- The session is the cookie `chub_session` (HttpOnly, SameSite=Lax, `Secure` on HTTPS).
- A success answer is a JSON object (or `{}`); an error answer is `{"error": "<code>", ...extra}` with the status of `ApiError`. Uploads send the raw bytes as the body (an image, a zip, a photo) and the name and flags as query parameters.
- Unknown `/api/...` addresses answer 404 `not_found`. Every API answer has `Cache-Control: no-store`, except hashed blobs.
- Every answer has the header `x-chub-version` (the page reloads once when it changes, O-45).
- Statuses used: 200, 201 (created), 202 (job started), 400 (bad input), 401, 403, 404, 409 (state conflict), 421 (unknown Host), 429 (rate limit), 503 (database busy, with `Retry-After`; or Gogs down), 507 (disk full).

@tbl:if-api-groups lists the route modules and the number of routes (169 routes in 15 modules, plus `/api/health` and the
catch-all).

Table: Route modules {#tbl:if-api-groups widths=24,10,66}

| Module | Routes | Prefixes and content |
|---|---|---|
| `api/auth.py` | 10 | `/api/state`, `/api/setup`, `/api/signup`, `/api/login`, `/api/logout`, `/api/me` (account, password, avatar) |
| `api/users.py` | 13 | `/api/users/<id>/...` (teacher), `/api/classes`, `/api/blob/avatar/<digest>` |
| `api/gogs_link.py` | 5 | `/api/me/gogs/...`, `/api/groups/<id>/org/...`, `/api/admin/gogs` |
| `api/challenges.py` | 16 | `/api/challenges`, `/api/challenges/<slug>` and its lifecycle actions, open check, announce, pools auto-split |
| `api/entrants.py` | 7 | join, leave, my entrant, entrants of a challenge, test entry, status |
| `api/groups.py` | 14 | `/api/challenges/<slug>/groups/...`, `/api/groups/<id>/...` |
| `api/commits.py` | 9 | repo, commits, reactivate, upload, preflight, `/api/jobs/<id>` |
| `api/evals.py` | 13 | board, my evals, eval detail, eval images, run now, skip, delete, re-score, re-judge, final re-run and exclude, TV link, `/api/tv/<slug>` |
| `api/validators.py` | 9 | flags, comments, re-run, tie-break override, baselines, code files, code public, pre-label |
| `api/gt.py` | 27 | `/api/gt/...`: images, labels, imports, pools, export, inbox, contributions, blobs |
| `api/library.py` | 13 | `/api/library/...` |
| `api/kit.py` | 2 | sample set and sample images |
| `api/channel.py` | 16 | channels, messages, attachments, reactions, pins, mutes, search |
| `api/notify.py` | 3 | `/api/poll`, `/api/notifications` |
| `api/admin.py` | 12 | site settings, audit, health, backup passphrase, calibrate, Gogs re-link, home, adjustments, grades CSV, clear latency |

## The poll {#sec:if-poll}

`GET /api/poll?cursor=<cursor>&visible=1|0` is the one request that keeps the pages live (H-15).

Request: `cursor` is the text the server returned last time (absent for the first call); `visible` tells whether the tab is
visible.

Answer (always): `server_now` (ISO time, used by countdowns) and `next_poll_ms` (the delay before the next call). If the
cursor is current: `changed: false` and the same `cursor`. Otherwise:

Table: Fields of a changed poll answer {#tbl:poll-fields widths=22,78}

| Field | Meaning |
|---|---|
| `changed` | `true` |
| `cursor` | New cursor `<event seq>.<notification id>.<signature or "more">`. The signature is an MD5 prefix over channel ids, read state, unread count, board versions and channel flags. |
| `more` | `true` when 200 events or 100 notifications did not fit; the browser asks again at once. |
| `reset` | `true` when the cursor is older than `chan_events_floor`; the browser reloads its messages. |
| `channels` | Ids of the channels the user may read. |
| `messages` and `users` | New, edited, deleted, reacted or pinned messages (rendered for the viewer) and the users they mention. |
| `unread`, `mentions` | Counts per channel (unread capped at 100). |
| `notifications` | `{unread, items}`: new notifications since the cursor. |
| `board_versions` | `{slug: version}` for every challenge the user may see (the teacher also sees drafts). |

The delay is 3 s for a visible tab and 30 s for a hidden one, times a random factor from 0.8 to 1.2, at least 2 s and at most
60 s; when more than 150 polls arrived in the last 10 s the base delay grows by `1 + (load - 150) / 20`.

## The board document {#sec:if-board}

`GET /api/challenges/<slug>/board` returns the snapshot filtered for the viewer. Its main fields, as built by `board.build`:

Table: Fields of the board document {#tbl:board-fields widths=24,76}

| Field | Content |
|---|---|
| `challenge` | `id`, `slug`, `title`, `state`, `mode`, `visibility`, `interval_min`, `next_eval_at`, `end_at`, `evals_total`, `min_evals`, `window_k`, `current_eval` (`number`, `kind`, `state`, `done`, `total`), `preset`, `pillar_labels`, `names`, `students_see_others` |
| `columns` | The newest 30 live evals: `number`, `started_at`, `state`, `n_images`, `n_images_target` |
| `rows[]` | One per entrant: `rank` (null = unranked), `entrant` (name, avatar, repo, members; filtered per viewer), `entrant_id`, `kind`, `status`, `commit` (`sha7`, `at`), `model_hash` (staff only), `evals_counted`, `official`, `provisional`, `chips[]`, `cards`, `commit_evals`, `first_seen`, `mine`, `can_open` |
| `rows[].cards` | By eval number: `raw`, `after`, `pillars` (labels to values), `outcome` (`ok`, `own_fail`, `grey`, `running`, `queued`), `top`, `latency` (`pass`, `1`, `2`, `3`, `bad_output`, `not_measured`), `reason`, `at` (1-based image of a red stop), `result_id` (staff and owners) |
| `rows[].chips[]` | `kind` is `same_as` (with `entrant_id` and `rank` of the original), `baseline`, `excluded_latency`, `banned`, `test`, `frozen`, `teacher_decides`, or `same_hash_note` (teacher only) |
| `unranked_from` | Index of the first unranked row |
| `final` | `null`, `{hidden: true}` for a viewer who may not see it yet, or `{eval_number, state, formula, rows[]}` |
| `built_at`, `server_now` | Build time and answer time |

## The sandbox interface {#sec:if-sandbox}

### The container {#sec:if-container}

`sandbox.engine.Engine.run_args` builds the command line. @tbl:docker-flags lists every flag and why it is there; a test
(`tests/escape/test_escape.py`) proves each one by trying to break out.

Table: Flags of `docker run` {#tbl:docker-flags widths=34,66}

| Flag | Purpose |
|---|---|
| `run -i` | Attach stdin and stdout as the protocol channel; stderr carries the miner's output. |
| `--name chub-<12 hex>`, `--label chub.run=<label>` | A unique name, and a label so leftovers can be found and removed. |
| `--network none` | No network at all. |
| `--read-only` | The root file system cannot be written. |
| `--cap-drop ALL`, `--security-opt no-new-privileges` | No capabilities, no privilege gain. |
| `--user 65534:65534` | Run as the user `nobody`. |
| `--cpuset-cpus <cores>`, `--cpus <n>` | Whole cores, and a CPU quota of the same size. |
| `--memory <m>m`, `--memory-swap <m>m` | A memory limit and no swap. |
| `--pids-limit <n>` | At most `pids` processes and threads (default 512): stops fork bombs. |
| `--ulimit core=0`, `--ulimit nofile=4096:4096` | No core dumps; a file descriptor limit. |
| `--tmpfs /tmp:rw,noexec,nosuid,size=<n>m` | The only writable place; nothing can be executed from it (default 256 MB). |
| `--log-driver none`, `--stop-timeout 0` | No log storage; a stop kills at once. |
| `--mount type=bind,src=<staged dir>,dst=/submission,readonly` | The student's files, read-only. |
| `-w /tmp`, `-e HOME=/tmp` | Working folder and home. |
| `-e CHUB_THREADS=<n>`, `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, `MKL_NUM_THREADS`, `NUMEXPR_NUM_THREADS`, `VECLIB_MAXIMUM_THREADS` | Libraries use as many threads as cores assigned (R-30). |
| `-e PYTHONUNBUFFERED=1` | Output survives a kill. |

The image entry point is `python -I /opt/chub/harness.py` (`-I` ignores `PYTHON*` variables, the user site and the current
folder so nothing in `/tmp` or `/submission` can shadow the harness imports). No label files, no database and no token are
mounted. The snapshot is first staged into a private temporary folder (`Engine.stage_submission`): only regular files and
folders are taken (a symbolic link is never followed), hard links are used when possible, modes are 0644 and 0755, and the
folder is removed afterwards.

Table: Methods of `Engine` {#tbl:engine-methods widths=26,74}

| Method | Job |
|---|---|
| `ping` | `docker version` answers: the engine is alive. |
| `image_id`, `image_present`, `load_image` | Check the sandbox image and load it from the bundled tar. |
| `kill_by_label`, `prune_leftovers` | Remove all containers of one run, or every sandbox container (at start, when no run is active). |
| `data_root`, `data_root_free`, `prune_space` | The engine's disk: where it is, how much is free, and remove finished sandbox containers and unused layers (never a running container or the tagged image). |
| `kill`, `remove`, `inspect_state` | Control one container; `inspect_state` returns `OOMKilled`, `ExitCode`, `Running`. |
| `stage_submission`, `new_name`, `run_args`, `run` | Prepare and start a run. |

### Limits of a run {#sec:if-limits}

Table: Fields of `driver.Limits` {#tbl:limits widths=24,16,60}

| Field | Default | Meaning |
|---|---|---|
| `cpuset` | assigned | Core numbers of the slot, for example `2,3`. |
| `memory_mb` | 4096 (challenge `memory_mb`) | Memory; swap is the same value. |
| `pids` | 512 | Process limit. |
| `tmpfs_mb` | 256 | Size of `/tmp`. |
| `init_timeout_s` | 60 (challenge `load_timeout_s`) | Time for `init`. |
| `image_timeout_s` | 5.0 (challenge `image_timeout_s`) | Hard limit per image; three times as long for the first `warmup` images. |
| `warmup` | 3 | First images are not timed for latency. |
| `early_stop_after` | 20 | When the early stop is checked. |
| `early_stop_factor` | 2.0 | Stop when p90 exceeds this times the latency limit. |
| `latency_limit_ms` | challenge `latency_ms` | Limit for the early stop (none: no early stop). |
| `start_timeout_s` | 45 | Container start until the harness says `hello`. |
| `echo_samples` | 5 | Echoes whose median is subtracted. |

### Protocol {#sec:if-protocol}

Every message in both directions is a frame: 4 bytes big-endian length, then the payload. A length over 16 MB means the
stream is damaged. A request is a JSON header frame (with `op` and a growing `seq`), followed by one raw bytes frame for
`echo` and `predict`. Every reply is one JSON frame that repeats `seq`; a wrong `seq` or invalid JSON is a protocol error.

Table: Operations of the protocol {#tbl:protocol widths=14,30,56}

| Op | Request | Reply |
|---|---|---|
| (start) | none; the harness speaks first | `{"op": "hello", "v": 1, "threads": n}` |
| `echo` | header, then a payload of zero bytes sized like the first image (at most 4 MB) | `{"ok": true, "n": <length>}`. Sent five times before any student code runs; the median is the overhead. |
| `init` | `{"op": "init", "n_keypoints": 0, "seq": n}` | `{"ok": true, "init_ms": x}`, or `{"ok": false, "cat": "import_error" or "init_error", "detail": word}` |
| `predict` | `{"op": "predict", "i": index, "seq": n}`, then the JPEG bytes | `{"ok": true, "frame": {...}, "inner_ms": x}`, or `{"ok": false, "cat": "crash", "bad_output", "bad_input" or "protocol", "detail": word}` |
| `bye` | `{"op": "bye"}` | `{"ok": true, "peak_mem_mb": x}`; the harness then exits with code 0 |

The harness calls `miner.predict_batch(batch_images=[img], offset=0, n_keypoints=n)` with `img` a BGR `uint8` array
(`cv2.imdecode`). The result must be a list of exactly one item (a dictionary, or an object with `model_dump`) whose
`frame_id` is 0; otherwise `bad_output` with the detail `not_list`, `wrong_length`, `not_dict` or `bad_frame_id`. The frame
may hold numpy values; it is serialized with a default that turns numpy scalars and arrays and pydantic models into plain
values, and a reply larger than 16 MB is `bad_output` (`too_large`); a value that cannot be serialized is `bad_output`
(`not_json`). A deliberate `sys.exit()` in `predict_batch` ends the process without a reply; the driver reports `exited`.
Detail codes are fixed lowercase words of at most 32 characters; the driver drops anything else. Tracebacks and prints go to
stderr only.

### From protocol to outcome {#sec:if-outcome}

Table: How the driver maps what it sees to an outcome {#tbl:driver-map widths=36,20,44}

| Observation | Outcome and category | Rule |
|---|---|---|
| Container cannot be created or does not say `hello` within 45 s | GREY `server`; the run is tried once more | R-01 |
| Echo calibration fails | GREY `server` | R-01 |
| `init`: no reply within `init_timeout_s` | RED `init_timeout` | R-06 |
| `init`: `import_error` or `init_error` | RED with that category | R-04, R-05 |
| `init`: stream ends | RED `init_error` (or `oom`, or `exited` if exit code 0) | R-05, R-07 |
| `predict`: no reply within the image timeout | RED `timeout`, container killed | R-09 |
| `predict`: stream ends | RED `crash` (or `oom`, or `exited`) | R-08, R-25, R-07 |
| `predict`: reply `crash` or `bad_output` | RED with that category and the image index | R-08, R-11 |
| `predict`: reply `bad_input` (our image could not be decoded) | GREY `server` | R-29 |
| Bad length, bad JSON or wrong `seq` | RED `protocol` | R-22 |
| After 20 images, images left, p90 above twice the limit | RED `too_slow` | R-10 |
| All images answered | `ok`; the driver sends `bye` and reads the peak memory | |

A container that was killed with `OOMKilled` is reported as `oom` whatever the stage. The stderr tail is the first and last
32 KB of everything read (64 KB total, with a marker for the cut), so a miner that prints gigabytes costs constant memory
(R-23). `driver.run_snapshot` always cleans up: kill, remove by name and by label, close the pipes and stop the log thread.

## The Gogs interface {#sec:if-gogs}

`hub/gogs.GogsClient` uses the Gogs API v1 with the header `Authorization: token <t>` (a token in the query string is
ignored by Gogs and must not be used). It uses the standard library `http.client`, a connection per request, a connect timeout
of 3 s and a read timeout of 20 s, no environment proxies, and one retry after 0.5 s. Answers over 8 MB are refused. Facts
about Gogs 0.14.4 that the client relies on are in `docs/gogs-facts.md`.

Table: Gogs calls {#tbl:gogs-calls widths=34,66}

| Call | Use |
|---|---|
| `GET /api/v1/user` | `whoami`: the token is valid (the only reliable test, G-25) |
| `GET /users/<name>`, `GET /orgs/<name>/teams`, `GET /users/<name>/orgs` | Resolve an owner and tell a user from an organization (an organization has teams) |
| `GET /repos/<owner>/<repo>` | Repository id, owner id, privacy, default branch, mirror, empty, fork |
| `GET /repos/<owner>/<repo>/branches`, `.../branches/<name>` | Branch heads (a 500 on an empty repository is handled) |
| `GET /repos/<owner>/<repo>/raw/<ref>/<path>` | Read `.verify` (ref is a branch or a SHA) |
| `GET /repos/<owner>/<repo>/contents/<path>` | List a folder for near-miss hints |
| `GET /repos/<owner>/<repo>/collaborators/<user>` | Is the bot a collaborator (private repositories) |
| `GET /<owner>/<repo>.git/info/refs?service=git-upload-pack` | Check that git over HTTP works |
| git smart HTTP through dulwich | Fetch one SHA, or the new history for the watch |

Errors are typed: `NotFound` (404), `Unauthorized` (401, G-25), `Forbidden` (403, G-26), `Unreachable` (O-30), `BadResponse`,
`TooLarge`. After consecutive failures the watch waits 60, 120, 300, 600 and 900 s (G-24). A code is `CHUB-XXXX-XXXX` of
the alphabet `ABCDEFGHJKLMNPQRSTUVWXYZ23456789` (40 bits); `normalize` upper-cases and removes spaces and zero-width
characters, and `find_codes` tolerates the confusion of `O` and `0` and of `I` and `1`.

## Command lines {#sec:if-cli}

@tbl:cli lists the commands of `python -m hub`. @tbl:cli-ops lists the commands registered by `hub/ops.py`; they are also
available as `python -m hub.ops <command>`, which the installed `chub` command uses. @tbl:cli-chub lists `chub`.

Table: Commands of `python -m hub` {#tbl:cli widths=30,70}

| Command | What it does |
|---|---|
| `serve` | Run the web server (lock, database check, HTTPS, background services). |
| `setup-code` | Print the one-time first-teacher code. |
| `reset-teacher USERNAME` | Print a temporary password for a teacher; the next sign-in must change it. |
| `make-teacher` | Create another teacher interactively. |
| `check-audit` | Verify the audit hash chain. |
| `demo [--rebuild] [--port N]` | Build (once) and serve the demo hub; refuses to delete a folder that is not a demo. |

Table: Commands registered by `hub/ops.py` {#tbl:cli-ops widths=30,70}

| Command | What it does |
|---|---|
| `selftest [--json] [--no-reload] [--calibrate]` | Check the machine (@sec:if-selftest); exit 0 on success, 1 on failure. |
| `backup [DEST] [--tag T] [--nightly] [--passphrase [VALUE]]` | Write a `.chubbak` backup; `--nightly` also prunes and records the result. |
| `restore [FILE \| --latest] [--passphrase [VALUE]]` | Restore a backup; the hub must be stopped. |
| `upgrade BUNDLE [--force]` | Upgrade from a USB folder. |
| `upgrade-guard [--force]` | Used by `install.sh`: idle check and backup. |
| `rollback` | Go back to the previous release. |
| `retention` | Delete old data (@sec:if-retention). |
| `diagnostics [DEST]` | Zip for getting help, without secrets. |
| `status [--json]` | Facts for `chub status`. |
| `https-off` | Move certificates aside so the hub serves HTTP. |
| `set-setting KEY VALUE` | Only `per_ip_limits true|false`. |
| `idle-check` | Print what an upgrade must not interrupt; exit 1 if busy. |
| `config-set SECTION KEY VALUE [--json]` | Write one value into `config.toml` (used by the installer). |

Table: Commands of `chub` (Linux and inside WSL) {#tbl:cli-chub widths=30,70}

| Command | What it does |
|---|---|
| `chub status` | Is the engine and the hub running, which addresses students use, and the facts of `ops status`. |
| `chub start`, `stop`, `restart` | Start or stop the engine and the hub (with systemd or without). |
| `chub logs [hub\|engine] [-f]` | Show the last 100 lines of a log, or follow it. |
| `chub selftest` | Start the engine and run the self-test. |
| `chub backup [FOLDER]`, `chub restore FILE`, `chub restore --latest` | Backup and restore (restore stops the hub and starts it again). |
| `chub upgrade USBFOLDER`, `chub rollback` | Upgrade through `install.sh`; go back. |
| `chub reset-teacher NAME`, `chub setup-code`, `chub make-teacher` | Account help. |
| `chub diagnostics`, `chub retention`, `chub set-setting KEY VALUE` | Help zip, retention, a site flag. |
| `chub https off` | Switch HTTPS off. |
| `chub use-crun`, `chub engine-set CHUB_RUNTIME\|CHUB_CGROUP_DRIVER VALUE` | Change the engine runtime or cgroup driver. |
| `chub set-port N`, `chub version`, `chub help` | Change the port; show the version; help. |

Exit codes: 0 success; 1 a problem the teacher can fix (the message says what); 2 the audit chain was changed (`check-audit`);
3 a bad configuration, certificate, database file or a database from a newer version; 4 another hub already holds the lock.
The installer exits 1 with "Nothing was changed on this computer" when a check fails before the first change (O-03).

### The self-test {#sec:if-selftest}

`ops.selftest` fails closed (O-08): a limit that is not enforced sets `sandbox_ok` to false. Its checks, in order: clock
(the bundle's build date is the earliest allowed time), disk, engine answers, sandbox image present and equal to the bundled
one (reloaded from the tar if not), then one probe run of a miner that tries to reach the network, write to its
file system and start 200 threads, and reads its own cgroup limits. The probe checks: no network, read-only file system,
user 65534 with no capabilities and `no_new_privs`, the memory limit and no swap, the process limit, and the core pinning.
The probe runs with 256 MB and 32 processes. A memory-hog miner then proves that the memory limit kills (red `oom`). A
tiny miner that finds a red rectangle in eight generated images runs three times: the first run must score at least 95 mAP50
(this proves scoring end to end) and the median echo overhead of the three runs becomes `echo_baseline_ms`. Results are stored as `sandbox_ok`, `selftest_last`,
`echo_baseline_ms` and `sandbox_image_id`; `needs_calibration` is cleared on success.

### Retention {#sec:if-retention}

`ops.retention` clears `eval_results.preds_blob` 180 days after a challenge was finalized and deletes the blobs nothing else
refers to; purges rejected inbox images 30 days after the decision; purges quarantined images after 30 days. Audit rows,
messages and score summaries are kept for ever (O-47).


# Errors and logging {#sec:errors}

This chapter lists every error code of the hub with the text a user sees and the cause, and says where the hub writes logs.
Developers use it when they add a code; teachers and IT use it to understand a message. The texts are in
`static/texts/en.json` (and `en.teacher.json` for the zip import).

## How an error travels {#sec:err-flow}

1. A rule is broken. The code raises `ApiError(code, status, **extra)`, or a typed lower-level error that the caller turns into one.
2. `@api` answers with the status and the JSON `{"error": code, ...extra}`. `ApiError` from `sqlite3` becomes 503 `db_busy` (with `Retry-After`) or 507 `disk_full`.
3. The page (`web/src/lib/api/client.ts`) looks up `errors.<code>` and fills `{placeholders}` from the extra fields. A code without a text shows a readable form of the key.
4. Failures of a commit are stored as `commits.reason_code` and `reason_detail`; the page builds the text from the code in this order (`lib/commitText.ts`): `errors.fetch_<code>` for a repository file rule, `errors.load_<code>` for a failure of the load test, otherwise `errors.<code>`; the detail follows in brackets.
5. A failed Gogs check (`verify_*`) answers 409 with the code `verify_<name>`, the active code in `verify_code` and a list of hints (`hint.wrong_file_name`, `hint.in_subfolder`, `hint.on_other_branch`, `hint.private_needs_bot`) that the page shows under the message.
6. A run of student code never produces an `ApiError`: it produces an outcome with a category (@tbl:categories). The board card and the eval detail show the category through the texts `outcome.*`, `board.reason.*` and `eval.*`.

The HTTP column below is the status of the answer. "reason" means the code is stored in a commit row and shown in the commit
history, not sent as an HTTP error. A dash means the code has no status of its own (a text only, or sent in another way).

## The codes {#sec:err-codes}

### General and system {#sec:err-g1}

@tbl:err-g1 lists the 25 codes of this group.

Table: Error codes, group General and system {#tbl:err-g1 widths=19,9,33,39}

| Code | HTTP | Text shown | Cause |
|---|---|---|---|
| `network` | - | Cannot reach the hub. Check the network and try again. | The browser could not reach the hub (client side only; never sent by the server). |
| `server` | - | Something went wrong on the hub. Try again. | An unexpected exception in a handler (the page shows this text for a 500). |
| `forbidden` | 403 | You do not have access to this. | The role may never do this action (403). |
| `not_found` | 404 | Not found. | The object does not exist, or the viewer may not see it (S-05); also an unknown API address. |
| `bad_request` | 400 | That request was not valid. | The body is not a JSON object, a value has the wrong type, or a parameter is out of range. |
| `missing_fields` | 400 | Please fill in: {fields}. | A required body field is absent; the code carries `fields`. |
| `unknown_fields` | 400 | Unexpected fields: {fields}. | The body has a key that is not on the allow-list of the handler (S-08). |
| `csrf` | 403 | Session check failed. Reload the page. | A write request without the header `X-CHUB: 1` (S-03). |
| `unauthorized` | - | Please sign in again. | No valid session (client side wording). |
| `signed_out` | 401 | Please sign in again. | The session ended (idle timeout, sign-out elsewhere, password change). |
| `throttled` | - | Too many tries. Wait a moment. | A generic rate limit was hit. |
| `rate_limited` | 429 | Too many uploads. Try again later. | An upload limit was hit (images per minute, for example). |
| `too_large` | 413 | The upload is too large. | An upload body is over the limit of the route. |
| `db_busy` | 503 | The database is busy. Try again in a few seconds. | SQLite stayed locked for 30 s: the answer is 503 with `Retry-After` (O-37). |
| `disk_low` | 507 | The disk is almost full (under 5 GB free). Uploads and evals are stopped until space is freed. | Under 5 GB free: uploads are refused (507); live evals are skipped (O-35). |
| `disk_full` | 507 | The disk is full (under 1 GB free). The hub is read-only until space is freed. | Under 1 GB free: every write request is refused (507) (O-35). |
| `engine_disk_low` | 507 | The sandbox engine's disk is almost full, so evals are paused. Free some space on that disk. | The engine disk is under 2 GB after clean-up: Run eval now is refused (507) (O-36). |
| `not_allowed` | 403, 409 | This is not allowed. | The action is not allowed in this situation. |
| `bad_action` | 400 | This action is not possible. | An unknown or impossible action name. |
| `reason_required` | 400 | Please give a reason. | A reason is required and was empty. |
| `evidence_required` | 400 | Describe what you saw (evidence). | A flag needs a description of what was seen. |
| `confirm_slug` | 400 | Type the challenge short name to confirm. | A dangerous action needs the challenge short name typed as `confirm` (A-04). |
| `revert_conflict` | 409 | Some of these values were changed again later; revert those first. | A setting batch cannot be reverted because a later change touched the same keys (A-03). |
| `audit_irreversible` | 409 | This change cannot be reverted. | The audit rows are not marked revertable. |
| `backup_passphrase_invalid` | 400 | The backup passphrase must be 8 to 200 characters on one line. | The backup passphrase is not 8 to 200 characters on one line (O-41). |

### Sign-in, accounts and sign-up {#sec:err-g2}

@tbl:err-g2 lists the 42 codes of this group.

Table: Error codes, group Sign-in, accounts and sign-up {#tbl:err-g2 widths=19,9,33,39}

| Code | HTTP | Text shown | Cause |
|---|---|---|---|
| `login_wrong` | 401 | User name or password is wrong. | Wrong user name or password; the answer is the same for an unknown user (S-01). |
| `too_many_tries` | 429 | Too many tries. Wait 15 minutes and try again. | Too many failed sign-ins (5 per 15 min for account and address, 50 per account) or too many setup tries (429). |
| `too_many_signups` | 429 | Too many sign-ups from this computer in the last hour. Wait an hour, or ask your teacher. | More than 20 sign-ups from one address in an hour (200 in all when per-address limits are off) (429, P-17). |
| `account_disabled` | 403 | This account is disabled. Ask the teacher. | The account is disabled (P-21). |
| `waiting_for_approval` | 403 | Your account is waiting for the teacher's approval. | A pending user called a route that needs an active account (P-18). |
| `must_change_password` | 403 | Choose a new password first. | A forced password change comes first (P-05). |
| `password_wrong` | 403 | The password is wrong. | The current password is wrong (password change, or the teacher's password for a sensitive action, S-13). |
| `password_short` | - | The password is too short (at least 8 characters). | Under 8 characters (P-07). |
| `password_long` | - | The password is too long (at most 200 characters). | Over 200 characters (P-07). |
| `password_weak` | - | This password is too easy to guess. Choose another one. | A common password (P-07). |
| `password_contains_name` | - | The password must not contain your user name or nickname. | The password contains the user name or nickname (P-07). |
| `username_invalid` | - | User name: 3–32 letters, digits, dot, dash or underscore, starting with a letter or digit. | The user name does not match 3 to 32 characters of letters, digits, `.`, `_`, `-` starting with a letter or digit (P-08). |
| `username_reserved` | - | This user name is reserved. Choose another one. | A reserved name such as `teacher` or `challenge-bot`. |
| `username_taken` | 400 | This user name is already used. | Unique ignoring case (P-08). |
| `nickname_invalid` | - | This nickname is not valid. | A nickname that fails a rule not listed separately. |
| `nickname_length` | - | Nickname: 2 to 20 characters. | Not 2 to 20 characters (P-10). |
| `nickname_chars` | - | Nickname: letters, digits, dot, dash and underscore only (no spaces, @, # or emoji). | Contains a space, `@`, `#` or emoji, or a character outside letters, digits, `.`, `-`, `_` (P-10). |
| `nickname_script` | - | This alphabet is not available in the site fonts. Ask the teacher. | The alphabet is not in the allowed scripts of the site (P-11). |
| `nickname_reserved` | - | This nickname is reserved. Choose another one. | A reserved word (`everyone`, `students`, `validators`, ...). |
| `nickname_taken` | 400 | This nickname is already used (or looks the same as another one). | Used already, or looks the same after NFKC and the confusable check (P-10). |
| `nickname_once_a_week` | 429 | You can change your nickname once every 7 days. | The nickname was changed less than 7 days ago (P-29). |
| `name_text_bad_chars` | - | The name contains hidden or control characters. Type it again. | The real name has control, bidi or zero-width characters (P-09). |
| `name_text_length` | - | Name: 1 to 60 characters. | The real name is not 1 to 60 characters (P-09). |
| `name_text_invalid` | - | The name is not valid. | A text field is not valid for another reason. |
| `cohort_invalid` | 400 | The year is not valid. | The year is not a valid number. |
| `class_invalid` | 400 | Choose a class from the list. | The class is not in the teacher's list (P-12). |
| `class_exists` | 409 | This class already exists. | A class with the same year and name exists. |
| `role_invalid` | 400 | This role is not valid. | The role is not student, validator or teacher, or a sign-up asks for a role that is not allowed (P-03). |
| `signup_closed` | 403 | Sign-up is closed. Ask the teacher. | The site setting `signup_open` is off. |
| `signup_full` | 429 | Too many sign-ups are waiting. Try again later. | More than 200 sign-ups are waiting (P-17). |
| `reapply_limit` | 403 | You have re-applied 3 times. Please ask the teacher. | A rejected sign-up was sent again 3 times (P-19). |
| `setup_done` | 409 | Setup is already done. Sign in instead. | The first teacher exists; the setup route answers 409 (P-01). |
| `setup_code_wrong` | 403 | The setup code is wrong. Look in the server window or data/SETUP_CODE.txt. | The setup code does not match (403; 10 wrong tries in 15 min give 429) (P-02). |
| `last_teacher` | 409 | At least one active teacher is required. | Would leave no active teacher (P-04). |
| `has_open_entries` | 409 | This person is in a running challenge. Wait until it ends, or withdraw them first. | The person has an open or paused entry; a role change or removal waits (P-24, P-27). |
| `was_validator_here` | 403 | You had validator access to this challenge, so you cannot join it. | A former validator tries to join a challenge they saw as a validator (P-25). |
| `not_pending` | 409 | This is no longer waiting for a decision. | Approve or reject of an account that is no longer pending. |
| `bad_prefs` | 400 | These settings are not valid. | Preferences have unknown keys or values. |
| `user_not_found` | 404 | User not found. | No such user for an action on a person. |
| `avatar_type` | - | Use a PNG, JPG, WebP or GIF picture. | The upload is not PNG, JPEG, WebP or GIF by its first bytes (P-13). |
| `avatar_too_large` | - | The picture is too large (max 5 MB, 25 megapixels). | Over 5 MB or 25 megapixels (P-13). |
| `avatar_broken` | - | This picture could not be read. Try another file. | The picture cannot be decoded. |

### Gogs address and verification {#sec:err-g3}

@tbl:err-g3 lists the 37 codes of this group.

Table: Error codes, group Gogs address and verification {#tbl:err-g3 widths=19,9,33,39}

| Code | HTTP | Text shown | Cause |
|---|---|---|---|
| `gogs_url_required` | 400 | Enter your Gogs address, for example http://192.168.45.220:3000/yourname. | The Gogs address is empty at sign-up. |
| `gogs_url_empty` | - | Enter your Gogs address. | The address text is empty (G-01). |
| `gogs_url_bad_url` | - | This does not look like a Gogs address. | The text is not a web address (G-02). |
| `gogs_url_bad_scheme` | 400 | The address must start with http:// or https://. | Not `http://` or `https://`. |
| `gogs_url_wrong_host` | - | This is not the school Gogs server. | The host is not the configured Gogs or one of its aliases (G-02). |
| `gogs_url_no_owner` | - | Add your Gogs user name to the address. | No user name in the path. |
| `gogs_url_bad_name` | - | This Gogs name is not valid. | The owner name has characters Gogs does not allow, or is a reserved path such as `explore`. |
| `gogs_url_credentials_in_url` | - | Never put a password in the address. | The address contains `user:password@` (G-01). |
| `gogs_user_not_found` | 404 | There is no Gogs user "{name}". Check the spelling. | Gogs has no such user; carries `name` (G-03). |
| `gogs_is_org` | 400 | That is an organization. Enter your own account. | A user tried to link an organization (G-04). |
| `gogs_is_user` | 400 | That is a user account. Enter the group's organization. | A group tried to link a user account (GR-16). |
| `gogs_uid_taken` | 409 | This Gogs account is linked to another hub account. Ask the teacher. | Another hub account holds this Gogs id (G-05). |
| `org_taken` | 409 | This organization is already used by another group. | Another group of the challenge holds this organization (GR-19). |
| `gogs_not_configured` | 503 | The teacher has not set up the Gogs connection yet. | No Gogs address or token is set. |
| `gogs_unreachable` | 503 | Gogs did not answer. Your active model is unchanged; try again later. | The hub cannot reach Gogs (503, O-30). |
| `gogs_token_rejected` | - | The hub's Gogs token was rejected. Ask the teacher. | Gogs answered 401 to the bot token (503, G-25). |
| `gogs_forbidden` | - | Gogs refused the hub's bot account. Ask the teacher. | Gogs answered 403 to the bot (503, G-26). |
| `gogs_not_verified` | 409 | Link and verify your Gogs account first. | The student has not linked and verified Gogs yet (409). |
| `org_not_verified` | 409 | The group's Gogs organization is not verified yet. | The group's organization is not verified (409). |
| `verify_no_code` | 409 | Ask for a verification code first. | A check without an active code (409). |
| `verify_expired` | 409 | The code expired. Ask for a new code. | The code is older than 7 days (G-08). |
| `verify_ok` | - | Verified. | Success text, not an error. |
| `verify_repo_not_found` | 409 | Repo {owner}/{repo} not found — wrong name, deleted, or private without challenge-bot as a Read collaborator. | The verify repository does not exist, or the bot cannot see it (G-10). |
| `verify_owner_mismatch` | 409 | That repo belongs to someone else. | The repository belongs to another owner than the one claimed (G-09). |
| `verify_repo_empty` | 409 | The repo is empty. Push the .verify file first. | The repository has no commit. |
| `verify_file_missing` | 409 | No .verify file found at the top of the repo on its default branch. | No `.verify` at the top of the default branch (G-07). |
| `verify_file_empty` | 409 | The .verify file is empty. Paste your code into it. | The file is empty. |
| `verify_file_too_big` | 409 | The .verify file is too big. It should hold only the code. | The file is larger than the limit. |
| `verify_no_code_in_file` | 409 | No code found in .verify. Paste the code exactly. | No `CHUB-XXXX-XXXX` pattern found. |
| `verify_wrong_code` | 409 | The .verify file holds a different code. Your current code is {verify_code}. | A code is present but it is not the active one; carries `verify_code`. |
| `verify_replaced_code` | 409 | That code was replaced. Your current code is {verify_code}. | The code in the file was replaced by a newer one. |
| `verify_no_active_code` | 409 | Ask for a new verification code. | No active code exists for the subject. |
| `verify_gogs_unreachable` | 409 | Gogs did not answer. Try again in a minute. | Gogs did not answer during the check. |
| `verify_token_rejected` | 409 | The hub's Gogs token was rejected. Ask the teacher. | Gogs rejected the bot token during the check. |
| `verify_bot_forbidden` | 409 | Gogs refused the hub's bot account. Ask the teacher. | Gogs refused the bot during the check. |
| `verify_owner_kind_mismatch` | 409 | Use your own account (individual) or the group's organization (group mode). | A user linked an organization or a group linked a user. |
| `repo_must_be_public` | - | This challenge is public: make your repo public in Gogs, then commit again. | A public challenge needs a public repository (G-21). |

### Challenge set-up and life {#sec:err-g4}

@tbl:err-g4 lists the 39 codes of this group.

Table: Error codes, group Challenge set-up and life {#tbl:err-g4 widths=19,9,33,39}

| Code | HTTP | Text shown | Cause |
|---|---|---|---|
| `slug_invalid` | 400 | Short name: 3–40 lowercase letters, digits and dashes. | The short name does not match 3 to 40 lowercase letters, digits and dashes. |
| `slug_taken` | 409 | This short name is already used. | A challenge has this short name (409). |
| `title_required` | 400 | Enter a title. | The title is empty. |
| `spec_too_long` | 400 | The description is too long. | The task text is over 50,000 characters. |
| `classes_invalid` | 400 | Classes: 1–100 unique keys (letters, digits, . _ -). | Not 1 to 100 unique class keys of the allowed characters. |
| `frozen_after_open` | 409 | This cannot change after the challenge opened. | Classes, mode or start were changed after the draft (409, I-17, GR-01, L-05). |
| `changed_reload` | 409 | Someone else changed this. Reload the page and try again. | The row version is out of date (409, L-33). |
| `challenge_closed` | 409 | This challenge is closed. | The challenge is finalized or archived and cannot be edited. |
| `bad_transition` | 400, 409 | This action is not possible right now. | The state change is not in `TRANSITIONS` (409). |
| `cannot_open` | 409 | The challenge cannot open yet. Fix the items listed. | The open check has blocking problems; the answer lists them (409, L-01). |
| `end_before_start` | 400 | The end must be after the start. | The end is not after the start (L-03). |
| `end_required` | 400 | Set an end time. | The end time is empty. |
| `end_too_soon` | 400 | The end time is too soon (it must be after the next eval). | The end is not later than now plus one interval (L-05, L-12). |
| `time_invalid` | 400 | This time is not valid. | The time text cannot be parsed. |
| `min_evals_gt_window` | 400 | Minimum evals cannot be bigger than the window. | The minimum is above K in `last_k` mode (W-02). |
| `group_size_invalid` | 400 | Group size: minimum cannot be bigger than maximum. | `group_min` is above `group_max`. |
| `setting_type` | 400 | Wrong kind of value for {key}. | The value has the wrong type for the setting. |
| `setting_range` | 400 | {key} must be between {lo} and {hi}. | The value is outside the range; carries `lo` and `hi`. |
| `setting_choice` | 400 | Choose one of the allowed options for {key}. | The value is not one of the choices. |
| `setting_bad` | - | This value is not valid. | The extra check of the setting failed (for example a wrong `eval_hours` or `join_filter` shape). |
| `setting_unknown_pillar` | 400 | This pillar is not available with this preset. | A weight names a pillar the preset does not have. |
| `setting_weights_sum` | - | Weights must add up to 1. | Weights do not add up to 1 (M-09). |
| `unknown_setting` | 400 | Unknown setting {key}. | The key is not in `SETTINGS`. |
| `theta_below_empty_model` | 400 | θ must be at least {minimum} — otherwise a model that outputs nothing would score points. | θ is below the empty-model raw score; carries `minimum` (M-06). |
| `has_commits` | 409 | Students have already committed; it cannot go back to draft. | Back to draft after commits exist (409, L-34). |
| `use_reopen` | 409 | Use Re-open to change the end after the challenge ended. | The end of an ended challenge is changed through Re-open (409, L-13). |
| `final_pending` | 409 | The final eval is still running. | Finalize while final results are queued or running (409, F-14). |
| `final_server_fault` | 409 | {n} final runs failed on the server. Re-run them, or exclude those entrants, before finalizing. | Finalize while server-failed final results remain; carries `n` (409, F-08). |
| `nothing_to_rerun` | 409 | No final result needs a re-run. | Final re-run with no server-failed result. |
| `only_after_finalize` | 409 | This is possible only after the challenge is finalized. | The action works only after finalize. |
| `only_in_final_review` | 409 | This is possible only in final review. | The action works only in `final_review` (re-run, exclude, adjustments). |
| `challenge_not_open` | 409 | The challenge is not open. | The challenge is not open (409; Run now, commits). |
| `challenge_ended` | 409 | The challenge has ended. | The end time has passed. |
| `sandbox_not_ready` | 409 | (no text in the files) | Run eval now with `sandbox_ok` false (409, O-18). No text in the files. |
| `eval_running` | 409 | An eval is already running. | Run eval now while an eval runs (409, L-21). |
| `eval_skipped` | 409 | No eval was started (no models or too few images). | Run eval now found no models or too few images (409). |
| `repo_name_invalid` | 400 | Repo name: letters, digits, dot, dash, underscore. | A repository name does not match the pattern. |
| `not_draft` | 409 | Images can only be split automatically while the challenge is a draft. | Auto-split outside draft or scheduled (409, L-36). |
| `final_locked` | 409 | The final pool is locked (the challenge ended). | The final pool is locked (409, D-34, F-12). |

### Joining, groups and entrants {#sec:err-g5}

@tbl:err-g5 lists the 33 codes of this group.

Table: Error codes, group Joining, groups and entrants {#tbl:err-g5 widths=19,9,33,39}

| Code | HTTP | Text shown | Cause |
|---|---|---|---|
| `challenge_not_joinable` | 409 | You cannot join this challenge now. | The state does not allow joining. |
| `join_closed` | 403 | Joining is closed. Ask the teacher. | `join_open` is off (E-02). |
| `join_filter` | 403 | This challenge is for other years or classes. | The student is not in the allowed years or classes (E-03). |
| `already_joined` | 409 | You already joined this challenge. | Already an entrant. |
| `not_enrolled` | - | Join the challenge first. | No entrant for this user in the challenge (403). |
| `ask_teacher_to_leave` | 403 | You already committed a model. Ask the teacher to remove you. | A student with commits cannot leave (E-06). |
| `students_only` | 403 | Only students can enter challenges. | The caller is not a student (or teacher). |
| `group_mode_join_via_group` | 409 | This is a group challenge. Join a group instead. | A group-mode challenge cannot be joined alone (GR-04). |
| `entrant_banned` | - | You are banned from this challenge. | The entrant is banned (403). |
| `entrant_withdrawn` | - | You were removed from this challenge. | The entrant was removed (403). |
| `entrant_frozen` | - | Your group has no members left. | The group has no members left. |
| `banned` | reason | You are banned from this challenge, so this commit was stopped. | A commit stopped because the entrant was banned (commit reason code). |
| `after_end` | reason | The challenge ended before this commit finished its checks. Your previous model stays active. | A commit was still in flight 120 s after the end (commit reason code, C-14). |
| `not_group_mode` | 409 | This challenge is not in group mode. | A group action in an individual challenge. |
| `not_group_mode_adjust` | - | Adjustments exist only in group mode. | Adjustments exist only in group mode (GR-25). |
| `not_in_group` | 400 | Ask the teacher to place you in a group. | A student without a group in a group challenge (403, GR-04). |
| `group_size` | 409 | A group needs {min} to {max} members. | The group size is outside `group_min` to `group_max`; carries `min`, `max`. |
| `group_name_taken` | 409 | This group name is already used. | Another group of the challenge has this name (by skeleton). |
| `group_name_length` | - | Group name: 2 to 20 characters. | Not 2 to 20 characters. |
| `group_name_chars` | - | Group name: letters, digits, dot, dash and underscore only. | Characters outside letters, digits, `.`, `-`, `_`. |
| `group_name_script` | - | This alphabet is not available in the site fonts. | Alphabet not allowed. |
| `group_name_reserved` | - | This group name is reserved. | A reserved word. |
| `group_name_invalid` | - | This group name is not valid. | Another name problem. |
| `already_in_group` | 409 | This student is already in a group in this challenge. | The student has an active or invited membership in this challenge (GR-02). |
| `validators_cannot_join` | 409 | Validators cannot be group members. | A validator was named as a member. |
| `member_not_active` | 409 | This student's account is not active. | The student's account is not active. |
| `leader_not_member` | 409 | The leader must be a member of the group. | The chosen leader is not a member. |
| `leader_only` | 403 | Only the group leader can do this. | A non-leader tried a leader action (403, GR-12). |
| `group_no_leader` | 409 | The group has no leader. Ask the teacher to pick one. | The group has no leader (409, GR-11). |
| `proposals_off` | 403 | Student group proposals are switched off for this challenge. | `group_proposals` is off. |
| `invite_expired` | 409 | This invitation expired. | The invitation is older than 7 days. |
| `rebuild_only_in_draft` | 409 | Rebuilding all groups is possible only in draft. | Rebuilding all groups after the draft. |
| `adjustment_invalid` | 400 | Adjustment: −100 to +100 points with a note. | Points outside -100 to +100 or no note (GR-25). |

### Commit request, repository check and load test {#sec:err-g6}

@tbl:err-g6 lists the 56 codes of this group.

Table: Error codes, group Commit request, repository check and load test {#tbl:err-g6 widths=19,9,33,39}

| Code | HTTP | Text shown | Cause |
|---|---|---|---|
| `sha_invalid` | 400 | Choose a commit from the list (a full 40-character SHA). | Not a 40-character lowercase hex SHA. |
| `already_active` | 409 | This is already your active model. | This SHA is the active model (409, C-05). |
| `daily_limit` | 429 | You used all {limit} commits for today. The count resets at midnight. | `commits_per_day` used; carries `limit` (429, C-08). |
| `cooldown` | 429 | Please wait {seconds} seconds. | Within 60 s of a failed commit or of another repository check; carries `seconds` (429). |
| `too_many_failures` | 429 | Too many failed commits today. Fix the problem with Check repo first. | 20 failed commits in a day (429, C-09). |
| `commit_in_progress` | 409 | A commit is already in progress. | Another commit of the entrant is in flight (409, C-04). |
| `paused_commits_closed` | 409 | The challenge is paused — commits are closed. | Paused with `pause_blocks_commits` on (409, C-12). |
| `repo_not_found` | 404 | Repo {repo} not found, or the bot has no access (add challenge-bot as a Read collaborator). | The repository does not exist or the bot has no access (404, G-10). |
| `repo_owner_changed` | 409 | The repo changed owner. Ask the teacher. | The repository owner id differs from the verified one (409, G-14). |
| `repo_empty` | 409 | The repo is empty. Push miner.py and your .onnx first. | No commit in the repository (409, G-17). |
| `mirror_repo` | 409 | Mirror repos cannot be used. | The repository is a mirror (409, G-19). |
| `fetch_bad_sha` | reason | That commit was not found. | The SHA is not 40 hex characters. |
| `fetch_fetch_failed` | reason | Downloading the commit failed. Try again. | The git transfer failed for a reason not listed. |
| `fetch_forbidden` | reason | The bot cannot read this repo. | Gogs answered 403 for the repository. |
| `fetch_unauthorized` | reason | The bot cannot read this repo. | Gogs answered 401. |
| `fetch_gogs_unreachable` | reason | Gogs did not answer. Try again later. | Gogs could not be reached during the fetch. |
| `fetch_history_too_large` | reason | The repo history is too large to download. Ask the teacher. | The pack is larger than three times the size cap (G-29). |
| `fetch_mirror_repo` | reason | Mirror repos cannot be used. | Mirror repository (G-19). |
| `fetch_owner_changed` | reason | The repo changed owner during the download. | The owner id changed during the download (C-17). |
| `fetch_repo_gone` | reason | The repo was deleted. | Not found, deleted, or private without the bot. |
| `fetch_repo_replaced` | reason | The repo was deleted and created again. Re-link it. | The repository id differs from the first seen: deleted and made again (G-15). |
| `fetch_sha_unreachable` | reason | That commit is no longer on any branch (force-push?). | The server does not offer that SHA (force-push) (C-37). |
| `fetch_miner_missing` | reason | miner.py must be at the top of the repo. | No `miner.py` at the top (C-19). |
| `fetch_other_py` | reason | All code must be in miner.py ({path} is not allowed). | A second `.py` file (C-20). |
| `fetch_no_onnx` | reason | Add at least one .onnx model file. | No `.onnx` file (C-21). |
| `fetch_banned_ext` | reason | Remove {path}: this file type is not allowed. Export your model to ONNX. | A file type on the banned list (C-22). |
| `fetch_pycache` | reason | Remove __pycache__ and .pyc files. | `__pycache__` or `.pyc` files. |
| `fetch_onnx_external_data` | reason | Export the ONNX with all weights inside one file (no .onnx.data). | ONNX weights in a separate file (`.onnx.data`). |
| `fetch_file_type_not_allowed` | reason | {path}: this file type is not allowed. | An extension that is neither required, optional nor ignored. |
| `fetch_symlink` | reason | {path} is a symlink. Push the real file. | A symbolic link (C-23). |
| `fetch_submodule` | reason | {path} is a submodule. Remove it. | A git submodule (C-23). |
| `fetch_lfs` | reason | Git LFS isn't supported — push the real file. | A Git LFS pointer or filter (C-24). |
| `fetch_bad_name` | reason | {path}: this file name is not allowed. | A file name with control, bidi, invisible or Windows-illegal characters, or a reserved Windows name (C-26). |
| `fetch_name_clash` | reason | {path}: two files have the same name (upper/lower case). | Two names that differ only by case. |
| `fetch_too_many_files` | reason | Too many files (max 200). | More than 200 files (C-25). |
| `fetch_too_deep` | reason | Folders are nested too deep (max 4). | Folders nested deeper than 4. |
| `fetch_path_too_long` | reason | {path}: the path is too long. | A path of more than 200 bytes. |
| `fetch_file_too_large` | reason | {path} is too large. | A file above `max_model_mb`. |
| `fetch_total_too_large` | reason | The repo is larger than the limit. | The total is above `max_model_mb`. |
| `fetch_empty_file` | reason | {path} is empty. | A file of 0 bytes, including an empty `miner.py` (C-27). |
| `fetch_miner_too_large` | reason | miner.py is too large (max 256 KB). | `miner.py` is over 256 KB (C-28). |
| `fetch_syntax_error` | reason | miner.py has a syntax error: {detail} | `miner.py` does not parse; carries `detail` with line and message (C-29). |
| `fetch_miner_too_complex` | reason | miner.py is too complex to read. | `miner.py` is too deeply nested to parse. |
| `fetch_zip_unsafe` | reason | This zip is not safe or not readable. | A teacher or baseline zip is encrypted, a bomb, escapes the folder, or is not readable (C-39). |
| `load_import_error` | reason | Loading failed: an import is not available (only numpy, opencv, onnxruntime, pillow, pydantic). | `miner.py` could not be imported in the sandbox (C-31). |
| `load_import_module` | reason | {module} isn't available in the sandbox — use onnxruntime (with numpy, opencv, pillow, pydantic). | The import error names a module that the sandbox does not have; carries `module` (C-31). |
| `load_init_error` | reason | Miner() raised an error while loading. | `Miner()` raised. |
| `load_init_timeout` | reason | Loading the model took too long. | `init` took longer than `load_timeout_s`. |
| `load_oom` | reason | The model needs more memory than allowed. | Out of memory during the load test. |
| `load_crash` | reason | The miner crashed on a sample image. | The miner crashed on a sample image. |
| `load_timeout` | reason | A sample image took too long. | A sample image exceeded three times the image timeout. |
| `load_bad_output` | reason | The output format is wrong (see Check repo). | The output format is wrong. |
| `load_exited` | reason | The miner exited early. | The miner exited early. |
| `load_protocol` | reason | The miner wrote to the hub's private channel. | The miner damaged the protocol channel. |
| `load_server` | reason | The server could not run the load test (not your fault). Please try again. | A sandbox server problem (not the student's fault); the job is retried. |
| `load_too_slow` | reason | The sample images ran far over the time limit. | The sample images ran far over the time limit. |

### Chat {#sec:err-g7}

@tbl:err-g7 lists the 22 codes of this group.

Table: Error codes, group Chat {#tbl:err-g7 widths=19,9,33,39}

| Code | HTTP | Text shown | Cause |
|---|---|---|---|
| `message_empty` | 400 | Write a message first. | The text is empty after normalization (H-03). |
| `message_length` | 400 | The message is too long (max 4000 characters). | Over 4000 characters (H-03). |
| `flood` | 429 | Slow down a little. | Too many messages in a short time (H-05). |
| `duplicate_message` | 429 | You just sent the same message. | The same text as the last message (H-05). |
| `slow_mode` | 429 | Slow mode is on in this channel. | Slow mode of the channel is on (H-05). |
| `muted` | 403 | You are muted in this channel. | The user is muted in the channel (H-25). |
| `channel_locked` | - | This channel is locked. | The channel is locked (H-11). |
| `channel_frozen` | 403 | This channel is archived. | The channel is archived (H-12). |
| `read_only` | - | You can read but not post here. | The user may read but not post (for example a validator in a group channel). |
| `reply_invalid` | 400 | That message cannot be replied to. | The message replied to is in another channel or deleted. |
| `client_msg_id_reused` | 409 | Please send again. | The same client message id with a different text. |
| `edit_window` | 409 | Messages can be edited for 15 minutes. | More than 15 minutes since the post (H-09). |
| `message_deleted` | 409 | This message was deleted. | An action on a deleted message. |
| `pin_limit` | 409 | At most 50 pinned messages. | More than 50 pins (H-12). |
| `search_query` | 400 | Type 2 to 100 characters to search (or pick a person or "Has photo"). | The search text is not 2 to 100 characters and there is no filter (H-34). |
| `search_rate` | 429 | Too many searches. Wait a few seconds. | More than 30 searches per minute (H-34). |
| `photo_too_large` | 413 | This photo is larger than {max_mb} MB. | A photo above 10 MB; carries `max_mb` (H-28). |
| `too_many_photos` | 400 | At most {max} photos per message. | More than 4 photos in a message; carries `max` (H-29). |
| `attachment_invalid` | 400 | A photo is not available any more. Add it again. | A photo of the message is not available any more (H-30). |
| `reaction_limit` | 409 | This message already has {max} different reactions. | More than 20 different emoji on a message (H-13). |
| `reaction_invalid` | 400 | Unknown reaction. | The reaction is not a single emoji (H-13). |
| `cannot_mute_teacher` | 409 | Teachers cannot be muted. | A teacher cannot be muted. |

### Images, labels, pools and imports {#sec:err-g8}

@tbl:err-g8 lists the 41 codes of this group.

Table: Error codes, group Images, labels, pools and imports {#tbl:err-g8 widths=19,9,33,39}

| Code | HTTP | Text shown | Cause |
|---|---|---|---|
| `image_unsupported` | - | Use a JPG, PNG, WebP, GIF or HEIC picture. | The format is not JPEG, PNG, WebP, GIF or HEIC by its first bytes (D-01). |
| `image_incomplete` | - | This picture is damaged or incomplete. Try another file. | The file is truncated or damaged. |
| `image_too_small` | - | This picture is too small. | The shorter side is under 32 pixels. |
| `image_too_large` | 413 | The image is too large (max 100 megapixels / 40 MB). | Over 100 megapixels or 40 MB. |
| `image_heic_unavailable` | - | This phone picture format is not supported here. Use JPG or PNG. | HEIC support is not available. |
| `image_timeout` | - | This picture took too long to read. Try a smaller one. | The helper process needed more than 20 s (D-01). |
| `image_worker_failed` | - | This picture could not be read. Try another file. | The helper process failed for another reason. |
| `image_not_editable` | 409 | This image cannot be edited now. | The image state does not allow label changes. |
| `bad_box` | 400 | A box is not valid. | A box has wrong numbers. |
| `bad_boxes` | 400, 422 | Some boxes are not valid. | Several boxes are wrong. |
| `too_many_boxes` | 400 | Too many boxes on one image. | More than 1000 boxes on an image. |
| `unknown_class` | 400 | Unknown class. | A box uses a class key the challenge does not have (D-45). |
| `bad_mapping` | 400 | The class mapping is not valid. | The import class mapping is not valid. |
| `mapping_incomplete` | 409 | Map every class (or choose to drop it). | A source class has no target and was not dropped. |
| `mapping_required` | 409 | Map the classes first. | The import was committed without a mapping. |
| `bad_op` | 400 | This operation is not possible. | An unknown label transform. |
| `bad_split` | 400 | Choose sample, live or final. | The pool is not sample, live or final. |
| `bad_tags` | 400 | Tags are not valid. | Tags are not a list of short texts. |
| `bad_version` | 400 | That label version does not exist. | The label version does not exist. |
| `stale_base` | 409 | Someone else saved these labels. Load theirs or keep yours as a new version. | The label base version is not the newest (409, D-36). |
| `labels_exist` | 409 | Labels already exist for this image. | Labels exist already (import or contribution). |
| `labels_need_challenge` | 400 | Choose the challenge whose classes to use. | An import needs the challenge whose classes it uses. |
| `no_labels` | 409 | This image has no labels yet. | Review of an image without labels. |
| `no_reviewed_label` | 409 | Some images have no reviewed label. | An image has no reviewed label (pool, or an eval freeze). |
| `prelabel_not_reviewable` | 409 | Model pre-labels must be saved by a person before review. | A model pre-label cannot be reviewed (D-42). |
| `pool_guard` | 409 | Some images cannot go into this pool (see the list). | One or more images cannot go into the pool; the answer lists `failures` (409, D-56). |
| `still_referenced` | 409 | This image is used by past evals; it was retired instead. | The image was retired instead of purged because an eval uses it (D-33). |
| `blob_missing` | 500 | The file is missing on the server. | A file of the blob store is missing. |
| `consent_required` | 400 | Tick the consent box (my photo, no identifiable people). | The validator did not tick the consent box (V-02). |
| `empty_upload` | 400 | The upload is empty. | The body is empty. |
| `too_many_pending` | 429 | Too many uploads are waiting for review. | A validator has 1000 pending contributions (V-01). |
| `use_import` | 415 | Use Import for zip files. | A zip was sent to the single-image route. |
| `import_running` | 409 | This import is already running. | The import is already committing. |
| `import_zip_missing` | 409 | The uploaded zip is gone. Upload it again. | The stored zip is gone. |
| `member_too_large` | 413 | A file in the zip is too large. | A zip member is above the limit. |
| `zip_corrupt` | - | This zip is damaged or not a zip. | Not a zip, or damaged (D-17). |
| `zip_too_many_entries` | - | The zip has too many files (limit {limit}). | More than 50,000 entries (D-17). |
| `zip_encrypted` | - | The zip is password protected. Remove the password and try again. | The zip has encrypted entries. |
| `zip_too_big` | - | The zip unpacks to more than the allowed size. | The unpacked size is above 4 GB. |
| `zip_bomb` | - | The zip looks unsafe (it unpacks far too large). | A compression ratio above 100 on an entry over 1 KB. |
| `zip_crc` | - | A file in the zip is damaged: {name}. | A member fails its checksum; carries `name`. |


## Codes without a text {#sec:err-missing}

The code raises these codes, but neither text file has an `errors.<code>` line for them. The page shows a readable form of the
key instead of a sentence (O-51). They should get a text.

Table: Codes that have no text {#tbl:err-missing widths=26,24,50}

| Code | Raised in | Meaning |
|---|---|---|
| `bad_name` | `library.py` | A folder name is empty, too long (over 60 characters) or has unprintable characters (D-50). |
| `too_many_folders` | `library.py` | More than 200 folders (409, carries `limit`). |
| `folder_exists` | `library.py` | A folder with this name exists, ignoring case (409, D-50). |
| `bad_folder` | `library.py` | An unknown or malformed folder id such as `f:x` (D-51). |
| `bad_status` | `library.py` | An unknown label status in a filter. |
| `sandbox_not_ready` | `scheduler.py` | **Run eval now** while `sandbox_ok` is false (409, O-18). Other texts with this name (`control.problem.sandbox_not_ready`, `alert.sandbox_not_ready`) exist for the checklist and the alert, not for this error. |
| `fetch_miner_not_utf8` (reason code) | `fetch.py` | `miner.py` is not valid UTF-8 (C-28); the commit history shows the readable key. |

The scoring modules also raise `ScoringConfigError` codes (`weights_invalid`, `weights_sum`, `pillar_missing`,
`window_min_gt_k`, `window_hours_needs_now`, `window_mode`); the API layer turns the ones a teacher can cause into
`setting_weights_sum`, `min_evals_gt_window` and `theta_below_empty_model`, and the others cannot be reached through the
validated settings.

## Logging {#sec:err-logging}

Table: Where the hub writes what {#tbl:logs widths=24,24,52}

| What | Where | Notes |
|---|---|---|
| Application log | standard output, appended by systemd to `/opt/challenge-hub/logs/hub.log` | Python `logging`, level from `config.toml` `[server] log_level`, format `time level logger: message`. |
| Access log | the same file | uvicorn's access log; `hub.logsafe` replaces secret query values (the TV link key) with `<hidden>`. |
| Engine log | `/opt/challenge-hub/logs/engine.log` | The private Docker engine, level `warn`. |
| Install log | `/opt/challenge-hub/install.log` | One line per installer step with the time. |
| Windows boot log | `C:\ChallengeHub\boot.log` | The keep-alive task; renamed to `.1` at 1 MB. |
| Run log of a student run | blob `eval_results.log_blob` | First and last 32 KB of stderr; shown to members only for live evals when `reveal_live_logs` is on, and never for the hidden final pool before finalize (F-07). |
| Audit log | table `audit` | Every change of state; never rotated or pruned. |

The installer writes `/etc/logrotate.d/challenge-hub`: size 5 MB, 5 files kept (O-46). A hub started by hand does not rotate.

The loggers are `chub.app`, `chub.bg`, `chub.api`, `chub.scheduler`, `chub.jobs`, `chub.evals`, `chub.board`, `chub.commits`,
`chub.challenges`, `chub.machine`, `chub.gt`, `chub.gt.import` and `chub.admin`. An exception inside a background thread is
logged with its traceback under the logger of that module and the loop goes on (the scheduler tick, a worker, the
housekeeping, a board rebuild). A secret never appears in a log: Gogs errors pass through `gogs.redact`, and `chub diagnostics`
removes keys named like a token, secret, password, hash, cookie, session or code, and 64-hex strings.


# Build and release design {#sec:build}

This chapter describes how the pieces of a release are made and how a new version reaches a school PC. It is for developers
who ship a USB folder. The step-by-step recipes are in the Developer Guide (CHUB-DEV) and the install steps in the
Installation Guide (CHUB-INS).

## The web build {#sec:build-web}

`tools/dev.sh ui` (or `npm run build` in `web/`) runs Vite. The source is `web/src/`; the output goes to `static/app/` with
hashed file names, and a small plugin moves `index.html` up to `static/index.html`. The build target is ES2022, CSS is split
per chunk, and the hub version from `hub/__init__.py` is baked into the bundle as `__CHUB_VERSION__` (the page compares it
with the `x-chub-version` header and reloads once when the hub was upgraded, O-45). The base address is `/static/app/`.

The npm packages are pinned in `web/package.json`: Svelte 5.59, Vite 8.4, TypeScript 6.0, `svelte-check`, Lucide (icons),
uPlot (charts), `emojibase-data` (the emoji list) and the `@fontsource-variable` fonts (Inter, JetBrains Mono, Manrope,
Newsreader, Nunito, Space Grotesk). Hashed assets are served with `Cache-Control: public, max-age=31536000, immutable`;
everything else under `/static` revalidates.

## The sandbox image {#sec:build-image}

`sandbox_image/build.sh` builds `chub-sandbox:1` from `python:3.12-slim-bookworm`, installs only the hash-locked packages of
`requirements.lock` (numpy, opencv-python-headless, onnxruntime, pillow, pydantic) with `pip install --require-hashes
--no-deps`, removes pip, setuptools and wheel, removes setuid bits, copies `harness.py`, sets user 65534 and the entry point
`python -I /opt/chub/harness.py`, and saves the image as `bundle/out/chub-sandbox-1.tar`. No apt packages are installed. The
installer loads the tar into the private engine; `ops.selftest` reloads it if the image id differs from the bundled `.id` file
(O-54).

## The USB bundle {#sec:build-bundle}

`bundle/build.sh [--no-wsl] [--no-devkit] [--no-student-kit] [--rebuild-image] [--rebuild-ui] [--zst]` runs on a PC with
internet and writes `bundle/out/ChallengeHub-<version>/`. The stages are:

Table: Stages of `bundle/build.sh` {#tbl:build-stages widths=8,30,62}

| Stage | Name | What happens |
|---|---|---|
| 0 | Downloads | Every file in `versions.env` is fetched into `bundle/out/cache` and checked against its SHA-256; a different hash stops the build (`CHUB_TRUST_NEW=1` prints a new hash once, to be compared with the publisher's and pasted). |
| 1 | Sandbox image tar | Built if missing or older than its sources (`--rebuild-image`). |
| 2 | Web UI | Only with `--rebuild-ui`. |
| 3 | Linux release payload | Portable CPython 3.12 (python-build-standalone), the hash-locked runtime packages (`starlette`, `uvicorn`, `dulwich`, `pillow`, `pillow-heif`, `numpy`, `scipy`, `tzdata`, `cryptography`) installed with `uv pip install --require-hashes --no-deps`, a check that they import, the application folders copied without caches, the static Docker engine with its `daemon.json`, `crun`, the image tar, `bin/`, systemd units and the file `VERSION` (`VERSION` and `BUILD_EPOCH`). |
| 4 | USB folder | `linux/` with installer, `START-HERE.txt` with the version filled in (CRLF line ends). |
| 5 | Windows part | `windows/build-wsl.sh` builds `chub-wsl.tar` (Debian slim with systemd, the same release installed with `install.sh --rootfs-build`, the image preloaded by a throw-away engine); the WSL `.msi` and the PowerShell and BAT files are added with CRLF line ends. |
| 6 | Dev kit | `build-devkit.sh`: project source, Node.js, `node_modules`, wheels, portable Python, `setup.sh` (no Playwright: its browsers are about 600 MB). |
| 7 | Student kit | `build-student-kit.sh`: the miner template, `local_check.py`, the scoring code, and a portable Python with exactly the sandbox packages for Linux and Windows. |
| 8 | Manifest | `MANIFEST.sha256` with the SHA-256 of every file. |

The pinned downloads (`versions.env`) are: portable CPython 3.12.16 (build 20261110), the static Docker engine 29.10.0,
`crun` 1.31, Node.js 26.13.1, the WSL installer 3.0.5, the Windows embeddable Python 3.12.10 (the last 3.12 with Windows
binaries), and the base image `debian:bookworm-slim`. A release must be at least two weeks old when pinned. The Python
locks are `bundle/locks/runtime.lock`, `dev-linux.lock`, `student-linux-extra.lock` and `student-windows.lock`; they are
refreshed with `relock.sh`.

`tools/repack.sh OLD NEW` makes a new USB folder from an old one and the changed code: it keeps Python, packages, engine and
image, replaces `hub/`, `static/`, `docs/`, `sandbox_image/` and `student_kit/` with the files of the working copy, and
refuses to run while the version in `hub/__init__.py` equals the old one. A new package or a new image needs the full build.

## Install design {#sec:build-install}

`install.sh` is also the upgrade and repair script (O-14); `data/` is never touched. Its order is: checks (administrator,
x86-64, bundled Python runs, manifest, clock, disk, port and data location through `preflight.py`, information about an
existing Docker and about AppArmor or SELinux); safety (when upgrading, the OLD program's `upgrade-guard` checks that no eval
runs and makes a backup; an old version without the guard gets a plain copy of the database); install: create the user
`chub`, make the folders, stop the old hub and engine, copy the release into `releases/.new-<version>-<pid>`, move it to
`releases/<version>`, switch `previous` and `current` with atomic renames, keep only the current and the previous release,
link `/usr/local/bin/chub`, write `engine.env` and the logrotate file, install and enable the systemd units and start the backup
timer, create `config.toml` on a first install, write `state.json`; start the engine and the hub; run the self-test, and if it
fails try `crun` and then the other cgroup driver; print the web addresses and the setup code. The installer exits with the
self-test's code.

## Upgrade and rollback design {#sec:build-upgrade}

- **Upgrade** (`chub upgrade <USB folder>`, which runs the new `install.sh --yes`): the old program's `upgrade_guard` refuses while an eval is running (an eval whose deadline has passed and that has no live job is stuck after a crash and does not count, O-44) or a challenge is in `ending` or `final_running`, then takes a backup tagged `pre-upgrade` and writes `backups/pre-upgrade.json` with its path and the schema version. The new hub applies the migrations at start, each in one transaction, and refuses a database from a newer version.
- **Rollback** (`chub rollback`): the hub must be stopped. If the database schema is not newer than the previous release can read, only the links `current` and `previous` are swapped. If the newer version migrated the database, the backup taken before the upgrade is restored (with `keep_machine`, no migration) and the message says that work done after the upgrade is lost; without that backup the command refuses and tells the teacher to ask for help.
- **Restore** (`chub restore`): the hub must be stopped; an encrypted backup is first decrypted into `data/tmp`; the manifest and the database are checked; the old data folder is moved aside, not deleted; an older database is migrated; a backup of a newer version is refused; on a different machine `needs_calibration` is set and sessions are reset (O-42, O-43).
- **Running challenges keep the sandbox image** they started with; the self-test compares the loaded image with the bundled one (O-44).

## Tests that guard the build {#sec:build-tests}

`tests/bundle/airgap_test.sh` installs on a machine with no network and runs the self-test, a repair, backup and restore,
upgrade and rollback, and the refusals; `wsl_rootfs_test.sh` boots the WSL root file system and checks that services start by
themselves and the image is preloaded; `devkit_test.sh` runs the dev kit setup, the tests, the UI build, the dev server and
`repack.sh` with no network; `test_ops.py` tests `hub/ops.py` (backup, restore, rollback, retention, diagnostics, a self-test
that fails closed). Static checks used: `shellcheck -S warning` on every script, and a PowerShell parse check and an ASCII-only
check of the Windows scripts (Windows PowerShell 5.1 reads files without a byte-order mark as ANSI). The numbers and results
are in the Test Plan and Report (CHUB-TST).

# Glossary {#sec:glossary}

Table: Terms used in this document {#tbl:glossary widths=22,78}

| Term | Meaning |
|---|---|
| Challenge Hub, the hub | The product: the web app and its sandbox on the hub PC. |
| hub PC | The computer (Linux, or Windows with WSL2) that runs the hub. |
| Gogs | The school's git server where students keep their code. |
| challenge-bot | The normal Gogs account the hub uses to read repositories; its token is its key. |
| teacher, student, validator | The three roles (a validator is a senior who audits and mentors). |
| challenge | One competition (like an SN44 element). |
| entrant | Who competes: one student (individual mode) or one group (group mode). |
| group, leader | Group mode: the team, and the one member who commits. |
| miner | The entrant's `miner.py` plus `.onnx` model (the SN44 / TurboVision miner contract). |
| commit | Choosing a Gogs commit (SHA) as the active model; the hub fetches, checks and test-starts it. |
| snapshot | The immutable copy of a commit's accepted files under `data/snapshots/`. |
| model hash, content hash | SHA-256 of the sorted `.onnx` file hashes; SHA-256 of the `miner.py` hash and the model hash. |
| sandbox | The locked container a miner runs in; the sandbox engine is the hub's own Docker (`chub-engine`). |
| harness | `sandbox_image/harness.py`, the program inside the container that talks to the hub. |
| eval | One cycle: the same N live images for every active model, every X minutes. |
| slot | The planned time of an eval, `anchor + k·X`. |
| final eval | One run on the hidden final pool after the end. |
| pool | Where an image is used: Sample (public), Live (evals), Final (hidden). |
| image library | The Images tab: all photos, folders, labels, review, sending to pools. |
| reviewed | A label a person accepted; only reviewed images can go into a pool. |
| pillar | One component of the score (mAP50, FP, precision, recall, F1) on a scale of 0 to 100. |
| IoU | Intersection over union: the overlap of two boxes, from 0 to 1. |
| GT | Ground truth: the correct boxes of an image. |
| TP, FP, FN | True positive (a correct box), false positive (a wrong box), false negative (a missed box). |
| FPPI | False positives per image. |
| AP, mAP | Average precision of one class; the mean over classes. |
| score: raw, after | Raw is the weighted sum of pillars; after is after θ, β and the floor. |
| θ, β, floor | Threshold subtracted from the raw score, multiplier, and minimum of the part above the threshold. |
| empty model | A model that predicts nothing: FP pillar 100, everything else 0. |
| window score | Mean of the last K counted evals; official once the minimum evals are reached, else provisional. |
| RED, GREY, LAT | Own fault (score 0, counts); not counted; latency fail (score kept). |
| warm-up | The first timed images that are not part of the latency statistic. |
| p95 | The 95th percentile of the timed image times. |
| streak | Consecutive latency failures of one (entrant, content hash); three exclude it. |
| echo | A round trip with a zero payload, measured before student code runs; its median is subtracted from every timing. |
| tie-break, first-seen | The SN44 copy rule; first-seen is when the hub first saw a model in a repository. |
| anchor (tie-break) | The first member of a group, the one every newcomer is compared with. |
| anchor (slots) | The time from which slots are counted. |
| lease, heartbeat | The time a worker owns a job, and the signal that renews it. |
| idempotency key | A text that makes the same request create only one job or commit. |
| board snapshot | The precomputed leaderboard JSON. |
| self-test, calibrate | `chub selftest`; Admin › Health › Calibrate. |
| USB folder | The offline install folder `ChallengeHub-<version>`. |
| WSL2 | Windows Subsystem for Linux 2: how Windows runs the Linux release. |
| rule ID | An identifier such as `C-08` of a row in `docs/edge-cases.md`. |

## Index of commands {#sec:cmd-index}

Table: Index of commands {#tbl:cmd-index widths=22,78}


| Where | Commands |
|---|---|
| `chub` | `status`, `start`, `stop`, `restart`, `logs`, `selftest`, `backup`, `restore`, `rollback`, `upgrade`, `reset-teacher`, `setup-code`, `make-teacher`, `diagnostics`, `retention`, `set-setting`, `https off`, `use-crun`, `engine-set`, `set-port`, `version`, `help` (@tbl:cli-chub) |
| `python -m hub` | `serve`, `setup-code`, `reset-teacher`, `make-teacher`, `check-audit`, `demo` (@tbl:cli) |
| `python -m hub.ops` | `selftest`, `backup`, `restore`, `upgrade`, `upgrade-guard`, `rollback`, `retention`, `diagnostics`, `status`, `https-off`, `set-setting`, `idle-check`, `config-set` (@tbl:cli-ops) |
| `tools/dev.sh` | `setup-check`, `ui`, `ui-watch`, `test`, `serve`, `shell` |
| `bundle/build.sh` | `--no-wsl`, `--no-devkit`, `--no-student-kit`, `--rebuild-image`, `--rebuild-ui`, `--zst` |
