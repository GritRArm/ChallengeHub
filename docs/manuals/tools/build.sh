#!/bin/bash
# Build Challenge Hub manuals:  docs/manuals/tools/build.sh [CHUB-SRS CHUB-USR ...]   (default: all documents in src/)
# Output: docs/manuals/build/<ID>.docx, <ID>.pdf, pages/<ID>/p-NN.png (page images for checking).
M=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
mkdir -p "$M/build"
SK=$(ls -d /root/.claude/skills/synced/*/docx 2>/dev/null | head -1)
docker run --rm -v "$M:/m" ${SK:+-v "$SK:/sk:ro"} chub-docs:1 bash /m/tools/build_in.sh "$@"
