"""SQLite access: one file (data/hub.sqlite) in WAL mode, one connection per thread.

* synchronous=FULL (O-23): a power cut never loses a committed row.
* busy_timeout=30 s (O-37): writers wait instead of failing; no write transaction may span a sandbox run.
* Migrations: numbered files in hub/migrations/*.sql, applied in order inside one transaction each,
  recorded in meta.schema_version. A database from a newer version is refused (O-43).

Usage:
    db.init(path)                       # once at start-up (or per test with a temp path)
    row = db.one("SELECT * FROM users WHERE id=?", (uid,))
    with db.tx() as c:                  # BEGIN IMMEDIATE … COMMIT (rollback on exception)
        c.execute(...)
"""
from __future__ import annotations

import contextlib
import json
import sqlite3
import threading
from pathlib import Path
from typing import Any, Iterator

from .config import MIGRATIONS_DIR

_local = threading.local()
_path: str | None = None
_lock = threading.Lock()


class SchemaTooNew(Exception):
    pass


def _connect(path: str) -> sqlite3.Connection:
    c = sqlite3.connect(path, timeout=30, isolation_level=None, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA synchronous=FULL")
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA busy_timeout=30000")
    return c


def init(path: str | Path) -> None:
    """Open (or create) the database and apply pending migrations."""
    global _path
    with _lock:
        _path = str(path)
        close_thread()
        migrate()


def conn() -> sqlite3.Connection:
    c = getattr(_local, "conn", None)
    if c is None or getattr(_local, "path", None) != _path:
        if _path is None:
            raise RuntimeError("db.init() was not called")
        c = _connect(_path)
        _local.conn, _local.path = c, _path
    return c


def close_thread() -> None:
    c = getattr(_local, "conn", None)
    if c is not None:
        with contextlib.suppress(Exception):
            c.close()
        _local.conn = None


def migrations() -> list[tuple[int, Path]]:
    out = []
    for f in sorted(MIGRATIONS_DIR.glob("*.sql")):
        out.append((int(f.name.split("_", 1)[0]), f))
    return out


def schema_version() -> int:
    c = conn()
    has = c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'").fetchone()
    if not has:
        return 0
    r = c.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
    return int(r[0]) if r else 0


def migrate() -> int:
    c = conn()
    cur = schema_version()
    known = migrations()
    newest = known[-1][0] if known else 0
    if cur > newest:
        raise SchemaTooNew(f"database schema {cur} is newer than this program ({newest})")
    for num, f in known:
        if num <= cur:
            continue
        sql = f.read_text(encoding="utf-8")
        c.execute("BEGIN IMMEDIATE")
        try:
            for stmt in _split_sql(sql):
                c.execute(stmt)
            c.execute("INSERT INTO meta(key, value) VALUES('schema_version', ?) "
                      "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (str(num),))
            c.execute("COMMIT")
        except Exception:
            c.execute("ROLLBACK")
            raise
    return schema_version()


def _split_sql(sql: str) -> list[str]:
    """Split a migration into statements using SQLite's own parser rules (handles comments and
    CREATE TRIGGER … BEGIN … END; blocks)."""
    out, buf = [], []
    for line in sql.splitlines():
        if not buf and (not line.strip() or line.strip().startswith("--")):
            continue
        buf.append(line)
        text = "\n".join(buf)
        if sqlite3.complete_statement(text):
            out.append(text)
            buf = []
    if "".join(buf).strip():
        out.append("\n".join(buf))
    return out


# ------------------------------------------------------------------------------------------- helpers
def one(sql: str, args: tuple | dict = ()) -> sqlite3.Row | None:
    return conn().execute(sql, args).fetchone()


def all(sql: str, args: tuple | dict = ()) -> list[sqlite3.Row]:  # noqa: A001 - mirrors sqlite naming
    return conn().execute(sql, args).fetchall()


def scalar(sql: str, args: tuple | dict = (), default: Any = None) -> Any:
    r = conn().execute(sql, args).fetchone()
    return default if r is None or r[0] is None else r[0]


def run(sql: str, args: tuple | dict = ()) -> int:
    """Execute one statement in autocommit mode; returns rowcount."""
    return conn().execute(sql, args).rowcount


def insert(sql: str, args: tuple | dict = ()) -> int:
    return conn().execute(sql, args).lastrowid


@contextlib.contextmanager
def tx() -> Iterator[sqlite3.Connection]:
    """BEGIN IMMEDIATE transaction (takes the write lock at once, so no upgrade deadlocks).
    Nested use joins the outer transaction."""
    c = conn()
    if c.in_transaction:
        yield c
        return
    c.execute("BEGIN IMMEDIATE")
    try:
        yield c
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK")
        raise


def dumps(v: Any) -> str:
    return json.dumps(v, separators=(",", ":"), ensure_ascii=False, sort_keys=True)


def loads(s: str | None, default: Any = None) -> Any:
    if s is None or s == "":
        return default
    return json.loads(s)


def get_setting(key: str, default: Any = None) -> Any:
    r = one("SELECT value FROM settings WHERE key=?", (key,))
    return default if r is None else json.loads(r[0])


def set_setting(key: str, value: Any) -> None:
    run("INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, dumps(value)))


def backup_to(dest: str | Path) -> None:
    """Consistent online copy while the hub runs (O-39)."""
    dst = sqlite3.connect(str(dest))
    try:
        conn().backup(dst)
        r = dst.execute("PRAGMA integrity_check").fetchone()[0]
        if r != "ok":
            raise RuntimeError(f"backup integrity check failed: {r}")
    finally:
        dst.close()
