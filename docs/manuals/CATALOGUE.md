# Challenge Hub manuals: picture catalogue

Every picture the documents use, with its exact file name. Writers reference these names
(`../assets/screens/<name>.png`, `../assets/diagrams/<name>.png`); asset makers produce exactly these files (extra
pictures are allowed with the prefix `x-`, listed in `assets/screens/manifest.json`).

**Screens** (`assets/screens/`): real screenshots. Desktop 1440 x 900 (device scale 1); phone 390 x 844 (device
scale 2). Default theme (Midnight Glass) unless the name says otherwise. Sources, in this order:
1. the demo hub copy (`python -m hub --data <copy of /home/ubuntu/challenge_hub_demo> demo --port 8097`; accounts in
   its DEMO-ACCOUNTS.txt — never copy a password into a document; the demo shows generated fruit pictures);
2. a fresh hub (`python -m hub --data <new dir> serve`) for first-start and empty states;
3. a Gogs 0.14.4 test container (`tests/e2e/gogs_dev.py`) for the Gogs pages;
4. real terminal output (`term-*`), drawn as a terminal window;
5. Windows pictures (`win-*`) are faithful illustrations drawn from `bundle/windows/*` (no Windows PC here): their
   captions start with "Illustration:".
Never use the offline-rehearsal photos (COCO128) in a document.

## A. First start, accounts (fresh hub unless noted)
| File | Shows |
|---|---|
| `auth-setup.png` | first-start page: setup code, name, nickname, user name, password |
| `auth-setup-wrong-code.png` | the same after a wrong setup code |
| `auth-signin.png` | sign-in page |
| `auth-signin-wrong.png` | sign-in after a wrong password |
| `auth-signin-throttled.png` | sign-in refused after too many tries |
| `auth-signup.png` | sign-up form, empty (class list filled) |
| `auth-signup-errors.png` | sign-up with invalid values (field messages) |
| `auth-pending.png` | "Waiting for approval" with the Gogs link steps |
| `auth-pending-code.png` | the same after **Get my code** (the `.verify` file name and code) |
| `auth-pending-verified.png` | Gogs verified |
| `auth-rejected.png` | a rejected sign-up with the reason and "fix and apply again" |
| `auth-change-password.png` | forced password change after a reset |
| `user-menu.png` | the account menu (avatar, top right) |
| `account-gogs.png` | Settings › Gogs account page |
| `appearance.png` | Settings › Appearance (theme gallery, accent, density, text size, motion) |
| `theme-aurora.png`, `theme-carbon.png`, `theme-paper.png`, `theme-projector.png` | the board in four other themes |

## B. Teacher: first steps and admin
| File | Shows |
|---|---|
| `home-first-steps.png` | teacher Home on a fresh hub: First steps + Needs you (fresh hub) |
| `home-first-steps-ticked.png` | First steps with Gogs and classes ticked |
| `home-teacher.png` | teacher Home with a running challenge (demo): next eval, counters, Needs you, leaders |
| `home-needs-you.png` | Needs you with sign-ups, a flag, a group proposal, an alert |
| `admin-people.png` | Admin › People, Active tab |
| `admin-people-pending.png` | People, Waiting tab with approve (role select) and reject |
| `admin-people-menu.png` | a person's menu (reset password, change role, unlink Gogs, disable, remove) |
| `admin-temp-password.png` | the temporary password shown once after a reset |
| `admin-classes.png` | Admin › Classes |
| `admin-gogs.png` | Admin › Gogs, connected |
| `admin-gogs-refused.png` | Admin › Gogs after a wrong token ("Token refused") |
| `admin-site.png` | Admin › Site settings |
| `admin-health.png` | Admin › Health (engine, sandbox, Gogs, disk, backups, calibrate) |
| `admin-audit.png` | Admin › Audit log |
| `admin-entrants.png` | Admin › Entrants (baselines, ban) |

## C. Gogs (Gogs 0.14.4 test container; reuse static/preview/gogs/*.png where they fit)
| File | Shows |
|---|---|
| `gogs-it-create-account.png` | Gogs Admin Panel › Create New Account (challenge-bot) |
| `gogs-signin.png`, `gogs-your-settings.png`, `gogs-applications.png`, `gogs-generate-token.png`, `gogs-token-name.png`, `gogs-token-shown.png` | the token steps |
| `gogs-new-repo.png` | a student creating a repository |
| `gogs-verify-file.png` | the `.verify` file in the `tv-verify` repo |
| `gogs-collaborator.png` | adding challenge-bot as a Read collaborator (private repo) |

## D. Images and labeling (demo)
| File | Shows |
|---|---|
| `lib-overview.png` | Images: folder tree, filters, photo grid |
| `lib-selected.png` | three photos selected, the bar (Label, Mark reviewed, Send to, Move) |
| `lib-upload.png` | the upload dialog |
| `lib-import-1.png`, `lib-import-2.png`, `lib-import-3.png` | YOLO zip import: choose, report + class matching, done |
| `lib-send-refused.png` | Send to: the list of photos that cannot go into the pool |
| `lib-validator-photos.png` | the Validator photos inbox |
| `label-window.png` | the labeling window with boxes, class keys, crosshair |
| `label-window-drawer.png` | the side panel (boxes, warnings, versions, pre-label) |
| `label-phone.png` | labeling window on a phone |
| `data-export.png` | YOLO export page |

## E. Making and running a challenge (demo)
| File | Shows |
|---|---|
| `newch-1.png`, `newch-2.png`, `newch-3.png` | the wizard steps |
| `newch-done.png` | "ready as a draft" with the split result |
| `control-overview.png` | Control: status card, everyday settings, checklist |
| `control-checklist.png` | the setup checklist with Fix links (draft) |
| `control-advanced.png` | Advanced, one group open |
| `control-savebar.png` | changes waiting in the save bar |
| `control-review.png` | Review changes dialog |
| `control-announce.png` | the announcement composer, pre-filled |
| `control-tools.png` | More tools |
| `control-confirm-stop.png` | Stop now: type the short name |
| `control-tv-link.png` | Show on TV dialog with the link |
| `groups.png` | Groups page (group mode) |
| `groups-proposal.png` | a student group proposal waiting |

## F. Board, evals, TV (demo)
| File | Shows |
|---|---|
| `board.png` | the board (desktop) |
| `board-phone.png` | the board on a phone |
| `board-legend.png` | the legend (card colours, dots) |
| `board-card-hover.png` | a red card's hover (reason, image) |
| `board-chips.png` | rows with chips (same as, baseline, excluded latency) |
| `board-chart.png` | Board › Chart |
| `board-final.png` | Board › Final ranking |
| `tv-board.png` | the TV board (1920 x 1080) |
| `evals-mine.png` | student My evals |
| `eval-detail.png` | an eval detail page |
| `eval-gallery.png` | the gallery with GT / TP / FP / FN |

## G. Student and validator (demo)
| File | Shows |
|---|---|
| `home-student.png` | student Home |
| `home-validator.png` | validator desk |
| `challenges.png` | the challenge list |
| `challenge-page.png` | a challenge page before joining (Join, rules, classes) |
| `model-page.png` | My model: branches, Check repo, Commit, history |
| `model-check.png` | the repo check result |
| `model-commit-dialog.png` | the commit dialog following the steps |
| `model-commit-active.png` | "Your model is active" |
| `model-commit-rejected.png` | a rejected commit with the reason |
| `kit.png` | the student kit page |
| `group-page.png` | the student's group page (invites, leader) |
| `val-code.png`, `val-flags.png`, `val-notes.png`, `val-rerun.png`, `val-contribute.png` | validator tools |

## H. Chat (demo)
| File | Shows |
|---|---|
| `chat.png` | the chat page (channels, messages, people) |
| `chat-phone.png` | chat on a phone |
| `chat-emoji.png` | the emoji picker |
| `chat-photo.png` | a message with photos and the viewer |
| `chat-search.png` | search (Ctrl+K) with results |
| `chat-moderation.png` | teacher tools on a message (pin, history, mute, delete) |
| `chat-channel-tools.png` | the shield menu (lock, slow mode, muted list) |

## I. Terminal and Windows
| File | Shows |
|---|---|
| `term-install-linux.png` | `install.sh` output (real, from the air-gap test) |
| `term-install-refused.png` | the installer refusing during an eval (real, from the rehearsal) |
| `term-selftest.png` | `chub selftest` output |
| `term-status.png` | `chub status` |
| `term-backup.png` | `chub backup` and `chub restore` |
| `term-help.png` | `chub help` |
| `win-install.png` | Illustration: `install.bat` window |
| `win-selftest.png` | Illustration: `selftest.bat` PASS/FAIL report |
| `win-firewall.png` | Illustration: the firewall rule step |

## Diagrams (`assets/diagrams/`, sources in `assets/diagrams/src/`; Graphviz or matplotlib)
| File | Shows |
|---|---|
| `dg-context.png` | hub, browsers, Gogs, IT, USB stick, TV (system context) |
| `dg-deploy-lan.png` | the school LAN: hub PC, Gogs server, classroom PCs, TV |
| `dg-deploy-windows.png` | Windows: WSL2 distro, port proxy, firewall, scheduled task |
| `dg-components.png` | building blocks: web app, API, jobs, scheduler, scoring, sandbox engine, Gogs client, DB |
| `dg-folders.png` | installed folders (`/opt/challenge-hub/...`) and the USB folder |
| `dg-er-database.png` | main tables and relations |
| `dg-seq-signup.png` | sign-up, Gogs `.verify`, approval |
| `dg-seq-commit.png` | commit: fetch, checks, load test, active |
| `dg-seq-eval.png` | one eval cycle: slot, freeze, runs, scoring, board snapshot |
| `dg-seq-final.png` | end, final eval, review, finalize |
| `dg-seq-poll.png` | the one poll with the leader tab |
| `dg-sandbox.png` | sandbox run: container limits, protocol, streamed images |
| `dg-scoring.png` | scoring: parse, match, mAP + FP pillars, raw, θ/β, window |
| `dg-tiebreak.png` | tie-break: same hash, recent / historical samples, first-seen, anchors |
| `dg-states-challenge.png`, `dg-states-commit.png`, `dg-states-eval.png`, `dg-states-user.png`, `dg-states-image.png` | state machines |
| `dg-security-layers.png` | security layers |
| `dg-threat-model.png` | trust boundaries and threats |
| `dg-ui-map.png` | page map per role |
| `dg-test-levels.png` | test levels and suites |
