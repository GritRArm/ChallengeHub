"""API route modules. Each module exposes `routes`; `all_routes()` collects every module listed in MODULES
that exists (so modules built in parallel can be added without editing this file again)."""
from __future__ import annotations

import importlib
import logging

log = logging.getLogger("chub.api")
MODULES = ("auth", "users", "gogs_link", "challenges", "entrants", "groups", "commits", "evals", "board",
           "gt", "channel", "notify", "admin", "tv", "validators", "kit", "library")


def all_routes() -> list:
    out: list = []
    for name in MODULES:
        try:
            m = importlib.import_module(f"{__name__}.{name}")
        except ModuleNotFoundError as e:
            if e.name == f"{__name__}.{name}":
                continue
            raise
        out += m.routes
    return out
