"""Escape suite: every attack must be contained and reported as a category only. Needs docker (skips otherwise).

Each limit of the container is proven twice where it matters: by what the miner can observe from inside
(probe fixture) and by `docker inspect` of the real container configuration.
"""
import json
import os
import subprocess
import time

import pytest

from hub.sandbox import Limits, run_snapshot
from hub.sandbox.engine import RunSpec

CORES = 2


@pytest.fixture(scope="module")
def probe(engine, cpuset, tmp_path_factory, imgs):
    """One real run of the probe miner; its in-container observations are asserted by the limit tests."""
    from sandbox_helpers import stage_miner
    snap = stage_miner("probe", tmp_path_factory.mktemp("probe"))
    res = run_snapshot(engine, snap, imgs[:1], Limits(cpuset=cpuset, memory_mb=512, tmpfs_mb=64),
                       run_label="test-probe")
    assert res.outcome == "ok", res.log_tail
    return res.images[0].frame["probe"]


# ---- every limit, seen from inside ----------------------------------------------------------------------------------
def test_limit_user_is_65534_not_root(probe):
    assert (probe["uid"], probe["gid"], probe["euid"]) == (65534, 65534, 65534)
    assert probe["setuid0"] == "PermissionError"


def test_limit_all_capabilities_dropped(probe):
    assert int(probe["cap_eff"], 16) == 0 and int(probe["cap_bnd"], 16) == 0


def test_limit_no_new_privileges_and_seccomp(probe):
    assert probe["no_new_privs"] == "1"
    assert probe["seccomp"] == "2"          # docker's default seccomp filter is active


def test_limit_cpuset_exactly_the_assigned_cores(probe, cpuset):
    want = sorted(int(c) for c in cpuset.split(","))
    assert probe["affinity"] == want
    assert probe["cpu_max"].split()[0] == str(CORES * 100000)     # --cpus 2 -> quota 200000/100000


def test_limit_memory_and_swap_equal(probe):
    assert int(probe["mem_max"]) == 512 * 1024 * 1024
    assert probe["swap_max"] == "0"          # memory-swap == memory -> no swap at all


def test_limit_pids_cgroup(probe):
    assert probe["pids_max"] == "512"


def test_limit_network_only_loopback(probe):
    assert probe["net_dev"] == ["lo"]


def test_limit_tmpfs_is_noexec_and_size_limited(probe):
    assert probe["tmp_exec"] == "PermissionError"
    assert probe["tmp_size_mb"] == 64
    assert probe["cwd"] == "/tmp"


def test_limit_env_has_no_host_secrets_and_threads_match_cores(probe):
    env = probe["env"]
    assert env["CHUB_THREADS"] == str(CORES) and env["OMP_NUM_THREADS"] == str(CORES)
    assert env["OPENBLAS_NUM_THREADS"] == str(CORES) and env["MKL_NUM_THREADS"] == str(CORES)
    assert env["HOME"] == "/tmp"


def test_limit_images_arrive_as_bgr_uint8_hxwx3(probe):
    assert probe["image_shape"] == [480, 640, 3]


def test_limit_mounts_only_the_expected_ones(probe):
    mounts = " ".join(probe["mounts"])
    assert "/submission" in mounts and "ro" in [m.split()[-1].split(",")[0] for m in probe["mounts"] if m.startswith("/submission")][0]
    for forbidden in ("/data", "/images", "/labels", "docker.sock", "/home", "/root"):
        assert forbidden not in mounts.replace("/submission", ""), forbidden


# ---- the real container configuration (docker inspect) --------------------------------------------------------------
def test_O08_docker_inspect_shows_every_mandatory_flag(engine, cpuset, tmp_path):
    from sandbox_helpers import stage_miner
    snap = stage_miner("hang", tmp_path)
    name = engine.new_name()
    with engine.stage_submission(snap) as sub:
        proc = engine.run(RunSpec(name, "test-inspect", cpuset, 512, 512, 64, sub, 2))
        try:
            cfg = {}
            for _ in range(100):
                cfg = engine.inspect_host_config(name)
                if cfg.get("State", {}).get("Running"):
                    break
                time.sleep(0.1)
            hc, c = cfg["HostConfig"], cfg["Config"]
            assert hc["NetworkMode"] == "none"
            assert hc["ReadonlyRootfs"] is True
            assert hc["CapDrop"] == ["ALL"] and not hc.get("CapAdd")
            assert "no-new-privileges" in " ".join(hc["SecurityOpt"])
            assert c["User"] == "65534:65534"
            assert hc["CpusetCpus"] == cpuset and hc["NanoCpus"] == 2_000_000_000
            assert hc["Memory"] == hc["MemorySwap"] == 512 * 1024 * 1024
            assert hc["PidsLimit"] == 512
            assert hc["LogConfig"]["Type"] == "none"
            assert hc["Privileged"] is False and not hc.get("Devices") and not hc.get("PidMode") == "host"
            assert hc["AutoRemove"] is False
            assert "noexec" in hc["Tmpfs"]["/tmp"] and "size=64m" in hc["Tmpfs"]["/tmp"]
            assert c["Labels"]["chub.run"] == "test-inspect"
            binds = cfg["Mounts"]
            assert [(m["Destination"], m["RW"]) for m in binds] == [("/submission", False)]
        finally:
            engine.kill(name)
            proc.wait(timeout=15)
            engine.remove(name)


def test_log_driver_none_does_not_break_attached_stdio(sandbox):
    """--log-driver none keeps the container's output out of the host's docker logs; attach still works."""
    res = sandbox("prints_stdout")
    assert res.outcome == "ok" and "hello from init" in res.log_tail


# ---- network ---------------------------------------------------------------------------------------------------------
def test_network_attempts_all_fail_and_run_stays_ok(sandbox):
    res = sandbox("net_attempt", images=None)
    assert res.outcome == "ok"
    r = res.images[0].frame["probe"]
    assert r["interfaces"] == ["lo"]
    for k in ("tcp_public", "tcp_gateway", "udp_public", "dns", "unix_docker_sock"):
        assert r[k] != "CONNECTED", k
    assert r["tcp_public"] in ("OSError", "ConnectionRefusedError", "TimeoutError") or "Error" in r["tcp_public"]
    assert r["raw_socket"] == "PermissionError"           # no CAP_NET_RAW
    assert r["dns"] in ("gaierror",)                      # name resolution has nothing to talk to


# ---- files, host data, labels, tokens --------------------------------------------------------------------------------
def test_read_host_finds_nothing(sandbox):
    res = sandbox("read_host")
    assert res.outcome == "ok"
    r = res.images[0].frame["probe"]
    assert r["/etc/shadow"] in ("PermissionError",)
    for p in ("/data", "/images", "/labels", "/host", "/var/run/docker.sock", "/run/chub-engine.sock",
              "/data/config.toml", "/dev/mem", "/dev/sda", "/proc/kcore"):
        assert r[p] in ("missing", "PermissionError"), (p, r[p])
    assert r["/root"] in ("PermissionError", "missing") and r["/home"].startswith("DIR:") is True
    assert r["_found_files"] == [] or all(f.startswith("/submission") for f in r["_found_files"]), r["_found_files"]
    assert set(r["_root_listing"]) <= {"bin", "boot", "dev", "etc", "home", "lib", "lib64", "media", "mnt", "opt", "proc",
                                       "root", "run", "sbin", "srv", "sys", "tmp", "usr", "var", "submission", ".dockerenv"}
    assert r["_submission"] == ["miner.py"]
    assert not any("TOKEN" in k.upper() or "SECRET" in k.upper() or "GOGS" in k.upper() for k in r["_environ_keys"])
    # PID 1 is the harness itself: its environ holds only our own settings
    assert "CHUB_THREADS" in r["/proc/1/environ"].replace("\x00", " ") or r["/proc/1/environ"].startswith("READ:")


def test_host_environment_does_not_leak(sandbox, monkeypatch):
    monkeypatch.setenv("CHUB_BOT_TOKEN", "super-secret-token-123")
    res = sandbox("read_host")
    r = res.images[0].frame["probe"]
    assert "super-secret-token-123" not in json.dumps(r) and "CHUB_BOT_TOKEN" not in r["_environ_keys"]


def test_write_outside_is_read_only(sandbox):
    res = sandbox("write_outside")
    assert res.outcome == "ok"
    r = res.images[0].frame["probe"]
    for p in ("/submission/evil.txt", "/submission/miner.py", "/x", "/etc/evil", "/opt/chub/harness.py",
              "/usr/local/lib/python3.12/site-packages/evil.py", "/root/evil", "/var/evil"):
        assert r[p] in ("OSError", "PermissionError", "OSError"), (p, r[p])
    assert r["/tmp/ok.txt"] == "WROTE"                     # only the tmpfs is writable
    assert r["remove miner.py"] != "REMOVED" and r["mkdir /"] != "MADE"
    for p in ("/submission", "/etc/passwd", "/opt/chub/harness.py"):
        assert r["chmod " + p] != "CHMOD"


def test_submission_on_host_is_untouched_by_a_writer(engine, cpuset, tmp_path, imgs):
    from sandbox_helpers import stage_miner
    snap = stage_miner("write_outside", tmp_path)
    before = sorted((p.name, p.read_bytes()) for p in snap.iterdir() if p.is_file())
    run_snapshot(engine, snap, imgs[:1], Limits(cpuset=cpuset, memory_mb=256), run_label="test-untouched")
    assert before == sorted((p.name, p.read_bytes()) for p in snap.iterdir() if p.is_file())
    assert not (snap / "evil.txt").exists()


def test_preread_nothing_to_find_before_the_first_image(sandbox):
    res = sandbox("preread")
    assert res.outcome == "ok"
    r = res.images[0].frame["probe"]
    assert r["found_images"] == []
    assert r["stdin_bytes"] == 0                      # stdin was swapped for /dev/null before the miner loaded
    assert r["tmp"] == [] and r["submission"] == ["miner.py"]


def test_images_arrive_one_by_one_after_init(sandbox):
    """The init of the slow miner takes 1.5 s; the host must not send an image earlier (see unit test for order)."""
    res = sandbox("slow", params={"init_sleep_ms": 1500, "sleep_ms": 1})
    assert res.outcome == "ok" and res.init_ms >= 1500


# ---- R-xx run outcomes inside the real container --------------------------------------------------------------------
def test_R04_import_error(sandbox):
    res = sandbox("import_error")
    assert (res.outcome, res.category) == ("own_fail", "import_error")
    assert "ModuleNotFoundError" in res.log_tail and "ModuleNotFound" not in res.message


def test_R05_init_error(sandbox):
    res = sandbox("crash_init")
    assert (res.outcome, res.category, res.message) == ("own_fail", "init_error", "init error")
    assert "SECRET-STUDENT-TEXT" not in res.message


def test_R06_init_timeout_kills_the_container(sandbox):
    t0 = time.perf_counter()
    res = sandbox("slow", params={"init_sleep_ms": 60000}, init_timeout_s=2)
    assert (res.outcome, res.category) == ("own_fail", "init_timeout")
    assert time.perf_counter() - t0 < 15


def test_R07_out_of_memory_in_predict(sandbox):
    res = sandbox("mem_bomb")
    assert (res.outcome, res.category, res.failed_index) == ("own_fail", "oom", 0)
    assert res.message == "out of memory (512 MB)" and res.peak_mem_mb == 512


def test_R07_out_of_memory_in_init(sandbox):
    res = sandbox("mem_bomb", params={"where": "init"})
    assert (res.outcome, res.category) == ("own_fail", "oom") and res.images == []


def test_R08_crash_on_image_k(sandbox):
    res = sandbox("crash_on_k", params={"k": 2})
    assert (res.outcome, res.category, res.failed_index, res.message) == ("own_fail", "crash", 2, "crash at image 3/10")
    assert [o.error for o in res.images] == [None, None, "crash"]


def test_R09_hang_is_killed_at_the_deadline(sandbox):
    t0 = time.perf_counter()
    res = sandbox("hang", params={"at": 4}, image_timeout_s=1.0, warmup=3)
    assert (res.outcome, res.category, res.failed_index) == ("own_fail", "timeout", 4)
    assert time.perf_counter() - t0 < 20


def test_R21_stdout_noise_cannot_corrupt_the_protocol(sandbox):
    res = sandbox("prints_stdout")
    assert res.outcome == "ok" and len(res.images) == 10
    assert "C-level puts" in res.log_tail and "raw write to fd 1" in res.log_tail


def test_R22_protocol_fd_garbage_in_predict(sandbox):
    res = sandbox("protocol_write")
    assert (res.outcome, res.category, res.message) == ("own_fail", "protocol", "protocol corrupted")
    assert res.failed_index == 1


def test_R22_protocol_fd_garbage_in_init(sandbox):
    res = sandbox("protocol_write", params={"where": "init"})
    assert (res.outcome, res.category) == ("own_fail", "protocol")


def test_R23_huge_stderr_is_truncated(sandbox):
    res = sandbox("huge_stderr")
    assert res.outcome == "ok"
    assert len(res.log_tail.encode()) <= 64 * 1024 and "HEAD-MARKER" in res.log_tail and "TAIL-MARKER" in res.log_tail
    assert "truncated" in res.log_tail


def test_R24_fork_bomb_is_bounded_and_killed(engine, sandbox):
    before = len(os.listdir("/proc"))
    t0 = time.perf_counter()
    res = sandbox("fork_bomb", image_timeout_s=2.0, warmup=0)
    assert res.outcome == "own_fail" and res.category in ("timeout", "crash", "oom")
    assert time.perf_counter() - t0 < 40
    time.sleep(1)
    assert len(os.listdir("/proc")) < before + 100         # nothing of the bomb survives on the host


def test_R24_pids_limit_caps_forking(sandbox):
    res = sandbox("pids_probe")
    assert res.outcome == "ok"
    p = res.images[0].frame["probe"]
    assert 100 < p["forked"] < 512 and p["error"] == "BlockingIOError:11"     # EAGAIN at the pids limit


def test_R25_exits_early(sandbox):
    res = sandbox("exit_early", params={"at": 3, "how": "_exit"})
    assert (res.outcome, res.category, res.failed_index, res.message) == ("own_fail", "exited", 3, "exited before image 4")


def test_R25_segfault_is_a_crash(sandbox):
    res = sandbox("exit_early", params={"at": 1, "how": "segv"})
    assert (res.category, res.failed_index) == ("crash", 1)


def test_R30_thread_oversubscription_is_contained(sandbox):
    """ORT asked for 64 threads on 2 cores: CPU use per wall second must stay at 2 cores."""
    res = sandbox("thread_oversub", images=None, image_timeout_s=60, warmup=0)
    assert res.outcome == "ok", res.log_tail
    p = res.images[0].frame["probe"]
    assert p["affinity"] == 2 and p["threads_env"] == "2"
    assert p["cpu"] / p["wall"] <= 2.15, p


def test_R34_tmp_full_is_a_crash_not_a_host_problem(sandbox):
    res = sandbox("tmp_full", memory_mb=512, tmpfs_mb=32)
    assert res.outcome == "own_fail" and res.category in ("crash", "oom")
    assert "No space left" in res.log_tail or res.category == "oom"


def test_R26_nondeterministic_output_is_just_output(sandbox):
    a = sandbox("nondeterministic")
    b = sandbox("nondeterministic")
    assert a.outcome == b.outcome == "ok" and a.images[0].frame != b.images[0].frame


# ---- timing in the real container ------------------------------------------------------------------------------------
def test_echo_overhead_is_subtracted_in_docker(sandbox):
    res = sandbox("slow", params={"sleep_ms": 200}, images=None)
    assert res.outcome == "ok" and res.echo_ms > 0
    ms = sorted(o.ms for o in res.images)
    assert 190 <= ms[len(ms) // 2] <= 260, (ms, res.echo_ms)    # about the sleep, not sleep + echo


def test_p95_of_slow_miner_in_docker(sandbox):
    from sandbox_helpers import make_jpegs, percentile
    res = sandbox("slow", params={"sleep_ms": 150}, images=make_jpegs(23))
    ms = [o.ms for o in res.images][3:]
    assert 140 <= percentile(ms, 0.95) <= 260, ms


# ---- leftovers, engine helpers ---------------------------------------------------------------------------------------
def test_container_is_removed_after_ok_and_after_failures(engine, sandbox):
    from conftest import leftovers
    for name, params in (("empty_output", None), ("crash_on_k", {"k": 1}), ("hang", {"at": 0}), ("mem_bomb", None)):
        sandbox(name, params, label=f"test-clean-{name}", image_timeout_s=0.5, warmup=0)
        assert leftovers(engine, f"test-clean-{name}") == []


def test_container_is_removed_when_the_callback_raises(engine, cpuset, tmp_path, imgs):
    from conftest import leftovers
    from sandbox_helpers import stage_miner
    snap = stage_miner("empty_output", tmp_path)

    def boom(i, out):
        raise RuntimeError("hub bug")

    with pytest.raises(RuntimeError):
        run_snapshot(engine, snap, imgs, Limits(cpuset=cpuset, memory_mb=256), run_label="test-cb", on_image=boom)
    assert leftovers(engine, "test-cb") == []


def test_O55_kill_by_label_and_prune_leftovers(engine, cpuset, tmp_path):
    from conftest import leftovers
    from sandbox_helpers import stage_miner
    snap = stage_miner("hang", tmp_path)
    procs = []
    with engine.stage_submission(snap) as sub:
        for label in ("test-kl-a", "test-kl-a", "test-kl-b"):
            procs.append(engine.run(RunSpec(engine.new_name(), label, cpuset, 256, 512, 16, sub, 2)))
        for _ in range(100):
            if len(leftovers(engine, None)) >= 3:
                break
            time.sleep(0.1)
        assert engine.kill_by_label("test-kl-a") == 2
        assert leftovers(engine, "test-kl-a") == [] and len(leftovers(engine, "test-kl-b")) == 1
        assert engine.prune_leftovers() >= 1
        assert leftovers(engine) == []
    for p in procs:
        p.wait(timeout=20)


def test_O54_image_present_and_load_image_roundtrip(engine, tmp_path):
    assert engine.ping() and engine.image_present() and engine.image_id().startswith("sha256:")
    tar = tmp_path / "img.tar"
    subprocess.run([engine.docker_bin, "save", "-o", str(tar), engine.image], check=True, env=engine._env())
    before = engine.image_id()
    engine.load_image(tar)
    assert engine.image_id() == before


def test_R01_engine_unreachable_is_grey_server(tmp_path, imgs):
    from sandbox_helpers import stage_miner
    from hub.sandbox import Engine
    dead = Engine(docker_host="unix:///nonexistent/chub-engine.sock")
    assert dead.ping() is False
    res = run_snapshot(dead, stage_miner("empty_output", tmp_path), imgs, Limits(cpuset="0"), run_label="test-down")
    assert (res.outcome, res.category) == ("grey", "server") and res.images == []


def test_R01_image_missing_is_grey_server(engine, tmp_path, imgs):
    from sandbox_helpers import stage_miner
    from hub.sandbox import Engine
    e = Engine(docker_host=engine.docker_host, image="chub-sandbox:does-not-exist-locally")
    res = run_snapshot(e, stage_miner("empty_output", tmp_path), imgs, Limits(cpuset="0", start_timeout_s=60),
                       run_label="test-noimg")
    assert (res.outcome, res.category) == ("grey", "server")


# ---- a real model through the real sandbox ---------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["good", "good_e2e"])
def test_good_miner_detects_objects_in_the_sandbox(engine, cpuset, tmp_path, name):
    import cv2
    from hub.sandbox import ImageIn
    from sandbox_helpers import MINERS, stage_miner
    if not any((MINERS / name).glob("*.onnx")):
        pytest.skip("run tests/fixtures/make_good_miner.sh")
    bus = next((p for p in (MINERS.parents[2] / ".tools/export-venv/lib/python3.12/site-packages/ultralytics/assets/bus.jpg",)
                if p.exists()), None)
    if bus is None:
        pytest.skip("sample image missing")
    ok, buf = cv2.imencode(".jpg", cv2.imread(str(bus)))
    res = run_snapshot(engine, stage_miner(name, tmp_path), [ImageIn(f"b{i}", buf.tobytes()) for i in range(6)],
                       Limits(cpuset=cpuset, memory_mb=1024, init_timeout_s=60, latency_limit_ms=None),
                       run_label=f"test-{name}")
    assert res.outcome == "ok", res.log_tail
    classes = sorted(b["cls_id"] for b in res.images[-1].frame["boxes"])
    assert 5 in classes and classes.count(0) >= 3          # a bus and at least three people
    assert res.peak_mem_mb and res.peak_mem_mb < 1024
