"""Content-addressed file store: data/blobs/ab/cdef… named by the sha256 of the bytes.

Files are written tmp → fsync → rename (O-23), so a crash never leaves a half file under its final name.
A blob is immutable; the same bytes are stored once. Callers keep the hex digest in the DB.
"""
from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path
from typing import BinaryIO, Iterator

CHUNK = 1 << 20


class BlobStore:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.tmp = self.root / ".tmp"
        self.tmp.mkdir(exist_ok=True)

    def path(self, digest: str) -> Path:
        if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError("bad digest")
        return self.root / digest[:2] / digest[2:]

    def has(self, digest: str) -> bool:
        return self.path(digest).is_file()

    def put_bytes(self, data: bytes) -> str:
        digest = hashlib.sha256(data).hexdigest()
        if not self.has(digest):
            self._write(digest, [data])
        return digest

    def put_stream(self, f: BinaryIO, max_bytes: int | None = None) -> tuple[str, int]:
        """Store a stream; raises ValueError('too_large') past max_bytes (checked while streaming)."""
        h = hashlib.sha256()
        fd, tmp = tempfile.mkstemp(dir=self.tmp)
        n = 0
        try:
            with os.fdopen(fd, "wb") as out:
                while True:
                    b = f.read(CHUNK)
                    if not b:
                        break
                    n += len(b)
                    if max_bytes is not None and n > max_bytes:
                        raise ValueError("too_large")
                    h.update(b)
                    out.write(b)
                out.flush()
                os.fsync(out.fileno())
            digest = h.hexdigest()
            dst = self.path(digest)
            if dst.exists():
                os.unlink(tmp)
            else:
                dst.parent.mkdir(exist_ok=True)
                os.replace(tmp, dst)
            return digest, n
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def _write(self, digest: str, parts: list[bytes]) -> None:
        dst = self.path(digest)
        dst.parent.mkdir(exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.tmp)
        try:
            with os.fdopen(fd, "wb") as out:
                for p in parts:
                    out.write(p)
                out.flush()
                os.fsync(out.fileno())
            os.replace(tmp, dst)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def read(self, digest: str) -> bytes:
        return self.path(digest).read_bytes()

    def open(self, digest: str) -> BinaryIO:
        return open(self.path(digest), "rb")

    def link_into(self, digest: str, dest: Path) -> None:
        """Place a blob at dest (hard link when possible, else copy) — used for snapshot folders."""
        src = self.path(digest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(src, dest)
        except OSError:
            with open(src, "rb") as a, open(dest, "wb") as b:
                while chunk := a.read(CHUNK):
                    b.write(chunk)

    def iter_digests(self) -> Iterator[str]:
        for d in self.root.iterdir():
            if d.is_dir() and len(d.name) == 2:
                for f in d.iterdir():
                    yield d.name + f.name

    def delete(self, digest: str) -> None:
        p = self.path(digest)
        if p.exists():
            p.unlink()
