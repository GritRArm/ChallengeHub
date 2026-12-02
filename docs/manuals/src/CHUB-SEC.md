---
id: CHUB-SEC
title: Security Document
subtitle: Threats, controls, hardening and incident response for Challenge Hub
version: 1.0
date: 2026-12-02
status: Issued for review
audience: School IT, teachers who run the hub, developers and security reviewers
history:
  - 1.0 | 2026-12-02 | Challenge Hub project | First issue
---

# Goals and assets {#sec:goals}

This chapter says what the hub protects and from whom, and which security goals follow. School IT and reviewers should
read it first; teachers need only the summary in @sec:summary.

## Summary for the teacher {#sec:summary}

The hub runs code written by students. That is the main risk, and the whole design answers it with four layers
(@fig:layers): the school network, the web application, a rule that **student code is never run on the hub itself**,
and a locked container for every run. Student files are copied and checked as plain data; the only place where
student code runs is a container with no network, a read-only disk, no privileges, a memory limit, a process limit and
whole CPU cores. The hidden final image set, the Gogs bot token, the grades and the accounts are protected by roles,
by a rule that anything you may not see answers "not found", and by keeping the secrets out of logs and URLs.

What the hub does **not** do: it does not use HTTPS unless you add a certificate (the school LAN is plain HTTP by
default); it cannot protect against someone with administrator rights on the hub PC; and its sandbox shares the kernel of the
hub PC, so a flaw in the kernel is a flaw in the sandbox (@sec:limits).

> **Important:** No independent external security review and no penetration test of the hub is recorded. This document describes the controls and the automated tests that check them. It does not prove that no vulnerability exists.

![Security layers: the network, the web app, no student code on the hub, and the sandbox container](../assets/diagrams/dg-security-layers.png){#fig:layers width=75%}

## Assets {#sec:assets}

Table: What the hub protects {#tbl:assets widths=20,32,48}

| Asset | Why it matters | Main protection |
|---|---|---|
| The hub PC and the school LAN | A student's code could attack them | Student code only in the sandbox; the host never imports, unpickles or loads student files |
| The hidden final pool (images and ground truth) | If students see it, the final result is unfair | Final images never addressable by students; revealed only by the teacher's flag after finalize; never in a live eval (F-19, S-06, I-07) |
| Live-eval ground truth and logs | Teachers decide what students may see | Reveal settings; role checks on every read (S-05) |
| Grades and scores | They decide marks | Teacher-only writes, audit log with hash chain, password re-entry for sensitive actions (S-13, A-01, A-08) |
| The Gogs bot token | It reads every student repository, including private ones | Stored only in `data/config.toml` (mode 0600); shown as its last 4 characters; never in URLs, logs or errors (G-27) |
| Accounts and sessions | Impersonation | scrypt password hashes; hashed session tokens; throttling (P-07, P-22, S-01) |
| Student code and models | Copying between students | Private by default for others; first-seen order and tie-break; validators read them only as a role (B rules) |
| Personal data | Names, classes, Gogs names, photos | Kept to the minimum; no e-mail address; metadata stripped from photos (@sec:privacy) |
| Backups | They hold the token and the hidden labels | Teacher-only, mode 0600, optional AES-256-GCM passphrase (O-41) |
| The audit log | Evidence after a dispute | Append-only triggers and a hash chain (A-08) |
| Availability during a class | A dead hub stops the lesson | Guards for disk, engine and Gogs faults; nightly backup (O-35, O-36, O-40) |

## Security goals {#sec:secgoals}

1. **Containment.** A malicious or broken student model cannot read, write or reach anything outside its container, cannot learn the labels or the final images, and cannot damage the hub PC.
2. **Fairness.** One entrant cannot see another's private data, cannot predict the images or the seed, and cannot launder a copied model (R, S, I, B rules).
3. **Confidentiality of secrets.** The bot token, passwords, session tokens and backup contents are never exposed to people who do not need them.
4. **Integrity of results.** Scores follow from stored inputs; every change is traceable.
5. **Availability.** Faults of the engine, Gogs, disk or clock degrade the service and are never charged to a student.
6. **Honesty about limits.** The limits that remain are written down (@sec:limits).

# Threat model {#sec:threats}

This chapter lists who might attack the hub, where the trust boundaries are, and what could go wrong at each boundary, using
the STRIDE method. School IT, developers and reviewers need it.

## Attackers and trust {#sec:attackers}

The hub PC and its administrator (root, the user `chub`, the teacher) are **trusted**. Everything else is not:

Table: Who the hub does not trust {#tbl:attackers widths=24,76}

| Attacker | What they can do and want |
|---|---|
| Curious student | Guess passwords, try other students' addresses, read what the page does not show, look for the final images |
| Cheating student | Copy a model, hide a copy, make a model that detects "the answer", exploit the scoring, flood the chat, game the limits |
| Malicious student code | Whatever `miner.py` and a crafted `.onnx` can do inside the container: network, files, fork bombs, memory, protocol corruption, reading the images |
| Student on a shared lab PC | Use another person's browser session, history or cache |
| Validator | Has extra read rights (code, live evals); may try to see the final pool, settings or approvals |
| Other person on the LAN | Reach the hub's port, sniff plain HTTP, send forged requests from a web page, rebind DNS |
| Holder of a USB stick or backup | Read data from a lost stick; plant a damaged or old installation |
| Compromised Gogs account or server | Push any content, change ids, answer wrongly, be down |

The threat model is in @fig:threat. It has five boundaries, numbered as in the picture: (1) the student's browser, (2) the student
repository on Gogs, (3) the sandbox container, (4) the Gogs server and (5) the USB copy.

![Trust boundaries and threats: browser, student repo, sandbox, Gogs and USB copy around the hub PC](../assets/diagrams/dg-threat-model.png){#fig:threat width=95%}

## Boundary 1: the browser {#sec:b1}

Table: STRIDE for the browser boundary {#tbl:b1 widths=14,36,50}

| Threat | Example | Control (rule) |
|---|---|---|
| Spoofing | Guess or steal a password; reuse a session | scrypt hashes, 8–200 characters, common passwords refused (P-07); 5 failures per 15 minutes per account and address, 50 per account (S-01); session token 256 bits, only its hash stored; new token at login, password and role change (S-04) |
| Tampering | Forged request from another web page; extra fields to set a role | Header `X-CHUB: 1` on every non-GET, SameSite=Lax (S-03); field allow-lists with 400 for unknown keys (S-08); role, status and Gogs id never writable by users (S-07) |
| Repudiation | A teacher denies a change | Audit log of every write with actor, address, before and after, hash chain (A-01, A-08) |
| Information disclosure | Read another student's evals, the final pool, group data, chat of another channel | Every read is checked, a denied read answers 404 (S-05, GR-30, H-31); final images not addressable (S-06); host allow-list (S-12); no secrets in URLs |
| Denial of service | Flood sign-ups, chat, uploads, searches | Limits: 20 sign-ups per address per hour, 200 pending (P-17); chat 5 per 10 s and 20 per minute (H-05); 10 photo uploads per minute (H-30); 30 searches per minute (H-37); disk guard (O-35) |
| Elevation of privilege | A student becomes validator or teacher; an HTML or script injection runs as a teacher | Role changes by a teacher only, password re-entry for teachers (P-03, P-26, S-13); all user text escaped, strict CSP (S-10, S-11, H-01) |

## Boundary 2: the student repository {#sec:b2}

The repository is attacker-controlled data: any file, any name, any size, any history.

Table: STRIDE for the student repository {#tbl:b2 widths=14,36,50}

| Threat | Example | Control (rule) |
|---|---|---|
| Spoofing | Claim another student's Gogs account or repository | `.verify` code tied to the Gogs id, owner id must equal the claimed id, checked before and after a fetch (G-06 to G-11, C-17) |
| Tampering | Force-push to change a model after the commit; rename tricks | Files are copied into the hub at commit and stored by hash; Gogs ids, not names, are followed (G-13 to G-16, C-37) |
| Repudiation | "I never pushed that model" | First-seen records of every model hash on every branch, polled every 5 minutes (C-35, C-36) |
| Information disclosure | A repo that leaks nothing of the hub; the hub leaks the token | Token only in the header, redacted from all texts (G-27) |
| Denial of service | Huge history, zip bomb, thousands of files, deep paths, a pathological `miner.py` | Shallow fetch aborted at 3 times the cap (G-29); 50 MB, 200 files, depth 4, 200-byte paths (C-25); `miner.py` at most 256 KB, parsed with recursion and memory errors caught (C-28, C-29); fetch deadline 180 s |
| Elevation of privilege | A file that runs on the host: a symlink, a `.pth` or `.pyc`, an LFS pointer, an ONNX with external data, a path with `..` | The host never imports or loads a student file; symlinks, submodules, LFS, banned extensions, `__pycache__`, external data, odd names are rejected (C-18 to C-28); the tree is walked without a checkout (@sec:fetch) |

## Boundary 3: the sandbox {#sec:b3}

Table: STRIDE for the sandbox boundary {#tbl:b3 widths=14,36,50}

| Threat | Example | Control (rule) |
|---|---|---|
| Spoofing | The miner pretends to be the harness or forges a reply | The harness and the miner share one process, so this is **not** a boundary; the hub checks every frame (length cap, JSON only, sequence number) and treats a bad frame as the student's own fault (R-22) |
| Tampering | Change the submission or the harness; write outside `/tmp` | Read-only root and read-only submission mount; `/tmp` is a 256 MB no-exec tmpfs (R-34); the staged copy is separate from the stored snapshot |
| Repudiation | A run that cannot be explained | The hub stores the outcome, category, the head and tail of stderr (64 KB) and the timings (R-23) |
| Information disclosure | Read the labels, the token, host files, other runs; send images out; learn the final pool | No labels, token, host mounts or images on disk inside the container; no network; the host environment is not passed on; images arrive one at a time after init; only fixed phrases reach students, final runs show category and rounded latency only (F-07) |
| Denial of service | Fork bomb, memory hog, infinite loop, log spam, many threads | Process limit 512, memory equals swap, hard per-image and init timeouts, CPU pinned to whole cores, log capped at 64 KB, kill and remove after every run (R-24, R-06, R-09, R-23) |
| Elevation of privilege | Escape the container, gain root, use a device or the engine socket | Non-root user 65534, all capabilities dropped, no new privileges, default seccomp, no devices, no engine socket inside, no network (@sec:sandbox). A kernel flaw remains possible (@sec:limits) |

## Boundary 4: the Gogs server {#sec:b4}

Table: STRIDE for the Gogs boundary {#tbl:b4 widths=14,36,50}

| Threat | Example | Control (rule) |
|---|---|---|
| Spoofing | A fake Gogs address typed at sign-up makes the hub call another server | The host of any address a person types must be the configured Gogs host or an alias (G-01); aliases are set only by the teacher |
| Tampering | Gogs answers wrongly or ids reset after a reinstall | Ids compared; if more than 20% mismatch nobody is auto-blocked and a **Re-link all** wizard appears (G-31) |
| Repudiation | Disputed push times | Git dates are shown only and never used (G-32, C-35) |
| Information disclosure | The token reaches a log, URL or a page | Redaction (G-27); diagnostics zip without tokens (O-57). The token travels in clear text if Gogs is on plain HTTP (@sec:limits) |
| Denial of service | Gogs down, slow, or the hub floods it | Timeouts 3 s and 20 s, one retry, back-off 1 to 15 minutes, evals continue (G-24); 1 branches call per repo per 5 minutes, at most 4 at once (G-28) |
| Elevation of privilege | An old Gogs with a remote-code flaw takes over the server | The IT request demands Gogs 0.14.4 or newer (as stated in `docs/it-request-gogs.md`); the bot is a normal non-admin user that only needs Read |

## Boundary 5: the USB copy {#sec:b5}

Table: STRIDE for the USB boundary {#tbl:b5 widths=14,36,50}

| Threat | Example | Control (rule) |
|---|---|---|
| Spoofing | A look-alike or old USB folder | `MANIFEST.sha256` names any damaged file (O-01); every download in the bundle is pinned by version and SHA-256 (`bundle/versions.env`). The manifest proves the copy is whole, not who made it |
| Tampering | A damaged or edited file | The installer verifies the manifest before any change; checks come before the first change (O-01, O-03) |
| Repudiation | Who upgraded | The upgrade and restore are audited (A-10) |
| Information disclosure | A lost stick holding a backup | Backups hold the token and the hidden labels: mode 0600, teacher only, optional passphrase encryption (O-41) |
| Denial of service | A wrong clock or an install during an eval | The installer stops on a wrong clock (O-16); an upgrade is refused during an eval or the final (O-44) |
| Elevation of privilege | An installer run as root runs a changed script | The installer runs with administrator rights once; the stick is a trusted medium: whoever can change it can change the hub (@sec:limits) |

# Controls {#sec:controls}

This chapter describes every security control, how it works, the exact numbers from the code and how it is tested. Developers,
IT and reviewers need it. The controls follow the layers of @fig:layers from the inside out.

## The sandbox {#sec:sandbox}

Every run of a student model happens in a new container made from the image `chub-sandbox:1`. The command line is built in
one place (`hub/sandbox/engine.py`, function `run_args`) and every flag is mandatory. @tbl:sbflags lists them with the reason and
the test that proves them in the escape suite (`tests/escape/test_escape.py`, 47 test functions). Each limit is proven twice: by
what a probe miner sees from inside, and by `docker inspect` of the real container (`test_O08_docker_inspect_shows_every_mandatory_flag`).

Table: Container flags of every sandbox run {#tbl:sbflags widths=24,26,26,24}

| Flag | Value | What it stops | Proof |
|---|---|---|---|
| `--network none` | no network card (only loopback) | Sending images or code out; reaching Gogs, the hub or the LAN | `test_limit_network_only_loopback`, `test_network_attempts_all_fail_and_run_stays_ok` |
| `--read-only` | read-only root file system | Changing the harness, libraries or the submission | `test_write_outside_is_read_only` |
| `--cap-drop ALL` | no capabilities | Most privileged kernel operations | `test_limit_all_capabilities_dropped` |
| `--security-opt no-new-privileges` | set | Gaining rights through set-user-id programs | `test_limit_no_new_privileges_and_seccomp` |
| default seccomp filter | active (value 2) | Dangerous system calls | `test_limit_no_new_privileges_and_seccomp` |
| `--user 65534:65534` | the user "nobody" | Running as root inside | `test_limit_user_is_65534_not_root` |
| `--cpuset-cpus` and `--cpus` | the assigned whole cores (default 2 cores per run) | Using other cores; unfair timing | `test_limit_cpuset_exactly_the_assigned_cores` |
| `--memory` and `--memory-swap` | equal; teacher setting `memory_mb`, default 4096 MB, 512 to 65536 | Memory hog; swapping the host | `test_limit_memory_and_swap_equal`, `test_R07_out_of_memory_in_predict` |
| `--pids-limit` | 512 | Fork bomb, thread storm | `test_limit_pids_cgroup`, `test_R24_fork_bomb_is_bounded_and_killed` |
| `--ulimit core=0`, `--ulimit nofile=4096:4096` | no core files; 4096 open files | Core dumps with image data; file-handle exhaustion | `test_O08_docker_inspect_shows_every_mandatory_flag` (flags) |
| `--tmpfs /tmp:rw,noexec,nosuid,size=256m` | 256 MB, no execution, no set-user-id | Writing and running a program; filling the disk | `test_limit_tmpfs_is_noexec_and_size_limited`, `test_R34_tmp_full_is_a_crash_not_a_host_problem` |
| `--log-driver none` | no container log kept | Log growth on the host | `test_log_driver_none_does_not_break_attached_stdio` |
| `--stop-timeout 0` | immediate kill | A miner that ignores a polite stop | `test_R09_hang_is_killed_at_the_deadline` |
| `--mount type=bind,src=<staged copy>,dst=/submission,readonly` | the only mount | Reading any host folder; changing the submission | `test_limit_mounts_only_the_expected_ones`, `test_submission_on_host_is_untouched_by_a_writer` |
| `-e` variables | only `HOME=/tmp`, `PYTHONUNBUFFERED`, and the thread variables (`CHUB_THREADS`, `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, `MKL_NUM_THREADS`, `NUMEXPR_NUM_THREADS`, `VECLIB_MAXIMUM_THREADS`) | A host secret in the environment | `test_host_environment_does_not_leak`, `test_limit_env_has_no_host_secrets_and_threads_match_cores` |
| `--label chub.run=<label>` | every container carries it | Orphans after a crash: removed by label at start and after every run | `test_O55_kill_by_label_and_prune_leftovers`, `test_container_is_removed_after_ok_and_after_failures` |

### The image

The sandbox image (`sandbox_image/Dockerfile`) starts from `python:3.12-slim-bookworm` and installs only the packages of
`requirements.lock` (numpy, opencv-python-headless, onnxruntime, pillow, pydantic) with `pip install --require-hashes --no-deps`, so
every wheel must match a hash. It then removes pip, setuptools and wheel, deletes `/tmp/*` and `/root/.cache`, and clears the
set-user-id and set-group-id bits of every file. No operating-system package is installed. The user is 65534 and the entry point is
`python -I /opt/chub/harness.py`, so `PYTHON*` variables, the user site and the current folder cannot shadow the harness imports. The
hub checks the image digest before it runs; a missing or changed image is reloaded from the bundled tar, or evals are held with
a banner (O-54).

### The engine

The hub talks to its own container engine, `chub-engine`, on the socket `/run/chub-engine.sock` (group `chub`). The engine is
started with `--bridge=none --iptables=false --ip6tables=false --ip-forward=false --ip-masq=false --userland-proxy=false`, its own
data folder `/opt/challenge-hub/engine`, and no read of any existing `/etc/docker/daemon.json`; an existing Docker on the same PC
is left alone (O-07). Proxy environment variables are removed from the docker command (O-17). The hub PC protects itself first:
the engine and the hub run with a lowered out-of-memory score so that the kernel kills sandbox containers before the hub (O-25).

### What the container receives

- **No labels, no token, no images on disk.** The submission folder holds only `miner.py` and the `.onnx` files. The images are sent through the protocol, one at a time, in the eval's seeded order, **after** `Miner.__init__` has finished (test `test_preread_nothing_to_find_before_the_first_image`, `test_images_arrive_one_by_one_after_init`).
- **A staged copy.** The hub copies the snapshot into a fresh private folder (mode 0711, files 0644) using hard links, takes only regular files and directories, and skips any symlink, so a link in a snapshot can never make the host read a file outside it. The folder is removed afterwards.
- **Standard input is empty and standard output is standard error** for the miner. The harness moves the real protocol descriptors to high close-on-exec numbers before it imports the miner (R-21).

### The protocol and what students see

The host side (`hub/sandbox/driver.py`) reads length-prefixed frames with a size cap (16 MB from the container), requires JSON
with a matching sequence number, and treats anything else as `protocol corrupted` (R-22). The only text that comes from the
miner is the stderr log, kept as the first and last 32 KB (64 KB in total) and marked as student-controlled; every other message
shown to people is a fixed phrase chosen by the hub (for example "crash at image 4/50"), and detail codes from the harness are
accepted only if they are short lowercase words. Final runs show students only a category and a latency rounded to 10 ms (F-07).

### Time limits

Table: Time limits of a run {#tbl:timeouts widths=34,16,50}

| Limit | Default | Source |
|---|---|---|
| Container start until the harness says hello | 45 s | `start_timeout_s` in `hub/sandbox/driver.py` |
| `Miner` import and construction (initialisation) | 60 s (setting `load_timeout_s`, 5 to 600) | R-06 |
| One image | 5 s (setting `image_timeout_s`, 0.5 to 120); 15 s for each of the first 3 warm-up images | R-09, R-27 |
| Early stop | after 20 images when the p90 is above 2 times the latency limit and images remain | R-10 |
| Echo calibration | 5 samples before the miner is imported, with a zero payload | R-31 |
| Kill | docker kill, then forced removal by name and by label | R-24, O-55 |

### What the sandbox does not protect against

- The harness runs in the **same process** as the student's miner. The container, not the harness, is the boundary. A miner can write to the protocol descriptor and can lie in its answers; the hub treats corruption as the student's own fault and never trusts a frame beyond its size and shape.
- The container shares the **kernel** of the hub PC and the engine runs as root without user-namespace remapping. A flaw in the kernel or the container runtime could let code out. The defences are the dropped capabilities, no new privileges, the default seccomp filter, no devices and no network; the remaining protection is to keep the hub PC's kernel updated and to use the PC for nothing else.
- A miner may remember images it sees. Live images are shown to students by design (setting `reveal_live_images`, default on). The final pool is never used in a live eval, and in a final run a miner has no channel to send images out: no network, no files that leave, and students see only categories and rounded latencies.

## Fetching without a checkout {#sec:fetch}

The commit pipeline (`hub/fetch.py`) turns a Gogs commit into an immutable snapshot without running anything:

1. The hub asks Gogs for the repository and checks that the owner id and repository id are the expected ones, that it is not a mirror (G-19) and notes a fork (G-19).
2. It makes a temporary bare repository and fetches exactly the chosen 40-character SHA, shallow (depth 1). If the server refuses a shallow fetch it retries with full history. The fetch has a deadline of 180 s and uses a plain connection pool without proxy variables.
3. The incoming pack is first spooled to a temporary file and **pre-scanned**: it is aborted when it grows past 3 times the model cap or when any declared object size exceeds the per-file cap (G-29; this also stops decompression bombs).
4. The tree at the SHA is walked directly from the object store; no file is ever checked out under its repository name.
5. The file rules (@sec:filerules) are applied. Only after they pass are the bytes stored in the content-addressed blob store (named by their SHA-256, written to a temporary file, synced and renamed) and the snapshot folder is built from hard links.
6. The owner id is checked **again** (C-17). The temporary folder is removed whatever happens.

The bot token goes to Gogs as a header (`Authorization: token …`) for the API and as the basic-auth password for git over HTTP. It is
never placed in a URL.

## File rules {#sec:filerules}

The same check (`check_entries`) runs for a Gogs commit, a teacher's zip upload (C-39) and a baseline upload. The first problem found in a
fixed order of priority is the one shown; all problems are listed for validators.

Table: What a snapshot may and may not contain {#tbl:filerules widths=30,70}

| Rule | Detail |
|---|---|
| Required | `miner.py` and at least one `.onnx` (C-18, C-19) |
| No other code | Any other `.py` is rejected: "All code must be in miner.py" (C-20) |
| Optional files | `README*`, and `.md .json .yaml .yml .txt .labels .csv` |
| Ignored | `.gitignore`, `.gitattributes`, `.gitkeep`, `.editorconfig`, `.verify`, `.DS_Store`, `Thumbs.db`, `desktop.ini`, and files starting `LICENSE`, `LICENCE`, `COPYING` (C-22) |
| Banned extensions | `.pt .pth .bin .safetensors .ckpt .h5 .keras .pb .tflite .gguf .so .dll .exe .pyc .pyo .pyd .dylib .npy .npz .pkl .pickle .joblib .sh .bat .cmd .ps1 .jar .zip .tar .gz .7z .rar .whl` (C-21) |
| Other types | A file with any other extension, or none, is rejected (C-22) |
| ONNX external data | `.onnx.data`, `.onnx_data`, `.onnx.weights`, `.onnx.external` rejected: export the weights inside one `.onnx` (C-21) |
| Structure | No symlink, no submodule (C-23); no `__pycache__`; Git LFS pointers and `.gitattributes` with an LFS filter rejected (C-24) |
| Size and shape | 50 MB per file and in total (teacher setting `max_model_mb`), at most 200 files, depth 4, 200-byte paths (C-25) |
| Names | No `.git` (also `git~1`), `..`, backslash, control or invisible characters, any of `<>:"|?*`, Windows device names (CON, AUX, COM1 and so on), trailing dot or space, non-UTF-8 names, or two names that differ only in case or Unicode form (C-26) |
| Empty files | An empty `miner.py` or `.onnx` is an error; an empty README is fine (C-27) |
| `miner.py` | UTF-8 (BOM and CRLF fine), at most 256 KB; syntax error with line number; recursion and memory errors caught while parsing; a null byte is a syntax error (C-28, C-29) |
| Warnings only | Contract not found by the static check; invisible and bidirectional characters (shown visibly in the code view) (C-30, C-32) |
| Zip uploads | Zip-slip paths, absolute or drive paths, backslashes, symlinks, encrypted entries, a compression ratio above 200 with more than 10 MB, more entries than 5 times the file cap plus 50, or more declared data than the history cap plus the total cap: rejected (C-39, D-16) |

The unit tests are in `tests/unit/test_fetch_rules.py`.

## The host never loads student files {#sec:onnxhash}

This is a project rule (`CLAUDE.md`) and it is a code property you can check:

- `miner.py` is read as text and parsed with Python's `ast.parse`. It is never imported, executed or compiled. (Parsing untrusted text with the standard parser is the one student-influenced operation on the host; the parser errors for deep nesting and memory are caught.)
- `.onnx` files are hashed with SHA-256 and stored as bytes. The host never calls `onnx.load` or imports `onnxruntime`. Anything that needs the model (the load test, a pre-label job) runs inside the sandbox.
- The hub has no `pickle`, `exec` or dynamic import of student data. A search of the `hub/` folder finds `importlib` only for the hub's own modules.
- The model hash is the SHA-256 of the sorted file hashes of the `.onnx` files; the content hash adds the `miner.py` hash. Names do not matter, so renaming a file changes nothing (C-06).

## Image normalisation {#sec:images}

Photos come from the teacher, from validators and from chat. They are untrusted bytes, and the decoder is the part most likely to have bugs.
`hub/images.py` therefore runs the decode in a **separate process** (`python -I hub/images_worker.py`) with a 20 s timeout and address-space and CPU limits
(6 GiB and 40 s) set inside the worker. The pipeline:

1. The format comes from the first bytes, never from the file name (D-01). SVG, HEIC (unless the bundled reader exists), TIFF and others are refused for avatars (P-13).
2. The header is checked first: at most 40 MB and 100 megapixels, at least 32 px (D-02, D-03); an avatar at most 5 MB and 25 megapixels.
3. Only the first frame is decoded. 16-bit, grey and palette images become 8-bit RGB; CMYK and ICC profiles become sRGB; alpha is flattened onto white; the EXIF orientation is applied once (D-05 to D-09).
4. The result is a JPEG at quality 95 with the long side at most 1920 px and **no metadata** (GPS and camera data removed, D-11, D-12), two WebP thumbnails (320 and 640 px) and a 64-bit perceptual hash. A normalised image is never normalised again.
5. File names are random or hash-based; the stored name is the SHA-256 of the stored bytes (S-09).

At most `min(4, cores/2)` decodes run at once. The worker runs as the hub user on the host, **not** in a container: its protection is the separate
process, the limits and the format checks. A decoder flaw could therefore affect that one process, not the web server.

## Accounts, passwords and sessions {#sec:accounts}

Table: Account controls {#tbl:acctctl widths=22,48,30}

| Control | How it works | Rule |
|---|---|---|
| Password storage | scrypt with n = 16384, r = 8, p = 1, a random 16-byte salt, 32-byte output, stored as `scrypt$n$r$p$salt$hash`; NFC-normalised, never trimmed; compared in constant time | P-07 |
| Password policy | 8 to 200 characters; a list of common passwords refused; fewer than 4 different characters refused; must not contain the user name or nickname (3 characters or more) | P-07 |
| Unknown user | The hub runs a dummy hash so an unknown name and a wrong password take the same time and give the same answer `login_wrong` | S-01 |
| Session token | 32 random bytes (URL-safe text) in the cookie `chub_session`: HttpOnly, SameSite=Lax, path `/`, Secure when the request is HTTPS. Only the SHA-256 of the token is stored | P-22 |
| Lifetime | Idle timeout 2 hours (refreshed on use); 14 days with **Remember me** (default off); a limited session for a pending user lasts 7 days | P-22, P-18 |
| Fresh token | A new token at sign-in; password change and role change end other sessions or issue a new one | S-04 |
| Read every time | The user row is read on every request, so a disabled user is signed out and a role change applies at once | P-23 |
| Limited session | A pending or rejected user can reach only `/api/me`, logout, signup edit, Gogs link and verify, state and texts; everything else is 403 | P-18 |
| Teacher passwords | Setting another teacher, demoting, resetting and reverting need the teacher's own password again | P-03, P-26, S-13 |
| Temporary password | 12 characters from an alphabet without look-alike characters, shown once, "must change", sessions ended | P-06 |
| Setup code | Three groups of 6 hex characters, written to `data/SETUP_CODE.txt` (mode 0600) while no teacher exists, compared in constant time, deleted after use; 10 wrong tries per 15 minutes per address then 429 | P-01, P-02 |
| Names | Nicknames are compared after NFKC, case folding and a confusable-letter map (Cyrillic and Greek look-alikes), so `Minsu` and a look-alike cannot both exist; reserved words blocked | P-10 |

Sign-in throttling (`hub/security.py`): a failed sign-in is recorded under the key of the account and under the key of account plus address.
Five failures in 15 minutes for one account from one address, or fifty for one account from anywhere, block further tries with 429
and the wait is shown. Bursts of 10, 25 and 50 failures are written to the audit log (A-13). The address is the network peer address
of the connection; headers such as `X-Forwarded-For` are **not** trusted (`proxy_headers=False`).

If the whole class reaches the hub from one address (a router that translates addresses, or Windows port forwarding before the self-test switches it off),
the per-address keys would lock out everyone together. The setting `per_ip_limits` (**Admin › Site**, or `chub set-setting per_ip_limits false`) switches the
per-address keys off; the limit per account stays (S-02, O-34). The sign-up limit changes with it: 20 per address per hour becomes 200 for the whole hub (P-17).

## Request checks: CSRF, roles, the 404 rule {#sec:requests}

Every API handler is wrapped in `@api(auth=…)` (`hub/webutil.py`), which does these checks in this order before the handler runs:

1. **CSRF.** Any method other than GET, HEAD or OPTIONS needs the header `X-CHUB: 1`, or the answer is 403 `csrf`. A web page on another site cannot add a custom header to a cross-site request without the hub allowing it, and the hub sends no cross-origin permission headers. No GET changes state (S-03).
2. **Session.** The cookie is looked up (hash comparison), idle timers are refreshed and the user row is loaded.
3. **State.** A pending user or a limited session is limited to a short list of paths. A user who must change the password can only use the password route (P-18).
4. **Role.** The route names the roles that may call it. A wrong role gets **404** on a read and 403 on a write.
5. **Disk guard.** Below 1 GB free, every write except sign-in gets 507.
6. **Fields.** Request bodies are JSON of at most 1,000,000 bytes (raw uploads have their own limits); unknown keys are refused with 400, which also stops mass assignment of `role`, `status` or `gogs_uid` (S-07, S-08).

Inside the handler, every object read checks ownership or membership and answers **404** (not 403) when the person may not see it, so a student cannot tell a missing
object from a forbidden one (S-05).

### Who may call how many routes

Table: The 169 routes of `hub/api` by the access level named in the code {#tbl:authlevels widths=22,10,68}

| Access level | Routes | Meaning |
|---|---|---|
| anyone (`None`) | 6 | `state`, `setup`, `signup`, `login`, the avatar blob by hash, the TV board with its key. Writes still need `X-CHUB` |
| limited session | 7 | Own account: sign-up edit, logout, `me`, password, avatar, Gogs link and verify |
| any active user | 41 | Challenge reads, board, evals, chat, notifications, Gogs-linked student actions; each handler then checks membership or ownership |
| student | 2 | Group proposal and invite response |
| validator | 4 | Own photo contributions |
| staff (teacher or validator) | 5 | Entrants list, code and flags, re-run, home, blob by hash (a validator gets only their own uploads) |
| teacher | 104 | All administration, challenge control, images, groups, grading, backup passphrase |

### The IDOR rule and what is tested

An insecure direct object reference is reading someone else's data by changing an identifier in a request. @tbl:idor lists the objects at risk and the rule that
protects each.

Table: Objects that could be read by guessing an identifier {#tbl:idor widths=22,40,38}

| Object | Who may read it | Test |
|---|---|---|
| Another student's eval detail, gallery, logs | The entrant's members, validators for live evals, the teacher; other students only if `students_see_others` is on and the eval is live (`access()` in `hub/api/evals.py`) | `test_L11_F06_F07_end_final_and_hidden_detail` |
| An eval image (`/api/evals/<id>/images/<n>`) | The same access rule as the detail page, and for a final eval only after finalize with the reveal flag on (`final_pool_ok`). Addressed by eval id and position, **not** by a token | `test_S06_eval_images_addressed_per_eval_and_final_never_to_students_before_finalize`, `test_S06_final_images_stay_hidden_after_finalize_when_reveal_is_off` |
| Final results before finalize | The teacher; members see only category and rounded latency | `test_F07_final_hidden_until_finalized` |
| Library and GT image bytes (`/api/gt/blob/<hash>`) | The teacher; a validator only the photos they uploaded (D-47) | `tests/api/test_gt.py` (contributions) |
| Group data and group channel | Members, the teacher, validators (setting); others 404 | `test_GR30_group_data_hidden_from_outsiders`, `test_H23_S05_acl_lifecycle_and_404` |
| Chat photos, search results, people list | Readers of the channel; others 404 | `test_H31_photos_only_for_channel_readers_404_otherwise`, `test_H34_search_only_readable_channels_idor_group_channel` |
| Member adjustments | The member and the teacher | `test_GR25_other_students_cannot_read_adjustments` |
| Draft challenges, teacher test entries, banned entrants | Not shown to students | `test_draft_hidden_from_students`, `test_E10_test_entry_hidden_from_students`, `test_W08_banned_is_hidden_runs_stop_data_kept` |
| A list of users | Teacher only; a student gets 404 | `test_S05_forbidden_reads_are_404` |
| Avatars | Readable without sign-in by their random hash, only for current users | `test_S09_avatar_readable_without_sign_in_but_only_for_current_users` |

> **Note:** The plan promised one systematic test in which student A calls every route with the identifiers of student B. The tests above check each kind of object, but no single test sweeps all 169 routes. A reviewer who wants that assurance should add such a sweep (see @sec:limits).

## Page security: headers, CSP, host check {#sec:headers}

`hub/app.py` adds these headers to every response:

Table: Response headers {#tbl:headers widths=28,72}

| Header | Value |
|---|---|
| `Content-Security-Policy` | `default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'sha256-…'; connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'`. The `sha256` source is the hash of the single small inline boot script in `index.html` (it applies the saved theme before the first paint); the hub recomputes it when `index.html` changes. There is no `unsafe-inline` for scripts and no `unsafe-eval` |
| `X-Frame-Options` | `DENY` (and `frame-ancestors 'none'`): no clickjacking (S-11) |
| `X-Content-Type-Options` | `nosniff` |
| `Referrer-Policy` | `same-origin` |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=()` |
| `Cache-Control` | `no-store` for `/api/` unless the route sets its own; hashed build assets are `public, max-age=31536000, immutable`; other static files `no-cache` |
| `X-Chub-Version` | the version (informational; the `Server` header is switched off) |

**Host allow-list (S-12).** The `Host` header must be `localhost`, an IP address, or a name in the site setting `allowed_hosts`. Anything else gets 421 "Unknown host name. Open the hub by its IP
address." This stops DNS rebinding, where a web page on a name that the attacker controls is pointed at the hub's LAN address. A school that wants a host name adds it in **Admin › Site**.

**Escaping.** All user-controlled text (names, commit messages cut at 200 characters, chat, flags, notes) is stored raw and escaped when drawn, as text nodes and never as HTML (S-10, H-01). Chat links are limited to http, https and
relative targets with `rel=noopener noreferrer` and the real host shown (H-02). Bidirectional and zero-width characters are stripped or refused (H-03, P-09).

**Served files.** Stored files are served by hash with a fixed content type, `nosniff`, no user-supplied path and downloads as attachments (S-09). Digests are checked to be 64 lowercase hex characters before they touch the file system.

**Cross-site and cookies.** There is no CORS permission, the session cookie is SameSite=Lax and HttpOnly, and the TV link key is not a session.

## Secrets {#sec:secrets}

Table: Where each secret lives {#tbl:secrets widths=22,34,44}

| Secret | Where it is stored | How it is kept out of other places |
|---|---|---|
| Gogs bot token | `data/config.toml`, mode 0600, in `[gogs] bot_token` | The Admin page returns only `…` and the last 4 characters. `redact()` in `hub/gogs.py` removes the token (and anything shaped like a 40-hex token) from every error text, and error objects never carry the raw text. The token is sent only as a header or as the git password. The change-detection of `config.toml` skips the `bot_token` and `passphrase` lines and logs changed keys with `(secret)` instead of the value. The diagnostics zip replaces `bot_token`, `passphrase` and any `token`, `password` or `secret` value with `<hidden>` (O-57). Backups contain it, so they are protected (@sec:backup) |
| Backup passphrase | `[backup] passphrase` in `config.toml` if set from the site (mode 0600) | Replaced in the diagnostics zip and in the config log |
| Password hashes | The `users` table | Never returned by the API or put in a diagnostics zip |
| Session tokens | Only their SHA-256 in `sessions` | The cookie value is not logged |
| Setup code | `data/SETUP_CODE.txt`, mode 0600 | Deleted after use; printed to the console once |
| TV key | Only its SHA-256 in the challenge row; the full link is shown once | Revocable; see the limit in @sec:limits |
| Scoring seed | `HMAC(secret, eval number)`, stored per eval | Students cannot predict the image order (I-14) |

`data/config.toml` is written with a temporary file, a sync and a rename, and its mode is set to 0600 on creation and on every write. The data folder is mode 0700 and owned by the user `chub`
(`install.sh`).

## The audit log {#sec:audit}

`hub/audit.py` writes one row for every state-changing action: time (UTC), actor id, name and role, address, action, object, challenge, before and after (JSON), reason, batch id, request id. Database
triggers in migration 001 refuse to delete any row (`audit_no_delete`) and refuse to update the columns `at`, `actor_id`, `action`, `object_kind`, `object_id`, `before`, `after`, `prev_hash` and `hash` (`audit_no_update`). The other columns (actor name and role, address, challenge, reason, batch, request id, revertable flag) are not covered by the trigger, because the announcement composer must set the `announced` marker; they are covered by the hash chain, which detects a change but does not prevent it. Each row stores
`prev_hash` and `hash = SHA-256(prev_hash + canonical row)`, starting from a fixed genesis value, under a lock so that two writers cannot fork the chain. `verify_chain()` walks the log and names the first
bad row (A-08); it runs in the diagnostics zip and in the CLI command `check-audit`. A test removes the trigger, edits a row and shows that the chain breaks
(`test_A08_audit_chain_intact_and_detects_tamper`).

Sensitive reads are logged too: opening a final pool, exports, backups and diagnostics (A-07), failed sign-in bursts (A-13), starts, restores and clock jumps (A-10), and edits of `config.toml` made outside the site (A-09).

> **Important:** The chain makes tampering **visible**; it does not make it impossible. Someone with write access to the database file who also recomputes every later hash can produce a valid chain. The chain is not signed and not anchored outside the hub PC. Keep periodic backups on another disk and compare (@sec:hardening).

## Backups and the passphrase {#sec:backup}

A backup file (`.chubbak`) holds a copy of the database, every file the database refers to and `config.toml`, so it holds the Gogs token and the hidden final labels. It is teacher-only: there is no web download, the file mode is 0600 and
making one is audited (O-41, A-07).

With a backup passphrase (set in **Admin › Health › Backups**, or `--passphrase`, or `CHUB_BACKUP_PASSPHRASE`; 8 to 200 characters on one line) the whole file is encrypted (`hub/backup_crypt.py`):

Table: Backup encryption {#tbl:backupcrypt widths=26,74}

| Part | Value |
|---|---|
| File layout | `CHUBENC1`, a 4-byte header length, a JSON header, then chunks of 4-byte length plus ciphertext |
| Cipher | AES-256-GCM, one nonce per chunk (a random prefix and the chunk number) |
| Key | scrypt from the passphrase with a random salt, n = 2^15, r = 8, p = 1, 32 bytes |
| Chunk size | 1 MB |
| Authentication | Every chunk is authenticated together with the header, its number and a "last chunk" mark, so a changed byte, swapped chunks or a cut-off file are all detected |
| Proof before keeping | After encrypting, the hub decrypts the whole file once without writing it, and only then keeps the encrypted file (the plain temporary file is removed) |
| Restore | A wrong passphrase, a changed byte or a cut-off file is refused and **nothing changes**; the decrypted copy is removed; a plain backup still works |

Other backup facts: nightly at 02:30, 7 daily and 4 weekly files kept, a warning when the backup folder is on the same disk as the data (O-40). A restore moves the current data to
`before-restore-<time>/` inside the data folder instead of deleting it, so that folder holds an old copy of the token and the database until someone removes it.

> **Warning:** Without the passphrase an encrypted backup can never be restored. Write the passphrase on paper and keep it with the backup stick.

## Chat, uploads and teacher tools {#sec:other}

- **Chat photos** are normalised like gallery images (@sec:images), at most 10 MB each, 4 per message, 10 uploads a minute, and visible only to readers of the channel (H-28 to H-31).
- **Zip uploads** (YOLO import and teacher model upload) are streamed by index and never extracted by file name; bomb and encryption checks apply (D-16, D-17, C-39).
- **CSV exports** start a cell that begins with `=`, `+`, `-`, `@`, tab or carriage return with an apostrophe, so a spreadsheet program does not run it (O-50).
- **Destructive actions** need a reason and typing the challenge short name (A-04). A revert needs the password and is refused if a later change touched the same keys (A-03).
- **A flag or note by a validator** is plain text, shown escaped, and decided only by the teacher.

# Hardening checklist {#sec:hardening}

This chapter is a checklist for school IT and the teacher to tick before the first challenge and again before each new one. Every line says what to do and how to see
that it is done.

## The hub PC

- [ ] Use the PC only for the hub. Install the latest security updates of its operating system before you install the hub, because the sandbox shares the PC's kernel.
- [ ] Install from a USB folder whose checksum list passed (`MANIFEST.sha256`, O-01). Keep the stick in a locked place.
- [ ] `chub selftest` passes every check. If a limit check fails, do not run student code on this PC (O-08).
- [ ] The data folder `/opt/challenge-hub/data` is mode 0700, owned by the user `chub`, and `data/config.toml` is mode 0600 (`ls -l` shows `drwx------` and `-rw-------`).
- [ ] Only people who may read secrets have an account on the hub PC. Everyone in the group `chub` can talk to the engine socket and so can start containers on the engine: treat that group as administrator.
- [ ] The PC does not sleep, and its clock is right. A clock jump is logged and pauses the challenge past the end (L-26, O-49).
- [ ] Do not install other services on the PC. If a Docker already runs there, leave it alone; the hub uses its own engine (O-07).

## The network

- [ ] Put the hub PC and the Gogs server on the school LAN only. The hub needs no internet at all; block it from the internet at the firewall if you can.
- [ ] Open only the hub's port (default 8090) to the student network. The rule catalogue says the installer adds a local-subnet firewall rule with your consent (O-28); no test is named after this rule, so check the firewall yourself.
- [ ] Give the hub PC a fixed address (DHCP reservation) and tell students to open it **by IP address**. If you want a name, add it in **Admin › Site › allowed host names** (S-12).
- [ ] If the whole class shares one address, switch off the limits per computer address (`chub set-setting per_ip_limits false`), keeping the per-account limits (S-02).
- [ ] Decide about HTTPS. For a LAN without anyone untrusted, plain HTTP is accepted by the design (S-14). If you add HTTPS, put `cert.pem` and `key.pem` in `data/certs/` and run `chub restart`. A bad certificate stops the start with exit code 3 and a message; `chub https off` switches back (O-29).

## Gogs

- [ ] Gogs is version 0.14.4 or newer (the IT request explains why).
- [ ] `challenge-bot` is a normal user, not an administrator. Its token is shown only once in Gogs; paste it into **Admin › Gogs** and do not post it anywhere (G-27).
- [ ] If Gogs runs on plain HTTP, accept that the token and the git password cross the LAN in clear text, or put Gogs behind HTTPS. The hub accepts an `https` Gogs address and checks its certificate with the hub PC's certificate store, so a self-signed school certificate must be installed there (not tested with a school certificate).
- [ ] Private challenges: students add `challenge-bot` as a Read collaborator (G-10, G-23).

## Accounts

- [ ] Create a second teacher account, so that a forgotten password never locks you out (P-04, P-05).
- [ ] Use a long unique password for every teacher account.
- [ ] Approve a validator only for a person you trust to read student code. Validators read code and live evals, but never see the final pool, settings or approvals.
- [ ] Check **Admin › Audit** after each challenge; the page and **Admin › Health** report whether the audit chain is intact.

## Backups and secrets

- [ ] The nightly backup works (**Admin › Health › Backups** shows its state). Copy one backup to another disk or stick before each important day (O-40).
- [ ] Set the backup passphrase if a backup ever leaves the room; write it on paper and keep it away from the stick (O-41).
- [ ] After a restore, remove the folder `before-restore-<time>` from the data folder when you no longer need it, because it holds an old token and database.
- [ ] Share a diagnostics zip freely: it holds no passwords, tokens, hashes or student files (O-57). Never share a backup file or `config.toml`.

## Each challenge

- [ ] Run **Admin › Health › Calibrate** after any move of the hub to another PC (T-11, O-42).
- [ ] Keep `reveal_live_images`, `reveal_live_gt` and `reveal_live_logs` as you intend them: live images and logs are visible to students by default.
- [ ] Check that the **Final** pool has images that were never used live or revealed (I-07).
- [ ] After finalize, decide about the reveal flag, because revealed images can never be used in a later final.
- [ ] The TV link is a key: revoke it (**Control › Show on TV**) when the classroom screen no longer needs it.

# Data and privacy {#sec:privacy}

This chapter says what personal and challenge data the hub stores, who can read it, how long it is kept and how it is removed. Teachers and school IT need it for the school's privacy duties; it
is a description of the product, not legal advice.

## What is stored {#sec:stored}

Table: Data stored by the hub {#tbl:stored widths=18,34,20,28}

| Data | Content | Who can read it | How long |
|---|---|---|---|
| Account | Login name, real name, nickname, year and class (as a cohort), Gogs user name and id, role, status. **No e-mail address** | Teacher; others see the nickname (or the name, by challenge setting); validators see real names | Until the user is removed (anonymized) |
| Password | scrypt hash only | Nobody (never returned) | Until changed |
| Sessions | Token hash, time, address (64 characters), browser name (200 characters) | The hub only | Until expiry (2 hours idle, 14 days with Remember me); expired rows purged hourly |
| Sign-in and rate-limit counters | A key per account and address and a time | The hub only | Purged after 24 hours |
| Avatar | 256 px WebP, metadata stripped, random file name | Anyone who has the hash (it is not secret) for current users | Until replaced or the user is removed |
| Student code and models | The committed files, by hash, in `blobs/` and `snapshots/` | Entrant, teacher, validators; others by challenge setting | With the challenge; images and models referenced by evals are kept |
| Eval results | Scores, outcomes, timings, the miner's boxes (predictions), the head and tail of its stderr | Entrant, validators, teacher; students per reveal settings | Predictions 180 days after finalize; summaries forever (O-47) |
| Photos | Normalised JPEG without metadata; the contributor and consent for validator photos | Teacher; contributor sees own | Retired images kept while referenced; rejected inbox purged after 30 days; quarantine purged after 30 days (V-11, O-47) |
| Chat | Messages, edit history, reactions, photos, mentions, read state, notifications (200 kept per user) | Readers of the channel; the teacher sees edit history and removed text through the audit | Forever; photos of a removed message are hidden but kept for the audit (H-33) |
| Audit log | Who did what, with addresses | Teacher | Forever (A-12) |
| Group data | Members with join and leave periods, adjustments | Members, teacher, validators (group data); adjustments only the member and the teacher (GR-25, GR-30) | With the challenge |
| Backups | Everything above and the Gogs token | Teacher at the hub PC | 7 daily and 4 weekly files |
| Logs | `hub.log`, `engine.log`: start, warnings, request lines | Administrator of the hub PC | 5 files of 5 MB each (O-46) |

## What the hub does not collect {#sec:notcollected}

No e-mail address, no phone number, no location, no device identifier beyond the browser name and network address in the session row, no telemetry and no outside service. The Gogs profile e-mail that
Gogs may show to the bot is not read or stored by the hub (the code has no e-mail field).

## Removal {#sec:removal}

- **A user** is removed by a teacher (**Admin › People**): the account becomes "Removed user #id", sign-in is blocked, open entries are withdrawn first, and the history stays, so that results and the audit log remain consistent (P-27). In finalized results the person stays under the anonymous name; the teacher is asked to export the CSV first (P-28).
- **Stale sign-ups** (pending or rejected for 30 days) are deleted and the nickname is freed (P-20).
- **A photo** is retired or purged when no eval refers to it (D-33); a validator photo that raises a privacy problem is put in quarantine and purged after 30 days (V-11).
- **A chat message** is not erased from the audit; a removed message is hidden from readers (H-10).
- **Everything** can be removed by uninstalling the hub, which removes the install folder, or by deleting the data folder and the backups. Old backups stay wherever they were copied.

## Photos of people {#sec:people}

Photos can show faces. The hub strips all metadata (GPS and camera data) and keeps the picture itself. Validators must tick a consent box when they contribute a photo (V-02). The teacher decides which photos enter a pool and
should follow the school's rules for pictures of people; the hub does not detect faces.

# Incident response {#sec:incident}

This chapter says what to do when something goes wrong. The teacher and school IT need it. Keep calm, write down the time, and use the audit log; it records what the hub did.

## First steps for every incident

1. Note the time and what you saw. Do not delete anything.
2. Make a diagnostics zip (`chub diagnostics`, or **Admin › Health**). It has no secrets and helps whoever you ask for help.
3. Read **Admin › Audit** for the time around the incident, and run `chub status`.
4. Decide with the table below. If you are unsure, pause the challenge (**Control › Pause**): a running eval finishes and counts, and no new eval starts.

Table: Incidents and responses {#tbl:incidents widths=22,52,26}

| Incident | What to do | Rules and tools |
|---|---|---|
| The bot token leaked (posted in chat, seen on a screen, in a lost file) | In Gogs, sign in as `challenge-bot`, delete the token (Settings › Applications › Delete) and generate a new one. Paste it in **Admin › Gogs › Save and test**. Old backups still hold the old token; once it is deleted in Gogs it is useless | G-25, G-27 |
| A teacher or student password leaked | **Admin › People › Reset password** for that person. The hub ends all their sessions and forces a new password. For a teacher with no other teacher available: `chub reset-teacher NAME` | P-05, P-06 |
| A session or an account is used by someone else | Reset the password (it ends all sessions). For a student you can also disable the account; its sessions die at once | P-21, P-23 |
| A student's model seems to attack the hub (strange log, container left running) | Pause the challenge. Run `chub selftest`. Look at `chub logs engine`. Ban the entrant (**More tools › Entrants › Ban**) and invalidate the commit. Check that no container with the label `chub.run` is left (`chub status`; the hub removes orphans at start). If you suspect an escape, treat the hub PC as compromised: take it off the network, keep the disk for analysis, and restore on a clean PC | R-24, C-40, E-11, L-30 |
| The final pool or its labels were seen by students | Check **Audit** for final-pool views and exports (A-07). If images were revealed, they can never be final again (I-07); build a new final pool from unused images, and consider a new final eval | F-19, I-07 |
| A copy of another student's model | Not a security incident: use validators' flags, the tie-break chips and the teacher's decision (**Needs you**, **More tools › Ties**) | B rules |
| The audit chain is reported broken | Someone changed the database outside the hub, or a disk fault happened. Diagnostics show the first bad row. Restore the latest backup into a spare PC and compare the audit rows; keep the damaged files | A-08 |
| A hub PC or a USB stick with a backup was lost | If the backup was not encrypted: treat the Gogs token as leaked (see above) and consider the hidden final labels exposed. If it was encrypted with a good passphrase, the risk is low. Set a passphrase from now on | O-41 |
| The TV link was shared outside the classroom | **Control › Show on TV** and revoke it, then make a new link. It shows only the nickname board | TV link |
| Gogs is down, slow or reinstalled | The hub keeps running evals and shows a banner; commits pause. After a reinstall with new ids, use **Re-link all**. A token that Gogs rejects stops all Gogs jobs until a new token is saved | G-24, G-25, G-31 |
| The disk is almost full | Below 5 GB the hub refuses uploads and evals; below 1 GB it is read-only. Free space or move backups; the engine cleans its own finished containers under 5 GB | O-35, O-36 |
| The hub starts with a configuration error | It exits with code 3 without a restart loop. Read `chub logs hub`, fix `config.toml`, run `chub restart` | O-19 |
| A strange clock jump | The hub logs it and pauses a challenge that would end because of it; check the PC clock | L-26, O-49 |
| Gogs is an old version with a known critical flaw | Stop connecting the hub until IT updates Gogs; the flaw is in Gogs, not the hub | `docs/it-request-gogs.md` |

## After an incident

- Write what happened, what you did and when. The audit log has the hub's side.
- Rotate what was exposed: the Gogs token, passwords, the TV link, the backup passphrase.
- If a sandbox weakness is found, tell the developers with the diagnostics zip and the exact steps. Do not run the suspect model again on the production PC.

# Known limits {#sec:limits}

This chapter lists the limits that remain, without softening them. School IT and reviewers need it to judge the risk.

Table: Known limits and residual risks {#tbl:limitslist widths=22,48,30}

| Limit | What it means | What reduces the risk |
|---|---|---|
| Plain HTTP on the LAN | On the default HTTP site, passwords, session cookies and chat cross the LAN unencrypted. Someone on the same network segment could read or steal them. The session cookie has no `Secure` flag on HTTP | Use the hub only on a trusted LAN segment; add HTTPS with a certificate (`data/certs/`); the design accepts plain HTTP (S-14) |
| Gogs on plain HTTP | The bot token (header and git password) crosses the LAN in clear text if Gogs is not behind HTTPS | Put Gogs behind HTTPS; keep the bot a normal read-only user |
| Gogs version | Gogs 0.14.2 and older are reported to have a critical flaw (as stated in the IT request); the hub cannot detect or fix this | The IT request demands 0.14.4 or newer; check it at acceptance |
| Shared kernel | The sandbox is a container, not a virtual machine. A kernel or runtime flaw could let code out, and the engine runs as root | Dropped capabilities, no new privileges, default seccomp, no network, a dedicated updated PC; no user-namespace remapping is used |
| Engine group | Anyone in the group `chub` can start containers on the private engine, which is equivalent to root on the engine | Keep the group to the hub user only |
| The harness shares the miner's process | A miner can corrupt or fake the protocol; the hub then marks it as the student's fault | The container is the boundary; frames are validated by size, shape and sequence |
| Image decoding on the host | Photos are decoded by Pillow in a helper process on the hub PC, not in a container. A decoder flaw could affect that process | Separate process with a 20 s timeout and memory and CPU limits; format checks first; non-root user |
| Parsing `miner.py` on the host | `ast.parse` runs on untrusted text on the hub. A parser flaw is possible but nothing is executed | Deep nesting and memory errors are caught; size cap 256 KB |
| Live data is visible by design | Live images, ground truth and logs are shown to students by default (`reveal_live_*`), so a student can train on them | Only the final pool is hidden; the teacher can switch each reveal off |
| Student logs are shown | The first and last 32 KB of a miner's stderr can be seen by the entrant, validators and the teacher for live runs (and by others per the reveal settings) | Final runs hide logs; the teacher can switch `reveal_live_logs` off |
| Eval images are cached | Live eval images are sent with `Cache-Control: private, max-age=86400`, so a shared lab browser may keep them for a day | Use private browser windows on shared PCs; final images are served only after reveal |
| Sign-in lock-out | An attacker who knows a login name can make 50 wrong tries in 15 minutes and lock that account for that time (5 for each address) | The lock ends by itself; the teacher can reset the password; bursts are audited |
| One address for a class | Per-address limits would lock out a class that shares an address | The setting `per_ip_limits` and the self-test (S-02) |
| TV link in the address | The TV key is part of the page address (`?k=`). The server's access log (`hub.log`) records request lines with their query, and the diagnostics zip includes the last 1500 lines of that log with only the words `token`, `password` and `secret` scrubbed, so the TV key can appear in a shared diagnostics zip. A TV link only shows the nickname board | Revoke and recreate the link after sharing a diagnostics zip; do not post the link |
| Audit chain is not signed | Tampering is detectable, not impossible; the chain is not anchored outside the hub PC | Backups on another disk; compare after an incident |
| Audit trigger scope | The database trigger blocks updates of 9 of the audit columns; the others are protected by the hash chain only | Chain verification in diagnostics |
| No IDOR sweep test | Each object type has its own test, but there is no single test that calls every route with another user's identifiers | Review `hub/api` against @tbl:authlevels and @tbl:idor; add a sweep test |
| Covert channels | A miner could encode information in its box coordinates or timing. Students see only categories and 10 ms rounded latency in final runs, so the bandwidth to a student is tiny | Final results hide boxes and logs until finalize |
| Teacher and administrator are trusted | A teacher can change any score; whoever has root on the hub PC can read everything, including the token | The audit log shows teacher actions; protect the PC |
| The USB folder is trusted | The checksum list proves the copy is whole, not who made it | Take the stick from the person who built it; keep it locked |
| Windows path | Windows runs the hub inside WSL2. The firewall rule, port forwarding and boot task have **not been run on a real Windows PC** | Run `selftest.bat` and the acceptance list before the first class |
| No external review | No independent security review or penetration test is recorded | Treat the hub as a classroom tool on an isolated LAN; plan a review before wider use |
| Backups restore leaves old data | `before-restore-<time>` keeps the previous data (with an old token) | Delete it when it is not needed |

# Verification evidence {#sec:evidence}

This chapter says which tests check the controls and what no test has checked. Reviewers need it.

## Tests by control {#sec:tests}

Table: Controls and the tests that check them {#tbl:controltests widths=26,34,40}

| Control | Rules | Tests |
|---|---|---|
| Container flags and limits | R-24, R-34, O-08, O-54, O-55 | `tests/escape/test_escape.py` (47 test functions: limits seen from inside, `docker inspect` of every flag, network, host files, environment, writes, pre-reading, protocol corruption, fork bomb, memory, huge stderr, cleanup) |
| Container probe at install | O-08 | `chub selftest` checks `limit_network`, `limit_read_only`, `limit_user_caps`, `limit_memory`, `limit_pids`, `limit_cpuset` and fails closed |
| Driver mapping of failures | R-01 to R-12, R-22, R-23 | `tests/unit/test_sandbox_driver.py` |
| File rules and fetch | C-18 to C-34, G-29 | `tests/unit/test_fetch_rules.py`, `tests/e2e/test_gogs_flows.py` (real Gogs 0.14.4) |
| Gogs URL and ownership | G-01 to G-27 | `tests/unit/test_gogs_url.py`, `tests/e2e/test_gogs_flows.py` |
| Passwords, sessions, throttling | P-07, P-22, S-01, S-02, S-04 | `tests/api/test_accounts.py`, `tests/api/test_gaps_accounts.py` |
| CSRF, mass assignment, role writes | S-03, S-07, S-08 | `tests/api/test_accounts.py` |
| 404 rule and IDOR | S-05, S-06, GR-30, H-31, H-34 | the tests listed in @tbl:idor |
| Headers, CSP, host check | S-11, S-12 | `test_S11_security_headers`, `test_S11_inline_boot_script_allowed_by_hash_only`, `test_S12_unknown_host_refused` |
| Escaping | S-10, H-01 | `test_S10_user_text_is_data_never_html`, `tests/ui/test_chat_page.py` |
| Image normalisation | D-01 to D-12 | `tests/unit/test_images.py` |
| Audit chain | A-01 to A-13 | `tests/api` (`test_A08_audit_chain_intact_and_detects_tamper` and others) |
| Backup encryption | O-41 | `tests/unit/test_backup_crypt.py`, `tests/bundle/test_ops.py` |
| Plain HTTP works | S-14 | `tests/ui/test_plain_http.py`, `tests/sitecheck` on a non-loopback address in three browser engines |

## What has not been checked {#sec:notchecked}

- **No external review.** No independent security review or penetration test is recorded in the repository.
- **Real Windows PC.** The Windows installer, firewall rule and WSL2 boot task have not been run on a real Windows PC; the Linux build of the same root file system was tested.
- **Real school Gogs and network.** The Gogs behaviour was tested against Gogs 0.14.4 in a container. The real school's proxy, certificates, organization settings and firewall are unknown.
- **A real class.** The rehearsal used 30 simulated students. Real students will try things that a script does not.
- **AppArmor and SELinux.** The installer reports them and offers a fallback runtime; the escape suite has not been recorded on a machine where they are enforcing.
- **Other kernels and CPUs.** The escape suite was run on the build machine's kernel and engine. A different kernel may behave differently; `chub selftest` repeats the key checks on the school PC.
- **Systematic route sweep.** There is no test that tries every route with another user's identifiers (@sec:limits).
- **Known weaknesses found while writing this document** are listed in @tbl:limitslist (TV key in the access log, audit trigger scope, eval-image caching).

# Glossary {#sec:glossary}

This chapter explains the terms of this document. The product terms are used as in all Challenge Hub documents.

Table: Glossary {#tbl:glossary widths=22,78}

| Term | Meaning |
|---|---|
| allow-list | A list of the only values accepted (fields of a request, host names) |
| audit log | The append-only list of every state-changing action, chained by hashes |
| bot, challenge-bot | The normal Gogs account the hub uses to read repositories; its **token** is its key |
| capability | A privilege of a process, such as changing network settings. The sandbox drops all of them |
| cgroup | A Linux feature that limits memory, process count and CPU of a group of processes |
| container | An isolated process group with its own file system and limits. Not a virtual machine: it shares the kernel |
| CSP | Content Security Policy: a header telling the browser which scripts and resources a page may load |
| CSRF | Cross-site request forgery: a web page on another site makes the browser send a request to the hub. The hub needs the header `X-CHUB: 1` |
| DNS rebinding | An attack that points a name controlled by the attacker at a local address. The host allow-list stops it |
| eval, final eval | One scoring cycle; one run on the hidden final pool |
| first-seen | When the hub first saw a model in a repository |
| Gogs | The school's git server |
| harness | The program inside the container (`harness.py`) that talks to the hub and loads the miner |
| hash chain | Each audit row contains the hash of the previous one, so changing an old row breaks all later hashes |
| hub PC | The computer that runs the hub |
| IDOR | Insecure direct object reference: reading another person's object by changing an identifier. The hub answers 404 |
| miner | The entrant's `miner.py` plus `.onnx` model |
| ONNX | A model file format; the host only hashes it |
| pool | Sample (public), Live (evals) or Final (hidden) |
| sandbox | The locked container a miner runs in; the sandbox engine is the hub's own `chub-engine` |
| scrypt | A password hashing function that needs a lot of memory, so guessing is slow |
| seccomp | A Linux filter that blocks dangerous system calls; the container uses the default filter |
| session | A signed-in browser, identified by a random token in a cookie; only its hash is stored |
| SHA, SHA-256 | A 40-character git commit id; a 256-bit fingerprint of bytes |
| STRIDE | Spoofing, tampering, repudiation, information disclosure, denial of service, elevation of privilege |
| TV link | A read-only board link for the classroom screen, with a secret key in the address |
| validator | A senior who audits and mentors; reads code and live evals, never the final pool |
| WSL2 | Windows Subsystem for Linux 2: how the hub runs on Windows |
