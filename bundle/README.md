# bundle/ - the offline USB folder (ONLINE-PREP lives here, never at the school)

`bundle/build.sh` (needs internet, on the dev VPS) writes `bundle/out/ChallengeHub-<version>/`:

| Part | Built by | What |
|---|---|---|
| `linux/` | `build.sh` | portable Python 3.12 + hash-locked packages, app code, static Docker engine + crun, sandbox image tar, `install.sh`, `uninstall.sh`, `chub`, systemd units |
| `windows/` | `windows/build-wsl.sh` | `chub-wsl.tar` (WSL2 root file system = Debian slim + the same Linux release, image preloaded), WSL `.msi`, PowerShell/BAT installer and selftest |
| `devkit/` | `build-devkit.sh` | project source, Node, `node_modules`, wheels, portable Python, `setup.sh` (see `devkit/README.md`) |
| `student-kit/` | `build-student-kit.sh` | miner template, `local_check.py`, scoring code, portable Python for Linux + Windows |
| `MANIFEST.sha256` | `build.sh` | SHA256 of every file; installers verify it first (O-01) |

Pins: `versions.env` (downloads + SHA256), `locks/*.lock` (Python wheels with hashes; refresh with `locks/relock.sh`).
Rule: every pinned release is at least 2 weeks old. To update a pin, change the version and file name in
`versions.env`, run `CHUB_TRUST_NEW=1 bundle/build.sh`, compare the printed SHA256 with the publisher's, paste it.

Install layout on the target (fixed, O-13): `/opt/challenge-hub/{releases/<ver>,current,previous,data,engine,backups,logs,home,engine.env,state.json}`;
engine socket `/run/chub-engine.sock`; services `chub-engine`, `challenge-hub`, `chub-backup.timer`; hub runs as user `chub`.

Tests (all need docker on the dev VPS, none needs internet inside the test machine):

| Test | Proves |
|---|---|
| `tests/bundle/airgap_test.sh` | install + selftest + repair + backup/restore + upgrade/rollback + refusals, on a fresh machine without network |
| `tests/bundle/wsl_rootfs_test.sh` | the WSL root file system boots, services start by themselves, image is preloaded |
| `tests/bundle/devkit_test.sh` | devkit setup, tests, UI build, dev server and `tools/repack.sh` with no network |
| `python -m pytest tests/bundle/test_ops.py` | `hub/ops.py` rules (backup, restore, rollback, retention, diagnostics, selftest fail-closed) |

Static checks used: `shellcheck -x -S warning` on every `.sh`; PowerShell parse check with `pwsh`
(`[System.Management.Automation.Language.Parser]::ParseFile`) and an ASCII-only check (Windows PowerShell 5.1 reads
BOM-less files as ANSI).
