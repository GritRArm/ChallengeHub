---
id: CHUB-DEV
title: Developer Guide
subtitle: Setting up, understanding, changing, testing and shipping Challenge Hub, also with no internet
version: 1.0
date: 2026-12-02
status: Issued for review
audience: Developers who change the code and ship a new USB folder (for example a former student, working offline with the dev kit)
history:
  - 1.0 | 2026-12-02 | Challenge Hub project | First issue
---

# About this guide {#sec:about}

This guide is for a person who has never seen the Challenge Hub code and must be able to set it up, understand it,
change it, test it and ship a new USB folder, with or without internet. It is the most important document for the
owner of the project: if the original authors are gone, this guide and the code are enough.

## What you can do after reading it {#sec:about-can}

- Set up a working copy on a Linux PC, online or from the offline dev kit on the USB folder (@sec:setup).
- Run the hub and the demo hub on your own ports (@sec:run).
- Find the file that owns any behaviour (@sec:map).
- Make the ten usual changes step by step: a text, a setting, an API route, a page, a rule, a theme, a database migration, a scoring preset, a background job and a sandbox package (@sec:recipes).
- Understand the Svelte 5 web app well enough to change it (@sec:frontend).
- Run every test suite and know what each one proves (@sec:tests).
- Build a new USB folder, upgrade a school hub and roll back (@sec:release).
- Find the cause of the usual problems (@sec:debug).

## How to read it {#sec:about-read}

Every chapter starts with what it covers. Commands are shown in grey boxes. Unless a box says otherwise, every command
is run **from the project folder** (the folder that contains `CLAUDE.md`, `hub/`, `web/` and `tests/`). Every command in
this guide was taken from a script or a file in the project, or run once to see its `--help` or its output. Where a
command needs a machine that was not available while this guide was written (a real Windows PC, a real school Gogs),
the text says so plainly.

Words used in this guide (the full list is in @sec:glossary):

- **hub**: the Python web program (Challenge Hub). **hub PC**: the computer that runs it at school.
- **dev machine**: the computer where you change the code. **dev VPS**: the original online development server.
- **USB folder**: the folder `ChallengeHub-<version>` that the school copies to the hub PC.
- **dev kit**: the folder `devkit/` inside the USB folder. It holds everything needed to change and test the code with no internet.
- **rule ID**: an identifier such as `C-08` of a behaviour rule in `docs/edge-cases.md`.
- **sandbox**: the locked container in which a student's `miner.py` and `.onnx` model run.
- **miner**: a student's `miner.py` plus `.onnx` model.

## If you have only one hour {#sec:about-hour}

1. Read @sec:rules (ten minutes). It lists what you must never break.
2. Set up the working copy (@sec:setup-kit) and run `tools/dev.sh setup-check`.
3. Run the demo hub (@sec:run-demo) and click through it as a teacher.
4. Make the small change of @sec:recipe-text and see it appear after a page reload.
5. Run `tools/dev.sh test` (@sec:tests-quick) and read @sec:release-offline.

# The rules of the project {#sec:rules}

This chapter explains the rules that every change must follow. They are written in `CLAUDE.md` in the project folder
and in `docs/edge-cases.md`. Everyone who changes code needs it.

## The six non-negotiable rules {#sec:rules-six}

Table: The rules of `CLAUDE.md` {#tbl:rules widths=24,46,30}

| Rule | What it means in practice | Where it is enforced |
|---|---|---|
| Edge cases are the spec | Every behaviour rule has an ID in `docs/edge-cases.md`. A test that covers it has the ID in its name, for example `test_C08_day_boundary`. If you change behaviour you change the rule row first. | `tools/rule_coverage.py`, the test names |
| Never copy turbovision code | The public SN44 / TurboVision repository has no licence. The hub only matches its public miner interface and re-implements the published formulas from scratch. | review; `hub/scoring/` is written from the formulas |
| Offline at runtime | No CDN, no Google Fonts, no internet call, no telemetry. Everything ships in the USB folder. Internet is allowed only on the dev VPS, to fetch tools. | the strict CSP in `hub/app.py`; `tests/bundle/airgap_test.sh` |
| Untrusted code only in the sandbox | A student's `miner.py` and `.onnx` run only inside the sandbox container. The host never imports, unpickles or loads them (`onnx.load`). It only hashes the bytes. | `hub/fetch.py`, `hub/sandbox/`, `tests/escape/` |
| Determinism | Times are UTC in the database. Logic uses `hub.clock.now()`, `hub.clock.ts()` and `hub.clock.monotonic()`, never `time.time()` directly, so tests can use a fake clock. | `hub/clock.py`, the fake-clock fixtures |
| No secrets in logs, URLs or git | The Gogs bot token lives only in `data/config.toml` (file mode 0600). It is never logged, never in a URL and never returned by the API. | `hub/config.py`, `hub/ops.py` (diagnostics hide it) |

Two more rules of `CLAUDE.md` concern how you work:

- **Do not commit unless the lead asks; never run destructive git commands.** In the original project one lead session made all commits. If you work alone, you are the lead: commit in small steps (@sec:setup-git).
- **Work only in the files your task needs.** If a change needs a shared file (`pyproject.toml`, the database schema, the architecture document), say so in the commit message so the next person sees it.

The style rules of `CLAUDE.md`:

- Small modules, clear names, docstrings that say *why* (not only what). Standard library first.
- An error shown to a user is a **text key** (`static/texts/en.json` → `errors.<code>`), never a raw exception.
- The user interface is English. All user-facing text comes from `static/texts/*.json`, never from code.

> **Note:** `CLAUDE.md` names a reference copy of the turbovision repository under the scratchpad folder of the dev VPS.
> That folder is not in the USB folder and you do not need it: nothing in the build or the tests reads it.

## Rule IDs: the specification {#sec:rules-ids}

`docs/edge-cases.md` is the requirement list. It holds one table row per rule: the ID, the case, the rule and the kind
of test. The IDs are grouped by area:

Table: Rule ID prefixes {#tbl:prefixes widths=10,45,45}

| Prefix | Area | Prefix | Area |
|---|---|---|---|
| `P` | accounts, sign-up, approval | `D` | image library, labels, pools, import |
| `G` | Gogs link, repos | `V` | validator contributions |
| `C` | commit flow | `H` | channel (chat) and notifications |
| `E` | enrolment, several challenges | `A` | settings audit |
| `GR` | group mode | `O` | operations: install, backup, upgrade, faults |
| `S` | web security | `B` | tie-break (copy detection) |
| `L` | lifecycle, scheduler, auto-split | `F` | final evaluation |
| `I` | evaluation images | `T` | latency streaks |
| `R` | sandbox run outcomes | `M` | scoring maths |
| `W` | window and ranking | | |

The file also has three appendices: A (the rule tables), B (the state machines: user, challenge, commit, eval, result,
job, and so on) and C (policy defaults). At the time of writing the file has 529 rule rows; `tools/rule_coverage.py`
prints the number (@sec:tests-rules).

### The change order: row, code, test {#sec:rules-order}

For every change of behaviour, in this order:

1. **Change or add the rule row** in `docs/edge-cases.md`. Take the next free number of the area (the rows of an area are numbered `P-01`, `P-02`, ...; the newest rows are at the end of their table).
2. **Change the code.**
3. **Write or change the test.** Its name contains the ID without the dash: `test_P17_...`, `test_D59_...`. Put the ID in the test file's header comment too.
4. Run the one rule, then the suites (@sec:tests).

To find everything about one rule:

```
grep -rn "W-03" hub tests docs
.venv/bin/python -m pytest -q -k W03
```

The first line shows the code comments and tests that mention the rule. The second runs only the tests whose name
contains `W03`.

### Good test names {#sec:rules-names}

- API and unit tests: `test_<ID>_<what happens>`, for example `test_T15_speed_limit_hint_from_what_this_pc_measured`.
- When one rule has several tests, repeat the ID: `test_D59_ctrl_a_selects_every_picture...`.
- `tools/rule_coverage.py` counts a rule as tested when its ID appears in a test name or in the text of a test file. A rule that can only be checked by hand (an install drill on real hardware, a Windows self-test) has the test kind `X` or `W` in its row; the tool lists those as "checked by hand".

## Offline and security rules in daily work {#sec:rules-daily}

These rules show up in small decisions. Keep them in mind when you write code:

- **No new internet dependency.** If a page needs an icon, a font or a library, it goes into the repository and the build (fonts into `static/fonts/`, icons through `web/src/lib/icons.ts`). The content security policy allows only the site's own origin (`default-src 'self'`) and one inline boot script by its hash, so an external file would be blocked in the browser anyway.
- **No `time.time()` in logic.** Use `hub.clock`. In the web app use the server time from `/api/state` (`server_now`) for countdowns (`web/src/lib/clock.svelte.ts`), because the PC clock of a student may be wrong.
- **No student file on the host.** Never `import`, `exec`, `pickle.load` or `onnx.load` a file a student wrote, and never mount labels, the database or the Gogs token into the sandbox.
- **Every state change writes an audit row** (`hub/audit.py`, `audit.log(...)`) inside the same transaction.
- **Forbidden reads look like missing ones.** A student who asks for something they may not see gets `404`, not `403` (rule S-05). Use `not_found()` from `hub/webutil.py`.
- **Short database transactions.** A write transaction never spans a sandbox run or a network call (O-37).
- **Plain HTTP.** Schools open `http://<LAN address>:8090`. Browsers hide some features on plain HTTP (`crypto.randomUUID` and Web Locks are missing; the clipboard API may be blocked, so `CopyBtn.svelte` has a fallback). Code must work there (S-14, @sec:frontend-http).

# Setting up a working copy {#sec:setup}

This chapter explains how to get a working copy of the project on a Linux PC, in two ways: from the internet (the
dev VPS way), and offline from the dev kit on the USB folder. Everyone who changes code needs it.

## Two ways, one result {#sec:setup-ways}

Table: The two ways to set up {#tbl:setup-ways widths=22,39,39}

| | Online (dev VPS) | Offline (dev kit) |
|---|---|---|
| Source of the code | `git` repository | `devkit/source/challenge-hub-source.tar.gz` (the project as it was when the USB folder was built; no `.git`) |
| Python | `uv venv .venv` and the lock file | portable Python 3.12 from the kit and the wheels of the kit |
| Node.js | tarball in `.tools/node` | tarball from the kit |
| Web packages | `cd web && npm ci` | `web/node_modules` from the kit |
| Browsers for UI tests (Playwright) | `pip install playwright` and `playwright install` | **not in the kit** (about 600 MB) |
| Docker and Gogs container tests | possible | possible only if Docker is installed on the PC |
| Result | the same folder layout | the same folder layout |

The folder layout both ways produce (this is what `tools/dev.sh` expects):

```
<project>/
  .venv/             Python with the packages
  .tools/node/       Node.js (bin/node, bin/npm)
  web/node_modules/  the web packages
  hub/ web/ static/ tests/ bundle/ docs/ tools/ student_kit/ sandbox_image/ ...
```

## Setting up from the dev kit (offline) {#sec:setup-kit}

You need a Linux PC with an x86-64 processor (or WSL on Windows), with `bash`, `tar` and `gzip`. You do not need
Python, Node or internet: both come from the kit. Open a terminal in the `devkit/` folder of the USB folder.

```
./setup.sh ~/challenge-hub-dev
cd ~/challenge-hub-dev
tools/dev.sh setup-check
```

What `setup.sh` does (`bundle/devkit/setup.sh`):

1. If the file `MANIFEST.sha256` is in the USB folder, it checks every file under `devkit/`. If a file is damaged it prints "Some devkit files are damaged. Copy the USB folder again." and stops.
2. It refuses a target folder that is not empty ("... is not empty. Choose a new folder").
3. It unpacks the project source, Node.js (with the system library `libatomic.so.1` that a minimal Linux lacks), the web packages (`web/node_modules`), a portable Python 3.12, and creates `.venv` with the wheels of the kit using `pip install --no-index --require-hashes`, so nothing is downloaded.
4. It refuses a computer that is not x86-64 ("This devkit is for x86-64 Linux.").

It takes about two minutes. `tools/dev.sh setup-check` must print the Python, Node and npm versions and the line
`packages: ok`. This is the expected output at the time of writing:

```
python : Python 3.12.3
node   : v26.13.1
npm    : 11.20.0
packages: ok
```

Your Python version can differ (the kit's portable Python is 3.12.16); the Node version is the one pinned in
`bundle/versions.env`.

The kit was proven to work with no network: `tests/bundle/devkit_test.sh` unpacks it in a fresh container with no
network card, runs `tools/dev.sh setup-check`, the tests of `tests/unit` and `tests/bundle` (915 passed in the last
run, see `bundle/out/devkit-run.log`), rebuilds the web app, starts the dev server and makes a new USB folder with
`tools/repack.sh`.

### What the dev kit does not have {#sec:setup-kit-not}

- **Playwright and browsers.** The browser tests (`tests/ui`, `tests/sitecheck`, `tests/rehearsal`) do not run in the kit. If you want them, on a computer with internet run `pip install playwright` and `playwright install chromium` (also `firefox` and `webkit` for the site check), then copy the folder `~/.cache/ms-playwright` to the same place on the offline computer.
- **Docker and the sandbox image.** The kit does not install Docker. The sandbox tests are skipped when Docker is missing, not failed (@sec:tests-docker). On a PC where Challenge Hub is installed, you can use its engine (@sec:tests-docker).
- **Git history.** The kit has the files but no `.git` folder. Make your own history: see @sec:setup-git.
- **New Python packages and a new sandbox image.** These need the full `bundle/build.sh`, which downloads files once (@sec:release-full).

## Setting up on the dev machine with internet {#sec:setup-online}

This is how the dev VPS was set up. Needs: Linux x86-64, `git`, `uv` (the Python tool), `docker` for the sandbox
tests and the bundle build, `curl`, `tar`, `gzip`, `sha256sum` and `unzip`.

1. Get the code: `git clone <repository>` and `cd` into it.
2. Python (3.12) and the packages. The lock file is `bundle/locks/dev-linux.lock`; it lists every package with a hash.

```
uv venv .venv
uv pip install -r bundle/locks/dev-linux.lock
```

   These are the commands that `tools/dev.sh` prints when the environment is missing. The dev lock holds the runtime
   packages plus `pytest`, `pytest-timeout`, `httpx`, `pycocotools`, `onnxruntime`, `opencv-python-headless` and `onnx`
   (the list is `bundle/locks/dev.in`). It does **not** hold Playwright.
3. Node.js: download the tarball named in `bundle/versions.env` (`NODE_FILE`, from `NODE_URL`), check its SHA256 (`NODE_SHA256`) and unpack it into `.tools/node` (`mkdir -p .tools/node && tar -xzf <file> -C .tools/node --strip-components=1`). `bundle/build.sh` leaves a verified copy in `bundle/out/cache/` after the first build.
4. Web packages: `export PATH=$PWD/.tools/node/bin:$PATH` and then `cd web && npm ci`.
5. Build the web app once: `tools/dev.sh ui`. **The built web app (`static/app/`, `static/index.html`) is not in git** (it is in `.gitignore`), so a fresh clone does not run until you build it.
6. Browsers for the UI tests (optional): `uv pip install --python .venv/bin/python playwright` and `.venv/bin/python -m playwright install chromium firefox webkit`. The dev VPS has Playwright 1.65.2.
7. Check: `tools/dev.sh setup-check`.

Other things that are not in git and that some tests need:

Table: Files that are not in git {#tbl:notingit widths=34,66}

| File or folder | What it is and how to get it |
|---|---|
| `static/app/`, `static/index.html` | the built web app: `tools/dev.sh ui` |
| `tests/fixtures/miners/good_e2e/yolo26n.onnx` | an end-to-end YOLO model for the e2e tests. `tests/fixtures/make_good_miner.sh` makes it (needs internet once and about 3 GB for a throw-away export environment) |
| `bundle/out/` | build output: caches, the sandbox image tar, the USB folder |
| `data/`, `data-dev/` | runtime data of a hub (never commit) |
| `.tools/rehearsal/assets` | photos and miners for the offline rehearsal (`tests/rehearsal/make_assets.py` makes them from COCO128) |

(`tests/fixtures/miners/good/yolo11n.onnx` is in git.) The dev kit does contain these files if they existed on the
machine that built the USB folder, because the kit is made from the folder, not from git.

## Setting up git for an offline copy {#sec:setup-git}

The dev kit has no history. Before your first change, make one, so you can see and undo your own changes:

```
git init
git add -A
git commit -q -m "Baseline from the dev kit"
```

`.gitignore` already hides `.venv/`, `.tools/`, `node_modules/`, `data/`, `static/app/` and `bundle/out/`. Do not
commit a data folder, a `config.toml` with a token, or anything under `bundle/out/`.

## Docker, the sandbox image and Gogs for tests {#sec:setup-docker}

Some tests need Docker:

- The sandbox image `chub-sandbox:1` is built by `sandbox_image/build.sh` (needs internet once, it pulls the `python:3.12-slim-bookworm` base image and the packages of `sandbox_image/requirements.lock`). The script also saves the image as `bundle/out/chub-sandbox-1.tar`.
- The dev Gogs is the image `gogs/gogs:0.14.4`, started by `tests/e2e/gogs_dev.py` on a random port (@sec:tests-e2e).
- On a machine where Challenge Hub is installed, the engine is already there: `sudo chub start`, and then set `CHUB_TEST_DOCKER_HOST=unix:///run/chub-engine.sock` before the test command. That is the way to run the escape suite offline.

Without Docker those tests are skipped, not failed.

# Running the hub {#sec:run}

This chapter shows how to run the hub on your dev machine: a normal hub with your own data, the demo hub with a
simulated class, and a fresh empty hub. Everyone who tests a change needs it.

## The data folder {#sec:run-data}

A hub keeps everything in one **data folder**. Which folder: the option `--data <folder>`, else the environment
variable `CHUB_DATA`, else `./data` in the project (`hub/config.py`). The first start writes `config.toml` there
(file mode 0600). The folder holds:

Table: Inside a data folder {#tbl:data widths=32,68}

| Item | Content |
|---|---|
| `config.toml` | settings that need a restart: `[server]` host, port, HTTPS files, log level; `[site]` time zone; `[gogs]` base URL, aliases, bot user and **bot token**; `[engine]` docker command, engine host, sandbox image, eval cores; `[backup]` passphrase |
| `hub.sqlite` (+ `-wal`, `-shm`) | the database |
| `blobs/` | files stored by their SHA256: normalised images, thumbnails, snapshots, logs, predictions |
| `snapshots/<commit id>/` | an immutable copy of the files of one commit |
| `tmp/`, `backups/`, `certs/`, `logs/` | uploads in progress, local backups, HTTPS certificates, logs |
| `SETUP_CODE.txt` | the one-time code for the first teacher account (deleted after setup) |
| `hub.lock` | the lock that stops a second hub on the same folder (exit code 4) |

All other settings live in the database (table `settings`, and the `settings` JSON of each challenge).

## Running a hub with your own data {#sec:run-serve}

The simplest way is the helper script. It makes the folder `data-dev` in the project, writes the port into its
`config.toml` and starts the hub on it:

```
tools/dev.sh serve            # port 8090
tools/dev.sh serve 8091       # another port
```

Stop it with Ctrl+C. The first start prints a line "No teacher account yet. Setup code: ..." and writes the same code
into `data-dev/SETUP_CODE.txt`. Open the address, choose the setup page, type the code and create the first teacher.

The helper calls this command (you can run it yourself with another data folder):

```
.venv/bin/python -m hub --data /path/to/data serve
```

The command-line parser puts `--data` **before** the sub-command. The sub-commands of `python -m hub` (from
`hub/cli.py` and `hub/ops.py`) are:

Table: Sub-commands of `python -m hub` {#tbl:cli widths=24,76}

| Command | What it does |
|---|---|
| `serve` | run the web server (one per data folder; a second one exits with code 4) |
| `setup-code` | print the first-teacher setup code, or say that a teacher already exists |
| `reset-teacher USERNAME` | print a temporary password for a teacher (P-05) |
| `make-teacher` | ask for the details of an extra teacher and create the account (P-03) |
| `check-audit` | verify the audit hash chain (A-08); exit code 2 when changed outside the program |
| `demo [--rebuild] [--port N]` | build (once) and serve the demo hub (@sec:run-demo) |
| `selftest [--json] [--no-reload] [--calibrate]` | check the machine: engine, sandbox limits, a sample miner |
| `backup`, `restore`, `upgrade`, `upgrade-guard`, `rollback`, `retention`, `diagnostics`, `status`, `https-off`, `set-setting`, `idle-check`, `config-set` | operations (`hub/ops.py`); on a school PC they are called by the `chub` command |

`python -m hub --help` and `python -m hub <command> --help` show the options.

Exit codes you will meet: `3` = a setting in `config.toml` is wrong, or the database is damaged or newer than the
program (the service does not restart in a loop: O-19, O-38, O-43); `4` = another hub already uses this data folder
(O-20).

> **Important:** A change in a Python file needs a restart of the hub (stop with Ctrl+C and start again). The hub does
> not reload by itself. A change in `static/` (texts, themes, fonts, the built web app) needs no restart: reload the
> browser page (Ctrl+F5).

## The demo hub {#sec:run-demo}

The demo hub is a hub with a simulated 8-hour school day: a teacher, students, validators, a running challenge with
many evals, chat messages, flags and so on. The sandbox and Gogs are simulated, so it needs **no Docker and no Gogs**.
It is for looking at screens, taking screenshots and trying changes.

```
.venv/bin/python -m hub --data /path/to/demo-folder demo --port 8093
```

- The first start builds the demo, which can take several minutes on a busy machine. Later starts reuse the folder.
- `--rebuild` deletes the folder and builds again. It keeps the old passwords so people's sign-ins keep working. It refuses to delete a folder that has `hub.sqlite` but no `DEMO-ACCOUNTS.txt` ("is not a demo folder").
- Without `--data` the folder is `demo-data` in the current directory.
- The demo prints `DEMO-ACCOUNTS.txt`: the user names and the passwords of this build. Passwords are random for every build. The file is readable by the owner only. Never copy a password from it into a document or into git.
- `python -m hub demo` sets `cfg.demo = True`; only then does `hub/demo/sim.py` replace the sandbox and Gogs with simulations. A normal installation can never turn the simulation on.

The demo code is in `hub/demo/` (`build.py` builds the data, `scenes.py` makes the pictures, `sim.py` is the simulator).

## A fresh empty hub {#sec:run-fresh}

To see what a teacher meets on the first day, start a hub on an empty folder:

```
mkdir -p /tmp/fresh
printf '[server]\nhost = "127.0.0.1"\nport = 8095\n' > /tmp/fresh/config.toml
.venv/bin/python -m hub --data /tmp/fresh serve
```

The setup code is in `/tmp/fresh/SETUP_CODE.txt`. The setup page calls `POST /api/setup` (the request needs the header
`X-CHUB: 1`). `tests/ui/seed_demo.py` has the same thing as a test helper: `start_demo(seed=False)` gives an empty hub
and `start_demo()` a seeded one with a fake sandbox and a fake Gogs.

## Ports {#sec:run-ports}

Table: Ports {#tbl:ports widths=18,82}

| Port | Use |
|---|---|
| 8090 | the web port of a hub (default of `config.toml`; the school's hub PC) |
| 5173 | the Vite dev server (`tools/dev.sh ui-watch`, @sec:frontend-build) |
| 3000 | Gogs (the school's Gogs; the dev Gogs container uses a random port) |

On a shared development machine, pick a free port for each hub you start and stop only your own processes. Find a
free one with `ss -ltn`. `/run/chub-engine.sock` is the sandbox engine's socket on an installed hub PC (not a port).

## Checking that it runs {#sec:run-check}

`GET /api/health` answers without a sign-in:

```
curl -s http://127.0.0.1:8093/api/health
```

The answer looks like `{"ok":true,"version":"<VERSION>","uptime_s":12}`. The same address is what the installer, the
scripts and the tests use to wait for a hub to be ready.

# The code map {#sec:map}

This chapter shows where everything is: every folder, and the files you will touch most. Every developer needs it
before the first change. Every source file starts with a comment block that says what the file does and which rules it
follows. Read that block first.

![Building blocks of the hub: web app, API, jobs, scheduler, scoring, sandbox engine, Gogs client and database](../assets/diagrams/dg-components.png){#fig:components width=95%}

@fig:components shows the parts. One `uvicorn` process runs a Starlette application. Inside it, background threads run
the scheduler (opens evals, ends challenges), the job workers (fetch, check and run models), the repo watch (polls
Gogs every 5 minutes) and housekeeping (hourly cleanup). All of them share one SQLite database in WAL mode. Student
models run in throw-away containers of the hub's own Docker engine.

## Top-level folders {#sec:map-top}

Table: Top-level folders of the project {#tbl:map-top widths=22,48,30}

| Folder or file | What is inside | When you touch it |
|---|---|---|
| `CLAUDE.md` | the rules of the project (@sec:rules) | when a rule changes |
| `hub/` | the Python program | to change behaviour |
| `hub/api/` | one file per area of the web API | to add or change a URL |
| `hub/scoring/` | pure maths: parsing outputs, mAP, FP, window, latency, tie-break | to change how scores work |
| `hub/sandbox/` | starts the sandbox container and talks to it | rarely |
| `hub/gt/` | ground-truth images, labels, pools, YOLO import and export | to change label or pool rules |
| `hub/migrations/` | database schema as numbered SQL files | add a NEW file to change the schema |
| `hub/demo/` | the demo hub (never active in a normal install) | to change the demo |
| `web/` | the web page source (Svelte 5, TypeScript, Vite) | to change a screen |
| `static/` | what the browser loads: `texts/`, `themes/`, `fonts/`, `boot.js`, and the built `app/` and `index.html` | to change wording or look (no rebuild) |
| `sandbox_image/` | the sandbox Dockerfile, the allowed Python packages (`requirements.in`, `requirements.lock`), `harness.py`, `build.sh` | to allow a new package |
| `student_kit/` | the template `miner.py`, `local_check.py`, and the student README | to change what students get |
| `bundle/` | everything that builds the USB folder: installers, systemd units, locks, versions, the dev kit scripts | for a release |
| `tools/` | `dev.sh` (daily helper), `repack.sh` (offline new USB folder), `rule_coverage.py` | daily |
| `tests/` | all tests (@sec:tests) | before and after every change |
| `docs/` | plan, architecture, rules (`edge-cases.md`), guides, and these manuals (`docs/manuals/`) | with every change of behaviour |
| `data/` | the default data folder of a dev run (never in git) | never by hand |

## The Python package `hub/` {#sec:map-hub}

Table: Files of `hub/` (the first line of each file's docstring) {#tbl:map-hub widths=25,75}

| File | Job |
|---|---|
| `app.py` | builds the web app: routes, security headers (strict CSP), host check, SPA fallback, static files, start and stop of the background services |
| `app_state.py` | process-wide handles (config, blob store, sandbox engine) for code that runs outside a request |
| `cli.py` | `python -m hub <command>`: serve, setup-code, reset-teacher, make-teacher, check-audit, demo |
| `config.py` | reads `data/config.toml`; exit code 3 on a bad value |
| `db.py` | SQLite connection per thread, `tx()`, migrations, helpers `one`, `all`, `scalar`, `run`, `insert`, `get_setting`, `set_setting` |
| `clock.py` | the only place for "now": `now()`, `ts()`, `iso()`, `monotonic()`, and `FakeClock` for tests |
| `audit.py` | append-only history of every change with a hash chain: `log()`, `verify_chain()` |
| `security.py` | passwords, sessions, sign-in throttling, setup code, nickname rules |
| `webutil.py` | `@api(auth=...)`, `ApiError`, `body()`, `fields()`, `ok()`, `not_found()`, `int_arg()`, `require_password()` |
| `users.py` | sign-up, approve, roles, remove (anonymise), reset password |
| `avatars.py`, `images.py`, `images_worker.py` | safe avatars; image normalisation (rotation, colour, size) in a separate isolated process |
| `challenges.py` | the settings table `SETTINGS`, safe edits with audit diffs, the state machine, create and duplicate |
| `entrants.py`, `groups.py` | joining, leaving, banning; group mode (create, auto-balance, CSV, proposals, leaders) |
| `gogs.py` | the Gogs API client (stdlib HTTP, token in a header, no proxies) and the `.verify` check |
| `fetch.py` | downloads one commit with dulwich (no checkout) and applies the file rules (`C-18` ...) |
| `watch.py` | polls all repos, records "first seen" of each model |
| `commits.py` | the commit flow: allowed? fetch, check, sandbox load test, active |
| `jobs.py` | the durable job queue in SQLite: `enqueue()`, `@handler(kind)`, leases and heartbeats |
| `schedule.py`, `scheduler.py` | pure time arithmetic for slots and eval hours; the 2-second loop that drives challenges |
| `evals.py` | create (freeze), run, score and finish evals; re-score |
| `runslots.py` | gives each sandbox run its own CPU cores; waiting runs go by rank |
| `board.py`, `gallery.py` | the precomputed leaderboard JSON and its per-viewer filter; per-image TP / FP / FN marks |
| `integrity.py` | flags, mentor notes, audit re-run, tie-break overrides, baselines |
| `machine.py`, `disk.py` | detect a move to another computer, engine ping and disk of the engine; free-space levels |
| `library.py`, `pools_auto.py` | the image library (folders, lists, bulk actions); the automatic Sample / Live / Final split |
| `gt/` | `store.py` (images, label versions, pools), `yolo_io.py` (YOLO zip import and export), `boxes.py` (box checks), `contrib.py` (validator photos) |
| `channel.py`, `notify.py` | chat: channels, messages, photos, reactions, pins, mutes, search, the poll; notifications |
| `blobs.py` | content-addressed file store `data/blobs/ab/cdef...` |
| `backup_crypt.py` | the optional backup passphrase (AES-256-GCM, scrypt) |
| `ops.py` | operations: selftest, backup, restore, upgrade guard, upgrade, rollback, retention, diagnostics, status |
| `background.py` | starts housekeeping, the job workers, the scheduler and the repo watch |

`hub/api/` holds one module per area, each ending with a list `routes`: `auth.py`, `users.py`, `gogs_link.py`,
`challenges.py`, `entrants.py`, `groups.py`, `commits.py`, `evals.py` (also the board and the TV link), `gt.py`,
`channel.py`, `notify.py` (also the poll), `admin.py` (also `GET /api/home`), `validators.py`, `kit.py` and
`library.py`. The tuple `MODULES` in `hub/api/__init__.py` lists them (the names `board` and `tv` in it have no file; the
loader skips a missing module, because the board and TV routes live in `evals.py`).

`hub/scoring/` holds only pure functions (`parse.py`, `sn44.py`, `coco_map.py`, `compose.py`, `latency.py`,
`window.py`, `similarity.py`, `bootstrap.py`, `types.py`). A test (`tests/unit/scoring/test_scoring_purity.py`)
fails if one of these files imports the database, the network, `open(`, `time.time(` or `pycocotools`.

## The web app `web/` {#sec:map-web}

Table: `web/` (`web/src/` is the source; the build writes `static/app/`) {#tbl:map-web widths=30,70}

| Path | What is inside |
|---|---|
| `web/package.json` | scripts `build`, `dev`, `check`; exact package versions (Svelte 5, Vite, TypeScript, Lucide, uPlot, emoji data, fonts) |
| `web/vite.config.ts` | build settings; moves `index.html` up to `static/`; bakes the hub version into the bundle |
| `web/src/main.ts` | entry point: picks the real or the mock API, loads the texts, mounts the app |
| `web/src/App.svelte` | the page frame; chooses what to show from the sign-in phase and the address; lazy loaders |
| `web/src/routes.teacher.ts` | the lazy routes of the teacher, data and validator screens |
| `web/src/shell/` | `Header.svelte`, `BottomBar.svelte` (phones), `tabs.ts` (tabs per role), `Popover.svelte`, `MockBar.svelte` |
| `web/src/views/` | one folder or file per screen (below) |
| `web/src/lib/` | router, session, poll, i18n, themes (`prefs`), icons, formats, control-panel schema |
| `web/src/lib/api/` | `client.ts` (real fetch client), `teacher.ts` (teacher fetch), `mock.ts` and `mockdata.ts` (design preview), `types.ts` |
| `web/src/lib/components/` | shared parts: `Icon`, `Modal`, `Avatar`, `EvalCard`, `LineChart`, ...; `teacher/` for the teacher screens |
| `web/scripts/build-emoji.mjs` | makes the emoji data of the chat |
| `web/public/mock/` | sample pictures for the design preview |

Views by area: `views/auth/` (setup, sign-in, sign-up, pending, change password), `views/student/` (challenges,
challenge page, my model, commit dialog, repo check, kit, group), `views/teacher/` (users, classes, Gogs, site, audit,
health, entrants, groups, new challenge with `newch/`), `views/control/` (the control panel: status card, everyday
settings, checklist, advanced, tools, TV link), `views/library/` (the image library and the labeling window),
`views/data/` (YOLO export, import), `views/validator/` (code, flags, notes, re-run, ties, contribute),
`views/chat/` (the chat parts), and the top-level screens (`Home`, `Board`, `BoardChart`, `BoardFinal`, `Evals`,
`EvalDetail`, `Gallery`, `Chat`, `Control`, `Account`, `Appearance`, `Tv`, `Soon`).

## Static files {#sec:map-static}

| Path | What |
|---|---|
| `static/texts/en.json`, `en.teacher.json` | every text on the screen (@sec:frontend-texts) |
| `static/texts/README.md` | how the text files work |
| `static/themes/<id>/theme.css`, `theme.json`, `static/themes/index.json` | the nine themes and the list of themes (@sec:recipe-theme) |
| `static/fonts/` | `.woff2` fonts, `fonts.css` (the only `@font-face` file), the emoji font, `LICENSES.md` |
| `static/boot.js` | the first script: old-browser page, saved theme before the first paint |
| `static/app/`, `static/index.html` | the build output (not in git) |
| `static/preview/` | design preview files (in `.gitignore`) |

## Tests, tools, bundle and docs {#sec:map-rest}

Table: `tests/` {#tbl:map-tests widths=22,78}

| Folder | What |
|---|---|
| `tests/unit/` | pure functions: scoring (`scoring/`), schedule, YOLO import, images, fetch rules, sandbox driver, backup encryption, text files |
| `tests/api/` | the API and the business logic through Starlette's test client, with a fake clock; the biggest suite |
| `tests/e2e/` | the real flow with a real Gogs container (and the sandbox) |
| `tests/escape/` | attacks from inside a miner, all of which must be contained (needs Docker) |
| `tests/fault/` | kill -9, a corrupted database, a held lock, a full disk, engine down |
| `tests/ui/` | Playwright browser tests of the screens, on a real backend or on mock data; `theme_check.py` |
| `tests/bundle/` | the air-gap install test, the dev kit test, the WSL file system test, `test_ops.py` |
| `tests/sitecheck/` | look at the whole site the way a school does (plain HTTP, three browser engines) |
| `tests/rehearsal/` | the offline school rehearsal: a LAN with no internet, a real Gogs, 30 students, an overnight run |
| `tests/fixtures/` | sample miners (good and bad), helpers |

`bundle/`: `build.sh` (the full USB build), `build-devkit.sh`, `build-student-kit.sh`, `versions.env` (pins),
`locks/` (hash-locked Python wheel lists and `relock.sh`), `linux/` (`install.sh`, `uninstall.sh`, `preflight.py`,
`bin/chub`, `bin/chub-engine-run`, `bin/chub-hub-run`, `systemd/` units), `windows/` (`install.ps1`, `install.bat`,
`selftest.ps1`, `selftest.bat`, `uninstall.bat`, `chub-boot.ps1`, `chub-common.ps1`, `build-wsl.sh`, `wsl/`),
`devkit/` (`setup.sh`, `README.md`), `lib/cgroup-nest.sh`, and `out/` (build output, not in git).

`docs/`: `plan.md` (the approved plan), `architecture.md` (module contracts), `edge-cases.md` (the rules),
`CODE-GUIDE.md`, `EDITING.md` (texts, fonts and themes without a rebuild), `offline-install.md`, the teacher, student
and validator guides, `gogs-facts.md` (what was verified about Gogs 0.14.4), `it-request-gogs.md`, and `manuals/`
(these documents).

> **Note:** `docs/CODE-GUIDE.md` mentions `tools/dev.sh sandbox` and says to "rebuild the lock" for a new sandbox
> package. `tools/dev.sh` has no `sandbox` command. Use @sec:recipe-package of this guide.

![The installed folders on a hub PC and the folders of the USB folder](../assets/diagrams/dg-folders.png){#fig:folders width=95%}

@fig:folders shows the installed layout. It is fixed (O-13): `/opt/challenge-hub/{releases/<version>, current,
previous, data, engine, backups, logs, home, engine.env, state.json}`. The hub PC runs the hub as the user `chub`.

# Recipes: how to make the usual changes {#sec:recipes}

This chapter gives step-by-step recipes for the changes you will make most. Every recipe names the real files. After
each recipe, run the checks of @sec:recipe-done.

## Add or change a text {#sec:recipe-text}

Who: anyone. No rebuild, no restart.

1. Find the text. Search for the words you see on the screen in `static/texts/en.json` (student and shared screens) and `static/texts/en.teacher.json` (teacher, data and validator screens).

```
grep -n "Not ranked" static/texts/en.json static/texts/en.teacher.json
```

2. Edit only the right-hand side of `"key": "text"`. Keep the quotes and the comma. Keep `{placeholders}` exactly (you may move them).
3. Save and reload the page with Ctrl+F5.
4. A **new** text: pick a key whose first word is the screen (`board.not_ranked`, `control.f.latency_ms`, `errors.too_many_signups`). Add it to the file that the screen reads. In a Svelte file call `t('key')` (shared texts, `web/src/lib/i18n.svelte.ts`) or `tt('key')` (teacher screens, `web/src/lib/teacherTexts.svelte.ts`).
5. **One key, one file.** A key must not appear in both files (rule O-58): the loader merges both files into one table and the teacher file wins, so a student would see the teacher's wording. If a teacher screen needs other words for the same thing, give it its own key (the real example is `gogs.admin_url_hint`). `tests/unit/test_text_files.py` fails when a key is in both.
6. An error code the server can send needs a text `errors.<code>` (in `en.json`, or in `en.teacher.json` when only teacher screens meet it). The browser shows `errors.<code>` with the extra fields of the error body filled into `{placeholders}`.
7. Check the file is valid JSON: `.venv/bin/python -m json.tool static/texts/en.json > /dev/null`. If a text file is broken the site still works (it shows the texts it was built with) and a yellow banner names the file (O-51).

A missing key never crashes: the page shows a readable version of the key, for example `board.not_ranked` shows "Not
ranked". The site check (@sec:tests-sitecheck) reports such raw keys.

> **Note:** One text is not in these files: the "This browser is not supported" page, written in `static/boot.js`,
> because an old browser never loads the texts.

A second language is a copy: `en.json` to `xx.json` (and `en.teacher.json` to `xx.teacher.json`), then open the site
with `?lang=xx`. Missing keys fall back to English (`static/texts/README.md`).

## Add or change a challenge setting {#sec:recipe-setting}

A **challenge setting** is a value the teacher can change in **Control** (for example "Images per eval").

1. **Rule row.** Add or change the row in `docs/edge-cases.md` (and the default list in Appendix C). Say the default, the range, and when it may change (@sec:rules-order).
2. **The setting.** In `hub/challenges.py`, add a line to the dictionary `SETTINGS`:

```
"n_images": Spec(50, int, 1, 2000),
"preset": Spec("sn44", str, choices=("sn44", "coco")),
```

   `Spec(default, typ, lo=None, hi=None, choices=None, frozen_after_open=False, sensitive=False, check=None)`:
   `lo` and `hi` are the limits; `choices` limits strings; `frozen_after_open=True` makes the setting read-only once
   the challenge has left draft (for example the classes, rule I-17); `sensitive=True` keeps the value out of the
   announcement text (H-20); `check` is a function that returns an error code or `None`.
   Changing the **first value** changes the default for new challenges only; an existing challenge keeps what it
   stored (only values different from the default are stored).
3. **A rule between two settings** (for example "min evals must not exceed the window") goes into `_cross_checks()` in the same file and raises `ApiError("<code>")`.
4. **Score-changing settings.** If the setting changes scores, add its key to `SCORE_KEYS`. A change then raises `score_config_version` and queues a `rescore_challenge` job that re-scores old evals from their saved answers (L-17, L-18).
5. **What students may see.** `challenges.public()` shows teachers everything and students only the keys listed in `public_keys`. Add the key there only if students may know it.
6. **Use it.** In the code: `challenges.settings_of(ch)["your_key"]`.
7. **The control panel.** In `web/src/lib/controlSchema.ts` add the field to the right group of `GROUPS` (`S('key', 'number', { unit: 'min', min: 2, max: 1440 })`; the `S(...)` helper is for settings, `C(...)` for challenge columns), and add its default to `SETTING_DEFAULTS` (used only by the design preview). Then decide where it is shown: **Everyday** fields are written by hand in `web/src/views/control/Everyday.svelte`; every other field belongs to one line of the **Advanced** accordion, listed in `ADVANCED` in `web/src/lib/controlView.ts` (add the key to the `keys` of a line).
8. **Texts.** Add `control.f.<key>` (the label of an Advanced field, in `en.json`; an Everyday field uses `control.e.<name>`, for example `control.e.n_images`), a help text `control.help.<key>` where the screen shows one, and option names `control.opt.<value>` for a `select`. Add an `errors.<code>` text for every new error code.
9. **Types.** If a screen reads the value, add it to the type in `web/src/lib/api/types.ts`.
10. **Test.** An API test that sets the value through `PATCH /api/challenges/<slug>` (with the current `row_version`), checks the range and a wrong type (`setting_range`, `setting_type`, `setting_choice`), and checks the behaviour itself. `tests/api/test_challenge_setup.py` and `tests/api/test_rehearsal_fixes.py` show the style.

The errors the server raises for a bad setting are `unknown_setting`, `setting_type`, `setting_range`,
`setting_choice`, `frozen_after_open` (409) and `changed_reload` (409, somebody else saved first: L-33). Every edit is
written to the audit log as one batch with a before and after value, which the announcement composer shows.

## Add an API route {#sec:recipe-route}

Who: a developer. Needs a hub restart (Python code).

1. **Rule row first** (@sec:rules-order) if the route changes behaviour.
2. **Choose the module** in `hub/api/` by area. For a new area create `hub/api/<name>.py` and add `"<name>"` to the tuple `MODULES` in `hub/api/__init__.py` (it imports each module and collects its `routes`).
3. **Write the handler.** The pattern (from `hub/api/notify.py`):

```
@api(auth="teacher")
def my_action(request: Request):
    data = fields(body(request), ("image_ids", "reason"), ("image_ids",))   # allowed, required
    ...
    return ok({"changed": n})

routes = [Route("/api/thing/action", my_action, methods=["POST"])]
```

   - `@api(auth=...)` (`hub/webutil.py`): `None` anyone; `"limited"` a signed-in user including a pending one; `"user"` any active user (the default); `"student"`, `"validator"`, `"teacher"`; `"staff"` = teacher or validator. It loads `request.state.user` and `request.state.session`, requires the header `X-CHUB: 1` on every non-GET request (S-03), refuses a user who must change the password (`must_change_password`), and turns `ApiError` into JSON.
   - A **wrong role** gets `404 not_found` on a read and `403 forbidden` on a write (S-05, S-07). Inside a handler, when a user may not see an object, raise `not_found()`.
   - `body(request)` is the parsed JSON object (1 MB limit, else `413 too_large`). `fields(data, allowed, required)` rejects unknown keys (`unknown_fields`, S-08) and missing ones (`missing_fields`). `raw_body(request, limit)` reads the raw bytes of an upload (a model zip, an avatar); a limit above 1 MB is refused below 5 GB free disk (`disk_low`). `int_arg`, `path_int` read query and path numbers.
   - An error is `raise ApiError("<code>", status, **extra)`. The JSON is `{"error": "<code>", ...extra}`; `retry_after` in `extra` becomes the `Retry-After` header. The browser shows the text `errors.<code>`.
   - Sensitive teacher actions ask for the password again: `require_password(user, data.get("password"))`.
   - Every state change writes `audit.log("area.action", actor=user, object_kind=..., object_id=..., before=..., after=...)` inside `with db.tx():`. Keep write transactions short.
   - The SQLite errors "locked" and "disk full" are turned into `503 db_busy` (with `Retry-After`) and `507 disk_full` by the wrapper; below 1 GB free the hub answers every write with `507` (O-35).
   - Routes with a path number use the converter: `"/api/library/folders/{fid:int}"`.
4. **Texts** for every new error code: `errors.<code>` (@sec:recipe-text).
5. **Tests.** In `tests/api/` write tests with the fixtures of `tests/api/conftest.py`: `client` (always sends `X-CHUB`), `new_client()` (another browser with its own cookies), `cfg`, `fake_clock`, `setup_teacher(client, cfg)`, `signup(...)`. Test at least: the normal case, a wrong role (404 or 403), a missing `X-CHUB` header (403 `csrf`), an unknown field (400), a missing field (400), the limits, and the audit row. Name the tests with the rule ID.
6. **The web side.** For a teacher screen call it with `tapi.get/post/patch` from `web/src/lib/api/teacher.ts` (@sec:frontend-api). A route used by the shared screens also needs a typed method in `web/src/lib/api/types.ts` (`interface Api`), in `client.ts` (real) and in `mock.ts` (preview).
7. **Document it** in the API Reference (CHUB-API) when you ship.

## Add a page (a screen) {#sec:recipe-page}

Who: a developer. Needs `tools/dev.sh ui` to rebuild.

There are two kinds of page.

**A teacher, data or validator page** (the usual case):

1. Create `web/src/views/<area>/<Name>.svelte`. **Start it with the header comment** (every page has one): the file name, `Shows:` (what the screen shows), `API data:` (which routes it calls). Example: `web/src/views/teacher/Health.svelte`.
2. Receive `let { slug, params, query } = $props();` (what `ExtHost.svelte` passes).
3. Add the route to the array in `web/src/routes.teacher.ts`:

```
{ path: '/c/:slug/admin/health', roles: T, nav: 'admin',
  component: lazy(() => import('./views/teacher/Health.svelte')) },
```

   `roles` is `T` (teacher), `STAFF` (teacher and validator) or `['validator']`. `nav` says which header tab stays lit
   (`'data'`, `'groups'` or `'admin'`). `lazy(...)` first loads the teacher texts, the extra icons and the teacher
   styles, then the screen. A page that must also work before the first challenge exists (the admin pages) needs a
   second entry without `/c/:slug` (`/admin/health`) and links built with `adminPath()` or `chPath()` from
   `web/src/lib/paths.ts` (rule P-30: no link may point at `/c//`).
4. Use `tt('key')` for text and the `Icon` component for icons (@sec:frontend-icons).

**A core page** (a page for every role, named in the router):

1. Add the name to `RouteName` and an address to `parse()` in `web/src/lib/router.svelte.ts`.
2. Add a loader `name: () => import('./views/<Name>.svelte')` to `loaders` in `web/src/App.svelte`; add the name to `SLUG_PAGES` if the address has a challenge slug; add a tab in `web/src/shell/tabs.ts` if it is a main tab; add the loader to `chunks` in `web/src/lib/prefetch.ts` if the page should be pre-loaded.
3. If only the teacher may see it, add its name to the `blocked` test in `App.svelte`.

In both cases:

- The server needs no change for a new address: `hub/app.py` answers every unknown address that is not `/api/...` or `/static/...` with `index.html` (the single-page app). The page's **data** needs API routes (@sec:recipe-route).
- Add the address to the page lists of `tests/sitecheck/crawl.py` (`GLOBAL`, `TEACHER_G`, `STUDENT_C`, `TEACHER_C`, `VALIDATOR_C`, `STAFF_ONLY`) so the whole-site check visits it as every role.
- Add a browser test in `tests/ui/` (@sec:tests-ui).

## Add or change a rule {#sec:recipe-rule}

1. Write the row in `docs/edge-cases.md` in the table of its area, with the next free number: ID, case, rule, test kind. The rule says what happens in every case, with numbers. A change of a rule means changing its row.
2. Write the test first or with the code. Its name contains the ID: `test_L42_split_automatically_for_a_draft_only`.
3. Put the ID in a comment next to the code that enforces it (`# L-34`), so `grep -rn "L-34" hub` finds it.
4. Run `.venv/bin/python tools/rule_coverage.py --missing`. It prints per area how many rules have a test and lists the rules without one. The goal is "0 without a test".

The rows of kind `X` (install drill) and `W` (Windows self-test) are the ones that cannot be tested automatically; the
tool shows them as "checked by hand".

## Add a theme {#sec:recipe-theme}

No rebuild and no restart.

1. Copy a theme folder: `cp -r static/themes/ocean static/themes/lagoon`.
2. In `lagoon/theme.css` replace every `ocean` with `lagoon` on the first selector lines (the `data-theme` name).
3. In `lagoon/theme.json` change `"id"`, `"name"`, `"description"`, `"preview"`, `"accents"`. The required keys are `id`, `name`, `description`, `mode`, `preview`, `fonts`, `background`, `accents`, `default_accent`.
4. Change the colour and font values. Fonts are chosen at the top of `theme.css` (`--font-ui`, `--font-heading`, `--font-mono`, `--font-numbers`) and must name families declared in `static/fonts/fonts.css`.
5. **List the theme** in `static/themes/index.json` (the `themes` array). A theme that is not listed there is ignored (O-52).
6. Check: `python3 tests/ui/theme_check.py`. It checks that every theme has all 51 tokens, a valid `theme.json`, bundled fonts, WCAG AA contrast for text, status colours and every accent, and only cheap animations. It prints `theme check OK: 9 themes, 51 tokens each, ...` and exits with 1 on any failure. The colour-blind lines are advice.
7. Reload the browser. The theme appears in **Settings › Appearance**. A teacher can hide a theme or choose the default in **Admin › Site settings**.

Do not change the meaning of the status colours: green = counted, gold = best, red = the student's own fault, grey = not
counted, amber = waiting. To add a font, follow `static/fonts/README.md` (copy the `.woff2`, add an `@font-face` line to
`fonts.css`, add a line to `LICENSES.md`).

## Add a database migration {#sec:recipe-migration}

The schema is a list of numbered SQL files in `hub/migrations/`: `001_initial.sql`, `002_gt.sql`, `003_channel.sql`,
`004_library.sql`, `005_chat_attachments.sql`. At the time of writing the schema version is 5.

1. **Never edit a file that was released.** Add a new file with the next number and a short name: `hub/migrations/006_what_it_does.sql`. Three digits, then an underscore.
2. Make it **additive**: `CREATE TABLE`, `CREATE INDEX`, `ALTER TABLE ... ADD COLUMN ... DEFAULT ...`, and `UPDATE` statements for old rows (`005` renames old reaction names). Start the file with a comment that says what it adds and which rules it serves.
3. Nothing needs to be registered. `db.migrate()` (called by `db.init()` at every start) reads all `*.sql` files in order, applies the ones with a number above `meta.schema_version` and writes the new number, each file in one transaction (it rolls back when a statement fails).
4. A database **newer** than the program is refused: the hub exits with code 3 and says "Use the matching (newer) Challenge Hub version" (O-43).
5. Tests: the API tests build a fresh database from all migrations, so a test that uses the new column proves the file. For an upgrade of a real database use the air-gap test (`tests/bundle/airgap_test.sh`); `tests/bundle/make_next_release.sh` makes a fake next release that adds one migration, to test the upgrade and the rollback.
6. Think about **rollback**: `hub/ops.py` `rollback()` compares the schema version of the database with the highest migration of the previous release. If the database is newer, it restores the backup taken before the upgrade, so work done after the upgrade is lost. This is why the upgrade always makes a backup first (@sec:release-upgrade).
7. If you change the tables a lot, update the entity diagram and CHUB-SDD.

## Add a scoring preset {#sec:recipe-preset}

A **preset** chooses the way pillars are computed (`sn44` = mAP50 with a size-adaptive IoU bar and the false-positive
pillar; `coco` = COCO mAP50-95, reproducing `pycocotools`). Adding one touches these places:

1. **The maths**, a new pure module `hub/scoring/<name>.py` (no database, no file access: the purity test enforces it) and unit tests in `tests/unit/scoring/`. **Write it from the published formulas, never from turbovision code.**
2. `hub/challenges.py`: add the name to `choices` of `"preset"` in `SETTINGS`, and say in `_cross_checks()` which pillar names the preset may weight (the error is `setting_unknown_pillar`).
3. `hub/evals.py` `score_predictions()`: add a branch that returns the `pillars` dictionary for the preset.
4. `hub/scoring/bootstrap.py` `score_ci()`: add a branch (it raises `ValueError` for an unknown preset).
5. `hub/board.py`: add display names for new pillars to `PILLAR_LABELS`.
6. The student side: `hub/api/kit.py` writes the preset into the kit's `settings.json`, and `student_kit/local_check.py` computes the local score with a branch per preset. `bundle/build-student-kit.sh` copies `hub/scoring/` into the kit as `chub_scoring`; the import line in `local_check.py` must list a new module.
7. The control panel: add the name to `options` of `S('preset', 'select', ...)` in `web/src/lib/controlSchema.ts` and the text `control.opt.<preset>` in `en.json`. The panel has weight fields only for `map50` and `fp` (`w_map50`, `w_fp`); a preset with other pillars needs more fields (`controlSchema.ts`, `controlView.ts`).
8. Rule rows in section M of `docs/edge-cases.md`, and tests for the weights, θ and β rules.

The formula after the pillars is in `hub/scoring/compose.py`: `raw = sum(weight * pillar)` and
`after = beta * max(max(raw - theta, 0), floor)` (M-07, M-08). Changing a score setting of a running challenge queues
a re-score of its old evals (L-17).

## Add a background job {#sec:recipe-job}

Work that takes more than a moment (fetching a repo, a sandbox run, an import) runs as a **job**
(`hub/jobs.py`), so it survives a restart.

1. Write the handler with the decorator and import its module in `_register_handlers()` in `hub/background.py`:

```
@jobs.handler("my_kind", lane="default")
def my_kind(payload: dict, job: jobs.Job):
    ...                    # call job.heartbeat() in a long loop; job.cancelled() to stop early
    return {"done": True}  # or: raise jobs.JobError("reason") (no retry)
```

2. Start it with `jobs.enqueue("my_kind", idem_key, payload, priority=50, max_attempts=2)`. The same `idem_key` never creates a second job (C-04, V-13).
3. The lanes are `eval` (sandbox runs; one worker per free core slot), `check` (fetch, check, load test), `quick` (preflight) and `default` (imports, re-score, pre-labels).
4. A worker that dies leaves its job with a lease that runs out after 120 seconds. The scheduler looks for such jobs every 30 seconds (`scheduler.recover_dead_jobs()`, O-22) and re-queues them or fails them. A handler must therefore be safe to run twice.
5. Never hold a database transaction while the job does slow work (O-37).

## Allow a new Python package for students {#sec:recipe-package}

Needs internet once.

1. Add the package to `sandbox_image/requirements.in` and compile the lock (the command is in the header of the lock file):

```
cd sandbox_image
uv pip compile requirements.in --generate-hashes --python-version 3.12 \
   --python-platform x86_64-manylinux_2_28 -o requirements.lock
```

2. Refresh the other locks that depend on it: `bundle/locks/relock.sh` (the student kit lists are the sandbox list plus `scipy`). Review the diff.
3. Rebuild the image: `sandbox_image/build.sh` (it also saves `bundle/out/chub-sandbox-1.tar`), then a full `bundle/build.sh` (@sec:release-full). Tell the students.
4. Run the escape suite (@sec:tests-docker) and the air-gap test (@sec:tests-bundle).

Rule of the bundle: every pinned release must be at least two weeks old (`bundle/versions.env`).

## After every change: the checklist {#sec:recipe-done}

- [ ] The rule row in `docs/edge-cases.md` is changed or added, and a test with the ID exists.
- [ ] Texts: new keys are in one file only; error codes have `errors.<code>` texts; `python -m json.tool` is clean.
- [ ] `tools/dev.sh test` passes (@sec:tests-quick).
- [ ] After a change in `web/src`: `cd web && npm run check` shows `0 ERRORS 0 WARNINGS`, `tools/dev.sh ui` builds, and the matching `tests/ui` test passes.
- [ ] After a change in a theme: `python3 tests/ui/theme_check.py` prints `theme check OK`.
- [ ] No `time.time()`, no internet address, no secret, no student file opened by the host.
- [ ] The file header comment of every new or changed file is true.
- [ ] A new page is in `tests/sitecheck/crawl.py`.

# The frontend {#sec:frontend}

This chapter explains how the web app is built and how its parts fit together. Everyone who changes a screen needs it.
The app is Svelte 5 with TypeScript, built by Vite into static files that the hub serves. It has no server-side
rendering and uses no CDN.

## The stack and the build {#sec:frontend-build}

Table: Frontend tools {#tbl:fe-tools widths=28,72}

| Tool | Use |
|---|---|
| Svelte 5 (runes) | components: `$state`, `$derived`, `$effect`, `$props`, `$state.raw` |
| Vite 8 | development server and the production build |
| TypeScript 6 and `svelte-check` | types and checks (`npm run check`) |
| Lucide (ISC) | line icons, imported one by one |
| uPlot | the board chart (loaded only when the chart opens) |
| emoji data and a bundled emoji font | the chat picker; no external emoji files |
| Fonts as `.woff2` | in `static/fonts/` (not built) |

The exact versions are in `web/package.json` and `web/package-lock.json`. `npm ci` installs exactly them (offline from
the kit's `node_modules`).

The commands (Node must be on the `PATH`; `tools/dev.sh` does that for you):

Table: Frontend commands {#tbl:fe-cmds widths=38,62}

| Command | What it does |
|---|---|
| `tools/dev.sh ui` | `npm run build` in `web/`: writes `static/app/` (hashed files) and `static/index.html` |
| `tools/dev.sh ui-watch` | `npm run dev -- --host 127.0.0.1`: the Vite dev server on port 5173 |
| `tools/dev.sh shell` | a shell with Python and Node on the `PATH` |
| `cd web && npm run build` | the same as `tools/dev.sh ui`, with `export PATH=$PWD/../.tools/node/bin:$PATH` first |
| `cd web && npm run check` | `svelte-check --tsconfig ./tsconfig.json`; must end with `0 ERRORS 0 WARNINGS` |

At the time of writing `npm run check` reports `COMPLETED 226 FILES 0 ERRORS 0 WARNINGS` in about 15 seconds.

How the build works (`web/vite.config.ts`):

- `base` is `/static/app/`; the output folder is `static/app/` and is emptied at every build.
- A small plugin moves `index.html` up to `static/index.html`, because the hub serves `static/index.html` for every page address.
- The hub version (`VERSION` in `hub/__init__.py`, or the environment variable `CHUB_VERSION`) is baked into the bundle as `__CHUB_VERSION__`. Every API answer carries the header `x-chub-version`; when it differs from the built-in version (the teacher upgraded the hub while a tab was open), `web/src/lib/version.ts` reloads the page once (O-45). **So after you change `VERSION`, rebuild the web app**, or every page will reload once for nothing.
- Text files are **not** bundled, except that `static/texts/en.json` is imported as a fallback for when the file on disk is broken (O-51). `static/boot.js` is a separate file.
- The content security policy allows only `'self'` and the hash of each inline script in `index.html`; the hub recomputes the hash when `index.html` changes (`hub/app.py`, `csp()`).

The dev server (`ui-watch`) serves the app on port 5173 but does not proxy `/api`. For work against a real hub, edit,
run `tools/dev.sh ui` and reload the hub's page: `static/` is read from disk at every request, so the hub needs no restart.
For a quick look with fake data, open any hub address with `?mock=1` (and `&role=teacher|student|validator`,
`&mode=group`): `web/src/lib/api/mock.ts` then answers instead of the server (@sec:frontend-api).

> **Note:** The size budget. `tests/ui/test_ui_smoke.py` fails when the JavaScript needed for the first board view is
> more than 150 KB gzipped, or when the chart library is not loaded lazily. Heavy or rare screens are therefore loaded on demand
> (`import()`), and `vite.config.ts` warns for chunks over 200 KB.

## Start-up and the page frame {#sec:frontend-start}

1. `static/boot.js` runs first. It shows a plain "This browser is not supported" page for a browser older than Chrome or Edge 90, Firefox 115 or Safari 15 (O-32), and sets the saved theme and options before the first paint, so there is no flash.
2. `web/src/main.ts` starts the first requests for state, challenges and notifications (`preboot()`), loads the API layer and the texts in parallel, and mounts `App.svelte`. After the first paint `initPrefetch()` warms the other screens.
3. `App.svelte` computes the **phase** with `phase()` from `lib/session.svelte.ts`: `boot`, `setup` (no teacher yet), `signin`, `pending` (waiting for approval or rejected), `password` (must change the password) or `app`. Outside `app` it shows the matching page of `views/auth/`. `gate()` keeps the address bar in step with the phase.
4. In the phase `app` it draws the header (`shell/Header.svelte`), the main area, and on phones the bottom bar (`shell/BottomBar.svelte`). The TV page (`/tv/<slug>`) is drawn full screen with no header.

## The router {#sec:frontend-router}

`web/src/lib/router.svelte.ts` is a small router on the browser history API. Addresses are plain paths, so the server can
map all of them to `index.html`.

- `parse(url)` turns a path into a `Route` `{name, slug, n, kind, ext, path, query}`. It first asks `matchExt(path)` (`lib/extRoutes.ts`, the teacher table), then its own patterns (`/c/<slug>/board`, `/c/<slug>/evals/<n>`, `/images`, ...).
- `navigate(to, {replace})` changes the address and the route at once, with no page transition (view transitions made every tab feel late).
- The Svelte action `use:link` on an `<a>` intercepts plain left-clicks and keeps Ctrl-click and middle-click native.
- `setQuery(key, value)` changes one query parameter without a new history entry.

A route whose challenge is not in the viewer's list shows "Page not found" (`App.svelte`, `blocked`): a draft does not exist for
students. The server enforces the same with 404 (S-05); the page only avoids an empty screen.

## The API layers {#sec:frontend-api}

There are three ways to call the server.

1. **`api`** (`web/src/lib/api/index.ts`): a typed object (`interface Api` in `types.ts`) that is either the real client or, when the address has `?mock=1` or `window.CHUB_MOCK` is set, the mock (`mock.ts`, `mockdata.ts`, `scenes.json`). Home, board, evals, control and the chat use it. The mock produces exactly the documented JSON shapes, so the design preview and some UI tests run with no server.
2. **`real`** (the object at the bottom of `web/src/lib/api/client.ts`): the real calls of the sign-in, sign-up, repo, commit, group and kit screens.
3. **`tapi`** (`web/src/lib/api/teacher.ts`): a small client for the teacher, data and validator screens: `tapi.get(path)`, `tapi.post(path, body)`, `tapi.patch(...)`. It throws `TErr(code, status, params)`, and `errText(e)` turns it into the text `errors.<code>` with the parameters filled in.

What all three share:

- **`X-CHUB: 1`** is sent on every request that is not GET (the CSRF guard, S-03). A fetch that forgets it gets 403 `csrf` (an avatar upload once failed that way).
- **Errors** are `{error: code, ...params}`. `ApiError` (in `client.ts`) carries code and params; its message is the text `errors.<code>`. The answers `signed_out`, `waiting_for_approval` and `must_change_password` call the auth hook, which sends the user to the right page.
- **The version check** `checkVersion(res)` runs on every answer (O-45).
- **The cache** (`client.ts`): `memo(key, ttl, load)` returns a recent answer at once and shares a request that is already on its way; `peekBoard(slug)` and similar functions let a screen draw the last answer immediately while a fresh one loads. Every non-GET request forgets the short-lived entries, so nobody sees an old answer after a change. The board has its own live update.

To add a call: write the method in `types.ts` (`Api`) and `client.ts`, and a mock answer in `mock.ts`; or for a teacher
screen just call `tapi` with the path.

## The one poll and the leader tab {#sec:frontend-poll}

The hub gets **one small request per browser** every few seconds, however many tabs are open
(`web/src/lib/poll.svelte.ts`, rule H-15). The request is `GET /api/poll?cursor=...&visible=1`. The answer is
`{changed, cursor, next_poll_ms, messages, users, unread, mentions, notifications, board_versions}`; when nothing
changed it is tiny.

![The one poll: only the leader tab asks the hub and shares the answer with the other tabs](../assets/diagrams/dg-seq-poll.png){#fig:poll width=90%}

How it works (@fig:poll):

- Only the **leader** tab polls. It holds a **lease** in `localStorage` (`chub-poll-leader`) that lasts 6 seconds and renews it every 2 seconds. The other tabs see the lease and give way.
- The leader shares every answer with the other tabs through a `BroadcastChannel` (`chub-poll`), so ten tabs cost the hub one request.
- A tab the user is looking at takes the lease from a hidden leader (a hidden tab polls only every 30 seconds).
- A closing tab (`pagehide`) hands the lease over at once; a stalled tab loses it when the 6 seconds run out. A tab restored from the back-forward cache competes again.
- If `localStorage` is blocked, the tab polls on its own.
- **Web Locks are not used**: they exist only on HTTPS, and the hub runs on plain HTTP (S-14).
- Screens subscribe with `subscribe(fn)` and read `pollBus` (`boardVersions`, `unread`, `mentions`, `notifUnread`).

This was changed in the commit "Work on plain HTTP" after the first design used Web Locks, which did not work on a school
LAN address. `tests/ui/test_plain_http.py` covers the hand-overs on a real insecure origin.

## Stores and shared state {#sec:frontend-stores}

Shared state lives in modules named `*.svelte.ts` (so runes work outside components):

Table: Shared state {#tbl:fe-stores widths=30,70}

| File | State |
|---|---|
| `lib/session.svelte.ts` | `session` (`app`, `me`, `challenges`, `notifs`, `slug`), `ui` (phone, chat open), `phase()`, `gate()`, `refreshState()` |
| `lib/boardstore.svelte.ts` | `BoardStore`: loads the board snapshot, keeps it live, marks the eval that just arrived; cache-first |
| `lib/poll.svelte.ts` | `pollBus` and `subscribe` (above) |
| `lib/i18n.svelte.ts` | the text table and `t()` (@sec:frontend-texts) |
| `lib/teacherTexts.svelte.ts` | the teacher text table and `tt()`; `bytes()` |
| `lib/prefs.svelte.ts` | personal options (theme, accent, density, text size, motion) and the theme list |
| `lib/toast.svelte.ts` | toasts |
| `lib/clock.svelte.ts` | the ticking clock; countdowns use the server time (skew) |
| `lib/optimistic.ts` | `optimistic({apply, undo, run})`: change the screen at once and undo with a toast if the request fails; only for safe toggles |
| `views/chat/state.svelte.ts`, `views/library/editor.svelte.ts` | the chat state; the labeling editor (boxes, undo, redo) |

Svelte 5 rules to remember: state is declared with `$state(...)`; derived values with `$derived(...)`; side effects
with `$effect(...)` (wrap a read you do not want to track in `untrack(...)`, as `Health.svelte` does); props with
`let { slug } = $props();`; a big object that is replaced as a whole uses `$state.raw` (the board snapshot does).

## Icons {#sec:frontend-icons}

Icons are Lucide line icons, **imported one by one** so unused icons never reach the bundle.

1. Find the icon file name in `web/node_modules/lucide/dist/esm/icons/` (for example `hand-heart.mjs`).
2. Register it. Core icons: in `web/src/lib/icons.ts` add `import Name from 'lucide/dist/esm/icons/<name>.mjs';` and an entry `'<name>': Name as IconNode` in the table `icons`. Icons only for teacher screens: add the import and an entry to the `extra` object in `web/src/lib/components/teacher/icons.ts` (it adds them to the same table; the file is loaded by the teacher routes).
3. Use it: `<Icon name="<name>" size={16} />` (`web/src/lib/components/Icon.svelte`).

An unknown name draws a "?" icon and sets the attribute `data-missing-icon="<name>"` on the `<svg>`. The site check
(@sec:tests-sitecheck) looks for it and reports "missing icons".

## Texts at run time {#sec:frontend-texts}

`loadTexts()` (`lib/i18n.svelte.ts`) fetches `/static/texts/en.json` and `en.teacher.json` (and, for another language, `xx.json`
and `xx.teacher.json`) with `cache: 'no-cache'`, and merges them into one table; later files win. English is always
loaded first, so a missing key shows English. A broken file is skipped and named in the yellow banner (O-51).
`t('key', {n: 3})` fills `{n}`. `tt('key')` looks in the teacher table first, then in the main table, then makes a
readable key. A missing key shows a humanised version of its last part and never throws.
`tests/ui/test_ui_smoke.py::test_every_static_text_key_exists` checks that every `t('...')` with a literal key exists.
A key in both files is forbidden (O-58).

## Themes {#sec:frontend-themes}

A theme is a folder in `static/themes/` with `theme.css` (51 CSS variables: surfaces, text, accent, status colours, radii,
fonts, sizes) and `theme.json` (name, mode, preview colours, accents). `static/themes/index.json` lists the available
themes and the default. `lib/prefs.svelte.ts` loads the list, adds a `<link>` for the chosen theme, and stores the
person's choice on the account (`PATCH /api/me`) and in `localStorage` (`chub.prefs`) for the next first paint. A theme
that is not listed, or whose file does not load, falls back to the site default and then to `midnight` (O-52). Components
must use the variables (`var(--s1)`, `var(--accent)`), never fixed colours, so all nine themes work.

## Plain HTTP and old browsers {#sec:frontend-http}

The school opens the hub on `http://<LAN address>:8090`, which browsers do not treat as a secure context. Rules for code:

- Never call `crypto.randomUUID()` directly: use `uid()` from `lib/uid.ts` (it falls back to `crypto.getRandomValues`). The first release failed to send chat messages on plain HTTP for this reason.
- Never use Web Locks or other HTTPS-only APIs without a fallback. `navigator.clipboard` can be missing: `CopyBtn.svelte` falls back to a hidden textarea and `execCommand('copy')`.
- Do not use JavaScript newer than the oldest browser of `boot.js` (Chrome and Edge 90, Firefox 115, Safari 15). The build target is `es2022`.
- Test it: `tests/ui/test_plain_http.py` opens the hub under a LAN name, and the site check refuses a loopback address.

## The file header comment {#sec:frontend-headers}

Every file starts with a comment that says what it is, so a reader can understand a screen without reading it. Keep it
true when you change the file.

- A Svelte page starts with an HTML comment: the file name, `Shows:` (what the screen shows), `API data:` (the routes it uses). Example: the top of `web/src/views/teacher/Health.svelte`.
- A TypeScript file starts with `/** File: name.ts  What: ...  API data: ... */`. Example: `web/src/lib/poll.svelte.ts`.

# Tests {#sec:tests}

This chapter lists every test suite, what it proves, what it needs and how to run it. Everyone who changes the hub needs
@sec:tests-quick; the rest is for the changes that touch that suite.

![The test levels: unit, API, end-to-end with Gogs and the sandbox, escape, fault, UI, bundle, site check and the rehearsal](../assets/diagrams/dg-test-levels.png){#fig:levels width=95%}

@fig:levels shows the levels. The lower levels are fast and run often; the higher ones are slower and need Docker, a browser
or both. Numbers of tests in this chapter are the number of test functions collected on 2026-12-02 with
`.venv/bin/python -m pytest --collect-only -q tests/<folder>`; results and timings are in the Test Plan (CHUB-TST).

Table: The suites {#tbl:suites widths=13,9,38,40}

| Suite | Tests | Needs | Proves |
|---|---|---|---|
| `tests/unit` | 918 | nothing | pure logic: scoring (pycocotools parity), schedule, YOLO import, images, fetch rules, sandbox driver, backup encryption, text files |
| `tests/api` | 450 | nothing (fake clock, fake sandbox) | the API and the rules, accounts to final evaluation |
| `tests/e2e` | 53 | Docker, `gogs/gogs:0.14.4`, for some the sandbox image | the real flow with a real Gogs: commit, fetch, checks, load test, evals |
| `tests/escape` | 48 | Docker, `chub-sandbox:1` | every attack from inside a miner is contained |
| `tests/fault` | 62 | nothing for most; Docker for the engine tests | kill -9, corrupt database, locked database, full disk, engine down |
| `tests/ui` | 253 | Playwright with Chromium, a built app | the screens on a real backend and on mock data |
| `tests/bundle` | 20 + 3 scripts | `test_ops.py`: nothing; the scripts: Docker (privileged), a built USB folder | operations; air-gap install; dev kit; WSL file system |
| `tests/sitecheck` | tools | Playwright with three engines | the whole site on plain HTTP, as every role |
| `tests/rehearsal` | tools | Docker, a built USB folder, Playwright | a whole school course on an offline LAN |

## Every day: the quick run {#sec:tests-quick}

```
tools/dev.sh test                        # tests/unit and tests/api
tools/dev.sh test tests/unit/test_images.py -k thumb
.venv/bin/python -m pytest -q -k C08     # every test whose name has C08, in all suites
```

`tools/dev.sh test` runs `tests/unit tests/api` by default; with arguments it runs exactly those. The dev kit's own run
of `tests/unit` plus `tests/bundle` took about 67 seconds (915 passed). The pytest settings are in `pyproject.toml`:
`testpaths = ["tests"]` and two markers, `docker` ("needs docker and the chub-sandbox image; skips cleanly without them")
and `gogs` ("needs the dev Gogs container"). Skip them with `-m "not docker and not gogs"`.

## Fixtures and the fake clock {#sec:tests-fixtures}

The API fixtures are in `tests/api/conftest.py`. The `fault` tests reuse them.

Table: API fixtures {#tbl:fixtures widths=22,78}

| Fixture or helper | What it gives |
|---|---|
| `fake_clock` | a `FakeClock` starting at `2026-12-01T09:00:00Z`, installed with `clock.use()`. `fake_clock.advance(seconds)` moves time, `jump()` makes a clock jump, `set(when)` sets a time. `clock.reset()` at the end |
| `cfg` | a `Config` on a new temporary data folder |
| `app`, `client` | the Starlette app on that folder (no background threads) and a client that **always sends `X-CHUB: 1`**; `client.post(url, json=..., csrf=False)` leaves the header out |
| `new_client()` | another independent browser (its own cookies): a student next to the teacher |
| `setup_teacher(client, cfg)` | creates the first teacher with the setup code |
| `signup(client, username, nickname, ...)` | a sign-up request |
| `world` (in `tests/api/test_eval_cycle.py`) | a complete challenge with entrants and a fake sandbox, and `drain()` to run all jobs |
| `make_student`, `new_challenge`, `force_state` (in `tests/api/test_challenges_groups.py`) | build a student, a challenge, or force a challenge state |

Write time-dependent tests with the fake clock: never `sleep`. Compare against `clock.iso()`.

A minimal API test (style of `tests/api/test_rehearsal_fixes.py`):

```
def test_P17_signup_refused_for_an_hour_and_the_teacher_is_told(client, cfg, new_client):
    setup_teacher(client, cfg)
    ...
    r = signup(new_client(), "kid20", "Kid20", gogs="http://gogs.lan:3000/kid20")
    assert r.status_code == 429 and r.json()["error"] == "too_many_signups"
```

## The e2e suite with a real Gogs {#sec:tests-e2e}

`tests/e2e/gogs_dev.py` starts the container `gogs/gogs:0.14.4` on a random port (`GogsDev().start()`), writes its
`app.ini`, and offers `create_user`, `create_repo`, `push` and `stop`. The `gogs` fixture is session-wide; `gogs_noorg` is a
second instance with `DISABLE_REGULAR_ORG_CREATION = true` (rule GR-21). When Docker or the image is missing, the tests are
skipped. The facts about Gogs that the hub depends on were measured on this container and are written in
`docs/gogs-facts.md`; run the e2e suite again when you change `hub/gogs.py` or `hub/fetch.py`.

```
.venv/bin/python -m pytest -q tests/e2e
```

The `good_e2e` model needs `tests/fixtures/miners/good_e2e/yolo26n.onnx`, which is not in git (@sec:setup-online).

## The sandbox suites: escape and engine faults {#sec:tests-docker}

`tests/escape/test_escape.py` runs attack miners (`tests/fixtures/miners/`: `fork_bomb`, `mem_bomb`, `net_attempt`,
`read_host`, `write_outside`, `tmp_full`, `thread_oversub`, `protocol_write`, `hang`, `crash_on_k`, ...) in the real
sandbox. Each limit is proven twice: by what the miner sees from inside, and by `docker inspect` of the real container.

```
.venv/bin/python -m pytest -q tests/escape
```

Environment variables: `CHUB_TEST_DOCKER_HOST` (for example `unix:///run/chub-engine.sock` to use the engine of an
installed hub PC) and `CHUB_TEST_CPUSET=a,b` (two whole cores; the default is the last two cores). The suite is skipped
when Docker or the image `chub-sandbox:1` is missing (`sandbox_image/build.sh` builds it).

## The fault suite {#sec:tests-fault}

`tests/fault/` proves the operations rules (O-18 to O-38, O-56 and more): the hub runs as a real subprocess
(`python -m hub serve` on a free port), is killed with SIGKILL, a SQLite file is corrupted on disk, a write lock is held by
another connection, the free-disk function is patched, and a container really runs out of memory (Docker only).

```
.venv/bin/python -m pytest -q tests/fault
```

`tests/fault/test_faults.py` also covers the dead-job sweep (O-22, L-29) and `test_engine_disk.py` the engine data folder
guard (O-36).

## The UI suite {#sec:tests-ui}

Browser tests with Playwright (Chromium). Two styles:

- **Mock data**, using the built app in `static/app/` served by `tests/ui/static_server.py` (`test_ui_smoke.py`: console errors, sideways scroll, first paint, the 150 KB budget, text keys). Build first: `tools/dev.sh ui`.
- **A real backend**: `tests/ui/seed_demo.py` starts a real hub on a free port with a temporary data folder, a fake sandbox and a fake Gogs (`FakeGogs`). `start_demo()` gives a seeded hub (a teacher, 12 students, the challenge `fruit-2026` with 16 evals; `demo.url`, `demo.login(...)`, `demo.run_eval()`), `start_demo(seed=False)` an empty one (`demo.setup_code`).

The teacher screens are built into a **temporary copy**: `tests/ui/teacher_build.py` copies `web/` to a temp folder, links
`node_modules`, builds there with `CHUB_VERSION` set, and the test points `hub.app.STATIC_DIR` at that folder. Your real
`static/app/` is never touched, and the test always checks the current source. The usual module fixture is:

```
@pytest.fixture(scope="module")
def site(tmp_path_factory):
    import hub.app as hub_app
    static = teacher_build.build(tmp_path_factory.mktemp("rfix"))
    old = hub_app.STATIC_DIR
    hub_app.STATIC_DIR = static
    try:
        with seed_demo.start_demo() as demo:
            yield demo
    finally:
        hub_app.STATIC_DIR = old
```

`tests/ui/conftest_real.py` has the helpers `new_page`, `ui_login`, `no_hscroll` and `wait_js` (it polls a JavaScript
expression from Python, because the hub's security policy forbids Playwright's own string evaluation).

```
.venv/bin/python -m pytest -q -p no:cacheprovider tests/ui/test_rehearsal_fixes_ui.py
.venv/bin/python -m pytest -q tests/ui
python3 tests/ui/theme_check.py
```

Other tools in the folder: `preview_shots.py` (screenshots of the mock design in several themes), `real_shots.py`
(screenshots on a real backend, Midnight Glass and Ocean at 1280 and 390 px), `make_mock_images.py`. The suite needs
Chromium: use at most two browser contexts at once on a shared machine.

## The bundle and air-gap tests {#sec:tests-bundle}

Table: Bundle tests {#tbl:bundle-tests widths=36,64}

| Command | Proves |
|---|---|
| `.venv/bin/python -m pytest -q tests/bundle/test_ops.py` | the rules of `hub/ops.py`: backup, restore, rollback, retention, diagnostics, a selftest that fails closed. No Docker (a fake engine) |
| `tests/bundle/airgap_test.sh [--no-build] [--mode systemd\|direct] [--base IMAGE] [--keep] [--no-upgrade]` | on a privileged container with **no network card**: install, selftest, repair (second install), backup and restore, upgrade to a fake next version and rollback, and refusals (damaged copy, no root, ARM, port in use, a RAM disk, a wrong clock, low disk). Writes `bundle/out/airgap-test.log` |
| `tests/bundle/devkit_test.sh [--base IMAGE]` | the dev kit with no network: `setup.sh`, `tools/dev.sh setup-check`, the unit and bundle tests, the web build, the dev server and `tools/repack.sh` |
| `tests/bundle/wsl_rootfs_test.sh [chub-wsl.tar]` | the WSL file system boots with systemd, services start by themselves, the sandbox image is preloaded, the selftest passes |

The scripts need a built USB folder (`bundle/build.sh`) and Docker. The first run builds a "fresh machine" image
(`tests/bundle/Dockerfile.base`) and needs internet for that one step; the tests themselves run with no network. They
print `PASS` and `FAIL` lines and end with `... OK` or `FAILED`. `tests/bundle/make_next_release.sh <bundle> <new-folder>
<new-version>` makes the fake next release (new version, one more migration, new manifest) used by the air-gap upgrade test.

Limits of these tests, written in their headers: a Docker container is not a real PC, not WSL2, and not a different CPU.
**Not proven: a real Windows PC, a real USB stick, other Linux distributions, a real reboot.**

## The site check {#sec:tests-sitecheck}

`tests/sitecheck/` looks at the whole site the way a school does: plain HTTP on a LAN address (never loopback), three
engines (Chromium, Firefox, WebKit), widths 1280 and 390 px, and every role (signed out, waiting, student, validator,
teacher, TV link). It exists because two bugs passed all the other tests for exactly these reasons (chat sending needed
`crypto.randomUUID`; `/c//admin` links on a fresh hub). Per page it reports JavaScript exceptions, console errors, HTTP
errors, sideways scroll, raw text keys, `undefined`, `NaN`, `[object Object]`, `{placeholders}`, links to `/c//...`, loading
shapes that never go away, missing icons and "Page not found" where the page should exist.

```
# 3 engines, on a COPY of a demo folder
OUT=/tmp/sitecheck PORT=8197 tests/sitecheck/run.sh demo /path/to/demo-data
# empty and part-filled hubs
OUT=/tmp/sitecheck tests/sitecheck/run.sh fresh
.venv/bin/python tests/sitecheck/empty_states.py --engine firefox \
    --out /tmp/sitecheck/fresh-firefox
```

`run.sh demo` copies the demo with SQLite's backup call (`copy_demo.py`), serves the copy on its own port, runs `crawl.py`
(read only) and then `flows.py` (24 click-through flows that **change data**, so only on a copy), and prints the
numbers. `run.sh fresh` runs `empty_states.py`, which starts its own hub and walks it through six states (fresh, nothing,
classes only, a draft challenge, an open challenge with no entrants, a student joined). Sign-in passwords come from the
environment (`CHUB_SITECHECK_TEACHER_PW`, `CHUB_SITECHECK_PW`, `CHUB_SITECHECK_TV`); `run.sh demo` reads them from the
`DEMO-ACCOUNTS.txt` of the demo folder. The exit code is 1 when any problem is left. Details and the known noise of
WebKit and Firefox are in `tests/sitecheck/README.md`. The app in `static/app` is what is served: build it first.
`tests/ui/test_sitecheck_empty.py` runs `empty_states.py` in Chromium inside pytest.

## The offline rehearsal {#sec:tests-rehearsal}

`tests/rehearsal/` runs one real challenge through the screens on a **school LAN with no internet**: a Docker network
`chub-lan` (192.168.45.0/24, `--internal`: no route out), a Gogs 0.14.4 at `192.168.45.220:3000`, and a fresh hub PC at
`192.168.45.10` installed **only from the USB folder**. Browsers (Chromium, Firefox and WebKit mixed) are fenced: a request
to any other host is aborted and counted as a failure. Only what happens outside the hub is scripted: IT creating Gogs
accounts and students pushing code with `git`.

```
tests/rehearsal/lan.sh up       # network, Gogs, hub PC installed from the USB folder
tests/rehearsal/lan.sh check    # proves: no internet from hub PC or Gogs; they see each other
.venv/bin/python tests/rehearsal/rehearsal.py [phase ...]
.venv/bin/python tests/rehearsal/soak.py 12      # the overnight run, hours as the argument
tests/rehearsal/lan.sh down     # removes containers, volume, network, Gogs data
```

- `lan.sh up` needs the USB folder (`bundle/build.sh --no-wsl --no-devkit --no-student-kit`) and the base image `chub-airgap-base:debian-bookworm-slim`, which `tests/bundle/airgap_test.sh` builds. The hub PC container gets at most 6 cores (`CHUB_REHEARSAL_CPUS`). The state, the Gogs admin password (generated, mode 0600) and the screenshots are in `$CHUB_REHEARSAL_STATE` (default `/var/tmp/chub-rehearsal`), never in git.
- `rehearsal.py` has the phases `it` (school IT makes the Gogs accounts), `setup`, `gogs`, `sandbox`, `classes`, `challenge`, `images`, `open`, `signup`, `shared_address`, `approve`, `roles`, `join`, `live` (30 students, three validators and the TV board at once; the hub is killed with -9 during an eval), `check` (the outcome of every student's model), `final` and `report`. Each phase records itself in `progress.json`, a failed phase can be fixed and run again, and every finding is appended to `findings.jsonl` (kinds `bug`, `ux`, `critical`, `outcome`, `phase_failed`, `minor`).
- The photos are COCO128 and the 30 students' models come from `tests/rehearsal/make_assets.py <coco128 dir> <out dir>` (assets are made in `.tools/rehearsal/assets`). The COCO128 photos are used **only** for the rehearsal: never ship them and never show them in a document.
- `soak.py` records every 5 minutes the CPU, memory, size of the data folder, the time of the board request, the evals and the outcome counts, and the heap and DOM size of three pages left open all night (TV, teacher, student). It plans three faults: kill -9 of the hub at +2 hours, a restart of the sandbox engine at +4 hours, and a backup run at +6 hours.
- `soak_setup.py` prepares the overnight run as a teacher would.
- The rehearsal found, and the project fixed, the problems listed in the Release Notes (CHUB-REL, chapter *Changes and fixes*).

> **Warning:** The rehearsal uses cores, memory and containers named `chub-lan-*`. Do not start it on a machine that runs
> other heavy work, and never delete `/var/tmp/chub-rehearsal` while a rehearsal runs.

## Rule coverage {#sec:tests-rules}

```
.venv/bin/python tools/rule_coverage.py            # per area: rules, tested, by hand
.venv/bin/python tools/rule_coverage.py --missing  # also list the rules without a test
```

At the time of writing it prints `529 rules, 509 with automatic tests, 20 checked by hand, 0 without a test`. A rule counts
as tested when its ID appears in a test name or in the text of a test file.

## Which suites to run for which change {#sec:tests-which}

Table: What to run {#tbl:tests-which widths=44,56}

| You changed | Run |
|---|---|
| a scoring formula or parser | `tools/dev.sh test tests/unit/scoring`, then `tests/api` |
| an API route or a rule | `tools/dev.sh test` (unit + api), plus the rule's own test with `-k` |
| `hub/fetch.py`, `hub/gogs.py`, `hub/commits.py` | `tests/e2e` |
| `hub/sandbox/`, `sandbox_image/` | `tests/escape`, `tests/e2e`, `tests/fault` |
| `hub/ops.py`, `bundle/` | `tests/bundle/test_ops.py`, `tests/fault`, `tests/bundle/airgap_test.sh` |
| a screen in `web/src` | `npm run check`, `tools/dev.sh ui`, the matching file in `tests/ui`, then `tests/sitecheck` |
| a theme | `python3 tests/ui/theme_check.py` |
| a text | `tests/unit/test_text_files.py` and the UI smoke test |
| before a release | everything above, then the rehearsal if a school is going to use it |

# Building the USB folder and releasing {#sec:release}

This chapter explains how the USB folder is built, how a change reaches a school hub PC (with internet and without),
and how upgrade and rollback work. Whoever ships a new version needs it.

## What the USB folder contains {#sec:release-what}

`bundle/build.sh` writes `bundle/out/ChallengeHub-<version>/`:

Table: The USB folder {#tbl:usb widths=22,24,54}

| Part | Built by | Content |
|---|---|---|
| `linux/` | `build.sh` | portable Python 3.12 with the hash-locked packages, the app code, the static Docker engine and `crun`, the sandbox image tar, `install.sh`, `uninstall.sh`, `preflight.py`, `chub`, the systemd units |
| `windows/` | `windows/build-wsl.sh` | `chub-wsl.tar` (the WSL2 file system: Debian slim with the same Linux release and the image preloaded), the WSL installer `.msi`, `install.ps1`, `install.bat`, `selftest.ps1`, `selftest.bat`, `uninstall.bat` |
| `devkit/` | `build-devkit.sh` | the project source, Node.js, `node_modules`, the wheels, a portable Python, `setup.sh` (@sec:setup-kit) |
| `student-kit/` | `build-student-kit.sh` | the miner template, `local_check.py`, the scoring code, a portable Python for Linux and Windows |
| `MANIFEST.sha256` | `build.sh` | SHA256 of every file; the installers check it first (O-01) |
| `START-HERE.txt`, `README-offline-install.md` | `build.sh` | the first page for school IT (from `bundle/START-HERE.txt` and `docs/offline-install.md`) |

The Linux release payload (`linux/release/`) has `VERSION` (lines `VERSION=`, `BUILD_EPOCH=`, `BUILD_DATE=`, `PYTHON=`,
`DOCKER=`, `CRUN=`), `app/` (copies of `hub/`, `static/`, `sandbox_image/`, `docs/`, `student_kit/` and `pyproject.toml`),
`bin/`, `engine/`, `images/chub-sandbox-1.tar`, `python/` and `systemd/`.

## The full build (needs internet the first time) {#sec:release-full}

Needs on the build machine: `curl`, `tar`, `gzip`, `sha256sum`, `docker`, `uv`, `unzip` (the script checks them), `zstd` for
`--zst`, and `libatomic1` for the dev kit.

```
bundle/build.sh [--no-wsl] [--no-devkit] [--no-student-kit] \
                [--rebuild-image] [--rebuild-ui] [--zst]
```

Table: Options of `bundle/build.sh` {#tbl:build-opts widths=24,76}

| Option | Effect |
|---|---|
| `--no-wsl` | skip the big Windows part (`chub-wsl.tar` and the WSL installer) |
| `--no-devkit` | skip `devkit/` |
| `--no-student-kit` | skip `student-kit/` |
| `--rebuild-image` | rebuild the sandbox image even if `bundle/out/chub-sandbox-1.tar` is newer than the files of `sandbox_image/` |
| `--rebuild-ui` | run `npm run build` in `web/` first (needs `web/node_modules`) |
| `--zst` | also write `bundle/out/ChallengeHub-<version>.tar.zst` next to the folder |

`bundle/build.sh --help` prints this list. The steps (the script prints a heading for each):

1. **Downloads** into `bundle/out/cache/`, each checked against the SHA256 in `bundle/versions.env` (portable Python, the Docker engine, `crun`, Node.js, the WSL installer, the Windows embeddable Python). A file that is already in the cache with the right hash is not downloaded again, so **a second build needs no internet** unless a pin changed.
2. **Sandbox image tar**: built by `sandbox_image/build.sh` if missing or older than `sandbox_image/`.
3. **Web UI**: with `--rebuild-ui` it is built; otherwise `static/index.html` and `static/app/assets` must already exist (else the script stops: "the web UI is not built").
4. **Linux release**: portable Python, the runtime packages from `bundle/locks/runtime.lock` (hash-locked, no dependencies resolved at build time), the app code, the engine files, `VERSION`.
5. **USB folder** assembled; 6. **Windows part**; 7. **dev kit**; 8. **student kit**; 9. **`MANIFEST.sha256`**.

The version number comes from `hub/__init__.py` (a line that must read exactly `VERSION = "x.y.z"`); the folder is named
`ChallengeHub-<version>`.

### Pins {#sec:release-pins}

Everything that is downloaded is pinned in `bundle/versions.env` (exact version and SHA256). **Rule: every pinned release is
at least two weeks old.** To update a pin: change the version and file name in `versions.env`, delete the old file in
`bundle/out/cache/`, run `CHUB_TRUST_NEW=1 bundle/build.sh`, compare the SHA256 it prints with the publisher's page, paste it
into `versions.env`, and build again. The Python wheels are pinned with hashes in `bundle/locks/*.lock`; refresh them with
`bundle/locks/relock.sh` (needs internet and `uv`) and review the diff.

## The release checklist {#sec:release-checklist}

- [ ] All suites pass (@sec:tests-which). The rehearsal was run if a new school will use it.
- [ ] The rule rows in `docs/edge-cases.md` match the code (`tools/rule_coverage.py` says `0 without a test`).
- [ ] The version in `hub/__init__.py` is **new** (@sec:release-offline explains why it must be).
- [ ] `npm run check` has 0 errors; `tools/dev.sh ui` was run **after** the version change (the version is baked in).
- [ ] The documents match the product (the Release Notes CHUB-REL have the new entries).
- [ ] The USB folder was built; `sha256sum --check --quiet MANIFEST.sha256` (inside the folder) prints nothing.
- [ ] `tests/bundle/airgap_test.sh --no-build`, `tests/bundle/devkit_test.sh` and, if the Windows part changed, `tests/bundle/wsl_rootfs_test.sh` end with OK.
- [ ] The first install at a school is preceded by `selftest.bat` / `chub selftest` on the real hub PC.

## Releasing a change with no internet {#sec:release-offline}

With only the dev kit you can ship changes to the **program files** (`hub/`, `web/`, `static/`, `docs/`, `student_kit/`,
`sandbox_image/` files, but not new packages or a new sandbox image).

1. Change the code and test it: `tools/dev.sh test` (@sec:tests-quick).
2. If you changed `web/src`: `tools/dev.sh ui`.
3. Change the version in `hub/__init__.py` (for example `0.1.0-dev` to `0.1.1`). If you also changed the web app, run `tools/dev.sh ui` again so the new version is baked into it.
4. Make the new USB folder from the old one:

```
tools/repack.sh /path/to/ChallengeHub-OLD /path/to/ChallengeHub-NEW
```

   `repack.sh` checks that the old folder is a Challenge Hub folder, that the new path does not exist, that the version in
   `hub/__init__.py` differs from the old one ("hub/__init__.py still says version X. Change the version first.") and that
   the web page is built. It links the unchanged big parts with hard links (or copies them: about 1 GB, when the file
   system does not allow links), replaces `app/` with the files of your working copy, rewrites `VERSION`
   (with the new `BUILD_EPOCH` and `BUILD_DATE`) and writes a new `MANIFEST.sha256` for `linux/`.
5. On the school machine: `sudo chub upgrade /path/to/ChallengeHub-NEW`. On Windows run it inside the system: `wsl -d chub -u root -- chub upgrade /mnt/c/Temp/ChallengeHub-NEW`. (The Windows path has not yet been run on a real Windows PC.)

Limits and cautions:

- `repack.sh` makes only the **Linux** folder (`linux/` and `START-HERE.txt`). The `windows/`, `devkit/` and `student-kit/` folders of the old USB folder are not copied; keep the old folder for them. An upgrade of a Windows hub uses the Linux part inside WSL.
- The new folder's `BUILD_EPOCH` is the time of your dev PC. The installer refuses a hub PC whose clock is more than a day before it ("The computer clock says ... but this bundle was made on ..."), so keep your dev PC clock right.
- **Always change the version.** The installer names release folders by version; with the same version it would replace the running release and there would be no previous release to roll back to.
- New Python packages or a new sandbox image need the full `bundle/build.sh` once (internet), because the wheels, the image tar and the pins change.

## Upgrade and rollback: how they work {#sec:release-upgrade}

The code is in `hub/ops.py` and `bundle/linux/install.sh`. `chub upgrade <folder>` runs `install.sh --yes` of the **new**
folder (`bundle/linux/bin/chub`); `chub rollback` calls `ops.rollback()`. (`python -m hub.ops upgrade <folder>` does the
manifest check and the guard in Python and then calls `install.sh --yes --prepared`; it is the same sequence.) The install
layout on the hub PC is fixed (O-13): `/opt/challenge-hub/releases/<version>` for each release, symbolic links `current` and
`previous`, the data folder `data/` that is never replaced, `backups/`, `engine/`, `logs/`, `home/`, `state.json`.

**Upgrade**, in the order `install.sh` does it:

1. Preflight: administrator, x86-64, the bundled Python runs, and **every file under `linux/` is checked against `MANIFEST.sha256`**. A damaged copy stops here with the names of the bad files (O-01). Then the checks of `preflight.py` (disk, file system, clock, port).
2. Safety (when an installation with data exists): the **old** program's `upgrade-guard` runs (`ops.upgrade_guard()`). It refuses while an evaluation is running or a challenge is in `ending` or `final_running`. An eval whose deadline has passed and which has no live job (left behind by a crash) does **not** block it (O-44). The message tells the teacher to wait, or to restart the hub (`chub stop`, `chub start`) so that the stuck eval closes as "server restart". Then it makes a backup tagged `pre-upgrade` and writes `backups/pre-upgrade.json` (path, schema version, time). An old version without an upgrade guard gets a plain copy of the database instead.
3. It stops the hub and the engine, copies the release to `releases/<version>`, flips `previous` and `current`, keeps only these two releases, writes `state.json`, installs the systemd units and starts the nightly backup timer, and starts the services.
4. The new hub applies the pending migrations at its first start (`db.migrate()`).

**Rollback** (`ops.rollback()`, the hub must be stopped, `chub` does it):

1. There must be a `previous` link.
2. If the database schema is **newer** than the highest migration of the previous release, the previous program could not read it. Rollback then restores the backup named in `pre-upgrade.json` (`restore(..., keep_machine=True, migrate=False)`), and says clearly that **work done after the upgrade is lost**. If that backup is missing, rollback refuses ("Do not roll back; ask for help").
3. If the schema did not change, only the links are swapped and `state.json` is updated: no data is changed.

Other commands of `chub` that you will use when shipping: `chub version`, `chub status`, `chub selftest`, `chub backup`,
`chub restore <file>|--latest`, `chub diagnostics`, `chub logs hub|engine [-f]`, `chub set-port N`. `chub help` prints the full list.
On a hub PC all of them need administrator rights; `chub` re-runs itself with `sudo`.

## Building these manuals {#sec:release-docs}

The manuals (`docs/manuals/src/*.md`) are Markdown in the dialect of `docs/manuals/STYLE.md`. `bash docs/manuals/tools/build.sh
CHUB-DEV` builds one into a Word file and a PDF with the Docker image `chub-docs:1` (made from `docs/manuals/tools/Dockerfile`
with `docker build -t chub-docs:1 docs/manuals/tools`). It ends with the checker's `OK` and a Word schema check, and
writes page images to `docs/manuals/build/pages/<ID>/`.

# Debugging recipes {#sec:debug}

This chapter gives the first steps for the problems you will meet most. Each recipe says what to look at and in which
order. Everyone who fixes a bug needs it.

## Find the code for a behaviour {#sec:debug-find}

1. If you know the rule ID: `grep -rn "L-34" hub tests docs`. If not, search `docs/edge-cases.md` for the words.
2. A text on the screen: `grep -n "the words" static/texts/*.json` gives the key; `grep -rn "the.key" web/src` gives the screen.
3. An API address: `grep -rn "/api/library/send" hub web/src`. The route list is at the end of the module in `hub/api/`.
4. A message the user sees is `errors.<code>`: `grep -rn "\"<code>\"" hub` finds who raises it.

## Where the logs are {#sec:debug-logs}

- A dev run (`tools/dev.sh serve`, `python -m hub ... serve|demo`): the console. `[server] log_level` in `config.toml` is `debug`, `info`, `warning` or `error`.
- An installed hub PC: `/opt/challenge-hub/logs/hub.log` and `engine.log`. `chub logs hub` shows the last 100 lines, `chub logs hub -f` follows, `chub logs engine` shows the engine. The log has five files of 5 MB (O-46).
- The log never has tokens or passwords (rule `CLAUDE.md`). A `500 server_error` in the browser has its exception in the log.
- `chub diagnostics` writes a zip (status, settings without secrets, table counts, the audit chain check, system and engine information, the end of the logs) to give to somebody for help (O-57).

## Is the hub healthy? {#sec:debug-status}

```
curl -s http://127.0.0.1:8090/api/health
.venv/bin/python -m hub --data /path/to/data status
chub status
```

`status` prints, among others: `version`, `data_dir`, `port`, `hub_running`, `schema_version`, `sandbox_ok`,
`needs_calibration`, `echo_baseline_ms`, `per_ip_limits`, `selftest_last`, `backup_status`, `challenges_running`,
`disk_free_gb`, `latest_backup`. `.venv/bin/python -m hub --data /path/to/data check-audit` prints "Audit log intact." or the row
where the chain was broken (exit code 2).

## Look into the database {#sec:debug-db}

The `sqlite3` program may not be installed. Use Python, read only (it is safe while the hub runs):

```
.venv/bin/python -c "
import sqlite3
c = sqlite3.connect('file:/path/to/data/hub.sqlite?mode=ro', uri=True)
print(c.execute('select kind, state, count(*) from jobs group by 1, 2').fetchall())
q = 'select number, kind, state, deadline_at from evals order by id desc limit 5'
print(c.execute(q).fetchall())
"
```

Useful tables: `jobs` (kind, state, lease_until, error), `evals` (state, deadline_at), `eval_results` (state, category,
message, latency_state), `commits`, `entrants`, `users` (status, gogs_state), `challenges` (state, settings), `audit`
(append-only), `settings` (site settings as JSON), `meta` (`schema_version`). Never write to the database by hand while the
hub runs; use the program or a test.

## Call the API by hand {#sec:debug-curl}

Every request except a GET needs the header `X-CHUB: 1`. Sign in once with a cookie jar:

```
curl -s -c /tmp/jar -H 'X-CHUB: 1' -H 'Content-Type: application/json' \
     -d '{"username":"USER","password":"PASSWORD"}' http://127.0.0.1:8093/api/login
curl -s -b /tmp/jar http://127.0.0.1:8093/api/challenges
curl -s -b /tmp/jar -H 'X-CHUB: 1' -H 'Content-Type: application/json' -d '{}' \
     http://127.0.0.1:8093/api/...
```

The cookie is named `chub_session`. Do not type a real password into a shared shell history: use a demo account of a demo copy.
A `404` for a page you know exists is usually the role rule (S-05); a `403 csrf` is the missing header; a `403
must_change_password` means the account must change its password first.

## An eval does not finish, or a slot was skipped {#sec:debug-eval}

1. Look at `jobs`: `select id, kind, state, lease_until, error from jobs where state in ('queued','leased','running')`.
2. Look at the eval: `state` and `deadline_at`. A `running` eval past its deadline with a dead job is closed by the scheduler every 30 seconds (grey "server restart", O-22, L-29). If you see one stay for long, read `hub.log` for an exception in the scheduler loop.
3. A skipped slot has a reason in the eval row or the audit: busy, outside eval hours, skipped by the teacher, "new machine, calibrate first" (`needs_calibration`, T-11), no active models (L-32), sandbox down.
4. Check the engine and the sandbox: `chub selftest`; `chub status`. Leftover containers carry the label `chub.run`. On a hub PC, use the hub's own engine:

```
DOCKER_HOST=unix:///run/chub-engine.sock \
  /opt/challenge-hub/current/engine/bin/docker ps -a --filter label=chub.run
```
5. A red card has `category` and `message` (`crash`, `timeout`, `too_slow`, `bad_output`, `oom`, `import_error`, ...), the stderr tail in `log_blob` (shown to the student when the setting "reveal live logs" allows, always to the teacher). A grey card is never the student's fault (`server_restart`, `server_busy`, `excluded_latency`, ...).
6. A model that is too slow only because the hub PC was busy is grey "server busy" (R-10 with R-31): compare `echo_ms` with the `echo_baseline_ms` setting (a difference of more than 5 ms means busy).

## The hub does not start {#sec:debug-start}

- **Exit code 3.** A wrong value in `config.toml` (the message names the section and key), a damaged database (the file is moved aside to `hub.sqlite.corrupt-<time>` and nothing is deleted; restore with `chub restore --latest`), or a database newer than the program ("Use the matching (newer) Challenge Hub version"). The service does not restart in a loop (O-19, O-38, O-43).
- **Exit code 4.** Another hub uses the same data folder (`hub.lock`, O-20).
- The port is in use: change `[server] port` in `config.toml` or `chub set-port N`.
- The web page says "not built yet" (HTTP 503): run `tools/dev.sh ui`.

## A screen is wrong {#sec:debug-ui}

1. Open the browser console (F12). Look for red errors and failed requests.
2. A raw text key on the screen: the key is missing from the text files (@sec:recipe-text).
3. Does it happen with fake data? Open the address with `?mock=1&role=teacher`. If it is fine there, the problem is in the data or the API; if not, in the screen.
4. Run `cd web && npm run check`. A type error often shows the cause.
5. An old page after a change: reload with Ctrl+F5. A page that reloads by itself once after an upgrade is the version check (O-45).
6. Only on a school PC, not on yours: it is probably plain HTTP or another browser. Use the site check (@sec:tests-sitecheck).
7. A layout problem at one width: `tests/ui/test_header_fit.py` shows how to test widths. The top bar must never scroll sideways from 861 px up (O-59).

## A test fails {#sec:debug-test}

```
.venv/bin/python -m pytest -x -vv --tb=short tests/api/test_x.py::test_name
.venv/bin/python -m pytest -x -s -k D59 tests/ui
```

`-x` stops at the first failure, `-vv` shows full differences, `-s` shows prints. If the failure is "docker is not available"
or "Gogs dev instance unavailable", the test was skipped, not failed: Docker or the image is missing. If a UI test cannot find an
element, build first (`tools/dev.sh ui`), look at a screenshot (`page.screenshot(path=...)` in the test) and remember that the
hub's security policy forbids Playwright's `wait_for_function` (use `wait_js` from `tests/ui/conftest_real.py`). For a test of time,
use the fake clock; never `sleep`.

## A change that works on your PC but not at the school {#sec:debug-school}

Think about what is different: plain HTTP on a LAN address; browsers other than Chromium; one shared address for the whole
class (sign-ups are limited to 20 per computer address per hour, P-17); a slower or busier hub PC (latency limits, R-31, T-15);
a hub PC with a different time zone than the browsers (O-48); a real Gogs that behaves like 0.14.4 (`docs/gogs-facts.md`);
Windows with WSL2 behind a port forward (the hub then sees one address for all students). The offline rehearsal found most
of these (@sec:tests-rehearsal).

# Glossary {#sec:glossary}

| Term | Meaning |
|---|---|
| Challenge Hub, the hub | the product: the web app and its sandbox on the hub PC |
| hub PC | the computer (Linux, or Windows with WSL2) that runs the hub |
| dev machine, dev VPS | where the code is changed; the original online development server |
| dev kit | `devkit/` in the USB folder: source, Node, packages and Python for offline work |
| USB folder | the offline install folder `ChallengeHub-<version>` |
| Gogs | the school's git server where students keep their code |
| challenge-bot | the normal Gogs account the hub uses to read repos; its token is its key |
| teacher, student, validator | the three roles |
| challenge | one competition |
| entrant | who competes: one student (individual mode) or one group (group mode) |
| miner | the entrant's `miner.py` plus `.onnx` model (the SN44 / TurboVision miner contract) |
| commit | choosing a Gogs commit (SHA) as the active model |
| sandbox | the locked container a miner runs in; the sandbox engine is the hub's own Docker (`chub-engine`) |
| eval | one cycle: the same N live images for every active model, every X minutes |
| pool | where an image is used: Sample (public), Live (evals), Final (hidden) |
| preset | the way pillars are computed: `sn44` or `coco` |
| pillar | one part of a score (mAP50, FP, ...); raw = weighted pillars; after = after θ and β |
| rule ID | an identifier such as `C-08` of a rule in `docs/edge-cases.md`; also in test names |
| Spec | the description of one challenge setting in `hub/challenges.py` (`SETTINGS`) |
| job | durable background work in the table `jobs` (lease, heartbeat, attempts) |
| lease | the time a worker owns a job (120 s), or the 6 s lock of the poll leader tab |
| migration | a numbered SQL file in `hub/migrations/` that changes the schema |
| snapshot | an immutable copy of the files of one commit; also the stored board JSON |
| blob | a file stored by its SHA256 in `data/blobs/` |
| data folder | everything a hub keeps: `config.toml`, the database, blobs, backups |
| `chub` | the command on a hub PC that wraps `python -m hub` and `python -m hub.ops` |
| runes | Svelte 5's `$state`, `$derived`, `$effect`, `$props` |
| mock | the fake API layer for the design preview and some UI tests (`?mock=1`) |
| site check | `tests/sitecheck`: the whole site on plain HTTP, as every role, in three browsers |
| rehearsal | `tests/rehearsal`: a whole course on an offline LAN with a real Gogs |
| repack | `tools/repack.sh`: a new USB folder from an old one plus changed code, offline |

# Index of commands {#sec:index-commands}

Table: Commands used in this guide {#tbl:index-cmds widths=50,30,20}

| Command | What | Section |
|---|---|---|
| `./setup.sh ~/challenge-hub-dev` | unpack the dev kit | @sec:setup-kit |
| `tools/dev.sh setup-check` | check Python, Node, packages | @sec:setup-kit |
| `tools/dev.sh test [args]` | run tests (default unit and api) | @sec:tests-quick |
| `tools/dev.sh ui` | build the web app | @sec:frontend-build |
| `tools/dev.sh ui-watch` | Vite dev server on 5173 | @sec:frontend-build |
| `tools/dev.sh serve [port]` | run a hub on `./data-dev` | @sec:run-serve |
| `tools/dev.sh shell` | shell with Python and Node | @sec:frontend-build |
| `python -m hub --data D serve` | run a hub | @sec:run-serve |
| `python -m hub --data D demo [--rebuild] [--port N]` | run the demo hub | @sec:run-demo |
| `python -m hub --data D check-audit` | verify the audit chain | @sec:debug-status |
| `python -m hub --data D status` | print the status | @sec:debug-status |
| `cd web && npm run check` | type check | @sec:frontend-build |
| `python3 tests/ui/theme_check.py` | check every theme | @sec:recipe-theme |
| `.venv/bin/python tools/rule_coverage.py [--missing]` | rule coverage | @sec:tests-rules |
| `.venv/bin/python -m pytest -q -k C08` | one rule | @sec:rules-order |
| `tests/bundle/airgap_test.sh` | air-gap install test | @sec:tests-bundle |
| `tests/bundle/devkit_test.sh` | dev kit test | @sec:tests-bundle |
| `tests/sitecheck/run.sh demo\|fresh` | site check | @sec:tests-sitecheck |
| `tests/rehearsal/lan.sh up\|check\|down` | the offline LAN | @sec:tests-rehearsal |
| `sandbox_image/build.sh` | build the sandbox image | @sec:recipe-package |
| `bundle/build.sh [options]` | the full USB build | @sec:release-full |
| `tools/repack.sh OLD NEW` | a new USB folder offline | @sec:release-offline |
| `chub upgrade FOLDER`, `chub rollback` | upgrade and go back | @sec:release-upgrade |
| `bash docs/manuals/tools/build.sh CHUB-DEV` | build this document | @sec:release-docs |
