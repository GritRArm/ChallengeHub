#!/usr/bin/env bash
# Build the sandbox image and save it as a tar for the offline bundle.
# Usage: sandbox_image/build.sh [output.tar]     (default: bundle/out/chub-sandbox-1.tar)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(dirname "$here")"
tag="${CHUB_SANDBOX_TAG:-chub-sandbox:1}"
out="${1:-$root/bundle/out/chub-sandbox-1.tar}"
docker build --pull=false -t "$tag" "$here"
mkdir -p "$(dirname "$out")"
docker save -o "$out" "$tag"
echo "image id : $(docker image inspect --format '{{.Id}}' "$tag")"
echo "saved    : $out ($(du -h "$out" | cut -f1))"
echo "load with: docker load -i $out"
