# Plan: "Challenge Hub" — offline LAN YOLO challenge, modelled on SN44 TurboVision's public track

## 1. Context

You teach YOLO training and want a classroom copy of the **public (open-source) track** of
score-technologies/turbovision (Bittensor subnet 44).

How the hub works:
- **Entrants.** Students, or groups of students, sign up, and the teacher approves them.
- **Models.** Each entrant pushes `miner.py` + `model.onnx` to a repo on the school Gogs
  (`192.168.45.220:3000`; you wrote `:300`, please confirm). A personal repo in **individual mode**, or a
  Gogs **organization** repo in **group mode**.
- **Commit.** The entrant "commits" a SHA as their active model.
- **Eval cycles.** Like SN44, the hub draws N images from a live pool every X minutes. It scores every
  active model safely in a CPU sandbox and shows an SN44-style board.
- **Final.** A hidden final eval decides the ranking.
- **Validators** (senior graduates) audit and mentor. The teacher labels GT in the site, and validators may
  contribute images.
- **Channel.** A Discord-style channel is built in.
- **Offline.** Everything runs fully offline and installs from a USB stick onto a fresh Windows or Linux
  PC.

**Your decisions**

| Topic | Decision |
|---|---|
| Validators | Auditor + mentor. The hub scores everything. |
| Repo | `miner.py` + `.onnx`, with exactly the TurboVision miner contract |
| Hardware | CPU-only server |
| Scoring | TurboVision eval cycles (same N images for everyone per eval). Window score. Hidden final eval after the end time. |
| Student view | Full detail with images for live evals. The final pool stays hidden until finalized. |
| Leaderboard | Looks like the SN44 "Detect Beverage" board (your screenshot) |
| Tie-break | The SN44 rule, in public-mode challenges only |
| Gogs identity | Code file `.verify`. Gogs is run by school IT; we get a normal `challenge-bot` account only. |
| Visibility | Teacher picks per challenge: private (no tie-break) or public (tie-break) |
| **Entry mode** | Teacher picks per challenge: **individual** or **group** |
| Groups | Formed by teacher assignment **and** student proposals that the teacher approves. **Only the leader commits.** Grade = group score + teacher's per-member adjustment. |
| Channel | Discord-lite. After a setting change, the teacher posts an announcement with @tags. |
| OS / install | Windows and Linux, fully offline, USB stick |
| Data | Hidden eval set only. Teacher labels and edits. Validators upload images (labels optional), and the teacher reviews them. |
| Language | English now. Texts and fonts in editable files. |
| UI | Dark premium glass default, smooth & subtle motion, top tabs + right chat panel, TV/projector board, a 9-theme gallery each user picks from, design preview before building (§6d) |
| Edge cases | Every case, however small, has an exact rule and a test (Appendix A–C) |

## 2. What SN44 really does (verified in the turbovision code)

| TurboVision | Challenge Hub |
|---|---|
| HF repo at an immutable revision | Gogs repo at a SHA. The **files are copied into the hub at commit** (Gogs can be force-pushed). |
| Chutes deploy, egress off | Local sandbox container (network off, CPU/memory/pids limits) |
| On-chain commit `{model, revision, chute, block}` | Commit row `{entrant, repo id, SHA, file hashes, DB sequence}` |
| Hotkey, metagraph | Entrant (student or group), class roster |
| Manifest element, pillars, θ, β, floor | Challenge settings |
| GT API / SAM3 | Teacher labels made in the built-in labeling tool |
| Window mean, min 30 challenges (public track), drop up to 2 zeros | Same defaults, all teacher-editable |
| Copy tie-break: earliest commit block | Earliest **first-seen in Gogs** (copier-proof, §6c) |
| `blacklist` | Ban list per challenge |

**Weaker than their docs (we do these properly).**
- No CPU limit, and "p95" is really the 80th percentile. Latency is not part of the public score.
- The sandbox is only rlimits plus a uid drop. The AST ban list is easy to bypass. Networking is open during
  `Miner.__init__`.
- Salts and EWMA are declared but unused.

**License.** turbovision has **no license** (all rights reserved). We copy no code. We match only the
public miner interface and reimplement published formulas.

**Kept identical** (student skills transfer to the real subnet): `class Miner(path_hf_repo)`,
`predict_batch(batch_images: list[BGR uint8 HxWx3], offset, n_keypoints) -> [{frame_id, boxes:[{x1,y1,x2,y2,cls_id,conf}], …}]`,
all code in `miner.py`, and ONNX-only.

## 3. Blind spots and what the plan does (summary; full detail in Appendix A)

**Cheating and security**
1. **Untrusted code.** `miner.py` runs in a throwaway container:
   - `--network none --read-only --cap-drop ALL --security-opt no-new-privileges --user 65534`
   - cpuset whole cores, memory = memory-swap, pids 512, `tmpfs /tmp noexec`, `--log-driver none`
   - hard kill on timeout
   - **No labels, no bot token and no images on disk inside it.**
2. **Pre-reading images.** Images are streamed one at a time after `Miner.__init__` finishes, in a seeded
   order. Timing is measured by the host per image (with echo overhead removed).
3. **Live images are shown** (your choice), so students can train on them. The **final pool** is never
   used live and never shown before finalization. On final runs students see only an error category and
   latency rounded to 10 ms. Revealed images can never enter a later final pool.
4. **Untrusted git and ONNX on the host.** Fetch with dulwich, walking the tree without checking files
   out. Reject symlinks, submodules, LFS and bad names. The host only *hashes* ONNX files; any ONNX
   parsing happens inside the sandbox.
5. **Copying.**
   - Same hash, or SN44's score-similarity test, combined with first-seen time from polling every repo
     and **every branch** every 5 minutes.
   - Baseline models are matched first and get a "baseline" chip, not a copy flag.
   - Private mode: no tie-break, only an info note.
6. **Gogs security.** Gogs ≤ 0.14.2 has a CVSS 10 RCE (CVE-2026-52813) and other bugs fixed in 0.14.4.
   → IT request (§11).
7. **Web security.** Per-account sign-in throttling, because Windows port-proxy makes every client the same
   IP. CSRF header, `404` for anything you may not see, strict CSP, escaped user text, hashed file names.

**Fair scores**
8. Eval images need labels, so the labeling tool comes early.
9. **Normalization at upload.** EXIF rotation applied, 8-bit sRGB, long side ≤ 1920, metadata stripped.
10. **Duplicates.** Near-duplicate clusters never split across pools.
11. **Spec page.** Ordered class ids and labeling rules are published. A public sample set (default 10
    images) is never scored.
12. **Frozen versions.** Each eval freezes its images, label versions, seed, commit roster and score
    config, so a re-score is exact.
13. **The empty-model trap** (from the SN44 math). A model that outputs **nothing** gets FP pillar = 100,
    so raw = 40 with default weights. θ below that value is blocked.
14. **Same number as the board.** `local_check.py` computes exactly the board number for the chosen
    preset.

**Offline and portability**
15. **Windows.** The whole hub runs inside one imported WSL2 distro (the same build as Linux). Needs
    virtualization and admin rights once. There is no unsafe fallback. `selftest.bat` ships in M0.
16. **Linux.** Our own static Docker engine `chub-engine` (no iptables, own data-root). crun is the
    fallback.
17. **Everything is bundled.** Portable Python, wheels (incl. `tzdata`), fonts and the sandbox image. No
    email, so the teacher resets passwords and `reset-teacher` works from the console. Times are stored in
    UTC and shown in the site time zone. x86-64 only.
18. **Student kit.** Portable Python with the sandbox packages, a `miner.py` template (YOLO11/26 ONNX) and
    `local_check.py`.

## 4. Architecture

```
Browsers (LAN) ──HTTP (HTTPS optional: drop cert+key)──► Challenge Hub
   Python 3.12 portable · Starlette+uvicorn · SQLite WAL (synchronous=FULL) · vanilla JS (texts/ themes/ fonts/)
   ├ auth/roles/sessions   ├ entrants (individual | group)   ├ GT store + labeling tool
   ├ Gogs client (API v1 + dulwich fetch, bot token in header)   ├ repo watch (5 min, all branches)
   ├ scheduler + job queue (leases, idempotency keys, restart-safe)   ├ scoring + tie-break
   └ channel (one poll endpoint, leader tab)   └ audit log (append-only, hash chain)
          │ private socket
          ▼
   chub-engine (static dockerd: --bridge=none --iptables=false, own data-root) → sandbox "chub-sandbox:1"
   python 3.12-slim + numpy, opencv-headless, onnxruntime, pillow, pydantic (pinned)
   harness.py: fd1→fd2, private protocol fd, length-prefixed frames, thread env = assigned cores, stderr ≤ 64 KB
Linux: hub + engine = system services.  Windows: same build inside WSL2 distro "chub" + launcher
(scheduled task, keep-alive, portproxy/mirrored, firewall).
```

**Words used in the hub**
- **Challenge**: one competition (an SN44 Element).
- **Entrant**: one student (individual mode) or one group (group mode).
- **Commit**: an entrant pins a Gogs SHA as its active model.
- **Eval**: one cycle on the same N images for every entrant.
- **Window score**: the mean of the last K counted evals.
- **Final eval**: one run on the whole hidden final pool after the end time.

**Lifecycle**

| State | What happens |
|---|---|
| Draft | Spec, classes, pools, baselines, calibration, schedule and entry mode. Groups are formed. |
| Open | Commits, preflight and eval cycles, with the live board |
| Paused | No evals. Commits allowed or blocked (teacher option). Optionally extends the end time. |
| Ending | Reached at the end time or by Stop now. Commits freeze and the running eval finishes. |
| Final running | The final eval runs |
| Final review | Re-score is still allowed |
| Finalized | Ranking published. Optional reveal. CSV export with per-member grades in group mode. |

**Scheduler**
- Slots fall at `start + k·X`, inside the eval hours only.
- A busy slot is skipped. Missed slots are never run later.
- At most one running eval per challenge. Several challenges share CPU slots and never share cores.
- Priority: final, then live evals, then quick checks, then preflights.

**Throughput** (shown live). For 40 entrants, N = 50, yolo11n at about 100 ms per image plus about 4 s of
start-up, one eval takes about 3 minutes on 2 slots.

## 5. Repo spec, ownership, commit

```
individual mode: <gogs>/<student>/<repo name set per challenge>
group mode:      <gogs>/<group org>/<repo name set per challenge>
branch: the repo's default branch (Gogs creates "master")
  miner.py   required — all code here, UTF-8, ≤256 KB; class Miner + predict_batch
  *.onnx     required, ≥1, weights inside (no external .onnx.data); total ≤ cap (default 50 MB)
  optional:  README*, *.md *.json *.yaml *.yml *.txt *.labels *.csv
  ignored:   .gitignore, .gitattributes (no LFS), LICENSE, .verify
  rejected:  other .py, .pt .pth .bin .safetensors .ckpt .h5 .keras .pb .tflite .gguf .so .dll .exe .pyc,
             __pycache__, symlinks, submodules, LFS, odd/Windows-illegal/case-clashing names, >200 files, depth>4
```

- **Ownership.** The hub resolves the numeric Gogs id (a user, or an org in group mode) and shows the code
  `CHUB-XXXX-XXXX`. The entrant commits `.verify` to the verify repo, and the bot reads it. For a user,
  the repo owner id must equal the claimed user id.
- **Commit.**
  1. The hub shows branch heads and the student picks a SHA.
  2. Fetch to a temp folder, check the hashes, run the static checks.
  3. **Load test** (init + 2 sample images).
  4. Then the commit becomes active. Each step's failure has its own message, and failures are not
     counted.
- **Which model an eval uses.** An eval uses the roster frozen when it starts.

### 5a. Group mode (new)

- **Entry mode** is set in Draft and locked once the challenge opens; to change it, duplicate the challenge.
- **Forming groups (both ways):**
  - **Teacher:** create groups by hand, **auto-make balanced groups** (size, mix of classes and years,
    seeded random), CSV import, or copy the groups from another challenge. Move students at any time
    (logged).
  - **Students** (if the teacher allows it for this challenge): a student proposes a group (name, avatar,
    invites). Invitees accept, then the group is **pending** until the teacher approves, edits or rejects
    it with a reason.
  - Minimum and maximum group size are teacher settings. One group per student per challenge. Validators
    cannot be members.
- **Leader:** exactly one per group.
  - The teacher picks the leader; for a student proposal, the proposer is the leader.
  - The leader can hand over to a member, and the teacher is notified.
  - **Only the leader presses Commit.** All members can run Check repo and see everything, and they get a
    notification on every commit ("Leader Minsu committed a1b2c3d").
- **Gogs organization:**
  - The group registers its org and the challenge repo name. The hub stores the org's numeric id and the
    repo id.
  - Ownership: the `.verify` code is committed to the org repo. Only someone with write access can do
    that, so it proves the group controls the repo.
  - Gogs has **no non-admin API to list org members**, so **the hub's roster is official**. As
    information only, the hub shows public org memberships from `GET /users/{u}/orgs`.
  - Private mode: add `challenge-bot` as a Read collaborator on the org repo, or to a read team. This
    will be verified on the dev Gogs in M0.
- **If IT has disabled org creation** (`DISABLE_REGULAR_ORG_CREATION`), the hub exports an "org request"
  list for IT. A teacher toggle "allow leader's personal repo" (default off) is the emergency fallback.
- **Scores:**
  - The entrant is the group. Commits, evals, window, streaks, tie-break, first-seen and the final all
    belong to the group. The daily commit limit is shared by the group.
- **Credit:**
  - Every member gets the group score.
  - The teacher can add a **per-member adjustment** (± points with a note) in the final review.
  - The CSV export lists group, members, membership periods, adjustment and final grade.
  - Commit history shows who pressed Commit and the git authors (information only; git dates can be
    faked).
- **Board row:** group avatar and name, org/repo, stacked member avatars and a leader badge. "My evals"
  becomes "Our evals".
- **Group channel:** a private `#group-<name>` for members and the teacher (validators optional), plus a
  mentor thread per group.
- **Group edge cases:** Appendix A, section GR.

## 6. Roles and screens

- **Teacher.**
  - The first account is protected by a setup code. Several teachers are allowed, and the last active
    teacher is protected.
  - Approvals, roles, password resets. Challenge control panel (§6a). Groups. GT inbox, labeling and
    pools. Baselines, calibration, ban list. Backup, diagnostics, CSV export, zip upload for an entrant.
- **Validator.**
  - Read code snapshots, ONNX summaries, similarity, and live eval details with galleries.
  - Audit re-run, flags, mentor comments, GT contributions.
  - Never sees the final pool, settings or approvals.
- **Student.**
  - Sign up (name, nickname, year, class, avatar, Gogs URL, role request, password). Limited session
    while pending (status, edit, verify).
  - Join a challenge (or a group). Spec and student kit. Check repo. Commit (leader only in group mode).
  - **My/Our evals:** a table plus chart, and an eval detail page with the gallery (GT dashed, TP green,
    FP red, FN orange, with line styles and icons that work without colour).
  - Board, notifications, channel.

### 6a. Teacher control panel (per challenge)

Every change is audited, and a pre-filled announcement opens afterwards.

| Group | Controls |
|---|---|
| Period | Start, end, extend, pause/resume (block commits? extend end?), stop now, re-open |
| Eval cycle | Interval X, images per eval N, eval hours, run eval now, skip next, quick check on/off |
| Entry | **Mode individual/group**, group size min/max, student proposals on/off, leader rules, "allow leader repo" fallback, join open/closed, year/class filter |
| Leaderboard | Window (last K or last D hours), min evals (default 30, as SN44), drop up to Z zeros (default 2), warm-up W leading zeros, final formula (final only or blend α), names or nicknames, students may open others' cards |
| Pools | Sample/live/final with counts, clusters and warnings |
| Limits | Commits per day, cores, memory, latency limit and percentile, load/image timeouts, model cap, max boxes |
| Scoring | Preset (SN44 / Classroom COCO), weights, θ (default = baseline score, never below the empty-model score), β, floor, streak length (default 3) |
| Reveal | Live: images, GT, logs. Final: reveal after finalize |
| Integrity | Private/public, tie-break thresholds and sample sizes (SN44 defaults), copy placement (below original or excluded), baselines, ban, invalidate commit, re-score, delete eval, clear latency exclusion |
| Status | Queue, eval progress, capacity estimate, server time, sandbox/Gogs/disk health |

### 6b. Leaderboard — styled like the SN44 "Detect Beverage" board

```
 Fruit Detect 2026                Updated 14:31 · Eval #31 ▰▰▱ · ( 08:42 NEXT ) · Open · ⟳
 legend: □ success □ top in eval □ failed (own fault) □ not counted  ● ok ● 1 ● 2 ● 3 latency fails ● bad output
 #  ENTRANT                          SCORE         EVALS (newest left, scroll sideways)
 1  (av) minsu/tv-fruit · Minsu     35.57/35.83   [85.00→48.75 | mAP 75.0 · FP 100 | #31] …
          commit a1b2c3d ⧉ · evals 30/30
 ── not ranked yet (needs ≥ 30 evals) ──── (grey divider)
```

- **Score column:** `official/provisional`; official shows "–" below the minimum evals.
- **Card:** `raw → after`, a pillar line, and the eval number.
- **Card borders:** green = success, gold = top in eval (ties are all gold), red = own fault, grey = not
  counted (hover shows the reason), empty = no model yet.
- **Latency dots:** green = pass, white/yellow/red = 1/2/3 fails in a row, red-x = bad output, grey = not
  measured.
- **Rounding:** 2 decimals; ranks use full precision. A tie hidden by rounding shows "≈".
- **Header:** circular countdown to the next eval, state chip, refresh button.
- **Scrolling:** card rows scroll sideways together; the page never does. Phone: 16 px gutter, last 3
  cards. Laptop (1280 px): about 8 cards.
- **Chart tab:** a line per entrant, dotted commit lines, a BEST line, and a line for the current top
  ranked entrant.
- **Look:** dark glass (light theme correct), one accent, thin status rings, line icons, no emoji.

### 6c. Tie-break — SN44 rule, classroom version

**SN44 code** (`scoring.py`, `winner.py`). These are composite scores after θ/β. A difference *exactly
at* the threshold counts as within.
1. Provisional winner = the highest window mean.
2. **Recent sample:** the 10 most recent common evals where both scored above 0 (at least 8 needed). If 2
   or more differ by more than the threshold (0.039 / 0.041 / 0.05), the models are different.
3. **Historical sample:** 10 older common evals picked by hash (**at least 8 also needed**). Different
   only if 3 or more differ.

   About 18 common evals are needed before a score-based tie is possible.
4. If still "same", the earliest commit wins.

**Hub version** (public mode only):
- Steps 2–3 use SN44 defaults (all editable), and only evals where **that pair of commits** was active.
  The historical seed is fixed per challenge, so chips don't flicker.
- A **same hash** matches at once.
- **Order** is by first-seen of that model hash in that entrant's repo, at any time, on any branch, in any
  challenge. Git dates are never used.
- **Same-poll first-seen:** no one is demoted; the teacher decides.
- **Groups:** groups are anchored in rank order, and each entrant is compared only with the anchor (this
  handles A~B, B~C but A≁C).
  - A copy of a copy joins the same group by hash.
  - The copy is placed below the original with a "same as #N" chip, or excluded (setting).
- **Teacher overrides** are stored per hash pair.
- Re-checked after every eval, re-score and θ/β change. Both entrants are notified when a chip changes.

### 6d. UI design method — fast, smart, nice, lively, smooth, easy

**Your choices:**
- Default look: **dark premium glass**
- Motion: **smooth & subtle**
- Layout: **top tabs + a resizable chat panel on the right**
- Extra: **TV / projector board**
- **A gallery of distinct themes that each user picks.**

Not chosen, so not built: command palette, wizards, sound cues.

**Tech.**
- **Svelte 5 + Vite + TypeScript** is built on the dev machine; the bundle ships only static files, so
  there is no Node on the server.
- Svelte's built-in transitions keep motion smooth with tiny code.
- **Texts (`texts/*.json`), themes (`themes/<name>/`) and fonts (`fonts/`) load at runtime**, so editing
  them needs no rebuild.
- Icons: Lucide line icons (ISC), as one SVG sprite.
- Charts: uPlot (MIT, very fast).
- Labeling tool: our own Canvas 2D.
- No CSS framework; our own design tokens.

**Speed budget** (checked by Playwright on every milestone)

| Metric | Budget |
|---|---|
| First paint, school PC over LAN | < 1 s |
| Initial JS | ≤ 150 KB gzip (labeling tool, admin and charts lazy-loaded) |
| Page switch | < 100 ms |
| Applying a board update | < 50 ms |
| API p95 | < 50 ms |
| Scroll and animation | 60 fps (transform/opacity only); zero layout shift |

How it stays fast:
- The **board is a precomputed snapshot**, rebuilt after each eval and served in one request.
- One delta poll endpoint (ETag/cursor).
- Hashed, precompressed (brotli/gzip), immutable-cached assets.
- WebP thumbnails at 320 and 640 px with lazy loading. Virtualized lists for the board, galleries and
  messages.
- Skeletons instead of spinners.

**Motion system (smooth & subtle).**
- Tokens: 120 / 200 / 320 ms with an ease-out curve; a soft spring for rank moves.
- **What moves:**
  - scores count up or down to the new value
  - rows glide to their new rank (FLIP)
  - a new eval card slides in from the left with a short glow
  - running rings pulse, and the countdown ring sweeps
  - pages cross-fade (View Transitions where supported)
  - toasts and drawers slide
- Motion never blocks a click, pauses when the tab is hidden, and follows "reduce motion". Each user can
  choose motion: full, reduced or off.

**Easy control.**
- One clear primary button per screen. Every disabled button shows *why* on hover or tap.
- **Inline editing** where a value is shown, with a sticky "Save · Undo" bar. Saving shows a diff and then
  the announcement composer.
- An **undo toast** for reversible actions (10 s). A typed confirmation only for destructive actions.
- **Teacher Home "Needs you" queue:** approvals, group proposals, GT inbox, flags, alerts and finals
  waiting, each with one-click actions.
- Empty states always say the next step. Short "?" help in plain English.
- Search and filter on every list. Keyboard shortcuts in the labeling tool and on the board. The same
  thing is always in the same place.

**Layout.**
- **Header:** logo, challenge switcher, role tabs (Home, Board, Evals, Data, Groups, Admin),
  notifications, avatar menu.
- **Chat panel** on the right: resizable (min 320 px, default 380 px, width remembered), collapsible,
  open on every page.
- Main area max 1680 px.
- **Phone:** bottom bar (Home, Board, Evals, Chat, More), 16 px gutter, chat as a full-screen sheet.
- Checked at 1280 px and 390 px, plus a 1024×768 projector.

**TV / projector board** (`/tv/<challenge>`):
- Full screen, big type, the circular countdown, and an auto-scroll through row pages.
- When an eval finishes, rows glide, new cards slide in and the top 3 glow.
- Opened from a "Show on screen" button. It uses a **read-only, revocable TV link**, so the classroom PC
  needs no teacher login.
- Respects nickname mode and never shows anything from the final pool.
- Uses the projector theme by default.

**Theme gallery.** Every theme is distinct and modern, and **each user picks their own**:

| Theme | Character |
|---|---|
| Midnight Glass (default) | Deep navy, frosted glass, teal accent: the SN44-board feel |
| Aurora | Dark, with a slow northern-lights gradient behind glass; violet and green accents |
| Carbon | True black, sharp edges, lime accent, mono numerals: a pro terminal look |
| Sunset Synth | Dark retro-futurist: magenta-to-orange accents, subtle grid horizon |
| Forest | Dark moss green, warm amber accent, calm and soft |
| Ocean | Light-to-mid blues, airy glass, cyan accent |
| Sakura | Light cream and soft pink, rounded, gentle |
| Paper | Light editorial: warm off-white, ink text, serif headings, almost no shadows |
| Projector (high contrast) | For classroom screens and accessibility: big type, strong contrast |

- **Personal options**, saved on the server so they follow the user to any lab PC:
  - theme, an accent variant (3–5 per theme), density (comfortable or compact), text size (S/M/L),
    motion level
  - an inline boot script applies the theme before paint, so there is never a flash of the wrong theme
- **The status meaning never changes across themes:** green = success, gold = top, red = own fault,
  grey = not counted, amber = waiting. Each theme only tunes the shades for contrast.
- **One theme = one folder** (`theme.css` tokens + `theme.json` with name, preview colours, fonts and
  background type). A new theme is a copied folder with edited colours. The teacher sets the site default
  and can hide themes.
- **Theme check script:**
  - every token is present
  - WCAG AA contrast for all text and status pairs
  - status colours tell apart under colour-blind simulation
  - background animations are CSS or a light canvas, paused when hidden
- **Fonts:** bundled OFL fonts for Latin. The teacher can drop in fonts for other scripts.

**Design-preview step (M0.5, before any real UI is built):**
- I build a clickable preview with SAMPLE data: board, My evals with the gallery, control panel, chat
  panel and TV board, **in every theme**.
- You get desktop and phone screenshots, plus a private preview page.
- You pick, cut or change themes and details, and only then are the tokens frozen.
- Every later milestone sends screenshots: 1280 and 390 px, two themes, 0 JS errors, budget asserted.

## 7. Scoring spec

- **Formula:** `raw = Σ wᵢ·pillarᵢ` (weights sum to 1, raw in 0–100), then
  `after = β·max(max(raw−θ, 0), floor)`.
  - Your screenshot fits 0.6·mAP + 0.4·FP with θ = 36.25: 0.6·75 + 0.4·100 = 85 → 48.75.
- **Presets** (all editable):
  - **SN44 style (default):** mAP50 with an adaptive IoU threshold (0.6) plus the FP score
    `100·max(0, 1−FPPI/10)` (0.4).
    - Classes with no GT in the eval are left out of mAP. If no class has GT, the eval is grey (the
      sampler prevents it).
    - Sort by (−conf, image index, box index).
  - **Classroom COCO:** exact pycocotools mAP50-95.
- **Output parsing.**
  - Out-of-image boxes are clipped. NaN/inf, swapped coordinates and zero-area boxes are dropped and
    counted as invalid.
  - `cls_id` 1.0 → 1; any other non-integer value is dropped.
  - A missing conf counts as 1.0 (as SN44), with a preflight warning.
  - Boxes are cut to `max_boxes` by conf. Polygons, keypoints and extra keys are ignored.
- **Outcome classes:**
  - **RED (own fault):** score 0, counts in the window. Crash, init error or timeout, out of memory,
    wrong frame count, bad types, protocol corruption, early exit, or too slow.
  - **GREY (not counted):** server faults, all models failing on one image, ≥ 50% init timeouts, an eval
    with no GT.
  - **LAT:** latency fail. The score is kept and the dot goes up by 1.
  - See Appendix A §R.
- **Latency.**
  - p95 = `sorted[ceil(0.95n)−1]`, after 3 warm-up images. p95 = limit passes.
  - Borderline (≤ 1.1 × limit): re-timed, keeping the lower value.
  - If the host is busy, latency is "not measured".
  - The streak belongs to (entrant, content hash). A pass clears a building streak; 3 in a row excludes
    the model until new content. Re-committing the same files does **not** clear it.
- **Window.** The mean of the last K counted evals.
  - Grey evals are skipped.
  - Up to Z zeros are dropped, never going below the minimum evals.
  - The window spans commits, as SN44.
  - Late joiners are counted from their first commit.
  - Equal scores share a rank.
- **Final.** The final-pool eval on the model active at the end time.
  - Ties are broken by the window score.
  - Blend α if chosen. Entrants with no window score are not eligible for the blend.
  - Bootstrap 95% interval (B = 1000, hidden below 30 images).

## 8. Data model (SQLite, main tables)

| Area | Tables (fields) |
|---|---|
| People | `users` (role, status, name, nickname, cohort, class, avatar, gogs_uid, gogs_user, verify_state, pw_hash, must_change) · `sessions` |
| Groups | `groups` (challenge, name, avatar, org_uid, org_name, repo_id, leader, status, verify_state) · `group_members` (user, joined_at, left_at) · `entrants` (challenge, kind, user/group, status, excluded flags) |
| Challenges | `challenges` (all §6a settings, `score_config_version`, `row_version`, state) · `challenge_state_log` |
| Images | `images` (sha, orig_sha, phash, cluster, w, h, source, contributor, consent, status, revealed_at, retired_at) · `labels` (version, base_version, status, author_kind) · `challenge_images` (split) |
| Repos | `repo_watch` (repo_id, branch, sha, model_hash, first_seen_seq) |
| Commits | `commits` (entrant, repo_id, sha, seq, files, model_hash, content_hash, state, source, pressed_by) |
| Evals | `evals` (number, slot_utc, kind, image_ids+order, label_versions, seed, roster, score_config_version, state, deadline) · `eval_results` (entrant, commit, outcome, category, pillars, score_versions, latency fields, preds_ref, log_ref) · `streaks` |
| Integrity | `similarity`, `tiebreak_overrides`, `flags`, `comments`, `adjustments` (member, points, note) |
| Channel | `channels` (acl) · `messages` (client_msg_id, edited_at, deleted_by, history) · `mentions` · `reactions` · `read_state` · `notifications` |
| System | `audit` (batch_id, reason, before, after, prev_hash) · `jobs` (idem_key, lease_until, attempt, heartbeat) · `meta` (machine_id, schema_version, config_hash) |

## 9. Project layout — `/home/ubuntu/challenge_hub`

```
hub/            app.py config.py db.py migrations/ auth.py entrants.py groups.py api_*.py gogs.py fetch.py
                watch.py jobs.py scheduler.py images.py sandbox/(engine.py driver.py) scoring/(sn44.py coco_map.py
                parse.py window.py latency.py similarity.py bootstrap.py) gt/(store.py yolo_io.py) channel.py
                audit.py cli.py (reset-teacher, backup, restore, selftest, rollback)
sandbox_image/  Dockerfile harness.py requirements.lock
web/            Svelte 5 + Vite + TS source (components, pages, motion, stores) → builds into static/app/
static/         index.html app/ (built, hashed) themes/<name>/(theme.css theme.json) fonts/ texts/en.json
                ← edit language, fonts and themes here, no rebuild needed
student_kit/  bundle/(linux/ windows/)  docs/(teacher, student, validator guides, it-request-gogs.md,
                offline-install.md, edge-cases.md = Appendix A–C)  tests/(unit, api, e2e, escape, fault, ui)
```

We reuse patterns from `/home/ubuntu/task/CBVR_project/web`: setup code, approvals, throttling, decoder
helper process, online backup, single-instance lock, service scripts, `texts/` and `themes/`, HTTPS
drop-in. We also reuse lessons from `/home/ubuntu/LocalCloud/decisions/`.

## 10. Milestones (each ends with passing tests, UI screenshots and a short demo to you)

- **M0, walking skeleton from the USB bundle.**
  - Build the bundle. On a clean offline Linux, install and score one sample miner.
  - `selftest.bat` for your school PC.
  - Verify Gogs facts on a dev Gogs 0.14.4: `master` default, the `empty`/`fork`/`mirror` fields, org
    collaborators, shallow fetch.
- **M0.5, design preview.** A clickable SAMPLE preview of the key screens in every theme, as screenshots
  plus a private page. You approve it, and the tokens are frozen (§6d).
- **M1, core.** Accounts, sessions, roles, Gogs verification, security headers, texts/themes/fonts, the
  app shell (header, tabs, chat panel, phone bar), the per-user theme picker.
- **M2, GT first.** Normalization, YOLO import, labeling tool, pre-labels, validator inbox, pools,
  clusters, freezes.
- **M3, fetch + sandbox.** dulwich snapshot, file checks, harness and driver, **escape suite**,
  preflight, load test.
- **M4, scoring + eval cycles.**
  - presets, parsing, outcome classes, latency and streaks, window, scheduler, final eval
  - control panel, My evals with the gallery, SN44 board, tie-break
- **M5, groups.** Entry modes, teacher/auto/CSV/proposal formation, leaders, org verification, group
  channel, adjustments, per-member export.
- **M6, validators + integrity.** Audit re-run, flags, comments, repo watch, baselines, ban/invalidate.
- **M7, channel + audit.** Discord-lite, announcement composer, notifications, audit log with revert.
- **M8, ship.**
  - backup/restore/nightly, upgrade/rollback, retention, diagnostics
  - student kit, guides, IT request, final bundle
- **M9, review.** Independent security, UX and correctness reviews, then a full class simulation that
  replays every Appendix A case.

## 11. Ask school IT (`docs/it-request-gogs.md`)

1. Gogs **≥ 0.14.4** (CVSS 10 RCE in ≤ 0.14.2).
2. Create the normal user `challenge-bot`. The teacher makes its token.
3. **Group mode:**
   - keep `DISABLE_REGULAR_ORG_CREATION = false` (safe on ≥ 0.14.3), or create the orgs from the hub's
     export
   - allow the bot as a collaborator on org repos
4. Confirm:
   - git over HTTP is on
   - every student has an account
   - the repo creation limit is ≥ 2
   - port 3000
   - any proxy allows pushes ≥ 100 MB
5. No webhooks are needed.

## 12. Verification

- **Every case in Appendix A has a test.** Its ID is in the test name (e.g. `test_C08_day_boundary`).
  CI-style run: `pytest -k` per area.
  - unit: math and parsing, with **pycocotools parity** and SN44-formula fixtures
  - api: on a temp DB, including the **IDOR matrix** (student A against every endpoint for B)
  - e2e: against a dev Gogs 0.14.4 with fake students and groups. Miners: good, slow, crash, wrong ids,
    copied (copier commits first), baseline, empty output.
  - escape suite: network, files, labels, token, fork/memory/CPU bombs, pre-reading, print/error
    exfiltration, `.pyc` swap, symlink, `.so`, huge repo, ONNX external data
  - fault: kill -9 mid-eval, disk full, clock jumps, engine down, Gogs down
  - ui: Playwright at 1280 and 390, dark and light; 0 JS errors; no sideways scroll; numbers recomputed
    from the DB
- **Fake clock.** Every lifecycle and scheduler case (L-xx) runs on a fake clock.
- **Offline.** Bundle install with networking disabled, plus selftest. A clean-host drill on a spare PC or
  a VM (the VPS has no KVM).
- **Windows.** You run `selftest.bat` on the school PC; it prints a PASS/FAIL report.

## 13. Deferred to v2

- Git LFS
- ONNX weight fingerprints
- "× baseline" latency limits
- Validators labeling inside the tool
- Channel threads, DMs and attachments
- Keypoint and segmentation tasks
- Old browsers without ES modules

---

# Appendix A — Edge-case catalogue (each row = one rule + one test)

**Outcome legend:**
- **RED**: own fault, score 0, counts in the window.
- **GREY**: not counted. Left out of the window, minimum evals and tie-break; the streak is untouched.
- **LAT**: latency fail. The score is kept and the dot goes up by 1.

**Test types:** U unit · A api · E e2e · S sandbox · F fault · X install drill · W Windows selftest ·
UI Playwright.

## P — Accounts
| ID | Case | Rule | Test |
|---|---|---|---|
| P-01 | First start | The setup code from the console or `data/SETUP_CODE.txt` creates the first teacher, then the code is deleted. Any later setup gets 409. | A (2 parallel → 1 teacher) |
| P-02 | Wrong setup code | 403. After 10 tries in 15 min: 429. | A |
| P-03 | Extra teachers | Created only by a teacher (re-entering their password) or the CLI. A sign-up asking for the teacher role is saved as student. | A |
| P-04 | Last teacher | Cannot be demoted, disabled or removed, and cannot do it to themself. | A |
| P-05 | Teacher forgets password | Another teacher resets it, or `cli.py reset-teacher` prints a temporary password, sets must-change and ends all sessions. | U |
| P-06 | Student forgets password | Teacher reset: a 12-character temporary password shown once, must-change, sessions ended, audited. | A |
| P-07 | Password rules | 8–200 characters, NFC, never trimmed. Not common, and must not contain the username or nickname. | U |
| P-08 | Login name | ASCII, 3–32 characters, unique ignoring case. Pre-filled with the Gogs name. | U |
| P-09 | Real name | 1–60 characters, any script. Control, bidi and zero-width characters are rejected. | U |
| P-10 | Nickname | 2–20 characters, unique after NFKC plus a confusable check. No `@`, `#`, spaces or emoji. Reserved names are blocked. | U |
| P-11 | Glyphs missing from the bundled fonts | Nickname scripts are limited to those the installed fonts cover. Latin is bundled; the teacher can add a font to allow more scripts. | U |
| P-12 | Year and class | Picked from teacher lists. Stored as a cohort, so moving up a grade needs no edits. | A |
| P-13 | Avatar type | PNG, JPEG, WebP or GIF; ≤ 5 MB and 25 MP; type from magic bytes. SVG, HEIC and TIFF are refused. | U |
| P-14 | Avatar processing | EXIF rotation applied, converted to sRGB, first frame only, 256² WebP, metadata stripped, random file name. | U |
| P-15 | No avatar, or a rude one | Initials are used. A teacher reset of an avatar is audited and the student notified. | A |
| P-16 | Duplicate sign-up | The Gogs user is already on an account: refused. Teacher sees a "possible duplicate" chip. | A |
| P-17 | Sign-up spam or closed | Rate limit; at most 200 pending. "Sign-up is closed." | A |
| P-18 | Pending user | Limited session (status, edit, verify, logout). Everything else: 403. | A |
| P-19 | Rejected | A reason is shown. The student can edit and re-apply up to 3 times. | A |
| P-20 | Stale pending or rejected | Deleted after 30 days; the nickname is freed. | U |
| P-21 | Disabled | Sessions killed. Skipped in evals (grey "disabled"). Hidden from the student board. | E |
| P-22 | Sessions | Only the hash is stored. 2 h idle timeout, or 14 days with "Remember me" (default off). Several devices allowed. "Sign out other devices." | A |
| P-23 | Role changes while signed in | The user row is read on every request. The UI reloads on 403. | E |
| P-24 | Student → validator | Teacher only. Not while the student has an Open or Paused entry. Past entries keep their role. | A |
| P-25 | Validator → student | Cannot join challenges they had validator access to. | A |
| P-26 | Demote a teacher | Password re-entry, audited. P-04 still applies. | A |
| P-27 | Remove a user | Anonymized as "Removed user #id": history kept, login blocked, open entries withdrawn first. | A |
| P-28 | Removed user in finalized results | Frozen under the anonymous name. Teacher is asked to export CSV first. | A |
| P-29 | Self-edit | Nickname once per 7 days, avatar and password. Other fields: teacher or re-verify. | A |

## G — Gogs ownership & repos
| ID | Case | Rule | Test |
|---|---|---|---|
| G-01 | URL formats | Bare name, http(s), port, `.git`, `/src/…`, trailing slashes and spaces all accepted. The host must be the configured host or an alias. | U |
| G-02 | Letter case | Resolved through the API; the canonical name and numeric uid are stored. | U |
| G-03 | User not found | "No Gogs user 'x'." | E |
| G-04 | Org entered in individual mode | "That is an organization. Enter your own account." | E |
| G-05 | uid linked to another account | Refused. The teacher can unlink. | A |
| G-06 | Code format | `CHUB-XXXX-XXXX`, tied to (hub entity, Gogs id), valid 7 days, a new code cancels the old one. Case, whitespace, BOM and CRLF are ignored. | U |
| G-07 | Wrong or replaced code | The message shows the current code. | E |
| G-08 | Expired code | A new code is issued. | U |
| G-09 | `.verify` in the wrong place | The message names the branch and path checked, and lists near misses (`verify`, `.verify.txt`, a subfolder, another branch). | E |
| G-10 | 404 | "Wrong name, deleted, or private without challenge-bot as Read." | E |
| G-11 | Code placed by a collaborator | Individual mode: repo owner id must equal the claimed uid. | E |
| G-12 | Verify spam | 1 check per 10 s and 30 per hour. | A |
| G-13 | Rename | Ids are compared. A new name is accepted only if the id matches. | E |
| G-14 | Account deleted and name re-used | uid mismatch: link broken, commits blocked, teacher alert. Snapshots are not affected. | E |
| G-15 | Repo transferred | Owner id changed: blocked. | E |
| G-16 | Repo deleted or recreated | Deleted: commits blocked, the snapshot keeps running. Recreated: new id, "Re-link?". first-seen stays with the old id. | E |
| G-17 | Empty repo | "Push miner.py and an .onnx first." | E |
| G-18 | Default branch | The repo's `default_branch` is used (Gogs uses `master`). Branches are listed with their heads. | E |
| G-19 | Fork or mirror | Fork: allowed, with a teacher flag. Mirror: rejected. | E |
| G-20 | Wrong owner type | Individual mode needs a user repo. Group mode needs an org repo, unless "allow leader repo" is on. | E |
| G-21 | Visibility at commit | Private mode with a public repo: warning. Public mode with a private repo: blocked. | E |
| G-22 | Visibility flips mid-challenge | Detected by the poll. Teacher flag. In public mode a private repo blocks commits; the snapshot keeps running. | E |
| G-23 | Bot removed as collaborator | "No access". Commits blocked. The snapshot keeps running. | E |
| G-24 | Gogs down or slow | Connect 3 s, read 20 s. One retry, then back off from 1 to 15 min. Banner: "Gogs unreachable — commits paused, evals continue". | U |
| G-25 | Token rejected (401) | All Gogs jobs stop, with a teacher banner. | U |
| G-26 | Bot disabled, or git over HTTP off | Banner. Selftest checks both. | U |
| G-27 | Token secrecy | Stored 0600. The UI shows only "…ab12". Never in URLs or logs. Errors are redacted. | U |
| G-28 | API load | One branches call per repo every 5 min, with jitter, at most 4 at once. Fetch only on change. | E |
| G-29 | Huge history | Shallow fetch, aborted at 3× the cap. | U |
| G-30 | Proxy returns 413 on push | Student guide, teacher zip upload, IT request. | doc |
| G-31 | Gogs reinstalled and ids reset | If more than 20% of ids mismatch, nobody is auto-blocked. A "Re-link all" wizard appears instead. | U |
| G-32 | Git dates | Shown only, never used. | U |
| G-33 | Gogs host or IP changes | Base URL plus aliases in settings. All links are re-checked. | A |

## C — Commit flow
| ID | Case | Rule | Test |
|---|---|---|---|
| C-01 | Preconditions | Allowed only if: right role (student, or the leader in group mode), active, enrolled, not banned, verified, and Open (or Paused with commits allowed). Each failure has its own message. | A matrix |
| C-02 | SHA input | Branch head, or ≥ 7 hex characters. An ambiguous prefix is refused. The SHA must be reachable from a branch. | U |
| C-03 | Push between preview and confirm | The SHA that was shown is used. | E |
| C-04 | Double click or two tabs | Idempotency key, plus one commit in flight per entrant. | A |
| C-05 | Same SHA as the active one | No change, not counted. | A |
| C-06 | New SHA, same files | Counted. The streak and first-seen stay (identity is the content hash). | U |
| C-07 | Roll back to an older SHA | Allowed. An old snapshot can be re-activated from history without Gogs. Counted. | E |
| C-08 | Daily limit | Counts activations per local date in the site time zone, with a countdown to the reset. Failed commits, no-ops and teacher uploads are not counted. | U (23:59:59 vs 00:00) |
| C-09 | Failure spam | 60 s cooldown after a failure, at most 20 failures per day. | A |
| C-10 | Commit during an eval | The eval roster is frozen at its start: "Active from Eval #32". | E |
| C-11 | Commit job running when an eval starts | The previous active model is used. | E |
| C-12 | Commit while paused | Per the teacher setting. | A |
| C-13 | Draft, Ended or Finalized | Refused with the state and time. | A |
| C-14 | Commit just before the end | Request time (UTC) decides. The final waits up to 2 min for the fetch. | E (fake clock) |
| C-15 | Re-open after an early stop | Commits allowed again. The early final is superseded. | E |
| C-16 | Ban during a commit | The job is cancelled and the active commit withdrawn. | A |
| C-17 | Owner changes during the fetch | Owner id checked before and after; a mismatch aborts. | E |
| C-18 | miner.py missing or misnamed | The message shows what was found. | U |
| C-19 | No .onnx | "Add at least one .onnx." | U |
| C-20 | Other .py files | "All code must be in miner.py (found utils.py)." | U |
| C-21 | Banned extension, `__pycache__`, ONNX external data | Path named; "export the weights inside one .onnx". | U |
| C-22 | Extension-less files | Known dotfiles, LICENSE and README are ignored. Others are rejected. A repo made with Gogs "Initialize" passes. | U |
| C-23 | Symlink or submodule | Rejected, with the path. | U |
| C-24 | LFS | "Git LFS isn't supported — push the real file." | U |
| C-25 | Size and shape | 50 MB per file and in total, ≤ 200 files, depth ≤ 4, path ≤ 200 bytes. | U |
| C-26 | Bad names | `.git`, `..`, `\`, control characters, `<>:"\|?*`, CON/aux, trailing dot or space, non-UTF-8, and case or NFC clashes are rejected. | U |
| C-27 | Empty files | Empty miner.py or .onnx: error. Empty README: fine. | U |
| C-28 | Encoding | UTF-8 (BOM and CRLF fine), ≤ 256 KB. | U |
| C-29 | Syntax error | Line number shown. RecursionError and MemoryError are caught. | U |
| C-30 | Wrong contract | Warning from the static check; the load test decides. | U |
| C-31 | Missing package | "import_error: ultralytics isn't available — use onnxruntime". | E |
| C-32 | Bidi or invisible characters | Shown visibly in the validator code view. | U |
| C-33 | Load test | init + 2 sample images. On failure: rejected, not counted, active model unchanged. | E |
| C-34 | Fetch fails half-way | Temp folder, hash check, one final transaction. "Try again." Not counted. | U |
| C-35 | Missed polls, or Gogs down | first-seen = the poll that first saw it. Gaps are logged. A same-poll tie goes to the teacher. | U |
| C-36 | Several pushes between polls, other branches | Every new commit (old..new) on **all** branches is walked and its blobs recorded. | U |
| C-37 | Force-push | first-seen rows are kept. SHAs that disappear are marked "gone". | U |
| C-38 | SHA first seen in another entrant's repo | Allowed, with a teacher flag. | E |
| C-39 | Teacher zip upload | Reason required. Zip checks: zip-slip, symlinks, bomb, single top folder stripped, `__MACOSX` ignored. Then the same file checks. Source `teacher_upload`, not counted, first-seen = upload time, entrant notified. | U |
| C-40 | Invalidate a commit | Reason required. The model becomes inactive. Its evals are flagged, and the teacher chooses "0" or "exclude". | A |
| C-41 | Active model invariant | At most 1 active commit per entrant (partial unique index). Roster frozen per eval. The final uses the model active at the end. | U |

## E — Enrollment & multiple challenges
| ID | Case | Rule | Test |
|---|---|---|---|
| E-01 | Join | A Join button that shows the rules. Needs active + verified + matching filter + joining open. | A |
| E-02 | Filter mismatch | "This challenge is for Year …, class …". | A |
| E-03 | Joining closed | Refused. The teacher can add by hand. | A |
| E-04 | Late join | Allowed. Banner: "N evals left; K needed". | E |
| E-05 | Filter changed after students joined | Members stay. The teacher sees who no longer matches. | A |
| E-06 | Leave | Before the first commit only; after that, the teacher. | A |
| E-07 | Several challenges | Repo link, limits, active model and ban are all per challenge. | A |
| E-08 | Repo name changed mid-challenge | Links are kept by id. The new name applies only to new joiners. | A |
| E-09 | Validator commits | 403, and the button is hidden. | A |
| E-10 | Teacher test entry | Never ranked, hidden from students, ignored for first-seen. | A |
| E-11 | Ban | Per challenge. Hidden from students; the teacher sees "banned". | A |

## GR — Group mode (new)
| ID | Case | Rule | Test |
|---|---|---|---|
| GR-01 | Change the entry mode after open | Forbidden. "Duplicate the challenge to change the mode." | A |
| GR-02 | Student in two groups in one challenge | Forbidden (unique index). Invites to someone already in a group are refused. | A |
| GR-03 | Group size outside min/max | Cannot be approved or opened. A group that drops below the minimum mid-challenge shows a teacher warning; it is not auto-removed. | A |
| GR-04 | Group-mode challenge opens with ungrouped students | Listed for the teacher. They cannot commit: "Ask the teacher to place you in a group." | A |
| GR-05 | Auto-balance | Seeded and repeatable. Balances size, class and year. A preview comes before saving. Existing groups are locked unless "rebuild". | U |
| GR-06 | CSV import | Columns group, login and leader. Unknown login, duplicate member or no leader → row error report, all-or-nothing. | U |
| GR-07 | Student proposal | Proposer becomes leader. Invites expire in 7 days. Pending until the teacher approves, and only if proposals are on. | A |
| GR-08 | Proposal rejected | A reason is shown. Members return to ungrouped. | A |
| GR-09 | Group name and avatar | Same rules as nicknames and avatars (P-10, P-13). Unique within the challenge. | U |
| GR-10 | Leader hands over | Only to a current member. The teacher is notified. Audited. | A |
| GR-11 | Leader leaves, is removed or disabled | Commits blocked until the teacher picks a new leader. Members are notified. The active model keeps running. | E |
| GR-12 | Member presses Commit | 403 "Only the group leader can commit." The button shows the leader's name. | A |
| GR-13 | Member moved to another group mid-challenge | Teacher only, audited. Membership periods are kept. Past results stay with the old group. The export shows both periods. | A |
| GR-14 | Last member leaves | The group is frozen: no evals, hidden from the board, history kept. | E |
| GR-15 | Two groups merge or split mid-challenge | Not supported. The teacher creates a new group (history separate), and both old groups are frozen. | A |
| GR-16 | Org not found, or a user entered as the org | "That is a user account. Enter the group's organization." | E |
| GR-17 | Org verification | `.verify` in the org repo on the default branch; the repo owner id must equal the org id. | E |
| GR-18 | Org renamed, deleted or recreated | By id, as G-13…G-16. | E |
| GR-19 | Org already linked to another group in the same challenge | Refused. Other challenges are allowed. | A |
| GR-20 | Org has members who are not in the hub group (public memberships only) | Info chip for the teacher. No block. | E |
| GR-21 | Org creation disabled by IT | Banner with the IT request export. Optional "leader repo" fallback, with a teacher toggle and an audit entry. | E |
| GR-22 | Private mode on an org repo | challenge-bot as Read collaborator or a read team, with access checked. Error messages explain both ways. | E |
| GR-23 | Shared daily commit limit | Counted per group. | U |
| GR-24 | Group channel | Created at approval. Members and teacher; validators by setting. Moved members lose access, and their messages stay. | A |
| GR-25 | Per-member adjustment | Teacher only, in final review. Range −100..+100 points, a note is required. Audited. Shown only to that member and the teacher. | A |
| GR-26 | Member in a group and also a validator | Forbidden (validators cannot enter). | A |
| GR-27 | Grade export | Group, members with join/leave periods, group final, adjustment and final grade. UTF-8 BOM, formula-injection safe. | U |
| GR-28 | Copying between groups | Same tie-break rules, with the group as the entrant. | E |
| GR-29 | Student in a group in challenge A and individual in challenge B | Allowed. Everything is per challenge. | A |
| GR-30 | Group IDOR | Members, teacher and validators see group data. Others get 404. Leader-only actions are checked on the server. | A |

## S — Web security
| ID | Case | Rule | Test |
|---|---|---|---|
| S-01 | Brute force | 5 per 15 min per account+IP and 50 per account. Unknown users take the same time. | A |
| S-02 | Windows portproxy gives one IP for everyone | Detected by selftest. Per-account limits only. | W |
| S-03 | CSRF | Header `X-CHUB: 1` on every non-GET. SameSite=Lax. No GET changes state. | A |
| S-04 | Session fixation | New token at login, password change and role change. Cookie only. | A |
| S-05 | IDOR | Every read is checked; a denied read returns **404**. Full matrix: own and others' evals, finals before finalize, code, flags, group data. | A |
| S-06 | Image addressing | Per-eval tokens. Final images are never addressable by students. | A |
| S-07 | Role escalation | role, status and gogs_uid can never be written by users. | A |
| S-08 | Mass assignment | Field allow-lists; unknown keys get 400. | A |
| S-09 | File serving | Hashed names, fixed Content-Type, nosniff, downloads as attachments, no user-supplied paths. | A |
| S-10 | User-controlled text | Escaped everywhere. Commit messages cut at 200 characters. | E |
| S-11 | Clickjacking | `X-Frame-Options: DENY`, CSP `frame-ancestors 'none'`. | A |
| S-12 | DNS rebinding | Host header allow-list. | A |
| S-13 | Sensitive teacher actions | Password re-entry. | A |
| S-14 | HTTP on the LAN | Documented. Optional HTTPS drop-in with a cert check. | doc |

## L — Lifecycle & scheduler
| ID | Case | Rule | Test |
|---|---|---|---|
| L-01 | Open with small pools | Blocked unless: live ≥ N reviewed images, final ≥ 1 image, at least 1 class with GT, sandbox selftest passing, and groups valid in group mode. Warnings for: live < 5N, final < 150, no calibration. | U |
| L-02 | Start time in the past | Opens now. Slots at `start+kX`; missed slots are never run. | fake clock |
| L-03 | End ≤ start, or end ≤ now | Rejected. | U |
| L-04 | End before anyone can reach the minimum | Warning: "max possible evals = m". | U |
| L-05 | Edit start after open | Forbidden. The end must stay later than now + X. | A |
| L-06 | Pause during an eval | The eval finishes and counts. No new evals. | E |
| L-07 | Commits while paused | Per setting. Preflight always works. | A |
| L-08 | Resume | Next slot at resume + X; no burst. "Extend on pause" adds the paused time. | fake clock |
| L-09 | Pause or resume after end | 409. | A |
| L-10 | Stop now during an eval | End := now, commits freeze, the running eval finishes, then the final runs. | E |
| L-11 | End time reached during an eval | Same as L-10. No eval starts at or after the end. | fake clock |
| L-12 | Extend while open | New end must be later than now. The announcement opens. | A |
| L-13 | Extend after end, before finalize | Re-open. The final is marked superseded. | E |
| L-14 | Re-open after finalize | Un-finalize with typed confirmation. Ranking withdrawn. Warning: the revealed final pool is burned. | E |
| L-15 | Edit N, X or eval hours | Future only. The chart marks the change. | U |
| L-16 | Edit K, minimum or Z | Window recomputed at once. | U |
| L-17 | Edit weights, θ, β or floor | `after` recomputed from stored pillars, atomically by config version. | U |
| L-18 | Change preset | Re-score job from stored predictions. The board shows "recomputing". | U |
| L-19 | Edit latency limit or percentile | Future only. "Re-judge latency" recomputes from stored times. | U |
| L-20 | Edit cores or memory | Future only. Forces calibration, with a warning. | E |
| L-21 | Run eval now while one is running | Refused. | A |
| L-22 | Run eval now | A normal counted eval. An overlapping slot is skipped as busy. | E |
| L-23 | Skip next | Toggles one slot; logged `skipped(teacher)`. | A |
| L-24 | Eval hours | Overnight windows and weekday masks work. The countdown shows the next allowed slot. | U |
| L-25 | DST and time zones | Stored in UTC; site TZ uses tzdata. A missing local time runs at the next valid one; a repeated hour is deduplicated by slot key. | U |
| L-26 | Clock jumps forward | No catch-up. At most one eval. Banner and audit. | fake clock |
| L-27 | Clock jumps backward | Eval numbers only go up. Unique `(challenge, slot_utc)`. | fake clock |
| L-28 | Server down across the end | On boot: ended at `end_time`, then the final runs. | restart |
| L-29 | Restart mid-eval | Resume on the same images if before the deadline; otherwise GREY "server restart". | restart |
| L-30 | Power loss | WAL survives. Orphan containers (label `chub.run`) killed. Leases expire. | kill -9 |
| L-31 | Several challenges open | Shared slots, no shared cores. Priority: final > live > quick > preflight. | E |
| L-32 | No active models at a slot | `skipped(no models)`, no usage counted. | U |
| L-33 | Two teachers edit at once | Row version check; the second gets "changed, reload". | A |
| L-34 | Back to draft | Only with zero commits. | A |
| L-35 | Switch private ↔ public mid-challenge | Tie-break recomputed. Going public re-checks visibility. | E |

## I — Eval images
| ID | Case | Rule | Test |
|---|---|---|---|
| I-01 | Pool smaller than N | Uses all if ≥ max(10, N/2), and the card shows "n/N". Otherwise `skipped(pool small)` plus an alert. | U |
| I-02 | Images added | Usable from the next eval. Least-used first. | U |
| I-03 | Image removed | Past evals keep it (stored by hash, kept while referenced). | U |
| I-04 | Relabelled | Future evals only. Past evals change only on re-score. | U |
| I-05 | Label edited during a running eval | The eval uses its frozen versions. | race |
| I-06 | Image un-reviewed | Leaves the usable set. | U |
| I-07 | Live → final | Forbidden if the image was ever used or revealed. Final → live is allowed and is one-way. | A |
| I-08 | Negative images | The pool's ratio is kept, and at least 1 positive is included. | U |
| I-09 | Sample with no GT | GREY for everyone. | U |
| I-10 | Class missing from a sample | Left out of mAP ("–"). Predictions for it count as FP. | parity |
| I-11 | Duplicates | Exact copies merged. Near-duplicates never in the same eval. | U |
| I-12 | Same image in live and final | Exact copy blocked. Near-duplicate: warning with a side-by-side view. | U |
| I-13 | Deterministic re-score | Ids, order, label versions, seed, predictions and config are stored, so the result is identical. | U |
| I-14 | Seed | HMAC(secret, eval number). Stored; students cannot predict it. | U |
| I-15 | Image order | One seeded order per eval, the same for everyone. | U |
| I-16 | Usage counter | Counts only evals that end done or partial. | U |
| I-17 | Class list after open | Frozen. | A |
| I-18 | Bad GT boxes | Blocked at review. Clipped or dropped at freeze, and logged. | U |

## R — Sandbox run outcomes
| ID | Case | Rule | Test |
|---|---|---|---|
| R-01 | Engine down, create fails, image missing | GREY "server". One retry. Alert. | fault |
| R-02 | Snapshot missing or hash mismatch | GREY "server", with an alert. | U |
| R-03 | Bug in hub scoring | GREY "scoring error". Predictions kept so a re-score fixes it. | U |
| R-04 | Import or syntax error | RED "import error". Traceback shown for live evals only. | S |
| R-05 | `Miner()` raises | RED "init error". | S |
| R-06 | Init timeout | RED. If ≥ 50% of the eval timed out on init, those become GREY. | S |
| R-07 | Out of memory | RED "out of memory (X MB)". | S |
| R-08 | Crash on image k | RED "crash at image k/N". Partial boxes shown, not scored. | S |
| R-09 | Hang past the per-image timeout (3× during warm-up) | RED + LAT. | S |
| R-10 | p90 > 2× limit after 20 images | RED "too slow, stopped" + LAT. | S |
| R-11 | Wrong frame count or frame id | RED "bad output". | S |
| R-12 | Wrong types or missing keys | RED "bad output: \<path\>". | S |
| R-13 | NaN or inf | Box dropped and counted. Not RED. | U |
| R-14 | Coordinates outside the image | Clipped. Zero area after clipping: dropped. | U |
| R-15 | Swapped coordinates | Dropped. Preflight warns. | U |
| R-16 | `cls_id` 1.0 / 1.5 / string / bool / out of range | 1.0 → 1; the rest dropped as "bad class". | U |
| R-17 | conf missing / NaN / >1 / negative | Missing → 1.0 (SN44) with a preflight warning. NaN: dropped. Other finite values kept. | U |
| R-18 | Too many boxes | Top `max_boxes` by conf kept; "truncated" counted. | U |
| R-19 | Empty output | Valid and scored (FP = 100, so θ guards against it). | U |
| R-20 | Polygons, keypoints, extra keys | Ignored. | U |
| R-21 | Prints to stdout | fd1 → fd2; the protocol stays safe. | S |
| R-22 | Writes to the protocol fd | RED "protocol corrupted". | escape |
| R-23 | Huge stderr | Head and tail kept, 64 KB total, "truncated". | S |
| R-24 | Fork bomb | Pids limit, then RED. Killed at the deadline. | escape |
| R-25 | Exits early | RED "exited before image k". | S |
| R-26 | Nondeterministic output | No effect on the eval. Flagged by the audit re-run. | audit |
| R-27 | Slow first images | 3 warm-up images excluded from latency. | S |
| R-28 | Model needs a fixed input size | Any crash is RED, with the hint "inputs are any size ≤ 1920". | kit |
| R-29 | Grayscale or huge images | Never sent (normalized at upload). | U |
| R-30 | Thread oversubscription | Thread env vars match the cores; cpuset contains the damage. | perf |
| R-31 | Host busy (echo p95 > baseline + 5 ms) | Score kept. Latency "not measured" (grey dot). | load |
| R-32 | Every model fails on the same image | GREY for everyone "image problem", with an alert. | U |
| R-33 | Commit during an eval | The frozen roster is used. | race |
| R-34 | Memory leak or `/tmp` full | RED, labelled out of memory or crash. | S |

## M — Scoring math
| ID | Case | Rule | Test |
|---|---|---|---|
| M-01 | 0 GT and 0 predictions on an image | Adds nothing. | parity |
| M-02 | GT but no predictions for a class | AP = 0, included. | parity |
| M-03 | Predictions but no GT for a class | Left out of mAP. Counted as FP. | parity |
| M-04 | FP pillar | FPPI = FP ÷ images (adaptive IoU). FP = `100·max(0, 1−FPPI/10)`. | U |
| M-05 | Precision or recall undefined | 0, shown as "–" with a tooltip. | U |
| M-06 | Empty model | raw = w_FP·100. Calibration runs a built-in empty model, and θ below its score is blocked. | U |
| M-07 | θ ≥ raw | after = 0, e.g. "62.10 → 0.00". | U |
| M-08 | Floor | `after = β·max(max(raw−θ,0), floor)`, default 0. | U |
| M-09 | Weights | Must sum to 1. | U |
| M-10 | Sort ties | (−conf, image index, box index). | U |
| M-11 | Equal-IoU match | Lowest GT index wins. Adaptive IoU anchors clamped. | U |
| M-12 | COCO preset | Exact pycocotools. If every class is left out: GREY. | parity |
| M-13 | Rounding | float64 stored, 2 decimals shown. Ranks on full precision. "≈" with 4 decimals on hover. | UI |
| M-14 | θ changed mid-challenge | Recompute, including tie-break and gold borders. | U |
| M-15 | Bootstrap | B = 1000, fixed seed, hidden below 30 images. Overlapping intervals show "statistically tied". | U |
| M-16 | Latency in the score | Gate only (as SN44). | — |

## W — Window & ranking
| ID | Case | Rule | Test |
|---|---|---|---|
| W-01 | Fewer than K evals | Provisional = mean so far. Official "–" below the minimum. | U |
| W-02 | Minimum > K | Save blocked. | U |
| W-03 | Drop Z with few evals | Drop `min(Z, max(0, count−min))`. | U |
| W-04 | GREY evals | Skipped; the window reaches further back. Not counted toward the minimum. | U |
| W-05 | New commit | Window not reset (as SN44). Dotted line on the chart. | U |
| W-06 | "Last D hours" mode | Evals that started within D hours. | U |
| W-07 | Equal scores | Shared rank (1, 1, 3). Display order by first-seen. | U |
| W-08 | Banned | Hidden, runs stop, data kept. Unban restores. | E |
| W-09 | Commit invalidated | Its evals leave the window and tie-break. | E |
| W-10 | Late joiner | From the first commit. Missed evals are not zeros. | U |
| W-11 | No active model | Empty grey card, in the unranked section. | UI |
| W-12 | Latency-excluded | Official "–", "excluded: latency" chip. Provisional shown. | E |
| W-13 | Gold "top in eval" | Every tie is gold. GREY results excluded. | U |
| W-14 | Eval deleted | Removed from windows, tie-break and streaks. | U |
| W-15 | Re-score | Ranks recomputed. One notification per affected entrant. | U |
| W-16 | All zeros | Official 0.00, ranked. | U |
| W-17 | Consistency | The board is a pure function of the DB, and the UI test recomputes it. | UI |

## T — Latency streak
| ID | Case | Rule | Test |
|---|---|---|---|
| T-01 | What the streak belongs to | (entrant, content hash). New content starts at 0. Same content keeps it (no laundering). | U |
| T-02 | A pass | Clears a building streak. A settled 3 stays until new content. | U |
| T-03 | p95 = limit | Pass. | U |
| T-04 | Percentile | `sorted[ceil(0.95n)−1]` after warm-up. n < 1: not measured. | U |
| T-05 | Borderline (≤ 1.1×) | Re-time and keep the lower value. No time left: not measured. | U |
| T-06 | GREY or not measured | Neither counts nor resets. | U |
| T-07 | RED crash or bad output | Resets a building streak. Hangs and too-slow count +1. | U |
| T-08 | Preflight and quick checks | Shown, never counted. | U |
| T-09 | Pause | The streak carries on. | U |
| T-10 | Limit changed | Future only, unless re-judged. | U |
| T-11 | Machine moved | Recalibrate. Building streaks → 0. Settled exclusions stay, with a recheck prompt. | E |
| T-12 | Teacher clears an exclusion | Streak 0. Audited and announced. | A |
| T-13 | Excluded active commit | Not run in live evals. | E |
| T-14 | Dot colours | Green, white, yellow, red, red-x, grey. | UI |

## B — Tie-break
| ID | Case | Rule | Test |
|---|---|---|---|
| B-01 | Same hash | Same model at once. | U |
| B-02 | Score test | Recent 10 (≥ 8, ≥ 2 diffs → different), then historical 10 (≥ 8, ≥ 3 diffs). After-θ scores, both > 0. | U |
| B-03 | Not enough common evals | No demotion. | U |
| B-04 | Difference = threshold | Counts as within. | U |
| B-05 | Honest equal window scores | Never a tie by themselves. | U |
| B-06 | A~B, B~C, A≁C | Anchored in rank order. | U |
| B-07 | Copy of a copy | One group by hash, led by the earliest first-seen. | U |
| B-08 | Order inside a group | First-seen in that entrant's repo. Unknown sorts last. | U |
| B-09 | Same-poll first-seen | Teacher decides. No demotion meanwhile. | U |
| B-10 | Original re-commits an old model | Earliest-ever first-seen, across challenges. | U |
| B-11 | Copier presses Commit first | First-seen wins. | E |
| B-12 | Teacher-uploaded zip | first-seen = upload time. | U |
| B-13 | Baselines | Run as shadow entrants every eval. A match gets a "baseline" chip, never a copy flag. | E |
| B-14 | Overrides | Per hash pair; survive recomputes. | U |
| B-15 | Private mode | No tie-break. A same hash gives a teacher note. | E |
| B-16 | Evals compared | Only evals where both commits were active. | U |
| B-17 | Historical seed | Fixed per challenge. | U |
| B-18 | When re-checked | After every eval, re-score and θ/β change. Changed chips are notified. | U |
| B-19 | Original banned or unranked | The copy stays "same as …". | U |
| B-20 | Copy placement | Below the original with a chip, or excluded (setting). | UI |

## F — Final eval
| ID | Case | Rule | Test |
|---|---|---|---|
| F-01 | No active model | No run. "No model". | E |
| F-02 | Banned or invalidated | No run. | E |
| F-03 | Latency-excluded at the end | The final runs with its own gate. | E |
| F-04 | Below the minimum live evals | The final runs. Blend per F-10. | U |
| F-05 | Commit at 23:59:59.9 | Request before the end (UTC) + fetch ≤ 2 min. Otherwise the previous model stays. | fake clock |
| F-06 | Live eval running at the end | The final waits. | E |
| F-07 | Own fault in the final | RED 0. Before finalize: category and rounded latency only. | E |
| F-08 | Server fault in the final | 2 automatic retries, then finalize is blocked until the teacher re-runs or excludes. | fault |
| F-09 | Latency in the final | Same gate, with re-time. A fail scores 0, "too slow". | U |
| F-10 | Blend with no window score | Not eligible for the blend; shown below the line. | U |
| F-11 | Restart during the final | Resumes on the same images. Safe to repeat. | restart |
| F-12 | Final labels after end | Locked. "Re-score final" before finalize only, audited. | A |
| F-13 | Finalize pressed twice | No-op. | A |
| F-14 | Finalize with results pending | Blocked. | A |
| F-15 | Un-finalize | Ranking withdrawn. Revealed images stay revealed. | E |
| F-16 | Equal final scores | Window breaks the tie, then a shared rank. | U |
| F-17 | Copies in the final | Groups as they stood at the end time. | U |
| F-18 | Settings changed after end | Scoring settings: re-score from stored predictions. Runtime settings: nothing re-run. | U |
| F-19 | Reveal | After finalize, if the flag is on. Images marked revealed. | E |
| F-20 | Class missing from the final pool | Warning at open. Left out of the final mAP. | U |
| F-21 | No final results at all | Finalize allowed, with an empty ranking. | U |

## D — GT images & labels
| ID | Case | Rule | Test |
|---|---|---|---|
| D-01 | Corrupt, truncated or wrong extension | Format from magic bytes. Decoded in a helper process with a 20 s timeout. "File is incomplete". Nothing stored. | U |
| D-02 | Bomb, > 100 MP, > 40 MB | Refused from the header. | U |
| D-03 | Tiny or extreme aspect | < 32 px refused. 32–63 px or aspect > 8:1: warning chip. | U |
| D-04 | HEIC/AVIF | Bundled pillow-heif; otherwise "save as JPEG". | U |
| D-05 | Animated or multi-page | First frame only, with a warning. | U |
| D-06 | 16-bit, gray, palette | Scaled to 8-bit RGB. | U |
| D-07 | CMYK or ICC profile | Converted to sRGB, profile stripped. | U |
| D-08 | Alpha | Flattened onto white, with a warning. | U |
| D-09 | EXIF orientation 2–8 | Transposed once at ingest. | U (8 fixtures) |
| D-10 | Imported YOLO image with EXIF | Labels assumed to match the transposed image (Ultralytics). Report with overlays and a "flip" option. | U |
| D-11 | GPS and metadata | Removed. | U |
| D-12 | Stored format | JPEG q95, sRGB, long side ≤ 1920. sha of the stored bytes. Never re-normalized later. | U |
| D-13 | Exact duplicate | Not stored twice. "Duplicate of #id". | U |
| D-14 | Near-duplicate (pHash ≤ 8) | Cluster. The whole cluster stays in one split. | A |
| D-15 | Duplicates inside one zip | Counted once. | U |
| D-16 | Zip-slip, absolute paths, symlinks | Streamed by index, never extracted by name. Bad names skipped and reported. | U |
| D-17 | Zip bomb, encrypted, CRC error | Import stops. Nothing committed. | U |
| D-18 | Folder layouts | `images↔labels` swap or a unique stem. Ambiguous → unpaired. Subsets become tags. | U |
| D-19 | OS junk (`__MACOSX`, `._*`, `Thumbs.db`) | Ignored. | U |
| D-20 | Odd encodings and case | UTF-8 flag, else cp437, else cp949. Stems matched ignoring case. | U |
| D-21 | Orphan labels | Reported and skipped. | U |
| D-22 | No label file vs empty file | No file = unlabeled. Empty file = negative. | U |
| D-23 | Bad class id | Line dropped. Image goes to needs-review. | U |
| D-24 | Segmentation line | Converted to its bounding box, with a warning. | U |
| D-25 | 6 or other column counts | 6: conf dropped. Others rejected. | U |
| D-26 | Values outside [0,1], NaN | Clipped within 0.01. Otherwise rejected. | U |
| D-27 | Zero-size or < 2 px box | Rejected. | U |
| D-28 | CRLF, BOM, tabs, `1e-3` | Accepted. | U |
| D-29 | `data.yaml` names differ | Mapping screen by name before commit. | A |
| D-30 | Restart mid-import | Job keyed by zip sha; ingested images skipped. | F |
| D-31 | Huge upload | Streamed to disk, 2 GB cap, progress bar, tmp cleanup. | A |
| D-32 | Export | Teacher only. Choose split and version. Final export audited. | A |
| D-33 | Delete an image used in evals | Retired: kept while referenced. Purged only when unreferenced. | A |
| D-34 | Pool moves | Ever used or revealed → never final. Final → live is one-way. Final locks at the end. | A |
| D-35 | Pool below minimum | Warning; reduced N logged. | A |
| D-36 | Two teachers on one image | Soft lock plus 409 diff dialog. | UI |
| D-37 | Undo after save | Session undo. Revert creates a new version. | A |
| D-38 | Unsaved work, expiry, tab close | localStorage draft, beforeunload prompt, re-login keeps the draft. | UI |
| D-39 | Label fix mid-challenge | Latest reviewed version used. Past evals keep theirs. | A |
| D-40 | Final label fix after end | Only with "unfreeze" (audited). Re-score from stored predictions. | A |
| D-41 | Pre-label job fails | Nothing written. Category plus Retry. | S |
| D-42 | Pre-labels | v0 "model". Never counts as reviewed until a person saves it. | A |
| D-43 | Box out of bounds | Partly outside: clipped with a warning. Fully outside: dropped. | U |
| D-44 | Duplicate or tiny box | QA warning. | U |
| D-45 | Class rename, reorder, delete | Stable keys. Delete blocked while the class is in use. | A |
| D-46 | Image reused in a challenge with other classes | Class map per challenge. Unmapped boxes ignored with a warning. | A |
| D-47 | Leak through ids or filenames | Opaque per-eval refs. Hidden images return 404. | A |
| D-48 | Storage growth | Dashboard. Warning at 80% disk. | A |

## V — Validator contributions
| ID | Case | Rule | Test |
|---|---|---|---|
| V-01 | Limits | 200 per day, 40 MB per file, 1000 pending. Over the limit: 429 with the reset time. | A |
| V-02 | Provenance | Contributor, time, original name and sha, note, consent tick. Immutable. | A |
| V-03 | Labels | Same parser as D-16…D-29. Errors reported back. | U |
| V-04 | Accept, reject, edit | Reject needs a reason. A teacher edit creates a new version and keeps the original. Contributor notified. | A |
| V-05 | Duplicate of an existing image | Merged. The contributor sees only "received" (no pool hints). | A |
| V-06 | What the validator sees afterwards | Accepted or rejected only; never the pool. | A |
| V-07 | Validator removed or demoted | Accepted images stay. Access ends at once. | A |
| V-08 | Contributor later competes | Their images are auto-excluded from that challenge. | A |
| V-09 | Split limits | Live or sample only. Final needs an audited teacher override. | A |
| V-10 | Challenge the validator can't see | Global inbox only. | A |
| V-11 | Privacy problem | Quarantine. Purged after 30 days. | A |
| V-12 | Notifications | Teacher: coalesced hourly. Contributor: per batch. | A |
| V-13 | Retry or double click | Idempotent by (contributor, sha). | A |
| V-14 | Withdraw | While pending only. | A |

## H — Channel & notifications
| ID | Case | Rule | Test |
|---|---|---|---|
| H-01 | XSS | Raw text stored. Client escapes, then a mini-markdown subset. No HTML. CSP. | U, UI |
| H-02 | Links | http(s) and relative only. `rel=noopener noreferrer`. The real host is shown. | U |
| H-03 | Unicode tricks | Bidi and zero-width characters stripped. NFC. | U |
| H-04 | Huge message | 4000 characters max. Over 60 lines collapses. | A |
| H-05 | Flood | 5 per 10 s and 20 per minute. Identical repeat within 60 s refused. Optional slow mode. | A |
| H-06 | @everyone, @students, @validators | Teacher only. Otherwise plain text. | A |
| H-07 | Mention scope | At most 20 users. Only readers of the channel are notified. | A |
| H-08 | Disabled or removed user mentioned | No notification. "(inactive)". | A |
| H-09 | Edit | Author, within 15 min. "edited" mark; history visible to the teacher. | A |
| H-10 | Delete | Author: tombstone. Teacher: "removed by teacher", content kept in the audit. | A |
| H-11 | Reply to a deleted message | "Original deleted" stub. | UI |
| H-12 | Pins and archive | Teacher pins, max 50. Archived channels are frozen. | A |
| H-13 | Reactions | 8 SVG reactions, unique per user. 30 toggles per minute. | A |
| H-14 | Read state across many tabs | Server keeps `max(last_read)`. Marked read only when visible and at the bottom. | UI |
| H-15 | Polling load | One `/api/poll` with 304 when idle. One leader tab per browser. Server-set interval (3 s, 30 s, up to 60 s) with jitter. | F |
| H-16 | Ordering | By DB id, never by clock. | F |
| H-17 | Double send | `client_msg_id` makes it idempotent. | A |
| H-18 | Glyphs offline | Bundled Latin fonts, plus any script fonts the teacher adds, then OS fonts. Reactions are SVG. | UI |
| H-19 | Announcement composer | Readable diff. Cancel = no post, but the audit row stays. Draft kept if posting fails. | UI |
| H-20 | Leaks through the composer | Final pool, ban reasons and similar are left out of the diff. | A |
| H-21 | Several saves before posting | One combined diff. | A |
| H-22 | Pause, stop, extend, finalize | Automatic system message plus notification. | A |
| H-23 | Channel lifecycle | Created at Draft. Students added at Open. Read-only at Finalized. Never deleted. | A |
| H-24 | Removed from a challenge | Read access lost. Their messages stay. | A |
| H-25 | Moderation | Mute (10 min, 1 h, 1 day, until lifted), channel lock. Audited. | A |
| H-26 | Notifications | Coalesced, 200 kept. Final-eval notices carry no score before finalize. | A |
| H-27 | History | Paged by id. Jump to a pinned or replied message. | UI |

## A — Settings audit
| ID | Case | Rule | Test |
|---|---|---|---|
| A-01 | Every write | Actor, role, IP, UTC time, object, before/after, request id. The scheduler logs as "system". | A |
| A-02 | Bulk change | One batch id, one grouped diff. | A |
| A-03 | Revert | Only if no later change touched the same keys; otherwise a conflict list. The revert is audited. | A |
| A-04 | Destructive actions | Reason plus typing the challenge slug. Soft delete where possible. | UI |
| A-05 | Re-score | Old versions kept, so they can be restored. | A |
| A-06 | Irreversible actions | Marked "cannot be reverted". | A |
| A-07 | Sensitive reads | Final pool views, exports, backups and diagnostics are logged. | A |
| A-08 | Tampering | Append-only with a `prev_hash` chain, checked by diagnostics. | U |
| A-09 | `config.toml` edited by hand | Diffed at start and logged. | A |
| A-10 | System events | Clock jumps, restarts, upgrades and restores. | F |
| A-11 | Export | CSV and JSON. | A |
| A-12 | Retention | Kept forever. | A |
| A-13 | Account events | Approve, role change, reset, disable, failed sign-in bursts. | A |

## O — Operations
| ID | Case | Rule | Test |
|---|---|---|---|
| O-01 | Damaged USB copy | SHA256 manifest names the bad file. | X |
| O-02 | ARM CPU | Stops: "needs x86-64". | X |
| O-03 | No admin | Says admin is needed once. Nothing is partly installed. | X |
| O-04 | Windows: virtualization off, WSL blocked by GPO, Server 2019, S mode, VM without nested virtualization | selftest FAIL with the exact cause; suggests a Linux PC or Linux USB. | W |
| O-05 | WSL install needs a reboot | Resumes after the reboot. | X |
| O-06 | Existing `.wslconfig` | Never overwritten. Warns if its memory is too low. | X |
| O-07 | Existing Docker | Own socket and data-root, so no conflict. | X |
| O-08 | cgroup v1, or limits not enforced | selftest probes memory, pids, cpuset and network, and fails closed. | S |
| O-09 | AppArmor/SELinux | Detected, crun fallback. Never disabled. | X |
| O-10 | Data on a share, FAT, or `/mnt/c` | Refused. Backups only go there. | X |
| O-11 | Low disk | < 20 GB refused, < 50 GB warning. | X |
| O-12 | Port in use | Names the process. Default port 8090. | X |
| O-13 | Path with spaces or non-ASCII | Fixed install paths. | X |
| O-14 | Installer run twice | Repair or upgrade. Data untouched. | X |
| O-15 | Antivirus | Start-up timing check plus an exclusions guide. | X |
| O-16 | Clock wrong at install | Stops; set the time first. | X |
| O-17 | Proxy environment variables | Ignored for Gogs (LAN). | A |
| O-18 | Service start order | Engine first. If the engine is down, the hub starts with a "Sandbox down" banner and evals are skipped (never zeros). | F |
| O-19 | Config error | Exit code 3, no restart loop. | F |
| O-20 | Two hubs on one data folder | Lock file; the second exits. | F |
| O-21 | WSL distro stopped | Boot task plus keep-alive. Missed evals are not back-filled. | X |
| O-22 | Reboot during an eval | Lease recovery: resume or GREY. | F |
| O-23 | Power loss during a write | FULL sync. tmp → fsync → rename. `quick_check` at start. | F |
| O-24 | Sleep, WSL clock drift | Never-sleep on AC. Monotonic gap logged. | F |
| O-25 | Out of memory | Hub protected, containers killed first. | S |
| O-26 | LAN IP change | Bind 0.0.0.0. IPs listed. Portproxy refreshed. DHCP reservation advised. | X |
| O-27 | Hostname access | Shown as a second URL. | X |
| O-28 | Firewall | Local-subnet rule, added with consent. | X |
| O-29 | Bad HTTPS certificate | Checked before applying. Exit 3 with a message. `chub https off`. Expiry warning. | F |
| O-30 | Gogs unreachable from the hub only | Banner. Commit and verify disabled. Watch gap recorded. Zip upload still works. | F |
| O-31 | Token invalid | Banner. | F |
| O-32 | Old browsers | Chrome/Edge 90+, Firefox ESR 115+, Safari 15+. Others get a static "unsupported" page. | UI |
| O-33 | Projector 1024×768, 150% zoom | No sideways scroll. | UI |
| O-34 | Whole class behind one NAT | Per-account throttling. | A |
| O-35 | Disk full | < 5 GB: uploads and evals stop. < 1 GB: read-only. SQLITE_FULL → 507. | F |
| O-36 | Engine data-root full | Health check, prune, orphan cleanup. | F |
| O-37 | SQLite locked | 30 s busy timeout. No write transaction spans a sandbox run. 503 with Retry-After. | F |
| O-38 | SQLite corrupt | Won't start. Bad file moved aside. `chub restore --latest`. | F |
| O-39 | Backup while running | Online backup, then referenced files and config, plus a manifest and integrity check. | F |
| O-40 | Nightly backup target missing | Banner and retry. 7 daily + 4 weekly. Warning if on the same disk. | F |
| O-41 | Backup holds the token and hidden GT | Teacher only, audited. Optional passphrase. | A |
| O-42 | Restore on another machine | New machine_id → calibrate before evals. Sessions reset. | X |
| O-43 | Backup from a newer version | Refused. Older versions are migrated. | A |
| O-44 | Upgrade from USB | Not during an eval or the final. Backup first. Transactional migrations. Running challenges keep their sandbox image. `chub rollback`. | X |
| O-45 | Old JS in the browser | Versioned assets. A version mismatch reloads the page. | UI |
| O-46 | Logs | 5 × 5 MB rotation. Run logs 64 KB. | U |
| O-47 | Retention | Predictions 180 days after finalize. Rejected inbox 30 days. Audit and summaries forever. | A |
| O-48 | Time zone | Site TZ (default from the OS). Label shown. DST-safe. | U |
| O-49 | Clock jump past the end | Pause and ask the teacher. | F |
| O-50 | CSV export | UTF-8 BOM, CRLF, formula-injection guard. | U |
| O-51 | Text keys missing | Shipped defaults, then the humanized key. Bad JSON → defaults plus a banner. | UI |
| O-52 | Font or theme missing | System fonts and the default theme. | UI |
| O-53 | Accessibility | Keyboard labeling, focus, aria-live. TP/FP/FN shown without relying on colour. Reduced motion. AA contrast. | UI |
| O-54 | Sandbox image missing | Digest check, reload from the bundled tar, or hold evals with a banner. | S |
| O-55 | Engine crash during an eval | One retry, then GREY. | F |
| O-56 | Thermal or load drift | Recalibrate every 20 evals. Banner above 15% drift. | S |
| O-57 | Diagnostics | Zip with no secrets. | A |

# Appendix B — State machines (enforced in code; any other transition = error + audit)

- **User status:**
  - `pending → active | rejected`
  - `rejected → pending` (at most 3 times)
  - `pending/rejected → deleted` (30 days)
  - `active ⇄ disabled`
  - `active/disabled → removed` (anonymized, final)
- **User role:** student → validator (no open entries); validator → student (no challenges seen as a
  validator); → teacher (re-enter password or CLI); never the last teacher.
- **Gogs link** (user or org):
  - `unlinked → code_issued → verified`
  - `code_issued → expired → code_issued`
  - `verified ⇄ broken`
  - `→ unlinked` (teacher, or a re-link once the new link verifies)
- **Group:**
  - `proposed → pending → approved | rejected`
  - `approved → frozen` (0 members, or a merge/split)
  - leader always set while approved; commits blocked if the leader is missing
- **Challenge:**
  - Normal path: `draft → scheduled → open ⇄ paused → ending → final_running → final_review → finalized → archived`
  - Re-open: `ending/final_running/final_review → open` (final superseded); `finalized → final_review` (un-finalize)
  - Forbidden: ended → paused; finalized → open directly; back to draft once there are commits; editing
    the start after scheduled
- **Commit:**
  - Normal path: `requested → fetching → checking → load_test → active`
  - Failures: `→ rejected | fetch_failed`
  - Leaving active: `active → superseded | invalidated | withdrawn | final`
  - Rows are never edited; re-activation creates a new row.
- **Eval:**
  - A slot either becomes `skipped(reason)` or `created`. Creation is one transaction that freezes the
    images, order, labels, seed, roster and config.
  - Then `running → done | partial | not_counted(reason) | cancelled`.
  - Re-score: `done/partial → rescoring → done` (new score version). Delete: `→ deleted` (soft).
  - Unique `(challenge, slot_utc)` and `(challenge, number)`.
- **eval_result:**
  - `queued → running(lease, container, attempt) → ok | own_fail | grey`
  - `running → queued` on a server error while attempts < 2
  - excluded is a flag. Re-score adds a score row and never changes the outcome class.
- **GT image:**
  - `inbox → labeling → review → accepted → in_pool(split)`
  - `→ revealed` (monotonic) and `→ retired → purged` (only when unreferenced)
  - Final guard: not revealed, no contributor conflict, cluster not in another split, reviewed, and
    before the end time.
- **Label version:** `v0 prelabel → draft → saved vN → reviewed → frozen`. A save on a stale base gets 409
  and merges into vN+1.
- **Message:** `posted → edited → deleted/removed`, `pinned` toggle, frozen when the channel is archived.
- **Job:**
  - `queued(idem_key) → leased → running(heartbeat) → done | failed | cancelled`
  - lease expiry → kill labelled containers → re-queue (attempt < 2) or GREY.

# Appendix C — Policy defaults (all changeable later; most are teacher settings)

**Accounts and repos**
- Login name separate from the Gogs name.
- Approve before Gogs is verified, with commits blocked until verified.
- Load test before activation is on.
- Disabled entrants skipped.
- Leaving after the first commit: teacher only.
- Gogs path hidden from students in nickname mode.
- Validators see real names.
- Session 2 h idle, "Remember me" off.
- Any teacher may demote another, with password re-entry.

**Scoring**
- The window spans commits.
- A crash resets a building streak; a hang adds +1.
- About 18 common evals before a score-based tie.
- Compare after-θ scores. Anchored groups.
- Same-poll ties go to the teacher. Copies go below the original.
- Pause and stop let the running eval finish.
- Resume a restarted eval before its deadline.
- No catch-up evals.
- The final runs for latency-excluded commits.
- A server failure in the final: 2 retries, then finalize blocked.
- No window score = not eligible for the blend.
- Final ties broken by the window score.
- Drop swapped boxes. Block θ below the empty-model score.
- Same content keeps the streak.
- Latency limit changes apply to future evals only.
- Commit cutoff: request time + 2 min to fetch.
- A mass failure on one image is GREY.
- The final runs at the end time even outside eval hours.

**Data and channel**
- Revealed images are never final again.
- A teacher may review their own labels.
- Alpha flattened onto white. HEIC bundled. Segmentation lines become boxes. EXIF handled the Ultralytics
  way.
- Validator quotas 200/day. Contributors who later compete: their images are excluded.
- @everyone is teacher only. Edit within 15 min. No attachments. 8 SVG reactions.
- Messages and audit kept forever.
- Backups with optional passphrase, 7 daily + 4 weekly. Predictions kept 180 days.
- SQLite FULL sync. Missed evals not back-filled. A clock jump past the end pauses.
- Disk thresholds 5 GB / 1 GB. HTTPS optional in v1. Port 8090. Chrome/Edge 90+.

**Groups**
- Size 2–4. Proposals off by default.
- The leader can hand over. Adjustment range ±100 with a note.
- Group channel on; validators can read it.
- "Allow leader repo" fallback off.
