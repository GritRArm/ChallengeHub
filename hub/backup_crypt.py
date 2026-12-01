"""Optional passphrase for backup files (O-41).

A backup holds the Gogs bot token and the hidden final labels. With a passphrase, the whole .chubbak file is
encrypted, so a lost USB stick shows nothing.

File layout (".chubbak", encrypted):
    b"CHUBENC1" | 4-byte header length | header JSON | chunk, chunk, ...
    header  = {"kdf": "scrypt", "n", "r", "p", "salt", "nonce_prefix", "chunk"}   (salt/prefix in base64)
    chunk   = 4-byte length | AES-256-GCM(ciphertext + 16-byte tag)
The key comes from the passphrase with scrypt (memory-hard, ~0.1 s). Every chunk is authenticated together with
the header, its number and a "last chunk" mark, so a wrong passphrase, a changed byte, a cut-off file or
swapped chunks are all detected — never silently restored. Plain (unencrypted) backups keep working as before.
"""
from __future__ import annotations

import base64
import json
import os
import struct
from pathlib import Path

MAGIC = b"CHUBENC1"
CHUNK = 1 << 20
SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1}
MIN_LEN, MAX_LEN = 8, 200


class BackupCryptError(Exception):
    """A problem a person can act on; the message says what to do."""


class WrongPassphrase(BackupCryptError):
    pass


def check_passphrase(p: str) -> str:
    """8–200 characters, one line (it is stored in config.toml for the nightly backup)."""
    if not isinstance(p, str) or not MIN_LEN <= len(p) <= MAX_LEN or any(c in p for c in "\r\n\0"):
        raise BackupCryptError(f"The backup passphrase must be {MIN_LEN} to {MAX_LEN} characters on one line.")
    return p


def is_encrypted(path: str | Path) -> bool:
    try:
        with open(path, "rb") as f:
            return f.read(len(MAGIC)) == MAGIC
    except OSError:
        return False


def _key(passphrase: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    return Scrypt(salt=salt, length=32, n=n, r=r, p=p).derive(passphrase.encode("utf-8"))


def _aad(header: bytes, index: int, last: bool) -> bytes:
    return header + struct.pack(">I?", index, last)


def encrypt_file(src: str | Path, dst: str | Path, passphrase: str) -> None:
    """Stream-encrypt src into dst (memory stays at one chunk, so a 20 GB backup is fine)."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    check_passphrase(passphrase)
    salt, prefix = os.urandom(16), os.urandom(8)
    header = json.dumps({"kdf": "scrypt", **SCRYPT, "salt": base64.b64encode(salt).decode(),
                         "nonce_prefix": base64.b64encode(prefix).decode(), "chunk": CHUNK},
                        sort_keys=True).encode()
    aes = AESGCM(_key(passphrase, salt, **SCRYPT))
    with open(src, "rb") as fin, open(dst, "wb") as fout:
        fout.write(MAGIC + struct.pack(">I", len(header)) + header)
        index, buf = 0, fin.read(CHUNK)
        while True:
            nxt = fin.read(CHUNK)
            last = not nxt
            ct = aes.encrypt(prefix + struct.pack(">I", index), buf, _aad(header, index, last))
            fout.write(struct.pack(">I", len(ct)) + ct)
            if last:
                break
            index, buf = index + 1, nxt
        fout.flush()
        os.fsync(fout.fileno())


def _chunks(path: str | Path, passphrase: str):
    """Yield the decrypted chunks in order; raises WrongPassphrase / BackupCryptError on any problem."""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    with open(path, "rb") as f:
        if f.read(len(MAGIC)) != MAGIC:
            raise BackupCryptError("This backup is not encrypted.")
        try:
            (hlen,) = struct.unpack(">I", f.read(4))
            header = f.read(hlen)
            h = json.loads(header)
            salt, prefix = base64.b64decode(h["salt"]), base64.b64decode(h["nonce_prefix"])
            aes = AESGCM(_key(passphrase, salt, int(h["n"]), int(h["r"]), int(h["p"])))
        except (struct.error, ValueError, KeyError) as e:
            raise BackupCryptError(f"The encrypted backup is damaged (header: {type(e).__name__}).")
        index = 0
        while True:
            raw = f.read(4)
            if len(raw) < 4:
                raise BackupCryptError("The encrypted backup is cut off (the last part is missing).")
            (clen,) = struct.unpack(">I", raw)
            ct = f.read(clen)
            if len(ct) < clen:
                raise BackupCryptError("The encrypted backup is cut off (the last part is missing).")
            nonce = prefix + struct.pack(">I", index)
            for last in (False, True):
                try:
                    pt = aes.decrypt(nonce, ct, _aad(header, index, last))
                    break
                except InvalidTag:
                    pt = None
            if pt is None:
                if index == 0:
                    raise WrongPassphrase("Wrong passphrase for this backup (or the file is damaged).")
                raise BackupCryptError(f"The encrypted backup is damaged (part {index + 1}).")
            yield pt
            if last:
                if f.read(1):
                    raise BackupCryptError("The encrypted backup has extra data after its end.")
                return
            index += 1


def decrypt_file(src: str | Path, dst: str | Path, passphrase: str) -> None:
    with open(dst, "wb") as fout:
        for pt in _chunks(src, passphrase):
            fout.write(pt)
        fout.flush()
        os.fsync(fout.fileno())


def verify_passphrase_and_integrity(path: str | Path, passphrase: str) -> None:
    """Decrypt everything without writing it anywhere: proves the passphrase works and no part is damaged."""
    for _ in _chunks(path, passphrase):
        pass
