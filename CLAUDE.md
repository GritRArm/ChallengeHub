# Challenge Hub — rules for every agent working in this repo

Offline LAN classroom YOLO challenge modelled on Bittensor SN44 (score-technologies/turbovision) public track.
Read first: `docs/plan.md` (approved plan), `docs/architecture.md` (module contracts), `docs/edge-cases.md`
(every rule, with IDs).

## Non-negotiable rules
- **Edge cases are the spec.** Every rule in `docs/edge-cases.md` has an ID (e.g. `C-08`). Tests that cover a rule
  put the ID in the test name: `test_C08_day_boundary`. If you change behaviour, change the doc row first.
- **Never copy turbovision code** (it has no license). Match only its public miner interface and reimplement
  published formulas from scratch. Reference repo (read-only):
  `/tmp/claude-0/-home-ubuntu/faa6d8d5-585e-495c-a937-eff59f0e882d/scratchpad/repo/turbovision`.
- **Offline at runtime.** No CDN, no Google Fonts, no internet calls, no telemetry. Everything ships in the bundle.
  Internet is only allowed on the dev VPS for fetching dev tools.
- **Security first for untrusted code.** Student `miner.py` and `.onnx` only ever run inside the sandbox container.
  The host never imports, unpickles or `onnx.load`s student files; it only hashes bytes.
- **Determinism.** Times are UTC in the DB (`hub.clock`), never `time.time()` directly in logic — use
  `hub.clock.now()` / `hub.clock.monotonic()` so tests can use a fake clock.
- **No secrets in logs, URLs or git.** The Gogs bot token lives only in `data/config.toml` (0600).
- **Do not commit** unless the lead (main session) asks; never run destructive git commands.
- Work only in the files/directories your brief names. If you need a shared file changed (pyproject, db schema,
  architecture doc), say so in your report instead of editing it.

## Tooling
- Python: `.venv/bin/python` (3.12). Run tests: `.venv/bin/python -m pytest -q tests/<area>`.
  Add a dev dependency with `uv pip install --python .venv/bin/python <pkg>` and report it.
- Node (dev only): `export PATH=$PWD/.tools/node/bin:$PATH` then npm in `web/`.
- Docker (dev): system docker. In production the hub talks to its own engine (`chub-engine`) on a private socket.
- Dev Gogs: image `gogs/gogs:0.14.4` (see `tests/e2e/gogs_dev.py` once it exists).

## Style
- Small modules, clear names, docstrings that say *why*. Standard library first.
- Errors shown to users are text keys (`static/texts/en.json` → `errors.<code>`), never raw exceptions.
- English UI; all user-facing text comes from `static/texts/*.json`.
