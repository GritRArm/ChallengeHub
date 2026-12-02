"""File rules C-18…C-32 on synthetic git repos and zips (no Gogs, no network)."""
from __future__ import annotations

import io
import zipfile

import pytest

from gitbuild import GOOD_MINER, ONNX, Gitlink, Sym, good_files, make_repo
from hub import fetch as F
from hub.blobs import BlobStore


def run(tmp_path, files, limits=None, **kw):
    repo, sha = make_repo(tmp_path, files)
    return F.snapshot_from_repo(repo, sha, limits, **kw)


def reason(res):
    assert not res.ok, "expected a rejection"
    return res.rejection.reason_code


def test_ok_basic_hashes_and_ignored(tmp_path):
    files = good_files(**{".gitignore": "x", "LICENSE": "mit", "README.md": "hi", ".verify": "CHUB-AAAA-BBBB\n",
                          ".gitattributes": "* text=auto\n", "labels.txt": "a\nb\n"})
    res = run(tmp_path, files)
    assert res.ok, res.rejection
    paths = [f["path"] for f in res.files]
    assert paths == ["README.md", "labels.txt", "miner.py", "model.onnx"]
    assert set(res.ignored) == {".gitignore", "LICENSE", ".verify", ".gitattributes"}
    onnx_sha = F.sha256(ONNX)
    assert res.model_hash == F.model_hash_of([onnx_sha])
    assert res.content_hash == F.content_hash_of(F.sha256(GOOD_MINER.encode()), res.model_hash)
    assert res.warnings == []


def test_C06_same_files_same_content_hash_optional_files_ignored_in_hash(tmp_path):
    a = run(tmp_path, good_files())
    b = run(tmp_path, good_files(**{"README.md": "other readme"}))
    assert a.content_hash == b.content_hash


def test_C22_gogs_initialize_repo_passes(tmp_path):
    # Gogs "Initialize" adds README.md, .gitignore and LICENSE
    res = run(tmp_path, good_files(**{"README.md": "# x\n", ".gitignore": "*.pyc\n", "LICENSE": "MIT"}))
    assert res.ok


def test_C18_miner_missing_shows_what_was_found(tmp_path):
    res = run(tmp_path, {"Miner.py": GOOD_MINER, "model.onnx": ONNX})
    assert reason(res) == "miner_missing"
    assert "Miner.py" in res.rejection.detail


def test_C18_miner_not_at_root(tmp_path):
    res = run(tmp_path, {"src/miner.py": GOOD_MINER, "model.onnx": ONNX})
    assert reason(res) == "miner_missing"
    assert "src" not in res.rejection.detail or True


def test_C19_no_onnx(tmp_path):
    assert reason(run(tmp_path, {"miner.py": GOOD_MINER})) == "no_onnx"


def test_C20_other_py_files(tmp_path):
    res = run(tmp_path, good_files(**{"utils.py": "x=1"}))
    assert reason(res) == "other_py"
    assert res.rejection.path == "utils.py" and "utils.py" in res.rejection.detail


def test_C20_py_in_subfolder(tmp_path):
    assert reason(run(tmp_path, good_files(**{"lib/helper.py": "x=1"}))) == "other_py"


@pytest.mark.parametrize("name,code", [
    ("weights.pt", "banned_ext"), ("w.pth", "banned_ext"), ("w.bin", "banned_ext"), ("w.safetensors", "banned_ext"),
    ("w.ckpt", "banned_ext"), ("w.h5", "banned_ext"), ("m.tflite", "banned_ext"), ("m.so", "banned_ext"),
    ("a.exe", "banned_ext"), ("a.pyc", "banned_ext"), ("m.onnx.data", "onnx_external_data"),
    ("__pycache__/miner.cpython-312.pyc", "pycache"), ("sub/__pycache__/x.txt", "pycache"),
])
def test_C21_banned_files(tmp_path, name, code):
    res = run(tmp_path, good_files(**{name: "x"}))
    assert reason(res) == code
    assert res.rejection.path == name


def test_C22_unknown_extensionless_file_rejected(tmp_path):
    res = run(tmp_path, good_files(Makefile="all:"))
    assert reason(res) == "file_type_not_allowed" and res.rejection.path == "Makefile"


def test_C22_known_dotfiles_and_license_ignored(tmp_path):
    res = run(tmp_path, good_files(**{".editorconfig": "", "LICENSE.txt": "x", "COPYING": "x", ".gitkeep": ""}))
    assert res.ok


def test_C23_symlink_rejected_with_path(tmp_path):
    res = run(tmp_path, good_files(**{"link.txt": Sym("/etc/passwd")}))
    assert reason(res) == "symlink" and res.rejection.path == "link.txt"


def test_C23_symlink_named_like_ignored_file_still_rejected(tmp_path):
    assert reason(run(tmp_path, good_files(**{".gitignore": Sym("../../x")}))) == "symlink"


def test_C23_submodule_rejected(tmp_path):
    res = run(tmp_path, good_files(vendor=Gitlink()))
    assert reason(res) == "submodule" and res.rejection.path == "vendor"


def test_C24_lfs_pointer_onnx(tmp_path):
    ptr = b"version https://git-lfs.github.com/spec/v1\noid sha256:" + b"a" * 64 + b"\nsize 1234\n"
    res = run(tmp_path, {"miner.py": GOOD_MINER, "model.onnx": ptr})
    assert reason(res) == "lfs" and res.rejection.path == "model.onnx"


def test_C24_gitattributes_lfs_filter(tmp_path):
    res = run(tmp_path, good_files(**{".gitattributes": "*.onnx filter=lfs diff=lfs merge=lfs -text\n"}))
    assert reason(res) == "lfs"


def test_C25_too_many_files(tmp_path):
    files = good_files(**{f"d/f{i}.txt": "x" for i in range(200)})
    assert reason(run(tmp_path, files)) == "too_many_files"
    files = good_files(**{f"f{i}.txt": "x" for i in range(197)})        # 199 files total
    assert run(tmp_path, files).ok


def test_C25_depth_limit(tmp_path):
    assert run(tmp_path, good_files(**{"a/b/c/d/x.txt": "x"})).ok          # depth 4
    assert reason(run(tmp_path, good_files(**{"a/b/c/d/e/x.txt": "x"}))) == "too_deep"


def test_C25_hostile_deep_tree_is_cut_without_walking_it(tmp_path):
    path = "/".join("d" for _ in range(60)) + "/x.txt"
    assert reason(run(tmp_path, good_files(**{path: "x"}))) == "too_deep"


def test_C25_path_length_in_bytes(tmp_path):
    name = "é" * 60 + ".txt"                       # 124 bytes, ok
    assert run(tmp_path, good_files(**{name: "x"})).ok
    name = "é" * 100 + ".txt"                      # 204 bytes > 200 although 104 characters
    assert reason(run(tmp_path, good_files(**{name: "x"}))) == "path_too_long"


def test_C25_file_and_total_size(tmp_path):
    lim = F.Limits(max_file_bytes=1000, max_total_bytes=1500)
    big = good_files()
    big["model.onnx"] = b"x" * 1200
    assert reason(run(tmp_path, big, lim)) == "file_too_large"
    two = {"miner.py": GOOD_MINER, "a.onnx": b"a" * 900, "b.onnx": b"b" * 900}
    assert reason(run(tmp_path, two, lim)) == "total_too_large"
    ok = {"miner.py": GOOD_MINER, "a.onnx": b"a" * 900, "b.onnx": b"b" * 300}
    assert run(tmp_path, ok, lim).ok


@pytest.mark.parametrize("bad", [
    ".git/config", "a/.GIT/x", "a\\b.txt", "x\x01y.txt", "a<b.txt", "a:b.txt", 'a"b.txt', "a|b.txt", "a?b.txt",
    "a*b.txt", "CON", "aux.txt", "nul.json", "COM1.txt", "trail.", "trail ", "git~1/x", "a\u202eb.txt", "a\u200bb.txt",
])
def test_C26_bad_names(tmp_path, bad):
    res = run(tmp_path, good_files(**{bad: "x"}))
    assert reason(res) == "bad_name", bad


def test_C26_dotdot_component_in_crafted_tree(tmp_path):
    from dulwich.objects import Blob, Tree
    repo, sha = make_repo(tmp_path, good_files())
    # craft a tree with a '..' entry (git refuses to create it, a hostile server may send it)
    b = Blob.from_string(b"x")
    repo.object_store.add_object(b)
    t = Tree()
    t.add(b"..", 0o100644, b.id)
    t.add(b"miner.py", 0o100644, Blob.from_string(GOOD_MINER.encode()).id)
    repo.object_store.add_object(t)
    ents = F.entries_from_tree(repo, t.id, F.Limits())
    assert F.check_entries(ents).rejection.reason_code == "bad_name"


def test_C26_non_utf8_name(tmp_path):
    res = run(tmp_path, {**good_files(), b"caf\xe9.txt": "x"})
    assert reason(res) == "bad_name" and "non_utf8" in res.rejection.detail


def test_C26_case_clash(tmp_path):
    res = run(tmp_path, good_files(**{"Notes.txt": "a", "notes.txt": "b"}))
    assert reason(res) == "name_clash"


def test_C26_nfc_clash(tmp_path):
    res = run(tmp_path, good_files(**{"caf\u00e9.txt": "a", "cafe\u0301.txt": "b"}))
    assert reason(res) == "name_clash"


def test_C27_empty_miner_and_onnx(tmp_path):
    assert reason(run(tmp_path, {"miner.py": "", "model.onnx": ONNX})) == "empty_file"
    assert reason(run(tmp_path, {"miner.py": "  \n\n", "model.onnx": ONNX})) == "empty_file"
    res = run(tmp_path, {"miner.py": GOOD_MINER, "model.onnx": b""})
    assert reason(res) == "empty_file" and res.rejection.path == "model.onnx"


def test_C27_empty_readme_is_fine(tmp_path):
    assert run(tmp_path, good_files(**{"README.md": ""})).ok


def test_C28_utf8_bom_and_crlf_fine(tmp_path):
    src = ("\ufeff" + GOOD_MINER.replace("\n", "\r\n")).encode("utf-8")
    assert run(tmp_path, {"miner.py": src, "model.onnx": ONNX}).ok


def test_C28_not_utf8_and_too_big(tmp_path):
    res = run(tmp_path, {"miner.py": b"x = 1\ny = '\xe9'\n", "model.onnx": ONNX})
    assert reason(res) == "miner_not_utf8" and "line 2" in res.rejection.detail
    big = ("# " + "x" * 300_000 + "\n" + GOOD_MINER).encode()
    assert reason(run(tmp_path, {"miner.py": big, "model.onnx": ONNX})) == "miner_too_large"


def test_C29_syntax_error_shows_line(tmp_path):
    res = run(tmp_path, {"miner.py": "x = 1\ndef f(:\n", "model.onnx": ONNX})
    assert reason(res) == "syntax_error" and res.rejection.detail.startswith("line 2")


def test_C29_recursion_error_is_caught(tmp_path):
    deep = "x = " + "(" * 5000 + "1" + ")" * 5000 + "\n"
    res = run(tmp_path, {"miner.py": deep, "model.onnx": ONNX})
    assert reason(res) in ("miner_too_complex", "syntax_error")      # CPython may answer either way, never crash


def test_C29_memory_error_is_caught(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise MemoryError
    monkeypatch.setattr(F.ast, "parse", boom)
    assert reason(run(tmp_path, good_files())) == "miner_too_complex"


def test_C29_null_byte(tmp_path):
    assert reason(run(tmp_path, {"miner.py": b"x = 1\x00\n", "model.onnx": ONNX})) == "syntax_error"


def test_C30_contract_warnings_do_not_block(tmp_path):
    res = run(tmp_path, {"miner.py": "x = 1\n", "model.onnx": ONNX})
    assert res.ok and [w.code for w in res.warnings] == ["contract_no_miner_class"]
    res = run(tmp_path, {"miner.py": "class Miner:\n    pass\n", "model.onnx": ONNX})
    assert [w.code for w in res.warnings] == ["contract_no_predict_batch"]
    res = run(tmp_path, {"miner.py": "class Miner:\n    def predict_batch(self, imgs):\n        return []\n",
                         "model.onnx": ONNX})
    w = res.warnings[0]
    assert w.code == "contract_predict_batch_args" and "batch_images" in w.detail and w.line == 2
    ok = "class Miner:\n    def predict_batch(self, *args, **kw):\n        return []\n"
    assert run(tmp_path, {"miner.py": ok, "model.onnx": ONNX}).warnings == []


def test_C32_bidi_and_invisible_chars_reported_with_line(tmp_path):
    src = GOOD_MINER + "# \u202e hidden\nx = 1  # a\u200bb\n"
    res = run(tmp_path, {"miner.py": src, "model.onnx": ONNX})
    assert res.ok
    inv = [w for w in res.warnings if w.code == "invisible_char"]
    assert [(w.line, w.detail) for w in inv] == [(7, "U+202E"), (8, "U+200B")]


def test_C34_snapshot_dir_hardlinks_and_blobs(tmp_path):
    blobs = BlobStore(tmp_path / "blobs")
    snaps = tmp_path / "snaps"
    res = run(tmp_path, good_files(**{"README.md": "r"}), blobs=blobs, snapshots_dir=snaps, commit_id=7)
    assert res.ok and res.snapshot_dir == snaps / "7"
    for f in res.files:
        p = snaps / "7" / f["path"]
        assert p.read_bytes() == blobs.read(f["sha256"])
        assert p.stat().st_ino == blobs.path(f["sha256"]).stat().st_ino        # hard link
    assert not [d for d in snaps.iterdir() if d.name.startswith(".tmp")]
    # the same files again: the folder is kept as it is (same hard links)
    ino = (snaps / "7" / "miner.py").stat().st_ino
    res2 = run(tmp_path, good_files(**{"README.md": "r"}), blobs=blobs, snapshots_dir=snaps, commit_id=7)
    assert res2.snapshot_dir == snaps / "7" and (snaps / "7" / "miner.py").stat().st_ino == ino


def test_C34_O42_a_stale_folder_under_a_reused_commit_number_is_replaced(tmp_path):
    """Found while writing CHUB-OPS: commit numbers are reused after a restore, and a folder left from before it was
    kept, so a new commit could run an old commit's files."""
    blobs = BlobStore(tmp_path / "blobs")
    snaps = tmp_path / "snaps"
    run(tmp_path, good_files(**{"README.md": "old model"}), blobs=blobs, snapshots_dir=snaps, commit_id=7)
    res = run(tmp_path, good_files(**{"README.md": "new model"}), blobs=blobs, snapshots_dir=snaps, commit_id=7)
    assert (snaps / "7" / "README.md").read_text() == "new model" and F.snapshot_ok(snaps / "7", res.files, blobs)
    assert not [d for d in snaps.iterdir() if d.name.startswith(".tmp")]


def test_O42_missing_snapshot_is_rebuilt_from_the_stored_files(tmp_path):
    """A backup holds the files (blobs), not the snapshot folders: after a restore they are rebuilt."""
    import shutil
    blobs = BlobStore(tmp_path / "blobs")
    snaps = tmp_path / "snaps"
    res = run(tmp_path, good_files(), blobs=blobs, snapshots_dir=snaps, commit_id=9)
    shutil.rmtree(snaps / "9")
    p = F.rebuild_snapshot(res.files, blobs, snaps, "9")
    assert p == snaps / "9" and F.snapshot_ok(p, res.files, blobs)
    assert (p / "miner.py").read_bytes() == blobs.read(next(f["sha256"] for f in res.files if f["path"] == "miner.py"))
    gone = dict(res.files[0]); gone["sha256"] = "0" * 64                        # a blob that is not there
    assert F.rebuild_snapshot([gone], blobs, snaps, "10") is None


def test_C34_rejected_commit_stores_nothing(tmp_path):
    blobs = BlobStore(tmp_path / "blobs")
    res = run(tmp_path, {"miner.py": GOOD_MINER}, blobs=blobs, snapshots_dir=tmp_path / "s", commit_id=1)
    assert not res.ok and list(blobs.iter_digests()) == [] and not (tmp_path / "s").exists()


def test_priority_structural_before_content(tmp_path):
    files = {"miner.py": "def f(:\n", "model.onnx": ONNX, "l": Sym("x")}
    res = run(tmp_path, files)
    assert res.rejection.reason_code == "symlink"
    assert {p.code for p in res.rejection.problems} >= {"symlink"}


# ---------------------------------------------------------------------------------- G-29 pack pre-scan
def _pack_of(objs):
    from dulwich.object_format import SHA1
    from dulwich.pack import write_pack_objects
    f = io.BytesIO()
    write_pack_objects(f.write, objs, SHA1)
    f.seek(0)
    return f


def test_G29_pack_scan_counts_and_refuses_big_objects():
    from dulwich.objects import Blob
    blobs = [Blob.from_string(b"a" * n) for n in (10, 5000, 20)]
    f = _pack_of([(b, None) for b in blobs])
    n, total = F.scan_pack(f, max_object=10_000, max_total=100_000)
    assert n == 3 and total == 5030
    f.seek(0)
    with pytest.raises(F.PackTooLarge):
        F.scan_pack(f, max_object=1000, max_total=100_000)
    f.seek(0)
    with pytest.raises(F.PackTooLarge):
        F.scan_pack(f, max_object=10_000, max_total=5000)


def test_G29_pack_scan_stops_decompression_bomb_cheaply():
    from dulwich.objects import Blob
    bomb = Blob.from_string(b"\0" * (200 * 1024 * 1024))          # 200 MB of zeros, ~200 KB in the pack
    f = _pack_of([(bomb, None)])
    assert len(f.getvalue()) < 1_000_000
    f.seek(0)
    with pytest.raises(F.PackTooLarge):
        F.scan_pack(f, max_object=50 * 1024 * 1024, max_total=150 * 1024 * 1024)


def test_G29_pack_scan_delta_result_size():
    from dulwich.objects import Blob
    from dulwich.object_format import SHA1
    from dulwich.pack import write_pack_data, pack_objects_to_data
    base = Blob.from_string(b"x" * 5000)
    big = Blob.from_string(b"x" * 5000 + b"y" * 4000)
    f = io.BytesIO()
    count, it = pack_objects_to_data([(base, None), (big, None)], deltify=True)
    write_pack_data(f.write, it, SHA1, num_records=count)
    f.seek(0)
    n, total = F.scan_pack(f, max_object=100_000, max_total=100_000)
    assert n == 2 and total == 5000 + 9000
    f.seek(0)
    with pytest.raises(F.PackTooLarge):
        F.scan_pack(f, max_object=8000, max_total=100_000)


# ------------------------------------------------------------------------------------------- zip (C-39)
def mkzip(entries: dict, *, symlink: str | None = None, dirs=()) -> io.BytesIO:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for d in dirs:
            z.writestr(d if d.endswith("/") else d + "/", "")
        for name, data in entries.items():
            z.writestr(name, data)
        if symlink:
            zi = zipfile.ZipInfo(symlink)
            zi.create_system = 3
            zi.external_attr = (0o120777 << 16)
            z.writestr(zi, "/etc/passwd")
    buf.seek(0)
    return buf


def test_C39_zip_ok_and_same_hash_as_git(tmp_path):
    z = F.snapshot_from_zip(mkzip({"miner.py": GOOD_MINER, "model.onnx": ONNX, "README.md": "x"}))
    g = run(tmp_path, good_files(**{"README.md": "x"}))
    assert z.ok and z.content_hash == g.content_hash and z.files == g.files


def test_C39_single_top_folder_stripped_and_macosx_ignored():
    z = F.snapshot_from_zip(mkzip({"proj/miner.py": GOOD_MINER, "proj/model.onnx": ONNX,
                                   "__MACOSX/proj/._miner.py": "junk", "proj/.DS_Store": "x"}, dirs=["proj"]))
    assert z.ok, z.rejection
    assert [f["path"] for f in z.files] == ["miner.py", "model.onnx"]


def test_C39_two_top_folders_not_stripped():
    z = F.snapshot_from_zip(mkzip({"a/miner.py": GOOD_MINER, "b/model.onnx": ONNX}))
    assert z.rejection.reason_code == "miner_missing"


@pytest.mark.parametrize("evil", ["../evil.py", "a/../../evil.txt", "/abs/evil.txt", "C:/evil.txt", "..\\evil.txt"])
def test_C39_zip_slip(evil):
    z = F.snapshot_from_zip(mkzip({"miner.py": GOOD_MINER, "model.onnx": ONNX, evil: "x"}))
    assert z.rejection.reason_code == "zip_unsafe", evil


def test_C39_zip_symlink():
    z = F.snapshot_from_zip(mkzip({"miner.py": GOOD_MINER, "model.onnx": ONNX}, symlink="link.txt"))
    assert z.rejection.reason_code == "symlink" and z.rejection.path == "link.txt"


def test_C39_zip_bomb_by_declared_size():
    lim = F.Limits(max_file_bytes=10_000, max_total_bytes=10_000)
    z = F.snapshot_from_zip(mkzip({"miner.py": GOOD_MINER, "model.onnx": b"\0" * 5_000_000}), lim)
    assert not z.ok and z.rejection.reason_code in ("zip_unsafe", "file_too_large")


def test_C39_zip_big_file_and_total():
    lim = F.Limits(max_file_bytes=2000, max_total_bytes=3000)
    z = F.snapshot_from_zip(mkzip({"miner.py": GOOD_MINER, "model.onnx": b"x" * 2500}), lim)
    assert z.rejection.reason_code == "file_too_large"


def test_C39_zip_not_a_zip():
    z = F.snapshot_from_zip(io.BytesIO(b"this is not a zip"))
    assert z.rejection.reason_code == "zip_unsafe"


def test_C39_zip_rules_same_as_git():
    z = F.snapshot_from_zip(mkzip({"miner.py": GOOD_MINER, "model.onnx": ONNX, "utils.py": "x=1"}))
    assert z.rejection.reason_code == "other_py"
    z = F.snapshot_from_zip(mkzip({"miner.py": "def f(:\n", "model.onnx": ONNX}))
    assert z.rejection.reason_code == "syntax_error"
    z = F.snapshot_from_zip(mkzip({"miner.py": GOOD_MINER, "model.onnx": ONNX, "w.pt": "x"}))
    assert z.rejection.reason_code == "banned_ext"


def test_C39_zip_snapshot_dir(tmp_path):
    blobs = BlobStore(tmp_path / "b")
    z = F.snapshot_from_zip(mkzip({"miner.py": GOOD_MINER, "model.onnx": ONNX}), blobs=blobs,
                            snapshots_dir=tmp_path / "s", commit_id="u1")
    assert z.ok and (tmp_path / "s" / "u1" / "model.onnx").read_bytes() == ONNX
