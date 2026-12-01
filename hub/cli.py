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

from . import VERSION, audit, config, db, security, users
from .webutil import ApiError


def _open(data_dir):
    cfg = config.load_or_exit(data_dir)
    try:
        db.init(cfg.db_path)
    except db.SchemaTooNew as e:
        print(f"Cannot start: {e}. Use the matching (newer) Challenge Hub version.", file=sys.stderr)
        sys.exit(config.EXIT_CONFIG)
    return cfg


def cmd_serve(args) -> int:
    cfg = _open(args.data)
    lock = open(cfg.path("hub.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("Challenge Hub is already running with this data folder.", file=sys.stderr)
        return 4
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
    uvicorn.run(app, host=cfg.host, port=cfg.port, log_level=cfg.log_level, proxy_headers=False,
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
    args = p.parse_args(argv)
    return args.fn(args)
