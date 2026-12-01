"""Gogs URL parsing (G-01…G-04), verify codes (G-06), the HTTP client's error typing and secrecy
(G-24…G-27, O-17) against a tiny local fake server. No Gogs, no docker."""
from __future__ import annotations

import http.server
import json
import threading
import time

import pytest

from hub import gogs
from hub.gogs import GogsUrlError, parse_gogs_url

BASE = "http://192.168.45.220:3000"
ALIAS = ["http://gogs.school.lan:3000", "https://git.school.lan"]


def p(text):
    return parse_gogs_url(text, BASE, ALIAS)


@pytest.mark.parametrize("text,owner,repo", [
    ("alice", "alice", None),
    ("  alice  ", "alice", None),
    ("alice\n", "alice", None),
    ("﻿alice", "alice", None),
    ("Alice", "Alice", None),                                    # case kept: the API gives the canonical name
    ("alice/tv-fruit", "alice", "tv-fruit"),
    ("alice/tv-fruit.git", "alice", "tv-fruit"),
    ("http://192.168.45.220:3000/alice", "alice", None),
    ("http://192.168.45.220:3000/alice/", "alice", None),
    ("http://192.168.45.220:3000/alice/tv", "alice", "tv"),
    ("http://192.168.45.220:3000/alice/tv.git", "alice", "tv"),
    ("http://192.168.45.220:3000/alice/tv/", "alice", "tv"),
    ("http://192.168.45.220:3000/alice/tv/src/master", "alice", "tv"),
    ("http://192.168.45.220:3000/alice/tv/src/master/miner.py", "alice", "tv"),
    ("http://192.168.45.220:3000/alice/tv/src/feature/x/", "alice", "tv"),
    ("http://192.168.45.220:3000/alice?tab=repositories", "alice", None),
    ("http://192.168.45.220:3000/alice/tv#readme", "alice", "tv"),
    ("HTTP://192.168.45.220:3000/alice", "alice", None),
    ("192.168.45.220:3000/alice", "alice", None),
    ("192.168.45.220:3000/alice/tv.git", "alice", "tv"),
    ("http://gogs.school.lan:3000/alice/tv", "alice", "tv"),      # alias
    ("http://GOGS.school.lan:3000/alice", "alice", None),
    ("https://git.school.lan/alice/tv.git/", "alice", "tv"),      # https alias, default port
    ("https://git.school.lan:443/alice", "alice", None),
    ("john.smith", "john.smith", None),
    ("john.smith/repo", "john.smith", "repo"),
    ("team-x_1", "team-x_1", None),
])
def test_G01_accepted_formats(text, owner, repo):
    r = p(text)
    assert (r.owner, r.repo) == (owner, repo)


@pytest.mark.parametrize("text,code", [
    ("", "empty"), ("   ", "empty"), ("​", "empty"),
    ("http://evil.example.com:3000/alice", "wrong_host"),
    ("http://192.168.45.220:3001/alice", "wrong_host"),            # other port = other service
    ("http://192.168.45.221:3000/alice", "wrong_host"),
    ("10.0.0.5/alice", "wrong_host"),
    ("evil.example.com:3000/alice", "wrong_host"),
    ("ftp://192.168.45.220:3000/alice", "bad_scheme"),
    ("javascript://192.168.45.220:3000/alice", "bad_scheme"),
    ("http://u:p@192.168.45.220:3000/alice", "credentials_in_url"),
    ("http://token@192.168.45.220:3000/alice", "credentials_in_url"),
    ("http://192.168.45.220:3000/", "no_owner"),
    ("http://192.168.45.220:3000", "no_owner"),
    ("http://192.168.45.220:3000/explore/repos", "bad_name"),
    ("http://192.168.45.220:3000/user/login", "bad_name"),
    ("http://192.168.45.220:3000/..", "bad_name"),
    ("http://192.168.45.220:3000/al ice", "bad_name"),
    ("al/ice/../x", "bad_name"),
    ("alice/..", "bad_name"),
    ("a$b", "bad_name"),
    ("http://192.168.45.220:99999/alice", "bad_url"),
])
def test_G01_rejected(text, code):
    with pytest.raises(GogsUrlError) as e:
        p(text)
    assert e.value.code == code


def test_G01_credentials_are_never_echoed():
    with pytest.raises(GogsUrlError) as e:
        p("http://alice:s3cretpw@192.168.45.220:3000/alice")
    assert "s3cretpw" not in str(e.value) and "s3cretpw" not in repr(e.value)


def test_G33_default_port_equivalence():
    assert parse_gogs_url("http://gogs.lan/alice", "http://gogs.lan:80").owner == "alice"
    assert parse_gogs_url("http://gogs.lan:80/alice", "http://gogs.lan").owner == "alice"
    with pytest.raises(GogsUrlError):
        parse_gogs_url("https://gogs.lan:3000/alice", "http://gogs.lan")


# ------------------------------------------------------------------------------------------ G-06
def test_G06_code_format_and_alphabet():
    seen = set()
    for _ in range(300):
        c = gogs.generate_code()
        assert len(c) == 14 and c.startswith("CHUB-") and c[9] == "-"
        assert not set(c[5:].replace("-", "")) & set("01OI")
        seen.add(c)
    assert len(seen) > 295


@pytest.mark.parametrize("text", [
    "CHUB-ABCD-EFGH", "chub-abcd-efgh", "  CHUB-ABCD-EFGH\n", "﻿CHUB-ABCD-EFGH\r\n", "CHUB-ABCD-EFGH\r\n\r\n",
    "CHUB - ABCD - EFGH", "CHUB-AB​CD-EFGH", "code: chub-abcd-efgh please",
])
def test_G06_normalisation_finds_code(text):
    assert gogs.find_codes(text) == ["CHUB-ABCD-EFGH"]


def test_G06_normalize_and_no_false_positive():
    assert gogs.normalize("﻿ ab\r\ncd ") == "ABCD"
    assert gogs.find_codes("CHUB-ABC0-EFGH") == []          # 0 is not in the alphabet
    assert gogs.find_codes("hello") == []


def test_G24_backoff_steps():
    assert [gogs.backoff_delay(i) for i in range(0, 8)] == [0, 60, 120, 300, 600, 900, 900, 900]


# ------------------------------------------------------------------------------ fake Gogs server
class Fake(http.server.BaseHTTPRequestHandler):
    log: list = []
    script: dict = {}

    def log_message(self, *a):
        pass

    def do_GET(self):
        Fake.log.append((self.path, dict(self.headers)))
        r = Fake.script.get(self.path.split("?")[0]) or Fake.script.get("*") or (200, {})
        if callable(r):
            r = r(self)
        status, body = r[0], r[1]
        if status == "sleep":
            time.sleep(body)
            return
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


@pytest.fixture()
def fake():
    Fake.log, Fake.script = [], {}
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield srv
    srv.shutdown()
    srv.server_close()


TOKEN = "0123456789abcdef0123456789abcdef01234567"


def client(srv, **kw):
    kw.setdefault("sleep", lambda s: None)
    return gogs.GogsClient(f"http://127.0.0.1:{srv.server_address[1]}", TOKEN, **kw)


def test_G27_token_only_in_header_never_in_path(fake):
    Fake.script["/api/v1/user"] = (200, {"id": 1, "username": "bot"})
    client(fake).whoami()
    path, hdr = Fake.log[-1]
    assert hdr["Authorization"] == f"token {TOKEN}" and TOKEN not in path and "token" not in path


def test_G27_error_text_is_redacted(fake):
    Fake.script["/api/v1/users/x"] = (500, {"message": f"boom with {TOKEN} inside"})
    with pytest.raises(gogs.BadResponse) as e:
        client(fake).get_user("x")
    assert TOKEN not in str(e.value) and TOKEN not in e.value.detail and TOKEN not in repr(e.value)


def test_G27_redact_and_mask():
    assert TOKEN not in gogs.redact(f"GET /x?token={TOKEN} Authorization: token {TOKEN}", TOKEN)
    assert gogs.redact("Authorization: token abcdef") == "Authorization: token …"
    assert gogs.mask_token(TOKEN) == "…4567" and gogs.mask_token("") == ""


@pytest.mark.parametrize("status,exc", [(404, gogs.NotFound), (401, gogs.Unauthorized), (403, gogs.Forbidden),
                                        (500, gogs.BadResponse), (422, gogs.BadResponse), (301, gogs.BadResponse)])
def test_G25_G26_typed_errors(fake, status, exc):
    Fake.script["/api/v1/users/x"] = (status, {"message": "m"})
    with pytest.raises(exc) as e:
        client(fake).get_user("x")
    assert e.value.status == status and e.value.code == exc.code


def test_bad_response_not_json_and_wrong_shape(fake):
    Fake.script["/api/v1/users/x"] = (200, b"<html>proxy login</html>")
    with pytest.raises(gogs.BadResponse):
        client(fake).get_user("x")
    Fake.script["/api/v1/users/y"] = (200, {"nope": 1})
    with pytest.raises(gogs.BadResponse):
        client(fake).get_user("y")


def test_G24_one_retry_on_503_then_ok(fake):
    calls = []

    def flaky(h):
        calls.append(1)
        return (503, {}) if len(calls) == 1 else (200, {"id": 7, "username": "bob"})
    Fake.script["/api/v1/users/bob"] = flaky
    assert client(fake).get_user("bob").id == 7 and len(calls) == 2


def test_G24_unreachable_after_one_retry(fake):
    calls = []
    Fake.script["/api/v1/users/bob"] = lambda h: (calls.append(1) or (503, {}))
    with pytest.raises(gogs.Unreachable):
        client(fake).get_user("bob")
    assert len(calls) == 2


def test_G24_refused_connection_is_unreachable():
    c = gogs.GogsClient("http://127.0.0.1:1", TOKEN, sleep=lambda s: None)
    t0 = time.time()
    with pytest.raises(gogs.Unreachable) as e:
        c.whoami()
    assert time.time() - t0 < 5 and TOKEN not in str(e.value)
    assert c.health()["reachable"] is False and c.health()["error"] == "unreachable"


def test_G24_read_timeout(fake):
    Fake.script["/api/v1/user"] = ("sleep", 2.0)
    c = client(fake, read_timeout=0.3, retries=0)
    t0 = time.time()
    with pytest.raises(gogs.Unreachable):
        c.whoami()
    assert time.time() - t0 < 1.5


def test_G24_default_timeouts_are_3_and_20():
    c = gogs.GogsClient("http://x:3000", TOKEN)
    assert (c.connect_timeout, c.read_timeout, c.retries) == (3.0, 20.0, 1)


def test_O17_environment_proxies_are_ignored(fake, monkeypatch):
    for k in ("http_proxy", "HTTP_PROXY", "all_proxy", "ALL_PROXY"):
        monkeypatch.setenv(k, "http://127.0.0.1:9")            # a dead proxy
    monkeypatch.setenv("no_proxy", "")
    Fake.script["/api/v1/user"] = (200, {"id": 1, "username": "bot"})
    assert client(fake).whoami().name == "bot"


def test_G25_health_reports_token_rejected(fake):
    Fake.script["/api/v1/user"] = (401, {})
    h = client(fake).health()
    assert h == {**h, "reachable": True, "token_ok": False, "error": "unauthorized"}
    Fake.script["/api/v1/user"] = (403, {})
    assert client(fake).health()["error"] == "forbidden"
    Fake.script["/api/v1/user"] = (200, {"id": 9, "username": "challenge-bot"})
    h = client(fake).health()
    assert h["token_ok"] and h["bot"] == "challenge-bot"


def test_raw_limit_and_path_quoting(fake):
    Fake.script["*"] = (200, b"x" * 5000)
    with pytest.raises(gogs.TooLarge):
        client(fake).get_raw("o", "r", "master", "a b/ü.txt", max_bytes=100)
    assert "a%20b/%C3%BC.txt" in Fake.log[-1][0]
    assert len(client(fake).get_raw("o", "r", "master", ".verify", max_bytes=10000)) == 5000


def test_resolve_owner_user_vs_org(fake):
    Fake.script["/api/v1/users/alice"] = (200, {"id": 2, "username": "alice"})
    Fake.script["/api/v1/orgs/alice/teams"] = (200, [])
    Fake.script["/api/v1/users/teamx"] = (200, {"id": 5, "username": "teamx"})
    Fake.script["/api/v1/orgs/teamx/teams"] = (200, [{"id": 1, "name": "Owners"}])
    c = client(fake)
    assert c.resolve_owner("alice") == gogs.Owner("user", 2, "alice")
    assert c.resolve_owner("teamx") == gogs.Owner("org", 5, "teamx")
    with pytest.raises(gogs.NotFound):
        c.get_org("alice")
    assert c.get_org("teamx").id == 5
    Fake.script["/api/v1/users/ghost"] = (404, {})
    with pytest.raises(gogs.NotFound):
        c.resolve_owner("ghost")
