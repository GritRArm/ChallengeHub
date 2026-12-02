---
id: CHUB-REL
title: Release Notes and Known Issues
subtitle: What Challenge Hub 1.0 contains, what changed, and what is not yet proven
version: 1.0
date: 2026-12-02
status: Issued for review
audience: Teachers, school IT and developers who install, upgrade or judge this release
history:
  - 1.0 | 2026-12-02 | Challenge Hub project | First issue
---

# Summary and requirements {#sec:summary}

This chapter says what this release is, what a hub PC, a student PC and the school's Gogs need, and what has been
proven and what has not. Everyone who plans to install or judge the release needs it.

## What this release is {#sec:summary-what}

Challenge Hub is an offline classroom copy of the public track of the Bittensor subnet 44 (SN44, TurboVision): students
train a YOLO model, keep `miner.py` and a `.onnx` file in a repository on the school's Gogs server, and **commit** a version. The
hub then scores every active model on the same live images every few minutes, inside a locked sandbox, and shows an SN44-style
leaderboard. A hidden final evaluation decides the ranking. It runs fully offline on the school network and installs from
one USB folder.

This is the first issue of the documents (version 1.0). The product is finished and tested as described in the Test Plan
(CHUB-TST). Three things are **not** yet proven: it has not been run on a real Windows PC, on a real school Gogs, or with
a real class (see @sec:ki-unproven).

## Version numbers {#sec:summary-version}

Table: Where the version numbers are {#tbl:versions widths=34,22,44}

| Where | Value on 2026-12-02 | Remark |
|---|---|---|
| the documents (this set) | 1.0 | the product line "Challenge Hub 1.0" |
| `VERSION` in `hub/__init__.py` (shown by `chub version`, `GET /api/health`, the USB folder name) | `1.0.0` | the USB folder is `ChallengeHub-1.0.0` |
| `version` in `pyproject.toml` | `1.0.0` | the same number |
| `version` in `web/package.json` | `1.0.0` | the same number |
| database schema (`meta.schema_version`) | 5 | files `001` to `005` in `hub/migrations/` |

## What you need {#sec:summary-req}

Table: Requirements {#tbl:requirements widths=24,76}

| Part | Requirement |
|---|---|
| Hub PC | One computer with a 64-bit Intel or AMD processor (not ARM, not a Raspberry Pi), 8 GB of memory or more, 4 CPU cores or more; **50 GB** free disk space (the installer refuses less than 20 GB and warns below 50 GB); a user with administrator rights; a correct date and time (the installer stops if the clock is wrong). The data folder must be on a normal disk (ext4, xfs or btrfs), not on a network share, a FAT disk or a RAM disk |
| Hub PC system | **Linux** (Ubuntu or Debian is best), or **Windows 10 22H2 / Windows 11** with virtualization switched on in the BIOS (the hub runs inside WSL2) |
| Student and teacher computers | A browser: Chrome or Edge 90 or newer, Firefox ESR 115 or newer, Safari 15 or newer. They open `http://<hub PC address>:8090` on the school network. No internet |
| Gogs | Gogs **0.14.4 or newer** (older versions have a critical security bug); git over HTTP on; a normal user account `challenge-bot` for the hub; a repository creation limit of at least 2 per user; if a proxy stands in front of Gogs, request bodies of at least 100 MB. The letter to give to school IT is `docs/it-request-gogs.md` |
| Network | the school LAN only; the web port is 8090 |
| Models | CPU only. A student model is `miner.py` and a `.onnx` file following the SN44 / TurboVision miner contract |

The USB folder holds everything: the Linux and Windows installers, the sandbox engine and image, the student kit and the
dev kit. Nothing is downloaded at the school.

## What is proven, and how {#sec:summary-proof}

Table: Evidence {#tbl:evidence widths=34,66}

| Evidence | What it shows |
|---|---|
| Rules and tests | `docs/edge-cases.md` holds 529 rules. 509 have an automatic test, 20 are checked by hand (install drills and Windows checks), none is without a check (`tools/rule_coverage.py`, 2026-12-02). The number of tests is in CHUB-TST |
| Real Gogs and sandbox | the end-to-end suite runs a real Gogs 0.14.4 container and the real sandbox; the escape suite attacks the sandbox from inside a model |
| Air-gap install | `tests/bundle/airgap_test.sh`: install, self-test, repair, backup and restore, upgrade and rollback, and refusals, on a fresh machine **with no network card** |
| Offline school rehearsal | `tests/rehearsal/`: a LAN with no internet, Gogs 0.14.4, a hub PC installed only from the USB folder, 30 scripted students, Chromium, Firefox and WebKit. It found the problems listed in @sec:changes-rehearsal |
| Site check | `tests/sitecheck/`: every page, as every role, on plain HTTP, in three browser engines |

# Features {#sec:features}

This chapter lists what Challenge Hub 1.0 does, by area. It is a summary; the Software Requirements Specification
(CHUB-SRS) has the numbered requirements and the rules of `docs/edge-cases.md`, and the manuals explain every screen.

## Accounts and Gogs link {#sec:feat-accounts}

- First-start setup with a one-time setup code; the first teacher account.
- Sign-up for students and validators, approval or rejection by the teacher (with a reason, and up to three re-applications), roles, temporary-password reset, disabling, anonymised removal, a possible-duplicate warning.
- The student proves they own their Gogs account with a one-time code in a `.verify` file in their repository. No passwords are shared with the hub.
- Sign-in throttling, sessions, CSRF header on every write, a strict content security policy.
- Classes (cohorts) kept by the teacher; a teacher can unlink Gogs accounts and "Re-link all" when Gogs user ids change.

## Challenges {#sec:feat-challenges}

- A **new-challenge wizard** in three steps (name, classes, how long); duplicate a challenge to start a new round.
- Individual mode or group mode (the mode is fixed once the challenge has opened). Groups are made by the teacher, by an automatic balance, from a CSV, or by student proposals the teacher approves; only the leader commits.
- Private or public visibility. Public challenges apply the SN44 copy tie-break.
- A control panel: a status card with the big buttons (open, run now, skip next, pause, resume, stop, finalize, re-open), everyday settings, a "Ready to open?" checklist with Fix links, an Advanced section with every setting, and a review and announcement step after every change.
- Lifecycle states: draft, scheduled, open, paused, ending, final running, final review, finalized, archived.

## Images, labels and pools {#sec:feat-images}

- An image library with folders, filters, search and a photo grid; upload; labelled **YOLO zip import** matched to the challenge's classes; export.
- A labeling window with class colours, a crosshair, undo and redo, zoom, keyboard shortcuts, label versions and box checks.
- **Review**: only images with a reviewed label can go into a pool.
- Pools: **Sample** (public), **Live** (used in evals), **Final** (hidden until the end). **Split automatically** sorts reviewed images into the three pools by fixed rules (L-36 to L-42).
- Validators can contribute photos; the teacher accepts or rejects them in an inbox.

## Running models {#sec:feat-run}

- A student **commits** a Gogs commit. The hub fetches exactly that version without a checkout, applies the file rules, stores the files by hash, and test-starts the model in the sandbox with two sample images.
- Each model runs in a **sandbox**: a throw-away container with no network, a memory limit, a process limit, whole CPU cores of its own, a read-only disk and a time limit per image. The host never loads a student file.
- **Evals** every X minutes with the same N live images for every active model. Cards are green (counted), gold (best), red (the student's own fault) or grey (not counted).
- A **latency gate** with streaks (three failures in a row exclude a model until the teacher clears it), measured from outside the container. A busy hub PC never counts against a student (R-31).
- A durable job queue: a restart resumes work, and a model that was running when the hub died turns grey "server restart" instead of red.

## Scoring and the board {#sec:feat-board}

- SN44 scoring (mAP50 with a size-adaptive IoU bar, the false-positive pillar, θ, β and a floor) and a Classroom COCO preset (mAP50-95, pycocotools-exact). Weights, θ and β are teacher settings; a change re-scores old evals from saved answers.
- The window score (mean of the last K counted evals), official once the minimum number of evals is reached, else provisional; ranks with shared ties.
- The board with cards, latency dots, chips (same as, baseline, excluded), a chart, a final ranking view, a phone layout, and a read-only **TV link** for the classroom screen.
- **Copy detection** (public challenges): same-hash notes and the score-history tie-break with "first seen in Gogs" as the tie-breaker.
- A student sees their own evals in detail, with the gallery of ground truth, true positives, false positives and misses.

## Integrity, chat and the end {#sec:feat-end}

- Validators audit and mentor: code view, flags, mentor notes, audit re-run; the teacher can ban, invalidate a commit, delete or re-score an eval, and re-judge latency.
- A built-in **chat**: channels, photos, emoji reactions with a bundled emoji font, pins, search, slow mode, locks, mutes, mentions and notifications, and automatic announcements for setting changes.
- The end: stop or extend, a hidden **final eval**, a final review with per-member adjustments in group mode, **finalize**, the grades **CSV**, and reveal of the final pool if the teacher allows.

## Administration and operations {#sec:feat-ops}

- Admin pages: people, classes, Gogs link, site settings, entrants, audit log (hash chain, revert), health with **Calibrate**.
- Install from the USB folder on Linux (`install.sh`, `chub`) and Windows (WSL2, `install.bat`, `selftest.bat`); a self-test of the sandbox limits; repair by running the installer again.
- Nightly backup (7 daily and 4 weekly kept), an optional backup passphrase (AES-256-GCM), restore, **upgrade with an automatic backup and rollback**, retention rules, a diagnostics zip with no secrets.
- Guards for a full disk (uploads stop under 5 GB, read-only under 1 GB), for the sandbox engine's disk, for clock jumps, for a damaged database, and for a hub moved to another computer (calibrate first).

## Look, language and tools {#sec:feat-ui}

- Nine themes, accent colours, density, text size and reduced motion, chosen per person; a phone layout and a bottom bar.
- Every on-screen text is in `static/texts/*.json`, and fonts, colours and sizes are in `static/themes` and `static/fonts`: all can be edited without a rebuild. A second language is a copy of the text files.
- Works on **plain HTTP** on a LAN address in Chrome, Edge, Firefox and Safari.
- The **student kit** (miner template, `local_check.py`, portable Python) and the **dev kit** (source, Node, packages) are in the USB folder. A demo hub with a simulated class shows every screen without Gogs or Docker.

# Changes and fixes {#sec:changes}

This chapter lists what changed, from `git log`, grouped by area, and the fixes of the offline rehearsal. Developers and
anyone who upgrades need it.

> **Important:** The repository has 35 commits, from 2026-12-01 to 2026-12-02 (`git log`). The fixes of the offline rehearsal
> (@sec:changes-rehearsal) were made **after** the last commit `3f54c4f`. On 2026-12-02 they were in the working tree
> (38 changed and several new files, shown by `git status`) and not yet in a commit. The USB folder of the next release must
> be built from a tree that contains them.

## By area {#sec:changes-areas}

Table: Changes by area (commits of `git log`) {#tbl:changes-areas widths=18,12,70}

| Area | Commits | What |
|---|---|---|
| Foundation | `e4c2f1c`, `9051ad2`, `913d6f4` | the plan, the edge-case catalogue, the architecture contracts, clock, config, database schema v1, blob store; accounts, sessions, throttling, setup code, audit hash chain, avatars, security headers; automatic route registration |
| Scoring and lifecycle | `d2e5905`, `20a0e2f` | the scoring library (parity with `pycocotools`), the job queue, challenges, entrants and groups with the lifecycle and slot schedule; the final ranking, delete and re-score endpoints, the grade export, the rule coverage tool |
| Sandbox, Gogs and commits | `6d26f4e`, `77000b0`, `9e6bc2e` | the sandbox and the escape suite, the Gogs client, fetch and repo watch, the eval engine, scheduler and board; the commit flow (fetch, rules, sandbox load test, active), Gogs verification, validator tools, the sample set and `local_check.py`; the IT request letter |
| Images and validators | `9a41d32`, `e185499` | the ground-truth backend (images, YOLO import and export, versioned labels, pools, contributions); the sample image endpoint and the teacher "Needs you" API |
| Chat and notifications | `3bf7758`, `38a8777` | the channel, notifications and poll backend; hooks for state changes and extensions, eval-done notices, English texts for every error code |
| Operations | `ca75dd3`, `73f1029`, `898a2a9`, `46090fd` | clock-jump protection (O-49) and the calibration gate after a machine move (T-11, O-42); the offline USB bundle (Linux air-gap tested, WSL file system, Windows installers, dev kit, student kit) and the operations commands; home alerts for backups (O-40); the backup passphrase (O-41), the engine disk guard (O-36), core priority (L-31) and the plain "ready to open" list |
| Interface | `3bf7758`, `26ab4f8`, `a2ccb41`, `39aa611`, `0cca528`, `35a55fa`, `a5c3374`, `2f9afb1`, `1841acc` | the design system with nine themes and runtime texts and fonts; the teacher, data and validator screens; fixes from the teacher-UI build; every screen on the real API; the final ranking view; the redesign (chat page, image library and labeling window, simple control panel, three-step wizard, fresh board cards, speed) |
| Plain HTTP and fresh install | `5a53754`, `3f54c4f` | chat sending and commit ids work on plain HTTP; the poll leader is a localStorage lease instead of Web Locks; the admin pages and First steps work on a hub with no challenge; honest Gogs status |
| Demo | `0c10931`, `43fa225` | the demo hub with a simulated class; random passwords per build, account sheet readable by the owner only |
| Whole-site pass | `6f05433` | about 90 fixes, missing screens built, every rule tested by name (103 rules that had no test) |
| Documentation | `bb59f89`, `d69a005`, `24640f4`, `c844fa8` | the code guide; the editing guide; the teacher, student and validator guides; operations in the code guide |
| Tests | `595e745`, `6cc6914` | a robust echo-overhead timing test; a corrected C-05 test |

## The offline rehearsal and its fixes {#sec:changes-rehearsal}

The rehearsal (CHUB-DEV, *Tests*) ran a whole course through the screens on an offline LAN. It wrote 31 lines to
`/var/tmp/chub-rehearsal/findings.jsonl`: 13 failures of automation steps (`phase_failed`), 7 bugs, 6 user-experience findings (`ux`),
3 outcome notes, 1 minor finding and 1 critical problem, grouped below. Every product finding was fixed or reduced, except
what @sec:known-issues lists.

Table: Rehearsal findings and their fixes {#tbl:rehearsal widths=24,40,36}

| Finding | Fix | Rule and test |
|---|---|---|
| **Crash recovery sweep (critical).** After `kill -9` the hub restarted in 6 seconds while the dead worker's leases were still valid. Recovery ran only at start, so eval 6 stayed running forever, every later slot was skipped as busy, and the installer refused every upgrade | the scheduler sweeps for dead jobs every 30 seconds (`recover_dead_jobs()`); a dead eval past its deadline turns grey "server restart"; a stuck eval no longer blocks the upgrade; the installer message explains the restart | O-22, L-29, O-44: `test_O22_fast_restart_with_a_valid_lease...`, `test_L29_fast_restart_past_the_deadline...` (`tests/fault`), `test_O44_a_stuck_eval...` (`tests/bundle/test_ops.py`) |
| **Busy host: too slow.** The early stop for slow models skipped the busy-host check, so good models got red 0 and a streak while the hub PC was busy; with 20 images the stop fired on the last image and threw a finished run away | the early stop needs images still to come; a "too slow" on a busy hub PC is grey "Server busy (not counted)" | R-10, R-31: `test_R10_R31_too_slow_on_a_busy_hub_is_grey...`, `test_R10_no_early_stop_on_the_last_image` |
| **Backup timer.** `install.sh` enabled the nightly backup timer but never started it, so a hub PC that was not rebooted made no nightly backup | `install.sh` now restarts the timer; the air-gap test checks it right after the first install | O-40: `tests/bundle/airgap_test.sh` |
| **Plain HTTP: ids and poll leader.** Browsers hide `crypto.randomUUID` and Web Locks on plain HTTP, so every chat send failed; a hidden leader tab polled every 30 s | ids fall back to `crypto.getRandomValues` (`lib/uid.ts`); the poll leader is a 6 s `localStorage` lease; a visible tab takes over from a hidden one (commit `5a53754`) | S-14, H-15: `tests/ui/test_plain_http.py` |
| **Fresh install: admin without a challenge.** With no challenge every Admin link was `/c//admin` ("Page not found") | the admin pages also answer at `/admin/...`; Home shows **First steps**; no TV button; the Audit page asks for no challenge when there is none (commit `3f54c4f`) | P-30: `tests/ui/test_fresh_install.py`, `tests/ui/test_sitecheck_empty.py` |
| **Library select-all.** Ctrl+A selected only the 96 loaded tiles of 128; **Mark reviewed** reviewed 96 | Ctrl+A takes every id of the folder, filter and search from `GET /api/library/ids` | D-59: `tests/ui/test_library_select_all.py` |
| **Split automatically.** A labelled zip can be imported only after the challenge exists, but the automatic split existed only in the wizard | **Images › Send to › Split automatically** for a draft or scheduled challenge | L-42: `test_L42_split_automatically_for_a_draft_only` |
| **Send the others.** Send to a pool is all or nothing: 32 of 78 selected photos had no reviewed label, so none was sent and the dialog offered nothing | the dialog lists each refused photo and offers **Send the N others** | D-60: `test_D60_send_the_others_after_a_refusal` |
| **Grades CSV.** In individual mode no button anywhere downloaded the grades file | **Board › Final** and **Control › More tools › Grades** offer it in both modes | F-22: `test_F22_grades_csv...` (API and UI) |
| **Speed-limit hint.** The default 200 ms limit was checked against nothing the teacher could see; on a slow or busy hub PC 12 of 30 stock models were excluded | Control shows what this hub PC measured in the last 3 live evals and suggests twice the typical p95, rounded up to 50 ms, with a **Use N ms** button (teacher only) | T-15: `test_T15_speed_limit_hint...` |
| **Time-zone note.** Times on pages use the browser's zone, eval hours the hub PC's zone, with no label | Control and Health name both zones when they differ | O-48: `test_O48_time_zone_note_only_when_the_zones_differ` |
| **Sign-up refusal.** The refusal said "Wait 15 minutes" but the sign-up window is 60 minutes; the teacher got no hint when a class behind one address was refused | the text `errors.too_many_signups` says an hour; Needs you shows "Sign-ups refused" with a link to Admin › Site | P-17: `test_P17_signup_refused_for_an_hour...` |
| **Gogs address prefill.** The Gogs address typed at sign-up was not pre-filled on the waiting page | filled once, never overwritten | P-31: `tests/ui/test_pending_page.py` |
| **Text key collision.** Four keys were in both text files; the teacher text won, so a waiting student saw an admin hint | no key may be in both files; the teacher variant has its own key | O-58: `tests/unit/test_text_files.py` |
| **People opens on Waiting.** With nobody waiting the teacher saw an empty list | opens on Active when nobody is waiting, unless the teacher chose a tab | no rule row; `web/src/views/teacher/Users.svelte` |

Other fixes made while the rehearsal and the site check ran, all with tests: the Contribute page belongs to validators and a
teacher gets "Page not found" (V-15); the top bar never scrolls sideways from 861 px up (O-59); a final evaluation with
nothing to run goes straight to review (the transition `ending` to `final_review`, F-21).

Fixes made while the documents were written (each with a test): the classroom TV key is no longer written into the hub log
or the diagnostics zip (O-46); a snapshot folder is used only when it holds exactly the commit's files, and a missing one
is rebuilt from the backed-up files, so a restore on a new PC keeps every model running (C-34, O-42); dialogs open over the
whole page (the library's refusal list was clipped in the action bar, D-60); a page file that fails to load is tried again
and then explained, never "Page not found" (O-45); Gogs being unreachable during a commit is "fetch failed", not the
student's rejection; a refused commit marks the step that failed; every error code and repo-check warning has words
(O-51, C-30); the TV link key, the five missing board chips and the backup texts are worded correctly. The 13 `phase_failed` lines of the
file are failures of the rehearsal's own automation steps (a page locator or a timing); `progress.json` lists the phases
`images`, `signup`, `roles` and `join` as done after they were repeated.

## All commits {#sec:changes-commits}

Table: `git log` on 2026-12-02 (oldest first) {#tbl:commits widths=12,12,76}

| Commit | Date | Subject |
|---|---|---|
| `e4c2f1c` | 2026-12-01 | Foundation: plan, edge-case catalogue, architecture contracts, clock, config, db + schema v1, blob store |
| `9051ad2` | 2026-12-01 | M1 core: accounts, sessions, throttling, setup code, audit chain, avatars, security headers |
| `913d6f4` | 2026-12-01 | API: auto-register route modules |
| `d2e5905` | 2026-12-01 | Scoring library, job queue, challenges/entrants/groups + lifecycle, slot schedule |
| `6d26f4e` | 2026-12-01 | Sandbox, Gogs client/fetch/watch, eval engine, scheduler, board, commits flow, eval-cycle tests |
| `bb59f89` | 2026-12-01 | Plain-English code guide |
| `ca75dd3` | 2026-12-01 | Clock-jump protection (O-49), machine-move calibration gate (T-11/O-42), calibrate endpoint |
| `9a41d32` | 2026-12-01 | GT backend (images, YOLO import/export, versioned labels, pools, contributions), admin API |
| `77000b0` | 2026-12-01 | Commit flow, Gogs verification, validator tools, sample-set kit and `local_check.py`, full e2e |
| `9e6bc2e` | 2026-12-01 | IT request letter, repo watch start hook |
| `e185499` | 2026-12-01 | Sample image endpoint, teacher Home "Needs you" API |
| `3bf7758` | 2026-12-01 | UI design system and preview (9 themes, runtime texts and fonts), channel, notifications, poll backend |
| `38a8777` | 2026-12-01 | Channel hooks, eval-done notices, commit markers for the chart, English texts for every error code |
| `595e745` | 2026-12-01 | Make the echo-overhead timing test robust on a busy machine |
| `d69a005` | 2026-12-01 | Plain-English editing guide for texts, fonts, sizes, colours, themes |
| `20a0e2f` | 2026-12-01 | Final ranking, delete/rescore endpoints, grade export, 27 more rule tests, rule coverage tool |
| `0c10931` | 2026-12-01 | Demo hub; tie-break confirms score matches with prediction agreement; clean copy ranking |
| `6cc6914` | 2026-12-01 | Fix C-05 test data |
| `24640f4` | 2026-12-01 | Teacher, student and validator guides |
| `26ab4f8` | 2026-12-01 | Teacher, data and validator screens; 27 real-backend UI tests |
| `a2ccb41` | 2026-12-01 | Fixes from the teacher-UI build: CSP by hash, re-run polling, revert asks the password, read endpoints, model pre-label |
| `39aa611` | 2026-12-01 | UI phase 2: every screen on the real API; backend fixes |
| `0cca528` | 2026-12-01 | Merge teacher, data and validator screens into main |
| `35a55fa` | 2026-12-01 | Final ranking view, avatar crash fix for group rows, revert asks for the password, plural wording |
| `43fa225` | 2026-12-01 | Demo: random passwords per build, account sheet readable by the owner only |
| `6f05433` | 2026-12-01 | Whole-site test pass: about 90 fixes, missing screens built, every rule tested by name |
| `898a2a9` | 2026-12-01 | Home alerts: backup failed, warning, none yet (O-40) |
| `73f1029` | 2026-12-01 | Offline USB bundle (Linux air-gap tested, WSL root file system, Windows installers, dev kit, student kit), ops CLI, offline install guide |
| `c844fa8` | 2026-12-01 | Code guide: operations, demo, bundle |
| `a5c3374` | 2026-12-01 | My evals: ask for mentor notes only when the viewer has an entry |
| `46090fd` | 2026-12-01 | Backup passphrase, engine disk guard, core priority, plain open-check list |
| `2f9afb1` | 2026-12-01 | Redesign groundwork: `/chat` and `/images` routes (placeholders) |
| `1841acc` | 2026-12-01 | Teacher redesign: chat page, image library and labeling window, simple control, 3-step wizard, fresh board, speed |
| `5a53754` | 2026-12-02 | Work on plain HTTP: chat send and commit ids, one polling tab per browser |
| `3f54c4f` | 2026-12-02 | Fresh install works: admin without a challenge, First steps, honest Gogs status |

# Known issues {#sec:known-issues}

This chapter lists what is not fixed or not yet proven, with the workaround for each. Teachers, school IT and developers
need it before relying on the release. Each issue has an identifier `KI-NN`. The first group are things that have never been run;
the others are real limits.

## Not yet run {#sec:ki-unproven}

### KI-01 Not yet run on a real Windows PC {#sec:ki-01}

- **What:** the Windows installer, the self-test script, the WSL2 import, the port forwarding, the firewall rule, the scheduled task that keeps the hub running, and sleep and clock behaviour. The PowerShell files were only syntax-checked and reviewed. The WSL root file system was built and started in a Linux container (`tests/bundle/wsl_rootfs_test.sh`), which is not WSL2.
- **Workaround:** use a Linux hub PC, or run `selftest.bat` and the installer on the school's Windows PC **well before the first challenge**, and keep a Linux fallback.

### KI-02 Not yet run on a real school Gogs {#sec:ki-02}

- **What:** every test used a Gogs 0.14.4 container configured by the tests. A school server may differ: version, a reverse proxy with a body-size limit, disabled organization creation, a repository creation limit, a different address or alias.
- **Workaround:** give school IT the letter `docs/it-request-gogs.md`; after entering the token, press **Save and test** in **Admin › Gogs** and read the status; make one student commit before the class starts.

### KI-03 Not yet run with a real class {#sec:ki-03}

- **What:** the rehearsal used 30 scripted students on one machine, with fixed model variants (good, crashing, slow, empty, a copy and so on). No real teacher, students' own PCs, school Wi-Fi, or real model variety has been seen.
- **Workaround:** run a short pilot with one class (a few students, a short challenge) before the real one. See the pilot recommendations in CHUB-TST.

### KI-04 The rehearsal was not finished {#sec:ki-04}

- **What:** when this document was written (2026-12-02) the overnight run of the rehearsal was still running (evals every 10 to 15 minutes), and `progress.json` did not yet list the phases `live`, `final` and `report` as done. Numbers and findings of the last phases are not in this document.
- **Workaround:** read the final results in CHUB-TST and re-read `findings.jsonl` for new lines.

### KI-05 Other machines and set-ups not tried {#sec:ki-05}

- **What:** a real USB stick, other Linux distributions than Debian (the air-gap test base), a real reboot of a hub PC, hosts with AppArmor or SELinux policies of their own, cgroup v1, other CPUs, ARM (refused by the installer on purpose).
- **Workaround:** run `chub selftest` on the real hub PC and read each line; it checks the sandbox limits for real.

## Open limits of the product {#sec:ki-limits}

### KI-06 The default speed limit can exclude good models on a slow PC {#sec:ki-06}

- **What:** the default limit is 200 ms per image (p95). On a slow or busy hub PC many stock YOLO models fail it three times and are excluded (12 of 30 in the rehearsal, with the PC under heavy load). The fix of the rehearsal only **shows** what the PC measured; the default is unchanged.
- **Workaround:** run **Admin › Health › Calibrate**; run a few evals; read the hint in **Control** ("Measured on this hub PC ... Suggested limit: N ms"), press **Use N ms**, save, and use **Re-judge latency** (Advanced) to apply it to past evals.

### KI-07 A class behind one address is limited to 20 sign-ups per hour {#sec:ki-07}

- **What:** sign-ups are limited to 20 per computer address per hour (P-17). When the whole class reaches the hub through one address (a NAT router, or Windows port forwarding before the self-test switches per-address limits off), the 21st student is refused with "Too many sign-ups from this computer in the last hour".
- **Workaround:** the teacher's **Needs you** shows "Sign-ups refused" with a link; in **Admin › Site** switch off **Limits per computer address** (the setting `per_ip_limits`; the command is `chub set-setting per_ip_limits false`). The hub then limits by account and by the whole hub instead.

### KI-08 Times are shown in the viewer's time zone {#sec:ki-08}

- **What:** the times on pages use the browser's time zone. Eval hours and the daily commit limit use the hub PC's time zone. Control and Health show a note only when the two differ at that moment (O-48). Times are not labelled on every page.
- **Workaround:** keep the hub PC and the classroom PCs in the same time zone, or set the site zone in `config.toml` (`[site] timezone`).

### KI-09 The confidence interval is not shown {#sec:ki-09}

- **What:** rule M-15 (a bootstrap interval of the final score, with "statistically tied" for overlapping intervals) is implemented in `hub/scoring/bootstrap.py` (`score_ci()`) and tested there, but no part of the hub calls it: the column `eval_scores.ci_lo` is never written and no screen shows an interval. Found while writing the Developer Guide.
- **Workaround:** none needed for normal use; the ranking does not depend on it. Do not promise "statistically tied" to students.

### KI-10 Two main landmarks on the image library page {#sec:ki-10}

- **Fixed in this release:** the library's inner area is a labelled section, not a second main landmark.

### KI-11 Local edits of texts, themes and fonts do not survive an upgrade {#sec:ki-11}

- **What:** the files `static/texts/*.json`, `static/themes/` and `static/fonts/` are part of each release folder (`/opt/challenge-hub/releases/<version>/app/static/`). `install.sh` copies the new release as it is and does not copy edited files from the old release (the old release stays as `previous`). `docs/EDITING.md` names `/opt/challenge-hub/` without this detail.
- **Workaround:** keep your edited files in a safe place, and copy them into the new release's `app/static/` after the upgrade (then reload the browsers). Better: put your changes into the source and make a new USB folder (CHUB-DEV).

### KI-12 The offline dev kit cannot run the browser tests {#sec:ki-12}

- **What:** Playwright and its browsers (about 600 MB) are not in the dev kit, so `tests/ui`, `tests/sitecheck` and `tests/rehearsal` need a computer where they are installed. The Docker-based tests also need Docker.
- **Workaround:** install Playwright once on a computer with internet and copy `~/.cache/ms-playwright` (CHUB-DEV, chapter *Setting up*).

### KI-13 The design preview has other default settings than the hub {#sec:ki-13}

- **What:** `SETTING_DEFAULTS` in `web/src/lib/controlSchema.ts` is used only by the mock (design preview) and differs from `hub/challenges.py` (for example the latency limit 250 against 200 ms, images per eval 16 against 50, β 1.1 against 1.0, group proposals on against off). The real control panel shows the server's values.
- **Workaround:** none needed; do not read defaults from the preview.

### KI-14 Some guides name things that do not exist {#sec:ki-14}

- **Fixed in this release:** `docs/CODE-GUIDE.md`, rule P-05, the short teacher guide and `tests/rehearsal/README.md` now name the real commands, buttons and files.

### KI-15 Adding an entrant by hand has no button {#sec:ki-15}

- **What:** rule E-03 says the teacher can add a student when joining is closed. The API exists (`POST /api/challenges/<slug>/entrants`) but no page has a button.
- **Workaround:** switch on **Control › Everyday settings › Students may join** for a moment, let the student join, close it again.

### KI-16 Some settings have no field on the Control page {#sec:ki-16}

- **What:** the join filter by year and class (rules E-02, E-05), the weekdays of the eval hours (Monday to Friday), the copy-check numbers (`tiebreak_recent_min`, `tiebreak_hist_min`, `tiebreak_recent_diffs`, `tiebreak_hist_diffs`) and "validators read group channels" keep their defaults; the server accepts them but no field shows them.
- **Workaround:** the defaults are the SN44 values and suit a class; a developer can set them with `PATCH /api/challenges/<slug>` (CHUB-API).

### KI-17 "Sign out other devices" has no button {#sec:ki-17}

- **What:** rule P-22: the API call exists (`POST /api/me/logout-others`), the account page has no button.
- **Workaround:** changing the password signs out every other device.

### KI-18 A new challenge starts private {#sec:ki-18}

- **What:** the wizard has no visibility choice; a new challenge is **private**, so the SN44 copy check (tie-break) is off until the teacher switches it on (**Control › Advanced › Copy check (tie-break)**).
- **Workaround:** switch the challenge to public before opening it if you want the copy check.

### KI-19 Skipped eval slots show only in the audit log {#sec:ki-19}

- **What:** a slot skipped (busy, outside eval hours, no models, pool too small) is recorded as `eval.skipped` in **Admin › Audit**; the board shows no message for it.
- **Workaround:** look in the audit log when an eval did not start.

### KI-20 Backups are on the data disk by default {#sec:ki-20}

- **What:** the nightly backup goes to `/opt/challenge-hub/backups`, on the same disk as the data, so Health warns "same disk"; no page or command changes the folder.
- **Workaround:** mount a second disk at `/opt/challenge-hub/backups`, or copy the newest backup to a USB stick each week (CHUB-OPS).

### KI-21 Log rotation needs the installed service {#sec:ki-21}

- **What:** the 5 × 5 MB log rotation (rule O-46) is the installer's logrotate file; a hub started by hand (`python -m hub serve`, a developer) never rotates its log.
- **Workaround:** none needed on an installed hub PC.

# Upgrade notes {#sec:upgrade}

This chapter says what to know when you install this release as a first installation or upgrade a hub that runs an earlier
build. School IT and the teacher need it.

## A first installation {#sec:upgrade-first}

Follow the Installation Guide (CHUB-INS). Run `chub selftest` (Linux) or `selftest.bat` (Windows) before the first challenge, and make
a first backup (`chub backup`).

## Upgrading a hub that runs an earlier build {#sec:upgrade-from}

1. Copy the new USB folder to the hub PC. Check that the copy is complete: the installer does it for you (it checks every file of `linux/` against `MANIFEST.sha256`).
2. Wait until no evaluation is running (or pause the challenge). The upgrade is refused during an eval or a final.
3. Run `sudo chub upgrade /path/to/ChallengeHub-NEW`. On Windows run it inside the system: `wsl -d chub -u root -- chub upgrade /mnt/c/Temp/ChallengeHub-NEW`.
4. It makes a backup named `...-pre-upgrade.chubbak`, installs the new release next to the old one, switches `current`, and starts the hub. Your data is never replaced.
5. Check: `chub version`, `chub status` (`sandbox_ok: True`), and **Admin › Health**.
6. Students' open pages reload once by themselves because the version changed.

If something is wrong, `sudo chub rollback` goes back to the previous release. **If the new release changed the database layout, rollback
restores the backup made before the upgrade, and work done after the upgrade is lost**; the command says so.

## What this release changes for an existing hub {#sec:upgrade-changes}

- **Database:** this release adds no migration after `005_chat_attachments.sql` (schema 5). A hub from an older build migrates automatically at its first start. Rollback within schema 5 changes no data.
- **Settings:** no new challenge setting. Existing challenges keep their values.
- **Backups:** the installer now starts the nightly backup timer (`chub-backup.timer`) at once. Before, a hub PC that was not rebooted made no nightly backup. Check **Admin › Health › Backups** after the upgrade.
- **Crash recovery:** a hub that is killed and restarted closes a stuck eval within 30 seconds (grey "server restart") and no longer blocks later upgrades.
- **Speed limit:** a model stopped as "too slow" while the hub PC was busy is now grey "Server busy (not counted)" instead of red.
- **Teacher screens:** the admin pages also open at `/admin/...`; **Home** shows **First steps** on a fresh hub; **Admin › People** opens on Active when nobody is waiting; the library selects all pictures with Ctrl+A; **Split automatically** and **Send the N others** are new; the grades CSV is in **Board › Final** and **Control › More tools**; **Control** shows a speed-limit hint and a time-zone note.
- **Texts:** new text keys were added to `static/texts/en.json` and `en.teacher.json`. If you changed either file in an earlier release, merge your changes into the new files (see @sec:ki-11). No key is in both files any more.
- **Developers:** `tests/rehearsal/` and `tests/sitecheck/` are new; the version in `hub/__init__.py` must be changed for every release.

# Glossary {#sec:glossary}

| Term | Meaning |
|---|---|
| Challenge Hub, the hub | the product: the web app and its sandbox on the hub PC |
| hub PC | the computer (Linux, or Windows with WSL2) that runs the hub |
| Gogs | the school's git server where students keep their code |
| challenge-bot | the normal Gogs account the hub uses to read repos; its token is its key |
| teacher, student, validator | the three roles (a validator is a senior who audits and mentors) |
| challenge | one competition (like an SN44 element) |
| entrant | who competes: one student (individual mode) or one group (group mode) |
| miner | the entrant's `miner.py` plus `.onnx` model (the SN44 / TurboVision miner contract) |
| commit | choosing a Gogs commit (SHA) as the active model; the hub fetches, checks and test-starts it |
| sandbox | the locked container a miner runs in; the sandbox engine is the hub's own Docker (`chub-engine`) |
| eval | one cycle: the same N live images for every active model, every X minutes |
| final eval | one run on the hidden final pool after the end |
| pool | where an image is used: Sample (public), Live (evals), Final (hidden) |
| reviewed | a label a person accepted; only reviewed images can go into a pool |
| window score | mean of the last K counted evals; official once the minimum evals are reached, else provisional |
| card colours | green counted, gold best in that eval, red own fault, grey not counted |
| latency dot | the corner dot of a card: green pass, 1/2/3 fails in a row, red-x bad output, grey not measured |
| Needs you | the teacher's Home queue |
| TV link | a read-only board link for the classroom screen |
| self-test, calibrate | `chub selftest` / `selftest.bat`; **Admin › Health › Calibrate** |
| USB folder | the offline install folder `ChallengeHub-<version>` |
| dev kit | the folder `devkit/` of the USB folder: source, Node and packages for working offline |
| rehearsal | the offline school rehearsal of `tests/rehearsal/`: a LAN with no internet, a real Gogs and 30 scripted students |
| KI-NN | a known issue of this document |
| rule ID | an identifier such as `C-08` of a rule in `docs/edge-cases.md` |
| WSL2 | Windows Subsystem for Linux 2: how the hub runs on Windows |
