#!/usr/bin/env bash
# dev.sh - everything a developer (or the teacher, offline) does in the project folder. No internet needed.
#
#   tools/dev.sh setup-check    are node, python and node_modules in place?
#   tools/dev.sh ui             rebuild the web page (web/ -> static/app)
#   tools/dev.sh ui-watch       rebuild the web page after every save (Vite dev server on :5173)
#   tools/dev.sh test [args]    run the tests (default: unit + api; add 'tests/escape' etc. by hand)
#   tools/dev.sh serve [port]   run the hub on your own data folder ./data-dev (default port 8090)
#   tools/dev.sh shell          a shell with python and node on the PATH
#
# Folder layout this script expects (devkit/setup.sh creates it from the USB; a normal git checkout works too):
#   .venv/        Python with the packages     .tools/node/   Node.js     web/node_modules/   UI packages
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PATH="$ROOT/.tools/node/bin:$PATH"
[ -d "$ROOT/.tools/node/lib" ] && export LD_LIBRARY_PATH="$ROOT/.tools/node/lib:${LD_LIBRARY_PATH:-}"
PY="$ROOT/.venv/bin/python"
export PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1 npm_config_offline=true npm_config_update_notifier=false \
       npm_config_fund=false npm_config_audit=false

need() { [ -e "$1" ] || { echo "Missing: $1" >&2; echo "Run the devkit setup first (see devkit/README.md) or: $2" >&2; exit 1; }; }

case "${1:-help}" in
  setup-check)
    need "$PY" "uv venv .venv && uv pip install -r bundle/locks/dev-linux.lock"
    need "$ROOT/.tools/node/bin/node" "unpack the Node.js tarball into .tools/node"
    need "$ROOT/web/node_modules" "cd web && npm ci"
    echo "python : $("$PY" -V)"; echo "node   : $(node -v)"; echo "npm    : $(npm -v)"
    "$PY" -c "import starlette, uvicorn, numpy, pytest, onnxruntime, cv2; print('packages: ok')" ;;
  ui)
    need "$ROOT/web/node_modules" "cd web && npm ci"
    (cd web && npm run build) ;;
  ui-watch)
    need "$ROOT/web/node_modules" "cd web && npm ci"
    (cd web && npm run dev -- --host 127.0.0.1) ;;
  test)
    need "$PY" "see devkit/README.md"
    shift || true
    if [ $# -eq 0 ]; then set -- tests/unit tests/api; fi
    "$PY" -m pytest -q "$@" ;;
  serve)
    need "$PY" "see devkit/README.md"
    port="${2:-8090}"
    mkdir -p data-dev
    # write the port into data-dev/config.toml on first use
    CHUB_DATA="$ROOT/data-dev" "$PY" -c "from hub import config; c=config.load(); config.set_value(c,'server','port',$port)"
    echo "Hub (development) on http://localhost:$port/  - data in $ROOT/data-dev  - stop with Ctrl+C"
    CHUB_DATA="$ROOT/data-dev" exec "$PY" -m hub serve ;;
  shell)
    echo "Python and Node are on the PATH. Type 'exit' to leave."
    PATH="$ROOT/.venv/bin:$PATH" exec "${SHELL:-bash}" ;;
  help|*)
    sed -n '2,11p' "${BASH_SOURCE[0]}" ;;
esac
