"""Build synthetic git repos with dulwich objects (any path bytes, any mode) — no git CLI, no Gogs."""
from __future__ import annotations

from pathlib import Path

from dulwich.objects import Blob, Commit, Tree
from dulwich.repo import Repo

GOOD_MINER = (
    "class Miner:\n"
    "    def __init__(self, path_hf_repo=None):\n"
    "        pass\n\n"
    "    def predict_batch(self, batch_images, offset, n_keypoints):\n"
    "        return []\n"
)
ONNX = b"\x08\x07fake-onnx-bytes" * 8


class Sym:
    def __init__(self, target: str):
        self.target = target


class Gitlink:
    def __init__(self, sha: str = "1" * 40):
        self.sha = sha


def good_files(**extra) -> dict:
    d = {"miner.py": GOOD_MINER, "model.onnx": ONNX}
    d.update(extra)
    return d


def _tree(store, entries: dict) -> bytes:
    """entries: {name_bytes_or_str: content | dict(subtree) | Sym | Gitlink}"""
    t = Tree()
    for name, val in entries.items():
        nb = name if isinstance(name, bytes) else name.encode("utf-8")
        if isinstance(val, dict):
            t.add(nb, 0o040000, _tree(store, val))
        elif isinstance(val, Sym):
            b = Blob.from_string(val.target.encode())
            store.add_object(b)
            t.add(nb, 0o120000, b.id)
        elif isinstance(val, Gitlink):
            t.add(nb, 0o160000, val.sha.encode())
        else:
            b = Blob.from_string(val if isinstance(val, bytes) else val.encode("utf-8"))
            store.add_object(b)
            t.add(nb, 0o100644, b.id)
    store.add_object(t)
    return t.id


def nest(files: dict) -> dict:
    """{'a/b/c.txt': x} -> {'a': {'b': {'c.txt': x}}} (keys may be bytes or str)."""
    root: dict = {}
    for path, val in files.items():
        parts = path.split(b"/") if isinstance(path, bytes) else path.split("/")
        d = root
        for p in parts[:-1]:
            d = d.setdefault(p, {})
        d[parts[-1]] = val
    return root


def make_repo(tmp: Path, files: dict, *, parent: str | None = None, message: str = "c", name: str = "r.git",
              ts: int = 1_700_000_000) -> tuple[Repo, str]:
    """Create (or extend, when `tmp/name` exists) a bare repo with one commit holding `files`."""
    path = tmp / name
    repo = Repo(str(path)) if path.exists() else Repo.init_bare(str(path), mkdir=True)
    tree = _tree(repo.object_store, nest(files))
    c = Commit()
    c.tree = tree
    c.author = c.committer = b"t <t@t>"
    c.author_time = c.commit_time = ts
    c.author_timezone = c.commit_timezone = 0
    c.encoding = b"UTF-8"
    c.message = message.encode()
    if parent:
        c.parents = [parent.encode()]
    repo.object_store.add_object(c)
    return repo, c.id.decode()
