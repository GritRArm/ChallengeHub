#!/bin/bash
# Challenge Hub installer for Linux (x86-64). No internet needed.
#
#   sudo ./install.sh              install, or repair / upgrade when it is already installed
#   sudo ./install.sh --port 8091  use another web port (default 8090)
#   options: --yes (no questions)  --no-start  --prepared (the upgrade backup was already made)
#            --rootfs-build (used by the Windows/WSL image builder: no checks of this machine, no start)
#
# Order matters: every check comes BEFORE the first change, so a failed check leaves nothing half-installed (O-03).
# A second run is a repair or an upgrade: the data folder is never touched (O-14).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"      # <usb>/linux
BUNDLE="$(dirname "$HERE")"
REL="$HERE/release"
INSTALL=/opt/challenge-hub
PORT=8090 START=1 PREPARED=0 ROOTFS=0 SKIP_MANIFEST=0

while [ $# -gt 0 ]; do
  case "$1" in
    --yes|-y) ;;
    --port) PORT="${2:?--port needs a number}"; shift ;;
    --no-start) START=0 ;;
    --prepared) PREPARED=1 ;;
    --rootfs-build) ROOTFS=1; START=0 ;;
    --skip-manifest) SKIP_MANIFEST=1 ;;
    -h|--help) sed -n '2,10p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) echo "Unknown option: $1 (try --help)" >&2; exit 2 ;;
  esac
  shift
done

say()  { printf '%s\n' "$*"; }
ok()   { printf '  PASS  %s\n' "$*"; }
warn() { printf '  WARN  %s\n' "$*"; }
step() { printf '\n== %s\n' "$*"; }
fail() { printf '\n  FAIL  %s\n\nNothing was changed on this computer.\n' "$*" >&2; exit 1; }
logf() { [ -d "$INSTALL" ] && printf '%s %s\n' "$(date -u +%FT%TZ)" "$*" >> "$INSTALL/install.log" 2>/dev/null || true; }

say "Challenge Hub installer"
[ -d "$REL" ] || fail "The folder $REL is missing. Copy the whole USB folder, not only some files."
VERSION="$(sed -n 's/^VERSION=//p' "$REL/VERSION")"
BUILD_EPOCH="$(sed -n 's/^BUILD_EPOCH=//p' "$REL/VERSION")"
[ -n "$VERSION" ] && [ -n "$BUILD_EPOCH" ] || fail "$REL/VERSION is damaged. Copy the USB folder again."
say "Version $VERSION"

step "1. Is this computer suitable?"
# --- O-03: administrator
if [ "$(id -u)" != 0 ]; then
  fail "Administrator rights are needed once. Run:  sudo ./install.sh   (or log in as root)."
fi
ok "running as administrator"
# --- O-02: CPU
arch="$(uname -m)"
[ "$arch" = x86_64 ] || fail "This bundle needs a 64-bit Intel/AMD computer (x86-64). This computer is '$arch' (for example ARM). Use another computer."
ok "CPU is x86-64"
[ "$(uname -s)" = Linux ] || fail "This installer is for Linux. On Windows use windows\\install.bat."
# --- bundled python must run (also catches very old Linux and Alpine/musl)
PY="$REL/python/bin/python3"
"$PY" -c 'import sys; assert sys.version_info >= (3, 12)' 2>/dev/null \
  || fail "The bundled Python cannot run on this Linux (needs glibc 2.17+, i.e. any Linux from 2014 or later; Alpine Linux does not work)."
ok "bundled Python runs"
# --- O-01: damaged USB copy
if [ "$SKIP_MANIFEST" = 0 ]; then
  say "  checking every file of the Linux part against MANIFEST.sha256 (about a minute) ..."
  [ -f "$BUNDLE/MANIFEST.sha256" ] || fail "MANIFEST.sha256 is missing from the USB folder. Copy the whole folder again."
  bad="$(cd "$BUNDLE" && grep -E '^[0-9a-f]{64}  \*?linux/' MANIFEST.sha256 | sha256sum --check --quiet 2>&1 | grep -v 'WARNING' || true)"
  if [ -n "$bad" ]; then
    printf '%s\n' "$bad" | head -20 >&2
    fail "The USB copy is damaged (files listed above). Copy the folder from the original again; use a different USB stick or cable if it repeats."
  fi
  ok "all files are intact"
fi
# --- O-11, O-10, O-16, O-12 (bundled python does the heavy lifting)
skip=""; [ "$ROOTFS" = 1 ] && skip="--skip disk,fs,clock,port"
bad=0
while IFS=$'\t' read -r level msg; do
  case "$level" in
    OK) ok "$msg" ;;
    WARN) warn "$msg" ;;
    FAIL) printf '  FAIL  %s\n' "$msg" >&2; bad=1 ;;
  esac
done < <("$PY" "$HERE/preflight.py" --target "$INSTALL" --port "$PORT" --build-epoch "$BUILD_EPOCH" $skip ${CHUB_PREFLIGHT_EXTRA:-})
[ "$bad" = 0 ] || fail "A check failed (see above). Fix it and run install.sh again."
# --- O-07, O-09: information only
if command -v docker >/dev/null 2>&1 || [ -S /var/run/docker.sock ]; then
  ok "an existing Docker was found; it is left alone (Challenge Hub has its own engine and socket)"
fi
if [ -r /sys/module/apparmor/parameters/enabled ] && grep -q Y /sys/module/apparmor/parameters/enabled 2>/dev/null; then
  ok "AppArmor is on; it stays on. If the sandbox check fails later, the installer tries the fallback runtime (crun)."
fi
if command -v getenforce >/dev/null 2>&1 && [ "$(getenforce 2>/dev/null)" = Enforcing ]; then
  ok "SELinux is on; it stays on. The fallback runtime (crun) is tried if needed."
fi
command -v setpriv >/dev/null 2>&1 || command -v runuser >/dev/null 2>&1 || fail "Neither 'setpriv' nor 'runuser' (package util-linux) was found."
mkdir -p /run
exec 9>/run/chub-install.lock
flock -n 9 || fail "Another install is running right now."

existing=0
[ -L "$INSTALL/current" ] && existing=1
if [ "$existing" = 1 ]; then
  say ""
  say "An installation exists ($(readlink -f "$INSTALL/current")): this run repairs or upgrades it. Your data stays."
fi

step "2. Safety before changing anything"
if [ "$existing" = 1 ] && [ "$PREPARED" = 0 ] && [ -f "$INSTALL/data/hub.sqlite" ]; then
  # use the OLD program to check for running evals and to make the backup (it knows the old database version)
  OLD="$INSTALL/current"
  as_old() { setpriv --reuid=chub --regid=chub --init-groups env HOME="$INSTALL/home" CHUB_HOME="$INSTALL" PYTHONNOUSERSITE=1 \
               PYTHONPATH="$OLD/app" "$OLD/python/bin/python3" -m hub.ops --data "$INSTALL/data" "$@"; }
  if out="$(as_old upgrade-guard 2>&1)"; then
    ok "$(printf '%s\n' "$out" | tail -1)"
  elif printf '%s' "$out" | grep -q "invalid choice"; then
    mkdir -p "$INSTALL/backups"
    "$PY" - "$INSTALL" <<'PYEOF'
import sqlite3, sys, time, os
root = sys.argv[1]
dst = f"{root}/backups/pre-upgrade-{time.strftime('%Y%m%d-%H%M%S')}.sqlite"
s = sqlite3.connect(f"file:{root}/data/hub.sqlite?mode=ro", uri=True); d = sqlite3.connect(dst); s.backup(d); d.close(); s.close()
print("copy of the database:", dst)
PYEOF
    ok "database copied (the old version has no upgrade guard)"
  else
    printf '%s\n' "$out" >&2
    fail "Not safe to upgrade now (see above)."
  fi
else
  ok "no data yet, or already backed up"
fi

step "3. Installing files"
logf "install $VERSION start (existing=$existing)"
getent group chub >/dev/null || groupadd --system chub
id chub >/dev/null 2>&1 || useradd --system --gid chub --home-dir "$INSTALL/home" --shell /usr/sbin/nologin --comment "Challenge Hub" chub
mkdir -p "$INSTALL/releases" "$INSTALL/data" "$INSTALL/home" "$INSTALL/logs" "$INSTALL/backups" "$INSTALL/engine"
chown chub:chub "$INSTALL/data" "$INSTALL/home" "$INSTALL/logs" "$INSTALL/backups"
chmod 755 "$INSTALL" "$INSTALL/releases"
chmod 700 "$INSTALL/data"

# stop what runs from the old files (the hub first, then the engine)
if [ "$existing" = 1 ]; then
  say "  stopping the hub and the engine for a moment ..."
  /bin/bash "$INSTALL/current/bin/chub" stop >/dev/null 2>&1 || true
fi

new="$INSTALL/releases/$VERSION"
tmp="$INSTALL/releases/.new-$VERSION-$$"
rm -rf "$tmp"; mkdir "$tmp"
say "  copying program files (about 1-2 GB) ..."
cp -a "$REL/." "$tmp/"
chown -R root:root "$tmp"
chmod -R u+rwX,go+rX,go-w "$tmp"       # the hub user must be able to read everything (e.g. the image tar)
if [ -e "$new" ]; then mv "$new" "$INSTALL/releases/.old-$VERSION-$$"; fi
mv "$tmp" "$new"
# current / previous
old_target=""
[ -L "$INSTALL/current" ] && old_target="$(readlink -f "$INSTALL/current")"
if [ -n "$old_target" ] && [ "$old_target" != "$new" ] && [ -d "$old_target" ]; then
  ln -sfn "$old_target" "$INSTALL/previous.new" && mv -T "$INSTALL/previous.new" "$INSTALL/previous"
fi
ln -sfn "$new" "$INSTALL/current.new" && mv -T "$INSTALL/current.new" "$INSTALL/current"
rm -rf "$INSTALL"/releases/.old-"$VERSION"-* 2>/dev/null || true
# keep only the current and the previous release (O-44)
prev_t="$(readlink -f "$INSTALL/previous" 2>/dev/null || true)"
for d in "$INSTALL"/releases/*/; do
  d="${d%/}"
  [ "$d" = "$new" ] || [ "$d" = "$prev_t" ] || rm -rf "$d"
done
ok "program files are in $new"

ln -sfn "$INSTALL/current/bin/chub" /usr/local/bin/chub
[ -f "$INSTALL/engine.env" ] || printf '# written by install.sh / chub use-crun\nCHUB_RUNTIME=runc\nCHUB_CGROUP_DRIVER=auto\n' > "$INSTALL/engine.env"
if [ -d /etc/logrotate.d ]; then
  cat > /etc/logrotate.d/challenge-hub <<LR
$INSTALL/logs/*.log {
    size 5M
    rotate 5
    compress
    copytruncate
    missingok
    notifempty
}
LR
fi
# services (systemd) -- without systemd `chub start` runs the same programs directly
if [ -d /run/systemd/system ] && command -v systemctl >/dev/null 2>&1 || [ "$ROOTFS" = 1 ]; then
  for u in chub-engine.service challenge-hub.service chub-backup.service chub-backup.timer; do
    install -m 644 "$new/systemd/$u" "/etc/systemd/system/$u"
  done
  if [ "$ROOTFS" = 1 ]; then
    systemctl enable chub-engine.service challenge-hub.service chub-backup.timer >/dev/null 2>&1 || warn "could not enable services at build time"
  else
    systemctl daemon-reload
    systemctl enable chub-engine.service challenge-hub.service chub-backup.timer >/dev/null 2>&1
    # enable alone waits for the next boot: a hub PC that is never restarted would never make its nightly backup (O-40)
    systemctl restart chub-backup.timer >/dev/null 2>&1 || warn "could not start the nightly backup timer"
  fi
  ok "services installed: chub-engine, challenge-hub, nightly backup timer"
else
  warn "systemd was not found: services are not installed. Use 'chub start' after every boot (or add it to your start-up scripts)."
fi

# configuration (first install only; a repair never overwrites what the teacher changed)
runhub() { setpriv --reuid=chub --regid=chub --init-groups env HOME="$INSTALL/home" CHUB_HOME="$INSTALL" PYTHONNOUSERSITE=1 \
             PYTHONPATH="$INSTALL/current/app" "$INSTALL/current/python/bin/python3" -m hub.ops --data "$INSTALL/data" "$@"; }
if [ ! -f "$INSTALL/data/config.toml" ]; then
  runhub config-set engine docker "$INSTALL/current/engine/bin/docker"
  runhub config-set engine host "unix:///run/chub-engine.sock"
  [ "$PORT" = 8090 ] || runhub config-set --json server port "$PORT"
  ok "settings file created"
elif [ "$PORT" != 8090 ]; then
  runhub config-set --json server port "$PORT"
fi
"$PY" - "$INSTALL" "$VERSION" <<'PYEOF'
import json, os, sys, time
root, ver = sys.argv[1:3]
p = f"{root}/state.json"
st = json.load(open(p)) if os.path.exists(p) else {}
prev = os.path.basename(os.path.realpath(f"{root}/previous")) if os.path.islink(f"{root}/previous") else None
st.update({"current": ver, "previous": prev, "installed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
json.dump(st, open(p + ".tmp", "w"), indent=1); os.replace(p + ".tmp", p)
PYEOF
logf "files installed $VERSION"

if [ "$START" = 0 ]; then
  say ""; say "Installed (not started). Start it with:  chub start"; exit 0
fi

step "4. Starting"
chub=/usr/local/bin/chub
"$chub" start >/dev/null || fail "Could not start. Run 'chub logs engine' and 'chub logs hub'. (Files are installed; nothing is lost.)"
ok "engine and hub are running"

step "5. Selftest (can this computer run student code safely?)"
set +e
"$chub" selftest; rc=$?
if [ $rc -ne 0 ]; then
  say ""; say "  The sandbox check failed. Trying the fallback runtime (crun) ..."
  "$chub" use-crun >/dev/null 2>&1; "$chub" selftest; rc=$?
fi
if [ $rc -ne 0 ]; then
  say ""; say "  Trying another cgroup driver ..."
  "$chub" engine-set CHUB_RUNTIME runc >/dev/null 2>&1
  other=cgroupfs; [ -d /run/systemd/system ] || other=systemd
  "$chub" engine-set CHUB_CGROUP_DRIVER "$other" >/dev/null 2>&1; "$chub" selftest; rc=$?
fi
set -e
logf "selftest rc=$rc"

step "Result"
code="$("$chub" setup-code 2>/dev/null | tail -1 || true)"
say ""
if [ $rc -eq 0 ]; then say "  Challenge Hub $VERSION is installed and the sandbox is safe."
else say "  Challenge Hub $VERSION is installed, BUT the sandbox check FAILED: student code will not be run until it passes."
     say "  Read the 'What to do' lines above, then run:  chub selftest"; fi
say ""
say "  Students open one of these addresses in a browser:"
"$chub" status 2>/dev/null | grep 'http://' || true
say ""
say "  First teacher account: open the address, choose 'Set up', and type this setup code:"
say "      $code"
say ""
say "  Daily use:  chub status | chub start | chub stop | chub backup | chub help"
exit $rc
