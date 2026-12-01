"""Gogs API v1 client + URL parsing + `.verify` ownership check (G-01…G-27, GR-16/17, O-17, O-30, O-31).

Facts this module relies on (all verified on gogs/gogs:0.14.4, see docs/gogs-facts.md):
* Token only in the header `Authorization: token <t>`. A token in the query string is ignored (the call
  is anonymous). A *bad* token is NOT rejected on public endpoints (200 as anonymous) and gives 404 for a
  private repo; 401 comes only from endpoints that need a login (`/user`, `/user/repos`, `…/branches`).
  So "token rejected" (G-25) is detected with `whoami()`, which the watch runs at the start of each poll.
* `GET /orgs/<name>` answers 200 for a *user* too; an org is told apart by its (never empty) teams list.
* `GET …/branches` is a 500 on an empty repository (JSON field `empty` is true) — handled in `heads()`.
* `GET …/raw/<ref>/<path>` serves a branch name or a SHA (also SHAs no longer reachable); a directory is a 500.

Design rules:
* stdlib only (`http.client`), never the environment proxies (O-17), connect timeout 3 s and read timeout
  20 s (G-24) — `http.client` lets us set them separately, urllib does not.
* The token never appears in a URL, a log line or an exception text (G-27): every error text is passed
  through `redact()`.
* Errors are typed (`GogsError.code`): not_found, unauthorized (401, G-25), forbidden (403, G-26),
  unreachable (O-30), bad_response. Callers show text keys, never `str(exc)`.
"""
from __future__ import annotations

import http.client
import json
import re
import secrets
import socket
import ssl
import time
import urllib.parse
from dataclasses import dataclass, field
from typing import Callable, Iterable

CONNECT_TIMEOUT = 3.0
READ_TIMEOUT = 20.0
RETRY_PAUSE = 0.5
MAX_JSON_BYTES = 8 * 1024 * 1024


# ============================================================================================ errors
class GogsError(Exception):
    """Base class. `code` is a stable machine key; `status` the HTTP status when there was one."""
    code = "gogs_error"

    def __init__(self, message: str = "", *, status: int | None = None, token: str = ""):
        self.status = status
        self.detail = redact(message, token)
        super().__init__(self.detail)


class NotFound(GogsError):
    code = "not_found"          # 404: wrong name, deleted, or private without access (G-10)


class Unauthorized(GogsError):
    code = "unauthorized"       # 401: the bot token is rejected (G-25, O-31)


class Forbidden(GogsError):
    code = "forbidden"          # 403: bot disabled, or not allowed (G-26)


class Unreachable(GogsError):
    code = "unreachable"        # connect/read timeout, refused, DNS, 502/503/504 (G-24, O-30)


class BadResponse(GogsError):
    code = "bad_response"       # 5xx, redirects, not JSON, unexpected shape


class TooLarge(GogsError):
    code = "too_large"          # raw file bigger than the caller's limit


_HEX40 = re.compile(r"\b[0-9a-f]{40}\b")


def redact(text: str, token: str = "") -> str:
    """Remove the bot token (and anything shaped like a Gogs token) from a text (G-27)."""
    text = str(text)
    if token:
        text = text.replace(token, "…" + token[-4:] if len(token) > 8 else "…")
        text = text.replace(urllib.parse.quote(token, safe=""), "…")
    text = re.sub(r"(?i)(authorization:\s*\w+\s+)\S+", r"\1…", text)
    text = re.sub(r"(?i)(token[=:\s]+)[0-9a-f]{40}", r"\1…", text)
    return text


def mask_token(token: str) -> str:
    """What the UI may show: '…ab12' (G-27)."""
    return "…" + token[-4:] if len(token) >= 8 else ""


# ============================================================================================ models
@dataclass(frozen=True)
class GogsUser:
    id: int
    name: str                # canonical spelling
    full_name: str = ""
    avatar_url: str = ""


@dataclass(frozen=True)
class Owner:
    kind: str                # "user" | "org"
    id: int
    name: str                # canonical


@dataclass(frozen=True)
class RepoInfo:
    id: int
    name: str
    owner_id: int
    owner_name: str
    private: bool
    empty: bool
    fork: bool
    parent: dict | None
    mirror: bool
    default_branch: str
    size: int
    can_pull: bool
    can_push: bool
    can_admin: bool
    html_url: str = ""
    raw: dict = field(default_factory=dict, compare=False, repr=False)


@dataclass(frozen=True)
class Branch:
    name: str
    sha: str
    message: str = ""
    timestamp: str = ""


# ============================================================================================ client
class GogsClient:
    """One Gogs server. Thread-safe: no state is shared between calls (a connection per request)."""

    def __init__(self, base_url: str, token: str = "", *, aliases: Iterable[str] = (),
                 connect_timeout: float = CONNECT_TIMEOUT, read_timeout: float = READ_TIMEOUT,
                 retries: int = 1, sleep: Callable[[float], None] = time.sleep):
        u = urllib.parse.urlsplit(base_url.strip())
        if u.scheme not in ("http", "https") or not u.hostname:
            raise ValueError("bad Gogs base_url")
        self.base_url = f"{u.scheme}://{u.netloc}{u.path.rstrip('/')}"
        self.scheme, self.host = u.scheme, u.hostname
        self.port = u.port or (443 if u.scheme == "https" else 80)
        self.prefix = u.path.rstrip("/")
        self.token = token
        self.aliases = list(aliases)
        self.connect_timeout, self.read_timeout = connect_timeout, read_timeout
        self.retries = retries
        self._sleep = sleep

    # ---------------------------------------------------------------------------------- transport
    def _conn(self) -> http.client.HTTPConnection:
        if self.scheme == "https":
            c: http.client.HTTPConnection = http.client.HTTPSConnection(
                self.host, self.port, timeout=self.connect_timeout, context=ssl.create_default_context())
        else:
            c = http.client.HTTPConnection(self.host, self.port, timeout=self.connect_timeout)
        return c

    def request(self, method: str, path: str, *, body: bytes | None = None, headers: dict | None = None,
                max_bytes: int = MAX_JSON_BYTES, basic: tuple[str, str] | None = None,
                retries: int | None = None) -> tuple[int, dict, bytes]:
        """One HTTP exchange with the G-24 retry (connection problems and 502/503/504 only).
        Returns (status, headers, body). Raises Unreachable / TooLarge; other statuses are the caller's."""
        h = {"Accept": "application/json", "User-Agent": "challenge-hub", "Connection": "close"}
        if self.token and not basic:
            h["Authorization"] = f"token {self.token}"
        if basic:
            import base64
            h["Authorization"] = "Basic " + base64.b64encode(f"{basic[0]}:{basic[1]}".encode()).decode()
        h.update(headers or {})
        tries = 1 + (self.retries if retries is None else retries)
        last: Exception | None = None
        for i in range(tries):
            try:
                st, hd, data = self._once(method, self.prefix + path, body, h, max_bytes)
            except TooLarge:
                raise
            except (OSError, http.client.HTTPException, ssl.SSLError) as e:
                last = e
            else:
                if st in (502, 503, 504):
                    last = OSError(f"HTTP {st}")
                else:
                    return st, hd, data
            if i + 1 < tries:
                self._sleep(RETRY_PAUSE)
        what = "timeout" if isinstance(last, (socket.timeout, TimeoutError)) else type(last).__name__
        raise Unreachable(f"Gogs at {self.host}:{self.port} unreachable ({what}: {last})", token=self.token)

    def _once(self, method, path, body, headers, max_bytes) -> tuple[int, dict, bytes]:
        c = self._conn()
        try:
            c.connect()                                  # connect timeout
            if c.sock is not None:
                c.sock.settimeout(self.read_timeout)     # then the read timeout
            c.request(method, path, body=body, headers=headers)
            r = c.getresponse()
            out = bytearray()
            while True:
                chunk = r.read(65536)
                if not chunk:
                    break
                out += chunk
                if len(out) > max_bytes:
                    raise TooLarge(f"response larger than {max_bytes} bytes", token=self.token)
            return r.status, {k.lower(): v for k, v in r.getheaders()}, bytes(out)
        finally:
            c.close()

    def _api(self, method: str, path: str, *, body: dict | None = None, ok: tuple[int, ...] = (200,),
             retries: int | None = None, max_bytes: int = MAX_JSON_BYTES) -> tuple[int, bytes]:
        data = json.dumps(body).encode() if body is not None else None
        hdr = {"Content-Type": "application/json"} if body is not None else {}
        st, _hd, raw = self.request(method, "/api/v1" + path, body=data, headers=hdr, retries=retries,
                                    max_bytes=max_bytes)
        if st in ok:
            return st, raw
        self._raise_status(st, raw, path)
        raise AssertionError("unreachable")

    def _raise_status(self, st: int, raw: bytes, path: str) -> None:
        snippet = raw[:200].decode("utf-8", "replace") if not raw.lstrip().startswith(b"<") else ""
        msg = f"{st} for {path}: {snippet}".strip()
        if st == 404:
            raise NotFound(msg, status=st, token=self.token)
        if st == 401:
            raise Unauthorized(msg, status=st, token=self.token)
        if st == 403:
            raise Forbidden(msg, status=st, token=self.token)
        raise BadResponse(msg, status=st, token=self.token)

    def _json(self, method: str, path: str, **kw):
        _st, raw = self._api(method, path, **kw)
        try:
            return json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise BadResponse(f"not JSON from {path}", token=self.token) from None

    # -------------------------------------------------------------------------------------- users
    @staticmethod
    def _quote(name: str) -> str:
        return urllib.parse.quote(name, safe="")

    def whoami(self) -> GogsUser:
        """The account the token belongs to. 401 = token rejected (G-25)."""
        d = self._json("GET", "/user")
        return _user(d)

    def get_user(self, name: str) -> GogsUser:
        """`/users/<name>` answers for users AND organizations (G-02: canonical spelling and id)."""
        return _user(self._json("GET", f"/users/{self._quote(name)}"))

    def is_org(self, name: str) -> bool:
        """An organization always has its 'Owners' team; for a user `/orgs/<u>/teams` is an empty list."""
        try:
            teams = self._json("GET", f"/orgs/{self._quote(name)}/teams")
        except NotFound:
            return False
        return isinstance(teams, list) and len(teams) > 0

    def get_org(self, name: str) -> GogsUser:
        """The organization `name`; NotFound when it does not exist OR is a user account (GR-16)."""
        u = self.get_user(name)
        if not self.is_org(u.name):
            raise NotFound(f"{name} is a user, not an organization", status=404)
        return u

    def resolve_owner(self, name: str) -> Owner:
        """(kind, id, canonical name) of a user or org; NotFound if neither (G-03, G-04, GR-16)."""
        u = self.get_user(name)
        return Owner("org" if self.is_org(u.name) else "user", u.id, u.name)

    def list_user_orgs(self, user: str) -> list[GogsUser]:
        """Organizations `user` is a PUBLIC member of (private memberships are not listed, GR-20)."""
        d = self._json("GET", f"/users/{self._quote(user)}/orgs")
        return [_user(x) for x in d] if isinstance(d, list) else []

    # -------------------------------------------------------------------------------------- repos
    def get_repo(self, owner: str, repo: str) -> RepoInfo:
        d = self._json("GET", f"/repos/{self._quote(owner)}/{self._quote(repo)}")
        return _repo(d)

    def list_branches(self, owner: str, repo: str) -> list[Branch]:
        d = self._json("GET", f"/repos/{self._quote(owner)}/{self._quote(repo)}/branches")
        if not isinstance(d, list):
            raise BadResponse("branches is not a list", token=self.token)
        return [_branch(x) for x in d]

    def heads(self, owner: str, repo: str, info: RepoInfo | None = None) -> list[Branch]:
        """Branch heads; [] for an empty repository (where Gogs answers the branches call with a 500)."""
        info = info or self.get_repo(owner, repo)
        if info.empty:
            return []
        try:
            return self.list_branches(owner, repo)
        except BadResponse as e:
            if e.status == 500 and self.get_repo(owner, repo).empty:
                return []
            raise

    def get_branch(self, owner: str, repo: str, branch: str) -> Branch:
        p = urllib.parse.quote(branch, safe="/")
        return _branch(self._json("GET", f"/repos/{self._quote(owner)}/{self._quote(repo)}/branches/{p}"))

    def get_raw(self, owner: str, repo: str, ref: str, path: str, max_bytes: int = 64 * 1024) -> bytes:
        """File content at a branch or SHA. NotFound if absent; TooLarge past `max_bytes`; a directory
        (Gogs answers 500) is a BadResponse."""
        p = "/".join(urllib.parse.quote(s, safe="") for s in path.split("/"))
        r = urllib.parse.quote(ref, safe="/")
        st, _hd, raw = self.request("GET", f"/api/v1/repos/{self._quote(owner)}/{self._quote(repo)}/raw/{r}/{p}",
                                    headers={"Accept": "*/*"}, max_bytes=max_bytes)
        if st == 200:
            return raw
        self._raise_status(st, raw, f"raw/{ref}/{path}")
        raise AssertionError("unreachable")

    def list_dir(self, owner: str, repo: str, path: str = "", ref: str = "") -> list[dict]:
        """`contents` listing of a directory ([{type,name,path}]). Used for `.verify` near-miss hints."""
        p = "/".join(urllib.parse.quote(s, safe="") for s in path.split("/") if s)
        q = f"?ref={urllib.parse.quote(ref, safe='')}" if ref else ""
        d = self._json("GET", f"/repos/{self._quote(owner)}/{self._quote(repo)}/contents/{p}{q}")
        return d if isinstance(d, list) else []

    def check_collaborator(self, owner: str, repo: str, user: str) -> bool:
        """True/False if `user` is a collaborator. Needs a token with admin rights on the repo: for the
        bot's own token Gogs answers 403 (-> Forbidden); use `get_repo().can_pull` for 'do I have access'."""
        st, _raw = self._api("GET", f"/repos/{self._quote(owner)}/{self._quote(repo)}/collaborators/"
                             f"{self._quote(user)}", ok=(204, 404, 422))
        return st == 204

    # ------------------------------------------------------------------------------------ health
    def health(self, probe_repo: tuple[str, str] | None = None) -> dict:
        """Everything the selftest and the poll's first step need (G-25, G-26, O-30, O-31):
        {"reachable","token_ok","bot","git_http","error"}. Never raises."""
        out = {"reachable": False, "token_ok": False, "bot": "", "git_http": None, "error": ""}
        try:
            me = self.whoami()
            out.update(reachable=True, token_ok=True, bot=me.name)
        except Unauthorized as e:
            out.update(reachable=True, error="unauthorized", detail=e.detail)
        except Forbidden as e:
            out.update(reachable=True, error="forbidden", detail=e.detail)
        except Unreachable as e:
            out.update(error="unreachable", detail=e.detail)
        except GogsError as e:
            out.update(reachable=True, error=e.code, detail=e.detail)
        if out["token_ok"] and probe_repo:
            out["git_http"] = self.git_http_ok(*probe_repo)
        return out

    def git_http_ok(self, owner: str, repo: str) -> bool:
        """Is git over HTTP answering for this repo (G-26)? Uses basic auth like dulwich does."""
        try:
            me = self.whoami()
            st, hd, _ = self.request(
                "GET", f"/{self._quote(owner)}/{self._quote(repo)}.git/info/refs?service=git-upload-pack",
                basic=(me.name, self.token), headers={"Accept": "*/*"}, max_bytes=1 << 20)
        except GogsError:
            return False
        return st == 200 and "git-upload-pack" in hd.get("content-type", "")


def _user(d) -> GogsUser:
    try:
        return GogsUser(int(d["id"]), str(d.get("username") or d.get("login")), str(d.get("full_name") or ""),
                        str(d.get("avatar_url") or ""))
    except (KeyError, TypeError, ValueError):
        raise BadResponse("unexpected user JSON") from None


def _repo(d) -> RepoInfo:
    try:
        perm = d.get("permissions") or {}
        return RepoInfo(
            id=int(d["id"]), name=str(d["name"]), owner_id=int(d["owner"]["id"]),
            owner_name=str(d["owner"].get("username") or d["owner"].get("login")),
            private=bool(d.get("private")), empty=bool(d.get("empty")), fork=bool(d.get("fork")),
            parent=d.get("parent") or None, mirror=bool(d.get("mirror")),
            default_branch=str(d.get("default_branch") or ""), size=int(d.get("size") or 0),
            can_pull=bool(perm.get("pull")), can_push=bool(perm.get("push")), can_admin=bool(perm.get("admin")),
            html_url=str(d.get("html_url") or ""), raw=d)
    except (KeyError, TypeError, ValueError):
        raise BadResponse("unexpected repo JSON") from None


def _branch(d) -> Branch:
    try:
        c = d["commit"]
        return Branch(str(d["name"]), str(c["id"]), str(c.get("message") or ""), str(c.get("timestamp") or ""))
    except (KeyError, TypeError):
        raise BadResponse("unexpected branch JSON") from None


# ================================================================================ retry back-off
BACKOFF_STEPS = (60, 120, 300, 600, 900)       # G-24: 1 … 15 minutes


def backoff_delay(failures: int) -> float:
    """Seconds to wait after `failures` consecutive Gogs failures (0 -> no wait)."""
    if failures <= 0:
        return 0.0
    return float(BACKOFF_STEPS[min(failures, len(BACKOFF_STEPS)) - 1])


# =========================================================================================== URLs
class GogsUrlError(ValueError):
    """`code` is a text key suffix: errors.gogs_url.<code>."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class ParsedUrl:
    owner: str
    repo: str | None = None


_NAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,100}$")
# top-level Gogs routes that are not a user/org profile
_RESERVED = {"explore", "user", "org", "admin", "api", "issues", "pulls", "assets", "avatars", "attachments",
             "repo", "install", "debug", "-", "img", "css", "js", "less", "plugins", "fonts", "favicon.ico",
             "robots.txt", "swagger", "webhooks", "login", "logout", "notifications", "milestones"}
_ZERO_WIDTH = dict.fromkeys(map(ord, "﻿​‌‍⁠ "), " ")


def _host_key(scheme: str, hostport: str) -> str:
    h = hostport.lower()
    default = {"http": ":80", "https": ":443"}.get(scheme, "")
    if default and h.endswith(default):
        h = h[: -len(default)]
    return h


def known_hosts(base_url: str, aliases: Iterable[str] = ()) -> set[str]:
    out = set()
    for u in (base_url, *aliases):
        p = urllib.parse.urlsplit(u.strip())
        if p.hostname:
            port = p.port
            hp = p.hostname.lower() + (f":{port}" if port and port not in (80, 443) else "")
            out.add(hp)
            if port in (80, 443):
                out.add(p.hostname.lower())
    return out


def parse_gogs_url(text: str, base_url: str, aliases: Iterable[str] = ()) -> ParsedUrl:
    """What a student types -> (owner, optional repo). G-01…G-04.

    Accepted: `alice`, `alice/tv`, `http://host:3000/alice`, `https://host/alice/tv.git`,
    `host:3000/alice/tv/src/master/miner.py`, trailing slashes/spaces, `?query`, `#fragment`.
    The host must be the configured host or an alias (compared with default ports normalised).
    The letter case is NOT normalised here: the API resolves the canonical name (G-02)."""
    t = (text or "").translate(_ZERO_WIDTH).strip()
    if not t:
        raise GogsUrlError("empty")
    hosts = known_hosts(base_url, aliases)
    scheme = ""
    m = re.match(r"^([A-Za-z][A-Za-z0-9+.\-]*)://", t)
    if m:
        scheme = m.group(1).lower()
        if scheme not in ("http", "https"):
            raise GogsUrlError("bad_scheme")
        p = urllib.parse.urlsplit(t)
        if p.username or p.password:
            raise GogsUrlError("credentials_in_url")        # never echo or store them
        try:
            port = p.port
        except ValueError:
            raise GogsUrlError("bad_url") from None
        if not p.hostname:
            raise GogsUrlError("bad_url")
        hp = p.hostname.lower() + (f":{port}" if port and port != {"http": 80, "https": 443}[scheme] else "")
        if hp not in hosts:
            raise GogsUrlError("wrong_host")
        path = p.path
    else:
        t = re.split(r"[?#]", t, 1)[0]
        first, _, rest = t.partition("/")
        if first.lower() in hosts:
            path = "/" + rest
        elif ":" in first or re.match(r"^\d{1,3}(\.\d{1,3}){3}$", first):
            raise GogsUrlError("wrong_host")            # an address of some other machine
        else:
            path = "/" + t
    parts = [s for s in urllib.parse.unquote(path).split("/") if s]
    if not parts:
        raise GogsUrlError("no_owner")
    if any(x in (".", "..") for x in parts):
        raise GogsUrlError("bad_name")
    owner = parts[0]
    if owner.lower() in _RESERVED or owner in (".", "..") or not _NAME_RE.match(owner):
        raise GogsUrlError("bad_name")
    repo = None
    if len(parts) > 1:
        repo = parts[1]
        if repo.lower().endswith(".git"):
            repo = repo[:-4]
        if not repo or repo in (".", "..") or not _NAME_RE.match(repo):
            raise GogsUrlError("bad_name")
    return ParsedUrl(owner, repo)


# ====================================================================================== verify code
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"        # no 0 O 1 I (G-06)
_CODE_RE = re.compile(r"CHUB-([A-Z2-9]{4})-([A-Z2-9]{4})")
CODE_VALID_DAYS = 7


def generate_code(rng=None) -> str:
    """`CHUB-XXXX-XXXX` from a 32-letter alphabet (40 bits)."""
    pick = (rng or secrets.SystemRandom()).choice
    s = "".join(pick(CODE_ALPHABET) for _ in range(8))
    return f"CHUB-{s[:4]}-{s[4:]}"


def normalize(text: str) -> str:
    """Case, whitespace, BOM and CRLF do not matter (G-06): upper-case, no space/zero-width characters."""
    if text.startswith("﻿"):
        text = text[1:]
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.translate({ord(c): None for c in "﻿​‌‍⁠"})
    return re.sub(r"\s+", "", text).upper()


def find_codes(text: str) -> list[str]:
    """All `CHUB-XXXX-XXXX` codes in a file, after normalisation. O/0 and I/1 confusion is tolerated
    for the reader's sake: 0->O and 1->I are mapped back is NOT done (the alphabet has none of them)."""
    return [f"CHUB-{a}-{b}" for a, b in _CODE_RE.findall(normalize(text))]


# Message keys (static/texts/en.json -> errors.verify.<key>); params travel with them.
V_OK = "verify.ok"
V_REPO_NOT_FOUND = "verify.repo_not_found"          # G-10  params: owner, repo
V_OWNER_MISMATCH = "verify.owner_mismatch"          # G-11/GR-17  params: repo_owner, claimed
V_REPO_EMPTY = "verify.repo_empty"                  # G-17
V_FILE_MISSING = "verify.file_missing"              # G-09  params: branch, path
V_FILE_EMPTY = "verify.file_empty"
V_FILE_TOO_BIG = "verify.file_too_big"
V_NO_CODE = "verify.no_code_in_file"                # file exists but holds no CHUB-… code
V_WRONG_CODE = "verify.wrong_code"                  # G-07  params: current
V_REPLACED_CODE = "verify.replaced_code"            # G-07 (an older code of this subject)  params: current
V_EXPIRED = "verify.expired"                        # G-08
V_NO_ACTIVE_CODE = "verify.no_active_code"
V_GOGS_DOWN = "verify.gogs_unreachable"             # O-30
V_TOKEN_BAD = "verify.token_rejected"               # G-25
V_FORBIDDEN = "verify.bot_forbidden"                # G-26
V_NOT_ENTRANT_KIND = "verify.owner_kind_mismatch"   # org entered as user (G-04) / user as org (GR-16)

H_WRONG_NAME = "hint.wrong_file_name"               # params: path
H_SUBFOLDER = "hint.in_subfolder"                   # params: path
H_OTHER_BRANCH = "hint.on_other_branch"             # params: branch
H_PRIVATE_NO_ACCESS = "hint.private_needs_bot"      # G-10 text for 404


@dataclass
class VerifyResult:
    ok: bool
    key: str
    params: dict = field(default_factory=dict)
    hints: list[tuple[str, dict]] = field(default_factory=list)
    repo: RepoInfo | None = None
    used_code: str = ""


_NEAR_NAMES = ("verify", "verify.txt", ".verify.txt", ".verify.md", "verify.md", ".verify.text", "_verify", ".verfy",
               ".verify ", "CHUB.txt")


def _near_miss_hints(client: GogsClient, owner: str, repo: str, branch: str, branches: list[Branch],
                     path: str) -> list[tuple[str, dict]]:
    hints: list[tuple[str, dict]] = []
    try:
        root = client.list_dir(owner, repo, "", ref=branch)
    except GogsError:
        root = []
    names = {e.get("name", ""): e for e in root}
    low_target = path.lower().strip(".")
    for n, e in names.items():
        if e.get("type") == "file" and n != path and (
                n.lower().strip(". ").startswith(low_target) or n.lower().replace(".", "") == "verify"
                or n in _NEAR_NAMES):
            hints.append((H_WRONG_NAME, {"path": n}))
    for n, e in list(names.items())[:20]:
        if e.get("type") == "dir":
            try:
                sub = client.list_dir(owner, repo, n, ref=branch)
            except GogsError:
                continue
            if any(s.get("name") == path for s in sub):
                hints.append((H_SUBFOLDER, {"path": f"{n}/{path}"}))
    for b in branches:
        if b.name == branch:
            continue
        try:
            client.get_raw(owner, repo, b.name, path, max_bytes=4096)
            hints.append((H_OTHER_BRANCH, {"branch": b.name}))
        except GogsError:
            pass
    return hints[:6]


def check_verify_file(client: GogsClient, owner: str, repo: str, *, expected_code: str, claimed_id: int,
                      old_codes: Iterable[str] = (), code_expired: bool = False,
                      path: str = ".verify", max_bytes: int = 4096) -> VerifyResult:
    """Read `<path>` from the default branch of owner/repo and decide (G-06…G-11, GR-17).

    claimed_id: the Gogs numeric id the hub entity claims (user id, or org id in group mode).
    expected_code: the entity's current code (state active); code_expired=True when it ran out (G-08, the
    caller then issues a new one). old_codes: replaced/used codes of the same entity (G-07 wording).
    The result carries message keys + params only; the caller maps them to texts."""
    try:
        info = client.get_repo(owner, repo)
    except NotFound:
        return VerifyResult(False, V_REPO_NOT_FOUND, {"owner": owner, "repo": repo},
                            [(H_PRIVATE_NO_ACCESS, {})])
    except Unauthorized:
        return VerifyResult(False, V_TOKEN_BAD)
    except Forbidden:
        return VerifyResult(False, V_FORBIDDEN)
    except GogsError:
        return VerifyResult(False, V_GOGS_DOWN)
    if info.owner_id != claimed_id:                     # G-11: a collaborator wrote it, or wrong repo
        return VerifyResult(False, V_OWNER_MISMATCH,
                            {"repo_owner": info.owner_name, "claimed": claimed_id}, repo=info)
    if info.empty or not info.default_branch:
        return VerifyResult(False, V_REPO_EMPTY, repo=info)
    branch = info.default_branch
    try:
        raw = client.get_raw(owner, repo, branch, path, max_bytes=max_bytes)
    except NotFound:
        try:
            branches = client.heads(owner, repo, info)
        except GogsError:
            branches = []
        hints = _near_miss_hints(client, owner, repo, branch, branches, path)
        return VerifyResult(False, V_FILE_MISSING, {"branch": branch, "path": path}, hints, repo=info)
    except TooLarge:
        return VerifyResult(False, V_FILE_TOO_BIG, {"path": path}, repo=info)
    except Unauthorized:
        return VerifyResult(False, V_TOKEN_BAD, repo=info)
    except Forbidden:
        return VerifyResult(False, V_FORBIDDEN, repo=info)
    except Unreachable:
        return VerifyResult(False, V_GOGS_DOWN, repo=info)
    except GogsError:
        return VerifyResult(False, V_FILE_MISSING, {"branch": branch, "path": path}, repo=info)
    text = raw.decode("utf-8", "replace")
    if not text.strip():
        return VerifyResult(False, V_FILE_EMPTY, {"branch": branch, "path": path}, repo=info)
    found = find_codes(text)
    want = normalize(expected_code)
    if want and want in found:
        if code_expired:
            return VerifyResult(False, V_EXPIRED, repo=info)
        return VerifyResult(True, V_OK, {"branch": branch}, repo=info, used_code=expected_code)
    if not found:
        return VerifyResult(False, V_NO_CODE, {"current": expected_code, "branch": branch, "path": path}, repo=info)
    olds = {normalize(c) for c in old_codes}
    if olds & set(found):
        return VerifyResult(False, V_REPLACED_CODE, {"current": expected_code}, repo=info)
    return VerifyResult(False, V_WRONG_CODE, {"current": expected_code}, repo=info)
