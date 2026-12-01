"""Process-wide handles (config, blob store, sandbox engine) for code that runs outside a request:
job workers, the scheduler, the CLI. Set once at start-up (app lifespan or tests)."""
from __future__ import annotations

from .blobs import BlobStore
from .config import Config

_cfg: Config | None = None
_blobs: BlobStore | None = None
_engine = None


def init(cfg: Config, blob_store: BlobStore | None = None, engine=None) -> None:
    global _cfg, _blobs, _engine
    _cfg = cfg
    _blobs = blob_store or BlobStore(cfg.path("blobs"))
    _engine = engine


def cfg() -> Config:
    if _cfg is None:
        raise RuntimeError("app_state.init() not called")
    return _cfg


def blobs() -> BlobStore:
    if _blobs is None:
        raise RuntimeError("app_state.init() not called")
    return _blobs


def engine():
    global _engine
    if _engine is None:
        from .sandbox.engine import Engine
        c = cfg()
        _engine = Engine(docker_bin=c.docker, docker_host=c.engine_host or None, image=c.sandbox_image)
    return _engine


def set_engine(engine) -> None:
    global _engine
    _engine = engine
