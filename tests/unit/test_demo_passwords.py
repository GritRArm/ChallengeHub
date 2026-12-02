"""The demo's sign-in passwords: random per build, kept on --rebuild, fixed only for tests."""
from __future__ import annotations

from hub.demo.build import choose_passwords, guide, read_kept_passwords


def test_demo_passwords_are_random_by_default():
    a, b = choose_passwords(False, None), choose_passwords(False, None)
    assert a != b and a[0].startswith("Teach-") and a[1].startswith("Demo-")


def test_demo_rebuild_keeps_the_passwords_from_the_old_account_sheet():
    info = {"teacher": ("msrivera", "Teach-0example0"), "password_all": "Demo-0example0", "tv": "/tv/fruit-2026?k=x"}
    sheet = guide(info)
    assert read_kept_passwords(sheet) == ("Teach-0example0", "Demo-0example0")
    assert choose_passwords(False, read_kept_passwords(sheet)) == ("Teach-0example0", "Demo-0example0")
    assert read_kept_passwords("not a demo sheet") is None
    assert choose_passwords(True, None) == ("Teacher-Demo-2026", "Demo-Pass-2026")
