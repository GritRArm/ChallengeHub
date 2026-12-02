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

# Your job and the first steps {#sec:job}

This chapter explains what Challenge Hub does for your class, what you do and what you do not do, and how to take the first steps on a new hub: create your account, connect Gogs, check the sandbox and prepare the first challenge. Read it first. The other chapters are for looking things up.

## What the hub does {#sec:what}

Challenge Hub (the hub) runs a classroom competition in object detection. It is a copy of the public track of Bittensor subnet 44 (SN44, TurboVision). Your students train a YOLO model (a program that finds objects in photos) and keep two files in their own repository on the school Gogs server (Gogs is the school's git server): `miner.py` and a model file with the ending `.onnx`. The pair of files is the student's **miner**.

You prepare a set of labelled photos (photos with boxes drawn around the objects, called ground truth). You decide how long the **challenge** (one competition) runs. Students choose a **commit** (a saved version of their repository) as their active model. Then the hub does the rest:

1. Every X minutes it starts an **eval** (one scoring cycle). The same N live images are used for every active model.
2. Every model runs inside the **sandbox** (a locked container on the hub PC). Student code never runs anywhere else.
3. The hub scores the answers, updates the **board** (the leaderboard) and shows the new result to everyone.
4. After the end time the hub runs one **final eval** on photos that nobody has seen. This decides the final ranking.

@fig:seq-eval shows one eval cycle. You do not have to do anything for it: the hub starts it by itself and writes the reason in the audit log when it skips a slot.

![One eval cycle: the scheduler checks, the eval freezes its images, the sandbox runs every model, the board is rebuilt](../assets/diagrams/dg-seq-eval.png){#fig:seq-eval width=80%}

The hub runs fully offline on the school network. It needs no internet. Version 1.0 is installed on one **hub PC** (a Linux computer, or a Windows computer with WSL2). The Windows path has not yet been run on a real Windows PC. Installing is a job for school IT; see the Installation Guide (CHUB-INS).

## The words you need {#sec:words}

@tbl:words explains the words that this manual uses all the time. The Glossary at the end has more.

Table: The words you need first {#tbl:words widths=22,78}

| Word | Meaning |
|---|---|
| teacher, student, validator | The three roles. A validator is a senior student who audits the models and mentors the others. Validators never compete. |
| entrant | Who competes. One student in **individual mode**, or one group in **group mode**. |
| group, leader | Group mode only: the team, and the one member who presses **Commit**. |
| challenge-bot | A normal Gogs account that the hub uses to read the students' repositories. Its **token** (a 40-character code) is its key. |
| commit | Choosing a Gogs commit as the active model. The hub fetches the files, checks them and test-starts the model. |
| pool | Where an image is used: **Sample** (public examples), **Live** (used by the evals), **Final** (hidden until the end). |
| reviewed | A label that a person accepted. Only reviewed images can go into a pool. |
| score: raw and after | The raw score is the weighted result (mAP and false-alarm score). The after score is what remains after the threshold θ and the factor β. A card shows `raw → after`. |
| window score | The mean of the last K counted evals. It is **official** once the minimum number of evals is reached, and **provisional** before that. |
| Needs you | The queue on your Home page: sign-ups, group proposals, flags and alerts. |
| TV link | A read-only link that shows the board on the classroom screen without a sign-in. |

## What you do, and what others do {#sec:roles}

@tbl:jobs lists the jobs in the order of a challenge. The chapters of this manual describe each job.

Table: Your jobs from the first day to the last {#tbl:jobs widths=20,50,30}

| When | You | Chapter |
|---|---|---|
| Once, on a new hub | Create your account, connect Gogs, calibrate the sandbox, add the classes. | @sec:job, @sec:classes |
| Before each challenge | Collect and label photos, review the labels, make the challenge, send the photos to the pools, upload a baseline model, open the challenge. | @sec:images, @sec:wizard, @sec:control |
| While it runs | Approve sign-ups, watch the board, answer flags, moderate the chat, change settings when needed. | @sec:people, @sec:board, @sec:integrity, @sec:chat |
| At the end | Check the final results, finalize, export the grades. | @sec:end |
| Always | Keep the hub healthy and backed up. | @sec:admin |

School IT installs Gogs and the hub PC and keeps them running. Students and validators use the web pages described in the Student and Validator Manual (CHUB-USR). You never edit student code on the hub: the hub only reads it.

## Before you start: checklist {#sec:checklist}

Collect these things before the first lesson. Tick each one.

- [ ] The web address of the hub, for example `http://192.168.45.10:8090`. School IT gives it to you. Port **8090** is the default.
- [ ] The **setup code** for the first start. It is shown in the server window and saved in `data/SETUP_CODE.txt`.
- [ ] The address of the school Gogs server, for example `http://192.168.45.220:3000`, and a Gogs account called `challenge-bot` that is **not** an administrator (IT creates it once).
- [ ] Your list of years and classes, for example 2026 and 2-A.
- [ ] A folder of photos for the challenge, with labels in YOLO format if you have them (a zip with `images/` and `labels/` folders).
- [ ] A stock model (for example the standard `yolo11n`) as a zip with `miner.py` and the `.onnx` file. You will upload it as a **baseline**.
- [ ] A device with a mouse and a keyboard. Labelling photos needs a computer; a phone is only good for looking.

> **Note:** The hub works in Chrome or Edge 90 and later, Firefox ESR 115 and later, and Safari 15 and later (O-32). Other browsers see a plain "unsupported" page.

## Create your account (first start) {#sec:setup}

**Who:** the first teacher. **Where:** any browser on the school network. **When:** once, on a new hub.

1. Open the hub address, for example `http://192.168.45.10:8090`. A new hub shows the page **Set up the hub** (@fig:auth-setup).
2. Type the **Setup code**. It looks like `XXXXXX-XXXXXX-XXXXXX` with letters and digits. The hint under the field says where it is printed: in the console where the hub started, and in `data/SETUP_CODE.txt`.
3. Fill in **Full name**, **Nickname** (shown on the board and in chat), **Username** and **Password**. The password needs at least 8 characters. It must not be a common password and must not contain your user name or nickname.
4. Click **Create teacher account**. You are signed in and you see Home.

![The first-start page: setup code, name, nickname, user name and password](../assets/screens/auth-setup.png){#fig:auth-setup width=70%}

The setup code works once. After the account exists, the code is deleted (P-01). If you lost the code before creating the account, a person with administrator rights on the hub PC types `sudo chub setup-code`.

@fig:auth-setup-wrong-code shows the page after a wrong code.

![The same page after a wrong setup code](../assets/screens/auth-setup-wrong-code.png){#fig:auth-setup-wrong-code width=70%}

@tbl:setup-errors lists what can go wrong on this page.

Table: Messages on the first-start page {#tbl:setup-errors widths=40,30,30}

| Message | Cause | What to do |
|---|---|---|
| The setup code is wrong. Look in the server window or data/SETUP_CODE.txt. | The code was typed wrongly. After 10 wrong tries in 15 minutes the hub refuses more tries (P-02). | Copy the code from the file. Wait 15 minutes after 10 tries. |
| Setup is already done. Sign in instead. | A teacher account already exists. | Use the sign-in page. Ask the teacher who set it up. |
| The password is too short (at least 8 characters). | Fewer than 8 characters. | Choose a longer password (8 to 200 characters). |
| This password is too easy to guess. Choose another one. | A common password. | Choose another one. |
| The password must not contain your user name or nickname. | Your name is inside the password. | Choose another one. |
| User name: 3–32 letters, digits, dot, dash or underscore, starting with a letter or digit. | The user name has other characters or a bad length. | Use only those characters. |
| Nickname: 2 to 20 characters. / Nickname: letters, digits, dot, dash and underscore only (no spaces, @, # or emoji). | The nickname breaks the rule (P-10). | Change the nickname. |
| This alphabet is not available in the site fonts. Ask the teacher. | The nickname uses a script that the installed fonts cannot show (P-11). | Use Latin letters, or allow another script in **Admin › Site** after a font was added. |

### Signing in later {#sec:signin}

Open the hub address and use **Sign in**. Tick **Keep me signed in on this computer** only on your own computer. Without the tick, the hub signs you out after 2 hours without activity. With the tick, it keeps you signed in for 14 days (P-22). You can be signed in on several devices at the same time. Changing your password ends your other sessions.

After 5 wrong passwords in 15 minutes for the same account and address, the hub refuses further tries (S-01). The message is "Too many tries. Wait 15 minutes and try again." The sign-in pictures are @fig:auth-signin, @fig:auth-signin-wrong and @fig:auth-signin-throttled.

![The sign-in page](../assets/screens/auth-signin.png){#fig:auth-signin width=60%}

![The sign-in page after a wrong password: "User name or password is wrong."](../assets/screens/auth-signin-wrong.png){#fig:auth-signin-wrong width=60%}

![Sign-in refused after too many tries](../assets/screens/auth-signin-throttled.png){#fig:auth-signin-throttled width=60%}

If you forget your password and you are the only teacher, a person with administrator rights on the hub PC types `sudo chub reset-teacher YOURNAME`. It prints a temporary password. You must choose a new one at the next sign-in (P-05). If there is another teacher, that teacher can reset your password in **Admin › People** (@sec:reset-password).

## The First steps card {#sec:firststeps}

On a hub with no challenge yet, Home shows **First steps** next to **Needs you**. It is a list of five steps in the best order. Each line is a link to the page where you do the step. A tick and the word **Done** appear when the hub sees the step as done. The first step that is not done stands out with a coloured frame (@fig:home-first-steps and @fig:home-first-steps-ticked).

![Home on a new hub: First steps and Needs you](../assets/screens/home-first-steps.png){#fig:home-first-steps width=95%}

![First steps with Gogs and the classes ticked](../assets/screens/home-first-steps-ticked.png){#fig:home-first-steps-ticked width=95%}

@tbl:firststeps shows what each line opens and when the hub ticks it.

Table: The five first steps {#tbl:firststeps widths=22,40,38}

| Line on the card | Opens | The hub shows a tick when |
|---|---|---|
| **Connect Gogs** | Admin › Gogs | the Gogs state is **Connected** |
| **Check the sandbox** | Admin › Health | the sandbox is ready and no calibration is needed |
| **Add your classes** | Admin › Classes | at least one class exists |
| **Make your first challenge** | the new-challenge wizard | a challenge exists |
| **Add images to the challenge** | Images | some images sit in the pools of a challenge |

The card goes away as soon as the first challenge exists. From then on the **Setup checklist** on the Control page guides you (@sec:checklist-card). The Admin pages also work before the first challenge exists, at the addresses `/admin`, `/admin/classes`, `/admin/gogs`, `/admin/site`, `/admin/health` and `/admin/audit` (P-30).

## Step 1: connect Gogs {#sec:gogs}

The hub reads the students' code through one normal Gogs account, `challenge-bot`. You make a **token** for it once. The token is the key that lets the hub act as `challenge-bot`. It has 40 letters and digits. Gogs shows it only once.

**Part 1: the account (school IT, once).** IT signs in to Gogs as an administrator and opens **Admin Panel › Users › Create New Account** (@fig:gogs-it-create-account). User name `challenge-bot`, any e-mail address, a password. The account must be a normal account, not an administrator. IT gives you the password. (This is item 2 of the IT request letter in `docs/it-request-gogs.md`.)

![Gogs: Admin Panel, Create New Account, for challenge-bot](../assets/screens/gogs-it-create-account.png){#fig:gogs-it-create-account width=90%}

**Part 2: make the token in Gogs (you).**

1. Sign in to Gogs as **challenge-bot**, not as yourself. The token belongs to the account that makes it (@fig:gogs-signin).
2. Click the avatar at the top right, then **Your Settings** (@fig:gogs-your-settings).
3. Click **Applications** in the list on the left (@fig:gogs-applications).
4. Click **Generate New Token** (@fig:gogs-generate-token).
5. Type a name, for example `challenge-hub`, then click **Generate Token** (@fig:gogs-token-name). The name is only a label for you.
6. Copy the long code now (@fig:gogs-token-shown). Select the whole code. Gogs shows it only this once. If you lose it, delete it in Gogs and make a new one.

![Gogs sign-in as challenge-bot](../assets/screens/gogs-signin.png){#fig:gogs-signin width=80%}

![The avatar menu and Your Settings](../assets/screens/gogs-your-settings.png){#fig:gogs-your-settings width=80%}

![Settings, Applications](../assets/screens/gogs-applications.png){#fig:gogs-applications width=80%}

![Generate New Token](../assets/screens/gogs-generate-token.png){#fig:gogs-generate-token width=80%}

![The token name and the Generate Token button](../assets/screens/gogs-token-name.png){#fig:gogs-token-name width=80%}

![The new token, shown once (an example token; it does not exist any more)](../assets/screens/gogs-token-shown.png){#fig:gogs-token-shown width=80%}

**Part 3: paste it into the hub (you).**

1. Click **Connect Gogs** on First steps. Later, use the account menu (your avatar) › **Admin** › **Gogs**. The page is @fig:admin-gogs.
2. Fill in the fields:
   - **Address**: for example `http://192.168.45.220:3000`. This is how the hub reaches Gogs.
   - **Other addresses**: one per line. Students may paste any of these in their sign-up; the hub treats them as the main address. Leave empty if there is only one.
   - **Bot user**: `challenge-bot`.
   - **Bot token**: paste the code. It shows as dots. The field is write-only: after saving, it shows only the last 4 characters ("Set (…ab12). Type to replace.").
3. Click **Save and test**. A dialog asks for your own hub password ("Changing the Gogs connection needs your password."). Type it and confirm.
4. The page shows "Saved. The bot signed in as challenge-bot." and the state chip turns green: **Connected**.

![Admin, Gogs: the connection is green](../assets/screens/admin-gogs.png){#fig:admin-gogs width=90%}

@fig:admin-gogs-refused shows the page after a refused token.

![Admin, Gogs, after a wrong token: Token refused](../assets/screens/admin-gogs-refused.png){#fig:admin-gogs-refused width=90%}

@tbl:gogs-states explains the state chip of the Gogs page.

Table: The Gogs state chip {#tbl:gogs-states widths=22,38,40}

| Chip | Meaning | What to do |
|---|---|---|
| **Connected** | All good. | Nothing. |
| **Not checked** | The hub has not asked Gogs yet. | Click **Save and test**, or wait a minute. |
| **Slow** | Gogs answers, but slowly. | Usually passes by itself. Tell IT if it stays. |
| **Not reachable** | The hub cannot reach Gogs: wrong address, or Gogs is off. | Open the address in a browser on the hub PC. Ask IT if Gogs is down. |
| **Token refused** | Gogs does not know this code: part of it was not copied, or the token was deleted. | Make a new token (part 2) and paste it again. |
| **Bot account blocked** | IT disabled `challenge-bot`, or it has no access. | Ask IT to enable the account. |

When the test fails you see "Saved, but the test failed ({reason}). Check the address and token." The settings are saved anyway; fix them and press **Save and test** again.

> **Warning:** Keep the token like a password. Never post it in the chat, in e-mail or in a screenshot. The hub keeps it in one protected file and shows only its last 4 characters (G-27). If it leaks, delete it in Gogs (**Your Settings › Applications › Delete**), make a new one and paste it again.

For private student repositories, each student adds `challenge-bot` as a **Read** collaborator of the repository (@fig:gogs-collaborator). The Student and Validator Manual (CHUB-USR) describes it for students.

![A student adds challenge-bot as a Read collaborator](../assets/screens/gogs-collaborator.png){#fig:gogs-collaborator width=80%}

**After a Gogs reinstall.** If IT reinstalls Gogs, every account and repository gets a new number and the hub cannot match them. When students have the same user names again, open **Admin › Gogs**, find **After a Gogs reinstall** and click **Re-link all by name**. Type your password to confirm. The hub looks up every linked name again and shows "Re-linked: N accounts, N groups, N repos." Names that no longer exist are listed ("Accounts not found on Gogs: …"). Nobody is guessed. Those students must link their account again in Settings › Gogs (G-31). If many repository owners stop matching, **Needs you** shows "Gogs user ids changed (N of M)" and nobody is blocked until you decide.

## Step 2: check the sandbox {#sec:calibrate}

The sandbox is the locked container where student models run. This step tests it and measures how fast this computer is.

1. Open **Admin › Health** (@fig:admin-health). On a new hub a yellow bar says "This machine has not been timed yet, so evals are paused. Calibrate takes about a minute."
2. Click **Calibrate**. The button shows **Calibrating…**. After about a minute you see a message **Calibration passed** or **Calibration failed** and a list of checks.
3. If it passed, the tiles **Container engine** and **Sandbox** show **OK**, and First steps ticks the step.

![Admin, Health: the machine tiles, calibration and backups](../assets/screens/admin-health.png){#fig:admin-health width=95%}

The checks are `clock` (the date is plausible), `disk` (enough free space), `engine` (the private container engine answers), `sandbox_image` (the sandbox image is present), `limit_memory_enforced` (the memory limit really stops a model), `sample_miner` (a small test miner ran and scored correctly) and `limits_probe` (CPU, process and network limits). A failed check shows a detail text and a fix. If a check fails, ask school IT; the cause is on the hub PC. @sec:health explains the page in full.

Run **Calibrate** again after the hub moves to another PC and when the page says so. Calibrating is not possible while an eval uses all CPU cores: the check `limits_probe` then reports "No free CPU core for the probe (an evaluation is running?)". Try again after the eval.

## Steps 3 to 5: classes, challenge, images {#sec:firstothers}

- **Classes** (Admin › Classes): see @sec:classes. It takes one minute.
- **The challenge**: see @sec:wizard. The wizard needs only a name, the classes the models must find, and a length. The images can come later.
- **Images**: see @sec:images. Import a labelled zip or upload photos, label and review them, then send them to the pools. A zip import needs the challenge, because it matches class numbers to the challenge classes. That is why the challenge comes before the images on First steps.

## Students sign up {#sec:students-signup}

Tell students the hub address. Each student signs up with name, nickname, year, class, avatar, Gogs profile address and password. Then the student puts a one-time code into a file called `.verify` in the Gogs repository `tv-verify` to prove the Gogs account is theirs. You see every sign-up in **Home › Needs you** and in **Admin › People**. @sec:people explains how to approve them.

If the whole class reaches the hub through one computer address (a router in between), the hub refuses the 21st sign-up in an hour. **Needs you** then says "Sign-ups refused: N in the last hour" and tells you to switch off **Limits per computer address** in **Admin › Site** (@sec:site). Limits per account stay on.

### What the student does {#sec:student-path}

You will help students with this path, so know it. The Student and Validator Manual (CHUB-USR) describes it for them in full.

1. The student opens the hub address and fills in the sign-up form (@fig:auth-signup). The year and class come from your list (@sec:classes).
2. The student sees "Waiting for approval" with the three steps to link Gogs (@fig:auth-pending).
3. The student pastes the Gogs profile address and presses **Get my code**. The page shows the file name `.verify` and a code that looks like `CHUB-ABCD-EFGH` (@fig:auth-pending-code). A code works 7 days; a new code replaces the old one (G-06).
4. In Gogs, the student makes a repository named `tv-verify` (any visibility) and adds a file `.verify` to the main branch. The only content is the code (@fig:gogs-verify-file).
5. The student presses **Verify now**. The page shows "Gogs account verified: NAME" (@fig:auth-pending-verified). The hub allows one check per 10 seconds and 30 per hour (G-12).

![The sign-up form](../assets/screens/auth-signup.png){#fig:auth-signup width=60%}

![Waiting for approval, with the steps to link Gogs](../assets/screens/auth-pending.png){#fig:auth-pending width=60%}

![After Get my code: the file name and the code (an example code)](../assets/screens/auth-pending-code.png){#fig:auth-pending-code width=60%}

![The .verify file in the tv-verify repository in Gogs](../assets/screens/gogs-verify-file.png){#fig:gogs-verify-file width=80%}

![Gogs verified](../assets/screens/auth-pending-verified.png){#fig:auth-pending-verified width=60%}

## A first lesson in ten steps {#sec:tenstep}

Use this short route the first time. Each step is explained in the chapter named in brackets.

1. Create your account (@sec:setup).
2. Connect Gogs and check the green chip (@sec:gogs).
3. Calibrate (@sec:calibrate).
4. Add your classes (@sec:classes).
5. Make the challenge as a draft with the wizard (@sec:wizard).
6. Import or upload photos, label and review them, and send them to the pools with **Split automatically** (@sec:images).
7. Upload a baseline model in **Admin › Entrants** (@sec:baselines).
8. Open **Control** and make the **Setup checklist** all green. Set the **Speed limit per image** (@sec:everyday).
9. Press **Open** (@sec:lifecycle).
10. Approve the sign-ups that appear in **Needs you** (@sec:approve).

# The screen {#sec:screen}

This chapter describes the parts of the screen that you use every day: the top bar, the tabs, Home, the account menu, the phone layout and the themes. Every teacher needs it.

## The top bar and the tabs {#sec:topbar}

The top bar is the same on every page. From left to right it has:

- the **logo and site name** (a link to Home; the site name is set in **Admin › Site**);
- the **challenge switcher**: a button with the name of the selected challenge and a coloured dot (green open, amber paused, grey for every other state). Click it to see all challenges with a state chip each. Click one to switch. The last two lines are **New challenge** (opens the wizard) and **All challenges** (the challenge list);
- the **tabs** (@tbl:tabs);
- the **TV** button: opens the Control page, where the **Show on TV** button is (@sec:tv);
- the **bell** with a number: your notifications. Click it to read them; the number clears;
- your **avatar**: the account menu (@sec:accountmenu).

Table: The teacher's tabs {#tbl:tabs widths=18,52,30}

| Tab | What it opens | Chapter |
|---|---|---|
| **Home** | Next eval, counters, **Needs you**, leaders | @sec:home |
| **Board** | The leaderboard, with the **Board**, **Chart** and **Final** views | @sec:board |
| **Chat** | The full-page chat. A number shows unread messages. | @sec:chat |
| **Images** | The image library: folders, upload, import, labelling, pools | @sec:images |
| **Groups** | Only when the selected challenge is in group mode | @sec:groups |
| **Control** | The selected challenge: status, settings, checklist, More tools | @sec:control |

The tab of the page you are on is highlighted. Pages that have no tab of their own, such as Admin, belong to **Control**: the **Control** tab stays highlighted.

If no challenge exists yet, the challenge tabs open the challenge list and **Control** opens the new-challenge wizard.

The top bar never makes the page scroll sideways from 861 pixels wide upward (O-59). Below 1240 pixels the site name disappears and **TV** shows only its icon. Below 1000 pixels the tab icons go. Below 861 pixels the tabs move to a bar at the bottom of the screen.

## Home {#sec:home}

Home (@fig:home-teacher) shows the selected challenge at a glance. The greeting uses your nickname and the time of day.

![Teacher Home with a running challenge: next eval, counters, Needs you and leaders](../assets/screens/home-teacher.png){#fig:home-teacher width=95%}

Three tiles are on top:

- **Next eval**: a round countdown, the number of the next eval (for example `#132`), and either **Waiting for slot** or "N/M done" while an eval is running.
- **Entrants**: how many entrants the challenge has and how many are ranked.
- **Needs you**: how many open items are waiting.

Below, **Needs you** is on the left and **Leaders** on the right. **Leaders** shows the top 5 ranked entrants with rank, avatar, name and official score. Under it are two buttons: **TV** (opens the classroom board on this screen) and **Admin** (opens the Control page of the challenge).

### Needs you {#sec:needsyou}

**Needs you** is your queue. Each item has an icon, a title, a short detail, the age ("21h") and buttons. When nothing waits, you see **All clear** and "Nothing needs you. The next eval starts on its own." @fig:home-needs-you shows a queue with several kinds of items.

![Needs you with sign-ups, a flag, a group proposal and an alert](../assets/screens/home-needs-you.png){#fig:home-needs-you width=95%}

@tbl:needs lists the kinds of items and their buttons.

Table: The kinds of items in Needs you {#tbl:needs widths=26,34,40}

| Item | Buttons | What happens |
|---|---|---|
| **Sign-ups waiting: N** (names of the first three) | **Approve all**, **Review** | **Approve all** approves everyone waiting with the role they asked for (a request for the teacher role becomes student, P-03). **Review** opens Admin › People. |
| **Group proposal: NAME** | **Approve**, **Decline** | Approves the group, or declines it with the standard reason "Not approved by the teacher." For your own reason use the Groups page (@sec:groups). |
| **N images in the GT inbox** | **Open inbox** | Opens the **Validator photos** folder in Images (@sec:validator-photos). |
| **Flag: KIND** | **Review** | Opens the Flags page (@sec:flags). |
| **Final ready: TITLE** | **Open control panel** | The final results are ready for you to check (@sec:end). |
| An **alert** (@tbl:alerts) | **Open admin** | Opens the page where you fix it. |

**Approve all**, **Approve** and **Decline** wait 10 seconds. A message at the bottom says what will happen and offers **Undo**. Click **Undo** within 10 seconds to stop it. If you leave Home before the 10 seconds end, the action runs at once; the hub never drops it silently. The other buttons only open a page, and the item stays in the queue until the cause is gone.

Table: The alerts in Needs you {#tbl:alerts widths=30,36,34}

| Alert | Meaning | What to do |
|---|---|---|
| Sandbox not ready | Evals cannot run until the sandbox is ready. | Admin › Health › **Calibrate**. |
| Calibration needed | This is a different computer, or the timing is old. | Admin › Health › **Calibrate**. |
| Gogs problem: STATE | Commits are blocked until Gogs answers again. | Admin › Gogs (@tbl:gogs-states). |
| Sign-ups refused: N in the last hour | Many sign-ups came from one computer address. | Switch off **Limits per computer address** in Admin › Site if the class shares one address. |
| Server clock jumped | The clock of the hub PC moved by itself. Running evals were paused. | Check the time of the hub PC (@sec:health). |
| Disk space is low | Under 5 GB free. Uploads and evals stop; under 1 GB the hub is read-only (O-35). | Free space or move the backup. |
| Sandbox engine disk almost full (N GB free) | Old containers and unused layers were already removed. Under 2 GB new evals pause (never zero scores) and restart by themselves (O-36). | Free space on the disk of the engine data. |
| No backup yet | A challenge is open and no backup exists. | Make a backup (`chub backup`, @sec:backups). |
| Backup is on the same disk | If this disk dies, the backup is lost too. | Point backups to a USB stick or another disk. |
| Nightly backup failed | The backup target is missing or full. | Check the backup folder (@sec:backups). |
| Sandbox timing drifted N% | The machine is slower or busier than at calibration (O-56). | Calibrate again. |
| Gogs user ids changed (N of M) | Many repository owners no longer match: was Gogs reinstalled? Nobody was blocked. | Re-link the accounts in Admin › Gogs (@sec:gogs). |

## The account menu {#sec:accountmenu}

Click your avatar (top right). @fig:user-menu shows the menu. It has your name and role, then:

- **Account**: your picture (**Choose a picture**, **Remove**), your Gogs account link, and buttons for **Change password**, **Appearance** and **Sign out**. To change your password, enter your **Current password** and a **New password**, then click **Save password**;
- **Appearance**: themes and display settings (@sec:appearance);
- **All challenges**: the challenge list;
- **Admin**: the school-wide pages (@sec:adminareas);
- **Sign out**.

![The account menu](../assets/screens/user-menu.png){#fig:user-menu width=45%}

@fig:account-gogs shows the account page. You can change your nickname once every 7 days (P-29). A picture must be a PNG, JPG, WebP or GIF of at most 5 MB and 25 megapixels. The hub makes it square and removes hidden data (P-13, P-14). A broken picture gives "This picture could not be read. Try another file."

![The account page: picture, Gogs link and buttons](../assets/screens/account-gogs.png){#fig:account-gogs width=80%}

## Themes and display settings {#sec:appearance}

Open **Appearance** in the account menu (@fig:appearance). The settings belong to your account and follow you to every PC.

![Settings, Appearance: themes, accent colour, density, text size and motion](../assets/screens/appearance.png){#fig:appearance width=95%}

- **Themes**: nine looks, each with a light or dark mode: Midnight Glass (dark, the default), Aurora (dark), Carbon (dark, black with a lime accent), Forest (dark), Sunset Synth (dark), Projector (dark, high contrast and big type for classroom screens), Ocean (light), Paper (light), Sakura (light). @fig:theme-aurora, @fig:theme-carbon, @fig:theme-paper and @fig:theme-projector show the board in four of them.
- **Accent**: the highlight colour of the theme.
- **Density**: **Comfortable** or **Compact** spacing.
- **Text size**: small, medium or large.
- **Motion**: **Full**, **Reduced** or **Off**.

The colours of the cards keep their meaning in every theme: green counted, gold best, red your own fault, grey not counted.

![The board in the Aurora theme](../assets/screens/theme-aurora.png){#fig:theme-aurora width=70%}

![The board in the Carbon theme](../assets/screens/theme-carbon.png){#fig:theme-carbon width=70%}

![The board in the Paper theme](../assets/screens/theme-paper.png){#fig:theme-paper width=70%}

![The board in the Projector theme](../assets/screens/theme-projector.png){#fig:theme-projector width=70%}

For the whole school you set the **Default theme** and **Hidden themes** in **Admin › Site** (@sec:site). Fonts and themes can also be added by editing files on the hub PC without a rebuild; that is described in the Operations and Maintenance Guide (CHUB-OPS).

## Time zones {#sec:timezones}

Times on every page are shown in the time zone of **your browser**. The hub PC has its own time zone, the **site time zone**. Eval hours and the daily commit limit follow the hub PC (O-48). When the two differ, **Control** and **Health** say so: "Times here are in your computer's time zone (…). The hub PC uses …: eval hours and the daily commit count follow the hub PC." At most schools both are the same.

## The phone layout {#sec:phone}

On a phone (narrower than 861 pixels) the tabs move to a bar at the bottom: **Home**, **Board**, **Chat**, **Images**, **Control** and **More**. **More** opens a sheet with **Groups** (group mode only), **Challenges**, **Appearance**, **Account** and **Sign out**. Home, Board, Chat and Control have a layout for narrow screens. The save bar on Control sits above the bottom bar. The labelling window says "Labeling needs a computer. You can look here, but drawing is hard on a phone." (@fig:label-phone).

![The labelling window on a phone](../assets/screens/label-phone.png){#fig:label-phone width=6cm}

## Where things are: a map {#sec:map}

@tbl:map lists every teacher page, how to reach it, and its address. Addresses help when you want to bookmark a page.

Table: Teacher pages and their addresses {#tbl:map widths=26,40,34}

| Page | How to reach it | Address (after the hub address) |
|---|---|---|
| Home | **Home** tab | `/` |
| Board, Chart, Final | **Board** tab | `/c/SHORTNAME/board` (add `?view=chart` or `?view=final`) |
| Eval detail | click a card on the board | `/c/SHORTNAME/evals/N?entrant=ID` |
| Chat | **Chat** tab | `/chat` |
| Image library | **Images** tab | `/images` |
| Groups | **Groups** tab | `/c/SHORTNAME/groups` |
| Control | **Control** tab | `/c/SHORTNAME/control` |
| New challenge | switcher › **New challenge** | `/challenges/new` |
| People, Entrants, Classes, Gogs, Site, Audit, Health | avatar › **Admin**, or Control › More tools | `/c/SHORTNAME/admin` and `/admin/classes`, `/admin/gogs`, `/admin/site`, `/admin/audit`, `/admin/health`, `/c/SHORTNAME/admin/entrants` |
| Code, Flags, Notes, Re-run, Ties and code | Control › More tools | `/c/SHORTNAME/validate`, `/validate/flags`, `/validate/notes`, `/validate/rerun`, `/validate/ties` |
| Image export | Control › More tools | `/c/SHORTNAME/data/export` |
| TV board | Control › **Show on TV** | `/tv/SHORTNAME` (signed in) or the link with `?k=…` |
| Appearance, Account | avatar menu | `/settings/appearance`, `/settings/gogs` |

`SHORTNAME` is the short name of the challenge, for example `fruit-2026`.

# People {#sec:people}

This chapter covers everything about accounts: approving and rejecting sign-ups, roles, password resets, disabling, removing and the Gogs link of a person. You need it every time a new student arrives.

## The Admin area {#sec:adminareas}

Open **Admin** from the avatar menu, or click **More tools** on the Control page. The Admin pages are school-wide: they are the same for every challenge. A tab strip shows them (@tbl:admintabs). **Control panel** at the end of the strip takes you back to Control. The **Entrants** tab belongs to one challenge, so it shows only when the address names a challenge (avatar › **Admin** with a challenge selected, or **Control › More tools**).

Table: The Admin tabs {#tbl:admintabs widths=20,50,30}

| Tab | What it is for | Chapter |
|---|---|---|
| **People** | Sign-ups, roles, passwords, disable, remove | @sec:people |
| **Entrants** | Everyone who competes in the selected challenge; baselines; TV link | @sec:integrity |
| **Classes** | The years and classes students pick from | @sec:classes |
| **Gogs** | The connection to the school Gogs server | @sec:gogs |
| **Site** | Site name, sign-up switch, themes, limits | @sec:site |
| **Audit** | Everything that was changed, by whom | @sec:audit |
| **Health** | The machine, the sandbox, backups | @sec:health |

## The People page {#sec:peoplepage}

Open **Admin › People** (@fig:admin-people). Five filter tabs sit on top: **Waiting**, **Active**, **Disabled**, **Rejected** and **All**. A number on **Waiting** shows how many sign-ups wait. A search field filters by name, login or Gogs name ("Search name, login or Gogs"). The page opens on **Waiting**; when nobody is waiting it opens on **Active** instead of showing an empty list, unless you clicked a tab yourself.

![Admin, People: the Active tab](../assets/screens/admin-people.png){#fig:admin-people width=95%}

Every person is one card with:

- the avatar and the **nickname**;
- a **Gogs** chip: green **Gogs** with a check when the Gogs account is verified (hover: "Gogs account NAME verified"), grey **Gogs unlinked** when no Gogs account is linked (the student has not started the link yet, or you unlinked it), and grey **Gogs not verified** when a code was issued but the proof is not done;
- a yellow **Maybe twice** chip when another person has the same name and class (hover: "Another person has the same name and class.", P-16);
- a status chip (**Waiting**, **Active**, **Disabled**, **Rejected**) and a role chip (**Teacher**, **Validator**, **Student**);
- for a waiting person who asked for a role other than the one shown, a blue chip such as "wants Validator";
- a grey line with the real name, login, year and class, and "joined 21h ago".

The empty lists say: "Nobody is waiting" ("New sign-ups appear here for your approval."), "No active people" ("Approve sign-ups to get started."), "Nobody is disabled" ("A disabled person cannot sign in but keeps their history."), "Nobody was rejected" ("Rejected sign-ups can apply again a few times.") and "No people yet" ("Share the site address so students can sign up.").

## Approve or reject a sign-up {#sec:approve}

A new student signs up, links the Gogs account and waits. Until you approve, the student sees "Waiting for approval" and can only edit the sign-up and verify Gogs (P-18).

**To approve** (@fig:admin-people-pending):

1. Open **Admin › People**. The **Waiting** tab lists the sign-ups. Check the **Gogs** chip. A green chip means the student already proved the Gogs account.
2. In the card, the drop-down shows the role the person asked for ("As Student"). Change it to **Student** or **Validator** if you want a different role. A request for the teacher role is saved as student (P-03); you can make a teacher later (@sec:roles-change).
3. Click **Approve**. A message says "NAME approved". The person can use the hub at once.

You may approve before the Gogs account is verified. The student cannot commit a model until the Gogs link is verified (Appendix C of the rules). To approve many people at once, use **Approve all** in **Needs you** on Home (@sec:needsyou).

![People, Waiting tab: the role drop-down, Approve and Reject](../assets/screens/admin-people-pending.png){#fig:admin-people-pending width=95%}

**To reject:**

1. Click **Reject** in the card.
2. The dialog says "Reject NAME. They see your reason." Type a **Reason (kept in the audit log)**. The button stays grey until the field has text.
3. Click **Reject**. The person sees the reason (@fig:auth-rejected), can fix the sign-up and apply again. A person may apply again up to 3 times (P-19). After that: "You have re-applied 3 times. Please ask the teacher." Sign-ups that stay pending or rejected for 30 days are deleted and the nickname is freed (P-20).

![What a rejected student sees: the reason and "fix and apply again"](../assets/screens/auth-rejected.png){#fig:auth-rejected width=70%}

You cannot approve your own account ("This is not allowed."). If the person was already decided (for example by a second teacher), the message is "This is no longer waiting for a decision."

### Close sign-ups, and sign-up limits {#sec:signup-limits}

To stop new sign-ups, switch off **Sign-ups open** in **Admin › Site**. New visitors then see "Sign-up is closed. Ask the teacher." (P-17). At most 200 sign-ups can wait at the same time; the 201st gets "Too many sign-ups are waiting. Try again later." Each computer address may send 20 sign-ups per hour (200 for the whole hub when **Limits per computer address** is off). The refused student sees "Too many sign-ups from this computer in the last hour. Wait an hour, or ask your teacher." If a whole class shares one address, switch the address limit off (@sec:site).

## Manage a person {#sec:manage-person}

Active people have a **Manage** button (@fig:admin-people-menu). It opens a menu with these commands:

@tbl:manage lists the commands of the menu.

Table: The Manage menu of a person {#tbl:manage widths=24,46,30}

| Command | What it does | Shown when |
|---|---|---|
| **Reset password** | Gives a temporary password (@sec:reset-password). | always |
| **Change role** | Student, validator or teacher (@sec:roles-change). | always |
| **Unlink Gogs** | Cuts the link to the Gogs account so it can be linked again (@sec:unlink-gogs). | the Gogs account is verified or waiting for verification |
| **Reset picture** | Removes the person's avatar. Initials are shown instead. The person is told. | the person has a picture |
| **Disable** | The person cannot sign in. History stays (@sec:disable). | always |
| **Remove** | Removes the person for good (@sec:remove-person). | always |

![A person's Manage menu](../assets/screens/admin-people-menu.png){#fig:admin-people-menu width=60%}

### Reset a password {#sec:reset-password}

There is no e-mail. When a student forgets the password:

1. Click **Manage › Reset password**.
2. The dialog says "NAME gets a temporary password and must choose a new one at the next sign-in." Click **Reset password**. (For another teacher's account the dialog also asks for **Your password**.)
3. A window **Temporary password** shows the password: "Give this to NAME." Use the copy button, or read it out. The password has 12 characters (P-06). **It is shown once.** When you close the window it is gone.
4. Click **I have copied it**.

@fig:admin-temp-password shows the window.

![The temporary password, shown once](../assets/screens/admin-temp-password.png){#fig:admin-temp-password width=60%}

All sessions of that person end. The person signs in with the temporary password and must choose a new one at once ("Your teacher gave you a temporary password. Choose your own now."), see @fig:auth-change-password. The reset is written in the audit log.

![The forced password change after a reset](../assets/screens/auth-change-password.png){#fig:auth-change-password width=60%}

### Change a role {#sec:roles-change}

Click **Manage › Change role**. The dialog says "Change the role of NAME. Teacher changes need your password." Choose the **New role** (**Student**, **Validator** or **Teacher**) and confirm. Rules:

- Student to validator only when the student has no open or paused entry. Otherwise: "This person is in a running challenge. Wait until it ends, or withdraw them first." (P-24).
- A validator who becomes a student cannot join challenges that they could see as a validator. The student sees "You had validator access to this challenge, so you cannot join it." (P-25).
- To make a teacher, or to change a teacher's role, you must type your password (P-26).
- The last active teacher cannot be demoted, disabled or removed, and nobody can do this to their own account. The message is "At least one active teacher is required." (P-04).
- The change is live at once. The page of the person reloads on the next click (P-23).

**An extra teacher.** Use **Change role › Teacher** on an active person, or let IT run `chub` with the command `make-teacher` on the hub PC (P-03). Several teachers are allowed. Any teacher may demote another one; the password is asked.

**Validators.** A graduated student who signs up as a validator: approve them with the role **Validator**. Validators see the code, flags, notes and audit re-runs, and can send photos for the ground truth. They never see the final pool, the settings or the approvals (@sec:validator-photos).

### Unlink Gogs {#sec:unlink-gogs}

Use this when a student linked the wrong Gogs account, or a Gogs account must move to another hub account. Click **Manage › Unlink Gogs**. The dialog says "NAME loses the link to their Gogs account and must link and verify again. Their entries keep their repositories until then. Type your own password to confirm." The card then shows **Gogs unlinked**. A Gogs account linked to another hub account is refused at sign-up with "This Gogs account is linked to another hub account. Ask the teacher." (G-05).

### Disable and enable {#sec:disable}

**Manage › Disable** ends all sessions of the person at once. The person cannot sign in ("This account is disabled. Ask the teacher."). The person's model is skipped in evals and the person is hidden from the student board (P-21). All history stays. On the **Disabled** tab, **Enable** brings the person back.

### Remove a person {#sec:remove-person}

**Manage › Remove** (or **Remove** on a disabled person) removes the person for good. The dialog asks for **Your password** and for typing the person's nickname ("Type NAME to confirm"). The text warns: "In finished challenges they will show as "Removed user": export the results CSV first (Control panel → Export) if you need their name on record. Open entries are withdrawn."

- A waiting or rejected person who never wrote a chat message is deleted outright. Everyone else becomes "Removed user #ID": the history stays, the login is blocked (P-27, P-28).
- The person must not be in a running challenge. Otherwise: "This person is in a running challenge. Wait until it ends, or withdraw them first." Withdraw the person first in **Admin › Entrants** (@sec:entrants).
- Export the grades CSV first if you need the real name in finished results (@sec:csv).

## Messages on the People page {#sec:people-messages}

@tbl:people-msgs lists the messages of the People page.

Table: Messages of the People page {#tbl:people-msgs widths=40,30,30}

| Message | Cause | What to do |
|---|---|---|
| This is no longer waiting for a decision. | The sign-up was already approved or rejected. | Reload the page. |
| This is not allowed. | You tried to approve your own account, or to disable a person who cannot be disabled. | Use another teacher account. |
| This role is not valid. | A role other than student or validator was chosen when approving. | Choose **Student** or **Validator**. |
| Please give a reason. | The reject reason is empty. | Type a reason. |
| The password is wrong. | You typed your own password wrongly. | Type it again. |
| At least one active teacher is required. | You tried to demote, disable or remove the last teacher, or yourself. | Make another teacher first. |
| This person is in a running challenge. Wait until it ends, or withdraw them first. | The person has an open or paused entry. | Withdraw the entry in Admin › Entrants. |
| User not found. / Not found. | The person was removed in the meantime. | Reload. |

# Classes {#sec:classes}

This chapter explains the list of years and classes that students pick from when they sign up. You need it once, and again when a new school year starts.

Open **Admin › Classes** (@fig:admin-classes). The page title is **School classes**. The hint says: "Students pick their class when they sign up. Switch a class off when it is over."

![Admin, Classes: add a class and switch classes on and off](../assets/screens/admin-classes.png){#fig:admin-classes width=95%}

**To add a class:**

1. Type the **Year** (the year the class started, a number; the field starts with this year).
2. Type the **Class name**, for example `3-B` (at most 30 characters).
3. Click **Add**. The class appears in the list, newest year first.

**To switch a class off or on:** use the switch at the end of the row. It says **Open** or **Closed** ("Class NAME open for sign-up"). A closed class no longer appears in the sign-up form. Students who already belong to it stay in it. There is no delete button; close a class instead.

The year is stored as a **cohort**, so a class that moves up a grade needs no edits (P-12). A student picks only from open classes: "Choose a class from the list." appears if a closed or unknown class is sent. Adding the same year and name twice gives "This class already exists." With no class yet, the list says "No classes yet. Add the first one above." Without any class, the sign-up form says "Your teacher has not added classes yet. You can leave this empty." Add the classes before the students sign up, so that every student has one.

> **Note:** A challenge can limit who may join to certain years and classes (setting `join_filter`, E-02). Version 1.0 has no field for it on the Control page. By default every active, verified student may join.

# Images {#sec:images}

This chapter covers the image library: how to get photos in, how to label and review them, and how to send them to the pools that a challenge uses. It is the biggest job before a challenge, and you need all of it. Plan most of your preparation time here.

## Why the images matter {#sec:why-images}

The quality of the challenge depends on the images. Each image has **labels**: boxes with a class (for example "apple"). The hub compares the boxes that a student model finds with your boxes. Every image belongs to a **pool** of one challenge (@tbl:pools).

Table: The three pools {#tbl:pools widths=14,38,48}

| Pool | Who sees it | Used for |
|---|---|---|
| **Sample** (public) | Students see these images in **Check repo** and in the student kit. | Students test that their model runs. Scored never. |
| **Live** | Students see eval images only if you allow it (@sec:reveal). | Scored in every eval. Each eval takes N images from this pool. |
| **Final** (hidden) | Nobody until you finalize (and only if you allow it). | Scored once, after the end. Decides the final ranking. |

Rules that protect the fairness (the "guards"):

- Only **reviewed** images can go into a pool.
- Near-duplicate photos (nearly the same picture) always stay together in one pool, because a model that saw one could recognise the other (D-14).
- An image that was already used in a live eval or shown to students can never go to **Final** (I-07, D-34).
- Photos sent by a validator need your written reason before they can go to **Final** (V-09).
- The Final pool is locked when the challenge ends (D-40).

How many images? The hub will not open a challenge unless the **Live** pool has at least N reviewed images (N = **Images per eval**) and the **Final** pool has at least 1 (L-01). It advises: Live of at least 5 × N, Final of at least 150, Sample of at least 10 (@tbl:poolwarn). Every class should appear in the Live and Final pools. With few images the evals repeat the same pictures and students can learn them.

## The library page {#sec:library}

Click the **Images** tab (@fig:lib-overview). The page has a folder tree on the left and the pictures on the right.

![The image library: folder tree, filters and the photo grid](../assets/screens/lib-overview.png){#fig:lib-overview width=95%}

### The folder tree {#sec:folders}

- **All images**: every picture that is in the library.
- **Unsorted**: pictures that are in none of your folders and in no pool. New uploads land here (D-51).
- **Validator photos**: pictures that validators sent, waiting for your decision. A badge shows "N new" (@sec:validator-photos).
- **Challenges**: each challenge has a row with its picture count ("· draft" after the name of a draft) and three rows below it: **Sample · public**, **Live · evals** and **Final · hidden** (with a lock). Click a row to see those pictures.
- **My folders**: your own folders, for example "Kitchen photos". **New folder** makes one. A pencil icon renames a folder and a bin icon deletes it.

Folders are only views, nothing is copied. A picture can be in several folders and in a pool at the same time. Deleting a folder only removes the folder: its pictures stay in the library, in **Unsorted** unless they are in a challenge (D-52). Folder names have 1 to 60 printable characters, must be different ignoring upper and lower case, and at most 200 folders are allowed (D-50). A bad name, a name that is taken or too many folders gives the short messages "Bad name", "Folder exists" and "Too many folders".

On a phone the tree is folded behind a button "Folders: NAME".

The library shows pictures that are in the inbox, labelling, review or accepted states. Retired, rejected, quarantined and purged pictures are hidden (D-49).

### Filters, search and the grid {#sec:grid}

Above the grid are four filter buttons with counts: **All**, **Not labeled**, **Needs review** and **Reviewed**, and a search field "Search name or tag". Click a filter again to clear it. (@tbl:labelstatus explains the three states.) The grid shows 96 pictures at first and loads more as you scroll (or press **Show more**).

Table: The label states of a picture {#tbl:labelstatus widths=20,80}

| State | Meaning |
|---|---|
| **Not labeled** | No label yet, or only a pre-label made by a model (D-42, D-54). |
| **Needs review** | The latest label was made or imported by a person and no one has accepted it yet. |
| **Reviewed** | The latest label is accepted. Only these pictures can go into a pool. |

Each picture tile shows the thumbnail, the file name, the label state, a tag for its pool ("Live", "Final" with a lock, "+1" when it is in more pools) and the number of boxes. When the folder is empty you see "No images here yet". With a filter that matches nothing you see "Nothing matches" and "Change or clear a filter."

### Selecting pictures {#sec:select}

Most actions work on selected pictures (@fig:lib-selected). You select in these ways:

- Click the **round check** on a picture (it shows when you hover, and always while something is selected).
- Once one picture is selected, a plain click **anywhere** on a tile adds or removes it.
- **Ctrl+click** (Cmd+click on a Mac) toggles one picture at any time.
- **Shift+click** selects a range.
- **Drag a rectangle** over many pictures, starting on empty space or on a tile.
- **Ctrl+A** selects every picture of the open folder, filter and search, not only the ones you scrolled to: the bar says "128 selected" (D-59).
- **Esc** clears the selection. Changing the folder, the filter or the search also clears it.
- The arrow keys move between tiles; **x** toggles the tile that has the focus.

With **nothing** selected, a click on a picture opens the labelling window. You can also drag selected pictures onto a folder or onto a pool in the tree to move or send them.

![Three pictures selected: the action bar at the bottom](../assets/screens/lib-selected.png){#fig:lib-selected width=95%}

While pictures are selected, a bar at the bottom shows "N selected" and the actions: **Label them** (opens the labelling window and steps through your selection), **Mark reviewed**, **Send to** (a challenge, a pool and **Send**), **Move to folder**, **Remove** and **Clear**. In the **Validator photos** folder the bar shows **Accept** and **Reject** instead.

## Upload photos {#sec:upload}

1. Click **Upload photos** (@fig:lib-upload). You can also drop picture files anywhere on the library page ("Drop photos to upload them").
2. Optional: type **Tags for this batch**, comma separated, for example `street, night`.
3. Drop the files in the box "Drop pictures here", or click **Choose files**. The box says "JPEG, PNG, WebP, HEIC. Up to 40 MB each. Zips go to Import."
4. Three files go up at a time. Each row shows a progress bar and then the result:
   - **New**: stored. Extra chips can follow: "Like #N" (a near-duplicate of picture N; hover: "Near-duplicate, distance D. They stay in the same pool."), or a warning from @tbl:imgwarn.
   - **Same as #N**: an exact copy of picture N. It is not stored twice.
   - A red message: the file failed.
5. The top shows the totals: "N new", "N already here", "N failed", "N left". Click **Done**.

New pictures are put in **Unsorted**. If one of **My folders** is open while you upload, they go into that folder as well ("New photos are put into the folder "NAME".").

![The upload dialog](../assets/screens/lib-upload.png){#fig:lib-upload width=85%}

What the hub does to every picture (D-01 to D-13): it finds the real format from the file content, not from the name. It turns the picture to the right way up (camera rotation applied once), converts it to normal colours (sRGB), removes hidden data including the GPS place, flattens transparency onto white, keeps only the first frame of animated pictures, and stores it as a JPEG with the long side at most 1920 pixels. The stored copy is never changed again.

Table: Warnings on a new picture {#tbl:imgwarn widths=36,64}

| Chip | Meaning |
|---|---|
| Rotated by camera data | The picture was turned using the camera's orientation. |
| Looks like another image | A near-duplicate of another picture (D-14). |
| Needs a second look | Some label lines of this picture were dropped (an import with a bad class, or a validator's label file); the picture waits for review (D-23). |
| Very small picture | 32 to 63 pixels on the short side (D-03). |
| Very wide or tall | An aspect ratio above 8:1. |
| First frame only | An animated picture; only its first frame is used. |
| Transparency removed | Transparency was flattened onto white. |
| Near-duplicates split on purpose | You accepted that near-duplicates sit in different pools. |

@tbl:imgerr lists the messages for refused pictures.

Table: Messages when a picture is refused {#tbl:imgerr widths=42,58}

| Message | Cause and fix |
|---|---|
| Use a JPG, PNG, WebP, GIF or HEIC picture. | The file is not a picture of an allowed type. Convert it. |
| This picture is damaged or incomplete. Try another file. | The file is cut off or broken (D-01). |
| This picture is too small. | Under 32 pixels (D-03). |
| The image is too large (max 100 megapixels / 40 MB). | Make the picture smaller before uploading (D-02). |
| This phone picture format is not supported here. Use JPG or PNG. | HEIC or AVIF cannot be read on this hub. |
| This picture took too long to read. Try a smaller one. | The decoder gave up after 20 seconds. |
| This picture could not be read. Try another file. | The image helper process failed. |
| Use Import for zip files. | A zip was dropped on **Upload**. Use **Import YOLO zip**. |
| Too many uploads. Try again later. | Upload rate limit. |
| The upload is empty. / The upload is too large. | An empty file, or a file over the size limit. |
| The disk is almost full (under 5 GB free). Uploads and evals are stopped until space is freed. | Free disk space (O-35). |

## Import a labelled YOLO zip {#sec:import}

If you already have photos with YOLO labels, import them in one step. A YOLO zip has an `images/` folder and a `labels/` folder, and may have a `data.yaml` with the class names. The limit is 2 GB.

> **Tip:** Make the challenge first (@sec:wizard). The import needs the challenge, because it matches the class numbers of the zip to the classes of the challenge. After the import, use **Split automatically** (@sec:send) to put the pictures into the pools in one click.

1. Click **Import YOLO zip** (@fig:lib-import-1). A window opens. At **Match classes of** choose the challenge ("The class ids in the zip are matched to this challenge's classes."). With no challenge you see "Create a challenge first: a zip import needs its class list."
2. **Step 1: Choose the zip.** Drop the zip or click **Choose zip**, then click **Read the zip**. The hub reads the zip and shows a report. Nothing is saved yet.
3. **Step 2: Check the report and match classes** (@fig:lib-import-2). Read the tiles: **Images**, **With labels**, **Without labels**, **Labels without image**, **Empty labels**. A yellow box **Look at this** lists problems (@tbl:importwarn). **Show example lines** shows lines of the label files that had problems. Blue chips show tags: the subsets of the zip (such as `train`) become tags.
4. Under **Classes**, each class number that has boxes is shown with its name from `data.yaml` and its box count. Choose, for each, the class of your challenge or **Leave out**. The hub proposes a match by name. If the zip has no class names: "The zip has no class names. Choose what each number means."
5. Click **Import N images**. **Cancel import** throws the upload away.
6. **Step 3: Import** (@fig:lib-import-3). A progress bar shows "x/y". When it is done you see the tiles **New**, **Already here**, **With boxes**, **No object**, **To review**. Click **Review imported images**.

![Import, step 1: choose the zip](../assets/screens/lib-import-1.png){#fig:lib-import-1 width=85%}

![Import, step 2: the report and the class matching](../assets/screens/lib-import-2.png){#fig:lib-import-2 width=85%}

![Import, step 3: done](../assets/screens/lib-import-3.png){#fig:lib-import-3 width=85%}

Imported labels are **Needs review**, not **Reviewed**. You must still look at them (@sec:mark-reviewed).

Table: Warnings in the import report {#tbl:importwarn widths=50,50}

| Text | Meaning |
|---|---|
| N pictures appear twice; each is stored once. | Duplicates inside the zip (D-15). |
| N images match more than one label file; they stay unlabeled. | The pairing is unclear (D-18). |
| N images are too large and are skipped. | Over the size limit. |
| N files have unsafe names and are skipped. | Names like `../x` are never used (D-16). |
| N system files are ignored. | `__MACOSX`, `._*`, `Thumbs.db` (D-19). |
| N lines use an unknown class and are dropped. | A class number outside the list; the picture goes to **Needs review** (D-23). |
| N lines have the wrong number of columns and are dropped. | Only 5 columns, or 6 with a confidence value, are accepted (D-25). |
| N lines have a broken number and are dropped. | A number that is not valid. |
| N boxes have no size and are dropped. / N boxes are smaller than 2 pixels and are dropped. | Zero-size or tiny boxes (D-27). |
| N outlines were turned into boxes. | Segmentation lines became their bounding box (D-24). |
| N lines had a confidence value; it is ignored. | A sixth column (D-25). |
| N boxes were trimmed to the picture. / N values were trimmed to the picture. | Values slightly outside 0 to 1 were clipped (D-26). |
| N pictures were rotated from camera data | The labels are assumed to match the rotated picture. Check a few; use **Flip** in the labelling window if they do not (D-10). |

@tbl:importerr lists the messages when an import fails.

Table: Messages when an import fails {#tbl:importerr widths=44,56}

| Message | Cause and fix |
|---|---|
| This zip is damaged or not a zip. | Make the zip again. |
| The zip has too many files (limit N). | Split it into several zips. |
| The zip is password protected. Remove the password and try again. | Encrypted zips are not accepted (D-17). |
| The zip unpacks to more than the allowed size. / The zip looks unsafe (it unpacks far too large). | A zip bomb check failed. |
| A file in the zip is damaged: NAME. | A file in the zip fails its checksum; the import stops and nothing is saved. |
| A file in the zip is too large. | A member of the zip is over the size limit. |
| Map every class (or choose to drop it). / Map the classes first. | At least one class number has no choice. |
| This import is already running. | You pressed **Import** twice. |
| The uploaded zip is gone. Upload it again. | The hub lost the temporary copy (for example after a restart). |
| Choose the challenge whose classes to use. | No challenge was chosen. |

If the hub restarts during an import, press **Import** again: pictures that were already stored are skipped (D-30).

## The labelling window {#sec:labeling}

The labelling window is where you draw boxes and accept them. Open it by clicking a picture (with nothing selected), or by selecting pictures and clicking **Label them**. It opens over the library (@fig:label-window). To go back, press **Esc** or the **×** button.

![The labelling window: class chips, boxes, the crosshair, the shortcut bar](../assets/screens/label-window.png){#fig:label-window width=95%}

The top row shows the file name, "3 / 48 · folder · 1920 × 1280" (the position in your selection and the size), the **class chips**, a drop-down with the challenge whose classes are used, the state chips and the tool buttons.

- **Class chips**: one per class of the challenge, numbered 1 to 9, each in its own colour. The active class gives the crosshair its colour. If the picture already has boxes of classes that the chosen challenge does not know, the window switches to a challenge that has them all.
- State chips: the picture status (for example **Accepted**), **Reviewed** or **Not reviewed**, **Model** (the boxes are a pre-label from a model: "These boxes come from a model. Nothing counts until you save them."), and **Unsaved**.
- Tools: **Undo**, **Redo**, **Zoom out**, the zoom in per cent, **Zoom in**, **Fit**, **Draw a box with the keyboard**, **Copy boxes from the previous image**, **Boxes and versions** (the side panel), **Keyboard shortcuts** and **Close**.

At the bottom are the shortcut hints, the position, **Save**, and the big button **Approve & next** (with the key **Enter**). On a picture without any box the button says **Approve (no objects) & next**: you accept that the picture contains nothing to find. That is a valid and useful negative example.

### Drawing and editing boxes {#sec:boxes}

- **Draw:** press and drag anywhere. A drag always draws a new box, also on top of another box, so you never move a box by accident. Boxes smaller than 6 screen pixels (or 3 picture pixels) are refused with "Too small. Drag a bigger box."
- **Select:** click a box. The smallest box under the cursor is chosen.
- **Move or resize:** a selected box has nine handles (four corners, four edge middles and the centre). A handle near the cursor lights up and "catches" within 14 pixels; the tip says "corner caught — drag to resize", "edge caught — drag to resize" or "centre caught — drag to move".
- **Delete:** right-click a box, or select it and press **Delete**.
- **Class:** press 1 to 9, or click a chip. With a box selected, this also changes the class of the box.
- **Zoom and move the view:** mouse wheel (around the cursor), **+** and **−**, **0** to fit. Hold **Space** and drag, or drag with the middle mouse button, to pan. A small overview picture shows where you are when zoomed in.

@tbl:labelkeys is the complete list of keys. Press **?** in the window to see it.

Table: Keys and mouse in the labelling window {#tbl:labelkeys widths=30,70}

| Key or mouse | What it does |
|---|---|
| 1 to 9 | Pick the class (also changes the class of the selected box) |
| drag | Draw a new box |
| click | Select a box |
| right-click | Delete the box under the cursor |
| Delete or Backspace | Delete the selected box |
| Ctrl+Z, Ctrl+Y (or Ctrl+Shift+Z) | Undo, redo (one history per picture for the whole session) |
| ← and → | Previous and next picture (saves first) |
| Enter | Approve (save as reviewed) and go to the next picture |
| Ctrl+Enter | Save and mark reviewed, stay on the picture |
| Ctrl+S | Save |
| Ctrl+D | Copy the boxes of the previous picture (of the next one on the first picture). Boxes of classes that this challenge does not have are skipped ("N boxes copied from #ID", "N skipped (class not in this challenge)."). |
| mouse wheel, + and − | Zoom |
| 0 | Fit the whole picture |
| Space and drag, or middle button | Move the view |
| N | Draw a box with the keyboard: arrow keys move it, Shift and arrow keys resize it, **Enter** keeps it, **Esc** cancels. 1 to 9 pick the class. |
| I | Open or close the side panel |
| ? | Show this list |
| Esc | Close the window (asks if something is unsaved) |

### The side panel {#sec:label-panel}

Press **I** or click **Boxes and versions** (@fig:label-window-drawer). The panel has:

- **Pre-label with a model** (teacher only): runs the challenge's baseline model on this picture and saves its boxes as version v0 "model". They never count as reviewed until a person saves them. It works only for a picture without labels ("This image already has labels. Pre-labels are only written to images without labels."). While it runs: "The baseline model is running. This can take a minute." On success: "Pre-labels added as v0 (model). Check them, then save." If the model finds nothing: "Nothing was saved: the model found no boxes or the image already has labels." If it fails: "The model could not pre-label this image: REASON. Nothing was written." with **Retry**. The reason can be "No baseline model to compare with": upload a baseline first (@sec:baselines).
- **More** menu: status actions (@tbl:imgstatus) and, when the picture has labels and nothing is unsaved, **Flip left-right**, **Flip up-down**, **Turn right 90°**, **Turn 180°**, **Turn left 90°**, and **Apply camera rotation** when the picture had a camera rotation.
- **Boxes**: the numbered list. Click a number to select the box; a drop-down changes its class; the cross deletes it.
- **Check these**: warnings: "Box N is too small to score" (under 2 pixels), "Box N is tiny" (under 8 pixels), "Boxes N and M are the same" (overlap of 90 per cent or more with the same class), "Boxes N and M overlap with different classes" (D-44). Click a line to select that box. Boxes under 2 pixels block the review: "N boxes cannot be saved for review (marked red)."
- **Versions**: every save makes a new version (v1, v2, …) with a state chip: **Saved**, **Reviewed**, **Used in an eval** (frozen), **Older**. **Use** copies an old version as the newest one ("Version N copied as the newest version"). It is disabled while you have unsaved changes ("Save or undo your changes first").

![The side panel: boxes, warnings, versions and pre-label](../assets/screens/label-window-drawer.png){#fig:label-window-drawer width=95%}

Table: Status actions in the side panel (More menu) {#tbl:imgstatus widths=26,44,30}

| Action | Effect | Needs a reason |
|---|---|---|
| **Start labeling** | Inbox to labelling | no |
| **Send to review** | Labelling to review | no |
| **Send back to labeling** | Review to labelling | no |
| **Reject image** | "The image leaves every pool." | yes |
| **Reconsider** | A rejected picture goes back to the inbox | no |
| **Quarantine** | "Hidden for a privacy problem; deleted after 30 days." (V-11) | yes |
| **Release** | A quarantined picture comes back | no |
| **Take back from accepted** | "It leaves every pool and goes back to labeling." | yes |
| **Retire** | "Past evals keep it; no new eval uses it." | yes |
| **Restore** | A retired picture comes back | no |

### Saving, reviewing, and what can go wrong {#sec:label-save}

Every box change is kept in the window. **Save** (Ctrl+S) stores a new version. **Approve & next** (Enter) stores it and accepts it as **Reviewed**, then opens the next picture. Moving with the arrows saves first. Closing with unsaved boxes asks: **Leave without saving**, **Save and leave**, or **Cancel** ("You changed boxes on this image and did not save.").

Every five seconds the window also keeps your unsaved boxes in the browser. After a crash, a closed tab or a sign-out, you see "Unsaved boxes from HH:MM were kept in this browser." with **Restore** and **Discard** (D-38). A browser warning appears if you close the tab with unsaved changes.

@tbl:labelerr lists the messages of the labelling window.

Table: Messages in the labelling window {#tbl:labelerr widths=44,56}

| Message | Cause and fix |
|---|---|
| Someone else saved first (Version N was saved while you were editing. Keep yours as a newer version, or load theirs.) | Two people edited the same picture (D-36). Choose **Keep mine as new version** or **Load theirs**, or **Cancel**. Both counts of boxes are shown. |
| Someone else saved these labels. Load theirs or keep yours as a new version. | The same, as an error text (`stale_base`). |
| Final labels are locked (The final pool is frozen. Changing it needs a reason and is logged.) | The picture is in the Final pool of a challenge that ended. Type a reason to unfreeze; the change is audited (D-40). |
| The final pool is locked (the challenge ended). | Same cause, from the send or revert command. |
| A box is not valid. / Some boxes are not valid. | A box is under 2 pixels or outside the picture. Fix the red boxes. |
| Unknown class. | A box has a class that the challenge does not have. Choose another challenge or class. |
| Too many boxes on one image. | Over the limit. Remove boxes. |
| This image has no labels yet. | You tried to review a picture without labels. Approve it as "no objects" or draw boxes. |
| This image cannot be edited now. | The picture is rejected, retired or quarantined. Restore it first. |
| Model pre-labels must be saved by a person before review. | Save the pre-labels (after checking them) first. |
| That label version does not exist. | The version list was out of date. Reload. |
| Labels already exist for this image. | Pre-label works only on unlabelled pictures. |
| The file is missing on the server. | The stored picture is gone. Tell IT; restore from backup. |

## Mark pictures as reviewed {#sec:mark-reviewed}

Only reviewed pictures can go into a pool. There are two ways:

1. Review each picture in the labelling window with **Approve & next**. This is the careful way, and the best one for the Final pool.
2. Select pictures (for example with **Ctrl+A** in the filter **Needs review**) and click **Mark reviewed**. Use this when you checked the labels in another tool, or after a quick look at the imported labels. The message says "N image(s) marked reviewed." and, if some were skipped, "N skipped (no labels yet, a model pre-label, or boxes to fix)."

> **Warning:** **Mark reviewed** accepts the labels without looking at them. A wrong ground-truth box gives wrong scores to every student. Look at a sample of the imported pictures first.

Bulk review skips pictures without a person's or imported label, pictures with only a model pre-label, pictures that cannot be edited and pictures with boxes that cannot be saved (D-55).

## Send pictures to a pool {#sec:send}

1. Select reviewed pictures.
2. In the bottom bar, choose the **challenge** and the **pool** in the two drop-downs after **Send to**, then click **Send**. The pool list has **Sample (public)**, **Live**, **Final (hidden)** and, for a draft or scheduled challenge, **Split automatically**. (A draft challenge shows "· draft" after its name.)
3. A message says "N image(s) sent to CHALLENGE · POOL." and, if some were already there, "N were already there."

You can also drag the selected pictures onto a pool row in the folder tree.

**Split automatically** (draft or scheduled challenge only) does what the wizard does: Sample 10 pictures (at most a quarter of all), Final about one third, Live the rest. Live always keeps at least one picture and every class stays in Live; every class is in Final when two groups of look-alike pictures hold it (L-39). The same pictures always give the same split for the same challenge (L-40). Pictures that are already in a pool stay where they are and count toward the targets (L-41). The message says "N photo(s) split into CHALLENGE: S Sample, L Live, F Final." and "N skipped (already in a pool, not reviewed, or a contributor's own)." For an open challenge it is not offered; the message "Split automatically works while the challenge is a draft. For an open challenge choose a pool." explains why (L-36).

Near-duplicate photos move as one unit and are never split (L-37). Pictures that were used, shown, demoted, or sent by a validator never go to Final (L-38).

### When some pictures are refused {#sec:guard}

The send is **all or nothing**: if any picture is refused, none are sent, so a pool never gets half a selection (D-56). A window **Some images cannot go into this pool (see the list)** lists each refused picture with the reason (@fig:lib-send-refused). Below it: "Nothing was sent. Fix the pictures below or choose an option." Choose one of the buttons:

- **Send the N others**: sends the rest of your selection (D-60).
- **Move the whole group**: moves the near-duplicate group together into this pool.
- **Keep them apart anyway**: accepts that near-duplicates are in different pools. The pool warning stays.
- **Allow for final**: for a validator's picture in the Final pool; you must type a reason, and it is logged.
- **Close**.

![Send to: the list of pictures that cannot go into the pool](../assets/screens/lib-send-refused.png){#fig:lib-send-refused width=85%}

@tbl:guard explains the reasons in the list.

Table: The reasons in the refusal list {#tbl:guard widths=46,54}

| Reason | Meaning |
|---|---|
| Not accepted with a reviewed label yet. | Review the picture first. |
| Its contributor is competing in this challenge. | A validator who now competes cannot supply pictures to this challenge (V-08). |
| The final pool is locked. | The challenge ended (D-34). |
| Already used or shown, so it can never be final. | The picture was in a live eval or revealed (I-07). |
| Contributed by a validator. Needs your reason for final. | Use **Allow for final** (V-09). |
| Near-duplicates are in another pool: #ID (POOL) | A look-alike is in another pool of this challenge. |

### Pool warnings {#sec:poolwarn}

When you open a challenge row or a pool row in the tree, a strip above the grid shows how many pictures are usable in each pool ("Sample · 8 usable", …) and either **Pools look fine.** or a yellow button "N warning(s)". Click it to read the list. A red mark **blocks opening** says the challenge cannot open until you fix it. The **Setup checklist** on Control shows the same items (@sec:checklist-card).

Table: Pool warnings {#tbl:poolwarn widths=52,12,36}

| Warning | Blocks opening | What to do |
|---|---|---|
| Live pool has H usable images; each eval needs N. | yes | Add reviewed images to Live, or lower **Images per eval** (L-01). |
| Live pool is too small to rank fairly (H, need M). | yes | The pool is below max(10, N/2) images (I-01). Add images. |
| The final pool is empty. | yes | Put at least one reviewed picture in Final (better 150). |
| Live pool has H images; N or more is comfortable. | no | Under 5 × N: evals repeat pictures. Add more. |
| Final pool has H images; N or more is better. | no | Under 150. Add more for a fair final ranking. |
| Sample pool has H images; students see up to N. | no | Under 10 sample pictures. |
| Live pool has no example of: CLASSES. | no | Add pictures that show these classes (I-10). |
| Final pool has no example of: CLASSES. | no | The class cannot count in the final (F-20). |
| N near-duplicate groups sit in different pools. | no | Move each group into one pool. |
| N live images look like final images. | no | Students could learn the final from them (I-12). Check the pairs. |
| N images belong to someone who competes. | no | They are left out automatically (V-08). |
| N images in pools cannot be used yet. | no | Not reviewed, or removed. Review or replace them. |

## Move and remove pictures {#sec:move}

- **Move to folder** (bottom bar): a menu with **My folders** and **New folder**. A message says `N image(s) are now in "NAME"`. Inside one of your folders, a move takes the pictures out of that folder and puts them into the target (D-53). Unknown or purged pictures are skipped and reported.
- **Remove** (bottom bar) opens "Remove N image(s)" with up to three choices. **Take them out of the folder "NAME" (they stay in the library)** and **Take them out of the POOL pool (they stay in the library)** appear when you are inside a folder or a pool. **Delete the images** is always there; it asks for a **Reason**. Pictures that an eval already used are kept out of sight as "retired"; the others are erased for good (D-33, D-57). The message says "Deleted: N erased, N retired (still used by evals)." and "N skipped." for pictures in a locked Final pool.

Taking a picture out of the **Live** pool of a running challenge is allowed; past evals keep it (I-03). A label that you fix later is used by future evals only; past evals change only when you **Re-score** (@sec:repair, I-04).

## Validator photos {#sec:validator-photos}

Validators can send photos that might become ground truth. Each batch needs a ticked consent box ("I took these photos myself (or may share them), and they show no private information."). The photos wait in the folder **Validator photos** (@fig:lib-validator-photos). **Home › Needs you** counts them ("N images in the GT inbox").

![The Validator photos inbox](../assets/screens/lib-validator-photos.png){#fig:lib-validator-photos width=95%}

A tile in this folder shows the contributor, a red **No consent** chip when the box was not ticked, and the buttons **Accept** and **Reject**. Select several and use **Accept** or **Reject** in the bar. **Reject** asks for a reason that the validator sees ("Reject N contribution(s). The validator sees your reason."). Accepted photos move on to labelling; the validator only ever sees "received", "accepted" or "rejected", never the pool (V-06). A photo that is a copy of an existing picture is merged and the validator sees only "received" (V-05).

For a privacy problem (a face, a house number) use **Quarantine** in the side panel of the labelling window: the picture is hidden at once and deleted after 30 days; the validator only sees a rejection (V-11). Validators send up to 200 photos a day, 40 MB each, and at most 1000 can wait (V-01). A photo from a validator who later competes in the same challenge is left out of that challenge automatically (V-08).

## Export a pool as a YOLO zip {#sec:export}

To use your labelled pictures elsewhere (for example to train a baseline), open **Control › More tools › Export** or click **Export YOLO zip** in the pool strip (@fig:data-export). The page **Export a pool** says "A zip in YOLO format: images, labels and a data file." Choose the **Pool** (with the usable count), the **Label version** (**Latest reviewed**, **Newest saved** or **A version number**) and click **Download N images**. A pool without usable pictures says "This pool has no usable images." Exporting the Final pool is logged ("Exporting the final pool is logged.", A-07).

![The export page and the storage tiles](../assets/screens/data-export.png){#fig:data-export width=95%}

Under **Storage** you see the number of images, the size of the pictures, the free disk and the used disk. At 80 per cent a chip says **Disk is getting full** (D-48).

# Making a challenge {#sec:wizard}

This chapter shows how to make a new challenge with the wizard, and how to copy an earlier one. You need it before every competition.

A new challenge always starts as a **draft**. Students cannot see a draft. You set it up, check it and press **Open** when it is ready (@sec:lifecycle).

## The three steps {#sec:wizardsteps}

Open the wizard in one of these ways: the challenge switcher › **New challenge**, **Control** on a hub with no challenge yet, or the address `/challenges/new`. The title is **New challenge** and a strip shows the three steps: **Name and type**, **Classes**, **Dates and images** (@fig:newch-1, @fig:newch-2, @fig:newch-3). **Back** and **Next** move between them. **Cancel** on the first step returns to the challenge list.

### Step 1: name and type {#sec:wiz1}

![Wizard step 1: name, who competes, start from](../assets/screens/newch-1.png){#fig:newch-1 width=90%}

- **Name**: the title students see, at most 80 characters, for example `Fruit Detect 2027`. The hub makes the **short name** from it: lowercase letters, digits and dashes (`fruit-detect-2027`). The line "Address: /c/fruit-detect-2027" shows it. Click **change** to edit the short name yourself, and **done** to close the field. A short name has 3 to 40 characters, with letters or digits at both ends. A bad one shows "Short name: 3–40 lowercase letters, digits and dashes."; a used one shows "This short name is already used." The short name is used in the address and in the default repository name `tv-SHORTNAME` that students push to.
- **Who competes?** Choose **Each student alone** ("Every student pushes to their own Gogs repo.") or **Teams** ("Teams of 2–4; the leader pushes to the team's Gogs organization."). This cannot change after the challenge opens (GR-01). To change it later, duplicate the challenge (@sec:duplicate).
- **Start from**: **Empty challenge (defaults)** or **Copy setup of TITLE**. A copy brings the task text, classes, repository names, mode and all settings. It does not bring dates, entrants, groups, image pools or evals.

**Next** stays grey until the name is valid and the short name is free.

### Step 2: classes {#sec:wiz2}

![Wizard step 2: classes as chips and the task text](../assets/screens/newch-2.png){#fig:newch-2 width=90%}

**What should the models find?** Type a class name and press **Enter**. Each class becomes a chip with a number. The number is the **class id** that the model must output. The first class is id 0. "The number is the class id the model must output (first = 0). Drag a chip to change the order." You can also move a chip with its small arrows ("Move NAME earlier / later") and remove it with its cross.

- A class key uses letters, digits, dash, dot and underscore, up to 40 characters. Otherwise: "Use letters, digits, dash, dot and underscore (up to 40)."
- The same key twice: "NAME is already in the list." More than 100 classes: "At most 100 classes."
- With no class, **Next** stays grey: "Add at least one class so students know what to detect."
- The class order cannot change after the challenge opens (I-17), because models output numbers.

**Task for students (optional):** the text that students read on the challenge page, up to 5000 characters in the wizard, for example "Find every cup, can and bottle on the table photos. One tight box per object." You can write more, in Markdown, later on the Control page.

### Step 3: dates and images {#sec:wiz3}

![Wizard step 3: how long, and which image folder](../assets/screens/newch-3.png){#fig:newch-3 width=90%}

**How long?** Choose **1 week**, **2 weeks**, **1 month** or **Pick a date…**. The end is always 18:00 (your computer's time) on that day. The line says "Starts when you press Open · ends THU 18:00" and "You can change the end later in Control." A date in the past gives "Pick a day in the future."

**Images:** choose a library folder from the drop-down ("Choose a library folder"). The folders listed are your own folders, **Unsorted**, **All images** and challenges. After you choose, the line says "Library folder: NAME · N images, M labeled and reviewed". Three tiles show the estimated split: **SAMPLE · public**, **LIVE · every eval**, **FINAL · hidden**. "Split automatically (look-alike photos stay together). You can move images later in the Images tab. Numbers are a first estimate; the exact split is made when you create the challenge." The rules of the split are in @sec:send. If the folder has no reviewed picture, you see "This folder has no reviewed images yet. Label and review them in Images first, or choose another folder." With no folder: "No images yet — add them later in Images." That is fine: you can add them after the challenge exists. **Change folder** lets you pick another one.

Click **Create challenge**. The button shows what it is doing: "Creating the draft…", "Saving classes, mode and dates…", "Splitting the images…".

### The result {#sec:wizdone}

When everything worked (@fig:newch-done) you see "NAME is ready as a draft" and a summary line such as "3 classes · 2 weeks · 120 images split into Sample 10 / Live 80 / Final 30. Students cannot see it yet." If some pictures were left out you also see "N images were left out (not reviewed, or from a validator who takes part)."

![The wizard is done: the draft and the split result](../assets/screens/newch-done.png){#fig:newch-done width=90%}

Two buttons: **Open it now** and **Look at the control panel first**. **Open it now** tries to open the challenge at once. If it cannot, you see "It cannot open yet. The control panel shows what is missing." and the reason in brackets. Choose **Look at the control panel first** the first time: the **Setup checklist** shows what is still missing (@sec:checklist-card).

If a later step fails after the draft was created, the page says "The draft was created, but a later step failed: REASON Finish it in the control panel." with the link **Go to the control panel**. Nothing is lost: the draft exists. Press **Create challenge** again to try the failed steps again; the short name is already taken by this draft, so the first step is not repeated.

## What the wizard sets, and what stays default {#sec:wizdefaults}

The wizard sets the name, mode, classes, task text and end. Everything else starts with a default (@tbl:defaults). You change defaults on the Control page.

Table: Important defaults of a new challenge {#tbl:defaults widths=34,26,40}

| Setting | Default | Where to change |
|---|---|---|
| Visibility | **Private** (no copy check) | Advanced › Copy check |
| Eval every | 15 minutes | Everyday settings |
| Images per eval | 50 | Everyday settings |
| Commits per student per day | 3 | Everyday settings |
| Speed limit per image | 200 ms | Everyday settings |
| Scoring | SN44 style: 0.6 × mAP + 0.4 × FP, θ = 40, β = 1 | Advanced › Scoring |
| Leaderboard window | last 30 evals, ranked after 30 evals, drop up to 2 zeros | Advanced › Leaderboard window |
| Eval hours | off (evals run day and night) | Advanced › Eval hours |
| Start | when you press **Open** | Advanced › Start and pause |

> **Warning:** A new challenge is **Private**. In private mode the hub does **not** compare students' models with each other: a copied model is not flagged and not moved down. It only gives you a quiet note when two entrants hand in exactly the same model file (B-15). To use the copy check (SN44's tie-break rule), set **Visibility** to **Public (tie-break)** in **Advanced › Copy check** before you open. Public mode needs the students' repositories to be public in Gogs; a private repository is refused with "This challenge is public: make your repo public in Gogs, then commit again." (G-21).

The repository name defaults to `tv-SHORTNAME` and the verification repository to `tv-verify` (the site default from **Admin › Site**).

## Duplicate a challenge {#sec:duplicate}

Use **Duplicate** (button at the top of Control) or the wizard's **Start from** to start a new round, or to change the entry mode (GR-01). The wizard opens with the title "TITLE (copy)", the mode, the classes and the task text filled in. Your choices in the three steps apply. The new draft has the same settings as the original.

Not copied: dates, entrants, groups, image pools and evals. A new round starts clean. Pictures that were used in a live eval, or shown to students, can never go to **Final** (I-07, D-34). For a second round plan **new Final pictures**.

For a group challenge, you can copy the groups from another group challenge in **Groups › Copy** (@sec:groups-make).

## Messages when making a challenge {#sec:wiz-messages}

@tbl:wiz-msgs lists the messages of the wizard.

Table: Messages of the wizard and of the first save {#tbl:wiz-msgs widths=44,56}

| Message | Cause and fix |
|---|---|
| Short name: 3–40 lowercase letters, digits and dashes. | Edit the short name. |
| This short name is already used. | Choose another short name. |
| Enter a title. | The name is empty. |
| Classes: 1–100 unique keys (letters, digits, . _ -). | A class key is bad or twice in the list. |
| The description is too long. | The task text is over 50,000 characters. |
| The end must be after the start. / Set an end time. / This time is not valid. | Fix the end date. |
| The end time is too soon (it must be after the next eval). | The new end of an open challenge must be later than now plus one interval (L-05, L-12). |
| This cannot change after the challenge opened. | You tried to change the mode, the classes or the start after opening (GR-01, I-17, L-05). |
| Repo name: letters, digits, dot, dash, underscore. | A repository name has other characters. |

# Control {#sec:control}

This chapter describes the Control page, where you run a challenge: the status card with the big buttons, the everyday settings, the setup checklist, the Advanced settings, the repair tools and the links to the other tools. It is the page you will use most. Every change on it is audited.

## The page at a glance {#sec:controlpage}

Open **Control** (@fig:control-overview). From top to bottom:

1. **The header**: the title of the challenge, a state chip (**Draft**, **Open**, **Paused**, …) and a line such as "Individual · public · 21 students". On the right: **Duplicate** (@sec:duplicate) and **Show on TV** (@sec:tv).
2. **The status card**: a countdown ring, one sentence about the state, a line of facts and the big buttons (@sec:lifecycle).
3. **Everyday settings** (left) and the **Setup checklist** (right) (@sec:everyday, @sec:checklist-card).
4. **Advanced**: one line per group of rarely changed settings, each with a live summary (@sec:advanced).
5. **More tools**: links to the other pages (@sec:moretools).

![Control: the status card, the everyday settings and the setup checklist](../assets/screens/control-overview.png){#fig:control-overview width=95%}

Changes you make stay on the page until you save them. A bar at the bottom shows "N unsaved" with **Undo** and **Save & announce** (@sec:savebar).

## The status card and the lifecycle {#sec:lifecycle}

A challenge moves through states (@fig:states-challenge). The status card shows the state in one sentence and offers only the buttons that make sense in that state.

![The states of a challenge and the transitions between them](../assets/diagrams/dg-states-challenge.png){#fig:states-challenge width=62%}

The line of facts under the sentence says when the challenge ends, how many evals are done, "sandbox OK" (or "sandbox needs a check"), the Gogs state when it is not connected, and the free disk space. @tbl:states lists the states.

Table: States, the sentence on the status card, and the buttons {#tbl:states widths=16,40,44}

| State | Sentence | Buttons |
|---|---|---|
| **Draft** | "Draft · students cannot see it yet" | **Open** |
| **Scheduled** | "Scheduled · it opens at the start time" | **Open**, **Back to draft** |
| **Open** | "Running · next eval #N in M min", or "Running · eval #N is being scored (D of T done)", or "Running · waiting for the next slot" | **Run eval now**, **Skip next**, **Pause**, **Stop now…** |
| **Paused** | "Paused · no new evals until you resume" | **Resume**, **Stop now…** |
| **Ending** | "Ending · the last eval is finishing" | none |
| **Final running** | "The final eval is running" | none |
| **Final review** | "Final results are ready for you to check" | **Finalize…**, **Re-open…** |
| **Finalized** | "Finalized · the ranking is published" | **Re-open…**, **Archive** |
| **Archived** | "Archived" | none |

For states without buttons the card says "No lifecycle buttons in this state." A grey chip "Next slot is skipped" appears next to the sentence after **Skip next**. In **Open** the ring counts down to the next eval and turns into a progress ring while an eval runs.

### Open {#sec:open}

**Where:** the status card, state **Draft** or **Scheduled**. **Before:** all red items of the checklist are fixed. While something blocks opening, the button is grey, and its tip says "Fix the problems first." If you press it anyway the server answers "The challenge cannot open yet. Fix the items listed." (L-01).

1. Click **Open**.
2. The sample pictures become visible to students. If the start time is in the future, the state becomes **Scheduled** and the challenge opens at the start time. Otherwise it opens now and the start time is set to now (L-02).
3. The toast says "Challenge is open." The chat channel of the challenge gets an automatic message, and students can join.

The first eval starts at the next slot: start time plus a multiple of the interval. Missed slots are never run later (L-02). A challenge opened by a start time in the past starts at once.

### Run eval now {#sec:runnow}

Click **Run eval now** (open challenge). It starts a normal, counted eval immediately (L-22). The toast says "Eval queued." If another eval is running: "An eval is already running." (L-21). If there are no active models or too few images: "No eval was started (no models or too few images)." A slot that falls due while this eval runs is skipped as busy.

### Skip next {#sec:skipnext}

Click **Skip next** to skip the next scheduled slot once (L-23). The chip "Next slot is skipped" appears and the toast says "Next slot is skipped." The button toggles. The skipped slot is written in the audit log as `eval.skipped` with the reason `teacher`.

### Pause and Resume {#sec:pause}

**Pause** (open challenge) stops new evals. An eval that is running finishes and counts (L-06). Whether students can still commit is set by **Pause also stops commits** (default on, @sec:everyday). The toast says "Pause toggled." **Resume** (paused challenge) starts evals again; the next slot is at resume time plus one interval, with no burst of catch-up evals (L-08). The toast says "Running again." If **Pause extends end time** is on (@tbl:adv-dates), the end moves later by the paused time (L-08). Pausing or resuming a challenge that has ended gives "This action is not possible right now." (L-09).

### Stop now… {#sec:stop}

Click **Stop now…** (open or paused). A window asks for a **Reason (shown in the audit log)** and for typing the short name: "This closes commits and ends the challenge. Type SHORTNAME to confirm." The red button **Stop now** works when the reason has at least 3 characters and the short name matches. The end time becomes now and commits freeze. A running eval finishes, then the final eval runs (L-10). The toast says "Challenge is ending." @fig:control-confirm-stop shows the window. @sec:end continues from here.

![Stop now: type the short name](../assets/screens/control-confirm-stop.png){#fig:control-confirm-stop width=70%}

### Finalize… {#sec:finalize-btn}

See @sec:finalize. It needs the typed short name: "This publishes the final ranking. Type SHORTNAME to confirm." The toast says "Results are final."

### Re-open… {#sec:reopen}

Use **Re-open…** (states **Final review** and **Finalized**) to run longer, for example when you stopped too early. The window asks for a **Reason**, a new **End** date and time, and the typed short name: "This re-opens the challenge with a new end time. Type SHORTNAME to confirm." The new end must be later than now plus one interval ("The end time is too soon (it must be after the next eval)."). The final that was already run is marked **superseded**; a new one runs at the new end (L-13). From **Finalized**, re-opening first withdraws the published ranking, and the final pictures that were revealed stay revealed, so they can never be a hidden Final again (L-14, F-15). Everything is checked before anything moves, so a refused re-open leaves a finalized challenge finalized. The toast says "Challenge re-opened." Commits are allowed again (C-15).

### Back to draft {#sec:backdraft}

**Back to draft** appears on a scheduled challenge's card, and in **Advanced › Repair tools** for open and paused challenges. The window says "This takes the challenge back to draft: students lose access. It is refused when someone already committed. Type SHORTNAME to confirm." Once any student committed, the answer is "Students have already committed; it cannot go back to draft." (L-34).

### Archive {#sec:archive}

**Archive** (finalized challenge) files the challenge away. No confirmation is asked. The toast says "Archived." The channel stays readable; nothing is deleted.

## Everyday settings {#sec:everyday}

The card **Everyday settings** ("What teachers change most") has the settings that you may change during a challenge (@fig:control-overview). Edit a field and the change waits in the save bar (@sec:savebar). A changed field gets a coloured mark and a small undo arrow. A wrong value shows a message under the field, and **Save & announce** stays grey ("Fix the marked fields first").

@tbl:everyday lists the settings with default and range.

Table: The everyday settings {#tbl:everyday widths=24,12,12,52}

| Field | Default | Range | What it does |
|---|---|---|---|
| **Ends** (date and time) | none | in the future | When the challenge ends. Buttons **+ 1 day** and **+ 1 week** add to the current end. Must be later than now plus one interval while the challenge is live (L-05, L-12). Extending an open challenge opens the announcement window and posts an automatic chat message (H-22). |
| **Eval every** | 15 min | 2 to 1440 | The time between two evals. The helper line says "About N evals before the end". |
| **Images per eval** | 50 | 1 to 2000 | How many Live pictures each eval uses (N). The helper line compares it with your Live pool: "Live pool has 72 (enough for 3 evals without repeats)", or in yellow "Live pool has 20: fewer than the 50 one eval needs". |
| **Commits per student per day** | 3 | 1 to 100 | How many times a student (or group) may activate a model per day. Counted per local date of the hub PC (C-08). Failed commits, no-ops and teacher uploads are not counted. |
| **Speed limit per image** | 200 ms | 1 to 60000 | The time one image may take (the 95th percentile, see @sec:advlimits). Under it: "Too slow 3 evals in a row = the model leaves the ranking". |
| **Names on the board** | Nicknames | Nicknames or Real names | Which names the board shows to everyone. In nickname mode students do not see the Gogs path of the other entrants; you do. |
| **Students may join** | on | on or off | Off closes joining: a student who tries gets "Joining is closed. Ask the teacher." (E-03). Version 1.0 has no button to add a student by hand; switch the setting on again for a moment instead. |
| **Students may open others' eval cards** | off | on or off | Off: a student opens only their own eval cards. On: students may open the cards of the others. |
| **Show live images and boxes to students** | on | on or off | Sets "Live: images" and "Live: ground truth" together (@tbl:adv-see). |
| **Pause also stops commits** | on | on or off | Off lets students commit while the challenge is paused. |

Changes to **Eval every**, **Images per eval** and the speed limit apply to **future** evals only (L-15, L-19). The chart marks the change.

### Choose the speed limit {#sec:speedlimit}

The **latency** of a model is the time it needs for one image. The hub measures the 95th percentile of the times per image (after 3 warm-up images), called p95. A model whose p95 is above the **Speed limit per image** fails the speed gate. The score is kept, a dot on its card counts one **slow** eval, and after **3 slow evals in a row** (with the same files) the model is excluded from the ranking until the student commits new content (T-01, T-02). The default of 200 ms checks nothing that you can see, so choose it with data.

1. Calibrate (@sec:calibrate) and upload the **stock model as a baseline** (@sec:baselines). The baseline runs in every eval, so you have real timings.
2. Let a few evals run. Under the **Speed limit per image** field a line says: "Measured on this hub PC (last 3 evals, 57 runs): typical 135 ms, 0 over the limit. Suggested limit: 300 ms." It appears after at least 5 measured runs (T-15). The suggestion is twice the typical (median) p95, rounded up to 50 ms.
3. Click the button **Use 300 ms** and then **Save & announce**.

On a slow or busy hub PC most stock YOLO models can fail the default limit three times and get excluded. In the offline rehearsal, with the hub PC under a heavy test load, 12 of 30 stock models were excluded that way. Do not wait for the students to complain: check this line after the first evals. A student excluded by speed shows a chip **Too slow** on the board. You can lift an exclusion in **Admin › Entrants** (@sec:entrants) or raise the limit and press **Re-judge latency** (@sec:repair).

If the hub PC is busy while a model is timed, the speed is "not measured" (grey dot) and the model is not penalised (R-31).

## The setup checklist {#sec:checklist-card}

The card **Setup checklist** (@fig:control-checklist) is your guide before opening, and a quick health view afterwards. Each line has an icon: a green check (fine), a red cross (blocks opening) or a yellow triangle (advice). A red or yellow line has a **Fix** link that opens the right page or opens the right Advanced line.

![The setup checklist with Fix links on a draft](../assets/screens/control-checklist.png){#fig:control-checklist width=95%}

@tbl:checklist explains the lines of the checklist.

Table: The checklist lines {#tbl:checklist widths=30,46,24}

| Line | Meaning | **Fix** goes to |
|---|---|---|
| "N classes: NAMES" | The classes the models must find. | Advanced › Spec, classes and repo |
| "Live images N · Final N · Sample N" | The usable pictures per pool, or the pool problems of @tbl:poolwarn in red or yellow. | Images (the challenge's pool) |
| "Dates set" | An end time exists. If none: "No end time yet. Set it in the Period section." | the **Ends** field |
| "Sandbox calibrated" | The sandbox is ready. If not: "The sandbox is not ready. Run Admin › Health › Calibrate." | Admin › Health |
| "Groups are ready" | Group mode only. Otherwise: "Group mode: make the groups first.", "Group NAME has no leader.", "Group NAME is outside the size limits." | Groups |
| "Optional: baseline model" **Add** | No baseline model yet. Advice only. | Admin › Entrants |

Also possible: "No repo name yet. Set the Gogs repo name in the About section." (Advanced › Spec, classes and repo), and "The image pools cannot be read right now. Check Admin › Health." The texts that name a pool are in @tbl:poolwarn; the checklist gives their long form, for example "Live pool: 12 of 50 images. Every eval uses 50 reviewed images: label and review more, then put them in the Live pool." and "The Final pool is empty. Put reviewed images in it (at least 1, better 150). They stay hidden until the end and decide the ranking."

A draft opens only when every red line is gone (L-01): classes exist, an end time exists, a repository name exists, the Live pool has at least N reviewed images, the Final pool has at least one, the sandbox is calibrated and, in group mode, the groups are valid.

## Save, review and announce {#sec:savebar}

All settings on the page follow the same steps.

1. Change one or more fields. The bar at the bottom shows "N unsaved" with **Undo** (drops every change) and **Save & announce**. A small arrow in a field resets that field.
2. Click **Save & announce**. The window **Review changes** (@fig:control-review) says "These settings will change for everyone, from the next eval." and lists every change as "Interval 10 min → 15 min". Click **Apply** or **Cancel**.
3. The hub saves the changes as one batch. If a change affects the score settings, a re-score job starts (@sec:repair).
4. The window **Announce the change** (@fig:control-announce) opens, already filled in: "Pre-filled from your changes. Pick who to tag, edit, then post." Choose who to tag: **@everyone**, **@students**, **@validators** (click to switch each). Edit the text if you like ("Setting change: interval 10 min → 15 min."). The area **Preview** shows what the post will look like.
5. Click **Post to announcements** (a toast says "Saved and announced.") or **Skip** (the toast says "Saved."). Skipping does not post, but the audit row stays.

![Review changes: the old and new values](../assets/screens/control-review.png){#fig:control-review width=70%}

![The announcement composer, pre-filled](../assets/screens/control-announce.png){#fig:control-announce width=80%}

@fig:control-savebar shows the bar.

![The save bar: changes waiting](../assets/screens/control-savebar.png){#fig:control-savebar width=95%}

Several saves before one post give one combined text (H-21). The text leaves out sensitive items such as the final pool and ban reasons (H-20), and a long task text appears only as "updated". If posting fails you see the error as a red message and the text is kept so that you can post again.

**Two teachers at once.** If someone else saved while you edited, you see "Someone else saved first" ("These settings changed while you were editing. Reload to see the latest, then make your change again.") with the button **Reload**. Your changes are not saved (L-33).

**Undo later.** Every setting change is kept in the audit log as a batch and can be undone from **Admin › Audit** (@sec:audit), unless a later change touched the same value.

**When does a change act?**

- Eval interval, images per eval, eval hours, speed limit: future evals only (L-15, L-19).
- Window size K, minimum evals, zeros: the board is recomputed at once (L-16).
- Weights, θ, β, floor: the after-scores are recomputed from the stored results at once (L-17).
- Preset: a re-score job runs; the board shows "recomputing" (L-18).
- CPU cores and memory (after the challenge opened): future evals only, and the hub asks for a new **Calibrate** because timings are no longer comparable (L-20). Evals pause until you calibrate.
- Classes and mode: frozen after opening (I-17, GR-01). Start time: frozen after opening (L-05).

## Advanced settings {#sec:advanced}

The card **Advanced** ("Good defaults are set. Open a line only when you need it.") has one line per group (@fig:control-advanced). Each line has a summary of its current values. Click a line to open its fields; only one is open at a time. A dot on a line means it has unsaved changes. Locked fields show a lock and the tip "Cannot change after the challenge started".

![Advanced: the Scoring group open](../assets/screens/control-advanced.png){#fig:control-advanced width=95%}

### Scoring {#sec:advscoring}

How a model's answers become a score. The summary says "SN44 · 0.6 × mAP + 0.4 × FP · θ 40 · β 1".

The **raw score** is `Σ weight × pillar`, from 0 to 100. The **after score** is `β × max(max(raw − θ, 0), floor)`. Example: 0.6 × 75 + 0.4 × 100 = 85. With θ = 36.25 and β = 1 the after score is 48.75. The card shows `48.75 from 85` (@sec:cards).

@tbl:adv-scoring lists the scoring settings.

Table: Scoring settings {#tbl:adv-scoring widths=22,16,16,46}

| Field | Default | Range | Meaning and when to change |
|---|---|---|---|
| **Preset** | SN44 | **SN44** or **Classroom COCO** | SN44: mAP50 with an adaptive IoU threshold plus the false-alarm score. Classroom COCO: exact mAP50-95 as pycocotools. Changing it re-scores every eval (L-18). |
| **Weight mAP** | 0.6 | 0 to 1 | Share of the mAP pillar. |
| **Weight FP** | 0.4 | 0 to 1 | Share of the false-alarm pillar (`100 × max(0, 1 − false alarms per image / 10)`). The two weights must add up to 1: "The two weights must add up to 1." / "Weights must add up to 1." (M-09). |
| **Theta** (θ) | 40 | 0 to 100 | The score that you must beat to get points. A model that outputs nothing has raw = weight FP × 100 = 40 by default, so θ = 40 gives it 0 points. θ below that value is refused: "θ must be at least 40 — otherwise a model that outputs nothing would score points." (M-06). Raise it to reward only improvements above a baseline; a model with raw ≤ θ scores 0.00 (M-07). |
| **Beta** (β) | 1 | 0 to 100 | A factor that stretches the after score. |
| **Floor** | 0 | 0 to 100 | The least after score of a counted eval, usually 0. |

The preset **Classroom COCO** needs the pillar names of that preset; with SN44 it does not allow the mAP50-95 pillar ("This pillar is not available with this preset."). In version 1.0 the two weights on the page are mAP and FP. After a change, ranks, ties and gold borders are recomputed (M-14).

### Leaderboard window {#sec:advwindow}

How the ranking number is made. The summary says "last 30 evals · ranked after 30 · drop up to 2 zeros".

@tbl:adv-board lists the window settings.

Table: Leaderboard window settings {#tbl:adv-board widths=24,14,16,46}

| Field | Default | Range | Meaning and when to change |
|---|---|---|---|
| **Window by** | Last K evals | **Last K evals** or **Last hours** | Count the last K evals, or the evals of the last D hours (W-06). |
| **Window (last K evals)** | 30 | 1 to 1000 | K, the number of counted evals in the mean. Shown only for "Last K evals". |
| **Window hours** | 24 | 1 to 1440 | D, shown only for "Last hours". |
| **Minimum evals** | 30 | 1 to 1000 | How many counted evals an entrant needs to be **ranked**. Below it the entrant is in the grey "Not ranked yet" part and its score is provisional. A value above K is refused: "Minimum evals cannot be bigger than the window." (W-02). |
| **Drop up to Z zeros** | 2 | 0 to 100 | The oldest zero scores that are dropped from the mean, so one early crash does not ruin a student (W-03). The minimum evals always survive. |
| **Warm-up leading zeros** | 0 | 0 to 100 | Zero scores at the very start of a student's history that are dropped first, before the Z zeros. Use it for a first lesson in which models do not yet work. |
| **Final formula** | Final only | **Final only** or **Blend** | Final only: the final eval alone decides. Blend: `α × window score + (1 − α) × final eval`. Ties are broken by the window score (F-16). |
| **Blend alpha** | 0.5 | 0 to 1 | α. Shown only for "Blend". An entrant without a window score has no blended total (F-10). |

Choose **Minimum evals** to fit your course. With the default interval of 15 minutes and evals day and night, an entrant has 30 evals in 7.5 hours. With eval hours of 08:00 to 18:00 on weekdays and 30-minute evals there are about 100 evals a week (@sec:plan). Grey evals (hub faults) are skipped and do not count toward the minimum (W-04). A student who joins late is counted from the first commit; missed evals are not zeros (W-10).

### Limits {#sec:advlimits}

The resources and sizes of every run. Summary: "2 CPU cores · 4 GB memory · model ≤ 50 MB · 300 boxes".

@tbl:adv-limits lists the limits.

Table: Limits {#tbl:adv-limits widths=22,14,16,48}

| Field | Default | Range | Meaning and when to change |
|---|---|---|---|
| **CPU cores** | 2 | 1 to 64 | Whole CPU cores that each run owns, so timings stay fair. Changing it after opening forces **Calibrate**. |
| **Memory** (MB) | 4096 | 512 to 65536 | The memory of a run. A model that needs more fails with "out of memory" (R-07). Changing it after opening forces **Calibrate**. |
| **Latency percentile** | 0.95 | 0.5 to 1 | The percentile of the per-image times that is compared with the speed limit. |
| **Latency streak length** | 3 | 1 to 3 | How many slow evals in a row exclude a model (T-01). |
| **Load timeout** (s) | 60 | 5 to 600 | How long a model may take to load. Over it: "load timeout". |
| **Image timeout** (s) | 5 | 0.5 to 120 | The most that one image may take (three times as much for the first three images). Over it: the run fails as a hang (R-09). |
| **Model size cap** (MB) | 50 | 1 to 1024 | The largest model file. |
| **Max boxes** | 300 | 1 to 10000 | The most boxes per image; the surplus with the lowest confidence is cut (R-18). |
| **Quick check** | on | on or off | After each commit the hub runs one quick, not counted eval of the new model on the same images as the last live eval, so the student sees a result soon. |

### What students see {#sec:reveal}

Summary example: "live images, boxes, logs · final images after Finalize".

Table: What students see {#tbl:adv-see widths=30,14,56}

| Field | Default | Meaning |
|---|---|---|
| **Live: images** | on | Students may look at the images of the evals in the eval detail page and the gallery. |
| **Live: ground truth** | on | Students see your boxes on those images. |
| **Live: logs** | on | Students see the log lines of their own run (a crash, an error). |
| **Reveal final after finalize** | on | After **Finalize**, members see the final images, ground truth and logs of their own final run. Those pictures are then marked **revealed** and can never be a hidden Final again (F-19). Final results are never visible before Finalize (F-07). |

If you turn live images off, students see only numbers and the class table. The Everyday switch **Show live images and boxes to students** drives the first two of these fields together.

### Copy check (tie-break) {#sec:advcopy}

Summary: "public · copies placed under the original" or "private · no tie-break". The copy check follows the SN44 rule (@sec:ties explains how it works).

@tbl:adv-copy lists the copy-check settings.

Table: Copy check settings {#tbl:adv-copy widths=24,16,16,44}

| Field | Default | Range | Meaning |
|---|---|---|---|
| **Visibility** | Private | **Private** or **Public (tie-break)** | Public switches the copy check on. Changing it recomputes the check; going public re-checks the visibility of every repository (L-35). |
| **Tie threshold** | 3.9 | 0 to 100 | The score difference in points (on the 0 to 100 scale) above which two models count as different. 3.9, 4.1 and 5.0 are the three SN44 profiles. A difference exactly at the threshold counts as within (B-04). |
| **Recent sample** | 10 | 1 to 100 | How many recent common evals are compared first (at least 8 of them needed, and 2 or more must differ). |
| **Historical sample** | 10 | 1 to 100 | How many older common evals are compared (at least 8 needed, 3 or more must differ). |
| **Copy placement** | Below original | **Below original** or **Excluded** | A detected copy is shown below the original with a "same as #N" chip, or left out of the ranking (B-20). |

The minimum counts (8 and 8) and the differing counts (2 and 3) are fixed in version 1.0 on this page; they keep the SN44 values (B-02).

### Eval hours {#sec:advhours}

@tbl:adv-hours lists the two fields and the switch.

Summary: "off — evals run day and night" or "08:00–18:00 · Mon–Fri".

Table: Eval hours settings {#tbl:adv-hours widths=26,14,60}

| Field | Default | Meaning |
|---|---|---|
| **Only run in eval hours** | off | When on, evals run only inside the window. A slot outside it is skipped without a log entry. |
| **Eval hours from** / **to** | 08:00 / 18:00 | The window as hh:mm in the **hub PC's** time zone. An overnight window (from 22:00 to 06:00) works (L-24). A wrong time shows "Use hh:mm, for example 08:00." |

The days are Monday to Friday. Version 1.0 has no day picker on the page; the weekday mask is part of the saved setting. Eval hours and the daily commit limit follow the hub PC's time zone, also after a time change (L-25, O-48).

### Start and pause {#sec:advdates}

Summary: "starts Mon, Dec 7, 08:00 · pause keeps the end".

Table: Start and pause {#tbl:adv-dates widths=26,14,60}

| Field | Default | Meaning |
|---|---|---|
| **Start** | empty | The time at which the challenge opens by itself after you press **Open**. Empty means "when you press Open". Only in a draft (L-05). |
| **Pause extends end time** | off | When on, a pause moves the end later by the time that it lasted (L-08). |

### Spec, classes and repo {#sec:advspec}

@tbl:adv-spec lists the fields of this group.

Summary: "3 classes · spec 12 lines · repo tv-fruit-2026".

Table: Spec, classes and repo settings {#tbl:adv-spec widths=26,74}

| Field | Meaning |
|---|---|
| **Title** | The name students see (at most 80 characters). |
| **Repo name** | The Gogs repository that each student (or group) pushes to, default `tv-SHORTNAME`. A change applies to **new joiners only**; students already in keep their repository by number (E-08). |
| **Verify repo** | The repository that holds the `.verify` file, default `tv-verify`. |
| **Mode** | Individual or group. Locked once the challenge opened (GR-01). |
| **Classes** | One class per line in id order (first line = id 0). Write `key = Name` for a display name. Locked once the challenge opened (I-17). |
| **Spec (what students read)** | The task text in Markdown, up to 50,000 characters. |

### Groups {#sec:advgroups}

@tbl:adv-groups lists the group settings.

Shown only for a group challenge. Summary: "teams of 2–4 · proposals on".

Table: Group settings {#tbl:adv-groups widths=26,12,12,50}

| Field | Default | Range | Meaning |
|---|---|---|---|
| **Group size min** | 2 | 1 to 20 | The smallest approved group. A group below it cannot be approved or opened (GR-03). |
| **Group size max** | 4 | 1 to 20 | The largest group. The minimum cannot be bigger than the maximum: "Group size: minimum cannot be bigger than maximum." |
| **Students may propose groups** | off | on or off | Students may propose a group; you approve it (GR-07). |
| **Allow leader repo** | off | on or off | The fallback when IT disabled organisation creation in Gogs: the leader's own repository may be used (GR-21). |

The link **Make or change the groups** opens the Groups page.

## Repair tools {#sec:repair}

**Advanced › Repair tools** has four tools. Each asks for a **Reason** and, for the destructive ones, the typed short name.

- **Re-score**: "Score every eval again with the current labels and scoring settings. No model runs." The hub uses the stored answers of the models. Use it after you fixed labels, or after you changed the preset. Old scores are kept in the history and can be restored (A-05, L-18). Confirm text: "Recompute every eval of this challenge with the current reviewed labels and scoring settings (stored predictions, no models run). Old scores are kept in the history. Type SHORTNAME to confirm." The toast says "Re-score queued." Every affected entrant gets one notification (W-15). Available in states **Open**, **Paused** and **Final review**.
- **Re-judge latency**: "Judge every past eval again against the current speed limit, from the stored timings." Use it after you changed the speed limit. Streaks and exclusions are rebuilt. The toast says "Latency re-judged from the stored timings." (L-19).
- **Back to draft**: "Only possible while nobody has committed yet." (@sec:backdraft).
- **Delete an eval**: a link **Open my evals** explains: open the eval you want to remove (click its card on the board) and press **Delete eval** (@sec:deleteeval).

> **Note:** A changed label changes the score of **future** evals only. Past evals keep their frozen label versions until you press **Re-score** (I-04, I-05). If you correct a wrong label in the Live pool, press **Re-score** when the correction is final.

## More tools {#sec:moretools}

@tbl:moretools lists every link of the card.

The card **More tools** at the bottom (@fig:control-tools) has links to the pages that have no tab of their own.

![More tools: this challenge and the whole school](../assets/screens/control-tools.png){#fig:control-tools width=95%}

Table: The links in More tools {#tbl:moretools widths=20,26,54}

| Group | Link | What it opens |
|---|---|---|
| This challenge | **Entrants** | Everyone who competes, baselines, TV link (@sec:entrants) |
| | **Code** | Read each entrant's `miner.py`; invalidate a commit (@sec:codeview) |
| | **Flags** | Integrity flags (@sec:flags) |
| | **Ties and code** | The tie-break override and "make code public" (@sec:ties) |
| | **Notes** | Mentor notes for an entrant (@sec:notes) |
| | **Re-run** | Audit re-run of a stored result (@sec:rerun) |
| | **Export** | Export a pool as a YOLO zip (@sec:export) |
| | **Grades (CSV)** | Download the grades file (@sec:csv) |
| Whole school | **People**, **Classes**, **Gogs**, **Site**, **Health**, **Audit** | The Admin pages |

## Show on TV {#sec:tv}

**Show on TV** (top right of Control) opens a window **Show on TV** (@fig:control-tv-link). It has two choices:

- **Open on this screen** ("You are signed in, so the board opens at once. Use this for the classroom computer."): opens the TV board on the computer you use.
- **Link for another screen**: "A read-only link for the classroom screen. No login. Anyone with the link can watch." Click **Create TV link**. The link appears with a copy button; copy it now, because it is not shown again. Open it on the classroom computer; **Show on screen** opens it here. **New link** replaces the old link at once (the old one stops working). **Revoke** ends it ("TV link revoked.").

![The Show on TV window with the link](../assets/screens/control-tv-link.png){#fig:control-tv-link width=70%}

The TV page shows the board in large type, with nicknames only, no repository names and no final data. It shows pages of rows that change every 12 seconds. When an eval finishes, a banner says "Eval #N finished", rows glide to their new place and the top 3 glow. Add `?autoscroll=0` to the address to stop the page changes. A wrong or revoked link shows "This TV link does not work" ("The link is wrong or the teacher revoked it. Ask the teacher for a new link (Control panel → TV link)."). The same link can be made in **Admin › Entrants** (@sec:entrants). There is only one link per challenge at a time. The picture @fig:tv-board shows the TV board.

## Messages on the Control page {#sec:control-messages}

@tbl:control-msgs lists the messages of the Control page.

Table: Messages on the Control page {#tbl:control-msgs widths=44,56}

| Message | Cause and fix |
|---|---|
| Someone else changed this. Reload the page and try again. | A second teacher saved first (L-33). Use **Reload**. |
| This challenge is closed. | The challenge is finalized or archived. Re-open it first. |
| This action is not possible right now. | The button does not fit the state (for example **Pause** on a challenge that ended). Reload to see the real state. |
| The challenge cannot open yet. Fix the items listed. | The checklist has red items. |
| This cannot change after the challenge opened. | You changed mode, classes or start after opening. Duplicate the challenge instead. |
| Minimum evals cannot be bigger than the window. | Raise K or lower the minimum (W-02). |
| Group size: minimum cannot be bigger than maximum. | Fix the two numbers. |
| Wrong kind of value for KEY. / KEY must be between LO and HI. / Choose one of the allowed options for KEY. / Unknown setting KEY. | A value is out of range or not valid. The page normally prevents this. |
| This value is not valid. | A time or the hours field is wrong. |
| Weights must add up to 1. | mAP and FP weights do not add up to 1 (M-09). |
| θ must be at least N — otherwise a model that outputs nothing would score points. | θ is below the empty-model score (M-06). |
| Type the challenge short name to confirm. | The typed word does not match. |
| Please give a reason. | A reason is empty. |
| Students have already committed; it cannot go back to draft. | L-34. |
| Use Re-open to change the end after the challenge ended. | The end of an ended challenge changes only through **Re-open…** (L-13). |
| The final eval is still running. | **Finalize** or **Re-open** must wait (F-14). |
| N final runs failed on the server. Re-run them, or exclude those entrants, before finalizing. | F-08, see @sec:finalreview. |
| No final result needs a re-run. | **Re-run server faults** has nothing to do. |
| An eval is already running. | **Run eval now** while an eval runs (L-21). |
| No eval was started (no models or too few images). | There are no active models, or the Live pool is too small. |
| This is possible only after the challenge is finalized. | "Make code public" needs a finalized challenge. |
| This is possible only in final review. | Excluding or re-running final results works in final review only. |

# Groups {#sec:groups}

This chapter is for challenges in **group mode**, where teams compete instead of single students. It covers making groups, approving proposals, leaders, moving members, and the points you can add or take away for single members at the end. Skip it if your challenge is individual.

In group mode the **entrant** is the group. Commits, evals, the window score, the tie-break, the speed streak and the final all belong to the group. The daily commit limit is shared by the group (GR-23). Every member gets the group score. Only the **leader** presses **Commit**; all members can run **Check repo** and are told about every commit ("Leader Minsu committed a1b2c3d"). The group works in a Gogs **organisation** (a shared account in Gogs) and pushes to a repository of that organisation. The **Groups** tab appears only when the selected challenge is in group mode. For an individual challenge the page says "This challenge is individual" ("Groups only apply when the entry mode is Group. The mode cannot change after the challenge opens; duplicate the challenge to change it.") with the button **Open control panel**.

## The Groups page {#sec:groupspage}

Open the **Groups** tab (@fig:groups). The left side lists the groups. The right side has **Without a group** (the students who have no group yet, as chips, or "Everyone has a group.") and **Add groups**. A button **Grades CSV** at the top downloads the grades file (@sec:csv). A yellow line "Below the minimum size: NAMES" warns about groups that dropped below the minimum size (GR-03).

![The Groups page: groups, students without a group, and the tools to make groups](../assets/screens/groups.png){#fig:groups width=95%}

Each **group card** has the group name, a status chip (**Proposed**, **Approved**, **Rejected**, **Frozen**), the number of members, and the members with a crown for the leader. A member shown with an **invited** chip has not accepted yet. Buttons on a member: the crown makes this member the leader, the double arrow moves the member to another approved group, and the person-with-cross removes the member. In final review each member also has **Adjust** (@sec:adjust).

When no group exists you see "No groups yet": "Make groups by hand, balance them automatically, or import a CSV. Students can also propose their own when you allow it."

## Make groups {#sec:groups-make}

Four tools are under **Add groups** (tabs **By hand**, **Balance**, **CSV**, **Copy**). One student can be in one group per challenge only (GR-02), a validator cannot be a member (GR-26), and the size must be between **Group size min** and **max** (@sec:advgroups).

### By hand {#sec:groups-hand}

1. Type the **Group name** (2 to 20 characters: letters, digits, dot, dash and underscore; unique in the challenge; the same rules as nicknames, GR-09).
2. Under **Members (N picked)** click the students you want (they are the students without a group). Click again to unpick.
3. Choose the **Leader** from the drop-down (it appears after you pick members; the first picked member is the default).
4. Click **Create group**. The toast says "Group created". The group is **Approved** at once.

### Balance automatically {#sec:groups-auto}

1. Open the tab **Balance**. Choose the **Group size** (between your minimum and maximum) and a **Seed** (any number). The same seed gives the same groups again (GR-05).
2. Click **Preview**. The list shows the proposed groups with their sizes. Students that do not fit appear under "Not placed (too few for a group): NAMES". With nobody free: "No student is free to group."
3. Click **Create these**. The toast says "N groups created".

The balance mixes classes and years. Existing groups stay as they are. In a **draft** challenge you can tick **Rebuild all groups (draft only)** to throw the old groups away and start again; otherwise: "Rebuilding all groups is possible only in draft."

### Import a CSV {#sec:groups-csv}

Paste or open (**Open file**) a CSV with three columns: `group`, `login` and `leader` ("Columns: group, login, leader (yes for one member per group). All or nothing."). Example:

```
group,login,leader
Owls,aiko,yes
Owls,lucas,
Foxes,minsu,yes
Foxes,priya,
```

Click **Import**. It is all or nothing: if any row is wrong, nothing is created and the page says "N problems; nothing was created" with lines such as "Row 3: no student with this login", "Group Owls: no leader marked". The possible reasons are: no student with this login, group name is empty, student appears twice, two leaders in one group, no leader marked (GR-06). When it works: "N groups created".

### Copy from another challenge {#sec:groups-copy}

Open **Copy**, choose **Copy from** a group challenge, click **Copy approved groups**. The toast says "N groups copied". With no other group challenge: "No other group challenge to copy from." (GR-28).

## Proposals from students {#sec:proposals}

When **Students may propose groups** is on (@sec:advgroups), a student can propose a group with a name, a picture and invitations. The proposer is the leader. Invited students accept (an invitation expires after 7 days). The group stays **Proposed** until you decide (GR-07). A proposal reaches you after every invited student has answered and the group has at least the minimum size. Each proposal shows in **Needs you** and on the Groups page (@fig:groups-proposal).

![A student proposal waiting for approval](../assets/screens/groups-proposal.png){#fig:groups-proposal width=95%}

- **Approve** makes the group **Approved**. Its chat channel is created now (GR-24).
- **Reject** asks for a **Reason**: "Reject NAME. The members go back to ungrouped and see your reason." (GR-08).
- A proposal with a wrong size cannot be approved: "A group needs N to M members."
- When proposals are off, a student who tries gets "Student group proposals are switched off for this challenge."

## The leader {#sec:leader}

Every approved group has exactly one leader. You pick the leader when you create the group; for a proposal the proposer is the leader. To change it, click the crown on another member. The leader can also hand the role to a member; you are notified (GR-10). If the leader leaves, is removed or is disabled, commits of the group are blocked until you pick a new leader; the active model keeps running (GR-11). A member who presses **Commit** sees "Only the group leader can do this."; a group without leader shows "The group has no leader. Ask the teacher to pick one."

## Move or remove a member {#sec:groups-move}

- **Move** (double arrow): choose **Move to** an approved group. The text says "Past results stay with the old group. The grade export shows both periods." (GR-13). The move is audited.
- **Remove** (person with cross): asks for a **Reason**. "The member leaves the group. If they were the leader, pick a new one." When the last member leaves, the group is **Frozen**: no evals, hidden from the board, history kept (GR-14).
- Merging or splitting groups during a challenge is not supported. Create a new group (with a separate history); both old groups are frozen (GR-15).

## Opening a group challenge {#sec:groups-open}

To open, at least one group must be **Approved**, every approved group must have a leader and a size between the minimum and the maximum. Otherwise the checklist shows "Group mode: make the groups first.", "Group NAME has no leader." or "Group NAME is outside the size limits." (L-01). Students without a group can see the challenge but cannot commit: "Ask the teacher to place you in a group." (GR-04).

If IT switched off organisation creation in Gogs, the group cannot make its organisation. Switch on **Allow leader repo** (@sec:advgroups) as a fallback (GR-21). The group's organisation can be used by one group per challenge only: "This organization is already used by another group." (GR-19). If a student enters a user name where an organisation is needed the message is "That is a user account. Enter the group's organization." (GR-16). For a private challenge the organisation repository must give `challenge-bot` Read access (GR-22).

Each group gets a private chat channel "group · NAME" for its members and you (@sec:chat); validators join it according to a setting (GR-24).

## Per-member adjustments {#sec:adjust}

In final review (and after finalizing) you can add or take away points for one member. Click **Adjust** on the member. The window says "Adjust NAME" and "Points from -100 to +100 added to this member's grade. A note is required." Fill in **Points** (steps of 0.5) and **Note**, then confirm. The toast says "Adjustment saved". Each member has at most one adjustment; saving again replaces it. Only that member and you see it (GR-25). The grade is the group's final score plus the adjustment (@sec:csv). Errors: "Adjustment: −100 to +100 points with a note." (empty note or out of range), "This is possible only in final review.", "Adjustments exist only in group mode."

## Messages on the Groups page {#sec:groups-messages}

@tbl:groups-msgs lists the messages of the Groups page.

Table: Messages of the Groups page {#tbl:groups-msgs widths=44,56}

| Message | Cause and fix |
|---|---|
| Group name: 2 to 20 characters. / Group name: letters, digits, dot, dash and underscore only. / This group name is already used. / This group name is reserved. | Change the name (GR-09). |
| This student is already in a group in this challenge. | One group per student (GR-02). |
| Validators cannot be group members. / This student's account is not active. | Pick other members. |
| The leader must be a member of the group. | Choose a leader among the picked members. |
| A group needs N to M members. | The size is outside the limits (GR-03). |
| Rebuilding all groups is possible only in draft. | Use **Rebuild** only in a draft. |
| This challenge is not in group mode. | The Groups tools work in group mode only. |
| This invitation expired. | The invitation is older than 7 days (GR-07). |
| Your group has no members left. | The group is frozen (GR-14). |

# The board {#sec:board}

This chapter explains the leaderboard: how to read it, what every card, dot and chip means, how to open one eval, the chart, and the TV board. You will look at it all day while a challenge runs.

## The page {#sec:boardpage}

Click **Board** (@fig:board). The page shows:

- the title, a state chip and a line "21 students · every 10 min · 132 evals · ends Thu 09:14" (for group mode "N groups");
- a thin line under the top bar that fills until the next eval;
- the view tabs **Board** and **Chart**, and **Final** once final results exist (@sec:finalreview);
- "Updated hh:mm" with a refresh button, and the round countdown to the next eval;
- a legend (@fig:board-legend), then the rows.

![The board: one row per entrant, with a strip of eval cards](../assets/screens/board.png){#fig:board width=95%}

![The legend: card colours, speed dots and how to read a card](../assets/screens/board-legend.png){#fig:board-legend width=95%}

The board updates by itself; the page asks the hub every few seconds and changes only when something is new (H-15). Screen readers hear "Board updated after eval N. In first place: NAME."

## A row {#sec:boardrow}

Each row has, from left to right:

- the **rank** (a dash for entrants that are not ranked yet);
- the avatar (stacked member avatars and a crown on the leader in group mode) and the name: the repository name for a single student, the group name for a group; chips (@tbl:chips); under it the real or nickname, the short commit with a copy button, and either "20/30 evals" (counted evals out of the minimum) or the chip "same as #N";
- the **score** as `official / provisional`: the **official** score only once the minimum of counted evals is reached (a dash before), the **provisional** score is the mean so far. A "≈" in front means the two scores look the same when rounded to 2 decimals; the hover says "Equal when rounded to 2 decimals". Ranks use the full precision (M-13);
- the strip of **eval cards**, newest on the left.

Entrants with equal scores share a rank (1, 1, 3) and are shown in the order of their first-seen time (W-07). A grey divider "Not ranked yet · needs N evals" separates the ranked entrants from those with fewer than the minimum (W-01). An entrant with no active model has an empty grey card and sits below the divider (W-11). Below the divider you also see, without a rank, your **baselines** (only you see them, a row named for the baseline, for example "yolo11n (stock)"), your own **Test** entry and **Banned** entrants (students do not see these rows, E-10, E-11). A model that is excluded for speed has cards "not counted · Excluded (latency)" and the chip **Too slow**.

@fig:board-chips shows rows with chips.

Table: The chips on a row {#tbl:chips widths=26,74}

| Chip | Meaning |
|---|---|
| **Baseline** | This entrant's model files are the same as one of your baselines (for example the stock model). It is not called a copy (B-13). |
| **Too slow** | Excluded after 3 slow evals in a row with the same files; the official score shows a dash and the provisional score stays (W-12). |
| **same as #N** | The model files match a higher-ranked entrant, so this entrant is shown behind it (@sec:ties). |
| **Banned** | You banned the entrant; the model does not run (E-11, W-08). |
| **Test** | A teacher test entry: never ranked, hidden from students (E-10). |
| **Frozen** | A group with no members left (GR-14). |
| **Teacher decides** | Two entrants might be the same model but the hub cannot tell which is the original. Decide on the page **Ties and code** (B-09). |
| **Same hash note** | Private challenge only, you only: two entrants handed in exactly the same model (B-15). |

![Rows with chips: Too slow, Banned, a baseline and a test entry](../assets/screens/board-chips.png){#fig:board-chips width=95%}

## Cards, dots and colours {#sec:cards}

A **card** is one entrant in one eval (@tbl:cards). The big number is the **after** score. "from 85.00" is the **raw** score. Two small bars show the two pillars (**mAP** and **FP**) with their numbers. The small dot in the corner is the speed result. Hover a card (@fig:board-card-hover) to read the details: for a counted card "#31 score 48.75 from 85.00 · mAP 75.0 · FP 100.0 · latency Fast enough"; for a failed card the reason and the image where it failed ("#12 Failed: Crashed at image 7"); for a grey card "Not counted: …".

![A red card: the hover shows the reason and the image](../assets/screens/board-card-hover.png){#fig:board-card-hover width=70%}

Table: Card colours {#tbl:cards widths=18,38,44}

| Border | Meaning | Rule |
|---|---|---|
| **Gold** with a glow | Best in this eval. All ties are gold. | W-13 |
| **Green** | Counted. | |
| **Red** | Failed through the entrant's own fault. Score 0, and it counts in the window. | R-04 to R-12 |
| **Grey, dashed** | Not counted: a hub problem, or every model failed on the same image. It is skipped in the window and does not touch the speed streak. | R-01, R-32, W-04 |
| **Dotted** | Queued or running (a pulsing dot), or empty (no model yet). | |

@tbl:dots explains the speed dots.

Table: Speed dots {#tbl:dots widths=24,76}

| Dot | Meaning |
|---|---|
| Green | Fast enough. |
| White, yellow, red | 1, 2 or 3 slow evals in a row. The third excludes the model. |
| Red with a cross | Bad output. |
| Grey | Not measured (the hub PC was busy, or the run failed early). |

The reason words on red and grey cards (@tbl:reasons) come from the hub. A red reason is the student's own fault; a grey one is not.

Table: Reasons on cards {#tbl:reasons widths=26,18,56}

| Reason | Colour | Meaning |
|---|---|---|
| Import error | red | `miner.py` could not import a module (only numpy, opencv, onnxruntime, pillow and pydantic exist). |
| Load error | red | `Miner()` raised an error while loading. |
| Load timeout | red | Loading took longer than **Load timeout**. |
| Out of memory | red | The model needed more than **Memory**. |
| Crashed | red | A crash at image k (the card says "at image k"). |
| Timeout | red | An image took longer than **Image timeout**. |
| Too slow | red | After 20 images the 90th percentile was over twice the limit, and the run was stopped early. |
| Bad output | red | Wrong frame count, wrong types or missing keys. |
| Protocol broken | red | The model wrote to the hub's private channel. |
| Exited early | red | The program ended before the last image. |
| Server problem, Server restart, Scoring error | grey | A fault of the hub. Predictions are kept so a re-score fixes a scoring error. |
| Server busy (not counted) | grey | The hub PC was busy while the model was timed. |
| Image problem | grey | Every model failed on the same image. |
| Server slow | grey | Half or more of the models timed out while loading. |
| No objects in sample | grey | The eval had no ground truth box at all. |
| Excluded (latency), Excluded | – | The model does not run: speed exclusion, or a ban. |
| Invalidated | – | You invalidated the commit (@sec:invalidate). |

## Moving around {#sec:boardmove}

The board shows about 8 cards on a laptop screen, and the last 3 on a phone. Scroll the strips with:

- the **mouse wheel** over the cards (or Shift+wheel), which scrolls to older evals;
- dragging the strip;
- the arrow keys **←** and **→** while the board has the focus; **Home** and **End** jump to the newest and oldest;
- the buttons **Newest** and **Oldest** in the legend.

All rows move together. The page itself never scrolls sideways (O-33). **Click a card** to open that eval (@sec:evaldetail). Only cards that belong to a real result open.

## One eval: the detail page {#sec:evaldetail}

A click on a card opens the eval of that entrant (@fig:eval-detail). Use the arrows at the top to go to the previous or next eval. The page shows:

- tiles: **Score** (with the raw score under it), **Rank in eval** (with the number of images), the two pillars (mAP and FP) and **Latency p95** (with the limit);
- the **per-class** results, with hits, false alarms and misses ("Right column: hits / false alarms / misses.");
- **Latency**: the p95 and p50 of the per-image times, the limit, the maximum and the streak ("2 in a row");
- the **logs** of the run, with **Copy logs** (the program's own output, cut to 64 KB, R-23);
- the **gallery** (@fig:eval-gallery): every image with your boxes (white, dashed), the model's hits (green, solid), false alarms (red, dotted) and misses (orange, dash-dot). Each also has an icon so that the picture works without colour. Sort **Worst first** or **Best first**; filter by class; click an image for the full size.

![An eval detail page](../assets/screens/eval-detail.png){#fig:eval-detail width=95%}

![The gallery: ground truth, hits, false alarms and misses](../assets/screens/eval-gallery.png){#fig:eval-gallery width=95%}

As the teacher you always see these pages. Students see them when the challenge allows it (@sec:reveal). A missing eval shows "Eval N is not available" ("It does not exist yet, it has no result for this entrant (for example a late join), or it is not shared with you.").

**Delete eval** is at the top right of a live eval page (@sec:deleteeval).

## The chart {#sec:chart}

The tab **Chart** (@fig:board-chart) shows after scores over the evals: a thin line for each entrant, a dashed **Best** line (the best score of each eval), a thick line for the top ranked entrant, and dotted vertical lines where that entrant committed a new model. Hover a line to focus it and read its values. A change of interval or settings is marked on the chart.

![The Chart tab](../assets/screens/board-chart.png){#fig:board-chart width=95%}

## Phone and TV {#sec:boardphone}

On a phone (@fig:board-phone) the board shows the last three cards per row and the legend folds up. The TV board (@fig:tv-board) is described in @sec:tv.

![The board on a phone](../assets/screens/board-phone.png){#fig:board-phone width=6cm}

![The TV board for the classroom screen](../assets/screens/tv-board.png){#fig:tv-board width=95%}

# Integrity {#sec:integrity}

This chapter covers everything that keeps the competition fair: baselines, bans, uploading a model for a student, reading code, flags, the copy check, invalidating a commit, deleting a wrong eval, mentor notes and the audit re-run. You need it when something looks wrong, and a little of it (baselines) before you open.

## Entrants and baselines {#sec:entrants}

Open **Admin › Entrants** (@fig:admin-entrants), or **Control › More tools › Entrants**. The page lists everyone competing in the selected challenge with a status chip (@tbl:entrantstatus). On a hub with no entrants it says "Nobody has joined" ("Students join from their challenge page. Add a test entry to try the whole path yourself.").

![Admin, Entrants: entrants, baselines and the TV link](../assets/screens/admin-entrants.png){#fig:admin-entrants width=95%}

Table: Entrant statuses {#tbl:entrantstatus widths=20,80}

| Status | Meaning |
|---|---|
| **Active** | Competes. |
| **Withdrawn** | Removed from the challenge by you or because the person was removed. Data stays. |
| **Banned** | The model stops running and the entrant leaves the ranking; hidden from students; data stays (W-08). **Reinstate** restores it. |
| **Test** | Your own test entry (never ranked). |
| **Frozen** | A group without members. |

Each entrant has a **Manage** menu:

- **Ban**: the window says "Ban NAME: the model stops running and they leave the ranking." Give a **Reason (kept in the audit log)**. A running commit job is cancelled and the active commit withdrawn (C-16).
- **Withdraw**: "Withdraw NAME from the challenge." with a reason.
- **Reinstate** (for banned or withdrawn): the entrant becomes active again, without a dialog.
- **Clear speed exclusion**: "Start NAME's speed streak over. They can be ranked again." Give a reason. The student is told, and a system message goes to the challenge chat ("The speed exclusion of NAME was cleared."), T-12. The model must still be fast enough: if it is not, the streak builds again.
- **Upload a model for them**: for a student whose repository is unavailable (for example Gogs is down or the push is refused). Choose a **zip** with `miner.py` and the `.onnx` file at the top (or inside one top folder, which is removed), give a reason, click **Upload**. The same file rules apply as for a student commit, and the zip is checked for unsafe paths, links and size. The commit has the source "Teacher upload", does not count in the daily limit, its first-seen time is the upload time, and the entrant is told (C-39). The toast says "Model uploaded". A bad zip gives for example "This zip is not safe or not readable." or one of the file messages of @tbl:fileerr.

The button **Test entry** (top right) adds an entry for yourself that is never ranked and hidden from students ("Test entry added (never ranked)"). It needs your own Gogs account to be linked and verified (Account page); otherwise: "Link and verify your Gogs account first." With it you can try the student path: open the address `/c/SHORTNAME/model` yourself.

### Baselines {#sec:baselines}

A **baseline** is a model of yours that runs in every eval for comparison but is never ranked ("A model of yours that runs in every eval for comparison. It is never ranked."). Upload at least one: the stock model of the model family you teach, such as `yolo11n`.

1. In the card **Baselines** type a **Name** (up to 40 characters, default `baseline`).
2. Click **Choose zip** and pick a zip with `miner.py` and the `.onnx` file (up to 200 MB). The student kit has a sample `miner.py`.
3. Click **Add baseline**. A progress bar shows the upload. The toast says "Baseline added". The name appears as a blue chip.

Why it matters:

- Its card shows what a plain model scores, so you can judge θ (@sec:advscoring).
- A student who commits exactly the stock model gets the chip **Baseline** and not a copy flag (B-13).
- Its timings in the first evals give you the data for the speed limit (@sec:speedlimit).
- **Pre-label with a model** in the labelling window uses it (@sec:label-panel).
- Without one, the checklist shows the advice "Optional: baseline model" and the board has nothing to compare with ("No baseline model to compare with").

Upload several baselines if students will start from several stock models, so that every stock model gets a baseline chip.

## Reading code {#sec:codeview}

Open **Control › More tools › Code** (@fig:val-code). Pick an entrant on the left. The page lists their commits (newest first): the short commit, a state chip (@tbl:commitstates), the source (**Teacher upload** if you uploaded it), the time and the commit message. Each commit has chips for its files with their sizes. Click `miner.py` to read it with line numbers.

Table: Commit states {#tbl:commitstates widths=22,78}

| Chip | Meaning |
|---|---|
| **Counting** | The active model. |
| **Replaced** | An older model, replaced by a newer commit. |
| **Waiting**, **Fetching**, **Checking**, **Load test** | The commit is being processed. |
| **Failed**, **Refused** | The commit did not pass; the active model is unchanged (C-33). |
| **Withdrawn** | The entrant was banned or withdrawn. |
| **Invalidated** | You invalidated it (@sec:invalidate). |

Under the code, two badges show hidden characters: "No hidden characters", or "N hidden characters" and "N direction controls" with the line numbers. Invisible characters and text-direction controls can make code read differently than it runs, so check them (C-32). The `.onnx` files are never opened: the page shows "Model files are never opened here. Size and hash only." with the size and the SHA-256. The buttons **Raise a flag** and **Write a note** open the next pages for the same entrant.

![The code view: commits, files and the code with line numbers](../assets/screens/val-code.png){#fig:val-code width=95%}

## Invalidate a commit {#sec:invalidate}

In the code view, a commit that is **Counting**, **Replaced** or in the final has two buttons for you:

- **Invalidate (not counted)**: for an honest mistake. The model stops running, and its evals leave the window and the tie-break.
- **Invalidate (score 0)**: for cheating. The model stops running, and its evals count as 0. The student is notified.

Each asks for a **Reason** and shows its meaning: "Invalidate commit ABCDEFG: the model stops running, and its evals leave the window and the tie-break (not counted). Use this for an honest mistake." The student gets the notice "Your commit ABCDEFG in TITLE was invalidated by the teacher: REASON". The toast says "Commit invalidated". To remove the student altogether use **Ban** (@sec:entrants). Both are written in the audit log (C-40, W-09).

## Flags {#sec:flags}

A **flag** records a worry about an entrant or about the data, with evidence. Validators and you can raise flags; only you decide. Open **Control › More tools › Flags** (@fig:val-flags). Flags raised by validators also appear in **Needs you** as "Flag: KIND".

**Raise a flag:** click **Raise a flag**. Choose the **Entrant** (or "The whole challenge"), the **Kind** (**Copied code**, **Broke a rule**, **Suspicious code**, **Results differ between runs**, **Wrong label**, **Other**) and write the **Evidence** ("What you saw: file, line, commit, who it matches…"). Click **Send flag**. The toast says "Flag sent to the teacher". Evidence is required: "Describe what you saw (evidence)."

**Decide:** the tabs **Open**, **Resolved** and **Dismissed** list the flags. For an open one click **Resolve** (write what you decided and did) or **Dismiss** (write why this is not a problem). Both need text. The toast says "Flag closed", and the decision is shown on the card under "Decision:". If a flag leads to a punishment, use **Invalidate** or **Ban** separately.

![Flags: open flags with their evidence](../assets/screens/val-flags.png){#fig:val-flags width=95%}

## The copy check and ties {#sec:ties}

In a **public** challenge the hub compares the models with the SN44 rule so that a copy does not beat its original (B-01 to B-20). @fig:tiebreak shows the steps; in short:

1. Models with the **same hash** (the same `.onnx` files) are the same at once.
2. Otherwise the hub compares their scores in evals where both were active: the 10 most recent evals where both scored above 0 (at least 8 needed), and if 2 or more differ by more than the **Tie threshold** the models are different. Then 10 older evals chosen by a fixed hash (at least 8 needed): different only if 3 or more differ. About 18 common evals are needed before a score-based match is possible. A score-based match counts only if the predictions also agree (the mean overlap of matched boxes at least 0.95, and at least 95 per cent of boxes matched), so honest models of similar skill are not flagged (B-02).
3. The **original** is the entrant who first had that model hash in their repository (any branch, any challenge); git dates are never used (B-08, B-10, G-32). A copy goes below the original with the chip "same as #N", or out of the ranking, as **Copy placement** says (B-20). Both entrants are notified when a chip changes (B-18).
4. When both appeared in the same poll, or the original is unknown, the chip **Teacher decides** appears and nobody is moved down until you decide (B-09).

![The copy check: hash, recent and historical samples, grouping and the original](../assets/diagrams/dg-tiebreak.png){#fig:tiebreak width=70%}

A baseline match gets a **Baseline** chip, never a copy flag (B-13). In a private challenge no comparison is made (B-15).

**Decide a pair.** Open **Control › More tools › Ties and code**. The card **Same model or not?** says: "When two entrants score almost the same, the board may call one a copy. You can decide for a pair." A yellow line "Waiting for your decision:" names entrants with the chip **Teacher decides**. Choose the **First entrant** and the **Second entrant**, choose **Same model** or **Different**, click **Save decision** and give a reason. The window says "NAME and NAME: Same model. The board is rebuilt." Your decision is stored for that pair of model hashes and survives later recalculations (B-14). The page needs two entrants with a committed model ("Needs two entrants with a committed model.").

**Make code public.** After a challenge is finalized, the card **Code for everyone** ("After the challenge is finalized, students can read each other's code.") has **Make code public** and **Make private again**. Before that it says "Available after the challenge is finalized." and the buttons are grey. A try before finalizing gives "This is possible only after the challenge is finalized."

## Mentor notes {#sec:notes}

**Control › More tools › Notes**: pick an entrant ("Pick an entrant…"), write a **New note** (up to 4000 characters; "A hint or a question for them…"), click **Send note**. "The entrant's members are notified and can read it." The older notes are listed below, newest first, with the author and time. Use notes for hints, not for decisions.

## Audit re-run {#sec:rerun}

**Control › More tools › Re-run**: "Run a stored result again on the same images. The score does not change; a mismatch raises a flag." Each entrant shows its last 8 eval cards. For a counted one click **Re-run**. The chip shows **Waiting** or **Running**, and then **Same result** or **Differs** with the overlap value ("IoU 0.98", "How much the boxes overlap, from 0 to 1."). A model whose answers differ between two runs on the same images behaves randomly; the flag kind **Results differ between runs** fits (R-26). "Could not run" shows when the job failed; "Started" shows when the job state cannot be read. The page says "No results yet" before the first eval.

## Delete an eval {#sec:deleteeval}

Use this when a wrong eval slipped in, for example a bad image. Open the eval from the board (click a card), click **Delete eval** at the top right, then in the box:

1. read "Delete eval #N? It leaves every window, the tie-break and the latency streaks, for everyone. The data is kept and the deletion is audited. Give a reason and type SHORTNAME.";
2. write the **Reason** (at least 3 characters) and type the short name;
3. click the red **Delete eval**. The toast says "Eval deleted." and the board opens.

The eval is soft-deleted: it leaves every window, the tie-break and the streaks (W-14), but its data stays. Only live evals can be deleted.

## Messages in the integrity tools {#sec:integrity-messages}

@tbl:integrity-msgs lists the messages of these tools.

Table: Messages of the integrity tools {#tbl:integrity-msgs widths=44,56}

| Message | Cause and fix |
|---|---|
| Link and verify your Gogs account first. | You added a test entry without a verified Gogs account. |
| Describe what you saw (evidence). / Please give a reason. | A required text is empty. |
| This commit is not found (Not found.) | The commit does not belong to this challenge. |
| This zip is not safe or not readable. | The zip of an upload or baseline has unsafe paths, links, is too large or is not a zip (C-39). |
| miner.py must be at the top of the repo. / All code must be in miner.py (NAME is not allowed). / Add at least one .onnx model file. / Remove NAME: this file type is not allowed. Export your model to ONNX. | The zip fails the same file rules as a student repository (@tbl:fileerr). |
| This action is not possible. | The status or action is not valid for this entrant. |
| The final eval is still running. | Wait until the final eval is done. |

Table: File messages for uploaded models {#tbl:fileerr widths=50,50}

| Message | Rule |
|---|---|
| miner.py must be at the top of the repo. | C-18 |
| All code must be in miner.py (NAME is not allowed). | C-20 |
| Add at least one .onnx model file. | C-19 |
| Remove NAME: this file type is not allowed. Export your model to ONNX. / Remove __pycache__ and .pyc files. | C-21 |
| Export the ONNX with all weights inside one file (no .onnx.data). | C-21 |
| NAME is a symlink. Push the real file. / NAME is a submodule. Remove it. | C-23 |
| Git LFS isn't supported — push the real file. | C-24 |
| Too many files (max 200). / Folders are nested too deep (max 4). / NAME: the path is too long. / NAME is too large. / The repo is larger than the limit. | C-25 |
| NAME: this file name is not allowed. / NAME: two files have the same name (upper/lower case). | C-26 |
| NAME is empty. | C-27 |
| miner.py is too large (max 256 KB). | C-28 |
| miner.py has a syntax error: DETAIL | C-29 |
| Loading failed: an import is not available (only numpy, opencv, onnxruntime, pillow, pydantic). / MODULE isn't available in the sandbox — use onnxruntime (with numpy, opencv, pillow, pydantic). | C-31 |

# Chat {#sec:chat}

This chapter describes the chat and what you can do in it that students cannot: announce, pin, lock, slow down, mute and delete. You need it to talk to the class and to keep the channel friendly.

## The page {#sec:chatpage}

Click **Chat** (@fig:chat). A number on the tab shows unread messages. The page has three columns: **channels** on the left, **messages** in the middle, and **people** on the right.

![The chat page: channels, messages and people](../assets/screens/chat.png){#fig:chat width=95%}

The list starts with **WHOLE SCHOOL**, then has one block per challenge with its channels (@tbl:channels). A number shows unread messages; a ring means you were mentioned; a lock marks a locked or archived channel.

Table: The channels {#tbl:channels widths=26,22,52}

| Channel | Place in the list | Who can write |
|---|---|---|
| **announcements** ("Teacher posts") | Whole school | Only you. Others read ("Only the teacher posts in announcements"). Setting changes that you announce are posted here (@sec:savebar). |
| **general** ("Everyone") | Whole school | Everyone. |
| One per challenge, named with its short name, for example **fruit-2026** ("This challenge") | under the title of the challenge | Its students and validators and you. Created when the challenge is a draft, students join when it opens, it becomes read-only when it is finalized (H-23). |
| **group · NAME** ("Your group") | under the title of the challenge | The members of the group and you. Validators can read it when the setting `group_channel_validators` is on (default on, GR-24; there is no field for it on the Control page in version 1.0). |

Channels are never deleted. A removed student loses read access, but the messages stay (H-24).

On a phone the channel list and the people list are drawers; the two buttons at the top of the messages open them.

## Writing {#sec:chatwrite}

- **Enter** sends, **Shift+Enter** makes a new line. A message has at most 4000 characters ("The message is too long (max 4000 characters)."). A message over 60 lines is collapsed (H-04).
- A basic markup is understood: bold, code, links and `@mentions`. No HTML works (H-01). Links must start with `http` or `https` (H-02). Invisible and direction characters are removed (H-03).
- **Mentions:** type `@` and pick a name (arrow keys, **Tab** or **Enter**). At most 20 people can be mentioned in one message, and only people who can read the channel are notified (H-07). **@everyone**, **@students** and **@validators** work for you only (H-06).
- **Photos:** use the button, paste, or drag and drop (@fig:chat-photo). Up to 4 photos per message and 10 MB each (H-28, H-29). The hub removes the hidden data, including the GPS place, and shrinks them. Click a photo to see it large, with arrows. You have no upload limit; students have 10 uploads per minute (H-30).
- **Emoji:** the smiley button opens a full picker with search ("Search: smile, fire, banana…", @fig:chat-emoji). It works offline: the colour emoji font ships with the hub (H-18). Click a smiley under a message, or the **+**, to react. A message can have up to 20 different reactions (H-13).
- **Reply** with the arrow on a message. **Edit** your own message within 15 minutes ("(edited)"; others cannot see the old text, you can, H-09).
- A draft is kept for each channel while you switch channels.

![A message with photos, and the photo viewer](../assets/screens/chat-photo.png){#fig:chat-photo width=95%}

![The emoji picker](../assets/screens/chat-emoji.png){#fig:chat-emoji width=80%}

## Search {#sec:chatsearch}

Press **Ctrl+K** (or **Ctrl+F**) on the chat page, or click the magnifier (@fig:chat-search). A panel opens on the right (a full-screen sheet on a phone). Type at least 2 letters (up to 100). Chips: **This channel** or **All channels**, **From** a person, **Has photo**. Results are newest first, 25 at a time ("Load more"). **Up** and **Down** move, **Enter** opens a result and flashes the message, **Esc** closes. Search finds only messages in channels you can read now. Messages deleted by their authors or removed by you are never found, not even by you (the audit log keeps them, H-35). Too many searches: "Too many searches. Wait a few seconds." (30 per minute, H-37).

![Search with results](../assets/screens/chat-search.png){#fig:chat-search width=95%}

## Teacher tools {#sec:chatmod}

Hover a message to see its tools (@fig:chat-moderation). As the teacher you have more than a student.

![The teacher tools on a message](../assets/screens/chat-moderation.png){#fig:chat-moderation width=95%}

- **Pin message** / **Unpin message**: a pinned message shows in a gold strip under the channel title ("Pinned · NAME: text") and in **All pinned (N)**. At most 50 per channel ("At most 50 pinned messages.", H-12).
- **Edit history**: shows the older versions of an edited or removed message ("Before an edit", "Before removal").
- **Mute author**: asks **For how long** (**10 minutes**, **1 hour**, **1 day**, **Until lifted**), optional **In every channel** and an optional **Reason**, then **Mute**. The toast says "NAME is muted". A muted person sees "You are muted in this channel." (H-25). You cannot mute a teacher ("Teachers cannot be muted."). Muted people show a "muted" tag in the people list, for you only (H-32).
- **Delete message**: the window says "It will show as removed. The text and photos stay in the audit log. The author is not muted." The message shows "removed by teacher" for everyone. A student deleting their own message gets "It will show as removed for everybody. Its photos disappear with it." (H-10).

The **shield** button in the channel header (@fig:chat-channel-tools) has:

- **Lock channel** / **Unlock channel**: only teachers can write while it is locked ("Channel locked", "Channel unlocked"). Students see "The teacher locked this channel".
- **Slow mode**: **Off**, **10 s**, **30 s** or **60 s**: one message per person every N seconds ("Slow mode: one message every N s", "Slow mode is off"). Students see "Slow mode is on in this channel."
- **Muted people**: the list of muted people with the scope ("this channel" or "all channels"), the end ("until HH:MM" or "until lifted") and **Lift** ("Mute lifted"). Empty: "Nobody is muted here."

![The shield menu: lock, slow mode, muted people](../assets/screens/chat-channel-tools.png){#fig:chat-channel-tools width=60%}

## Automatic messages and notifications {#sec:chatauto}

The hub posts automatic messages in the challenge channel when the challenge opens, pauses, resumes, ends, is re-opened, is extended, is finalized, goes back to review, and when you clear a speed exclusion (H-22), for example "FRUIT is open.", "FRUIT is paused.", "FRUIT is ending. Commits are closed.", "FRUIT is final. Results are published." They are marked "Automatic message". The bell lists notifications for each person (200 are kept, and repeated ones are joined, H-26). Final-eval notices carry no score before Finalize.

## Messages in the chat {#sec:chat-messages}

@tbl:chat-msgs lists the messages of the chat.

Table: Messages of the chat {#tbl:chat-msgs widths=44,56}

| Message | Cause and fix |
|---|---|
| Write a message first. | The message is empty. |
| The message is too long (max 4000 characters). | Shorten it. |
| Slow down a little. | Too many messages: 5 in 10 seconds or 20 in a minute (H-05). |
| You just sent the same message. | The same text twice within 60 seconds. |
| Slow mode is on in this channel. | Wait for the slow-mode time. |
| You are muted in this channel. / This channel is locked. / This channel is archived. / You can read but not post here. | The channel does not allow you to write (it applies to students; you can write in locked channels). |
| That message cannot be replied to. / This message was deleted. | The message is gone. |
| Please send again. | A repeated send id; the hub asks to send again (H-17). |
| Messages can be edited for 15 minutes. | The edit window is over. |
| At most 50 pinned messages. | Unpin another message first. |
| This photo is larger than N MB. / At most N photos per message. / A photo is not available any more. Add it again. | Photo limits (H-28, H-29). |
| This message already has N different reactions. / Unknown reaction. | Reaction limits (H-13). |
| Type 2 to 100 characters to search (or pick a person or "Has photo"). | The search text is too short or too long. |

# The end of a challenge {#sec:end}

This chapter takes you from the end time to the published ranking and the grades file: what the hub does by itself, what you check, how to finalize, export, reveal and, if needed, re-open. You need it once per challenge, at the most important moment.

## What happens at the end time {#sec:endauto}

At the end time (or when you press **Stop now…**, @sec:stop) the hub does these steps by itself:

1. **Commits freeze.** The state becomes **Ending**: "Ending · the last eval is finishing". A commit that was already started has 2 minutes to finish its fetch; the request time (in UTC) decides whether it counts (C-14, F-05).
2. A **live eval that is running** finishes first and counts (L-10, L-11, F-06). No eval starts at or after the end time.
3. The hub runs the **final eval** on the hidden Final pool: the state is **Final running**. Each entrant is run with the model that was active at the end time (C-41).
4. When all results are in, the state becomes **Final review** and **Needs you** shows "Final ready: TITLE" ("Review the final results, then finalize.").

Special cases (F-01 to F-09): an entrant with no active model has no run and shows "No model at the end". A banned entrant or an invalidated commit has no run. A model that is speed-excluded still runs the final with its own speed gate; if it is too slow in the final it scores 0 with "too slow". Having fewer than the minimum live evals does not stop the final. An own fault in the final is a red 0; before you finalize students see only the category and the rounded speed (F-07). A **server fault** in the final is retried twice by itself; after that **Finalize** is blocked until you act (@sec:finalreview).

If the hub is down over the end time, it ends the challenge at the end time when it starts again and then runs the final (L-28). If the clock of the hub PC jumps past the end time, the hub pauses and asks you (O-49).

## Final review {#sec:finalreview}

In state **Final review** open **Board › Final** (@fig:board-final). This view is also available after finalizing. It shows:

- the title "Final ranking · final eval #N" and the rule: "Ranked by the final eval on the hidden final images" or "Ranked by a blend of the window score and the final eval";
- a table with the **rank**, the entrant, **Final eval**, **Window** and (for the blend formula) **Total**; first place has a gold ring; the name is a link to the final eval page of that entrant (same detail page as @sec:evaldetail);
- entrants without a rank below, with the reason: "No model at the end", "Not counted (server problem)", "Final eval still running", the red category (for example "Crashed"), or "Excluded by the teacher: REASON";
- under the table, "Ties are broken by the window score." (or, for the blend, "Total = blend of window and final. Without a window score there is no total.");
- on the top right, **Download grades (CSV)** (@sec:csv).

![Board, Final: the final ranking in review](../assets/screens/board-final.png){#fig:board-final width=95%}

**Server faults block Finalize.** When final runs failed on the server (the grey reasons Server problem, Server restart and Scoring error), a yellow bar says "N final runs failed on the server. Re-run them, or exclude those entrants, before you finalize." You have two choices (F-08):

- **Re-run server faults**: runs those entrants again on the same frozen images. The toast says "N final runs queued again (same images)." Wait and look again.
- **Exclude** (a button next to the entrant): type a reason of at least 3 characters and click **Exclude**. The entrant is left out of the final ("Entrant excluded from the final."). Use this only when a re-run cannot work.

If **Finalize** is pressed with server faults, the message is "N final runs failed on the server. Re-run them, or exclude those entrants, before finalizing." If a result is still running: "The final eval is still running."

**If a label in the Final pool was wrong.** Final labels are locked after the end: the labelling window shows "Final labels are locked" and asks for a reason to unfreeze, and the change is audited (D-40, F-12). After the fix, press **Re-score** in **Advanced › Repair tools** (available in Final review) so that the final is scored again from the stored answers (@sec:repair).

**Group challenges:** add per-member adjustments on the Groups page now (@sec:adjust).

Before you finalize, tick:

- [ ] The ranking looks right: the top entrants, the order of the last ranks.
- [ ] No entrant is left with "Not counted (server problem)".
- [ ] Flags are decided (@sec:flags) and every copy is placed (@sec:ties).
- [ ] Group adjustments are entered.
- [ ] **Reveal final after finalize** is set the way you want (@sec:reveal).
- [ ] You made a backup (@sec:backups).

## Finalize {#sec:finalize}

Click **Finalize…** (state **Final review**). A window says "This publishes the final ranking. Type SHORTNAME to confirm." Type the short name and confirm. The toast says "Results are final."

What happens (F-13 to F-21):

- The state becomes **Finalized**. The chat posts "TITLE is final. Results are published." and every entrant gets the notice "Final results are in."
- Students see the final ranking and their final details. Members see their own final score and per-class results. The final pictures, boxes and logs appear only if **Reveal final after finalize** is on (F-19); those pictures are then marked **revealed**.
- Pressing **Finalize** twice does nothing the second time (F-13). With no final results at all, finalize still works and the ranking is empty (F-21).
- Equal final scores are ordered by the window score, then share a rank (F-16).
- Changes of scoring settings after the end re-score from the stored answers; changes of runtime settings do nothing (F-18).

## Export the grades {#sec:csv}

The hub gives the results as a file for your marks. There are three places, all the same file (F-22):

- **Board › Final › Download grades (CSV)**;
- **Control › More tools › Grades (CSV)**;
- **Groups › Grades CSV** (group mode).

The file is named `SHORTNAME-results.csv`. It is UTF-8 with a byte-order mark, lines end with CRLF, and cells that could be read as a formula by a spreadsheet are protected (O-50). It opens in Excel, LibreOffice and Google Sheets. Every export is logged in the audit (A-07). The columns are in @tbl:csv.

Table: Columns of the grades file {#tbl:csv widths=28,72}

| Column | Content |
|---|---|
| `final_rank`, `window_rank` | Rank in the final ranking and in the window ranking. |
| `entrant`, `kind` | The nickname (or group name) and `user` or `group`. |
| `student_login`, `student_name`, `nickname` | The student's login, real name and nickname. |
| `member_from`, `member_to` | Group mode: when the member joined and left the group (several rows if a member moved). |
| `window_official`, `window_provisional` | The window scores. |
| `final_eval_score`, `final_state`, `final_score` | The score of the final eval, its state and the final score (the blend, when you chose it). |
| `adjustment`, `adjustment_note` | Group mode: your per-member adjustment and its note. |
| `grade` | `final_score` for a single student; for a member of a group `final_score` plus the adjustment. |

There is one row per student; in group mode one per member and group. Baselines and test entries are not in the file. The hub does not turn scores into school marks; that is your decision. The file is available during the challenge too, with the window scores.

> **Important:** People that you remove later show as "Removed user" in finished challenges. Export the file **before** removing anyone whose name you need on record (P-28).

## Reveal and public code {#sec:reveal-end}

After finalizing, two things are up to you:

- **Reveal final after finalize** (@sec:reveal) decides whether students may see the final pictures with your boxes and their logs. Switch it off before finalizing if you will reuse the final pictures. Pictures that were shown can never be a hidden Final again (I-07, F-19).
- **Make code public** (**Control › More tools › Ties and code**, @sec:ties) lets students read each other's `miner.py` after the challenge. Learning from the winner is a good lesson; decide at the end.

## Re-open, archive, and keep the data {#sec:reopen-end}

- **Re-open…** (@sec:reopen) runs the challenge longer. The published ranking is withdrawn, and the final pictures that were revealed stay revealed (L-14).
- **Archive** (@sec:archive) files the challenge. Nothing is deleted.
- The hub keeps predictions for 180 days after finalizing, rejected inbox pictures for 30 days, and the audit log and summaries forever (O-47).
- Make a backup after finalizing (@sec:backups).
- For the next round use **Duplicate** (@sec:duplicate) and prepare **new Final pictures**.

# Health, audit and site settings {#sec:admin}

This chapter explains the pages that keep the hub healthy: Health with calibration and backups, the Audit log, and the Site settings. You need them every week for a minute, and in a hurry when something is wrong.

## Health {#sec:health}

@tbl:health-tiles explains each tile.

Open **Admin › Health** (@fig:admin-health). The top right shows the version, the hub's time and its time zone. The page refreshes by itself every 15 seconds. Tiles show:

Table: The health tiles {#tbl:health-tiles widths=24,16,60}

| Tile | Good | Problem |
|---|---|---|
| **Container engine** | **OK** | **Down**: the private container engine does not answer. Evals are skipped (never scored as zero) until it is back (O-18). On the hub PC: `sudo chub start`. |
| **Sandbox** | **OK** | **Not ready**: press **Calibrate**. |
| **Gogs** | **Connected** | The other states of @tbl:gogs-states. |
| N GB **free of M GB** | green | Yellow under 5 GB. Under 5 GB uploads and evals stop; under 1 GB the hub is read-only (O-35). |
| N GB **free for the sandbox engine (images, containers)** | green | Yellow when low. Under 5 GB old containers and layers are removed; under 2 GB new evals pause by themselves and start again when space is back (O-36). |
| **Clock** | **Steady** | **Jumped**: "The clock moved by itself. Running evals were paused; check the machine time." (L-26). |
| **Jobs waiting** | a number, with a chip per lane | A number that only grows means the workers are stuck (@sec:trouble-eval). |
| **Audit chain** | **OK** | **Broken**: the tamper check failed (@sec:audit). |

The time-zone note appears when your browser's zone differs from the hub PC's (@sec:timezones). **Calibrate** and **Calibrate again** run the sandbox test (@sec:calibrate) and show the list of checks. A model's timing changes when the machine is busier or slower than at calibration; if it drifts, **Needs you** says "Sandbox timing drifted N%" (the hub also re-checks itself after every 20 evals, O-56). Run **Calibrate** again then; do it when no eval is running.

## Backups {#sec:backups}

The card **Backups** on the Health page shows the state of the nightly backup:

- "Last nightly backup: DATE." (green);
- "The last nightly backup failed: REASON" (yellow): the target is missing or full;
- "No nightly backup yet. The first one runs tonight; a manual one: chub backup."

The hub makes a backup every night by itself and keeps 7 daily and 4 weekly copies. It warns when the backup is on the same disk as the data ("Backup is on the same disk"); a USB stick or a second disk is better (O-40). A backup holds everything: the database, the pictures, the labels (including the hidden Final), the settings and the Gogs token. For that reason it is **not** available for download in the web page, the file is readable by the server account only, and every backup is logged (O-41, A-07).

A manual backup is done on the hub PC: `sudo chub backup /media/YOURNAME/STICK` (on Windows: `wsl -d chub -u root -- chub backup C:\Backups`). Restoring and moving to another PC are in the Operations and Maintenance Guide (CHUB-OPS) and the Installation Guide (CHUB-INS).

**Backup passphrase (optional).** With a passphrase every new backup is encrypted, so a lost USB stick shows nothing (AES-256-GCM, O-41). The card says "Off: backups are not encrypted (they are readable only by the server account)." or "On: every backup is encrypted. You need the passphrase to restore one."

1. Type a **New passphrase (8–200 characters)** and the same passphrase again.
2. Click **Set passphrase** (or **Change passphrase**). Type your hub password in the window ("Encrypt all new backups with this passphrase? Without it they cannot be restored.").
3. The toast says "Backup passphrase saved". To stop encrypting, click **Remove passphrase** ("New backups will not be encrypted. Backups already made keep their passphrase."); the toast says "Backup passphrase removed".

> **Warning:** Write the passphrase on paper and keep it with the backup USB stick. Without it an encrypted backup can never be restored. Older backups keep the passphrase they were made with. A wrong passphrase, a changed byte or a cut-off file is refused when restoring and nothing changes.

An invalid passphrase gives "The backup passphrase must be 8 to 200 characters on one line."

## The audit log {#sec:audit}

Every change by a teacher, and by the hub itself, is written to the audit log: who, role, address, time (UTC), what, and the old and new values (A-01). Open **Admin › Audit** (@fig:admin-audit).

![Admin, Audit: who changed what and when](../assets/screens/admin-audit.png){#fig:admin-audit width=95%}

- A chip at the top shows **Log intact** ("The tamper check passed.") or **Log broken** ("The tamper check failed. Someone changed the log."). The log is a chain: each line holds a fingerprint of the one before (A-08).
- **Filter by action** takes the beginning of an action code, for example `site.` (site settings), `challenge.` (challenge changes), `user.` (people), `eval.` (evals and skipped slots), `commit.`, `group.`, `grades.` or `machine.`. The checkbox **This challenge only** limits the list to the selected challenge. **CSV** downloads the filtered list (every export is logged).
- The table has **When**, **Who** ("System" for the hub itself), **What** (a readable name, the object, and the exact action code in small type) and **Change** (the reason and the old and new values). A chip "N together" marks a batch of changes saved together.
- **Older entries** loads the next 200 lines. Nothing is ever deleted (A-12).

**Undo a setting change.** Rows that can be undone have a button **Undo** (A-03). It opens "Put the old values back for these N change(s). It stops if a value was changed again later." Type your password and confirm. The toast says "N change(s) undone". If a value was changed again later, nothing is undone and the window lists "These values changed again later; undo those first:" with "KEY (changed in entry #ID)". Only changes of challenge settings and site settings can be undone. Other actions (banning, invalidating a commit, deleting an eval, finalizing, resetting a password) show no button; they cannot be reverted (A-06, "This change cannot be reverted."). Sensitive settings are also not offered. An undo is itself written in the log.

When a slot did not start an eval, look here: filter by `eval.` and read the lines named `eval.skipped` with the reason (@tbl:skip).

Table: Why a slot was skipped (`eval.skipped`) {#tbl:skip widths=24,76}

| Reason | Meaning |
|---|---|
| `calibration` | This is a new computer; calibrate first (O-42). |
| `sandbox_down` | The engine is down or the self-test failed (O-18). |
| `disk_low`, `engine_disk_low` | Too little disk space (O-35, O-36). |
| `teacher` | You pressed **Skip next**. |
| `busy` | The previous eval was still running (L-22). |
| `no_models` | No entrant has an active model (L-32). |
| `pool_small` | The Live pool has too few usable pictures (I-01). |
| `no_gt` | The pictures chosen contain no object at all (I-09). |

A slot outside the eval hours is skipped without a line.

## Site settings {#sec:site}

Open **Admin › Site** (@fig:admin-site). Edit and click **Save N changes**. The toast says "Settings saved". Every change is audited and can be undone (@sec:audit).

![Admin, Site: the whole-site settings](../assets/screens/admin-site.png){#fig:admin-site width=95%}

@tbl:site lists the site settings.

Table: Site settings {#tbl:site widths=24,16,60}

| Field | Default | Meaning |
|---|---|---|
| **Site name** | Challenge Hub | Shown in the top bar and on the sign-in page. |
| **Sign-ups open** | on | Off: "new people cannot register." They see "Sign-up is closed. Ask the teacher." |
| **Limits per computer address** | on | "Slows down floods. Turn off only for one shared lab address." 20 sign-ups per address per hour; off means 200 for the whole hub. Account limits stay on (S-01, S-02, P-17). Switch it off when the whole class sits behind one address. |
| **Default theme** | Midnight Glass | The theme that people see before they choose their own. |
| **Hidden themes** | none | Theme ids, comma separated (for example `sakura, sunset`). Students cannot pick them. |
| **Allowed name scripts** | LATIN | For example `LATIN, HANGUL`. Nicknames may use only these scripts, and only if the installed fonts can show them (P-11). |
| **Allowed host names** | none | Names (besides IP addresses) under which the hub may be reached, for example `hub.school.lan`. Empty means IP addresses only. A request with another host name is refused (S-12). |
| **Default verify repository** | `tv-verify` | The repository in which students put their `.verify` file. New challenges copy it. |

## Commands on the hub PC {#sec:cmds}

You rarely need the command line. These commands run on the hub PC with administrator rights (`sudo chub …` on Linux; on Windows `wsl -d chub -u root -- chub …`). The full list is in the Operations and Maintenance Guide (CHUB-OPS).

@tbl:cmds lists the commands.

Table: The commands a teacher may need {#tbl:cmds widths=30,70}

| Command | What it does |
|---|---|
| `chub status` | Is it running, which web address do students use, is the sandbox OK, when was the last backup. |
| `chub start`, `chub stop`, `chub restart` | Start, stop or restart the engine and the hub. |
| `chub logs hub` | The last 100 lines of the hub log. |
| `chub selftest` | Test this computer (engine, sandbox limits, sample miner), about 30 seconds. |
| `chub backup [FOLDER]` | A backup into one `.chubbak` file, safe while the hub runs. |
| `chub reset-teacher NAME` | Show a temporary password for a teacher who forgot it. |
| `chub setup-code` | Show the first-teacher setup code (only while no teacher exists). |
| `chub diagnostics` | A zip for getting help; it holds no passwords and no tokens. |

# A term with a class: a week-by-week plan {#sec:plan}

This chapter is a plan for a whole challenge, from the preparation to the last grade. It is for the teacher who runs a challenge for the first time. The numbers are suggestions that fit a class of 20 to 30 students on one hub PC; the hub's capacity for your hub PC was not measured here, so watch the first evals (@sec:plan-w0).

## Choose the shape {#sec:plan-shape}

Decide these things first. @tbl:plan-shapes gives a start.

Table: A start for the settings {#tbl:plan-shapes widths=28,36,36}

| Setting | A short challenge (2 weeks) | A longer challenge (4 weeks) |
|---|---|---|
| Eval hours | on, 08:00 to 18:00 (weekdays) | on, 08:00 to 18:00 (weekdays) |
| Eval every | 30 min (about 100 evals a week) | 30 or 60 min (100 or 50 evals a week) |
| Minimum evals / window | 30 / 30 | 30 / 50 |
| Images per eval | 30 to 50 | 50 |
| Commits per student per day | 3 | 3 |
| Live pool | at least 5 × images per eval | at least 5 × images per eval |
| Final pool | at least 150, if you have them | at least 150 |
| Visibility | **Public (tie-break)** if you want the copy check | the same |

@tbl:evalsweek shows how many evals fit in a week for each interval. Evals run on a grid: start time plus a whole number of intervals. A slot missed (for example outside eval hours) is never run later.

Table: About how many evals fit in a week {#tbl:evalsweek widths=30,35,35}

| Eval every | Day and night | Eval hours 08:00 to 18:00, Monday to Friday |
|---|---|---|
| 10 min | 1008 | 300 |
| 15 min | 672 | 200 |
| 30 min | 336 | 100 |
| 60 min | 168 | 50 |

Three rules of thumb:

- The interval must be **longer than one eval takes**. When the next slot comes while an eval is still running, that slot is skipped as busy (L-22). Watch the status card in the first evals ("eval #N is being scored (D of T done)") and choose an interval of at least twice the time one eval takes. The more students and images, the longer an eval takes.
- Choose **Minimum evals** so that a student who commits on day 1 is ranked by day 2 or 3. Fewer evals per week need a lower minimum.
- Use **Eval hours** when the hub PC is also used for lessons, or when you want evals only during the day. Evals run nights and weekends otherwise, and students may find that more motivating or less so.

## Week 0: prepare (one to two weeks before) {#sec:plan-w0}

- [ ] **Hub and Gogs.** The hub PC runs, IT made `challenge-bot`, Gogs is **Connected** (@sec:gogs). Calibrated (@sec:calibrate). Classes added (@sec:classes).
- [ ] **Photos.** Collect more than you think you need: for 50 images per eval, at least 250 Live, and 150 Final (@sec:why-images). Look at each class: every class must appear in Live and Final. Photograph the same kind of scenes that students will meet.
- [ ] **Label and review** every photo yourself or with helpers (@sec:labeling). Use validators to send extra photos (@sec:validator-photos).
- [ ] **Make the challenge** as a draft, with the task text, the classes in the right order and the end date (@sec:wizard). Send the pictures with **Split automatically** (@sec:send).
- [ ] **Upload baselines** (@sec:baselines).
- [ ] **Set the visibility** to **Public (tie-break)** if you want the copy check (@sec:advcopy), and set eval hours, window and limits (@sec:advanced).
- [ ] **Rehearse.** Make a test entry (@sec:entrants), open the challenge, commit a model of your own with the student path (CHUB-USR describes it), watch two or three evals, and look at the line under **Speed limit per image**. Use the suggestion. Press **Back to draft** only if nobody has committed (@sec:backdraft); otherwise delete nothing and just keep going.
- [ ] **Prepare the lesson:** the student kit (CHUB-USR), the address of the hub, the Gogs address, and a handout with the rules of your challenge.
- [ ] **Backup** (@sec:backups).

## Week 1: launch {#sec:plan-w1}

@tbl:plan-w1 lists the days of week 1.

Table: What to do in week 1 {#tbl:plan-w1 widths=20,56,24}

| Day | What you do | Where |
|---|---|---|
| Before lesson 1 | Open the challenge. Check **Home › Needs you** is clear. Show the TV board on the classroom screen. | @sec:lifecycle, @sec:tv |
| Lesson 1 | Students sign up, link Gogs, make their repository, and join. You approve sign-ups in bulk with **Approve all**, and look at the **Gogs** chips. Help with the `.verify` file. | @sec:approve |
| Lesson 1, end | The first commits arrive; the first evals run. Explain the board: cards, colours, dots, "Not ranked yet". | @sec:board |
| After lesson 1 | Check the board, **Needs you**, the Health tiles. Fix the speed limit with the suggested value. Post an announcement with the rules. | @sec:speedlimit, @sec:chat |
| Day 3 to 5 | Reset forgotten passwords. Look at red cards: crashes mean the student needs help; grey cards mean a hub problem. | @sec:reset-password, @sec:cards |

Tell the class: you may commit up to N times a day; a card is red when your own model fails; a grey card is not your fault; three slow evals in a row exclude a model; copying a model is detected and the copy goes behind the original.

## Week 2: improve {#sec:plan-w2}

- Watch the leaders and the **Chart**. Congratulate improvements in the chat.
- Ask the validators to read code, raise flags if they see copies, and write mentor notes (@sec:flags, @sec:notes).
- Answer flags in **Needs you** (@sec:flags). Decide **Teacher decides** pairs (@sec:ties).
- Check **Health** once a day. Make a backup on the first day of the week.
- If most students are not ranked yet, lower **Minimum evals** (@sec:advwindow) and post the change in the announcement window.
- If the pictures start to repeat, add more Live pictures (@sec:send). A new Live picture is used from the next eval (I-02).
- If you found a wrong label, fix it and press **Re-score** (@sec:repair).

## Week 3 (or the last week): prepare the end {#sec:plan-w3}

- Tell students the **end time** and what happens: commits freeze at the end time; the final eval runs on hidden pictures; the ranking is published only after you finalize.
- Decide **Reveal final after finalize** and **Make code public** (@sec:reveal-end).
- Extend the end with **+ 1 day** if needed. Extending is free before the end (@sec:everyday).
- Check that nobody is excluded unfairly: look for the chip **Too slow** on the board (@sec:speedlimit).
- Backup. Check free disk space (@sec:health).
- In group mode: make sure every group still has a leader (@sec:leader).

## The end day {#sec:plan-end}

1. At the end time the state becomes **Ending**, then **Final running**. Watch the status card. Do not change settings now.
2. When **Final ready** appears in **Needs you**, open **Board › Final** (@sec:finalreview).
3. Re-run or exclude server faults, decide flags, add group adjustments.
4. **Finalize…** (@sec:finalize).
5. Download the grades (@sec:csv) and save the file in your safe place.
6. Make a backup (@sec:backups) and post a thank-you in **announcements**.

## The week after {#sec:plan-after}

- **Archive** the challenge when you do not need it any more (@sec:archive).
- Make **Code public** if you decided so, and give the class a lesson on the winners' code.
- Write down what you would change. Next round: **Duplicate** the challenge (@sec:duplicate), new Final pictures, and the settings you learned.

## A five-minute daily routine {#sec:plan-daily}

1. **Home**: **Needs you**. Clear it or decide.
2. **Board**: is the last eval recent, are there red cards that students did not notice?
3. **Health** (once a day): all tiles green, backup recent.
4. **Chat**: unread messages, mentions.

# Troubleshooting {#sec:trouble}

This chapter lists problems with their cause and cure, and then every message that a teacher can meet, grouped by area. Use it when something does not work. For messages on a single page you can also look in the chapter of that page.

## The hub does not answer {#sec:trouble-hub}

@tbl:tr-hub lists the problems with a page or the network.

Table: When the hub does not answer {#tbl:tr-hub widths=30,30,40}

| Problem | Cause | What to do |
|---|---|---|
| "Cannot reach the hub. Check the network and try again." | Your browser cannot reach the hub PC. | Check the address and the network. Ask IT: `sudo chub status` on the hub PC. |
| "Something went wrong on the hub. Try again." | A server problem. | Try again. If it stays, look at the log with `sudo chub logs hub` or ask IT. |
| "The database is busy. Try again in a few seconds." | A busy moment of the database (O-37). | Try again. |
| "Session check failed. Reload the page." / "Please sign in again." | The session ended or the page is old. | Reload; sign in again. |
| The page looks old after an upgrade | The browser has old files. | Reload. The hub reloads the page when it sees a new version (O-45). |
| "A text file could not be read (…) — probably a typo in the JSON. The built-in texts are shown until it is fixed." | Someone edited a text file with a mistake (O-51). | Tell IT to fix the file, or undo the change (CHUB-OPS). |
| A "unsupported browser" page | An old browser (O-32). | Use Chrome or Edge 90+, Firefox ESR 115+, Safari 15+. |

## Evals {#sec:trouble-eval}

@tbl:tr-eval lists problems with evals and the board.

Table: Problems with evals {#tbl:tr-eval widths=30,30,40}

| Problem | Cause | What to do |
|---|---|---|
| No new evals appear | The challenge is not open, is paused, or is outside eval hours. | Look at the status card (@sec:lifecycle) and at **Eval hours**. |
| The countdown shows but nothing starts | Slots are being skipped. | **Admin › Audit**, filter `eval.` and read the reason (@tbl:skip). |
| Skipped with `calibration` | A new computer. | **Admin › Health › Calibrate**. |
| Skipped with `busy` | Evals take longer than the interval. | Lengthen **Eval every**, or lower **Images per eval**. |
| Skipped with `no_models` or `pool_small` | Nobody has an active model, or the Live pool is too small. | Wait for the first commits; add Live pictures. |
| **Run eval now** says "An eval is already running." | An eval is running. | Wait for it. |
| An eval looks stuck (the card says running for much longer than the others, "Jobs waiting" grows) | A worker died, for example after a restart. | The hub looks for dead jobs every 30 seconds and recovers them (O-22, L-29). Wait a minute. If it is still stuck, restart: `sudo chub restart`. The eval resumes on the same images before its deadline, otherwise its cards turn grey with "Server restart" (not counted). |
| Many red cards "Too slow" / many students "Too slow" | The speed limit is too low for this hub PC. | Raise the limit with the suggested value, **Save & announce**, then **Re-judge latency** (@sec:speedlimit, @sec:repair). Clear exclusions in **Admin › Entrants**. |
| Many grey cards "Server problem" | The engine or the hub had trouble. | **Admin › Health**. After it is fixed, evals run again. Grey cards are never counted against students. |
| Everything is grey "Image problem" | One picture broke every model. | Find that picture in the eval gallery, fix or remove it, delete the eval (@sec:deleteeval). |
| "Not counted: …" cards with "No objects in sample" | The eval picked pictures with no box at all. | Add positive pictures to Live (I-09). |
| Scores look wrong after you fixed a label | Past evals keep their old label version. | **Advanced › Repair tools › Re-score** (@sec:repair). |
| A student's score is 0.00 with a counted card | The raw score is not above θ. | Normal for weak models (M-07). Lower θ only if it is a mistake. |
| Evals paused: "Sandbox engine disk almost full" | Under 2 GB free on the engine disk. | Free space; evals restart by themselves (O-36). |

## Students and accounts {#sec:trouble-students}

@tbl:tr-students lists problems with sign-up and commits.

Table: Problems with students and accounts {#tbl:tr-students widths=30,30,40}

| Problem | Cause | What to do |
|---|---|---|
| A student cannot sign up: "Too many sign-ups from this computer in the last hour. Wait an hour, or ask your teacher." | The class shares one address and 20 sign-ups per hour passed. | Switch off **Limits per computer address** in **Admin › Site** (@sec:site). **Needs you** shows "Sign-ups refused: N in the last hour". |
| "Sign-up is closed. Ask the teacher." | **Sign-ups open** is off. | Switch it on. |
| A student says they cannot commit | Not approved, Gogs not verified, not joined, banned, daily limit, or the challenge is paused or closed. | See @tbl:student-msgs for the message. |
| A student is "Waiting for approval" | You have not approved yet. | **Needs you › Approve all**. |
| A student forgot the password | No e-mail exists. | **Manage › Reset password** (@sec:reset-password). |
| "Too many tries. Wait 15 minutes and try again." | 5 wrong passwords in 15 minutes (S-01). | Wait, or reset the password. |
| A student's Gogs account belongs to another hub account | Duplicate account, or the wrong one linked. | **Manage › Unlink Gogs** on the wrong account (@sec:unlink-gogs). |
| A student left the challenge by mistake | Leaving is allowed before the first commit only (E-06). | Ask the student to join again; after a commit, only you can remove people. |

## Messages that students report {#sec:student-msgs}

Students see these messages on their own pages. @tbl:student-msgs tells you what they mean, so that you can help. The student manual (CHUB-USR) tells students what to do.

Table: Messages that students report {#tbl:student-msgs widths=42,58}

| Message | Meaning and what you do |
|---|---|
| Your account is waiting for the teacher's approval. | Approve the sign-up. |
| This account is disabled. Ask the teacher. | You disabled the account; **Enable** it. |
| Link and verify your Gogs account first. | The student has not verified Gogs. They must get the code and put it in `.verify` in `tv-verify`. |
| There is no Gogs user "NAME". Check the spelling. | A typing error in the Gogs address (G-03). |
| That is an organization. Enter your own account. / That is a user account. Enter the group's organization. | The wrong kind of Gogs name for the mode (G-04, GR-16). |
| This Gogs account is linked to another hub account. Ask the teacher. | G-05: unlink on the other account. |
| This is not the school Gogs server. | The address host is not the hub's Gogs address or an alias. Add the alias in **Admin › Gogs** (G-01, G-33). |
| Repo OWNER/REPO not found — wrong name, deleted, or private without challenge-bot as a Read collaborator. | Often a private repository: the student must add `challenge-bot` as a **Read** collaborator (G-10). |
| That repo belongs to someone else. | The `.verify` file is in someone else's repository (G-11). |
| No .verify file found at the top of the repo on its default branch. / The .verify file is empty. / No code found in .verify. Paste the code exactly. / The .verify file holds a different code. Your current code is CODE. / That code was replaced. Your current code is CODE. / The code expired. Ask for a new code. | The student must paste the current code (`CHUB-XXXX-XXXX`) into a file called exactly `.verify`, at the top of the default branch (G-06 to G-09). A code lives 7 days. |
| Found NAME — the file must be called .verify / Found .verify in a folder — put it at the top level / Found .verify on branch BRANCH — put it on the default branch / The repo is private: add challenge-bot as a Read collaborator | Hints that the hub shows for near misses (G-09). |
| Gogs did not answer. Try again in a minute. | Gogs is slow or down. Check **Admin › Gogs**. Commits are blocked; evals continue (G-24). |
| The hub's Gogs token was rejected. Ask the teacher. / Gogs refused the hub's bot account. Ask the teacher. / The teacher has not set up the Gogs connection yet. | Fix **Admin › Gogs** (@tbl:gogs-states). |
| This challenge is public: make your repo public in Gogs, then commit again. | Public mode needs a public repository (G-21). |
| You used all N commits for today. The count resets at midnight. | **Commits per student per day** (C-08). Raise it if you want. |
| Please wait N seconds. / Too many failed commits today. Fix the problem with Check repo first. | The 60-second wait and the 20 failures a day after failed commits (C-09). |
| A commit is already in progress. / This is already your active model. | C-04, C-05. |
| The challenge is paused — commits are closed. | **Pause also stops commits** is on (@sec:everyday). |
| The challenge ended before this commit finished its checks. Your previous model stays active. | C-14. |
| Only the group leader can do this. / The group has no leader. Ask the teacher to pick one. / Ask the teacher to place you in a group. | Group rules (@sec:leader). |
| You already committed a model. Ask the teacher to remove you. | Leaving after a commit is for you to do: **Entrants › Withdraw** (E-06). |
| Joining is closed. Ask the teacher. / This challenge is for other years or classes. / You were removed from this challenge. / You are banned from this challenge. | **Students may join**; the join filter; withdrawn; banned (E-02, E-03, E-11). |
| You had validator access to this challenge, so you cannot join it. | P-25. |
| Repo NAME is empty. Push miner.py and your .onnx first. / miner.py must be at the top of the repo. / … (the file messages of @tbl:fileerr) / Loading failed … (the load-test messages) | The student's repository does not follow the miner rules (CHUB-USR). |
| The server could not run the load test (not your fault). Please try again. | A hub problem during the load test; check **Admin › Health**. |

## Gogs and the connection {#sec:trouble-gogs}

@tbl:tr-gogs lists problems with the Gogs connection.

Table: Problems with Gogs {#tbl:tr-gogs widths=30,30,40}

| Problem | Cause | What to do |
|---|---|---|
| Chip **Token refused** | The token was deleted, copied incompletely, or the account changed. | Make a new token and paste it again (@sec:gogs). |
| Chip **Not reachable** | Gogs is off or the address changed. | Check the address in a browser on the hub PC; if the address changed, edit **Address** or add an alias (G-33). |
| Chip **Bot account blocked** | IT disabled `challenge-bot`. | Ask IT. |
| **Needs you**: "Gogs user ids changed (N of M)" | Gogs was reinstalled. | **Admin › Gogs › Re-link all by name** (@sec:gogs). |
| Repository missing or renamed | A student deleted or recreated the repository. | The snapshot keeps running; the student gets "Re-link?". First-seen stays with the old repository (G-16). |

## Images and labels {#sec:trouble-images}

@tbl:tr-images lists problems with the image library.

Table: Problems with images and labels {#tbl:tr-images widths=30,30,40}

| Problem | Cause | What to do |
|---|---|---|
| **Open** is grey with a red line "Live pool: X of N images" | Live has fewer reviewed pictures than **Images per eval**. | Add pictures, or lower **Images per eval** (@sec:everyday). |
| **Send** says "Some images cannot go into this pool (see the list)" | Guards (@tbl:guard). | Use the buttons in the window (@sec:guard). |
| **Split automatically** is missing | The challenge is not a draft or scheduled (L-36). | Choose a pool by hand. |
| After **Ctrl+A** and **Mark reviewed**, some pictures still need review | They have no label, only a model pre-label, or boxes under 2 pixels. | Open them in the labelling window (@sec:mark-reviewed). |
| An import report shows "N images match more than one label file" | Ambiguous names. | Rename files so that each picture and label have one unique name stem (D-18). |
| The imported boxes are in the wrong place | The camera-rotation case. | **Check** the pictures in the list and use **Flip** or **Apply camera rotation** (D-10). |
| Pre-label says "No baseline model to compare with" | No baseline uploaded. | @sec:baselines. |

## Group challenges {#sec:trouble-groups}

@tbl:tr-groups lists problems with group challenges.

Table: Problems with groups {#tbl:tr-groups widths=30,30,40}

| Problem | Cause | What to do |
|---|---|---|
| A group cannot commit | Its leader is missing or disabled. | Click the crown on another member (@sec:leader). |
| A group is not on the board | It is not **Approved**, or it is **Frozen**. | Approve it; add members. |
| "Group NAME is outside the size limits." at opening | A group has fewer than min or more than max members. | Change the group or the limits (@sec:advgroups). |
| Students cannot create a group organisation in Gogs | IT disabled organisation creation. | Switch on **Allow leader repo** (GR-21). |

## Other messages {#sec:trouble-other}

@tbl:other-msgs lists the remaining messages.

Table: Other messages {#tbl:other-msgs widths=44,56}

| Message | Meaning and what to do |
|---|---|
| You do not have access to this. / Not found. | A role or object rule. Students never see pages of other students; a page that does not exist returns "Not found" (S-05). |
| That request was not valid. / Please fill in: FIELDS. / Unexpected fields: FIELDS. | A form was not complete. Fill in all fields. |
| Too many tries. Wait a moment. | A rate limit on a command. Wait. |
| The disk is almost full (under 5 GB free). Uploads and evals are stopped until space is freed. / The disk is full (under 1 GB free). The hub is read-only until space is freed. | O-35. Free space on the hub PC. |
| The sandbox engine's disk is almost full, so evals are paused. Free some space on that disk. | O-36. |
| The teacher has not set up the Gogs connection yet. | Connect Gogs (@sec:gogs). |
| Choose a commit from the list (a full 40-character SHA). / That commit was not found. | A commit selection problem on the student's page. |
| The confirm word is wrong (Type the challenge short name to confirm.) | Type the short name exactly as shown. |
| Folder exists / Bad name / Too many folders / Bad folder | Folder names (D-50). These four short texts have no longer wording in version 1.0. |

## The rest of the messages {#sec:msg-rest}

The tables of this section complete the index. They hold messages that students meet while signing up, linking Gogs, joining and committing, and a few messages of your own pages that are not in the chapters above. @tbl:msg-account to @tbl:msg-other list them.

@tbl:msg-account lists the messages of the sign-up and account pages.

Table: Sign-up and account messages {#tbl:msg-account widths=46,54}

| Message | Meaning and what you do |
|---|---|
| Choose a new password first. | The account has a temporary password. The student must change it (@sec:reset-password). |
| The password is too long (at most 200 characters). | Password rules (P-07). |
| This user name is reserved. Choose another one. / This user name is already used. | The login name is not free (P-08). |
| This nickname is not valid. / This nickname is reserved. Choose another one. / This nickname is already used (or looks the same as another one). | Nickname rules (P-10). |
| The name contains hidden or control characters. Type it again. / Name: 1 to 60 characters. / The name is not valid. | Real-name rules (P-09). |
| The year is not valid. | The class list has no such year (@sec:classes). |
| These settings are not valid. | A bad value in the display settings (@sec:appearance). |
| Use a PNG, JPG, WebP or GIF picture. / The picture is too large (max 5 MB, 25 megapixels). | Picture rules (P-13). |
| Enter your Gogs address, for example http://192.168.45.220:3000/yourname. / Enter your Gogs address. / This does not look like a Gogs address. / The address must start with http:// or https://. / Add your Gogs user name to the address. / This Gogs name is not valid. / Never put a password in the address. | The Gogs profile address the student typed is wrong (G-01). |

@tbl:msg-gogs lists the messages of the Gogs link and of repositories.

Table: Gogs link and repository messages {#tbl:msg-gogs widths=46,54}

| Message | Meaning and what you do |
|---|---|
| Ask for a verification code first. / Ask for a new verification code. | The student must press **Get my code** first (G-06). |
| Verified. | The Gogs account is proven. |
| The repo is empty. Push the .verify file first. / The .verify file is empty. Paste your code into it. / The .verify file is too big. It should hold only the code. | The `.verify` file has a problem (G-09). |
| Use your own account (individual) or the group's organization (group mode). | The Gogs name is the wrong kind for the mode (G-04). |
| The group's Gogs organization is not verified yet. | The leader must verify the organisation first (GR-17). |
| Gogs did not answer. Your active model is unchanged; try again later. | Gogs is down; see @sec:trouble-gogs. |
| Repo NAME not found, or the bot has no access (add challenge-bot as a Read collaborator). | A private repository without the bot as a Read collaborator (G-10, G-23). |
| The repo changed owner. Ask the teacher. / The repo changed owner during the download. | The Gogs repository now belongs to another account (G-15, C-17). |
| Mirror repos cannot be used. | A mirror repository (G-19). |
| Downloading the commit failed. Try again. / The bot cannot read this repo. | A temporary Gogs problem, or no read access (C-34). |
| The repo history is too large to download. Ask the teacher. | The history is far too big (G-29). Upload a model for the student (@sec:entrants). |
| The repo was deleted. / The repo was deleted and created again. Re-link it. | G-16. |
| That commit is no longer on any branch (force-push?). | The commit disappeared (C-37). |
| miner.py is too complex to read. | The static check gave up (C-29). |

@tbl:msg-join lists the messages of joining and committing.

Table: Joining and commit messages {#tbl:msg-join widths=46,54}

| Message | Meaning and what you do |
|---|---|
| The challenge is not open. / The challenge has ended. / You cannot join this challenge now. | Draft, ended or closed (C-13, E-01). |
| You already joined this challenge. / Join the challenge first. | E-01. |
| Only students can enter challenges. | A teacher or validator tried to join (E-09). |
| This is a group challenge. Join a group instead. | Group mode (@sec:groups). |
| This group name is not valid. | Group name rules (GR-09). |

@tbl:msg-load lists the messages of the load test.

Table: Load test messages (shown when a commit is checked) {#tbl:msg-load widths=46,54}

| Message | Meaning and what you do |
|---|---|
| Miner() raised an error while loading. | The student's code fails in `Miner()` (R-05). |
| Loading the model took too long. | Over **Load timeout** (R-06). Raise the limit if the model is big. |
| The model needs more memory than allowed. | Over **Memory** (R-07). |
| The miner crashed on a sample image. / A sample image took too long. / The miner exited early. | R-08, R-09, R-25. |
| The output format is wrong (see Check repo). | R-11, R-12. |
| The miner wrote to the hub's private channel. | R-22. |
| The sample images ran far over the time limit. | R-10. |

@tbl:msg-other lists the remaining messages of your own pages.

Table: Other messages of the teacher pages {#tbl:msg-other widths=46,54}

| Message | Meaning and what you do |
|---|---|
| Some of these values were changed again later; revert those first. | An **Undo** in the audit log was refused because a later change touched the same value (A-03). |
| The class mapping is not valid. | An import mapping names a class that the challenge does not have. Choose again. |
| This operation is not possible. | The flip or turn in the labelling window is not valid. |
| Choose sample, live or final. | The pool name was not valid. Choose one of the three pools. |
| Tags are not valid. | The tags of an upload have bad characters. Use letters, digits and commas. |
| Tick the consent box (my photo, no identifiable people). | A validator did not tick the consent box (V-03). |
| Some images have no reviewed label. | Sending to a pool needs reviewed labels (D-56). |
| Images can only be split automatically while the challenge is a draft. | L-36. |
| This image is used by past evals; it was retired instead. | Deleting a picture that evals used keeps it retired (D-33). |
| Too many uploads are waiting for review. | A validator has 1000 photos pending (V-01). |

# Glossary {#sec:glossary}

@tbl:glossary explains the words used in this manual. Words from the Student and Validator Manual (CHUB-USR) that you meet on the board are included.

Table: Glossary {#tbl:glossary widths=26,74}

| Term | Meaning |
|---|---|
| after (score) | The score after θ and β: `β × max(max(raw − θ, 0), floor)`. The big number on a card. |
| audit log | The record of every change, kept forever, with a tamper check. |
| baseline | A model of yours that runs in every eval for comparison and is never ranked. |
| board | The leaderboard of a challenge. |
| calibrate | Test the sandbox and measure this computer (**Admin › Health › Calibrate**). |
| card | One entrant in one eval on the board. |
| card colours | Green counted, gold best in that eval, red own fault, grey not counted. |
| challenge | One competition. |
| challenge-bot | The Gogs account that the hub uses to read repositories. |
| commit | A saved state of a repository; also the act of choosing one as the active model. |
| copy check | The SN44 tie-break rule that compares models to find copies. |
| draft | The first state of a challenge; invisible to students. |
| entrant | Who competes: a student or a group. |
| eval | One scoring cycle with the same images for every active model. |
| final eval | One run on the hidden Final pool after the end. |
| first-seen | When the hub first saw a model in a repository; decides who is the original. |
| flag | A recorded worry about an entrant or the data, with evidence. |
| Gogs | The school's git server. |
| ground truth (GT) | Your labelled boxes on the pictures. |
| group, leader | Group mode: the team, and the member who commits. |
| hub PC | The computer that runs the hub. |
| image library | The **Images** tab: all pictures, folders, labels, review, pools. |
| latency | The time one image takes; the speed limit compares the 95th percentile (p95) with it. |
| latency dot | The corner dot of a card: green fast, white, yellow, red for 1, 2, 3 slow evals, red cross bad output, grey not measured. |
| mAP | Mean average precision: how well the boxes match yours. |
| FP (false-alarm score) | `100 × max(0, 1 − false alarms per image / 10)`. |
| miner | A student's `miner.py` plus `.onnx` model. |
| Needs you | Your queue on Home. |
| official, provisional | The window score once the minimum evals are reached, or before. |
| pool | Sample, Live or Final: where a picture is used. |
| raw (score) | The weighted score before θ and β. |
| reviewed | A label that a person accepted. |
| sandbox | The locked container in which student models run. |
| score window | The last K counted evals (or last D hours). |
| setup code | The one-time code for the first teacher account. |
| short name | The challenge name in addresses and repository names, for example `fruit-2026`. |
| speed exclusion | A model removed from the ranking after 3 slow evals in a row. |
| teacher, student, validator | The three roles. |
| θ (theta), β (beta), floor | Threshold, factor and least value of the after score. |
| tie-break | The rule that places a copy below its original. |
| token | The 40-character key of the `challenge-bot` Gogs account. |
| TV link | A read-only board link for the classroom screen. |
| USB folder | The offline install folder `ChallengeHub-VERSION`. |
| validator | A senior student who audits and mentors; never competes. |
