"""P-30 / S-14: every page, every role, in every state of a young hub, on a plain-HTTP LAN address (Chromium).

This runs tests/sitecheck/empty_states.py: a hub with nothing in it is walked through six states (fresh, nothing, classes,
draft challenge, open challenge without entrants, student joined) and opened as signed-out, waiting, student, validator and
teacher at 1280 and 390 px. It must find no JS error, 5xx, raw key, "undefined", /c// link, endless loading shape,
sideways scroll or wrong "Page not found". Firefox and WebKit: `tests/sitecheck/run.sh fresh`.

Run: .venv/bin/python -m pytest -q -p no:cacheprovider tests/ui/test_sitecheck_empty.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parents[1] / "sitecheck"))
import empty_states  # noqa: E402
import teacher_build  # noqa: E402


def test_P30_S14_every_role_every_page_in_every_young_hub_state_on_plain_http(tmp_path):
    ip = empty_states.lan_ip()
    if ip.startswith("127."):
        pytest.skip("no non-loopback address on this machine")
    from hub import app as hub_app
    old = hub_app.STATIC_DIR
    hub_app.STATIC_DIR = teacher_build.build(tmp_path / "web")
    try:
        res = empty_states.run("chromium", tmp_path / "out", ip)
    finally:
        hub_app.STATIC_DIR = old
    bad = [f"{r['state']} {r['role']} {r['w']} {r['path']}: {r['problems']}" for r in res if r["problems"]]
    assert len(res) > 400
    assert bad == [], "\n".join(bad[:40])
