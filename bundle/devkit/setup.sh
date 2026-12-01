#!/usr/bin/env bash
# Creates a working copy of the project from the USB devkit. NO internet needed.
#   ./setup.sh [TARGET_FOLDER]        (default: ~/challenge-hub-dev)
# Needs only: bash, tar, gzip and a Linux x86-64 computer. Python and Node come from this folder.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET="${1:-$HOME/challenge-hub-dev}"
say() { printf '%s\n' "$*"; }
[ "$(uname -m)" = x86_64 ] || { say "This devkit is for x86-64 Linux."; exit 1; }
# verify the devkit files (O-01 style)
if [ -f "$HERE/../MANIFEST.sha256" ]; then
  say "Checking the devkit files ..."
  (cd "$HERE/.." && grep -E '^[0-9a-f]{64}  \*?devkit/' MANIFEST.sha256 | sha256sum --check --quiet) \
    || { say "Some devkit files are damaged. Copy the USB folder again."; exit 1; }
fi
mkdir -p "$TARGET"; cd "$TARGET"
[ -z "$(ls -A . 2>/dev/null)" ] || { say "$TARGET is not empty. Choose a new folder: ./setup.sh /some/new/folder"; exit 1; }
say "1/4 project files -> $TARGET"
tar -xf "$HERE/source/challenge-hub-source.tar.gz" -C "$TARGET"
say "2/4 Node.js"
mkdir -p .tools/node && tar -xzf "$HERE/node/"node-v*-linux-x64.tar.gz -C .tools/node --strip-components=1
mkdir -p .tools/node/lib && cp "$HERE/node/libatomic.so.1" .tools/node/lib/      # node needs it; minimal Linux installs lack it
say "3/4 web packages (node_modules)"
tar -xzf "$HERE/node/web-node_modules.tar.gz" -C web
say "4/4 Python and packages"
mkdir -p .tools/python && tar -xzf "$HERE/python/"cpython-*.tar.gz -C .tools/python --strip-components=1
.tools/python/bin/python3 -m venv .venv
.venv/bin/python -m pip install --quiet --no-index --find-links "$HERE/wheels" --require-hashes -r bundle/locks/dev-linux.lock
say ""
say "Done. Try:   cd $TARGET && tools/dev.sh setup-check && tools/dev.sh test"
