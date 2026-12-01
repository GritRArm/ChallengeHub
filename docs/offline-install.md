# Challenge Hub: offline installation and care

This guide is for the teacher. You do not need to be a programmer. Every step has the exact command, a line that
says **how you know it worked**, and a line that says **what to do if it did not**.

Challenge Hub works with **no internet at all**. Everything is on the USB folder: the program, its Python, the
sandbox, even the tools to change the program later.

## 0. The words used here

| Word | Meaning |
|---|---|
| **USB folder** | The folder `ChallengeHub-<version>` that you got on the USB stick. |
| **Terminal** | The black window where you type commands. On Linux: press `Ctrl+Alt+T`. |
| **sudo** | "Do this as the administrator." It asks for your password. |
| **Hub** | The web site the students open in their browser. |
| **Sandbox** | A locked room in which a student's `miner.py` runs. It has no network and cannot write files. |
| **Engine** | The small private program that makes the locked rooms (`chub-engine`). It is not Docker from your computer. |
| **WSL2** | A way to run Linux inside Windows. On Windows the whole hub lives inside it. |
| **Backup** | One file `*.chubbak` with all your data. |
| **Port** | The number after the colon in the address, for example `:8090`. |

## 1. What you need

* One computer: 64-bit Intel or AMD (not ARM, not a Raspberry Pi), 8 GB memory or more, 4 CPU cores or more.
* **50 GB free disk space** (20 GB is the minimum; the installer refuses less).
* **Linux** (Ubuntu or Debian is best), **or Windows 10 22H2 / Windows 11** with virtualization switched on in the BIOS.
* A user with administrator rights.
* The computer clock must show the right date and time. (Offline computers with a dead clock battery often show
  the year 2000. The installer stops if the clock is wrong.)

Students open the hub from their own computers in a browser: Chrome or Edge 90+, Firefox ESR 115+, Safari 15+.

## 2. Linux installation

### 2.1 Copy the USB folder to the computer

Do not run it from the stick. Plug in the stick, open a terminal and type (change the path to where your stick is):

```
cp -r /media/$USER/YOURSTICK/ChallengeHub-0.1.0-dev ~/
cd ~/ChallengeHub-0.1.0-dev/linux
```

### 2.2 Install

```
sudo ./install.sh
```

It asks for your password. It takes about 3 to 6 minutes. It shows a line for every check.

**How you know it worked:** the last lines say "Challenge Hub ... is installed and the sandbox is safe." and show
the web address for students and the **setup code** for the first teacher.

### 2.3 What the checks mean

| You see | What it means | What to do |
|---|---|---|
| `FAIL Administrator rights are needed once` | You did not use `sudo`. | Type `sudo ./install.sh`. Nothing was changed. |
| `FAIL ... x86-64 ... aarch64` | This computer has an ARM CPU. | Use an Intel/AMD computer. |
| `FAIL The bundled Python cannot run` | Linux is too old (before 2014) or it is Alpine Linux. | Use Ubuntu or Debian. |
| `FAIL The USB copy is damaged (files listed above)` | A file was not copied correctly. The names are listed. | Copy the USB folder again. If it repeats, use another USB stick. |
| `FAIL Only N GB free ...` | Less than 20 GB free. | Free space or use a bigger disk. Below 50 GB you only get a warning. |
| `FAIL ... is on a network share / a FAT disk / a RAM disk` | The data folder `/opt/challenge-hub` is on a disk type that can lose or damage the database. | Install on the normal Linux disk (ext4, xfs or btrfs). Backups may go on a USB stick, the data may not. |
| `FAIL The computer clock says ...` | The date and time are wrong. | Set them: `sudo date -s '2026-12-01 09:00'` (use today's date and time). Then run `sudo ./install.sh` again. |
| `FAIL Port 8090 is already used by process 1234: ...` | Another program uses the port. The name of the program is shown. | Stop that program, or use another port: `sudo ./install.sh --port 8091`. |
| `PASS an existing Docker was found; it is left alone` | You already have Docker. | Nothing. Challenge Hub has its own engine, its own socket and its own data folder. They do not touch each other. |
| `PASS AppArmor is on; it stays on` | Your Linux has AppArmor (or SELinux). | Nothing. It is never switched off. If the sandbox check fails, the installer tries a second runtime (crun) by itself. |
| `FAIL limit_memory ...` or `limit_pids` or `limit_cpuset` or `limit_network` | The computer does not enforce the sandbox limits. **Student code is not run on such a computer.** | Read the "What to do" line below it. Usually: use a newer Linux (kernel 5.10 or newer with cgroup v2), or use another computer. |

The installer is safe to run again. **A second run repairs or upgrades. Your data is never touched.**

### 2.4 First start

1. On the teacher's computer open a browser and type the address that the installer printed, for example
   `http://192.168.1.20:8090/`.
2. Choose **Set up** and type the setup code. Create your teacher account.
3. If you lost the code: `sudo chub setup-code`.

**How you know it worked:** you see the sign-in page and can create the teacher account.
**If the page does not open:** `sudo chub status` tells you what is stopped. Then `sudo chub logs hub`.
Other computers cannot reach it? A firewall may block port 8090. On Ubuntu: `sudo ufw allow from 192.168.1.0/24 to any port 8090`
(change the network to yours).

### 2.5 The computer restarts

The hub and the engine start by themselves (systemd services). Nothing to do. Check with `sudo chub status`.

## 3. Windows installation (uses WSL2)

The whole hub runs inside one Linux system (named `chub`) that the installer imports into Windows. It is the same
system as on Linux.

### 3.1 Test the PC first (optional, 1 minute)

1. Copy the whole USB folder to the PC, for example to `C:\Temp\ChallengeHub-0.1.0-dev`. Do not run it from the stick.
2. Open the folder `windows` and double-click **`selftest.bat`**. Say **Yes** to the administrator question.

It prints one line for each point, **PASS**, **WARN** or **FAIL**, and a last line **RESULT**.
A copy is saved as `C:\ChallengeHub\selftest-report.txt`.

| Line | Meaning | If FAIL |
|---|---|---|
| Windows version | Needs Windows 10 22H2 (build 19045) or newer, Windows 11 or Windows Server 2022. Server 2019 and S mode cannot run WSL2. | Use another PC, or a Linux computer or the Linux USB stick. |
| CPU is 64-bit Intel/AMD | ARM PCs are not supported. | Use another PC. |
| Memory | 8 GB or more is best. | Below 4 GB it cannot work. |
| Virtualization is switched on | WSL2 needs the CPU feature (VT-x or SVM). | Restart the PC, press the BIOS key (Del, F2, F10 or Esc) while it starts, switch on **Intel Virtualization Technology** or **SVM Mode**, save. In a virtual machine, switch on "nested virtualization" in the host. If IT locked the BIOS, ask IT or use Linux. |
| Windows feature ... is on | Two Windows features must be on: Virtual Machine Platform and Windows Subsystem for Linux. | `install.bat` switches them on. If group policy blocks it, ask IT. |
| WSL is installed, version 2.x or 3.x | The installer brings its own WSL from the USB folder. | Run `install.bat`. |
| .wslconfig found, left untouched | You already have a WSL settings file. It is **never** changed. | If it says memory is too low, edit `memory=` in `C:\Users\<you>\.wslconfig` yourself, then run `wsl --shutdown`. |
| Free disk | 20 GB minimum, 50 GB better. | Free space on C:. |
| Clock | The Windows date must not be earlier than the day the bundle was made. | Set the date and time. |

After installation `selftest.bat` also checks: the `chub` system exists and runs, the engine answers, the sandbox
limits (network, memory, processes, CPU cores, read-only disk), a sample miner runs and is scored, the port
answers on this PC and **on the network address**, and the clock inside WSL matches Windows.

### 3.2 Install

Double-click **`install.bat`** in the folder `windows`. Say **Yes** to the administrator question.

What it does, in order:

1. Checks the PC (the same points as above, plus: the USB copy is complete, the port is free).
2. Switches on the two Windows features. **If Windows needs a restart, the installer restarts the PC for you and
   continues after you sign in again.** (Windows asks for the administrator question a second time.)
3. Installs WSL from the USB folder (`wsl.*.msi`), no internet.
4. Imports the system: `wsl --import chub C:\ChallengeHub\wsl chub-wsl.tar --version 2`.
5. Creates a **scheduled task** that keeps the system alive and forwards the web port, adds a **firewall rule for
   the local network only** (it asks first) and switches off sleep while on mains power (it asks first).
6. Runs the selftest and prints the web address and the setup code.

It asks for your **Windows password**. This is needed so that the hub starts when the PC is switched on, before
anybody signs in. The password is only given to Windows for the task. It is not saved by us. If you press Enter
instead, the hub starts when you sign in. In that case set Windows to sign in automatically if nobody is there.

**How you know it worked:** the last box says "Challenge Hub ... is installed and the sandbox is safe" and lists
`http://<address>:8090/`.

**If it stops:** the message says what is wrong and what to do. The log is `C:\ChallengeHub\install.log`.

| Message | What to do |
|---|---|
| Virtualization is switched OFF | See the table above (BIOS). |
| Windows would not switch on ... | IT may block it. Ask IT, or use Linux. |
| The PC must restart once | Let it restart. After you sign in, it continues by itself. |
| wsl --import failed ... | The message names the reason (disk full, feature missing). Fix it and run `install.bat` again. |
| The hub does not answer yet | Wait a minute, then run `selftest.bat`. |

### 3.3 Network on Windows: what the installer does and why one setting changes

Windows hides the WSL system behind a "port forwarding" rule. **Every student then looks like one computer to the
hub.** So the hub must not limit sign-in attempts per computer address (that would lock out the whole class when
one student mistypes). `selftest.bat` finds the forwarding rule and tells the hub to switch the per-address limit off
(the setting `per_ip_limits`). The limit per account stays on. You do not have to do anything.

If your PC changes its WSL address after a restart, the task updates the rule within 30 seconds.

### 3.4 Daily commands on Windows

Open a normal command window (or PowerShell) and use `wsl -d chub -u root -- chub <command>`. Examples:

```
wsl -d chub -u root -- chub status
wsl -d chub -u root -- chub backup C:\Backups
```

Or type `wsl -d chub -u root` once to enter the system, and then use `chub status` and so on.

## 4. The `chub` command (every day)

On Linux type `sudo chub <command>`. (Inside WSL you are already the administrator.)

| Command | What it does |
|---|---|
| `chub status` | Is it running? Which web address do students use? Is the sandbox OK? When was the last backup? |
| `chub start`, `chub stop`, `chub restart` | Start or stop the engine and the hub. |
| `chub logs hub` / `chub logs engine` | Show the last 100 lines of a log. Add `-f` to follow it live. |
| `chub selftest` | Test this computer: engine, sandbox limits, sample miner. Takes about 30 seconds. |
| `chub backup [FOLDER]` | Save everything into one `.chubbak` file. Safe while the hub runs. Encrypted when a backup passphrase is set (Admin › Health); `--passphrase` asks for one just for this backup. |
| `chub restore FILE` | Put a backup back. The hub stops for a moment. An encrypted backup asks for its passphrase. |
| `chub upgrade FOLDER` | Install a newer version from a USB folder. |
| `chub rollback` | Go back to the previous version. |
| `chub reset-teacher NAME` | Show a temporary password for a teacher who forgot theirs. |
| `chub setup-code` | Show the first-teacher setup code (only while no teacher exists). |
| `chub https off` | Switch HTTPS off (if a certificate is bad). To switch it **on**, copy `cert.pem` and `key.pem` into `/opt/challenge-hub/data/certs/` and run `chub restart`. |
| `chub set-port 8091` | Change the web port. |
| `chub diagnostics` | Make a zip to send for help. It contains **no passwords and no tokens**. |

Where things are (fixed, the same on every computer): program `/opt/challenge-hub/current`, data
`/opt/challenge-hub/data`, backups `/opt/challenge-hub/backups`, logs `/opt/challenge-hub/logs`.
On Windows the same paths exist **inside** the `chub` system; Windows itself keeps `C:\ChallengeHub`.

### The hub does not start after a settings change

If you edited `/opt/challenge-hub/data/config.toml` and made a mistake, the hub stops with **exit code 3** and does
**not** restart in a loop. Read the message with `chub logs hub`, fix the file, run `chub restart`.

## 5. Backups

### 5.1 Make a backup

```
sudo chub backup /media/$USER/YOURSTICK
```

You get a file such as `chub-backup-20261201-153000-manual.chubbak`. It holds the database (checked for damage),
all images and files the database uses, and the settings file. **It also holds the Gogs bot token and the hidden
labels. Keep it like a password: teacher only.**

The hub also makes **one backup every night** at 02:30 into `/opt/challenge-hub/backups` and keeps 7 daily and
4 weekly ones. That folder is on the same disk as the data, so also copy a backup to a USB stick before an
important day. If the nightly backup fails, the hub shows a banner.

Take a backup **before every challenge starts and after the final**.

### 5.2 Restore, or move to another computer

1. Install Challenge Hub on the new computer (section 2 or 3). Do not create a teacher account yet.
2. Copy the `.chubbak` file to the new computer.
3. `sudo chub restore /path/to/file.chubbak`
4. Sign in as before.

What happens: the old data of the new computer is **moved aside** into `data/before-restore-<time>/`, never deleted.
Everybody is signed out (sessions are reset). Because it is a **new machine**, the timing numbers are different:
**evaluations wait until you press Calibrate** in the web page (Admin, Health). This is on purpose, so scores stay fair.

A backup from a **newer** Challenge Hub is refused ("install the newer version first"). A backup from an **older**
version is accepted and migrated.

If the database is damaged, the hub will not start and moves the bad file aside. Restore the newest backup:
`sudo chub restore --latest`.

## 6. Upgrade and roll back

### 6.1 Upgrade

1. Copy the new USB folder to the computer.
2. `sudo chub upgrade ~/ChallengeHub-NEW`   (or `sudo ./install.sh` from the new folder: the same thing)

The upgrade **refuses to run while an evaluation or the final is running**, and tells you to wait. Then it makes an
automatic backup (named `...-pre-upgrade.chubbak`), checks the new files, replaces the program and starts it.
The old version is kept as "previous". On Windows run the upgrade inside the system:
`wsl -d chub -u root -- chub upgrade /mnt/c/Temp/ChallengeHub-NEW`.

**How you know it worked:** `chub version` shows the new version and `chub status` shows `sandbox_ok: True`.

### 6.2 Roll back

```
sudo chub rollback
```

It goes back to the previous version. If the new version had changed the database layout, the automatic backup from
before the upgrade is put back. **Work done after the upgrade is then lost.** The command says so.

## 7. Changing the program yourself, with no internet

The folder `devkit/` has Node.js, the web packages, Python packages and the project source.

```
cd devkit
./setup.sh ~/challenge-hub-dev      # unpacks everything; about 2 minutes
cd ~/challenge-hub-dev
tools/dev.sh setup-check            # must end with "packages: ok"
tools/dev.sh test                   # run the tests
tools/dev.sh ui                     # rebuild the web page after you change web/src
tools/dev.sh serve                  # try the hub on http://localhost:8090 with test data
```

Texts, colours and fonts can be changed **without any rebuild**: edit `static/texts/en.json` and
`static/themes/<name>/theme.css`, then reload the browser.

To put your change on the school computer:

1. Change the version number in `hub/__init__.py`.
2. `tools/repack.sh /path/to/ChallengeHub-OLD /path/to/ChallengeHub-NEW` (no internet).
3. `sudo chub upgrade /path/to/ChallengeHub-NEW`.

Not included in the devkit: Playwright and its browsers (600 MB), so the screenshot tests do not run offline.
New Python packages or a new sandbox image need the full `bundle/build.sh`, and that needs internet once.

### Student kit

The folder `student-kit/` has the template `miner.py`, `local_check.py` and a portable Python (Linux and Windows) with
the same packages as the sandbox. Students copy the folder to their PC and run
`local_check.bat --sample SAMPLE.zip` (Windows) or `./local_check.sh --sample SAMPLE.zip` (Linux). Nothing to install.

## 8. Old data is deleted by itself (retention)

Predictions are deleted 180 days after a challenge is finalized. Rejected uploads are deleted after 30 days. The
audit log and the score summaries are kept for ever. This runs by itself with the nightly backup. Run
`sudo chub retention` to do it now.

## 9. Remove Challenge Hub

* Linux: `sudo ~/ChallengeHub-0.1.0-dev/linux/uninstall.sh` keeps your data. With `--purge` it also deletes the data
  (you must type DELETE).
* Windows: `uninstall.bat` removes the task, the port forwarding and the firewall rule. It deletes the system with all
  data only if you type DELETE.

## 10. For school IT (give this to them)

**Gogs.** The hub reads the students' repositories from the school Gogs. Please:

1. Run Gogs **0.14.4 or newer.** Gogs 0.14.2 and older have a critical security hole (CVE-2026-52813, CVSS 10).
2. Create the normal user **`challenge-bot`**. The teacher makes its token.
3. **Group mode:**
   * Keep `DISABLE_REGULAR_ORG_CREATION = false` (this is safe on 0.14.3 and newer), or create the organizations
     that the hub exports.
   * Let the bot be a collaborator on organization repositories.
4. Confirm: git over HTTP is on; every student has an account; the repository creation limit is 2 or more; the port
   is 3000; a proxy in front of Gogs allows pushes of 100 MB or more.
5. No webhooks are needed.

**Important:** students can still **create organizations through the API** even if IT switches organization creation
off in the web page. That switch only hides the button. So keep Gogs at **0.14.4 or newer** and do not rely on the
switch to stop it.

**For the PC that runs the hub:**

* One computer on the school network, with a fixed address (a DHCP reservation is best, so the address does not change).
* Inbound TCP port **8090** from the local subnet (the Windows installer adds this firewall rule, with consent).
* Outbound from the hub to Gogs (port 3000). The hub never needs the internet.
* Windows: virtualization on in the BIOS; WSL2 allowed by group policy; do not scan `C:\ChallengeHub` and `wsl.exe`
  with the antivirus (it makes the first start slow).
* Linux: kernel 5.10 or newer with cgroup v2 (any Ubuntu 22.04 or Debian 12 and newer).

## 11. If something goes wrong

1. `sudo chub selftest` (Windows: `selftest.bat`). It says exactly which part fails and what to do.
2. `sudo chub logs hub` and `sudo chub logs engine`.
3. `sudo chub diagnostics` makes a zip with no secrets that you can send to the person who helps you.

| Problem | Likely cause and fix |
|---|---|
| Students see a banner "Sandbox down" and no evaluation runs | The engine is stopped. `sudo chub start`. Evaluations are skipped, never scored as zero, while it is down. |
| `chub selftest` says the image is missing | It loads the image again from the USB copy by itself. If that fails, run `sudo chub selftest` once more; check disk space. |
| The hub says "different computer, calibrate" | You restored a backup on another computer, or changed the hardware. Press Calibrate in Admin, Health. |
| Windows: nothing works after a restart | Check Task Scheduler: the task "ChallengeHub keep-alive" must be Ready or Running. Run `selftest.bat`. |
| Windows: the PC went to sleep during a challenge | Run `powercfg /change standby-timeout-ac 0`. The installer did this if you said Yes. |
| Windows: students cannot connect, but it works on the PC itself | The firewall rule or port forwarding is missing: run `install.bat` again (a repair keeps your data). |
| Linux: the engine does not start | `sudo chub logs engine`. A very old kernel or cgroup v1 cannot enforce the limits; use a newer Linux. |
| Port in use after a reinstall | `sudo chub set-port 8091` |

## 12. What has been tested, and what has not

Tested on the build server with the network switched off (`tests/bundle/airgap_test.sh`): installation on a fresh
Debian machine with systemd and no network card, the engine, the sandbox limits, a sample miner scored, repair,
backup and restore, upgrade and rollback, and the refusal of damaged copies, a wrong clock, a used port, low disk,
a RAM disk and ARM. The Windows root file system was built and started in the same way.

**Not tested** (the build server has no Windows and no KVM): the Windows scripts on a real Windows PC (the PowerShell
files were checked for syntax and reviewed only), a real USB stick, other Linux distributions, a real restart of the
machine, AppArmor/SELinux hosts, cgroup v1. **Run `selftest.bat` and the installer on the school PC well before the
first challenge.**
