#!/usr/bin/env bash
# Site check in one or more browser engines on a plain-HTTP LAN address. See README.md.
#   run.sh demo  <demo-data-dir> [engines]   crawl + click flows on a COPY of the demo (copy made with copy_demo.py)
#   run.sh fresh [engines]                   empty and part-filled hubs (empty_states.py starts its own hub)
# Environment: OUT (results folder, default ./sitecheck-out), IP (default: first non-loopback address),
#              PORT (default 8197), WORKERS (crawl processes, default 2), for `demo`: CHUB_SITECHECK_TEACHER_PW, CHUB_SITECHECK_PW, CHUB_SITECHECK_TV
#              (or let the script read them from <demo-data-dir>/DEMO-ACCOUNTS.txt when they are not set).
set -u
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(cd "$HERE/../.." && pwd); PY="$ROOT/.venv/bin/python"
MODE=${1:?demo|fresh}; shift
OUT=${OUT:-$PWD/sitecheck-out}; PORT=${PORT:-8197}
IP=${IP:-$($PY -c "import sys; sys.path.insert(0,'$HERE'); sys.argv=['x']; import socket; s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(('10.255.255.255',1)); print(s.getsockname()[0])")}
case "$IP" in 127.*) echo "no non-loopback address: set IP=" >&2; exit 2;; esac
mkdir -p "$OUT"; rc=0
if [ "$MODE" = fresh ]; then
  for E in ${@:-chromium firefox webkit}; do
    "$PY" "$HERE/empty_states.py" --engine "$E" --out "$OUT/fresh-$E" --ip "$IP" || rc=1
  done
  exit $rc
fi
DATA=${1:?demo data dir}; shift
ACC="$DATA/DEMO-ACCOUNTS.txt"
if [ -f "$ACC" ]; then
  : "${CHUB_SITECHECK_TEACHER_PW:=$(grep -o 'msrivera / [^ ]*' "$ACC" | awk '{print $3}')}"
  : "${CHUB_SITECHECK_PW:=$(grep -o 'hana, david, sara / [^ ]*' "$ACC" | awk '{print $5}')}"
  : "${CHUB_SITECHECK_TV:=$(grep -o '/tv/fruit-2026?k=[A-Za-z0-9]*' "$ACC")}"
fi
export CHUB_SITECHECK_TEACHER_PW CHUB_SITECHECK_PW CHUB_SITECHECK_TV
for E in ${@:-chromium firefox webkit}; do
  COPY="$OUT/data-$E"; rm -rf "$COPY"
  "$PY" "$HERE/copy_demo.py" "$DATA" "$COPY"
  cd "$ROOT"
  "$PY" -m hub --data "$COPY" demo --port "$PORT" > "$OUT/hub-$E.log" 2>&1 &
  PID=$!                                              # the hub's own PID: it is stopped below by that PID only
  for _ in $(seq 60); do curl -sf "http://$IP:$PORT/api/health" >/dev/null && break; sleep 1; done
  B="http://$IP:$PORT"
  # the crawl reads only; WORKERS (default 2, keep <= 2 on a shared machine) share the load, then the flows change the copy
  W=${WORKERS:-2}; PIDS=()
  for I in $(seq 0 $((W - 1))); do
    "$PY" "$HERE/crawl.py" --base "$B" --engine "$E" --out "$OUT/crawl-$E" --worker "$I" "$W" > "$OUT/crawl-$E-$I.log" 2>&1 & PIDS+=($!)
  done
  for P in "${PIDS[@]}"; do wait "$P" || rc=1; done
  "$PY" "$HERE/flows.py" --base "$B" --engine "$E" --out "$OUT/flows-$E" > "$OUT/flows-$E.log" 2>&1 || rc=1
  kill "$PID"; wait "$PID" 2>/dev/null
  grep -h "page visits" "$OUT"/crawl-$E-*.log; grep -c "^PASS" "$OUT/flows-$E.log" | sed "s/^/$E flows passed: /"
done
exit $rc
