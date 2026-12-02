"""Driver logic without docker: the real harness (or a scripted fake one) runs as a plain host process.

Edge-case IDs in test names refer to docs/edge-cases.md. Container-level proofs live in tests/escape.
"""
import json
import statistics
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fixtures"))
from sandbox_helpers import FAKE_HARNESS, LocalEngine, make_jpegs, percentile, stage_miner  # noqa: E402

from hub.sandbox import Engine, EngineError, Limits, run_snapshot  # noqa: E402
from hub.sandbox.driver import _LogTail, _percentile  # noqa: E402
from hub.sandbox.engine import RunSpec, count_cpus  # noqa: E402


@pytest.fixture(scope="module")
def imgs():
    return make_jpegs(12)


def lim(**kw):
    base = dict(cpuset="0", init_timeout_s=20, image_timeout_s=10, start_timeout_s=30)
    base.update(kw)
    return Limits(**base)


def run(tmp_path, name, images, limits=None, params=None, engine=None, **kw):
    engine = engine or LocalEngine()
    snap = stage_miner(name, tmp_path, params)
    return run_snapshot(engine, snap, images, limits or lim(), run_label="unit", **kw), engine


# ---- happy path and shape ------------------------------------------------------------------------------------------
def test_ok_run_returns_frames_and_peak(tmp_path, imgs):
    seen = []
    res, _ = run(tmp_path, "empty_output", imgs, on_image=lambda i, o: seen.append((i, o.ref)))
    assert res.outcome == "ok" and res.category is None
    assert [o.ref for o in res.images] == [i.ref for i in imgs]
    assert all(o.frame == {"frame_id": 0, "boxes": []} and o.error is None for o in res.images)
    assert seen == list(enumerate(i.ref for i in imgs))
    assert res.init_ms is not None and res.echo_ms is not None and res.start_ms is not None


def test_R19_empty_output_is_valid(tmp_path, imgs):
    res, _ = run(tmp_path, "empty_output", imgs[:2])
    assert res.outcome == "ok"


def test_R20_extra_keys_pass_through(tmp_path, imgs):
    res, _ = run(tmp_path, "probe", imgs[:1])
    assert res.outcome == "ok" and "probe" in res.images[0].frame


# ---- failures -> outcomes ------------------------------------------------------------------------------------------
def test_R04_import_error(tmp_path, imgs):
    res, _ = run(tmp_path, "import_error", imgs)
    assert (res.outcome, res.category, res.message) == ("own_fail", "import_error", "import error")
    assert res.images == [] and "ModuleNotFoundError" in res.log_tail  # traceback only in the log


def test_R04_missing_miner_py(tmp_path, imgs):
    (tmp_path / "empty").mkdir()
    res = run_snapshot(LocalEngine(), tmp_path / "empty", imgs, lim(), run_label="unit")
    assert (res.outcome, res.category) == ("own_fail", "import_error")


def test_R05_init_error_message_has_no_student_text(tmp_path, imgs):
    res, _ = run(tmp_path, "crash_init", imgs)
    assert (res.outcome, res.category) == ("own_fail", "init_error")
    assert "SECRET-STUDENT-TEXT" not in res.message
    assert "SECRET-STUDENT-TEXT" in res.log_tail


def test_R06_init_timeout(tmp_path, imgs):
    t0 = time.perf_counter()
    res, _ = run(tmp_path, "slow", imgs, lim(init_timeout_s=1.0), params={"init_sleep_ms": 30000})
    assert (res.outcome, res.category) == ("own_fail", "init_timeout")
    assert time.perf_counter() - t0 < 10


def test_R08_crash_on_image_k(tmp_path, imgs):
    res, _ = run(tmp_path, "crash_on_k", imgs, params={"k": 2})
    assert (res.outcome, res.category, res.failed_index) == ("own_fail", "crash", 2)
    assert res.message == "crash at image 3/12"
    assert [o.error for o in res.images] == [None, None, "crash"]      # partial results kept, stream stopped
    assert res.images[0].frame is not None and res.images[2].frame is None
    assert "boom on image" in res.log_tail and "boom" not in res.message


def test_R09_hang_hard_timeout_with_warmup_multiplier(tmp_path, imgs):
    t0 = time.perf_counter()
    res, _ = run(tmp_path, "hang", imgs, lim(image_timeout_s=0.5, warmup=3), params={"at": 0})
    dt = time.perf_counter() - t0
    assert (res.outcome, res.category, res.failed_index) == ("own_fail", "timeout", 0)
    assert 1.5 <= dt - (res.start_ms or 0) / 1000 and dt < 8       # first image: 3 x 0.5 s


def test_R09_hang_after_warmup_uses_plain_timeout(tmp_path, imgs):
    res, _ = run(tmp_path, "hang", imgs, lim(image_timeout_s=0.5, warmup=3), params={"at": 5})
    assert (res.category, res.failed_index) == ("timeout", 5)
    assert res.message == "timeout at image 6/12"
    assert len(res.images) == 6 and res.images[5].ms is None


def test_R10_too_slow_stops_early(tmp_path):
    images = make_jpegs(40)
    res, _ = run(tmp_path, "slow", images, lim(latency_limit_ms=20, early_stop_after=20, early_stop_factor=2.0),
                 params={"sleep_ms": 100})
    assert (res.outcome, res.category) == ("own_fail", "too_slow")
    assert res.failed_index == 19 and len(res.images) == 20      # stopped right at the check, not after 40


def test_R10_no_early_stop_on_the_last_image(tmp_path):
    """Found in the offline rehearsal: with 20 images per eval the 'early' stop fired on the 20th image and threw a
    finished run away as RED. With no image left the normal latency gate decides (score kept, LAT dot)."""
    images = make_jpegs(20)
    res, _ = run(tmp_path, "slow", images, lim(latency_limit_ms=20, early_stop_after=20, early_stop_factor=2.0),
                 params={"sleep_ms": 100})
    assert res.outcome == "ok" and len(res.images) == 20


def test_R10_fast_enough_is_not_stopped(tmp_path, imgs):
    res, _ = run(tmp_path, "slow", make_jpegs(22), lim(latency_limit_ms=500), params={"sleep_ms": 30})
    assert res.outcome == "ok"


@pytest.mark.parametrize("mode,detail", [("two", "wrong_length"), ("zero", "wrong_length"),
                                         ("frame_id", "bad_frame_id")])
def test_R11_wrong_frame_count_or_id(tmp_path, imgs, mode, detail):
    res, _ = run(tmp_path, "wrong_count", imgs, params={"mode": mode})
    assert (res.outcome, res.category, res.failed_index, res.detail) == ("own_fail", "bad_output", 0, detail)


def test_R12_result_not_a_list(tmp_path, imgs):
    res, _ = run(tmp_path, "bad_output", imgs)
    assert (res.category, res.detail) == ("bad_output", "not_list")


def test_R21_prints_to_stdout_do_not_break_the_protocol(tmp_path, imgs):
    res, _ = run(tmp_path, "prints_stdout", imgs)
    assert res.outcome == "ok" and len(res.images) == len(imgs)
    assert "hello from init" in res.log_tail and "C-level puts" in res.log_tail   # went to the log instead
    assert all(o.frame["boxes"][0]["cls_id"] == 1 for o in res.images)


def test_R23_huge_stderr_is_truncated_to_64kb(tmp_path, imgs):
    res, _ = run(tmp_path, "huge_stderr", imgs[:2])
    assert res.outcome == "ok"
    assert len(res.log_tail.encode()) <= 64 * 1024
    assert "HEAD-MARKER" in res.log_tail and "TAIL-MARKER" in res.log_tail and "truncated" in res.log_tail


def test_R25_exits_early(tmp_path, imgs):
    res, _ = run(tmp_path, "exit_early", imgs, params={"at": 2, "how": "_exit"})
    assert (res.outcome, res.category, res.failed_index) == ("own_fail", "exited", 2)
    assert res.message == "exited before image 3"


def test_R25_sys_exit_is_exited_not_crash(tmp_path, imgs):
    res, _ = run(tmp_path, "exit_early", imgs, params={"at": 1, "how": "sys_exit"})
    assert (res.category, res.failed_index) == ("exited", 1)


def test_R25_killed_process_is_crash(tmp_path, imgs):
    res, _ = run(tmp_path, "exit_early", imgs, params={"at": 1, "how": "kill"})
    assert (res.category, res.failed_index) == ("crash", 1)


def test_R30_thread_count_is_passed_to_the_harness(tmp_path, imgs):
    eng = LocalEngine()
    res, _ = run(tmp_path, "probe", imgs[:1], lim(cpuset="0,1"), engine=eng)
    env = res.images[0].frame["probe"]["env"]
    assert env["CHUB_THREADS"] == "2"


# ---- timing --------------------------------------------------------------------------------------------------------
def test_echo_overhead_is_subtracted(tmp_path, imgs):
    """Fake harness: every op costs 50 ms of 'transport', predict adds 70 ms of real work."""
    eng = LocalEngine(harness=FAKE_HARNESS, env={"FAKE_ECHO_MS": "50", "FAKE_PREDICT_MS": "70"})
    snap = tmp_path / "s"
    snap.mkdir()
    res = run_snapshot(eng, snap, imgs[:8], lim(), run_label="unit")
    assert res.outcome == "ok"
    assert 50 <= res.echo_ms < 80
    ms = [o.ms for o in res.images]
    # ~70 (echo subtracted), not ~120. Allow a couple of outliers when the machine is busy.
    assert 60 <= statistics.median(ms) < 90, (ms, res.echo_ms)
    assert sum(1 for m in ms if not 55 <= m < 110) <= 2, (ms, res.echo_ms)


def test_p95_on_slow_miner(tmp_path):
    images = make_jpegs(23)
    res, _ = run(tmp_path, "slow", images, lim(warmup=3), params={"sleep_ms": 120})
    assert res.outcome == "ok"
    ms = [o.ms for o in res.images][3:]
    p95 = percentile(ms, 0.95)
    assert 105 <= p95 <= 200, ms
    assert min(ms) >= 105


def test_images_are_sent_only_after_init_finishes(tmp_path, imgs):
    log = tmp_path / "ops.log"
    eng = LocalEngine(harness=FAKE_HARNESS, env={"FAKE_LOG": str(log), "FAKE_INIT_MS": "400"})
    snap = tmp_path / "s"
    snap.mkdir()
    res = run_snapshot(eng, snap, imgs[:4], lim(), run_label="unit")
    assert res.outcome == "ok"
    rows = [l.split() for l in log.read_text().splitlines()]
    ops = [r[0] for r in rows]
    assert ops == ["echo"] * 5 + ["init", "init-done"] + ["predict"] * 4 + ["bye"]
    t = {r[0]: float(r[1]) for r in rows if r[0] in ("init-done",)}
    first_predict = next(float(r[1]) for r in rows if r[0] == "predict")
    assert first_predict >= t["init-done"]
    assert res.init_ms >= 400


def test_echo_calibration_payload_is_not_an_image(tmp_path, imgs):
    """The echo frames carry zeros of the first image's size, never the image itself."""
    eng = LocalEngine(harness=FAKE_HARNESS)
    snap = tmp_path / "s"
    snap.mkdir()
    run_snapshot(eng, snap, imgs[:2], lim(echo_samples=3), run_label="unit")
    # (content is not observable from the fake; covered by construction: driver sends bytes(size))
    import inspect
    from hub.sandbox import driver
    assert "payload = bytes(size)" in inspect.getsource(driver)


# ---- server side (grey) ---------------------------------------------------------------------------------------------
def test_R01_engine_down_is_grey_server_after_one_retry(tmp_path, imgs):
    eng = LocalEngine(fail_runs=99)
    res, _ = run(tmp_path, "empty_output", imgs, engine=eng)
    assert (res.outcome, res.category) == ("grey", "server")
    assert eng.runs == 2                       # exactly one retry


def test_R01_one_retry_recovers(tmp_path, imgs):
    eng = LocalEngine(fail_runs=1)
    res, _ = run(tmp_path, "empty_output", imgs[:3], engine=eng)
    assert res.outcome == "ok" and eng.runs == 2


def test_R01_container_create_failure_exit_code_is_grey(tmp_path, imgs):
    eng = LocalEngine(harness=FAKE_HARNESS, env={"FAKE_EXIT_AT_START": "125"})
    snap = tmp_path / "s"
    snap.mkdir()
    res = run_snapshot(eng, snap, imgs[:2], lim(), run_label="unit")
    assert (res.outcome, res.category, res.images) == ("grey", "server", [])
    assert "fake create failure" in res.log_tail
    assert eng.runs == 2


def test_R01_hello_timeout_is_grey(tmp_path, imgs):
    eng = LocalEngine(harness=FAKE_HARNESS, env={"FAKE_HELLO_DELAY_MS": "5000"})
    snap = tmp_path / "s"
    snap.mkdir()
    res = run_snapshot(eng, snap, imgs[:2], lim(start_timeout_s=0.5), run_label="unit")
    assert (res.outcome, res.category) == ("grey", "server")


def test_R02_snapshot_missing_is_grey(tmp_path, imgs):
    res = run_snapshot(LocalEngine(), tmp_path / "nope", imgs, lim(), run_label="unit")
    assert (res.outcome, res.category) == ("grey", "server") and res.message == "snapshot missing"


def test_bad_cpuset_is_grey_not_a_crash(tmp_path, imgs):
    res, _ = run(tmp_path, "empty_output", imgs, lim(cpuset="1;rm -rf /"))
    assert (res.outcome, res.category) == ("grey", "server")


# ---- cleanup -------------------------------------------------------------------------------------------------------
def test_cleanup_when_the_callback_raises(tmp_path, imgs):
    eng = LocalEngine()

    def boom(i, out):
        if i == 1:
            raise RuntimeError("callback bug")

    snap = stage_miner("empty_output", tmp_path)
    with pytest.raises(RuntimeError, match="callback bug"):
        run_snapshot(eng, snap, imgs, lim(), run_label="unit", on_image=boom)
    assert eng.removed and all(p.poll() is not None for p in eng.procs.values())


def test_staging_dir_is_removed(tmp_path, imgs):
    eng = LocalEngine()
    eng.staging_root = tmp_path / "stg"
    eng.staging_root.mkdir()
    res, _ = run(tmp_path, "empty_output", imgs[:2], engine=eng)
    assert res.outcome == "ok" and list(eng.staging_root.iterdir()) == []


# ---- small pure helpers ---------------------------------------------------------------------------------------------
def test_T04_percentile_formula():
    v = list(range(1, 21))       # 1..20
    assert _percentile(v, 0.95) == 19 and _percentile(v, 0.90) == 18 and _percentile([], 0.9) is None
    assert _percentile([5], 0.95) == 5


def test_logtail_bounds_memory_and_keeps_head_and_tail():
    t = _LogTail()
    t.feed(b"HEAD" + b"." * 100_000)
    for _ in range(200):
        t.feed(b"m" * 65536)
    t.feed(b"TAIL")
    s = t.text()
    assert len(s.encode()) <= 64 * 1024 and s.startswith("HEAD") and s.endswith("TAIL") and "truncated" in s
    assert len(t.head) + len(t.tail) <= 64 * 1024


def test_count_cpus():
    assert count_cpus("2,3") == 2 and count_cpus("4-7") == 4 and count_cpus("0") == 1 and count_cpus("0-1,4") == 3
    for bad in ("", "a", "1,,2", "1-", "-1", "1; ls"):
        with pytest.raises(ValueError):
            count_cpus(bad)


def test_stage_submission_skips_symlinks_and_sets_perms(tmp_path):
    src = tmp_path / "snap"
    (src / "sub").mkdir(parents=True)
    (src / "miner.py").write_text("x")
    (src / "sub" / "w.onnx").write_bytes(b"1234")
    (tmp_path / "secret.txt").write_text("host secret")
    (src / "link").symlink_to(tmp_path / "secret.txt")
    (src / "dirlink").symlink_to(tmp_path)
    (src / "miner.py").chmod(0o600)
    with Engine(staging_root=tmp_path).stage_submission(src) as dst:
        names = sorted(str(p.relative_to(dst)) for p in dst.rglob("*"))
        assert names == ["miner.py", "sub", "sub/w.onnx"]
        assert (dst / "miner.py").stat().st_mode & 0o777 == 0o644
        assert (dst / "sub").stat().st_mode & 0o777 == 0o755
    assert not dst.exists()


def test_O08_run_args_contain_every_mandatory_flag(tmp_path):
    e = Engine(docker_host="unix:///run/chub-engine.sock")
    a = e.run_args(RunSpec("chub-x", "lbl", "2,3", 4096, 512, 256, tmp_path, 2))
    j = " ".join(a)
    for needle in ["--network none", "--read-only", "--cap-drop ALL", "--security-opt no-new-privileges",
                   "--user 65534:65534", "--cpuset-cpus 2,3", "--cpus 2", "--memory 4096m", "--memory-swap 4096m",
                   "--pids-limit 512", "--tmpfs /tmp:rw,noexec,nosuid,size=256m", "--log-driver none",
                   "--label chub.run=lbl", "-e HOME=/tmp", "-e CHUB_THREADS=2", "-e OMP_NUM_THREADS=2",
                   "-e OPENBLAS_NUM_THREADS=2", "-e MKL_NUM_THREADS=2", f"type=bind,src={tmp_path},dst=/submission,readonly"]:
        assert needle in j, needle
    assert "--rm" not in a and "--privileged" not in a and "--volume" not in a and "-v" not in a
    assert a[-1] == "chub-sandbox:1" and e._env()["DOCKER_HOST"] == "unix:///run/chub-engine.sock"


def test_engine_without_docker_binary_reports_not_alive():
    e = Engine(docker_bin="/nonexistent/docker")
    assert e.ping() is False and e.image_present() is False
    with pytest.raises(EngineError):
        e.new_name() and e.load_image("/x.tar")
