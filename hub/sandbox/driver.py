"""Host side of the sandbox protocol: start a container, time every image, map every failure to an outcome.

Outcomes (docs/edge-cases.md R-01..R-34):
  ok        the miner answered every image
  own_fail  the student's fault -> RED on the board (category says why)
  grey      our fault (engine, snapshot, harness input) -> never counts against the student

Timing: the clock is `time.perf_counter()` on purpose (not hub.clock): these are real durations of an external
process, a fake clock would make every deadline meaningless.
"""
from __future__ import annotations

import json
import math
import os
import select
import shutil
import statistics
import struct
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

from .engine import EngineError, RunSpec, count_cpus

FRAME_MAX = 16 * 1024 * 1024   # the harness never sends more; a larger length means the stream is corrupted
LOG_MAX = 64 * 1024
ECHO_PAYLOAD_MAX = 4 * 1024 * 1024
_perf = time.perf_counter


@dataclass
class Limits:
    cpuset: str                    # e.g. "2,3" (whole cores, assigned by the job worker)
    memory_mb: int = 4096          # memory == memory-swap
    pids: int = 512
    tmpfs_mb: int = 256
    init_timeout_s: float = 60
    image_timeout_s: float = 5.0   # hard per-image timeout (x3 for warm-up images)
    warmup: int = 3                # first N images excluded from latency
    early_stop_after: int = 20     # check p90 after this many images
    early_stop_factor: float = 2.0  # stop if p90 > factor * latency_limit
    latency_limit_ms: float | None = None
    start_timeout_s: float = 45    # container start until the harness says hello (extension, see report)
    echo_samples: int = 5          # extension: how many echoes are medianed for the overhead


@dataclass
class ImageIn:
    ref: str        # opaque id, never a file name
    data: bytes     # normalized JPEG bytes (8-bit sRGB, long side <= 1920)


@dataclass
class ImageOut:
    ref: str
    frame: dict | None   # the miner's raw result for this image (dict), or None if it failed
    ms: float | None     # host-measured round trip minus echo overhead
    error: str | None    # category for this image, if any


@dataclass
class RunResult:
    outcome: str          # "ok" | "own_fail" | "grey"
    category: str | None  # import_error, init_error, init_timeout, oom, crash, timeout, too_slow,
                          # bad_output, protocol, exited, server
    message: str          # safe short text (fixed phrases only; no student-controlled text)
    failed_index: int | None   # 0-based index of the image that failed
    images: list[ImageOut]     # one entry per image attempted, the failing one last (frame None, error=category)
    init_ms: float | None
    echo_ms: float | None      # median echo overhead that was subtracted
    log_tail: str              # head+tail of stderr, <= 64 KB (student-controlled text: caller decides who sees it)
    peak_mem_mb: float | None
    # extensions (all optional, defaults keep the documented constructor working)
    echo_max_ms: float | None = None      # slowest calibration echo (R-31 "host busy" check)
    start_ms: float | None = None         # container start -> hello
    detail: str | None = None             # fixed-word detail code from the harness, e.g. "wrong_length"


class _Fail(Exception):
    def __init__(self, kind: str, detail: str | None = None):
        self.kind, self.detail = kind, detail   # kind: timeout | eof | proto


# ---- stderr collector ---------------------------------------------------------------------------------------------
class _LogTail:
    """Keeps the first and last 32 KB of everything read, so a miner spewing gigabytes costs O(1) memory."""

    def __init__(self, cap: int = LOG_MAX):
        self.half = cap // 2 - 64
        self.head = bytearray()
        self.tail = bytearray()
        self.dropped = 0

    def feed(self, chunk: bytes) -> None:
        if len(self.head) < self.half:
            take = self.half - len(self.head)
            self.head += chunk[:take]
            chunk = chunk[take:]
        if chunk:
            self.tail += chunk
            if len(self.tail) > self.half:
                over = len(self.tail) - self.half
                self.dropped += over
                del self.tail[:over]

    def text(self) -> str:
        mid = f"\n...[truncated {self.dropped} bytes]...\n" if self.dropped else ""
        raw = bytes(self.head) + mid.encode() + bytes(self.tail)
        return raw.decode("utf-8", errors="replace").replace("\x00", "")


def _drain(fd: int, sink: _LogTail) -> None:
    try:
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                return
            sink.feed(chunk)
    except OSError:
        return


# ---- framed channel -----------------------------------------------------------------------------------------------
class _Channel:
    def __init__(self, proc: subprocess.Popen):
        self.wfd = proc.stdin.fileno()
        self.rfd = proc.stdout.fileno()
        os.set_blocking(self.wfd, False)
        os.set_blocking(self.rfd, False)
        self.buf = bytearray()

    def send(self, *frames: bytes, deadline: float) -> None:
        data = b"".join(struct.pack(">I", len(f)) + f for f in frames)
        view = memoryview(data)
        while view:
            try:
                view = view[os.write(self.wfd, view):]
            except BlockingIOError:
                left = deadline - _perf()
                if left <= 0:
                    raise _Fail("timeout")
                select.select([], [self.wfd], [], min(left, 0.5))
            except (BrokenPipeError, OSError):
                raise _Fail("eof")

    def _fill(self, need: int, deadline: float) -> None:
        while len(self.buf) < need:
            left = deadline - _perf()
            if left <= 0:
                raise _Fail("timeout")
            r, _, _ = select.select([self.rfd], [], [], min(left, 0.5))
            if not r:
                continue
            try:
                chunk = os.read(self.rfd, 1 << 20)
            except BlockingIOError:
                continue
            except OSError:
                raise _Fail("eof")
            if not chunk:
                raise _Fail("eof")
            self.buf += chunk

    def recv(self, deadline: float) -> bytes:
        self._fill(4, deadline)
        (n,) = struct.unpack(">I", bytes(self.buf[:4]))
        if n > FRAME_MAX:
            raise _Fail("proto", "frame_length")
        self._fill(4 + n, deadline)
        payload = bytes(self.buf[4:4 + n])
        del self.buf[:4 + n]
        return payload

    def recv_json(self, deadline: float, seq: int) -> dict:
        raw = self.recv(deadline)
        try:
            obj = json.loads(raw)
        except ValueError:
            raise _Fail("proto", "not_json")
        if not isinstance(obj, dict) or obj.get("seq", seq) != seq:
            raise _Fail("proto", "bad_seq")
        return obj


def _percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    return s[max(math.ceil(q * len(s)) - 1, 0)]


# ---- one container run --------------------------------------------------------------------------------------------
class _Session:
    def __init__(self, engine, snapshot_dir, images, limits, run_label, n_keypoints, on_image):
        self.engine, self.snapshot_dir, self.images = engine, Path(snapshot_dir), images
        self.limits, self.run_label, self.n_keypoints, self.on_image = limits, run_label, n_keypoints, on_image
        self.name = engine.new_name()
        self.proc: subprocess.Popen | None = None
        self.log = _LogTail()
        self.drain: threading.Thread | None = None
        self.seq = 0
        self.outs: list[ImageOut] = []
        self.init_ms = self.echo_ms = self.echo_max = self.start_ms = None
        self.peak = None
        self.retryable = False

    # -- result builders
    def _result(self, outcome, category, message, idx=None, detail=None) -> RunResult:
        return RunResult(outcome, category, message, idx, self.outs, self.init_ms, self.echo_ms,
                         self.log.text(), self.peak, echo_max_ms=self.echo_max, start_ms=self.start_ms, detail=detail)

    def _grey(self, message="server error", detail=None) -> RunResult:
        return self._result("grey", "server", message, None, detail)

    def _own(self, category, message, idx=None, detail=None) -> RunResult:
        return self._result("own_fail", category, message, idx, detail)

    # -- process control
    def _terminate(self) -> dict:
        """Hard-kill the container and the docker CLI process; return the container state (OOMKilled...)."""
        p = self.proc
        state: dict = {}
        if p is not None:
            if p.poll() is None:
                try:
                    self.engine.kill(self.name)
                except EngineError:
                    pass
                try:
                    p.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    p.kill()
                    try:
                        p.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        pass
            try:
                state = self.engine.inspect_state(self.name)
            except EngineError:
                state = {}
            if self.drain is not None:
                self.drain.join(timeout=3)   # let the last stderr bytes arrive before the log is read
        return state

    def _after_death(self, stage: str, idx: int | None) -> RunResult:
        """The stream ended (EOF) or we gave up: look at how the container died."""
        state = self._terminate()
        rc = state.get("ExitCode", self.proc.returncode if self.proc else None)
        if state.get("OOMKilled"):
            self.peak = float(self.limits.memory_mb)
            return self._own("oom", f"out of memory ({self.limits.memory_mb} MB)", idx)
        if rc == 0:
            msg = f"exited before image {idx + 1}" if idx is not None else "exited during init"
            return self._own("exited", msg, idx)
        if stage == "init":
            return self._own("init_error", "init error (process died)", None)
        return self._own("crash", self._at("crash", idx), idx)

    def _at(self, what: str, idx: int | None) -> str:
        n = len(self.images)
        return f"{what} at image {idx + 1}/{n}" if idx is not None else what

    # -- protocol helpers
    def _request(self, header: dict, payload: bytes | None, deadline: float) -> dict:
        self.seq += 1
        header = dict(header, seq=self.seq)
        frames = [json.dumps(header).encode()] + ([payload] if payload is not None else [])
        self.chan.send(*frames, deadline=deadline)
        return self.chan.recv_json(deadline, self.seq)

    def execute(self) -> RunResult:
        lim, engine = self.limits, self.engine
        try:
            cores = count_cpus(lim.cpuset)
            stage_cm = engine.stage_submission(self.snapshot_dir)
            sub = stage_cm.__enter__()
        except (EngineError, ValueError, OSError) as e:
            self.log.feed(f"[hub] {type(e).__name__}: {e}".encode())
            return self._grey("snapshot missing" if isinstance(e, EngineError) else "server error")
        try:
            return self._execute_staged(sub, cores)
        finally:
            stage_cm.__exit__(None, None, None)

    def _execute_staged(self, sub: Path, cores: int) -> RunResult:
        lim, engine = self.limits, self.engine
        spec = RunSpec(self.name, self.run_label, lim.cpuset, lim.memory_mb, lim.pids, lim.tmpfs_mb, sub, cores)
        t_spawn = _perf()
        try:
            self.proc = engine.run(spec)
        except (EngineError, OSError) as e:
            self.log.feed(f"[hub] cannot start container: {e}".encode())
            self.retryable = True
            return self._grey("container could not be started")
        self.chan = _Channel(self.proc)
        self.drain = threading.Thread(target=_drain, args=(self.proc.stderr.fileno(), self.log), daemon=True)
        self.drain.start()

        # -- 1. hello (container + harness imports). Nothing student-controlled has run yet: failure = server.
        try:
            hello = self.chan.recv(t_spawn + lim.start_timeout_s)
            if json.loads(hello).get("op") != "hello":
                raise ValueError
        except (_Fail, ValueError):
            self._terminate()
            self.retryable = True
            return self._grey("container did not start")
        self.start_ms = (_perf() - t_spawn) * 1000

        # -- 2. echo calibration (before the miner is imported; payload is zeros, never an eval image)
        size = min(len(self.images[0].data), ECHO_PAYLOAD_MAX) if self.images else 0
        payload = bytes(size)
        samples = []
        try:
            for _ in range(max(1, lim.echo_samples)):
                t0 = _perf()
                rep = self._request({"op": "echo"}, payload, t0 + 10)
                if not rep.get("ok"):
                    raise _Fail("proto", "echo")
                samples.append((_perf() - t0) * 1000)
        except _Fail:
            self._terminate()
            return self._grey("echo calibration failed")
        self.echo_ms = statistics.median(samples)
        self.echo_max = max(samples)

        # -- 3. init (imports miner.py and builds Miner): the student's code runs from here on
        t0 = _perf()
        try:
            rep = self._request({"op": "init", "n_keypoints": self.n_keypoints}, None, t0 + lim.init_timeout_s)
        except _Fail as f:
            if f.kind == "timeout":
                self._terminate()
                return self._own("init_timeout", f"init timed out after {lim.init_timeout_s:g} s")
            if f.kind == "proto":
                self._terminate()
                return self._own("protocol", "protocol corrupted", detail=f.detail)
            return self._after_death("init", None)
        self.init_ms = (_perf() - t0) * 1000
        if not rep.get("ok"):
            cat = rep.get("cat")
            self._terminate()
            if cat == "import_error":
                return self._own("import_error", "import error", detail=_word(rep.get("detail")))
            if cat == "init_error":
                return self._own("init_error", "init error", detail=_word(rep.get("detail")))
            return self._own("protocol", "protocol corrupted")

        # -- 4. images one by one
        times: list[float] = []   # latency of images after warm-up
        total = len(self.images)
        for i, img in enumerate(self.images):
            hard = lim.image_timeout_s * (3 if i < lim.warmup else 1)
            t0 = _perf()
            try:
                rep = self._request({"op": "predict", "i": i}, img.data, t0 + hard)
            except _Fail as f:
                dt = _perf() - t0
                if f.kind == "timeout":
                    self._add_fail(img, "timeout")
                    state = self._terminate()
                    if state.get("OOMKilled"):
                        self.peak = float(lim.memory_mb)
                        self.outs[-1].error = "oom"
                        return self._own("oom", f"out of memory ({lim.memory_mb} MB)", i)
                    return self._own("timeout", self._at("timeout", i), i)
                if f.kind == "proto":
                    self._add_fail(img, "protocol")
                    self._terminate()
                    return self._own("protocol", "protocol corrupted", i, f.detail)
                self._add_fail(img, "crash")
                res = self._after_death("predict", i)
                self.outs[-1].error = res.category
                return res
            ms = max((_perf() - t0) * 1000 - self.echo_ms, 0.0)
            if not rep.get("ok"):
                cat, detail = rep.get("cat"), _word(rep.get("detail"))
                self._add_fail(img, cat if cat in _IMAGE_CATS else "protocol")
                self._terminate()
                if cat == "crash":
                    return self._own("crash", self._at("crash", i), i, detail)
                if cat == "bad_output":
                    return self._own("bad_output", self._at("bad output", i), i, detail)
                if cat == "bad_input":      # our own image could not be decoded: never the student's fault
                    return self._result("grey", "server", "image problem", i, detail)
                return self._own("protocol", "protocol corrupted", i, detail)
            frame = rep.get("frame")
            if not isinstance(frame, dict):
                self._add_fail(img, "protocol")
                self._terminate()
                return self._own("protocol", "protocol corrupted", i)
            out = ImageOut(img.ref, frame, ms, None)
            self.outs.append(out)
            if i >= lim.warmup:
                times.append(ms)
            if self.on_image:
                self.on_image(i, out)
            n_done = i + 1
            # R-10: the early stop only saves time, so it needs images still to come (with N = 20 it would throw away
            # a finished run); the last image leaves the verdict to the normal latency gate (score kept)
            if lim.latency_limit_ms and n_done == lim.early_stop_after and n_done < total:
                p90 = _percentile(times, 0.90)
                if p90 is not None and p90 > lim.early_stop_factor * lim.latency_limit_ms:
                    self._terminate()
                    return self._own("too_slow", "too slow, stopped", i)

        # -- 5. goodbye: peak memory. Everything is already scored, so trouble here does not fail the run.
        try:
            rep = self._request({"op": "bye"}, None, _perf() + 10)
            pk = rep.get("peak_mem_mb")
            self.peak = float(pk) if isinstance(pk, (int, float)) and not isinstance(pk, bool) else None
        except _Fail:
            pass
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
        self._terminate()
        return self._result("ok", None, "ok")

    def _add_fail(self, img: ImageIn, cat: str) -> None:
        out = ImageOut(img.ref, None, None, cat)
        self.outs.append(out)
        if self.on_image:
            self.on_image(len(self.outs) - 1, out)

    def cleanup(self) -> None:
        """Always runs: kill, remove the container (by name and by label), close pipes, stop the drain thread."""
        try:
            self._terminate()
        except Exception:
            pass
        for fn in (lambda: self.engine.remove(self.name), lambda: self.engine.kill_by_label(self.run_label)):
            try:
                fn()
            except Exception:
                pass
        p = self.proc
        if p is not None:
            for f in (p.stdin, p.stdout):
                try:
                    f.close()
                except Exception:
                    pass
            if self.drain:
                self.drain.join(timeout=5)
            try:
                p.stderr.close()
            except Exception:
                pass


_IMAGE_CATS = {"crash", "bad_output", "bad_input", "protocol"}


def _word(v) -> str | None:
    """Detail codes from the harness are fixed lowercase words; anything else is dropped."""
    return v if isinstance(v, str) and len(v) <= 32 and v.replace("_", "").isalnum() and v.islower() else None


def run_snapshot(engine, snapshot_dir: Path, images: Iterable[ImageIn], limits: Limits, *,
                 run_label: str, n_keypoints: int = 0, on_image: Callable[[int, ImageOut], None] | None = None
                 ) -> RunResult:
    """Run one snapshot over `images` in a fresh sandbox container and return what happened.

    `on_image(index, ImageOut)` is called after every image (including the failing one). The run stops at the
    first failure; `images` in the result then holds only the images attempted. A failure to create/start the
    container is retried once (R-01) before it is reported as GREY "server".
    """
    imgs = images if hasattr(images, "__len__") and hasattr(images, "__getitem__") else list(images)
    result: RunResult | None = None
    for attempt in (0, 1):
        s = _Session(engine, snapshot_dir, imgs, limits, run_label, n_keypoints, on_image)
        try:
            result = s.execute()
        finally:
            s.cleanup()
        if not (s.retryable and result.outcome == "grey" and not s.outs):
            break
        time.sleep(0.5)
    return result
