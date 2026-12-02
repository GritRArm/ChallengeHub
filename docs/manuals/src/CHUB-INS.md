---
id: CHUB-INS
title: Installation Guide
subtitle: Installing Challenge Hub on Linux and Windows, step by step, with no internet
version: 1.0
date: 2026-12-02
status: Issued for review
audience: School IT and the teacher who installs the hub PC and connects it to Gogs
history:
  - 1.0 | 2026-12-02 | Challenge Hub project | First issue
---

# Before you start {#sec:before}

This chapter lists everything that must be ready before you plug in the USB stick: the computer that will run the hub, the Gogs server, the network and the people who do each part. It is for school IT and for the teacher. Read it once, tick the boxes in @sec:checklist-before, and the installation itself takes less than an hour.

## What you are installing {#sec:what}

**Challenge Hub** (the hub) is a web application for a classroom YOLO challenge. Students keep their code in the school **Gogs** server (Gogs is a small git server that the school already runs). The hub reads their repositories, runs each student's model inside a locked container (the **sandbox**) and shows a leaderboard. Everything runs on one computer, the **hub PC**, on the school network. The hub never needs the internet: the USB folder holds the program, its own Python, the container engine and the sandbox image.

@fig:lan shows the parts. Students, the teacher and the TV open the hub in a browser. The hub reads Gogs with one normal Gogs account named **challenge-bot**; the key of that account is its **token**. School IT runs Gogs and the network. The teacher runs the hub.

![The school network: classroom PCs, the hub PC, the Gogs server, the TV. The hub PC needs no route to the internet.](../assets/diagrams/dg-deploy-lan.png){#fig:lan width=95%}

@tbl:who shows who does which part.

Table: Who does what during the installation {#tbl:who widths=22,48,30}

| Part | Who | Where in this guide |
|---|---|---|
| Prepare the Gogs server and the `challenge-bot` account | School IT | @sec:it-request, @sec:gogs |
| Give the hub PC a fixed address and open port 8090 | School IT | @sec:network |
| Copy the USB folder and run the installer | School IT or the teacher | @sec:linux or @sec:windows |
| Create the first teacher account | The teacher | @sec:teacher |
| Make the bot token and connect Gogs | The teacher (with the password of `challenge-bot` from IT) | @sec:gogs |
| Optional: switch on HTTPS | School IT | @sec:https |

## The hub PC {#sec:pc}

The hub PC is one computer. It can be a normal desktop PC or a small server. It must stay switched on during a challenge. @tbl:pc lists what it needs. The Linux installer checks the items marked "installer"; the others are advice.

Table: Requirements of the hub PC {#tbl:pc widths=20,40,40}

| Item | Needed | What the installer does |
|---|---|---|
| CPU | 64-bit Intel or AMD (x86-64). ARM computers (and Raspberry Pi) do not work. | Linux and Windows installers refuse an ARM CPU (O-02). |
| CPU cores | 4 or more. The sandbox uses all cores except core 0, two cores for each run. | Linux: not checked. Windows self-test warns below 4 CPU threads. |
| Memory | 8 GB or more. | Linux: not checked. Windows installer refuses below 4 GB and warns below 8 GB. |
| Free disk | 50 GB or more (the hub needs room for photos, models and backups). | Refuses below 20 GB, warns below 50 GB (O-11). |
| File system | A normal Linux disk: ext4, xfs or btrfs. | Refuses network shares, FAT, NTFS, exFAT, Windows drives and RAM disks for `/opt/challenge-hub` (O-10). |
| Linux | Ubuntu or Debian, kernel 5.10 or newer with cgroup v2 (for example Ubuntu 22.04, Debian 12 and newer). Any Linux with glibc 2.17 or newer starts the installer; Alpine Linux does not work. | Refuses a Linux on which the bundled Python cannot run. The sandbox self-test is the final judge. |
| Windows | Windows 10 22H2 (build 19045) or newer, Windows 11, or Windows Server 2022. Virtualization must be on in the BIOS. Not supported: Windows Server 2019 and older, Windows in S mode. | Refuses each unsupported case and says why (O-04). |
| Administrator rights | One user with administrator rights (Linux: `sudo`). | Refuses without them (O-03). |
| Clock | The right date and time. | Refuses a clock earlier than the date the USB folder was made (O-16). |
| Browser for people | Chrome or Edge 90+, Firefox ESR 115+, Safari 15+. Older browsers see a "not supported" page (O-32). | - |

> **Important:** The tested Linux was Debian 12 (a container image) on a host with kernel 6.8 and cgroup v2. Other distributions, a real USB stick and a real restart of the PC were not tested (see @sec:tested). Always run the installer on the real hub PC a few days before the first challenge.

Two more facts about Linux:

- The installer needs the tools `useradd`, `groupadd`, `flock`, `sha256sum` and either `setpriv` or `runuser` (all part of a normal Ubuntu or Debian). If `setpriv` and `runuser` are both missing it stops with "Neither 'setpriv' nor 'runuser' (package util-linux) was found."
- With systemd (every normal Ubuntu and Debian) the hub starts by itself after every boot. Without systemd, `chub start` must be run after every boot (see @sec:services).

An existing Docker on the same PC is not a problem: the hub has its own engine with its own socket (`/run/chub-engine.sock`) and its own data folder (`/opt/challenge-hub/engine`). The installer says so and leaves Docker alone (O-07). AppArmor or SELinux stay on (O-09).

## The Gogs server and the IT request {#sec:it-request}

The hub reads the students' repositories from the school Gogs server. The Gogs server is not part of the hub and is not on the USB stick. School IT must provide it before the hub can be connected (@sec:gogs). @tbl:itreq is the request the teacher sends to school IT; the same text is in the file `it-request-gogs.md` of the project.

Table: The request to school IT (Gogs) {#tbl:itreq widths=6,44,50}

| # | Request | Why |
|---|---|---|
| 1 | Run **Gogs 0.14.4 or newer**. | Gogs 0.14.2 and older have a critical security bug (CVE-2026-52813, CVSS 10): any signed-in student could take over the server. 0.14.4 also fixes a password-reset sign-in bypass. |
| 2 | Create a **normal** user `challenge-bot` (not an administrator) and give its password to the teacher. | The hub reads the repositories as this user. |
| 3 | Keep **git over HTTP** switched on. | The hub downloads commits over HTTP with the bot's token. |
| 4 | Let normal users create organizations (`[admin] DISABLE_REGULAR_ORG_CREATION = false`), or create the organizations that the hub exports. | In group mode each group uses an organization repository. On Gogs 0.14.4 the API still lets users create organizations even when this switch is on, so the switch alone does not block it. |
| 5 | Repository creation limit of at least 2 per user (`[repository] MAX_CREATION_LIMIT = -1`, or 2 or more). | Each student needs a challenge repository and a small verification repository. |
| 6 | If a proxy stands in front of Gogs, allow request bodies of at least **100 MB**. | Student models (`.onnx` files) are 10 to 50 MB. |
| 7 | Confirm the address and port, for example `http://192.168.45.220:3000`. | The teacher types it into the hub. |

Not needed: webhooks, administrator tokens, LFS, OAuth, SSH access, or changes to `LOCAL_NETWORK_ALLOWLIST`. Every student needs a Gogs account: the hub checks that each student owns the account they give (the student puts a one-time code into a small file; no passwords are shared). The hub only reads from Gogs and never writes to it.

## Network and addresses {#sec:network}

- **Address.** Students type the address of the hub PC, for example `http://192.168.45.10:8090/`. Give the hub PC a fixed address (best: a DHCP reservation in the router) so that the address does not change. If it changes, tell the students the new address; nothing else breaks (O-26).
- **Port.** The default port is **8090**. Inbound TCP 8090 must be open from the school network to the hub PC. Another port can be chosen at install time (`--port`, @sec:linux-options) or later (`chub set-port`).
- **Towards Gogs.** The hub PC must reach the Gogs server (for example port 3000). Nothing else leaves the hub PC.
- **Internet.** Not needed, at install time or later. Proxy settings in the environment are ignored (O-17).
- **Names.** The hub also works under a host name (for example `hub.school.lan`) if the teacher lists the name in **Admin › Site settings › Allowed host names**. A request for any other name gets the answer "Unknown host name. Open the hub by its IP address." (S-12).
- **Time zone.** The hub takes the time zone of the hub PC. A different zone can be set in `config.toml` (@sec:config).
- **Classroom PCs behind one address.** If all students reach the hub through one address (a router doing address translation), the per-address limit would refuse the 21st sign-up in an hour. The teacher then switches off **Limits per computer address** in **Admin › Site settings**; limits per account stay on (S-02, O-34). On Windows the installer's self-test does this by itself (@sec:win-net).

## Checklist before the installation {#sec:checklist-before}

- [ ] The hub PC meets @tbl:pc and has a user with administrator rights.
- [ ] The hub PC has a fixed address (DHCP reservation) and port 8090 is open from the school network.
- [ ] The Gogs server runs version 0.14.4 or newer and the items of @tbl:itreq are done.
- [ ] The account `challenge-bot` exists in Gogs and the teacher has its password.
- [ ] The USB folder is on a stick of 8 GB or more and has been copied from the original (@sec:usb).
- [ ] The clock of the hub PC shows the right date and time.
- [ ] Windows only: virtualization is on in the BIOS, and a Linux PC is available as a fallback (@sec:windows).

# The USB folder {#sec:usb}

This chapter describes the folder that holds everything needed for the installation, and how to be sure that your copy is complete. It is for whoever copies the folder to the hub PC.

## What is inside {#sec:usb-inside}

The folder is named `ChallengeHub-<version>`, for example `ChallengeHub-0.1.0-dev`. The version number in the name is the version of the program. @fig:folders (left) shows the folders and, on the right, what the installer creates on the hub PC.

![Left: the folders of the hub PC after installation. Right: the USB folder and, on a Windows hub PC, `C:\ChallengeHub`.](../assets/diagrams/dg-folders.png){#fig:folders width=95%}

@tbl:usbparts lists the parts.

Table: The parts of the USB folder {#tbl:usbparts widths=24,76}

| Part | What it is |
|---|---|
| `START-HERE.txt` | Two commands for Linux and two clicks for Windows. Read it first. |
| `README-offline-install.md` | A short guide for the teacher. This Installation Guide replaces it for IT. |
| `MANIFEST.sha256` | The list of every file with its SHA256 checksum. The installers check their own part against it. |
| `linux/` | `install.sh`, `uninstall.sh`, `preflight.py` and `release/` (the program: its own Python 3.12 with all packages, the hub code and web pages, the container engine, the sandbox image as one tar file, the `chub` command and the service files). About 780 MB. |
| `windows/` | `install.bat`, `selftest.bat`, `uninstall.bat`, the PowerShell scripts, `chub-wsl.tar` (the whole Linux system for WSL2, about 1.5 GB), the WSL installer `wsl.<version>.x64.msi` and `bundle.info`. |
| `devkit/` | Tools to change the program with no internet. Only for developers (see the Developer Guide, CHUB-DEV). |
| `student-kit/` | What students need to test their model on their own PC: the miner template, `local_check.py` and a portable Python for Linux and Windows. |

A build can leave out the Windows part, the dev kit or the student kit. The installer of a part only needs its own folder plus `MANIFEST.sha256` and `START-HERE.txt`.

## Copy it first {#sec:usb-copy}

Never run an installer from the stick. Copy the whole folder to the hub PC first, and copy all of it: the installer stops if `release/` or `MANIFEST.sha256` is missing.

1. Plug in the stick. On Linux the stick appears under `/media/<your user>/<stick name>`.
2. Copy the folder to your home folder:

   ```
   cp -r /media/$USER/YOURSTICK/ChallengeHub-0.1.0-dev ~/
   ```

3. On Windows copy it with Explorer to a simple path such as `C:\Temp\ChallengeHub-0.1.0-dev`.

## Check the copy {#sec:usb-check}

Both installers check the copy before they change anything, so you do not have to. The Linux installer checks every file of `linux/` against `MANIFEST.sha256` (it prints "checking every file of the Linux part against MANIFEST.sha256 (about a minute) ..."). The Windows installer does the same for `windows/` (a minute or two). If you want to check the whole folder yourself on Linux:

```
cd ~/ChallengeHub-0.1.0-dev
sha256sum --check --quiet MANIFEST.sha256 ; echo "exit code: $?"
```

Success prints only the exit code `0`. Any damaged or missing file is printed with the word `FAILED`. On a normal PC the check takes about 10 seconds; it takes longer from a slow USB stick.

If the check fails, copy the folder again from the original. If it fails again with the same file, use another USB stick or another cable. A damaged `devkit/` or `student-kit/` does not stop the installers (they only check their own part), so check the whole folder if you plan to use them.

# Installing on Linux {#sec:linux}

This chapter installs the hub on a Linux hub PC with the installer `install.sh`. It is for school IT, or for a teacher who is comfortable with a terminal. Read @sec:linux-before first; the rest follows the order of the installer.

## Before you run it {#sec:linux-before}

Four quick checks save time. Open a terminal (on Ubuntu: press `Ctrl+Alt+T`).

```
uname -m                     # must print: x86_64
df -h /opt                   # at least 20 GB free, better 50 GB
date                         # the right date and time (a dead battery shows year 2000)
ss -ltn 'sport = :8090'      # must print only the header line: port 8090 is free
```

If you cannot use `/opt/challenge-hub` for the data (for example because `/opt` is on a small disk), mount a bigger ext4 disk there before you install. The path is fixed; the installer has no option to change it (O-13).

## Run the installer {#sec:linux-run}

1. Open a terminal in the `linux` folder of the copied USB folder:

   ```
   cd ~/ChallengeHub-0.1.0-dev/linux
   ```

2. Run the installer as administrator:

   ```
   sudo ./install.sh
   ```

3. Type your password when `sudo` asks. The installer prints one line for every check and takes a few minutes. Do not close the window. If you see an error, keep the window open: @sec:trouble-install explains every message.
4. At the end the installer prints the result box. @fig:term-install shows the output of a real installation on a machine with no network card.

![The output of `install.sh`: five steps, every check with PASS, WARN or FAIL, and at the end the address and the setup code. This is a real run from the offline test.](../assets/screens/term-install-linux.png){#fig:term-install width=90%}

**How you know it worked:** the last lines say "Challenge Hub <version> is installed and the sandbox is safe." and show the web address and the setup code. The exit code of `install.sh` is `0`.

**If something else happens:** a line starting with `FAIL` explains what is wrong, what to do and, for the checks of step 1, ends with "Nothing was changed on this computer." Fix the cause and run `sudo ./install.sh` again. The installer is safe to run again at any time.

## What the installer does {#sec:linux-steps}

Every check comes before the first change, so a failed check leaves nothing half-installed (O-03). @tbl:steps lists the five steps.

Table: The steps of `install.sh` {#tbl:steps widths=8,24,68}

| Step | Title on screen | What happens |
|---|---|---|
| 0 | (before step 1) | Finds the `release` folder next to `install.sh` and reads its `VERSION` file. Prints "Challenge Hub installer" and "Version <version>". |
| 1 | **1. Is this computer suitable?** | Administrator; x86-64; Linux; the bundled Python runs; every file of `linux/` against `MANIFEST.sha256`; free disk; file system; clock; port; notes about an existing Docker, AppArmor and SELinux; the tools `setpriv` or `runuser`; no second installer running. |
| 2 | **2. Safety before changing anything** | On a first install: "no data yet, or already backed up". On a repair or upgrade: refuses while an evaluation runs, then makes a backup of the database (@sec:upgrade). |
| 3 | **3. Installing files** | Creates the system user `chub` and the folders; stops the old hub and engine (upgrade only); copies the program to `/opt/challenge-hub/releases/<version>`; switches the links `current` and `previous`; keeps only these two releases; installs the `chub` command, the log rotation, the services and the nightly backup timer; writes `config.toml` on the first install; writes `state.json`. |
| 4 | **4. Starting** | Runs `chub start` (engine first, then hub). |
| 5 | **5. Selftest** | Runs `chub selftest`. If it fails, tries the fallback runtime `crun`, then the other cgroup driver, and runs it again after each change (@sec:linux-selftest). |
| Result | **Result** | Prints the web addresses, the setup code and the daily commands. The exit code is the result of the last self-test. |

### The suitability checks {#sec:linux-checks}

Step 1 prints the lines in @tbl:checks in this order. The first checks (administrator, CPU, Linux, bundled Python, USB copy) stop the installer at once. The checks of disk, file system, clock and port are all run and listed together, so you see every problem at once; then the installer stops with "A check failed (see above). Fix it and run install.sh again."

Table: The checks of step 1, with the message, the cause and what to do {#tbl:checks widths=26,34,40}

| Message (shortened) | Cause | What to do |
|---|---|---|
| `PASS running as administrator` | You used `sudo`. | Nothing. |
| `FAIL Administrator rights are needed once.` | You did not use `sudo` (the installer stops at once). | Run `sudo ./install.sh` (or log in as root). |
| `FAIL This bundle needs a 64-bit Intel/AMD computer (x86-64). This computer is 'aarch64'` | ARM CPU. | Use an Intel or AMD computer. |
| `FAIL This installer is for Linux.` | You ran it on another system. | On Windows use `windows\install.bat`. |
| `FAIL The bundled Python cannot run on this Linux` | Linux older than 2014, or Alpine Linux (musl). | Use Ubuntu or Debian. |
| `FAIL MANIFEST.sha256 is missing from the USB folder.` | Only part of the folder was copied. | Copy the whole folder again. |
| `FAIL The USB copy is damaged (files listed above).` (the first 20 files are listed) | A file was copied wrongly or is missing. | Copy the folder again from the original; use another stick or cable if it repeats (O-01). |
| `FAIL Only N GB free on the disk for /opt/challenge-hub. At least 20 GB are needed.` | Not enough disk space. | Free space or use a bigger disk. |
| `WARN N GB free. It works, but 50 GB or more is better` | Between 20 and 50 GB. | Plan for more space; photos and models grow. |
| `FAIL /opt/challenge-hub is on a network share / a FAT disk / an NTFS disk / a RAM disk ...` | The database must not live on such a disk. | Put `/opt/challenge-hub` on an ext4, xfs or btrfs disk. Backups may go to a USB stick; the data may not (O-10). |
| `FAIL ... is on a Windows drive (/mnt/c/...)` | You installed inside WSL on a Windows drive. | Install on the Linux disk of the WSL system. |
| `WARN File system 'X' is unusual. ext4, xfs or btrfs are tested.` | A file system that was not tested. | Acceptable, but test it well. |
| `FAIL The computer clock says ... but this bundle was made on ...` | The clock is earlier than the build date (a dead clock battery shows year 2000). | `sudo date -s '2026-12-01 09:00'` with today's date and time, then run the installer again (O-16). |
| `FAIL The computer clock is more than 20 years after the bundle date.` | The clock is far in the future. | Set the correct date and time. |
| `FAIL Port 8090 is already used by process 1234: ...` | Another program uses the port; its name is shown (as administrator the installer can read it). | Stop that program, or install with another port: `sudo ./install.sh --port 8091` (O-12). |
| `FAIL Port 8090 is already in use (the program name could not be read ...)` | The same, but the name is unknown. | Stop it or use `--port`. |
| `PASS Port 8090 is used by Challenge Hub itself` | A repair or upgrade. | Nothing. |
| `PASS an existing Docker was found; it is left alone` | Docker is installed. | Nothing (O-07). |
| `PASS AppArmor is on; it stays on.` or `SELinux is on; it stays on.` | The security system is active. | Nothing. If the sandbox self-test fails later, the installer tries `crun` by itself (O-09). |
| `FAIL Neither 'setpriv' nor 'runuser' (package util-linux) was found.` | A very small Linux without util-linux. | Install the package util-linux (not possible offline from this stick; use another Linux). |
| `FAIL Another install is running right now.` | A second `install.sh` holds the lock `/run/chub-install.lock`. | Wait for it, or find it with `ps aux \| grep install.sh`. |

## Options {#sec:linux-options}

@tbl:options lists the options of `install.sh`.

Table: Options of `install.sh` {#tbl:options widths=24,76}

| Option | Meaning |
|---|---|
| `--port 8091` | Use another web port (default 8090). The port is written to `config.toml`. |
| `--yes` | Accepted for compatibility; the Linux installer never asks questions. |
| `--no-start` | Install the files but do not start anything. It prints "Installed (not started). Start it with:  chub start". |
| `--prepared` | The backup for an upgrade was already made (used by `python -m hub.ops upgrade`). Skips step 2. |
| `--rootfs-build`, `--skip-manifest` | Internal options of the Windows image builder and of the tests. Do not use them at a school: `--skip-manifest` switches off the damaged-copy check. |
| `-h`, `--help` | Prints the usage. An unknown option prints "Unknown option: X (try --help)" and exits with code 2. |

## What the installer creates {#sec:linux-created}

@tbl:created lists what is on the hub PC after the installation.

Table: What is on the hub PC after the installation {#tbl:created widths=34,66}

| Path | What |
|---|---|
| `/opt/challenge-hub/releases/<version>/` | The program (about 780 MB). Only the current and the previous release are kept (O-44). |
| `/opt/challenge-hub/current`, `previous` | Links to the running release and to the one before it (for `chub rollback`). |
| `/opt/challenge-hub/data/` | **Your data**: `hub.sqlite` (the database), `blobs/` (photos, models), `snapshots/` (a copy of every committed model), `config.toml`, `certs/`, `tmp/`, `backups/`. Owned by `chub`, mode 0700. Never touched by an upgrade (O-14). |
| `/opt/challenge-hub/engine/` | The container engine's own images and layers. Not data you need. |
| `/opt/challenge-hub/backups/` | The nightly and the pre-upgrade backups. |
| `/opt/challenge-hub/logs/` | `hub.log`, `engine.log` (rotated: 5 files of 5 MB, compressed). |
| `/opt/challenge-hub/home/`, `engine.env`, `state.json`, `install.log` | Home of the `chub` user; engine settings (`CHUB_RUNTIME`, `CHUB_CGROUP_DRIVER`); the current and previous version; a log of installations. |
| `/usr/local/bin/chub` | The `chub` command (a link). |
| `/etc/systemd/system/` | `chub-engine.service`, `challenge-hub.service`, `chub-backup.service`, `chub-backup.timer`. |
| `/etc/logrotate.d/challenge-hub` | Rotation of the two logs: size 5 MB, 5 files, compressed. |
| user and group `chub` | A system user with no login; the hub runs as this user. |

The hub runs as the user `chub`, never as root. The container engine runs as root (it must, to create containers) but listens only on a private socket, `/run/chub-engine.sock`, which only the group `chub` can use.

## The self-test {#sec:linux-selftest}

Step 5 of the installer runs `chub selftest`. It proves that this computer can run student code safely, and it measures the speed of the computer once (the "echo baseline"). It fails closed: if a limit cannot be proved, the sandbox is marked not ready and **no student code is run** until the test passes (O-08). It takes about 30 seconds. You can run it at any time (@fig:term-selftest). @tbl:selftest lists the twelve checks.

![The output of `chub selftest`: twelve checks and the result.](../assets/screens/term-selftest.png){#fig:term-selftest width=90%}

Table: The twelve checks of the self-test {#tbl:selftest widths=28,32,40}

| Check | What it proves | If it fails (the "What to do" line) |
|---|---|---|
| `clock` | The clock is between the build date minus one day and 20 years after. | Set the date and time, then test again. |
| `disk` | At least 5 GB free in the data folder (warning below 20 GB). | Free disk space: below 5 GB the hub stops uploads and evaluations (O-35). |
| `engine` | The private container engine answers. | `sudo chub start`, then `chub logs engine`. |
| `sandbox_image` | The sandbox image `chub-sandbox:1` is in the engine and is the same as the one in the release. If not, it is loaded again from `images/chub-sandbox-1.tar` ("reloaded from the bundled file", O-54). | Run the self-test again; check the disk space; or load the tar by hand. |
| `limit_network` | A container has no network and cannot connect anywhere. | Network isolation failed: do not run student code on this machine. |
| `limit_read_only` | A container cannot write to its file system or to the submission folder. | Do not run student code here. |
| `limit_user_caps` | The miner runs as the user "nobody" with no privileges. | Do not run student code here. |
| `limit_memory` | The memory limit (256 MB in the test) is enforced and swap is off. | Enable cgroup memory control (boot option `cgroup_enable=memory swapaccount=1`) or use another computer. |
| `limit_pids` | The process limit (32) is enforced: a thread storm stops below it. | The machine is open to fork bombs: use another computer. |
| `limit_cpuset` | The container is pinned to its own CPU cores. | CPU pinning failed: timing would be unfair. |
| `limit_memory_enforced` | A program that eats memory is killed. | Memory limits are not enforced: do not run student code here. |
| `sample_miner` | A sample miner runs in the sandbox three times and is scored 95 or more of 100. | Check `chub logs engine` and run the self-test again. |

The result line is "RESULT: PASS - this computer can run Challenge Hub safely." or "RESULT: FAIL - student code will NOT be run until this is fixed." With `chub selftest --json` the same data is printed as JSON (the Windows self-test uses it). `chub selftest --no-reload` does not reload the image, and `--calibrate` also clears "calibration needed" on success (used after moving to another PC, see @sec:moving).

If the first self-test fails, `install.sh` tries to fix it by itself, in this order, and runs the test after each change:

1. `chub use-crun`: it switches the engine to the fallback runtime `crun` (this helps on computers with AppArmor or SELinux).
2. `chub engine-set CHUB_RUNTIME runc` and `chub engine-set CHUB_CGROUP_DRIVER <other>`: it goes back to `runc` and tries the other cgroup driver (`cgroupfs` with systemd, `systemd` without).

If all three tries fail, the installer prints "Challenge Hub <version> is installed, BUT the sandbox check FAILED: student code will not be run until it passes." and exits with code 1. The files are installed and nothing is lost. Read the "What to do" lines of the failed checks, fix the cause, then run `sudo chub selftest`. A real cause that cannot be fixed (a very old kernel, cgroup v1) means this computer cannot run student code: use another computer.

## Services and start-up {#sec:services}

@tbl:services lists the services. With systemd the installer installs and enables three units and one timer. They start by themselves after every boot; nothing needs to be done.

Table: The services {#tbl:services widths=28,72}

| Unit | What it does |
|---|---|
| `chub-engine.service` | The private container engine. Starts first. Restarts after a crash (after 3 seconds). |
| `challenge-hub.service` | The web hub, run as user `chub`. Starts after the engine; it only wants the engine, it does not require it: if the engine is down the hub still starts and shows "Sandbox down" (O-18). Restarts after a crash, but **not** after exit code 3 (a wrong setting in `config.toml`, O-19) and not after exit code 4 (a second hub on the same data folder, O-20). At most 8 restarts in 5 minutes. |
| `chub-backup.timer` and `chub-backup.service` | The nightly backup at 02:30 (plus up to 5 minutes of random delay). If the PC was off at 02:30, the backup runs after the next start. |

The rehearsal found that an earlier installer enabled the timer but never started it, so a PC that was not restarted made no nightly backup. The installer now starts it at once, and the offline test checks this right after the first install.

Without systemd (a container or a very small Linux) the installer says "WARN systemd was not found: services are not installed. Use 'chub start' after every boot (or add it to your start-up scripts)." Then `chub start` runs the same programs directly, and a small supervisor restarts the hub after a crash (not after exit code 3 or 4). The nightly backup does not exist without systemd: run `chub backup` yourself.

## The firewall {#sec:firewall}

The installer does not change the firewall of a Linux PC. If other computers cannot open the hub, a firewall may block port 8090. On Ubuntu with `ufw` (change the network to yours):

```
sudo ufw allow from 192.168.45.0/24 to any port 8090 proto tcp
sudo ufw status
```

Use the tool of your Linux if it is not `ufw`. Open only the school network, never the whole internet.

## Check from another computer {#sec:linux-verify}

1. On the hub PC run `chub status` (@fig:term-status). It shows the version, whether the engine and the hub run, the addresses students type, and a summary of the state.
2. On another computer in the school network open the address in a browser (for example `http://192.168.45.10:8090/`). You see the first-start page (@sec:teacher).
3. If the page does not open, see @sec:trouble-start.

![The output of `chub status`.](../assets/screens/term-status.png){#fig:term-status width=90%}

# Installing on Windows {#sec:windows}

This chapter installs the hub on a Windows 10 or 11 PC. The hub then runs inside **WSL2** (Windows Subsystem for Linux, version 2): a small Linux system that Windows runs in a light virtual machine. It is for school IT and for a teacher who must use a Windows PC. If a Linux PC is available, use Linux (@sec:linux): it is the path that was tested.

> **Warning:** **The Windows path has not yet been run on a real Windows PC.** The Linux system inside it was built and started in a test container with no network, and the PowerShell scripts were checked for syntax and reviewed, but `install.bat`, `selftest.bat`, the scheduled task, the port forwarding and the firewall step have never run on real Windows. Expect to find a problem on the first real PC. Run `selftest.bat` and the installer on the school PC well before the first challenge, and keep a Linux PC ready as a fallback.

## What was tested and what was not {#sec:tested}

@tbl:tested shows what the automated tests covered and what they did not.

Table: What was tested for the installation {#tbl:tested widths=50,50}

| Tested (automated, no network card) | Not tested |
|---|---|
| Linux installation on a fresh Debian 12 machine with systemd: install, self-test, repair, backup and restore, upgrade to a fake next version, rollback | The Windows scripts on a real Windows PC (syntax-checked and reviewed only) |
| Refusals: damaged or missing file, no administrator, ARM CPU, port in use, RAM disk, wrong clock, low disk; a refused install leaves nothing behind | A real USB stick |
| The Windows root file system (`chub-wsl.tar`) boots under systemd, starts the engine and the hub by itself, has the sandbox image preloaded, and passes the self-test | Other Linux distributions; AppArmor or SELinux hosts; cgroup v1; a real restart of the PC |
| An offline school rehearsal: 30 students, Gogs 0.14.4, three browser engines (Chromium, Firefox, WebKit) | A real class and the real school Gogs |

The numbers and the full results are in the Test Plan and Test Report (CHUB-TST).

## How it works on Windows {#sec:win-how}

@fig:win-deploy shows the pieces. The installer imports the whole hub as one WSL2 system named `chub` (from `chub-wsl.tar`). Inside it the hub runs exactly as on Linux: same folders, same services, same `chub` command. On the Windows side three things are added: a **scheduled task** that keeps the system alive and starts it at power-on, a **port forwarding** rule that passes port 8090 from the Windows network address to the WSL system, and a **firewall rule** for the local network.

![Windows: the WSL2 system "chub", the start-up task, the port forwarding and the firewall rule.](../assets/diagrams/dg-deploy-windows.png){#fig:win-deploy width=90%}

Why a scheduled task: WSL stops a system that has no running program. The task `ChallengeHub keep-alive` runs `chub-boot.ps1`, which starts the system and its services, keeps one long-running process inside it, and every 30 seconds checks the WSL address and the hub (@sec:win-net).

## Requirements {#sec:win-req}

The requirements are in @tbl:pc. In short: Windows 10 22H2 (build 19045) or newer, Windows 11 or Windows Server 2022; an Intel or AMD CPU; 8 GB of memory (4 GB at the very least); 50 GB free on `C:` (20 GB at the very least); virtualization switched on in the BIOS or UEFI; the right date; a Windows user with administrator rights. Windows Server 2019 and older cannot run WSL2, and Windows in S mode cannot run WSL at all.

If you already use WSL with a file `.wslconfig` in your user folder, it is **never changed** (O-06). The installer only warns if it limits WSL to less than 4 GB of memory.

## Step 1: Test the PC first {#sec:win-selftest}

The Windows self-test `selftest.bat` tells you in one minute whether this PC can run the hub. It is safe to run at any time, also before the installation (then it checks only the PC).

1. Copy the whole USB folder to the PC, for example `C:\Temp\ChallengeHub-0.1.0-dev` (do not run it from the stick).
2. Open the folder `windows` and double-click **selftest.bat**.
3. Windows asks "Do you want to allow this app to make changes?". Click **Yes**. The self-test needs administrator rights to read the Windows features.
4. Read the lines. Each starts with `PASS`, `WARN` or `FAIL`; every `FAIL` is followed by a line "What to do:". The last line is `RESULT`. @fig:win-selftest shows the layout.
5. A copy of the report is saved as `C:\ChallengeHub\selftest-report.txt`. Send it to the person who helps you if something is unclear.

![Illustration of the report of `selftest.bat`: PASS, WARN or FAIL for every point and a RESULT line.](../assets/screens/win-selftest.png){#fig:win-selftest width=90%}

The self-test has two parts. Part 1, "This PC", always runs. Part 2, "Challenge Hub inside WSL", runs only when the system `chub` exists; otherwise it prints "WARN Challenge Hub is not installed yet (no WSL distro named chub). Only the PC was checked. Run install.bat next; the sandbox tests run after the installation." @tbl:wintest lists every check.

Table: What the Windows self-test checks, and the fix for every FAIL {#tbl:wintest widths=22,38,40}

| Check | PASS, WARN or FAIL | What to do |
|---|---|---|
| Windows version | FAIL if build is below 19045 (Server: below 20348) or the system is in S mode. | Update Windows (Windows 10 22H2 or newer); switch out of S mode (Settings > Activation, free); or use a Linux PC (O-04). |
| CPU | FAIL if not 64-bit Intel/AMD. | Use another PC (O-02). |
| Memory | FAIL below 4 GB; WARN below 8 GB. | Add memory; 8 GB or more is best. |
| CPU threads | WARN below 4. | Evaluations will be slow; a PC with 4 or more is better. |
| Virtualization | FAIL if off in the BIOS, or if this PC is itself a virtual machine without nested virtualization. | Restart, press the BIOS key (Del, F2, F10 or Esc) while it starts, switch on **Intel Virtualization Technology** (VT-x) or **SVM Mode** (AMD), save. In a virtual machine switch on nested virtualization in the host. If IT locked the BIOS, ask IT (O-04). |
| Windows features | FAIL if `VirtualMachinePlatform` or `Microsoft-Windows-Subsystem-Linux` is off; WARN if it waits for a restart or if the window is not an administrator window. | Run `install.bat`: it switches them on and restarts the PC. If group policy blocks it, ask IT to allow WSL. |
| WSL | FAIL if WSL is not installed, or older than 2.0.0. | Run `install.bat`: it installs the bundled WSL, no internet needed. |
| `.wslconfig` | PASS "left untouched"; WARN if it limits memory below 4 GB or processors below 3. | Edit `memory=` and `processors=` in `C:\Users\<you>\.wslconfig` yourself, then run `wsl --shutdown`. The installer never edits this file (O-06). |
| Disk | FAIL below 20 GB free on `C:`; WARN below 50 GB. | Free space on `C:` (O-11). |
| Clock | FAIL if the Windows date is earlier than the date the bundle was made. | Set the date and time in Windows (O-16). |
| Distro (part 2) | FAIL if `chub` is not a WSL version 2 system, or did not start properly. | `wsl --set-version chub 2`, or `wsl --shutdown` and test again, or run `install.bat` again. |
| Services (part 2) | FAIL if the engine or the hub service is not active. | `wsl -d chub -u root -- chub logs hub` and `chub logs engine`. |
| Sandbox (part 2) | Runs `chub selftest --json` (about 30 seconds) and prints every check of @tbl:selftest as PASS, WARN or FAIL with its fix. | See @tbl:selftest. |
| WSL clock (part 2) | WARN if the clock inside WSL differs from Windows by more than 120 seconds (happens after sleep). | `wsl --shutdown` and start again (a repair by `install.bat` does it). |
| Port (part 2) | FAIL if the hub does not answer on `http://localhost:8090/`, or does not answer on a network address of this PC (tested from the PC itself). WARN if no network address is found. | Wait a minute after starting the PC, then `wsl -d chub -u root -- chub status`. If only the network address fails: the port forwarding or the firewall rule is missing; run `install.bat` again, or start the task `ChallengeHub keep-alive` in Task Scheduler. |
| Per-address limits (part 2) | If port forwarding is in use, it switches the hub setting `per_ip_limits` off (PASS "Port forwarding detected ..."). | Nothing (@sec:win-net). |
| WSL disk (part 2) | FAIL below 5 GB free inside WSL. | Free space on `C:` (the WSL disk grows on demand). |

A check that stops by itself prints "<name>: the check itself stopped: <reason>" and "What to do: Send selftest-report.txt to the person who helps you." The final line is "RESULT: PASS - this PC can run Challenge Hub." or "RESULT: FAIL - N problem(s). Read the "What to do" lines above." The exit code is 0 for PASS and 1 for FAIL.

## Step 2: Install {#sec:win-install}

1. Open the folder `windows` and double-click **install.bat**.
2. Click **Yes** when Windows asks about administrator rights. The window "Asking for administrator rights ..." appears first, then the installer opens in a new window.
3. Read the questions and answer them (@tbl:winq). Every question shows the default: press **Enter** to take it.
4. If Windows needs a restart, the installer says so (@sec:win-restart). After the restart and your sign-in the installer continues by itself.
5. At the end a box shows the result, the student address and the setup code (@fig:win-install). **How you know it worked:** the box says "Challenge Hub <version> is installed and the sandbox is safe."

![Illustration of the window of `install.bat` with its six steps and the final box.](../assets/screens/win-install.png){#fig:win-install width=90%}

### The steps of the Windows installer {#sec:win-steps}

Like the Linux installer, it makes every check before the first change. Everything is written to the log `C:\ChallengeHub\install.log`.

1. **1. Is this PC suitable?** The checks of @tbl:wintest (part 1), plus the USB copy against `MANIFEST.sha256` (the `windows/` files; a minute or two) and the port.
2. **2. Windows features for WSL2.** Switches on `VirtualMachinePlatform` and `Microsoft-Windows-Subsystem-Linux` from Windows itself (no internet). If a restart is needed it asks.
3. **3. WSL (from the USB folder, no internet).** Installs WSL from `wsl.<version>.x64.msi` unless a new enough WSL is already there; sets WSL version 2 as the default.
4. **4. The Challenge Hub distro "chub".** Imports `chub-wsl.tar` into `C:\ChallengeHub\wsl` with `wsl --import chub ... --version 2` (1 to 2 minutes), starts it and waits until systemd runs. On a second run it only repairs; if the version of the USB folder is newer, it runs the Linux installer inside the system to upgrade (it makes a backup first, @sec:upgrade).
5. **5. Start-up task, port forwarding, firewall.** Copies its scripts to `C:\ChallengeHub`, writes `config.json`, creates the scheduled task, sets the port forwarding, asks about the firewall rule and about sleep.
6. **6. Check.** Waits up to 2 minutes for the hub to answer on `http://localhost:8090/`, runs `selftest.bat`, and prints the final box.

### The questions {#sec:win-questions}

Table: The questions of `install.bat` {#tbl:winq widths=40,60}

| Question | What to answer |
|---|---|
| **Restart now? [Y/n]** | **Y**. The PC restarts after 20 seconds (cancel with `shutdown /a`). After you sign in, the installer starts again by itself. |
| **Windows password (hidden)** | Type the password of the Windows user shown above the question, or press Enter to skip. With the password the hub starts when the PC is switched on, before anyone signs in. The password goes only to Windows for the task and is not stored by the installer. Without it the hub starts when this user signs in: set Windows to sign in automatically if nobody is there. |
| **Allow other computers on this network (local subnet only) to open port 8090 in the Windows firewall? [Y/n]** | **Y**. It adds the rule "Challenge Hub (local network)": TCP, the port, local subnet only, all network types (@fig:win-firewall). If you say no, students cannot connect until you allow the port yourself (O-28). |
| **Stop this PC from going to sleep while it is plugged in (needed during a challenge)? [Y/n]** | **Y**. It runs `powercfg /change standby-timeout-ac 0` and `hibernate-timeout-ac 0`. If you say no, the hub stops while the PC sleeps (O-24). |

![Illustration of the firewall step: the rule for the local network, and the question that comes before it.](../assets/screens/win-firewall.png){#fig:win-firewall width=90%}

With the option `-Yes` the installer asks nothing: it answers yes to the firewall and sleep questions and sets the task to start at sign-in only.

### Options {#sec:win-options}

@tbl:winopts lists the options. Start the installer from a command window in the folder `windows`: `install.bat -Port 8091`.

Table: Options of `install.bat` {#tbl:winopts widths=26,74}

| Option | Meaning |
|---|---|
| `-Port 8091` | Another web port (default 8090). |
| `-Yes` | No questions (see above). |
| `-Uninstall` | Remove the task, the port forwarding and the firewall rule; remove the distro only after you type DELETE (@sec:uninstall). |
| `-Mirrored` | Advanced: use mirrored networking instead of port forwarding. Only on Windows 11 22H2 or newer and only if no `.wslconfig` exists; otherwise it prints a warning and uses port forwarding. |
| `-Resume` | Used by the installer itself after a restart. |
| `-SkipManifest` | Skips the damaged-copy check. Do not use. |

### Restart in the middle {#sec:win-restart}

When Windows switches on its features, or installs WSL, a restart is needed. The installer then writes a `RunOnce` entry so that it starts again after your next sign-in, and says: "Windows features were switched on. The PC must restart once. After you sign in again, the installer continues by itself (Windows will ask for administrator rights again)." It exits with code 3010 (the Windows code for "restart needed"). Click **Yes** at the administrator question after the restart. The window shows "continuing after the restart".

## What can stop the Windows installer {#sec:win-stops}

Every stop prints `FAIL`, a line "What to do:", writes the same to `C:\ChallengeHub\install.log` and ends with "The installer stopped. Read the lines above. The log is C:\ChallengeHub\install.log". Nothing is half-done: fix the cause and double-click `install.bat` again; a second run repairs. The complete list of messages is in @sec:trouble-win.

## Network on Windows {#sec:win-net}

Windows hides the WSL system behind a "port forwarding" rule: a classroom PC connects to the Windows address, and Windows passes the connection to the WSL system. Two consequences:

- **The WSL address changes** after a restart. The task `ChallengeHub keep-alive` reads the WSL address every 30 seconds and updates the rule `0.0.0.0:8090 -> <WSL address>:8090` when it changes (O-21, O-26). With **mirrored networking** (option `-Mirrored`) no rule is needed.
- **Every student looks like one computer.** The hub limits sign-in and sign-up attempts per computer address; behind the forwarding one student's typing mistakes would lock out the whole class. So the self-test switches the hub setting `per_ip_limits` off when it sees the forwarding rule (it runs `chub set-setting per_ip_limits false` inside the system). The limits per account stay on (S-02). You do not have to do anything; the page **Admin › Site settings › Limits per computer address** shows the new state.

The task also asks the hub every 30 seconds ("/api/health") and runs `chub start` if it does not answer. It writes `C:\ChallengeHub\boot.log` (it keeps one old copy of 1 MB).

## Daily commands on Windows {#sec:win-commands}

Open a normal command window or PowerShell and put `wsl -d chub -u root --` before the command:

```
wsl -d chub -u root -- chub status
wsl -d chub -u root -- chub backup /mnt/c/Backups
```

Or type `wsl -d chub -u root` once to enter the system; then `chub status` and the other commands work as on Linux. Windows drives are under `/mnt/c`, `/mnt/d`, and so on. The data of the hub lives **inside** the WSL system (`/opt/challenge-hub/data`), not in `C:\ChallengeHub`.

## Windows details to know {#sec:win-details}

- **Files.** `C:\ChallengeHub` holds the scripts, `config.json` (port, system name, mirrored or not, version), `boot.log`, `install.log`, `selftest-report.txt` and the folder `wsl\` (the disk of the WSL system).
- **Antivirus.** If the hub is slow to start, ask IT to exclude `C:\ChallengeHub` and the process `wsl.exe` from scanning (O-15).
- **Sleep.** Keep the PC awake during a challenge (O-24). After a sleep the clock in WSL can be wrong; the self-test warns, and `wsl --shutdown` fixes it.
- **Memory.** WSL by default takes half of the PC memory. If you use a `.wslconfig`, keep `memory=` at 6 GB or more.
- **Updates and restarts.** A Windows update that restarts the PC stops the hub; with the task set to start at power-on (you gave the password) it comes back by itself.

# The first teacher account {#sec:teacher}

This chapter creates the first account, the teacher account, with the one-time **setup code**. It is for the teacher (or IT, together with the teacher). Until a teacher account exists, anybody who reaches the page and knows the code could create it, so do this soon after the installation.

## Open the hub and set up {#sec:setup}

1. Read the setup code from the end of the installer output, or run `chub setup-code` (Windows: `wsl -d chub -u root -- chub setup-code`). It looks like `ABC123-DEF456-789ABC`: three groups of six letters and digits. It is also in the file `/opt/challenge-hub/data/SETUP_CODE.txt` and in the hub log (`chub logs hub`: "No teacher account yet. Setup code: ...").
2. On the teacher's computer open one of the addresses the installer printed, for example `http://192.168.45.10:8090/`. A new hub shows the page **Set up the hub** (@fig:setup).
3. Fill in the fields: **Setup code** (capital or small letters both work), **Full name**, **Nickname** (shown on the board and in chat), **Username** and **Password** (at least 8 characters, not your user name or nickname, and not a common password).
4. Click **Create teacher account**. You are signed in and see the teacher **Home** with the card **First steps**.

![The first-start page: setup code, name, nickname, user name and password.](../assets/screens/auth-setup.png){#fig:setup width=80%}

**How you know it worked:** you see the teacher Home. The file `SETUP_CODE.txt` is deleted at that moment, and `chub setup-code` now prints "A teacher account already exists; no setup code is needed."

## If something else happens {#sec:setup-errors}

@fig:setup-wrong shows the page after a wrong code. @tbl:setuperr lists the messages.

![The setup page after a wrong code.](../assets/screens/auth-setup-wrong-code.png){#fig:setup-wrong width=80%}

Table: Messages of the first-start page {#tbl:setuperr widths=40,30,30}

| Message | Cause | What to do |
|---|---|---|
| "The setup code is wrong. Look in the server window or data/SETUP_CODE.txt." (@fig:setup-wrong) | A mistyped code. After ten wrong tries from one address in 15 minutes, that address is blocked. | Copy the code from `chub setup-code`. |
| "Setup is already done. Sign in instead." | A teacher account exists (someone was faster, or this is a restored hub). | Sign in. If nobody knows the password: `chub reset-teacher USERNAME`. |
| "Too many tries. Wait 15 minutes and try again." | The address was blocked after ten wrong codes. | Wait 15 minutes. |
| The page does not open at all | The hub is down, or the firewall blocks the port. | @sec:trouble-start. |

## More teachers, lost passwords {#sec:teachers-more}

- **An extra teacher:** a teacher opens **Admin › People**, the menu of a person's row, **Change role**, chooses **Teacher** and confirms with their own hub password. From the terminal: `chub make-teacher` (Windows: `wsl -d chub -u root -- chub make-teacher`) asks for user name, real name, nickname and password.
- **A teacher who forgot the password:** another teacher can use **Admin › People › Reset password** (it asks for their own password and shows a temporary password once). If no teacher can sign in, run `chub reset-teacher USERNAME` on the hub PC: it prints a temporary password, and an account that was disabled is enabled again. The teacher must choose a new password at the next sign-in. There is no e-mail in the hub, so there is no "forgot password" link. For students and validators the teacher uses **Admin › People › Reset password**.

# Connecting Gogs {#sec:gogs}

This chapter connects the hub to the school Gogs server. It is for the teacher, with the help of school IT for the first part. It has three parts: IT makes the bot account (@sec:gogs-bot), the teacher makes the token in Gogs (@sec:gogs-token) and the teacher gives it to the hub (@sec:gogs-hub). Do it once.

The hub reads the students' code through one normal Gogs account named `challenge-bot`. The **token** is that account's key: a code of 40 letters and digits that lets the hub act as `challenge-bot`. It works like the password of `challenge-bot`: keep it secret.

## Part 1: The bot account (school IT) {#sec:gogs-bot}

IT signs in to Gogs as an administrator and opens **Admin Panel › Users › Create New Account** (@fig:gogs-it). The user name is `challenge-bot`, with any e-mail address and a password. It is a normal account: do not make it an administrator. IT gives the password to the teacher. If your Gogs lets anybody register, the teacher can also make the account with the **Register** page.

![Gogs: Admin Panel, Create New Account, for challenge-bot.](../assets/screens/gogs-it-create-account.png){#fig:gogs-it width=90%}

## Part 2: Make the token in Gogs (the teacher) {#sec:gogs-token}

Do these steps in the Gogs web page, signed in **as challenge-bot**, not as yourself: the token belongs to the account that makes it.

1. Sign in to Gogs as `challenge-bot` (@fig:gogs-signin).
2. Click the avatar (top right) › **Your Settings** (@fig:gogs-settings).
3. Click **Applications** in the list on the left (@fig:gogs-apps).
4. Click **Generate New Token** (@fig:gogs-generate).
5. Type a name, for example `challenge-hub`, and click **Generate Token** (@fig:gogs-name). The name is only a label so that you know later what the token is for.
6. Copy the long code now (@fig:gogs-shown): select the whole code and copy it. **Gogs shows it only once.** If you lose it, delete the token in Gogs and make a new one.

![Gogs: sign in as challenge-bot.](../assets/screens/gogs-signin.png){#fig:gogs-signin width=70%}

![Gogs: avatar menu, Your Settings.](../assets/screens/gogs-your-settings.png){#fig:gogs-settings width=70%}

![Gogs: Applications, the list of tokens.](../assets/screens/gogs-applications.png){#fig:gogs-apps width=70%}

![Gogs: Generate New Token.](../assets/screens/gogs-generate-token.png){#fig:gogs-generate width=70%}

![Gogs: give the token a name, then Generate Token.](../assets/screens/gogs-token-name.png){#fig:gogs-name width=70%}

![Gogs: the new token, shown once. In this guide it is an example that no longer exists.](../assets/screens/gogs-token-shown.png){#fig:gogs-shown width=70%}

## Part 3: Give the token to the hub (the teacher) {#sec:gogs-hub}

1. Sign in to the hub as teacher. On a new hub open **Home › First steps › Connect Gogs**. Later the same page is in the account menu (top right) › **Admin** › **Gogs**.
2. Fill in the three fields (@fig:admin-gogs): **Address** (for example `http://192.168.45.220:3000`, how the hub PC reaches Gogs; it must start with `http://` or `https://`), **Bot user** (`challenge-bot`) and **Bot token** (paste the code; it shows as dots).
3. If students may paste another address of the same Gogs (for example `http://gogs.school.lan:3000`), write it in **Other addresses**, one per line. The hub treats them as the main address.
4. Click **Save and test**. The hub asks for your own hub password: **Changing the Gogs connection needs your password.** Type it and confirm.
5. The hub saves the settings and tests the connection at once. **How you know it worked:** the badge says **Connected** and the page says "Saved. The bot signed in as challenge-bot." The token field now shows only the last 4 characters; nobody can read the token back from the hub. The step is ticked on Home.

![Admin › Gogs: the address, the bot user, the write-only token, and the state badge.](../assets/screens/admin-gogs.png){#fig:admin-gogs width=95%}

### If the test fails {#sec:gogs-errors}

@tbl:gogsstate explains every state of the badge. @fig:admin-gogs-refused shows a refused token. The settings are saved even when the test fails; the page says "Saved, but the test failed (<reason>). Check the address and token."

![Admin › Gogs after a wrong token: the badge says "Token refused".](../assets/screens/admin-gogs-refused.png){#fig:admin-gogs-refused width=95%}

Table: States of the Gogs connection {#tbl:gogsstate widths=22,40,38}

| Badge | Meaning | What to do |
|---|---|---|
| **Connected** | The bot signed in. | Nothing. |
| **Token refused** (`Unauthorized`) | Gogs does not know this code: part of it was not copied, or the token was deleted. | Make a new token (@sec:gogs-token) and paste it again. |
| **Not reachable** (`Unreachable`, `BadResponse`) | The hub PC cannot reach Gogs: wrong address, Gogs is off, or a firewall in between. | Check that the address opens in a browser on the hub PC; ask IT if Gogs is down. |
| **Bot account blocked** (`Forbidden`) | IT disabled `challenge-bot`, or it lacks access. | Ask IT to enable the account. |
| **Not checked** | No test has run yet. | Click **Save and test**. |

While the state is not Connected (not reachable, token refused, blocked), students cannot commit or verify their Gogs account; the board and the evals of models already committed go on, and uploading a zip still works (O-30, O-31). The hub checks Gogs every 5 minutes. After a failure it tries again after 1, 2, 5 and 10 minutes and then every 15 minutes (G-24); **Save and test** checks at once.

## What the hub asks Gogs {#sec:gogs-api}

For school IT, who may have a proxy or a firewall in front of Gogs. The hub only **reads** and never writes. It sends the token in the header `Authorization: token <token>` to the Gogs web API (`/api/v1`): who the bot is (`/user`, the test of every check), user and organization names, repository information, branch heads, single files such as `.verify`, and file lists. To fetch a commit it uses git over HTTP (`<repo>.git/info/refs?service=git-upload-pack`) with the bot as user name and the token as password. A token put into the web address (`?token=...`) is ignored by Gogs 0.14.4, which is why the hub always uses the header. No other port than the Gogs port is used, and nothing is sent to the internet.

## What students and private repositories need {#sec:gogs-students}

Each student has a Gogs account and puts a one-time code in a file `.verify` in a small repository (default name `tv-verify`); the student pages guide this (see the Student and Validator Manual, CHUB-USR). @fig:gogs-repo shows a student creating a repository and @fig:gogs-verify shows the `.verify` file. If a student's repository is **private**, the student adds `challenge-bot` as a collaborator with **Read** permission, otherwise the hub sees "no access" (@fig:gogs-collab).

![Gogs: a student creates a repository.](../assets/screens/gogs-new-repo.png){#fig:gogs-repo width=70%}

![Gogs: the `.verify` file in the `tv-verify` repository.](../assets/screens/gogs-verify-file.png){#fig:gogs-verify width=70%}

![Gogs: adding challenge-bot as a Read collaborator of a private repository.](../assets/screens/gogs-collaborator.png){#fig:gogs-collab width=70%}

## Changing or replacing the token {#sec:gogs-rotate}

- **Replace a token** (for example every year): make a new token (@sec:gogs-token), paste it in **Admin › Gogs**, **Save and test**. Then delete the old token in Gogs (**Your Settings › Applications › Delete**).
- **The token leaked** (posted in chat or in a screenshot): delete it in Gogs at once, make a new one and paste it. Never post it anywhere.
- **Where it is stored:** only in `data/config.toml` (mode 0600, `[gogs] bot_token`). It is never written to a log, a URL or a diagnostics zip (diagnostics show `<hidden>`). A backup file holds it (see CHUB-OPS, Backups).
- **After IT reinstalls Gogs:** every account and repository gets a new number, so the hub cannot match them. Once the students have the same user names again, use **Admin › Gogs › Re-link all by name**; the hub looks every name up again and lists the names that no longer exist (G-31).

# HTTPS (optional) {#sec:https}

This chapter switches on encrypted web traffic. It is for school IT. By default the hub uses plain HTTP on the school network, which is normal for a closed classroom network but means that passwords travel unencrypted inside the school network. If your school requires encryption, add a certificate. Everything works without it.

## What you need {#sec:https-need}

A certificate file and its private key, both in PEM format, for the name or the address people use to open the hub. The hub does not make certificates; the USB folder has no certificate tool. Use your school certificate authority, or make a self-signed certificate on any computer that has `openssl` (browsers will then show a warning once on every classroom PC, unless the certificate is installed as trusted there):

```
openssl req -x509 -newkey rsa:2048 -nodes -days 365 -subj "/CN=hub.school.lan" \
  -addext "subjectAltName=DNS:hub.school.lan,IP:192.168.45.10" \
  -keyout key.pem -out cert.pem
```

This command was run to test the hub; the hub then answered on `https://127.0.0.1:8093/api/health` with `{"ok":true,...}`. Choose the validity yourself: the hub does not warn before a certificate expires, so write the expiry date in your calendar.

## Switch it on {#sec:https-on}

1. Copy `cert.pem` and `key.pem` into `/opt/challenge-hub/data/certs/` (on Windows inside the WSL system). Keep these exact file names.
2. Make the key readable only by the hub: `sudo chown chub:chub /opt/challenge-hub/data/certs/*.pem` and `sudo chmod 600 /opt/challenge-hub/data/certs/key.pem`.
3. Restart the hub: `chub restart`. Do it outside an evaluation: a restart stops the engine too (see CHUB-OPS, Faults and recovery).
4. Open `https://<address>:8090/`. The same port now speaks HTTPS; plain `http://` no longer works on it.

Instead of the folder `certs/` you can write the paths into `config.toml` (`[server] https_cert` and `https_key`, see @sec:config). The files in `certs/` are included in every backup.

If you use a host name, also list it in **Admin › Site settings › Allowed host names** (see @sec:network).

## If the certificate is bad {#sec:https-bad}

The hub tests the certificate when it starts. A bad file (wrong format, key that does not match) stops the hub with exit code 3 and the message:

```
HTTPS certificate problem: [SSL] PEM lib (_ssl.c:3906). Fix the files or remove them
to use HTTP.
```

(The message is one line; the text in brackets differs with the error.) The service manager does not restart it in a loop (O-19, O-29). Two ways out:

- Fix the files and run `chub restart`.
- Switch HTTPS off: `chub https off`. It moves `cert.pem` and `key.pem` into `data/certs/disabled-<time>/` (nothing is deleted), clears the two paths in `config.toml`, and restarts the hub. It prints "HTTPS switched off. Restart the hub (chub restart). It now serves plain HTTP."

# The settings file `config.toml` {#sec:config}

This chapter lists every key of `config.toml`, the small settings file for things that need a restart. It is for school IT. Everything else (themes, sign-ups, limits, challenge settings) is changed in the web pages and needs no restart.

The file is `/opt/challenge-hub/data/config.toml`, owned by `chub`, mode 0600 (it holds the bot token). The installer writes it on the first install; a repair never overwrites it. The hub writes it too (when the teacher changes the Gogs connection or the backup passphrase in the web page, and for `chub set-port`); those writes keep your comments and layout. A text editor is enough to change it. The file may start with a byte-order mark (Windows Notepad adds one); the hub accepts it.

@tbl:config lists every key and @tbl:configerr every message for a wrong value.

After you edit the file, restart: `chub restart`. At the next start the hub compares the file with the last one it saw and writes the differences to the audit log (secrets are replaced by "(secret)", A-09).

Table: Every key of `config.toml` {#tbl:config widths=17,17,13,53}

| Section and key | Default | Type | Meaning |
|---|---|---|---|
| `[server]` `host` | `"0.0.0.0"` | text | The network card address the hub listens on. `0.0.0.0` means every card (the hub is reachable from the school network). Use `"127.0.0.1"` to listen on this PC only. |
| `[server]` `port` | `8090` | number 1 to 65535 | The web port. The installer writes it when you use `--port`; `chub set-port N` changes it and restarts the hub. |
| `[server]` `https_cert`, `https_key` | `""` | file paths | Paths of the certificate and the key to switch on HTTPS. Empty: the hub uses `data/certs/cert.pem` and `key.pem` if both exist (@sec:https). |
| `[server]` `log_level` | `"info"` | `debug`, `info`, `warning` or `error` | How much the hub writes to `hub.log`. |
| `[site]` `timezone` | `""` | a time zone name such as `"Asia/Tokyo"` | The time zone for eval hours and the daily commit limit. Empty: the time zone of the hub PC (`/etc/timezone`, else `/etc/localtime`, else UTC). |
| `[gogs]` `base_url` | `""` | address starting with `http://` or `https://` | How the hub reaches Gogs, for example `"http://192.168.45.220:3000"`. Set it in **Admin › Gogs**. |
| `[gogs]` `aliases` | `[]` | list of addresses | Other addresses of the same Gogs that students may paste. |
| `[gogs]` `bot_user` | `"challenge-bot"` | text | The Gogs account the hub uses. |
| `[gogs]` `bot_token` | `""` | text | The token of the bot. Set it in **Admin › Gogs**, never share this file. |
| `[engine]` `docker` | set by the installer | path | The Docker program of the hub's own engine (`/opt/challenge-hub/current/engine/bin/docker`). The installer writes it; keep it. |
| `[engine]` `host` | set by the installer | text | The engine's private socket, `unix:///run/chub-engine.sock`. Keep it. |
| `[engine]` `sandbox_image` | `"chub-sandbox:1"` | text | The name of the sandbox image. Keep it. |
| `[engine]` `eval_cores` | `[]` | list of core numbers | The cores the sandbox may use, for example `[2, 3, 4, 5]`. Empty: all cores except core 0. |
| `[backup]` `passphrase` | `""` | text, 8 to 200 characters | If set, every backup is encrypted. Set it in **Admin › Health**; if you lose it, encrypted backups cannot be restored (see CHUB-OPS, Backups). |

Do not change `[engine]` `docker`, `host` and `sandbox_image` unless a developer tells you to. A restore keeps these three, `[server] host` and `[server] port` of **this** PC (they belong to the computer, not to the backup, O-42) and takes the rest from the backup.

The default file is:

```
[server]
host = "0.0.0.0"          # listen on all network cards
port = 8090
https_cert = ""           # path to cert.pem to switch on HTTPS
https_key = ""
log_level = "info"

[site]
timezone = ""             # e.g. "Asia/Tokyo"; empty = this computer's time zone

[gogs]
base_url = ""             # e.g. "http://192.168.45.220:3000"
aliases = []
bot_user = "challenge-bot"
bot_token = ""            # set from Admin > Gogs; never share this file

[engine]
docker = "docker"         # the installer writes the path of the hub's own docker
host = ""                 # the installer writes "unix:///run/chub-engine.sock"
sandbox_image = "chub-sandbox:1"
eval_cores = []           # e.g. [2, 3, 4, 5]; empty = all but core 0

[backup]
passphrase = ""           # optional; set from Admin > Health
```

## A mistake in the file {#sec:config-errors}

A wrong value stops the hub with **exit code 3** and a message; it does not restart in a loop (O-19). Read it with `chub logs hub` or `chub start`, fix the file, run `chub restart`.

Table: Messages for a wrong `config.toml` {#tbl:configerr widths=50,50}

| Message | Cause |
|---|---|
| `Configuration error: <path>/config.toml: Expected ']' at the end of a table declaration (at line 1, column 8)` | A syntax error (the text after the colon names the place). |
| `Configuration error: [server] port has a wrong value: 'abc'` | A value of the wrong type. The same wording is used for every key. |
| `Configuration error: [server] port must be 1..65535, not 99999` | The port is out of range. |
| `Configuration error: [server] log_level must be debug, info, warning or error` | A wrong log level. |
| `Configuration error: [gogs] base_url must start with http:// or https://` | The Gogs address has no scheme. |
| `Configuration error: [engine] eval_cores must be a list, e.g. []` | A list was expected (also for `aliases`). |
| `HTTPS certificate problem: ...` | See @sec:https-bad. |
| `Challenge Hub is already running with this data folder.` (exit code 4) | A second hub was started on the same data folder. Only one is allowed (O-20). Use `chub status` and `chub restart`. |

# Upgrade, repair, rollback and uninstall {#sec:upgrade}

This chapter explains how to put a newer version on the hub PC, how to repair an installation, how to go back, and how to remove the hub. It is for school IT and the teacher. The same installer does install, repair and upgrade; your data is never touched by it (O-14). Day-to-day care (backups, logs, disk) is in the Operations and Maintenance Guide (CHUB-OPS).

## Repair: run the installer again {#sec:repair}

If files of the program are damaged or something was deleted, run the installer from the same USB folder again (`sudo ./install.sh`, or `install.bat` on Windows). It says "An installation exists (<path>): this run repairs or upgrades it. Your data stays." and then does the same steps as a first install, except that it does not overwrite `config.toml`. It makes a backup of the database first. It stops the hub and the engine for a moment, so do not run it during an evaluation (it refuses, see below).

## Upgrade {#sec:upgrade-do}

1. Copy the new USB folder to the hub PC (@sec:usb-copy).
2. Choose a quiet time: no evaluation running and no challenge in its final evaluation.
3. Run one of these (they do the same):

   ```
   sudo chub upgrade ~/ChallengeHub-NEW
   sudo ~/ChallengeHub-NEW/linux/install.sh
   ```

4. On Windows run `install.bat` from the new folder. If the system `chub` already exists and its version differs from the folder, the installer says "upgrading <old> -> <new> with the Linux installer (makes a backup first) ..." and upgrades inside WSL. Or from a command window: `wsl -d chub -u root -- chub upgrade /mnt/c/Temp/ChallengeHub-NEW`.
5. Read the output. **How you know it worked:** `chub version` prints the new version, `chub status` shows `sandbox_ok: True`, and the web pages load (the browser reloads by itself when the page version changes, O-45).

What the installer does, in addition to the steps of @tbl:steps:

- It first asks the **old** program whether it is safe to upgrade (the old program knows its own database). While an evaluation is running, or a challenge is in its final evaluation, it refuses (@tbl:upgrademsg). A stuck evaluation after a crash does not block an upgrade (O-22, O-44).
- Then it makes a backup, named `chub-backup-<date>-<time>-pre-upgrade.chubbak` in `/opt/challenge-hub/backups`, and writes a small record `pre-upgrade.json` next to it (used by the rollback). If a backup passphrase is set, the backup is encrypted.
- It copies the new release beside the old one, switches the links (`current` is the new release, `previous` the old one) and removes any older release. Only two releases are kept.
- It starts the new program. A newer database layout is applied automatically at start in transactions (O-44). Then it runs the self-test.
- Pre-upgrade backups are **never removed automatically** (the nightly clean-up skips them). Delete old ones yourself when the upgrade is long behind you.

Table: Messages of the upgrade guard {#tbl:upgrademsg widths=44,28,28}

| Message | Cause | What to do |
|---|---|---|
| `Problem: Not now: 1 evaluation(s) are running. Wait until they finish (or pause the challenge), then try again. If the board shows an eval running much longer than usual, restart the hub first (chub stop, then chub start): that closes an eval left behind by a crash.` then `FAIL Not safe to upgrade now (see above).` | An evaluation is running (@fig:refused shows a real example from the rehearsal; its wording is older). It is the same with "N challenge(s) are in the final evaluation". Nothing was changed. | Wait until the evaluation finishes, or pause the challenge. If an evaluation seems stuck for much longer than usual, `chub stop`, `chub start`, then try again. |
| `copy of the database: <path>` and `PASS database copied (the old version has no upgrade guard)` | The installed version is so old that it has no guard. The installer copies the database file itself to `backups/pre-upgrade-<time>.sqlite`. | Nothing. Keep the copy. |
| `Cannot start: ... Use the matching (newer) Challenge Hub version.` (in `chub logs hub`, exit code 3) | The database is newer than the program (you started an older version on newer data). | Install the newer version. To go back to an older version use `chub rollback` (@sec:rollback). |

![The installer refusing an upgrade while an evaluation runs. Real output from the school rehearsal; nothing was changed.](../assets/screens/term-install-refused.png){#fig:refused width=90%}

In the offline test, an upgrade from the version under test to a fake next version with a database change finished with the data kept; the same test then rolled back (@sec:rollback).

## Roll back {#sec:rollback}

If the new version does not work, go back to the previous one:

```
sudo chub rollback
```

It stops the hub, makes `previous` the current release, restarts the engine and the hub, and prints one line, for example:

```
Rolled back: now 0.1.0-dev (was 9.9.9-airgap). The database was restored from the
backup made before the upgrade (/opt/challenge-hub/backups/chub-backup-20261201-
044031-pre-upgrade.chubbak). Work done after the upgrade is lost.
Rolled back and running.
```

Two cases:

- **The new version did not change the database layout:** the data stays as it is; the line ends with "No data was changed."
- **The new version changed the layout:** the old program cannot read it, so the backup made before the upgrade is put back. **Everything done after the upgrade is lost** and the command says so. After such a rollback, remove the stale snapshot folders before students commit again (see the Operations and Maintenance Guide, CHUB-OPS, section "After a restore on the same PC: stale snapshots").

Messages: "There is no previous version to go back to." (a first install, or you already rolled back past it). "The old version cannot read the current database and the automatic backup from before the upgrade is missing. Do not roll back; ask for help." (the backup file was deleted; do not continue, collect a diagnostics zip, @sec:help). If the rollback fails after the hub was stopped, `chub` says "Rollback failed; the hub is stopped. Fix the problem above, or run: chub start". Run `chub selftest` after a rollback.

A second `chub rollback` swaps the two releases again (it goes forward to the newer one). Keep it in mind: it is a switch, not a history.

## Uninstall {#sec:uninstall}

**Linux.** Run `sudo ~/ChallengeHub-<version>/linux/uninstall.sh`.

- Without options it removes the program, the services, the log rotation, the `chub` command and the engine's own files, and **keeps** `/opt/challenge-hub/data` and `/opt/challenge-hub/backups`. It prints "Program removed. Your data is still in /opt/challenge-hub/data and /opt/challenge-hub/backups." To bring the hub back, run `install.sh` again (the data is kept).
- With `--purge` it also deletes the data folder, the backups and the user `chub`. It first says "This deletes ALL Challenge Hub data (accounts, images, labels, scores) in /opt/challenge-hub/data and the backups in /opt/challenge-hub/backups." and asks "Type DELETE to continue:". Anything else prints "Cancelled. Nothing was removed." and stops. `--purge --yes` skips the question (only for scripts). The end message is "Challenge Hub and all its data were removed."
- "Challenge Hub is not installed." means there is nothing to remove. "Run as administrator: sudo ./uninstall.sh" means you forgot `sudo`.

**Windows.** Double-click `uninstall.bat` (or run `install.bat -Uninstall`). It removes the scheduled task, the port forwarding and the firewall rule. The system `chub` holds **all** the data, so it asks "Type DELETE to remove it for good, or press Enter to keep it". If you keep it, it says "distro kept. To remove it later: wsl --unregister chub". WSL itself, the Windows features, the sleep settings and the folder `C:\ChallengeHub` stay.

Before you delete data, make a backup and copy it to a USB stick (see CHUB-OPS, Backups).

# Moving to another PC {#sec:moving}

This chapter moves a running hub, with its data, to a new hub PC, for example after a hardware failure or when the school buys a new computer. It is for school IT and the teacher. You use a backup file; the data of the old PC is not touched.

> **Warning:** A restore does **not** bring back the folder `data/snapshots/` (the copy of every model that was committed). After a restore, every model that was active shows a grey card "snapshot missing" in the next evaluation until its owner commits a **new** commit. Plan the move for a time without evaluations (before the challenge starts, or after the final), and read @sec:moving-snapshots before you move a hub in the middle of a challenge.

## Steps {#sec:moving-steps}

1. **On the old PC:** make a backup onto a USB stick and keep it: `sudo chub backup /media/$USER/YOURSTICK` (@fig:term-backup). The backup holds the bot token and the hidden labels: keep the stick like a password. If you use a backup passphrase (**Admin › Health**), you need it on the new PC; write it down.
2. **On the new PC:** install the hub from the same USB folder (@sec:linux or @sec:windows). A newer version is fine: an older backup is accepted and migrated. A backup from a **newer** version than the installed one is refused ("This backup is from a newer Challenge Hub ... Install the newer version first."). Do **not** create a teacher account on the new PC; the restore brings the old accounts.
3. Copy the `.chubbak` file to the new PC.
4. Restore it: `sudo chub restore /path/to/FILE.chubbak`. An encrypted backup asks "Backup passphrase:" (type it; it is not shown). Write the file name first and then the option: `chub restore FILE.chubbak --passphrase`.
5. Wait for "Starting the hub again ...". The command prints where the old data of the new PC was kept (`data/before-restore-<time>/`) and "Start the hub, sign in as teacher and run Admin > Health > Calibrate before evaluations resume."
6. Sign in as before. Everybody is signed out by the restore (sessions are reset, O-42), so every student signs in again.
7. Open **Admin › Health** and press **Calibrate** (about one minute). The hub sees a **new machine** and keeps evaluations paused until you do (the board shows "Waiting for calibration (new computer)"); this keeps the speed numbers fair (O-42, T-11). From the terminal: `chub selftest --calibrate`.
8. Open **Admin › Gogs** and press **Save and test**: it must say **Connected**. The new PC must be able to reach Gogs.
9. Tell the students the new address (`chub status` prints it), and open the new address in the TV browser.

![The output of `chub backup` and `chub restore`.](../assets/screens/term-backup.png){#fig:term-backup width=90%}

What the restore keeps from the new PC, because these belong to the computer and not to the data: the engine settings (`[engine] docker`, `host`, `sandbox_image`, `eval_cores`) and `[server] host` and `port` of `config.toml`. Everything else in `config.toml` (the Gogs address and token, the time zone, the backup passphrase) comes from the backup.

## A move in the middle of a challenge {#sec:moving-snapshots}

The backup file holds the database and every photo, model and file the database refers to, but not the folder `data/snapshots/`, in which the hub keeps one ready-to-run copy of every committed model. After the restore a model with no snapshot gets a grey card with the reason "snapshot missing" (not counted, never the student's fault, R-02), and committing the **same** SHA again is refused with "already_active" (C-05). What works:

- **Each student pushes a new commit** (any change, or an empty commit with `git commit --allow-empty -m again`), and chooses it on **My model**. The new commit has the same model files, so the score history and the first-seen date stay (C-06). It counts as one of the day's commits (C-08).
- **The teacher uploads a zip** (`miner.py` and the `.onnx`) for a student who cannot: **Admin › Entrants**, the menu of the student's row, **Upload a model for them**, with a reason (C-39). It is not counted.
- **Or copy the data folder instead of restoring a backup.** Stop the hub (`chub stop`), then copy the **whole** folder `/opt/challenge-hub/data` to the new PC with a method that keeps hard links, for example `cp -a` or `rsync -aH`, into the same path on the new PC, and give it to the user `chub` (`chown -R chub:chub`). The snapshots are hard links to files in `blobs/`; a copy without `-H` makes full copies, which is also correct but needs more disk. This way is **not** part of the tested procedure; the hub still detects the new computer and asks for the calibration.

This is a known limit of the current version. The commands and the clean-up after a restore on the **same** PC are in the Operations and Maintenance Guide (CHUB-OPS), chapter "Backups".

## Moving between Linux and Windows {#sec:moving-os}

The backup file is the same on both: a Windows hub is a Linux system inside WSL, so a backup from Linux restores into a Windows hub and the other way round. Run the restore inside the system: `wsl -d chub -u root -- chub restore /mnt/c/Backups/FILE.chubbak`.

# Troubleshooting installation and start-up {#sec:trouble}

This chapter lists every message that the installers, the `chub` command and the hub itself can print while you install or start the hub, with the cause and what to do. It is for school IT and the teacher. Messages of the hub during daily use, such as "Disk space is low", are in the Operations and Maintenance Guide (CHUB-OPS). Look for the exact text or its first words.

## The first thing to do {#sec:trouble-first}

1. Run `sudo chub selftest` (Windows: `selftest.bat`). It names the part that fails and what to do.
2. Run `sudo chub logs hub` and `sudo chub logs engine` (the last 100 lines; add `-f` to follow).
3. If you cannot solve it, make a diagnostics zip (@sec:help) and send it to the person who helps you.

## Linux installer {#sec:trouble-install}

The messages of step 1 are in @tbl:checks and the self-test checks in @tbl:selftest. @tbl:linuxmsg has the others. All `FAIL` lines go to the error output, and a failure before step 3 ends with "Nothing was changed on this computer."

Table: Other messages of `install.sh` {#tbl:linuxmsg widths=40,30,30}

| Message | Cause | What to do |
|---|---|---|
| `FAIL The folder <path>/release is missing. Copy the whole USB folder, not only some files.` | `install.sh` was copied alone, or the folder is incomplete. | Copy the whole USB folder (@sec:usb-copy). |
| `FAIL <path>/VERSION is damaged. Copy the USB folder again.` | The file `release/VERSION` is empty or damaged. | Copy the folder again. |
| `Unknown option: X (try --help)` (exit code 2) | A wrong option. | See @tbl:options. |
| `--port needs a number` | `--port` without a value. | `sudo ./install.sh --port 8091`. |
| `WARN could not start the nightly backup timer` | The timer was enabled but could not start. | `sudo systemctl status chub-backup.timer`; the backup also starts at the next boot. |
| `WARN systemd was not found: services are not installed. Use 'chub start' after every boot ...` | No systemd (a container or a minimal Linux). | Run `chub start` after every boot; make backups with `chub backup`. |
| `FAIL Could not start. Run 'chub logs engine' and 'chub logs hub'. (Files are installed; nothing is lost.)` | The engine or the hub did not start in time (90 and 60 seconds). | @sec:trouble-start. The files are installed; the message "Nothing was changed on this computer" printed after it is wrong in this case. |
| `The sandbox check failed. Trying the fallback runtime (crun) ...` then `Trying another cgroup driver ...` | The self-test failed once; the installer tries to fix it (@sec:linux-selftest). | Wait for the result. |
| `Challenge Hub <version> is installed, BUT the sandbox check FAILED: student code will not be run until it passes.` (exit code 1) | All three self-tests failed. | Read the "What to do" lines of the failed checks, fix, then `sudo chub selftest`. |
| `(no network address found; plug in the network cable)` after `http://localhost:8090/` | The hub PC has no network address (no cable, no Wi-Fi, DHCP not answering). | Connect the PC to the school network; `chub status` shows the addresses again. |

## `chub` messages {#sec:trouble-chub}

@tbl:chubmsg lists the messages of the `chub` command.

Table: Messages of the `chub` command {#tbl:chubmsg widths=42,30,28}

| Message | Cause | What to do |
|---|---|---|
| `Problem: please run as administrator:  su -c 'chub <command>'` | You are not root and `sudo` is not installed. | Run the command as root. |
| `Problem: Challenge Hub is not installed here (/opt/challenge-hub/current not found). Run install.sh from the USB folder.` | Not installed, or removed. | Run the installer. |
| `Problem: the sandbox engine did not start. Look at: chub logs engine` | The engine did not answer within 90 seconds. | @sec:trouble-start. |
| `Problem: the hub did not start. Look at: chub logs hub   (exit code 3 = a setting in config.toml is wrong)` | The hub did not answer within 60 seconds. | @sec:trouble-start. |
| `Problem: no log file <path> (use: chub logs hub\|engine [-f])` | A wrong log name, or the log does not exist yet. | `chub logs hub` or `chub logs engine`. |
| `Problem: say which file: chub restore /media/usb/FILE.chubbak   (or: chub restore --latest)` | `chub restore` without a file. | Give the file, or `--latest`. |
| `Problem: say the USB folder: chub upgrade /media/usb/ChallengeHub-X.Y.Z` | `chub upgrade` without a folder, or the folder has no `linux/install.sh`. | Give the new USB folder. |
| `Problem: chub reset-teacher USERNAME` | No user name given. | `chub reset-teacher USERNAME`. |
| `Problem: use: chub https off ...` | `chub https` with another word. | See @sec:https. |
| `Problem: chub engine-set CHUB_RUNTIME\|CHUB_CGROUP_DRIVER VALUE` | A wrong setting name. | Use one of the two names. |
| `Problem: chub set-port NUMBER` | The port is not a number from 1 to 65535. | `chub set-port 8091`. |
| `Problem: Say which backup: chub restore FILE.chubbak   or   chub restore --latest` | `--latest` found no backup in `/opt/challenge-hub/backups` or `data/backups`, or the file name was taken as a passphrase (`--passphrase FILE`: put the file first). | Give the file name first. |
| `Problem: Challenge Hub is running. Stop it first (chub stop), then restore.` | The hub still holds the data folder lock (rare: the `chub` wrapper stops the hub first). | `chub stop`, then restore. |
| `Rollback failed; the hub is stopped. Fix the problem above, or run: chub start` | The rollback command failed. | @sec:rollback. |

## The hub does not start {#sec:trouble-start}

Find your case in @tbl:startmsg. Always look at `chub logs hub` first; the first error is usually the reason. The exit code of the hub is also visible with `systemctl status challenge-hub`.

Table: Start problems {#tbl:startmsg widths=34,34,32}

| What you see | Cause | What to do |
|---|---|---|
| The page does not open from another computer, but `http://localhost:8090/` works on the hub PC | A firewall blocks the port, or the address is wrong. | Open the port (@sec:firewall; Windows: run `install.bat` again). Check the address with `chub status`. |
| The page does not open on the hub PC either; `chub status` says "Web hub : STOPPED" | The hub is stopped or crashed. | `chub start`; read `chub logs hub`. |
| `chub start` says the hub did not start, and `chub logs hub` shows `Configuration error: ...` | A mistake in `config.toml` (exit code 3, no restart loop). | @tbl:configerr; fix the file; `chub restart`. |
| `HTTPS certificate problem: ...` | A bad certificate (exit code 3). | @sec:https-bad. |
| `Challenge Hub is already running with this data folder.` (exit code 4) | A second copy runs on the same data folder. | Use `chub status` and `chub restart`; do not start the hub by hand next to the service. |
| `The database file is damaged (<reason>). It was moved aside to <path> (nothing was deleted). To bring back the last backup, run:  chub restore --latest   and then start the hub again.` (exit code 3) | The database failed its check (power loss on a bad disk, a full disk). | `chub restore --latest`, then `chub start`. The damaged file stays as `hub.sqlite.corrupt-<time>`. See CHUB-OPS, Faults and recovery. |
| `Cannot start: <message>. Use the matching (newer) Challenge Hub version.` (exit code 3) | The database is newer than the program. | @sec:upgrade-do, or `chub rollback`. |
| `chub status` says "Sandbox engine : STOPPED" | The engine is down. The hub still runs and shows "Sandbox down"; no evaluation runs (never scored as zero). | `chub start`; if it does not start, `chub logs engine`. |
| `chub logs engine` shows errors about cgroups, or the engine stops at once | A very old kernel or cgroup v1 cannot enforce the limits. | Use a newer Linux. On a PC with AppArmor or SELinux try `sudo chub use-crun`, then `chub selftest`. |
| Port already in use after a reinstall | Another program took the port. | `sudo chub set-port 8091`. |
| After a PC restart nothing runs (Linux) | No systemd, or the services are disabled. | `systemctl is-enabled challenge-hub chub-engine chub-backup.timer`; without systemd run `chub start` after every boot. |
| After a PC restart nothing runs (Windows) | The task did not start. | Task Scheduler: the task `ChallengeHub keep-alive` must be Ready or Running; run `selftest.bat`; read `C:\ChallengeHub\boot.log`. |
| Students see "Unknown host name. Open the hub by its IP address." | They opened the hub by a name that is not listed. | Use the IP address, or add the name in **Admin › Site settings › Allowed host names**. |

## Windows installer and self-test {#sec:trouble-win}

Every message of `install.bat` and `selftest.bat` is printed with `FAIL` or `WARN`. The ones that appear in both are in @tbl:wintest. @tbl:winmsg lists the messages of the installer. All of them are written to `C:\ChallengeHub\install.log`. Remember: **none of these has been seen on a real Windows PC**; the texts come from the scripts.

Table: Messages of the Windows installer {#tbl:winmsg widths=40,30,30}

| Message | Cause | What to do |
|---|---|---|
| `Administrator rights are needed (once).` | The window is not an administrator window. | Close it and double-click `install.bat`; say Yes (O-03). |
| `Windows Server 2019 or older cannot run WSL2` | An old Windows Server. | Use a Linux PC or a newer Windows (O-04). |
| `Windows is too old (build N).` | Older than Windows 10 22H2. | Update Windows, or use a Linux PC (O-04). |
| `Windows is in S mode.` | S mode blocks WSL. | Switch out of S mode (free), or use a Linux PC. |
| `This PC does not have an Intel/AMD 64-bit CPU (ARM?).` | ARM PC. | Use an x86-64 PC (O-02). |
| `Only N GB of memory.` | Below 4 GB. | Add memory (8 GB recommended). |
| `Only N GB free on C:.` | Below 20 GB. | Free space and run `install.bat` again (O-11). |
| `The PC clock is earlier than the date this bundle was made (<date>).` | A wrong Windows date. | Set date and time, then run again (O-16). |
| `This PC is a virtual machine without nested virtualization.` | The PC is itself a virtual machine. | Switch on nested virtualization in the host, or use a real PC or Linux (O-04). |
| `Virtualization is switched OFF in the BIOS/UEFI.` | VT-x or SVM is off. | BIOS: switch on **Intel Virtualization Technology** or **SVM Mode**, save, run again. If IT locked the BIOS, ask IT (O-04). |
| `MANIFEST.sha256 is missing from the USB folder.` | Only the `windows` folder was copied. | Copy the whole USB folder (O-01). |
| `The USB copy is damaged: <files>` | Files are missing or damaged. | Copy the folder again; use another stick or cable (O-01). |
| `Port N is already used by <program> (process P).` | Another program uses the port. | Stop it, or `install.bat -Port 8091` (O-12). |
| `Windows would not switch on <feature> (code N).` | Group policy blocks the Windows feature, or Windows needs repair. | Ask IT; try `sfc /scannow`; or use a Linux PC (O-04). |
| `Windows features were switched on. The PC must restart once ...` / `WSL was installed. ...` | A restart is needed (exit code 3010). | Restart; sign in; click Yes at the administrator question (O-05). |
| `The WSL installer file is missing: <path>` | `wsl.<version>.x64.msi` is not in the folder. | Copy the whole USB folder (O-01). |
| `The WSL installer failed (code N).` | The `.msi` failed. | Read `C:\ChallengeHub\wsl-install.log`. Common causes: Windows too old, group policy blocks installers (O-04). |
| `linux\install.sh is missing in the USB folder.` | Only `windows` was copied (upgrade case). | Copy the whole folder. |
| `The upgrade inside WSL failed.` | The Linux installer failed inside WSL. | Your data is safe (a backup was made). Send `C:\ChallengeHub\install.log` to the person who helps you. |
| `chub-wsl.tar is missing.` | Incomplete copy. | Copy the whole folder (O-01). |
| `The folder C:\ChallengeHub\wsl is not empty but no distro "chub" is registered.` | A leftover folder from an earlier attempt. | Check that it holds nothing you need, rename or delete it, run again. |
| `wsl --import failed: <text>` | The import failed. The installer adds a hint: virtualization off (0x80370102), WSL feature not active yet (0x8007019e, 0x80070003: restart and run again, O-05), disk full (0x80070070, O-11). | Follow the hint; otherwise send `install.log`. |
| `The distro did not start properly (<state>).` | systemd in WSL did not come up. | `wsl --shutdown`, then run `install.bat` again. |
| `The WSL network address could not be read.` | WSL has no address yet. | `wsl --shutdown`, run again. |
| `No firewall rule added: students cannot connect until you allow port N yourself (O-28).` | You answered no to the firewall question. | Add a rule for TCP N, local subnet, or run `install.bat` again and say Yes. |
| `The PC may go to sleep and the hub stops while it sleeps (O-24).` | You answered no to the sleep question. | `powercfg /change standby-timeout-ac 0` |
| `the hub does not answer yet.` with `What to do: Run: wsl -d chub -u root -- chub status` | The hub needs more than 2 minutes, or does not start. | Wait a minute; run `selftest.bat`; read `chub logs hub`. |
| `Unexpected problem: <text>` | A problem the script did not expect. | Send `C:\ChallengeHub\install.log` to the person who helps you. |

## Getting help: the diagnostics zip {#sec:help}

`sudo chub diagnostics` writes a zip to `/opt/challenge-hub/data/backups/chub-diagnostics-<time>.zip` (or to the folder or file you give: `chub diagnostics /media/usb/diag.zip`). It prints "Diagnostics written: <path> (<n> KB). It has no passwords or tokens." The zip holds: the status, the settings (secret-looking keys are `<hidden>`), the row counts of every table, `config.toml` with the token and passphrase hidden, whether the audit chain is intact, system information (kernel, disk, memory, cgroup version, engine version), the last self-test, and the last 1,500 lines of `hub.log` and `engine.log`. It holds no passwords, tokens, session data, hashes or student files (O-57). The zip is readable only by the administrator (mode 0600); copy it and send it.

# Checklists {#sec:checklists}

These are the checklists to print. Use one copy per installation.

## Installation day {#sec:checklist-install}

- [ ] The USB folder was copied to the hub PC (not run from the stick) and, on Linux, `sha256sum --check --quiet MANIFEST.sha256` printed nothing.
- [ ] The installer ended with "installed and the sandbox is safe" (Windows: also `selftest.bat` shows `RESULT: PASS`).
- [ ] `chub status` shows "Sandbox engine : running" and "Web hub : running".
- [ ] The address printed by `chub status` opens the first-start page from a **classroom PC**.
- [ ] The first teacher account was created; `chub setup-code` says no code is needed.
- [ ] **Admin › Gogs** says **Connected** (the token is stored; the token text itself is not written down anywhere else).
- [ ] **Admin › Health** shows the container engine **OK**, the sandbox **OK**, Gogs **Connected**, enough free disk and the clock **Steady**.
- [ ] A manual backup was made to a USB stick (`chub backup /media/$USER/YOURSTICK`) and the stick was put away safely.
- [ ] The nightly backup timer is active (`systemctl list-timers chub-backup.timer`; Windows: inside `chub`).
- [ ] The PC was restarted once and the hub came back by itself. (This was **not** tested by the project on a real PC.)
- [ ] The address is fixed (DHCP reservation) and written on a paper kept with the PC.
- [ ] The teacher knows where the USB folder is (it is needed for a repair or an upgrade).
- [ ] Windows only: the PC stays awake, the task `ChallengeHub keep-alive` is Ready or Running, and the students' address works after a restart.
- [ ] HTTPS only: the certificate expiry date is in the calendar.

## After the installation {#sec:checklist-after}

- [ ] The teacher read the Teacher Manual (CHUB-TCH) chapter "First steps" and the Operations and Maintenance Guide (CHUB-OPS) checklists.
- [ ] The first challenge was tried with a test student before the class (see CHUB-TCH).

# Glossary {#sec:glossary}

@tbl:glossary lists the terms of this guide.

Table: Terms used in this guide {#tbl:glossary widths=24,76}

| Term | Meaning |
|---|---|
| Challenge Hub, the hub | The product: the web application and its sandbox on the hub PC. |
| hub PC | The computer (Linux, or Windows with WSL2) that runs the hub. |
| Gogs | The school's git server where students keep their code. |
| challenge-bot | The normal Gogs account that the hub uses to read repositories. Its **token** is its key. |
| token | A code of 40 letters and digits that lets the hub act as `challenge-bot`. It works like a password. |
| setup code | The one-time code (`ABC123-DEF456-789ABC` style) that creates the first teacher account. |
| teacher, student, validator | The three roles. A validator is a senior student who audits and mentors. |
| sandbox | The locked container in which a student's model runs. It has no network and cannot write files. |
| sandbox engine | The hub's own container engine (`chub-engine`), separate from any Docker on the PC. |
| self-test | `chub selftest` (Linux) or `selftest.bat` (Windows): proves that the PC can run the hub and the sandbox safely. |
| calibrate | Measure the speed of this computer once (**Admin › Health › Calibrate**). Needed after a move to another PC. |
| USB folder | The offline install folder `ChallengeHub-<version>`. |
| MANIFEST | `MANIFEST.sha256`, the list of every file with its checksum, used to detect a damaged copy. |
| SHA256 | A checksum of a file; it changes if one byte of the file changes. |
| backup | One `.chubbak` file with the database, images, models and settings. |
| release | One installed version of the program under `/opt/challenge-hub/releases/`. |
| WSL2 | Windows Subsystem for Linux, version 2: a small Linux system inside Windows. |
| distro | One Linux system inside WSL. The hub's is named `chub`. |
| port forwarding | A Windows rule that passes a network port to the WSL system. |
| scheduled task | A Windows job that starts at power-on or sign-in; here `ChallengeHub keep-alive`. |
| systemd | The service manager of Linux; starts the hub and the engine at boot. |
| cgroup | A Linux feature that limits memory, processes and CPU cores of a container. |
| exit code | The number a program returns when it ends: 0 is success; the hub uses 3 for a wrong setting and 4 for a second copy. |
| snapshot | The ready-to-run copy of a committed model in `data/snapshots/`. |
