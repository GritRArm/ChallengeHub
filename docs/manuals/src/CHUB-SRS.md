---
id: CHUB-SRS
title: Software Requirements Specification
subtitle: What Challenge Hub must do, how well, and how each requirement is checked
version: 1.0
date: 2026-12-02
status: Issued for review
audience: Teachers, developers, school IT and reviewers who need to know exactly what the hub does and what is proven
history:
  - 1.0 | 2026-12-02 | Challenge Hub project | First issue
---

# Introduction {#sec:intro}

This chapter says why this document exists, what the product is and is not, and how to read the requirements in the
rest of the document. Everyone who reads the document should read this chapter first.

## Purpose {#sec:purpose}

This document is the Software Requirements Specification (SRS) of Challenge Hub, written in the structure of
IEEE 29148. It states **what** the hub must do. The other documents say **how** it is built (Software Architecture
Document, CHUB-SAD, and Software Design Document, CHUB-SDD), **how to use it** (Teacher Manual CHUB-TCH, Student and
Validator Manual CHUB-USR) and **how it was tested** (Test Plan and Test Report, CHUB-TST).

The document has four jobs:

- It lists every capability requirement with an identifier (`F-<AREA>-NN`, @sec:capability).
- It contains every behaviour rule of the rule catalogue `docs/edge-cases.md` with its exact wording and its verification (@sec:rules). There are 529 rules in 19 sections.
- It lists the quality requirements `Q-<CATEGORY>-NN` (@sec:quality).
- It says plainly what has **not** been verified (@sec:unverified).

## Scope {#sec:scope}

Challenge Hub is a classroom copy of the public track of **TurboVision**, the open-source object-detection
competition of Bittensor subnet 44 (SN44). A teacher runs a challenge on one computer, the **hub PC**. Students
(or groups of students) keep a detection model in a repository on the school's Gogs server and **commit** one
version as their active model. The hub copies the files, checks them and runs every active model on the same
live images, again and again (an **eval**), inside a locked container. It scores the results, shows a live
leaderboard, and after the end runs one **final eval** on a hidden image set.

The hub **is**:

- a web application for a school LAN with three roles (teacher, student, validator);
- a fully offline product: no internet at run time, no CDN, no telemetry;
- an installer and operations kit (USB folder, backup and restore, upgrade and rollback, self-test);
- a place where the teacher builds the image sets and labels (ground truth) for the challenge.

The hub **is not**:

- a Bittensor node: it has no wallet, no chain, no TAO and no connection to the real subnet;
- a general machine-learning platform: it scores **object detection only** (boxes), and only with the miner contract of SN44 (`class Miner`, `predict_batch`, ONNX weights);
- a code hosting service: the school's Gogs holds the student code; the hub only reads it;
- a copy of TurboVision code: the hub copies **no** TurboVision source (it has no licence); it matches only the published miner interface and implements the published formulas from scratch.

> **Note:** The hub runs student code, which is untrusted. All student code runs only inside the sandbox container. The host never imports, unpickles or loads a student file; it only hashes the bytes. This is a design constraint (@sec:constraints) and the subject of the Security Document (CHUB-SEC).

## Definitions {#sec:defs}

The terms of this document are defined in the glossary (@sec:glossary). The most important ones are:

- **challenge**: one competition (like an SN44 element);
- **entrant**: who competes (one student in individual mode, one group in group mode);
- **miner**: the entrant's `miner.py` plus `.onnx` model;
- **commit**: choosing a Gogs commit (SHA) as the active model;
- **eval**: one cycle on the same N live images for every active model, every X minutes;
- **sandbox**: the locked container a miner runs in;
- **pool**: where an image is used: Sample (public), Live (evals) or Final (hidden).

## References {#sec:refs}

Table: Documents this SRS refers to {#tbl:refs widths=14,46,40}

| ID | Document | What it gives this SRS |
|---|---|---|
| CHUB-SAD | Software Architecture Document | Building blocks, decisions AD-NN, risks RK-NN |
| CHUB-SDD | Software Design Document | Module design, data model, algorithms |
| CHUB-API | API Reference | Every web route |
| CHUB-INS | Installation Guide | Install steps for Linux and Windows |
| CHUB-TCH | Teacher Manual | Every teacher page and action |
| CHUB-USR | Student and Validator Manual | Every student and validator page |
| CHUB-OPS | Operations and Maintenance Guide | Backups, faults, upgrades |
| CHUB-DEV | Developer Guide | Rules for changing the code |
| CHUB-TST | Test Plan and Test Report | Test results and numbers |
| CHUB-SEC | Security Document | Threat model and controls |
| CHUB-REL | Release Notes and Known Issues | Known issues KI-NN |
| `docs/plan.md` | Approved plan | Decisions of the owner, milestones |
| `docs/edge-cases.md` | Rule catalogue | The 529 behaviour rules, state machines, defaults |
| `docs/gogs-facts.md` | Gogs 0.14.4 facts | What the Gogs API really does |
| `docs/it-request-gogs.md` | Request to school IT | What the school must set up in Gogs |

## How to read the requirements {#sec:howto}

### Must and should

A requirement that says **must** is a promise: the product does it, and a failure is a defect. A requirement that
says **should** is wanted, but the product may release without it. The priority column of every capability
table says **Must** or **Should**. All behaviour rules of the rule catalogue (@sec:rules) are **Must**.

### Identifiers

Table: Kinds of identifiers used in this document {#tbl:ids widths=24,26,50}

| Kind | Format | Example |
|---|---|---|
| Behaviour rule | the rule ID of `docs/edge-cases.md` | `C-08`, `GR-12`, `H-15` |
| Capability requirement | `F-<AREA>-NN` | `F-BOARD-03` |
| Quality requirement | `Q-<CATEGORY>-NN` | `Q-PERF-02` |
| Use case | `UC-NN` | `UC-07` |
| Architecture decision | `AD-NN` (in CHUB-SAD) | `AD-03` |
| Risk | `RK-NN` (in CHUB-SAD) | `RK-04` |
| Known issue | `KI-NN` (in CHUB-REL) | `KI-02` |

The areas of capability requirements are: `AUTH` accounts and sign-in, `GOGS` Gogs link and repositories, `COMMIT`,
`ENTRY` joining and groups, `CHAL` challenge set-up and lifecycle, `IMG` image library, labels and pools, `RUN`
sandbox runs, `SCORE` scoring and ranking, `BOARD` leaderboard and TV, `FINAL`, `VAL` validators and integrity,
`CHAT` channel and notifications, `ADM` admin, audit and site settings, `OPS` install, backup and upgrade, `UI`
pages, themes and phones.

### Verification methods

Every requirement says how it is verified. The test types are the ones of the rule catalogue (@tbl:vermethods).

Table: Verification methods {#tbl:vermethods widths=12,30,58}

| Code | Name | What it means |
|---|---|---|
| U | Unit test | Python test of one function or module, in `tests/unit` |
| A | API test | Test against the web application on a temporary database, in `tests/api` |
| E | End-to-end test | Real Gogs 0.14.4 container, real sandbox, real model, in `tests/e2e` |
| S | Sandbox test | Real container run, including the escape suite in `tests/escape` |
| F | Fault test | Kill, restart, full disk, clock jump, engine or Gogs down, in `tests/fault` |
| X | Install drill | Install, upgrade, rollback or refusal on a clean machine, in `tests/bundle` |
| W | Windows self-test | `selftest.bat` on a Windows PC (not yet run on a real PC) |
| UI | Browser test | Playwright with Chromium (and the site check with three engines), in `tests/ui` |
| D | Demonstration or inspection | Someone looks at the product or the code and records the result |
| doc | Documentation check | The rule is a statement in a guide, not code |

Other words in the verification column (fake clock, restart, kill -9, parity, race, perf, load, kit, audit) name
the way a test of type U, A, E, S or F is run.

In the rule tables, the verification column also says **named in:** followed by the test folders that contain at
least one test whose name carries the rule ID (for example `test_C08_day_boundary`). The list was made by a script
that reads the test names; it proves that a test exists for the ID, not that the test is complete.

## Where the evidence stops {#sec:unverified}

Read this before you rely on the document.

- **Real Windows PC.** The Windows installer (`install.bat`, WSL2, port forwarding, firewall rule, scheduled task) and `selftest.bat` were written and their parts tested in a Linux build, but they have **not yet been run on a real Windows PC**. Every requirement that depends on Windows is marked "not yet run on a real Windows PC".
- **Real school Gogs.** All Gogs behaviour was verified against a Gogs 0.14.4 test container (see `docs/gogs-facts.md`). The hub has **not yet been connected to the real school Gogs server**: proxy limits, the real account list and the real organization settings are unknown until the IT request is answered.
- **A real class.** The hub was exercised by an offline school rehearsal with 30 simulated students, not by a real class with real students and a real teacher. Usability and load with a real class are not yet measured.
- **Other CPUs.** The sandbox timing was calibrated on one kind of machine. Latency limits must be calibrated on the real hub PC (**Admin › Health › Calibrate**).
- **Version label.** The code reports `VERSION = "0.1.0-dev"` (`hub/__init__.py`); the documents are version 1.0.

Chapter 8 lists the rules that have no test named after their ID, and the state of each (@sec:gaps).

# Overall description {#sec:overall}

This chapter describes the product in its setting: what is around it, what it does in short, who uses it, where it
runs, what limits the design and what it assumes. Everyone who needs a first picture of the whole product should
read it.

## Product perspective {#sec:perspective}

The hub is one program on one computer (the hub PC) with a private container engine next to it. Students and the
teacher use it through a web browser on the school LAN. The hub reads student code from the school's Gogs server and
nothing else on the network. @fig:context shows the system and everything around it.

![System context: the hub PC with its sandbox engine, the browsers of teacher, students and validators, the school Gogs server, school IT, the USB folder and the classroom TV](../assets/diagrams/dg-context.png){#fig:context width=95%}

The parts around the hub are:

- **Browsers.** Teacher, student and validator computers (and phones) use the web pages. The classroom TV shows a read-only board through a TV link, with no sign-in.
- **Gogs.** The school's git server (version 0.14.4 or newer). The hub reads it with one normal account, **challenge-bot**, using that account's token. The hub never writes to Gogs.
- **School IT.** Installs and updates Gogs, creates the challenge-bot account and answers the IT request (`docs/it-request-gogs.md`).
- **USB folder.** The offline install folder `ChallengeHub-<version>`. It contains everything: the program, its own Python, the sandbox image, the container engine, fonts, the student kit and the tools to change the program.
- **Sandbox engine.** `chub-engine`, the hub's own container engine, on a private socket. It never touches a Docker that the school may already have.

## Functions in short {#sec:functions}

Table: Functions of the hub in short {#tbl:functions widths=22,78}

| Area | What the hub does |
|---|---|
| Accounts | Setup code for the first teacher; sign-up with teacher approval; roles; sessions; password reset by the teacher |
| Gogs link | Checks that a student owns a Gogs account or organization with a `.verify` file; watches repositories; keeps the bot token secret |
| Commit | Fetches one commit without a checkout, checks files, test-starts the model, makes it active, with limits per day |
| Entry | Joining, groups (teacher, automatic, CSV, student proposals), leaders, adjustments |
| Challenge | Wizard, settings, schedule, pause, stop, extend, re-open, duplicate |
| Images | Library with folders, upload, YOLO import, labeling tool, review, pools, near-duplicate clusters |
| Runs | Sandbox container per run, protocol, outcome classes (green, gold, red, grey), latency streaks |
| Scoring | SN44 style score and COCO preset, θ/β/floor, window score, ranking, tie-break against copying, bootstrap |
| Board | Leaderboard, cards, chart, TV board, my evals and image gallery |
| Final | Hidden final pool, final review, adjustments, finalize, reveal, grade export |
| Integrity | Validators: code view, flags, mentor notes, audit re-run; ban, invalidate, re-score |
| Chat | Built-in channel with photos, search, reactions, mentions, moderation, notifications |
| Admin | People, classes, Gogs, site settings, health, audit log with revert |
| Operations | Install, self-test, calibrate, backup (optional passphrase), restore, upgrade, rollback, retention |

## User classes {#sec:classes}

Table: User classes {#tbl:userclasses widths=18,40,42}

| Class | Who they are | What they need from the hub |
|---|---|---|
| Teacher | Teaches YOLO; runs the hub; not an IT person | Run a fair challenge with little work; see what needs a decision (the **Needs you** queue); never lose data |
| Student | Knows Python and YOLO a little; has a Gogs account | Sign up, link Gogs, join, commit, see scores and images, chat |
| Validator | A senior student or graduate who audits and mentors | Read code, raise flags, write notes, re-run a result, contribute photos; never see the final pool or settings |
| School IT | Installs Gogs and the hub PC | Clear requirements, an installer that checks first and changes nothing when a check fails |
| Developer | May be a former student; changes the code | Rules, tests, an offline dev kit |

## Operating environment {#sec:env}

Table: Operating environment {#tbl:env widths=24,76}

| Item | Requirement |
|---|---|
| Hub PC CPU | x86-64 only, CPU only (no GPU is used). 4 cores or more are recommended; the sandbox uses whole cores (default 2 per run; core 0 is kept for the hub). ARM stops the installer (O-02) |
| Hub PC memory and disk | 8 GB memory or more is recommended. Installer: below 20 GB free disk it refuses, below 50 GB it warns (O-11) |
| Hub PC operating system | Linux (Ubuntu or Debian is best), or Windows 10 22H2 / Windows 11 with virtualization on, where the whole hub runs inside one imported WSL2 distribution. The Windows path has not yet been run on a real Windows PC |
| Linux features | Control groups that enforce memory, process count and CPU pinning. The self-test probes them and fails closed (O-08) |
| Network | School LAN only; no internet is needed or used. The hub listens on all network cards, port 8090 by default |
| Gogs | Version 0.14.4 or newer, git over HTTP on, a normal `challenge-bot` account |
| Browsers | Chrome or Edge 90+, Firefox ESR 115+, Safari 15+. Others get a static "unsupported" page (O-32) |
| Screens | Desktop and phone; a projector at 1024×768 and 150% zoom works without sideways scroll (O-33) |
| Time | The hub PC clock must be right at install (O-16); times are stored in UTC and shown in the viewer's time zone (O-48) |

## Constraints {#sec:constraints}

- **Offline.** No internet at run time: no CDN, no web fonts, no telemetry. Internet is only allowed on the developer's computer to fetch development tools. (Project rule, `CLAUDE.md`.)
- **Untrusted code only in the sandbox.** Student `miner.py` and `.onnx` files run only in the container. The host never imports, unpickles or loads them; it only hashes bytes.
- **No TurboVision code.** The hub reimplements the published formulas and matches only the public miner contract.
- **SN44 miner contract.** `class Miner(path_hf_repo)`, `predict_batch(batch_images, offset, n_keypoints)` returning frames with `boxes` (`x1, y1, x2, y2, cls_id, conf`); all code in `miner.py`; ONNX weights only.
- **Times.** Times are stored in UTC through one clock module, so tests can use a fake clock.
- **No secrets in logs, URLs or git.** The Gogs bot token lives only in `data/config.toml` (file mode 0600).
- **Texts, themes and fonts at run time.** All user-visible text comes from `static/texts/*.json`; themes and fonts are folders that need no rebuild.
- **Rules are the specification.** Every behaviour has a rule ID in `docs/edge-cases.md`; tests carry the ID in their name; if behaviour changes, the rule row changes first.

## Assumptions and dependencies {#sec:assume}

- The school has a Gogs server (0.14.4 or newer) and IT creates the normal user `challenge-bot`. The teacher makes its token and enters it in **Admin › Gogs**.
- Every student has a Gogs account.
- In group mode, regular users may create Gogs organizations, or IT creates them from the hub's export (GR-21).
- The hub PC stays on during a challenge, does not sleep, and has a working clock.
- The classroom network lets students reach the hub PC on its port. If a firewall or a router puts the whole class behind one address, the per-address limits must be switched off (S-02, O-34).
- A proxy in front of Gogs, if there is one, lets pushes of 100 MB or more through (G-30).
- If a rule cannot be met on a machine (no memory limit, no pinning), the self-test fails and no student code runs.

# Use cases {#sec:uc}

This chapter describes how people use the hub, one use case (UC) at a time: who does it, what must be true before,
what starts it, what happens, which other paths exist, what can go wrong and what is true afterwards. Rule IDs in
brackets point to the exact rule in @sec:rules. Teachers, developers and test writers need this chapter most.

The actors are the **teacher**, the **student**, the **validator**, **school IT** and the **hub** itself (when the
hub starts something by itself, such as an eval).

## Set-up and accounts {#sec:uc-setup}

### UC-01 First start

- **Actor:** Teacher (the first one).
- **Preconditions:** The hub is installed and started. No teacher exists. The setup code is on the console and in `data/SETUP_CODE.txt`.
- **Trigger:** The teacher opens the hub address in a browser.
- **Main flow:**
   1. The hub shows the first-start page (`/setup`).
   2. The teacher types the setup code, a real name, a nickname, a user name and a password.
   3. The hub creates the first teacher, deletes the setup code, signs the teacher in and shows **Home** with the **First steps** card (Gogs, sandbox, classes, first challenge, images).
- **Alternatives:** The code may be typed in lower case; spaces around it are ignored. The CLI command `setup-code` prints the code again while no teacher exists.
- **Exceptions:** A wrong code gives 403; after 10 wrong tries in 15 minutes from one address the page answers 429 (P-02). Two browsers submitting at once create one teacher; the second gets 409 (P-01). A password that is too short, common or contains the user name is refused with its own message (P-07).
- **Postconditions:** One active teacher exists. `SETUP_CODE.txt` is gone. The start is in the audit log (A-10).

### UC-02 Connect Gogs

- **Actor:** Teacher. School IT beforehand.
- **Preconditions:** Gogs 0.14.4 or newer runs; IT created the normal user `challenge-bot`; the teacher generated a token for it in Gogs (**Settings › Applications › Generate New Token**).
- **Trigger:** The teacher opens **Admin › Gogs** (or **First steps › Connect Gogs**).
- **Main flow:**
   1. The teacher types the Gogs address, the bot user name and pastes the token.
   2. The teacher presses **Save and test** and types the account password again (S-13).
   3. The hub signs in to Gogs as the bot, checks that git over HTTP works, stores the token in `data/config.toml` (file mode 0600) and shows **Connected**. The page shows only the last four characters of the token (G-27).
- **Alternatives:** Other addresses of the same Gogs are saved as aliases (G-01, G-33). After a Gogs reinstall with new ids, **Re-link all** appears (G-31).
- **Exceptions:** **Token refused** (401): all Gogs jobs stop and a teacher banner shows (G-25, O-31). **Not reachable**: the address is wrong or Gogs is off; commits pause, evals continue (G-24, O-30). The bot is disabled or git over HTTP is off: banner (G-26).
- **Postconditions:** The token is stored once, never in a URL, a log or an error text. The change is audited.

### UC-03 Calibrate the sandbox

- **Actor:** Teacher.
- **Preconditions:** The engine is running; no eval is running.
- **Trigger:** **Admin › Health › Calibrate** (also after the hub moved to another PC, T-11, O-42).
- **Main flow:**
   1. The hub runs the self-test: clock, disk, engine, sandbox image digest, then a probe miner that reports what the container can see (network, writable files, user, memory, process, CPU limits).
   2. The hub runs a tiny miner and a hog miner, measures the echo baseline and stores `echo_baseline_ms`.
   3. The page shows every check as pass or fail, with the exact cause and the fix.
- **Alternatives:** The same check runs as `chub selftest`, `selftest.bat` (Windows) and during install. Recalibration happens every 20 evals; a drift above 15% shows a banner (O-56).
- **Exceptions:** A limit that is not enforced fails the self-test and **no student code runs** on that machine (O-08, fail closed). The sandbox image missing or changed: the hub reloads it from the bundled tar, or holds evals with a banner (O-54).
- **Postconditions:** `sandbox_ok` is set; the machine id is stored; `needs_calibration` is cleared.

### UC-04 Set up classes

- **Actor:** Teacher.
- **Preconditions:** Signed in as teacher.
- **Trigger:** **Admin › Classes**.
- **Main flow:**
   1. The teacher adds years and classes (for example 2025 · 2-A).
   2. Students later pick their year and class from these lists at sign-up (P-12).
- **Alternatives:** A grade change needs no edits: the hub stores a cohort, not a grade (P-12).
- **Exceptions:** None beyond normal form errors.
- **Postconditions:** The class list is available at sign-up and for challenge filters (E-02).

### UC-05 Sign up and link Gogs

- **Actor:** Student (or a validator asking for that role).
- **Preconditions:** Sign-up is open; the student has a Gogs account and the class list exists.
- **Trigger:** The student chooses **Sign up** on the hub.
- **Main flow:**
   1. The student enters name, nickname, year and class, Gogs address, user name, password, optional avatar.
   2. The hub validates every field (P-07 to P-14), resolves the Gogs user by id, and saves the account as **pending**. A request for the teacher role is saved as student (P-03).
   3. The pending page shows the steps. The student presses **Get my code** and sees `CHUB-XXXX-XXXX` (G-06).
   4. In Gogs the student creates the repository `tv-verify`, adds a file `.verify` with only the code, and pushes.
   5. The student presses **Check**. The hub reads the file through the bot and shows **Gogs verified** (G-07 to G-11).
- **Alternatives:** The Gogs address may be a bare name, a URL with port, `.git` or `/src/…` (G-01). The address typed at sign-up is already filled in on the pending page (P-31).
- **Exceptions:** User not found, an organization entered (G-03, G-04), account already linked (G-05, P-16), wrong or replaced code (the message shows the current code, G-07), expired code (new code, G-08), `.verify` in the wrong place (the message names the branch and path and lists near misses, G-09), private repository without the bot as Read collaborator (G-10), repeated checks faster than 1 per 10 s or 30 per hour (G-12), too many sign-ups from one address (P-17), sign-up closed.
- **Postconditions:** A pending account exists with a verified or unverified Gogs link. A pending user has a limited session: status, edit, verify and sign-out only (P-18).

### UC-06 Approve or reject a sign-up

- **Actor:** Teacher.
- **Preconditions:** At least one pending account; **Home › Needs you** or **Admin › People › Waiting** shows it.
- **Trigger:** The teacher opens the waiting list.
- **Main flow:**
   1. The teacher sees name, nickname, class, Gogs link state and a "possible duplicate" chip if one applies (P-16).
   2. The teacher chooses a role and presses **Approve**, or presses **Reject** and writes a reason.
   3. An approved student gets a normal session at once (P-18); a rejected student sees the reason and may fix and apply again, up to 3 times (P-19).
- **Alternatives:** **Approve all** approves the whole list. Approval before the Gogs link is verified is allowed; commits stay blocked until it is verified (Appendix C policy, C-01).
- **Exceptions:** Stale pending or rejected accounts are deleted after 30 days and the nickname is freed (P-20).
- **Postconditions:** The account is active or rejected; the action is audited (A-13).

### UC-07 Reset a password or recover a teacher

- **Actor:** Teacher (another teacher, or the same one at the console).
- **Preconditions:** The user forgot the password. There is no e-mail in the product.
- **Trigger:** **Admin › People › (person menu) › Reset password**, or the CLI `reset-teacher`.
- **Main flow:**
   1. The teacher presses **Reset password** and confirms with their own password (S-13).
   2. The hub shows a 12-character temporary password once, sets "must change", ends all the user's sessions and writes an audit row (P-06).
   3. The user signs in with it and is forced to choose a new password.
- **Alternatives:** If no other teacher can sign in, the person with console access runs the CLI command `reset-teacher <user>`, which prints a temporary password and does the same (P-05).
- **Exceptions:** The last teacher cannot be demoted, disabled or removed (P-04).
- **Postconditions:** Old sessions are dead; the new password is known only to the user.

### UC-08 Change roles, disable or remove a person

- **Actor:** Teacher.
- **Preconditions:** The person exists.
- **Trigger:** **Admin › People › (person menu)**.
- **Main flow:**
   1. The teacher changes the role (student to validator only when the student has no open or paused entry, P-24; a validator who becomes a student cannot join challenges they had validator access to, P-25), disables the account (sessions are killed, the entrant is skipped in evals, P-21) or removes it (anonymized as "Removed user #id", open entries are withdrawn first, P-27).
   2. Demoting a teacher needs password re-entry and is audited (P-26).
- **Alternatives:** **Unlink Gogs** lets a student link another account (G-05).
- **Exceptions:** A removed user in finalized results stays under the anonymous name; the teacher is asked to export the CSV first (P-28).
- **Postconditions:** The change applies on the person's next request, because the user row is read every time (P-23).

## Challenge and images {#sec:uc-challenge}

### UC-09 Make a challenge (wizard)

- **Actor:** Teacher.
- **Preconditions:** Classes exist (recommended); reviewed images exist for the automatic split (recommended).
- **Trigger:** **Control › New challenge**.
- **Main flow:**
   1. Step **Name and type**: title, individual or group, private or public.
   2. Step **Classes**: the ordered class list (the first class has id 0).
   3. Step **Dates and images**: length and an image folder.
   4. The teacher presses **Create challenge**. The hub creates a draft, saves classes, mode and dates, and splits the reviewed images automatically (L-39: Sample 10, Final about a third, Live the rest).
   5. **Control** opens with the **Setup checklist**; each missing item has a **Fix** link.
- **Alternatives:** **Duplicate** starts a draft from an earlier challenge (same setup; the way to change the entry mode, GR-01).
- **Exceptions:** End before start, or end in the past, is rejected (L-03). The auto-split is refused on a challenge that is not a draft or scheduled (L-36).
- **Postconditions:** A draft challenge with its three pools and a group channel or challenge channel (H-23).

### UC-10 Upload and import images

- **Actor:** Teacher.
- **Preconditions:** Signed in as teacher; at least 5 GB free on the data disk (O-35).
- **Trigger:** **Images › Upload photos**, or **Images › Import** with a YOLO zip.
- **Main flow:**
   1. The teacher chooses files. The hub reads the format from the first bytes, decodes in a helper process (20 s limit) and stores a normalized JPEG: sRGB, long side at most 1920 px, no metadata, plus two WebP thumbnails (D-01 to D-12).
   2. Exact duplicates are not stored twice; near-duplicates form a cluster (D-13, D-14).
   3. For a YOLO zip the hub shows a report with class matching by name before anything is committed (D-29), then commits all or nothing.
- **Alternatives:** HEIC and AVIF are converted when the bundled reader exists (D-04). Animated files use the first frame with a warning (D-05).
- **Exceptions:** Corrupt or truncated file, above 100 megapixels or 40 MB, smaller than 32 px (D-01 to D-03). Zip slip, symlinks, zip bomb, encrypted entry, CRC error stop the import with nothing stored (D-16, D-17). A restart during an import resumes by the zip hash (D-30). A huge upload streams to disk up to 2 GB (D-31).
- **Postconditions:** New photos are in **Unsorted**; nothing is in a pool yet.

### UC-11 Label and review images

- **Actor:** Teacher (a validator contributes photos, UC-23).
- **Preconditions:** Photos exist; the challenge's class list or the library class list exists.
- **Trigger:** The teacher clicks a photo in **Images** with nothing selected; the labeling window opens.
- **Main flow:**
   1. The teacher draws boxes (keys 1 to 9 pick the class), edits, undoes and redoes.
   2. **Enter** approves the image (reviewed) and opens the next one.
   3. Each save creates a new label version; a save on a stale base gets 409 and merges into the next version (D-37).
- **Alternatives:** The side panel can pre-label with a model; a pre-label never counts as reviewed until a person saves it (D-41, D-42). **Mark reviewed** works in bulk (D-55).
- **Exceptions:** Bad boxes are blocked at review (I-18). Two teachers on one image get a soft lock and a 409 diff dialog (D-36). Unsaved work survives a tab close or a lost session as a draft (D-38).
- **Postconditions:** The image has a reviewed label version; only reviewed images can go to a pool.

### UC-12 Send images to pools

- **Actor:** Teacher.
- **Preconditions:** Reviewed images selected in **Images**.
- **Trigger:** **Send to** and a challenge pool (**Sample**, **Live** or **Final**), or **Split automatically** for a draft or scheduled challenge (L-42).
- **Main flow:**
   1. The hub checks every selected image against the pool rules (D-34, I-07, I-12, V-08, V-09).
   2. If every image passes, all go to the pool in one step. A near-duplicate cluster always moves as one unit (L-37).
- **Alternatives:** **Send the N others** sends the rest when some photos are refused (D-60).
- **Exceptions:** If any image fails, **nothing** is sent and a list shows each refused photo with its reason (D-56). The final pool is refused once it is locked at the end (D-34).
- **Postconditions:** Images are in the pool; the challenge's pool counts and warnings update (L-01).

### UC-13 Open a challenge

- **Actor:** Teacher.
- **Preconditions:** The challenge is a draft or scheduled.
- **Trigger:** The big **Open** button on the status card in **Control**.
- **Main flow:**
   1. The hub checks the open rules (L-01): live has at least N reviewed images, final at least 1, at least one class has ground truth, the sandbox self-test passes, and groups are valid in group mode.
   2. The hub changes the state to `open`, adds students to the channel and schedules slots at `start + kX` (L-02).
- **Alternatives:** A start time in the past opens now; missed slots are never run (L-02).
- **Exceptions:** A failed check blocks opening and the checklist names it. Warnings (live below 5N, final below 150, no calibration) do not block (L-01).
- **Postconditions:** State `open`; the classes list is frozen (I-17); the mode is locked (GR-01).

## Joining, groups and models {#sec:uc-models}

### UC-14 Join a challenge

- **Actor:** Student.
- **Preconditions:** The student is active and verified; joining is open; the year and class match the filter (E-01, E-02).
- **Trigger:** The student opens the challenge page and presses **Join** (the button shows the rules).
- **Main flow:**
   1. The hub creates the entrant (the student in individual mode).
   2. The student sees the repository name to create, the rules and the student kit.
- **Alternatives:** A late join is allowed with the banner "N evals left; K needed" (E-04). The teacher can add someone by hand when joining is closed (E-03).
- **Exceptions:** Filter mismatch: "This challenge is for Year …, class …" (E-02). A validator cannot join (E-09, GR-26). A student leaves alone only before the first commit (E-06).
- **Postconditions:** The entrant exists; repository link, limits, active model and ban are per challenge (E-07).

### UC-15 Form groups (group mode)

- **Actor:** Teacher; students for proposals.
- **Preconditions:** The challenge is in group mode (set at creation; locked once open, GR-01).
- **Trigger:** **Groups** tab.
- **Main flow:**
   1. The teacher creates groups by hand, or presses auto-balance, or imports a CSV (columns group, login, leader), or copies groups from another challenge.
   2. Auto-balance shows a preview first; it is seeded and repeatable and balances size, class and year (GR-05).
   3. The teacher sets the leader of every group. The group's organization is linked and verified with a `.verify` file in the organization repository on the default branch (GR-17).
   4. For a student proposal (only when proposals are on), the proposer becomes the leader, invites expire in 7 days, and the group stays pending until the teacher approves or rejects it with a reason (GR-07, GR-08).
- **Alternatives:** The leader may hand over to a member; the teacher is notified (GR-10). The teacher moves members at any time, audited (GR-13).
- **Exceptions:** A student in two groups, a group below the minimum or above the maximum size, an unknown login or a duplicate member in the CSV (the whole import fails with a row report) (GR-02, GR-03, GR-06). Organization creation disabled by IT: banner and the IT export (GR-21).
- **Postconditions:** Every approved group has exactly one leader, a group channel (GR-24) and a Gogs organization link.

### UC-16 Check repo (preflight)

- **Actor:** Student (any group member).
- **Preconditions:** The repository link is verified.
- **Trigger:** **My model › Check repo**.
- **Main flow:**
   1. The hub lists the branch heads and the student picks one (or types at least 7 hex characters of a SHA).
   2. The hub fetches the commit, runs the file rules and runs the model in the real sandbox on the public sample images.
   3. The result shows the boxes, the log and any problem. It is never counted.
- **Alternatives:** The same score can be computed on the student's own PC with `local_check.py` from the student kit.
- **Exceptions:** One check per minute per entrant. Every file-rule rejection has its own message (C-18 to C-32).
- **Postconditions:** Nothing changes in the challenge; no streak and no limit is touched (T-08).

### UC-17 Commit a model (and re-activate an old one)

- **Actor:** Student; in group mode only the leader (GR-12).
- **Preconditions:** Role, active, enrolled, not banned, verified, and the challenge is Open (or Paused with commits allowed) (C-01).
- **Trigger:** **My model › Commit** and the commit dialog.
- **Main flow:**
   1. The student picks a branch head or a SHA. The hub shows what it will commit.
   2. On confirm the hub fetches that exact SHA into a temporary folder, checks owner ids before and after, applies the file rules, stores the files by hash and builds the snapshot (C-17, C-34).
   3. The hub runs the load test: model start plus 2 sample images (C-33).
   4. The commit becomes **active**; the earlier one is superseded. "Active from Eval #N" shows if an eval is running (C-10).
- **Alternatives:** **Re-activate** an older snapshot from the history without Gogs (C-07). The same SHA as the active one is a no-op and is not counted (C-05).
- **Exceptions:** A rejection names the problem and the path (C-18 to C-32). A failed or half-way fetch is not counted ("Try again", C-34). The daily limit (default 3 activations per local date) shows a countdown (C-08). After a failure there is a 60 s cooldown and at most 20 failures per day (C-09). Two clicks or two tabs make one commit (C-04).
- **Postconditions:** At most one active commit per entrant (C-41); the first-seen time of the model hash is unchanged (C-06).

### UC-18 One eval cycle (hub)

- **Actor:** The hub (scheduler and workers).
- **Preconditions:** The challenge is open; a slot falls inside the eval hours; at least one active model; no other eval of this challenge is running.
- **Trigger:** A slot at `start + kX` (default X = 15 minutes), or **Run eval now**.
- **Main flow:**
   1. In one transaction the hub freezes images, order, label versions, seed, roster and score config (I-13).
   2. For each active model a job takes a core slot (final first, then live, quick check, commit check, audit, repo check, L-31) and starts a sandbox container.
   3. The driver sends images one at a time and times each answer; the harness answers in the protocol (@sec:interfaces).
   4. The hub parses the output, scores it, classifies the outcome (green, red, grey), updates streaks and the window, and rebuilds the board snapshot.
- **Alternatives:** Fewer images than N in the pool: all are used if at least max(10, N/2), else the slot is skipped (I-01). A busy slot is skipped, never run late (L-22). A restart resumes the same images before the deadline, or the results become grey "server restart" (L-29).
- **Exceptions:** Engine down, snapshot missing, scoring bug: grey, never the student's fault (R-01 to R-03). Every model failing on one image: grey for everyone with an alert (R-32).
- **Postconditions:** One eval row with results; the board and notifications updated.

## Watching and learning {#sec:uc-watch}

### UC-19 Watch the board and the TV

- **Actor:** Student, validator, teacher; the classroom TV.
- **Preconditions:** The challenge has a board (state Open or later).
- **Trigger:** The **Board** tab; or **Show on screen** (**Control**) for the TV.
- **Main flow:**
   1. The board shows ranks, the official and provisional scores, and a row of eval cards (newest left).
   2. One shared poll updates the page (H-15); a card colour tells the outcome and a corner dot the latency.
   3. For the TV the teacher makes a link; the classroom PC opens it without signing in. It shows nicknames and never shows repositories or anything of the final pool.
- **Alternatives:** The **Chart** view and, after finalize, the **Final** ranking. A phone shows the last 3 cards.
- **Exceptions:** An expired session reloads the page on 403 (P-23). The teacher can revoke the TV link.
- **Postconditions:** None (read only).

### UC-20 Study my evals

- **Actor:** Student.
- **Preconditions:** The student has at least one eval.
- **Trigger:** **Evals** tab, or a click on one of the student's cards.
- **Main flow:**
   1. The table lists each eval with score, rank, mAP, false alarms and speed.
   2. An eval page shows the gallery: dashed ground truth, green true positives, red false positives, orange misses, with line styles and icons that work without colour (O-53).
- **Alternatives:** If the teacher allows it, a student may open other cards (`students_see_others`).
- **Exceptions:** Ground truth and logs depend on the teacher's reveal settings. A final-pool image is never shown before finalize; a denied read answers 404 (S-05, S-06).
- **Postconditions:** None.

### UC-21 Chat

- **Actor:** Everyone signed in.
- **Preconditions:** The person can read at least one channel.
- **Trigger:** The **Chat** tab.
- **Main flow:**
   1. The student picks a channel and writes; Enter sends, Shift+Enter makes a new line.
   2. The student may attach up to 4 photos, reply, react with an emoji and mention up to 20 people (H-07, H-13, H-29).
   3. **Ctrl+K** opens the search (H-34 to H-38).
- **Alternatives:** The teacher posts `@everyone`, pins up to 50 messages, mutes, locks a channel or sets slow mode (H-06, H-12, H-25).
- **Exceptions:** Flood (5 per 10 s, 20 per minute), a message longer than 4000 characters, a muted or locked channel (H-04, H-05, H-25).
- **Postconditions:** Messages are ordered by database id (H-16); sending twice is safe (H-17).

### UC-22 Raise a flag, write a note, re-run a result

- **Actor:** Validator (and the teacher).
- **Preconditions:** A live eval or a commit exists; the validator has validator access to the challenge.
- **Trigger:** **Data** tab (validator) or **Control › More tools** (teacher).
- **Main flow:**
   1. The validator reads a code snapshot in the code view (invisible and bidirectional characters are shown, C-32), looks at the ONNX summary and similarity.
   2. The validator raises a flag (kind: copied code, broke a rule, suspicious code, results differ, wrong label, other) with evidence, or writes a mentor note.
   3. The validator starts an **audit re-run** of an eval result; the hub runs the model again and shows whether the result is the same or differs (R-26).
- **Alternatives:** The teacher resolves or dismisses the flag with a written decision.
- **Exceptions:** A validator never sees the final pool, settings or approvals (S-05, E-09).
- **Postconditions:** A flag is in the teacher's **Needs you** queue; a re-run is shown, never counted.

### UC-23 Contribute photos

- **Actor:** Validator.
- **Preconditions:** Validator role; the Contribute page is the validator's own (V-15).
- **Trigger:** **Contribute** page.
- **Main flow:**
   1. The validator drops photos (and optional `.txt` labels with the same name) and ticks the consent box.
   2. The hub stores provenance (who, when, original name and hash, note, consent) and sends the photos to the teacher's inbox (**Validator photos**).
   3. The teacher accepts or rejects (a reason is required); the contributor is told.
- **Alternatives:** A contributor may withdraw a photo while it is pending (V-14).
- **Exceptions:** At most 200 per day, 40 MB per file, 1000 pending; over the limit gives 429 with the reset time (V-01). A duplicate is merged and the contributor sees only "received" (V-05).
- **Postconditions:** Accepted images enter the library; a contributor who later competes has these images excluded from that challenge (V-08).

## Integrity, settings and control {#sec:uc-control}

### UC-24 Handle copying

- **Actor:** Teacher, with the hub.
- **Preconditions:** A public-mode challenge (private mode has no tie-break, B-15).
- **Trigger:** After every eval, re-score and θ/β change the hub re-checks pairs (B-18).
- **Main flow:**
   1. Entrants with the same model hash are the same at once; others are compared on common evals (recent and historical samples) and the predictions must also agree (B-01, B-02).
   2. Groups of look-alikes are anchored in rank order; inside a group the earliest first-seen in that entrant's repo leads (B-06 to B-08).
   3. A copy gets a "same as #N" chip and is placed below the original, or excluded, as set (B-20).
- **Alternatives:** Baseline models are matched first and get a "baseline" chip (B-13). The teacher overrides per hash pair (B-14).
- **Exceptions:** Not enough common evals: no demotion (B-03). Equal first-seen in one poll: the teacher decides (B-09).
- **Postconditions:** Chips are updated and both entrants are notified when a chip changes.

### UC-25 Invalidate, ban, delete an eval, re-score

- **Actor:** Teacher.
- **Preconditions:** A reason can be written; for destructive actions the teacher types the challenge short name (A-04).
- **Trigger:** **Control › More tools** (Code, Entrants) or an eval page.
- **Main flow:**
   1. **Invalidate** a commit: the model becomes inactive; its evals are flagged and the teacher chooses "score 0" or "not counted" (C-40, W-09).
   2. **Ban** an entrant: hidden from students, runs stop, data kept (E-11, W-08).
   3. **Delete eval**: a soft delete; the eval leaves windows, tie-break and streaks (W-14).
   4. **Re-score** or **Re-judge latency** recompute from stored predictions and times (L-18, L-19, A-05).
- **Alternatives:** **Unban** restores. A re-score keeps old versions so they can be restored (A-05).
- **Exceptions:** Re-score runs no model again; one notification per affected entrant (W-15).
- **Postconditions:** Every action is in the audit log with before and after.

### UC-26 Change settings and announce

- **Actor:** Teacher.
- **Preconditions:** A challenge exists.
- **Trigger:** An edit in **Control**; changes wait in the save bar.
- **Main flow:**
   1. The teacher presses **Save & announce**, sees a readable diff and confirms.
   2. The hub saves the change (a row version check protects against two teachers editing, L-33), writes one audit batch (A-02) and opens the announcement composer, pre-filled.
   3. The teacher posts the announcement or skips it.
- **Alternatives:** Changes to N, X or eval hours apply to the future only (L-15); K, minimum and Z recompute the window at once (L-16); weights, θ, β and floor recompute `after` from stored pillars (L-17). A revert is possible if no later change touched the same keys (A-03).
- **Exceptions:** A second teacher saving the same row gets "changed, reload" (L-33). Minimum evals above K is blocked (W-02).
- **Postconditions:** The audit log holds the change; the announcement (if posted) is in the channel; the composer never leaks the final pool (H-20).

### UC-27 Pause, resume, extend, stop

- **Actor:** Teacher.
- **Preconditions:** The challenge is Open (or Paused).
- **Trigger:** The buttons on the status card.
- **Main flow:**
   1. **Pause**: a running eval finishes and counts; no new eval starts; commits are allowed or blocked by setting (L-06, L-07).
   2. **Resume**: the next slot is at resume + X, with no burst; "extend on pause" adds the paused time (L-08).
   3. **Extend**: the new end must be later than now; the announcement composer opens (L-12).
   4. **Stop now**: the end becomes now, commits freeze, the running eval finishes, then the final runs (L-10).
- **Alternatives:** Reaching the end time does the same as Stop now (L-11).
- **Exceptions:** Pause or resume after the end gives 409 (L-09). A clock jump past the end pauses and asks the teacher (O-49).
- **Postconditions:** The state log has the change; an automatic system message goes to the channel (H-22).

## The end and operations {#sec:uc-end}

### UC-28 Final eval and final review

- **Actor:** The hub, then the teacher.
- **Preconditions:** The end time was reached or the teacher pressed **Stop now** (state `ending`).
- **Trigger:** A running live eval finishes (the final waits for it, F-06).
- **Main flow:**
   1. The hub runs the model that was active at the end time on the whole hidden final pool, even outside eval hours (F-05, Appendix C).
   2. Students see only an error category and latency rounded to 10 ms until finalize (F-07, H-26).
   3. The teacher opens **Board › Final**, checks the results, and in group mode adds per-member adjustments (GR-25).
- **Alternatives:** A latency-excluded model still runs, with its own gate (F-03). An entrant with no window score is not eligible for the blend (F-10). A restart resumes on the same images (F-11).
- **Exceptions:** A server fault in the final: two automatic retries, then finalize is blocked until the teacher presses **Re-run server faults** or excludes the entrant with a reason (F-08). A banned or invalidated entrant is not run (F-02).
- **Postconditions:** State `final_review`; re-score is still allowed (F-12, F-18).

### UC-29 Finalize and export

- **Actor:** Teacher.
- **Preconditions:** State `final_review`; no result pending (F-14).
- **Trigger:** **Finalize** (confirmed with the short name).
- **Main flow:**
   1. The hub publishes the ranking (ties broken by the window score, then a shared rank, F-16).
   2. **Board › Final › Download grades (CSV)** (or **Control › More tools › Grades**) gives the grade export: UTF-8 with BOM, CRLF, safe against formula injection; in group mode with members, periods, group final, adjustment and final grade (GR-27, O-50, F-22).
- **Alternatives:** A second press of Finalize does nothing (F-13). With nothing to run (no models, empty final pool) ending goes straight to final review, and finalize is allowed with an empty ranking (F-21).
- **Exceptions:** Results pending: blocked (F-14).
- **Postconditions:** State `finalized`; the channel is read-only and never deleted (H-23); the export is audited (A-07).

### UC-30 Reveal the final pool

- **Actor:** Teacher (setting) and student.
- **Preconditions:** State `finalized` and the reveal setting is on.
- **Trigger:** Finalize with "Reveal final after finalize".
- **Main flow:**
   1. Entrant members and validators see the final score and per-class results.
   2. If the reveal flag is on, they also see the final pool's images, ground truth and logs; those images are marked **revealed** (F-19).
- **Alternatives:** With the flag off, only scores are shown.
- **Exceptions:** A revealed image can never enter a later final pool (I-07, D-34).
- **Postconditions:** Revealed images are monotonic: un-finalizing does not hide them (F-15).

### UC-31 Re-open and duplicate

- **Actor:** Teacher.
- **Preconditions:** State `ending`, `final_running`, `final_review` or `finalized`.
- **Trigger:** **Re-open**; or **Control › Duplicate**.
- **Main flow:**
   1. **Re-open** an early stop or an extended end: commits are allowed again and the earlier final is marked superseded (C-15, L-13).
   2. **Un-finalize** needs a typed confirmation, withdraws the ranking and warns that a revealed final pool is burned (L-14).
   3. **Duplicate** creates a new draft with the same setup: the way to change the entry mode or to run the same challenge again (GR-01).
- **Alternatives:** Back to draft is allowed only with zero commits (L-34).
- **Exceptions:** Finalized to open directly is forbidden (Appendix B).
- **Postconditions:** The state log and audit have the change.

### UC-32 Back up

- **Actor:** The hub (nightly) and the teacher or IT (manual).
- **Preconditions:** A backup folder exists (default: the backups folder; one on another disk is advised).
- **Trigger:** The nightly timer at 02:30, or `chub backup`.
- **Main flow:**
   1. The hub makes an online copy of the database, then the referenced files and the config, plus a manifest and an integrity check (O-39).
   2. If a passphrase is set, the file is encrypted and decrypted once to prove it works before it is kept (O-41).
   3. Old backups are pruned: 7 daily and 4 weekly are kept (O-40).
- **Alternatives:** The passphrase is set in **Admin › Health › Backups** or with `--passphrase`.
- **Exceptions:** Backup target missing: banner and retry; a backup on the same disk gives a warning (O-40).
- **Postconditions:** One `.chubbak` file (mode 0600) per run; the action is audited (A-07).

### UC-33 Restore

- **Actor:** Teacher or IT at the console.
- **Preconditions:** A backup file; the passphrase if it is encrypted.
- **Trigger:** `chub restore <file>` or `chub restore --latest`.
- **Main flow:**
   1. The hub checks the backup (a newer version is refused, an older one is migrated, O-43).
   2. It restores the database, files and config, resets sessions and, on a new machine, requires **Calibrate** before evals (O-42).
- **Alternatives:** A corrupt database that will not start: the bad file is moved aside and `chub restore --latest` fixes it (O-38).
- **Exceptions:** A wrong passphrase, a changed byte or a cut-off file is refused and nothing changes (O-41).
- **Postconditions:** The hub runs on the restored data.

### UC-34 Upgrade and roll back

- **Actor:** Teacher or IT.
- **Preconditions:** A new USB folder; no eval and no final is running (O-44).
- **Trigger:** Run the new folder's installer again (it detects an upgrade), or `chub upgrade`.
- **Main flow:**
   1. The installer verifies the manifest, takes a backup, then migrates the database in transactions.
   2. Running challenges keep their sandbox image.
- **Alternatives:** `chub rollback` returns to the previous version.
- **Exceptions:** An eval or the final is running: the upgrade is refused (O-44). A stuck eval (deadline passed, no live job) never blocks an upgrade (O-22).
- **Postconditions:** The new version runs; the audit log has the upgrade (A-10).

### UC-35 Choose how the site looks

- **Actor:** Any user (the teacher for site defaults).
- **Preconditions:** Signed in.
- **Trigger:** The account menu, **Appearance**.
- **Main flow:**
   1. The user picks a theme from the gallery, an accent, density, text size and motion level.
   2. The choice is saved on the server and follows the user to any PC.
- **Alternatives:** The teacher sets the site default theme and can hide themes (**Admin › Site**).
- **Exceptions:** A missing font or theme falls back to system fonts and the default theme (O-52).
- **Postconditions:** The theme applies before the first paint (no flash).

### UC-36 Read the audit log and revert a change

- **Actor:** Teacher.
- **Preconditions:** Signed in as teacher.
- **Trigger:** **Admin › Audit**.
- **Main flow:**
   1. The teacher filters the log (all challenges or this one) and reads who, when, what, before and after (A-01).
   2. For a settings change the teacher presses revert and enters the password.
   3. The hub reverts only if no later change touched the same keys, else it shows a conflict list (A-03).
- **Alternatives:** The log can be downloaded as CSV (A-11).
- **Exceptions:** Irreversible actions are marked "cannot be reverted" (A-06). Diagnostics report whether the chain is intact (A-08).
- **Postconditions:** The revert is itself audited.
# Requirements {#sec:req}

This chapter is the core of the specification. It has three parts: the capability requirements (what the hub can do, @sec:capability), the behaviour rules (the exact cases, @sec:rules), and the state machines and policy defaults (@sec:states). Developers and testers need all three; teachers can read the capability tables to see what the hub promises.

## Capability requirements {#sec:capability}

There are 129 capability requirements in 15 areas. Each table has the identifier, the requirement, the priority, the behaviour rules that give the detail, and the verification method (@tbl:vermethods). The tables are: @tbl:f-auth, @tbl:f-gogs, @tbl:f-commit, @tbl:f-entry, @tbl:f-chal, @tbl:f-img, @tbl:f-run, @tbl:f-score, @tbl:f-board, @tbl:f-final, @tbl:f-val, @tbl:f-chat, @tbl:f-adm, @tbl:f-ops, @tbl:f-ui.

### AUTH: Accounts and sign-in {#sec:cap-auth}

Table: Capability requirements AUTH: Accounts and sign-in {#tbl:f-auth widths=11,46,9,17,17}

| ID | Requirement | Priority | Rules | Verification |
|---|---|---|---|---|
| F-AUTH-01 | The hub must create the first teacher only with a one-time setup code (console or `data/SETUP_CODE.txt`), delete the code after use, and refuse any later setup with 409. Two parallel setups create one teacher. | Must | P-01, P-02 | A |
| F-AUTH-02 | The hub must accept a sign-up with real name, nickname, login name, year and class, Gogs address, optional avatar, role request and password, and enforce the field rules (length, script, uniqueness, reserved names, common passwords). | Must | P-07 to P-14 | U, A |
| F-AUTH-03 | The hub must keep new accounts pending until a teacher approves or rejects them. A pending user has a limited session. A rejected user sees the reason and may apply again up to 3 times. Stale pending or rejected accounts are deleted after 30 days. | Must | P-18, P-19, P-20 | A, U |
| F-AUTH-04 | The hub must create extra teachers only through a teacher (password re-entry) or the CLI, and must protect the last teacher from demotion, disabling and removal. | Must | P-03, P-04, P-26 | A |
| F-AUTH-05 | The hub must keep sessions in an HttpOnly cookie, store only a hash of the token, end an idle session after 2 hours (14 days with Remember me), issue a new token at sign-in, password change and role change, and allow several devices. | Must | P-22, S-04 | A |
| F-AUTH-06 | The hub must throttle sign-in (5 failures in 15 minutes per account and address, 50 per account), answer unknown users like wrong passwords in the same time, and allow the per-address limits to be switched off when a whole class shares one address. | Must | S-01, S-02, O-34 | A, W |
| F-AUTH-07 | The hub must let a teacher reset a password (12-character temporary password shown once, must change, sessions ended) and must offer a console command that does the same for a teacher. | Must | P-05, P-06 | A, U |
| F-AUTH-08 | The hub must apply role, status and removal changes on the user's next request, skip disabled users in evals, and anonymize removed users while keeping history. | Must | P-21, P-23, P-24, P-25, P-27, P-28 | A, E |
| F-AUTH-09 | The hub must limit sign-ups (20 per computer address per hour, 200 for the whole hub when per-address limits are off, at most 200 pending) and let the teacher close sign-up. | Must | P-17 | A |
| F-AUTH-10 | The hub should let a user change nickname (once per 7 days), avatar and password, and must process avatars safely (type from magic bytes, 5 MB and 25 megapixels, 256 px WebP, metadata stripped). | Should | P-13, P-14, P-29 | U, A |

### GOGS: Gogs link and repositories {#sec:cap-gogs}

Table: Capability requirements GOGS: Gogs link and repositories {#tbl:f-gogs widths=11,46,9,17,17}

| ID | Requirement | Priority | Rules | Verification |
|---|---|---|---|---|
| F-GOGS-01 | The hub must resolve a Gogs user or organization from every accepted address form (bare name, URL, port, `.git`, `/src/…`) and store the canonical name and numeric id. | Must | G-01, G-02, G-03, G-04 | U, E |
| F-GOGS-02 | The hub must prove ownership with a code `CHUB-XXXX-XXXX` in a `.verify` file (valid 7 days, one code per account, whitespace and case ignored) and explain every failure in words that name the branch, path and near misses. | Must | G-05 to G-12 | U, E, A |
| F-GOGS-03 | The hub must follow accounts and repositories by numeric id, so a rename is accepted, and a deleted, transferred or recreated repository or account blocks commits without stopping a running snapshot. | Must | G-13 to G-16, G-31 | E, U |
| F-GOGS-04 | The hub must handle empty repositories, the repository's default branch, forks (allowed with a teacher flag), mirrors (rejected) and the owner type required by the entry mode. | Must | G-17 to G-20 | E |
| F-GOGS-05 | The hub must enforce repository visibility: a public repository in private mode gives a warning; a private repository in public mode blocks commits; a flip is detected by the poll. | Must | G-21, G-22, G-23 | E |
| F-GOGS-06 | The hub must survive Gogs trouble: connect timeout 3 s, read timeout 20 s, one retry, then back-off from 1 to 15 minutes; a rejected token stops all Gogs jobs; each state shows a teacher banner. | Must | G-24, G-25, G-26, O-30, O-31 | U, F |
| F-GOGS-07 | The hub must keep the bot token only in `data/config.toml` (mode 0600), show only its last four characters, and keep it out of URLs, logs and error texts. | Must | G-27 | U |
| F-GOGS-08 | The hub must limit its load on Gogs: one branches call per repository every 5 minutes with jitter, at most 4 at once, a fetch only on change, and abort a fetch whose history exceeds 3 times the size cap. | Must | G-28, G-29 | E, U |
| F-GOGS-09 | The hub must support group mode through Gogs organizations (organization link, `.verify` in the organization repository, roster owned by the hub, public memberships shown as information only). | Must | GR-16 to GR-22 | E, A |
| F-GOGS-10 | The hub should accept a changed Gogs address or aliases and re-check all links, and must ignore proxy environment variables for Gogs. | Should | G-33, O-17 | A |

### COMMIT: Commit flow {#sec:cap-commit}

Table: Capability requirements COMMIT: Commit flow {#tbl:f-commit widths=11,46,9,17,17}

| ID | Requirement | Priority | Rules | Verification |
|---|---|---|---|---|
| F-COMMIT-01 | The hub must allow a commit only when role, status, enrolment, ban state, Gogs verification and challenge state allow it, with a separate message for each failure. | Must | C-01, C-12, C-13 | A |
| F-COMMIT-02 | The hub must fetch exactly the chosen SHA into a temporary folder without a checkout, check the repository owner id before and after, and publish the snapshot in one final transaction, so a failure leaves nothing and is not counted. | Must | C-02, C-03, C-17, C-34 | U, E |
| F-COMMIT-03 | The hub must apply the repository file rules: `miner.py` and at least one `.onnx`; no other `.py`; no banned extension, symlink, submodule or LFS pointer; at most 50 MB per file and in total, 200 files, depth 4 and 200-byte paths (default model cap, teacher setting); safe names; UTF-8 `miner.py` of at most 256 KB. | Must | C-18 to C-28 | U |
| F-COMMIT-04 | The hub must check `miner.py` by parsing only (syntax error with line number, contract warning, invisible and bidirectional characters shown visibly) and never import or run it on the host. | Must | C-29, C-30, C-32 | U |
| F-COMMIT-05 | The hub must test-start the model in the sandbox (initialisation and 2 sample images) before activation. A failed load test rejects the commit, does not count it and keeps the old model. | Must | C-33 | E |
| F-COMMIT-06 | The hub must limit commits per entrant per local day (default 3), apply a 60-second cooldown after a failure (at most 20 failures a day), make a double click or second tab one commit, and allow one commit in flight per entrant. | Must | C-04, C-08, C-09 | A, U |
| F-COMMIT-07 | The hub must keep an immutable history, allow re-activation of an older snapshot without Gogs, and hold at most one active commit per entrant. | Must | C-05, C-06, C-07, C-41 | A, U, E |
| F-COMMIT-08 | The hub must define which model an eval uses: the roster is frozen at the start of the eval, and the request time in UTC decides a commit near the end. | Must | C-10, C-11, C-14, F-05 | E |
| F-COMMIT-09 | The hub must watch every repository and every branch every 5 minutes and record the first-seen time of every model hash, also after a force-push and with gaps in polling. | Must | C-35, C-36, C-37, C-38 | U, E |
| F-COMMIT-10 | The hub must let the teacher upload a zip for an entrant (reason required, zip-slip, bomb and symlink checks) and invalidate a commit with a reason. | Must | C-39, C-40 | U, A |

### ENTRY: Joining and groups {#sec:cap-entry}

Table: Capability requirements ENTRY: Joining and groups {#tbl:f-entry widths=11,46,9,17,17}

| ID | Requirement | Priority | Rules | Verification |
|---|---|---|---|---|
| F-ENTRY-01 | The hub must let a student join a challenge when active, verified, matching the year and class filter and while joining is open, and show the rules at the Join button. | Must | E-01 to E-05 | A, E |
| F-ENTRY-02 | The hub must keep repository link, limits, active model and ban per challenge, let a student leave before the first commit only, and refuse commits by validators. | Must | E-06, E-07, E-09, E-11 | A |
| F-ENTRY-03 | The hub must fix the entry mode (individual or group) at creation, forbid changing it once open and offer Duplicate instead. | Must | GR-01 | A |
| F-ENTRY-04 | The hub must let the teacher form groups by hand, automatic balancing (seeded, with preview), CSV import (all or nothing) and copy from another challenge, and let students propose groups when the teacher allows it. | Must | GR-02 to GR-09 | A, U |
| F-ENTRY-05 | The hub must give every approved group exactly one leader, allow only the leader to commit, and block commits (not the running model) when the leader is missing. | Must | GR-10, GR-11, GR-12 | A, E |
| F-ENTRY-06 | The hub must handle membership changes: moving a member (teacher only, audited, periods kept), freezing a group that loses its last member, and refusing merge or split. | Must | GR-13, GR-14, GR-15 | A, E |
| F-ENTRY-07 | The hub must support per-member adjustments (−100 to +100 points, a note required, audited, visible only to that member and the teacher) and a grade export with membership periods. | Must | GR-25, GR-27 | A, U |
| F-ENTRY-08 | The hub must share the daily commit limit inside a group, create a private group channel at approval and restrict group data to members, teacher and validators (others get 404). | Must | GR-23, GR-24, GR-30 | A, U |

### CHAL: Challenge set-up and lifecycle {#sec:cap-chal}

Table: Capability requirements CHAL: Challenge set-up and lifecycle {#tbl:f-chal widths=11,46,9,17,17}

| ID | Requirement | Priority | Rules | Verification |
|---|---|---|---|---|
| F-CHAL-01 | The hub must let the teacher make a challenge in three steps (name and type, classes, dates and images), show a setup checklist with Fix links, and duplicate an earlier challenge. | Must | L-01, L-36 to L-42 | UI, A |
| F-CHAL-02 | The hub must offer the challenge settings in groups (period, eval cycle, entry, leaderboard, pools, limits, scoring, reveal, integrity), each with a default and a valid range checked on the server. | Must | L-15 to L-20, W-02, M-09 | A, U |
| F-CHAL-03 | The hub must enforce the challenge life cycle `draft → scheduled → open ⇄ paused → ending → final_running → final_review → finalized → archived`, with the re-open and un-finalize paths and no other transition. | Must | L-09, L-13, L-14, L-34 | A, E |
| F-CHAL-04 | The hub must block opening unless the pool, class, self-test and group conditions hold, and warn (not block) for small pools and missing calibration. | Must | L-01, L-03, L-04, L-05 | U, A |
| F-CHAL-05 | The hub must support pause, resume, extend, stop now and re-open with the defined effect on the running eval, on commits and on the end time. | Must | L-06 to L-14 | E, A, fake clock |
| F-CHAL-06 | The hub must schedule evals in slots at `start + kX` inside the eval hours (overnight windows, weekday masks, DST-safe), never run missed slots, never run two evals of one challenge at once, and support Run eval now and Skip next. | Must | L-02, L-21 to L-27 | fake clock, U, A |
| F-CHAL-07 | The hub must protect against two teachers editing at once with a row version check, record every change in the audit log and open a pre-filled announcement after a settings change. | Must | L-33, A-01, A-02, H-19 | A, UI |
| F-CHAL-08 | The hub must share CPU between several open challenges without sharing cores, serving waiting runs in a fixed priority order. | Must | L-31 | E |

### IMG: Images, labels and pools {#sec:cap-img}

Table: Capability requirements IMG: Images, labels and pools {#tbl:f-img widths=11,46,9,17,17}

| ID | Requirement | Priority | Rules | Verification |
|---|---|---|---|---|
| F-IMG-01 | The hub must normalize every uploaded image in a helper process with a 20-second limit: format from magic bytes, size and pixel limits, first frame, sRGB, alpha on white, EXIF rotation once, long side at most 1920 px, no metadata, JPEG quality 95, two WebP thumbnails. | Must | D-01 to D-12 | U |
| F-IMG-02 | The hub must merge exact duplicates, cluster near-duplicates (perceptual hash distance at most 8) and keep each cluster in one pool. | Must | D-13, D-14, I-11, I-12 | U, A |
| F-IMG-03 | The hub must import a YOLO zip safely (never extracting by name, bomb and encryption checks), with a report, class matching by name and all-or-nothing commit. | Must | D-16 to D-31 | U, A, F |
| F-IMG-04 | The hub must provide a labeling tool with versioned labels, undo, a soft lock between two teachers, saved drafts, quality warnings and pre-labels that never count as reviewed. | Must | D-36 to D-46 | UI, A |
| F-IMG-05 | The hub must provide an image library with folders, virtual folders, status filters, bulk review, bulk move and bulk delete, and paged listing (teacher only). | Must | D-49 to D-59 | A, UI |
| F-IMG-06 | The hub must send only reviewed images to a pool, all or nothing, and refuse used, revealed, validator-source and conflicting images for the final pool. | Must | D-34, D-56, D-60, I-07, V-08, V-09 | A, UI |
| F-IMG-07 | The hub must split images automatically (Sample 10, Final about a third, Live the rest, seeded, clusters kept together) for draft or scheduled challenges. | Must | L-36 to L-42 | A |
| F-IMG-08 | The hub must draw eval images from the live pool in a seeded, repeatable order, least-used first, with frozen label versions, so a re-score is identical. | Must | I-01 to I-18 | U, A |
| F-IMG-09 | The hub must retire instead of delete an image that evals still reference, and purge it only when unreferenced. | Must | D-33, I-03 | A, U |
| F-IMG-10 | The hub should export a pool as a YOLO zip (teacher only, final export audited) and show storage growth with a warning at 80% disk. | Should | D-32, D-48 | A |

### RUN: Sandbox runs {#sec:cap-run}

Table: Capability requirements RUN: Sandbox runs {#tbl:f-run widths=11,46,9,17,17}

| ID | Requirement | Priority | Rules | Verification |
|---|---|---|---|---|
| F-RUN-01 | The hub must run every student model in a fresh container with no network, a read-only root, all capabilities dropped, no new privileges, a non-root user, whole assigned cores, equal memory and swap limits, a process limit, a no-exec temporary folder and no logging driver (details in CHUB-SEC). | Must | O-08, R-24 | S, W |
| F-RUN-02 | The hub must start the miner only after a calibration phase, stream images one at a time after initialisation in the eval's seeded order, and measure the time of each answer on the host without the echo overhead. | Must | R-27, R-31, I-15 | S, U |
| F-RUN-03 | The hub must classify every run as green (counted), red (own fault, score 0, counted) or grey (not counted), with a category and a safe text for each of the cases R-01 to R-12 and R-32. | Must | R-01 to R-12, R-32, R-33 | S, U, fault |
| F-RUN-04 | The hub must parse miner output with defined rules for NaN, coordinates, class ids, confidence, box count, empty output and extra keys. | Must | R-13 to R-20 | U |
| F-RUN-05 | The hub must keep the protocol clean when the miner prints, report writing to the protocol as an own fault, keep at most 64 KB of the miner's error output (head and tail), and bound fork bombs and full temporary folders. | Must | R-21, R-22, R-23, R-24, R-34 | S, escape |
| F-RUN-06 | The hub must apply the timeouts (initialisation 60 s, 5 s per image and 15 s for the 3 warm-up images by default) and stop a run early when the p90 after 20 images is above twice the latency limit and images remain. | Must | R-06, R-09, R-10, R-27 | S, A |
| F-RUN-07 | The hub must judge latency by the p95 after warm-up with a re-time of borderline values, keep a streak per (entrant, content hash), exclude a model after 3 failures in a row until it changes, and report "not measured" when the host was busy. | Must | T-01 to T-15, R-31 | U, E, load |
| F-RUN-08 | The hub must allocate whole cores to runs and set the thread environment to the assigned cores. | Must | R-30, L-31 | perf, E |
| F-RUN-09 | The hub must recover: one retry after an engine fault, then grey; orphan containers removed at start; leases that expire; the engine disk kept above 2 GB for live evals. | Must | O-36, O-54, O-55, L-29, L-30 | F, S |

### SCORE: Scoring and ranking {#sec:cap-score}

Table: Capability requirements SCORE: Scoring and ranking {#tbl:f-score widths=11,46,9,17,17}

| ID | Requirement | Priority | Rules | Verification |
|---|---|---|---|---|
| F-SCORE-01 | The hub must implement the SN44 style preset (mAP50 with an adaptive IoU threshold and the false-positive pillar) and the Classroom COCO preset, both from published formulas and without TurboVision code. | Must | M-04, M-12, M-01 to M-03 | U, parity |
| F-SCORE-02 | The hub must compute `raw = Σ wᵢ·pillarᵢ` (weights sum to 1) and `after = β·max(max(raw−θ,0), floor)`, and block a θ below the score of an empty model. | Must | M-06 to M-09 | U |
| F-SCORE-03 | The hub must define sorting, matching and rounding exactly (stable sort, lowest GT index wins, float64 stored, 2 decimals shown, ranks on full precision). | Must | M-10, M-11, M-13, M-05 | U, UI |
| F-SCORE-04 | The hub must compute the window score as the mean of the last K counted evals, with a provisional value below the minimum, dropped zeros, skipped grey evals and a window that spans commits. | Must | W-01 to W-06, W-10 | U |
| F-SCORE-05 | The hub must rank equal scores with a shared rank, mark ties for the top of an eval gold, and rank all-zero models. | Must | W-07, W-13, W-16 | U |
| F-SCORE-06 | The hub must store ids, order, label versions, seed, predictions and configuration of every eval, so a re-score is exact, and recompute `after`, the window or the whole eval when the teacher edits scoring settings. | Must | I-13, L-16 to L-18, W-15 | U |
| F-SCORE-07 | The hub must detect copies with the SN44 tie-break adapted to the classroom (same hash, recent and historical samples, prediction agreement, anchored groups, first-seen order, baselines, teacher overrides) in public mode only. | Must | B-01 to B-20 | U, E |
| F-SCORE-08 | The hub must show a bootstrap interval (B = 1000, fixed seed, hidden below 30 images) and mark overlapping intervals "statistically tied". | Should | M-15 | U |
| F-SCORE-09 | The hub must use latency as a gate only, never as part of the score. | Must | M-16 | design |

### BOARD: Leaderboard and TV {#sec:cap-board}

Table: Capability requirements BOARD: Leaderboard and TV {#tbl:f-board widths=11,46,9,17,17}

| ID | Requirement | Priority | Rules | Verification |
|---|---|---|---|---|
| F-BOARD-01 | The hub must show a leaderboard that is a pure function of the database, served from a precomputed snapshot rebuilt after each eval. | Must | W-17 | UI, A |
| F-BOARD-02 | The hub must show each eval as a card (`raw → after`, mAP and FP bars, eval number) with the border colours green, gold, red and grey and a corner dot for latency. | Must | T-14, W-13, M-13 | UI |
| F-BOARD-03 | The hub must show chips: "same as #N", "baseline", "excluded: latency"; an unranked section; and the official score as "–" below the minimum evals. | Must | W-11, W-12, B-13, B-20 | UI, E |
| F-BOARD-04 | The hub must show a chart with a line per entrant, commit markers and a best line, and a legend for card colours and dots. | Should | W-05 | UI |
| F-BOARD-05 | The hub must provide a TV board through a read-only, revocable link that needs no sign-in, shows nicknames and never shows repositories or final-pool data. | Must | F-19, S-05 | A |
| F-BOARD-06 | The hub must give each student a list of own evals and an eval page with a gallery of ground truth, true positives, false positives and misses that works without colour. | Must | O-53, S-05, S-06 | UI, A |
| F-BOARD-07 | The hub must serve an eval image only by eval id and position, under the same access rule as the eval's detail page, checked on every request, and answer 404 for anything not allowed. (Rule S-06 says per-eval tokens; the code uses no tokens, the access check is the protection.) | Must | S-05, S-06, D-47 | A |
| F-BOARD-08 | The hub must update every open page with one shared poll (a leader tab per browser, 304 when idle). | Must | H-15 | F, UI |

### FINAL: Final eval {#sec:cap-final}

Table: Capability requirements FINAL: Final eval {#tbl:f-final widths=11,46,9,17,17}

| ID | Requirement | Priority | Rules | Verification |
|---|---|---|---|---|
| F-FINAL-01 | The hub must run one final eval on the hidden final pool for the model active at the end time, after a running live eval has finished, also outside eval hours. | Must | F-01 to F-06 | E, fake clock |
| F-FINAL-02 | The hub must show students only an error category and a latency rounded to 10 ms for final runs before finalize. | Must | F-07, H-26 | E |
| F-FINAL-03 | The hub must retry a server fault in the final twice automatically and then block finalize until the teacher re-runs or excludes the entrant. | Must | F-08, F-11 | F, restart |
| F-FINAL-04 | The hub must lock final labels after the end, allow Re-score final before finalize (audited), and re-score from stored predictions after scoring settings change. | Must | F-12, F-18 | A, U |
| F-FINAL-05 | The hub must finalize idempotently, block finalize with results pending, allow an empty ranking and break equal final scores by the window score. | Must | F-13, F-14, F-16, F-21 | A, U |
| F-FINAL-06 | The hub must allow un-finalize with a typed confirmation and keep revealed images revealed. | Must | F-15, L-14 | E |
| F-FINAL-07 | The hub must reveal, after finalize, the final score and per-class results to entrant members and validators, and the final pool's images, ground truth and logs only when the reveal flag is on. | Must | F-19, I-07 | E |
| F-FINAL-08 | The hub must export grades as CSV in both entry modes (UTF-8 with BOM, CRLF, formula-injection safe), and blend the window and the final score when the teacher chooses a blend. | Must | F-10, F-22, GR-27, O-50 | UI, U |

### VAL: Validators and integrity {#sec:cap-val}

Table: Capability requirements VAL: Validators and integrity {#tbl:f-val widths=11,46,9,17,17}

| ID | Requirement | Priority | Rules | Verification |
|---|---|---|---|---|
| F-VAL-01 | The hub must give validators a code view, ONNX summary, similarity and live eval details, and must never show them the final pool, settings or approvals. | Must | C-32, S-05, E-09 | A, UI |
| F-VAL-02 | The hub must let validators raise flags with evidence and write mentor notes, and let the teacher resolve or dismiss a flag with a written decision. | Must | A-01 | A, UI |
| F-VAL-03 | The hub must let a validator or teacher run an audit re-run of a result and show whether it is the same or differs, without counting it. | Must | R-26, T-08 | audit |
| F-VAL-04 | The hub must accept validator photos with limits (200 per day, 40 MB per file, 1000 pending), provenance, consent, teacher review and exclusion from the challenge when the contributor later competes. | Must | V-01 to V-14 | A, U |
| F-VAL-05 | The hub must let the teacher invalidate a commit, ban an entrant, delete an eval and clear a latency exclusion, each with a reason and in the audit log. | Must | C-40, W-08, W-09, W-14, T-12 | A, E |
| F-VAL-06 | The hub must run baseline models as shadow entrants every eval and mark matches with a "baseline" chip. | Should | B-13 | E |

### CHAT: Channel and notifications {#sec:cap-chat}

Table: Capability requirements CHAT: Channel and notifications {#tbl:f-chat widths=11,46,9,17,17}

| ID | Requirement | Priority | Rules | Verification |
|---|---|---|---|---|
| F-CHAT-01 | The hub must provide channels for a challenge and for each group, created at the right time, read-only at the end and never deleted. | Must | H-23, H-24, GR-24 | A |
| F-CHAT-02 | The hub must store message text raw, escape it on display, allow only a small markdown subset and links with http, https or relative targets, and strip bidirectional and zero-width characters. | Must | H-01, H-02, H-03, S-10 | U, UI |
| F-CHAT-03 | The hub must limit messages (4000 characters), flood (5 per 10 s, 20 per minute, identical repeats), editing (15 minutes), pins (50) and reactions (single emoji, at most 20 kinds per message). | Must | H-04, H-05, H-09, H-12, H-13 | A |
| F-CHAT-04 | The hub must restrict `@everyone`, `@students` and `@validators` to the teacher, limit mentions to 20 users and notify only readers. | Must | H-06, H-07, H-08 | A |
| F-CHAT-05 | The hub must support photos in messages (10 MB each, 4 per message, normalized, metadata removed, visible only to readers). | Must | H-28 to H-33 | A |
| F-CHAT-06 | The hub must provide search over readable channels only, with filters, paging and a rate limit. | Must | H-34 to H-38 | A, UI |
| F-CHAT-07 | The hub must give moderation tools (mute, lock, slow mode, delete with the original kept in the audit) and send automatic messages for pause, stop, extend and finalize. | Must | H-10, H-22, H-25 | A |
| F-CHAT-08 | The hub must compose an announcement from the settings diff, without leaking the final pool or ban reasons, and keep the draft if posting fails. | Must | H-19, H-20, H-21 | A, UI |

### ADM: Admin, audit and site settings {#sec:cap-adm}

Table: Capability requirements ADM: Admin, audit and site settings {#tbl:f-adm widths=11,46,9,17,17}

| ID | Requirement | Priority | Rules | Verification |
|---|---|---|---|---|
| F-ADM-01 | The hub must provide People, Entrants, Classes, Gogs, Site, Audit and Health pages that also work before the first challenge exists. | Must | P-30 | UI |
| F-ADM-02 | The hub must keep site settings (site name, sign-up open, default theme, hidden themes, nickname scripts, allowed host names, per-address limits, default verify repository) and apply them without a restart. | Must | P-11, S-02, S-12 | A |
| F-ADM-03 | The hub must write every state-changing action to an append-only audit log with actor, role, address, UTC time, object, before and after, request id and a hash chain. | Must | A-01, A-02, A-08 | A, U |
| F-ADM-04 | The hub must allow a revert of a settings change only when no later change touched the same keys, and mark irreversible actions. | Must | A-03, A-05, A-06 | A |
| F-ADM-05 | The hub must log sensitive reads (final pool views, exports, backups, diagnostics) and edits of `config.toml` outside the site. | Must | A-07, A-09, A-10 | A, F |
| F-ADM-06 | The hub must show a Health page (engine, sandbox, Gogs, disk, backups, clock, calibration) and a **Needs you** queue on the teacher's Home. | Must | O-36, O-40, T-15 | UI, A |
| F-ADM-07 | The hub must produce a diagnostics zip with no tokens, passwords, hashes, session data or images, and CSV or JSON exports of lists. | Must | O-57, A-11, O-50 | A, U |

### OPS: Install, backup and upgrade {#sec:cap-ops}

Table: Capability requirements OPS: Install, backup and upgrade {#tbl:f-ops widths=11,46,9,17,17}

| ID | Requirement | Priority | Rules | Verification |
|---|---|---|---|---|
| F-OPS-01 | The installer must run every check before the first change and stop with a clear message for a damaged copy, ARM CPU, missing administrator rights, wrong clock, low disk, a data folder on a share or RAM disk, and a port in use. | Must | O-01 to O-03, O-10 to O-12, O-16 | X |
| F-OPS-02 | The installer must be safe to run twice (repair or upgrade, data untouched) and must never disturb an existing Docker (own socket, own data root). | Must | O-07, O-14 | X |
| F-OPS-03 | The Windows installer must set up one WSL2 distribution with port forwarding, a firewall rule added with consent, a boot task and keep-alive, and the self-test must name the exact cause when WSL cannot work. Not yet run on a real Windows PC. | Must | O-04, O-05, O-06, O-21, O-26 to O-28 | W, X |
| F-OPS-04 | The services must start the engine first, start the hub with a "Sandbox down" banner when the engine is down, exit with code 3 on a configuration error without a restart loop, and allow only one hub per data folder. | Must | O-18, O-19, O-20 | F |
| F-OPS-05 | The self-test must probe memory, process, CPU and network limits and fail closed. | Must | O-08, O-54 | S |
| F-OPS-06 | The hub must make a nightly online backup (7 daily and 4 weekly kept), support an optional passphrase (AES-256-GCM, scrypt), and restore with checks (newer version refused, wrong passphrase refused, nothing changed on failure). | Must | O-39, O-40, O-41, O-42, O-43 | F, A, X |
| F-OPS-07 | The hub must upgrade from the USB folder with a backup first, transactional migrations and a rollback command, and never during an eval or the final. | Must | O-44, O-22 | X |
| F-OPS-08 | The hub must survive power loss and restarts (full sync, tmp, fsync, rename, quick check, lease recovery every 30 s) and report a corrupt database with a restore path. | Must | L-28 to L-30, O-23, O-37, O-38 | F, restart |
| F-OPS-09 | The hub must guard disk space (below 5 GB: uploads and evals stop; below 1 GB: read-only) and the engine's disk (below 5 GB cleanup, below 2 GB live evals pause). | Must | O-35, O-36 | F |
| F-OPS-10 | The hub must keep logs in a 5 × 5 MB rotation, apply retention (predictions 180 days after finalize, rejected inbox 30 days, audit and summaries forever) and offer optional HTTPS with a certificate check. | Must | O-29, O-46, O-47 | U, F, A |

### UI: Pages, themes and phones {#sec:cap-ui}

Table: Capability requirements UI: Pages, themes and phones {#tbl:f-ui widths=11,46,9,17,17}

| ID | Requirement | Priority | Rules | Verification |
|---|---|---|---|---|
| F-UI-01 | The hub must show role-specific tabs in the header and a bottom bar on phones, a challenge switcher and a right-hand chat entry (@fig:uimap). | Must | O-59, P-30 | UI |
| F-UI-02 | The hub must offer 9 themes, per-user theme, accent, density, text size and motion level saved on the server, and status colours that keep their meaning in every theme. | Must | O-52, O-53 | UI |
| F-UI-03 | The hub must load texts, fonts and themes at run time from files, fall back to shipped defaults when a key, font or theme is missing, and keep one place for every text. | Must | O-51, O-52, O-58 | UI, U |
| F-UI-04 | The hub must meet basic accessibility: keyboard labelling, focus, live regions, TP, FP and FN without colour, reduced motion and AA contrast. | Must | O-53 | UI |
| F-UI-05 | The hub must support Chrome and Edge 90+, Firefox ESR 115+ and Safari 15+, show a static page to others, and avoid sideways scroll down to 1024×768 at 150% zoom. | Must | O-32, O-33, O-59 | UI |
| F-UI-06 | The hub must work fully on plain HTTP and never use a browser function that needs HTTPS without a fallback. | Must | S-14 | UI |
| F-UI-07 | The hub must reload the page when its script version differs from the server's. | Should | O-45 | UI |
| F-UI-08 | The hub must show a useful screen when no challenge exists yet (First steps with ticks from real state, "No challenge yet" for others, no link to `/c//`). | Must | P-30 | UI |

## Behaviour rules {#sec:rules}

The behaviour rules are the detailed specification. They live in `docs/edge-cases.md`, one row per case, and this
section reproduces **every one of the 529 rules** with its exact wording. The wording below is copied from the
catalogue; only the table layout and the escaping of two characters were changed. Every rule is a **Must**.

The rules are in 19 sections. A rule ID is the section letters and a number (`C-08` is the eighth rule of section C).
Tests that cover a rule carry its ID in their name (for example `test_C08_day_boundary`).

> **Note:** Where the approved plan (`docs/plan.md`) differs from the code, this document follows the code and the rule catalogue. For example, the front end is Svelte 5 with Vite, chat messages can carry photos, backups go to `/opt/challenge-hub/backups` by default, θ is 40 by default, and rule S-06 speaks of per-eval tokens while the code serves an eval image by eval id and position under the access rule of the eval's detail page.

Words used in the rules:

- **RED** is an own fault: score 0, and the result counts in the window.
- **GREY** is not counted: it is left out of the window, the minimum evals and the tie-break, and the streak is untouched.
- **LAT** is a latency failure: the score is kept and the dot goes up by 1.
- **GT** is ground truth: the correct boxes of an image.
- **θ, β, floor** are the scoring settings (@sec:glossary).

@tbl:cov shows how many rules of each section have a test named after them. The sections follow, one table each:
@sec:rules-p, @sec:rules-g, @sec:rules-c, @sec:rules-e, @sec:rules-gr, @sec:rules-s, @sec:rules-l, @sec:rules-i,
@sec:rules-r, @sec:rules-m, @sec:rules-w, @sec:rules-t, @sec:rules-b, @sec:rules-f, @sec:rules-d, @sec:rules-v,
@sec:rules-h, @sec:rules-a and @sec:rules-o.

### P: Accounts {#sec:rules-p}

Section P of the rule catalogue has 31 rules. Each row gives the rule ID, the case, the rule and how it is verified (@tbl:rules-p).

Table: Rules P: Accounts {#tbl:rules-p widths=9,20,48,23}

| ID | Case | Rule | Verification |
|---|---|---|---|
| P-01 | First start | The setup code from the console or `data/SETUP_CODE.txt` creates the first teacher, then the code is deleted. Any later setup gets 409. | A (2 parallel → 1 teacher) · named in: api |
| P-02 | Wrong setup code | 403. After 10 tries in 15 min: 429. | A · named in: api |
| P-03 | Extra teachers | Created only by a teacher (re-entering their password) or the CLI. A sign-up asking for the teacher role is saved as student. | A · named in: api |
| P-04 | Last teacher | Cannot be demoted, disabled or removed, and cannot do it to themself. | A · named in: api |
| P-05 | Teacher forgets password | Another teacher resets it, or `cli.py reset-teacher` prints a temporary password, sets must-change and ends all sessions. | U · named in: api |
| P-06 | Student forgets password | Teacher reset: a 12-character temporary password shown once, must-change, sessions ended, audited. | A · named in: api |
| P-07 | Password rules | 8–200 characters, NFC, never trimmed. Not common, and must not contain the username or nickname. | U · named in: api |
| P-08 | Login name | ASCII, 3–32 characters, unique ignoring case. Pre-filled with the Gogs name. | U · named in: api |
| P-09 | Real name | 1–60 characters, any script. Control, bidi and zero-width characters are rejected. | U · named in: api |
| P-10 | Nickname | 2–20 characters, unique after NFKC plus a confusable check. No `@`, `#`, spaces or emoji. Reserved names are blocked. | U · named in: api |
| P-11 | Glyphs missing from the bundled fonts | Nickname scripts are limited to those the installed fonts cover. Latin is bundled; the teacher can add a font to allow more scripts. | U · named in: api |
| P-12 | Year and class | Picked from teacher lists. Stored as a cohort, so moving up a grade needs no edits. | A · named in: api |
| P-13 | Avatar type | PNG, JPEG, WebP or GIF; ≤ 5 MB and 25 MP; type from magic bytes. SVG, HEIC and TIFF are refused. | U · named in: api |
| P-14 | Avatar processing | EXIF rotation applied, converted to sRGB, first frame only, 256² WebP, metadata stripped, random file name. | U · named in: api |
| P-15 | No avatar, or a rude one | Initials are used. A teacher reset of an avatar is audited and the student notified. | A · named in: api |
| P-16 | Duplicate sign-up | The Gogs user is already on an account: refused. Teacher sees a "possible duplicate" chip. | A · named in: api |
| P-17 | Sign-up spam or closed | Rate limit: 20 sign-ups per computer address per hour (200 for the whole hub when per-address limits are off); at most 200 pending. The refusal says to wait an hour (`too_many_signups`, not the 15-minute sign-in text). When the per-address limit refuses someone, the teacher's Needs you shows it for an hour with a link to Admin › Site (a class behind one address). "Sign-up is closed." | A · named in: api |
| P-18 | Pending user | Limited session (status, edit, verify, logout). Everything else: 403. | A · named in: api |
| P-19 | Rejected | A reason is shown. The student can edit and re-apply up to 3 times. | A · named in: api |
| P-20 | Stale pending or rejected | Deleted after 30 days; the nickname is freed. | U · named in: api |
| P-21 | Disabled | Sessions killed. Skipped in evals (grey "disabled"). Hidden from the student board. | E · named in: api |
| P-22 | Sessions | Only the hash is stored. 2 h idle timeout, or 14 days with "Remember me" (default off). Several devices allowed. "Sign out other devices." | A · named in: api |
| P-23 | Role changes while signed in | The user row is read on every request. The UI reloads on 403. | E · named in: api |
| P-24 | Student → validator | Teacher only. Not while the student has an Open or Paused entry. Past entries keep their role. | A · named in: api |
| P-25 | Validator → student | Cannot join challenges they had validator access to. | A · named in: api |
| P-26 | Demote a teacher | Password re-entry, audited. P-04 still applies. | A · named in: api |
| P-27 | Remove a user | Anonymized as "Removed user #id": history kept, login blocked, open entries withdrawn first. | A · named in: api |
| P-28 | Removed user in finalized results | Frozen under the anonymous name. Teacher is asked to export CSV first. | A · named in: api |
| P-29 | Self-edit | Nickname once per 7 days, avatar and password. Other fields: teacher or re-verify. | A · named in: api |
| P-30 | No challenge yet (fresh install) | Admin pages also work at `/admin/…` (people, classes, Gogs, site, health, audit). Challenge tabs open the challenge list; Control opens the new-challenge wizard; no TV button. Teacher Home shows First steps (Gogs, sandbox, classes, first challenge, images — a labelled zip needs the challenge's classes) with ticks from the real state; students and validators see "No challenge yet". No link may point at `/c//`. The Audit page asks for no challenge when the address has none (no failed request; "This challenge only" is hidden). | UI · named in: ui |
| P-31 | Gogs address typed at sign-up | The Gogs profile address a student typed when signing up is already in the "Gogs profile address" field of the pending page and of Account (also when the session arrives after the page appears). An empty field is filled once; whatever the person types is never overwritten. | UI · named in: ui |

### G: Gogs ownership and repos {#sec:rules-g}

Section G of the rule catalogue has 33 rules. Each row gives the rule ID, the case, the rule and how it is verified (@tbl:rules-g).

Table: Rules G: Gogs ownership and repos {#tbl:rules-g widths=9,20,48,23}

| ID | Case | Rule | Verification |
|---|---|---|---|
| G-01 | URL formats | Bare name, http(s), port, `.git`, `/src/…`, trailing slashes and spaces all accepted. The host must be the configured host or an alias. | U · named in: unit |
| G-02 | Letter case | Resolved through the API; the canonical name and numeric uid are stored. | U · named in: e2e |
| G-03 | User not found | "No Gogs user 'x'." | E · named in: e2e |
| G-04 | Org entered in individual mode | "That is an organization. Enter your own account." | E · named in: e2e |
| G-05 | uid linked to another account | Refused. The teacher can unlink. | A · named in: api |
| G-06 | Code format | `CHUB-XXXX-XXXX`, tied to (hub entity, Gogs id), valid 7 days, a new code cancels the old one. Case, whitespace, BOM and CRLF are ignored. | U · named in: unit |
| G-07 | Wrong or replaced code | The message shows the current code. | E · named in: e2e |
| G-08 | Expired code | A new code is issued. | U · named in: e2e |
| G-09 | `.verify` in the wrong place | The message names the branch and path checked, and lists near misses (`verify`, `.verify.txt`, a subfolder, another branch). | E · named in: e2e |
| G-10 | 404 | "Wrong name, deleted, or private without challenge-bot as Read." | E · named in: e2e |
| G-11 | Code placed by a collaborator | Individual mode: repo owner id must equal the claimed uid. | E · named in: e2e |
| G-12 | Verify spam | 1 check per 10 s and 30 per hour. | A · named in: api |
| G-13 | Rename | Ids are compared. A new name is accepted only if the id matches. | E · named in: e2e |
| G-14 | Account deleted and name re-used | uid mismatch: link broken, commits blocked, teacher alert. Snapshots are not affected. | E · named in: e2e |
| G-15 | Repo transferred | Owner id changed: blocked. | E · named in: e2e |
| G-16 | Repo deleted or recreated | Deleted: commits blocked, the snapshot keeps running. Recreated: new id, "Re-link?". first-seen stays with the old id. | E · named in: e2e |
| G-17 | Empty repo | "Push miner.py and an .onnx first." | E · named in: e2e |
| G-18 | Default branch | The repo's `default_branch` is used (Gogs uses `master`). Branches are listed with their heads. | E · named in: e2e |
| G-19 | Fork or mirror | Fork: allowed, with a teacher flag. Mirror: rejected. | E · named in: e2e |
| G-20 | Wrong owner type | Individual mode needs a user repo. Group mode needs an org repo, unless "allow leader repo" is on. | E · named in: e2e |
| G-21 | Visibility at commit | Private mode with a public repo: warning. Public mode with a private repo: blocked. | E · named in: api, e2e |
| G-22 | Visibility flips mid-challenge | Detected by the poll. Teacher flag. In public mode a private repo blocks commits; the snapshot keeps running. | E · named in: e2e |
| G-23 | Bot removed as collaborator | "No access". Commits blocked. The snapshot keeps running. | E · named in: e2e |
| G-24 | Gogs down or slow | Connect 3 s, read 20 s. One retry, then back off from 1 to 15 min. Banner: "Gogs unreachable — commits paused, evals continue". | U · named in: e2e, unit |
| G-25 | Token rejected (401) | All Gogs jobs stop, with a teacher banner. | U · named in: api, e2e, unit |
| G-26 | Bot disabled, or git over HTTP off | Banner. Selftest checks both. | U · named in: e2e, unit |
| G-27 | Token secrecy | Stored 0600. The UI shows only "…ab12". Never in URLs or logs. Errors are redacted. | U · named in: e2e, unit |
| G-28 | API load | One branches call per repo every 5 min, with jitter, at most 4 at once. Fetch only on change. | E · named in: e2e |
| G-29 | Huge history | Shallow fetch, aborted at 3× the cap. | U · named in: e2e, unit |
| G-30 | Proxy returns 413 on push | Student guide, teacher zip upload, IT request. | doc · no test is named by this ID |
| G-31 | Gogs reinstalled and ids reset | If more than 20% of ids mismatch, nobody is auto-blocked. A "Re-link all" wizard appears instead. | U · named in: api |
| G-32 | Git dates | Shown only, never used. | U · named in: e2e |
| G-33 | Gogs host or IP changes | Base URL plus aliases in settings. All links are re-checked. | A · named in: unit |

### C: Commit flow {#sec:rules-c}

Section C of the rule catalogue has 41 rules. Each row gives the rule ID, the case, the rule and how it is verified (@tbl:rules-c).

Table: Rules C: Commit flow {#tbl:rules-c widths=9,20,48,23}

| ID | Case | Rule | Verification |
|---|---|---|---|
| C-01 | Preconditions | Allowed only if: right role (student, or the leader in group mode), active, enrolled, not banned, verified, and Open (or Paused with commits allowed). Each failure has its own message. | A matrix · named in: api |
| C-02 | SHA input | Branch head, or ≥ 7 hex characters. An ambiguous prefix is refused. The SHA must be reachable from a branch. | U · named in: e2e |
| C-03 | Push between preview and confirm | The SHA that was shown is used. | E · named in: api |
| C-04 | Double click or two tabs | Idempotency key, plus one commit in flight per entrant. | A · named in: api |
| C-05 | Same SHA as the active one | No change, not counted. | A · named in: api |
| C-06 | New SHA, same files | Counted. The streak and first-seen stay (identity is the content hash). | U · named in: unit |
| C-07 | Roll back to an older SHA | Allowed. An old snapshot can be re-activated from history without Gogs. Counted. | E · named in: api |
| C-08 | Daily limit | Counts activations per local date in the site time zone, with a countdown to the reset. Failed commits, no-ops and teacher uploads are not counted. | U (23:59:59 vs 00:00) · named in: api |
| C-09 | Failure spam | 60 s cooldown after a failure, at most 20 failures per day. | A · named in: api |
| C-10 | Commit during an eval | The eval roster is frozen at its start: "Active from Eval #32". | E · named in: api |
| C-11 | Commit job running when an eval starts | The previous active model is used. | E · named in: api |
| C-12 | Commit while paused | Per the teacher setting. | A · named in: api |
| C-13 | Draft, Ended or Finalized | Refused with the state and time. | A · named in: api |
| C-14 | Commit just before the end | Request time (UTC) decides. The final waits up to 2 min for the fetch. | E (fake clock) · named in: api |
| C-15 | Re-open after an early stop | Commits allowed again. The early final is superseded. | E · named in: api |
| C-16 | Ban during a commit | The job is cancelled and the active commit withdrawn. | A · named in: api |
| C-17 | Owner changes during the fetch | Owner id checked before and after; a mismatch aborts. | E · named in: e2e |
| C-18 | miner.py missing or misnamed | The message shows what was found. | U · named in: unit |
| C-19 | No .onnx | "Add at least one .onnx." | U · named in: unit |
| C-20 | Other .py files | "All code must be in miner.py (found utils.py)." | U · named in: unit |
| C-21 | Banned extension, `__pycache__`, ONNX external data | Path named; "export the weights inside one .onnx". | U · named in: e2e, unit |
| C-22 | Extension-less files | Known dotfiles, LICENSE and README are ignored. Others are rejected. A repo made with Gogs "Initialize" passes. | U · named in: unit |
| C-23 | Symlink or submodule | Rejected, with the path. | U · named in: e2e, unit |
| C-24 | LFS | "Git LFS isn't supported — push the real file." | U · named in: unit |
| C-25 | Size and shape | 50 MB per file and in total, ≤ 200 files, depth ≤ 4, path ≤ 200 bytes. | U · named in: unit |
| C-26 | Bad names | `.git`, `..`, `\`, control characters, `<>:"\|?*`, CON/aux, trailing dot or space, non-UTF-8, and case or NFC clashes are rejected. | U · named in: unit |
| C-27 | Empty files | Empty miner.py or .onnx: error. Empty README: fine. | U · named in: unit |
| C-28 | Encoding | UTF-8 (BOM and CRLF fine), ≤ 256 KB. | U · named in: unit |
| C-29 | Syntax error | Line number shown. RecursionError and MemoryError are caught. | U · named in: unit |
| C-30 | Wrong contract | Warning from the static check; the load test decides. | U · named in: unit |
| C-31 | Missing package | "import_error: ultralytics isn't available — use onnxruntime". | E · named in: api |
| C-32 | Bidi or invisible characters | Shown visibly in the validator code view. | U · named in: unit |
| C-33 | Load test | init + 2 sample images. On failure: rejected, not counted, active model unchanged. | E · named in: api |
| C-34 | Fetch fails half-way | Temp folder, hash check, one final transaction. "Try again." Not counted. | U · named in: unit |
| C-35 | Missed polls, or Gogs down | first-seen = the poll that first saw it. Gaps are logged. A same-poll tie goes to the teacher. | U · named in: e2e |
| C-36 | Several pushes between polls, other branches | Every new commit (old..new) on **all** branches is walked and its blobs recorded. | U · named in: e2e |
| C-37 | Force-push | first-seen rows are kept. SHAs that disappear are marked "gone". | U · named in: e2e |
| C-38 | SHA first seen in another entrant's repo | Allowed, with a teacher flag. | E · named in: api |
| C-39 | Teacher zip upload | Reason required. Zip checks: zip-slip, symlinks, bomb, single top folder stripped, `__MACOSX` ignored. Then the same file checks. Source `teacher_upload`, not counted, first-seen = upload time, entrant notified. | U · named in: unit |
| C-40 | Invalidate a commit | Reason required. The model becomes inactive. Its evals are flagged, and the teacher chooses "0" or "exclude". | A · named in: api |
| C-41 | Active model invariant | At most 1 active commit per entrant (partial unique index). Roster frozen per eval. The final uses the model active at the end. | U · named in: api |

### E: Enrollment and several challenges {#sec:rules-e}

Section E of the rule catalogue has 11 rules. Each row gives the rule ID, the case, the rule and how it is verified (@tbl:rules-e).

Table: Rules E: Enrollment and several challenges {#tbl:rules-e widths=9,20,48,23}

| ID | Case | Rule | Verification |
|---|---|---|---|
| E-01 | Join | A Join button that shows the rules. Needs active + verified + matching filter + joining open. | A · named in: api |
| E-02 | Filter mismatch | "This challenge is for Year …, class …". | A · named in: api |
| E-03 | Joining closed | Refused. The teacher can add by hand. | A · named in: api |
| E-04 | Late join | Allowed. Banner: "N evals left; K needed". | E · named in: api |
| E-05 | Filter changed after students joined | Members stay. The teacher sees who no longer matches. | A · named in: api |
| E-06 | Leave | Before the first commit only; after that, the teacher. | A · named in: api |
| E-07 | Several challenges | Repo link, limits, active model and ban are all per challenge. | A · named in: api |
| E-08 | Repo name changed mid-challenge | Links are kept by id. The new name applies only to new joiners. | A · named in: api |
| E-09 | Validator commits | 403, and the button is hidden. | A · named in: api |
| E-10 | Teacher test entry | Never ranked, hidden from students, ignored for first-seen. | A · named in: api |
| E-11 | Ban | Per challenge. Hidden from students; the teacher sees "banned". | A · named in: api |

### GR: Group mode {#sec:rules-gr}

Section GR of the rule catalogue has 30 rules. Each row gives the rule ID, the case, the rule and how it is verified (@tbl:rules-gr).

Table: Rules GR: Group mode {#tbl:rules-gr widths=9,20,48,23}

| ID | Case | Rule | Verification |
|---|---|---|---|
| GR-01 | Change the entry mode after open | Forbidden. "Duplicate the challenge to change the mode." | A · named in: api |
| GR-02 | Student in two groups in one challenge | Forbidden (unique index). Invites to someone already in a group are refused. | A · named in: api |
| GR-03 | Group size outside min/max | Cannot be approved or opened. A group that drops below the minimum mid-challenge shows a teacher warning; it is not auto-removed. | A · named in: api |
| GR-04 | Group-mode challenge opens with ungrouped students | Listed for the teacher. They cannot commit: "Ask the teacher to place you in a group." | A · named in: api |
| GR-05 | Auto-balance | Seeded and repeatable. Balances size, class and year. A preview comes before saving. Existing groups are locked unless "rebuild". | U · named in: api |
| GR-06 | CSV import | Columns group, login and leader. Unknown login, duplicate member or no leader → row error report, all-or-nothing. | U · named in: api |
| GR-07 | Student proposal | Proposer becomes leader. Invites expire in 7 days. Pending until the teacher approves, and only if proposals are on. | A · named in: api |
| GR-08 | Proposal rejected | A reason is shown. Members return to ungrouped. | A · named in: api |
| GR-09 | Group name and avatar | Same rules as nicknames and avatars (P-10, P-13). Unique within the challenge. | U · named in: api |
| GR-10 | Leader hands over | Only to a current member. The teacher is notified. Audited. | A · named in: api |
| GR-11 | Leader leaves, is removed or disabled | Commits blocked until the teacher picks a new leader. Members are notified. The active model keeps running. | E · named in: api |
| GR-12 | Member presses Commit | 403 "Only the group leader can commit." The button shows the leader's name. | A · named in: api |
| GR-13 | Member moved to another group mid-challenge | Teacher only, audited. Membership periods are kept. Past results stay with the old group. The export shows both periods. | A · named in: api |
| GR-14 | Last member leaves | The group is frozen: no evals, hidden from the board, history kept. | E · named in: api |
| GR-15 | Two groups merge or split mid-challenge | Not supported. The teacher creates a new group (history separate), and both old groups are frozen. | A · named in: api |
| GR-16 | Org not found, or a user entered as the org | "That is a user account. Enter the group's organization." | E · named in: e2e |
| GR-17 | Org verification | `.verify` in the org repo on the default branch; the repo owner id must equal the org id. | E · named in: e2e |
| GR-18 | Org renamed, deleted or recreated | By id, as G-13…G-16. | E · named in: e2e |
| GR-19 | Org already linked to another group in the same challenge | Refused. Other challenges are allowed. | A · named in: api |
| GR-20 | Org has members who are not in the hub group (public memberships only) | Info chip for the teacher. No block. | E · named in: e2e |
| GR-21 | Org creation disabled by IT | Banner with the IT request export. Optional "leader repo" fallback, with a teacher toggle and an audit entry. | E · named in: e2e |
| GR-22 | Private mode on an org repo | challenge-bot as Read collaborator or a read team, with access checked. Error messages explain both ways. | E · named in: e2e |
| GR-23 | Shared daily commit limit | Counted per group. | U · named in: api |
| GR-24 | Group channel | Created at approval. Members and teacher; validators by setting. Moved members lose access, and their messages stay. | A · named in: api |
| GR-25 | Per-member adjustment | Teacher only, in final review. Range −100..+100 points, a note is required. Audited. Shown only to that member and the teacher. | A · named in: api |
| GR-26 | Member in a group and also a validator | Forbidden (validators cannot enter). | A · named in: api |
| GR-27 | Grade export | Group, members with join/leave periods, group final, adjustment and final grade. UTF-8 BOM, formula-injection safe. | U · named in: api |
| GR-28 | Copying between groups | Same tie-break rules, with the group as the entrant. | E · named in: api |
| GR-29 | Student in a group in challenge A and individual in challenge B | Allowed. Everything is per challenge. | A · named in: api |
| GR-30 | Group IDOR | Members, teacher and validators see group data. Others get 404. Leader-only actions are checked on the server. | A · named in: api |

### S: Web security {#sec:rules-s}

Section S of the rule catalogue has 14 rules. Each row gives the rule ID, the case, the rule and how it is verified (@tbl:rules-s).

Table: Rules S: Web security {#tbl:rules-s widths=9,20,48,23}

| ID | Case | Rule | Verification |
|---|---|---|---|
| S-01 | Brute force | 5 per 15 min per account+IP and 50 per account. Unknown users take the same time. | A · named in: api |
| S-02 | Windows portproxy gives one IP for everyone | Detected by selftest. Per-account limits only. | W · named in: api, bundle |
| S-03 | CSRF | Header `X-CHUB: 1` on every non-GET. SameSite=Lax. No GET changes state. | A · named in: api |
| S-04 | Session fixation | New token at login, password change and role change. Cookie only. | A · named in: api |
| S-05 | IDOR | Every read is checked; a denied read returns **404**. Full matrix: own and others' evals, finals before finalize, code, flags, group data. | A · named in: api |
| S-06 | Image addressing | Per-eval tokens. Final images are never addressable by students. | A · named in: api |
| S-07 | Role escalation | role, status and gogs_uid can never be written by users. | A · named in: api |
| S-08 | Mass assignment | Field allow-lists; unknown keys get 400. | A · named in: api |
| S-09 | File serving | Hashed names, fixed Content-Type, nosniff, downloads as attachments, no user-supplied paths. | A · named in: api |
| S-10 | User-controlled text | Escaped everywhere. Commit messages cut at 200 characters. | E · named in: api |
| S-11 | Clickjacking | `X-Frame-Options: DENY`, CSP `frame-ancestors 'none'`. | A · named in: api |
| S-12 | DNS rebinding | Host header allow-list. | A · named in: api |
| S-13 | Sensitive teacher actions | Password re-entry. | A · named in: api |
| S-14 | HTTP on the LAN | Documented. Optional HTTPS drop-in with a cert check. The site works fully on plain HTTP: browser functions that need HTTPS (`crypto.randomUUID`, the clipboard API, Web Locks) are never used without a fallback. | doc, UI · named in: ui |

### L: Lifecycle and scheduler {#sec:rules-l}

Section L of the rule catalogue has 42 rules. Each row gives the rule ID, the case, the rule and how it is verified (@tbl:rules-l).

Table: Rules L: Lifecycle and scheduler {#tbl:rules-l widths=9,20,48,23}

| ID | Case | Rule | Verification |
|---|---|---|---|
| L-01 | Open with small pools | Blocked unless: live ≥ N reviewed images, final ≥ 1 image, at least 1 class with GT, sandbox selftest passing, and groups valid in group mode. Warnings for: live < 5N, final < 150, no calibration. | U · named in: api |
| L-02 | Start time in the past | Opens now. Slots at `start+kX`; missed slots are never run. | fake clock · named in: api, unit |
| L-03 | End ≤ start, or end ≤ now | Rejected. | U · named in: api |
| L-04 | End before anyone can reach the minimum | Warning: "max possible evals = m". | U · named in: unit |
| L-05 | Edit start after open | Forbidden. The end must stay later than now + X. | A · named in: api |
| L-06 | Pause during an eval | The eval finishes and counts. No new evals. | E · named in: api |
| L-07 | Commits while paused | Per setting. Preflight always works. | A · named in: api |
| L-08 | Resume | Next slot at resume + X; no burst. "Extend on pause" adds the paused time. | fake clock · named in: unit |
| L-09 | Pause or resume after end | 409. | A · named in: api |
| L-10 | Stop now during an eval | End := now, commits freeze, the running eval finishes, then the final runs. | E · named in: api |
| L-11 | End time reached during an eval | Same as L-10. No eval starts at or after the end. | fake clock · named in: api |
| L-12 | Extend while open | New end must be later than now. The announcement opens. | A · named in: api |
| L-13 | Extend after end, before finalize | Re-open. The final is marked superseded. | E · named in: api |
| L-14 | Re-open after finalize | Un-finalize with typed confirmation. Ranking withdrawn. Warning: the revealed final pool is burned. | E · named in: api |
| L-15 | Edit N, X or eval hours | Future only. The chart marks the change. | U · named in: unit |
| L-16 | Edit K, minimum or Z | Window recomputed at once. | U · named in: api |
| L-17 | Edit weights, θ, β or floor | `after` recomputed from stored pillars, atomically by config version. | U · named in: api |
| L-18 | Change preset | Re-score job from stored predictions. The board shows "recomputing". | U · named in: api |
| L-19 | Edit latency limit or percentile | Future only. "Re-judge latency" recomputes from stored times. | U · named in: api |
| L-20 | Edit cores or memory | Future only. Forces calibration, with a warning. | E · named in: api |
| L-21 | Run eval now while one is running | Refused. | A · named in: api |
| L-22 | Run eval now | A normal counted eval. An overlapping slot is skipped as busy. | E · named in: api |
| L-23 | Skip next | Toggles one slot; logged `skipped(teacher)`. | A · named in: api |
| L-24 | Eval hours | Overnight windows and weekday masks work. The countdown shows the next allowed slot. | U · named in: unit |
| L-25 | DST and time zones | Stored in UTC; site TZ uses tzdata. A missing local time runs at the next valid one; a repeated hour is deduplicated by slot key. | U · named in: unit |
| L-26 | Clock jumps forward | No catch-up. At most one eval. Banner and audit. | fake clock · named in: api, unit |
| L-27 | Clock jumps backward | Eval numbers only go up. Unique `(challenge, slot_utc)`. | fake clock · named in: unit |
| L-28 | Server down across the end | On boot: ended at `end_time`, then the final runs. | restart · named in: api |
| L-29 | Restart mid-eval | Resume on the same images if before the deadline; otherwise GREY "server restart". Checked at start AND every 30 s while running (a fast restart happens while the dead worker's lease is still valid). | restart, F · named in: api, fault |
| L-30 | Power loss | WAL survives. Orphan containers (label `chub.run`) killed. Leases expire. | kill -9 · named in: api |
| L-31 | Several challenges open | Shared slots, no shared cores. When cores are busy, waiting runs get them strictly in order final > live > quick check > commit check > audit re-run / pre-label > repo check (a smaller lower-ranked run never jumps ahead); same rank first come, first served. | E · named in: api, unit |
| L-32 | No active models at a slot | `skipped(no models)`, no usage counted. | U · named in: api |
| L-33 | Two teachers edit at once | Row version check; the second gets "changed, reload". | A · named in: api |
| L-34 | Back to draft | Only with zero commits. | A · named in: api |
| L-35 | Switch private ↔ public mid-challenge | Tie-break recomputed. Going public re-checks visibility. | E · named in: api |
| L-36 | Auto-split on a challenge that is not draft or scheduled | Refused (`not_draft`, 409). The pools of an open challenge only change by hand. | A · named in: api |
| L-37 | Auto-split and near-duplicate clusters | A cluster moves as one unit into one pool; it is never split (D-14, I-12). Mates already in a pool of this challenge pull the new cluster into that same pool. | A · named in: api |
| L-38 | Auto-split and final eligibility | Used, revealed, demoted and validator-source images (I-07, V-09) never go to final, and their cluster stays out of final too. Unreviewed images and contributor conflicts (V-08) are skipped with a reason. | A · named in: api |
| L-39 | Auto-split sizes | Sample = 10 (at most a quarter of all images), final ≈ 1/3 of all images, live = the rest; live always keeps at least one image, every class stays in live, and in final when two clusters hold it. | A · named in: api |
| L-40 | Auto-split twice with the same ids | The same ids give the same split (seeded by the challenge). | A · named in: api |
| L-41 | Auto-split with images already in a pool | They stay where they are, are reported as `already_in_pool`, and count toward the sample and final targets. | A · named in: api |
| L-42 | Split automatically from the image library | Images › select reviewed photos › Send to › a draft or scheduled challenge › **Split automatically**: the auto-split of L-36…L-41 (for photos added after the wizard, e.g. a labelled zip). Not offered for an open challenge (L-36). The toast gives the counts and how many were skipped. | UI · named in: ui |

### I: Eval images {#sec:rules-i}

Section I of the rule catalogue has 18 rules. Each row gives the rule ID, the case, the rule and how it is verified (@tbl:rules-i).

Table: Rules I: Eval images {#tbl:rules-i widths=9,20,48,23}

| ID | Case | Rule | Verification |
|---|---|---|---|
| I-01 | Pool smaller than N | Uses all if ≥ max(10, N/2), and the card shows "n/N". Otherwise `skipped(pool small)` plus an alert. | U · named in: api |
| I-02 | Images added | Usable from the next eval. Least-used first. | U · named in: api |
| I-03 | Image removed | Past evals keep it (stored by hash, kept while referenced). | U · named in: api |
| I-04 | Relabelled | Future evals only. Past evals change only on re-score. | U · named in: api |
| I-05 | Label edited during a running eval | The eval uses its frozen versions. | race · named in: api |
| I-06 | Image un-reviewed | Leaves the usable set. | U · named in: api |
| I-07 | Live → final | Forbidden if the image was ever used or revealed. Final → live is allowed and is one-way. | A · named in: api |
| I-08 | Negative images | The pool's ratio is kept, and at least 1 positive is included. | U · named in: api |
| I-09 | Sample with no GT | GREY for everyone. | U · named in: api |
| I-10 | Class missing from a sample | Left out of mAP ("–"). Predictions for it count as FP. | parity · named in: unit |
| I-11 | Duplicates | Exact copies merged. Near-duplicates never in the same eval. | U · named in: api |
| I-12 | Same image in live and final | Exact copy blocked. Near-duplicate: warning with a side-by-side view. | U · named in: api |
| I-13 | Deterministic re-score | Ids, order, label versions, seed, predictions and config are stored, so the result is identical. | U · named in: api |
| I-14 | Seed | HMAC(secret, eval number). Stored; students cannot predict it. | U · named in: api |
| I-15 | Image order | One seeded order per eval, the same for everyone. | U · named in: api |
| I-16 | Usage counter | Counts only evals that end done or partial. | U · named in: api |
| I-17 | Class list after open | Frozen. | A · named in: api |
| I-18 | Bad GT boxes | Blocked at review. Clipped or dropped at freeze, and logged. | U · named in: api |

### R: Sandbox run outcomes {#sec:rules-r}

Section R of the rule catalogue has 34 rules. Each row gives the rule ID, the case, the rule and how it is verified (@tbl:rules-r).

Table: Rules R: Sandbox run outcomes {#tbl:rules-r widths=9,20,48,23}

| ID | Case | Rule | Verification |
|---|---|---|---|
| R-01 | Engine down, create fails, image missing | GREY "server". One retry. Alert. | fault · named in: escape, unit |
| R-02 | Snapshot missing or hash mismatch | GREY "server", with an alert. | U · named in: unit |
| R-03 | Bug in hub scoring | GREY "scoring error". Predictions kept so a re-score fixes it. | U · named in: api |
| R-04 | Import or syntax error | RED "import error". Traceback shown for live evals only. | S · named in: escape, unit |
| R-05 | `Miner()` raises | RED "init error". | S · named in: escape, unit |
| R-06 | Init timeout | RED. If ≥ 50% of the eval timed out on init, those become GREY. | S · named in: escape, unit |
| R-07 | Out of memory | RED "out of memory (X MB)". | S · named in: escape |
| R-08 | Crash on image k | RED "crash at image k/N". Partial boxes shown, not scored. | S · named in: api, escape, unit |
| R-09 | Hang past the per-image timeout (3× during warm-up) | RED + LAT. | S · named in: escape, unit |
| R-10 | p90 > 2× limit after 20 images | Only while images are still left (the stop saves time; on the last image the normal latency gate decides, score kept). RED "too slow, stopped" + LAT. If the hub PC was busy during the run (the R-31 echo check), GREY "server busy" instead: never the student's fault. | S, A · named in: api, unit |
| R-11 | Wrong frame count or frame id | RED "bad output". | S · named in: unit |
| R-12 | Wrong types or missing keys | RED "bad output: <path>". | S · named in: unit |
| R-13 | NaN or inf | Box dropped and counted. Not RED. | U · named in: unit |
| R-14 | Coordinates outside the image | Clipped. Zero area after clipping: dropped. | U · named in: unit |
| R-15 | Swapped coordinates | Dropped. Preflight warns. | U · named in: unit |
| R-16 | `cls_id` 1.0 / 1.5 / string / bool / out of range | 1.0 → 1; the rest dropped as "bad class". | U · named in: unit |
| R-17 | conf missing / NaN / >1 / negative | Missing → 1.0 (SN44) with a preflight warning. NaN: dropped. Other finite values kept. | U · named in: unit |
| R-18 | Too many boxes | Top `max_boxes` by conf kept; "truncated" counted. | U · named in: unit |
| R-19 | Empty output | Valid and scored (FP = 100, so θ guards against it). | U · named in: unit |
| R-20 | Polygons, keypoints, extra keys | Ignored. | U · named in: unit |
| R-21 | Prints to stdout | fd1 → fd2; the protocol stays safe. | S · named in: escape, unit |
| R-22 | Writes to the protocol fd | RED "protocol corrupted". | escape · named in: escape |
| R-23 | Huge stderr | Head and tail kept, 64 KB total, "truncated". | S · named in: escape, unit |
| R-24 | Fork bomb | Pids limit, then RED. Killed at the deadline. | escape · named in: escape |
| R-25 | Exits early | RED "exited before image k". | S · named in: escape, unit |
| R-26 | Nondeterministic output | No effect on the eval. Flagged by the audit re-run. | audit · named in: escape |
| R-27 | Slow first images | 3 warm-up images excluded from latency. | S · named in: api |
| R-28 | Model needs a fixed input size | Any crash is RED, with the hint "inputs are any size ≤ 1920". | kit · no test is named by this ID |
| R-29 | Grayscale or huge images | Never sent (normalized at upload). | U · named in: api |
| R-30 | Thread oversubscription | Thread env vars match the cores; cpuset contains the damage. | perf · named in: escape, unit |
| R-31 | Host busy (echo p95 > baseline + 5 ms) | Score kept. Latency "not measured" (grey dot). | load · named in: api |
| R-32 | Every model fails on the same image | GREY for everyone "image problem", with an alert. | U · named in: api |
| R-33 | Commit during an eval | The frozen roster is used. | race · named in: api |
| R-34 | Memory leak or `/tmp` full | RED, labelled out of memory or crash. | S · named in: escape |

### M: Scoring math {#sec:rules-m}

Section M of the rule catalogue has 16 rules. Each row gives the rule ID, the case, the rule and how it is verified (@tbl:rules-m).

Table: Rules M: Scoring math {#tbl:rules-m widths=9,20,48,23}

| ID | Case | Rule | Verification |
|---|---|---|---|
| M-01 | 0 GT and 0 predictions on an image | Adds nothing to mAP, FP, precision, recall. Exception kept from SN44: the F1 pillar scores such an image 1.0 (and one-sided images 0). | parity · named in: unit |
| M-02 | GT but no predictions for a class | AP = 0, included. | parity · named in: unit |
| M-03 | Predictions but no GT for a class | Left out of mAP. Counted as FP. | parity · named in: unit |
| M-04 | FP pillar | FPPI = FP ÷ images (adaptive IoU). FP = `100·max(0, 1−FPPI/10)`. | U · named in: unit |
| M-05 | Precision or recall undefined | 0, shown as "–" with a tooltip. | U · named in: unit |
| M-06 | Empty model | raw = w_FP·100. Calibration runs a built-in empty model, and θ below its score is blocked. | U · named in: api, unit |
| M-07 | θ ≥ raw | after = 0, e.g. "62.10 → 0.00". | U · named in: unit |
| M-08 | Floor | `after = β·max(max(raw−θ,0), floor)`, default 0. | U · named in: unit |
| M-09 | Weights | Must sum to 1. | U · named in: api, unit |
| M-10 | Sort ties | (−conf, image index, box index). | U · named in: unit |
| M-11 | Equal-IoU match | Lowest GT index wins. Adaptive IoU anchors clamped. | U · named in: unit |
| M-12 | COCO preset | Exact pycocotools. If every class is left out: GREY. | parity · named in: unit |
| M-13 | Rounding | float64 stored, 2 decimals shown. Ranks on full precision. "≈" with 4 decimals on hover. | UI · named in: unit |
| M-14 | θ changed mid-challenge | Recompute, including tie-break and gold borders. | U · named in: api |
| M-15 | Bootstrap | B = 1000, fixed seed, hidden below 30 images. Overlapping intervals show "statistically tied". | U · named in: unit |
| M-16 | Latency in the score | Gate only (as SN44). | — · no test is named by this ID |

### W: Window and ranking {#sec:rules-w}

Section W of the rule catalogue has 17 rules. Each row gives the rule ID, the case, the rule and how it is verified (@tbl:rules-w).

Table: Rules W: Window and ranking {#tbl:rules-w widths=9,20,48,23}

| ID | Case | Rule | Verification |
|---|---|---|---|
| W-01 | Fewer than K evals | Provisional = mean so far. Official "–" below the minimum. | U · named in: api, unit |
| W-02 | Minimum > K | Save blocked. | U · named in: api, unit |
| W-03 | Drop Z with few evals | Drop `min(Z, max(0, count−min))`. | U · named in: unit |
| W-04 | GREY evals | Skipped; the window reaches further back. Not counted toward the minimum. | U · named in: unit |
| W-05 | New commit | Window not reset (as SN44). Dotted line on the chart. | U · named in: unit |
| W-06 | "Last D hours" mode | Evals that started within D hours. | U · named in: unit |
| W-07 | Equal scores | Shared rank (1, 1, 3). Display order by first-seen. | U · named in: api, unit |
| W-08 | Banned | Hidden, runs stop, data kept. Unban restores. | E · named in: api |
| W-09 | Commit invalidated | Its evals leave the window and tie-break. | E · named in: api |
| W-10 | Late joiner | From the first commit. Missed evals are not zeros. | U · named in: unit |
| W-11 | No active model | Empty grey card, in the unranked section. | UI · named in: unit |
| W-12 | Latency-excluded | Official "–", "excluded: latency" chip. Provisional shown. | E · named in: unit |
| W-13 | Gold "top in eval" | Every tie is gold. GREY results excluded. | U · named in: api |
| W-14 | Eval deleted | Removed from windows, tie-break and streaks. | U · named in: api |
| W-15 | Re-score | Ranks recomputed. One notification per affected entrant. | U · named in: api |
| W-16 | All zeros | Official 0.00, ranked. | U · named in: unit |
| W-17 | Consistency | The board is a pure function of the DB, and the UI test recomputes it. | UI · named in: unit |

### T: Latency streak {#sec:rules-t}

Section T of the rule catalogue has 15 rules. Each row gives the rule ID, the case, the rule and how it is verified (@tbl:rules-t).

Table: Rules T: Latency streak {#tbl:rules-t widths=9,20,48,23}

| ID | Case | Rule | Verification |
|---|---|---|---|
| T-01 | What the streak belongs to | (entrant, content hash). New content starts at 0. Same content keeps it (no laundering). | U · named in: unit |
| T-02 | A pass | Clears a building streak. A settled 3 stays until new content. | U · named in: api |
| T-03 | p95 = limit | Pass. | U · named in: unit |
| T-04 | Percentile | `sorted[ceil(0.95n)−1]` after the warm-up images: 3 normally, fewer for tiny evals (`max(0, min(3, n−3))`) so at least 3 images are timed. n < 1: not measured. | U · named in: unit |
| T-05 | Borderline (≤ 1.1×) | Re-time and keep the lower value. No time left: not measured. | U · named in: unit |
| T-06 | GREY or not measured | Neither counts nor resets. | U · named in: unit |
| T-07 | RED crash or bad output | Resets a building streak. Hangs and too-slow count +1. | U · named in: unit |
| T-08 | Preflight and quick checks | Shown, never counted. | U · named in: api |
| T-09 | Pause | The streak carries on. | U · named in: api |
| T-10 | Limit changed | Future only, unless re-judged. | U · named in: api |
| T-11 | Machine moved | Recalibrate. Building streaks → 0. Settled exclusions stay, with a recheck prompt. | E · named in: api, unit |
| T-12 | Teacher clears an exclusion | Streak 0. Audited and announced. | A · named in: api |
| T-13 | Excluded active commit | Not run in live evals. | E · named in: api, unit |
| T-14 | Dot colours | Green, white, yellow, red, red-x, grey. | UI · named in: ui |
| T-15 | Choosing the speed limit | Control shows what this hub PC measured in the last 3 live evals (median p95 of the runs with a verdict, at least 5 runs) and suggests 2× that, rounded up to 50 ms, with how many runs were over the current limit. Teacher only. | A, UI · named in: api, ui |

### B: Tie-break {#sec:rules-b}

Section B of the rule catalogue has 20 rules. Each row gives the rule ID, the case, the rule and how it is verified (@tbl:rules-b).

Table: Rules B: Tie-break {#tbl:rules-b widths=9,20,48,23}

| ID | Case | Rule | Verification |
|---|---|---|---|
| B-01 | Same hash | Same model at once. | U · named in: unit |
| B-02 | Score test | Recent: filter common evals where both after-θ scores > 0, take the 10 most recent (≥ 8 needed, ≥ 2 diffs → different); then historical 10 from the older ones, hash-ordered with a fixed per-challenge seed (≥ 8, ≥ 3 diffs). Threshold on the hub's 0–100 scale = SN44 value ×100 (profile 1/2/3 → 3.9/4.1/5.0; default 3.9). **A score-based match counts only if the predictions also agree** (mean matched IoU ≥ 0.95 and ≥ 95 % of boxes matched on the most recent common evals); a same model hash needs no confirmation. Without this, honest models of similar skill were flagged (found in the demo). | U · named in: unit |
| B-03 | Not enough common evals | No demotion. | U · named in: unit |
| B-04 | Difference = threshold | Counts as within. | U · named in: unit |
| B-05 | Honest equal window scores | Never a tie by themselves. | U · named in: unit |
| B-06 | A~B, B~C, A≁C | Anchored in rank order. | U · named in: unit |
| B-07 | Copy of a copy | One group by hash, led by the earliest first-seen. | U · named in: unit |
| B-08 | Order inside a group | First-seen in that entrant's repo. Unknown sorts last. | U · named in: unit |
| B-09 | Same-poll first-seen | Teacher decides. No demotion meanwhile. | U · named in: e2e, unit |
| B-10 | Original re-commits an old model | Earliest-ever first-seen, across challenges. | U · named in: api |
| B-11 | Copier presses Commit first | First-seen wins. | E · named in: api |
| B-12 | Teacher-uploaded zip | first-seen = upload time. | U · named in: api |
| B-13 | Baselines | Run as shadow entrants every eval. A match gets a "baseline" chip, never a copy flag. | E · named in: unit |
| B-14 | Overrides | Per hash pair; survive recomputes. | U · named in: unit |
| B-15 | Private mode | No tie-break. A same hash gives a teacher note. | E · named in: api |
| B-16 | Evals compared | Only evals where both commits were active. | U · named in: unit |
| B-17 | Historical seed | Fixed per challenge. | U · named in: unit |
| B-18 | When re-checked | After every eval, re-score and θ/β change. Changed chips are notified. | U · named in: unit |
| B-19 | Original banned or unranked | The copy stays "same as …". | U · named in: unit |
| B-20 | Copy placement | Below the original with a chip, or excluded (setting). | UI · named in: api |

### F: Final eval {#sec:rules-f}

Section F of the rule catalogue has 22 rules. Each row gives the rule ID, the case, the rule and how it is verified (@tbl:rules-f).

Table: Rules F: Final eval {#tbl:rules-f widths=9,20,48,23}

| ID | Case | Rule | Verification |
|---|---|---|---|
| F-01 | No active model | No run. "No model". | E · named in: api |
| F-02 | Banned or invalidated | No run. | E · named in: api |
| F-03 | Latency-excluded at the end | The final runs with its own gate. | E · named in: api |
| F-04 | Below the minimum live evals | The final runs. Blend per F-10. | U · named in: api |
| F-05 | Commit at 23:59:59.9 | Request before the end (UTC) + fetch ≤ 2 min. Otherwise the previous model stays. | fake clock · named in: api |
| F-06 | Live eval running at the end | The final waits. | E · named in: api |
| F-07 | Own fault in the final | RED 0. Before finalize: category and rounded latency only. | E · named in: api |
| F-08 | Server fault in the final | 2 automatic retries, then finalize is blocked until the teacher re-runs or excludes. | fault · named in: api |
| F-09 | Latency in the final | Same gate, with re-time. A fail scores 0, "too slow". | U · named in: api |
| F-10 | Blend with no window score | Not eligible for the blend; shown below the line. | U · named in: api |
| F-11 | Restart during the final | Resumes on the same images. Safe to repeat. | restart · named in: api |
| F-12 | Final labels after end | Locked. "Re-score final" before finalize only, audited. | A · named in: api |
| F-13 | Finalize pressed twice | No-op. | A · named in: api |
| F-14 | Finalize with results pending | Blocked. | A · named in: api |
| F-15 | Un-finalize | Ranking withdrawn. Revealed images stay revealed. | E · named in: api |
| F-16 | Equal final scores | Window breaks the tie, then a shared rank. | U · named in: api |
| F-17 | Copies in the final | Groups as they stood at the end time. | U · named in: api |
| F-18 | Settings changed after end | Scoring settings: re-score from stored predictions. Runtime settings: nothing re-run. | U · named in: api |
| F-19 | Reveal | After finalize, entrant members (and validators) see their final score and per-class results. The final pool's images, GT and logs only if the reveal flag is on; those images are marked revealed. | E · named in: api |
| F-20 | Class missing from the final pool | Warning at open. Left out of the final mAP. | U · named in: api |
| F-21 | No final results at all | Ending goes straight to final review when there is nothing to run (no models, empty final pool); Finalize is allowed, with an empty ranking. | U, A · named in: api |
| F-22 | Grades CSV | Board › Final (teacher) and Control › More tools › Grades offer the grade export (GR-27) in both individual and group mode. | UI · named in: api, ui |

### D: Ground-truth images and labels {#sec:rules-d}

Section D of the rule catalogue has 60 rules. Each row gives the rule ID, the case, the rule and how it is verified (@tbl:rules-d).

Table: Rules D: Ground-truth images and labels {#tbl:rules-d widths=9,20,48,23}

| ID | Case | Rule | Verification |
|---|---|---|---|
| D-01 | Corrupt, truncated or wrong extension | Format from magic bytes. Decoded in a helper process with a 20 s timeout. "File is incomplete". Nothing stored. | U · named in: api, unit |
| D-02 | Bomb, > 100 MP, > 40 MB | Refused from the header. | U · named in: unit |
| D-03 | Tiny or extreme aspect | < 32 px refused. 32–63 px or aspect > 8:1: warning chip. | U · named in: unit |
| D-04 | HEIC/AVIF | Bundled pillow-heif; otherwise "save as JPEG". | U · named in: unit |
| D-05 | Animated or multi-page | First frame only, with a warning. | U · named in: unit |
| D-06 | 16-bit, gray, palette | Scaled to 8-bit RGB. | U · named in: unit |
| D-07 | CMYK or ICC profile | Converted to sRGB, profile stripped. | U · named in: unit |
| D-08 | Alpha | Flattened onto white, with a warning. | U · named in: unit |
| D-09 | EXIF orientation 2–8 | Transposed once at ingest. | U (8 fixtures) · named in: unit |
| D-10 | Imported YOLO image with EXIF | Labels assumed to match the transposed image (Ultralytics). Report with overlays and a "flip" option. | U · named in: api |
| D-11 | GPS and metadata | Removed. | U · named in: unit |
| D-12 | Stored format | JPEG q95, sRGB, long side ≤ 1920. sha of the stored bytes. Never re-normalized later. | U · named in: unit |
| D-13 | Exact duplicate | Not stored twice. "Duplicate of #id". | U · named in: api |
| D-14 | Near-duplicate (pHash ≤ 8) | Cluster. The whole cluster stays in one split. | A · named in: api, unit |
| D-15 | Duplicates inside one zip | Counted once. | U · named in: unit |
| D-16 | Zip-slip, absolute paths, symlinks | Streamed by index, never extracted by name. Bad names skipped and reported. | U · named in: unit |
| D-17 | Zip bomb, encrypted, CRC error | Import stops. Nothing committed. | U · named in: api, unit |
| D-18 | Folder layouts | `images↔labels` swap or a unique stem. Ambiguous → unpaired. Subsets become tags. | U · named in: unit |
| D-19 | OS junk (`__MACOSX`, `._*`, `Thumbs.db`) | Ignored. | U · named in: unit |
| D-20 | Odd encodings and case | UTF-8 flag, else cp437, else cp949. Stems matched ignoring case. | U · named in: unit |
| D-21 | Orphan labels | Reported and skipped. | U · named in: unit |
| D-22 | No label file vs empty file | No file = unlabeled. Empty file = negative. | U · named in: api, unit |
| D-23 | Bad class id | Line dropped. Image goes to needs-review. | U · named in: api, unit |
| D-24 | Segmentation line | Converted to its bounding box, with a warning. | U · named in: unit |
| D-25 | 6 or other column counts | 6: conf dropped. Others rejected. | U · named in: unit |
| D-26 | Values outside [0,1], NaN | Clipped within 0.01. Otherwise rejected. | U · named in: unit |
| D-27 | Zero-size or < 2 px box | Rejected. | U · named in: unit |
| D-28 | CRLF, BOM, tabs, `1e-3` | Accepted. | U · named in: unit |
| D-29 | `data.yaml` names differ | Mapping screen by name before commit. | A · named in: api, unit |
| D-30 | Restart mid-import | Job keyed by zip sha; ingested images skipped. | F · named in: api |
| D-31 | Huge upload | Streamed to disk, 2 GB cap, progress bar, tmp cleanup. | A · named in: api |
| D-32 | Export | Teacher only. Choose split and version. Final export audited. | A · named in: api |
| D-33 | Delete an image used in evals | Retired: kept while referenced. Purged only when unreferenced. | A · named in: api |
| D-34 | Pool moves | Ever used or revealed → never final. Final → live is one-way. Final locks at the end. | A · named in: api |
| D-35 | Pool below minimum | Warning; reduced N logged. | A · named in: api |
| D-36 | Two teachers on one image | Soft lock plus 409 diff dialog. | UI · named in: api |
| D-37 | Undo after save | Session undo. Revert creates a new version. | A · named in: api |
| D-38 | Unsaved work, expiry, tab close | localStorage draft, beforeunload prompt, re-login keeps the draft. | UI · named in: ui |
| D-39 | Label fix mid-challenge | Latest reviewed version used. Past evals keep theirs. | A · named in: api |
| D-40 | Final label fix after end | Only with "unfreeze" (audited). Re-score from stored predictions. | A · named in: api |
| D-41 | Pre-label job fails | Nothing written. Category plus Retry. | S · named in: api |
| D-42 | Pre-labels | v0 "model". Never counts as reviewed until a person saves it. | A · named in: api |
| D-43 | Box out of bounds | Partly outside: clipped with a warning. Fully outside: dropped. | U · named in: api |
| D-44 | Duplicate or tiny box | QA warning. | U · named in: api |
| D-45 | Class rename, reorder, delete | Stable keys. Delete blocked while the class is in use. | A · named in: api |
| D-46 | Image reused in a challenge with other classes | Class map per challenge. Unmapped boxes ignored with a warning. | A · named in: api |
| D-47 | Leak through ids or filenames | Opaque per-eval refs. Hidden images return 404. | A · named in: api |
| D-48 | Storage growth | Dashboard. Warning at 80% disk. | A · named in: api |
| D-49 | What the library shows | Images in inbox, labeling, review or accepted. Retired, rejected, quarantined and purged images are hidden. A pending validator photo shows only in "Validator photos" until it is accepted. | A · named in: api |
| D-50 | Folder names | 1 to 60 printable characters after trimming, unique ignoring case (409 `folder_exists`), at most 200 folders. Create, rename and delete are audited. | A · named in: api |
| D-51 | Virtual folders | `all`, `unsorted` (in no user folder and in no active pool), `validator` (pending contributions), `c:<slug>` (any pool of the challenge), `p:<slug>:<split>`. They are views, never stored. Unknown folder, challenge or split gives 404 or 400. | A · named in: api |
| D-52 | Deleting a folder | Removes only the membership rows. The images stay and fall back to Unsorted when they are in no pool. | A · named in: api |
| D-53 | Folder membership | Add is idempotent. Move = add to the target and remove from the source folder. Purged, retired and unknown ids are skipped and reported, never an error for the rest. | A · named in: api |
| D-54 | Label status filter | not_labeled = no label or only a model pre-label (D-42). needs_review = latest version is a person or import version that is not reviewed. reviewed = latest version is reviewed or frozen. | A · named in: api |
| D-55 | Mark reviewed in bulk | Only images whose latest version is a person or import version. Others are skipped with a code (`no_labels`, `prelabel_not_reviewable`, `image_not_editable`, `bad_boxes`). Same rules as D-42 and I-18. | A · named in: api |
| D-56 | Send to a pool | Uses `assign_pool` unchanged: all or nothing, 409 `pool_guard` lists every failure (D-34, I-07, I-12, V-08, V-09). The final pool is refused once locked. | A · named in: api |
| D-57 | Delete in bulk | Each image follows D-33 (retired while referenced, purged when not). A locked final image is skipped with `final_locked`. The answer lists the result per image. | A · named in: api |
| D-58 | Library listing | Paged, newest first, with the counts per label status of the whole folder. Opening a final pool view is audited (A-07). Library routes are teacher only. | A · named in: api |
| D-59 | Select all in the library | Ctrl+A selects every picture of the open folder, status filter and search (all ids from `GET /api/library/ids`, up to its cap), not only the tiles loaded so far: the bar says "128 selected" and Mark reviewed, Move, Send and Remove act on all of them. A changed folder, filter or search clears the selection; after an action only ids still in that list stay selected. Accept/Reject of validator photos first load the remaining pages. | UI · named in: ui |
| D-60 | Send to a pool with some photos refused | Nothing is sent (D-56: all or nothing, so a pool never gets half a selection by surprise). The dialog lists each refused photo with the reason and offers **Send the N others** (the rest of the selection). | UI · named in: ui |

### V: Validator contributions {#sec:rules-v}

Section V of the rule catalogue has 15 rules. Each row gives the rule ID, the case, the rule and how it is verified (@tbl:rules-v).

Table: Rules V: Validator contributions {#tbl:rules-v widths=9,20,48,23}

| ID | Case | Rule | Verification |
|---|---|---|---|
| V-01 | Limits | 200 per day, 40 MB per file, 1000 pending. Over the limit: 429 with the reset time. | A · named in: api |
| V-02 | Provenance | Contributor, time, original name and sha, note, consent tick. Immutable. | A · named in: api |
| V-03 | Labels | Same parser as D-16…D-29. Errors reported back. | U · named in: api |
| V-04 | Accept, reject, edit | Reject needs a reason. A teacher edit creates a new version and keeps the original. Contributor notified. | A · named in: api |
| V-05 | Duplicate of an existing image | Merged. The contributor sees only "received" (no pool hints). | A · named in: api |
| V-06 | What the validator sees afterwards | Accepted or rejected only; never the pool. | A · named in: api |
| V-07 | Validator removed or demoted | Accepted images stay. Access ends at once. | A · named in: api |
| V-08 | Contributor later competes | Their images are auto-excluded from that challenge. | A · named in: api |
| V-09 | Split limits | Live or sample only. Final needs an audited teacher override. | A · named in: api |
| V-10 | Challenge the validator can't see | Global inbox only. | A · named in: api |
| V-11 | Privacy problem | Quarantine. Purged after 30 days. | A · named in: api |
| V-12 | Notifications | Teacher: coalesced hourly. Contributor: per batch. | A · named in: api |
| V-13 | Retry or double click | Idempotent by (contributor, sha). | A · named in: api |
| V-14 | Withdraw | While pending only. | A · named in: api |
| V-15 | Contribute page is for validators | The Contribute tab and page belong to validators (their photos go to the teacher's inbox). A teacher does not see the tab and opening its address shows the normal "Page not found", not a red "Not found" under a working-looking form. | UI · named in: ui |

### H: Channel and notifications {#sec:rules-h}

Section H of the rule catalogue has 38 rules. Each row gives the rule ID, the case, the rule and how it is verified (@tbl:rules-h).

Table: Rules H: Channel and notifications {#tbl:rules-h widths=9,20,48,23}

| ID | Case | Rule | Verification |
|---|---|---|---|
| H-01 | XSS | Raw text stored. Client escapes, then a mini-markdown subset. No HTML. CSP. | U, UI · named in: api |
| H-02 | Links | http(s) and relative only. `rel=noopener noreferrer`. The real host is shown. | U · named in: api |
| H-03 | Unicode tricks | Bidi and zero-width characters stripped. NFC. | U · named in: api |
| H-04 | Huge message | 4000 characters max. Over 60 lines collapses. | A · named in: api |
| H-05 | Flood | 5 per 10 s and 20 per minute. Identical repeat within 60 s refused. Optional slow mode. | A · named in: api |
| H-06 | @everyone, @students, @validators | Teacher only. Otherwise plain text. | A · named in: api |
| H-07 | Mention scope | At most 20 users. Only readers of the channel are notified. | A · named in: api |
| H-08 | Disabled or removed user mentioned | No notification. "(inactive)". | A · named in: api |
| H-09 | Edit | Author, within 15 min. "edited" mark; history visible to the teacher. | A · named in: api |
| H-10 | Delete | Author: tombstone. Teacher: "removed by teacher", content kept in the audit. | A · named in: api |
| H-11 | Reply to a deleted message | "Original deleted" stub. | UI · named in: api |
| H-12 | Pins and archive | Teacher pins, max 50. Archived channels are frozen. | A · named in: api |
| H-13 | Reactions | Any single emoji (one grapheme: symbol, skin tone, family, flag, keycap), checked on the server; ❤ and ❤️ are one reaction. Unique per user per emoji. At most 20 different emoji per message (`reaction_limit`). 30 toggles per minute. Old named reactions were renamed to emoji by migration 005. | A, UI · named in: api |
| H-14 | Read state across many tabs | Server keeps `max(last_read)`. Marked read only when visible and at the bottom. | UI · named in: api |
| H-15 | Polling load | One `/api/poll` with 304 when idle. One leader tab per browser: a 6 s lease in localStorage that the leader renews every 2 s; a visible tab takes over from a hidden leader (Web Locks need HTTPS, S-14). Server-set interval (3 s, 30 s, up to 60 s) with jitter. | F · named in: api, ui |
| H-16 | Ordering | By DB id, never by clock. | F · named in: api |
| H-17 | Double send | `client_msg_id` makes it idempotent. | A · named in: api |
| H-18 | Glyphs offline | Bundled Latin fonts, plus any script fonts the teacher adds, then OS fonts. Emoji (messages, reactions, picker) use the bundled Noto Color Emoji font (OFL), only for emoji characters; the picker data is bundled too. | UI · named in: ui |
| H-19 | Announcement composer | Readable diff. Cancel = no post, but the audit row stays. Draft kept if posting fails. | UI · named in: api |
| H-20 | Leaks through the composer | Final pool, ban reasons and similar are left out of the diff. | A · named in: api |
| H-21 | Several saves before posting | One combined diff. | A · named in: api |
| H-22 | Pause, stop, extend, finalize | Automatic system message plus notification. | A · named in: api, ui |
| H-23 | Channel lifecycle | Created at Draft. Students added at Open. Read-only at Finalized. Never deleted. | A · named in: api |
| H-24 | Removed from a challenge | Read access lost. Their messages stay. | A · named in: api |
| H-25 | Moderation | Mute (10 min, 1 h, 1 day, until lifted), channel lock. Audited. | A · named in: api |
| H-26 | Notifications | Coalesced, 200 kept. Final-eval notices carry no score before finalize. | A · named in: api |
| H-27 | History | Paged by id. Jump to a pinned or replied message. | UI · named in: api |
| H-28 | Photo upload | One photo per request, raw image body, at most 10 MB (`photo_too_large`). Type by magic bytes, never by name. Normalized like gallery images (D-12): EXIF rotation, sRGB, all metadata incl. GPS removed, long side at most 1920 px, plus a 640 px WebP thumbnail. A bad file gives an error text and stores nothing. Whoever may not post (muted, locked, read-only, archived) may not upload. | A · named in: api |
| H-29 | Photos per message | At most 4 per message (`too_many_photos`). Only your own, not yet sent photos of this same channel (`attachment_invalid`). A message may be photos only. Sending links them in the same transaction: an id used twice is refused and nothing is posted. Edits change the text only. | A · named in: api |
| H-30 | Upload rate | 10 uploads per minute per user (`flood`; bad files count too). The teacher is exempt. | A · named in: api |
| H-31 | Who sees a photo | Only readers of the channel, otherwise 404 like the message itself (S-05). A photo that is not sent yet is visible to its uploader only. Fixed content type (image/jpeg, image/webp), `nosniff`, never an HTML page (S-09). | A · named in: api |
| H-32 | People list | Everyone who can read the channel, active only, with role. The "muted" marker is sent to the teacher only. Not readable channel: 404. | A · named in: api |
| H-33 | Delete and retention of photos | A removed message (by its author or the teacher) hides its photos at once (404, not listed). Files and rows are kept like the message text for the audit (H-10, A-12), saved in backups, never purged with the message. Photos never sent are dropped after 24 hours (rows). | A · named in: api |
| H-34 | Search scope | `GET /api/chat/search` looks only in channels the user can read now. A named channel the user cannot read gives 404 (S-05). Without a channel: all readable channels. Students never find group or draft channels they are not in. | A · named in: api |
| H-35 | Search results | Newest first, 25 per page, `before` pages back (`more` tells if there are older ones). Messages deleted by the author or removed by the teacher, and automatic messages, are never found, not even by the teacher (the audit keeps them). Muted people's messages are found. Filters: channel, `from` (user id), `has=photo`. | A · named in: api |
| H-36 | Search text | 2 to 100 characters after trimming, else 400 `search_query`. Empty only with `from` or `has=photo`. Case-insensitive substring after NFC and casefold; `%` and `_` match themselves. | A · named in: api |
| H-37 | Search rate | 30 searches per minute per user, else 429 `search_rate`. | A · named in: api |
| H-38 | Search page | Ctrl+K or Ctrl+F on the chat page opens it; Esc closes. Chips: This channel / All channels, From, Has photo. A result shows the match highlighted (text nodes, never HTML). Click or Enter jumps to the message (H-27), switching channels if needed, and flashes it. Right panel on desktop, full-screen sheet on a phone. | UI · no test is named by this ID |

### A: Settings audit {#sec:rules-a}

Section A of the rule catalogue has 13 rules. Each row gives the rule ID, the case, the rule and how it is verified (@tbl:rules-a).

Table: Rules A: Settings audit {#tbl:rules-a widths=9,20,48,23}

| ID | Case | Rule | Verification |
|---|---|---|---|
| A-01 | Every write | Actor, role, IP, UTC time, object, before/after, request id. The scheduler logs as "system". | A · named in: api |
| A-02 | Bulk change | One batch id, one grouped diff. | A · named in: api |
| A-03 | Revert | Only if no later change touched the same keys; otherwise a conflict list. The revert is audited. | A · named in: api |
| A-04 | Destructive actions | Reason plus typing the challenge slug. Soft delete where possible. | UI · named in: api |
| A-05 | Re-score | Old versions kept, so they can be restored. | A · named in: api |
| A-06 | Irreversible actions | Marked "cannot be reverted". | A · named in: api |
| A-07 | Sensitive reads | Final pool views, exports, backups and diagnostics are logged. | A · named in: api |
| A-08 | Tampering | Append-only with a `prev_hash` chain, checked by diagnostics. | U · named in: api |
| A-09 | `config.toml` edited by hand | Diffed at start and logged. | A · named in: api |
| A-10 | System events | Clock jumps, restarts, upgrades and restores. | F · named in: api |
| A-11 | Export | CSV and JSON. | A · named in: api |
| A-12 | Retention | Kept forever. | A · named in: api |
| A-13 | Account events | Approve, role change, reset, disable, failed sign-in bursts. | A · named in: api |

### O: Operations {#sec:rules-o}

Section O of the rule catalogue has 59 rules. Each row gives the rule ID, the case, the rule and how it is verified (@tbl:rules-o).

Table: Rules O: Operations {#tbl:rules-o widths=9,20,48,23}

| ID | Case | Rule | Verification |
|---|---|---|---|
| O-01 | Damaged USB copy | SHA256 manifest names the bad file. | X · named in: bundle |
| O-02 | ARM CPU | Stops: "needs x86-64". | X · no test is named by this ID |
| O-03 | No admin | Says admin is needed once. Nothing is partly installed. | X · no test is named by this ID |
| O-04 | Windows: virtualization off, WSL blocked by GPO, Server 2019, S mode, VM without nested virtualization | selftest FAIL with the exact cause; suggests a Linux PC or Linux USB. | W · no test is named by this ID |
| O-05 | WSL install needs a reboot | Resumes after the reboot. | X · no test is named by this ID |
| O-06 | Existing `.wslconfig` | Never overwritten. Warns if its memory is too low. | X · no test is named by this ID |
| O-07 | Existing Docker | Own socket and data-root, so no conflict. | X · no test is named by this ID |
| O-08 | cgroup v1, or limits not enforced | selftest probes memory, pids, cpuset and network, and fails closed. | S · named in: bundle, escape, unit |
| O-09 | AppArmor/SELinux | Detected, crun fallback. Never disabled. | X · no test is named by this ID |
| O-10 | Data on a share, FAT, or `/mnt/c` | Refused. Backups only go there. | X · no test is named by this ID |
| O-11 | Low disk | < 20 GB refused, < 50 GB warning. | X · no test is named by this ID |
| O-12 | Port in use | Names the process. Default port 8090. | X · no test is named by this ID |
| O-13 | Path with spaces or non-ASCII | Fixed install paths. | X · no test is named by this ID |
| O-14 | Installer run twice | Repair or upgrade. Data untouched. | X · no test is named by this ID |
| O-15 | Antivirus | Start-up timing check plus an exclusions guide. | X · no test is named by this ID |
| O-16 | Clock wrong at install | Stops; set the time first. | X · named in: bundle |
| O-17 | Proxy environment variables | Ignored for Gogs (LAN). | A · named in: unit |
| O-18 | Service start order | Engine first. If the engine is down, the hub starts with a "Sandbox down" banner and evals are skipped (never zeros). | F · named in: fault |
| O-19 | Config error | Exit code 3, no restart loop. | F · named in: fault |
| O-20 | Two hubs on one data folder | Lock file; the second exits. | F · named in: fault |
| O-21 | WSL distro stopped | Boot task plus keep-alive. Missed evals are not back-filled. | X · no test is named by this ID |
| O-22 | Reboot during an eval | Lease recovery at start and every 30 s while running: resume or GREY. A stuck eval (deadline passed, no live job) never blocks an upgrade (O-44). | F · named in: fault |
| O-23 | Power loss during a write | FULL sync. tmp → fsync → rename. `quick_check` at start. | F · named in: fault |
| O-24 | Sleep, WSL clock drift | Never-sleep on AC. Monotonic gap logged. | F · named in: fault |
| O-25 | Out of memory | Hub protected, containers killed first. | S · named in: fault |
| O-26 | LAN IP change | Bind 0.0.0.0. IPs listed. Portproxy refreshed. DHCP reservation advised. | X · no test is named by this ID |
| O-27 | Hostname access | Shown as a second URL. | X · no test is named by this ID |
| O-28 | Firewall | Local-subnet rule, added with consent. | X · no test is named by this ID |
| O-29 | Bad HTTPS certificate | Checked before applying. Exit 3 with a message. `chub https off`. Expiry warning. | F · named in: bundle |
| O-30 | Gogs unreachable from the hub only | Banner. Commit and verify disabled. Watch gap recorded. Zip upload still works. | F · named in: e2e |
| O-31 | Token invalid | Banner. | F · named in: e2e |
| O-32 | Old browsers | Chrome/Edge 90+, Firefox ESR 115+, Safari 15+. Others get a static "unsupported" page. | UI · named in: ui |
| O-33 | Projector 1024×768, 150% zoom | No sideways scroll. | UI · named in: ui |
| O-34 | Whole class behind one NAT | Per-account throttling. | A · named in: api |
| O-35 | Disk full | < 5 GB: uploads and evals stop. < 1 GB: read-only. SQLITE_FULL → 507. | F · named in: fault |
| O-36 | Engine data-root full | Checked every 5 min (and shown on Health). Under 5 GB free: finished sandbox containers and unused image layers are removed (never a running container or the sandbox image), then a teacher alert. Still under 2 GB: live evals and Run-now pause (skip reason `engine_disk_low`, never zeros) until space is back. Leftover containers are removed at start. | F · named in: fault |
| O-37 | SQLite locked | 30 s busy timeout. No write transaction spans a sandbox run. 503 with Retry-After. | F · named in: fault |
| O-38 | SQLite corrupt | Won't start. Bad file moved aside. `chub restore --latest`. | F · named in: fault |
| O-39 | Backup while running | Online backup, then referenced files and config, plus a manifest and integrity check. | F · named in: bundle |
| O-40 | Nightly backup target missing | Banner and retry. 7 daily + 4 weekly. Warning if on the same disk. | F · named in: bundle |
| O-41 | Backup holds the token and hidden GT | Teacher only (no web download), file 0600, audited. Optional passphrase (Admin › Health, or `--passphrase`): AES-256-GCM in 1 MB chunks, scrypt key, every chunk authenticated with its number and a last-chunk mark; checked by decrypting once before it is kept. Restore asks for it; a wrong passphrase, a changed byte or a cut-off file is refused and nothing changes; the decrypted copy is removed. | A · named in: api, unit |
| O-42 | Restore on another machine | New machine_id → calibrate before evals. Sessions reset. | X · named in: api, bundle |
| O-43 | Backup from a newer version | Refused. Older versions are migrated. | A · named in: bundle |
| O-44 | Upgrade from USB | Not during an eval or the final. Backup first. Transactional migrations. Running challenges keep their sandbox image. `chub rollback`. | X · named in: bundle |
| O-45 | Old JS in the browser | Versioned assets. A version mismatch reloads the page. | UI · named in: ui |
| O-46 | Logs | 5 × 5 MB rotation. Run logs 64 KB. | U · named in: api |
| O-47 | Retention | Predictions 180 days after finalize. Rejected inbox 30 days. Audit and summaries forever. | A · named in: bundle |
| O-48 | Time zone | Site TZ (default from the OS) decides eval hours and the daily commit limit. Times on screen are in the viewer's time zone; when it differs from the hub PC's, Control and Health say so (both zones named). DST-safe. | U, UI · named in: api, ui |
| O-49 | Clock jump past the end | Pause and ask the teacher. | F · named in: api |
| O-50 | CSV export | UTF-8 BOM, CRLF, formula-injection guard. | U · named in: api |
| O-51 | Text keys missing | Shipped defaults, then the humanized key. Bad JSON → defaults plus a banner. | UI · named in: ui |
| O-52 | Font or theme missing | System fonts and the default theme. | UI · named in: ui |
| O-53 | Accessibility | Keyboard labeling, focus, aria-live. TP/FP/FN shown without relying on colour. Reduced motion. AA contrast. | UI · named in: ui |
| O-54 | Sandbox image missing | Digest check, reload from the bundled tar, or hold evals with a banner. | S · named in: bundle, escape |
| O-55 | Engine crash during an eval | One retry, then GREY. | F · named in: escape |
| O-56 | Thermal or load drift | Recalibrate every 20 evals. Banner above 15% drift. | S · named in: fault |
| O-57 | Diagnostics | Zip with no secrets. | A · named in: bundle |
| O-58 | One text, one place | No key exists in both `en.json` and `en.teacher.json` (the loader merges them into one table, so the teacher wording would replace the student wording everywhere). A teacher-only variant gets its own key (`gogs.admin_url_hint`). | U · named in: unit |
| O-59 | Top bar width | The header never makes the page scroll sideways at any width from 861 px up, also for a teacher in a group challenge (7 tabs) with a Chat badge and a long challenge name. Below 1240 px the site name goes, TV shows only its icon and tabs get tighter; below 1000 px the tab icons go too (below 861 px the tabs move to the bottom bar). | UI · named in: ui |

## State machines and policy defaults {#sec:states}

The hub enforces the state machines of @tbl:states. Any other transition is an error and is written to the audit
log. The challenge transitions are in the table `TRANSITIONS` of `hub/challenges.py`; the transitions of images and
challenges are also covered by `tests/api/test_gt.py` and `tests/api/test_challenges_groups.py`. For the other state
machines the check is the rules named in the last column.

Table: State machines of the hub (Appendix B of the rule catalogue) {#tbl:states widths=16,64,20}

| State machine | Allowed transitions | Rules that test them |
|---|---|---|
| User status | `pending → active \| rejected`; `rejected → pending` (at most 3 times); `pending/rejected → deleted` (30 days); `active ⇄ disabled`; `active/disabled → removed` (anonymized, final) | P-18 P-19 P-20 P-21 P-27 |
| User role | student → validator (no open entries); validator → student (no challenges seen as a validator); → teacher (re-enter password or CLI); never the last teacher. | P-03 P-04 P-24 P-25 P-26 |
| Gogs link (user or org) | `unlinked → code_issued → verified`; `code_issued → expired → code_issued`; `verified ⇄ broken`; `→ unlinked` (teacher, or a re-link once the new link verifies) | G-05 G-06 G-07 G-08 G-13 G-14 G-15 G-16 GR-17 GR-18 |
| Group | `proposed → pending → approved \| rejected`; `approved → frozen` (0 members, or a merge/split); leader always set while approved; commits blocked if the leader is missing | GR-03 GR-07 GR-08 GR-11 GR-14 GR-15 |
| Challenge | Normal path: `draft → scheduled → open ⇄ paused → ending → final_running → final_review → finalized → archived`; Re-open: `ending/final_running/final_review → open` (final superseded); `finalized → final_review` (un-finalize); Forbidden: ended → paused; finalized → open directly; back to draft once there are commits; editing the start after scheduled | L-05 L-09 L-13 L-14 L-34 F-13 F-14 F-15 GR-01 |
| Commit | Normal path: `requested → fetching → checking → load_test → active`; Failures: `→ rejected \| fetch_failed`; Leaving active: `active → superseded \| invalidated \| withdrawn \| final`; Rows are never edited; re-activation creates a new row. | C-33 C-34 C-40 C-41 |
| Eval | A slot either becomes `skipped(reason)` or `created`. Creation is one transaction that freezes the images, order, labels, seed, roster and config.; Then `running → done \| partial \| not_counted(reason) \| cancelled`.; Re-score: `done/partial → rescoring → done` (new score version). Delete: `→ deleted` (soft).; Unique `(challenge, slot_utc)` and `(challenge, number)`. | L-02 L-27 I-13 W-14 |
| eval_result | `queued → running(lease, container, attempt) → ok \| own_fail \| grey`; `running → queued` on a server error while attempts < 2; excluded is a flag. Re-score adds a score row and never changes the outcome class. | L-29 O-55 R-01 R-06 W-15 |
| GT image | `inbox → labeling → review → accepted → in_pool(split)`; `→ revealed` (monotonic) and `→ retired → purged` (only when unreferenced); Final guard: not revealed, no contributor conflict, cluster not in another split, reviewed, and before the end time. | D-33 D-34 I-07 V-09 |
| Label version | `v0 prelabel → draft → saved vN → reviewed → frozen`. A save on a stale base gets 409 and merges into vN+1. | D-37 D-39 D-42 |
| Message | `posted → edited → deleted/removed`, `pinned` toggle, frozen when the channel is archived. | H-09 H-10 H-12 H-23 |
| Job | `queued(idem_key) → leased → running(heartbeat) → done \| failed \| cancelled`; lease expiry → kill labelled containers → re-queue (attempt < 2) or GREY. | L-29 L-30 O-22 |

The policy defaults of @tbl:defaults were decided before the build. They are the starting values; most of them are
teacher settings and can be changed later. The numeric defaults of the challenge settings come from the table
`SETTINGS` in `hub/challenges.py`; the most important are in @tbl:setdef.

Table: Default values of the main challenge settings (from `hub/challenges.py`) {#tbl:setdef widths=34,16,50}

| Setting | Default | Range or choices |
|---|---|---|
| Eval interval X (`interval_min`) | 15 minutes | 2 to 1440 |
| Images per eval N (`n_images`) | 50 | 1 to 2000 |
| Window mode (`window_mode`) | last K evals | last K evals or last D hours |
| Window K (`window_k`) | 30 | 1 to 1000 |
| Window hours (`window_hours`) | 24 | 1 to 1440 |
| Minimum evals (`min_evals`) | 30 | 1 to 1000 |
| Dropped zeros Z (`drop_zeros`) | 2 | 0 to 100 |
| Commits per day (`commits_per_day`) | 3 | 1 to 100 |
| Cores per run (`cores`) | 2 | 1 to 64 |
| Memory per run (`memory_mb`) | 4096 MB | 512 to 65536 |
| Latency limit (`latency_ms`) | 200 ms | 1 to 60000 |
| Latency percentile (`latency_q`) | 0.95 | 0.5 to 1.0 |
| Load timeout (`load_timeout_s`) | 60 s | 5 to 600 |
| Image timeout (`image_timeout_s`) | 5 s | 0.5 to 120 |
| Model size cap (`max_model_mb`) | 50 MB | 1 to 1024 |
| Maximum boxes (`max_boxes`) | 300 | 1 to 10000 |
| Preset (`preset`) | SN44 style (`sn44`) | `sn44` or `coco` |
| Weights (`weights`) | mAP50 0.6, FP 0.4 | sum must be 1 |
| θ (`theta`) | 40 | 0 to 100 (never below the empty-model score) |
| β (`beta`) and floor (`floor`) | 1 and 0 | 0 to 100 |
| Streak length (`streak_len`) | 3 | 1 to 3 |
| Tie-break threshold | 3.9 points | 0 to 100 |
| Tie-break recent and historical samples | 10 and 10; at least 8 and 8; 2 and 3 differences | 1 to 100 |
| Group size (`group_min`, `group_max`) | 2 and 4 | 1 to 20 |
| Group proposals, leader repo | off, off | on or off |
| Reveal live images, GT and logs; reveal final after finalize | all on | on or off |
| Copy placement (`copy_placement`) | below the original | below or exclude |
| Final formula (`final_formula`), blend α | final only, 0.5 | final or blend; 0 to 1 |
| Names on the board (`names`) | nickname | nickname or name |

Table: Policy defaults (Appendix C of the rule catalogue) {#tbl:defaults widths=18,82}

| Group | Default policy |
|---|---|
| Accounts and repos | Login name separate from the Gogs name. |
|  | Approve before Gogs is verified, with commits blocked until verified. |
|  | Load test before activation is on. |
|  | Disabled entrants skipped. |
|  | Leaving after the first commit: teacher only. |
|  | Gogs path hidden from students in nickname mode. |
|  | Validators see real names. |
|  | Session 2 h idle, "Remember me" off. |
|  | Any teacher may demote another, with password re-entry. |
| Scoring | The window spans commits. |
|  | A crash resets a building streak; a hang adds +1. |
|  | About 18 common evals before a score-based tie. |
|  | Compare after-θ scores. Anchored groups. |
|  | Same-poll ties go to the teacher. Copies go below the original. |
|  | Pause and stop let the running eval finish. |
|  | Resume a restarted eval before its deadline. |
|  | No catch-up evals. |
|  | The final runs for latency-excluded commits. |
|  | A server failure in the final: 2 retries, then finalize blocked. |
|  | No window score = not eligible for the blend. |
|  | Final ties broken by the window score. |
|  | Drop swapped boxes. Block θ below the empty-model score. |
|  | Same content keeps the streak. |
|  | Latency limit changes apply to future evals only. |
|  | Commit cutoff: request time + 2 min to fetch. |
|  | A mass failure on one image is GREY. |
|  | The final runs at the end time even outside eval hours. |
| Data and channel | Revealed images are never final again. |
|  | A teacher may review their own labels. |
|  | Alpha flattened onto white. HEIC bundled. Segmentation lines become boxes. EXIF handled the Ultralytics way. |
|  | Validator quotas 200/day. Contributors who later compete: their images are excluded. |
|  | @everyone is teacher only. Edit within 15 min. No attachments. 8 SVG reactions. |
|  | Messages and audit kept forever. |
|  | Backups with optional passphrase, 7 daily + 4 weekly. Predictions kept 180 days. |
|  | SQLite FULL sync. Missed evals not back-filled. A clock jump past the end pauses. |
|  | Disk thresholds 5 GB / 1 GB. HTTPS optional in v1. Port 8090. Chrome/Edge 90+. |
| Groups | Size 2–4. Proposals off by default. |
|  | The leader can hand over. Adjustment range ±100 with a note. |
|  | Group channel on; validators can read it. |
|  | "Allow leader repo" fallback off. |

# Quality requirements {#sec:quality}

This chapter says how well the hub must work: speed, size, reliability, safety, ease of use, portability, offline
operation, maintainability and privacy. Each requirement has a measure and a verification. Numbers come from the code
or from the approved plan; when a number is only a target that was not measured here, the row says so. Measured
results are in the Test Plan and Test Report (CHUB-TST). The tables are: @tbl:q-perf, @tbl:q-cap, @tbl:q-rel,
@tbl:q-sec, @tbl:q-use, @tbl:q-por, @tbl:q-off, @tbl:q-mnt and @tbl:q-priv.

## Performance {#sec:q-perf}

Table: Performance requirements {#tbl:q-perf widths=11,40,29,20}

| ID | Requirement | Measure | Verification |
|---|---|---|---|
| Q-PERF-01 | The first page appears quickly on a school PC over the LAN. | First contentful paint under 1 s | UI test `test_first_contentful_paint_under_1s` (run on the build machine over loopback; the school LAN is not measured) |
| Q-PERF-02 | The first screen loads little script. | Initial JavaScript at most 150 KB gzip; labeling tool, admin and charts load later | UI tests on the build output (`test_initial_js_budget_from_build_output`, `test_loaded_js_on_first_board_view_within_budget`) |
| Q-PERF-03 | A tab click changes the page at once. | Page switch under 100 ms (target); no view transition delays the click | UI test `test_tab_click_changes_the_page_in_the_same_task_without_a_view_transition`; the 100 ms figure is a target, not asserted |
| Q-PERF-04 | Pages do not jump. | Cumulative layout shift under 0.1 | UI test `test_layout_shift_small` |
| Q-PERF-05 | The board is served from a precomputed snapshot rebuilt after each eval. Board and my-evals queries do not grow per row. | Constant query count (at most 3 for my evals; board at most 1.2 per row plus 4) | API tests in `tests/api/test_board_perf.py` |
| Q-PERF-06 | API answers are fast. | p95 under 50 ms (target) | Target from the plan; not asserted by a test. Measured values are in CHUB-TST |
| Q-PERF-07 | Eval throughput is enough for a class. | Plan estimate: 40 entrants, 50 images, a small YOLO model at about 100 ms per image and about 4 s start-up take about 3 minutes on 2 core slots | Estimate from the plan. Measured eval time is in CHUB-TST; not measured on a real class |
| Q-PERF-08 | The hub never blocks on a student run. | No database write transaction spans a sandbox run (O-37); SQLite busy timeout 30 s | Fault tests (O-37) |

## Capacity {#sec:q-cap}

Table: Capacity requirements {#tbl:q-cap widths=11,40,29,20}

| ID | Requirement | Measure | Verification |
|---|---|---|---|
| Q-CAP-01 | The hub serves one class. | Design target 40 entrants; the offline rehearsal used 30 student accounts. A class of 40 on real hardware has not been run | Rehearsal (30), plan estimate (40) |
| Q-CAP-02 | Eval size is a teacher setting. | Images per eval 1 to 2000 (default 50); interval 2 to 1440 minutes (default 15) | Setting ranges in `hub/challenges.py`; unit and API tests (L-15) |
| Q-CAP-03 | Model size and shape are limited. | Per file and in total 50 MB by default (teacher setting 1 to 1024 MB); at most 200 files, depth 4, 256 KB `miner.py`; at most 300 boxes per image (setting 1 to 10000) | U tests (C-25, C-28, R-18) |
| Q-CAP-04 | Upload sizes are limited. | Photo 40 MB and 100 megapixels; avatar 5 MB and 25 megapixels; chat photo 10 MB; zip import 2 GB; validator photo 40 MB | Tests D-01, D-02, D-31, P-13, H-28, V-01 |
| Q-CAP-05 | Lists are bounded. | At most 200 pending sign-ups, 200 folders, 50 pins, 4 photos per message, 20 mentions, 4000 characters per message, 1000 pending validator photos | A tests (P-17, D-50, H-12, H-29, H-07, H-04, V-01) |
| Q-CAP-06 | Disk use is watched. | Below 5 GB free: no uploads or evals; below 1 GB: read-only; warning at 80% disk use | F tests (O-35), A test (D-48) |
| Q-CAP-07 | Group size is a teacher setting. | Minimum 1 to 20 (default 2), maximum 1 to 20 (default 4) | API tests (GR-03) |

## Reliability and recovery {#sec:q-rel}

Table: Reliability and recovery requirements {#tbl:q-rel widths=11,40,29,20}

| ID | Requirement | Measure | Verification |
|---|---|---|---|
| Q-REL-01 | A restart does not lose data or counted results. | SQLite WAL with full sync; files written tmp, fsync, rename; `quick_check` at start | F tests (O-23) |
| Q-REL-02 | A restart in the middle of an eval is safe. | The eval resumes on the same images before its deadline, otherwise grey "server restart"; checked at start and every 30 s | F and restart tests (L-29, O-22) |
| Q-REL-03 | Power loss leaves no orphans. | Containers with the label `chub.run` are removed at start; leases expire | kill -9 test (L-30) |
| Q-REL-04 | Clock jumps do not corrupt the schedule. | Forward: no catch-up, at most one eval; backward: eval numbers only rise; past the end: pause and ask | fake clock tests (L-26, L-27, O-49) |
| Q-REL-05 | Server faults are never the student's fault. | Engine, snapshot, scoring and harness faults give grey results, never zeros | S, U and fault tests (R-01 to R-03, O-55) |
| Q-REL-06 | A broken part degrades, it does not stop everything. | Gogs down: commits pause, evals continue; engine down: "Sandbox down", evals skipped; disk low: read-only | F tests (O-18, O-30, O-35) |
| Q-REL-07 | A damaged database can be recovered. | The bad file is moved aside; `chub restore --latest` restores; nightly backups 7 daily and 4 weekly | F tests (O-38, O-40) |
| Q-REL-08 | The hub runs unattended during a challenge. | Services restart after a crash (`Restart=on-failure`) but not after a configuration error (exit 3) | F test (O-19); systemd unit reviewed |
| Q-REL-09 | Long runs do not leak. | An overnight soak run recorded memory and disk growth | Soak run in the offline rehearsal; figures in CHUB-TST |

## Security {#sec:q-sec}

The controls are described in the Security Document (CHUB-SEC). The requirements here are the ones that other
requirements depend on.

Table: Security requirements {#tbl:q-sec widths=11,40,29,20}

| ID | Requirement | Measure | Verification |
|---|---|---|---|
| Q-SEC-01 | Student code runs only in the sandbox container. | No import, unpickle or `onnx.load` of student files on the host; the host only hashes bytes | Code inspection (D); escape suite (S) |
| Q-SEC-02 | The container is locked down. | No network, read-only root, all capabilities dropped, no new privileges, user 65534, memory equals swap, 512 processes, no-exec temporary folder of 256 MB | Escape suite `tests/escape` (47 tests), self-test probe (O-08) |
| Q-SEC-03 | A write request needs the custom header. | `X-CHUB: 1` on every non-GET; SameSite=Lax; no GET changes state | A test (S-03) |
| Q-SEC-04 | A resource a user may not see looks like a missing one. | Denied reads answer 404 | A tests (S-05, GR-30, H-31) |
| Q-SEC-05 | Sign-in is throttled. | 5 failures per 15 minutes per account and address; 50 per account | A tests (S-01, S-02) |
| Q-SEC-06 | Pages carry strict security headers. | CSP without inline script except one hashed boot script; frame ancestors none; nosniff; same-origin referrer; host allow-list | A tests (S-11, S-12) |
| Q-SEC-07 | Secrets stay secret. | Bot token in `config.toml` mode 0600, shown as its last 4 characters; never in URLs, logs or errors; diagnostics without secrets | U and A tests (G-27, O-57) |
| Q-SEC-08 | Changes are traceable. | Append-only audit log with hash chain | U test (A-08) |
| Q-SEC-09 | Backups can be encrypted. | AES-256-GCM, scrypt key (n = 2^15, r = 8, p = 1), 1 MB chunks each authenticated | A test (O-41) |
| Q-SEC-10 | The hub makes no outbound connection except to the school Gogs. | No telemetry; CSP `connect-src 'self'` for the browser | Air-gap install test (X); CSP test (S-11) |

## Usability and accessibility {#sec:q-use}

Table: Usability and accessibility requirements {#tbl:q-use widths=11,40,29,20}

| ID | Requirement | Measure | Verification |
|---|---|---|---|
| Q-USE-01 | Every user can choose a theme. | 9 themes (midnight, aurora, carbon, sunset, forest, ocean, sakura, paper, projector); per-user accent, density, text size, motion | UI tests (`test_all_themes_load_without_errors`) |
| Q-USE-02 | Text is readable in every theme. | WCAG AA contrast for all text and status pairs; status colours tell apart under colour-blind simulation | Theme check script (`tests/ui/theme_check.py`, `test_theme_check_passes`) |
| Q-USE-03 | The status meaning never changes. | Green counted, gold top, red own fault, grey not counted, amber waiting | UI tests; theme check |
| Q-USE-04 | TP, FP and FN are readable without colour. | Line styles and icons in the gallery | UI tests (O-53) |
| Q-USE-05 | The labeling tool works from the keyboard. | Keys 1–9, Enter, arrows, Ctrl+Z, Ctrl+Y, Ctrl+D, Ctrl+A, Ctrl+K in chat | UI tests |
| Q-USE-06 | Motion respects the user. | Reduced and off levels stop background animation; the browser setting is followed | UI test `test_reduced_motion_setting_stops_background` |
| Q-USE-07 | The page never scrolls sideways. | From 1024 px up and at 390 px phone width, also at 150% zoom on a projector | UI tests (O-33, O-59), site check |
| Q-USE-08 | Every message is plain English with an exact cause and a next step. | All texts in `static/texts/*.json`; every error code has a text | UI test `test_every_static_text_key_exists`; U test (O-58) |
| Q-USE-09 | The teacher sees what needs a decision. | The **Needs you** queue on Home | UI tests; not tested with a real teacher |

## Portability {#sec:q-por}

Table: Portability requirements {#tbl:q-por widths=11,40,29,20}

| ID | Requirement | Measure | Verification |
|---|---|---|---|
| Q-POR-01 | The hub runs on x86-64 Linux. | Portable Python 3.12 and a static container engine ship in the USB folder; no package is installed from the internet | Air-gap install on a machine without a network card (X) |
| Q-POR-02 | The hub runs on Windows 10 22H2 and Windows 11 through one WSL2 distribution built from the Linux release. | `install.bat`, `selftest.bat`, port forwarding, firewall rule, boot task | Parts tested in a Linux build; **not yet run on a real Windows PC** |
| Q-POR-03 | The site works in current browsers on desktop and phone. | Chrome and Edge 90+, Firefox ESR 115+, Safari 15+; layouts for 1280 px, 1024 px and 390 px | UI tests in Chromium; site check in Chromium, Firefox and WebKit on plain HTTP |
| Q-POR-04 | The data can move to another PC. | Backup, install, restore, calibrate | X test (O-42) |
| Q-POR-05 | ARM and other CPUs are refused clearly. | The installer stops with "needs x86-64" | X test (O-02) |

## Offline operation {#sec:q-off}

Table: Offline operation requirements {#tbl:q-off widths=11,40,29,20}

| ID | Requirement | Measure | Verification |
|---|---|---|---|
| Q-OFF-01 | The hub needs no internet at install or run time. | Everything is in the USB folder: program, Python, wheels, fonts, sandbox image, engine, emoji data, dev kit | Air-gap install and upgrade logs in `bundle/out` (X) |
| Q-OFF-02 | The pages load nothing from outside. | No CDN, no web fonts, no analytics; CSP allows only the hub's own origin | CSP test (S-11); UI tests |
| Q-OFF-03 | The hub works on plain HTTP. | No function that needs HTTPS is used without a fallback; HTTPS is optional | UI tests (S-14), site check |

## Maintainability {#sec:q-mnt}

Table: Maintainability requirements {#tbl:q-mnt widths=11,40,29,20}

| ID | Requirement | Measure | Verification |
|---|---|---|---|
| Q-MNT-01 | Texts, fonts and themes change without a rebuild. | Files in `static/texts`, `static/fonts`, `static/themes/<name>`; one text, one place | UI tests (O-51, O-52, O-58); `docs/EDITING.md` |
| Q-MNT-02 | Every rule has a test named after it. | 508 of 529 rule IDs have a test whose name carries the ID; the other 21 are listed in @tbl:gaps | Script over `tests/` (see @sec:gaps) |
| Q-MNT-03 | The code can be changed offline. | An offline dev kit ships in the USB folder | Dev-kit test `tests/bundle/devkit_test.sh` (X) |
| Q-MNT-04 | Behaviour changes start in the rule catalogue. | Rule row first, then test, then code | Project rule (`CLAUDE.md`); review |
| Q-MNT-05 | Time is injectable. | All logic uses `hub.clock`; tests use a fake clock | Code inspection; fake-clock tests (L rules) |

## Data retention and privacy {#sec:q-priv}

Table: Data retention and privacy requirements {#tbl:q-priv widths=11,40,29,20}

| ID | Requirement | Measure | Verification |
|---|---|---|---|
| Q-PRIV-01 | Retention is defined. | Predictions 180 days after finalize; rejected photo inbox 30 days; stale pending or rejected sign-ups 30 days; logs 5 × 5 MB; audit log and score summaries forever; messages forever | A and U tests (O-47, O-46, P-20, A-12) |
| Q-PRIV-02 | Personal data is limited. | Real name, nickname, class, Gogs name; no e-mail address; no telemetry | Schema review (CHUB-SDD) |
| Q-PRIV-03 | Removing a user keeps history but removes identity. | Anonymized as "Removed user #id" | A test (P-27) |
| Q-PRIV-04 | Photos carry no hidden personal data. | Metadata including GPS removed at upload and in chat | U and A tests (D-11, H-28) |
| Q-PRIV-05 | Contributed photos need consent and can be quarantined. | Consent tick; quarantine purged after 30 days | A tests (V-02, V-11) |
| Q-PRIV-06 | Hidden data is not exposed. | The final pool never reaches students before finalize; revealed only by the teacher's flag | A tests (S-06, F-19) |

# External interfaces {#sec:interfaces}

This chapter describes every way the hub talks to people, programs and machines: the pages, the web API, Gogs, the
sandbox, the files on disk, the settings file, the command line and the hardware. Developers and IT need it most.

## User interface {#sec:if-ui}

The hub is one web application with a page map per role (@fig:uimap). The teacher's tabs are Home, Board, Chat,
Images, Groups (group mode only) and Control. The student's tabs are Home, Board, Evals, My model, Chat and Group
(group mode only). The validator's tabs are Home, Board, Chat and Data. On a phone the tabs move to a bottom bar below
861 px (O-59).

![Page map of the hub: the pages each role can open, from sign-in to the admin pages](../assets/diagrams/dg-ui-map.png){#fig:uimap width=95%}

@tbl:pages lists every page address. `<slug>` is the short name of a challenge; `<n>` is an eval number.

Table: Pages by address and role {#tbl:pages widths=34,16,50}

| Address | Who | What it shows |
|---|---|---|
| `/setup` | nobody signed in | First start: setup code and first teacher |
| `/signin`, `/signup` | nobody signed in | Sign in; sign up |
| `/pending` | pending or rejected user | Waiting for approval, Gogs link steps, rejection reason |
| `/settings/password` | signed in | Forced or chosen password change |
| `/` | all | Home: First steps and Needs you (teacher), my challenge (student), desk (validator) |
| `/challenges`, `/c/<slug>` | all | Challenge list; one challenge with Join and rules |
| `/c/<slug>/board` | all | Leaderboard, chart, final ranking |
| `/tv/<slug>?k=<key>` | nobody (key in the link) | TV board, read only |
| `/chat` | all | Channels, messages, people, search |
| `/settings/appearance`, `/settings/gogs` | all | Theme options; the user's Gogs account |
| `/c/<slug>/evals`, `/c/<slug>/evals/<n>`, `/c/<slug>/evals/final/<n>` | student, teacher, validator by access | My evals, eval detail with gallery |
| `/c/<slug>/model`, `/c/<slug>/model/check`, `/c/<slug>/kit` | student | My model, Check repo result, student kit |
| `/c/<slug>/group` | student (group mode) | Group page: invites, leader |
| `/c/<slug>/validate`, `/validate/flags`, `/validate/notes`, `/validate/rerun` | validator, teacher | Code view, flags, mentor notes, audit re-run |
| `/c/<slug>/validate/contribute` | validator | Contribute photos |
| `/c/<slug>/validate/ties` | teacher | Tie-break overrides |
| `/images` | teacher | Image library and labeling window |
| `/c/<slug>/data/export` | teacher | YOLO export |
| `/c/<slug>/control` | teacher | Status card, everyday settings, checklist, Advanced, More tools |
| `/challenges/new` | teacher | New-challenge wizard |
| `/c/<slug>/groups` | teacher (group mode) | Groups |
| `/admin`, `/admin/classes`, `/admin/gogs`, `/admin/site`, `/admin/audit`, `/admin/health` | teacher | People, classes, Gogs, site, audit, health (also under `/c/<slug>/admin/…`) |
| `/c/<slug>/admin/entrants` | teacher | Entrants: baselines, ban |

A page the person may not see shows the normal "Page not found". The old `/c/<slug>/data/…` addresses forward to
`/images`.

## Web API {#sec:if-api}

The pages talk to the hub through a JSON web API under `/api/`. Every route is described in the API Reference
(CHUB-API); this section gives the rules that hold for all of them.

- **Routes.** The module `hub/api` registers 169 routes; `hub/app.py` adds `/api/health`, the static files and the page fallback. @tbl:apigroups counts the routes by group.
- **Session.** A cookie `chub_session` (HttpOnly, SameSite=Lax, Secure on HTTPS) carries the session. There are no API keys.
- **Write requests.** Every request that is not GET, HEAD or OPTIONS must carry the header `X-CHUB: 1`, or the hub answers 403 `csrf` (S-03).
- **Bodies.** JSON, at most 1,000,000 bytes, unknown keys refused with 400 `unknown_fields` (S-08). Uploads (photos, zip files, models, avatars) send the raw bytes as the body, with a limit per route; a larger body gives 413 `too_large`.
- **Errors.** A JSON object `{"error": "<code>", …}`. The code maps to a text `errors.<code>`; raw exceptions never reach the user. Status codes: 400 bad request, 401 signed out, 403 forbidden or waiting for approval or must change password, 404 not found or not allowed (S-05), 409 conflict, 413 too large, 421 unknown host name (S-12), 422 image refused, 429 too many tries (with `Retry-After`), 500 server error, 503 database busy (with `Retry-After`), 507 disk low or full (O-35, O-37).
- **Roles.** Each route names who may call it: anyone, a limited (pending) session, any active user, student, validator, teacher, or staff (teacher or validator). A wrong role gets 404 on a read and 403 on a write.
- **Caching.** Answers under `/api/` carry `Cache-Control: no-store` unless the route sets its own (eval images use `private, max-age=86400`). Built assets are immutable; other static files revalidate.
- **Poll.** One endpoint `/api/poll` gives all live changes with an ETag or cursor and answers 304 when nothing changed; the interval is set by the server (3 s, 30 s, up to 60 s, with jitter) (H-15).

Table: API routes by group (`hub/api`) {#tbl:apigroups widths=22,10,68}

| Group (path after `/api/`) | Routes | What they do |
|---|---|---|
| `challenges/…` | 56 | Challenge list, create, settings, lifecycle, evals, board, groups, entrants, flags, export, TV link |
| `gt/…` | 27 | Images, labels, pools, imports, contributions, pre-labels |
| `library/…` | 13 | Image library: folders, listing, bulk actions, ids |
| `users/…`, `me/…` | 10 and 6 | People admin; own account, password, Gogs link, avatar |
| `channels/…`, `messages/…`, `chat`, `attachments`, `notifications` | 10, 4, 1, 1, 2 | Channel, messages, search, photos, notifications |
| `admin/…` | 9 | Site settings, Gogs, audit, health, calibrate, backup passphrase |
| `groups/…` | 8 | Group pages and actions |
| `commits/…`, `entrants/…`, `evals/…`, `results/…` | 3, 2, 1, 1 | Commit, entrant actions, eval image, result detail |
| `setup`, `login`, `logout`, `signup`, `state`, `home` | 1 each (signup 2) | Account entry, bootstrap state, Home |
| `classes/…`, `jobs`, `poll`, `tv/…`, `blob`, `flags`, `sample-image` | 2, 1, 1, 1, 1, 1, 1 | Class list, job status, poll, TV board, blobs, flags, sample image |

## Gogs interface {#sec:if-gogs}

The hub reads Gogs through its API version 1 and through git over HTTP, always as the **challenge-bot** account with
its token (`Authorization: token <token>`; a token in the query string is ignored by Gogs and is never used).

Table: How the hub uses Gogs {#tbl:gogsif widths=30,70}

| Use | Calls |
|---|---|
| Who am I (token check) | `GET /user` (401 means the token is refused, G-25) |
| Find a user or organization | `GET /users/{name}`; `GET /orgs/{name}/teams` (an organization has a non-empty team list) |
| Public organization memberships (information only) | `GET /users/{name}/orgs` |
| Repository facts | `GET /repos/{owner}/{repo}` (id, owner, default branch, fork, mirror, private, empty) |
| Branches and heads | `GET /repos/{owner}/{repo}/branches`, `…/branches/{name}` |
| The `.verify` file | `GET /repos/{owner}/{repo}/raw/{ref}/{path}`; `GET …/contents/{path}` for near misses |
| Collaborator check | `GET …/collaborators/{user}` (needs rights; the hub uses the repository's `can_pull` instead) |
| Fetching a commit | git over HTTP to `<base>/<owner>/<repo>.git`, user name and token as HTTP basic credentials, one SHA, shallow |

Timeouts are 3 s to connect and 20 s to read (G-24). The hub never writes to Gogs, needs no webhook and no admin token.
The facts behind these calls were observed on Gogs 0.14.4 (`docs/gogs-facts.md`).

## Sandbox interface {#sec:if-sandbox}

A student's model is a `miner.py` with `class Miner` and the ONNX weights, run by the harness `sandbox_image/harness.py`
in a container made from the image `chub-sandbox:1`.

**The miner contract (SN44 public interface).**

- `Miner(path_hf_repo)`: the constructor receives the submission folder (`/submission`, read only).
- `predict_batch(batch_images, offset, n_keypoints)`: the hub passes a list of one BGR `uint8` image (height × width × 3); the miner returns a list of one frame: `{"frame_id": 0, "boxes": [{"x1", "y1", "x2", "y2", "cls_id", "conf"}], …}`.
- All code is in `miner.py`; packages available are numpy, opencv-python-headless, onnxruntime, pillow and pydantic (pinned in `sandbox_image/requirements.in`).

**The protocol.** The hub and the harness talk over the container's standard input and output as frames: a 4-byte
big-endian length and a payload. The harness moves the real descriptors to high, close-on-exec numbers and points the miner's
standard output at standard error before the miner is imported, so printing cannot corrupt the protocol (R-21).

Table: Protocol operations {#tbl:protocol widths=14,40,46}

| Operation | Direction | Meaning |
|---|---|---|
| `hello` | harness to hub | First frame after start: version and thread count |
| `echo` | hub to harness, then reply | Calibration with a zero payload (5 samples, the median is the overhead that is subtracted from every timing) |
| `init` | hub to harness | Import `miner.py` and build `Miner`; replies `import_error` or `init_error` on failure |
| `predict` | hub to harness | One image (raw JPEG bytes); the reply carries the frame or a failure category |
| `bye` | hub to harness | End; the reply carries the peak memory |

Every request carries a sequence number that the reply repeats, so a desynchronised stream is detected. The largest
frame from the harness is 16 MB; the largest to the harness is 64 MB. The failure categories on the wire are
`import_error`, `init_error`, `crash`, `bad_output`, `bad_input` and `protocol`; death of the process is seen by the hub
as end of stream and classified there (out of memory, exited, crash).

The container limits are in the Security Document (CHUB-SEC). The student kit (`student_kit/`) holds a template
`miner.py`, `local_check.py` (the same score as the board on the public sample images) and a README.

## Files and folders {#sec:if-files}

Table: Folders on the hub PC (Linux paths; on Windows the same paths exist inside the WSL2 distribution `chub`) {#tbl:folders widths=36,64}

| Path | Content |
|---|---|
| `/opt/challenge-hub/current` | The installed program (a link to the active release); `releases/` keeps the previous one for rollback |
| `/opt/challenge-hub/data` | Mode 0700, owned by the user `chub`: `hub.sqlite` (database), `blobs/` (files by hash), `snapshots/` (committed models), `tmp/`, `watch/`, `certs/`, `config.toml`, `hub.lock`, `SETUP_CODE.txt` (until used) |
| `/opt/challenge-hub/backups` | `.chubbak` backup files, mode 0600 |
| `/opt/challenge-hub/logs` | `hub.log` and `engine.log` |
| `/opt/challenge-hub/engine` | The private container engine's data (images and containers) |
| `/run/chub-engine.sock` | The engine's socket (group `chub`) |
| `ChallengeHub-<version>` (USB folder) | `linux/`, `windows/`, release payload, `MANIFEST.sha256`, student kit, dev kit |

## Settings file `config.toml` {#sec:if-config}

Settings that need a restart are in `data/config.toml` (mode 0600). Everything else is in the database and is changed on
the web pages. A wrong value stops the service with exit code 3 and a message (O-19).

Table: Keys of `config.toml` {#tbl:config widths=26,18,56}

| Key | Default | Meaning |
|---|---|---|
| `[server] host` | `0.0.0.0` | Listen on all network cards |
| `[server] port` | 8090 | Web port |
| `[server] https_cert`, `https_key` | empty | Paths for HTTPS; or put `cert.pem` and `key.pem` in `data/certs/` |
| `[server] log_level` | `info` | Log detail |
| `[site] timezone` | empty | Site time zone (empty: the computer's) |
| `[gogs] base_url` | empty | Gogs address |
| `[gogs] aliases` | empty list | Other addresses of the same Gogs |
| `[gogs] bot_user` | `challenge-bot` | The bot's user name |
| `[gogs] bot_token` | empty | The bot's token (set from **Admin › Gogs**; secret) |
| `[engine] docker` | `docker` | Container CLI path |
| `[engine] host` | empty | Engine socket, for example `unix:///run/chub-engine.sock` |
| `[engine] sandbox_image` | `chub-sandbox:1` | Sandbox image name |
| `[engine] eval_cores` | empty list | Cores the sandbox may use (empty: all but core 0) |
| `[backup] passphrase` | empty | Optional backup passphrase (secret; losing it means no restore) |

## Command line `chub` {#sec:if-cli}

On Linux type `sudo chub <command>`; on Windows type `wsl -d chub -u root -- chub <command>`.

Table: The `chub` command {#tbl:cli widths=36,64}

| Command | What it does |
|---|---|
| `chub status` | Running state, address, sandbox state, last backup |
| `chub start`, `chub stop`, `chub restart` | Start or stop the engine and the hub |
| `chub logs hub`, `chub logs engine` | Last 100 lines of a log (`-f` follows) |
| `chub selftest` | Test the machine: engine, sandbox limits, sample miner |
| `chub backup [FOLDER]` | One `.chubbak` file; `--passphrase` encrypts |
| `chub restore FILE` or `--latest` | Restore a backup (asks for a passphrase if encrypted) |
| `chub upgrade FOLDER`, `chub rollback` | Install a newer version; go back |
| `chub reset-teacher NAME` | Temporary password for a teacher |
| `chub setup-code` | Show the first-teacher setup code |
| `chub https off` | Switch HTTPS off |
| `chub set-port 8091` | Change the web port |
| `chub use-crun` | Use the fallback sandbox runtime when the self-test says the limits fail |
| `chub diagnostics` | Zip with no passwords or tokens |

Exit codes of the service: 0 normal stop, 3 configuration error (no restart loop), 4 a second hub on the same data
folder (O-19, O-20).

## Hardware {#sec:if-hw}

The hub PC is a normal x86-64 computer (see @tbl:env). The hub uses no GPU, no USB device other than the install stick, and
no special network equipment. The classroom TV is any screen with a browser that can open the TV link.

# Acceptance criteria {#sec:accept}

This chapter is the checklist a school uses to accept the hub after installation and before the first real challenge.
The teacher and school IT tick the boxes. A box is ticked only when the person has seen the result on the real hub PC.
The criteria that depend on a real Windows PC, the real school Gogs or a real class cannot be ticked from the
evidence in this project (see @sec:unverified).

## Installation (CHUB-INS)

- [ ] The installer ran without a FAIL line and ended with the web address and the setup code (O-01, O-03, O-11, O-12).
- [ ] `chub selftest` passes every check, including the network, read-only, user, memory, process and CPU checks (O-08).
- [ ] **Admin › Health › Calibrate** passes and the echo baseline is shown.
- [ ] The hub PC does not sleep, and its clock and time zone are right (O-16, O-24, O-48).
- [ ] On Windows only: `selftest.bat` prints PASS, and the firewall rule and boot task exist (O-04, O-21, O-28).
- [ ] The hub is reachable from a student PC and a phone by IP address, on port 8090.

## Accounts and Gogs

- [ ] The first teacher was created with the setup code and the code file is gone (P-01).
- [ ] **Admin › Gogs** shows **Connected** with the real challenge-bot token (G-25, G-26).
- [ ] A test student signed up, linked Gogs with `.verify`, and was approved (P-18, G-06 to G-11).
- [ ] Sign-in is throttled after 5 wrong tries, and the limits per address are switched off if the whole class shares one address (S-01, S-02).

## Challenge

- [ ] A test challenge was made with the wizard and opened (L-01).
- [ ] A test model was committed, passed the load test and became active (C-33).
- [ ] An eval ran, the board shows the card, and the score equals the score of `local_check.py` on the sample images.
- [ ] A model that crashes and a model that is too slow show a red card and the right reason (R-08, R-10).
- [ ] The final eval ran, Finalize worked and the grade CSV opens in a spreadsheet program (F-01, F-22).

## Safety

- [ ] A test miner that tries the network, reads host files and forks many processes is contained (the escape suite on this machine, or `chub selftest`) (R-24, O-08).
- [ ] The student guide's `.verify` and repository rules were tested with a real Gogs repository.
- [ ] A nightly backup exists, and a restore drill on a spare PC worked (O-39, O-42).
- [ ] The backup passphrase (if used) is written on paper and kept with the backup stick (O-41).
- [ ] Gogs is version 0.14.4 or newer (`docs/it-request-gogs.md`).

## Looking after it

- [ ] The teacher knows where **Needs you**, **Health** and **Audit** are.
- [ ] The teacher can reset a student's password and a teacher's password (P-05, P-06).
- [ ] The teacher has a plan for the end: stop, final review, finalize, export (@sec:uc-end).

# Traceability {#sec:trace}

This chapter connects each requirement to the design that realises it and to the tests that check it, and it lists, without
softening, what has no test named after it. Reviewers and developers need it most.

## Rule coverage {#sec:coverage}

@tbl:cov counts, for each section of the rule catalogue, how many rules have at least one test whose name carries the
rule ID, and in which test folder. The counts come from a script that reads the test names in `tests/`; it counts a rule
once per folder. A rule with a named test has a test written for it; the table does not say that the test is complete.

Table: Rules and the tests named after them, by section {#tbl:cov widths=7,22,7,9,7,7,7,7,7,7,7}

| Section | Name | Rules | With a named test | unit | api | e2e | escape | fault | ui | bundle |
|---|---|---|---|---|---|---|---|---|---|---|
| P | Accounts | 31 | 31 | 0 | 29 | 0 | 0 | 0 | 2 | 0 |
| G | Gogs ownership and repos | 33 | 32 | 8 | 5 | 26 | 0 | 0 | 0 | 0 |
| C | Commit flow | 41 | 41 | 17 | 19 | 7 | 0 | 0 | 0 | 0 |
| E | Enrollment | 11 | 11 | 0 | 11 | 0 | 0 | 0 | 0 | 0 |
| GR | Group mode | 30 | 30 | 0 | 24 | 6 | 0 | 0 | 0 | 0 |
| S | Web security | 14 | 14 | 0 | 13 | 0 | 0 | 0 | 1 | 1 |
| L | Lifecycle and scheduler | 42 | 42 | 9 | 35 | 0 | 0 | 1 | 1 | 0 |
| I | Eval images | 18 | 18 | 1 | 17 | 0 | 0 | 0 | 0 | 0 |
| R | Sandbox run outcomes | 34 | 33 | 22 | 8 | 0 | 15 | 0 | 0 | 0 |
| M | Scoring math | 16 | 15 | 14 | 3 | 0 | 0 | 0 | 0 | 0 |
| W | Window and ranking | 17 | 17 | 12 | 8 | 0 | 0 | 0 | 0 | 0 |
| T | Latency streak | 15 | 15 | 8 | 8 | 0 | 0 | 0 | 2 | 0 |
| B | Tie-break | 20 | 20 | 15 | 5 | 1 | 0 | 0 | 0 | 0 |
| F | Final eval | 22 | 22 | 0 | 22 | 0 | 0 | 0 | 1 | 0 |
| D | GT images and labels | 60 | 60 | 27 | 36 | 0 | 0 | 0 | 3 | 0 |
| V | Validator contributions | 15 | 15 | 0 | 14 | 0 | 0 | 0 | 1 | 0 |
| H | Channel and notifications | 38 | 37 | 0 | 36 | 0 | 0 | 0 | 3 | 0 |
| A | Settings audit | 13 | 13 | 0 | 13 | 0 | 0 | 0 | 0 | 0 |
| O | Operations | 59 | 42 | 4 | 7 | 2 | 3 | 12 | 8 | 12 |
| **All** | | **529** | **508** | **137** | **313** | **42** | **18** | **13** | **22** | **13** |

Of the 529 rules, **508 have a test named after their ID**. @tbl:testfiles shows in which files those tests are.

Table: Test files that carry rule IDs, by rule section {#tbl:testfiles widths=9,22,69}

| Section | Name | Test files (number of tests named by a rule ID of the section) |
|---|---|---|
| P | Accounts | `api/test_accounts.py` (25), `api/test_gaps_accounts.py` (15), `ui/test_fresh_install.py` (6), `ui/test_pending_page.py` (1), `ui/test_sitecheck_empty.py` (1), `api/test_rehearsal_fixes.py` (1) |
| G | Gogs ownership and repos | `e2e/test_gogs_flows.py` (39), `unit/test_gogs_url.py` (19), `api/test_gaps_accounts.py` (8), `api/test_challenge_setup.py` (3), `unit/test_fetch_rules.py` (3) |
| C | Commit flow | `unit/test_fetch_rules.py` (47), `api/test_rules_more.py` (14), `e2e/test_gogs_flows.py` (9), `api/test_gaps_commits_groups.py` (8) |
| E | Enrollment | `api/test_gaps_accounts.py` (6), `api/test_challenges_groups.py` (6), `api/test_rules_more.py` (1) |
| GR | Group mode | `api/test_gaps_commits_groups.py` (18), `api/test_challenges_groups.py` (12), `e2e/test_gogs_flows.py` (6), `api/test_challenge_setup.py` (2), `api/test_rules_more.py` (2), `api/test_channel.py` (1) |
| S | Web security | `api/test_accounts.py` (10), `api/test_gaps_accounts.py` (9), `ui/test_plain_http.py` (2), `ui/test_sitecheck_empty.py` (1), `api/test_ops_rules.py` (1), `api/test_channel.py` (1) and 1 more |
| L | Lifecycle and scheduler | `api/test_gaps_lifecycle.py` (16), `api/test_pools_auto.py` (16), `api/test_challenges_groups.py` (9), `unit/test_schedule.py` (9), `api/test_eval_cycle.py` (7), `api/test_rules_more.py` (5) and 5 more |
| I | Eval images | `api/test_gaps_lifecycle.py` (8), `api/test_gt.py` (7), `api/test_eval_cycle.py` (3), `api/test_challenge_setup.py` (1), `api/test_rules_more.py` (1), `api/test_challenges_groups.py` (1) and 2 more |
| R | Sandbox run outcomes | `unit/test_sandbox_driver.py` (25), `escape/test_escape.py` (20), `unit/scoring/test_scoring_parse.py` (14), `api/test_gaps_lifecycle.py` (13), `api/test_board_perf.py` (1), `api/test_eval_cycle.py` (1) and 1 more |
| M | Scoring math | `unit/scoring/test_scoring_sn44.py` (20), `unit/scoring/test_scoring_coco_parity.py` (11), `unit/scoring/test_scoring_bootstrap.py` (10), `unit/scoring/test_scoring_compose.py` (9), `api/test_challenges_groups.py` (2), `api/test_rules_more.py` (1) and 1 more |
| W | Window and ranking | `unit/scoring/test_scoring_window.py` (26), `api/test_gaps_commits_groups.py` (5), `api/test_eval_cycle.py` (2), `api/test_rules_more.py` (2), `api/test_challenges_groups.py` (1) |
| T | Latency streak | `unit/scoring/test_scoring_latency.py` (15), `api/test_gaps_lifecycle.py` (7), `ui/test_gaps_ui.py` (1), `ui/test_rehearsal_fixes_ui.py` (1), `api/test_ops_rules.py` (1), `api/test_eval_cycle.py` (1) and 2 more |
| B | Tie-break | `unit/scoring/test_scoring_similarity.py` (31), `api/test_gaps_commits_groups.py` (6), `api/test_gaps_final.py` (2), `e2e/test_gogs_flows.py` (2), `api/test_rules_more.py` (1) |
| F | Final eval | `api/test_gaps_final.py` (37), `api/test_rules_more.py` (6), `api/test_eval_cycle.py` (2), `api/test_challenges_groups.py` (2), `ui/test_rehearsal_fixes_ui.py` (1), `api/test_rehearsal_fixes.py` (1) |
| D | GT images and labels | `api/test_gt.py` (33), `unit/test_yolo_io.py` (31), `unit/test_images.py` (25), `api/test_library.py` (24), `ui/test_library.py` (6), `api/test_gaps_lifecycle.py` (4) and 2 more |
| V | Validator contributions | `api/test_gt.py` (17), `ui/test_validator_contribute.py` (2) |
| H | Channel and notifications | `api/test_channel.py` (44), `ui/test_gaps_ui.py` (4), `api/test_rules_more.py` (2), `ui/test_chat_page.py` (1), `ui/test_plain_http.py` (1), `api/test_challenges_groups.py` (1) |
| A | Settings audit | `api/test_gaps_accounts.py` (8), `api/test_ops_rules.py` (4), `api/test_rules_more.py` (4), `api/test_channel.py` (2), `api/test_accounts.py` (1), `api/test_gt.py` (1) and 1 more |
| O | Operations | `fault/test_faults.py` (48), `ui/test_gaps_ui.py` (21), `bundle/test_ops.py` (19), `api/test_gaps_accounts.py` (13), `unit/test_backup_crypt.py` (6), `fault/test_engine_disk.py` (6) and 9 more |

## Rules without a test named after the ID {#sec:gaps}

Twenty-one rules have no test whose name carries the ID. @tbl:gaps says how each of them is checked, or that it is not.

Table: The 21 rules with no test named after their ID {#tbl:gaps widths=9,28,63}

| ID | Rule in short | How it is checked and what is missing |
|---|---|---|
| G-30 | A proxy that answers 413 on a push | Documentation rule only (student guide, teacher zip upload, IT request). No test is possible without the school's proxy |
| R-28 | A model that needs a fixed input size | The hint "inputs are any size ≤ 1920" is part of the student kit; no test names this rule |
| M-16 | Latency is a gate only, not part of the score | A design statement; marked "—" in the catalogue. The score tests never include latency, but no test is named after it |
| H-38 | Search page behaviour (Ctrl+K, chips, jump) | Covered by browser tests in `tests/ui/test_chat_page.py` under a section heading "search (H-34 … H-38)"; the test names carry H-34 only |
| O-02, O-03 | ARM CPU stops; no administrator rights | Air-gap install drill `tests/bundle/airgap_test.sh` (refusals); logs in `bundle/out` |
| O-07 | An existing Docker is not disturbed | Air-gap install drill (own socket and pid file) |
| O-10, O-11, O-12 | Data on a RAM disk or share; low disk; port in use | Air-gap install drill refusals |
| O-14 | Installer run twice is a repair or upgrade | Air-gap install drill (second run, upgrade, rollback logs) |
| O-04, O-05, O-06 | Windows: virtualization off or WSL blocked; reboot during WSL install; an existing `.wslconfig` | `selftest.ps1` and `install.ps1` exist and the root file system was tested in Linux; **not run on a real Windows PC** |
| O-21 | The WSL distribution stopped | Boot task and keep-alive exist in `bundle/windows`; **not run on a real Windows PC** |
| O-09 | AppArmor or SELinux detected, crun fallback | Information line in the installer and `chub use-crun`; no test, not exercised on a machine with AppArmor or SELinux enforcing |
| O-13 | Path with spaces or non-ASCII | Fixed install paths; no test |
| O-15 | Antivirus start-up timing check and exclusions guide | Windows only; **not run on a real Windows PC** |
| O-26, O-27, O-28 | LAN IP change, hostname access, firewall rule | Install-time behaviour; no automated test names these rules; **the Windows part has not been run on a real Windows PC** |

## From requirements to design and tests {#sec:req-trace}

@tbl:reqtrace links the capability areas to the design documents and the main test folders. The design documents follow
the outlines of the manual set: the Software Architecture Document (CHUB-SAD) and the Software Design Document (CHUB-SDD).

Table: Capability areas, design and tests {#tbl:reqtrace widths=10,24,34,32}

| Area | Rule sections | Design (document, chapter) | Main tests |
|---|---|---|---|
| AUTH | P, S | CHUB-SDD Module designs (accounts, security); CHUB-SAD Cross-cutting concepts | `tests/api/test_accounts.py`, `test_gaps_accounts.py`; `tests/unit/test_text_files.py` |
| GOGS | G, GR | CHUB-SDD Module designs (Gogs client, watch); CHUB-SAD Runtime views | `tests/unit/test_gogs_url.py`, `tests/e2e/test_gogs_flows.py` |
| COMMIT | C | CHUB-SDD Module designs (fetch, commits), State machines; CHUB-SAD Runtime views (commit) | `tests/unit/test_fetch_rules.py`, `tests/api/test_rules_more.py`, `tests/e2e/test_full_flow.py` |
| ENTRY | E, GR | CHUB-SDD Module designs (entrants, groups) | `tests/api/test_challenges_groups.py`, `test_gaps_commits_groups.py` |
| CHAL | L | CHUB-SDD Algorithms (scheduler), State machines; CHUB-SAD Solution strategy | `tests/api/test_gaps_lifecycle.py`, `tests/unit/test_schedule.py`, `tests/ui/test_control_and_wizard.py` |
| IMG | D, I, L, V | CHUB-SDD Module designs (images, GT), Algorithms (sampler, auto-split, pHash) | `tests/unit/test_images.py`, `test_yolo_io.py`, `tests/api/test_gt.py`, `test_library.py`, `test_pools_auto.py` |
| RUN | R, T, O | CHUB-SAD Building blocks (sandbox); CHUB-SDD Interfaces (sandbox protocol); CHUB-SEC Controls | `tests/escape/test_escape.py`, `tests/unit/test_sandbox_driver.py`, `test_runslots.py` |
| SCORE | M, W, B, T | CHUB-SDD Algorithms (scoring, window, tie-break, bootstrap) | `tests/unit/scoring/*` |
| BOARD | W, T, S | CHUB-SAD Solution strategy (precomputed snapshot, one poll); CHUB-SDD Module designs (board, gallery) | `tests/api/test_eval_cycle.py`, `test_board_perf.py`, `tests/ui/test_board_interactions.py` |
| FINAL | F, GR | CHUB-SAD Runtime views (final); CHUB-SDD State machines | `tests/api/test_gaps_final.py` |
| VAL | V, B, C | CHUB-SDD Module designs (integrity, contributions) | `tests/api/test_gt.py`, `test_rules_more.py`, `tests/ui/test_validator_contribute.py` |
| CHAT | H | CHUB-SDD Module designs (channel, notifications) | `tests/api/test_channel.py`, `tests/ui/test_chat_page.py` |
| ADM | A, P | CHUB-SDD Module designs (audit, admin); CHUB-SAD Cross-cutting concepts (audit hash chain) | `tests/api/test_gaps_accounts.py`, `test_ops_rules.py` |
| OPS | O | CHUB-SAD Deployment; CHUB-OPS; CHUB-INS | `tests/bundle/*`, `tests/fault/*`, `tests/api/test_ops_rules.py`, `tests/unit/test_backup_crypt.py` |
| UI | O, P, S | CHUB-SAD Cross-cutting concepts (texts, themes, accessibility); CHUB-DEV Frontend | `tests/ui/*`, `tests/sitecheck/*` |

## What the evidence does not cover {#sec:notcovered}

- The Windows installation path, the Windows self-test, the firewall rule, the boot task and the antivirus check have not been run on a real Windows PC.
- The hub has not been connected to the real school Gogs. Proxy body limits, organization rules and the real account list are unknown (G-30, GR-21).
- No real class has used the hub. Class-size capacity above the 30 simulated students of the rehearsal, and usability with real teachers and students, are not measured.
- No independent external security review is recorded in the repository. The Security Document (CHUB-SEC) describes the controls and their tests; it is not a penetration test.
- Timing and calibration were done on one kind of machine; other CPUs may need a different latency limit.
- Requirements marked as targets in Chapter 5 (page switch, API p95) are not asserted by a test.

# Glossary {#sec:glossary}

This chapter explains the terms of this document in alphabetical order. The terms of the product are used exactly as in
all Challenge Hub documents.

Table: Glossary {#tbl:glossary widths=22,78}

| Term | Meaning |
|---|---|
| after (score) | The score after θ and β: `after = β·max(max(raw−θ,0), floor)`. The card shows `raw → after` |
| audit log | The append-only list of every state-changing action, chained by hashes |
| baseline | A stock model (for example a small YOLO) that the teacher uploads. It runs every eval as a shadow entrant and gets a "baseline" chip when a student's model matches it |
| β (beta) | A multiplier applied after θ in the score, default 1 |
| bootstrap interval | A 95% range of the final score made by resampling the images (B = 1000) |
| capability requirement | A requirement `F-<AREA>-NN` that says what the hub can do |
| card colours | green counted, gold best in that eval, red own fault, grey not counted |
| challenge | One competition (like an SN44 element) |
| challenge-bot | The normal Gogs account the hub uses to read repositories; its **token** is its key |
| class (object class) | A kind of object the detector finds (for example apple). The class list is ordered; the first class has id 0 |
| commit | Choosing a Gogs commit (SHA) as the active model; the hub fetches, checks and test-starts it |
| content hash | The hash of the `miner.py` hash and the model hash; identifies a model regardless of its repository |
| CSP | Content Security Policy: a header that tells the browser which scripts and resources a page may load |
| eval | One cycle: the same N live images for every active model, every X minutes |
| entrant | Who competes: one student (individual mode) or one group (group mode) |
| final eval | One run on the hidden final pool after the end |
| first-seen | When the hub first saw a model in a repository; used to order copies |
| floor | The lowest value `after` can take when the model passes θ, default 0 |
| FP (false positive) pillar | The score part for false alarms: `100·max(0, 1−FPPI/10)`, with FPPI = false positives per image |
| Gogs | The school's git server where students keep their code |
| GREY | An outcome that is not counted (server fault and similar): the streak is untouched |
| group, leader | Group mode: the team, and the one member who commits |
| GT (ground truth) | The correct boxes of an image, made by the teacher |
| hub PC | The computer (Linux, or Windows with WSL2) that runs the hub |
| IDOR | Insecure direct object reference: reading another person's data by guessing an identifier. The hub answers 404 |
| image library | The **Images** tab: all photos, folders, labels, review, sending to pools |
| IoU | Intersection over union: how much two boxes overlap, from 0 to 1 |
| latency dot | The corner dot of a card: green pass, 1/2/3 fails in a row, red-x bad output, grey not measured |
| LAT | A latency failure: the score is kept and the dot goes up by 1 |
| mAP50 | Mean average precision at IoU 0.5 (SN44 style uses an adaptive threshold) |
| miner | The entrant's `miner.py` plus `.onnx` model (the SN44 miner contract) |
| model hash | The hash of the sorted hashes of the `.onnx` files |
| Needs you | The teacher's Home queue |
| official / provisional | A window score is official once the minimum evals are reached, otherwise provisional |
| ONNX | A file format for a trained model; the host only hashes it, the sandbox loads it |
| pillar | One part of the raw score (mAP or false positives) with its weight |
| pool | Where an image is used: Sample (public), Live (evals), Final (hidden) |
| quality requirement | A requirement `Q-<CATEGORY>-NN` that says how well the hub works |
| raw (score) | The weighted pillars before θ and β |
| RED | An own-fault outcome: score 0, counted |
| reviewed | A label a person accepted; only reviewed images can go into a pool |
| rule | One behaviour rule with an ID of `docs/edge-cases.md` (for example `C-08`) |
| sandbox | The locked container a miner runs in; the sandbox engine is the hub's own `chub-engine` |
| SHA | The 40-character identifier of a git commit |
| SN44 | Bittensor subnet 44, TurboVision, the competition the hub is modelled on |
| teacher, student, validator | The three roles (a validator is a senior who audits and mentors) |
| θ (theta) | The score a model must beat before it earns points; default 40, never below the empty-model score |
| tie-break | The SN44 copy rule: same model hash or the same scores on common evals, then first-seen decides the order |
| token | A long secret code that proves who is calling; the bot token lives in `config.toml` |
| TV link | A read-only board link for the classroom screen |
| use case | A story of how an actor reaches a goal, `UC-NN` |
| USB folder | The offline install folder `ChallengeHub-<version>` |
| verify (`.verify`) | A file with a one-time code that proves a student owns a Gogs account |
| window score | The mean of the last K counted evals |
| WSL2 | Windows Subsystem for Linux 2: how the hub runs on Windows |
