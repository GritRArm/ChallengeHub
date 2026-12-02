# Challenge Hub

An offline classroom YOLO challenge for a school LAN, modelled on the public track of Bittensor subnet 44
(TurboVision). Students push a `miner.py` plus an `.onnx` model to the school's Gogs server. The hub runs every
model in a locked CPU sandbox on the same images every few minutes and shows an SN44-style leaderboard. A hidden
final evaluation decides the ranking.

- **Runs with no internet.** Everything (Python, packages, the sandbox engine, the sandbox image, fonts) is in
  the USB folder.
- **Roles:** teacher (runs the hub), students (compete, alone or in groups), validators (seniors who audit and
  mentor).
- **Built in:** image library with a labeling tool, sample/live/final pools, eval cycles, latency gate, copy
  tie-break, final evaluation, grades CSV, chat channel, audit log, nightly backups and nine themes.
- **Students keep the real miner contract** (`class Miner`, `predict_batch`, ONNX only), so their skills carry
  over to the real subnet. No TurboVision code is copied.

## Download and install (Linux hub PC)

1. Download the files of the [latest release](https://github.com/GritRArm/ChallengeHub/releases/latest) and
   check them against `SHA256SUMS.txt`.
2. Unpack (the 7-Zip program for Linux is in the release too):
   ```
   tar -xJf 7z2606-linux-x64.tar.xz        # gives the program 7zz
   ./7zz x ChallengeHub-1.0.0-linux.7z      # the hub, the student kit and the manuals (402 MB)
   ./7zz x ChallengeHub-1.0.0-devkit.7z     # only to change the code offline (354 MB)
   ```
3. Install and start:
   ```
   cd ChallengeHub-1.0.0/linux
   sudo ./install.sh
   ```
4. Open `http://<hub-PC-address>:8090` in a browser. Choose **Set up** and create the first teacher account with
   the one-time setup code that the installer prints (lost it? `sudo chub setup-code`).

You need a 64-bit Intel/AMD PC with 8 GB memory, 4 cores and 50 GB free disk (20 GB minimum). The full
steps, with what to do when something goes wrong, are in `README-offline-install.md` in the USB folder and in
the Installation Guide.

## Manuals

The release includes the manuals as PDF (to read) and Word (to edit). Their sources are in
[`docs/manuals/src`](docs/manuals/src).

| Document | For |
|---|---|
| CHUB-TCH Teacher Manual | the teacher who runs the hub |
| CHUB-USR Student and Validator Manual | students and validators |
| CHUB-INS Installation Guide | school IT and the teacher |
| CHUB-OPS Operations and Maintenance Guide | backups, upgrades, health, problems |
| CHUB-DEV Developer Guide | anyone who changes the code |
| CHUB-SRS, CHUB-SAD, CHUB-SDD, CHUB-API | requirements, architecture, design, HTTP API |
| CHUB-TST, CHUB-SEC, CHUB-REL, CHUB-TPN | tests, security, release notes and known issues, third-party notices |

## For developers

```
python3.12 -m venv .venv && .venv/bin/pip install -e '.[dev]'    # or the offline devkit in the USB folder
.venv/bin/python -m pytest -q tests/unit tests/api                 # fast tests
cd web && npm ci && npm run build                                  # the web pages (Svelte 5 + Vite)
bundle/build.sh --no-wsl                                           # the offline USB folder (Linux)
```

Start with the Developer Guide (CHUB-DEV), [`CLAUDE.md`](CLAUDE.md) (rules for every change) and
[`docs/edge-cases.md`](docs/edge-cases.md). Every behaviour rule there has an ID (for example `C-08`), and the
tests that cover a rule carry the ID in their name.

| Folder | What it holds |
|---|---|
| `hub/` | the server: Starlette + SQLite, scheduler, scoring, sandbox driver, Gogs client |
| `web/` | the web pages (source); built into `static/app/` |
| `static/` | texts, themes and fonts that can be edited without a rebuild |
| `sandbox_image/` | the locked container that runs student code |
| `student_kit/` | the miner template and `local_check.py` for students |
| `bundle/` | builds the offline USB folder |
| `tests/` | unit, API, sandbox escape, fault, end-to-end and browser tests, plus the offline school rehearsal |
| `docs/` | plan, architecture, edge cases, guides and the manuals |

## Status

Version 1.0.0. It has been tested with about 1,800 automated tests, an offline install with no network card,
and an offline school rehearsal (Gogs 0.14.4, 30 students, Chromium, Firefox and WebKit). It has not yet run
with a real class. The known issues are listed in the Release Notes (CHUB-REL).
