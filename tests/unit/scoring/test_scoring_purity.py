"""The scoring package is pure: no DB, no network, no file I/O, no pycocotools, no wall clock (CLAUDE.md)."""
import pathlib
import re

import hub.scoring

FORBIDDEN = [r"\bimport pycocotools", r"\bfrom pycocotools", r"\bsqlite3\b", r"\bimport requests", r"\bsocket\b",
             r"\burllib\b", r"\bopen\(", r"time\.time\(", r"datetime\.now\(", r"\bsubprocess\b", r"hub\.db\b"]


def test_scoring_modules_are_pure():
    root = pathlib.Path(hub.scoring.__file__).parent
    for path in root.glob("*.py"):
        text = path.read_text()
        for pat in FORBIDDEN:
            assert not re.search(pat, text), f"{path.name} matches {pat}"
