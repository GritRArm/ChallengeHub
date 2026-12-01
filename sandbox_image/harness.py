"""Challenge Hub sandbox harness: runs inside the container as `python -I /opt/chub/harness.py`.

It is the only code that talks to the hub driver, and it runs in the SAME process as the student's miner.
So nothing here is a security boundary against the miner (the container is); the goals are:
  * keep the protocol clean when the miner prints (fd 1 is redirected to fd 2 before the miner is imported),
  * classify failures into a small set of safe categories (the hub decides what text to show),
  * never put student-controlled text on the protocol; tracebacks go to stderr only.

Wire format (both directions): 4-byte big-endian length + payload.
  driver -> harness : JSON header frame; `echo` and `predict` are followed by one raw-bytes frame.
  harness -> driver : one JSON reply frame per request.  First frame after start is {"op":"hello"}.
Every request carries "seq"; the reply echoes it, so a desynchronised stream is detected.

Ops: init, echo, predict, bye.
Failure categories sent in-band: import_error, init_error, crash, bad_output, bad_input, protocol.
Process-level death (segfault, OOM kill, sys.exit) shows up to the driver as EOF and is classified there.
"""
import os
import sys
import time

# ---- protocol descriptors: set up before anything student-controlled can run -------------------------------------
# Move the real stdin/stdout to high, close-on-exec descriptors; then make fd 0 an empty file and fd 1 an alias of
# fd 2.  C libraries (onnxruntime, OpenCV, BLAS) write to fd 1 directly, so this must happen before the import.
import fcntl

_PROTO_IN = fcntl.fcntl(0, fcntl.F_DUPFD_CLOEXEC, 100)
_PROTO_OUT = fcntl.fcntl(1, fcntl.F_DUPFD_CLOEXEC, 100)
_devnull = os.open(os.devnull, os.O_RDONLY)
os.dup2(_devnull, 0)
os.close(_devnull)
os.dup2(2, 1)
sys.stdout = sys.stderr  # Python-level prints: unbuffered like stderr, so output survives a kill

import gc
import importlib.util
import json
import struct
import traceback
from pathlib import Path

import cv2
import numpy as np

MAX_IN_FRAME = 64 * 1024 * 1024    # an image is <= a few MB; anything bigger is a driver bug
MAX_OUT_FRAME = 16 * 1024 * 1024   # one frame's JSON; the driver enforces the same cap
SUBMISSION = Path(os.environ.get("CHUB_SUBMISSION", "/submission"))
THREADS = max(1, int(os.environ.get("CHUB_THREADS", "1") or 1))


# ---- framing -----------------------------------------------------------------------------------------------------
def _read_exact(n):
    buf = bytearray()
    while len(buf) < n:
        chunk = os.read(_PROTO_IN, min(1 << 20, n - len(buf)))
        if not chunk:
            raise EOFError
        buf += chunk
    return bytes(buf)


def read_frame():
    (n,) = struct.unpack(">I", _read_exact(4))
    if n > MAX_IN_FRAME:
        raise ValueError("frame too large")
    return _read_exact(n) if n else b""


def write_frame(payload):
    data = struct.pack(">I", len(payload)) + payload
    view = memoryview(data)
    while view:
        view = view[os.write(_PROTO_OUT, view):]


def reply(seq, **fields):
    fields["seq"] = seq
    write_frame(json.dumps(fields, allow_nan=True).encode())


def log(text):
    """Diagnostics go to stderr only; the driver keeps head+tail and the hub decides who sees it."""
    try:
        sys.stderr.write(text.rstrip("\n") + "\n")
        sys.stderr.flush()
    except Exception:
        pass


def log_exception(where):
    log(f"[chub] {where}:\n" + traceback.format_exc())


# ---- helpers -----------------------------------------------------------------------------------------------------
def _json_default(o):
    """Let miners return numpy scalars/arrays and pydantic models inside their dicts."""
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    if hasattr(o, "model_dump"):
        return o.model_dump()
    raise TypeError("not serializable")


def _peak_mem_mb():
    for name in ("memory.peak", "memory.max_usage_in_bytes"):
        for base in ("/sys/fs/cgroup", "/sys/fs/cgroup/memory"):
            try:
                with open(f"{base}/{name}") as f:
                    return round(int(f.read().strip()) / 1048576, 1)
            except Exception:
                continue
    return None


def _classify_result(res):
    """-> (frame_dict, None) or (None, detail). Detail codes are fixed words, never student text."""
    if not isinstance(res, (list, tuple)):
        return None, "not_list"
    if len(res) != 1:
        return None, "wrong_length"
    item = res[0]
    if hasattr(item, "model_dump"):
        item = item.model_dump()
    elif hasattr(item, "dict") and not isinstance(item, dict):
        item = item.dict()
    if not isinstance(item, dict):
        return None, "not_dict"
    if item.get("frame_id") != 0 or isinstance(item.get("frame_id"), bool):
        return None, "bad_frame_id"
    return item, None


# ---- main loop ---------------------------------------------------------------------------------------------------
def main():
    cv2.setNumThreads(THREADS)
    miner = None
    n_keypoints = 0
    write_frame(json.dumps({"op": "hello", "v": 1, "threads": THREADS}).encode())

    while True:
        try:
            header = json.loads(read_frame())
            op, seq = header["op"], header.get("seq")
        except EOFError:
            return 0
        except Exception:
            log_exception("bad request frame")
            return 3

        if op == "echo":
            payload = read_frame()
            reply(seq, ok=True, n=len(payload))

        elif op == "init":
            n_keypoints = int(header.get("n_keypoints", 0))
            t0 = time.perf_counter()
            try:
                spec = importlib.util.spec_from_file_location("miner", SUBMISSION / "miner.py")
                if spec is None or spec.loader is None or not (SUBMISSION / "miner.py").is_file():
                    log("[chub] import_error: /submission/miner.py not found")
                    reply(seq, ok=False, cat="import_error", detail="missing_file")
                    continue
                if str(SUBMISSION) not in sys.path:
                    sys.path.append(str(SUBMISSION))  # appended, so a student file cannot shadow numpy/cv2
                module = importlib.util.module_from_spec(spec)
                sys.modules["miner"] = module  # pydantic and pickle look the defining module up by name
                spec.loader.exec_module(module)
                cls = getattr(module, "Miner", None)
                if not callable(cls):
                    log("[chub] import_error: no class named Miner in miner.py")
                    reply(seq, ok=False, cat="import_error", detail="no_miner_class")
                    continue
            except SystemExit:
                log_exception("import_error (SystemExit)")
                reply(seq, ok=False, cat="import_error", detail="exit")
                continue
            except BaseException:
                log_exception("import_error")
                reply(seq, ok=False, cat="import_error", detail="exception")
                continue
            try:
                miner = cls(SUBMISSION)
            except SystemExit:
                log_exception("init_error (SystemExit)")
                reply(seq, ok=False, cat="init_error", detail="exit")
                continue
            except BaseException:
                log_exception("init_error")
                reply(seq, ok=False, cat="init_error", detail="exception")
                continue
            gc.collect()
            reply(seq, ok=True, init_ms=(time.perf_counter() - t0) * 1000)

        elif op == "predict":
            data = read_frame()
            if miner is None:
                reply(seq, ok=False, cat="protocol", detail="predict_before_init")
                continue
            img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
            if img is None or img.ndim != 3 or img.shape[2] != 3:
                reply(seq, ok=False, cat="bad_input", detail="undecodable_image")
                continue
            t0 = time.perf_counter()
            try:
                res = miner.predict_batch(batch_images=[img], offset=0, n_keypoints=n_keypoints)
            except SystemExit as e:
                # A deliberate exit is reported by the driver as "exited": die without replying.
                log("[chub] miner called exit during predict")
                sys.stderr.flush()
                os._exit(e.code if isinstance(e.code, int) else 0)
            except BaseException:
                log_exception("crash in predict_batch")
                reply(seq, ok=False, cat="crash", detail="exception")
                continue
            inner_ms = (time.perf_counter() - t0) * 1000
            frame, detail = _classify_result(res)
            if frame is None:
                log(f"[chub] bad_output: {detail}")
                reply(seq, ok=False, cat="bad_output", detail=detail)
                continue
            try:
                body = json.dumps({"ok": True, "seq": seq, "frame": frame, "inner_ms": inner_ms},
                                  default=_json_default, allow_nan=True).encode()
            except (TypeError, ValueError, RecursionError):
                log_exception("bad_output: result is not JSON-serializable")
                reply(seq, ok=False, cat="bad_output", detail="not_json")
                continue
            if len(body) > MAX_OUT_FRAME:
                log("[chub] bad_output: result larger than 16 MB")
                reply(seq, ok=False, cat="bad_output", detail="too_large")
                continue
            write_frame(body)

        elif op == "bye":
            reply(seq, ok=True, peak_mem_mb=_peak_mem_mb())
            return 0

        else:
            reply(seq, ok=False, cat="protocol", detail="unknown_op")
            return 3


if __name__ == "__main__":
    try:
        code = main()
    except BaseException:
        log_exception("harness fatal")
        code = 4
    try:
        sys.stderr.flush()
    except Exception:
        pass
    # os._exit: a miner's non-daemon threads or atexit hooks must not keep the container alive.
    os._exit(code)
