#!/usr/bin/env bash
# lan.sh - a school LAN with NO internet, for the offline rehearsal (tests/rehearsal/README.md).
#
#   tests/rehearsal/lan.sh up      network 192.168.45.0/24 (internal: no route out), Gogs 0.14.4 at .220:3000,
#                                  a fresh "hub PC" at .10 installed ONLY from the USB folder (bundle/out/ChallengeHub-*)
#   tests/rehearsal/lan.sh check   prove: no internet from the hub PC or Gogs; hub and Gogs reach each other
#   tests/rehearsal/lan.sh down    remove everything (containers, volume, network, Gogs data)
#
# The dev machine (this host) reaches both addresses directly, like a classroom PC on the same LAN; the browsers it
# runs are fenced to these two hosts by the rehearsal script (any other request = failure).
# Secrets (Gogs admin password) are generated into $STATE/secrets.env (0600), never into git.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; REPO="$(cd "$HERE/../.." && pwd)"
NET=chub-lan; SUBNET=192.168.45.0/24; HUB_IP=192.168.45.10; GOGS_IP=192.168.45.220
HUB=chub-lan-hub; GOGS=chub-lan-gogs; VOL=chub-lan-opt
STATE="${CHUB_REHEARSAL_STATE:-/var/tmp/chub-rehearsal}"
BASEIMG="chub-airgap-base:debian-bookworm-slim"
VERSION="$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$REPO/hub/__init__.py")"
USB="$REPO/bundle/out/ChallengeHub-$VERSION"
CPUS="${CHUB_REHEARSAL_CPUS:-6}"          # the dev machine runs other work: the hub PC gets at most this many cores
say() { printf '\n==> %s\n' "$*"; }
die() { echo "FAIL: $*" >&2; exit 1; }
inhub() { docker exec "$HUB" bash -lc "$*"; }
PYC=/opt/challenge-hub/current/python/bin/python3

up() {
  [ -d "$USB/linux" ] || die "no USB folder at $USB (run bundle/build.sh --no-wsl --no-devkit --no-student-kit)"
  docker image inspect "$BASEIMG" >/dev/null 2>&1 || die "base image $BASEIMG missing (tests/bundle/airgap_test.sh builds it)"
  mkdir -p "$STATE" && chmod 700 "$STATE"
  if [ ! -f "$STATE/secrets.env" ]; then
    umask 077; printf 'GOGS_ADMIN=gogsadmin\nGOGS_ADMIN_PW=%s\n' "Lan-$(head -c 12 /dev/urandom | od -An -tx1 | tr -d ' \n')" > "$STATE/secrets.env"
  fi
  . "$STATE/secrets.env"

  say "Network $SUBNET (internal: no gateway to the internet)"
  docker network inspect "$NET" >/dev/null 2>&1 || docker network create --internal --subnet "$SUBNET" "$NET" >/dev/null || die "network"

  say "Gogs 0.14.4 at http://$GOGS_IP:3000"
  if ! docker inspect "$GOGS" >/dev/null 2>&1; then
    mkdir -p "$STATE/gogs/gogs/conf"
    cat > "$STATE/gogs/gogs/conf/app.ini" <<EOF
BRAND_NAME = Gogs
RUN_USER   = git
RUN_MODE   = prod
[database]
TYPE = sqlite3
PATH = /data/gogs/data/gogs.db
[repository]
ROOT = /data/git/gogs-repositories
DEFAULT_BRANCH = master
[server]
DOMAIN       = $GOGS_IP
HTTP_PORT    = 3000
EXTERNAL_URL = http://$GOGS_IP:3000/
DISABLE_SSH  = true
OFFLINE_MODE = true
[security]
INSTALL_LOCK = true
SECRET_KEY   = $(head -c 16 /dev/urandom | od -An -tx1 | tr -d ' \n')
[service]
DISABLE_REGISTRATION = true
[log]
MODE = console
LEVEL = Warn
EOF
    chown -R 1000:1000 "$STATE/gogs"; chmod 777 "$STATE/gogs"
    docker run -d --name "$GOGS" --network "$NET" --ip "$GOGS_IP" --cpus 2 -v "$STATE/gogs:/data" gogs/gogs:0.14.4 >/dev/null || die "gogs run"
    for _ in $(seq 1 90); do curl -s -m 2 -o /dev/null "http://$GOGS_IP:3000/" && break; sleep 1; done
    docker exec -u git "$GOGS" /app/gogs/gogs admin create-user --name "$GOGS_ADMIN" --password "$GOGS_ADMIN_PW" \
      --email "$GOGS_ADMIN@school.lan" --admin --config /data/gogs/conf/app.ini >/dev/null || die "gogs admin"
  fi
  curl -s -m 3 -o /dev/null -w '    Gogs answers: HTTP %{http_code}\n' "http://$GOGS_IP:3000/"

  say "Hub PC at $HUB_IP (fresh machine, systemd, $CPUS cores)"
  if ! docker inspect "$HUB" >/dev/null 2>&1; then
    docker run -d --name "$HUB" --hostname hub-pc --network "$NET" --ip "$HUB_IP" --cpus "$CPUS" --memory 12g \
      --privileged --cgroupns=private --tmpfs /run --tmpfs /run/lock -v "$VOL":/opt/challenge-hub \
      -v /lib/modules:/lib/modules:ro "$BASEIMG" /sbin/init >/dev/null || die "hub run"
    for _ in $(seq 1 60); do st="$(docker exec "$HUB" systemctl is-system-running 2>/dev/null || true)"
      case "$st" in running|degraded) break ;; esac; sleep 1; done
    inhub "command -v python3 curl docker" >/dev/null 2>&1 && die "hub PC is not fresh"
    say "Copy the USB folder and install (the hub PC has no internet)"
    docker exec "$HUB" mkdir -p /root/usb && docker cp "$USB" "$HUB":/root/usb/ChallengeHub >/dev/null
    inhub "cd /root/usb/ChallengeHub/linux && ./install.sh --yes" > "$STATE/install.log" 2>&1 || { tail -30 "$STATE/install.log"; die "install.sh"; }
    tail -6 "$STATE/install.log" | sed 's/^/    | /'
  fi
  check
  say "Ready.  Hub: http://$HUB_IP:8090   Gogs: http://$GOGS_IP:3000   (state: $STATE)"
}

check() {
  say "Offline proof"
  local ifs; ifs="$(inhub "ip -o -4 addr show | awk '{print \$2, \$4}' | tr '\n' ';'")"
  echo "    hub PC interfaces: $ifs"
  inhub "ip route | grep -q default" && die "hub PC has a default route" || echo "    PASS hub PC: no default route"
  inhub "$PYC -c \"import socket; socket.create_connection(('1.1.1.1', 53), timeout=3)\"" >/dev/null 2>&1 \
    && die "hub PC reached the internet" || echo "    PASS hub PC: internet unreachable (1.1.1.1:53)"
  inhub "getent hosts github.com" >/dev/null 2>&1 && die "hub PC resolves github.com" || echo "    PASS hub PC: no DNS for github.com"
  docker exec "$GOGS" sh -c "nc -z -w 3 1.1.1.1 53" >/dev/null 2>&1 && die "Gogs reached the internet" || echo "    PASS Gogs: internet unreachable"
  inhub "$PYC -c \"import urllib.request; print(urllib.request.urlopen('http://$GOGS_IP:3000/api/v1/users/nobody', timeout=5).status)\"" >/dev/null 2>&1; \
  inhub "$PYC -c \"
import urllib.request, urllib.error
try: urllib.request.urlopen('http://$GOGS_IP:3000/api/v1/users/nobody', timeout=5)
except urllib.error.HTTPError as e: print(e.code)\"" | grep -q 404 && echo "    PASS hub PC -> Gogs over the LAN" || die "hub PC cannot reach Gogs"
  curl -s -m 5 "http://$HUB_IP:8090/api/health" | grep -q '"ok":true' && echo "    PASS dev machine (classroom) -> hub at http://$HUB_IP:8090" || die "hub not answering"
}

down() {
  docker rm -f "$HUB" "$GOGS" >/dev/null 2>&1
  docker volume rm "$VOL" >/dev/null 2>&1
  docker network rm "$NET" >/dev/null 2>&1
  [ -n "$STATE" ] && [ "$STATE" != "/" ] && rm -rf "$STATE"
  echo "LAN removed."
}

case "${1:-}" in up) up ;; check) check ;; down) down ;; *) echo "usage: $0 up|check|down"; exit 2 ;; esac
