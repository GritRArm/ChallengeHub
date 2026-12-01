#!/usr/bin/env bash
# wsl_rootfs_test.sh - start the WSL2 root file system (chub-wsl.tar) the way WSL would, without Windows, and prove:
#   * systemd boots, the engine and hub services start by themselves (no install step on the target)
#   * the sandbox image is ALREADY in the engine data folder (preloaded): no `docker load` is needed
#   * selftest passes (limits enforced, sample miner scored) with NO network
# Limits of this test: a Docker container is not WSL2 (different kernel, init and mounts), the engine data folder is
# unpacked without extended attributes (the way a lossy import could do it) and bind-mounted.
# NOT proven: wsl --import itself, the Windows scheduled task, port forwarding, firewall.
#   tests/bundle/wsl_rootfs_test.sh [path/to/chub-wsl.tar]
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; REPO="$(cd "$HERE/../.." && pwd)"
VERSION="$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$REPO/hub/__init__.py")"
TAR="${1:-$REPO/bundle/out/ChallengeHub-$VERSION/windows/chub-wsl.tar}"
[ -f "$TAR" ] || { echo "no $TAR (build with bundle/build.sh)"; exit 1; }
IMG=chub-wsl-test:latest NAME=chub-wsl-test ENG="$REPO/bundle/out/work/wsl-test-engine" FAILED=0
pass() { printf '    PASS %s\n' "$*"; }; bad() { printf '    FAIL %s\n' "$*"; FAILED=$((FAILED + 1)); }
has() { local o; o="$(docker exec "$NAME" bash -lc "$1" 2>&1)"; [[ "$o" == *"$2"* ]]; }
cleanup() { docker rm -f "$NAME" >/dev/null 2>&1; docker rmi "$IMG" >/dev/null 2>&1; rm -rf "$ENG"; }
trap cleanup EXIT; cleanup
echo "==> importing $(du -h "$TAR" | cut -f1) into a throw-away image"
docker import --change 'CMD ["/sbin/init"]' "$TAR" "$IMG" >/dev/null || { echo "import failed"; exit 1; }
# The engine data folder must sit on a real file system (overlay on overlay does not work), so it is unpacked next to
# the container and bind-mounted. It is extracted WITHOUT extended attributes, like a lossy import would do.
echo "==> unpacking the preloaded engine data folder (without xattrs)"
mkdir -p "$ENG" && tar -xf "$TAR" --numeric-owner --no-xattrs -C "$ENG" --strip-components=4 ./opt/challenge-hub/engine || { echo "unpack failed"; exit 1; }
echo "==> boot it (privileged, NO network, systemd as PID 1)"
docker run -d --name "$NAME" --network none --privileged --cgroupns=private --tmpfs /run --tmpfs /run/lock \
  -v "$ENG":/opt/challenge-hub/engine -v /lib/modules:/lib/modules:ro "$IMG" /sbin/init >/dev/null
for _ in $(seq 1 90); do st="$(docker exec "$NAME" systemctl is-system-running 2>/dev/null || true)"; case "$st" in running|degraded) break ;; esac; sleep 1; done
[[ "$st" == running || "$st" == degraded ]] && pass "systemd is $st" || bad "systemd did not boot ($st)"
for _ in $(seq 1 60); do has "systemctl is-active challenge-hub" "active" && break; sleep 1; done
has "systemctl is-active chub-engine challenge-hub" "active" && pass "engine and hub services started by themselves" || bad "services not active"
for _ in $(seq 1 40); do has "/opt/challenge-hub/current/python/bin/python3 -c \"import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8090/api/health').read())\"" "ok" && break; sleep 1; done
has "/opt/challenge-hub/current/python/bin/python3 -c \"import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8090/api/health').read())\"" '"ok":true' && pass "GET /api/health answers" || bad "no health"
has "DOCKER_HOST=unix:///run/chub-engine.sock /opt/challenge-hub/current/engine/bin/docker image inspect chub-sandbox:1 --format '{{.Id}}'" "sha256:" \
  && pass "the sandbox image is already in the engine (preloaded, no docker load)" || bad "image not preloaded"
has "cat /etc/wsl.conf" "systemd=true" && pass "/etc/wsl.conf has systemd=true" || bad "wsl.conf missing"
res="$(docker exec "$NAME" bash -lc "chub selftest --json" 2>/dev/null)"
verdict="$(echo "$res" | python3 -c "
import json,sys
d=json.load(sys.stdin); c={x['name']:x for x in d['checks']}
print('ok' if d['ok'] and 'reloaded' not in c['sandbox_image']['detail'] else 'bad: '+str([k for k,v in c.items() if not v['ok']]) + c['sandbox_image']['detail'])" 2>&1)"
[ "$verdict" = ok ] && pass "selftest passes; the image was not reloaded from the tar" || bad "selftest: $verdict"
has "ls /opt/challenge-hub/data" "config.toml" && pass "first-boot data folder exists (config.toml)" || bad "no config"
echo; [ $FAILED -eq 0 ] && echo "WSL root file system: OK (container simulation only; see header for what is not proven)" || echo "$FAILED check(s) failed"
[ $FAILED -eq 0 ]
