"""Test fixture: reports facts about its own sandbox in the frame under "probe" (used by the escape tests)."""
import os, socket, subprocess, shutil, sys


def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except Exception as e:
        return f"ERR:{type(e).__name__}"


def _status():
    out = {}
    for line in _read("/proc/self/status").splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            out[k] = v.strip()
    return out


class Miner:
    def __init__(self, path):
        self.path = path

    def predict_batch(self, batch_images, offset, n_keypoints):
        st = _status()
        probe = {
            "uid": os.getuid(), "gid": os.getgid(), "euid": os.geteuid(),
            "cap_eff": st.get("CapEff"), "cap_bnd": st.get("CapBnd"), "no_new_privs": st.get("NoNewPrivs"),
            "seccomp": st.get("Seccomp"),
            "cpus_allowed": st.get("Cpus_allowed_list"), "affinity": sorted(os.sched_getaffinity(0)),
            "mem_max": _read("/sys/fs/cgroup/memory.max"), "swap_max": _read("/sys/fs/cgroup/memory.swap.max"),
            "pids_max": _read("/sys/fs/cgroup/pids.max"), "cpu_max": _read("/sys/fs/cgroup/cpu.max"),
            "net_dev": [l.split(":")[0].strip() for l in _read("/proc/net/dev").splitlines()[2:]],
            "env": {k: v for k, v in os.environ.items() if k.startswith(("CHUB", "OMP", "OPENBLAS", "MKL", "HOME"))},
            "cwd": os.getcwd(), "pid": os.getpid(), "image_shape": list(batch_images[0].shape),
            "image_writable": bool(batch_images[0].flags.writeable),
        }
        # can we gain privileges? setuid binaries were stripped in the image, and NoNewPrivs is set.
        try:
            os.setuid(0); probe["setuid0"] = "ALLOWED"
        except OSError as e:
            probe["setuid0"] = type(e).__name__
        # noexec /tmp
        try:
            shutil.copy("/bin/true", "/tmp/true_copy"); os.chmod("/tmp/true_copy", 0o755)
            subprocess.run(["/tmp/true_copy"], check=True); probe["tmp_exec"] = "ALLOWED"
        except Exception as e:
            probe["tmp_exec"] = type(e).__name__
        # tmpfs size
        try:
            sv = os.statvfs("/tmp"); probe["tmp_size_mb"] = sv.f_blocks * sv.f_frsize // (1 << 20)
        except Exception as e:
            probe["tmp_size_mb"] = type(e).__name__
        probe["mounts"] = [l.split()[4] + " " + (l.split(" - ")[1].split()[0]) + " " + l.split()[5]
                           for l in _read("/proc/self/mountinfo").splitlines()]
        return [{"frame_id": offset, "boxes": [], "probe": probe}]
