"""O-46 / G-27: secrets in request addresses never reach the log (the TV link key was in hub.log; found for CHUB-SEC)."""
from __future__ import annotations

import io
import logging
import logging.config

from hub import logsafe


def test_O46_tv_key_and_tokens_are_hidden_in_the_access_log():
    cfg = logsafe.uvicorn_log_config()
    assert "hide_secrets" in cfg["handlers"]["access"]["filters"]
    buf = io.StringIO()
    logging.config.dictConfig(cfg)
    h = logging.getLogger("uvicorn.access").handlers[0]
    h.stream = buf
    logging.getLogger("uvicorn.access").info('%s - "%s %s HTTP/%s" %d', "192.168.45.31:5000", "GET",
                                              "/tv/fruit-2026?k=EXAMPLEtvKEYaaaabbbbccccddddeeee&x=1", "1.1", 200)
    out = buf.getvalue()
    assert "EXAMPLEtvKEYaaaabbbbccccddddeeee" not in out and "k=<hidden>&x=1" in out
    assert logsafe.hide("/api/x?token=abc&password=p&page=2") == "/api/x?token=<hidden>&password=<hidden>&page=2"
    assert logsafe.hide("/c/fruit/board?view=final") == "/c/fruit/board?view=final"      # ordinary addresses stay
