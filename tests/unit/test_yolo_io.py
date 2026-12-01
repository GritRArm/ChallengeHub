"""YOLO label parsing, zip scanning, pairing and analysis (D-15…D-29, V-03). Malicious and messy zips are built here."""
from __future__ import annotations

import io
import struct
import zipfile

import pytest

from hub.gt import yolo_io
from hub.gt.yolo_io import ZipRefused, parse_label_text

CLASSES = [{"key": "apple", "name": "Apple"}, {"key": "pear", "name": "pear"}]


def make_zip(path, entries, compress=zipfile.ZIP_DEFLATED):
    """entries: (name, bytes) or (ZipInfo, bytes)."""
    with zipfile.ZipFile(path, "w", compress) as z:
        for name, data in entries:
            if isinstance(name, zipfile.ZipInfo):
                name.compress_type = compress
            z.writestr(name, data)
    return path


def jpg(seed: int) -> bytes:
    return b"\xff\xd8\xff\xe0 fake jpeg " + bytes([seed % 256]) * 40 + b"\xff\xd9"


def analyze(path, classes=CLASSES):
    return yolo_io.analyze_zip(path, classes)


# ---------------------------------------------------------------------------------------------- label lines
def test_D22_empty_file_is_negative_and_blank_lines_ignored():
    r = parse_label_text("")
    assert r.empty and r.boxes == [] and not r.problems
    assert parse_label_text("\n  \r\n\t\n").empty


def test_D28_crlf_bom_tabs_scientific_notation():
    r = parse_label_text("\ufeff0\t0.5  0.5\t0.2 0.2\r\n1 5e-1 5E-1 2e-1 .2\r\n")
    assert [b[0] for b in r.boxes] == [0, 1] and not r.problems
    assert r.boxes[0] == (0, 0.4, 0.4, 0.6, 0.6)
    assert r.boxes[1] == (1, 0.4, 0.4, 0.6, 0.6)
    assert yolo_io.decode_label_bytes(b"\xef\xbb\xbf0 .5 .5 .2 .2") == "0 .5 .5 .2 .2"


def test_D23_bad_class_dropped_with_line_numbers_and_needs_review():
    r = parse_label_text("0 .5 .5 .2 .2\n7 .5 .5 .2 .2\nx .5 .5 .2 .2\n-1 .5 .5 .2 .2\n1.0 .5 .5 .2 .2\n", valid_ids={0, 1})
    assert len(r.boxes) == 1 and r.needs_review
    assert [(p["line"], p["code"]) for p in r.problems] == [(2, "bad_class"), (3, "bad_class"), (4, "bad_class"), (5, "bad_class")]


def test_D24_segmentation_line_becomes_bbox_with_warning():
    r = parse_label_text("0 0.1 0.2 0.5 0.2 0.5 0.6 0.1 0.6\n")
    assert r.boxes == [(0, 0.1, 0.2, 0.5, 0.6)]
    assert [w["code"] for w in r.warnings] == ["segmentation_to_bbox"] and not r.problems


def test_D25_six_columns_drop_confidence_other_counts_rejected():
    r = parse_label_text("0 .5 .5 .2 .2 0.93\n0 .5 .5 .2\n0 .5 .5 .2 .2 .9 .1\n0 .5\n0 .5 .5 .2 .2 .9 .1 .1\n")
    assert len(r.boxes) == 2                                       # 6 columns and the 7-column line (a 3-point polygon)
    assert [w["code"] for w in r.warnings] == ["confidence_dropped", "segmentation_to_bbox"]
    assert [p["line"] for p in r.problems] == [2, 4, 5]          # 4, 2 and 8 columns are rejected


def test_D26_values_clipped_within_001_else_rejected_and_nan_inf_rejected():
    r = parse_label_text("0 0.5 0.5 0.2 1.005\n0 0.5 0.5 0.2 1.2\n0 -0.005 0.5 0.1 0.1\n0 nan 0.5 .2 .2\n0 0.5 inf .2 .2\n0 -inf .5 .2 .2\n0 1e999 .5 .2 .2\n")
    assert len(r.boxes) == 2
    codes = {p["line"]: p["code"] for p in r.problems}
    assert codes == {2: "out_of_range", 4: "non_finite", 5: "non_finite", 6: "non_finite", 7: "non_finite"}
    assert any(w["code"] == "value_clipped" for w in r.warnings)
    b = r.boxes[0]
    assert 0 <= min(b[1:]) and max(b[1:]) <= 1


def test_D27_zero_size_and_under_two_pixels_rejected():
    r = parse_label_text("0 .5 .5 0 .2\n0 .5 .5 .2 0\n0 .5 .5 .001 .5\n0 .5 .5 .02 .5\n", size=(100, 100))
    assert [(p["line"], p["code"]) for p in r.problems] == [(1, "zero_size"), (2, "zero_size"), (3, "too_small")]
    assert len(r.boxes) == 1                                      # 0.02 * 100 px = 2 px is kept


def test_D26_partly_outside_box_is_clipped_with_warning():
    r = parse_label_text("0 0.95 0.5 0.2 0.2\n")                 # right edge at 1.05
    assert r.boxes[0][3] == 1.0 and any(w["code"] == "box_clipped" for w in r.warnings)


def test_D28_non_numeric_junk_in_numbers_rejected():
    r = parse_label_text("0 1_0 .5 .2 .2\n0 0x1 .5 .2 .2\n0 .5 .5 .2 .2 # c\n")
    assert [p["code"] for p in r.problems] == ["bad_number", "bad_number", "bad_number"]


# ---------------------------------------------------------------------------------------------- names / yaml
def test_D29_names_list_dict_and_block_forms():
    assert yolo_io.parse_yaml_names("path: .\nnames: ['apple', \"pear\", kiwi]\nnc: 3\n") == ["apple", "pear", "kiwi"]
    assert yolo_io.parse_yaml_names("names: {0: apple, 1: 'pear'}\n") == ["apple", "pear"]
    assert yolo_io.parse_yaml_names("names:\n  0: apple\n  1: pear  # fruit\ntrain: x\n") == ["apple", "pear"]
    assert yolo_io.parse_yaml_names("names:\n  - apple\n  - pear\n") == ["apple", "pear"]
    assert yolo_io.parse_yaml_names("names: [a,\n  b,\n  c]\n") == ["a", "b", "c"]
    assert yolo_io.parse_yaml_names("train: x\n") is None


def test_D29_mapping_by_name_ignores_case_and_separators():
    m = yolo_io.propose_mapping(["Apple", "PEAR", "banana"], {0: 3, 2: 1}, CLASSES)
    assert m == {0: "apple", 1: "pear", 2: None}
    assert yolo_io.normalize_mapping(["apple", None], CLASSES) == {0: "apple", 1: None}
    with pytest.raises(Exception):
        yolo_io.normalize_mapping({"0": "grape"}, CLASSES)


# ---------------------------------------------------------------------------------------------- D-16 names
def test_D16_unsafe_names_skipped_and_reported_never_extracted(tmp_path):
    sym = zipfile.ZipInfo("link.jpg")
    sym.external_attr = 0o120777 << 16
    p = make_zip(tmp_path / "z.zip", [
        ("../evil.jpg", jpg(1)), ("/abs/evil.jpg", jpg(2)), ("C:\\win\\evil.png", jpg(3)), ("a/../../b.jpg", jpg(4)),
        ("ok/../x.jpg", jpg(5)), (sym, b"/etc/passwd"), ("good.jpg", jpg(6))])
    with zipfile.ZipFile(p) as zf:
        entries, skipped, _ = yolo_io.scan(zf)
    assert [e.name for e in entries] == ["good.jpg"]
    reasons = {s["name"]: s["reason"] for s in skipped}
    assert reasons["../evil.jpg"] == "path_traversal" and reasons["/abs/evil.jpg"] == "absolute_path"
    assert reasons["C:\\win\\evil.png"] == "absolute_path" and reasons["a/../../b.jpg"] == "path_traversal"
    assert reasons["link.jpg"] == "symlink" and reasons["ok/../x.jpg"] == "path_traversal"
    assert not (tmp_path.parent / "evil.jpg").exists()
    rep = analyze(p)
    assert rep["skipped"]["total"] == 6 and rep["images"]["total"] == 1


def test_D19_os_junk_ignored(tmp_path):
    p = make_zip(tmp_path / "z.zip", [("__MACOSX/._a.jpg", b"x"), ("__MACOSX/images/._b.txt", b"x"), ("images/._c.jpg", b"x"),
                                      ("images/.DS_Store", b"x"), ("Thumbs.db", b"x"), ("sub/desktop.ini", b"x"), ("images/a.jpg", jpg(1))])
    rep = analyze(p)
    assert rep["junk_ignored"] == 6 and rep["images"]["total"] == 1 and rep["skipped"]["total"] == 0


# ---------------------------------------------------------------------------------------------- D-17 whole-zip refusals
def test_D17_zip_bomb_refused(tmp_path):
    p = make_zip(tmp_path / "bomb.zip", [("images/a.jpg", jpg(1)), ("labels/big.txt", b"0" * (8 * 1024 * 1024))])
    with pytest.raises(ZipRefused) as e:
        analyze(p)
    assert e.value.code == "zip_bomb"


def test_D17_total_size_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(yolo_io, "MAX_TOTAL", 5000)
    p = make_zip(tmp_path / "z.zip", [(f"images/{i}.jpg", jpg(i) * 40) for i in range(10)], compress=zipfile.ZIP_STORED)
    with pytest.raises(ZipRefused) as e:
        analyze(p)
    assert e.value.code == "zip_too_big"


def test_D17_more_than_50k_entries(tmp_path):
    with zipfile.ZipFile(tmp_path / "many.zip", "w", zipfile.ZIP_STORED) as z:
        for i in range(50_001):
            z.writestr(f"l/{i}.txt", b"")
    with pytest.raises(ZipRefused) as e:
        analyze(tmp_path / "many.zip")
    assert e.value.code == "zip_too_many_entries"


def _patch_flag(path, bit):
    b = bytearray(path.read_bytes())
    i = 0
    while (i := b.find(b"PK\x03\x04", i)) != -1:
        b[i + 6] |= bit
        i += 4
    i = 0
    while (i := b.find(b"PK\x01\x02", i)) != -1:
        b[i + 8] |= bit
        i += 4
    path.write_bytes(bytes(b))


def test_D17_encrypted_refused(tmp_path):
    p = make_zip(tmp_path / "enc.zip", [("images/a.jpg", jpg(1))])
    _patch_flag(p, 0x1)
    with pytest.raises(ZipRefused) as e:
        analyze(p)
    assert e.value.code == "zip_encrypted"


def test_D17_crc_error_stops_the_import(tmp_path):
    p = make_zip(tmp_path / "crc.zip", [("images/a.jpg", jpg(1) * 5), ("labels/a.txt", b"0 .5 .5 .2 .2\n")], compress=zipfile.ZIP_STORED)
    b = bytearray(p.read_bytes())
    i = b.find(b"fake jpeg")
    b[i] ^= 0xFF
    p.write_bytes(bytes(b))
    with pytest.raises(ZipRefused) as e:
        analyze(p)
    assert e.value.code == "zip_crc"


def test_D17_not_a_zip(tmp_path):
    (tmp_path / "x.zip").write_bytes(b"this is not a zip at all" * 100)
    with pytest.raises(ZipRefused) as e:
        analyze(tmp_path / "x.zip")
    assert e.value.code == "zip_corrupt"


# ---------------------------------------------------------------------------------------------- D-18 pairing
def pairs_of(p):
    with zipfile.ZipFile(p) as zf:
        entries, _, _ = yolo_io.scan(zf)
        pr = yolo_io.pair_entries(entries)
    return ({next(e.name for e in entries if e.idx == i): l.name for i, l in pr["pairs"].items()},
            sorted(e.name for e in pr["ambiguous"]), sorted(e.name for e in pr["unlabeled"]), sorted(l.name for l in pr["orphans"]))


def test_D18_images_labels_swap_with_subsets(tmp_path):
    p = make_zip(tmp_path / "z.zip", [("train/images/a.jpg", jpg(1)), ("train/labels/a.txt", b""), ("val/images/a.jpg", jpg(2)),
                                      ("val/labels/a.txt", b"0 .5 .5 .2 .2"), ("images/test/b.jpg", jpg(3)), ("labels/test/b.txt", b"")])
    pairs, amb, unl, orph = pairs_of(p)
    assert pairs == {"train/images/a.jpg": "train/labels/a.txt", "val/images/a.jpg": "val/labels/a.txt",
                     "images/test/b.jpg": "labels/test/b.txt"}
    assert not amb and not unl and not orph
    rep = analyze(p)
    assert rep["tags"] == {"train": 1, "val": 1, "test": 1}                     # subsets become tags


def test_D18_same_folder_and_unique_stem_elsewhere(tmp_path):
    p = make_zip(tmp_path / "z.zip", [("set/a.jpg", jpg(1)), ("set/a.txt", b""), ("pics/b.jpg", jpg(2)), ("annot/b.txt", b"")])
    pairs, *_ = pairs_of(p)
    assert pairs == {"set/a.jpg": "set/a.txt", "pics/b.jpg": "annot/b.txt"}


def test_D18_ambiguous_is_unpaired(tmp_path):
    p = make_zip(tmp_path / "z.zip", [("x/a.jpg", jpg(1)), ("x/a.png", jpg(2)), ("x/a.txt", b""),          # two images, one stem
                                      ("p/c.jpg", jpg(3)), ("q/c.jpg", jpg(4)), ("labels/c.txt", b"")])    # stem not unique
    pairs, amb, unl, orph = pairs_of(p)
    assert pairs == {} and amb == ["p/c.jpg", "q/c.jpg", "x/a.jpg", "x/a.png"]
    assert orph == ["labels/c.txt", "x/a.txt"]                                  # reported, skipped (D-21)


def test_D20_case_insensitive_stems_and_orphans(tmp_path):
    p = make_zip(tmp_path / "z.zip", [("Images/IMG_1.JPG", jpg(1)), ("Labels/img_1.TXT", b""), ("labels/lonely.txt", b"0 .5 .5 .2 .2")])
    pairs, amb, unl, orph = pairs_of(p)
    assert pairs == {"Images/IMG_1.JPG": "Labels/img_1.TXT"} and orph == ["labels/lonely.txt"]


def test_D22_no_label_file_is_unlabeled(tmp_path):
    p = make_zip(tmp_path / "z.zip", [("images/a.jpg", jpg(1)), ("images/b.jpg", jpg(2)), ("labels/b.txt", b"")])
    rep = analyze(p)
    assert rep["images"]["unlabeled"] == 1 and rep["images"]["paired"] == 1 and rep["empty_labels"] == 1


# ---------------------------------------------------------------------------------------------- D-20 encodings
def _raw_name_zip(tmp_path, display, raw_bytes):
    """A zip whose names carry raw bytes and NO UTF-8 flag (what old Windows tools write)."""
    placeholder = b"Q" * len(raw_bytes)
    p = make_zip(tmp_path / "enc.zip", [(placeholder.decode() + ".jpg", jpg(1))])
    data = p.read_bytes().replace(placeholder, raw_bytes)
    p.write_bytes(data)
    return p


def test_D20_cp949_names_decoded(tmp_path):
    p = _raw_name_zip(tmp_path, "사과", "사과".encode("cp949"))
    with zipfile.ZipFile(p) as zf:
        assert not zf.infolist()[0].flag_bits & 0x800
        entries, _, _ = yolo_io.scan(zf)
    assert entries[0].name == "사과.jpg"


def test_D20_utf8_flag_utf8_without_flag_and_cp437_fallback(tmp_path):
    p = make_zip(tmp_path / "u.zip", [("사과/a.jpg", jpg(1))])                    # writestr sets the UTF-8 flag
    with zipfile.ZipFile(p) as zf:
        assert yolo_io.scan(zf)[0][0].name == "사과/a.jpg"
    p2 = _raw_name_zip(tmp_path, "é", "é".encode("utf-8"))                         # UTF-8 bytes, flag missing
    with zipfile.ZipFile(p2) as zf:
        assert yolo_io.scan(zf)[0][0].name == "é.jpg"
    p3 = _raw_name_zip(tmp_path, "caf", b"caf\x82")                                # cp437 é; invalid as UTF-8 and cp949
    with zipfile.ZipFile(p3) as zf:
        assert yolo_io.scan(zf)[0][0].name == "café.jpg"


# ---------------------------------------------------------------------------------------------- D-15 / D-29 analysis
def test_D15_duplicates_inside_the_zip_counted_once(tmp_path):
    p = make_zip(tmp_path / "z.zip", [("train/images/a.jpg", jpg(1)), ("val/images/a_copy.jpg", jpg(1)), ("images/b.jpg", jpg(2))])
    rep = analyze(p)
    assert rep["images"]["total"] == 3 and rep["images"]["unique"] == 2
    assert rep["images"]["duplicates_in_zip"]["total"] == 1


def test_D29_analyze_proposes_mapping_by_name(tmp_path):
    yaml = b"names:\n  0: Pear\n  1: apple\n  2: grape\n"
    p = make_zip(tmp_path / "z.zip", [("data.yaml", yaml), ("images/a.jpg", jpg(1)), ("labels/a.txt", b"0 .5 .5 .2 .2\n1 .4 .4 .2 .2\n2 .3 .3 .2 .2\n9 .3 .3 .2 .2\n")])
    rep = analyze(p)["classes"]
    assert rep["source"] == "data.yaml" and rep["names"] == ["Pear", "apple", "grape"]
    assert rep["proposal"] == {"0": "pear", "1": "apple", "2": None}
    assert rep["used"] == {"0": 1, "1": 1, "2": 1} and rep["needs_mapping"] and rep["unmatched_names"] == ["grape"]
    full = analyze(p)
    assert full["label_problems"]["counts"] == {"bad_class": 1} and full["label_problems"]["files"] == 1


def test_D29_no_yaml_means_teacher_must_supply_order(tmp_path):
    p = make_zip(tmp_path / "z.zip", [("images/a.jpg", jpg(1)), ("labels/a.txt", b"0 .5 .5 .2 .2\n")])
    c = analyze(p)["classes"]
    assert c["names"] is None and c["needs_mapping"] and c["used"] == {"0": 1} and c["proposal"] == {"0": None}


def test_D29_classes_txt_works_too(tmp_path):
    p = make_zip(tmp_path / "z.zip", [("classes.txt", b"apple\npear\n"), ("images/a.jpg", jpg(1)), ("labels/a.txt", b"1 .5 .5 .2 .2\n")])
    c = analyze(p)["classes"]
    assert c["source"] == "classes.txt" and c["proposal"] == {"0": "apple", "1": "pear"} and not c["needs_mapping"]


def test_D21_orphan_label_is_reported_and_skipped(tmp_path):
    """A label file with no image is listed in the import report and never imported (D-21)."""
    p = make_zip(tmp_path / "z.zip", [("images/a.jpg", jpg(1)), ("labels/a.txt", b"0 0.5 0.5 0.2 0.2\n"),
                                      ("labels/ghost.txt", b"1 0.5 0.5 0.3 0.3\n")])
    pairs, amb, unl, orph = pairs_of(p)
    assert pairs == {"images/a.jpg": "labels/a.txt"} and orph == ["labels/ghost.txt"]
    rep = analyze(p)
    orphans = rep["orphan_labels"]
    names = orphans["items"] if isinstance(orphans, dict) else orphans
    assert "labels/ghost.txt" in names                                            # reported
    assert rep["images"]["paired"] == 1 and rep["images"]["total"] == 1          # skipped: nothing made from it
