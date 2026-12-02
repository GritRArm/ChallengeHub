# Teacher guide

This is the day-to-day guide. Installing is in `docs/offline-install.md`. Changing texts and colours is in
`docs/EDITING.md`. Each step below names the screen you use.

## First time (once)

Home shows **First steps** until your first challenge exists. Each line opens the page where you do it, and gets a
tick when it is done. (These pages are also in the account menu › **Admin**.)

1. **Create your account.** Open the hub's address (for example `http://192.168.45.10:8090`). Enter the
   **setup code**. You can find it in the server window or in `data/SETUP_CODE.txt`. Then choose your user
   name and password.
2. **Connect Gogs** (the hub reads the students' code through a normal Gogs account called `challenge-bot`).
   - IT creates the account `challenge-bot` once (`docs/it-request-gogs.md`). It must **not** be an admin.
   - Make its token in Gogs: sign in as **challenge-bot** › the avatar (top right) › **Your Settings** ›
     **Applications** › **Generate New Token** › name it `challenge-hub` › **Generate Token**. Gogs shows a long code
     (40 letters and digits) **only once**: copy it now.
   - In the hub: **First steps › Connect Gogs** (Admin › Gogs). Address `http://192.168.45.220:3000`, bot user
     `challenge-bot`, paste the token › **Save and test** › type your password. Green **Connected** = done.
   - **Token refused** means the code was not copied whole, or the token was deleted: make a new one. **Not
     reachable** means the address is wrong or Gogs is off.
   - Keep the token like a password: never post it in chat. The hub shows only its last 4 characters. If it leaks,
     delete it in Gogs (Settings › Applications › Delete), make a new one and paste it again.
3. **Check the sandbox: Admin › Health › Calibrate.** This checks the sandbox and measures this computer. Run it
   again after you move the hub to another PC.
4. **Add classes: Admin › Classes.** Add your years and classes, for example 2025 · 2-A.
5. **Make your first challenge** (below), then **add its images**: a labelled YOLO zip needs the challenge's classes.
6. **Students sign up.** If the whole class reaches the hub through one computer address (a router in between, or
   Windows before its self-test ran), the 21st sign-up in an hour is refused. **Home › Needs you** then says so:
   switch off **Admin › Site › Limits per computer address** (limits per account stay on).

## Students and validators

- Students sign up on the hub with their Gogs address. Then they put a one-time code into a `.verify` file
  in their Gogs repo `tv-verify`. The approval list shows **Gogs verified ✓** when this worked.
- **Home › Needs you** and **Admin › People** show everyone waiting for approval. Approve them, or reject
  with a reason (the student can fix it and apply again).
- A graduated student who signs up as a validator: approve them with the role **Validator**.
- Forgotten password: **Admin › People** › the person's menu › **Reset password**. A temporary password is shown once. There is no email.

## The tabs

**Home** (what needs you) · **Board** · **Chat** · **Images** (all photos and labels) · **Control** (the
selected challenge). **Groups** appears only when the challenge is in group mode. Admin pages (people, classes,
Gogs, site, health, audit) and the integrity tools (code, flags, ties, notes, re-run) are in **Control › More
tools**; Admin is also in your account menu (top right).

## Images: upload, label, review, send

1. **Images › Upload** (photos) or **Import** (a YOLO zip). New photos land in **Unsorted**. Make your own
   folders on the left (**+ New folder**) and drag images onto them.
2. **Select images easily:** click the round check on a photo; once one is selected, a click anywhere on a
   photo adds it. Drag a rectangle over many, Shift+click for a range, Ctrl+A for all.
3. **Label:** with nothing selected, click a photo. The labeling window opens over the library:

   | Key / mouse | Does |
   |---|---|
   | 1–9 | pick the class (the crosshair takes its colour) |
   | drag | draw a new box (also on top of other boxes) |
   | the 9 points of the selected box | move a corner or edge; a point near the cursor lights up and catches |
   | right-click a box | delete it |
   | Ctrl+Z / Ctrl+Y | undo / redo |
   | ← → | previous / next image |
   | mouse wheel | zoom at the cursor; Space+drag or the middle button moves the view |
   | Enter | approve (reviewed) and go to the next image |
   | I | side panel: box list, warnings, versions, pre-label with a model |
   | Ctrl+D | copy the boxes of the previous image |

   Only **reviewed** images can be used in a challenge.
4. **Send to a challenge:** select reviewed images › **Send to** › a challenge pool (**Sample**, **Live** or
   **Final**), or drag them onto the pool in the folder list. Each challenge has its own folder with the three
   pools inside. Near-duplicate photos always stay together; images that were already shown never go to Final.
   - **Split automatically** (a draft challenge only): the same split as the wizard — about 10 Sample, a third
     Final, the rest Live. Use it after importing a labelled YOLO zip.
   - If some selected photos cannot go (for example not reviewed yet), **nothing** is sent and a list says why;
     **Send the N others** sends the rest.
5. **Validator photos** is the inbox of images from validators: review them there.

## Make a challenge

1. **The challenge switcher › New challenge** (or Home › First steps › Make your first challenge). Three steps:
   1. **Name and type:** title (the short name, e.g. `fruit-2026`, is made from it), individual or group,
      private or public.
   2. **Classes:** type a class and press Enter; drag the chips (or the small arrows) to set the order —
      the first class is id 0.
   3. **How long and which images:** pick a length (1 week, 2 weeks, …) and an image folder. The reviewed
      images are split **automatically**: about 10 into **Sample** (public), about a third into **Final**
      (hidden until the end) and the rest into **Live** (used by every eval). The numbers shown are an
      estimate; the exact split is made when you press **Create**.
   To start from an earlier challenge, use **Control › Duplicate** instead.
2. **Control** opens with the new challenge as a draft. The **Setup checklist** on the right says what is
   still missing; each line has a **Fix** link.
3. **Speed limit:** the default is 200 ms per image. After the first evals, **Control** shows what this hub PC
   really measured ("typical 260 ms") and suggests a limit (2 × that); press **Use … ms** if the stock models fail.
   Upload the stock models as **baselines** too, so students who commit them get a "baseline" chip, not a copy flag.
4. **Scoring:** the default is SN44 style (0.6 × mAP + 0.4 × FP, θ = 40). Upload a **baseline** model
   (the stock yolo11n) in **Control › More tools › Entrants**. Its score helps you choose θ.
5. **Open** (the big button on the status card). If something is missing, the checklist tells you what.
   Times on screen are in your computer's time zone; eval hours follow the hub PC. If the two differ, Control says so.

## While it runs

- **Control** is simple first: the **status card** on top (state, next eval, and the big buttons: Run eval
  now, Skip next, Pause/Resume, Stop now, Finalize), then about ten **everyday settings**, the **setup
  checklist**, and everything else folded under **Advanced** (one line each with a summary — click to open).
  Changes wait in the bar at the bottom: **Save & announce** shows what changed, then an announcement opens,
  already filled in. Post it, or skip it.
- An **eval** starts every X minutes. Watch it on the **Board**: each card shows the score big ("from" the raw
  score), mAP and FP as two small bars, and a corner dot for speed. Gold = best in that eval, green = counted,
  red = failed (hover: the reason and the image), dashed = not counted. The **mouse wheel over the cards**
  scrolls to older evals; drag, the arrow keys and **Oldest / Newest** work too. Click a card to open that eval.
- **TV board:** Control › **Show on TV** gives a link for the classroom screen (no sign-in needed).
- **Problems:** red cards are the student's own fault. Grey cards are not counted (server problems, or every
  model failed on the same image). **Control › More tools › Health** shows the engine, Gogs, disk and clock.
- **Validators' flags** show up in Home › Needs you. Open one, look at the evidence and decide. To punish a
  commit: **Control › More tools › Code** › pick the entrant › **Invalidate** on the commit — "not counted"
  (an honest mistake: its evals leave the window) or "score 0" (cheating). The student is notified. To remove
  a student: **More tools › Entrants › Ban**.
- **A wrong eval** (for example a bad image slipped in): open it from the Board (click a card) › **Delete
  eval**, give a reason and type the short name. It leaves every window, the tie-break and the streaks.
- **After fixing labels** or changing scoring: Control › Advanced › **Re-score** (uses the stored predictions;
  no model runs again). After changing the latency limit: **Re-judge latency**.
- **Change the entry mode, or run the same challenge again:** Control › **Duplicate** (a new draft with the
  same setup).
- **Chat** is a full page (the Chat tab shows how many messages are unread). Channels on the left, messages in
  the middle, people on the right. Send photos (paste, drop or the clip button; up to 4 per message), react
  with any emoji, reply, and **search** (Ctrl+K: this channel or all channels, from a person, with photos).
  Hover a message: as the teacher you can **pin** it, see its **edit history**, **mute** its author (10 min,
  1 hour, 1 day or until you lift it) or **delete** it. The shield menu in a channel's header locks the
  channel, sets slow mode or lists muted people.

## The end

1. At the end time the hub freezes commits and runs the **final eval** on the hidden final pool.
2. **Final review:** check the results on **Board › Final**. If a final run failed on the server, Finalize
   is blocked: press **Re-run server faults** (same images), or **Exclude** that entrant with a reason.
   In group mode, add **per-member adjustments** if needed.
3. **Finalize.** If you allow it, students now see their final details and images.
   **Board › Final › Download grades (CSV)** (also **Control › More tools › Grades (CSV)**) gives the grades.

## Safety habits

- **Backup:** it runs every night by itself; a manual one is `chub backup` (see `docs/offline-install.md`).
  The state of the last one is on **Admin › Health › Backups**.
- **Backup passphrase (optional):** Admin › Health › Backups › Set passphrase. Then every backup is encrypted, so
  a lost USB stick shows nothing (the backup holds the Gogs token and the hidden final labels). **Write the
  passphrase on paper** and keep it with the stick: without it an encrypted backup can never be restored.
- Keep Gogs at version **0.14.4 or newer** (`docs/it-request-gogs.md`).
- Moving to another PC: Backup → install on the new PC → Restore → Calibrate.
