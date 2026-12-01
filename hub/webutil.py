"""Shared helpers for API handlers.

Every handler is wrapped with @api(auth=...):
    auth=None        anyone (still CSRF-checked for writes)
    auth="limited"   signed in, including pending users with a limited session (P-18)
    auth="user"      active user, any role (default)
    auth="student" | "validator" | "teacher" | "staff" (teacher or validator)
It loads request.state.user / request.state.session, enforces the CSRF header `X-CHUB: 1` on every
non-GET (S-03), and turns ApiError into JSON {"error": code, ...}. Codes map to texts `errors.<code>`.

Forbidden reads must look like missing ones (S-05): use `not_found()` rather than a 403.
"""
from __future__ import annotations

import functools
import inspect
import json
import logging
import sqlite3
import uuid
from typing import Any, Iterable

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse

from . import disk, security

log = logging.getLogger("chub.api")
SAFE_METHODS = ("GET", "HEAD", "OPTIONS")
LIMITED_ALLOWED = ("/api/me", "/api/logout", "/api/signup", "/api/me/gogs", "/api/state", "/api/texts")
MUST_CHANGE_ALLOWED = ("/api/me", "/api/me/password", "/api/logout", "/api/state")
ROLE_SETS = {
    "user": {"student", "validator", "teacher"},
    "student": {"student"},
    "validator": {"validator"},
    "teacher": {"teacher"},
    "staff": {"teacher", "validator"},
}


class ApiError(Exception):
    def __init__(self, code: str, status: int = 400, **extra: Any):
        super().__init__(code)
        self.code, self.status, self.extra = code, status, extra


def not_found() -> ApiError:
    return ApiError("not_found", 404)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


def ok(data: Any = None, status: int = 200, headers: dict | None = None) -> JSONResponse:
    return JSONResponse({"ok": True} if data is None else data, status_code=status, headers=headers)


def _check(request: Request, auth: str | None) -> None:
    request.state.request_id = uuid.uuid4().hex[:12]
    if request.method not in SAFE_METHODS and request.headers.get("x-chub") != "1":
        raise ApiError("csrf", 403)
    got = security.session_user(request.cookies.get(security.SESSION_COOKIE))
    user, sess = got if got else (None, None)
    request.state.user, request.state.session = user, sess
    if auth is None:
        return
    if user is None:
        raise ApiError("signed_out", 401)
    path = request.url.path
    if user["status"] != "active" or (sess and sess["limited"]):
        if auth != "limited" or not path.startswith(LIMITED_ALLOWED):
            raise ApiError("waiting_for_approval", 403)
        return
    if user["must_change"] and not (path in MUST_CHANGE_ALLOWED and
                                    (request.method in SAFE_METHODS or path != "/api/me")):
        raise ApiError("must_change_password", 403)
    if auth == "limited":
        return
    if user["role"] not in ROLE_SETS[auth]:
        raise ApiError("not_found", 404) if request.method in SAFE_METHODS else ApiError("forbidden", 403)


def _error(e: ApiError) -> JSONResponse:
    headers = {"Retry-After": str(int(e.extra["retry_after"]))} if "retry_after" in e.extra else None
    return JSONResponse({"error": e.code, **e.extra}, status_code=e.status, headers=headers)


NO_DISK_GUARD = ("/api/login", "/api/logout")          # sign-in must still work when the disk is almost full


def _guard_disk(request: Request) -> None:
    """O-35: below 1 GB free the hub is read-only: every write request gets 507."""
    if request.method not in SAFE_METHODS and request.url.path not in NO_DISK_GUARD and disk.level() == "readonly":
        raise ApiError("disk_full", 507)


def require_upload_space() -> None:
    """O-35: below 5 GB free no new uploads (images, zips, models)."""
    if disk.level() != "ok":
        raise ApiError("disk_low", 507)


def db_error_to_api(e: sqlite3.OperationalError) -> ApiError | None:
    """O-37 / O-35: SQLite 'locked' (busy timeout over) → 503 + Retry-After; SQLITE_FULL → 507."""
    msg = str(e).lower()
    if "locked" in msg or "busy" in msg:
        return ApiError("db_busy", 503, retry_after=5)
    if "full" in msg:
        return ApiError("disk_full", 507)
    return None


def api(auth: str | None = "user"):
    def deco(fn):
        if inspect.iscoroutinefunction(fn):
            @functools.wraps(fn)
            async def wrapper(request: Request):
                try:
                    await run_in_threadpool(_check, request, auth)
                    _guard_disk(request)
                    return await fn(request)
                except ApiError as e:
                    return _error(e)
                except sqlite3.OperationalError as e:
                    mapped = db_error_to_api(e)
                    if mapped is None:
                        log.exception("%s %s", request.method, request.url.path)
                        return JSONResponse({"error": "server_error"}, status_code=500)
                    log.warning("%s %s: %s", request.method, request.url.path, e)
                    return _error(mapped)
                except Exception:
                    log.exception("%s %s", request.method, request.url.path)
                    return JSONResponse({"error": "server_error"}, status_code=500)
        else:
            @functools.wraps(fn)
            def wrapper(request: Request):
                try:
                    _check(request, auth)
                    _guard_disk(request)
                    return fn(request)
                except ApiError as e:
                    return _error(e)
                except sqlite3.OperationalError as e:
                    mapped = db_error_to_api(e)
                    if mapped is None:
                        log.exception("%s %s", request.method, request.url.path)
                        return JSONResponse({"error": "server_error"}, status_code=500)
                    log.warning("%s %s: %s", request.method, request.url.path, e)
                    return _error(mapped)
                except Exception:
                    log.exception("%s %s", request.method, request.url.path)
                    return JSONResponse({"error": "server_error"}, status_code=500)
        wrapper.__chub_auth__ = auth
        return wrapper
    return deco


def body(request: Request, limit: int = 1_000_000) -> dict:
    """Parsed JSON object body from a sync handler."""
    import anyio.from_thread
    raw = anyio.from_thread.run(request.body)
    return parse_body(raw, limit)


def parse_body(raw: bytes, limit: int = 1_000_000) -> dict:
    if len(raw) > limit:
        raise ApiError("too_large", 413)
    try:
        data = json.loads(raw or b"{}")
    except ValueError:
        raise ApiError("bad_request")
    if not isinstance(data, dict):
        raise ApiError("bad_request")
    return data


def raw_body(request: Request, limit: int) -> bytes:
    import anyio.from_thread
    if limit > 1_000_000:                                  # a model/zip upload, not an avatar
        require_upload_space()
    raw = anyio.from_thread.run(request.body)
    if len(raw) > limit:
        raise ApiError("too_large", 413)
    return raw


def fields(data: dict, allowed: Iterable[str], required: Iterable[str] = ()) -> dict:
    """Allow-list of body keys (S-08): unknown keys → 400; missing required → 400."""
    allowed = set(allowed)
    extra = set(data) - allowed
    if extra:
        raise ApiError("unknown_fields", 400, fields=sorted(extra))
    missing = [k for k in required if k not in data or data[k] in (None, "")]
    if missing:
        raise ApiError("missing_fields", 400, fields=missing)
    return data


def int_arg(request: Request, name: str, default: int | None = None, lo: int | None = None,
            hi: int | None = None) -> int | None:
    v = request.query_params.get(name)
    if v is None or v == "":
        return default
    try:
        v = int(v)
    except ValueError:
        raise ApiError("bad_request")
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    return v


def path_int(request: Request, name: str) -> int:
    try:
        return int(request.path_params[name])
    except (KeyError, ValueError):
        raise not_found()


def require_password(user: dict, given: str | None) -> None:
    """Sensitive teacher actions need the password again (S-13, P-03, P-26)."""
    if not given or not security.verify_password(given, user["pw_hash"]):
        raise ApiError("password_wrong", 403)
