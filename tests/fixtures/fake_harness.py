"""A stand-in for sandbox_image/harness.py that speaks the same protocol with scripted delays and faults.

Used by the driver unit tests to test timing and ordering without docker. Controlled by environment variables:
  FAKE_ECHO_MS / FAKE_PREDICT_MS / FAKE_INIT_MS   sleep inside each op
  FAKE_LOG                                        file that gets one line per op: "<op> <perf_counter>"
  FAKE_EXIT_AT_START                              exit with this code before sending hello
  FAKE_HELLO_DELAY_MS                             sleep before hello
"""
import json, os, struct, sys, time

fin, fout = sys.stdin.buffer, sys.stdout.buffer
env = os.environ


def sleep_ms(name):
    time.sleep(float(env.get(name, "0")) / 1000)


def note(op):
    if env.get("FAKE_LOG"):
        with open(env["FAKE_LOG"], "a") as f:
            f.write(f"{op} {time.perf_counter():.6f}\n")


def read():
    h = fin.read(4)
    if len(h) < 4:
        sys.exit(0)
    (n,) = struct.unpack(">I", h)
    return fin.read(n) if n else b""


def write(obj):
    b = json.dumps(obj).encode()
    fout.write(struct.pack(">I", len(b)) + b)
    fout.flush()


if env.get("FAKE_EXIT_AT_START"):
    sys.stderr.write("docker: Error response from daemon: fake create failure\n")
    sys.exit(int(env["FAKE_EXIT_AT_START"]))
sleep_ms("FAKE_HELLO_DELAY_MS")
write({"op": "hello", "v": 1})
while True:
    h = json.loads(read())
    op, seq = h["op"], h["seq"]
    if op in ("echo", "predict"):
        read()
    note(op)
    if op == "echo":
        sleep_ms("FAKE_ECHO_MS"); write({"seq": seq, "ok": True})
    elif op == "init":
        sleep_ms("FAKE_INIT_MS"); note("init-done"); write({"seq": seq, "ok": True})
    elif op == "predict":
        sleep_ms("FAKE_ECHO_MS"); sleep_ms("FAKE_PREDICT_MS")
        write({"seq": seq, "ok": True, "frame": {"frame_id": 0, "boxes": []}})
    elif op == "bye":
        write({"seq": seq, "ok": True, "peak_mem_mb": 12.5}); sys.exit(0)
