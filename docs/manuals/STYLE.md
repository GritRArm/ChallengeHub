# Challenge Hub manuals: writing and markup rules (read completely before writing)

All Challenge Hub documents are written in one Markdown dialect in `docs/manuals/src/<ID>.md` and built into a styled
Word file and a PDF by `docs/manuals/tools/build.sh <ID>`. These rules make documents written by different people look
and read like one set. Product name, authors and the document list live in `docs/manuals/manuals.json`.

## 1. Readers and tone

- Four kinds of readers must understand every page they need: a **teacher** (runs the hub, not an IT person), a
  **student or validator** (uses the web pages, knows Python and YOLO a little), a **developer** (will change the code;
  may be a former student), and **school IT** (installs Gogs and the hub PC).
- Plain, precise English for readers whose English is a second language: short sentences, one idea per sentence,
  active voice ("Click **Save**", "The hub writes ..."), common words. Explain an unusual word when it first appears.
- **Define every term the first time it appears** in a document (and in the glossary of that document). Use the
  terms of section 6 exactly.
- **No ambiguity.** Every procedure states: who does it (role), where (which tab / page / button / folder / command),
  the exact input, what the reader sees afterwards, and what to do if something else happens. Names of buttons,
  fields, tabs and menus in **bold** exactly as on screen; file names, commands, values and addresses in `code`.
- **Every case.** For each function cover: normal case, every alternative, every message the program can show (with
  its exact text from `static/texts/en.json` / `en.teacher.json` or the code), limits (sizes, counts, times), and the
  edges (empty, too large, wrong type, no permission, offline, interrupted, two people at once).
- **Rules are the specification.** Every behaviour rule already has an ID in `docs/edge-cases.md` (e.g. `C-08`,
  `GR-12`). When a document states a rule, it gives the ID in brackets once: "a failed commit is not counted (C-34)".
- **Never invent.** Every behaviour, number, default, message, limit, file name and API field must come from the code
  in `/home/ubuntu/challenge_hub` (read it), from `docs/edge-cases.md`, or from a real run (the demo hub, the offline
  rehearsal, the CLI). If something cannot be verified, say so plainly ("not yet run on a real Windows PC").
- Do not put any real password, token or personal e-mail into a document. Example passwords look like
  `Example-Pass-2468`; example tokens are `0123…cdef` style and say they are examples.
- Forbidden anywhere: TODO, TBD, FIXME, XXX, "???", lorem ipsum, `[FILL IN ...]`.

## 2. File layout

```
docs/manuals/
  STYLE.md  CATALOGUE.md  OUTLINES.md  manuals.json   rules, picture catalogue, chapter outlines, product facts
  src/<ID>.md                                         one source file per document
  assets/screens/<picture-id>.png                     screenshots (from CATALOGUE.md)
  assets/diagrams/<diagram-id>.png                    diagrams; their sources in assets/diagrams/src/
  build/<ID>.docx  build/<ID>.pdf                     built output; build/pages/<ID>/p-N.png = page images
  tools/                                              the toolchain (Markdown -> Word -> PDF, checks)
```

Document IDs (also the source file names) are listed in `manuals.json`. Refer to another document by its title and
ID: "see the Teacher Manual (CHUB-TCH), section *Images*".

## 3. Front matter (top of every source file)

```
---
id: CHUB-TCH
title: Teacher Manual
subtitle: Running a YOLO challenge for your class with Challenge Hub
version: 1.0
date: 2026-12-02
status: Issued for review
audience: Teachers who run the hub (no IT knowledge needed)
history:
  - 1.0 | 2026-12-02 | Challenge Hub project | First issue
---
```

The title page, document-control page, contents page, page header and footer are generated from it.

## 4. Markup

| What | Write | Result |
|---|---|---|
| Chapter | `# Installing on Linux {#sec:linux}` | numbered "3  Installing on Linux", new page |
| Section | `## ...`, `### ...` | numbered 3.1, 3.1.1 |
| Small heading | `#### ...` | bold heading, not numbered, not in the contents |
| Bold / italic / code | `**Save**`, `*note*`, `` `chub status` `` | |
| Link | `[Gogs](https://gogs.io)` | clickable |
| Reference | `@sec:linux`, `@fig:login`, `@tbl:limits` | "Section 3", "Figure 4", "Table 2" |
| Bullets | `- text` (nested: 2 spaces) | |
| Numbered steps | `1. text` (nested: 3 spaces) | |
| Tick box | `- [ ] Self-test passed` (ticked: `- [x]`) | clickable in Word |
| Note boxes | `> **Note:**`, `> **Tip:**`, `> **Warning:**`, `> **Important:**`, `> **Example:**` | coloured box |
| Code / terminal text | fenced with three back-ticks; lines at most 95 characters | grey box |
| Picture | `![Caption that says what the reader sees](../assets/screens/login.png){#fig:login width=90%}` | "Figure N: caption" |
| Table | `Table: Caption {#tbl:limits widths=20,50,30}`, a blank line, then a pipe table | numbered caption above |
| Page break | `\pagebreak` on its own line | |

Rules: heading levels never skip; every chapter starts with one or two sentences saying what it covers and who needs
it; every picture and table has a caption and a label and is referred to before it appears; desktop screenshots
`width=95%` (less for small dialogs), phone screenshots `width=6cm`, diagrams what fits. Use pictures from
CATALOGUE.md by exact file name; if you need one that is not there, list it under "missing pictures" in your result.
No raw HTML, no footnotes, no emoji.

## 5. Identifiers

| Kind | Format | Example |
|---|---|---|
| Behaviour rule (= requirement) | the rule ID of `docs/edge-cases.md` | `C-08`, `GR-12`, `H-15` |
| Capability (feature) requirement | `F-<AREA>-NN` | `F-BOARD-03` |
| Quality requirement | `Q-<CATEGORY>-NN` | `Q-PERF-02` |
| Use case | `UC-NN` | `UC-07` |
| Architecture decision | `AD-NN` | `AD-03` |
| Risk | `RK-NN` | `RK-04` |
| Known issue | `KI-NN` | `KI-02` |

Areas: `AUTH` accounts and sign-in, `GOGS` Gogs link and repos, `COMMIT`, `ENTRY` joining and groups, `CHAL` challenge
set-up and lifecycle, `IMG` image library, labels and pools, `RUN` sandbox runs, `SCORE` scoring and ranking, `BOARD`
leaderboard and TV, `FINAL`, `VAL` validators and integrity, `CHAT` channel and notifications, `ADM` admin, audit
and site settings, `OPS` install, backup, upgrade, `UI` pages, themes, phones. The SRS defines F-, Q- and UC- IDs; the
rule IDs are defined in `docs/edge-cases.md` and the SRS includes them.

## 6. Terms (use exactly these words)

| Term | Meaning |
|---|---|
| Challenge Hub, the hub | the product: the web app and its sandbox on the hub PC |
| hub PC | the computer (Linux, or Windows with WSL2) that runs the hub |
| Gogs | the school's git server where students keep their code |
| challenge-bot | the normal Gogs account the hub uses to read repos; its **token** is its key |
| teacher, student, validator | the three roles (a validator is a senior who audits and mentors) |
| challenge | one competition (like an SN44 element) |
| entrant | who competes: one student (individual mode) or one group (group mode) |
| group, leader | group mode: the team, and the one member who commits |
| miner | the entrant's `miner.py` plus `.onnx` model (the SN44 / TurboVision miner contract) |
| commit | choosing a Gogs commit (SHA) as the active model; the hub fetches, checks and test-starts it |
| sandbox | the locked container a miner runs in; the **sandbox engine** is the hub's own Docker (`chub-engine`) |
| eval | one cycle: the same N live images for every active model, every X minutes |
| final eval | one run on the hidden final pool after the end |
| pool | where an image is used: **Sample** (public), **Live** (evals), **Final** (hidden) |
| image library | the **Images** tab: all photos, folders, labels, review, sending to pools |
| reviewed | a label a person accepted; only reviewed images can go into a pool |
| score: raw / after | raw = weighted pillars (mAP, FP); after = after θ and β; the card shows `raw → after` |
| window score | mean of the last K counted evals; **official** once the minimum evals are reached, else **provisional** |
| card colours | green counted, gold best in that eval, red own fault, grey not counted |
| latency dot | the corner dot of a card: green pass, 1/2/3 fails in a row, red-x bad output, grey not measured |
| tie-break, first-seen | the SN44 copy rule; first-seen = when the hub first saw that model in a repo |
| Needs you | the teacher's Home queue |
| TV link | a read-only board link for the classroom screen |
| self-test, calibrate | `chub selftest` / `selftest.bat`; **Admin › Health › Calibrate** |
| USB folder | the offline install folder `ChallengeHub-<version>` |

## 7. Product facts (verify in the code before you use a number)

- Version from `hub/__init__.py` (`VERSION`); the documents are version 1.0.
- Runs fully offline on x86-64 Linux, and on Windows 10/11 through WSL2 (the Windows path has **not yet been run on a
  real Windows PC**; say so where it matters). Web port **8090**. First start prints a one-time setup code (also in
  `data/SETUP_CODE.txt`).
- Tested: about 1,800 automated tests, an offline install with no network card, and an offline school rehearsal
  (Gogs 0.14.4, 30 students, Chromium, Firefox and WebKit). Quote numbers from CHUB-TST only.

## 8. Building and checking your document

```
bash /home/ubuntu/challenge_hub/docs/manuals/tools/build.sh CHUB-TCH
```

It prints the checker report (must end with `OK`), the Word schema check, and writes page images
`build/pages/CHUB-TCH/p-N.png`. Look at the page images of every page with a picture, a table or a note box and fix
layout problems in the source.
