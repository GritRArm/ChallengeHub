#!/usr/bin/env bash
# ONLINE-PREP. Run on the dev VPS (with internet). Builds the offline USB folder:
#
#     bundle/out/ChallengeHub-<version>/{linux,windows,devkit,student-kit,MANIFEST.sha256,START-HERE.txt}
#
# Usage: bundle/build.sh [--no-wsl|--linux-only] [--no-devkit] [--no-student-kit] [--rebuild-image] [--rebuild-ui] [--zst]
#   --no-wsl          skip the big Windows part (chub-wsl.tar, WSL installer)
#   --linux-only      no Windows at all: --no-wsl, and a student kit without the Windows Python
#   --rebuild-image   rebuild the sandbox image even if bundle/out/chub-sandbox-1.tar is newer than its files
#   --rebuild-ui      run the web build first (needs web/node_modules)
#   --zst             also write ChallengeHub-<version>.tar.zst next to the folder
# Every download is checked against the SHA256 in bundle/versions.env (see there for how to update).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(dirname "$HERE")"
OUT="$HERE/out"
CACHE="$OUT/cache"
WORK="$OUT/work"
. "$HERE/versions.env"
VERSION="$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$REPO/hub/__init__.py")"
DEST="$OUT/ChallengeHub-$VERSION"

DO_WSL=1 DO_DEVKIT=1 DO_STUDENT=1 REBUILD_IMAGE=0 REBUILD_UI=0 ZST=0
for a in "$@"; do case "$a" in
  --no-wsl) DO_WSL=0 ;; --linux-only) DO_WSL=0; export STUDENT_WINDOWS=0 ;; --no-devkit) DO_DEVKIT=0 ;; --no-student-kit) DO_STUDENT=0 ;;
  --rebuild-image) REBUILD_IMAGE=1 ;; --rebuild-ui) REBUILD_UI=1 ;; --zst) ZST=1 ;;
  -h|--help) sed -n '2,13p' "${BASH_SOURCE[0]}"; exit 0 ;;
  *) echo "unknown option $a" >&2; exit 2 ;; esac; done

log()  { printf '\n\033[1;34m==>\033[0m %s\n' "$*"; }
die()  { printf '\n\033[1;31mERROR:\033[0m %s\n' "$*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || die "'$1' is required on the build machine"; }
for t in curl tar gzip sha256sum docker uv unzip; do need "$t"; done
mkdir -p "$CACHE" "$WORK"

fetch() { # fetch FILE URL SHA256  -> $CACHE/FILE, verified
  local f="$CACHE/$1" want="$3" got
  if [ -f "$f" ] && [ "$(sha256sum "$f" | cut -d' ' -f1)" = "$want" ]; then return 0; fi
  rm -f "$f"
  echo "  downloading $1"
  curl -fL --retry 3 -sS -o "$f.part" "$2"
  got="$(sha256sum "$f.part" | cut -d' ' -f1)"
  if [ "$got" != "$want" ]; then
    if [ "${CHUB_TRUST_NEW:-0}" = 1 ]; then echo "  NEW SHA256 of $1: $got  (compare it with the publisher, then put it in versions.env)"
    else rm -f "$f.part"; die "SHA256 of $1 is $got, expected $want (see bundle/versions.env)"; fi
  fi
  mv "$f.part" "$f"
}
size() { du -sh "$1" 2>/dev/null | cut -f1; }

# ------------------------------------------------------------------------------------------------ 0. downloads
log "0. Downloads (cached in bundle/out/cache, SHA256 checked)"
fetch "$PBS_FILE"    "$PBS_URL"    "$PBS_SHA256"
fetch "$DOCKER_FILE" "$DOCKER_URL" "$DOCKER_SHA256"
fetch "$CRUN_FILE"   "$CRUN_URL"   "$CRUN_SHA256"
[ "$DO_DEVKIT" = 1 ]  && fetch "$NODE_FILE"  "$NODE_URL"  "$NODE_SHA256"
[ "$DO_WSL" = 1 ]     && fetch "$WSL_FILE"   "$WSL_URL"   "$WSL_SHA256"
[ "$DO_STUDENT" = 1 ] && fetch "$WINPY_FILE" "$WINPY_URL" "$WINPY_SHA256"

# ------------------------------------------------------------------------------------------------ 1. sandbox image
log "1. Sandbox image tar"
TAR="$OUT/chub-sandbox-1.tar"
newest_src="$(find "$REPO/sandbox_image" -type f -printf '%T@\n' | sort -n | tail -1)"
if [ "$REBUILD_IMAGE" = 1 ] || [ ! -f "$TAR" ] || [ "$(stat -c %Y "$TAR")" -lt "${newest_src%.*}" ]; then
  "$REPO/sandbox_image/build.sh" "$TAR"
else echo "  using $TAR ($(size "$TAR")), newer than sandbox_image/"; fi

# ------------------------------------------------------------------------------------------------ 2. web UI
if [ "$REBUILD_UI" = 1 ]; then
  log "2. Build the web UI"
  (export PATH="$REPO/.tools/node/bin:$PATH"; cd "$REPO/web" && npm run build)
fi
[ -f "$REPO/static/index.html" ] && [ -d "$REPO/static/app/assets" ] || die "the web UI is not built (static/app). Run: bundle/build.sh --rebuild-ui"

# ------------------------------------------------------------------------------------------------ 3. linux release
log "3. Linux release payload (portable Python + packages + app + engine)"
R="$WORK/linux-release"
rm -rf "$R"; mkdir -p "$R"/{app,engine/bin,images,bin,systemd}
tar -xzf "$CACHE/$PBS_FILE" -C "$R"                                   # -> $R/python
PYX="$R/python/bin/python3"
echo "  installing runtime packages (hash-locked) into the portable Python ..."
uv pip install --quiet --python "$PYX" --require-hashes --no-deps --compile-bytecode --link-mode=copy \
   -r "$HERE/locks/runtime.lock"
# console-script shebangs point at the build machine; nothing uses them (we run python -m ...)
find "$R/python/bin" -type f -not -name 'python*' -not -name 'pip*' -delete
rm -rf "$R/python/lib/python3.12/test" "$R/python/lib/python3.12/idlelib" "$R/python/lib/python3.12/lib2to3"
"$PYX" -c "import starlette, uvicorn, dulwich, PIL, pillow_heif, numpy, scipy, tzdata; print('  packages import ok')"
# app code
for d in hub static sandbox_image docs student_kit; do
  mkdir -p "$R/app/$d"
  # docs/manuals (sources, screenshots, build pages) stays out of the app: the finished PDF/Word go to $DEST/manuals
  tar -C "$REPO/$d" --exclude='__pycache__' --exclude='*.pyc' --exclude='./manuals' -cf - . | tar -C "$R/app/$d" -xf -
done
cp "$REPO/pyproject.toml" "$R/app/"
# engine
tmpd="$WORK/docker-x"; rm -rf "$tmpd"; mkdir -p "$tmpd"
tar -xzf "$CACHE/$DOCKER_FILE" -C "$tmpd"
for b in docker dockerd containerd containerd-shim-runc-v2 runc docker-init; do install -m 755 "$tmpd/docker/$b" "$R/engine/bin/$b"; done
rm -rf "$tmpd"
install -m 755 "$CACHE/$CRUN_FILE" "$R/engine/bin/crun"
cat > "$R/engine/daemon.json" <<'JSON'
{
  "log-driver": "local",
  "log-opts": { "max-size": "5m", "max-file": "3" },
  "experimental": false
}
JSON
install -m 644 "$TAR" "$R/images/chub-sandbox-1.tar"
install -m 755 "$HERE"/linux/bin/{chub,chub-engine-run,chub-hub-run} "$R/bin/"
install -m 644 "$HERE"/linux/systemd/* "$R/systemd/"
cat > "$R/VERSION" <<V
VERSION=$VERSION
BUILD_EPOCH=$(date +%s)
BUILD_DATE=$(date -u +%F)
PYTHON=$PBS_PY
DOCKER=$DOCKER_VER
CRUN=$CRUN_VER
V
echo "  release payload: $(size "$R")"

# ------------------------------------------------------------------------------------------------ 4. assemble USB folder
log "4. USB folder $DEST"
rm -rf "$DEST"; mkdir -p "$DEST/linux"
cp -a "$R" "$DEST/linux/release"
install -m 755 "$HERE/linux/install.sh" "$HERE/linux/uninstall.sh" "$DEST/linux/"
install -m 644 "$HERE/linux/preflight.py" "$DEST/linux/"
cp "$REPO/docs/offline-install.md" "$DEST/README-offline-install.md" 2>/dev/null || echo "  (docs/offline-install.md not found yet)"
sed "s/@VERSION@/$VERSION/g" "$HERE/START-HERE.txt" | sed 's/$/\r/' > "$DEST/START-HERE.txt"
# a Linux-only build (--no-wsl) has no windows folder: drop the WINDOWS paragraph (up to its blank line)
[ "$DO_WSL" = 1 ] || sed -i '/^WINDOWS/,/^\r\?$/d' "$DEST/START-HERE.txt"
# the manuals (built by docs/manuals/tools/build.sh): PDF to read, Word to edit
if ls "$REPO/docs/manuals/build/"CHUB-*.pdf >/dev/null 2>&1; then
  mkdir -p "$DEST/manuals"
  cp "$REPO/docs/manuals/build/"CHUB-*.pdf "$REPO/docs/manuals/build/"CHUB-*.docx "$DEST/manuals/"
  echo "  manuals: $(ls "$DEST/manuals" | wc -l) files ($(du -sh "$DEST/manuals" | cut -f1))"
else
  echo "  (no manuals in docs/manuals/build yet: run docs/manuals/tools/build.sh first)"
fi

# ------------------------------------------------------------------------------------------------ 5. windows
if [ "$DO_WSL" = 1 ]; then
  log "5. Windows part (WSL2 root file system, WSL installer, scripts)"
  mkdir -p "$DEST/windows"
  "$HERE/windows/build-wsl.sh" "$R" "$DEST/windows/chub-wsl.tar"
  cp "$CACHE/$WSL_FILE" "$DEST/windows/"
  cp "$HERE"/windows/{install.ps1,install.bat,selftest.ps1,selftest.bat,uninstall.bat,chub-boot.ps1,chub-common.ps1,README-WINDOWS.txt} "$DEST/windows/"
  # Windows Notepad and cmd.exe like CRLF line ends
  sed -i 's/$/\r/' "$DEST"/windows/*.bat "$DEST/windows/README-WINDOWS.txt"
  printf 'WSL_MSI=%s\nWSL_VERSION=%s\nVERSION=%s\nBUILD_EPOCH=%s\n' "$WSL_FILE" "$WSL_VER" "$VERSION" "$(sed -n 's/^BUILD_EPOCH=//p' "$R/VERSION")" > "$DEST/windows/bundle.info"
fi

# ------------------------------------------------------------------------------------------------ 6. devkit
if [ "$DO_DEVKIT" = 1 ]; then
  log "6. Offline dev kit"
  "$HERE/build-devkit.sh" "$DEST/devkit" "$WORK"
fi

# ------------------------------------------------------------------------------------------------ 7. student kit
if [ "$DO_STUDENT" = 1 ]; then
  log "7. Student kit (portable Python for Linux and Windows)"
  "$HERE/build-student-kit.sh" "$DEST/student-kit" "$WORK"
fi

# ------------------------------------------------------------------------------------------------ 8. manifest
log "8. MANIFEST.sha256"
( cd "$DEST" && find . -type f ! -name MANIFEST.sha256 -printf '%P\0' | LC_ALL=C sort -z \
    | xargs -0 -P 8 -n 16 sha256sum | LC_ALL=C sort -k2 > MANIFEST.sha256 )
echo "  $(wc -l < "$DEST/MANIFEST.sha256") files listed"

log "Sizes"
for p in linux windows devkit student-kit; do [ -d "$DEST/$p" ] && printf '  %-12s %s\n' "$p" "$(size "$DEST/$p")"; done
printf '  %-12s %s\n' TOTAL "$(size "$DEST")"
if [ "$ZST" = 1 ]; then
  log "tar.zst"
  tar -C "$OUT" -cf - "ChallengeHub-$VERSION" | zstd -T0 -3 -q -o "$OUT/ChallengeHub-$VERSION.tar.zst" -f
  echo "  $OUT/ChallengeHub-$VERSION.tar.zst ($(size "$OUT/ChallengeHub-$VERSION.tar.zst"))"
fi
log "Done: $DEST"
