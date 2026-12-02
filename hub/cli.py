"""Command line: `python -m hub <command>`.

  serve                     run the web server (one instance per data folder, O-20)
  setup-code                print the first-teacher setup code (P-01)
  reset-teacher USERNAME    print a temporary password for a teacher (P-05)
  make-teacher              create an extra teacher interactively (P-03)
  check-audit               verify the audit hash chain (A-08)
"""
from __future__ import annotations

import argparse
import fcntl
import getpass
import logging
import sys
from pathlib import Path

from . import VERSION, audit, clock, config, db, security, users
from .webutil import ApiError


def _check_database(cfg) -> None:
    """O-38 / O-23: a database that fails PRAGMA quick_check (or is not a database at all) is never opened. The bad
    file (with its -wal/-shm) is moved aside to hub.sqlite.corrupt-<UTC time>, a plain message says how to get the last
    backup back, and the program exits with 3 (so a service manager does not restart it into an empty hub)."""
    import shutil
    import sqlite3
    path = cfg.db_path
    if not path.exists():
        return
    problem = None
    try:
        c = sqlite3.connect(str(path), timeout=30)
        try:
            c.execute("SELECT count(*) FROM sqlite_master").fetchone()
            r = c.execute("PRAGMA quick_check").fetchone()
            if r is None or r[0] != "ok":
                problem = str(r[0] if r else "no answer")
        finally:
            c.close()
    except sqlite3.OperationalError as e:               # busy/locked/cannot open is not proof of damage
        if "malformed" not in str(e) and "not a database" not in str(e):
            return
        problem = str(e)
    except sqlite3.DatabaseError as e:                  # "file is not a database", "malformed", encrypted ...
        problem = str(e)
    if problem is None:
        return
    stamp = clock.now().strftime("%Y%m%dT%H%M%SZ")
    aside = path.with_name(f"{path.name}.corrupt-{stamp}")
    path.rename(aside)
    for suffix in ("-wal", "-shm"):
        side = Path(str(path) + suffix)
        if side.exists():
            shutil.move(str(side), str(aside) + suffix)
    print(f"The database file is damaged ({problem[:120]}).\n"
          f"It was moved aside to {aside} (nothing was deleted).\n"
          "To bring back the last backup, run:  chub restore --latest   and then start the hub again.",
          file=sys.stderr)
    sys.exit(config.EXIT_CONFIG)


def _open(data_dir):
    cfg = config.load_or_exit(data_dir)
    _open_db(cfg)
    return cfg


def _open_db(cfg) -> None:
    _check_database(cfg)
    try:
        db.init(cfg.db_path)
    except db.SchemaTooNew as e:
        print(f"Cannot start: {e}. Use the matching (newer) Challenge Hub version.", file=sys.stderr)
        sys.exit(config.EXIT_CONFIG)


def cmd_serve(args) -> int:
    cfg = config.load_or_exit(args.data)
    lock = open(cfg.path("hub.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("Challenge Hub is already running with this data folder.", file=sys.stderr)
        return 4
    _open_db(cfg)                                   # after the lock: a second copy must never touch the database file
    import uvicorn
    from .app import create_app
    logging.basicConfig(level=getattr(logging, cfg.log_level.upper()),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ssl = {}
    cert, key = cfg.https_cert, cfg.https_key
    if not cert and cfg.path("certs", "cert.pem").exists() and cfg.path("certs", "key.pem").exists():
        cert, key = str(cfg.path("certs", "cert.pem")), str(cfg.path("certs", "key.pem"))
    if cert:
        import ssl as _ssl
        try:
            ctx = _ssl.create_default_context(_ssl.Purpose.CLIENT_AUTH)
            ctx.load_cert_chain(cert, key)
        except (OSError, _ssl.SSLError) as e:
            print(f"HTTPS certificate problem: {e}. Fix the files or remove them to use HTTP.", file=sys.stderr)
            return config.EXIT_CONFIG
        ssl = {"ssl_certfile": cert, "ssl_keyfile": key}
    app = create_app(cfg)
    from .logsafe import uvicorn_log_config
    uvicorn.run(app, host=cfg.host, port=cfg.port, log_level=cfg.log_level, proxy_headers=False, log_config=uvicorn_log_config(),
                server_header=False, **ssl)
    return 0


def cmd_setup_code(args) -> int:
    cfg = _open(args.data)
    code = security.ensure_setup_code(cfg.data_dir)
    print(code or "A teacher account already exists; no setup code is needed.")
    return 0


def cmd_reset_teacher(args) -> int:
    _open(args.data)
    u = users.by_username(args.username)
    if u is None or u["role"] != "teacher":
        print("No teacher with that user name.", file=sys.stderr)
        return 1
    if u["status"] == "disabled":
        db.run("UPDATE users SET status='active' WHERE id=?", (u["id"],))
    pw = users.reset_password(None, u["id"])
    print(f"Temporary password for {u['username']}: {pw}\nThey must choose a new one at sign-in.")
    return 0


def cmd_make_teacher(args) -> int:
    _open(args.data)
    username = input("User name: ").strip()
    name = input("Real name: ").strip()
    nickname = input("Nickname: ").strip()
    pw = getpass.getpass("Password: ")
    try:
        u = users.create_teacher(username=username, password=pw, name=name, nickname=nickname)
    except ApiError as e:
        print(f"Not created: {e.code}", file=sys.stderr)
        return 1
    print(f"Teacher {u['username']} created.")
    return 0


def cmd_demo(args) -> int:
    """Build (once) and serve the demo hub: realistic data, simulated sandbox and Gogs."""
    import shutil
    from pathlib import Path
    data = Path(args.data or "demo-data").resolve()
    keep = None                     # a rebuild keeps the old passwords, so people's sign-ins keep working
    acc = data / "DEMO-ACCOUNTS.txt"
    if args.rebuild and acc.exists():
        from .demo.build import read_kept_passwords
        keep = read_kept_passwords(acc.read_text(encoding="utf-8"))
    if args.rebuild and data.exists():
        if not (data / "DEMO-ACCOUNTS.txt").exists() and (data / "hub.sqlite").exists():
            print(f"{data} is not a demo folder — refusing to delete it.", file=sys.stderr)
            return 1
        shutil.rmtree(data)
    cfg = config.load_or_exit(data)
    if args.port:
        config.set_value(cfg, "server", "port", int(args.port))
        cfg = config.load_or_exit(data)
    cfg.demo = True
    if not cfg.db_path.exists():
        from .demo.build import build
        print("Building the demo (simulated 8-hour school day) …")
        build(cfg, passwords=keep)
    print((data / "DEMO-ACCOUNTS.txt").read_text(encoding="utf-8"))
    import uvicorn
    from .app import create_app
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    db.init(cfg.db_path)
    from .logsafe import uvicorn_log_config
    uvicorn.run(create_app(cfg), host=cfg.host, port=cfg.port, log_level="info", server_header=False,
                log_config=uvicorn_log_config())
    return 0


def cmd_check_audit(args) -> int:
    _open(args.data)
    good, bad = audit.verify_chain()
    print("Audit log intact." if good else f"Audit log changed outside the program at row {bad}.")
    return 0 if good else 2


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m hub", description=f"Challenge Hub {VERSION}")
    p.add_argument("--data", help="data folder (default: ./data or $CHUB_DATA)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve").set_defaults(fn=cmd_serve)
    sub.add_parser("setup-code").set_defaults(fn=cmd_setup_code)
    r = sub.add_parser("reset-teacher")
    r.add_argument("username")
    r.set_defaults(fn=cmd_reset_teacher)
    sub.add_parser("make-teacher").set_defaults(fn=cmd_make_teacher)
    sub.add_parser("check-audit").set_defaults(fn=cmd_check_audit)
    d = sub.add_parser("demo", help="build + serve the demo hub (simulated sandbox and Gogs)")
    d.add_argument("--rebuild", action="store_true", help="delete the demo folder and build it again")
    d.add_argument("--port", type=int, default=0)
    d.set_defaults(fn=cmd_demo)
    from . import ops
    ops.register(sub)                     # selftest, backup, restore, upgrade, rollback, retention, diagnostics …
    args = p.parse_args(argv)
    return args.fn(args)
