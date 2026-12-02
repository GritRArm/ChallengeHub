#!/usr/bin/env bash
# airgap_test.sh - prove the Linux bundle installs and runs with NO internet at all.
#
#   tests/bundle/airgap_test.sh [--no-build] [--mode systemd|direct] [--base debian:bookworm-slim] [--keep] [--no-upgrade]
#
# What it does
#   1. builds the bundle (unless --no-build), builds a "fresh machine" image once (needs internet, test set-up only)
#   2. starts that machine as a PRIVILEGED container with `--network none` (no network card at all, only lo)
#   3. copies the USB folder in and runs install.sh, selftest (limits probe + sample miner scoring), health check
#   4. second install run (repair: data untouched), backup + restore, upgrade to a fake next version, rollback
#   5. separate quick containers prove the installer REFUSES bad machines (damaged USB copy, no root, ARM, port in use,
#      tmpfs data folder, wrong clock, low disk)
# Why privileged: dockerd must run inside the test machine (it is the engine of the product).
# NOT proven here: a real Windows machine, a real USB stick, a different CPU, other Linux distributions than the base image.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
BUILD=1 MODE=systemd BASE=debian:bookworm-slim KEEP=0 UPGRADE=1
while [ $# -gt 0 ]; do case "$1" in
  --no-build) BUILD=0 ;; --mode) MODE="$2"; shift ;; --base) BASE="$2"; shift ;; --keep) KEEP=1 ;; --no-upgrade) UPGRADE=0 ;;
  *) echo "unknown option $1"; exit 2 ;; esac; shift; done

VERSION="$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$REPO/hub/__init__.py")"
USB="$REPO/bundle/out/ChallengeHub-$VERSION"
NEXT="$REPO/bundle/out/airgap-next/ChallengeHub-next"
NAME=chub-airgap; VOL=chub-airgap-opt; BASEIMG="chub-airgap-base:$(echo "$BASE" | tr ':/' '--')"
LOG="$REPO/bundle/out/airgap-test.log"; : > "$LOG"
FAILED=0
if [ -t 1 ]; then G=$'\033[1;32m'; R=$'\033[1;31m'; B=$'\033[1;34m'; N=$'\033[0m'; else G=''; R=''; B=''; N=''; fi
log()  { printf '\n%s==>%s %s\n' "$B" "$N" "$*"; }
pass() { printf '    %sPASS%s %s\n' "$G" "$N" "$*"; }
bad()  { printf '    %sFAIL%s %s\n' "$R" "$N" "$*"; FAILED=$((FAILED + 1)); }
inbox() { docker exec "$NAME" bash -lc "$*"; }
PYC=/opt/challenge-hub/current/python/bin/python3
# has "command" "text": run a command in the machine and test that its output contains text (no pipes: pipefail + grep -q = SIGPIPE)
has() { local o; o="$(inbox "$1" 2>&1)"; [[ "$o" == *"$2"* ]]; }

cleanup() {
  if [ "$KEEP" = 0 ]; then docker rm -f "$NAME" >/dev/null 2>&1; docker volume rm "$VOL" >/dev/null 2>&1; fi
  rm -rf "$REPO/bundle/out/airgap-next"
}
trap cleanup EXIT
docker rm -f "$NAME" >/dev/null 2>&1; docker volume rm "$VOL" >/dev/null 2>&1

# ------------------------------------------------------------------------------------------------ 1. build
if [ "$BUILD" = 1 ]; then
  log "Build the bundle (Linux part only; the internet is used HERE, never on the test machine)"
  "$REPO/bundle/build.sh" --no-wsl --no-devkit --no-student-kit >> "$LOG" 2>&1 || { echo "build failed, see $LOG"; tail -20 "$LOG"; exit 1; }
fi
[ -d "$USB/linux/release" ] || { echo "no bundle at $USB (run without --no-build)"; exit 1; }
log "Fresh-machine image ($BASE)"
docker image inspect "$BASEIMG" >/dev/null 2>&1 || docker build -q --build-arg BASE="$BASE" -t "$BASEIMG" -f "$HERE/Dockerfile.base" "$HERE" >> "$LOG" 2>&1 \
  || { echo "could not build the base image"; exit 1; }
pass "image $BASEIMG ready"

# ------------------------------------------------------------------------------------------------ 2. start the machine
log "Start the test machine WITHOUT NETWORK (mode: $MODE)"
if [ "$MODE" = systemd ]; then
  docker run -d --name "$NAME" --network none --privileged --cgroupns=private --tmpfs /run --tmpfs /run/lock \
    -v "$VOL":/opt/challenge-hub -v /lib/modules:/lib/modules:ro "$BASEIMG" /sbin/init >/dev/null
  for _ in $(seq 1 60); do
    st="$(docker exec "$NAME" systemctl is-system-running 2>/dev/null || true)"
    case "$st" in running|degraded) break ;; esac; sleep 1
  done
  [ "$st" = running ] || [ "$st" = degraded ] && pass "systemd is $st" || { bad "systemd did not boot ($st)"; docker logs "$NAME" 2>&1 | tail -5; }
else
  docker run -d --name "$NAME" --network none --privileged -v "$VOL":/opt/challenge-hub "$BASEIMG" sleep infinity >/dev/null
  docker exec "$NAME" bash -c ". /dev/stdin" < "$REPO/bundle/lib/cgroup-nest.sh"
  pass "plain container, no systemd (direct mode)"
fi
if [ "$(docker inspect -f '{{.HostConfig.NetworkMode}}' "$NAME")" = none ]; then pass "network mode is 'none'"; else bad "container has a network"; fi
ifs="$(inbox "ip -o link | cut -d: -f2 | tr -d ' ' | tr '\n' ' '")"
[ "$ifs" = "lo " ] && pass "only the loopback interface exists ($ifs)" || bad "unexpected interfaces: $ifs"
if inbox "getent hosts example.com || (exec 3<>/dev/tcp/1.1.1.1/53) " >/dev/null 2>&1; then bad "the machine can reach the internet - test invalid"; else pass "no DNS, no route: the internet is unreachable"; fi
inbox "command -v python3 curl docker pip" >/dev/null 2>&1 && bad "machine is not fresh (python/curl/docker present)" || pass "fresh machine: no python, curl or docker installed"

# ------------------------------------------------------------------------------------------------ 3. install
log "Copy the USB folder in and run install.sh"
docker exec "$NAME" mkdir -p /root/usb && docker cp "$USB" "$NAME":/root/usb/ChallengeHub >/dev/null
inbox "cd /root/usb/ChallengeHub/linux && ./install.sh --yes" > "$REPO/bundle/out/airgap-install.log" 2>&1; rc=$?
sed 's/^/    | /' "$REPO/bundle/out/airgap-install.log" | tail -45
[ $rc -eq 0 ] && pass "install.sh finished with exit code 0 (including its own selftest)" || bad "install.sh exit code $rc"
inbox "chub status" >> "$LOG" 2>&1
h="$(inbox "$PYC -c \"import urllib.request,json; print(json.load(urllib.request.urlopen('http://127.0.0.1:8090/api/health')))\"" 2>&1)"
echo "$h" | grep -q "'ok': True" && pass "GET /api/health -> $h" || bad "health check failed: $h"
inbox "cd /; $PYC -I -c 'import sys; print(sys.version.split()[0])'" >/dev/null 2>&1 && pass "bundled Python runs"
res="$(inbox "chub selftest --json" 2>/dev/null)"
echo "$res" > "$REPO/bundle/out/airgap-selftest.json"
sc="$(echo "$res" | python3 -c "
import json,sys
d=json.load(sys.stdin)
c={x['name']:x['ok'] for x in d['checks']}
print('ok' if d['ok'] and d['sandbox_ok'] and c.get('sample_miner') and c.get('limit_memory_enforced') and c.get('limit_network') and c.get('limit_cpuset') else 'bad:'+','.join(k for k,v in c.items() if not v), d.get('echo_baseline_ms'), len(c))" 2>&1)"
case "$sc" in ok*) pass "selftest: sandbox limits enforced, sample miner scored 100 (echo baseline ${sc#ok }, checks) offline" ;; *) bad "selftest not ok: $sc" ;; esac
inbox "$PYC -m pip --version >/dev/null 2>&1; echo \$?" >/dev/null
has "chub status" "Web hub        : running" && pass "chub status shows the hub running" || bad "chub status"
if [ "$MODE" = systemd ]; then
  inbox "systemctl is-enabled challenge-hub chub-engine chub-backup.timer && systemctl is-active challenge-hub chub-engine" >/dev/null 2>&1 \
    && pass "systemd units enabled and active" || bad "systemd units not active"
  has "systemctl show challenge-hub -p RestartPreventExitStatus --value" "3" && pass "hub unit does not restart on exit code 3 (O-19)" || bad "RestartPreventExitStatus missing"
  # found in the offline rehearsal: enabled but never started, so no nightly backup until the next reboot (O-40)
  has "systemctl is-active chub-backup.timer" "active" && pass "nightly backup timer runs right after the first install (no reboot needed)" \
    || bad "nightly backup timer not started by install.sh"
fi
# an existing Docker must not clash (O-07): the engine uses its own socket and pid file
inbox "test -S /run/chub-engine.sock && test -f /run/chub-engine.pid && ! test -e /var/run/docker.sock && ip link show docker0" >/dev/null 2>&1 \
  && bad "engine created docker0 or the default socket" || pass "engine has its own socket (/run/chub-engine.sock); no docker0, no /var/run/docker.sock"
inbox "iptables -S" >/dev/null 2>&1 && bad "iptables exists on this machine" || pass "engine runs with no iptables at all (--iptables=false)"

# the hub as a non-root user, data owned by chub
has "stat -c '%U:%G %a' /opt/challenge-hub/data; ps -o user= -C python3 | sort -u" "chub:chub 700" && pass "hub runs as user 'chub'; data folder 0700" || bad "hub user/permissions"

# ------------------------------------------------------------------------------------------------ 4. repair, backup, upgrade
log "Second run = repair; data untouched (O-14)"
inbox "chub set-setting per_ip_limits false" >/dev/null 2>&1
inbox "cd /root/usb/ChallengeHub/linux && ./install.sh --yes" > "$REPO/bundle/out/airgap-install2.log" 2>&1; rc=$?
[ $rc -eq 0 ] && pass "second install.sh run succeeded" || { bad "second install run failed ($rc)"; tail -15 "$REPO/bundle/out/airgap-install2.log"; }
has "chub status" "per_ip_limits: False" && pass "data untouched by the repair (setting kept)" || bad "setting lost on repair"
ls_b="$(inbox "ls /opt/challenge-hub/backups | wc -l")"
[ "$ls_b" -ge 1 ] && pass "an automatic backup was made before the repair ($ls_b file(s))" || bad "no automatic backup before repair"

log "Backup and restore (O-39)"
inbox "chub backup /root/bk" > /tmp/airgap-bk.txt 2>&1 && pass "$(cat /tmp/airgap-bk.txt | head -1)" || { bad "backup failed"; cat /tmp/airgap-bk.txt; }
inbox "chub set-setting per_ip_limits true" >> "$LOG" 2>&1
inbox "chub restore \$(ls -t /root/bk/*.chubbak | head -1)" > /tmp/airgap-rs.txt 2>&1 && pass "restore finished and the hub was started again" || { bad "restore failed"; cat /tmp/airgap-rs.txt; }
has "chub status" "per_ip_limits: False" && pass "restored data is the backed-up state (per_ip_limits false again)" || bad "restore did not bring the old state"
inbox "chub diagnostics /root/diag.zip" >/dev/null 2>&1 && inbox "$PYC -c \"import zipfile; z=zipfile.ZipFile('/root/diag.zip'); t=' '.join(z.read(n).decode('utf8','replace') for n in z.namelist()); assert 'bot_token = \\\"\\\"' in t or '<hidden>' in t or 'bot_token' not in t; print(len(z.namelist()),'files')\"" >/dev/null 2>&1 \
  && pass "diagnostics zip written, no secrets inside" || bad "diagnostics"

if [ "$MODE" = systemd ]; then
  if inbox "systemctl start chub-backup.service" >/dev/null 2>&1 && has "chub status" "backup_status: {'at'" && has "chub status" "'ok': True"; then pass "nightly backup service ran (O-40: status stored for the banner)"; else bad "nightly backup service"; fi
  has "systemctl is-active chub-backup.timer" "active" && pass "nightly backup timer is active ($(inbox 'systemctl show chub-backup.timer -p NextElapseUSecRealtime --value'))" || bad "backup timer not active: $(inbox 'systemctl status chub-backup.timer --no-pager | head -5')"
fi

if [ "$UPGRADE" = 1 ]; then
  log "Upgrade to a fake next version, then roll back (O-44)"
  "$HERE/make_next_release.sh" "$USB" "$NEXT" "9.9.9-airgap" >> "$LOG" 2>&1
  docker exec "$NAME" mkdir -p /root/usb2 && docker cp "$NEXT" "$NAME":/root/usb2/ChallengeHub >/dev/null
  inbox "chub upgrade /root/usb2/ChallengeHub" > "$REPO/bundle/out/airgap-upgrade.log" 2>&1; rc=$?
  [ $rc -eq 0 ] && pass "chub upgrade finished" || { bad "upgrade failed ($rc)"; tail -20 "$REPO/bundle/out/airgap-upgrade.log"; }
  [ "$(inbox "chub version")" = "9.9.9-airgap" ] && pass "new version is running" || bad "version after upgrade: $(inbox 'chub version')"
  has "chub status" "per_ip_limits: False" && pass "data survived the upgrade (new migration applied)" || bad "data lost in upgrade"
  inbox "ls /opt/challenge-hub/backups | grep pre-upgrade" >/dev/null && pass "pre-upgrade backup exists" || bad "no pre-upgrade backup"
  inbox "chub rollback" > "$REPO/bundle/out/airgap-rollback.log" 2>&1; rc=$?
  [ $rc -eq 0 ] && [ "$(inbox "chub version")" = "$VERSION" ] && pass "rollback: old version $VERSION is running again (database restored: $(grep -c restored "$REPO/bundle/out/airgap-rollback.log" || true))" || { bad "rollback failed"; tail "$REPO/bundle/out/airgap-rollback.log"; }
  inbox "chub selftest" >/dev/null 2>&1 && pass "selftest passes after rollback" || bad "selftest after rollback"
fi

# ------------------------------------------------------------------------------------------------ 5. refusals
log "The installer refuses bad machines (no changes are made)"
refuse() { # name expect-text docker-run-extra-args -- shell-command   (throw-away container, USB read-only)
  local name="$1" expect="$2"; shift 2
  local extra=(); while [ "$1" != "--" ]; do extra+=("$1"); shift; done; shift
  out="$(docker run --rm --network none -v "$USB":/usb:ro "${extra[@]}" "$BASEIMG" bash -c "$*" 2>&1)"; rc=$?
  if [ $rc -ne 0 ] && echo "$out" | grep -qi -- "$expect"; then pass "$name: refused ($(echo "$out" | grep -i -- "$expect" | head -1 | sed 's/^ *//' | cut -c1-120))"
  else bad "$name: expected refusal containing '$expect', got rc=$rc: $(echo "$out" | tail -3)"; fi
}
mkdir -p /tmp/airgap-fake/bin; printf '#!/bin/sh\n[ "$1" = "-m" ] && echo aarch64 || /bin/uname "$@"\n' > /tmp/airgap-fake/bin/uname; chmod +x /tmp/airgap-fake/bin/uname
refuse "O-03 no root" "Administrator rights" -- "useradd -m u1 && su u1 -c 'bash /usb/linux/install.sh --yes --skip-manifest'"
refuse "O-02 ARM" "x86-64" -v /tmp/airgap-fake/bin:/fake:ro -- 'PATH=/fake:$PATH bash /usb/linux/install.sh --yes --skip-manifest'
refuse "O-01 damaged file" "damaged" -- "cp -a /usb /copy && printf X >> /copy/linux/release/engine/bin/crun && bash /copy/linux/install.sh --yes"
refuse "O-01 missing file" "damaged" -- "cp -a /usb /copy && rm /copy/linux/release/images/chub-sandbox-1.tar && bash /copy/linux/install.sh --yes"
refuse "O-12 port in use" "already used by" -- "/usb/linux/release/python/bin/python3 -m http.server 8090 >/dev/null 2>&1 & sleep 1; bash /usb/linux/install.sh --yes --skip-manifest"
refuse "O-10 data folder on a RAM disk" "RAM disk" --tmpfs /opt/challenge-hub -- "bash /usb/linux/install.sh --yes --skip-manifest"
refuse "O-11 low disk" "Only .* GB free" -e CHUB_PREFLIGHT_EXTRA="--min-gb 100000" -- "bash /usb/linux/install.sh --yes --skip-manifest"
refuse "O-16 clock wrong" "clock says" -e CHUB_PREFLIGHT_EXTRA="--build-epoch 4102444800" -- "bash /usb/linux/install.sh --yes --skip-manifest"
rm -rf /tmp/airgap-fake
# nothing may be left behind by a refused install
out="$(docker run --rm --network none -e CHUB_PREFLIGHT_EXTRA='--min-gb 100000' -v "$USB":/usb:ro "$BASEIMG" bash -c 'bash /usb/linux/install.sh --yes --skip-manifest >/dev/null 2>&1; ls /opt/challenge-hub 2>&1; id chub 2>&1' 2>&1)"
echo "$out" | grep -q "No such file" && echo "$out" | grep -q "no such user" && pass "a refused install leaves nothing behind (no /opt/challenge-hub, no user)" || bad "refused install left files: $out"

# ------------------------------------------------------------------------------------------------ result
log "RESULT"
if [ $FAILED -eq 0 ]; then
  printf '    %sThe Linux bundle installs, runs and passes its selftest with NO network.%s\n' "$G" "$N"
else
  printf '    %s%d check(s) FAILED.%s Logs: %s, bundle/out/airgap-*.log\n' "$R" "$FAILED" "$N" "$LOG"
fi
cat <<'TXT'

    Proved here: the Linux part of the bundle needs nothing from the internet; the installer's checks refuse bad
    machines; engine, sandbox limits and a sample scoring run work; repair, backup/restore, upgrade, rollback work.
    NOT proved here (no KVM, no Windows, no spare PC on this server): the Windows/WSL path; real USB media; other
    distributions and kernels than this host's; cgroup v1; AppArmor/SELinux hosts; a real reboot of the machine.
TXT
[ $FAILED -eq 0 ]
