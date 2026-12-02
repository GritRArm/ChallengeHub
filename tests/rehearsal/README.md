# Offline school rehearsal (tests/rehearsal)

A school LAN with **no internet**, built from containers on the dev machine, and one real challenge run through the
web pages from first start to the grades export. It found the bugs that the other suites could not see (see the
"rehearsal" items in `docs/edge-cases.md` and CHUB-TST).

| File | What it does |
|---|---|
| `make_assets.py` | the teacher's photo zip (COCO128, four classes; test data only, never shipped or shown in manuals) and 30 student repos made from `student_kit/miner.py` (good models of different quality plus a crash, a slow one, an empty one, an import error, a wrong frame count, a copy, and more) |
| `lan.sh up / check / down` | network 192.168.45.0/24 with no route out; Gogs 0.14.4 at .220:3000; a fresh "hub PC" at .10 installed ONLY from the USB folder (`bundle/out/ChallengeHub-<version>`); `check` proves there is no internet |
| `rehearsal.py [phase ...]` | the class through the pages (Chromium, Firefox and WebKit mixed, every browser fenced to the two LAN hosts): `it setup gogs sandbox classes challenge images open shared_address signup approve roles join live check final report`; each phase records itself, a failed phase can be fixed and run again |
| `soak_setup.py` | the teacher's actions before the long run (speed limit, interval, end, Re-judge latency) |
| `soak.py <hours>` | the long run: samples every 5 min (memory, response time, data and log growth, page memory of a TV / teacher / student page) and planned faults (hub killed at +2 h, engine restart at +4 h, backup at +6 h) |

Run (on the dev machine, as root; the machine needs Docker and the base image `chub-airgap-base`, which
`tests/bundle/airgap_test.sh` builds):

```
.venv/bin/python tests/rehearsal/make_assets.py .tools/rehearsal/coco128_src/coco128 .tools/rehearsal/assets
bundle/build.sh --no-wsl --no-devkit --no-student-kit
tests/rehearsal/lan.sh up
.venv/bin/python tests/rehearsal/rehearsal.py            # all phases, or name some
.venv/bin/python tests/rehearsal/soak.py 12              # optional long run
.venv/bin/python tests/rehearsal/rehearsal.py final report
tests/rehearsal/lan.sh down
```

State, generated passwords, screenshots and results are in `$CHUB_REHEARSAL_STATE` (default
`/var/tmp/chub-rehearsal`, mode 0700) — never in git. The report is `report.md` there.
