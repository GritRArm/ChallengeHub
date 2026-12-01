"""The web application: routes, security headers, host check, SPA, static files, background services."""
from __future__ import annotations

import contextlib
import ipaddress
import logging
import mimetypes
import os
import threading
import time
from pathlib import Path

from starlette.applications import Starlette
from starlette.middleware.gzip import GZipMiddleware
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import VERSION, db, security
from .blobs import BlobStore
from .config import STATIC_DIR, Config

log = logging.getLogger("chub.app")

for ext, mt in ((".js", "text/javascript"), (".mjs", "text/javascript"), (".css", "text/css"),
                (".json", "application/json"), (".svg", "image/svg+xml"), (".webp", "image/webp"),
                (".woff2", "font/woff2"), (".ico", "image/x-icon")):
    mimetypes.add_type(mt, ext)

CSP_TEMPLATE = ("default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; "
                "script-src 'self'{hashes}; connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; "
                "frame-ancestors 'none'; form-action 'self'")
_csp_cache: dict = {"mtime": None, "value": CSP_TEMPLATE.format(hashes="")}


def csp() -> str:
    """Strict CSP. The page's small inline boot script (applies the saved theme before the first paint) is
    allowed by its sha256 hash only — no 'unsafe-inline' for scripts. Recomputed when index.html changes."""
    import base64
    import hashlib
    import re
    idx = STATIC_DIR / "index.html"
    try:
        mtime = idx.stat().st_mtime
    except OSError:
        return _csp_cache["value"]
    if _csp_cache["mtime"] != mtime:
        html = idx.read_text(encoding="utf-8")
        hashes = []
        for body in re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html, re.S | re.I):
            if body.strip():
                h = base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode()
                hashes.append(f" 'sha256-{h}'")
        _csp_cache.update(mtime=mtime, value=CSP_TEMPLATE.format(hashes="".join(hashes)))
    return _csp_cache["value"]


CSP = CSP_TEMPLATE.format(hashes="")
NO_GZIP = ("/api/blob/", "/api/attachments/", "/api/admin/backup")   # JPEG/WebP and encrypted zips gain nothing


def _host_ok(host_header: str, extra: list[str]) -> bool:
    """S-12 DNS-rebinding guard: IP literals, localhost and configured names only."""
    host = (host_header or "").rsplit(":", 1)[0].strip("[]").lower() if host_header else ""
    if not host:
        return False
    if host in ("localhost", "testserver") or host in extra:
        return True
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


class Headers:
    def __init__(self, app, allowed_hosts_fn):
        self.app = app
        self.gz = GZipMiddleware(app, minimum_size=800)
        self.allowed_hosts_fn = allowed_hosts_fn

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers") or [])
        if not _host_ok(headers.get(b"host", b"").decode("latin-1"), self.allowed_hosts_fn()):
            resp = PlainTextResponse("Unknown host name. Open the hub by its IP address.", status_code=421)
            return await resp(scope, receive, send)
        path = scope.get("path", "")

        async def send2(msg):
            if msg["type"] == "http.response.start":
                h = msg.setdefault("headers", [])
                h += [(b"x-content-type-options", b"nosniff"), (b"x-frame-options", b"DENY"),
                      (b"referrer-policy", b"same-origin"), (b"content-security-policy", csp().encode()),
                      (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                      (b"x-chub-version", VERSION.encode())]
                if path.startswith("/api/") and not any(k.lower() == b"cache-control" for k, _ in h):
                    h.append((b"cache-control", b"no-store"))
            await send(msg)

        app = self.app if path.startswith(NO_GZIP) else self.gz
        await app(scope, receive, send2)


class AppStatic(StaticFiles):
    """Hashed build assets are immutable; everything else revalidates (O-45)."""

    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        if path.startswith("app/assets/"):
            resp.headers["cache-control"] = "public, max-age=31536000, immutable"
        else:
            resp.headers["cache-control"] = "no-cache"
        return resp


def spa(request):
    index = STATIC_DIR / "index.html"
    if not index.exists():
        return PlainTextResponse("The web page is not built yet (run the web build).", status_code=503)
    return FileResponse(index, headers={"Cache-Control": "no-cache"})


def health(request):
    st = request.app.state
    return JSONResponse({"ok": True, "version": VERSION, "uptime_s": int(time.time() - st.started)})


def site_timezone(cfg: Config) -> str:
    if cfg.timezone:
        return cfg.timezone
    with contextlib.suppress(OSError):
        tz = Path("/etc/timezone").read_text().strip()
        if tz:
            return tz
    with contextlib.suppress(OSError):
        link = os.readlink("/etc/localtime")
        if "zoneinfo/" in link:
            return link.split("zoneinfo/", 1)[1]
    return "UTC"


SECRET_WORDS = ("token", "secret", "password", "passphrase")


def _config_view(text: str) -> dict:
    """config.toml as {"section.key": value} with secrets replaced by a marker (never logged, A-09)."""
    import tomllib
    flat: dict = {}
    for sec, vals in tomllib.loads(text).items():
        for k, v in (vals.items() if isinstance(vals, dict) else [("", vals)]):
            name = f"{sec}.{k}" if k else sec
            flat[name] = "(secret)" if any(w in k.lower() for w in SECRET_WORDS) and v else v
    return flat


def _config_diff(old: dict | None, new: dict) -> tuple[dict, dict]:
    """(before, after) holding only the keys that differ."""
    old = old or {}
    keys = [k for k in sorted(set(old) | set(new)) if old.get(k) != new.get(k)]
    return {k: old.get(k) for k in keys}, {k: new.get(k) for k in keys}


def _log_start(cfg: Config) -> None:
    """A-10: every start is audited. A-09: config.toml changed outside the site → audited with the changed keys
    (before/after; the bot token is redacted and never logged)."""
    import hashlib
    from . import audit
    try:
        text = cfg.path("config.toml").read_text(encoding="utf-8-sig")
        lines = [l for l in text.splitlines() if not l.strip().startswith(("bot_token", "passphrase"))]   # set from the site
        h = hashlib.sha256("\n".join(lines).encode()).hexdigest()
        prev = db.one("SELECT value FROM meta WHERE key='config_hash'")
        view = None
        try:
            view = _config_view(text)
        except Exception:
            log.warning("config.toml could not be read for the change log")
        snap = db.one("SELECT value FROM meta WHERE key='config_view'")
        if prev is None:
            db.run("INSERT INTO meta(key, value) VALUES('config_hash', ?)", (h,))
        elif prev["value"] != h:
            db.run("UPDATE meta SET value=? WHERE key='config_hash'", (h,))
            before, after = _config_diff(db.loads(snap["value"]) if snap else None, view or {})
            audit.log("config.changed_outside_site", object_kind="config", object_id="config.toml",
                      before=before or None, after=after or None)
        if view is not None:
            db.run("INSERT INTO meta(key, value) VALUES('config_view', ?) ON CONFLICT(key) DO UPDATE SET "
                   "value=excluded.value", (db.dumps(view),))
        audit.log("system.start", object_kind="system", object_id=VERSION)
    except Exception:
        log.exception("start log")


def create_app(cfg: Config, *, start_background: bool = True) -> Starlette:
    from .api import all_routes

    @contextlib.asynccontextmanager
    async def lifespan(app):
        st = app.state
        st.cfg, st.started = cfg, time.time()
        db.init(cfg.db_path)
        st.blobs = BlobStore(cfg.path("blobs"))
        from . import app_state, runslots
        app_state.init(cfg, st.blobs)
        runslots.init(cfg.eval_cores or None)
        if cfg.demo:
            from .demo import sim
            sim.install()                                        # DEMO ONLY: simulated sandbox + Gogs
        from . import machine
        alive = None
        try:
            alive = machine.check_engine()                       # O-18: the hub starts even if the engine is down
            if alive is False:
                log.warning("The container engine does not answer: 'Sandbox down' until it is back.")
        except Exception:
            log.exception("engine check at start")
        if start_background and alive:
            try:                                                 # O-36 / L-30: orphan containers of a crashed hub (own label only)
                from .sandbox.engine import Engine
                eng = app_state.engine()
                if isinstance(eng, Engine) and (n := eng.prune_leftovers()):
                    log.warning("Removed %d orphan sandbox container(s) left by an earlier run.", n)
            except Exception:
                log.exception("orphan container cleanup")
        st.setup_lock = threading.Lock()
        st.site_tz = site_timezone(cfg)
        st.stop = threading.Event()
        _log_start(cfg)
        code = security.ensure_setup_code(cfg.data_dir)
        if code:
            log.warning("No teacher account yet. Setup code: %s  (also in %s)", code,
                        security.setup_code_path(cfg.data_dir))
        if start_background:
            from . import background
            background.start(app)
        log.info("Challenge Hub %s ready on port %s", VERSION, cfg.port)
        yield
        st.stop.set()
        if start_background:
            from . import background
            background.stop(app)

    routes = [Route("/api/health", health)] + all_routes()
    routes.append(Route("/api/{rest:path}", lambda r: JSONResponse({"error": "not_found"}, 404),
                        methods=["GET", "POST", "PATCH", "DELETE", "PUT"]))
    routes.append(Mount("/static", AppStatic(directory=str(STATIC_DIR), check_dir=False), name="static"))
    routes.append(Route("/{rest:path}", spa, methods=["GET"]))
    app = Starlette(routes=routes, lifespan=lifespan)

    def allowed_hosts():
        try:
            return [h.lower() for h in db.get_setting("allowed_hosts", [])]
        except Exception:
            return []

    return Headers(app, allowed_hosts)
