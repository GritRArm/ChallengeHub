#!/usr/bin/env bash
# ONLINE-PREP: builds <usb>/devkit  (called by build.sh).  Usage: build-devkit.sh DEST WORK
# The devkit lets the teacher change code with NO internet: project source, Node.js, the UI packages, Python
# packages (wheels) and a portable Python. Playwright (browser UI tests) is NOT included: its browsers are ~600 MB.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; REPO="$(dirname "$HERE")"
DEST="$1"; WORK="$2"; CACHE="$HERE/out/cache"
. "$HERE/versions.env"
rm -rf "$DEST"; mkdir -p "$DEST"/{source,node,python,wheels}

echo "  project source"
tar -C "$REPO" --exclude='./.venv' --exclude='./.tools' --exclude='./.git' --exclude='./data' --exclude='./data-dev' \
    --exclude='./bundle/out' --exclude='*/node_modules' --exclude='__pycache__' --exclude='*.pyc' --exclude='.pytest_cache' \
    --exclude='./tests/ui/screens' --exclude='./.claude' \
    --exclude='./docs/manuals/build' --exclude='./static/preview' -cf - . | gzip -6 > "$DEST/source/challenge-hub-source.tar.gz"

echo "  Node.js $NODE_VER and the web packages"
cp "$CACHE/$NODE_FILE" "$DEST/node/"
# node needs libatomic.so.1, which a minimal Debian does not have (found by tests/bundle/devkit_test.sh)
cp -L /usr/lib/x86_64-linux-gnu/libatomic.so.1 "$DEST/node/libatomic.so.1" || { echo "libatomic.so.1 not found on the build machine (apt install libatomic1)" >&2; exit 1; }
[ -d "$REPO/web/node_modules" ] || { echo "web/node_modules is missing: run 'npm ci' in web/ first" >&2; exit 1; }
tar -C "$REPO/web" -cf - node_modules | gzip -6 > "$DEST/node/web-node_modules.tar.gz"

echo "  portable Python $PBS_PY"
cp "$CACHE/$PBS_FILE" "$DEST/python/"

echo "  Python wheels (hash-locked)"
PBSX="$WORK/devkit-pbs"; rm -rf "$PBSX"; mkdir -p "$PBSX"; tar -xzf "$CACHE/$PBS_FILE" -C "$PBSX"
"$PBSX/python/bin/python3" -m pip download --quiet --only-binary=:all: --require-hashes --no-deps \
    -r "$HERE/locks/dev-linux.lock" -d "$DEST/wheels"
rm -rf "$PBSX"
cp "$HERE/locks/dev-linux.lock" "$DEST/wheels/"

install -m 755 "$HERE/devkit/setup.sh" "$DEST/setup.sh"
cp "$HERE/devkit/README.md" "$DEST/README.md"
du -sh "$DEST"/* | sed 's/^/    /'
