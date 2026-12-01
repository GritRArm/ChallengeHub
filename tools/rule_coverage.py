"""Which rules in docs/edge-cases.md have a test? (run: python3 tools/rule_coverage.py [--missing])

A rule counts as tested when its ID appears in a test name (test_C08_…) or in a test file's text (C-08).
Rules checked only by hand (install drills on real hardware, docs) are listed separately.
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANUAL = {"X", "W", "doc", "—", "kit", "perf"}          # test-type column values that mean "checked by hand"


def rules():
    out = {}
    for line in (ROOT / "docs" / "edge-cases.md").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\| ([A-Z]{1,2}-\d{2}) \| (.*) \| (.*) \| (.*) \|$", line)
        if m:
            out[m.group(1)] = (m.group(2), m.group(4).strip())
    return out


def tested_ids():
    found = defaultdict(set)
    for p in (ROOT / "tests").rglob("*.py"):
        text = p.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r"(?<![A-Za-z])([A-Z]{1,2})-?(\d{2})(?!\d)", text):
            found[f"{m.group(1)}-{m.group(2)}"].add(p.relative_to(ROOT).as_posix())
    return found


def main() -> int:
    rs, found = rules(), tested_ids()
    by_area = defaultdict(lambda: [0, 0, 0])
    missing = []
    for rid, (case, kind) in rs.items():
        area = rid.split("-")[0]
        manual = any(k in kind for k in MANUAL)
        by_area[area][0] += 1
        if rid in found:
            by_area[area][1] += 1
        elif manual:
            by_area[area][2] += 1
        else:
            missing.append((rid, case))
    total = len(rs)
    covered = sum(v[1] for v in by_area.values())
    manual = sum(v[2] for v in by_area.values())
    print(f"{total} rules · {covered} with automatic tests · {manual} checked by hand · {len(missing)} without a test")
    for area in sorted(by_area):
        t, c, m = by_area[area]
        print(f"  {area:3} {c:3}/{t:<3} tested  {m:3} by hand")
    if "--missing" in sys.argv:
        print("\nWithout a test:")
        for rid, case in missing:
            print(f"  {rid}  {case[:90]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
