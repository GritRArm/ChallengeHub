"""Thin wrapper around the docker CLI. Only this module knows docker flags.

Why the CLI and not a Python SDK: the same code must work against the system docker (dev) and against our own
`chub-engine` on a private socket (prod, `DOCKER_HOST=unix:///run/chub-engine.sock`), with no extra dependency.

Every container flag below is mandatory (docs/plan.md §3 item 1) and is proven by tests/escape/test_escape.py.
Containers are NOT started with --rm: the driver must read `State.OOMKilled` after the process died, and then
removes the container itself (see driver.run_snapshot). Leftovers carry the label `chub.run=<label>`.
"""
from __future__ import annotations

import contextlib
import os
import shutil
import stat
import subprocess
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

IMAGE = "chub-sandbox:1"
LABEL_KEY = "chub.run"


def count_cpus(cpuset: str) -> int:
    """Number of cores in a cpuset string such as "2,3" or "4-7" (validated: digits, commas, dashes only)."""
    n = 0
    for part in cpuset.split(","):
        a, dash, b = part.partition("-")
        ok = a.isascii() and a.isdigit() and (not dash or (b.isascii() and b.isdigit() and int(b) >= int(a)))
        if not ok:
            raise ValueError(f"bad cpuset {cpuset!r}")
        n += (int(b) - int(a) + 1) if dash else 1
    return max(n, 1)


class EngineError(RuntimeError):
    """The engine (docker daemon, CLI, image) is unusable. Never the student's fault -> GREY 'server'."""


@dataclass
class RunSpec:
    name: str
    label: str
    cpuset: str
    memory_mb: int
    pids: int
    tmpfs_mb: int
    submission_dir: Path
    threads: int


class Engine:
    def __init__(self, docker_bin: str = "docker", docker_host: str | None = None, image: str = IMAGE,
                 staging_root: str | os.PathLike | None = None):
        self.docker_bin = docker_bin
        self.docker_host = docker_host
        self.image = image
        self.staging_root = Path(staging_root) if staging_root else None
        self._data_root: str | None = None

    # ---- plumbing -----------------------------------------------------------------------------------------------
    def _env(self) -> dict:
        env = dict(os.environ)
        if self.docker_host:
            env["DOCKER_HOST"] = self.docker_host
        for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
            env.pop(k, None)  # the CLI talks to a local socket; a proxy would only get in the way
        return env

    def _docker(self, *args: str, timeout: float = 30, input: bytes | None = None,
                check: bool = False) -> subprocess.CompletedProcess:
        try:
            cp = subprocess.run([self.docker_bin, *args], capture_output=True, timeout=timeout, input=input,
                                env=self._env())
        except FileNotFoundError as e:
            raise EngineError(f"docker binary not found: {self.docker_bin}") from e
        except subprocess.TimeoutExpired as e:
            raise EngineError(f"docker {args[0]} timed out") from e
        if check and cp.returncode != 0:
            raise EngineError(f"docker {args[0]} failed: {cp.stderr.decode(errors='replace')[-300:]}")
        return cp

    # ---- health and image ---------------------------------------------------------------------------------------
    def ping(self) -> bool:
        try:
            return self._docker("version", "--format", "{{.Server.Version}}", timeout=10).returncode == 0
        except EngineError:
            return False

    def image_id(self) -> str | None:
        try:
            cp = self._docker("image", "inspect", "--format", "{{.Id}}", self.image, timeout=15)
        except EngineError:
            return None
        return cp.stdout.decode().strip() if cp.returncode == 0 else None

    def image_present(self) -> bool:
        return self.image_id() is not None

    def load_image(self, tar_path: str | os.PathLike) -> None:
        self._docker("load", "-i", str(tar_path), timeout=300, check=True)

    # ---- container bookkeeping ----------------------------------------------------------------------------------
    def _ids(self, label_filter: str) -> list[str]:
        cp = self._docker("ps", "-aq", "--filter", f"label={label_filter}", timeout=20)
        return cp.stdout.decode().split() if cp.returncode == 0 else []

    def kill_by_label(self, label: str) -> int:
        """Force-remove every container of one run (kills it first). Returns how many were removed."""
        ids = self._ids(f"{LABEL_KEY}={label}")
        if ids:
            self._docker("rm", "-f", *ids, timeout=60)
        return len(ids)

    def prune_leftovers(self) -> int:
        """Remove all sandbox containers (e.g. after a hub crash). Call only when no run is active."""
        ids = self._ids(LABEL_KEY)
        if ids:
            self._docker("rm", "-f", *ids, timeout=120)
        return len(ids)

    # ---- engine disk (O-36) ---------------------------------------------------------------------------------------
    def data_root(self) -> str | None:
        """Folder where the engine keeps images and containers (chub-engine: <install>/engine). Asked once."""
        if self._data_root is None:
            try:
                cp = self._docker("info", "--format", "{{.DockerRootDir}}", timeout=15)
            except EngineError:
                return None
            self._data_root = cp.stdout.decode().strip() if cp.returncode == 0 else ""
        return self._data_root or None

    def data_root_free(self) -> int | None:
        """Free bytes on the engine's disk, or None when the engine cannot say."""
        root = self.data_root()
        if not root:
            return None
        try:
            return shutil.disk_usage(root).free
        except OSError:
            return None

    def prune_space(self) -> int:
        """Free engine disk without touching running work: finished sandbox containers (exited / created / dead) and
        unused, untagged image layers. The tagged sandbox image and running containers are never removed.
        Returns how many containers were removed."""
        ids: list[str] = []
        for status in ("exited", "created", "dead"):
            cp = self._docker("ps", "-aq", "--filter", f"label={LABEL_KEY}", "--filter", f"status={status}", timeout=20)
            if cp.returncode == 0:
                ids += cp.stdout.decode().split()
        if ids:
            self._docker("rm", "-f", *ids, timeout=120)
        self._docker("image", "prune", "-f", timeout=300)
        return len(ids)

    def kill(self, name: str) -> None:
        self._docker("kill", name, timeout=20)

    def remove(self, name: str) -> None:
        self._docker("rm", "-f", name, timeout=60)

    def inspect_state(self, name: str) -> dict:
        """{'OOMKilled': bool, 'ExitCode': int, 'Running': bool} or {} when the container is gone."""
        cp = self._docker("inspect", "--format",
                          "{{.State.OOMKilled}} {{.State.ExitCode}} {{.State.Running}}", name, timeout=15)
        if cp.returncode != 0:
            return {}
        oom, code, running = cp.stdout.decode().split()
        return {"OOMKilled": oom == "true", "ExitCode": int(code), "Running": running == "true"}

    def inspect_host_config(self, name: str) -> dict:
        import json
        cp = self._docker("inspect", "--format", "{{json .}}", name, timeout=15)
        return json.loads(cp.stdout) if cp.returncode == 0 else {}

    # ---- staging ------------------------------------------------------------------------------------------------
    @contextlib.contextmanager
    def stage_submission(self, snapshot_dir: str | os.PathLike):
        """Copy a snapshot into a private staging dir that the container can read (world-readable, never writable).

        Only regular files and directories are taken: a symlink in a snapshot must never make the host read
        files outside it. Hard links are used when possible (snapshots already hard-link into blobs); the
        container sees them read-only, so it cannot change the shared inode.
        """
        src = Path(snapshot_dir)
        if not src.is_dir():
            raise EngineError("snapshot directory missing")
        root = tempfile.mkdtemp(prefix="chub-stage-", dir=str(self.staging_root) if self.staging_root else None)
        dst = Path(root) / "submission"
        try:
            dst.mkdir(mode=0o755)
            os.chmod(root, 0o711)
            os.chmod(dst, 0o755)
            for dirpath, dirnames, filenames in os.walk(src, followlinks=False):
                rel = Path(dirpath).relative_to(src)
                for d in list(dirnames):
                    p = Path(dirpath) / d
                    if p.is_symlink():
                        dirnames.remove(d)
                        continue
                    (dst / rel / d).mkdir(mode=0o755, exist_ok=True)
                    os.chmod(dst / rel / d, 0o755)
                for f in filenames:
                    p = Path(dirpath) / f
                    st = p.lstat()
                    if not stat.S_ISREG(st.st_mode):
                        continue
                    target = dst / rel / f
                    try:
                        os.link(p, target)
                        os.chmod(target, 0o644)  # the inode is shared; 0644 is the intended mode for a snapshot
                    except OSError:
                        shutil.copyfile(p, target)
                        os.chmod(target, 0o644)
            yield dst
        finally:
            shutil.rmtree(root, ignore_errors=True)

    # ---- run ----------------------------------------------------------------------------------------------------
    @staticmethod
    def new_name() -> str:
        return "chub-" + uuid.uuid4().hex[:12]

    def run_args(self, spec: RunSpec) -> list[str]:
        """The full `docker run` command line. Kept separate so tests can assert on it."""
        n = spec.threads  # cores == threads: the driver passes the number of whole cores in the cpuset
        mem = f"{spec.memory_mb}m"
        t = str(spec.threads)
        return [
            self.docker_bin, "run", "-i",
            "--name", spec.name,
            "--label", f"{LABEL_KEY}={spec.label}",
            "--network", "none",
            "--read-only",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--user", "65534:65534",
            "--cpuset-cpus", spec.cpuset,
            "--cpus", str(n),
            "--memory", mem, "--memory-swap", mem,
            "--pids-limit", str(spec.pids),
            "--ulimit", "core=0", "--ulimit", "nofile=4096:4096",
            "--tmpfs", f"/tmp:rw,noexec,nosuid,size={spec.tmpfs_mb}m",
            "--log-driver", "none",
            "--stop-timeout", "0",
            "--mount", f"type=bind,src={spec.submission_dir},dst=/submission,readonly",
            "-w", "/tmp",
            "-e", "HOME=/tmp",
            "-e", f"CHUB_THREADS={t}",
            "-e", f"OMP_NUM_THREADS={t}", "-e", f"OPENBLAS_NUM_THREADS={t}", "-e", f"MKL_NUM_THREADS={t}",
            "-e", f"NUMEXPR_NUM_THREADS={t}", "-e", f"VECLIB_MAXIMUM_THREADS={t}",
            "-e", "PYTHONUNBUFFERED=1",
            self.image,
        ]

    def run(self, spec: RunSpec) -> subprocess.Popen:
        """Spawn the container attached to pipes: stdin/stdout = protocol, stderr = miner output."""
        try:
            return subprocess.Popen(self.run_args(spec), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, env=self._env(), bufsize=0, close_fds=True)
        except FileNotFoundError as e:
            raise EngineError(f"docker binary not found: {self.docker_bin}") from e
