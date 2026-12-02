# Challenge Hub manuals: chapter outlines (minimum content of each document)

Each outline is the minimum: add sections where the code has more cases. Chapters are `#` headings; the listed points
are `##` / `###` sections. Every document ends with a **Glossary** (terms of STYLE.md section 6 it uses, plus its own)
and, where useful, an **Index of messages** or **Index of commands**. Sources of truth: the code, `docs/plan.md`,
`docs/architecture.md`, `docs/edge-cases.md` (every rule with an ID), `docs/CODE-GUIDE.md`, `docs/EDITING.md`, the
existing guides in `docs/` (teacher, student, validator, offline-install, IT request, gogs-facts), the tests, and
the offline rehearsal results (`tests/rehearsal/`, report in the TST source folder).

## CHUB-SRS  Software Requirements Specification  (IEEE 29148)
1. Introduction: purpose, scope (what the hub is and is not: SN44 / TurboVision public-track classroom copy; not a
   Bittensor node; detection only), definitions, references, how to read requirements (must / should; IDs; priority;
   verification method).
2. Overall description: product perspective (`dg-context`), functions summary, user classes (teacher, student,
   validator, school IT, developer), operating environment (Linux, Windows + WSL2, CPU only, browsers, LAN, Gogs
   0.14.4+), constraints (offline, untrusted code only in the sandbox, no turbovision code, SN44 miner contract),
   assumptions and dependencies (school Gogs, challenge-bot).
3. Use cases UC-NN with actor, preconditions, trigger, main flow, alternatives, exceptions, postconditions. At least:
   first start; connect Gogs; calibrate; classes; sign up and link Gogs; approve / reject; make a challenge (wizard);
   images (upload, import zip, label, review, send to pools); open; join; group forming (teacher, auto, CSV, proposal);
   check repo; commit (and re-activate); eval cycle; watch board / TV; chat; flag / mentor / audit re-run; change
   settings with announcement; pause / extend / stop; final eval and final review; finalize and export; reveal;
   duplicate; backup / restore / upgrade; reset password.
4. Capability requirements F-<AREA>-NN (one table per area) AND the behaviour rules: include every rule of
   `docs/edge-cases.md` (tables per section P, G, C, E, GR, S, L, I, R, M, W, T, B, F, D, V, H, A, O and the appendices
   B state machines, C defaults), each with its ID, the rule, and the verification (test name pattern / kind).
5. Quality requirements Q-<CAT>-NN: performance (measured: first paint, page switch, poll, eval throughput),
   capacity (class size, images, evals), reliability and recovery (restart, power loss, clock jumps), security,
   usability and accessibility (themes, contrast, keyboard labeling, reduced motion), portability, offline operation,
   maintainability (texts / themes / fonts without rebuild), data retention and privacy.
6. External interfaces: UI (page map `dg-ui-map`), web API (summary; CHUB-API), Gogs interface (API v1 + git over
   HTTP), sandbox interface (miner contract, protocol), files and folders, `config.toml`, CLI (`chub`), hardware.
7. Acceptance criteria (tick boxes) and 8. Traceability (requirement -> design section -> tests), 9. Glossary.

## CHUB-SAD  Software Architecture Document  (arc42)
1. Goals and stakeholders; quality goals (fair, safe, offline, fast, easy to run). 2. Constraints. 3. Context
(`dg-context`, `dg-deploy-lan`). 4. Solution strategy (eval cycles like SN44; copy-in snapshots; sandbox per run with
the hub's own engine; SQLite WAL + job queue with leases; precomputed board snapshot; one poll; Svelte static build;
texts/themes at runtime; WSL2 for Windows). 5. Building blocks (`dg-components`; level 2 for hub/, sandbox, web).
6. Runtime views (sequences: sign-up + Gogs verify, commit, eval cycle, final, chat poll, labeling save; `dg-seq-*`).
7. Deployment (Linux service units, Windows WSL2 + port proxy, USB bundle layout, folders `dg-folders`, sizing).
8. Cross-cutting concepts (security layers, roles and 404 rule, persistence, jobs and leases, clock, audit chain,
error model, texts and themes, accessibility, plain-HTTP operation). 9. Decisions AD-NN. 10. Quality scenarios.
11. Risks RK-NN and technical debt. 12. Glossary.

## CHUB-SDD  Software Design Document  (IEEE 1016)
1. Code organisation (folder tree; every source file and its job — `hub/`, `hub/api/`, `hub/scoring/`,
`hub/sandbox/`, `hub/gt/`, `sandbox_image/`, `web/src/` views, lib, shell, components, `bundle/`, `student_kit/`,
`tests/`). 2. Conventions (`@api`, `ApiError`, text keys, `hub.clock`, rule IDs in tests, file header comments).
3. Module designs (responsibility, public functions, constants, data read/written, errors, threads). 4. Data design
(every table and column from the migrations, `dg-er-database`; files under `data/`; `config.toml`; settings keys and
challenge settings with defaults and ranges). 5. Algorithms (SN44 scoring: adaptive IoU mAP50, FP pillar, θ/β/floor;
COCO preset; parsing rules; latency p95, re-time, streaks; window, drop zeros, warm-up; tie-break recent/historical
samples, anchors, first-seen; bootstrap interval; image sampler, clusters, seed; scheduler slots and eval hours;
auto-split; pHash). 6. State machines (Appendix B of edge-cases: user, role, Gogs link, group, challenge, commit,
eval, result, image, label, message, job; `dg-states-*`). 7. Interfaces (API summary, sandbox protocol frames, CLI
and exit codes). 8. Errors and logging (every `errors.*` code). 9. Build and release design. 10. Glossary.

## CHUB-API  API Reference
1. Conventions: base URL, cookie session, `X-CHUB: 1` on every non-GET, JSON, error shape and codes, roles, the 404
rule, rate limits, uploads (raw body), poll protocol, ETags. 2. One section per route group for EVERY route in
`hub/api/*.py` and `hub/app.py` (method, path, who, request fields with types/limits/defaults, response fields,
errors, a `curl` example and a real example response from the demo hub). 3. Index of routes.

## CHUB-INS  Installation Guide  (Linux and Windows; every step with a picture)
1. Before you start (checklist): the hub PC (x86-64, cores, RAM, disk, virtualization for Windows), Gogs
requirements and the IT request, network and addresses. 2. The USB folder: what is inside, checking it (MANIFEST).
3. Linux install (`install.sh`), what it does, output, the self-test, first start, services, firewall. 4. Windows
install (WSL2, `install.bat`, `selftest.bat`, port forwarding, firewall, scheduled task); say plainly that the
Windows path has not been run on a real Windows PC yet. 5. First teacher account (setup code). 6. Connect Gogs (the
bot token, step by step with Gogs screenshots). 7. HTTPS (optional). 8. `config.toml` keys. 9. Upgrade, repair,
rollback, uninstall. 10. Moving to another PC. 11. Troubleshooting (every install / start message -> cause -> fix).
12. Checklists. 13. Glossary.

## CHUB-TCH  Teacher Manual  (every teacher page and action, with pictures)
1. Your job and the first steps (First steps card). 2. The screen: tabs, header, challenge switcher, account menu,
phone layout, themes. 3. People: approve / reject, roles, reset password, disable, remove, duplicates, Gogs unlink.
4. Classes. 5. Images: library, folders, upload, YOLO import, selecting, the labeling window (every key), review,
sending to pools, validator photos, export. 6. Making a challenge (wizard), duplicate. 7. Control: status card and
big buttons, everyday settings, checklist, Advanced (every setting: meaning, default, range, when to change), save &
announce, More tools. 8. Groups (group mode). 9. The board, cards, dots, chips, chart, final view, TV link. 10. Integrity:
baselines, flags, code view, ties, invalidate, ban, delete eval, re-score, re-judge latency. 11. Chat and moderation.
12. The end: stop, final eval, final review, adjustments, finalize, export, reveal, re-open. 13. Health, audit, site
settings. 14. A term with a class: a week-by-week plan. 15. Troubleshooting (every teacher-visible message). 16. Glossary.

## CHUB-USR  Student and Validator Manual  (a picture for every case)
1. Welcome: what the challenge is, what you need. 2. Account: sign up, link Gogs (`.verify`), waiting, sign-in problems.
3. The screen and themes; phone. 4. Joining a challenge; groups (proposals, invites, leader). 5. Your model: the
miner contract, the student kit, `local_check.py`, the repo rules (allowed and rejected files), check repo, commit,
every rejection reason and its fix. 6. Evals: cards, scores `raw → after`, latency dots, my evals, eval detail and the
gallery (GT / TP / FP / FN). 7. The board: ranks, official vs provisional, chips (same as, baseline, excluded), the
chart, final ranking. 8. Chat. 9. Validators: desk, code view, flags, mentor notes, audit re-run, contributing photos.
10. Tips; FAQ; every message a student can see. 11. Quick reference card. 12. Glossary.

## CHUB-OPS  Operations and Maintenance Guide
1. Daily / weekly / per-challenge checklists. 2. `chub` commands (status, start, stop, backup, restore, selftest,
diagnostics, reset-teacher, set-setting, upgrade, rollback, retention). 3. Backups (nightly timer, passphrase,
restore drill). 4. Disk, logs, retention. 5. Health page and alerts. 6. Faults and recovery (power loss, restart
mid-eval, engine down, Gogs down, clock jumps, disk full) — what the hub does and what you do. 7. Upgrades and moving.
8. Editing texts, fonts and themes (from `docs/EDITING.md`). 9. Glossary.

## CHUB-DEV  Developer Guide
Audience: someone who will change the code and ship a new USB folder — offline, with the dev kit. 1. Rules of the
project (CLAUDE.md, rule IDs, offline, sandbox-only student code, no turbovision code). 2. Setting up (online dev VPS
and the offline dev kit), running the hub and the demo, ports. 3. Code map and the files you touch most.
4. Recipes: add a text, a setting, an API route, a page, a rule (doc row + test), a theme, a migration, a scoring
preset. 5. The frontend (Svelte 5 runes, router, api client, poll, stores, icons, texts, themes, build). 6. Tests:
every suite, how to run, fixtures, fake clock, the site check (`tests/sitecheck`), the offline rehearsal
(`tests/rehearsal`), the bundle tests. 7. Building the USB bundle and releasing; upgrade/rollback design. 8. Debugging
recipes. 9. Glossary.

## CHUB-TST  Test Plan and Test Report
1. Scope. 2. Strategy: levels (`dg-test-levels`), environments (containers, the offline LAN, three browser engines),
tools. 3. Suites with counts and what they cover (unit, api, e2e with real Gogs + sandbox, escape, fault, ui, bundle /
air-gap, site check, offline rehearsal, overnight run). 4. Rule coverage (every rule ID -> tests). 5. Results: numbers,
defects found and fixed (with commits), the rehearsal findings and their fixes, metrics (response times, memory,
growth overnight). 6. Not tested and why (real Windows PC, real school Gogs, a real class, other CPUs); recommended
next tests (the pilot). 7. How to repeat every test. 8. Acceptance checklist for a school installation. 9. Glossary.

## CHUB-SEC  Security Document
1. Goals and assets (student code safety, hidden final pool, grades, tokens, accounts). 2. Threat model
(`dg-threat-model`; STRIDE per boundary: browser, hub, sandbox, Gogs, USB). 3. Controls: sandbox (every limit),
fetch without checkout, file rules, ONNX only hashed on host, image normalisation, sessions, CSRF, throttling (per
account / per address and S-02), 404 rule and IDOR matrix, CSP, host allow-list, secrets (token 0600, redaction),
audit hash chain, backup passphrase. 4. Hardening checklist. 5. Data and privacy (what is stored, how long, removal).
6. Incident response. 7. Known limits (plain HTTP on the LAN, Gogs version). 8. Glossary.

## CHUB-REL  Release Notes and Known Issues
1. Summary and requirements. 2. Features. 3. Changes and fixes (from `git log`, grouped). 4. Known issues KI-NN with
workarounds (include every open rehearsal finding). 5. Upgrade notes. 6. Glossary.

## CHUB-TPN  Third-Party Notices
1. Introduction. 2. One section per component shipped in the USB folder (portable Python and every package in the
release payload, the sandbox image packages, the web bundle's npm packages (Svelte, Lucide, uPlot, emoji data), fonts
(OFL), Gogs is NOT shipped; YOLO models are not shipped in the product): name, version, licence, copyright, where it is,
full licence text (long texts once). 3. Summary table.
