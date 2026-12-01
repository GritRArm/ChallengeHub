"""Passwords, sessions, sign-in throttling, setup code, and name/nickname rules. Standard library only.

* Passwords (P-07): scrypt, random salt; stored as scrypt$n$r$p$salt$hash. Unknown users burn the same time (S-01).
* Sessions (P-22, S-04): random token in an HttpOnly SameSite=Lax cookie; only sha256(token) is stored.
  Idle timeout 2 h, or 14 days with "Remember me". Pending users get a *limited* session (P-18).
* Throttling (S-01, S-02, O-34): 5 failures / 15 min per account+IP and 50 per account. When every client
  arrives from one address (Windows port-proxy), per-IP keys are switched off (setting `per_ip_limits`).
* Setup code (P-01, P-02): one-time code in data/SETUP_CODE.txt until the first teacher exists.
* Nicknames (P-10, P-11): NFKC + casefold + confusable skeleton must be unique; reserved words blocked.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import unicodedata
from pathlib import Path

from . import clock, db

SESSION_COOKIE = "chub_session"
IDLE_S = 2 * 3600
REMEMBER_S = 14 * 86400
LIMITED_S = 7 * 86400
N, R, P = 2 ** 14, 8, 1
FAIL_WINDOW = 15 * 60
FAIL_ACCOUNT_IP, FAIL_ACCOUNT = 5, 50

USERNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,31}$")
RESERVED = {"everyone", "students", "validators", "teacher", "teachers", "admin", "here", "system",
            "challenge-bot", "all", "channel", "group", "groups", "moderator", "root"}
COMMON = set("""password password1 password123 12345678 123456789 1234567890 qwertyuiop qwerty123 11111111 00000000
iloveyou admin123 administrator welcome1 letmein1 abc12345 passw0rd p@ssw0rd 1q2w3e4r 1qaz2wsx zaq12wsx asdfghjk
sunshine princess football baseball dragon123 monkey123 trustno1 superman batman123 changeme changeme1 default1
87654321 12341234 qwer1234 asdf1234 a1234567 aa123456 abcd1234 student1 student123 teacher1 teacher123 school123
yolo1234 challenge1 password12 qwerty12 11223344 asdfasdf zxcvbnm1""".split())

# Letters that look like Latin letters in other scripts (lower case after casefold) → Latin skeleton.
_CONFUSABLE = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ј": "j", "ѕ": "s",
    "ԁ": "d", "һ": "h", "ӏ": "l", "к": "k", "м": "m", "т": "t", "в": "b", "н": "h", "ԛ": "q", "ԝ": "w",
    "α": "a", "ο": "o", "ρ": "p", "ε": "e", "ι": "i", "κ": "k", "ν": "v", "τ": "t", "υ": "u", "χ": "x",
    "ɡ": "g", "ı": "i", "ʟ": "l",
})


# ------------------------------------------------------------------------------------------- passwords
def hash_password(pw: str) -> str:
    pw = unicodedata.normalize("NFC", pw)
    salt = os.urandom(16)
    h = hashlib.scrypt(pw.encode("utf-8"), salt=salt, n=N, r=R, p=P, maxmem=64 * 1024 * 1024, dklen=32)
    return f"scrypt${N}${R}${P}${salt.hex()}${h.hex()}"


def verify_password(pw: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, h = stored.split("$")
        pw = unicodedata.normalize("NFC", pw)
        got = hashlib.scrypt(pw.encode("utf-8"), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p),
                             maxmem=64 * 1024 * 1024, dklen=len(h) // 2)
        return hmac.compare_digest(got.hex(), h)
    except (ValueError, TypeError):
        return False


_DUMMY: str | None = None


def burn_time(pw: str) -> None:
    """Same work as a real check, so unknown user names and wrong passwords take equally long (S-01)."""
    global _DUMMY
    _DUMMY = _DUMMY or hash_password("x" * 12)
    verify_password(pw, _DUMMY)


def password_problem(pw: str, *names: str) -> str | None:
    """None if acceptable, else an error code (P-07). Never trimmed."""
    if not isinstance(pw, str) or len(pw) < 8:
        return "password_short"
    if len(pw) > 200:
        return "password_long"
    low = pw.lower()
    if low in COMMON or len(set(pw)) < 4:
        return "password_weak"
    for n in names:
        if n and len(n) >= 3 and n.lower() in low:
            return "password_contains_name"
    return None


def temp_password() -> str:
    alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(12))


# ------------------------------------------------------------------------------------------- names
def username_problem(name: str) -> str | None:
    if not isinstance(name, str) or not USERNAME_RE.match(name):
        return "username_invalid"
    if name.lower() in RESERVED:
        return "username_reserved"
    return None


def _bad_char(ch: str) -> bool:
    cat = unicodedata.category(ch)
    return cat in ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp")


def clean_text(s: str, *, max_len: int, min_len: int = 1) -> str:
    """Trim, NFC, reject control/bidi/zero-width characters (P-09, H-03). Raises ValueError(code)."""
    if not isinstance(s, str):
        raise ValueError("text_invalid")
    s = unicodedata.normalize("NFC", s).strip()
    if any(_bad_char(c) for c in s):
        raise ValueError("text_bad_chars")
    if not (min_len <= len(s) <= max_len):
        raise ValueError("text_length")
    return s


def script_of(ch: str) -> str:
    if ch.isdigit() and ch.isascii():
        return "DIGIT"
    try:
        name = unicodedata.name(ch)
    except ValueError:
        return "UNKNOWN"
    first = name.split()[0]
    if first in ("CJK", "HANGUL", "HIRAGANA", "KATAKANA", "LATIN", "CYRILLIC", "GREEK", "ARABIC", "HEBREW",
                 "THAI", "DEVANAGARI", "BENGALI", "TAMIL", "GEORGIAN", "ARMENIAN"):
        return first
    if first == "FULLWIDTH":
        return "LATIN"
    return first


def nickname_skeleton(nick: str) -> str:
    s = unicodedata.normalize("NFKC", nick).casefold().translate(_CONFUSABLE)
    return "".join(c for c in s if c not in "_-.")


def nickname_problem(nick: str, allowed_scripts: set[str] | None = None) -> str | None:
    """P-10/P-11: 2–20 chars, letters (allowed scripts) + digits + _ - . ; no spaces, @, #, emoji."""
    if not isinstance(nick, str):
        return "nickname_invalid"
    n = unicodedata.normalize("NFC", nick)
    if not 2 <= len(n) <= 20:
        return "nickname_length"
    allowed = (allowed_scripts or {"LATIN"}) | {"DIGIT"}
    for c in n:
        if c in "_-.":
            continue
        cat = unicodedata.category(c)
        if not (cat.startswith("L") or cat == "Nd"):
            return "nickname_chars"
        if script_of(c) not in allowed:
            return "nickname_script"
    if nickname_skeleton(n) in {r.replace("-", "") for r in RESERVED}:
        return "nickname_reserved"
    return None


# ------------------------------------------------------------------------------------------- sessions
def _h(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_session(user_id: int, *, remember: bool, limited: bool, ip: str, agent: str) -> tuple[str, int | None]:
    """Create a session; returns (token, cookie max-age or None for a browser-session cookie)."""
    token = secrets.token_urlsafe(32)
    now = clock.ts()
    life = LIMITED_S if limited else (REMEMBER_S if remember else IDLE_S)
    db.insert("INSERT INTO sessions(token_hash, user_id, created_at, last_seen, expires_at, remember, limited, ip, agent)"
              " VALUES(?,?,?,?,?,?,?,?,?)",
              (_h(token), user_id, clock.iso(now), clock.iso(now), clock.iso(now + life), int(remember), int(limited),
               ip[:64], (agent or "")[:200]))
    return token, (life if remember or limited else None)


def session_user(token: str | None) -> tuple[dict, dict] | None:
    """(user, session) for a cookie and refresh its idle timer, or None. The user row is read on every
    request, so role/status changes apply at once (P-23)."""
    if not token or len(token) > 100:
        return None
    s = db.one("SELECT * FROM sessions WHERE token_hash=?", (_h(token),))
    if s is None:
        return None
    now = clock.ts()
    if clock.to_ts(s["expires_at"]) <= now:
        db.run("DELETE FROM sessions WHERE token_hash=?", (s["token_hash"],))
        return None
    u = db.one("SELECT * FROM users WHERE id=?", (s["user_id"],))
    if u is None or u["status"] in ("disabled", "removed"):
        db.run("DELETE FROM sessions WHERE user_id=?", (s["user_id"],))
        return None
    if s["limited"] and u["status"] == "active":
        # Approved since sign-in (P-18): upgrade to a normal session with a fresh idle timer.
        db.run("UPDATE sessions SET limited=0, remember=0, last_seen=?, expires_at=? WHERE token_hash=?",
               (clock.iso(now), clock.iso(now + IDLE_S), s["token_hash"]))
        s = db.one("SELECT * FROM sessions WHERE token_hash=?", (s["token_hash"],))
    elif not s["limited"] and u["status"] in ("pending", "rejected"):
        db.run("DELETE FROM sessions WHERE token_hash=?", (s["token_hash"],))
        return None
    if not s["remember"] and not s["limited"]:
        db.run("UPDATE sessions SET last_seen=?, expires_at=? WHERE token_hash=?",
               (clock.iso(now), clock.iso(now + IDLE_S), s["token_hash"]))
    else:
        db.run("UPDATE sessions SET last_seen=? WHERE token_hash=?", (clock.iso(now), s["token_hash"]))
    db.run("UPDATE users SET last_seen=? WHERE id=?", (clock.iso(now), u["id"]))
    return dict(u), dict(s)


def end_session(token: str | None) -> None:
    if token:
        db.run("DELETE FROM sessions WHERE token_hash=?", (_h(token),))


def end_all_sessions(user_id: int, except_token: str | None = None) -> None:
    if except_token:
        db.run("DELETE FROM sessions WHERE user_id=? AND token_hash<>?", (user_id, _h(except_token)))
    else:
        db.run("DELETE FROM sessions WHERE user_id=?", (user_id,))


def purge_expired() -> None:
    db.run("DELETE FROM sessions WHERE expires_at < ?", (clock.iso(),))
    db.run("DELETE FROM throttle WHERE at < ?", (clock.ts() - 86400,))


# ------------------------------------------------------------------------------------------- throttling
def _count(key: str, window: float) -> int:
    return db.scalar("SELECT count(*) FROM throttle WHERE key=? AND at>?", (key, clock.ts() - window), 0)


def hit(key: str) -> None:
    db.insert("INSERT INTO throttle(key, at) VALUES(?, ?)", (key, clock.ts()))


def per_ip_enabled() -> bool:
    return bool(db.get_setting("per_ip_limits", True))


def login_blocked(username: str, ip: str) -> bool:
    u = (username or "").lower()
    if _count(f"login:acct:{u}", FAIL_WINDOW) >= FAIL_ACCOUNT:
        return True
    if per_ip_enabled() and _count(f"login:acct_ip:{u}:{ip}", FAIL_WINDOW) >= FAIL_ACCOUNT_IP:
        return True
    return False


def login_failed(username: str, ip: str) -> None:
    u = (username or "").lower()
    hit(f"login:acct:{u}")
    if per_ip_enabled():
        hit(f"login:acct_ip:{u}:{ip}")


def rate_limited(key: str, limit: int, window: float, *, record: bool = True) -> bool:
    """Generic limiter (G-12 verify spam, C-09 failure spam, H-05 flood…)."""
    if _count(key, window) >= limit:
        return True
    if record:
        hit(key)
    return False


# ------------------------------------------------------------------------------------------- setup code
def setup_code_path(data_dir: Path) -> Path:
    return Path(data_dir) / "SETUP_CODE.txt"


def ensure_setup_code(data_dir: Path) -> str | None:
    """Create the one-time setup code while no teacher exists (P-01). Returns it (for the console) or None."""
    if db.scalar("SELECT count(*) FROM users WHERE role='teacher' AND status='active'", (), 0) > 0:
        p = setup_code_path(data_dir)
        if p.exists():
            p.unlink()
        return None
    p = setup_code_path(data_dir)
    if p.exists():
        code = p.read_text(encoding="utf-8").strip().splitlines()[-1].strip()
        if code:
            return code
    code = "-".join(secrets.token_hex(3).upper() for _ in range(3))
    p.write_text("Challenge Hub setup code (use once to create the first teacher account):\n" + code + "\n",
                 encoding="utf-8")
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass
    return code


def check_setup_code(data_dir: Path, given: str) -> bool:
    p = setup_code_path(data_dir)
    if not p.exists():
        return False
    code = p.read_text(encoding="utf-8").strip().splitlines()[-1].strip()
    return hmac.compare_digest(code.upper(), (given or "").strip().upper())


def consume_setup_code(data_dir: Path) -> None:
    p = setup_code_path(data_dir)
    if p.exists():
        p.unlink()
