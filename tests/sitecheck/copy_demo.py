"""Copy a running demo's data folder so the copy can be crawled and changed: python copy_demo.py SRC DST.

hub.sqlite is copied with SQLite's own backup call (safe while the source hub is running, WAL included); the other
files are plain copies. Never write to SRC.
"""
import shutil
import sqlite3
import sys
from pathlib import Path

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
dst.mkdir(parents=True)
for p in src.iterdir():
    if p.name.startswith("hub.sqlite"):
        continue
    shutil.copytree(p, dst / p.name, symlinks=True) if p.is_dir() else shutil.copy2(p, dst / p.name)
a = sqlite3.connect(f"file:{src / 'hub.sqlite'}?mode=ro", uri=True)
b = sqlite3.connect(dst / "hub.sqlite")
a.backup(b)
b.close(); a.close()
