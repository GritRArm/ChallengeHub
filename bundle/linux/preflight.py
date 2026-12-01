#!/usr/bin/env python3
"""Install checks that are awkward in bash: free disk, file system type, clock, who uses the port.

Run by install.sh with the BUNDLED Python (so it also proves that this Python runs on the machine).
Prints one line per finding:  OK|WARN|FAIL <TAB> <plain English message>
Exit code is always 0; install.sh decides what to do with FAIL lines.
Usage: preflight.py --target /opt/challenge-hub --port 8090 --build-epoch 1796083200 [--min-gb 20 --warn-gb 50]
"""
import argparse
import os
import shutil
import sys
import time

REFUSE_FS = {
    "nfs": "a network share", "nfs4": "a network share", "cifs": "a network share", "smb3": "a network share",
    "smbfs": "a network share", "vfat": "a FAT disk", "msdos": "a FAT disk", "exfat": "an exFAT disk",
    "ntfs": "an NTFS disk (Windows format)", "ntfs3": "an NTFS disk (Windows format)", "fuseblk": "an NTFS/exFAT disk",
    "9p": "a Windows drive seen from WSL", "drvfs": "a Windows drive seen from WSL", "tmpfs": "a RAM disk (data would be lost at reboot)",
    "ramfs": "a RAM disk (data would be lost at reboot)", "fuse.sshfs": "a network share", "fuse.rclone": "a network share",
    "afs": "a network share", "ceph": "a network share", "glusterfs": "a network share",
}
GOOD_FS = {"ext4", "ext3", "xfs", "btrfs", "zfs", "f2fs", "overlay", "overlayfs", "ext2", "jfs", "reiserfs"}


def out(level, msg):
    print(f"{level}\t{msg}")


def nearest_existing(path):
    p = os.path.abspath(path)
    while not os.path.exists(p):
        p = os.path.dirname(p)
    return p


def fs_type(path):
    """File system type of the mount that holds `path` (longest matching mount point in /proc/self/mountinfo)."""
    real = os.path.realpath(path)
    best, best_len = "unknown", -1
    try:
        for line in open("/proc/self/mountinfo", encoding="utf-8", errors="replace"):
            parts = line.split()
            mp = parts[4].replace("\\040", " ")
            dash = parts.index("-")
            fst = parts[dash + 1]
            if (real == mp or real.startswith(mp.rstrip("/") + "/")) and len(mp) > best_len:
                best, best_len = fst, len(mp)
    except OSError:
        pass
    return best


def check_disk(target, min_gb, warn_gb):
    free = shutil.disk_usage(nearest_existing(target)).free / 1e9
    if free < min_gb:
        out("FAIL", f"Only {free:.0f} GB free on the disk for {target}. At least {min_gb:g} GB are needed. Free some space or use a bigger disk.")
    elif free < warn_gb:
        out("WARN", f"{free:.0f} GB free. It works, but {warn_gb} GB or more is better (photos and models grow).")
    else:
        out("OK", f"{free:.0f} GB free disk space.")


def check_fs(target):
    p = nearest_existing(target)
    real = os.path.realpath(p)
    fst = fs_type(p)
    if real.startswith("/mnt/") and len(real.split("/")) > 2 and len(real.split("/")[2]) == 1:
        out("FAIL", f"{target} is on a Windows drive ({real}). Install on the Linux disk instead.")
    elif fst in REFUSE_FS:
        out("FAIL", f"{target} is on {REFUSE_FS[fst]} (file system '{fst}'). The database needs a normal Linux disk (ext4, xfs or btrfs). Backups may go there, the data may not.")
    elif fst in GOOD_FS:
        out("OK", f"File system for the data is '{fst}'.")
    else:
        out("WARN", f"File system '{fst}' is unusual. ext4, xfs or btrfs are tested.")


def check_clock(build_epoch):
    now = time.time()
    if now < build_epoch - 86400:
        out("FAIL", f"The computer clock says {time.strftime('%Y-%m-%d %H:%M', time.gmtime(now))} UTC, but this bundle was made on "
                    f"{time.strftime('%Y-%m-%d', time.gmtime(build_epoch))}. Set the correct date and time first (for example: sudo date -s '2026-12-01 09:00'), then run install.sh again.")
    elif now > build_epoch + 20 * 365 * 86400:
        out("FAIL", "The computer clock is more than 20 years after the bundle date. Set the correct date and time first.")
    else:
        out("OK", f"Clock looks right ({time.strftime('%Y-%m-%d %H:%M', time.gmtime(now))} UTC).")


def listeners(port):
    inodes = set()
    for f in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            lines = open(f).read().splitlines()[1:]
        except OSError:
            continue
        for ln in lines:
            c = ln.split()
            if len(c) > 9 and c[3] == "0A" and int(c[1].rsplit(":", 1)[1], 16) == port:
                inodes.add(c[9])
    return inodes


def owners(inodes):
    found = []
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            for fd in os.listdir(f"/proc/{pid}/fd"):
                try:
                    t = os.readlink(f"/proc/{pid}/fd/{fd}")
                except OSError:
                    continue
                if t.startswith("socket:[") and t[8:-1] in inodes:
                    cmd = open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="replace").strip()
                    found.append((int(pid), cmd))
        except OSError:
            continue
    return sorted(set(found))


def check_port(port):
    ino = listeners(port)
    if not ino:
        out("OK", f"Port {port} is free.")
        return
    own = owners(ino)
    if own and all("-m hub" in c and "challenge-hub" in c for _, c in own):
        out("OK", f"Port {port} is used by Challenge Hub itself (this is a repair or upgrade).")
    elif own:
        who = "; ".join(f"process {p}: {c[:80]}" for p, c in own)
        out("FAIL", f"Port {port} is already used by {who}. Stop that program, or install with another port: ./install.sh --port 8091")
    else:
        out("FAIL", f"Port {port} is already in use (the program name could not be read; run as administrator to see it). Stop it or use --port.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default="/opt/challenge-hub")
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--build-epoch", type=int, required=True)
    ap.add_argument("--min-gb", type=float, default=20)
    ap.add_argument("--warn-gb", type=float, default=50)
    ap.add_argument("--skip", default="", help="comma list: disk,fs,clock,port")
    a = ap.parse_args()
    skip = set(a.skip.split(","))
    if "disk" not in skip:
        check_disk(a.target, a.min_gb, a.warn_gb)
    if "fs" not in skip:
        check_fs(a.target)
    if "clock" not in skip:
        check_clock(a.build_epoch)
    if "port" not in skip:
        check_port(a.port)


if __name__ == "__main__":
    sys.exit(main())
