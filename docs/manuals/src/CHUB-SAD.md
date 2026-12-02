---
id: CHUB-SAD
title: Software Architecture Document
subtitle: How Challenge Hub is built, why it is built this way, and where it can fail (arc42)
version: 1.0
date: 2026-12-02
status: Issued for review
audience: Developers, school IT and reviewers who need to understand the structure of the hub
history:
  - 1.0 | 2026-12-02 | Challenge Hub project | First issue
---

# Introduction and goals {#sec:goals}

This chapter says what the hub is for, which qualities matter most, and who cares about the architecture. It is for
everybody who reads this document. The structure follows the arc42 template: twelve chapters, always in the same
order, so a reader who knows arc42 finds each topic where they expect it.

## What the system is {#sec:what}

Challenge Hub is a small web application that runs a classroom copy of the public track of Bittensor subnet 44
(SN44, TurboVision). Students train an object detector (YOLO), push `miner.py` and an `.onnx` model to the school Gogs
server, and choose a commit. Every X minutes the hub takes the same N live images for every active model, runs each
model inside a locked container (the **sandbox**), scores the answers, and shows a leaderboard. After the end time one
hidden **final eval** decides the final ranking. The hub is not a Bittensor node, it does detection only, and it
runs fully offline on the school network.

The hub has three kinds of users: the **teacher** (runs the hub), **students** (compete), and **validators** (senior
students who audit and mentor). School IT installs the hub PC and the Gogs server. The functional requirements are in
the Software Requirements Specification (CHUB-SRS); this document explains the structure that satisfies them.

## Quality goals {#sec:qgoals}

@tbl:qgoals lists the five goals that shaped every decision, in priority order. When two goals conflict, the one
higher in the table wins. The scenarios that make each goal measurable are in @sec:scenarios.

Table: The five quality goals, in priority order {#tbl:qgoals widths=14,40,46}

| Goal | Meaning for the hub | Where the architecture serves it |
|---|---|---|
| Safe | Student code is untrusted. It must never touch the host, the labels, the database or the Gogs token. | Sandbox per run (AD-02, AD-03), copy-in snapshots that are only hashed on the host (AD-01), image decoding in a helper process (AD-19) |
| Fair | Every model gets the same images, the same time limits and a score that can be recomputed exactly. A hub fault never counts against a student. | Frozen evals (AD-08), stored predictions and score versions (AD-09), GREY outcomes (AD-12), whole-core slots (AD-20), latency as a gate only (AD-10) |
| Offline | Nothing is downloaded at run time: no CDN, no font service, no update check, no telemetry. | Bundled Python, packages, engine, image, fonts, texts and themes (AD-06, AD-16, AD-22) |
| Fast | Pages feel instant for a class of about 50 people on one small PC. | Precomputed board snapshot (AD-05), one poll for everything (AD-17), static web build with prefetch (AD-06), SQLite on local disk (AD-04) |
| Easy to run | A teacher, not an IT person, installs, backs up, upgrades and recovers it. | One installer, one `chub` command, restart-safe jobs (AD-04, AD-21), nightly backup (AD-21), settings in the web page (AD-15) |

## Stakeholders {#sec:stakeholders}

Table: Stakeholders and what they expect from the architecture {#tbl:stakeholders widths=18,30,52}

| Stakeholder | Role | Expectation |
|---|---|---|
| Teacher | Runs challenges, labels images, resolves problems | The hub keeps running without attention; every number on the board can be explained; no IT knowledge needed. |
| Student | Competes, uses the web pages | Fast pages, clear reasons for every red or grey card, no way to see hidden data. |
| Validator | Audits and mentors | Read access to code and results, a safe way to contribute photos, no access to the hidden final pool before the end. |
| School IT | Installs Gogs and the hub PC | A fixed install layout, no conflict with an existing Docker, no internet need, a short list of open ports and rights. |
| Developer | Changes the code and ships a new USB folder | Small modules, rule IDs in code and tests, a dev kit that works offline. |
| Reviewer | Checks safety and fairness | Clear trust boundaries, every rule traceable to a test. |

# Constraints {#sec:constraints}

This chapter lists what the architecture may not change. It is for developers and reviewers.

## Technical constraints {#sec:tech-constraints}

Table: Technical constraints {#tbl:tech-constraints widths=24,46,30}

| Constraint | Detail | Why |
|---|---|---|
| Offline at run time | No CDN, no font service, no internet call, no telemetry. Internet is allowed only on the development PC that builds the USB folder. | The classroom network has no internet. |
| Untrusted student code | `miner.py` and `.onnx` run only inside the sandbox. The host never imports, unpickles or `onnx.load`s them; it only hashes bytes. | Safety goal. |
| No TurboVision code | The reference repository has no licence. The hub copies no code; it matches only the public miner interface and reimplements published formulas from scratch. | Legal. |
| SN44 miner contract | `class Miner` with `predict_batch(batch_images, offset, n_keypoints)`, result frames with `boxes` of `x1,y1,x2,y2,cls_id,conf`, all code in `miner.py`, ONNX only. | Student skills transfer to the real subnet. |
| CPU only | No GPU is assumed anywhere. | School hardware. |
| Platforms | x86-64 Linux, and Windows 10/11 through WSL2. The Windows path has not yet been run on a real Windows PC. | School hardware; see RK-05. |
| Python 3.12, SQLite | One process with threads; one SQLite file in WAL mode. | Simple to install and back up. |
| Gogs 0.14.4 or newer | Gogs is run by school IT; the hub gets only a normal `challenge-bot` account. Older Gogs versions have known security bugs. | Security; see RK-07. |
| Web browsers | Chrome and Edge 90+, Firefox ESR 115+, Safari 15+ (O-32). | Classroom PCs. |

## Organisational and convention constraints {#sec:org-constraints}

- **Edge cases are the specification.** Every rule in `docs/edge-cases.md` has an ID such as `C-08`. Tests that cover a rule carry the ID in their name (`test_C08_day_boundary`). A rule is changed in the document first, then in the code, then in the test.
- **Times are UTC in the database** and are read only through `hub.clock`, so tests can use a fake clock (AD-14).
- **No secrets in logs, URLs or git.** The Gogs bot token lives only in `data/config.toml` (file mode 0600).
- **Texts are data.** Everything a user reads comes from `static/texts/*.json`, and errors are text keys (`errors.<code>`), never raw exceptions.
- **English UI, editable texts, fonts and themes** without a rebuild (O-51, O-52).
- **Do not break the demo.** The demo hub (`python -m hub demo`) uses the real modules and replaces only the sandbox and Gogs; it is never active in a normal installation.

# Context and scope {#sec:context}

This chapter shows the hub from outside: who talks to it and over which interface. It is for IT and developers.

## Business context {#sec:business-context}

@fig:context shows the hub and its neighbours. Browsers are the only clients. Gogs is the only other server the hub
talks to. The USB stick is the only way software and updates arrive.

![System context: browsers, Gogs, school IT, the USB stick and the classroom TV](../assets/diagrams/dg-context.png){#fig:context width=90%}

Table: Neighbours of the hub {#tbl:neighbours widths=18,28,54}

| Neighbour | Direction | What is exchanged |
|---|---|---|
| Browsers (students, teacher, validators) | in | The web app (static files), the JSON API under `/api`, uploads as raw request bodies, one poll request every few seconds. |
| Classroom TV | in | The board page at `/tv/<slug>` or a read-only link, same data as the board. |
| Gogs server | out | Gogs API v1 with the bot token in a header (user, organization, repository, branches, raw files) and git over HTTP (one SHA fetched with dulwich). |
| Container engine `chub-engine` | out | The `docker` command line talking to a private socket. Containers are started, killed, inspected and removed. |
| School IT | people | Creates the `challenge-bot` account, installs Gogs, keeps the OS up to date. |
| USB stick | people | The installer, all packages, the sandbox image, updates, and backups on request. |

## Technical context {#sec:technical-context}

@fig:deploy-lan shows the school network. The hub PC, the Gogs server and the classroom PCs are on one LAN. Only the
hub PC runs the hub and the sandbox. Students never reach the sandbox; they reach only the web port.

![The school LAN: hub PC, Gogs server, classroom PCs and TV](../assets/diagrams/dg-deploy-lan.png){#fig:deploy-lan width=90%}

Table: Technical interfaces {#tbl:interfaces widths=22,18,60}

| Interface | Protocol and port | Notes |
|---|---|---|
| Web and API | HTTP on port 8090 (HTTPS optional) | Plain HTTP is the normal case on the LAN (AD-18). A strict Content Security Policy and a Host header allow-list protect the page (S-11, S-12). |
| Gogs API | HTTP, address from `config.toml` | Connect timeout 3 s, read timeout 20 s, environment proxies ignored (O-17), token only in the `Authorization` header (G-27). |
| Git fetch | HTTP smart protocol through dulwich | One SHA per fetch into a temporary bare repository; never a checkout (AD-01). |
| Engine | `docker` CLI, `unix:///run/chub-engine.sock` | The hub's own engine, not the system Docker (AD-02). |
| Sandbox protocol | stdin and stdout of the container | 4-byte length plus payload frames; see CHUB-SDD chapter 7. |
| Files | local disk under `/opt/challenge-hub/data` | Database, blob store, snapshots, config, backups. |

# Solution strategy {#sec:strategy}

This chapter gives the main ideas in one place and links each to the decision that records it. It is for
developers.

@tbl:strategy maps each quality goal to the approach that serves it.

Table: Solution strategy by quality goal {#tbl:strategy widths=14,56,30}

| Goal | Approach | Decisions |
|---|---|---|
| Safe | A fresh container per run with no network, a read-only root file system, all capabilities dropped, a non-root user, whole CPU cores, a memory limit with no swap, a process limit, and a hard kill at the deadline. Student files are copied into the hub at commit time and only hashed on the host. | AD-01, AD-02, AD-03, AD-19 |
| Fair | Evals in the style of SN44: the same N images for every model, chosen and frozen in one database transaction. Scores are stored as pillars and can be recomputed from stored predictions. Our own faults are GREY, never zero. | AD-08, AD-09, AD-10, AD-12, AD-13 |
| Offline | Everything ships on the USB stick. Texts, themes and fonts are files read at run time. | AD-06, AD-16, AD-22 |
| Fast | The board is precomputed per challenge and filtered per viewer. One poll request carries chat, notifications and board versions. The web app is a static Svelte build. | AD-05, AD-06, AD-17 |
| Easy to run | SQLite and a durable job queue with leases make every restart safe. One `chub` command covers install, status, backup, restore, upgrade and rollback. | AD-04, AD-21, AD-23 |

The central ideas:

- **Eval cycles like SN44.** The scheduler opens slots at `start + k·X`. A busy or disallowed slot is skipped and never run later (AD-12). Every active model is scored on the same frozen image list.
- **Copy-in snapshots.** A commit copies exactly one Git SHA into `data/snapshots/<commit id>/`. Gogs can be force-pushed later; the snapshot cannot change (AD-01).
- **One sandbox per run, with the hub's own engine.** The hub controls a private container engine through the docker command line (AD-02). The harness inside the image speaks a small framed protocol (AD-03).
- **SQLite WAL and a job queue with leases.** All state is one database file; long work is a job that can be resumed or failed after a crash (AD-04).
- **Precomputed board snapshot.** The leaderboard is built once per eval, re-score or settings change, and filtered per viewer when it is read (AD-05).
- **One poll.** One browser tab per browser polls for chat, unread counts, notifications and board versions; the other tabs listen through a BroadcastChannel (AD-17).
- **Svelte static build, texts and themes at run time.** The page is built once; wording, fonts and colours are files a teacher can edit (AD-06, AD-16).
- **WSL2 for Windows.** The Windows installer imports one Linux distribution that holds the same release as the Linux install (AD-07).

# Building blocks {#sec:blocks}

This chapter divides the hub into blocks and says what each block owns. It is for developers. The detailed design of
every module is in the Software Design Document (CHUB-SDD), chapter 3.

## Level 1: the whole system {#sec:level1}

@fig:components shows the main blocks and their dependencies. The hub is one Python process. The web app runs in the
browser. The sandbox engine and Gogs are separate programs.

![Building blocks: web app, API, jobs, scheduler, scoring, sandbox engine, Gogs client and database](../assets/diagrams/dg-components.png){#fig:components width=95%}

Table: Level-1 building blocks {#tbl:level1 widths=17,38,25,20}

| Block | Responsibility | Main code | Owns |
|---|---|---|---|
| Web app | Everything the user sees: pages, labeling window, chat, TV board. A static Svelte 5 build that talks to the API. | `web/src/`, built into `static/app/` | Browser state only (preferences cache, drafts) |
| API layer | Routes, sign-in check, CSRF check, input allow-lists, error codes, security headers, Host check. | `hub/app.py`, `hub/webutil.py`, `hub/api/*.py` | No data |
| Domain services | The rules: accounts, challenges and their state machine, entrants, groups, commits, evals, board, integrity tools, chat, notifications, image library, ground truth. | `hub/users.py`, `challenges.py`, `entrants.py`, `groups.py`, `commits.py`, `evals.py`, `board.py`, `integrity.py`, `channel.py`, `notify.py`, `library.py`, `gt/` | Tables of their area |
| Background services | The scheduler (slots, final, clock jumps), job workers, repo watch, housekeeping. | `hub/scheduler.py`, `jobs.py`, `watch.py`, `background.py` | `jobs`, `watch_polls`, `repo_heads`, `model_first_seen` |
| Scoring | Pure functions: parse miner output, match boxes, pillars, composite score, window, latency streak, tie-break, bootstrap. No database, no clock. | `hub/scoring/` | Nothing |
| Sandbox | Starts one container per run, speaks the protocol, times every image, maps every failure to an outcome. | `hub/sandbox/`, `sandbox_image/` | Nothing (results go to the database through evals) |
| Gogs client and fetch | Gogs API v1 client, URL parsing, `.verify` check, safe fetch of one SHA and the file rules. | `hub/gogs.py`, `hub/fetch.py` | Nothing |
| Storage | The SQLite file, the content-addressed blob store, the snapshot folders, `config.toml`. | `hub/db.py`, `hub/blobs.py`, `hub/config.py` | `data/` |
| Operations | Self-test, backup, restore, upgrade, rollback, retention, diagnostics, the command line. | `hub/ops.py`, `hub/cli.py`, `bundle/` | `backups/`, install folder |

Dependencies point downwards only. The API layer calls domain services; domain services call scoring, storage and
the sandbox; scoring calls nothing. Two small exceptions use a late import on purpose: `challenges.transition` calls
the chat and the board after a state change, and `evals.finish_if_complete` calls the board; each call is wrapped so
that a failure there can never stop the state change itself.

## Level 2: the `hub/` package {#sec:level2-hub}

@tbl:level2-hub groups the modules by purpose. Every module starts with a comment block that says what it does and
which rule IDs it follows.

Table: Modules of the `hub/` package by purpose {#tbl:level2-hub widths=22,78}

| Group | Modules |
|---|---|
| Start-up and web | `__main__`, `cli`, `app`, `app_state`, `background`, `webutil`, `api/` (15 route modules) |
| Foundation | `clock`, `config`, `db`, `blobs`, `audit`, `security`, `logsafe`, `disk`, `machine` |
| People and entry | `users`, `avatars`, `entrants`, `groups` |
| Challenge life | `challenges`, `schedule`, `scheduler`, `pools_auto`, `runslots` |
| Models and evals | `gogs`, `fetch`, `watch`, `commits`, `evals`, `jobs`, `gallery`, `board`, `integrity` |
| Images and labels | `images`, `images_worker`, `library`, `gt/store`, `gt/yolo_io`, `gt/boxes`, `gt/contrib` |
| Chat | `channel`, `notify` |
| Scoring | `scoring/types`, `parse`, `sn44`, `coco_map`, `compose`, `window`, `latency`, `similarity`, `bootstrap` |
| Sandbox | `sandbox/engine`, `sandbox/driver` (and `sandbox_image/harness.py` inside the image) |
| Operations | `ops`, `backup_crypt` |
| Demo only | `demo/build`, `demo/scenes`, `demo/sim` (never loaded in a normal installation) |

The process has these long-lived threads, all started in the application lifespan by `hub/background.py` and stopped
through one stop event:

- the **scheduler** thread (one loop, tick every 2 s);
- **job workers**: the eval lane has one worker per free core slot, the check lane two, the quick lane one and the default lane two;
- the **repo watch** thread (one poll every 300 s, at most four repositories at a time);
- the **housekeeping** thread (hourly);
- one short **heartbeat** thread per running job.

Request handlers run in Starlette's thread pool. Every thread has its own SQLite connection.

## Level 2: the sandbox {#sec:level2-sandbox}

The sandbox has three parts, shown in @fig:sandbox.

- `hub/sandbox/engine.py` is the only module that knows docker flags. It builds the `docker run` command line, stages a snapshot into a private folder, and kills, inspects and removes containers.
- `hub/sandbox/driver.py` is the host side of the protocol. For one run it starts the container, waits for `hello`, measures the echo overhead, sends `init`, then sends the images one at a time and times each answer. It maps every failure to an outcome: `ok`, `own_fail` (red) or `grey`.
- `sandbox_image/harness.py` runs inside the container as `python -I /opt/chub/harness.py`. It moves the protocol to private file descriptors, redirects every print to stderr, imports `miner.py`, builds `Miner`, and answers each request.

![Sandbox run: container limits, protocol and streamed images](../assets/diagrams/dg-sandbox.png){#fig:sandbox width=95%}

## Level 2: the web app {#sec:level2-web}

The web app is a Svelte 5 single-page application built with Vite. The source is in `web/src/` and the build output
goes to `static/app/` with hashed file names.

- **Shell** (`App.svelte`, `shell/`): decides what to show from the sign-in phase (set-up, sign-in, waiting for approval, must change password, normal), draws the top bar, the phone bottom bar and the toasts.
- **Library code** (`lib/`): the API client (sends `X-CHUB: 1` on every write), the one poll with the leader tab, the router on the history API, session and preferences stores, the text loader, the board store, and small helpers.
- **Views** (`views/`): one file per page or area. Teacher, data and validator screens are loaded lazily through `routes.teacher.ts`.
- **Mock layer** (`lib/api/mock.ts`): the same JSON shapes as the real API, used for the design preview and the UI tests; it is enabled only by `?mock=1`.

The built page loads texts from `static/texts/<lang>.json` (and `<lang>.teacher.json`), themes from
`static/themes/<name>/`, and fonts from `static/fonts/` at run time (AD-16).

## Data stores {#sec:stores}

Table: Where data lives {#tbl:stores widths=22,38,40}

| Store | Content | Properties |
|---|---|---|
| `data/hub.sqlite` | All structured data: people, challenges, entrants, commits, evals, scores, board snapshots, chat, audit, jobs, settings. | WAL, `synchronous=FULL`, busy timeout 30 s, foreign keys on; one connection per thread; numbered migrations. |
| `data/blobs/ab/cdef…` | Normalized images, thumbnails, gzip JSON of predictions and timings, run logs, avatars, chat photos. | Named by SHA-256, immutable, written tmp → fsync → rename. |
| `data/snapshots/<commit id>/` | The accepted files of one commit. | Built beside and renamed in; hard links into the blob store where possible; never changed. |
| `data/config.toml` | Settings that need a restart, and the Gogs bot token. | Mode 0600; written by tmp → fsync → rename. |
| `data/tmp/` | Uploads in progress and staging. | Cleaned hourly. |
| `data/backups/`, `/opt/challenge-hub/backups/` | Backup files `.chubbak`. | Mode 0600, optional encryption. |

# Runtime views {#sec:runtime}

This chapter follows the most important flows from request to result. It is for developers and for IT who debug a
problem. Each flow names the module that does each step. Rule IDs are in brackets.

## Sign-up and Gogs verification {#sec:rt-signup}

@fig:seq-signup shows the flow. A student can link Gogs while the account is still waiting for approval (P-18).

![Sign-up, Gogs `.verify` check and approval](../assets/diagrams/dg-seq-signup.png){#fig:seq-signup width=95%}

1. The student sends `POST /api/signup`. `users.signup` creates a `pending` user (role `student` or `validator` only) and the API gives a limited session. Sign-ups are limited to 20 per computer address per hour, or 200 per hour for all addresses when per-address limits are switched off (P-17).
2. The student sends `POST /api/me/gogs/link` with the profile address. `commits.start_link` parses the address (`gogs.parse_gogs_url`), asks Gogs through the bot who owns that name, refuses an organization for a user and a user for a group, refuses a Gogs account that another hub account already holds (G-05), and writes a `verify_codes` row with a code `CHUB-XXXX-XXXX` that is valid for 7 days. The user is `code_issued`.
3. The student creates the repository named in the answer (default `tv-verify`) and commits a file `.verify` with the code.
4. The student sends `POST /api/me/gogs/verify` (at most one check per 10 s and 30 per hour). `commits.check_link` calls `gogs.check_verify_file`: the bot reads `.verify` on the default branch, checks that the repository owner id is the claimed account, and that the normalized code matches (case, spaces and line ends do not matter, G-06). On success the user becomes `verified` and the code is `used`. On failure the API answers with a reason key and hints about near misses (for example a wrong file name, G-07).
5. The teacher approves the sign-up with a role (`users.approve`). The user becomes `active` and the limited session becomes a full one.

## Commit {#sec:rt-commit}

@fig:seq-commit shows the commit flow. The press of the button only records a request; a job does the work.

![Commit: fetch, checks, load test and activation](../assets/diagrams/dg-seq-commit.png){#fig:seq-commit width=95%}

1. `POST /api/challenges/<slug>/commits` calls `commits.request_commit`. `can_commit` checks that the user is an active student (or teacher), that an entrant exists, that the entrant is not banned, that the challenge accepts commits (open, or paused with commits allowed), that the end has not passed, that in group mode the user is the leader and the group organization is verified, and that Gogs is healthy.
2. The request checks the SHA format, refuses a SHA that is already active, applies the daily limit (setting `commits_per_day`, counted by local day, C-08), the failure limit (20 failed commits per day, C-09), and a 60 s wait after a failed commit. The idempotency key `commit:<entrant>:<client id>` makes a double click return the same row (C-04). A partial unique index allows only one commit in flight per entrant.
3. One row in `commits` (state `requested`) and one job `commit_fetch` in the `check` lane are written.
4. The job sets `fetching` and calls `fetch.fetch_snapshot`: it checks that the repository still has the same owner and repository ids, fetches only that SHA into a temporary bare repository (a pack pre-scan refuses decompression bombs), walks the tree at the SHA, applies the file rules (C-18 to C-32), checks the owner again, stores the accepted files in the blob store and builds `data/snapshots/<commit id>/`.
5. A rule violation ends the commit as `rejected` with a reason code that the student sees as words. A public challenge refuses a private repository (G-21). State `checking` stores the file list, the model hash and the content hash.
6. State `load_test`: `commits.load_test` takes a core slot, starts the sandbox and runs `Miner` on up to two public sample images (C-33). A sandbox server problem is retried by the job queue; a student problem ends the commit as `rejected` with `load_<category>`.
7. `commits.activate` makes the previous active commit `superseded`, sets the new one `active`, and records the first-seen time if the watch has not yet seen the model. Group members get a notification.

## One eval cycle {#sec:rt-eval}

@fig:seq-eval shows an eval cycle from the slot to the board.

![One eval cycle: slot, freeze, runs, scoring and board snapshot](../assets/diagrams/dg-seq-eval.png){#fig:seq-eval width=95%}

1. Every 2 s the scheduler looks at each challenge. For an `open` challenge it asks `schedule.latest_due_slot` for the latest slot `anchor + k·X` that is due and not yet used. It skips the slot, and writes an `eval.skipped` audit row, when calibration is needed, the sandbox is down, the disk is low, the engine disk is full, the slot is outside the eval hours (no audit row), the teacher asked to skip, or an eval of this challenge is still running (L-22 to L-24, O-18, O-35, O-36).
2. `evals.create_eval` runs in one transaction. It chooses the images (`sample_live`), reads the latest reviewed label version of each image, marks those versions frozen, creates a seed from an HMAC of the challenge secret, takes the roster `{entrant: active commit}`, and stores the score configuration version. Every roster entry becomes one `eval_results` row and one `eval_run` job in the `eval` lane. An entrant whose active commit has a settled latency exclusion gets an immediate GREY result.
3. A worker leases the job, loads the snapshot, and waits for free cores (`runslots`). The sandbox driver runs the container, sends the images one at a time in the frozen order, and returns a `RunResult`.
4. The worker judges latency (p95 after warm-up, with a re-time for a borderline result), maps the outcome (ok, own fault, or GREY), parses every frame, computes the pillars and the composite score, and stores the predictions, the timings and the score row. Then it updates the latency streak.
5. `evals.finish_if_complete` closes the eval when no result is queued or running: `done`, `partial` or `not_counted`; it counts image use and rebuilds the board snapshot (`board.build`).
6. The poll tells every open browser that the board version changed; the page fetches the new board.

No database transaction ever spans a sandbox run (O-37): the worker writes its results in short transactions.

## End of a challenge and the final eval {#sec:rt-final}

@fig:seq-final shows the end of a challenge.

![End, final eval, final review and finalize](../assets/diagrams/dg-seq-final.png){#fig:seq-final width=95%}

1. At the end time (or on **Stop now**) the scheduler moves the challenge to `ending`. No eval starts at or after the end (L-11).
2. In state `ending` it waits for a running live or quick eval (F-06) and for commits in flight, for at most 120 s after the end (C-14, F-05). Commits still in flight after that are withdrawn with reason `after_end`.
3. It marks every active commit `final` and calls `create_eval` with kind `final`: all usable images of the hidden final pool, in one seeded order, with a 3 hour deadline. The challenge becomes `final_running`. If there is no final eval to run, it goes straight to `final_review`.
4. When the final eval is finished, results that ended GREY with a server problem are retried up to twice (F-08). Then the challenge becomes `final_review`. Re-score and re-run tools are open, labels of the final pool are locked (F-12).
5. The teacher presses **Finalize**. The challenge becomes `finalized` and the board is rebuilt. Students and validators can see the final ranking and their final scores only from now on (F-07, F-19).

## Chat poll {#sec:rt-poll}

@fig:seq-poll shows how one browser asks for all changes.

![The one poll with the leader tab](../assets/diagrams/dg-seq-poll.png){#fig:seq-poll width=95%}

1. Only one tab per browser (the leader) calls `GET /api/poll?cursor=...&visible=1`. The leader holds a lease in `localStorage`, renews it every 2 s, and shares each answer with the other tabs through a BroadcastChannel (H-15).
2. The cursor has three parts: the newest chat event number, the newest notification id and a signature of the read state, channel list and board versions. When the cursor is current, the answer is `{"changed": false}` with the next poll delay.
3. Otherwise the server returns new and edited messages (at most 200 per answer, then `more`), notifications, unread and mention counts, and the version number of every board the user may see.
4. The delay is 3 s for a visible tab and 30 s for a hidden one, with a random spread of plus or minus 20 percent. When more than 150 polls arrived in 10 s the delay grows, up to 60 s.
5. A changed board version makes the page fetch `GET /api/challenges/<slug>/board`.

## Saving labels {#sec:rt-labels}

The labeling window saves one image at a time. This flow has no diagram.

1. The window loads the image and its label versions with `GET /api/gt/images/<id>/labels`. The newest version number is the `base_version`.
2. A save sends the boxes and the `base_version` to `POST /api/gt/images/<id>/labels`. `gt/store.save_labels` cleans the boxes (`gt/boxes.clean_boxes`), computes QA warnings, and writes a new version `vN+1` with status `saved`.
3. If the `base_version` is no longer the newest, the server answers `409 stale_base` and the window offers to load the other version or keep its own as a new one (D-36). Versions are never edited or deleted.
4. A person confirms a version with **review**; only a person's version (not a model pre-label, D-42) can be reviewed, and bad boxes block it (I-18). Only reviewed versions can be used by an eval.
5. Changing labels of an image that sits in a locked final pool needs an audited "unfreeze" reason (D-40).

## Start-up and crash recovery {#sec:rt-recovery}

At start the hub opens the database (a failed `quick_check` moves the file aside and exits with code 3, O-38),
applies migrations, starts the services, and then `scheduler.recover_on_start` closes evals whose deadline passed
while the hub was down as GREY `server_restart` (L-29).

The offline rehearsal found a gap here (RK-01). After `kill -9` systemd restarted the hub in 6 s, which is before the
lease of the dead jobs ended (120 s), so the start-up recovery never saw them and an eval stayed `running` for ever.
The fix is a second recovery: `scheduler.recover_dead_jobs` runs every 30 s while the hub runs. A dead eval job past
its eval's deadline turns GREY `server_restart`; any other dead job is queued again (if attempts remain) or failed.
The installer's idle check also no longer counts such a stuck eval as running (O-44).

## Backup and restore {#sec:rt-backup}

`chub backup` (and the nightly timer at 02:30) calls `ops.backup`. It takes a consistent online copy of the database
(`sqlite3` backup API), adds the referenced blobs, the config file and certificates, writes a manifest with SHA-256
of every file, verifies the tar, optionally encrypts it with a passphrase and verifies the encrypted file by
decrypting it once, and then renames it to its final name (O-39, O-41). `chub restore` refuses to run while the hub
runs, moves the old data folder aside (it is kept), checks the manifest and the database, migrates an older
database, and refuses a backup from a newer version (O-43).

# Deployment {#sec:deployment}

This chapter shows where the parts run and how they are installed. It is for school IT and for developers.

## Linux {#sec:dep-linux}

The Linux installer (`linux/install.sh` on the USB folder, run with `sudo`) puts one fixed layout on the PC (O-13).
Nothing outside this layout is changed except the `chub` command, a log rotation file and the systemd units.

Table: Services and units on Linux {#tbl:units widths=22,38,40}

| Unit | What it runs | Important settings |
|---|---|---|
| `chub-engine.service` | `chub-engine-run`: a static `dockerd` with its own socket `/run/chub-engine.sock`, its own data-root `/opt/challenge-hub/engine`, no bridge, no iptables, no userland proxy. | Restart on failure; `Delegate=yes` (cgroups); `OOMScoreAdjust=-500`; never reads `/etc/docker/daemon.json`, never touches an existing Docker (O-07). |
| `challenge-hub.service` | `chub-hub-run`: the hub with the bundled Python, as user `chub`, with `python -m hub --data /opt/challenge-hub/data serve`. | Starts after the engine; restart on failure, but not after exit code 3 (bad configuration, O-19) or 4 (a second copy, O-20); `OOMScoreAdjust=-300`; log appended to `logs/hub.log`. |
| `chub-backup.timer` and `.service` | `chub-hub-run backup --nightly` every day at 02:30 (random delay up to 5 minutes, `Persistent=true`). | Keeps 7 daily and 4 weekly backups (O-40). |

The service files have no `PrivateTmp`: the hub stages miner files under `/tmp` and the private engine must see the
same folder. On a machine without systemd, `CHUB_SUPERVISE=1` makes `chub-hub-run` restart the hub after a crash, but
not after exit code 3 or 4.

The container runtime is `runc`. When AppArmor or SELinux blocks it, `chub use-crun` switches the engine to the
bundled static `crun` (O-09); the installer tries this automatically when the first self-test fails, then tries the
other cgroup driver.

The installer order is fixed: every check comes before the first change, so a failed check leaves nothing half
installed (O-03): suitable computer (administrator, x86-64, bundled Python runs, USB copy matches the manifest,
clock, disk, port, data location), safety before change (idle check and backup when upgrading), install files,
start, self-test. The first start prints a one-time setup code; it is also in `data/SETUP_CODE.txt` until the first
teacher exists.

## Windows with WSL2 {#sec:dep-windows}

The Windows path has not yet been run on a real Windows PC. It was built from the same Linux release and checked
as far as a Linux container allows (the root file system boots, services start by themselves, the image is
preloaded). @fig:deploy-windows shows its parts.

![Windows: WSL2 distribution, port proxy, firewall and scheduled task](../assets/diagrams/dg-deploy-windows.png){#fig:deploy-windows width=90%}

- `windows/install.bat` starts `install.ps1`, which asks for administrator rights, checks the PC, enables the Windows features for WSL2 (restarting the PC and resuming by itself after sign-in), installs WSL from the offline `.msi`, imports the distribution `chub` from `chub-wsl.tar`, and sets up the start-up task.
- Inside the distribution `chub` runs the same release as on Linux, with systemd enabled (`wsl.conf`). The installer never changes an existing `.wslconfig` (O-06).
- A scheduled task ("ChallengeHub keep-alive", script `chub-boot.ps1`) starts the services, keeps the distribution alive with a long-running `sleep` (WSL stops an idle distribution), checks the hub every 30 s and asks `chub start` when it does not answer (O-21).
- Because the WSL address changes, the task re-points a `netsh` port proxy `0.0.0.0:<port>` to the new address whenever it changes (O-26). With `-Mirrored` (Windows 11 22H2 and later, no `.wslconfig`) WSL shares the network instead and no proxy is needed.
- A firewall rule for the local subnet is added with the user's consent (O-28).
- Behind the port proxy every client has the same address; the self-test detects this and switches off per-address limits (S-02). Per-account limits stay.

`selftest.bat` checks the PC without installing anything, and reports PASS, WARN or FAIL for each point, including
the exact reason when virtualization is off or WSL is blocked (O-04).

## The USB folder {#sec:dep-usb}

`bundle/build.sh`, run on a PC with internet, writes `ChallengeHub-<version>/`:

Table: Contents of the USB folder {#tbl:usb widths=20,80}

| Part | Content |
|---|---|
| `linux/` | `install.sh`, `uninstall.sh`, the release payload (portable CPython 3.12, hash-locked packages, the application code, the static Docker engine and `crun`, the sandbox image tar), the `chub` command and the systemd units. |
| `windows/` | `install.bat`, `selftest.bat`, `uninstall.bat` and their PowerShell scripts, `chub-wsl.tar` (Debian slim plus the Linux release, image preloaded) and the WSL `.msi`. |
| `devkit/` | The project source, Node.js, `node_modules`, wheels and portable Python so that a developer can run tests and rebuild the web app with no internet. |
| `student-kit/` | The miner template, `local_check.py`, the scoring code and portable Python for Linux and Windows. |
| `MANIFEST.sha256` | SHA-256 of every file. Installers check it first and name a damaged file (O-01). |
| `START-HERE.txt` | One page that tells the reader where to begin. |

## Installed folders {#sec:dep-folders}

@fig:folders shows the installed folders and the USB folder side by side.

![Installed folders under `/opt/challenge-hub` and the USB folder](../assets/diagrams/dg-folders.png){#fig:folders width=90%}

Table: Folders under `/opt/challenge-hub` {#tbl:folders widths=22,78}

| Folder or file | Content |
|---|---|
| `releases/<version>/` | One folder per installed version: `app/` (code and `static/`), `python/`, `engine/`, `images/` (the sandbox image tar), `bin/`, `VERSION`. |
| `current`, `previous` | Symbolic links to the running release and the one before it; switched atomically for upgrade and rollback. |
| `data/` | `hub.sqlite`, `blobs/`, `snapshots/`, `tmp/`, `backups/`, `certs/`, `logs/`, `config.toml`, `hub.lock`, `SETUP_CODE.txt` (until the first teacher exists). Never replaced by an upgrade (O-14). |
| `engine/` | Data root of the private container engine. |
| `backups/` | Backups made by `chub backup`, the nightly timer and before an upgrade. |
| `logs/` | `hub.log` and `engine.log`, rotated by size (5 MB, 5 files) through `/etc/logrotate.d/challenge-hub`. |
| `home/` | Home folder of the `chub` user. |
| `engine.env`, `state.json` | Runtime choice and cgroup driver for the engine; names of the current and previous release. |

## Sizing {#sec:dep-sizing}

Table: Sizing and limits that matter for the hub PC {#tbl:sizing widths=28,34,38}

| Item | Value | Source |
|---|---|---|
| Free disk at install | Refused below 20 GB, warning below 50 GB | O-11 |
| Free disk at run time | Uploads and live evals stop below 5 GB; read-only below 1 GB | O-35, `hub/disk.py` |
| Engine disk | Checked every 5 min; below 5 GB finished containers and unused layers are removed; below 2 GB live evals pause | O-36 |
| Cores for the sandbox | `engine.eval_cores` in `config.toml`; default all cores except core 0 | `hub/runslots.py` |
| Cores and memory per run | Challenge settings `cores` (default 2) and `memory_mb` (default 4096) | `hub/challenges.py` |
| Parallel runs | The number of eval workers is the number of whole-core slots: `len(eval cores) // cores` (at least 1) | `hub/background.py` |
| Class size | Designed for about 50 people at once on one PC | Plan |
| Throughput estimate | For 40 entrants, 50 images and a model of about 100 ms per image plus 4 s start-up, one eval takes about 3 minutes on 2 slots | Plan estimate, not a measurement |
| Memory of the hub process | Below 0.5 GB resident in the offline rehearsal (30 students); the sandbox memory is extra | Rehearsal metrics |

# Cross-cutting concepts {#sec:crosscut}

This chapter describes ideas that many modules share. It is for developers and reviewers.

## Security layers {#sec:sec-layers}

@fig:security-layers shows the layers. A request or a student file passes several of them; no single layer is relied
on alone. The Security Document (CHUB-SEC) has the full threat model.

![Security layers from the network to the sandbox](../assets/diagrams/dg-security-layers.png){#fig:security-layers width=90%}

Table: Security layers and the code that implements them {#tbl:sec-layers widths=18,56,26}

| Layer | Measure | Code |
|---|---|---|
| Network and Host | LAN only; the Host header must be an IP address, `localhost` or a configured name (DNS-rebinding guard, S-12) | `app._host_ok` |
| Browser protections | Content-Security-Policy with `script-src 'self'` (no inline scripts), `frame-ancestors 'none'`, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: same-origin`, a Permissions-Policy that denies camera, microphone and location | `app.Headers`, `app.csp` |
| Sign-in | scrypt password hashes with a random salt; unknown users take the same time (S-01); 5 failures per 15 min per account and address, 50 per account; sessions are random tokens in an HttpOnly SameSite=Lax cookie and only their SHA-256 is stored; idle timeout 2 h, or 14 days with "Remember me" | `hub/security.py` |
| CSRF | The header `X-CHUB: 1` is required on every request that is not GET, HEAD or OPTIONS (S-03) | `webutil._check` |
| Authorization | Every route declares who may call it; a read that is not allowed answers 404, never 403 (S-05) | `webutil.api`, `board.view`, `api/evals.access` |
| Input | Allow-lists of body fields (unknown keys give 400, S-08); size limits; fixed content types; no user-supplied paths (S-09) | `webutil.fields`, `api/gt.py` |
| Output | Svelte escapes text; the Markdown reader returns data, never HTML; chat text is stored raw and normalized (bidi, zero-width and control characters removed, H-03) | `web/src/lib/md.ts`, `channel.sanitize` |
| Untrusted data on the host | Images are decoded in a helper process with a 20 s timeout; zip files are read by index with bomb and path checks; git packs are pre-scanned; ONNX files are only hashed | `images`, `gt/yolo_io`, `fetch` |
| Sandbox | See AD-02 and AD-03 | `hub/sandbox/` |
| Secrets | The bot token lives only in `config.toml` (0600), is never returned by the API (only its last four characters), and is removed from every error text by `gogs.redact` (G-27); the key of a TV link is hidden in the access log (`hub.logsafe`) | `config`, `gogs`, `logsafe` |
| Accountability | Every change of state writes an audit row; the audit log is a hash chain | `hub/audit.py` |
| Backups | Mode 0600, optional AES-256-GCM, teacher only (no web download) | `ops`, `backup_crypt` |

## Roles and the 404 rule {#sec:roles}

The `@api(auth=...)` decorator in `hub/webutil.py` is the only gate. It accepts `None` (anyone, still CSRF-checked
for writes), `limited` (signed in, including a pending user with a limited session), `user` (any active role),
`student`, `validator`, `teacher`, or `staff` (teacher or validator). A pending user may call only a short list of
routes (`/api/me`, `/api/logout`, `/api/signup`, `/api/me/gogs`, `/api/state`, `/api/texts`), and a user who must
change a temporary password may call only the password routes.

Inside a handler, the rule "a forbidden read looks like a missing one" is used for challenges that are drafts, chat
channels, group data, evals and results of other entrants, final results before finalize, code, flags, and blobs. The
helper is `webutil.not_found()`. Images are never addressed by file name or image id by students: an eval image is
addressed by (eval, position) with the same access rule as the eval detail (S-06).

## Persistence {#sec:persistence}

- All code reads and writes the database through `hub/db.py`. `db.tx()` starts `BEGIN IMMEDIATE` so the write lock is taken at once; a nested use joins the outer transaction.
- Times are UTC ISO-8601 strings with a `Z` suffix and microseconds, which sort correctly as text. JSON columns hold compact JSON with sorted keys written by `db.dumps`.
- Schema changes are new numbered files in `hub/migrations/`; each runs in one transaction and is recorded in `meta.schema_version`. A database from a newer version is refused (O-43).
- Immutable history is protected by triggers: the audit table cannot be updated or deleted, and the provenance columns of images and contributions cannot change.
- Blobs are content-addressed and immutable; a blob is deleted only when nothing in the database refers to it (retention and image purge).
- No transaction spans slow work. A sandbox run, a Gogs call or a fetch always happens outside a transaction (O-37).

## Jobs and leases {#sec:jobs}

Slow or retryable work is a row in the table `jobs`. `jobs.enqueue(kind, idem_key, payload)` is idempotent: the same
`idem_key` never creates a second job. A worker takes the best queued job of its lanes by priority, then age, sets
`state='running'` and a lease of 120 s, and a small thread renews the lease every 15 s. A handler may finish with a
result, raise `JobError` (permanent, no retry) or any other exception (retry while `attempt < max_attempts`, default 2).
When a job fails for good, a registered hook can turn it into a GREY result. Jobs of a dead worker are found by their
expired lease: at start and every 30 s while the hub runs (RK-01).

Table: Lanes and job kinds {#tbl:lanes widths=14,30,56}

| Lane | Job kinds | Notes |
|---|---|---|
| `eval` | `eval_run` | Priority 10 final, 30 live, 60 quick. One worker per core slot. |
| `check` | `commit_fetch` | Fetch, file rules and load test; two workers. |
| `quick` | `preflight`, `audit_rerun` | One worker. |
| `default` | `rescore_challenge`, `prelabel` | Two workers. |

## Clock and time {#sec:clock}

Logic never calls `time.time()` or `datetime.now()`. It calls `hub.clock.now()`, `ts()` or `monotonic()`, and tests
replace the clock with a `FakeClock` that can advance both clocks or jump only the wall clock. The sandbox driver is
the one exception: it uses `time.perf_counter()` on purpose, because it measures real durations of an external
process. Scheduling time math lives in pure functions (`hub/schedule.py`) that take times as arguments. The scheduler
compares wall time with monotonic time every tick; a difference of more than 2 minutes is a clock jump and is audited
(L-26, L-27, O-49).

## Audit chain {#sec:audit}

`audit.log` writes one row for every state change: who, when, what, before and after values, reason, batch. Each row
stores `sha256(previous hash + canonical row)`. Database triggers refuse an update or a delete, and `python -m hub check-audit` (and the Health page) verify the chain, so an edit made outside the program is detected (A-08). Settings
changes are written as a batch with `revertable=1` so that the teacher can revert a batch and so that the
announcement composer can show "Images per eval: 50 → 30".

## Error model {#sec:error-model}

- A handler raises `ApiError(code, status, **extra)`. The wrapper turns it into JSON `{"error": code, ...extra}` with that HTTP status. The browser looks up `errors.<code>` in the texts and fills `{placeholders}` from the extra fields. Raw exceptions are never shown.
- Typed errors from lower layers carry a stable code: `GogsError.code`, `ImageError.code`, `AvatarError.code`, `ScoringConfigError.code`, `EngineError`. Fetch rule violations are values (`Rejection`), not exceptions.
- A sandbox failure is never an exception for the student: it becomes an outcome with a category (CHUB-SDD, chapter 8).
- The database errors "locked" and "full" become 503 with `Retry-After` and 507 (O-35, O-37).

## Texts, themes and fonts {#sec:texts}

All wording is in `static/texts/en.json` and `en.teacher.json`; the page loads them at run time and merges them. A
key exists in exactly one of the two files (O-58). A missing key shows a readable form of the key, so a missing text
never breaks a page (O-51). Colours, sizes and fonts come from theme tokens in `static/themes/<name>/theme.css`; there
are nine themes and a user picks one in **Appearance**. If a theme or font is missing the default theme and system
fonts are used (O-52). None of this needs a rebuild.

## Accessibility and the phone {#sec:a11y}

Pages work from 861 px wide up with a top bar and below that with a bottom bar (O-59). Controls have labels for
keyboards and screen readers, focus is visible, the countdown and toasts use `aria-live`, true positive, false
positive and false negative boxes differ by line style and icon, not only by colour, motion can be reduced, and
contrast meets AA (O-53).

## Plain HTTP on the LAN {#sec:plain-http}

The normal installation serves plain HTTP. Browser functions that exist only on secure origins are never used without
a fallback: random identifiers use `crypto.getRandomValues` (not `crypto.randomUUID`), and copy buttons have a
fallback. HTTPS is optional: put `cert.pem` and `key.pem` into `data/certs/`, or set `https_cert` and `https_key`
in `config.toml`; a bad certificate is checked at start, exits with code 3 and a message, and `chub https off` brings
HTTP back (O-29).

## Logging and monitoring {#sec:logging}

The hub logs with Python's `logging` to standard output; systemd appends it to `logs/hub.log`; the loggers are named
`chub.*` (`chub.scheduler`, `chub.jobs`, `chub.evals`, `chub.board`, `chub.app`, `chub.bg`, ...). Run logs of student
code are separate: the last 64 KB of stderr of each run, stored as a blob. The **Health** page shows the engine,
sandbox, Gogs, disk, engine disk, clock jump, calibration state, backups, the job queue and the audit chain; **Needs
you** shows alerts. `chub diagnostics` builds a zip without secrets (O-57).

## Configuration layers {#sec:config-layers}

Table: Three layers of settings {#tbl:config-layers widths=20,38,42}

| Layer | Where | Changed by | Takes effect |
|---|---|---|---|
| Start-up | `data/config.toml` | The installer (also `chub set-port`), Admin › Gogs (token), Admin › Health (backup passphrase), or a text editor | After a restart. A wrong value exits with code 3. |
| Site | table `settings` (keys such as `site_name`, `signup_open`, `default_theme`) | Admin › Site settings; every change is audited and can be reverted | At once |
| Challenge | `challenges` columns and JSON `settings` | **Control**; one audit batch per save; row version lock (L-33) | At once for the board; "future only" for eval parameters (L-15, L-19, L-20) |

# Architecture decisions {#sec:decisions}

This chapter records the decisions that shape the hub. It is for developers and reviewers who want to know why
something is the way it is before they change it. Each decision has an ID `AD-NN`, the context that forced it, the
decision, its consequences and the rules (IDs from `docs/edge-cases.md`) that pin it down. The decisions are in
groups: safety (AD-01 to AD-03, AD-19), data and jobs (AD-04, AD-08, AD-09, AD-26), scoring (AD-10 to AD-13), time
(AD-12, AD-14), settings and texts (AD-15, AD-16), web (AD-05, AD-06, AD-17, AD-18, AD-24), operations (AD-07, AD-20 to
AD-23, AD-25).

## AD-01 Copy a commit into the hub; fetch with dulwich; never check out {#sec:ad01}

- **Context.** Students keep their code in Gogs and can force-push at any time. Running student files from a checkout on the host would be unsafe, and a score must belong to a fixed set of bytes.
- **Decision.** At commit time the hub fetches exactly one SHA with dulwich into a temporary bare repository, walks the tree objects one by one (never a working copy), applies the file rules, stores the accepted bytes in the blob store and builds an immutable folder `data/snapshots/<commit id>/` from hard links. On the host `miner.py` is only parsed as text (`ast.parse`) and `.onnx` files are only hashed.
- **Consequences.** A later force-push cannot change a scored model (C-34). Symbolic links, submodules, LFS pointers, odd names and banned file types are rejected before anything is stored. The hub needs the disk for every snapshot. A model hash (SHA-256 of the sorted `.onnx` hashes) and a content hash (with the `miner.py` hash) exist for every commit; the tie-break and the latency streak use them.
- **Rules.** C-17 to C-34, G-16, G-19, G-29.

## AD-02 The hub's own container engine, driven by the docker command line {#sec:ad02}

- **Context.** The sandbox needs cgroup limits and strong isolation on a school PC that may already run a Docker. The same code must work with the system Docker on the development PC and with the private engine in production.
- **Decision.** The USB folder carries a static `dockerd`, started as `chub-engine` with its own socket, data-root and pid file, no bridge, no iptables and no userland proxy. The hub talks to it through the `docker` command line (`DOCKER_HOST` set per call, environment proxies removed), not through a Python library. Only `hub/sandbox/engine.py` knows docker flags. Containers are not started with `--rm`, because the driver must read `State.OOMKilled` after the process died; every container has the label `chub.run=<run label>` so orphans can be removed.
- **Consequences.** There is no conflict with an existing Docker (O-07). No Python dependency is needed. The engine's disk is a separate resource that the hub watches (O-36). The self-test proves the limits on every machine and fails closed (O-08); `crun` is the fallback runtime (O-09).
- **Rules.** O-07 to O-09, O-18, O-36, O-54, O-55, R-01.

## AD-03 A framed protocol on stdin and stdout; images streamed one by one {#sec:ad03}

- **Context.** Student code prints, may write to any file descriptor it finds, and must not see the images before it is loaded. Latency must be measured from outside.
- **Decision.** The container runs with a read-only root, no network, all capabilities dropped, `no-new-privileges`, user 65534, a cpuset of whole cores, a memory limit with the swap limit set to the same value (so no swap), a process limit, no core dumps, a tmpfs `/tmp` that cannot execute programs, and no log driver. The harness moves the real stdin and stdout to high close-on-exec descriptors, makes descriptor 0 an empty file and descriptor 1 an alias of 2, and only then imports `miner.py`. Messages are a 4-byte big-endian length plus a payload; every request carries a sequence number that the reply repeats. The driver first measures the round-trip overhead with a zero payload (`echo`, before any student code runs), then sends `init`, then sends the images one at a time and times each answer. The reply carries only fixed-word failure categories; tracebacks go to stderr.
- **Consequences.** A miner cannot read images before `init` has finished. Printing is harmless. A miner that damages the stream is red ("protocol corrupted", R-22). The log is the first and last 32 KB of stderr (64 KB total). Time per image is the round trip minus the median echo time.
- **Rules.** R-04 to R-34, T-04, T-05.

## AD-04 SQLite with a job queue in the same file {#sec:ad04}

- **Context.** One PC, about 50 users, a teacher who backs up by copying files, and work (fetch, run, score) that must survive a restart.
- **Decision.** One SQLite file in WAL mode with `synchronous=FULL`, a connection per thread, `BEGIN IMMEDIATE` transactions, and a busy timeout of 30 s. A table `jobs` holds durable work with idempotency keys, leases and heartbeats. No external database or message broker.
- **Consequences.** A power cut loses no committed row (O-23). There is one writer at a time, so transactions must be short and no transaction may span a sandbox run, a Gogs call or a fetch (O-37). A locked database becomes a 503 with `Retry-After`. Backups use the SQLite online backup API. Migrations are numbered SQL files.
- **Rules.** O-22, O-23, O-37, O-38, O-39, L-29, L-30.

## AD-05 A precomputed board snapshot, filtered per viewer {#sec:ad05}

- **Context.** Every student looks at the same board many times; building it needs every result of a challenge, the window math and the tie-break.
- **Decision.** `board.build` computes the full teacher view once and stores it as JSON in `board_snapshots` with a version number. It runs after every eval, re-score and settings change, after state changes that alter the board, and when a read finds the snapshot older than 30 s. A change of a window or tie-break setting does not rebuild the board by itself: it reaches the board with the next rebuild, at the latest 30 s later. `board.view` removes, per viewer, what that viewer may not see: real names, test entries, repository paths, other people's details, the teacher-only chips and the final ranking before finalize.
- **Consequences.** A page read costs one JSON read and a filter. The board is a pure function of the database (W-17), so a re-score or a setting change gives the same board as a fresh build. The snapshot grows with entrants × 30 columns.
- **Rules.** W-01 to W-17, B-01 to B-20, M-13, T-14.

## AD-06 A Svelte static build with a mock layer {#sec:ad06}

- **Context.** The first plan named vanilla JavaScript. The pages grew (labeling window, chat, charts, teacher tools), and the teacher has no internet to load anything.
- **Decision.** Svelte 5 and Vite build the page once into hashed files under `static/app/`. Heavy or rare screens are lazy imports; after sign-in the browser prefetches the screens the role can open. A mock layer with the same JSON shapes serves the design preview and the UI tests. Every non-GET request sends `X-CHUB: 1`.
- **Consequences.** Changing a screen needs the dev kit (Node.js) to rebuild; wording, themes and fonts do not (AD-16). Each hub answer carries `x-chub-version`; an open tab reloads once when the hub was upgraded (O-45).
- **Rules.** O-32, O-33, O-45, O-59, S-03.

## AD-07 Windows through one WSL2 distribution {#sec:ad07}

- **Context.** Many school PCs run Windows, but the sandbox needs a Linux kernel with cgroups.
- **Decision.** The Windows installer imports one WSL2 distribution (`chub`) that holds the same release as the Linux install. A scheduled task keeps it alive and forwards the port. There is no unsafe fallback without the sandbox.
- **Consequences.** Windows needs virtualization and administrator rights once. The self-test names the exact reason when WSL cannot work (O-04). Every client appears with the same address behind the port proxy, so per-address limits are switched off and per-account limits remain (S-02). This path has not been run on a real Windows PC (RK-05).
- **Rules.** O-04 to O-06, O-21, O-24, O-26, O-28, S-02.

## AD-08 An eval freezes everything in one transaction {#sec:ad08}

- **Context.** Labels, images, commits and settings can change while an eval is queued or running, and every entrant must be scored on identical input.
- **Decision.** `evals.create_eval` runs in one database transaction that fixes the ordered image list, the label version of each image, a seed (HMAC of the challenge secret and the eval number), the roster `{entrant: commit}` and the score configuration version. Label versions that an eval used are marked `frozen`. Images used by a live eval are marked `ever_used`, so they can never go into the final pool.
- **Consequences.** A commit, a label edit or a settings change during an eval affects only later evals (R-33, I-05, C-10). A restart resumes on the same images. A re-score is exact (I-13).
- **Rules.** I-13 to I-16, R-33, F-11.

## AD-09 Scores are stored as pillars with a configuration version; predictions are kept {#sec:ad09}

- **Context.** The teacher may change weights, θ, β, the floor or the preset after evals have run, and expects the board to follow without running the models again.
- **Decision.** For every result the hub keeps the raw frames of the miner (`preds_blob`, gzip JSON), the per-image timings and the run log as blobs, and one `eval_scores` row per score configuration version with the pillars, the raw score, the after-θ score, per-class AP and the parse counters. Exactly one row per result is `current`. A change of `preset`, `weights`, `theta`, `beta` or `floor` increases `score_config_version` and enqueues the job `rescore_challenge` under the key `rescore:<challenge>:<version>`; old rows stay for revert. A change of the window or the tie-break settings needs no re-score: the board is rebuilt. A change of the latency limit affects future evals only, unless the teacher presses **Re-judge latency**, which judges past evals again from the stored timings.
- **Consequences.** A re-score needs no sandbox. Predictions use disk; they are deleted 180 days after finalize (O-47) and a re-score is then no longer possible for that challenge.
- **Rules.** L-17, L-18, M-14, W-15, I-13, F-18, A-05.

## AD-10 Latency is a gate, not a score {#sec:ad10}

- **Context.** SN44 does not put latency into the public score. A slow model must still be stopped from blocking the hub PC, and one slow run must not ruin a model.
- **Decision.** Per run the p95 of the timed images (after the warm-up images) is compared with the limit. Up to 1.1 times the limit the run is timed again and the lower value is kept. A streak of failures belongs to (entrant, content hash); three in a row exclude that content from live evals until it changes. A busy hub PC (echo overhead more than 5 ms above the calibrated baseline) makes the latency "not measured" and never a fail.
- **Consequences.** The score is never reduced by latency (M-16). A model cannot reset its streak by re-committing the same files. Calibration (and a recalibration every 20 live evals) is needed to make the baseline meaningful (RK-02).
- **Rules.** T-01 to T-15, R-09, R-10, R-31, M-16.

## AD-11 SN44 formulas reimplemented from scratch; COCO preset checked against pycocotools {#sec:ad11}

- **Context.** The reference repository has no licence, so no code may be copied. Students expect the board number to be the SN44 number.
- **Decision.** `hub/scoring/sn44.py` implements the published pillars: mAP50 with an IoU threshold that depends on the size of each ground-truth box, and an FP-per-image pillar. `hub/scoring/coco_map.py` reproduces the arithmetic of pycocotools exactly without importing it (the library is used only in parity tests). All math is pure numpy and scipy. `local_check.py` in the student kit uses the same scoring code and settings.
- **Consequences.** The sort order and tie rules are fixed (confidence, image index, box index; lowest ground-truth index on equal IoU) so a re-score is bit-for-bit repeatable. See CHUB-SDD chapter 5 for every formula.
- **Rules.** M-01 to M-16.

## AD-12 Skip, never back-fill; our faults are GREY {#sec:ad12}

- **Context.** Hub PCs are switched off, restart, sleep, or have their clock changed. A missed slot must not become a burst of work later, and a hub problem must never cost a student points.
- **Decision.** Slots are UTC instants `anchor + k·X`. When the hub wakes up late it runs at most one eval, for the latest due slot. A slot that cannot run (busy, outside the eval hours, sandbox down, disk low, calibration needed, the teacher asked to skip) is skipped and recorded, and never run later. A result that failed through the hub's fault (engine, snapshot, scoring error, restart, a too-slow stop while the hub PC was busy, a mass failure on one image) is GREY: it is left out of the window, the minimum and the tie-break, and does not touch the latency streak. Only the student's own faults are RED (score 0).
- **Consequences.** The board never shows zeros caused by the hub. A long outage means fewer evals, and the "minimum evals" can become unreachable (L-04 warns).
- **Rules.** L-02, L-08, L-22 to L-27, L-29, O-18, O-49, R-01 to R-03, R-06, R-31, R-32.

## AD-13 The tie-break needs both scores and predictions, and uses first-seen from polling {#sec:ad13}

- **Context.** SN44 resolves copies by score similarity and the earliest chain commit. A classroom has no chain, and students of similar skill can score alike.
- **Decision.** In public challenges the hub compares the after-θ scores of two entrants over the evals in which both commits were active, with the SN44 rule (recent sample, then a hash-ordered historical sample, thresholds scaled from 0 to 100). A score-based match counts only if the predictions of the two models also agree on the most recent common evals (mean matched IoU at least 0.95 and at least 95 percent of boxes matched). The same model hash needs no confirmation. The original is the entrant whose repository showed the model first; the repo watch polls every branch every 5 minutes and records the first poll that saw each model hash (never Git dates).
- **Consequences.** Honest models of similar skill are not flagged (found in the demo, B-02). A tie seen in the same poll is left to the teacher (B-09). Private challenges have no tie-break; the teacher only gets a note.
- **Rules.** B-01 to B-20, C-35 to C-38.

## AD-14 One clock; pure functions for time and scoring {#sec:ad14}

- **Context.** Rules about days, slots, windows and streaks are only trustworthy when they can be tested without waiting.
- **Decision.** Logic reads time only through `hub.clock`; tests install a fake clock. The slot arithmetic (`hub/schedule.py`) and all of `hub/scoring/` are pure functions with no database and no clock.
- **Consequences.** The rules in the edge-case document have fast unit tests. The sandbox driver is the one place that uses a real timer on purpose.
- **Rules.** L-25 to L-27, O-24, O-48, W-17.

## AD-15 Settings: columns, a JSON document with a spec table, audit and an optimistic lock {#sec:ad15}

- **Context.** A challenge has 50 settings. Some may change at any time, some never after open, and some force a re-score.
- **Decision.** `hub/challenges.py` holds one `Spec` per setting (default, type, range or choices, frozen after open, sensitive). Values that differ from the default are stored as JSON in `challenges.settings`; columns hold title, task text, classes, mode, visibility, repository names and dates. Every save is one transaction and one audit batch with the before and after values; the row version must match (L-33). The same spec drives validation, the announcement composer and the public view.
- **Consequences.** A new setting is one line in `SETTINGS`, one label in the texts and one test. Existing challenges keep their values when a default changes.
- **Rules.** L-03 to L-20, L-33, A-01 to A-05, H-19 to H-21.

## AD-16 Texts, themes and fonts are files read at run time {#sec:ad16}

- **Context.** The teacher edits wording and look, offline, without a developer.
- **Decision.** Wording is in `static/texts/*.json`, colours and sizes in `static/themes/<name>/theme.css`, fonts in `static/fonts/`; the page reads them at run time. A missing key shows a readable form of the key.
- **Consequences.** No rebuild for text, theme and font changes. A key must live in only one text file (O-58).
- **Rules.** O-51, O-52, O-53, O-58.

## AD-17 One poll endpoint with a leader tab {#sec:ad17}

- **Context.** Fifty browsers with several tabs each would flood a small PC with requests if every page polled for itself.
- **Decision.** One endpoint `GET /api/poll` answers for chat, unread counts, notifications and board versions. Only one tab per browser calls it; it shares the answer with the other tabs. A cursor makes an unchanged answer tiny. The server tells the browser when to poll next and slows everybody down under load.
- **Consequences.** Cost is about one small request per browser every 3 s when visible. There is no push connection to keep alive through a port proxy. Chat latency is the poll delay.
- **Rules.** H-14 to H-17.

## AD-18 Plain HTTP on the LAN, a strict CSP, fallbacks for secure-origin functions {#sec:ad18}

- **Context.** Most schools have no certificate for the hub PC.
- **Decision.** The default is plain HTTP; HTTPS is a drop-in. The page must work fully without HTTPS: no function that exists only on secure origins is used without a fallback. The Content-Security-Policy allows scripts only from the hub's own origin; there are no inline scripts (the theme boot script is a separate file, `static/boot.js`).
- **Consequences.** Passwords and cookies cross the LAN unencrypted by default; this is documented as a known limit (RK-06). The cookie is HttpOnly and SameSite=Lax, with no `Secure` flag unless the request is HTTPS.
- **Rules.** S-03, S-11, S-12, S-14, O-29.

## AD-19 Untrusted decoding in a helper process {#sec:ad19}

- **Context.** Image decoders have bugs, and a decompression bomb or a hang must never take the web server with it.
- **Decision.** `hub/images.py` runs `python -I hub/images_worker.py` for every upload with a 20 s timeout. The worker checks the magic bytes and sizes, decodes the first frame, converts to 8-bit sRGB, applies the EXIF orientation once, limits the long side to 1920 px, and writes a JPEG without metadata, two WebP thumbnails and a 64-bit perceptual hash.
- **Consequences.** A bad file costs one helper process, not the server. A normalized image is never normalized again. Chat photos use the same path.
- **Rules.** D-01 to D-14, H-28.

## AD-20 Whole-core slots with a strict priority order {#sec:ad20}

- **Context.** Latency is only comparable when runs do not share cores, and a stream of small checks must not delay the final eval.
- **Decision.** The eval cores are split into fixed slots of `cores` whole cores. A run takes one slot for its whole duration. When all slots are busy, waiting runs get cores in a strict order: final, live, quick check and calibration (one rank), commit check, audit re-run or pre-label, and repository check. Within one rank the order of arrival decides. The thread environment variables of the container match the assigned cores.
- **Consequences.** Several challenges share slots and never share cores. A large low-priority run waits rather than jumping ahead.
- **Rules.** R-30, L-31.

## AD-21 A backup is one verified file; the timer runs every night {#sec:ad21}

- **Context.** A teacher must be able to recover from a dead disk or a bad upgrade without knowing SQLite.
- **Decision.** `ops.backup` writes one `.chubbak` tar: a consistent database copy, the referenced blobs, the config and certificates, and a manifest with SHA-256 for every file. The tar is verified before it gets its name. An optional passphrase encrypts the whole file (scrypt key, AES-256-GCM in 1 MB chunks, each chunk bound to its number and a last-chunk mark) and the encrypted file is verified by decrypting it once. A systemd timer makes a backup every night and keeps 7 daily and 4 weekly files. An upgrade takes a backup first.
- **Consequences.** A backup holds the Gogs token and the hidden labels, so it is mode 0600, never offered for web download, and audited. Losing the passphrase means losing the backup (RK-03).
- **Rules.** O-39 to O-44, O-57.

## AD-22 Everything is bundled, pinned and hashed {#sec:ad22}

- **Context.** The school has no internet, and a download at install time would be a risk.
- **Decision.** Every download used to build the USB folder is pinned by version and SHA-256 in `bundle/versions.env`; a release must be at least two weeks old. Python packages are hash-locked in `bundle/locks/*.lock`. `MANIFEST.sha256` lists every file of the USB folder and the installers check it first.
- **Consequences.** Building a release needs internet on the development PC. A small change to the code can be repacked offline (`tools/repack.sh`), but a new Python package or a new sandbox image needs the full build.
- **Rules.** O-01, O-44.

## AD-23 Releases side by side; transactional migrations; rollback {#sec:ad23}

- **Context.** An upgrade in the middle of a challenge must not lose data and must be reversible.
- **Decision.** Each version lives in `releases/<version>`; `current` and `previous` are links that switch atomically. The upgrade guard refuses to run during an eval or the final and first makes a backup. Each migration runs in one transaction. `chub rollback` switches the links back; if the newer version had migrated the database, it restores the backup taken before the upgrade and says plainly that later work is lost.
- **Consequences.** Running challenges keep the sandbox image they started with. Data is never touched by the file swap (O-14).
- **Rules.** O-14, O-43, O-44.

## AD-24 Errors are codes; a forbidden read is a 404 {#sec:ad24}

- **Context.** Users must see words, never exceptions, and the hub must not reveal that a hidden thing exists.
- **Decision.** The server answers with `{"error": code, ...}`; the page shows `errors.<code>`. A read that the viewer may not do answers 404 in the same shape as a missing object. Writes that need a second proof (for example removing a teacher, changing a role, setting the Gogs token) ask for the teacher's password again.
- **Consequences.** Every new error needs a text key. Tests check the 404 rule across the matrix of roles and pages.
- **Rules.** S-05 to S-09, S-13, O-51.

## AD-25 The audit log is a hash chain {#sec:ad25}

- **Context.** A teacher must be able to show who changed what, and to find edits made outside the program.
- **Decision.** One append-only table with triggers that block update and delete, each row hashing the previous row. Settings batches are revertable. The scheduler writes as the actor "system".
- **Consequences.** The log is never pruned (O-47). A restore from an older backup rewinds the chain with the data.
- **Rules.** A-01 to A-13.

## AD-26 A content-addressed blob store {#sec:ad26}

- **Context.** Many large, immutable files (images, predictions, logs) are referenced from the database.
- **Decision.** Files are stored by SHA-256 under `data/blobs/ab/cdef…`, written to a temporary name, flushed to disk and renamed. The same bytes are stored once. Snapshots hard-link into the store where possible.
- **Consequences.** Deleting a database row never deletes a blob by itself; a blob goes only when no table refers to it (retention, purge). A backup copies only referenced blobs.
- **Rules.** O-23, O-47, D-33.

# Quality scenarios {#sec:scenarios}

This chapter turns the quality goals into concrete situations with a measurable result. It is for reviewers and
testers. The IDs `QS-NN` are local to this document. The quality requirements `Q-<CATEGORY>-NN` are defined in the
Software Requirements Specification (CHUB-SRS); the test results are in the Test Plan and Report (CHUB-TST).

Table: Quality scenarios {#tbl:scenarios widths=7,10,28,32,23}

| ID | Goal | Situation | Expected result | Checked by |
|---|---|---|---|---|
| QS-01 | Safe | A miner tries to open a network connection, write to its file system, or start hundreds of threads. | All three are refused or capped by the container; the self-test probes the same things on every machine and sets `sandbox_ok` to false if any limit is not enforced. | Escape tests, O-08 |
| QS-02 | Safe | A miner prints to stdout or writes to the protocol descriptor. | Prints go to stderr and the protocol stays intact; writing to the protocol makes the run red with "protocol corrupted". | R-21, R-22 |
| QS-03 | Safe | A student force-pushes a different model after committing. | The scored snapshot is unchanged. | C-34 |
| QS-04 | Safe | A zip bomb arrives as a YOLO import, a model upload or a git pack. | It is refused before it is unpacked, and nothing is stored. | D-17, G-29, C-39 |
| QS-05 | Safe | A student asks for the eval, image or code of someone else, or for the final pool before finalize. | The answer is 404. | S-05, S-06 |
| QS-06 | Fair | An eval is scored again after a settings change or a code fix. | The result is identical for unchanged settings, bit for bit. | I-13, M-10, M-11 |
| QS-07 | Fair | A student commits while an eval is running. | The running eval uses the frozen roster; the new model counts from the next eval. | R-33, C-10 |
| QS-08 | Fair | The hub PC is busy while a model is timed. | The latency is "not measured" (grey dot), or the run is GREY "server busy" when the too-slow stop fired; no red score and no streak. | R-31, R-10 |
| QS-09 | Fair | The engine is down or the disk is low at a slot. | The slot is skipped and recorded; nobody gets a zero. | O-18, O-35, O-36 |
| QS-10 | Fair | The clock jumps forward past the end of a challenge. | The challenge is paused and the teacher is asked; it does not end by accident. | O-49, L-26 |
| QS-11 | Fast | About 50 browsers are open on the board. | Each browser sends one small poll request every few seconds; the board is served from the snapshot. The offline rehearsal (30 students) measured board answers between about 0.02 s and 0.16 s. | H-15, rehearsal metrics |
| QS-12 | Easy to run | `kill -9` of the hub during an eval. | systemd restarts the hub in seconds; within 30 s the dead jobs are found; the eval resumes on the same images or its results turn GREY after the deadline. | O-22, L-29 |
| QS-13 | Easy to run | Power loss during a write. | No committed row is lost; files are either old or new; a damaged database file is moved aside and the last backup can be restored. | O-23, O-38 |
| QS-14 | Easy to run | An upgrade is started during an eval. | It is refused with a clear message; a stuck eval left by a crash does not block it. | O-44 |
| QS-15 | Easy to run | The nightly backup target is missing. | A banner shows and the backup is retried; a warning appears when the target is on the same disk. | O-40 |
| QS-16 | Offline | The hub PC has no network card. | Install, self-test, start and a full eval cycle work. | Air-gap install test |
| QS-17 | Offline | The teacher changes a text, a font or a theme. | The change shows after a reload; no rebuild. | O-51, O-52 |

# Risks and technical debt {#sec:risks}

This chapter lists what can still go wrong and what is not yet clean. It is for the project owner, reviewers and
the next developer. Likelihood and impact are Low, Medium or High, as judged by the authors.

## Risks {#sec:risk-list}

@tbl:risks lists the risks. RK-01 to RK-03 were shown by the offline rehearsal (30 students, Gogs 0.14.4, three browser
engines, no internet); each was fixed, and the table says what remains.

Table: Risks {#tbl:risks widths=7,22,8,8,33,22}

| ID | Risk | Likeli-hood | Impact | Mitigation in the architecture | Residual risk |
|---|---|---|---|---|---|
| RK-01 | Crash recovery was too slow. After `kill -9` the hub came back in 6 s while the dead jobs' leases were still valid, recovery ran only at start, and eval 6 stayed `running` for ever; every later slot was skipped as busy and the installer refused upgrades. (Rehearsal, critical.) | Medium | High | A dead-job sweep every 30 s (`scheduler.recover_dead_jobs`); a stuck eval no longer blocks the upgrade guard; the installer message explains a restart; tests for O-22, L-29, O-44. | An eval can look "running" for up to its lease (120 s) plus the 30 s sweep after a crash; results then turn GREY after the deadline. |
| RK-02 | Latency fairness on a busy hub PC. The too-slow early stop skipped the busy-host check, so good models got red scores and a streak while the PC was busy; with 20 images the stop fired on the last image and threw away a finished run. (Rehearsal, bug.) | Medium | High | The stop only fires while images are left; a stop during a busy host is GREY "server busy" (R-10, R-31); echo baseline and recalibration every 20 live evals; a banner above 15 percent drift (O-56). | Heavy load from other programs on the hub PC can still make many runs "not measured". The teacher should keep the PC free during evals. |
| RK-03 | No nightly backup. The installer enabled the backup timer but did not start it, so on a PC that was not restarted after install no nightly backup ran. (Rehearsal, bug.) | Medium | High | The installer now starts the timer, and the air-gap test checks this right after the first install (O-40). | Backups on the same disk as the data die with the disk (the hub warns); a lost passphrase makes encrypted backups useless; nobody may ever have tried a restore (restore drill is in CHUB-OPS). |
| RK-04 | The default latency limit (200 ms) was chosen without looking at the hub PC. On a slow or busy PC most stock YOLO models fail three times and are excluded (12 of 30 in the rehearsal under load). (Rehearsal, usability.) | High | Medium | Calibration, a recalibration every 20 evals, and rule T-15: Control shows the median p95 the PC really measured and suggests twice that, rounded up to 50 ms. | The teacher must choose the limit; a limit that is too low still excludes honest models until it is raised and **Re-judge latency** is pressed. |
| RK-05 | The Windows path has not been run on a real Windows PC. | Medium | High | Built from the same Linux release; root file system and services tested in a container; the self-test names the exact reason when it cannot work. | Unknown behaviour of the installer, the port proxy and antivirus on real hardware. Test on one school PC before a class depends on it. |
| RK-06 | Plain HTTP on the LAN: passwords and session cookies can be read by someone on the same network. | Medium | Medium | Optional HTTPS drop-in; strict cookie flags; session limits; per-account throttling. | Use HTTPS if the network is not trusted. |
| RK-07 | Gogs. Versions up to 0.14.2 have serious security bugs, and the hub relies on facts about the Gogs API that were checked on 0.14.4 only (for example that a wrong token is not rejected on public endpoints). | Medium | High | The IT request asks for 0.14.4 or newer; `gogs.whoami()` detects a rejected token at the start of each poll; every Gogs error is typed. | A Gogs update may change API behaviour; repeat the Gogs checks after an update. |
| RK-08 | Sandbox escape through a kernel or container-runtime bug. | Low | High | Layered limits (AD-02, AD-03), self-test that fails closed, no network, no secrets or labels in the container, a private engine with no bridge. | The kernel and the engine must be kept up to date by IT. |
| RK-09 | One process and one SQLite writer: a very large class or very long histories can slow the board build or cause lock waits. | Low | Medium | Short transactions, a 30 s busy timeout, a precomputed board, an indexed schema. | The board build grows with entrants × evals; the rehearsal sizes (30 students) are far below the limit but a school with 200 people has not been tried. |
| RK-10 | Timing noise (other load, thermal throttling, sleep, WSL clock drift) makes latency unfair. | Medium | Medium | Whole-core slots, echo calibration, recalibration, never-sleep setting on AC power, monotonic-clock gap logging. | Laptops on battery. |
| RK-11 | Disk growth from images, predictions, logs and the engine's layers. | Medium | Medium | Disk guards (5 GB and 1 GB), engine disk guard, retention (predictions 180 days after finalize, rejected inbox 30 days), nightly pruning of backups. | A re-score after the retention period is impossible. |
| RK-12 | Missing error texts: six API codes in the image library and run-now have no `errors.*` text, and `errors.fetch_miner_not_utf8` is missing. The page shows a readable form of the key instead of a sentence. | High | Low | The fallback in the text loader (O-51). | Add the texts (CHUB-SDD chapter 8 lists them). |
| RK-13 | Knowledge sits with one teacher. | Medium | Medium | The document set, the `chub` command, backups, `chub diagnostics`. | Name a second teacher account (the hub requires at least one active teacher). |
| RK-14 | Non-deterministic miners make audit re-runs disagree. | Medium | Low | The audit re-run never changes a score; it only raises a flag (R-26). | None needed. |

## Technical debt {#sec:debt}

@tbl:debt lists things that work but are not clean. None of them changes a score or a rule. The debt items are
facts from reading the code on the date of this document.

Table: Technical debt {#tbl:debt widths=24,28,48}

| Item | Where | Effect and suggested fix |
|---|---|---|
| Version string | `hub/__init__.py` says `0.1.0-dev` while the documents say 1.0 | The `x-chub-version` header, the installer folder name and the backups carry `0.1.0-dev`. Set the version before the release build. |
| Unused constant | `WINDOW_KEYS` in `hub/challenges.py` is defined but not used | A window or tie-break change reaches the board only with the next rebuild (at most 30 s). Either use it to rebuild the board at once or delete it. |
| Two image samplers | `evals.sample_live` (used) and `gt/store.pick_for_eval` (used only by tests) | Both follow the same rules but are separate code; they can drift. Remove one or make the eval call the other. |
| Fetch failure state | `commits.commit_job` tests `code in ("unreachable", "timeout")`, but the codes are `gogs_unreachable` and `fetch_failed` | Transport failures end as `rejected` with a reason, not as `fetch_failed`; only a `GogsError` gives `fetch_failed`. Neither is counted. Align the code with the state machine. |
| Empty module name | `hub/api/__init__.py` lists a module `board` that does not exist | Harmless (missing modules are skipped); the board routes are in `api/evals.py`. |
| Missing job module | `background._register_handlers` imports `gt.jobs`, which does not exist | Harmless; `ModuleNotFoundError` for that name is ignored. |
| Rotating logs | Log rotation (5 MB, 5 files) is a logrotate file written by the installer, not part of the hub | A hub run by hand (dev or demo) never rotates its log. |
| Stale text in older specs | `docs/plan.md` says vanilla JS and 8 SVG reactions and no attachments; `docs/edge-cases.md` appendix C says the same, while the code uses Svelte, any emoji and photos in chat (H-13, H-28) | Update appendix C and the plan. |
| Unused setting | `allow_leader_repo` in `SETTINGS` | No code reads it; the "leader's own repository" fallback does not exist. Implement it or remove the setting. |
| Unused table and values | Table `similarity`; Gogs link state `broken` for users and groups; eval states `rescoring` and `cancelled`; job state `leased` | They are allowed by the schema but never written (only `entrants.repo_state` uses `broken`). Remove them or use them in a later migration. |
| CSP hash code | `app.csp()` hashes inline scripts of `index.html`; there are none (the boot script is `static/boot.js`) | The code is harmless and ready for a future inline script. Its docstring still talks about an inline boot script. |
| Default of the dataclass | `TieConfig.threshold` defaults to 5.0 points; the challenge setting defaults to 3.9 | The board always passes the setting, so the product default is 3.9. Make the dataclass default match. |

# Glossary {#sec:glossary}

Table: Terms used in this document {#tbl:glossary widths=22,78}

| Term | Meaning |
|---|---|
| Challenge Hub, the hub | The product: the web app and its sandbox on the hub PC. |
| hub PC | The computer (Linux, or Windows with WSL2) that runs the hub. |
| Gogs | The school's git server where students keep their code. |
| challenge-bot | The normal Gogs account the hub uses to read repositories; its token is its key. |
| teacher, student, validator | The three roles. A validator is a senior who audits and mentors. |
| challenge | One competition (like an SN44 element). |
| entrant | Who competes: one student (individual mode) or one group (group mode). |
| group, leader | Group mode: the team, and the one member who commits. |
| miner | The entrant's `miner.py` plus `.onnx` model (the SN44 miner contract). |
| commit | Choosing a Gogs commit (SHA) as the active model; the hub fetches, checks and test-starts it. |
| snapshot | The immutable copy of a commit's accepted files in `data/snapshots/`. |
| sandbox | The locked container a miner runs in. The sandbox engine is the hub's own Docker (`chub-engine`). |
| harness | `sandbox_image/harness.py`: the program inside the container that talks to the hub and loads the miner. |
| eval | One cycle: the same N live images for every active model, every X minutes. |
| slot | The planned time of an eval: `anchor + k·X`. |
| final eval | One run on the hidden final pool after the end. |
| pool | Where an image is used: Sample (public), Live (evals), Final (hidden). |
| pillar | One component of the score, such as mAP or FP, on a 0 to 100 scale. |
| score: raw, after | Raw is the weighted sum of pillars; after is after θ, β and the floor. |
| θ, β, floor | Threshold subtracted from the raw score, multiplier, and minimum value of the part above the threshold. |
| window score | Mean of the last K counted evals; official once the minimum evals are reached, else provisional. |
| RED, GREY, LAT | Own fault (score 0, counts); not counted; latency fail (score kept). |
| streak | Consecutive latency failures of one (entrant, content hash); three exclude it from live evals. |
| tie-break, first-seen | The SN44 copy rule; first-seen is when the hub first saw that model in a repository. |
| lease, heartbeat | The time a worker owns a job, and the signal that renews it. |
| idempotency key | A text that makes the same request create only one job or commit. |
| snapshot (board) | The precomputed leaderboard JSON; not to be confused with a commit snapshot. |
| self-test, calibrate | `chub selftest`; Admin › Health › Calibrate. |
| USB folder | The offline install folder `ChallengeHub-<version>`. |
| WSL2 | Windows Subsystem for Linux 2: the way Windows runs the Linux release. |
| arc42 | A template for architecture documents with twelve chapters. |
