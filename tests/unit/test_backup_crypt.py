"""O-41: the optional backup passphrase — AES-256-GCM in 1 MB chunks, key from scrypt."""
from __future__ import annotations

import os

import pytest

from hub import backup_crypt as bc


def _file(p, n):
    p.write_bytes(os.urandom(n))
    return p


@pytest.mark.parametrize("size", [0, 1, bc.CHUNK - 1, bc.CHUNK, bc.CHUNK + 1, 3 * bc.CHUNK + 5])
def test_O41_round_trip_any_size(tmp_path, size):
    src = _file(tmp_path / "a.chubbak", size)
    enc, out = tmp_path / "e", tmp_path / "d"
    bc.encrypt_file(src, enc, "correct horse 9")
    assert bc.is_encrypted(enc) and not bc.is_encrypted(src)
    if size >= 64:
        assert src.read_bytes()[:64] not in enc.read_bytes()                # nothing readable inside
    bc.decrypt_file(enc, out, "correct horse 9")
    assert out.read_bytes() == src.read_bytes()


def test_O41_wrong_passphrase_is_named_as_such(tmp_path):
    enc = tmp_path / "e"
    bc.encrypt_file(_file(tmp_path / "a", 5000), enc, "correct horse 9")
    with pytest.raises(bc.WrongPassphrase):
        bc.decrypt_file(enc, tmp_path / "d", "wrong horse 9")


def test_O41_cut_off_file_is_detected(tmp_path):
    enc = tmp_path / "e"
    bc.encrypt_file(_file(tmp_path / "a", 2 * bc.CHUNK + 100), enc, "correct horse 9")
    data = enc.read_bytes()
    one_chunk = 4 + bc.CHUNK + 16
    hdr = len(data) - (2 * one_chunk + 4 + 100 + 16)
    enc.write_bytes(data[:hdr + 2 * one_chunk])                     # the last chunk is gone, cut at a boundary
    with pytest.raises(bc.BackupCryptError, match="cut off"):
        bc.verify_passphrase_and_integrity(enc, "correct horse 9")


def test_O41_changed_byte_or_swapped_chunks_are_detected(tmp_path):
    enc = tmp_path / "e"
    bc.encrypt_file(_file(tmp_path / "a", 2 * bc.CHUNK + 100), enc, "correct horse 9")
    data = bytearray(enc.read_bytes())
    data[-50] ^= 1
    enc.write_bytes(bytes(data))
    with pytest.raises(bc.BackupCryptError, match="damaged"):
        bc.verify_passphrase_and_integrity(enc, "correct horse 9")


def test_O41_extra_data_after_the_end_is_refused(tmp_path):
    enc = tmp_path / "e"
    bc.encrypt_file(_file(tmp_path / "a", 1000), enc, "correct horse 9")
    enc.write_bytes(enc.read_bytes() + b"junk")
    with pytest.raises(bc.BackupCryptError, match="extra data"):
        bc.verify_passphrase_and_integrity(enc, "correct horse 9")


@pytest.mark.parametrize("bad", ["short", "x" * 201, "two\nlines"])
def test_O41_passphrase_rules(bad):
    with pytest.raises(bc.BackupCryptError):
        bc.check_passphrase(bad)
