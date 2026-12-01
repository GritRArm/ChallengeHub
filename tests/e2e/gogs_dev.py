"""Throw-away Gogs for tests: `gogs/gogs:0.14.4` in docker on a random port.

Why: the Gogs facts the hub depends on (default branch, org collaborators, 404 for private repos, …) are
verified against a real instance, not guessed (docs/gogs-facts.md).

    g = GogsDev().start()          # raises GogsUnavailable when docker / the image is missing
    alice = g.create_user("alice") # -> User(name, id, password, token)
    repo = g.create_repo(alice, "tv", private=True)
    sha = g.push(alice, "tv", {"miner.py": "x=1\n", "m.onnx": b"..."})
    g.stop()

Everything is HTTP + the `git` CLI; the container is removed on stop (also at interpreter exit).
"""
from __future__ import annotations

import atexit
import base64
import json
import os
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

IMAGE = "gogs/gogs:0.14.4"
ADMIN_NAME = "gogsadmin"          # "admin" is a reserved name in Gogs
ADMIN_PASSWORD = "adminpass123"

APP_INI = """\
BRAND_NAME = Gogs
RUN_USER   = git
RUN_MODE   = prod

[database]
TYPE = sqlite3
PATH = /data/gogs/data/gogs.db

[repository]
ROOT = /data/git/gogs-repositories
DEFAULT_BRANCH = master
{repo_extra}

[server]
DOMAIN       = 127.0.0.1
HTTP_PORT    = 3000
EXTERNAL_URL = http://127.0.0.1:{port}/
DISABLE_SSH  = true
OFFLINE_MODE = true

[security]
INSTALL_LOCK = true
SECRET_KEY   = devsecretkey
LOCAL_NETWORK_ALLOWLIST = 127.0.0.1

[auth]
DISABLE_REGISTRATION = true
REQUIRE_SIGNIN_VIEW  = false
REQUIRE_EMAIL_CONFIRMATION = false

[admin]
{admin_extra}

[log]
MODE  = console
LEVEL = Info
"""


class GogsUnavailable(RuntimeError):
    """docker or the image is not usable here; tests should skip."""


class GogsHTTPError(RuntimeError):
    def __init__(self, status: int, body: str, what: str):
        super().__init__(f"{what}: HTTP {status}: {body[:300]}")
        self.status, self.body = status, body


@dataclass
class User:
    name: str
    id: int
    password: str
    token: str = ""
    is_org: bool = False


@dataclass
class Resp:
    status: int
    headers: dict
    body: bytes

    def json(self):
        return json.loads(self.body.decode("utf-8")) if self.body else None

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", "replace")


def docker_ok() -> tuple[bool, str]:
    try:
        r = subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"docker not usable: {e}"
    if r.returncode != 0:
        return False, f"docker or image {IMAGE} not available"
    return True, ""


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


_NOPROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)


class GogsDev:
    def __init__(self, *, disable_org_creation: bool = False, extra_repo_ini: str = "",
                 extra_admin_ini: str = ""):
        self.disable_org_creation = disable_org_creation
        self.repo_extra = extra_repo_ini
        self.admin_extra = extra_admin_ini
        self.port = 0
        self.name = f"chub-gogs-dev-{os.getpid()}-{secrets.token_hex(3)}"
        self.dir = self.workdir = Path()          # created in start(): constructing must not touch the disk
        self.admin: User | None = None
        self.users: dict[str, User] = {}
        self._started = False

    # ------------------------------------------------------------------------------------ lifecycle
    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def api(self) -> str:
        return self.base_url + "/api/v1"

    def start(self, timeout: float = 90) -> "GogsDev":
        ok, why = docker_ok()
        if not ok:
            raise GogsUnavailable(why)
        self.port = _free_port()
        self.dir = Path(tempfile.mkdtemp(prefix="chub-gogs-"))
        self.workdir = Path(tempfile.mkdtemp(prefix="chub-gogs-work-"))
        conf = self.dir / "gogs" / "conf"
        conf.mkdir(parents=True)
        org_off = "DISABLE_REGULAR_ORG_CREATION = true" if self.disable_org_creation else ""
        (conf / "app.ini").write_text(APP_INI.format(
            port=self.port, repo_extra=self.repo_extra,
            admin_extra="\n".join(x for x in (org_off, self.admin_extra) if x)))
        # the image runs gogs as uid 1000 ("git"); a root-owned data dir would make it crash-loop
        subprocess.run(["chown", "-R", "1000:1000", str(self.dir)], capture_output=True)
        os.chmod(self.dir, 0o777)
        r = subprocess.run(
            ["docker", "run", "-d", "--name", self.name, "-p", f"127.0.0.1:{self.port}:3000",
             "-v", f"{self.dir}:/data", IMAGE], capture_output=True, text=True)
        if r.returncode != 0:
            self._cleanup_dirs()
            raise GogsUnavailable(f"docker run failed: {r.stderr.strip()[:300]}")
        self._started = True
        atexit.register(self.stop)
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                if self.raw("GET", "/api/v1/users/nobody-here").status in (404, 200):
                    break
            except OSError:
                pass
            time.sleep(0.4)
        else:
            logs = self.logs()
            self.stop()
            raise GogsUnavailable(f"gogs did not start in {timeout}s: {logs[-500:]}")
        self._create_admin()
        return self

    def stop(self) -> None:
        if self._started:
            subprocess.run(["docker", "rm", "-f", "-v", self.name], capture_output=True)
            self._started = False
        self._cleanup_dirs()

    def _cleanup_dirs(self) -> None:
        for d in (self.dir, self.workdir):
            if str(d) not in ("", "."):
                shutil.rmtree(d, ignore_errors=True)

    def logs(self) -> str:
        r = subprocess.run(["docker", "logs", self.name], capture_output=True, text=True)
        return r.stdout + r.stderr

    def restart(self) -> None:
        """Stop and start the same container (used to simulate 'Gogs down' then back)."""
        subprocess.run(["docker", "restart", self.name], capture_output=True)
        deadline = time.time() + 60
        while time.time() < deadline:
            try:
                self.raw("GET", "/api/v1/users/nobody-here")
                return
            except OSError:
                time.sleep(0.4)

    def pause(self) -> None:
        subprocess.run(["docker", "pause", self.name], capture_output=True)

    def unpause(self) -> None:
        subprocess.run(["docker", "unpause", self.name], capture_output=True)

    def _create_admin(self) -> None:
        r = subprocess.run(
            ["docker", "exec", "-u", "git", self.name, "/app/gogs/gogs", "admin", "create-user",
             "--name", ADMIN_NAME, "--password", ADMIN_PASSWORD, "--email", f"{ADMIN_NAME}@dev.local",
             "--admin", "--config", "/data/gogs/conf/app.ini"], capture_output=True, text=True)
        if r.returncode != 0:
            raise GogsUnavailable(f"create admin failed: {(r.stdout + r.stderr)[-300:]}")
        me = self.raw("POST", f"/api/v1/users/{ADMIN_NAME}/tokens", json_body={"name": "dev"},
                      basic=(ADMIN_NAME, ADMIN_PASSWORD)).json()
        uid = self.raw("GET", "/api/v1/user", token=me["sha1"]).json()["id"]
        self.admin = User(ADMIN_NAME, uid, ADMIN_PASSWORD, me["sha1"])

    # ---------------------------------------------------------------------------------------- HTTP
    def raw(self, method: str, path: str, *, token: str | None = None, basic: tuple[str, str] | None = None,
            json_body=None, data: bytes | None = None, headers: dict | None = None,
            timeout: float = 30) -> Resp:
        """One request, no redirects, no env proxies; returns the response even for 4xx/5xx."""
        url = path if path.startswith("http") else self.base_url + path
        h = dict(headers or {})
        body = data
        if json_body is not None:
            body = json.dumps(json_body).encode()
            h["Content-Type"] = "application/json"
        if token:
            h["Authorization"] = f"token {token}"
        if basic:
            h["Authorization"] = "Basic " + base64.b64encode(f"{basic[0]}:{basic[1]}".encode()).decode()
        req = urllib.request.Request(url, data=body, headers=h, method=method)
        try:
            with _OPENER.open(req, timeout=timeout) as r:
                return Resp(r.status, dict(r.headers), r.read())
        except urllib.error.HTTPError as e:
            return Resp(e.code, dict(e.headers), e.read())

    def call(self, who: User | None, method: str, path: str, body=None, expect=(200, 201, 204)) -> Resp:
        who = who or self.admin
        r = self.raw(method, "/api/v1" + path, token=who.token, json_body=body)
        if expect and r.status not in expect:
            raise GogsHTTPError(r.status, r.text, f"{method} {path}")
        return r

    # ------------------------------------------------------------------------------ users, tokens
    def create_user(self, name: str, password: str | None = None, *, token: bool = True) -> User:
        password = password or (name + "-pass-1234")
        r = self.call(self.admin, "POST", "/admin/users",
                      {"username": name, "email": f"{name}@dev.local", "password": password})
        u = User(name, r.json()["id"], password)
        if token:
            u.token = self.create_token(u)
        self.users[name] = u
        return u

    def create_token(self, user: User, name: str | None = None) -> str:
        r = self.raw("POST", f"/api/v1/users/{user.name}/tokens", basic=(user.name, user.password),
                     json_body={"name": name or f"t{secrets.token_hex(3)}"})
        if r.status != 201:
            raise GogsHTTPError(r.status, r.text, "create token")
        return r.json()["sha1"]

    def delete_user(self, name: str) -> None:
        self.call(self.admin, "DELETE", f"/admin/users/{name}")

    # --------------------------------------------------------------------------------- orgs, repos
    def create_org(self, owner: User, name: str, *, via_admin: bool = False) -> User:
        """Org created by `owner` (POST /user/orgs) or, with via_admin, by the admin for `owner`."""
        if via_admin:
            r = self.call(self.admin, "POST", f"/admin/users/{owner.name}/orgs", {"username": name})
        else:
            r = self.call(owner, "POST", "/user/orgs", {"username": name})
        return User(name, r.json()["id"], "", "", is_org=True)

    def delete_org(self, owner: User, name: str) -> Resp:
        """No API in 0.14: the owner deletes it from the web settings form (password re-entry)."""
        return self._web_post(owner, f"/org/{name}/settings/delete", {"password": owner.password})

    def rename_user_web(self, user: User, new_name: str) -> Resp:
        """Account rename (UI-only); the numeric id stays."""
        r = self._web_post(user, "/user/settings", {"name": new_name, "email": f"{user.name}@dev.local",
                                                    "full_name": ""})
        user.name = new_name
        return r

    def create_repo(self, who: User, name: str, *, private: bool = False, org: str | None = None,
                    auto_init: bool = False, description: str = "") -> dict:
        path = f"/org/{org}/repos" if org else "/user/repos"
        body = {"name": name, "private": private, "auto_init": auto_init, "description": description}
        if auto_init:
            body["readme"] = "Default"       # without it Gogs 0.14.4 answers 500 "unknown readme template"
        r = self.call(who, "POST", path, body)
        return r.json()

    def get_repo(self, who: User | None, owner: str, repo: str) -> Resp:
        return self.call(who, "GET", f"/repos/{owner}/{repo}", expect=None)

    def set_private(self, who: User, owner: str, repo: str, private: bool) -> Resp:
        """Visibility change. Gogs 0.14 has no PATCH /repos; the web settings form is the only way,
        so this goes through the UI form with a session. Falls back to the API when present."""
        r = self.raw("PATCH", f"/api/v1/repos/{owner}/{repo}", token=who.token, json_body={"private": private})
        if r.status in (200, 201):
            return r
        return self._web_repo_settings(who, owner, repo, private=private)

    def delete_repo(self, who: User, owner: str, repo: str) -> Resp:
        return self.call(who, "DELETE", f"/repos/{owner}/{repo}", expect=None)

    def transfer_repo(self, who: User, owner: str, repo: str, new_owner: str) -> Resp:
        """Gogs has an UI-only transfer; use the settings form (action=transfer)."""
        return self._web_repo_settings(who, owner, repo, action="transfer", new_owner=new_owner)

    def rename_repo(self, who: User, owner: str, repo: str, new_name: str) -> Resp:
        """Rename is a UI-only settings form too (action=update with a new repo_name)."""
        return self._web_repo_settings(who, owner, repo, new_name=new_name)

    def add_collaborator(self, who: User, owner: str, repo: str, user: str, permission: str = "read") -> Resp:
        return self.call(who, "PUT", f"/repos/{owner}/{repo}/collaborators/{user}",
                         {"permission": permission}, expect=None)

    def remove_collaborator(self, who: User, owner: str, repo: str, user: str) -> Resp:
        return self.call(who, "DELETE", f"/repos/{owner}/{repo}/collaborators/{user}", expect=None)

    # ------------------------------------------------------------------ web form fallbacks (no API)
    def _web_login(self, who: User) -> tuple[dict, str]:
        """Returns (cookie jar dict, csrf) after a UI login."""
        cookies: dict[str, str] = {}

        def grab(resp: Resp):
            for k, v in resp.headers.items():
                if k.lower() == "set-cookie":
                    kv = v.split(";", 1)[0]
                    n, _, val = kv.partition("=")
                    cookies[n] = val

        def cookie_hdr():
            return {"Cookie": "; ".join(f"{k}={v}" for k, v in cookies.items())}

        r = self.raw("GET", "/user/login")
        grab(r)
        csrf = cookies.get("_csrf", "")
        body = ("_csrf=%s&user_name=%s&password=%s" % (csrf, who.name, who.password)).encode()
        r = self.raw("POST", "/user/login", data=body,
                     headers={"Content-Type": "application/x-www-form-urlencoded", **cookie_hdr()})
        grab(r)
        if r.status not in (302, 303):
            raise GogsHTTPError(r.status, r.text, "web login")
        # the CSRF token is bound to the logged-in session: take a fresh one from a page
        r = self.raw("GET", "/user/settings", headers=cookie_hdr())
        grab(r)
        import re
        m = re.search(r'name="_csrf" content="([^"]+)"', r.text)
        return cookies, (m.group(1) if m else cookies.get("_csrf", csrf))

    def _web_post(self, who: User, path: str, form: dict) -> Resp:
        cookies, csrf = self._web_login(who)
        ck = "; ".join(f"{k}={v}" for k, v in cookies.items())
        form = {"_csrf": csrf, **form}
        from urllib.parse import urlencode
        return self.raw("POST", path, data=urlencode(form).encode(),
                        headers={"Content-Type": "application/x-www-form-urlencoded", "Cookie": ck})

    def _web_repo_settings(self, who: User, owner: str, repo: str, *, private: bool | None = None,
                           action: str = "", new_owner: str = "", new_name: str = "") -> Resp:
        if action == "transfer":
            cookies_form = {"action": "transfer", "repo_name": repo, "new_owner_name": new_owner}
            return self._web_post(who, f"/{owner}/{repo}/settings", cookies_form)
        info = self.get_repo(who, owner, repo).json()
        form = {"action": "update", "repo_name": new_name or repo, "branch": info.get("default_branch", ""),
                "description": info.get("description", ""), "website": info.get("website", "")}
        if private if private is not None else info["private"]:
            form["private"] = "on"
        return self._web_post(who, f"/{owner}/{repo}/settings", form)

    # ------------------------------------------------------------------------------------- git
    def clone_url(self, owner: str, repo: str, user: User | None = None) -> str:
        cred = f"{user.name}:{user.token}@" if user else ""
        return f"http://{cred}127.0.0.1:{self.port}/{owner}/{repo}.git"

    def git(self, *args: str, cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess:
        env = {"PATH": os.environ.get("PATH", ""), "HOME": str(self.workdir), "GIT_TERMINAL_PROMPT": "0",
               "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "dev", "GIT_AUTHOR_EMAIL": "dev@dev.local",
               "GIT_COMMITTER_NAME": "dev", "GIT_COMMITTER_EMAIL": "dev@dev.local"}
        r = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True)
        if check and r.returncode != 0:
            raise RuntimeError(f"git {' '.join(a for a in args if 'token' not in a)[:80]} failed: {r.stderr[-400:]}")
        return r

    def push(self, who: User, repo: str, files: dict | None = None, *, owner: str | None = None,
             branch: str = "master", message: str = "commit", delete: tuple[str, ...] = (),
             replace_all: bool = False, force: bool = False, fresh: bool = False,
             symlinks: dict | None = None, gitlinks: dict | None = None, from_ref: str | None = None) -> str:
        """Clone, change files, commit, push; returns the new commit SHA.

        files: {"path": bytes|str}; replace_all wipes the tree first; fresh starts a new root commit
        (an orphan, so pushing it with force rewrites history); symlinks {"path": "target"};
        gitlinks {"path": "<40-hex>"} (submodule entries); from_ref starts from that branch/commit.
        """
        owner = owner or who.name
        wd = Path(tempfile.mkdtemp(dir=self.workdir))
        url = self.clone_url(owner, repo, who)
        self.git("init", "-q", "-b", branch, str(wd))
        self.git("remote", "add", "origin", url, cwd=wd)
        have = self.git("ls-remote", "origin", cwd=wd).stdout.strip() != ""
        if have and not fresh:
            self.git("fetch", "-q", "origin", cwd=wd)
            base = from_ref or f"origin/{branch}"
            r = self.git("rev-parse", "--verify", "-q", base, cwd=wd, check=False)
            if r.returncode == 0:
                self.git("checkout", "-q", "-B", branch, base, cwd=wd)
        if replace_all:
            for p in wd.iterdir():
                if p.name != ".git":
                    shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()
        for p in delete:
            fp = wd / p
            if fp.exists() or fp.is_symlink():
                fp.unlink()
        for path, content in (files or {}).items():
            fp = wd / path
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_bytes(content if isinstance(content, bytes) else content.encode())
        for path, target in (symlinks or {}).items():
            fp = wd / path
            fp.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(target, fp)
        self.git("add", "-A", cwd=wd)
        for path, sha in (gitlinks or {}).items():
            self.git("update-index", "--add", "--cacheinfo", f"160000,{sha},{path}", cwd=wd)
        self.git("commit", "-q", "--allow-empty", "-m", message, cwd=wd)
        args = ["push", "-q", "origin", f"{branch}:refs/heads/{branch}"]
        if force:
            args.insert(2, "--force")
        self.git(*args, cwd=wd)
        sha = self.git("rev-parse", "HEAD", cwd=wd).stdout.strip()
        shutil.rmtree(wd, ignore_errors=True)
        return sha

    def push_new_branch(self, who: User, repo: str, branch: str, files: dict, *, owner: str | None = None,
                        from_branch: str = "master", message: str = "branch commit") -> str:
        """Create `branch` from `from_branch` plus `files`."""
        owner = owner or who.name
        wd = Path(tempfile.mkdtemp(dir=self.workdir))
        self.git("clone", "-q", self.clone_url(owner, repo, who), str(wd))
        self.git("checkout", "-q", "-b", branch, f"origin/{from_branch}", cwd=wd)
        for path, content in files.items():
            fp = wd / path
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_bytes(content if isinstance(content, bytes) else content.encode())
        self.git("add", "-A", cwd=wd)
        self.git("commit", "-q", "-m", message, cwd=wd)
        self.git("push", "-q", "origin", f"{branch}:refs/heads/{branch}", cwd=wd)
        sha = self.git("rev-parse", "HEAD", cwd=wd).stdout.strip()
        shutil.rmtree(wd, ignore_errors=True)
        return sha

    def delete_branch(self, who: User, repo: str, branch: str, owner: str | None = None) -> None:
        owner = owner or who.name
        wd = Path(tempfile.mkdtemp(dir=self.workdir))
        self.git("init", "-q", str(wd))
        self.git("push", "-q", self.clone_url(owner, repo, who), f":refs/heads/{branch}", cwd=wd)
        shutil.rmtree(wd, ignore_errors=True)

    def set_default_branch(self, who: User, owner: str, repo: str, branch: str) -> Resp:
        return self._web_post(who, f"/{owner}/{repo}/settings/branches/default_branch", {"branch": branch})
