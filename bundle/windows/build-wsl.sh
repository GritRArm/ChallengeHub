#!/usr/bin/env bash
# ONLINE-PREP (dev VPS): build the WSL2 root file system tar "chub-wsl.tar".
#   bundle/windows/build-wsl.sh <linux-release-dir> <output.tar>
# What happens: a Debian slim + systemd image is built; the SAME Linux release as for native Linux is installed into it
# with install.sh --rootfs-build; a throw-away engine loads the sandbox image into /opt/challenge-hub/engine (so
# the first start on Windows needs no image load); the container is exported as a tar.
# Test it without Windows: tests/bundle/wsl_rootfs_test.sh
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; BUNDLE_SRC="$(dirname "$HERE")"
R="$(readlink -f "$1")"; OUT="$2"
. "$BUNDLE_SRC/versions.env"
WORK="$BUNDLE_SRC/out/work/wsl"; rm -rf "$WORK"; mkdir -p "$WORK/engine-data" "$WORK/fake-usb/linux"
NAME=chub-wsl-build
docker rm -f "$NAME" >/dev/null 2>&1 || true

echo "  base image (Debian + systemd)"
docker build -q --build-arg BASE="$WSL_BASE_IMAGE" -t chub-wsl-base:build "$HERE/wsl" >/dev/null
cp "$BUNDLE_SRC/linux/install.sh" "$BUNDLE_SRC/linux/preflight.py" "$WORK/fake-usb/linux/"
cp "$BUNDLE_SRC/lib/cgroup-nest.sh" "$WORK/cgroup-nest.sh"

echo "  installing the release inside it and preloading the sandbox image"
docker run --name "$NAME" --privileged --network none \
  -v "$R":/usb/linux/release:ro -v "$WORK/fake-usb/linux/install.sh":/usb/linux/install.sh:ro \
  -v "$WORK/fake-usb/linux/preflight.py":/usb/linux/preflight.py:ro -v "$WORK/cgroup-nest.sh":/cgroup-nest.sh:ro \
  -v "$WORK/engine-data":/opt/challenge-hub/engine \
  chub-wsl-base:build bash -ec '
    bash /usb/linux/install.sh --rootfs-build --skip-manifest
    . /cgroup-nest.sh
    # a throw-away engine on the preloaded data folder (cgroupfs driver; no systemd is running in this build container)
    CHUB_CGROUP_DRIVER=cgroupfs /opt/challenge-hub/current/bin/chub-engine-run >/tmp/engine.log 2>&1 &
    EP=$!
    for i in $(seq 1 60); do [ -S /run/chub-engine.sock ] && break; sleep 1; done
    D="/opt/challenge-hub/current/engine/bin/docker -H unix:///run/chub-engine.sock"
    $D load -i /opt/challenge-hub/current/images/chub-sandbox-1.tar
    $D image inspect --format "preloaded: {{.Id}}" chub-sandbox:1
    $D run --rm --network none --entrypoint python chub-sandbox:1 -c "import numpy, cv2, onnxruntime; print(\"image runs\")"
    kill -TERM $EP; wait $EP || true
    sleep 2; sync
    rm -rf /opt/challenge-hub/data/hub.lock /tmp/* /run/chub* 2>/dev/null || true
    # a clean first boot: no logs, no state of the build
    rm -rf /opt/challenge-hub/logs/* /opt/challenge-hub/install.log
  '
echo "  exporting the file system"
rm -f "$OUT"
mkdir -p "$WORK/rootfs"
docker export "$NAME" | tar -x --numeric-owner --xattrs --xattrs-include='*' -C "$WORK/rootfs"
docker rm -f "$NAME" >/dev/null
# the preloaded engine folder was a bind mount, so docker export does not contain it: put it in place.
# (Re-tarred from scratch in PAX format: appending to the export would fail on the very long overlay paths.)
rm -rf "$WORK/rootfs/opt/challenge-hub/engine"
mv "$WORK/engine-data" "$WORK/rootfs/opt/challenge-hub/engine"
rm -f "$WORK/rootfs/.dockerenv"
tar --format=pax --numeric-owner --xattrs --xattrs-include='*' --sparse -C "$WORK/rootfs" -cf "$OUT.tmp" .
mv "$OUT.tmp" "$OUT"
rm -rf "$WORK"
echo "  $OUT: $(du -h "$OUT" | cut -f1)"
