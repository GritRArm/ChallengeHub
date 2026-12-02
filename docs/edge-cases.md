# Challenge Hub — edge cases, state machines, policy defaults

Source of truth for rules. Every row ID (e.g. `C-08`) has a test whose name contains the ID (e.g. `test_C08_day_boundary`).
When a rule changes, change it here first.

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
| P-05 | Teacher forgets password | Another teacher resets it, or `chub reset-teacher <name>` (`python -m hub reset-teacher`) prints a temporary password, sets must-change and ends all sessions. | U |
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
| P-17 | Sign-up spam or closed | Rate limit: 20 sign-ups per computer address per hour (200 for the whole hub when per-address limits are off); at most 200 pending. The refusal says to wait an hour (`too_many_signups`, not the 15-minute sign-in text). When the per-address limit refuses someone, the teacher's Needs you shows it for an hour with a link to Admin › Site (a class behind one address). "Sign-up is closed." | A |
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
| P-30 | No challenge yet (fresh install) | Admin pages also work at `/admin/…` (people, classes, Gogs, site, health, audit). Challenge tabs open the challenge list; Control opens the new-challenge wizard; no TV button. Teacher Home shows First steps (Gogs, sandbox, classes, first challenge, images — a labelled zip needs the challenge's classes) with ticks from the real state; students and validators see "No challenge yet". No link may point at `/c//`. The Audit page asks for no challenge when the address has none (no failed request; "This challenge only" is hidden). | UI |
| P-31 | Gogs address typed at sign-up | The Gogs profile address a student typed when signing up is already in the "Gogs profile address" field of the pending page and of Account (also when the session arrives after the page appears). An empty field is filled once; whatever the person types is never overwritten. | UI |
| P-32 | Admin › People with nobody waiting | Opens on the **Waiting** tab when someone waits, otherwise on **Active** (an empty Waiting list hid everyone); a tab the teacher clicks stays chosen. | UI |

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
| C-10 | Commit during an eval | The eval roster is frozen at its start: a commit that becomes active during an eval joins the next eval (the running one keeps the model it started with). | E |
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
| C-34 | Fetch fails half-way | Temp folder, hash check, one final transaction. "Try again." Not counted. A snapshot folder is reused only when it holds exactly the commit's files (same stored blobs); a folder left from before a restore (commit numbers are reused) is replaced. | U |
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
| S-06 | Image addressing | Eval images are served by eval id and position under the same access rule as that eval's detail page (no file names, no image ids). Final images are never addressable by students. | A |
| S-07 | Role escalation | role, status and gogs_uid can never be written by users. | A |
| S-08 | Mass assignment | Field allow-lists; unknown keys get 400. | A |
| S-09 | File serving | Hashed names, fixed Content-Type, nosniff, downloads as attachments, no user-supplied paths. | A |
| S-10 | User-controlled text | Escaped everywhere. Commit messages cut at 200 characters. | E |
| S-11 | Clickjacking | `X-Frame-Options: DENY`, CSP `frame-ancestors 'none'`. | A |
| S-12 | DNS rebinding | Host header allow-list. | A |
| S-13 | Sensitive teacher actions | Password re-entry. | A |
| S-14 | HTTP on the LAN | Documented. Optional HTTPS drop-in with a cert check. The site works fully on plain HTTP: browser functions that need HTTPS (`crypto.randomUUID`, the clipboard API, Web Locks) are never used without a fallback. | doc, UI |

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
| L-29 | Restart mid-eval | Resume on the same images if before the deadline; otherwise GREY "server restart". Checked at start AND every 30 s while running (a fast restart happens while the dead worker's lease is still valid). | restart, F |
| L-30 | Power loss | WAL survives. Orphan containers (label `chub.run`) killed. Leases expire. | kill -9 |
| L-31 | Several challenges open | Shared slots, no shared cores. When cores are busy, waiting runs get them strictly in order final > live > quick check > commit check > audit re-run / pre-label > repo check (a smaller lower-ranked run never jumps ahead); same rank first come, first served. | E |
| L-32 | No active models at a slot | `skipped(no models)`, no usage counted. | U |
| L-33 | Two teachers edit at once | Row version check; the second gets "changed, reload". | A |
| L-34 | Back to draft | Only with zero commits. | A |
| L-35 | Switch private ↔ public mid-challenge | Tie-break recomputed. Going public re-checks visibility. | E |
| L-36 | Auto-split on a challenge that is not draft or scheduled | Refused (`not_draft`, 409). The pools of an open challenge only change by hand. | A |
| L-37 | Auto-split and near-duplicate clusters | A cluster moves as one unit into one pool; it is never split (D-14, I-12). Mates already in a pool of this challenge pull the new cluster into that same pool. | A |
| L-38 | Auto-split and final eligibility | Used, revealed, demoted and validator-source images (I-07, V-09) never go to final, and their cluster stays out of final too. Unreviewed images and contributor conflicts (V-08) are skipped with a reason. | A |
| L-39 | Auto-split sizes | Sample = 10 (at most a quarter of all images), final ≈ 1/3 of all images, live = the rest; live always keeps at least one image, every class stays in live, and in final when two clusters hold it. | A |
| L-40 | Auto-split twice with the same ids | The same ids give the same split (seeded by the challenge). | A |
| L-41 | Auto-split with images already in a pool | They stay where they are, are reported as `already_in_pool`, and count toward the sample and final targets. | A |
| L-42 | Split automatically from the image library | Images › select reviewed photos › Send to › a draft or scheduled challenge › **Split automatically**: the auto-split of L-36…L-41 (for photos added after the wizard, e.g. a labelled zip). Not offered for an open challenge (L-36). The toast gives the counts and how many were skipped. | UI |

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
| R-10 | p90 > 2× limit after 20 images | Only while images are still left (the stop saves time; on the last image the normal latency gate decides, score kept). RED "too slow, stopped" + LAT. If the hub PC was busy during the run (the R-31 echo check), GREY "server busy" instead: never the student's fault. | S, A |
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
| M-01 | 0 GT and 0 predictions on an image | Adds nothing to mAP, FP, precision, recall. Exception kept from SN44: the F1 pillar scores such an image 1.0 (and one-sided images 0). | parity |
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
| M-15 | Bootstrap | B = 1000, fixed seed, hidden below 30 images. Overlapping intervals show "statistically tied". Computed and tested in `hub/scoring/bootstrap.py`; not yet shown on the board (known issue in CHUB-REL). | U |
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
| T-04 | Percentile | `sorted[ceil(0.95n)−1]` after the warm-up images: 3 normally, fewer for tiny evals (`max(0, min(3, n−3))`) so at least 3 images are timed. n < 1: not measured. | U |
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
| T-15 | Choosing the speed limit | Control shows what this hub PC measured in the last 3 live evals (median p95 of the runs with a verdict, at least 5 runs) and suggests 2× that, rounded up to 50 ms, with how many runs were over the current limit. Teacher only. | A, UI |

## B — Tie-break
| ID | Case | Rule | Test |
|---|---|---|---|
| B-01 | Same hash | Same model at once. | U |
| B-02 | Score test | Recent: filter common evals where both after-θ scores > 0, take the 10 most recent (≥ 8 needed, ≥ 2 diffs → different); then historical 10 from the older ones, hash-ordered with a fixed per-challenge seed (≥ 8, ≥ 3 diffs). Threshold on the hub's 0–100 scale = SN44 value ×100 (profile 1/2/3 → 3.9/4.1/5.0; default 3.9). **A score-based match counts only if the predictions also agree** (mean matched IoU ≥ 0.95 and ≥ 95 % of boxes matched on the most recent common evals); a same model hash needs no confirmation. Without this, honest models of similar skill were flagged (found in the demo). | U |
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
| F-19 | Reveal | After finalize, entrant members (and validators) see their final score and per-class results. The final pool's images, GT and logs only if the reveal flag is on; those images are marked revealed. | E |
| F-20 | Class missing from the final pool | Warning at open. Left out of the final mAP. | U |
| F-21 | No final results at all | Ending goes straight to final review when there is nothing to run (no models, empty final pool); Finalize is allowed, with an empty ranking. | U, A |
| F-22 | Grades CSV | Board › Final (teacher) and Control › More tools › Grades offer the grade export (GR-27) in both individual and group mode. | UI |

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
| D-49 | What the library shows | Images in inbox, labeling, review or accepted. Retired, rejected, quarantined and purged images are hidden. A pending validator photo shows only in "Validator photos" until it is accepted. | A |
| D-50 | Folder names | 1 to 60 printable characters after trimming, unique ignoring case (409 `folder_exists`), at most 200 folders. Create, rename and delete are audited. | A |
| D-51 | Virtual folders | `all`, `unsorted` (in no user folder and in no active pool), `validator` (pending contributions), `c:<slug>` (any pool of the challenge), `p:<slug>:<split>`. They are views, never stored. Unknown folder, challenge or split gives 404 or 400. | A |
| D-52 | Deleting a folder | Removes only the membership rows. The images stay and fall back to Unsorted when they are in no pool. | A |
| D-53 | Folder membership | Add is idempotent. Move = add to the target and remove from the source folder. Purged, retired and unknown ids are skipped and reported, never an error for the rest. | A |
| D-54 | Label status filter | not_labeled = no label or only a model pre-label (D-42). needs_review = latest version is a person or import version that is not reviewed. reviewed = latest version is reviewed or frozen. | A |
| D-55 | Mark reviewed in bulk | Only images whose latest version is a person or import version. Others are skipped with a code (`no_labels`, `prelabel_not_reviewable`, `image_not_editable`, `bad_boxes`). Same rules as D-42 and I-18. | A |
| D-56 | Send to a pool | Uses `assign_pool` unchanged: all or nothing, 409 `pool_guard` lists every failure (D-34, I-07, I-12, V-08, V-09). The final pool is refused once locked. | A |
| D-57 | Delete in bulk | Each image follows D-33 (retired while referenced, purged when not). A locked final image is skipped with `final_locked`. The answer lists the result per image. | A |
| D-58 | Library listing | Paged, newest first, with the counts per label status of the whole folder. Opening a final pool view is audited (A-07). Library routes are teacher only. | A |
| D-59 | Select all in the library | Ctrl+A selects every picture of the open folder, status filter and search (all ids from `GET /api/library/ids`, up to its cap), not only the tiles loaded so far: the bar says "128 selected" and Mark reviewed, Move, Send and Remove act on all of them. A changed folder, filter or search clears the selection; after an action only ids still in that list stay selected. Accept/Reject of validator photos first load the remaining pages. | UI |
| D-60 | Send to a pool with some photos refused | Nothing is sent (D-56: all or nothing, so a pool never gets half a selection by surprise). The dialog lists each refused photo with the reason and offers **Send the N others** (the rest of the selection). | UI |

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
| V-15 | Contribute page is for validators | The Contribute tab and page belong to validators (their photos go to the teacher's inbox). A teacher does not see the tab and opening its address shows the normal "Page not found", not a red "Not found" under a working-looking form. | UI |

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
| H-13 | Reactions | Any single emoji (one grapheme: symbol, skin tone, family, flag, keycap), checked on the server; ❤ and ❤️ are one reaction. Unique per user per emoji. At most 20 different emoji per message (`reaction_limit`). 30 toggles per minute. Old named reactions were renamed to emoji by migration 005. | A, UI |
| H-14 | Read state across many tabs | Server keeps `max(last_read)`. Marked read only when visible and at the bottom. | UI |
| H-15 | Polling load | One `/api/poll` with 304 when idle. One leader tab per browser: a 6 s lease in localStorage that the leader renews every 2 s; a visible tab takes over from a hidden leader (Web Locks need HTTPS, S-14). Server-set interval (3 s, 30 s, up to 60 s) with jitter. | F |
| H-16 | Ordering | By DB id, never by clock. | F |
| H-17 | Double send | `client_msg_id` makes it idempotent. | A |
| H-18 | Glyphs offline | Bundled Latin fonts, plus any script fonts the teacher adds, then OS fonts. Emoji (messages, reactions, picker) use the bundled Noto Color Emoji font (OFL), only for emoji characters; the picker data is bundled too. | UI |
| H-19 | Announcement composer | Readable diff. Cancel = no post, but the audit row stays. Draft kept if posting fails. | UI |
| H-20 | Leaks through the composer | Final pool, ban reasons and similar are left out of the diff. | A |
| H-21 | Several saves before posting | One combined diff. | A |
| H-22 | Pause, stop, extend, finalize | Automatic system message plus notification. | A |
| H-23 | Channel lifecycle | Created at Draft. Students added at Open. Read-only at Finalized. Never deleted. | A |
| H-24 | Removed from a challenge | Read access lost. Their messages stay. | A |
| H-25 | Moderation | Mute (10 min, 1 h, 1 day, until lifted), channel lock. Audited. | A |
| H-26 | Notifications | Coalesced, 200 kept. Final-eval notices carry no score before finalize. | A |
| H-27 | History | Paged by id. Jump to a pinned or replied message. | UI |
| H-28 | Photo upload | One photo per request, raw image body, at most 10 MB (`photo_too_large`). Type by magic bytes, never by name. Normalized like gallery images (D-12): EXIF rotation, sRGB, all metadata incl. GPS removed, long side at most 1920 px, plus a 640 px WebP thumbnail. A bad file gives an error text and stores nothing. Whoever may not post (muted, locked, read-only, archived) may not upload. | A |
| H-29 | Photos per message | At most 4 per message (`too_many_photos`). Only your own, not yet sent photos of this same channel (`attachment_invalid`). A message may be photos only. Sending links them in the same transaction: an id used twice is refused and nothing is posted. Edits change the text only. | A |
| H-30 | Upload rate | 10 uploads per minute per user (`flood`; bad files count too). The teacher is exempt. | A |
| H-31 | Who sees a photo | Only readers of the channel, otherwise 404 like the message itself (S-05). A photo that is not sent yet is visible to its uploader only. Fixed content type (image/jpeg, image/webp), `nosniff`, never an HTML page (S-09). | A |
| H-32 | People list | Everyone who can read the channel, active only, with role. The "muted" marker is sent to the teacher only. Not readable channel: 404. | A |
| H-33 | Delete and retention of photos | A removed message (by its author or the teacher) hides its photos at once (404, not listed). Files and rows are kept like the message text for the audit (H-10, A-12), saved in backups, never purged with the message. Photos never sent are dropped after 24 hours (rows). | A |
| H-34 | Search scope | `GET /api/chat/search` looks only in channels the user can read now. A named channel the user cannot read gives 404 (S-05). Without a channel: all readable channels. Students never find group or draft channels they are not in. | A |
| H-35 | Search results | Newest first, 25 per page, `before` pages back (`more` tells if there are older ones). Messages deleted by the author or removed by the teacher, and automatic messages, are never found, not even by the teacher (the audit keeps them). Muted people's messages are found. Filters: channel, `from` (user id), `has=photo`. | A |
| H-36 | Search text | 2 to 100 characters after trimming, else 400 `search_query`. Empty only with `from` or `has=photo`. Case-insensitive substring after NFC and casefold; `%` and `_` match themselves. | A |
| H-37 | Search rate | 30 searches per minute per user, else 429 `search_rate`. | A |
| H-38 | Search page | Ctrl+K or Ctrl+F on the chat page opens it; Esc closes. Chips: This channel / All channels, From, Has photo. A result shows the match highlighted (text nodes, never HTML). Click or Enter jumps to the message (H-27), switching channels if needed, and flashes it. Right panel on desktop, full-screen sheet on a phone. | UI |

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
| O-22 | Reboot during an eval | Lease recovery at start and every 30 s while running: resume or GREY. A stuck eval (deadline passed, no live job) never blocks an upgrade (O-44). | F |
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
| O-36 | Engine data-root full | Checked every 5 min (and shown on Health). Under 5 GB free: finished sandbox containers and unused image layers are removed (never a running container or the sandbox image), then a teacher alert. Still under 2 GB: live evals and Run-now pause (skip reason `engine_disk_low`, never zeros) until space is back. Leftover containers are removed at start. | F |
| O-37 | SQLite locked | 30 s busy timeout. No write transaction spans a sandbox run. 503 with Retry-After. | F |
| O-38 | SQLite corrupt | Won't start. Bad file moved aside. `chub restore --latest`. | F |
| O-39 | Backup while running | Online backup, then referenced files and config, plus a manifest and integrity check. | F |
| O-40 | Nightly backup target missing | Banner and retry. 7 daily + 4 weekly. Warning if on the same disk. | F |
| O-41 | Backup holds the token and hidden GT | Teacher only (no web download), file 0600, audited. Optional passphrase (Admin › Health, or `--passphrase`): AES-256-GCM in 1 MB chunks, scrypt key, every chunk authenticated with its number and a last-chunk mark; checked by decrypting once before it is kept. Restore asks for it; a wrong passphrase, a changed byte or a cut-off file is refused and nothing changes; the decrypted copy is removed. | A |
| O-42 | Restore on another machine | New machine_id → calibrate before evals. Sessions reset. Snapshot folders are not in a backup; they are rebuilt from the backed-up files the first time an eval needs them. | X |
| O-43 | Backup from a newer version | Refused. Older versions are migrated. | A |
| O-44 | Upgrade from USB | Not during an eval or the final. Backup first. Transactional migrations. Running challenges keep their sandbox image. `chub rollback`. | X |
| O-45 | Old JS in the browser | Versioned assets. A version mismatch reloads the page. A page file that fails to load (busy hub, hub just updated) is tried once more, then the page says it could not be loaded, with Reload — never "Page not found" for a page that exists. | UI |
| O-46 | Logs | 5 × 5 MB rotation. Run logs 64 KB. Secrets in request addresses (the TV key `k=`, `token=`) are hidden in the access log and the diagnostics zip. | U |
| O-47 | Retention | Predictions 180 days after finalize. Rejected inbox 30 days. Audit and summaries forever. | A |
| O-48 | Time zone | Site TZ (default from the OS) decides eval hours and the daily commit limit. Times on screen are in the viewer's time zone; when it differs from the hub PC's, Control and Health say so (both zones named). DST-safe. | U, UI |
| O-49 | Clock jump past the end | Pause and ask the teacher. | F |
| O-50 | CSV export | UTF-8 BOM, CRLF, formula-injection guard. | U |
| O-51 | Text keys missing | Shipped defaults, then the humanized key. Bad JSON → defaults plus a banner. | UI |
| O-52 | Font or theme missing | System fonts and the default theme. | UI |
| O-53 | Accessibility | Keyboard labeling, focus, aria-live. TP/FP/FN shown without relying on colour. Reduced motion. AA contrast. | UI |
| O-54 | Sandbox image missing | Digest check, reload from the bundled tar, or hold evals with a banner. | S |
| O-55 | Engine crash during an eval | One retry, then GREY. | F |
| O-56 | Thermal or load drift | Recalibrate every 20 evals. Banner above 15% drift. | S |
| O-57 | Diagnostics | Zip with no secrets. | A |
| O-58 | One text, one place | No key exists in both `en.json` and `en.teacher.json` (the loader merges them into one table, so the teacher wording would replace the student wording everywhere). A teacher-only variant gets its own key (`gogs.admin_url_hint`). | U |
| O-59 | Top bar width | The header never makes the page scroll sideways at any width from 861 px up, also for a teacher in a group challenge (7 tabs) with a Chat badge and a long challenge name. Below 1240 px the site name goes, TV shows only its icon and tabs get tighter; below 1000 px the tab icons go too (below 861 px the tabs move to the bottom bar). | UI |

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
