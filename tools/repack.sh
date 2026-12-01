#!/usr/bin/env bash
# repack.sh - make a NEW USB folder from an OLD one plus your changed code. NO internet needed.
#
#   tools/repack.sh /path/to/ChallengeHub-OLD  /path/to/ChallengeHub-NEW
#
# It keeps the old folder's big parts (Python, packages, engine, sandbox image) and replaces only the app code
# (hub/, static/, docs/, sandbox_image/, student_kit/) with the files of THIS working copy. The new version number is
# the one in hub/__init__.py: change it there first (for example 0.1.1), run `tools/dev.sh ui` if you changed web/src.
# Then on the school machine:  sudo chub upgrade /path/to/ChallengeHub-NEW     (a backup is made first)
# Limits: new Python packages or a new sandbox image need the full bundle/build.sh (internet), not this script.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OLD="${1:?old USB folder}"; NEW="${2:?new USB folder}"
[ -d "$OLD/linux/release" ] || { echo "$OLD is not a Challenge Hub USB folder" >&2; exit 1; }
[ ! -e "$NEW" ] || { echo "$NEW exists already; choose a new name" >&2; exit 1; }
VER="$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$ROOT/hub/__init__.py")"
OLDVER="$(sed -n 's/^VERSION=//p' "$OLD/linux/release/VERSION")"
[ "$VER" != "$OLDVER" ] || { echo "hub/__init__.py still says version $VER. Change the version first." >&2; exit 1; }
[ -f "$ROOT/static/index.html" ] || { echo "the web page is not built: run tools/dev.sh ui" >&2; exit 1; }
mkdir -p "$NEW/linux"
echo "linking the unchanged parts ..."
cp -al "$OLD/linux/." "$NEW/linux/" 2>/dev/null || { echo "(hard links not possible here, copying: about 1 GB)"; rm -rf "$NEW/linux"; mkdir -p "$NEW/linux"; cp -a "$OLD/linux/." "$NEW/linux/"; }
r="$NEW/linux/release"
chmod -R u+w "$r/app" 2>/dev/null || true
rm -rf "$r/app"; mkdir -p "$r/app"
for d in hub static sandbox_image docs student_kit; do
  mkdir -p "$r/app/$d"
  tar -C "$ROOT/$d" --exclude='__pycache__' --exclude='*.pyc' -cf - . | tar -C "$r/app/$d" -xf -
done
cp "$ROOT/pyproject.toml" "$r/app/"
rm -f "$r/VERSION"
sed -e "s/^VERSION=.*/VERSION=$VER/" -e "s/^BUILD_EPOCH=.*/BUILD_EPOCH=$(date +%s)/" -e "s/^BUILD_DATE=.*/BUILD_DATE=$(date -u +%F)/" \
    "$OLD/linux/release/VERSION" > "$r/VERSION"
cp "$OLD/START-HERE.txt" "$NEW/" 2>/dev/null || true
( cd "$NEW" && find linux -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > MANIFEST.sha256 )
echo "New folder: $NEW  (version $VER, was $OLDVER). Only the Linux part is included (it also upgrades Windows/WSL: see docs/offline-install.md)."
