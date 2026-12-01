"""API route modules. Each module exposes `routes`; `all_routes()` collects them."""
from __future__ import annotations


def all_routes() -> list:
    from . import auth, users
    out: list = []
    for m in (auth, users):
        out += m.routes
    return out
