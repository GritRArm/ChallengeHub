"""Settings that need a restart, from `data/config.toml` (everything else lives in the DB `settings` table).

A wrong value stops the service with exit code 3 and a clear message (O-19) instead of a restart loop.
The Gogs bot token is stored here (file mode 0600, G-27); it is never logged or returned by the API.
"""
from __future__ import annotations

import os
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "static"
MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
EXIT_CONFIG = 3

TEMPLATE = """\
# Challenge Hub settings that need a restart. Everything else is in the web page (Admin > Settings).
# Lines starting with # are comments. Restart the service after editing.

[server]
host = "0.0.0.0"          # listen on all network cards
port = 8090
https_cert = ""           # path to cert.pem to switch on HTTPS (or drop cert.pem/key.pem into data/certs/)
https_key = ""
log_level = "info"

[site]
timezone = ""             # e.g. "Asia/Tokyo"; empty = this computer's time zone

[gogs]
base_url = ""             # e.g. "http://192.168.45.220:3000"
aliases = []              # other addresses of the same Gogs, e.g. ["http://gogs.school.lan:3000"]
bot_user = "challenge-bot"
bot_token = ""            # set from Admin > Gogs; never share this file

[engine]
docker = "docker"         # docker CLI path
host = ""                 # e.g. "unix:///run/chub-engine.sock"; empty = docker default
sandbox_image = "chub-sandbox:1"
eval_cores = []           # cores the sandbox may use, e.g. [2, 3, 4, 5]; empty = all but core 0

[backup]
passphrase = ""           # optional; set from Admin > Health. Encrypts every backup. Lose it = cannot restore!
"""


@dataclass
class Config:
    data_dir: Path
    host: str = "0.0.0.0"
    port: int = 8090
    https_cert: str = ""
    https_key: str = ""
    log_level: str = "info"
    timezone: str = ""
    gogs_base_url: str = ""
    gogs_aliases: list[str] = field(default_factory=list)
    gogs_bot_user: str = "challenge-bot"
    gogs_bot_token: str = ""
    docker: str = "docker"
    engine_host: str = ""
    sandbox_image: str = "chub-sandbox:1"
    eval_cores: list[int] = field(default_factory=list)
    backup_passphrase: str = ""            # O-41: optional; encrypts backups (nightly, manual, pre-upgrade)
    demo: bool = False                     # set only by `python -m hub demo` (simulated sandbox + Gogs)

    def path(self, *parts: str) -> Path:
        return self.data_dir.joinpath(*parts)

    @property
    def db_path(self) -> Path:
        return self.path("hub.sqlite")

    def ensure_dirs(self) -> None:
        for d in ("blobs", "snapshots", "tmp", "backups", "certs", "logs"):
            self.path(d).mkdir(parents=True, exist_ok=True)


class ConfigError(Exception):
    pass


def _get(d: dict, section: str, key: str, typ, default):
    v = d.get(section, {}).get(key, default)
    if typ is list:
        if not isinstance(v, list):
            raise ConfigError(f"[{section}] {key} must be a list, e.g. []")
        return v
    try:
        return typ(v)
    except (TypeError, ValueError):
        raise ConfigError(f"[{section}] {key} has a wrong value: {v!r}")


def load(data_dir: str | Path | None = None) -> Config:
    data_dir = Path(data_dir or os.environ.get("CHUB_DATA") or ROOT / "data").resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    f = data_dir / "config.toml"
    if not f.exists():
        f.write_text(TEMPLATE, encoding="utf-8")
        _chmod_private(f)
    try:
        d = tomllib.loads(f.read_text(encoding="utf-8-sig"))
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{f}: {e}")
    cfg = Config(
        data_dir=data_dir,
        host=_get(d, "server", "host", str, "0.0.0.0"),
        port=_get(d, "server", "port", int, 8090),
        https_cert=_get(d, "server", "https_cert", str, ""),
        https_key=_get(d, "server", "https_key", str, ""),
        log_level=_get(d, "server", "log_level", str, "info"),
        timezone=_get(d, "site", "timezone", str, ""),
        gogs_base_url=_get(d, "gogs", "base_url", str, "").rstrip("/"),
        gogs_aliases=[a.rstrip("/") for a in _get(d, "gogs", "aliases", list, [])],
        gogs_bot_user=_get(d, "gogs", "bot_user", str, "challenge-bot"),
        gogs_bot_token=_get(d, "gogs", "bot_token", str, ""),
        docker=_get(d, "engine", "docker", str, "docker"),
        engine_host=_get(d, "engine", "host", str, ""),
        sandbox_image=_get(d, "engine", "sandbox_image", str, "chub-sandbox:1"),
        eval_cores=[int(c) for c in _get(d, "engine", "eval_cores", list, [])],
        backup_passphrase=_get(d, "backup", "passphrase", str, ""),
    )
    if not 1 <= cfg.port <= 65535:
        raise ConfigError(f"[server] port must be 1..65535, not {cfg.port}")
    if cfg.log_level not in ("debug", "info", "warning", "error"):
        raise ConfigError("[server] log_level must be debug, info, warning or error")
    if cfg.gogs_base_url and not cfg.gogs_base_url.startswith(("http://", "https://")):
        raise ConfigError("[gogs] base_url must start with http:// or https://")
    cfg.ensure_dirs()
    return cfg


def set_value(cfg: Config, section: str, key: str, value) -> None:
    """Change one value in config.toml, keeping comments and layout (used by Admin > Gogs for the token)."""
    f = cfg.path("config.toml")
    lines = f.read_text(encoding="utf-8-sig").splitlines()
    rendered = _toml_value(value)
    cur, done = None, False
    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            if cur == section and not done:
                lines.insert(i, f"{key} = {rendered}")
                done = True
                break
            cur = s[1:-1].strip()
        elif cur == section and s.split("=", 1)[0].strip() == key and "=" in s:
            comment = ""
            if "#" in line.split("=", 1)[1] and not isinstance(value, str):
                comment = "  #" + line.split("#", 1)[1]
            lines[i] = f"{key} = {rendered}{comment}"
            done = True
            break
    if not done:
        if cur != section:
            lines += ["", f"[{section}]"]
        lines.append(f"{key} = {rendered}")
    atomic_write(f, "\n".join(lines) + "\n", private=True)


def atomic_write(path: Path, text: str, *, private: bool = False) -> None:
    """tmp → fsync → rename (O-23): after a power cut the file is either the old one or the new one, never empty."""
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    if private:
        _chmod_private(tmp)
    os.replace(tmp, path)
    try:                                                   # make the rename itself durable
        dfd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    except OSError:
        pass


def _toml_value(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, list):
        return "[" + ", ".join(_toml_value(x) for x in v) + "]"
    s = str(v).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{s}"'


def _chmod_private(p: Path) -> None:
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass


def load_or_exit(data_dir=None) -> Config:
    try:
        return load(data_dir)
    except ConfigError as e:
        print(f"Configuration error: {e}", file=sys.stderr)
        sys.exit(EXIT_CONFIG)
