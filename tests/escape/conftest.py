"""Fixtures for the container escape suite. Everything here needs a working docker + the chub-sandbox:1 image;
without them every test in this directory is skipped (not failed)."""
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fixtures"))
from sandbox_helpers import ROOT, make_jpegs, stage_miner  # noqa: E402

from hub.sandbox import Engine, Limits, run_snapshot  # noqa: E402


def pytest_collection_modifyitems(config, items):
    here = Path(__file__).parent
    for item in items:
        if here in Path(str(item.fspath)).parents:
            item.add_marker(pytest.mark.docker)


@pytest.fixture(scope="session")
def engine():
    e = Engine(docker_host=os.environ.get("CHUB_TEST_DOCKER_HOST"))
    if not e.ping():
        pytest.skip("docker is not available")
    if not e.image_present():
        pytest.skip("image chub-sandbox:1 missing: run sandbox_image/build.sh")
    return e


@pytest.fixture(scope="session")
def cpuset():
    """Two whole cores for the sandbox tests; override with CHUB_TEST_CPUSET=a,b (default: the last two cores)."""
    forced = os.environ.get("CHUB_TEST_CPUSET")
    if forced:
        return forced
    n = os.cpu_count() or 1
    return f"{n - 2},{n - 1}" if n >= 3 else "0"


@pytest.fixture(scope="session")
def imgs():
    return make_jpegs(10)


@pytest.fixture
def sandbox(engine, cpuset, tmp_path, imgs):
    """sandbox(miner_name, params=None, images=None, **limit_overrides) -> RunResult. Also checks that no
    container of that run is left behind."""
    runs = []

    def go(name, params=None, images=None, label=None, **limits):
        snap = stage_miner(name, tmp_path, params)
        label = label or f"test-{name}-{uuid.uuid4().hex[:6]}"
        kw = dict(cpuset=cpuset, memory_mb=512, tmpfs_mb=64, init_timeout_s=30, image_timeout_s=5)
        kw.update(limits)
        res = run_snapshot(engine, snap, images if images is not None else imgs, Limits(**kw), run_label=label)
        runs.append(label)
        return res

    yield go
    for label in runs:
        assert leftovers(engine, label) == [], f"container left behind for {label}"


def leftovers(engine, label=None):
    flt = f"label=chub.run={label}" if label else "label=chub.run"
    cp = subprocess.run([engine.docker_bin, "ps", "-aq", "--filter", flt], capture_output=True, env=engine._env())
    return cp.stdout.decode().split()


def pytest_configure(config):
    config.addinivalue_line("markers", "docker: needs a docker engine and the chub-sandbox:1 image")
