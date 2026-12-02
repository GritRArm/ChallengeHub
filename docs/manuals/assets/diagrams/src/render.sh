#!/bin/bash
# Renders every diagram of this folder to ../<name>.png (200 dpi). Sources: dg-*.dot (Graphviz), dg-*.py (matplotlib).
# Run it inside the documents container so the fonts match the manuals:
#   docker run --rm -v /home/ubuntu/challenge_hub/docs/manuals:/m chub-docs:1 bash /m/assets/diagrams/src/render.sh
# Optional: render.sh dg-context dg-sandbox   (only these)
set -e
cd "$(dirname "$0")"
if ! command -v dot >/dev/null 2>&1; then
  exec docker run --rm -v "$(cd ../../.. && pwd):/m" chub-docs:1 bash /m/assets/diagrams/src/render.sh "$@"
fi
names=("$@")
if [ ${#names[@]} -eq 0 ]; then
  for f in dg-*.dot dg-*.py x-*.dot; do names+=("${f%.*}"); done
fi
for n in "${names[@]}"; do
  if [ -f "$n.dot" ]; then
    echo "dot    $n"; dot -Tpng -Gdpi=200 "$n.dot" -o "../$n.png"
  elif [ -f "$n.py" ]; then
    echo "python $n"; MPLBACKEND=Agg python3 "$n.py"
  else
    echo "no source for $n" >&2; exit 1
  fi
done
