# Teacher guide

This is the day-to-day guide. Installing is in `docs/offline-install.md`. Changing texts and colours is in
`docs/EDITING.md`. Each step below names the screen you use.

## First time (once)

1. **Create your account.** Open the hub's address (for example `http://192.168.45.10:8090`). Enter the
   **setup code**. You can find it in the server window or in `data/SETUP_CODE.txt`. Then choose your user
   name and password.
2. **Admin › Gogs.** Enter the Gogs address (`http://192.168.45.220:3000`) and the `challenge-bot` token.
   The page tests the connection. To make the token, sign in to Gogs as challenge-bot, then open
   Settings › Applications › Generate new token.
3. **Admin › Health › Calibrate.** This checks the sandbox and measures this computer. Run it again after you
   move the hub to another PC.
4. **Admin › Classes.** Add your years and classes, for example 2025 · 2-A.

## Students and validators

- Students sign up on the hub with their Gogs address. Then they put a one-time code into a `.verify` file
  in their Gogs repo `tv-verify`. The approval list shows **Gogs verified ✓** when this worked.
- **Home › Needs you** and **Admin › Users** show everyone waiting for approval. Approve them, or reject
  with a reason (the student can fix it and apply again).
- A graduated student who signs up as a validator: approve them with the role **Validator**.
- Forgotten password: **Users › Reset password**. A temporary password is shown once. There is no email.

## Make a challenge

1. **New challenge** (challenge switcher at the top › New challenge, or Challenges › New challenge).
   Give it a title; the short name (for example `fruit-2026`) is made from it. Start **empty**, or
   **copy** an earlier challenge: spec, classes, repo names and all settings are copied; dates, entrants,
   groups, image pools and evals are not. Pick **individual** or **group** mode.
2. **Control panel › About:** the spec text students read (Markdown), the **classes** one per line in
   order (line 1 = class id 0; write `key = Name` for a display name) and the repo name. Classes lock
   when the challenge opens. **Period:** set the end time.
3. **Data › Upload** or **Data › Import** (a YOLO zip). Draw or fix boxes in the **labeling tool**, then
   **Review** each image. Only reviewed images can be used.
4. **Data › Pools:** put images into **sample** (public, about 10), **live** (used by evals, at least
   5 × images-per-eval) and **final** (hidden until the end, at least 150 if you can).
   Near-duplicate photos stay together in one pool.
5. **Scoring:** the default is SN44 style (0.6 × mAP + 0.4 × FP, θ = 40). Upload a **baseline** model
   (the stock yolo11n) in **Admin › Entrants › Baselines**. Its score helps you choose θ.
6. **Open.** If something is missing, the list tells you what.

## While it runs

- An **eval** starts every X minutes. Watch it on the **Board** or the **TV board** (Admin › TV link, for the
  classroom screen; no sign-in needed).
- **Changing a setting** saves it with an audit record. Then an announcement opens, already filled in.
  Post it, or skip it.
- **Pause / Resume / Extend / Stop now:** Control panel › Period. Pausing can also move the end time.
- **Problems:** red cards are the student's own fault. Grey cards are not counted (server problems, or
  every model failed on the same image). The Health page shows the engine, Gogs, disk and clock.
- **Validators' flags** show up in Home › Needs you. Open one, look at the evidence and decide.
  To punish a commit: **Data › Code** › pick the entrant › **Invalidate** on the commit — "not counted"
  (an honest mistake: its evals leave the window) or "score 0" (cheating). The student is notified.
  To remove a student: **Admin › Entrants › Ban**.
- **A wrong eval** (for example a bad image slipped in): open it from the Board (click a card) ›
  **Delete eval**, give a reason and type the short name. It leaves every window, the tie-break and the
  streaks.
- **After fixing labels** or changing scoring: Control panel › Status › **Re-score** (uses the stored
  predictions; no model runs again). After changing the latency limit: **Re-judge latency**.
- **Change the entry mode, or run the same challenge again:** Control panel › **Duplicate** (a new draft
  with the same setup).
- **Chat:** the shield menu in a channel's header locks the channel, sets slow mode or lists muted people.
  On a message: **pin** it (everyone sees the Pinned list), see its **edit history**, or **mute** its author
  (10 min, 1 hour, 1 day or until you lift it).
- **Labeling faster:** on an image with no boxes yet, **Pre-label with a model** draws the baseline model's boxes.
  They count only after a person checks and saves them. Keyboard: **N** starts a box, arrows move it,
  Shift+arrows resize, 1–9 pick the class, Enter keeps it.

## The end

1. At the end time the hub freezes commits and runs the **final eval** on the hidden final pool.
2. **Final review:** check the results on **Board › Final**. If a final run failed on the server, Finalize
   is blocked: press **Re-run server faults** (same images), or **Exclude** that entrant with a reason.
   In group mode, add **per-member adjustments** if needed.
3. **Finalize.** If you allow it, students now see their final details and images.
   **Export CSV** gives the grades.

## Safety habits

- **Backup:** it runs every night by itself; a manual one is `chub backup` (see `docs/offline-install.md`).
  The state of the last one is on **Admin › Health › Backups**.
- **Backup passphrase (optional):** Admin › Health › Backups › Set passphrase. Then every backup is encrypted, so
  a lost USB stick shows nothing (the backup holds the Gogs token and the hidden final labels). **Write the
  passphrase on paper** and keep it with the stick: without it an encrypted backup can never be restored.
- Keep Gogs at version **0.14.4 or newer** (`docs/it-request-gogs.md`).
- Moving to another PC: Backup → install on the new PC → Restore → Calibrate.
