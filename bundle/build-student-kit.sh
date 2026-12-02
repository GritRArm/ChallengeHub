#!/usr/bin/env bash
# ONLINE-PREP: builds <usb>/student-kit (called by build.sh). Usage: build-student-kit.sh DEST WORK
# The kit: miner template + local_check.py + the hub's scoring code + a portable Python with EXACTLY the packages
# of the sandbox image (sandbox_image/requirements.lock) for Linux and for Windows. No internet and no install needed.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; REPO="$(dirname "$HERE")"
DEST="$1"; CACHE="$HERE/out/cache"
. "$HERE/versions.env"
rm -rf "$DEST"; mkdir -p "$DEST"
cp "$REPO"/student_kit/* "$DEST/"
# local_check.py imports chub_scoring (the same code as the hub's scoring, so scores match)
mkdir -p "$DEST/chub_scoring"
tar -C "$REPO/hub/scoring" --exclude='__pycache__' -cf - . | tar -C "$DEST/chub_scoring" -xf -

echo "  Linux: portable Python + sandbox packages"
mkdir -p "$DEST/python-linux"
tar -xzf "$CACHE/$PBS_FILE" -C "$DEST/python-linux" --strip-components=1
uv pip install --quiet --python "$DEST/python-linux/bin/python3" --require-hashes --no-deps --compile-bytecode --link-mode=copy \
   -r "$REPO/sandbox_image/requirements.lock"
uv pip install --quiet --python "$DEST/python-linux/bin/python3" --require-hashes --no-deps --compile-bytecode --link-mode=copy \
   -r "$HERE/locks/student-linux-extra.lock"      # scipy: local_check's scoring code needs it, the sandbox does not
find "$DEST/python-linux/bin" -type f -not -name 'python*' -not -name 'pip*' -delete
rm -rf "$DEST/python-linux/lib/python3.12/test" "$DEST/python-linux/lib/python3.12/idlelib" "$DEST/python-linux/lib/python3.12/lib2to3"

# STUDENT_WINDOWS=0 (build.sh --linux-only): a Linux-only kit, without the 372 MB Windows Python and the .bat files
if [ "${STUDENT_WINDOWS:-1}" = 1 ]; then
echo "  Windows: python.org embeddable $WINPY_VER + win_amd64 wheels"
mkdir -p "$DEST/python-windows"
unzip -q "$CACHE/$WINPY_FILE" -d "$DEST/python-windows"
mkdir -p "$DEST/python-windows/Lib/site-packages"
uv pip install --quiet --python-platform x86_64-pc-windows-msvc --python-version 3.12 --target "$DEST/python-windows/Lib/site-packages" \
   --require-hashes --no-deps --link-mode=copy -r "$HERE/locks/student-windows.lock"
# the embeddable Python ignores PYTHONPATH and site-packages unless its ._pth file says so
cat > "$DEST/python-windows/python312._pth" <<'PTH'
python312.zip
.
Lib\site-packages
..
import site
PTH
fi
cat > "$DEST/local_check.sh" <<'SH'
#!/bin/sh
# Check your miner offline:  ./local_check.sh --sample SAMPLE.zip [--miner FOLDER] [--show 3]
cd "$(dirname "$0")" && exec ./python-linux/bin/python3 local_check.py "$@"
SH
chmod +x "$DEST/local_check.sh"
if [ "${STUDENT_WINDOWS:-1}" = 1 ]; then
printf '@echo off\r\ncd /d "%%~dp0"\r\n"%%~dp0python-windows\\python.exe" local_check.py %%*\r\n' > "$DEST/local_check.bat"
printf '@echo off\r\ncd /d "%%~dp0"\r\n"%%~dp0python-windows\\python.exe" %%*\r\n' > "$DEST/python.bat"
fi
printf '#!/bin/sh\ncd "$(dirname "$0")" && exec ./python-linux/bin/python3 "$@"\n' > "$DEST/python.sh"; chmod +x "$DEST/python.sh"
cat > "$DEST/START-HERE.txt" <<'TXT'
STUDENT KIT (works offline, nothing to install)

1. Copy this folder to your PC.
2. Put your model (*.onnx) next to miner.py and edit miner.py (see README.md).
3. Download the challenge's sample zip from the website (Student kit > Sample set).
4. Check your miner:
      Windows:  open a command window in this folder and run:  local_check.bat --sample SAMPLE.zip
      Linux:    ./local_check.sh --sample SAMPLE.zip
   Python for your own scripts:  python.bat script.py   /   ./python.sh script.py
   Included packages (the same versions as the grader): numpy, opencv, onnxruntime (CPU), pillow, pydantic
   (+ scipy, which the scoring code of local_check needs).
   Windows 64-bit (Windows 10/11) and Linux x86-64 only. Training needs your own tools (PyTorch etc.); export to ONNX.
TXT
if [ "${STUDENT_WINDOWS:-1}" = 0 ]; then                    # Linux-only kit: say so, drop the Windows lines
  sed -i -e '/Windows:  open a command window/d' -e 's#python.bat script.py   /   ./python.sh script.py#./python.sh script.py#' \
      -e 's#Windows 64-bit (Windows 10/11) and Linux x86-64 only.#Linux x86-64 only (this kit has no Windows Python).#' \
      -e 's#      Linux:    ./local_check.sh#      ./local_check.sh#' "$DEST/START-HERE.txt"
fi
du -sh "$DEST"/* | sed 's/^/    /'
