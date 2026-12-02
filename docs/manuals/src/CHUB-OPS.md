---
id: CHUB-OPS
title: Operations and Maintenance Guide
subtitle: Looking after the hub PC: backups, disk, health, faults and recovery, upgrades
version: 1.0
date: 2026-12-02
status: Issued for review
audience: The teacher who runs the hub, and the school IT who looks after the hub PC
history:
  - 1.0 | 2026-12-02 | Challenge Hub project | First issue
---

# About this guide {#sec:intro}

This chapter says what looking after Challenge Hub means, who does what, and where everything is. It is for the teacher and for school IT. The installation is in the Installation Guide (CHUB-INS); the web pages are in the Teacher Manual (CHUB-TCH). This guide covers what happens **after** the install: the daily checks, the `chub` command, backups, disk, the Health page, what to do when something breaks, upgrades, and how to change texts and colours.

## Who does what {#sec:who}

Most of the daily care happens in the web page and takes two minutes. A few things need a terminal on the hub PC. @tbl:who shows the split.

Table: Who does what {#tbl:who widths=24,38,38}

| Task | Teacher (web page) | School IT or a teacher with a terminal |
|---|---|---|
| Look at health, disk and backup state | **Admin › Health**, **Home › Needs you** (@sec:health) | `chub status` (@sec:chub-status) |
| Make or restore a backup | - | `chub backup`, `chub restore` (@sec:backups) |
| Set a backup passphrase | **Admin › Health** | - |
| Calibrate after a move | **Admin › Health › Calibrate** | `chub selftest --calibrate` |
| Upgrade the program | - | `chub upgrade` (@sec:upgrades-ops) |
| Change the web port, HTTPS, engine runtime | - | `chub set-port`, `chub https off`, `chub use-crun` |
| Reset a teacher password | - | `chub reset-teacher` |
| Change texts, fonts, colours | **Admin › Site settings** (default and hidden themes) | edit files (@sec:editing) |

## Where commands run {#sec:where}

- **Linux:** open a terminal on the hub PC (or connect with SSH) and type `chub <command>`. The command asks for your administrator password by itself (it calls `sudo`). Without `sudo` on the PC, run it as root: `su -c 'chub status'`.
- **Windows:** the hub lives inside the WSL system `chub`. From a normal command window or PowerShell put `wsl -d chub -u root --` in front: `wsl -d chub -u root -- chub status`. Or enter the system once with `wsl -d chub -u root`, then type `chub status`. Windows drives are under `/mnt/c`, so a backup folder `C:\Backups` is `/mnt/c/Backups`. **The Windows path has not yet been run on a real Windows PC**; every Windows instruction in this guide comes from the installer scripts.

In this guide a command starting with `chub` is the same on both; only the prefix differs.

## Where things are {#sec:folders}

@fig:folders shows the folders and @tbl:folders explains the ones you may need. The layout is fixed and the same on every hub PC (O-13). On Windows the same paths exist inside the WSL system.

![The folders of the hub PC: the program, the data, the engine, the backups and the logs.](../assets/diagrams/dg-folders.png){#fig:folders width=95%}

Table: The folders and files you may need {#tbl:folders widths=36,64}

| Path | What it is and what to know |
|---|---|
| `/opt/challenge-hub/data/` | **The data.** `hub.sqlite` (the database, with its `-wal` and `-shm` files while the hub runs), `blobs/` (every photo, model and file), `snapshots/` (one ready-to-run copy of every committed model), `config.toml`, `certs/`, `tmp/`, `backups/`, `SETUP_CODE.txt` (until the first teacher exists), `hub.lock`. Owned by user `chub`, mode 0700. An upgrade never touches it (O-14). Never edit or delete files in it by hand, except as this guide says. |
| `/opt/challenge-hub/backups/` | The nightly backups, the pre-upgrade backups and (by default) manual backups (@sec:backups). |
| `/opt/challenge-hub/logs/` | `hub.log` and `engine.log` (@sec:logs). |
| `/opt/challenge-hub/engine/` | The private container engine's images and layers. Not data you need; the hub cleans it (@sec:disk). |
| `/opt/challenge-hub/releases/<version>/`, `current`, `previous` | The program. Two releases are kept; `current` and `previous` are links. Changes you make inside a release are lost at the next upgrade (@sec:editing). |
| `/opt/challenge-hub/state.json`, `engine.env`, `install.log`, `home/` | The current and previous version; the engine runtime and cgroup driver; a log of installations; the home folder of the user `chub`. |
| `/usr/local/bin/chub` | The command. |
| `/etc/systemd/system/` | `chub-engine.service`, `challenge-hub.service`, `chub-backup.service`, `chub-backup.timer`. |
| `/etc/logrotate.d/challenge-hub` | Rotation of the two logs. |
| `C:\ChallengeHub\` (Windows only) | `config.json`, the scripts, `boot.log`, `install.log`, `selftest-report.txt`, `wsl\` (the disk of the WSL system). |

## The parts that run {#sec:parts}

@fig:components shows the parts. Two programs run on the hub PC: the **container engine** (`chub-engine`, a private Docker that only the hub uses) and the **hub** (one Python program, run as user `chub`). Inside the hub, background threads do the work: the **scheduler** (every 2 seconds it moves challenges through their states and creates the live evals that are due), the **job workers** (four lanes: `eval`, `check`, `quick`, `default`), the **repository watch** (every 5 minutes it reads the branch heads in Gogs) and **housekeeping** (every hour: old sessions, old sign-ups, temporary files, old rejected uploads).

![The building blocks: the web app, the API, the jobs and the scheduler, the sandbox engine, the Gogs client and the database.](../assets/diagrams/dg-components.png){#fig:components width=90%}

All state is in the data folder. The hub keeps nothing important in memory: after a crash or a restart it picks up from the database (@sec:faults).

# Checklists {#sec:checklists}

This chapter is a set of lists to print and tick: every day, every week, every month, and around a challenge. It is for the teacher and for school IT. Each item points to the section that explains it.

## Every day (2 minutes) {#sec:daily}

- [ ] Open **Home › Needs you**. Nothing in red or amber is waiting, or you know why (@sec:alerts).
- [ ] Open **Admin › Health** (@fig:admin-health). Container engine **OK**, Sandbox **OK**, Gogs **Connected**, free disk comfortably above 20 GB, Clock **Steady**, Audit chain **OK**.
- [ ] The line under **Backups** says "Last nightly backup: <time>." with last night's time (@sec:nightly).
- [ ] During a challenge: the newest eval on the board is on time. A gap means skipped slots; see the reason on **Control** and @sec:faults.

## Every week {#sec:weekly}

- [ ] Copy the newest backup to a USB stick and keep the stick somewhere else (@sec:manual-backup).
- [ ] On the hub PC run `chub status` and read `disk_free_gb` and `latest_backup` (@sec:chub-status).
- [ ] Look for errors in the log: `sudo grep -i -E "error|exception" /opt/challenge-hub/logs/hub.log | tail -20` (@sec:logs).
- [ ] Remove what you no longer need from the backup folder: old `pre-upgrade` backups and old `before-restore-*` folders (@sec:cleanup).
- [ ] Check that the PC address is the one students use (`chub status`) and that the PC is plugged in and set to never sleep.

## Every month {#sec:monthly}

- [ ] Do the **restore drill** (@sec:drill) with the newest backup.
- [ ] Check that the Gogs token still works (**Admin › Gogs**, **Save and test**; the badge says **Connected**).
- [ ] Check the date and time of the hub PC against a trustworthy clock (an offline PC drifts); see @sec:clockjump.
- [ ] Windows: confirm that the task `ChallengeHub keep-alive` is Ready or Running.
- [ ] If HTTPS is on: check the certificate expiry date (the hub gives no warning).

## Before a challenge starts {#sec:before-challenge}

- [ ] A manual backup to a USB stick (@sec:manual-backup).
- [ ] `chub selftest` ends with "RESULT: PASS" (@sec:chub-selftest), and **Admin › Health** shows no "Calibration needed".
- [ ] Free disk of 50 GB or more; if less, decide now what to remove (@sec:disk).
- [ ] The clock and the time zone are right (**Admin › Health** shows both). Eval hours follow the hub PC's zone.
- [ ] **Admin › Gogs** says **Connected**; a test student can sign up and commit.
- [ ] The TV link opens on the classroom screen.
- [ ] The PC is on mains power, set to never sleep, and nobody will restart it for updates during the challenge.

## During a challenge {#sec:during-challenge}

- [ ] Do the daily list.
- [ ] Do not restart the hub or the engine while an eval is running (@sec:restart-rules). Do not run `chub selftest` while an eval is running; use **Calibrate** (@sec:calibrate).
- [ ] Do not upgrade. The installer refuses while an eval runs, but a quiet moment between two evals is still not worth the risk.

## After the final {#sec:after-final}

- [ ] A manual backup right after **Finalize** and the grade export, copied to a USB stick (see CHUB-TCH, the end of a challenge).
- [ ] Keep one backup for as long as grades matter: predictions are deleted 180 days after finalize (@sec:retention).
- [ ] Remove old backups and `before-restore-*` folders you no longer need.

## Before and after an upgrade {#sec:upgrade-list}

- [ ] No eval is running and no challenge is in its final evaluation; a manual backup is on a USB stick.
- [ ] After: `chub version` shows the new version; `chub status` shows `sandbox_ok: True`; **Admin › Health** is green; one eval has run normally.
- [ ] Old pre-upgrade backups are removed only when the upgrade has proved itself.

# The `chub` command {#sec:chub}

This chapter describes every `chub` command: what it does, what it prints, which messages it can give and what they mean. It is for school IT and for a teacher who is comfortable with a terminal. The commands are the same on Linux and, with a prefix, on Windows (@sec:where).

## How the command works {#sec:chub-how}

`chub` is a small shell script (`/usr/local/bin/chub`, a link to `/opt/challenge-hub/current/bin/chub`). It needs administrator rights to manage the services; if you are not root it runs itself again with `sudo`. It runs the hub's own commands as the user `chub`, so files in the data folder keep the right owner; commands that must reach a USB stick (`backup`, `diagnostics`, `restore`, `rollback`) run as root and then give the data folder back to `chub`.

A command that fails prints a line starting with `Problem:` (the account commands print their own sentence) and ends with exit code 1. Success is exit code 0. `chub help` prints the list of the main commands (@fig:term-help).

![The output of `chub help`.](../assets/screens/term-help.png){#fig:term-help width=90%}

@tbl:chubcmds lists every command. Some are not in `chub help`: `restart` is on the first line, but `make-teacher`, `retention`, `set-setting` and `engine-set` are not listed there.

Table: Every `chub` command {#tbl:chubcmds widths=26,50,24}

| Command | What it does | Details |
|---|---|---|
| `chub status` | Shows whether the engine and the hub run, the student addresses and a summary of the state. | @sec:chub-status |
| `chub start`, `chub stop`, `chub restart` | Start or stop the engine and the hub. | @sec:chub-start |
| `chub logs [hub\|engine] [-f]` | Shows the last 100 lines of a log; `-f` follows it. | @sec:logs |
| `chub selftest [--json] [--no-reload] [--calibrate]` | Proves that the sandbox is safe on this PC (about 30 seconds). | @sec:chub-selftest |
| `chub backup [FOLDER\|FILE.chubbak] [--tag NAME] [--passphrase]` | Makes a backup, safe while the hub runs. | @sec:manual-backup |
| `chub restore FILE.chubbak [--passphrase]`, `chub restore --latest` | Puts a backup back. | @sec:restore |
| `chub upgrade USBFOLDER` | Installs a newer version from a USB folder. | @sec:upgrades-ops |
| `chub rollback` | Goes back to the previous version. | @sec:upgrades-ops |
| `chub retention` | Deletes old data now (it also runs every night). | @sec:retention |
| `chub diagnostics [FOLDER\|FILE.zip]` | Makes a zip for getting help, with no secrets. | @sec:chub-diag |
| `chub reset-teacher USERNAME` | Prints a temporary password for a teacher. | @sec:chub-accounts |
| `chub setup-code` | Prints the first-teacher setup code. | @sec:chub-accounts |
| `chub make-teacher` | Creates an extra teacher (asks questions). | @sec:chub-accounts |
| `chub https off` | Switches HTTPS off. | @sec:chub-engine |
| `chub use-crun`, `chub engine-set NAME VALUE` | Change the engine's runtime or cgroup driver. | @sec:chub-engine |
| `chub set-port N` | Changes the web port and restarts the hub. | @sec:chub-engine |
| `chub set-setting per_ip_limits true\|false` | Switches the per-address limits (the Windows self-test uses it). | @sec:chub-engine |
| `chub version` | Prints the version, for example `0.1.0-dev`. | - |
| `chub help` | Prints the short list. | - |

## `chub status` {#sec:chub-status}

`chub status` is the first command to run when anything is unclear (@fig:term-status). It prints the version, whether the sandbox engine and the web hub run, every address students can use, and the state of the hub (when it runs or not). @tbl:status explains every line.

![The output of `chub status`.](../assets/screens/term-status.png){#fig:term-status width=90%}

Table: The lines of `chub status` {#tbl:status widths=26,74}

| Line | Meaning |
|---|---|
| `Sandbox engine : running` or `STOPPED   (chub start)` | Whether the private container engine answers. |
| `Web hub : running` or `STOPPED   (chub start)` | Whether `http://127.0.0.1:<port>/api/health` answers. |
| `Students open :` and the `http://<address>:<port>/` lines | Every IPv4 address of this PC, except `127.*` and `169.254.*`. Students use the one in the school network. If none is found: `http://localhost:8090/   (no network address found; plug in the network cable)`. |
| `version`, `data_dir`, `port` | The program version, the data folder and the web port. |
| `hub_running` | `True` if a hub process holds the lock on the data folder. |
| `release`, `previous` | The installed release and the one kept for `chub rollback` (`None` after a first install). |
| `schema_version` | The database layout version. |
| `sandbox_ok` | `True` when the last self-test or calibration passed and the engine answers. `False` means no student code runs. |
| `needs_calibration` | `True` after a move to another computer, until **Calibrate** was done. Evals wait while it is `True`. |
| `echo_baseline_ms` | The measured fixed cost of one sandbox run, saved by the last calibration. |
| `per_ip_limits` | `True` if sign-in and sign-up limits are per computer address (normal on Linux). |
| `selftest_last` | The time of the last self-test, whether it passed and which checks failed. |
| `backup_status` | The result of the last **nightly** backup (`ok`, `at`, `path`, `warnings`, `pruned`) or `None`. Manual backups do not change it. |
| `challenges_running` | The number of challenges that are open, paused, ending or in their final evaluation. |
| `disk_free_gb` | Free space in the data folder, in GB. |
| `latest_backup` | The newest `.chubbak` file in `/opt/challenge-hub/backups` or `data/backups` and its age in hours, or `None`. |

`python -m hub.ops status --json` (@sec:hubops) prints the same data as JSON for scripts.

## Start, stop, restart {#sec:chub-start}

- `chub start` starts the engine first and waits up to 90 seconds until it answers, then starts the hub and waits up to 60 seconds. It prints "Challenge Hub is running. Students open:" and the addresses. If one does not come up it prints `Problem: the sandbox engine did not start. Look at: chub logs engine` or `Problem: the hub did not start. Look at: chub logs hub   (exit code 3 = a setting in config.toml is wrong)`. With systemd it uses `systemctl`; without it starts the programs itself and writes the logs.
- `chub stop` stops the hub first and then the engine, and prints "Challenge Hub stopped." Anything that was running is recovered when the hub starts again (@sec:faults).
- `chub restart` is stop, then start, and prints "Restarted."

Stopping the engine kills the sandbox containers that are running. Read @sec:restart-rules before you restart during a challenge.

## Logs {#sec:logs}

`chub logs hub` and `chub logs engine` print the last 100 lines of `/opt/challenge-hub/logs/hub.log` or `engine.log`. Add `-f` to follow the log live (stop with `Ctrl+C`). `chub logs` alone means `hub`. A wrong name prints `Problem: no log file <path> (use: chub logs hub|engine [-f])`.

- **The hub log** has the start-up lines ("Challenge Hub <version> ready on port 8090", "background: 6 eval workers, scheduler running"), warnings (an unreachable engine, a removed orphan container, a changed computer), errors with a stack trace, and, at the level `info`, one line per web request. On a busy class this makes `hub.log` grow fast.
- **The engine log** has the messages of the private container engine (level `warn`).
- **Rotation.** The two logs are rotated by the system tool `logrotate` once a day when a file is over 5 MB: 5 old files are kept and compressed (`hub.log.1.gz`, ...). Busy classes can fill the 25 MB of history in a day or less, so read a problem log soon. A lower level (`log_level = "warning"` in `config.toml`, see CHUB-INS, the settings file) removes the request lines and makes the history last much longer.
- **Not in these files:** what people did in the hub. That is the **audit log** (**Admin › Audit**, kept for ever) and the logs of each sandbox run (kept with the run, 64 KB each).

## `chub selftest` {#sec:chub-selftest}

`chub selftest` proves that this PC can run student code safely: the engine, the sandbox image, the limits (network, read-only disk, privileges, memory, processes, CPU cores), a memory hog that must be killed, and a sample miner that must score 95 or more (@fig:term-selftest; the twelve checks and their fixes are in the Installation Guide, CHUB-INS, section "The self-test"). It stores the result: a failed check sets `sandbox_ok` to false, so no student code runs until a later test passes (O-08). It also saves the speed baseline.

![The output of `chub selftest`.](../assets/screens/term-selftest.png){#fig:term-selftest width=90%}

Options: `--json` prints the result as JSON; `--no-reload` does not reload the sandbox image from the release if it is missing; `--calibrate` also clears "Calibration needed" when everything passed. Exit code 0 means PASS, 1 means FAIL.

> **Important:** Run `chub selftest` only when no eval is running. It runs its probes in its own process, which does not know which CPU cores the hub's running evals use, so it can disturb their timing. During a challenge use **Admin › Health › Calibrate** (@sec:calibrate): that runs inside the hub, waits for a free core and cannot overlap an eval.

## Backups and restores {#sec:chub-backups}

`chub backup`, `chub restore` and `chub rollback` are explained in @sec:backups and @sec:upgrades-ops, with every message.

## Diagnostics {#sec:chub-diag}

`chub diagnostics` writes a zip for getting help and prints "Diagnostics written: <path> (<n> KB). It has no passwords or tokens." Without an argument the zip goes to `/opt/challenge-hub/data/backups/chub-diagnostics-<time>.zip`; with a folder or a name ending in `.zip` it goes there. Contents and rules: the Installation Guide (CHUB-INS), "Getting help". Delete old zips you no longer need.

## Accounts {#sec:chub-accounts}

- `chub setup-code` prints the first-teacher setup code, or "A teacher account already exists; no setup code is needed."
- `chub reset-teacher USERNAME` prints "Temporary password for <name>: <password>" and "They must choose a new one at sign-in." If the account was disabled it is enabled again. For an unknown name or a person who is not a teacher it prints "No teacher with that user name." (exit 1). The password is shown once; hand it over privately.
- `chub make-teacher` asks for **User name**, **Real name**, **Nickname** and **Password** (not shown) and prints "Teacher <name> created." or "Not created: <code>" with the reason code (for example a user name already taken, or a weak password).

For students and validators the teacher uses **Admin › People**.

## Engine, port, HTTPS and limits {#sec:chub-engine}

- `chub use-crun` writes `CHUB_RUNTIME=crun` to `/opt/challenge-hub/engine.env`, restarts the engine and the hub and prints "The engine now uses crun. Run: chub selftest". Use it when the self-test says that the limits fail on a PC with AppArmor or SELinux.
- `chub engine-set CHUB_RUNTIME runc|crun` and `chub engine-set CHUB_CGROUP_DRIVER auto|cgroupfs|systemd` write one setting to `engine.env` and restart. Other names print `Problem: chub engine-set CHUB_RUNTIME|CHUB_CGROUP_DRIVER VALUE`. The installer uses these two commands by itself when the first self-test fails.
- `chub set-port N` writes `[server] port` and restarts the hub: "The hub now uses port N." Tell the students the new address and open the port in the firewall.
- `chub https off` is for a bad certificate (see CHUB-INS, HTTPS). Switching HTTPS **on** needs no command: put `cert.pem` and `key.pem` into `data/certs/` and run `chub restart`.
- `chub set-setting per_ip_limits true|false` is the only setting you can change this way; others print "Setting '<key>' cannot be changed from the command line. Allowed: per_ip_limits". The same switch is **Admin › Site settings › Limits per computer address**.

## Commands below `chub` {#sec:hubops}

`chub` calls two programs of the hub. IT may need them directly. They run with the bundled Python; as root, on the hub PC:

```
sudo -u chub /opt/challenge-hub/current/bin/chub-hub-run <command>
```

(Windows: inside WSL use `runuser -u chub -- /opt/challenge-hub/current/bin/chub-hub-run <command>`.) `chub-hub-run` uses the right Python, folders and settings. It runs the commands of @tbl:lowcmds.

Table: Commands of `chub-hub-run` that `chub` does not offer {#tbl:lowcmds widths=26,74}

| Command | What it does |
|---|---|
| `check-audit` | Checks the chain of hash values of the audit log. Prints "Audit log intact." (exit 0) or "Audit log changed outside the program at row N." (exit 2). The same check is the **Audit chain** tile of the Health page. |
| `idle-check` | Prints `idle` (exit 0) or the reason an upgrade would be refused, for example `1 evaluation(s) are running` (exit 1). |
| `upgrade-guard [--force]` | The check and the backup that the installer runs before an upgrade. |
| `status [--json]`, `selftest`, `backup`, `restore`, `diagnostics`, `retention`, `rollback`, `https-off` | The commands behind the `chub` commands of the same name. |
| `config-set [--json] SECTION KEY VALUE` | Writes one value to `config.toml` (the installer uses it). With `--json` the value is read as JSON (a number, a list). Example: `config-set --json server port 8091`. |
| `serve` | Runs the web hub in the foreground (the service does this). Never start it by hand next to the service: the second copy exits with code 4. |
| `setup-code`, `reset-teacher`, `make-teacher` | Behind the `chub` commands of the same name. |

## Exit codes {#sec:exitcodes}

@tbl:exit lists the exit codes of the hub, the installer and `chub`.

Table: Exit codes {#tbl:exit widths=14,86}

| Code | Meaning |
|---|---|
| 0 | Success. |
| 1 | The command failed (a `Problem:` line says why), or a self-test or install check failed. |
| 2 | `check-audit`: the audit chain is broken. `install.sh`: an unknown option. |
| 3 | The hub did not start because of a wrong setting in `config.toml`, a bad HTTPS certificate, a damaged database or a database that is newer than the program. systemd does not restart the hub after this code (O-19). |
| 4 | A second hub was started on the same data folder. systemd does not restart after this code either (O-20). |
| 3010 | Windows installer only: a restart is needed. |

# Services and start-up {#sec:services-ops}

This chapter explains what starts when the hub PC starts, what restarts by itself, and when it is safe to restart something by hand. It is for school IT. The units themselves are listed in the Installation Guide (CHUB-INS).

## What starts and in which order {#sec:startorder}

With systemd (every normal Ubuntu and Debian), three services and one timer are enabled at install time and start by themselves after every boot:

1. `chub-engine.service` starts first (the private container engine).
2. `challenge-hub.service` starts after it. The hub only *wants* the engine, it does not *require* it: if the engine is down, the hub still starts, marks the sandbox as not ready and skips evals (never scoring them as zero, O-18). When the engine comes back, the hub notices within 30 seconds and opens the sandbox again, but only if the outage was what closed it; a sandbox closed by a failed self-test stays closed until **Calibrate** passes.
3. `chub-backup.timer` fires every night at 02:30 (plus up to 5 minutes of random delay) and starts `chub-backup.service`. If the PC was off at that time, the backup runs after the next start.

Useful commands (standard systemd, Linux only):

```
systemctl status challenge-hub chub-engine
systemctl list-timers chub-backup.timer
journalctl -u chub-backup.service -n 50
```

## Restarts by themselves {#sec:autorestart}

@tbl:autorestart shows what restarts by itself and what does not.

Table: What restarts by itself {#tbl:autorestart widths=26,40,34}

| Service | Restarts when | Does not restart when |
|---|---|---|
| Engine | It crashes (after 3 seconds). | You stopped it. |
| Hub | It crashes (after 3 seconds), up to 8 times in 5 minutes. | It ended with exit code 3 (a wrong setting, a bad certificate, a damaged or too-new database) or 4 (a second copy on the same data folder): a restart would only repeat the error (O-19, O-20). |

After 8 restarts in 5 minutes systemd stops trying and the status says "start-limit-hit". Find the reason with `chub logs hub`, fix it, then `sudo systemctl reset-failed challenge-hub` and `chub start`.

Memory is protected on purpose: the hub and the engine have a low "kill me last" score, so when the PC runs out of memory the sandbox containers are killed first and the hub goes on (O-25).

Without systemd (a container or a very small Linux) nothing starts by itself: run `chub start` after every boot. A small supervisor restarts the hub after a crash, but not after exit code 3 or 4. There is no nightly backup then: run `chub backup` yourself.

On Windows the task `ChallengeHub keep-alive` does this work (see CHUB-INS, Windows): it starts the WSL system and its services at power-on or sign-in, keeps it alive, and every 30 seconds asks the hub whether it is well; if not it runs `chub start`. Its log is `C:\ChallengeHub\boot.log`.

## When is it safe to restart? {#sec:restart-rules}

A running eval has its model runs inside sandbox containers. Whatever you stop, those runs are affected. @tbl:restart shows what each action does.

Table: What each action does to a running eval {#tbl:restart widths=26,44,30}

| Action | What happens to the runs in flight | Safe time |
|---|---|---|
| `chub restart`, `chub stop`, `chub use-crun`, `chub engine-set`, `chub rollback` | The engine stops, so every container is killed, and the hub stops. After the start the interrupted runs are found again: if the eval's deadline has not passed they run again on the same images (at most one retry); a run that is interrupted twice, or whose eval deadline passed, turns grey "server restart" (not counted, never the student's fault; O-22, O-55, L-29). | Between two evals. |
| `systemctl restart challenge-hub` | The hub stops; the engine and its containers go on and are removed at the next start (they carry the label `chub.run`; "Removed N orphan sandbox container(s)" in the log). Same recovery. | Between two evals. |
| `chub set-port N`, `chub https off` | Only the hub restarts. Same recovery. | Between two evals. |
| `chub backup`, `chub status`, `chub logs`, `chub diagnostics` | Nothing is stopped. A backup is safe while the hub runs (O-39). | Any time. |
| `chub selftest` | Runs its own containers on cores 1 and 2 without asking the hub which cores are busy. | Only when no eval runs; during a challenge use **Calibrate** (@sec:calibrate). |
| `chub upgrade`, `install.sh` | Refused while an eval or a final runs. | Between evals, and not in a final. |

How to see whether an eval runs: **Control** shows the eval in progress, and `chub-hub-run idle-check` prints `idle` or `1 evaluation(s) are running` (@sec:hubops). A new eval starts at the next slot (every X minutes, a setting of the challenge), so you usually have most of the interval free.

# Backups {#sec:backups}

This chapter explains what a backup holds, how the nightly and manual backups work, how to encrypt them, how to restore one, and how to practise a restore. It is for school IT and the teacher. **A backup that was never restored is only a hope**: do the drill in @sec:drill.

## What a backup holds, and what it does not {#sec:backup-content}

@tbl:backupcontent lists the content. A backup is one file, `chub-backup-<UTC date>-<UTC time>-<tag>.chubbak` (for example `chub-backup-20261201-153000-manual.chubbak`). The times in the name are UTC. The tag is `nightly`, `manual` or `pre-upgrade`. The file is a plain archive (or an encrypted one, @sec:passphrase) with a checksum list inside. It is created with mode 0600.

Table: What is in a backup {#tbl:backupcontent widths=36,64}

| In the backup | Not in the backup |
|---|---|
| A consistent copy of the database (taken while the hub runs, checked for damage), with every account, challenge, label, eval, score, chat message and the audit log. | The folder `data/snapshots/`: the ready-to-run copy of every committed model (@sec:restore-snapshots). |
| Every file in `blobs/` that the database refers to: photos, models, predictions, attachments. Files that nothing refers to are left out. | The sandbox image and the engine's files (they come from the release; the self-test loads the image again). |
| `config.toml`, including the Gogs token and, if set, the backup passphrase. | The logs, `tmp/`, other backups, `before-restore-*` folders, `SETUP_CODE.txt`. |
| `certs/*.pem`, if HTTPS is on. | The program itself (install it from the USB folder). |

> **Warning:** A backup holds the Gogs bot token and the hidden labels of the final pool. Keep it like a password: teacher and IT only. There is no download of a backup from the web page (O-41). The file is readable by root only; copy it to a USB stick you control.

## The nightly backup {#sec:nightly}

Every night the timer starts `chub-backup.service`, which runs as the user `chub`:

1. It makes a backup with the tag `nightly` into `/opt/challenge-hub/backups`.
2. It removes old backups from that folder (the keep rule below).
3. It deletes data past its retention (@sec:retention).
4. It stores the result, which **Admin › Health** and **Home › Needs you** show (@sec:health).

The backup is checked before it gets its final name: the hub reads it back, compares every file with the checksum list and runs the database's own integrity check; an encrypted backup is decrypted once to prove the passphrase works. A half-written file has the ending `.tmp` and never looks like a backup (O-39). Free space needed: about 1.05 times the size of the database and the files it refers to, plus 50 MB (2.1 times when encrypted).

**The keep rule.** The clean-up keeps the newest backup of each of the last 7 days that have a backup, and, beyond them, one backup for each of 4 older weeks. In practice: 7 daily and 4 weekly copies, so up to **11 full copies** of your data. Plan the disk for that (@sec:disk). Two details:

- The rule looks at **every** `.chubbak` file in that folder, also your manual backups made without a folder name. Of several files made on one day only the newest survives. Put manual backups on a USB stick (a folder outside `/opt/challenge-hub/backups`), where nothing removes them.
- Files with `pre-upgrade` in the name are **never** removed (@sec:cleanup).

**When the nightly backup fails.** The hub stores the error; **Home › Needs you** shows "Nightly backup failed" with "The backup target is missing or full. Check the backup folder (Admin → Health)." and the Health page says "The last nightly backup failed: <reason>". There is no second try the same night: the next try is the next night. Make a manual backup now (@sec:manual-backup) and read the reason (`journalctl -u chub-backup.service -n 50`).

**Backups on a separate disk.** The default folder is on the same disk as the data. After every nightly backup the hub then warns "same_disk: this backup is on the same disk as the data. Copy it to a USB stick as well." and **Needs you** shows "Backup is on the same disk" (this alert stays while the folder is on the data disk; it is a reminder, not an error). If that disk dies, the data and the backups die together. The best fix is a second disk:

1. Mount a disk (or a big USB disk) of a normal Linux file system at `/opt/challenge-hub/backups`, and give it to the hub user: `sudo chown chub:chub /opt/challenge-hub/backups`.
2. Make the mount permanent in `/etc/fstab` with the option `nofail`, so that the PC still starts if the disk is missing.
3. The hub compares the disks of the two folders, so the warning disappears after the next nightly backup.

This is ordinary Linux administration; the project did not test it with a real second disk. If the disk is missing when the PC starts, the backups silently go to the folder on the data disk and the warning comes back: that is your sign that the disk was not mounted.

## A manual backup {#sec:manual-backup}

Make a manual backup before every challenge starts, after the final, and before you do anything risky (@sec:checklists).

```
sudo chub backup /media/$USER/YOURSTICK
```

It prints, for example:

```
Backup written: /media/usb/chub-backup-20261201-153000-manual.chubbak
(212 MB, database version 5, 1840 files)
```

(@fig:term-backup shows a real run.) The command is safe while the hub runs. It makes the file **as root**, so it works on a USB stick that does not belong to the hub user.

![The output of `chub backup` and `chub restore`.](../assets/screens/term-backup.png){#fig:term-backup width=90%}

@tbl:backupforms shows the forms of the command.

Table: Forms of `chub backup` {#tbl:backupforms widths=44,56}

| Command | Result |
|---|---|
| `chub backup` | A file in `/opt/challenge-hub/backups` (on the data disk; the warning above appears). |
| `chub backup /media/usb` | A file with a generated name in that folder. The folder is created if it does not exist. |
| `chub backup /media/usb/before-trip.chubbak` | A file with exactly that name (the ending must be `.chubbak`). |
| `chub backup /media/usb --tag exam` | The tag in the name becomes `exam` instead of `manual`. |
| `chub backup /media/usb --passphrase` | Asks for a passphrase twice and encrypts this backup with it. Put the folder **first**: `--passphrase` takes the next word as the passphrase itself. |

Manual backups do not change the "Last nightly backup" line of the Health page. Each backup, manual or nightly, is written to the audit log (A-07).

On Windows write the folder as a WSL path: `wsl -d chub -u root -- chub backup /mnt/c/Backups`.

## Encrypted backups {#sec:passphrase}

An optional **backup passphrase** encrypts every backup, so a lost USB stick shows nothing. The format is AES-256-GCM with a key derived from the passphrase (scrypt); a wrong passphrase, a changed byte or a cut-off file are all detected and refused (O-41).

**Set it** in **Admin › Health** (the card **Backup passphrase (optional)**, @fig:admin-health): type the passphrase twice (8 to 200 characters, on one line), click **Set passphrase**, and confirm with your hub password. The hub says "Backup passphrase saved". From now on the nightly, manual and pre-upgrade backups are encrypted. **Change passphrase** and **Remove passphrase** work the same way ("Backup passphrase removed"). Older backups keep the passphrase they were made with.

![Admin › Health: the state tiles, the Backups card with the passphrase, and Calibrate.](../assets/screens/admin-health.png){#fig:admin-health width=95%}

Know these facts:

- **Write the passphrase on paper** and keep it with the backup USB stick. **Without it an encrypted backup can never be restored.** The hub cannot recover it.
- The passphrase is stored in `config.toml` (mode 0600), because the nightly backup needs it. Someone who steals the whole PC can read it; the stick alone shows nothing.
- To encrypt only one backup, use `chub backup FOLDER --passphrase` (it asks).
- A passphrase shorter than 8 or longer than 200 characters, or with a line break, is refused: "The backup passphrase must be 8 to 200 characters on one line."
- A restore of an encrypted backup uses the passphrase you give; if you give none, the one in this PC's `config.toml`; if there is none, it asks.

## Restore {#sec:restore}

A restore puts the data of a backup in place of the data of this PC. Use it after a move to another PC (CHUB-INS, Moving), after a damaged database, or to go back to an earlier state. **Read @sec:restore-snapshots and @sec:stale-snapshots before you restore in the middle of a challenge.**

1. If the file is encrypted, have the passphrase ready.
2. Run `sudo chub restore /path/to/FILE.chubbak`, or `sudo chub restore --latest` for the newest backup in `/opt/challenge-hub/backups` or `data/backups`. For an encrypted file write `sudo chub restore /path/to/FILE.chubbak --passphrase` (file first); it asks "Backup passphrase:".
3. The hub is stopped for the restore. The command checks the file completely (every checksum, the database's integrity check, the version), then does the swap.
4. It prints, and then starts the engine and the hub again ("Starting the hub again ..."):

```
Restored /media/usb/chub-backup-20261201-153000-manual.chubbak.
The old data was kept in /opt/challenge-hub/data/before-restore-20261202-061250.
Start the hub, sign in as teacher and run Admin > Health > Calibrate before
evaluations resume.
```

(The last line is "Start the hub (chub start)." when the backup was made on this same PC.)

What the restore does:

- **Nothing is deleted.** The current database, `blobs/` and `config.toml` are moved to `data/before-restore-<time>/`. Remove that folder yourself when the restore is proved good (@sec:cleanup). It holds the old bot token.
- **Everybody is signed out** (sessions are reset), and the sign-in throttle is cleared (O-42).
- **A new machine is detected** by a fingerprint (machine id, CPU model, core count). Then `needs_calibration` is set and the sandbox is closed: evals wait until the teacher presses **Calibrate** (@sec:calibrate). The streaks of latency fails that were still building are reset to 0 (T-11).
- **The engine and the port of this PC stay**: `[engine] docker`, `host`, `sandbox_image`, `eval_cores` and `[server] host`, `port` are taken from this PC's `config.toml`, the rest from the backup.
- An **older** backup is migrated to the current database layout. A **newer** one is refused (@tbl:restoremsg).
- The restore is audited ("ops.restore").

Table: Messages of `chub backup` and `chub restore` {#tbl:restoremsg widths=40,30,30}

| Message | Cause | What to do |
|---|---|---|
| `Problem: Cannot use the backup folder <path>: <reason>. Is the USB stick plugged in?` | The folder cannot be created (no stick, wrong path). | Plug in the stick; check the path (Windows: `/mnt/c/...`). |
| `Problem: The backup folder <path> is not writable. Is the USB stick plugged in and not read-only?` | A read-only stick or a missing permission. | Use another folder or stick. |
| `Problem: Not enough free space in <path> for this backup (needs about N MB).` | The target disk is too full. | Free space or use another disk. |
| `Problem: The new backup failed its own check: <details>` | The file was not written correctly (a bad stick, a full disk). Nothing was kept. | Try another target; check the disk. |
| `Problem: The two passphrases differ. Nothing was written.` | The two entries differ. | Run again. |
| `Problem: The backup passphrase must be 8 to 200 characters on one line.` | A bad passphrase. | Choose another. |
| `Warning: same_disk: this backup is on the same disk as the data. Copy it to a USB stick as well.` | The backup folder is on the data disk. | Copy the file to a stick, or mount a second disk (@sec:nightly). |
| `Problem: Nightly backup failed: <reason>` (in the journal of `chub-backup.service`) | The nightly job failed (target missing or full). | Fix the reason; make a manual backup. |
| `Problem: Backup file not found: <path>` | A wrong path. | Check the file name. |
| `Problem: Say which backup: chub restore FILE.chubbak   or   chub restore --latest` | No file given, or `--latest` found none. | Give the file (file name first, then `--passphrase`). |
| `Problem: This backup is encrypted. Run:  chub restore FILE --passphrase   (it asks for the passphrase).` | An encrypted file and no passphrase available. | Run it with `--passphrase`. |
| `Problem: Wrong passphrase for this backup. Nothing was changed.` | A wrong passphrase (or a damaged file). | Try again; look for the paper. Without the passphrase the file cannot be opened. |
| `Problem: The encrypted backup is damaged (...)`, `... is cut off (the last part is missing).`, `... has extra data after its end.` | The file is damaged or incomplete (a copy that did not finish). Nothing was changed. | Copy it again from the original; use an older backup. |
| `Problem: Challenge Hub is running. Stop it first (chub stop), then restore.` | The hub still holds the data lock. | `chub stop`, then restore. |
| `Problem: This backup file is damaged: damaged file db/hub.sqlite` (or `missing file ...`, `unexpected file ...`, `database integrity check: ...`, `cannot read the backup: ...`) | The file is damaged or is not a backup. Nothing was changed. | Use another backup. |
| `Problem: This backup has an unknown format. Use the Challenge Hub version that made it.` | The file format is not known to this program. | Install the version that made it. |
| `Problem: This backup is from a newer Challenge Hub (database version X, this program knows Y). Install the newer version first.` | The backup is newer than the installed program (O-43). | Upgrade first (@sec:upgrades-ops). |
| `Problem: The backup contains an unsafe path.` | A manipulated file. Nothing was changed. | Do not use the file. |
| `Problem: The restored database failed its check: <result>` | The restored database is damaged after all. | Use an older backup; the old data is in `before-restore-<time>`. |

If a restore stops with a problem **before** the swap (every check above), nothing was changed. After a failed restore the hub stays stopped; fix the cause and `chub start`.

## What a restore does not bring back: snapshots {#sec:restore-snapshots}

The backup file does not hold `data/snapshots/`. On a **new** PC the folder is empty after the restore. The next eval of every model that was active shows a grey card "snapshot missing" (not counted; never the student's fault, R-02). The hub has no tool that rebuilds the snapshots. Every student with an active model must choose a **new** commit on **My model**:

- The **same** SHA is refused ("already_active", C-05), and re-activating an earlier commit from the history needs the old snapshot too. So the student pushes a new commit with any change, or an empty one: `git commit --allow-empty -m again`, then `git push`.
- The new commit has the same model files, so the score history stays (C-06). It counts as one of the day's commits (C-08).
- The teacher can upload a zip (`miner.py` and the `.onnx`) for a student: **Admin › Entrants**, the menu of the student's row, **Upload a model for them**, with a reason. It is not counted (C-39).
- Baselines (stock models uploaded by the teacher) must be uploaded again.

Plan a move for a time without evals, before the challenge starts or after the final. If you must move a hub in the middle of a challenge, the alternative is to copy the stopped data folder (see CHUB-INS, Moving to another PC).

## After a restore on the same PC: stale snapshots {#sec:stale-snapshots}

> **Warning:** This applies when you restore on the PC that made the backup: after a damaged database (`chub restore --latest`), after `chub rollback` that put a backup back, or when you go back to an earlier state. The restored database knows only the commits up to the time of the backup. New commits get numbers again from there, but the folders `data/snapshots/<number>` of the commits that were lost still exist, and the hub keeps an existing snapshot folder without checking it (C-34). A new commit could then run the model of an older, lost commit. Remove those folders before students commit again.

The safe way:

1. Stop everything: `sudo chub stop`.
2. Restore without starting: `sudo /opt/challenge-hub/current/bin/chub-hub-run restore FILE.chubbak` (or `restore --latest`; add `--passphrase` after the file name for an encrypted backup). For `chub rollback`, which restarts the hub by itself, run `chub stop` right after it.
3. Remove the snapshot folders that the restored database does not know. Run it as the hub user (Windows: inside the WSL system, with `runuser -u chub --` instead of `sudo -u chub`):

   ```
   sudo -u chub /opt/challenge-hub/current/python/bin/python3 - <<'PY'
   import sqlite3, pathlib, shutil
   data = pathlib.Path("/opt/challenge-hub/data")
   db = sqlite3.connect(str(data / "hub.sqlite"))
   last = db.execute("SELECT COALESCE(MAX(id), 0) FROM commits").fetchone()[0]
   for d in sorted((data / "snapshots").iterdir()):
       if d.name.isdigit() and int(d.name) > last:
           print("removing stale snapshot", d.name)
           shutil.rmtree(d)
   print("highest commit in the database:", last)
   PY
   ```

4. Start: `sudo chub start`.

The folders it removes belong to commits that no longer exist in the database, so removing them cannot harm a surviving commit. Models committed **before** the backup keep their snapshots. This is a known limit of the current version.

## The restore drill {#sec:drill}

Practise a restore every month (@sec:monthly) so that you know it works and how long it takes. The drill restores into a scratch folder, **not** into your live data, so it is safe while a challenge runs. It needs enough free disk for a second copy of your data. Run as root on the hub PC (Windows: inside the WSL system):

```
sudo mkdir -p /var/tmp/drill
sudo env CHUB_HOME=/opt/challenge-hub PYTHONNOUSERSITE=1 \
  PYTHONPATH=/opt/challenge-hub/current/app \
  /opt/challenge-hub/current/python/bin/python3 -m hub.ops \
  --data /var/tmp/drill/data restore /media/usb/chub-backup-20261201-153000-manual.chubbak
```

(Add `--passphrase` after the file name for an encrypted backup.) Then check the copy:

```
... -m hub.ops --data /var/tmp/drill/data status
... -m hub --data /var/tmp/drill/data check-audit
```

(The `...` stands for the same `sudo env ... python3` prefix, one command per line.) It must print the expected `schema_version` and "Audit log intact." Compare `challenges_running` and the disk figures with what you know. Do **not** start a hub on the scratch folder. When you are done, delete it: `sudo rm -rf /var/tmp/drill` (it holds the bot token). Write the date and the time it took in your log.

- [ ] The restore finished with "Restored ...".
- [ ] `status` shows the right version and challenge count; `check-audit` says "Audit log intact."
- [ ] The scratch folder was deleted.

A real recovery after a lost PC is the same steps on a new PC (CHUB-INS, Moving to another PC).

## A damaged database {#sec:corrupt}

At every start the hub checks the database (`PRAGMA quick_check`). If it fails, or the file is not a database, the hub does **not** open it. It moves the bad file (with its `-wal` and `-shm`) to `data/hub.sqlite.corrupt-<UTC time>`, prints the message below and exits with code 3, so that systemd does not restart it into an empty hub (O-38, O-23):

```
The database file is damaged (<reason>).
It was moved aside to <path> (nothing was deleted).
To bring back the last backup, run:  chub restore --latest
and then start the hub again.
```

Do the safe way of @sec:stale-snapshots with `restore --latest`. Everything that happened since the last backup is lost: at most one day with the nightly backup. Find the cause (a failing disk, a full disk, a power failure) before you go on; copy the `hub.sqlite.corrupt-*` file away if a developer wants to look at it, and delete it later.

# Disk, logs and retention {#sec:disk}

This chapter explains the free-space levels and what the hub does at each, where the space goes, what you may delete, how the logs are kept and what the hub deletes by itself. It is for school IT and the teacher.

## Free-space levels {#sec:disklevels}

The hub looks at the free space of the disk of the data folder (and, separately, of the engine's folder). @tbl:disklevels shows the levels. The hub does not wait for the disk to be full: it stops writing early so that the database is never damaged.

Table: Disk levels and what the hub does {#tbl:disklevels widths=22,40,38}

| Free space | What the hub does | What you do |
|---|---|---|
| 50 GB or more | Normal. | - |
| 20 to 50 GB | Nothing at run time. The installer warns at install time ("It works, but 50 GB or more is better"). | Plan more space; photos, models and 11 backup copies grow. |
| 5 to 20 GB | Works normally. The self-test shows the `disk` check as a warning ("WARN"). | Free or add space before it gets worse. |
| Below 5 GB | Uploads are refused ("The disk is almost full (under 5 GB free). Uploads and evals are stopped until space is freed.", code 507 `disk_low`); live evals are skipped (reason `disk_low`, never zeros); **Run eval now** is refused; **Needs you** shows "Disk space is low" ("Free some space or move the backup."). The self-test `disk` check fails. Evals resume at the next slot after space is freed; skipped slots are not made up. | Free space (@sec:cleanup). |
| Below 1 GB | The hub is **read-only**: every write is refused ("The disk is full (under 1 GB free). The hub is read-only until space is freed.", 507 `disk_full`). Reading the board and signing in still work. A database write that runs out of space answers 507 too. | Free space at once. |

The engine's own folder (`/opt/challenge-hub/engine`: the sandbox image and the layers) is checked every 5 minutes. Below 5 GB free the hub first removes **finished sandbox containers and unused image layers** (never a running container and never the sandbox image) and shows **Needs you** "Sandbox engine disk almost full (X GB free)". If it is still below 2 GB after that clean-up, live evals and **Run eval now** pause (reason `engine_disk_low`, shown to students as "The sandbox engine's disk is almost full, so evals are paused. Free some space on that disk.") and start again by themselves when the space is back (O-36). On a normal PC the engine folder is on the same disk as the data, so both alarms come together.

## Where the space goes {#sec:diskuse}

@tbl:diskuse shows what uses the space.

Table: What uses disk space {#tbl:diskuse widths=30,70}

| What | How much and how it grows |
|---|---|
| The program | Two releases of about 780 MB each (`releases/`), and the engine's loaded sandbox image. |
| `data/blobs/` | Every photo (at the size uploaded), model, prediction file and attachment. This grows with the class and the number of evals. |
| `data/snapshots/` | Hard links to files in `blobs/`: almost no extra space. |
| `data/hub.sqlite` | Grows slowly: scores, chat, the audit log (kept for ever). |
| Backups | **Up to 11 full copies** of the database and files (7 daily and 4 weekly), plus every pre-upgrade backup, plus manual backups in the default folder. This is usually the biggest part. |
| `data/before-restore-*` | A complete copy of the data that a restore moved aside. |
| Logs | At most 25 MB per log (5 files of 5 MB, compressed). |
| Diagnostics zips | A few KB to MB each. |

A rule of thumb: keep free disk for at least 12 times the size of `data/hub.sqlite` plus `data/blobs/`. Measure it with `sudo du -sh /opt/challenge-hub/data/blobs /opt/challenge-hub/data/hub.sqlite /opt/challenge-hub/backups`.

## What you may delete {#sec:cleanup}

@tbl:cleanup says what is safe to delete and when.

Table: Clean-up: what, where, and when it is safe {#tbl:cleanup widths=30,34,36}

| What | Where | Safe to delete when |
|---|---|---|
| Old pre-upgrade backups | `/opt/challenge-hub/backups/*pre-upgrade*` (never removed by the hub; keep the newest) | The upgrade has proved itself for a few weeks. Keep the newest. |
| Old backups you made by hand | The folder you used | You have a newer verified one. |
| `before-restore-<time>` | `/opt/challenge-hub/data/` | The restore is proved good (a few days). It holds the old database, files and the old bot token. |
| `hub.sqlite.corrupt-<time>` and its `-wal`, `-shm` | `/opt/challenge-hub/data/` | You have no need to examine the damage. |
| `*.chubbak.tmp`, `*.enc.tmp` | The backup folder | A backup was interrupted (the PC lost power); these half files are never used. |
| `certs/disabled-<time>/` | `/opt/challenge-hub/data/certs/` | You will not go back to that certificate. |
| Diagnostics zips | `/opt/challenge-hub/data/backups/chub-diagnostics-*.zip` | You sent them. |

Never delete or edit by hand: `data/hub.sqlite` (or its `-wal` / `-shm` while the hub runs), `data/blobs/`, `data/snapshots/`, `data/config.toml`, the active `data/certs/cert.pem` and `key.pem`, or anything in `releases/`. The hub removes finished sandbox containers and unused image layers by itself.

Windows: deleting files inside the WSL system frees space there, but the Windows file of the WSL disk (in `C:\ChallengeHub\wsl`) does not shrink by itself; this is how WSL works and was not tested here. If `C:` is short of space, ask IT.

## Retention: what the hub deletes by itself {#sec:retention}

The nightly job (and `chub retention`, which prints a summary like `{"predictions_cleared": 0, "blobs_deleted": 0, "rejected_purged": 0, "quarantine_purged": 0}`) deletes old data (O-47):

- **Stored predictions** (the boxes every model drew) 180 days after a challenge was finalized. The eval gallery, re-scoring and the audit re-run of that challenge need them, so they stop working for it; scores, ranks, cards and the audit log stay.
- **Rejected validator photos** 30 days after the decision, and quarantined uploads after 30 days.
- **The audit log and the score summaries are kept for ever** (A-12).

If you want to keep predictions longer, keep a backup from the day after the final (the backup holds them) and restore it into a scratch folder when needed (@sec:drill). `chub retention` does the same as the nightly step, now.

# The Health page and alerts {#sec:health}

This chapter explains **Admin › Health** and the alerts on **Home › Needs you**: every tile, every alert, and what to do. It is for the teacher. The page refreshes every 15 seconds. Open it from the account menu (top right) › **Admin** › **Health**.

## The state tiles {#sec:tiles}

@fig:admin-health shows the page and @tbl:tiles explains every tile. The top line shows the version, the hub time and the hub time zone (and a note if your browser's zone differs from the hub PC's: eval hours follow the hub PC, O-48).

Table: The tiles of the Health page {#tbl:tiles widths=22,34,44}

| Tile | Values | What to do if it is not OK |
|---|---|---|
| **Container engine** | **OK**, **Down** | The private engine does not answer: `chub start`, then `chub logs engine` (@sec:faults). |
| **Sandbox** | **OK**, **Not ready** | Evals cannot run. Press **Calibrate** (@sec:calibrate), or fix the engine first. |
| **Gogs** | **Connected**, **Token refused**, **Not reachable**, **Bot account blocked**, **Not checked** | See the table of Gogs states in the Installation Guide (CHUB-INS, chapter "Connecting Gogs") and @sec:gogs-down. |
| **free of N GB** | Free space in GB of the data disk (the tile turns amber below 5 GB) | @sec:disklevels. |
| **free for the sandbox engine** | Free GB of the engine folder (appears once known; amber when low or full) | @sec:disklevels. |
| **Clock** | **Steady**, **Jumped** | @sec:clockjump. |
| **Jobs waiting** | The number of queued and running jobs, with a chip per lane (`eval`, `check`, `quick`, `default`) | A number that keeps growing means the workers are stuck or the PC is overloaded; check the logs. A few jobs during evals are normal. |
| **Audit chain** | **OK**, **Broken** | **Broken** means the audit log was changed outside the program. Do not repair it. Keep a copy (`chub backup`), run `check-audit` (@sec:hubops) to see the first changed row, and ask a developer. |

If the machine has not been timed yet, a banner says "This machine has not been timed yet, so evals are paused. Calibrate takes about a minute." with the button **Calibrate**.

## Calibrate {#sec:calibrate}

**Calibrate** (or **Calibrate again**) runs the sandbox self-test inside the hub: the engine, the image, the limits, a memory hog, a sample miner and the speed baseline. It takes about a minute. The page shows "Calibration passed" or "Calibration failed" and lists every check with its detail. A pass opens the sandbox and clears "Calibration needed", and evals resume at the next slot. A fail keeps the sandbox closed; read the failed check (the checks and fixes are in the Installation Guide, CHUB-INS, section "The self-test").

When to calibrate:

- After the hub was moved to another PC or restored there (the page tells you).
- When the alert "Sandbox timing drifted N%" appears. The hub measures how much the fixed cost of a sandbox run (the "echo time") differs from the baseline; above 15% it warns (O-56). The PC is slower or busier than at calibration: find the cause (another program, a hot PC) and calibrate again.
- You do not have to do it regularly: the hub calibrates by itself after every 20 finished live evals, when no eval is running (O-56).

If every CPU core is busy with an eval, **Calibrate** waits for a free core (up to 60 seconds) and then fails with "No free CPU core for the probe (an evaluation is running?)". Try again between two evals.

## Backups card {#sec:backupcard}

The card **Backups** shows "Last nightly backup: <time>." or "The last nightly backup failed: <reason>" or "No nightly backup yet. The first one runs tonight; a manual one: chub backup." Below it is the passphrase control (@sec:passphrase). The page has no button for a backup: make one with `chub backup`.

## Alerts on Home › Needs you {#sec:alerts}

**Home › Needs you** lists what needs the teacher. @tbl:alerts lists every alert that the hub itself raises about the machine.

Table: Alerts about the machine, with the cause and what to do {#tbl:alerts widths=26,34,40}

| Alert and its detail line | Cause | What to do |
|---|---|---|
| **Sandbox not ready**: "Evals cannot run until the sandbox engine is ready." | The engine is down, or the last self-test failed. | `chub status`; `chub start`; **Calibrate** (@sec:calibrate). |
| **Calibration needed**: "Measure the speed baseline before opening." | A new computer was detected. | **Calibrate**. |
| **Gogs problem: <state>**: "Commits are blocked until Gogs answers again." | Gogs is not reachable, the token was refused, or the bot is blocked. | @sec:gogs-down. |
| **Sign-ups refused: N in the last hour** | Students were refused because many sign-ups came from one computer address. | If your class reaches the hub through one address, switch off **Admin › Site settings › Limits per computer address**. |
| **Server clock jumped**: "Check the server time." | The clock moved by more than 2 minutes. | @sec:clockjump. |
| **Disk space is low**: "Free some space or move the backup." | Below 5 GB free (below 1 GB: read-only). | @sec:disklevels. |
| **Sandbox engine disk almost full (X GB free)** | The engine's folder is low. | @sec:disklevels. |
| **No backup yet**: "Make a first backup now (Admin → Health), or plug in the backup disk." | A challenge is open or paused and no nightly backup has run. The page has no backup button, although the text suggests one. | `chub backup /media/usb` now; the first nightly backup runs at 02:30. |
| **Backup is on the same disk**: "If this disk dies, the backup is lost too. Point backups to a USB stick or another disk." | The last nightly backup had a warning (@sec:nightly). | Copy backups to a stick; mount a second disk at `/opt/challenge-hub/backups`. |
| **Nightly backup failed**: "The backup target is missing or full. Check the backup folder (Admin → Health)." | The nightly job failed. | @sec:nightly. |
| **Sandbox timing drifted N%**: "The machine is slower or busier than at calibration. Run the calibration again (Admin → Health)." | The echo time drifted more than 15%. | **Calibrate again**. |
| **Gogs user ids changed (X of Y)**: "Many repo owners no longer match: was Gogs reinstalled? Nobody was blocked. Re-link the accounts in Admin → Gogs." | More than 20% of the repository owners differ in one check (G-31). | **Admin › Gogs › Re-link all by name** (@sec:gogs-down). |

Students and validators see the effects as messages when they act (for example "Gogs did not answer. Your active model is unchanged; try again later.", "The hub's Gogs token was rejected. Ask the teacher.", "Gogs refused the hub's bot account. Ask the teacher.", "The teacher has not set up the Gogs connection yet."), not the alert itself.

Skipped evals are written to the audit log as `eval.skipped` with the reason: `calibration`, `sandbox_down`, `disk_low`, `engine_disk_low`, `teacher`, `busy`. A slot outside the eval hours is skipped without an audit row.

# Faults and recovery {#sec:faults}

This chapter lists what can go wrong with the hub PC, what the hub does by itself, and what you do. It is for school IT and the teacher. The hub is built so that a fault never counts against a student: when the cause is the machine, the card is **grey** ("not counted"), never red. Most faults need no action; this chapter tells you when you must act.

## Overview {#sec:faults-overview}

@tbl:faults is the overview; the sections after it give the detail.

Table: Faults, what the hub does, and what you do {#tbl:faults widths=20,44,36}

| Fault | What the hub does by itself | What you do |
|---|---|---|
| Power loss or hard switch-off (@sec:power) | Keeps committed data (every write is synced to disk); checks the database at start; removes orphan containers; closes evals whose deadline passed with grey "server restart"; does not make up missed slots (O-23, L-28, L-30). | Start the PC, check the clock and **Admin › Health**. |
| The hub crashes or restarts during an eval (@sec:restart-eval) | Restarts within seconds; finds the dead runs within 2 minutes; runs them again or turns them grey "server restart" (O-22, L-29). | Nothing. Read the board if a card is grey. |
| The sandbox engine is down (@sec:engine-down) | The hub keeps running, shows the sandbox as not ready, skips evals (never zeros) and reopens by itself when the engine is back (O-18). | `chub start`; `chub logs engine`; `chub selftest`. |
| The engine crashes during an eval | One retry, then grey (O-55). | As above. |
| Gogs is down, the token was refused or the bot is blocked (@sec:gogs-down) | Blocks commits and sign-up verification with a clear message; the board and the evals go on; asks Gogs again with a back-off (O-30, O-31, G-24 to G-26). | Check Gogs with IT; make a new token if refused. |
| Gogs was reinstalled (@sec:gogs-down) | Notices that many owners no longer match, blocks nobody, shows an alert (G-31). | **Admin › Gogs › Re-link all by name**. |
| The clock jumps (@sec:clockjump) | Detects a jump of more than 2 minutes; pauses a challenge whose end time was jumped over; never makes up missed evals (L-26, L-27, O-49). | Set the right time; check the end time of the challenge. |
| The disk is almost full or full (@sec:disklevels) | Below 5 GB: refuses uploads and skips evals. Below 1 GB: read-only (O-35). The engine's folder is cleaned and then pauses evals below 2 GB (O-36). | Free space (@sec:cleanup). |
| The database is damaged (@sec:corrupt) | Does not start; moves the file aside; exits with code 3 (O-38). | `chub restore --latest` the safe way (@sec:stale-snapshots). |
| The database is busy (@sec:dblocked) | Waits up to 30 seconds; then answers 503 with "Retry-After" (O-37). | Nothing; look for a stuck backup or a second program on the file. |
| The PC runs out of memory (@sec:oom) | The kernel stops sandbox containers first; the hub is protected (O-25). | Find what uses the memory; more RAM. |
| Windows: the WSL system stops, the PC sleeps, the address changes (@sec:win-faults) | The task starts the system again, refreshes the forwarding every 30 seconds, restarts the hub if it does not answer (O-21, O-24, O-26). | Keep the PC awake; check the task. |

## Power loss or hard switch-off {#sec:power}

**What the hub does.** Every database connection uses full synchronous writes, and files are written to a temporary name, synced, then renamed, so after a power cut a file is either the old one or the new one, never half-written (O-23). SQLite's write-ahead log survives. At the next start the hub:

1. checks the database (`quick_check`; a failure is the case of @sec:corrupt);
2. removes sandbox containers left by the crashed run (they carry the label `chub.run`; "Removed N orphan sandbox container(s) left by an earlier run." in the log, O-36, L-30);
3. closes every eval whose deadline passed while the hub was down: its unfinished runs turn grey "server restart" (not counted), and the eval is closed (L-29, O-22);
4. ends a challenge whose end time passed while the hub was down, at its end time, and starts the final eval (L-28);
5. does **not** make up the eval slots that were missed (O-21, L-26): the next regular slot runs.

**What you do.** Start the PC (a PC set to start after a power cut makes this automatic, a BIOS option). Wait two minutes. Run `chub status` and look at **Admin › Health**. Check the **Clock** tile and `date`: a PC with a dead clock battery starts in the year 2000 and an offline PC cannot fix its clock (@sec:clockjump). Grey "server restart" cards in the eval that was running are normal and are not the students' fault.

## The hub restarts or crashes during an eval {#sec:restart-eval}

A hub that is stopped (by `chub restart`, by a crash or by `kill -9`) leaves its jobs marked as running with a **lease** that ends 2 minutes after the last sign of life. The hub starts again (systemd restarts it after 3 seconds) and then:

- at the start, and **every 30 seconds while it runs**, it looks for jobs whose lease has ended; a run whose eval deadline has not passed is put back in the queue and runs again on the same images; a run whose eval deadline has passed turns grey "server restart"; a run that was interrupted twice turns grey "server" (O-22, L-29);
- when no run is left, the eval is finished (cards done, some grey) and the board updates.

> **Example:** In the offline rehearsal (30 students) the hub process was killed with `kill -9` while eval 6 was running (18 of 29 runs finished). The hub was back after 6.3 seconds. The dead workers' runs were found by the 30-second sweep; the eval ended as "partial" with 15 normal cards, 12 grey "excluded latency" cards that had nothing to do with the kill, and 2 grey "server restart" cards. The next slots ran normally.

The rehearsal also found a fault here that was fixed before this issue: the recovery originally ran only at start, so a fast restart (inside the 2-minute lease) left eval 6 "running" for ever, every later slot was skipped as "busy", and the installer refused every upgrade. Now the 30-second sweep catches it, and a stuck eval no longer blocks an upgrade (O-22, O-44). If you ever see an eval "running" for much longer than usual, `chub stop`, `chub start`: the start closes it.

The overnight run of the rehearsal also plans a kill of the hub after 2 hours, a restart of the engine during an eval after 4 hours and a manual start of the nightly backup after 6 hours; its results are in the Test Plan and Test Report (CHUB-TST).

## The sandbox engine is down {#sec:engine-down}

**What the hub does.** Every 30 seconds it asks the engine. If the engine does not answer, `sandbox_ok` becomes false and the alert **Sandbox not ready** appears. The scheduler then skips each slot with the reason `sandbox_down` (an audit row `eval.skipped`; never a score of zero, O-18). The web pages, the board, chat and uploads still work. When the engine answers again, the hub opens the sandbox again by itself **if the engine outage was what closed it** (an audit row `machine.engine_back`). A sandbox closed by a failed self-test or by the calibration rule stays closed until **Calibrate** passes.

**What you do.**

1. `chub status` (is "Sandbox engine" STOPPED?), then `chub start`.
2. If it does not come up in 90 seconds: `chub logs engine`.
3. A very old kernel or cgroup v1 cannot enforce the limits: use a newer Linux. On a PC with AppArmor or SELinux try `sudo chub use-crun`.
4. When it runs: `chub selftest` (no eval running) or **Calibrate**.
5. If the self-test says the sandbox image is missing, it is loaded again from the release by itself ("reloaded from the bundled file", O-54). If that fails (disk full, a damaged release), run the installer again (@sec:upgrades-ops).

**The engine crashes during an eval.** The affected runs are tried once more; if they crash again they turn grey (O-55). They are never counted against the student unless the student's own model caused the crash (a memory overrun or a crash in the model is the student's red card; that is judged inside the sandbox).

## Gogs is down, the token is refused, or the bot is blocked {#sec:gogs-down}

**What the hub does.** The repository watch asks Gogs every 5 minutes (first with a login-only test call, `GET /user`). When Gogs does not answer, the state becomes **Not reachable**; when the token is refused, **Token refused**; when the account is blocked, **Bot account blocked**. After each failure the hub waits longer before asking again: 1, 2, 5, 10, then 15 minutes (G-24). Meanwhile:

- **Commits and Gogs verification are refused** with a message: "Gogs did not answer. Your active model is unchanged; try again later.", "The hub's Gogs token was rejected. Ask the teacher.", or "Gogs refused the hub's bot account. Ask the teacher." (O-30, O-31). A student's active model is never changed by a failed commit.
- **Evals go on**, with the models that are already active (their snapshots are on the hub PC).
- The watch records that it could not look, so a gap in the history is explained.
- The teacher can still upload a zip for a student (**Admin › Entrants**, row menu, **Upload a model for them**; C-39).

**What you do.**

| State | Action |
|---|---|
| **Not reachable** | Open the Gogs address in a browser on the hub PC. If it does not open, tell IT (Gogs is off or the network is broken). If the address changed, correct it in **Admin › Gogs** and press **Save and test**. |
| **Token refused** | The token was deleted or changed in Gogs. Make a new one (CHUB-INS, chapter "Connecting Gogs") and paste it in **Admin › Gogs**. |
| **Bot account blocked** | Ask IT to enable `challenge-bot` and to give it access to the repositories. |

**Save and test** checks at once and updates the state; the alert goes away when the state is **Connected**.

**After a Gogs reinstall.** Every Gogs account and repository gets a new number. If more than 20% of the repository owners that the hub checks do not match in one pass, the hub does **not** mark anybody as broken. It shows **Gogs user ids changed (X of Y)** and keeps working (G-31). When the students have their old user names again, use **Admin › Gogs › Re-link all by name** and confirm with your password. The hub looks up each linked account, group organization and repository by name again, says "Re-linked: N accounts, N groups, N repos." and lists names it could not find (accounts "must link again (Settings › Gogs)"). Nobody is guessed.

## The clock jumps, or the clock is wrong {#sec:clockjump}

An offline PC has no time service, so its clock drifts, and a PC that sleeps or loses power can start with a wrong time. The hub watches for jumps: every 2 seconds it compares the change of the wall clock with the change of a steady internal clock. A difference of **more than 2 minutes** is a clock jump (L-26, L-27, O-49, O-24):

- It writes an audit row `clock.jump` with the size and the times, sets the **Clock** tile of the Health page to **Jumped** and shows **Server clock jumped** on **Home › Needs you**.
- It does **not** make up missed evals (at most one eval is created for the latest due slot), and eval numbers only go up even when the clock goes backwards (a slot is unique).
- **A forward jump over the end time of a challenge** is the dangerous case: the hub would end the challenge by accident. So it **pauses** that challenge, moves its end time to 7 days after the jump, and sends every teacher a notice. The teacher then sets the real end time in **Control** and resumes the challenge.

In this version the **Jumped** state and the alert do not clear by themselves. The audit log (**Admin › Audit**) keeps the time and size of every jump; use it to see whether the jump was old news.

**What you do.**

1. Set the right time. Linux: `sudo timedatectl set-time '2026-12-01 09:30:00'` (or `sudo date -s '2026-12-01 09:30'`). Set the hardware clock too: `sudo hwclock --systohc`. This is ordinary Linux; it was not tested with the hub. Windows: set the time in Windows, then `wsl --shutdown`.
2. A school with a time server can let IT point the hub PC at it (the hub has no time service of its own and needs nothing from the internet).
3. A dead clock battery makes the PC start in the year 2000: replace the battery.
4. If a challenge was paused by a jump, check **Control**: end time, state, and resume.

The time zone is separate: eval hours and the daily commit limit follow the zone of the hub PC (or `[site] timezone`), and summer time changes are handled (L-25).

## The disk is full {#sec:diskfull}

See @sec:disklevels. In short: below 5 GB uploads and evals stop, below 1 GB the hub is read-only. Free space (@sec:cleanup); the hub recovers by itself and needs no restart.

## The database is damaged or busy {#sec:dblocked}

Damaged: @sec:corrupt. **Busy:** the hub waits up to 30 seconds for a lock on the database and never holds a write across a sandbox run (O-37). If a page answers 503 with "Retry-After", the database was locked for longer; this passes. If it repeats, look for another program that opens `hub.sqlite` (for example a file copy tool or a manual `sqlite3`); copy the file only through `chub backup`.

## The PC runs out of memory {#sec:oom}

The hub and the engine have a "kill last" score, so the kernel stops sandbox containers first (O-25). A model that passes its own memory limit is stopped inside its container and gets a red card; that is separate from the PC running out of memory. If memory runs out often, something else uses the memory (a browser on the hub PC, another service) or the PC has too little: 8 GB is the recommendation.

## Windows: stopped WSL, sleep, changed address {#sec:win-faults}

These come from the scripts and were **not** seen on a real Windows PC.

- **The WSL system stops.** WSL stops a system with nothing running. The task `ChallengeHub keep-alive` keeps one process running inside it and restarts everything if that ends. If nothing works after a restart: Task Scheduler → the task must be Ready or Running; run `selftest.bat`; read `C:\ChallengeHub\boot.log`. Missed evals are not made up (O-21).
- **The PC sleeps.** The hub stops while the PC sleeps, and the clock inside WSL can be wrong afterwards. The installer switches sleep off on mains power if you said yes; otherwise `powercfg /change standby-timeout-ac 0`. After a sleep: `wsl --shutdown` fixes the WSL clock (O-24).
- **The address changes.** The task reads the WSL address every 30 seconds and updates the forwarding rule (O-26). A changed address of the **PC** on the school network is the same as on Linux: students need the new address (use a DHCP reservation).
- **Students cannot connect but it works on the PC itself.** The firewall rule or the forwarding rule is missing: run `install.bat` again (a repair keeps your data).

## Two hubs, a wrong setting {#sec:twohubs}

A second hub on the same data folder exits with code 4 and "Challenge Hub is already running with this data folder." (O-20); a wrong `config.toml` exits with code 3 (O-19); neither restarts in a loop. See the Installation Guide (CHUB-INS), chapters "The settings file" and "Troubleshooting".

# Upgrades and moving {#sec:upgrades-ops}

This chapter says when and how to upgrade the program, what to check afterwards and how to roll back. It is for school IT. The full steps and every message are in the Installation Guide (CHUB-INS), chapters "Upgrade, repair, rollback and uninstall" and "Moving to another PC".

## When to upgrade {#sec:when-upgrade}

- Before a challenge starts, or after the final. Never during a challenge: the installer refuses while an eval runs or a challenge is in its final evaluation, and a quiet moment between two evals is still not worth the risk.
- Only from a USB folder that came from the project, copied to the PC and checked (the installer verifies it against `MANIFEST.sha256`).
- Not the day before a challenge: leave time to try it with a test student.

## The steps {#sec:upgrade-steps}

1. Make a manual backup to a USB stick (@sec:manual-backup).
2. `chub-hub-run idle-check` prints `idle` (@sec:hubops), or look at **Control**.
3. `sudo chub upgrade /path/to/ChallengeHub-NEW` (or `sudo ./install.sh` from the new folder; Windows: `install.bat` from the new folder).
4. The installer asks the old program whether it is safe, makes the backup `...-pre-upgrade.chubbak`, replaces the program, keeps the old one as `previous`, starts, and runs the self-test.
5. Check (@sec:upgrade-list): `chub version`, `chub status` (`sandbox_ok: True`), **Admin › Health** green, **Admin › Gogs** Connected, and one eval that runs normally.

Changes you made inside the old release (texts, fonts, themes, @sec:editing) are **not** carried over: the new release brings its own copy of those files. Keep your edited files and put them back after the upgrade.

## Rolling back {#sec:rollback-ops}

`sudo chub rollback` goes back to the previous program. Decide with @tbl:rollback.

Table: What a rollback keeps and what it loses {#tbl:rollback widths=36,64}

| Case | Result |
|---|---|
| The new version did not change the database layout | Nothing is lost; the program changes back. |
| The new version changed the database layout | The backup made before the upgrade is put back; **everything done since the upgrade is lost**. Do the clean-up of stale snapshots (@sec:stale-snapshots) before students commit again. |
| The pre-upgrade backup is missing | The rollback refuses: "The old version cannot read the current database and the automatic backup from before the upgrade is missing. Do not roll back; ask for help." |

A second `chub rollback` switches forward again. Keep the pre-upgrade backup until you are sure.

## Moving to another PC {#sec:moving-ops}

Restore a backup on the new PC (CHUB-INS, "Moving to another PC"), calibrate, test Gogs, tell the students the new address. Read @sec:restore-snapshots first: all students with an active model must commit again after a move.

# Editing texts, fonts and themes {#sec:editing}

This chapter explains how to change the words on the screen, the fonts, the text size and the colours without any programming and without a rebuild. It is for the teacher and school IT. You need a text editor (nano, gedit, VS Code, Notepad++). Everything works offline.

## Where the files are {#sec:edit-where}

The files are part of the installed release, in the folder `/opt/challenge-hub/current/app/`:

```
static/texts/en.json           every word of the student screens
static/texts/en.teacher.json   teacher and validator screens
static/fonts/                  .woff2 fonts and fonts.css
static/themes/<theme>/         theme.css and theme.json
static/themes/index.json       the list of themes
```

The files belong to `root` (the program is read-only for the hub), so edit them with `sudo`: `sudo nano /opt/challenge-hub/current/app/static/texts/en.json`. On Windows open the system with `wsl -d chub -u root` and use `nano` (or, with the usual WSL network path, reach the files from Windows at `\\wsl$\chub\opt\challenge-hub\current\app\static`; not tested here). After saving, reload the page with **Ctrl+F5**. No restart is needed.

> **Important:** These files are inside the release folder. **An upgrade or a repair replaces the folder, and your changes are lost.** `chub rollback` also switches to the other release's files. Keep a copy of every file you edit (for example in your home folder) and put it back after an upgrade. For a lasting change ask a developer to build it into the next USB folder (Developer Guide, CHUB-DEV).

## Change a text {#sec:edit-text}

1. Open `static/texts/en.json`. Each line is `"key": "text"`.
2. Search (`Ctrl+W` in nano) for the words you see on the screen.
3. Change only the part on the right side of the colon. Keep the quotes and the comma at the end of the line.
4. Save, reload with **Ctrl+F5**.

Example: the board says "Not ranked yet". The line is

```
"board.not_ranked": "Not ranked yet (needs {n} evals)",
```

Change it to `"board.not_ranked": "Waiting for {n} evals",`. Words in curly braces, such as `{n}`, are placeholders that the hub fills in: keep them exactly, but you may move them. To show a quote mark inside a text write `\"`; for a backslash write `\\`.

Teacher and validator screens keep their texts in `en.teacher.json` with the same rules. Error messages are the `errors.<code>` lines (the hub sends a code such as `forbidden`; the screen shows `errors.forbidden`). A key must be in **one** of the two files only: if it is in both, the teacher file wins and the student would see the teacher's wording (O-58). The file `static/texts/README.md` lists the groups of keys.

**Add a language.** Copy `en.json` to `xx.json` (two letters) and `en.teacher.json` to `xx.teacher.json`, translate the right-hand sides, then open the site with `?lang=xx`. A missing line falls back to English.

**If you break a file** (a missing quote or comma): the site still works. It shows the texts it was built with and a yellow banner at the top names the broken file (O-51). Fix the file and reload. To check a file: `/opt/challenge-hub/current/python/bin/python3 -m json.tool en.json > /dev/null` (it prints nothing if the file is fine).

**One text is not in these files:** the "This browser is not supported" page. It is written in `static/boot.js` because a browser that is too old never loads the texts (O-32).

## Change a font {#sec:edit-font}

Fonts are `.woff2` files in `static/fonts/` and are listed in `static/fonts/fonts.css`. Each theme chooses its fonts at the top of `static/themes/<theme>/theme.css`:

```
--font-ui:      "Inter", system-ui, sans-serif;   /* body text and buttons */
--font-heading: "Inter", system-ui, sans-serif;   /* titles */
--font-mono:    ui-monospace, monospace;          /* logs, commit ids */
--font-numbers: "Inter", system-ui, sans-serif;   /* scores, counters */
```

- To use another font that is already there, change the name in quotes (the names are in `fonts.css`; the shipped ones are Inter, JetBrains Mono, Manrope, Newsreader, Nunito and the colour emoji font).
- To add a font, copy the `.woff2` file into `static/fonts/`, add one `@font-face` line to `fonts.css` (copy an existing line, change the name and the file), then use the name in a theme. Details: `static/fonts/README.md`.
- For another alphabet (for example Korean or Cyrillic) add a font that has those letters, and allow the alphabet in **Admin › Site settings › Allowed name scripts** (the default is `LATIN`).
- A missing font falls back to the system fonts (O-52).

## Change the text size {#sec:edit-size}

In the same `theme.css`:

```
--text-s: 14px;   /* when a person picks "Small" */
--text-m: 15px;   /* normal */
--text-l: 17px;   /* "Large" */
```

## Change colours {#sec:edit-colours}

`static/themes/<theme>/theme.css` lists every colour with a comment. Change a value such as `#0A1020`. **Do not change the meaning of the status colours** (green counted, gold best, red the student's own fault, grey not counted, amber waiting); change only their shade. Check readability after editing (this needs the dev kit): `python3 tests/ui/theme_check.py`.

## Make a new theme {#sec:edit-theme}

1. Copy a theme folder, for example `static/themes/ocean` to `static/themes/lagoon`.
2. In the new `theme.css` replace every `ocean` with `lagoon` in the first lines (the `data-theme` name).
3. In `theme.json` change `"name"` and `"description"` (and the `id`).
4. Add `"lagoon"` to the list in `static/themes/index.json`. **A theme only counts if this list names it and its `theme.css` loads** (O-52); the file `EDITING.md` of the project does not mention this step.
5. Change colours and fonts, reload: the theme appears in **Settings › Appearance**.
6. To hide a theme from everybody use **Admin › Site settings › Hidden themes**; to set the default use **Default theme** (the shipped themes are midnight, aurora, carbon, sunset, forest, ocean, sakura, paper and projector; the default is midnight).

## What needs a rebuild {#sec:edit-rebuild}

Changing the layout or the behaviour of a screen means changing `web/src/...` and building the web page again with the dev kit (`tools/dev.sh ui`, Developer Guide CHUB-DEV). Texts, fonts, sizes and colours never need it.

# Index of messages {#sec:msg-index}

This chapter points from a message you can see on the PC to the section that explains it. It is for school IT and the teacher. Messages of the installers are in the Installation Guide (CHUB-INS), chapter "Troubleshooting installation and start-up". @tbl:msgindex is the index.

Table: Messages of operations {#tbl:msgindex widths=56,44}

| Message (first words) | Where |
|---|---|
| `Problem: ...` of any `chub` command | @sec:chub; @tbl:restoremsg for backup and restore |
| `Backup written: ...` | @sec:manual-backup |
| `Warning: same_disk: ...` | @sec:nightly |
| `Restored ...`, `The old data was kept in ...` | @sec:restore |
| `Rolled back: now ...` | @sec:rollback-ops |
| `Diagnostics written: ...` | @sec:chub-diag |
| `Temporary password for ...`, `No teacher with that user name.` | @sec:chub-accounts |
| `Audit log intact.`, `Audit log changed outside the program at row N.` | @tbl:lowcmds |
| `idle`, `N evaluation(s) are running` | @sec:hubops, @sec:restart-rules |
| `Setting '<key>' cannot be changed from the command line.` | @sec:chub-engine |
| `The database file is damaged ...` | @sec:corrupt |
| `Cannot start: ... Use the matching (newer) Challenge Hub version.` | CHUB-INS, upgrade chapter |
| `Configuration error: ...`, `HTTPS certificate problem: ...` | CHUB-INS, settings and HTTPS chapters |
| `Challenge Hub is already running with this data folder.` | @sec:twohubs |
| "The disk is almost full (under 5 GB free) ..." / "The disk is full (under 1 GB free) ..." | @sec:disklevels |
| "The sandbox engine's disk is almost full, so evals are paused ..." | @sec:disklevels |
| "Disk space is low", "Sandbox engine disk almost full" | @tbl:alerts |
| "Sandbox not ready", "Calibration needed", "Sandbox timing drifted N%" | @sec:calibrate, @tbl:alerts |
| "Nightly backup failed", "Backup is on the same disk", "No backup yet" | @sec:nightly, @tbl:alerts |
| "Gogs problem: ...", "Gogs did not answer ...", "The hub's Gogs token was rejected ...", "Gogs refused the hub's bot account ..." | @sec:gogs-down |
| "Gogs user ids changed (X of Y)", "Re-linked: N accounts ..." | @sec:gogs-down |
| "Server clock jumped", **Jumped** | @sec:clockjump |
| "This machine has not been timed yet, so evals are paused ..." | @sec:calibrate |
| "Calibration passed", "Calibration failed", "No free CPU core for the probe ..." | @sec:calibrate |
| "Backup passphrase saved", "Backup passphrase removed", "The backup passphrase must be 8 to 200 characters on one line." | @sec:passphrase |
| "Unknown host name. Open the hub by its IP address." | CHUB-INS, network and troubleshooting |
| "Sign-ups refused: N in the last hour" | @tbl:alerts |
| "Waiting for calibration (new computer)", "Skipped: previous eval still running", "Outside eval hours" | The board and **Control** (CHUB-TCH); @sec:calibrate |

# Glossary {#sec:glossary}

@tbl:glossary lists the terms of this guide.

Table: Terms used in this guide {#tbl:glossary widths=24,76}

| Term | Meaning |
|---|---|
| Challenge Hub, the hub | The product: the web application and its sandbox on the hub PC. |
| hub PC | The computer (Linux, or Windows with WSL2) that runs the hub. |
| Gogs | The school's git server where students keep their code. |
| challenge-bot | The normal Gogs account the hub uses to read repositories; its **token** is its key. |
| teacher, student, validator | The three roles. A validator is a senior student who audits and mentors. |
| eval | One cycle: the same N live images for every active model, every X minutes. A **slot** is the time at which an eval is due. |
| final eval | One run on the hidden final pool after the end. |
| grey card | A result that does not count against a student because the cause is the hub (for example "server restart"). |
| sandbox | The locked container in which a model runs. The **sandbox engine** is the hub's own container engine, `chub-engine`. |
| self-test, calibrate | `chub selftest`; **Admin › Health › Calibrate**. They prove the sandbox is safe and measure the speed of this PC (the **echo baseline**). |
| lease | The time (2 minutes) after which a job whose worker went silent is taken back. |
| snapshot | The ready-to-run copy of a committed model in `data/snapshots/`. |
| blob | A stored file (photo, model, predictions), named by its checksum, in `data/blobs/`. |
| backup | One `.chubbak` file with the database, the files it refers to and the settings. May be encrypted with a **passphrase**. |
| nightly backup | The backup the timer makes at 02:30, with 7 daily and 4 weekly copies kept. |
| retention | The rule that the hub deletes old data by itself (predictions 180 days after finalize, rejected uploads 30 days). |
| audit log | The permanent record of who changed what, protected by a chain of hash values. |
| exit code | The number a program returns when it ends. The hub uses 3 for a wrong setting and 4 for a second copy. |
| systemd | The service manager of Linux; starts and restarts the hub and the engine. |
| WSL2 | Windows Subsystem for Linux, version 2: the small Linux system in which the hub runs on Windows. |
| USB folder | The offline install folder `ChallengeHub-<version>`. |
| release | One installed version of the program under `releases/`. |
