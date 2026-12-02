"""Secrets never reach the log files (G-27, O-46, O-57).

The classroom TV link carries its read-only key in the address (`/tv/<slug>?k=…`); uvicorn's access log printed the
whole request line, so the key landed in `hub.log` and in the diagnostics zip (found while writing CHUB-SEC). This
filter hides query values named k, key, token, password or secret in every access-log line.
"""
from __future__ import annotations

import copy
import logging
import re

QUERY_SECRET = re.compile(r"([?&](?:k|key|token|password|secret)=)[^&\s\"']+", re.I)


def hide(text: str) -> str:
    return QUERY_SECRET.sub(r"\1<hidden>", text)


class HideSecrets(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = hide(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(hide(a) if isinstance(a, str) else a for a in record.args)
        return True


def uvicorn_log_config() -> dict:
    """uvicorn's own logging set-up with the filter on its access handler."""
    from uvicorn.config import LOGGING_CONFIG
    cfg = copy.deepcopy(LOGGING_CONFIG)
    cfg.setdefault("filters", {})["hide_secrets"] = {"()": "hub.logsafe.HideSecrets"}
    for name in ("access", "default"):
        if name in cfg.get("handlers", {}):
            cfg["handlers"][name].setdefault("filters", []).append("hide_secrets")
    return cfg
