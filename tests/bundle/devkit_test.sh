#!/usr/bin/env bash
# devkit_test.sh - prove the offline dev kit works with NO network: unpack it on a fresh machine, run the tests,
# rebuild the web UI, start the hub in dev mode, and make a new USB folder with tools/repack.sh.
#   tests/bundle/devkit_test.sh [--base debian:bookworm-slim]
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; REPO="$(cd "$HERE/../.." && pwd)"
BASE=debian:bookworm-slim; [ "${1:-}" = --base ] && BASE="$2"
VERSION="$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$REPO/hub/__init__.py")"
USB="$REPO/bundle/out/ChallengeHub-$VERSION"
BASEIMG="chub-airgap-base:$(echo "$BASE" | tr ':/' '--')"
[ -d "$USB/devkit" ] || { echo "no devkit in $USB (run bundle/build.sh)"; exit 1; }
docker image inspect "$BASEIMG" >/dev/null 2>&1 || docker build -q --build-arg BASE="$BASE" -t "$BASEIMG" -f "$HERE/Dockerfile.base" "$HERE" >/dev/null
echo "==> fresh machine, NO network: unpack the devkit, test, build the UI, serve, repack"
docker run --rm --network none -v "$USB":/usb:ro "$BASEIMG" bash -c '
set -e
ip -o link | grep -vq "lo:" && { echo "network present!"; exit 9; } || echo "    PASS no network card"
/usb/devkit/setup.sh /work/dev >/tmp/setup.log 2>&1 && echo "    PASS setup.sh unpacked source, node, packages ($(du -sh /work/dev | cut -f1))" || { tail /tmp/setup.log; exit 1; }
cd /work/dev
tools/dev.sh setup-check | sed "s/^/    /"
tools/dev.sh test tests/unit tests/bundle 2>&1 | tail -3 | sed "s/^/    /"
rm -rf static/app; tools/dev.sh ui >/tmp/ui.log 2>&1 && test -f static/index.html && ls static/app/assets | head -2 | sed "s/^/    UI built: /" && echo "    PASS npm run build works offline" || { tail -20 /tmp/ui.log; exit 1; }
(tools/dev.sh serve 8099 >/tmp/serve.log 2>&1 &) ; for i in $(seq 1 30); do .venv/bin/python -c "import urllib.request,sys; sys.exit(0 if b\"ok\" in urllib.request.urlopen(\"http://127.0.0.1:8099/api/health\").read() else 1)" 2>/dev/null && break; sleep 1; done
.venv/bin/python -c "import urllib.request; print(\"    PASS dev server:\", urllib.request.urlopen(\"http://127.0.0.1:8099/api/health\").read().decode())"
# repack: new version -> new USB folder, manifest must verify
sed -i "s/^VERSION = .*/VERSION = \"0.1.1-test\"/" hub/__init__.py
tools/repack.sh /usb /work/new >/tmp/repack.log 2>&1; tail -2 /tmp/repack.log | sed "s/^/    /"
cd /work/new && sha256sum --check --quiet MANIFEST.sha256 && echo "    PASS repacked folder: MANIFEST verifies ($(grep -c . MANIFEST.sha256) files)"
grep -q "VERSION=0.1.1-test" /work/new/linux/release/VERSION && echo "    PASS new version in the repacked folder"
'; rc=$?
[ $rc -eq 0 ] && echo "DEVKIT: OK (no network was used)" || echo "DEVKIT: FAILED (rc=$rc)"
exit $rc
