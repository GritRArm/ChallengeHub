---
id: CHUB-TST
title: Test Plan and Test Report
subtitle: How Challenge Hub was tested, what was found and fixed, and what is still untested
version: 1.0
date: 2026-12-02
status: Issued for review
audience: The teacher who owns the hub, developers, and school IT
history:
  - 1.0 | 2026-12-02 | Challenge Hub project | First issue
---

# Scope {#sec:scope}

This report says how Challenge Hub 1.0 was tested, what the tests found, what was fixed, and what has not been tested
yet. The owner reads it before the first real class; a developer reads it before changing the code; school IT reads the
acceptance checklist.

The tests cover the whole product: the hub (Python), the web pages (Svelte), the sandbox that runs student models, the
Gogs connection, the USB installer, and the documents' promises. Every behaviour rule in `docs/edge-cases.md` has an ID
(for example `C-08`), and a test that checks a rule carries that ID in its name.

# Test strategy {#sec:strategy}

The tests are layered, as shown in @fig:levels. Fast tests check every rule with a fake clock and fake Gogs; slower
tests use real parts (Gogs 0.14.4 in Docker, the real sandbox, real YOLO models, three browser engines); the last layer
is an offline rehearsal of a whole class on a network with no internet.

![Test levels: from unit tests to the offline school rehearsal](../assets/diagrams/dg-test-levels.png){#fig:levels width=95%}

Table: Test environments {#tbl:env widths=26,74}

| Environment | What it is |
|---|---|
| Dev machine | x86-64 Linux, 14 cores, shared with other heavy work (load often 10 or more); Python 3.12 virtual environment; Node only for the web build |
| Fake world | the hub in-process with a fake clock, fake Gogs and a fake sandbox (`tests/ui/seed_demo.py`, `tests/api`) |
| Real parts | Gogs 0.14.4 container (`tests/e2e/gogs_dev.py`), the sandbox image `chub-sandbox:1`, YOLO11n and YOLO26n ONNX models |
| Air-gapped machine | a container with no network card, installed only from the USB folder (`tests/bundle/airgap_test.sh`) |
| Offline school LAN | network 192.168.45.0/24 with no route out; a fresh "hub PC" at .10 installed from the USB folder, Gogs at .220 (`tests/rehearsal/lan.sh`) |
| Browsers | Chromium 159, Firefox 159 and WebKit 27 (Playwright), on plain HTTP under a LAN address |

# Test suites {#sec:suites}

@tbl:suites lists every automated suite, counted with `pytest --collect-only` on 2026-12-02.

Table: Automated suites {#tbl:suites widths=16,10,74}

| Suite | Tests | What it checks |
|---|---|---|
| `tests/unit` | 923 | scoring maths (pycocotools parity, SN44 formulas), parsing of model output, window, latency, tie-break, file rules, Gogs client, sandbox driver, texts |
| `tests/api` | 451 | every API route and rule on a temporary database: roles, the 404 rule, commits, groups, lifecycle, finals, channel, audit |
| `tests/fault` | 62 | `kill -9` mid-eval and fast restarts, disk full, clock jumps, engine down, Gogs down, corrupt database, two hubs on one folder |
| `tests/escape` | 48 | the sandbox: no network, no labels or token, fork and memory bombs, protocol abuse, symlinks, `.so` files, huge repos |
| `tests/e2e` | 53 | real Gogs 0.14.4 and the real sandbox with YOLO: sign-up, verify, commit, eval, preflight, private repos, organisations |
| `tests/ui` | 253 | the pages on the real backend in Chromium: every role, both widths, plain HTTP, empty hubs, chat, library, control, board |
| `tests/bundle` | 20 | backup, restore, upgrade guard and rollback; plus the shell tests `airgap_test.sh`, `devkit_test.sh`, `wsl_rootfs_test.sh` |
| **Total** | **1,810** | |

Two tools check the whole site by clicking (they are not pytest suites): `tests/sitecheck` (every role on every page at
1280 and 390 px, 24 real click flows, and every page of a young hub in six states) and `tests/rehearsal` (the offline
class). Both are described in @sec:repeat.

# Rule coverage {#sec:coverage}

`docs/edge-cases.md` holds 529 rules. `tools/rule_coverage.py` reports every rule section as covered; 508 rules have a
test whose name carries the rule ID. The other 21 are checked by the install drills or by hand, or cannot be tested on
this machine (for example the Windows rules O-02 to O-07 and the real USB stick); CHUB-SRS lists them one by one.

# Results {#sec:results}

## Automated suites {#sec:results-suites}

Table: Results on 2026-12-02 {#tbl:results widths=30,20,50}

| Run | Result | Note |
|---|---|---|
| `tests/api`, `tests/unit`, `tests/fault`, `tests/bundle/test_ops.py` | 1,450 passed, 0 failed | 13 minutes; the tests added later the same day were run on their own and pass |
| `tests/ui` | 249 passed, 4 failed | 44 minutes, Chromium, real backend; the 4 failures are explained in @sec:results-ui |
| `tests/escape` and `tests/e2e` | 98 passed, 3 failed | the 3 container clean-up tests pass when run alone (@sec:results-e2e) |

## Browser suite {#sec:results-ui}

The full browser suite ran for 44 minutes on 2026-12-02 after the last fix of the day: 249 of 253 passed. The four
failures and what they were:

- `test_teacher_screens.py::test_library_filters_and_search` and `test_plain_http.py::test_H15_*`: timing under the
  machine's heavy load; both pass when run again (27 of 27 for the teacher screens file, 3 of 3 for the plain-HTTP file).
- `test_library.py::test_phone_width_*`: a page file failed with `ERR_NETWORK_CHANGED` because Docker networks were
  being created on the machine at that moment; not a product fault.
- `test_sitecheck_empty.py`: the test still expected a teacher to open **Validator › Contribute**, which became
  validator-only that day (V-15); the test's page list was corrected.

## Real parts {#sec:results-e2e}

The escape suite and the end-to-end suite (real sandbox image, Gogs 0.14.4 container, YOLO models) ran together: 98 of
101 passed. The three failures were the container clean-up checks, which count containers by their label and saw
containers of another test running on the machine at the same time; run alone they pass (3 of 3).

## Whole-site check {#sec:results-sitecheck}

Table: Whole-site check on plain HTTP (non-localhost address) {#tbl:sitecheck widths=20,40,40}

| Engine | Demo hub (13 accounts, 1280 and 390 px) | Young hubs (6 states, 5 roles, 2 widths) |
|---|---|---|
| Chromium | 1,200 page visits, 24 of 24 click flows pass | 879 page visits |
| Firefox | 1,200 page visits, 24 of 24 click flows pass | 552 page visits (states 0 to 4) |
| WebKit | 204 page visits (teacher, 1280 px), 0 problems | not run |

Every problem found was fixed and got a regression test: the top bar scrolled sideways for a teacher in group mode with
unread chat (O-59); the audit page asked for a challenge with an empty name on a fresh hub; the Contribute tab was shown to
teachers (V-15); Ctrl+A selected only the loaded photos (D-59); a waiting student saw an admin hint (O-58); the Gogs
address typed at sign-up was not filled in (P-31).

## Offline school rehearsal {#sec:results-rehearsal}

One real challenge was run through the web pages on the offline LAN, from the first start to the final:

- The hub PC was installed only from the USB folder; `lan.sh check` proved there was no default route, no DNS and no way
  to the internet from the hub PC or Gogs. Every browser was fenced to the two LAN hosts: **0 requests** tried to leave.
- The teacher did the first steps through the pages: setup code, the bot token made in Gogs and pasted in, calibrate,
  classes, the challenge wizard, the import of 128 labelled photos (254 people, 46 cars, 35 chairs, 36 cups; 53 photos
  with none), review, pools (10 Sample, 78 Live, 40 Final) and Open.
- 33 accounts (30 students, 3 validators) signed up and verified their Gogs accounts with `.verify`, in Chromium,
  Firefox and WebKit; the teacher approved them with **Approve all** and gave the validators their role.
- 30 students pushed their code with git and committed it: 29 became active after the real fetch, file checks and load
  test in the sandbox; the model with an import error was refused with the exact reason and accepted after a fix; the
  model that returns one result too few was refused by the load test.
- 38 pages were open at once (students, teacher, validators, the TV board) during the live evals: the board answered in
  0.035 s (median) and 0.183 s at most; the hub process used 109 to 470 MB.
- In the evals the outcomes were as designed: the crashing model got red "crash" cards, the slow model was excluded after
  three speed fails, the empty model scored 0, the model without class mapping scored low.

@tbl:findings lists what the rehearsal found. All were fixed with a test unless the table says "known issue".

Table: Rehearsal findings {#tbl:findings widths=34,40,26}

| Finding | Fix | Rule / test |
|---|---|---|
| After `kill -9` the hub came back in 6.3 s but the eval stayed "running" for ever; every later slot was skipped; the installer then refused every upgrade | dead-job sweep every 30 s; a stuck eval no longer blocks an upgrade; the installer message explains a restart | L-29, O-22, O-44 |
| Good models got red "too slow" and 0 while the hub PC was busy; with 20 images the early stop threw away a finished run | the early stop needs images left; too slow on a busy hub is grey "server busy" | R-10, R-31 |
| The nightly backup timer was enabled but not started after install | the installer starts it; the air-gap test checks it | O-40 |
| Chat send failed on plain HTTP (`crypto.randomUUID` missing); a hidden tab did the polling | ids from `getRandomValues`; a lease picks the visible tab | S-14, H-15 |
| A fresh hub had no way into Admin (links to `/c//admin`) | admin pages also at `/admin/...`; First steps card | P-30 |
| Ctrl+A selected 96 of 128 photos | select every id of the folder and filter | D-59 |
| A labelled zip needs the challenge first, but the automatic split was only in the wizard | **Send to › Split automatically** for a draft | L-42 |
| A refused send sent nothing and offered nothing | **Send the N others** | D-60 |
| No grades button in individual mode | Board › Final and More tools | F-22 |
| Nothing helped to choose the speed limit; 12 of 30 stock models were excluded on the busy PC | Control shows what this PC measured and suggests a limit | T-15 |
| Sign-up refusal said 15 minutes (the window is 60); no hint for a class behind one address | own text; a Needs you note | P-17 |
| Times shown in the browser's zone, eval hours in the hub's | a note naming both zones | O-48 |
| People opened on an empty Waiting tab | opens on Active when nobody waits | P-32 |
| The copy rule was not exercised (the challenge was private) | known issue KI-18 | B-15 |

## Overnight run and faults {#sec:results-soak}

After the live class the same challenge kept running with an eval every 15 minutes, a classroom TV page, a teacher page
and a student page left open. Measured over the run: the board answered in 0.072 s (median), the hub process grew from
228 to 255 MB, the data folder from 311 to 313 MB, the journal stayed at 16 MB, the pages' JavaScript memory stayed at
about 10 MB, and there were 0 page errors. In the last six evals of the sample 162 results were normal, 6 were the
crashing model and 6 the excluded slow model — nothing else. The student board page grows with each eval column up to its
limit of 40 columns, so it stays bounded.

The run was stopped after about two hours to finish the release the same day; the planned faults were then run at
once on the hub PC:

Table: Faults on the hub PC {#tbl:faults widths=34,22,44}

| Fault | Hub answers again after | What happened next |
|---|---|---|
| `kill -9` of the hub during eval 6 (live class) | 6.3 s | the eval stayed "running" — the bug that led to the 30-second recovery sweep (fixed, L-29, O-22) |
| `kill -9` of the hub (after the fix) | 6.5 s | the next eval (14) ran normally: 27 counted, the planned crash, the excluded slow model |
| restart of the sandbox engine | 0.9 s | the next eval (15) ran normally |
| the nightly backup service | — | a backup was made (`ok`), with the warning that it is on the same disk as the data |

At the end the teacher pressed **Stop now**: the final eval on the 40 hidden photos finished in 120 s, the challenge went
to final review, **Finalize** worked, and the grades CSV had one row for each of the 30 students. No browser request left
the LAN and no page error was seen.

## Found while writing the documents {#sec:results-docs}

Writing the manuals from the code found more problems, fixed the same day with tests: a challenge with nothing to run in
its final stayed in "ending" (F-21); the TV link key was written into the hub log (O-46); a restore lost the model folders
and could reuse an old one (C-34, O-42); dialogs in the library's action bar were clipped (D-60); a page file that failed
to load showed "Page not found" (O-45); Gogs being unreachable counted as the student's rejection; a refused commit
marked the wrong step; seven error codes had no text (O-51, C-30).

# Not tested {#sec:not-tested}

These limits are real; say them when you plan the first class.

- **A real Windows PC.** The Windows path (WSL2, `install.bat`, `selftest.bat`, port forwarding, firewall) was built and
  its scripts were checked, but it has not run on a real Windows PC. Run `selftest.bat` on the school PC first.
- **The real school Gogs.** Every Gogs test used a Gogs 0.14.4 container. The school's Gogs version, the
  `challenge-bot` account and the network path are untested.
- **A real class.** The rehearsal had 30 simulated students on one machine. Real students will find things no script
  does. Run a short pilot (3 to 5 students, one validator) first.
- **The speed of the school PC.** The dev machine was shared with other work, so its latency numbers are not the school
  PC's. Watch the first evals and use the speed-limit hint (T-15).
- **WebKit (Safari) fully, and Firefox for every young-hub state.** See @tbl:sitecheck.
- **AppArmor / SELinux enforcing, a school's own HTTPS certificate, other CPUs than x86-64.**

# How to repeat the tests {#sec:repeat}

```
cd /home/ubuntu/challenge_hub
.venv/bin/python -m pytest -q tests/unit tests/api tests/fault tests/bundle/test_ops.py
.venv/bin/python -m pytest -q tests/ui                  # builds the web app into a temp folder
.venv/bin/python -m pytest -q tests/escape tests/e2e    # needs Docker, the sandbox image, gogs/gogs:0.14.4
tests/bundle/airgap_test.sh                             # install from the USB folder with no network
tests/sitecheck/run.sh demo /home/ubuntu/challenge_hub_demo chromium firefox webkit
tests/sitecheck/run.sh fresh chromium firefox webkit
.venv/bin/python tools/rule_coverage.py
```

The offline rehearsal is described in `tests/rehearsal/README.md` (`lan.sh up`, `rehearsal.py`, `soak.py`, `lan.sh
down`). Passwords for the site check come from environment variables; none is stored in git.

# Acceptance checklist for a school installation {#sec:acceptance}

Tick each line on the school's hub PC before the first class.

- [ ] `selftest.bat` (Windows) or `chub selftest` (Linux) ends with PASS
- [ ] the hub answers at `http://<hub PC address>:8090/` from a classroom PC
- [ ] the first teacher account was made with the setup code
- [ ] **Admin › Gogs** shows **Connected** with the school's Gogs and `challenge-bot`
- [ ] **Admin › Health** shows the sandbox ready and calibrated
- [ ] `systemctl list-timers chub-backup.timer` shows the next nightly backup (Linux)
- [ ] a test student signed up, verified Gogs with `.verify`, was approved, joined a draft challenge and committed the kit's model
- [ ] **Run eval now** on that challenge gives a green card on the board and on the TV link
- [ ] `chub backup` makes a backup, and the backup is copied to a second disk or stick
- [ ] the pilot class (3 to 5 students) ran for at least one lesson

# Glossary {#sec:glossary}

Table: Terms used in this document {#tbl:glossary widths=26,74}

| Term | Meaning |
|---|---|
| rule ID | the ID of a behaviour rule in `docs/edge-cases.md`, for example `C-08`; tests carry it in their name |
| suite | a folder of automated tests run with pytest |
| fake clock | a clock the tests move by hand, so days of a challenge run in seconds |
| offline rehearsal | one real challenge on a network with no internet, through the web pages |
| site check | a tool that opens every page as every role and clicks the real actions |
| plain HTTP | `http://` to a LAN address; browsers turn off some functions there |
| air-gapped | a machine with no network card at all |
| known issue (KI) | a limit or gap listed in CHUB-REL with a workaround |
