#!/usr/bin/env bash
# ONLINE-PREP: re-create the pinned wheel lists. Needs internet and `uv`. Review the diff before building a bundle.
set -euo pipefail
cd "$(dirname "$0")"
uv pip compile runtime.in --python-version 3.12 --python-platform x86_64-manylinux_2_28 --generate-hashes -o runtime.lock
uv pip compile dev.in --python-version 3.12 --python-platform x86_64-manylinux_2_28 --generate-hashes -o dev-linux.lock
# Student kit = sandbox packages + scipy (for local_check's scoring code), pinned to the SAME numpy as the sandbox
printf 'numpy==%s\n' "$(sed -n 's/^numpy==\([^ ]*\).*/\1/p' ../../sandbox_image/requirements.lock | head -1)" > /tmp/chub-constraint.txt
uv pip compile student-extra.in -c /tmp/chub-constraint.txt --python-version 3.12 --python-platform x86_64-manylinux_2_28 --generate-hashes -o student-linux-extra.lock
# Windows wheels (win_amd64): sandbox list + scipy
cat ../../sandbox_image/requirements.in student-extra.in > /tmp/chub-student-win.in
uv pip compile /tmp/chub-student-win.in -c ../../sandbox_image/requirements.lock -c /tmp/chub-constraint.txt --python-version 3.12 --python-platform x86_64-pc-windows-msvc --generate-hashes -o student-windows.lock
echo "locks refreshed"
