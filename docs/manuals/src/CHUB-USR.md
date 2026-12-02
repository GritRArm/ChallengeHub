---
id: CHUB-USR
title: Student and Validator Manual
subtitle: How to sign up, build a model, commit it, read your scores and, as a validator, audit and mentor
version: 1.0
date: 2026-12-02
status: Issued for review
audience: Students and validators who use the Challenge Hub web pages (they know Python and YOLO a little)
history:
  - 1.0 | 2026-12-02 | Challenge Hub project | First issue
---

# Welcome {#sec:welcome}

This chapter says what the challenge is, how a normal day looks, and what you need before you start. Every student and
every validator should read it first.

## What the challenge is {#sec:what}

Challenge Hub runs a small classroom copy of the public track of Bittensor subnet 44 (SN44, also called TurboVision).
You train an object detector (a YOLO model), export it to a file with the ending `.onnx`, write a small Python file
named `miner.py`, and push both to your repository on the school **Gogs** server (Gogs is the school's own git
server, a private copy of the idea behind GitHub). Then you press **Commit** on the hub web page. From that moment the
hub tests your model again and again against the other students' models.

Here is the cycle, in plain words:

1. Every few minutes the hub starts an **eval**. An eval is one test round. The hub takes the same set of live images for every active model, so the test is fair.
2. Each model runs inside a locked container called the **sandbox**. Your code gets one image at a time, answers with boxes, and never sees the labels.
3. The hub compares your boxes with the teacher's boxes (the **ground truth**) and gives your model a score.
4. The **board** shows every model's recent scores. Your **window score** (the mean of your last evals) decides your rank.
5. After the end time, one more eval on **hidden final images** decides the final ranking.

The hub is a classroom tool. It is not a Bittensor node, it does detection only (boxes, no polygons or key points), and
it works fully offline inside the school network.

## The three roles {#sec:roles}

Table: What each role does {#tbl:roles widths=18,52,30}

| Role | What the person does | Chapters |
|---|---|---|
| Student | Competes: joins a challenge, builds a model, commits it, reads the scores | 2 to 8, 10, 11 |
| Validator | A senior student who audits and mentors. A validator does not compete and never sees the hidden final images or labels | 2, 3, 8, 9, 10 |
| Teacher | Runs the hub, approves accounts, makes the challenge. The teacher has their own manual | see the Teacher Manual (CHUB-TCH) |

You choose **Student** or **Validator** when you sign up. The teacher confirms or changes it when approving your
account. A student cannot commit as a validator, and a validator cannot join a challenge to compete (E-09, P-25).

## What you need {#sec:need}

- A computer with a modern browser (Chrome or Edge 90 or newer, Firefox, or Safari). A phone works too (@sec:phone).
- The address of the hub, for example `http://192.168.45.10:8090`. Your teacher gives it to you. The hub is usually reached over plain `http` inside the school network. This is normal.
- A Gogs account on the school Gogs server, and its profile address, for example `http://192.168.45.220:3000/minsu`.
- For students: a model in ONNX format and the **student kit** (@sec:kit) from your teacher. The kit contains a `miner.py` template, a checking script, and a portable Python with exactly the packages of the sandbox. You do not need to install anything to use it.

> **Note:** The hub never needs the internet. Pictures, fonts, themes and the emoji of the chat are all inside the hub. If a page looks broken, it is a school network problem, not a missing download.

## How to read this manual {#sec:read}

- Names of buttons, tabs and fields are in **bold**, exactly as on screen. File names, commands and values are in `code` style.
- Every rule has an ID in brackets, such as (C-08). The IDs come from the project's list of rules, so your teacher or a developer can find the exact rule.
- Words you may not know are explained when they first appear and again in the glossary at the end (@sec:glossary).
- Every message you can see on the hub is listed with its meaning and what to do in @tbl:msg-account to @tbl:msg-chat in @sec:messages.
- Pictures show the default theme (Midnight Glass). Your theme may look different, but the meaning of the colours is the same in every theme.
- Example names, example passwords and example codes in this manual are made up. Never use an example password.

## A normal day {#sec:day}

@tbl:day shows what a student does in a typical week. The chapters named in the last column explain each step in
full.

Table: A student's typical cycle {#tbl:day widths=8,52,40}

| Step | What you do | Where it is explained |
|---|---|---|
| 1 | Sign up and link your Gogs account (once) | @sec:account |
| 2 | Join the challenge (once) | @sec:join |
| 3 | Download the sample set, train, export ONNX, edit `miner.py` | @sec:model |
| 4 | Run `local_check` on your own PC | @sec:localcheck |
| 5 | Push to Gogs, press **Check repo** | @sec:check |
| 6 | Press **Commit** | @sec:commit |
| 7 | Watch your cards on the board and in **Evals** | @sec:evals, @sec:board |
| 8 | Read the failures, improve the model, go back to step 3 | @sec:evalpage |

# Your account {#sec:account}

This chapter covers signing up, proving that your Gogs account is yours, waiting for the teacher, and signing in. It
is for every student and validator. The teacher's own first-start page is described in the Installation Guide
(CHUB-INS).

## Signing in {#sec:signin}

Open the hub address. If you are not signed in, the sign-in page opens (@fig:signin).

![The sign-in page: user name, password and the "Keep me signed in on this computer" switch](../assets/screens/auth-signin.png){#fig:signin width=60%}

1. Type your **Username** and **Password**.
2. Switch on **Keep me signed in on this computer** only on a computer that is yours. Without it, the hub signs you out after 2 hours without activity. With it, you stay signed in for 14 days (P-22).
3. Press **Sign in**.

You can be signed in on several devices at the same time. If the teacher has not opened sign-up, the page says
"Sign-up is closed. Ask your teacher for an account."

What can go wrong:

- A wrong password shows "User name or password is wrong." (@fig:signin-wrong). The hub uses the same words for a wrong user name, so nobody can find out which user names exist.
- After 5 wrong tries in 15 minutes on one account from one computer, the hub refuses further tries and shows "Too many tries. Wait 15 minutes and try again." (@fig:throttled, S-01). Wait, then try again. Do not keep pressing the button: every try counts.
- A disabled account shows "This account is disabled. Ask the teacher."

![A wrong password: the message appears above the button](../assets/screens/auth-signin-wrong.png){#fig:signin-wrong width=60%}

![Too many wrong tries: the account is locked for 15 minutes](../assets/screens/auth-signin-throttled.png){#fig:throttled width=60%}

## Signing up {#sec:signup}

If you have no account, press **Sign up** under the sign-in form (@fig:signup).

![The sign-up form, empty; the class list is filled by the teacher](../assets/screens/auth-signup.png){#fig:signup width=75%}

Fill in the fields of @tbl:signupfields. All fields except the picture are required.

Table: The sign-up fields {#tbl:signupfields widths=20,50,30}

| Field | What to type | Rule |
|---|---|---|
| **Full name** | Your real name, any alphabet | 1 to 60 characters; hidden or control characters are refused (P-09) |
| **Nickname** | The name shown on the board and in chat | 2 to 20 characters; letters, digits, dot, dash, underscore; no spaces, `@`, `#` or emoji; unique (P-10) |
| **Year and class** | Pick your year and class from the list | The teacher makes the list (P-12). If the list is empty you may leave it empty |
| **I am a** | **Student** or **Validator** | The teacher confirms the role. A request for **Teacher** is saved as student (P-03) |
| **Gogs profile address** | The address of your Gogs profile page | See @sec:gogsaddr |
| **Username** | The name you sign in with | 3 to 32 characters, ASCII, unique; letters, digits, dot, dash, underscore (P-08) |
| **Password** and **Repeat password** | Your password, twice | 8 to 200 characters; not a common password; must not contain your user name or nickname (P-07) |
| **Picture (optional)** | A PNG, JPEG, WebP or GIF | At most 5 MB and 25 megapixels. The hub makes a 256 by 256 picture and removes all hidden data (P-13, P-14) |

Press **Sign up**. If everything is valid, the **Waiting for approval** page opens (@sec:waiting).

### The Gogs profile address {#sec:gogsaddr}

Open Gogs in another tab, click your name, and copy the address of your profile page from the address bar. It looks
like `http://192.168.45.220:3000/minsu`. The hub accepts a bare user name, `http` or `https`, a port, a trailing `.git`
or `/`, and extra spaces (G-01). The host must be the school's Gogs server. Never put a password in the address.

### Sign-up errors {#sec:signuperr}

If a value is not valid, the form stays open and a red message appears above the button (@fig:signuperrors). Read it,
fix the field, and press the button again. Every message is listed with its fix in @tbl:msg-account.

![Sign-up with invalid values: the message above the button names the problem](../assets/screens/auth-signup-errors.png){#fig:signuperrors width=75%}

Two limits are good to know:

- At most 20 sign-ups per hour come from one computer address, and at most 200 accounts can wait. If your whole class signs up at once from behind one address, the 21st student sees "Too many sign-ups from this computer in the last hour. Wait an hour, or ask your teacher." (P-17). Tell the teacher: they can switch the per-address limit off.
- A Gogs account can be linked to only one hub account. If yours is already linked, sign-up is refused (P-16).

## Waiting for the teacher {#sec:waiting}

After sign-up you see **Waiting for approval** (@fig:pending). Your account exists, but it is limited: you can look
at this page, edit your details, link Gogs, and sign out. Everything else answers "You do not have access to this."
(P-18).

![The waiting page with the three steps for linking Gogs](../assets/screens/auth-pending.png){#fig:pending width=75%}

The page does not refresh by itself. Reload it from time to time. While you wait, link your Gogs account (next
section) so you can commit the moment the teacher approves you. The teacher can approve you before your Gogs account
is verified. Committing stays blocked until it is verified.

A waiting or rejected account that nobody touches is deleted after 30 days, and the nickname is free again (P-20).

## Linking your Gogs account {#sec:gogslink}

The hub must be sure that the Gogs account you name is really yours. You prove it by putting a one-time code into a
file in a repository that only you can write to. This works on the **Waiting for approval** page and later on the
account page (@sec:accountpage). The steps are the same in both places.

1. **Tell us your Gogs account.** The field **Gogs profile address** is filled with the address you typed at sign-up. Check it and press **Get my code**.
2. **Put the code in a file.** The hub shows a code such as `CHUB-E5MG-K42K` (@fig:pendingcode). The code works for 7 days. A new code cancels the old one (G-06).
   1. In Gogs, create a repository named `tv-verify`. It can be public or private. The **Copy** button next to the name copies it.
   2. In that repository, add a file named `.verify` on the main branch (the default branch, called `master` in Gogs).
   3. Paste the code as the only content of the file and commit it (@fig:verifyfile).
3. **Check it.** Press **Verify now**.

![After "Get my code": the file name `.verify` and the code to paste (an example code)](../assets/screens/auth-pending-code.png){#fig:pendingcode width=75%}

![The `.verify` file in the `tv-verify` repository on Gogs: the file holds only the code](../assets/screens/gogs-verify-file.png){#fig:verifyfile width=75%}

![Gogs verified: the green box says which Gogs account is linked](../assets/screens/auth-pending-verified.png){#fig:verified width=75%}

When it works, a green box says "Gogs account verified: *name*" and "You can commit models from this account."
(@fig:verified). Case, spaces, a BOM and Windows line ends in the file are ignored (G-06).

If you already have a code and only want to check again, press **I already have a code: verify**.

> **Tip:** Make the file in the Gogs web editor: **New file**, name `.verify`, paste the code, **Commit new file**. You do not need git on your PC for this step.

### When verification fails {#sec:verifyfail}

The red box names the problem. Below it the hub lists what it found near your file, so you can see the mistake.
@tbl:verifyfix lists each hint. All other messages are in @tbl:msg-gogs.

Table: Hints under a failed verification {#tbl:verifyfix widths=40,30,30}

| Hint | Meaning | What to do |
|---|---|---|
| Found *name*, the file must be called `.verify` | There is a file with a near-miss name such as `verify` or `.verify.txt` | Rename it to exactly `.verify` |
| Found `.verify` in a folder, put it at the top level | The file is in a subfolder | Move it to the top of the repository |
| Found `.verify` on branch *branch*, put it on the default branch | The file is on another branch | Commit it on the default branch |
| The repo is private: add challenge-bot as a Read collaborator | The hub's reader account cannot see a private repository | In Gogs open the repository, **Settings**, **Collaborators**, add `challenge-bot` with **Read** access (@fig:collab) |

![Gogs: adding challenge-bot as a Read collaborator of a private repository](../assets/screens/gogs-collaborator.png){#fig:collab width=75%}

Verification has its own speed limit: 1 check per 10 seconds and 30 per hour (G-12). If you press too fast the red
box shows the wait time.

### Group mode {#sec:orgverify}

In a group challenge the group links a Gogs **organization** instead of a personal account. The leader does it on the
**Group** page with the same three steps (@sec:groups).

## Rejected sign-up {#sec:rejected}

If the teacher does not approve you, the page title is **Sign-up not approved** and the box shows the teacher's reason
(@fig:rejected). Press **Fix the details and apply again**, change what the reason asks for, and press **Apply
again**. You can apply again 3 times. After that the hub says "You have re-applied 3 times. Please ask the teacher."
(P-19).

![A rejected sign-up with the reason and the button to fix and apply again](../assets/screens/auth-rejected.png){#fig:rejected width=75%}

## Your account page {#sec:accountpage}

Open the account menu (your picture, top right, @fig:usermenu) and choose **Account**. The page has three blocks
(@fig:accountgogs).

- **Picture:** **Choose a picture** or **Remove**. Without a picture the hub shows your initials. A teacher can remove a rude picture; you get a notification (P-15).
- **Gogs account:** the link status. You can link or verify at any time. The repository you commit from must belong to this account.
- **Change password**, **Appearance** and **Sign out**.

![The account menu: account, appearance, all challenges, sign out](../assets/screens/user-menu.png){#fig:usermenu width=45%}

![Account: the Gogs link of a verified student](../assets/screens/account-gogs.png){#fig:accountgogs width=75%}

You can change your nickname once every 7 days. Other details (name, class) need the teacher (P-29).

### Changing your password {#sec:password}

Choose **Change password**. Type the **Current password**, the **New password** twice, and press **Save password**.
The same rules as at sign-up apply. When it works the page says "Password changed."

### Forgotten password and temporary passwords {#sec:forgot}

You cannot reset your own password. Ask your teacher. The teacher gives you a temporary password of 12 characters,
shown once. It ends all your sessions. When you sign in with it, the hub opens **Change password** first and shows
"Your teacher gave you a temporary password. Choose your own now." (@fig:forcedpw, P-06). You cannot use any other page
until you have chosen a new password. The message "Choose a new password first." means exactly this.

![The forced password change after a teacher reset](../assets/screens/auth-change-password.png){#fig:forcedpw width=60%}

## Removed or disabled accounts {#sec:removed}

If the teacher disables your account, all your sessions end and your models are skipped in evals (P-21). If the
teacher removes your account, it becomes "Removed user" and your history is kept (P-27). In both cases ask the teacher.

# The screen, themes and the phone {#sec:screen}

This chapter shows where everything is on the page. It is for all roles.

## The top bar {#sec:topbar}

After sign-in you see the top bar with these parts, from left to right:

- the hub name and logo (it takes you to **Home**);
- the **challenge switcher**: the name of the current challenge with a coloured dot (green open, amber paused, grey other). Click it to switch challenge or to open **All challenges**;
- the **tabs**, which depend on your role (@tbl:tabs);
- the **bell** with the number of unread notifications;
- your **picture**, which opens the account menu.

Table: The tabs of each role {#tbl:tabs widths=16,84}

| Role | Tabs |
|---|---|
| Student | **Home**, **Board**, **Evals**, **My model**, **Chat**, and **Group** (only in a group challenge) |
| Validator | **Home**, **Board**, **Chat**, **Data** (the validator tools, @sec:validators) |

A small number on **Chat** counts unread messages. The **Kit** page has no tab: open it from **My model** or from the
challenge page.

Everything you commit, score and see belongs to one challenge. If you take part in two challenges, your repository
link, commit limit, active model and ban status are separate for each (E-07). Switch with the challenge switcher.

## The bell {#sec:bell}

The bell lists what happened to you: an eval finished with your score, someone mentioned you in chat, a mentor left
a note, you were invited to a group, your commit was invalidated, the final results are in, and similar events.
Opening the bell marks everything read. Click a line to jump to the page it is about. The hub keeps the last 200 (H-26).

## The phone layout {#sec:phone}

On a phone the tabs move to a bar at the bottom (@fig:boardphone). The same tabs appear there. The button **More**
opens a sheet with **Kit**, **Group**, **Challenges**, **Appearance**, **Account** and **Sign out**. Wide pages, such
as the board, show the newest cards first and scroll sideways inside the page only, never the whole page.

![The board on a phone: bottom bar, newest cards first](../assets/screens/board-phone.png){#fig:boardphone width=6cm}

## Themes and appearance {#sec:appearance}

Open the account menu and choose **Appearance** (@fig:appearance). The page shows nine themes with a live preview:
Midnight Glass (the default), Aurora, Carbon, Sunset Synth, Forest, Ocean, Sakura, Paper and Projector. Click a card to
switch at once. Under the gallery you can set:

- **Accent**: the highlight colour. Every theme offers four or five.
- **Density**: **Comfortable** or **Compact**.
- **Text size**: small, medium or large.
- **Motion**: **Full**, **Reduced** or **Off**. Choose **Off** if animations bother you.

Your choice is saved to your account, so it follows you to every lab PC. The teacher can hide some themes. The status
colours keep their meaning in every theme: green counted, gold best in the eval, red your own fault, grey not counted
(@fig:aurora to @fig:projector).

![Appearance: the theme gallery, accent colours, density, text size and motion](../assets/screens/appearance.png){#fig:appearance width=90%}

![The board in the Aurora theme](../assets/screens/theme-aurora.png){#fig:aurora width=70%}

![The board in the Carbon theme](../assets/screens/theme-carbon.png){#fig:carbon width=70%}

![The board in the Paper theme (light)](../assets/screens/theme-paper.png){#fig:paper width=70%}

![The board in the Projector theme (high contrast, for classroom screens)](../assets/screens/theme-projector.png){#fig:projector width=70%}

> **Note:** The four pictures that follow (@fig:aurora, @fig:carbon, @fig:paper and @fig:projector) show the same board in other themes. Cards never rely on colour alone: they also differ by icons, borders and words.

## Times {#sec:times}

Times on the pages are shown in the time zone of your computer. The hub itself works in the school's time zone: the
daily commit limit resets at midnight of the school time zone, and eval hours follow the same zone (C-08). If your
computer uses a different zone, the midnight reset of your commit count can differ from midnight on your clock.

## Home {#sec:home}

**Home** is your start page (@fig:homestudent). It greets you and shows the next eval with a circular countdown, your
rank, your score (official, with the provisional score below), how many evals counted of the minimum, and the short
code of your active commit. Below are your latest eight eval cards, the buttons **Commit a model** and **Open board**,
and the five leaders.

![Student Home: next eval, your rank and score, your latest cards, the leaders](../assets/screens/home-student.png){#fig:homestudent width=95%}

Before your first eval, **Home** says "No evals for you yet. Commit a model: it joins the next eval." If no challenge
exists yet, it says "No challenge yet. When your teacher opens a challenge, you can join it from the challenge list."
A validator's **Home** shows the **Validator desk** instead (@sec:desk).

# Joining a challenge {#sec:join}

This chapter covers the challenge list, the challenge page, joining and leaving, and group mode. Students need it
before the first commit. Validators only read the first two sections.

## The challenge list {#sec:challenges}

Open the challenge switcher and choose **All challenges**, or open the address `/challenges`. Each challenge is a
card with its title, a state chip, the entry mode (**Individual** or **Group**), a **Joined** chip if you are in it,
and the end time (@fig:challenges). If there is no challenge, you see "No challenge yet. Your teacher has not opened a
challenge. It will appear here."

![The challenge list: state, mode, joined chip and end time](../assets/screens/challenges.png){#fig:challenges width=90%}

The state chip tells you what you can do (@tbl:states).

Table: Challenge states {#tbl:states widths=22,48,30}

| State | Meaning | Commits |
|---|---|---|
| Draft | The teacher is still preparing it | Not possible (C-13) |
| Open | Evals run and you can commit | Yes |
| Paused | No new evals; a running eval finishes and counts (L-06) | Only if the teacher allows it (C-12) |
| Ending | The end time is reached or the teacher stopped it; the last eval finishes, then the final runs | No |
| Final running, Final review | The hidden final eval runs, then the teacher checks it | No |
| Finalized | The final ranking is published | No |

A refused commit names the state and the time ("This challenge is closed.").

## The challenge page {#sec:challengepage}

Click a challenge to open its page (@fig:challengepage). It has four parts.

![A challenge page before joining: status box, rules in numbers, the task and the classes](../assets/screens/challenge-page.png){#fig:challengepage width=95%}

1. **The status box.** It tells you whether you have joined, and offers the buttons **Join**, **Leave challenge**, **My model**, **Board** and **Kit**.
2. **Rules in numbers.** Six tiles: **Eval every** (minutes), **Images per eval**, **Window** (how many evals the window score uses), **Evals to rank** (the minimum), **Speed limit** (milliseconds per image) and **Commits** per day. These numbers are set by your teacher and can change during the challenge. Changes apply to future evals only (L-15, L-19).
3. **Task.** The teacher's description of what to detect.
4. **Classes the model must find.** The class list in the order that counts. The position in this list is the class id your miner must output (@sec:classmap).

## Joining {#sec:joining}

In an individual challenge press **Join**. The toast "Joined." appears and the status box says **You are in**
with the name of your repository. In a group challenge you join through a group (@sec:groups).

Joining needs: an active and approved account, a verified Gogs link, a student role, a matching year and class (if
the teacher set a filter), and joining open. If one is missing the page shows the reason (@tbl:msg-join). Validators
and teachers see "You audit this challenge" or "You run this challenge" instead of a **Join** button (E-09).

Late joiners are welcome (E-04). Your window starts at your first commit, and missed evals are not zeros (W-10). The
**Evals** page shows how many evals are left and how many you still need to be ranked (@sec:myevals).

## Leaving {#sec:leaving}

**Leave challenge** asks for confirmation: "Leaving removes you from the board. Your old evals stay for the teacher.
You can join again later." You can leave only before your first commit (E-06). After that, ask the teacher; the hub
says "You already committed a model. Ask the teacher to remove you."

## Groups {#sec:groups}

In a group challenge the **entrant** is the group, not you. The group's commits, evals, window score and final score
belong to the group, and every member gets the group score as their base result (the teacher may add a note-based
adjustment to each member in the final review, GR-25). The tab **Group** shows your group (@fig:grouppage). The group
commits only through its **leader**.

![The Group page: members, leader badge, the Gogs organization link and invitations](../assets/screens/group-page.png){#fig:grouppage width=90%}

### How a group is formed {#sec:groupform}

There are two ways, and the teacher chooses which are allowed:

- **The teacher makes the groups** by hand, automatically (balanced by size, class and year), or from a CSV file. You are told in the notification bell. You can then open **Group**. Until you are in a group, committing says "Ask the teacher to place you in a group." (GR-04).
- **Students propose a group**, only if the teacher switched proposals on. On **Group** fill in the **Group name** and **Invite classmates** (nicknames separated by commas) and press **Send proposal**. You become the leader (GR-07). The group has 2 to 4 members by default; the form shows the real numbers. Your invited classmates see the invitation on their **Group** page and press **Accept** or **Decline**. Invitations expire after 7 days. Then the proposal waits for the teacher, who approves, edits or rejects it with a reason (GR-08). Status chips on the page show **Waiting for approval**, **Approved**, **Not approved** or **Disbanded**.

Rules that matter:

- One group per student per challenge (GR-02). Inviting someone who is in a group is refused: "This student is already in a group in this challenge."
- The group name follows the nickname rules, is unique in the challenge and has 2 to 20 characters (GR-09).
- Validators cannot be members (GR-26).
- You can be in a group in challenge A and play alone in challenge B (GR-29).
- If you type a nickname the hub does not know, it says "I do not know *name* yet. Check the spelling, or ask your teacher to add them."
- A group that has no members left is frozen: no evals, hidden from the board (GR-14).

### The leader {#sec:leader}

Exactly one member is the leader. The leader alone presses **Commit** (GR-12). Other members can use **Check repo** and
see everything, and they get a notification for every commit ("Leader *name* committed *code*"). On **My model** a
member sees "Only the group leader can commit." and the buttons stay off.

The leader can:

- press **Make leader** next to a member to hand over the job (GR-10). The teacher is told;
- add or change the **group picture** (PNG, JPG, WebP or GIF, up to 5 MB);
- link the group's Gogs organization (next section).

If the leader leaves, is removed or is disabled, commits are blocked until the teacher picks a new leader. The active
model keeps running (GR-11). The message is "The group has no leader. Ask the teacher to pick one."

### The group's Gogs organization {#sec:org}

A group keeps its repository in a Gogs **organization**, so that every member can push. The leader links it in the block
**Group organization** with the same three steps as in @sec:gogslink: enter the organization address, put the code in a
`.verify` file of the repository `tv-verify` **of the organization**, press **Verify now**. The code proves that
someone with write rights to the organization made the file (GR-17). Other members see "Waiting for the leader to
verify the organization" until it works.

Notes for groups:

- Entering a user instead of an organization shows "That is a user account. Enter the group's organization." (GR-16). An organization linked to another group of the same challenge is refused: "This organization is already used by another group." (GR-19).
- The hub's list of members is official. The hub cannot read the organization's real members, so it never blocks a push from a non-member (GR-20).
- If the school forbids students to create organizations, ask the teacher. There is an emergency setting that allows the leader's personal repository (GR-21).
- A group has its own private chat channel (@sec:chat, GR-24) and a mentor thread.
- The daily commit limit is shared by the whole group (GR-23).

# Your model {#sec:model}

This chapter explains what your code must do, how to test it on your own PC, how to push it to Gogs, how to check
it in the real sandbox, and how to commit it. It also explains every reason the hub can give for refusing a commit.
Students need all of it.

## The miner contract {#sec:contract}

Your model and your code together are your **miner**. The word comes from Bittensor, where a miner is the program
that answers the network's questions. Challenge Hub copies the public SN44 miner interface exactly, so what you learn
here also works on the real subnet.

The hub imports your `miner.py` inside the sandbox, creates `Miner(path)` once, and then calls `predict_batch` once for
every image:

```python
class Miner:
    def __init__(self, path_hf_repo: Path) -> None: ...
    def predict_batch(self, batch_images: list[np.ndarray], offset: int,
                      n_keypoints: int) -> list[TVFrameResult]: ...
```

@tbl:contract explains each part.

Table: The miner contract, part by part {#tbl:contract widths=24,76}

| Part | What it means here |
|---|---|
| `path_hf_repo` | The folder with your files, read-only. Load your model here, once, in `__init__`. (The name comes from Hugging Face, the original place of the files; here the folder holds your Gogs files.) |
| `batch_images` | Always **one** image per call: a NumPy `uint8` array of shape `(H, W, 3)` in **BGR** order (the OpenCV order, not RGB). Images can have any size up to 1920 pixels on the long side. Do not assume 640 by 640 |
| `offset` | Always `0` in this hub |
| `n_keypoints` | Always `0`. Ignore it |
| Return value | A list with **exactly one** `TVFrameResult` whose `frame_id` is `0` |
| `BoundingBox(x1, y1, x2, y2, cls_id, conf)` | Pixel corners in the original image; `cls_id` is the class id from the challenge's list (@sec:classmap); `conf` is the confidence from 0 to 1 |
| Empty answer | An empty list of boxes is allowed, but it scores badly on purpose (@sec:emptytrap) |

How the hub reads your answer (R-13 to R-20):

- Boxes that reach outside the image are clipped to it. A box with zero area after clipping is dropped.
- Boxes with NaN or infinite numbers, or with swapped corners (`x2` smaller than `x1`), are dropped.
- `cls_id` must be a whole number. `1.0` is accepted as `1`. Any other value (`1.5`, a string, `True`) or a number outside the class list is dropped as a bad class.
- A missing `conf` counts as 1.0 and the Check repo page warns you. A NaN `conf` drops the box.
- If you send more than the allowed number of boxes per image (300 by default), the hub keeps the ones with the highest confidence.
- Polygons, key points and extra fields are ignored.
- A wrong structure is **your fault**: a missing or extra result, a wrong `frame_id`, a wrong type, a missing key. The card turns red with the words "Bad output" and the eval scores 0 (R-11, R-12).
- Anything you `print` goes to a log, never to the grader. If you write to the hub's private channel (for example by closing standard output), the run is "Protocol broken" (R-21, R-22).

### The sandbox your code runs in {#sec:sandbox}

Your code runs in a locked container with no network and a read-only disk. @tbl:sandbox lists the limits. The numbers
marked "default" are teacher settings; the challenge page and the **Kit** page show the real values.

Table: The sandbox {#tbl:sandbox widths=30,70}

| Item | Value |
|---|---|
| Python | 3.12 with only `numpy`, `opencv-python-headless`, `onnxruntime` (CPU), `pillow` and `pydantic` |
| Not available | `torch`, `ultralytics`, any network. **Export your model to ONNX** (`yolo export format=onnx imgsz=640`) |
| Disk | Read-only. Only `/tmp` is writable (256 MB), and nothing in it can be run |
| CPU and memory | 2 cores and 4096 MB by default (default); at most 512 processes |
| Start-up time | `__init__` may take 60 seconds by default (default) |
| One image | 5 seconds by default (default); while the model warms up (the first images) the limit is 3 times longer (R-09) |
| Images | You get the next image only when it is its turn. You cannot read the labels or other images |
| Speed | Measured on the real round trip of each image. Use the thread count from the environment variable `CHUB_THREADS` (the template does) |

> **Warning:** Do not hard-code a thread count larger than `CHUB_THREADS`. More threads than cores only make your model slower and your latency worse (R-30).

## The student kit {#sec:kit}

Your teacher gives you the **student kit** folder. It works offline and needs no installation. It contains:

| File or folder | What it is |
|---|---|
| `miner.py` | The template. It runs YOLO11 and YOLO26 exports as they are |
| `local_check.bat`, `local_check.sh` | Run the local check on Windows or Linux |
| `python.bat`, `python.sh` | The portable Python, for your own scripts |
| `python-windows`, `python-linux` | The portable Pythons with exactly the packages of the sandbox, plus `scipy` for the scoring code |
| `chub_scoring` | The hub's own scoring code, so your local score equals the board's |
| `README.md`, `START-HERE.txt` | Short instructions |

Windows 10 and 11 (64-bit) and Linux x86-64 are supported. Training needs your own tools (PyTorch and so on). The
kit only checks and runs.

The **Kit** page of the hub (@fig:kit) holds the challenge's **Sample set**: a zip file named `<challenge>-sample.zip`
with the public sample images, their labels in YOLO format, the class list (`data.yaml`, index = the class id your
miner must output) and the scoring settings (`settings.json`). It also lists the **Rules in numbers**: the class ids,
the speed limit per image, the maximum boxes per image and the maximum model size. Only students who joined can
download it (a student who has not joined sees "Not found").

![The Kit page: sample set download, four steps, rules in numbers](../assets/screens/kit.png){#fig:kit width=90%}

### The template {#sec:template}

The template `miner.py` does these steps for every image:

1. **Letterbox**: resize the image to the model's input size without changing its shape, and pad with grey.
2. Convert BGR to RGB and scale the numbers to 0..1.
3. Run `onnxruntime` on the CPU.
4. **Decode** the model output. It detects two layouts by itself: the NMS-free end-to-end layout `(1, 300, 6)` (YOLO26 exported with `end2end=True`) and the raw layout `(1, 4 + number of classes, 8400)` (YOLO11, or YOLO26 without end2end), where it removes overlapping boxes (NMS, non-maximum suppression) with `cv2.dnn.NMSBoxesBatched`.
5. Map the boxes back to the original image pixels and return `TVFrameResult`.

At the top of the file are three numbers to tune: `CONF_THRESHOLD` (default 0.25; higher means fewer false alarms,
lower means fewer misses), `NMS_IOU` (default 0.45) and `MAX_DETECTIONS` (default 300). The template takes the first
`.onnx` file it finds next to `miner.py`. It returns the class number of your model as it is. That last point needs one
addition from you.

### The class mapping step you must add {#sec:classmap}

This is the most common mistake in the school rehearsal. The template returns `cls_id = k`, where `k` is the class
number **inside your model**. The hub expects the class number **of the challenge**. They are the same only if you
trained your model on the challenge's classes in the challenge's order.

Example from the rehearsal. The challenge has four classes:

| Challenge class id | Name |
|---|---|
| 0 | person |
| 1 | car |
| 2 | chair |
| 3 | cup |

A student used a stock YOLO model trained on the 80 COCO classes. In COCO, `person` is 0, `car` is 2, `chair` is 56
and `cup` is 41. Without a mapping, the miner returns the COCO numbers:

- a car (COCO 2) is announced as challenge class 2, which is `chair`: a false alarm and a missed car;
- a chair (COCO 56) and a cup (COCO 41) are outside the list 0 to 3 and are dropped as bad classes (R-16): two classes are never found.

The student scored 10.14 and no error message appeared, because the output format was valid. Nothing warns you. The
fix is two small changes in `miner.py`:

```python
CONF_THRESHOLD = 0.25
NMS_IOU = 0.45
MAX_DETECTIONS = 300
# model class id -> challenge class id
CLASS_MAP = {0: 0, 2: 1, 56: 2, 41: 3}

# in Miner._detect, inside the loop over the boxes:
for b, c, k in zip(boxes[order], conf[order], cls[order]):
    if int(k) not in CLASS_MAP:    # the challenge does not ask for it
        continue
    ...
    result.append(BoundingBox(
        x1=int(x1), y1=int(y1),
        x2=int(round(x2)), y2=int(round(y2)),
        cls_id=CLASS_MAP[int(k)], conf=float(c)))
```

The rules of the mapping:

1. Read the class ids from the **Kit** page or from `data.yaml` in the sample set. The id is the position in the list, starting at 0.
2. Read your model's own class names (`model.names` in Ultralytics, or the training file). Write the pairs "model id → challenge id".
3. Skip every model class that the challenge does not have, as in the example. This also removes false alarms from unrelated classes.
4. If you trained on the challenge's classes in the same order, you need no map and can leave the template as it is.
5. Test the result with `local_check` (next section). It warns when "class ids look shifted by +1 or -1", but it cannot detect other wrong mappings. Compare the number of hits per class in **Eval detail** (@sec:evalpage).

## Checking on your own PC {#sec:localcheck}

`local_check` gives you the score the board would give on the sample images, with no waiting and no limits. Run it
from the kit folder:

```
local_check.bat --sample fruit-2026-sample.zip
local_check.sh  --sample fruit-2026-sample.zip --show 3 \
    --miner path/to/your/repo
```

`--miner` is the folder with your `miner.py` and `.onnx` (default: the current folder). `--show 3` also prints the
boxes of the first 3 images, so you can compare your answer with the ground truth.

What it does:

1. loads your `Miner` exactly like the sandbox (`Miner(path)` and `predict_batch([image], 0, 0)`);
2. feeds each sample image as a BGR array, one at a time, and times each call;
3. checks the format of your answer with the hub's rules;
4. scores your boxes with the hub's own scoring code.

Example output (the numbers are examples):

```
Challenge fruit-2026: 10 sample images, 4 classes, preset sn44
Miner loaded in 412 ms

Per image (TP / FP / FN):
  001: 3 / 0 / 1
  002: 0 / 2 / 0
  ...

Pillars: map50 71.30, fp 96.00, precision 0.81, recall 0.74, f1 0.77
Score:   81.18 → 41.18   (weights {'map50': 0.6, 'fp': 0.4}, θ 40.0)
Latency: p95 96 ms (limit 200 ms) OK — your PC, only a hint

Warnings:
  - class ids look shifted by +1 - check your class order
```

How to read it:

- **TP / FP / FN** per image: hits, false alarms, misses. This is the same split you see later in the gallery (@sec:gallery).
- **Pillars** are the parts of the score (@sec:scoring). **Score: raw → after** is exactly the pair the board shows.
- **Latency** on your PC is only a hint. The hub measures on its own cores (@sec:latency).
- **Warnings**: a box without `conf` (counted as 1.0), a class id outside the list (dropped), more boxes than the limit (cut), and class ids that look shifted by one.

Two special outputs: "BAD OUTPUT: predict_batch must return a list with exactly one result" and "BAD OUTPUT at
*place*" mean the hub would score this as a red "Bad output" card. Fix them first. They end the program with exit
code 2.

If `local_check` says "opencv-python-headless is missing", you started it with your own Python. Use `local_check.bat`
or `local_check.sh`, which use the kit's Python.

## Your repository on Gogs {#sec:repo}

The challenge page names the repository you must make (for example `tv-fruit-2026`) in **your own** Gogs account
(@fig:newrepo). In group mode it is made in the group's organization. Create it with **New Repository** in Gogs, then
push your files with git. A repository made with Gogs's "Initialize" option is fine (C-22).

![Gogs: creating the challenge repository](../assets/screens/gogs-new-repo.png){#fig:newrepo width=75%}

If the challenge is **private** (the usual case), add `challenge-bot` as a **Read** collaborator of the repository
(@fig:collab). Without it the hub cannot see your work and says "Repo *repo* not found, or the bot has no access (add
challenge-bot as a Read collaborator)." (G-10, G-23). If the challenge is **public**, your repository must be public
too (G-21): "This challenge is public: make your repo public in Gogs, then commit again." In a private challenge, a
public repository only gets a warning: "Your repo is public, but this challenge is private. Others could read your
code."

### Which files are allowed {#sec:files}

The hub looks at the top level of the default branch (Gogs calls it `master`). @tbl:files lists what it accepts.

Table: The files of your repository {#tbl:files widths=26,44,30}

| Kind | Files | Rule |
|---|---|---|
| Required | `miner.py` | All your code in this one file. UTF-8 (a BOM and Windows line ends are fine), at most 256 KB (C-28) |
| Required | at least one `.onnx` | All weights inside the file (no `.onnx.data`). All `.onnx` files together at most 50 MB by default (default). May sit in a subfolder (C-25) |
| Optional | `README*`, `*.md`, `*.json`, `*.yaml`, `*.yml`, `*.txt`, `*.labels`, `*.csv` | Any of these is fine |
| Ignored | `.gitignore`, `.gitattributes`, `LICENSE`, `.verify` | They are not checked and not stored |

Everything else is **rejected** (@tbl:badfiles). The hub also limits the shape of the repository: at most 200 files,
folders nested at most 4 deep, and each path at most 200 bytes long (C-25).

Table: Files and names the hub refuses {#tbl:badfiles widths=40,60}

| Refused | Why and what to do |
|---|---|
| Other `.py` files | "All code must be in `miner.py`". Put the code into `miner.py` (C-20) |
| `.pt`, `.pth`, `.bin`, `.safetensors`, `.ckpt`, `.h5`, `.keras`, `.pb`, `.tflite`, `.gguf`, `.so`, `.dll`, `.exe`, `.pyc` | Model files in other formats and compiled code are never loaded. Export your model to ONNX (C-21) |
| `__pycache__` | Delete the folder and add it to `.gitignore` |
| Symbolic links and submodules | Push the real file or folder (C-23) |
| Git LFS pointer files | "Git LFS isn't supported". Push the real file (C-24) |
| Odd or illegal names: `.git`, `..`, backslashes, control characters, `< > : " \| ? *`, Windows names such as `CON` or `aux`, a trailing dot or space, names that are not UTF-8, two names that differ only by upper or lower case | Rename the file (C-26) |
| An empty `miner.py` or `.onnx` | An empty file is an error. An empty `README` is fine (C-27) |
| Files without an extension | Known names (`LICENSE`, `README`) are ignored; others are rejected (C-22) |
| A syntax error in `miner.py` | The message shows the line number (C-29) |

> **Note:** The hub never runs, imports or opens your files on its own computer. Python text is only read as text, and the `.onnx` is only measured and fingerprinted. Your code runs only in the sandbox.

## My model {#sec:mymodel}

Open the **My model** tab (@fig:modelpage). It has four blocks.

![My model: the active model, branches with Check repo and Commit, the commit history](../assets/screens/model-page.png){#fig:modelpage width=95%}

1. **Active model.** The commit that your evals use now: its short code, the Gogs message, since when it is active, and the counter "commits today" (for example 1 / 3). Before your first commit it says "None yet".
2. **My repo.** The repository name with a **Copy** button, a **Private** or **Public** chip and a **Refresh** button. Press **Refresh** after you push.
3. **Branches.** Every branch with its head commit, short code and message. Each branch has two buttons: **Check repo** and **Commit**. The default branch has the chip **default**. If the repository cannot be read, a red box shows why and says "Check the repo name and that it has a commit, then press Refresh." (messages in @tbl:msg-commit).
4. **Commit history.** Every commit you made, newest first, with a state chip, the code, the Gogs message, the time and, for a refused commit, the reason in plain words.

The **Commit** button is disabled, and a tooltip says why, when: you are not the group leader ("Only the group leader
can commit."), a commit is in progress ("A commit is already in progress."), the branch head is already active ("This
commit is already active."), you used all commits today ("No commits left today."), or the repository must be public.

## Check repo {#sec:check}

**Check repo** runs your branch head in the real sandbox on the public sample images, exactly like an eval, and
shows you the result. **It is never counted.** Use it often (@fig:model-check).

1. Push your files to Gogs.
2. On **My model** press **Refresh**, then **Check repo** on the branch.
3. The page **Repo check** opens. It says "Waiting for a free slot..." and then "Running your model on the sample images..." (usually a few seconds to a minute).
4. Read the result.

You can start one check per entrant every 60 seconds; a faster press shows "Please wait 60 seconds." (the check page
opens only after a start was accepted).

![The repo check result: pass, speed, warnings and the sample images with your boxes](../assets/screens/model-check.png){#fig:model-check width=95%}

**If it passes** you see the green box **Your repo passes**: "The files are valid and your model ran on every sample
image. Commit it when you are ready." and the average **ms per image**. If it fails you see **Check failed**, the
reason, and "Fix this in your repo, push, and run the check again."

Below the result you find:

- **Warnings**: things that work but look wrong. @tbl:warnings lists them.
- **Logs** (click to open, **Copy logs** to copy): what your code printed, and the traceback if it crashed.
- **Images**: the sample images with your boxes against the truth (the same gallery as in @sec:gallery). Green solid is a hit, red dotted a false alarm, orange dash-dot a miss, white dashed the correct box.

The hub shows a warning as its code, the file and a short detail, joined by dots, for example
`contract_no_miner_class · miner.py · no top-level class Miner`. @tbl:warnings explains each code.

Table: Warnings of the repo check {#tbl:warnings widths=34,36,30}

| Text on screen | Meaning | What to do |
|---|---|---|
| `contract_no_miner_class` and the file name | `miner.py` has no top-level `class Miner` | Define `class Miner` at the top level |
| `contract_no_predict_batch` | The class has no `predict_batch` method | Add it with the three parameters |
| `contract_predict_batch_args`, "missing parameters: ..." | `predict_batch` does not take `batch_images`, `offset` and `n_keypoints` | Use exactly these names |
| `invisible_char` with `U+` code and line | A hidden or text-direction character is in your code (C-32). Validators and teachers see it highlighted | Delete it; it is usually the result of a copy and paste |

The static warnings only point to a likely mistake. The real test is the run itself (C-30).

> **Important:** A pass in **Check repo** does not mean a good score. It only means that the files are valid and the miner answers in the right format on the sample images. It cannot see a wrong class mapping.

## Committing {#sec:commit}

**Commit** means: "this Gogs commit is now my model". You choose the exact commit (a **SHA**, the long fingerprint
of a git commit); later pushes do not change it (C-03). The hub copies the files into its own storage at that moment,
so even a force-push on Gogs cannot change what is tested.

1. On **My model** find the branch and press **Commit**. The dialog **Commit this model** shows the branch, the commit code and message, and "You have used *n* of *limit* commits today." It adds: "The hub fetches your files, checks them and starts your model once. This takes a few seconds."
2. Press **Commit** in the dialog.
3. The dialog follows five steps live (@fig:commitdialog): **Request sent**, **Fetching files**, **Checking files**, **Starting your model**, **Active**.
4. The result is one of two boxes: **Your model is active.** (@fig:commitactive) or **This commit was not accepted.** with the reason (@fig:commitrejected).

![The commit dialog: confirm, then the five live steps](../assets/screens/model-commit-dialog.png){#fig:commitdialog width=70%}

![A commit that is active: it joins the next eval](../assets/screens/model-commit-active.png){#fig:commitactive width=70%}

![A rejected commit: the reason is shown and nothing is counted](../assets/screens/model-commit-rejected.png){#fig:commitrejected width=70%}

In the dialog the red cross can sit on the first step even when the check failed later. Read the message in the red box, not the position of the cross.

The last step, the **load test**, starts your miner once in the sandbox and runs it on up to 2 sample images. This is a
smoke test: a miner that crashes at start, or on the first two images, is refused here (C-33). A miner that crashes
later is only caught in an eval, as a red card.

### What a commit does to your evals {#sec:commiteffect}

- An eval uses the models that were active **when the eval started**. If you commit while an eval runs, the new model joins the next eval (C-10, C-11, R-33).
- Your earlier scores stay in your window (W-05). A new commit does not reset it. The chart marks each commit with a dotted line.
- A commit of the **same** commit code as the active one changes nothing and is not counted (C-05). A new commit code with the **same files** counts as a commit, but your speed record and first-seen time stay (C-06).
- You may go back to an older model: it becomes active again and counts as a commit (C-07).
- A commit just before the end counts if the request arrived before the end time (UTC) and the fetch finishes in 2 minutes. Otherwise your previous model stays active (C-14, F-05).

### The limits {#sec:commitlimits}

- **Commits per day:** 3 by default (default). It counts *activations* per calendar day of the school time zone. The dialog and **My model** show "n of limit" and the count resets at midnight. A failed commit, a no-op and a teacher upload are not counted (C-08). In a group the limit is shared (GR-23).
- **After a failed commit:** wait 60 seconds. After 20 failed commits in a day the hub says "Too many failed commits today. Fix the problem with Check repo first." (C-09). This is why you should use **Check repo** before you press **Commit**.
- **One at a time:** double clicks and two tabs make only one commit (C-04).
- A commit is refused when you are banned, not in the challenge, not verified, not the leader, or the challenge is not open (C-01). Each reason has its own message (@tbl:msg-commit).

### The commit history {#sec:history}

Every commit gets a state chip (@tbl:commitstates).

Table: Commit states {#tbl:commitstates widths=22,50,28}

| Chip | Meaning | What you can do |
|---|---|---|
| Requested, Fetching, Checking, Starting | The hub is working on it (seconds) | Wait |
| **Active** (green) | This model is tested in evals now | Watch your cards |
| **Replaced** | A newer commit took over | **Re-activate** to return to it |
| **Not accepted** (red) | A file rule or the load test refused it. The reason is under the chip | Fix, push, check, commit again. Not counted (C-33) |
| **Could not fetch** (red) | Gogs did not answer or the download broke. Your active model did not change (G-24, C-34) | Try again later |
| Invalidated | The teacher stopped this model (C-40). A notification tells you why | Talk to the teacher |
| Withdrawn | The hub stopped it, for example because of a ban (C-16) | Talk to the teacher |
| Final | This model was the one active at the end and ran in the final eval | Nothing |

**Re-activate** (only on a "Replaced" commit) puts an old model back from the hub's own copy, even if the Gogs
repository is gone. It counts as a commit (C-07).

## When a commit is refused {#sec:reasons}

The reason appears in the dialog, in the history and (for a check) on the **Repo check** page. The hub writes them
in plain words. @tbl:msg-commit lists every one with its fix. The reasons fall into five groups:

1. **Cannot start** (before anything runs): not allowed, not enrolled, not verified, limit reached.
2. **Cannot read the repository**: wrong name, private without the bot, empty, wrong owner.
3. **File rules**: what is in the repository (@sec:files).
4. **Load test**: the miner started in the sandbox and failed.
5. **Server problems**: not your fault.

The load-test reasons need a closer look, because they come from your code (@tbl:loadtest). The same categories appear
on red cards in evals (@sec:redgrey).

Table: Load-test reasons {#tbl:loadtest widths=30,34,36}

| Message | Likely cause | What to do |
|---|---|---|
| *module* isn't available in the sandbox, use onnxruntime (with numpy, opencv, pillow, pydantic) | `import ultralytics`, `import torch` or another package that is not installed | Remove the import. Export to ONNX and run it with `onnxruntime` (C-31) |
| Loading failed: an import is not available (only numpy, opencv, onnxruntime, pillow, pydantic) | An import failed and the hub could not name it | Read the log in **Check repo** |
| `Miner()` raised an error while loading | An exception in `__init__`: file not found, wrong ONNX file, broken path | Open **Check repo**, read the traceback in **Logs**. Look for the model next to `miner.py`, not in a hard-coded path |
| Loading the model took too long | `__init__` over the start-up limit (60 s default) | Make the model smaller, or do not do heavy work in `__init__` |
| The model needs more memory than allowed | Memory over the limit (4096 MB default) | Use a smaller model or a smaller input size |
| The miner crashed on a sample image | An exception in `predict_batch` | Read the traceback in **Logs**. Check images of any size, not only 640 by 640 |
| A sample image took too long | One image over the time limit | Reduce the model size or the input size |
| The output format is wrong (see Check repo) | Wrong number of results, wrong `frame_id`, wrong types | Return exactly one `TVFrameResult` with `frame_id` 0 |
| The miner exited early | The program stopped by itself, for example `sys.exit` | Remove it |
| The miner wrote to the hub's private channel | Your code closed or wrote to the protocol channel | Print with `print` only; never touch file descriptor 1 directly |
| The sample images ran far over the time limit | Much slower than the speed limit | Make the model faster (@sec:latency) |
| The server could not run the load test (not your fault). Please try again. | A hub problem | Try again; tell the teacher if it repeats |

## Real mistakes from the school rehearsal {#sec:rehearsal}

In an offline rehearsal at a school (30 students on one hub PC, Gogs 0.14.4), the test students made the mistakes below
on purpose. Each is typical. @tbl:rehearsal shows what happened and what the student saw. The numbers come from that
rehearsal, where 30 models shared one PC, so the speed results are much worse than on a quiet hub.

Table: Typical mistakes and what they look like {#tbl:rehearsal widths=22,38,40}

| Mistake | What the student saw | The fix |
|---|---|---|
| No class mapping | No error. The card is green but the score is low (10.14 in the rehearsal). The gallery shows false alarms of the wrong class and missed chairs and cups | Add `CLASS_MAP` (@sec:classmap) |
| `import ultralytics` in `miner.py` | The commit was refused at the load test: "*ultralytics* isn't available in the sandbox, use onnxruntime ..." The student changed the code, pushed and committed again; the second commit was accepted | Remove the import; use `onnxruntime` |
| `predict_batch` returns one result too few | The commit was refused at the load test: "The output format is wrong (see Check repo)." The model never became active | Return exactly one `TVFrameResult` per call |
| A crash on the third image | The load test passed (it uses only 2 images). In evals the card was red: "Crashed at image 3", score 0.00 | Test with **Check repo** and with `--show` on all samples |
| About 1.2 seconds per image | The commit was accepted. In evals the speed dot turned from "1 slow eval" to "3 slow evals in a row", then the chip **Too slow** appeared and the official score showed a dash | Make the model faster (@sec:latency) |
| The model outputs nothing (`CONF_THRESHOLD = 1.01`) | A green card with a raw score of 40 and an after score of 0.00 | See @sec:emptytrap |
| Very low confidence threshold | Many false alarms: a low FP pillar and a low score | Raise `CONF_THRESHOLD` |
| Only 3 boxes per image | Low recall: many misses in the gallery | Raise `MAX_DETECTIONS` |
| Copy of another student's files | The card is fine, but the row gets the chip "same as #*n*" and sits behind the original (@sec:copies) | Build your own model |
| `print` in the miner | Nothing bad: the text appears in the log (R-21) | none |

# Evals and scores {#sec:evals}

This chapter explains how one eval runs, how your score is made (raw, after, θ, the empty-model trap), what the
colours and dots mean, and how to read **My evals**, the eval page and the image gallery. Every student needs it.
Validators should read it too, because they audit the same results.

## How an eval runs {#sec:evalrun}

- **When.** An eval starts every X minutes (15 by default). The teacher can limit evals to certain hours of the day. The countdown on **Home** and the **Board** shows the next one. Missed slots are never run later, so there is no burst after a pause or a power cut (L-02, L-08).
- **Which images.** The hub picks N live images (50 by default) from the **Live** pool. Every active model gets the same images in the same order. The choice is random and the seed is secret, so nobody can predict it (I-14, I-15). Images that were used the fewest times are preferred (I-02).
- **Which models.** The roster is frozen when the eval starts (C-10). Your model is in it if it is active and not excluded for speed (@sec:latency).
- **How.** Each model runs alone in a fresh sandbox. The hub gives your code one image at a time, times the answer and collects your boxes.
- **Then.** The hub scores the boxes, writes the card, rebuilds the board and notifies you ("Eval #31 finished. Your score: 44.47.").
- **Quick check.** When you commit, the hub may also run a quick check of your new model alone (a teacher setting, on by default). It is not counted and not on the board (T-08).

An eval can also be skipped. The most common reasons are: no model is active, or the live pool is too small
(I-01). A skipped eval leaves no card.

## The score {#sec:scoring}

The score of one eval is made in three steps (@fig:scoring). The numbers on a board card are `after`, with the small
words "from *raw*".

![How an answer becomes a score: parse, match, pillars, raw, after, window](../assets/diagrams/dg-scoring.png){#fig:scoring width=80%}

### Step 1: the two pillars {#sec:pillars}

A **pillar** is one part of the score, from 0 to 100. The default (SN44 style) has two:

- **mAP**, the mean average precision at IoU 50. It rewards boxes that cover the truth, class by class. IoU (intersection over union) is how much your box overlaps the true box. The needed overlap depends on the object's size: 0.30 for tiny objects, 0.50 for normal ones, up to 0.70 for very large ones (this is the "adaptive IoU" of SN44). Only classes that have at least one true box in this eval are averaged (M-03, I-10).
- **FP**, the false-alarm score. It is `100 × max(0, 1 − FPPI ÷ 10)`, where FPPI is the number of false positives per image. No false alarms give 100. Ten false alarms per image give 0. Example: 50 images and 100 false alarms are 2 per image, so FP = 100 × (1 − 0.2) = 80.

A **false positive** (FP) is a box that matches no true box. A **true positive** (TP) is a hit. A **false negative**
(FN) is a true box you missed. The board card shows both pillars as two small bars, named by the challenge
(**mAP** and **FP** by default). Some challenges use the classroom COCO preset (mAP50-95 instead of mAP50, the exact
pycocotools value); your teacher tells you (M-12).

### Step 2: raw {#sec:raw}

`raw = 0.6 × mAP + 0.4 × FP` with the default weights. The weights always add up to 1 (M-09). Example: mAP 75 and FP
100 give raw = 0.6 × 75 + 0.4 × 100 = 85.

### Step 3: after, with θ, β and the floor {#sec:after}

`after = β × max( max(raw − θ, 0), floor )`

- **θ** (theta) is a bar that every model must clear. It is the score of a lazy baseline. The default is 40.
- **β** (beta) is a multiplier, 1 by default.
- **floor** is the lowest score the formula may give, 0 by default.

With θ = 40, β = 1, floor = 0: raw 85 gives **after = 45.00**. Raw 62.10 gives 22.10. If raw is smaller than θ, `after`
is 0.00 and the card reads for example "62.10 → 0.00" (M-07, M-08). A model that is only as good as the lazy
baseline scores nothing. This is on purpose: the board rewards only what is **better** than θ.

The card shows `after` big and "from *raw*" small. When you want to know why a score is low, open the eval page
(@sec:evalpage) and look at both pillars.

### The empty-model trap {#sec:emptytrap}

What does a model score that finds nothing? It has no false alarms, so FP = 100, and no hits, so mAP = 0. Raw is then
`0.4 × 100 = 40`. This is why the default θ is 40: **the empty model gets raw 40 and after 0.00** (M-06). The hub
refuses to set θ below the empty-model score; it would make "do nothing" a winning strategy.

In the rehearsal, a student whose threshold was set so high that nothing passed saw a green card with "40.00 → 0.00".
The card is green because the format was valid. It is not a bug: your model is not better than doing nothing.

If your score is stuck at exactly 0.00 with a raw score near θ, check these in this order: the confidence threshold is
not too high, the class mapping (@sec:classmap), and the image colour order (BGR in, RGB for the model).

## Colours of the cards {#sec:redgrey}

Every eval of every model becomes one card. The border colour tells you what happened (@fig:legend, @tbl:cardcolours).

![The board legend: card colours, latency dots, how to read a card](../assets/screens/board-legend.png){#fig:legend width=95%}

Table: Card colours {#tbl:cardcolours widths=16,40,44}

| Colour | Meaning | Effect on your window |
|---|---|---|
| Green | Counted. The model ran and was scored | Counts |
| Gold | Counted and the best in this eval (ties are all gold, W-13) | Counts |
| **Red** | Your own fault: your code crashed, timed out, gave a bad answer or was too slow. The score is 0.00 and the card names the reason | Counts as 0 (it hurts) |
| **Grey** | Not counted: the hub, not you, had a problem, or the model was excluded | Skipped; the window reaches back further (W-04) |
| Empty (a dash) | No model was active in this eval | Nothing |
| Pulsing or clock | The eval is running or waiting | Not yet |

Hover over a red or grey card (@fig:cardhover), or touch it on a phone, to see the reason in words and, for a crash, the
image number. A red card says "Failed: *reason*" and "at image *n*" when known. A grey card says "Not counted: *reason*".

![A red card on hover: the reason and the image where it failed](../assets/screens/board-card-hover.png){#fig:cardhover width=75%}

@tbl:reasons lists every reason that appears on a card, the colour, and what to do. The texts are exactly those of
the screen.

Table: Reasons on red and grey cards {#tbl:reasons widths=22,12,32,34}

| Reason shown | Colour | What happened | What to do |
|---|---|---|---|
| Import error | Red | An import in `miner.py` failed (R-04). The traceback is shown for live evals | Check the log. Remove the package that is missing in the sandbox |
| Load error | Red | `Miner()` raised an error in `__init__` (R-05) | Read the log. Check the model path |
| Load timeout | Red | Start-up took longer than the limit (R-06). If at least half of the models timed out the same way the eval turns grey "Server slow" | Make start-up shorter |
| Out of memory | Red | Memory over the limit, or `/tmp` full (R-07, R-34) | Use a smaller model or input |
| Crashed | Red | An exception on one image: "Failed, at image *k*" (R-08) | Read the traceback in **Logs** of the eval page. Test with all sample images |
| Timeout | Red | One image took longer than the per-image limit (R-09). Also counts as a slow eval | Make the model faster |
| Too slow | Red | After at least 20 images the 90th-percentile time was more than twice the speed limit and images were left, so the hub stopped the run (R-10). Counts as a slow eval | Make the model faster. If the hub PC was busy at the time the card is grey instead ("Server busy") |
| Bad output | Red | Wrong frame count, wrong types or a missing key (R-11, R-12) | Return exactly one result with `frame_id` 0 |
| Protocol broken | Red | Your code wrote to the hub's private channel (R-22) | Only use `print` |
| Exited early | Red | The program ended before the last image (R-25) | Remove `exit` calls |
| Server problem | Grey | The sandbox engine or the hub failed (R-01, R-02) | Nothing. The teacher gets an alert |
| Server restart | Grey | The hub restarted during your run after the time was over (L-29) | Nothing |
| Server slow | Grey | At least half of the models timed out at start-up at the same time (R-06) | Nothing |
| Server busy (not counted) | Grey | The hub PC was busy while your model looked too slow (R-10, R-31) | Nothing |
| Image problem | Grey | Every model failed on the same image (R-32) | Nothing |
| Scoring error | Grey | A bug in the hub's scoring. The predictions are kept so a re-score fixes it (R-03) | Nothing. Tell the teacher if it stays |
| No objects in sample | Grey | No class had a true box in the sample (I-09) | Nothing |
| Excluded (latency) | Grey | Your model failed the speed gate three times in a row (@sec:latency) | Commit a faster model |
| Excluded | Grey | The teacher excluded the model | Ask the teacher |
| Invalidated | Grey | The teacher stopped the commit (C-40) | Ask the teacher |
| No baseline model to compare with | Grey | A tie-break or comparison could not run | Nothing |

A red card is worth 0.00 in your window. A *grey* card is skipped, so it never hurts you. If the same red reason
repeats, fix it before the next eval: the window mean falls with every red card.

## Latency, the speed gate {#sec:latency}

Latency is how many milliseconds your model needs for one image. It is **not** part of your score. It is a gate:
if you are too slow, the hub excludes your model, so that the evals can finish on time (M-16).

- **What is measured.** The hub times the real round trip of each image. The first 3 images (warm-up) are left out (T-04). Then it takes the **p95**: the time that 95 percent of the images beat (`sorted[ceil(0.95·n)−1]`).
- **The limit.** 200 milliseconds by default (default), shown on the challenge page and the **Kit** page. A p95 equal to the limit passes (T-03).
- **Borderline.** If your p95 is up to 10 percent above the limit, the hub measures again and keeps the better value (T-05).
- **Busy hub.** If the hub PC itself was busy, the speed is "not measured". Nothing counts against you (R-31, T-06).
- **The dot.** A small dot in the corner of every counted card shows the speed result (@tbl:dots).
- **The streak.** The hub counts slow evals **in a row** for your exact files (the content, not the commit code). A pass clears a streak that is still building. After the third slow eval in a row (the default, `streak_len` 3) your model is **excluded**: it no longer runs in live evals, the board shows the chip **Too slow**, and your official score shows a dash (W-12, T-13). Your provisional score is still shown.
- **New content only.** Committing the *same files* again does not clear the streak. Commit a faster model (new content) to start again at 0 (T-01). A teacher can clear an exclusion by hand (T-12).
- **A crash or bad output** resets a building streak to 0. A hang (timeout) or a "too slow" run adds 1 (T-07).
- **Not counted at all:** preflight (**Check repo**) and quick checks (T-08). A pause does not stop the streak (T-09).

Table: The latency dot of a card {#tbl:dots widths=22,30,48}

| Dot | Label in the legend | Meaning |
|---|---|---|
| Green | fast | The speed passed |
| White | slow x1 ("1 slow eval") | One slow eval so far |
| Yellow | slow x2 ("2 slow evals in a row") | Two in a row |
| Red | slow x3 ("3 slow evals in a row") | Three in a row: excluded |
| Red cross | bad | Bad output (no speed result) |
| Grey, empty | not measured | The hub could not measure |

> **Tip:** Your PC's `local_check` shows a speed hint, but the hub measures on its own cores. Aim for about half of the limit on your PC. If many students fail the speed gate, the teacher can raise the limit; the Control page shows the teacher what this hub PC really measures (T-15). Future evals use the new limit.

## My evals {#sec:myevals}

The tab **Evals** lists everything about your own model (@fig:evalsmine).

![My evals: tiles, the final eval, the score chart and the table of all evals](../assets/screens/evals-mine.png){#fig:evalsmine width=95%}

From top to bottom:

1. **Four tiles.** **Rank** with the number of ranked entrants, **Score** (official, with "provisional" under it), **Counted evals** with "n / minimum", and **Last eval** (its `after` score, number and time).
2. **A banner for late joiners or slow starters.** When your official score is still a dash and you need more evals, it says "*n* evals left; *m* more needed to be ranked." (E-04). If it cannot be reached, it says "... so the minimum is out of reach. You still get a final eval score."
3. **The final eval.** A locked row "Your final result appears when your teacher finalizes the challenge." (@sec:finalrank) becomes a link to the final eval with `raw → after` when published.
4. **Mentor notes.** Notes that a validator or teacher left for you (@sec:notes).
5. **Chart "Score by eval".** Three lines: **After** (solid), **Raw** (dashed) and **Window mean**. Dotted vertical lines mark your commits.
6. **The table.** One row per eval: number (a trophy marks the best in that eval), time, commit code (with **Copy**), **Raw → after**, **mAP**, **FP**, the p95 time with its latency dot, and the status chip: **Counted**, **Failed**, **Not counted**, **Running**, **Queued** or **No model**. A small **i** shows the reason of a failed or grey eval. Use the buttons **All**, **Counted**, **Failed**, **Top** and the search box (`#12` or a commit code).

Click a row to open the eval page. With no matching rows the table says "No evals match. Clear the filter, or wait
for the next eval."

## One eval in detail {#sec:evalpage}

The eval page (@fig:evaldetail) opens from a row of **Evals**, from a card on the board, or from a notification. The
arrows at the top move to the previous or next eval.

![One eval: score tiles, per-class results, latency, logs and the image gallery](../assets/screens/eval-detail.png){#fig:evaldetail width=95%}

- **Title row:** the eval number, the status chip, the time and the commit code. If the eval failed or was not counted, a coloured notice gives the reason in words.
- **Tiles:** **Score** (`after`, with raw), **Rank in eval** and the number of images, the two **pillars**, and **Latency p95** against the **Limit**.
- **Per class:** one bar per class with its AP, and three numbers *TP / FP / FN* (hits, false alarms, misses). A class with high FN is a class you miss. A class with high FP is a class you invent. This is where a wrong class mapping shows: one class has many FPs and another has only FNs.
- **Latency:** the verdict, the streak, **p50**, **p95**, **max** and the limit, and a meter that fills towards the limit.
- **Logs:** what your code printed (collapsed; click to open; **Copy logs**). For a crash in a live eval the traceback is here. Before the final is published, the logs of the final eval stay hidden (F-07).
- **Images:** the gallery (next section).

If the teacher switched image display off, you see "This challenge does not show the eval images." A hidden final
eval shows "Hidden until the final is published" and "Final results stay hidden until your teacher finalizes the
challenge. Only the speed class is shown." (F-07). A missing eval shows "Eval #*n* is not available": it does not exist
yet, it has no result for you (for example before a late join), or it is not shared with you.

## The image gallery {#sec:gallery}

The gallery shows every image of the eval with your boxes drawn over the truth (@fig:gallery). It works the same on
**Repo check**, **My evals** and the validator's pages.

![The gallery: ground truth dashed, hits solid green, false alarms dotted red, misses orange dash-dot](../assets/screens/eval-gallery.png){#fig:gallery width=95%}

Every kind of box has its own **line style and icon**, so the gallery also works without colour (@tbl:gallerykey).

Table: The gallery key {#tbl:gallerykey widths=22,22,56}

| Name | Line | Meaning |
|---|---|---|
| Ground truth | white, dashed | The teacher's box: what is really there |
| Hit (TP) | green, solid, check icon | Your box that matches a true box of the same class |
| False alarm (FP) | red, dotted, cross icon | Your box that matches nothing |
| Missed (FN) | orange, dash-dot, question mark | A true box you did not find |

Each tile shows the counts and the image score. Tools:

- **Sort:** **Worst first** (default), **Best first** or **Order**.
- **Class filter:** **All** or one class.
- **Layers:** switch ground truth, hits, false alarms and misses on or off with the four key boxes.
- **Click an image** to open it large with its numbers and a list of boxes (class and confidence). Use the arrow keys to move and **Esc** to close.

The matching in the gallery of **Repo check** is a simple picture (same class, IoU 0.5, best confidence first). The
real score of an eval uses the adaptive IoU of @sec:pillars, so a tile score there can differ a little from the board.

# The board {#sec:board}

The board is the leaderboard of the challenge. This chapter explains how to read it, how ranks are made, what the
chips mean, and what happens at the end. All roles need it.

## Reading the board {#sec:readboard}

Open the **Board** tab (@fig:board). The top shows the challenge title, a state chip, the number of students (or
groups), "every *n* min", the number of evals and the end time. A thin line under the top bar fills until the next
eval. On the right are the time of the last update with a **Refresh** button (the board also updates by itself) and
the round countdown to the next eval.

![The board: ranks, entrants, official / provisional score and the strip of eval cards](../assets/screens/board.png){#fig:board width=98%}

Each row has:

- the **rank** (`#`) and the entrant: picture (stacked pictures for a group, the leader with a crown), name, the short commit code with **Copy**, and "evals counted / minimum";
- the **Score** column, **official / provisional** (next section);
- the strip of **cards**, newest on the left. A header row above names the evals ("eval #31"). All rows scroll sideways together. Use the mouse wheel over the cards, drag, the arrow keys (when the board has focus), or the buttons **Newest** and **Oldest**.

Your own row is highlighted. Click a card to open that eval (@sec:evalpage). You may open your own cards always. You
may open other students' cards only if the teacher allows it; otherwise the card is not a link.

The page never scrolls sideways; on a phone you see the newest 3 cards (@fig:boardphone). Screen readers hear a
sentence after each eval ("Board updated after eval 31. Your rank: 3.").

## Official and provisional {#sec:official}

The **window score** is the mean of your last K counted evals (30 by default). Grey evals are skipped, so the window
reaches back further. Up to Z evals of zero (2 by default) are dropped, oldest first, but never so many that fewer
than the minimum remain (W-03, W-04). Your window follows you across commits: it is not reset by a new commit (W-05).

The score column shows two numbers: **official / provisional** (@fig:board).

- **Provisional** is the mean so far, including an eval that is still running ("Official score / provisional score (includes the eval still running)").
- **Official** appears only after you have at least the **minimum number of evals** (30 by default). Before that it is a dash. Only entrants with an official score are **ranked**. The others are listed below a grey divider: "Not ranked yet · needs *n* evals" (W-01).
- With all evals at zero, the official score is 0.00 and you are ranked (W-16).
- A *late joiner* is counted from the first commit; missed evals are not zeros (W-10).
- If you are excluded for speed, your official score is a dash and the chip **Too slow** shows (W-12).

Worked example (the numbers are examples): minimum 30, window 30. After 12 evals your row shows `– / 38.20`. You are
not ranked. After eval 30 it shows `37.95 / 37.95` and you get a rank.

## Ranks and ties {#sec:ranks}

- Ranks use full precision. Scores are shown rounded to 2 decimals (M-13). If two scores look the same, the row shows a small "≈" ("Equal when rounded to 2 decimals").
- Equal scores share a rank (1, 1, 3). They are shown in order of first-seen, the time the hub first saw the model in a repository (W-07).
- Banned students are hidden. Unbanning restores them (W-08).
- The board is a pure function of the stored results. It can always be recomputed (W-17).

## Chips {#sec:chips}

A chip is a small label on a row (@fig:chips, @tbl:chips).

![Rows with chips: same as, baseline, Too slow](../assets/screens/board-chips.png){#fig:chips width=95%}

Table: Chips on the board {#tbl:chips widths=24,46,30}

| Chip | Meaning | What to do |
|---|---|---|
| same as #*n* | Your model files, or your answers, are the same as those of the entrant ranked *n*, and that entrant was first (@sec:copies). You are shown behind them | Build your own model |
| Baseline | A stock model the teacher added for comparison. It is not a student | Beat it |
| Too slow | Excluded for speed (@sec:latency) | Commit a faster model |

## Copies and the tie-break {#sec:copies}

A copy does not help. SN44 has a rule against copying, and the hub applies it in a classroom form (B-01 to B-20).

1. If two entrants have **exactly the same model files**, they are one model (B-01).
2. If their scores are almost the same over many evals **and** their predictions agree almost exactly, they count as the same model. Two honest students with similar skill do not match, because the predictions must agree too (B-02, B-05).
3. The entrant who first had the model in their Gogs repository is the **original**. The hub records the moment it first saw each model (first-seen). Pushing first, or pressing **Commit** first, does not matter (B-11). Git dates are only shown, never used (G-32).
4. The other entrants get the chip "same as #*n*" and are placed below the original (or excluded, a teacher setting, B-20).
5. The teacher can decide a pair by hand. A same-moment case goes to the teacher (B-09).

If the original is banned or not ranked, the copy keeps its chip (B-19). A baseline match gets the chip **Baseline**,
never a copy flag (B-13). In a private challenge the hub does not run the tie-break (B-15).

## The chart {#sec:chart}

The tab **Chart** draws one line per entrant over the evals (@fig:chart): **Best** (dashed, the best of every eval),
**Top ranked** (gold), **You** (your accent colour) and thin lines for **Others** (switch off with the switch). Dotted
vertical lines mark a new commit. Hover a line to focus it.

![The Chart tab: Best, Top ranked, You, others, and commit lines](../assets/screens/board-chart.png){#fig:chart width=95%}

## The final ranking {#sec:finalrank}

After the end time the hub waits for a running eval to finish, then runs one **final eval** on the **hidden final
images**, with the model that was active at the end (F-06, C-41). Nobody sees these images, their labels or the
logs before the teacher publishes (F-07, S-06).

- A model that is excluded for speed still runs in the final, with its own speed check. A slow final run scores 0 ("too slow", F-03, F-09).
- No active model at the end: "No model at the end." No run (F-01).
- A server problem in the final: the hub retries twice. If it still fails, the teacher re-runs it or excludes the entrant. Your row says "Not counted (server problem)" until then (F-08).
- The teacher **finalizes** after a review. Then the tab **Final** appears (@fig:final). Before that, the board says "Final results appear here after the teacher finalizes."

![The final ranking: rank, final eval score, window score and, with blend, the total](../assets/screens/board-final.png){#fig:final width=95%}

The final table shows the **Final eval** score and the **Window** score. The teacher chooses one of two formulas:

- **Final only:** "Ranked by the final eval on the hidden final images." Equal final scores are broken by the window score ("Ties are broken by the window score.", F-16).
- **Blend:** "Ranked by a blend of the window score and the final eval." The **Total** is the blend. Without a window score there is no total, and the entrant is listed below the line (F-10).

Your own row opens your final eval. After the final the eval page shows your final score and the per-class results. The
final **images**, the labels and the logs only appear if the teacher switches the reveal on (F-19). In a group
challenge the teacher may add a ±100 point adjustment per member with a note. Only you and the teacher see yours
(GR-25). The teacher can export a grades file. The teacher can also re-open the challenge; then the final ranking is
withdrawn ("*title* is back in review: the final ranking is withdrawn for now.", L-13, L-14). A removed or banned entrant
is not ranked.

## The TV board {#sec:tv}

The teacher can show the board on the classroom screen with a read-only link (@fig:tv). It shows the same rows in big
type, pages through the entrants and shows "Eval #*n* finished" after each eval. If the link is wrong or revoked, it says
"This TV link does not work."

![The TV board for the classroom screen](../assets/screens/tv-board.png){#fig:tv width=95%}

# Chat {#sec:chat}

The **Chat** tab is a full page where the whole school talks: channels on the left, messages in the middle, people on
the right (@fig:chat). Students, validators and the teacher use it.

![The chat page: channels, messages with replies and reactions, people by role](../assets/screens/chat.png){#fig:chat width=98%}

## Channels {#sec:channels}

The channel list has a block **Whole school** and one block for each challenge you are in (@tbl:channels). A lock marks
a locked or archived channel, a badge counts unread messages, and a ring means somebody mentioned you.

Table: The channels you can see {#tbl:channels widths=24,36,40}

| Channel | Who can read | Who can write |
|---|---|---|
| **Teacher posts** (announcements) | Everyone | Only teachers and validators. Students see "Only the teacher posts in announcements" |
| **Everyone** (general) | Everyone | Everyone |
| **This challenge** | Students of the challenge (once it is open), validators, teachers | The same people |
| **Your group** (`#group-name`) | Group members, the teacher and, if the teacher allows, validators | The same people |

Channels are created when the challenge is a draft, students are added when it opens, the channel becomes read-only at
**Finalized**, and it is never deleted (H-23). If you leave or are removed from a challenge, you lose read access; your old
messages stay (H-24).

## Writing {#sec:writing}

- Type in the box at the bottom. **Enter** sends. **Shift+Enter** starts a new line. A draft is kept per channel while you switch.
- A message can have up to 4000 characters. A message longer than 60 lines is collapsed with a "show more" fold (H-04). Messages are plain text with a small set of marks; links open in a new tab and show the real address (H-01, H-02).
- **Mention** a person with `@nickname`. A list of names opens; use the arrow keys and **Tab** or **Enter**. A message mentions at most 20 people, and only people who can read the channel are notified (H-07). The words `@everyone`, `@students` and `@validators` work only for the teacher; for you they stay plain text (H-06).
- **Reply:** hover over a message and press the reply icon. The reply shows a short quote. If the original was deleted, it shows "Original message removed".
- **React:** the smiley button adds any single emoji. A pill under the message counts them. Click your own pill to take your reaction back. A message can have at most 20 different emoji (H-13).
- **Emoji picker:** the smiley in the box opens a picker with a search box ("Search: smile, fire, banana...") and categories. It works offline (@fig:emoji).
- **Photos:** press **Add photos**, paste, or drag a picture into the page (@fig:chatphoto). You can add up to 4 photos per message, 10 MB each. A photo can be sent without text. The hub removes all hidden data, including GPS places, and rotates the picture correctly (H-28, H-29). Click a photo to view it large, with arrows for the next one.
- **Edit and delete your message:** hover and use the message tools. You can edit for 15 minutes ("(edited)" is shown, H-09). **Delete** shows "Message removed" for everybody and hides the photos too (H-10, H-33). A teacher can also remove a message; the teacher keeps a record.
- **Pins:** a teacher pins important messages (at most 50 per channel). The pinned message appears in a banner on top.

![The emoji picker with search and categories](../assets/screens/chat-emoji.png){#fig:emoji width=60%}

![A message with photos and the photo viewer](../assets/screens/chat-photo.png){#fig:chatphoto width=85%}

## Search {#sec:search}

Press **Ctrl+K** or **Ctrl+F** on the chat page, or the search icon (@fig:search). A panel opens on the right (a full
screen sheet on a phone). Type 2 to 100 characters. Chips choose **This channel** or **All channels**, a person
(**From**), and **Has photo**. Results are newest first, 25 per page, with **Load more**. A result highlights the
words. Click it, or press **Enter**, to jump to the message; the hub switches channel if needed and flashes the message.
**Esc** closes the panel.

![Search with results and filters](../assets/screens/chat-search.png){#fig:search width=85%}

Search finds only channels you can read now, and never finds deleted or automatic messages (H-34, H-35). The limit is
30 searches per minute.

## The phone {#sec:chatphone}

On a phone the channel list and the people list are drawers that open with the buttons in the chat header (@fig:chatphone).

![Chat on a phone](../assets/screens/chat-phone.png){#fig:chatphone width=6cm}

## Limits and moderation {#sec:chatlimits}

Chat has speed limits so nobody can flood it (H-05): at most 5 messages per 10 seconds and 20 per minute, and the same text
twice within 60 seconds is refused ("You just sent the same message."). Photo uploads: 10 per minute (H-30). The teacher
can switch on **slow mode** ("Slow mode: one message every *n* seconds."), **lock** a channel ("The teacher locked this
channel"), or **mute** a person for 10 minutes, 1 hour, 1 day or until lifted ("You are muted in this channel."). The
teacher's tools are in the other manual (see the Teacher Manual, CHUB-TCH). Be kind and stay on topic. Do not share
other students' code or the hidden images. Every message and every moderation step is kept forever (A-12).

The system also posts automatic messages in the challenge channel when the challenge opens, pauses, resumes, ends, is
extended, re-opened, or finalized.

# Validators {#sec:validators}

A validator is a graduated student who helps the teacher. A validator **audits** (reads code and results, raises flags,
re-runs models) and **mentors** (leaves notes and advice). A validator does not compete and never sees the hidden final
images or labels. This chapter is for validators. Students may read it to know what a validator can and cannot see.

What a validator can do:

| Task | Where | Notes |
|---|---|---|
| Read code | **Data**, tab **Code** | Hidden characters are marked |
| Look at evals | **Board**, click a card | Live evals: scores, images, boxes, logs. Final scores after the teacher finalizes; final images only if the teacher reveals them |
| Raise a flag | **Data**, tab **Flags** | Choose a kind and describe the evidence |
| Mentor | **Data**, tab **Notes** | The student and their group read your note |
| Audit re-run | **Data**, tab **Re-run** | Run a stored result again |
| Contribute photos | **Data**, tab **Contribute** | For the ground-truth set |
| Chat | **Chat** | See @sec:channels |

A validator never sees: the final pool, the challenge settings, or approvals. Validators see real names (the nickname
setting hides names from students, not from validators). The tab **Ties** belongs to the teacher.

## The validator desk {#sec:desk}

**Home** shows the **Validator desk** with five tools (@fig:homevalidator): **Code**, **Flags**, **Mentor notes**, **Audit
re-run** and **Contribute photos**. Each is a card with one line of help. The tab **Data** opens the same tools as a strip of
tabs at the top of every tool page: **Code**, **Flags**, **Notes**, **Re-run**, **Contribute**.

![The validator desk: five tools](../assets/screens/home-validator.png){#fig:homevalidator width=95%}

## Reading code {#sec:code}

Open **Data** (tab **Code**, @fig:valcode).

![The code view: entrants on the left, their commits and files, and miner.py with line numbers](../assets/screens/val-code.png){#fig:valcode width=95%}

1. On the left pick an **entrant**. A grey chip shows if the entrant is not active (banned, withdrawn and so on).
2. The commits of that entrant appear, newest first, each with its short code (**Copy**), a state chip (**Counting**, **Replaced**, **Withdrawn**, **Invalidated**, **Fetching**, **Checking**, **Load test**, **Failed**, **Refused**, **Waiting**), the time and the Gogs message. A chip **Teacher upload** marks a commit that the teacher uploaded.
3. Each commit lists its files with their sizes. Click `miner.py` to read it with line numbers. Under the title you see either **No hidden characters**, or "*n* hidden characters" and "*n* direction controls" with the line numbers. Hidden characters and text-direction controls can make code look different from what it does (C-32); they are highlighted in the text.
4. A `.onnx` file is never opened. You see only its size and its SHA-256 fingerprint ("Model files are never opened here. Size and hash only.").

Two buttons lead to the next steps: **Raise a flag** and **Write a note**, both pre-selected for this entrant. If the
entrant has no commit, you see "No commits. This entrant has not committed a model yet."

> **Note:** Only teachers can invalidate a commit. A validator reads and reports.

## Raising a flag {#sec:flags}

A **flag** is a recorded worry with evidence. It goes to the teacher, who alone decides (@fig:valflags).

![Flags: the form and the list of open, resolved and dismissed flags](../assets/screens/val-flags.png){#fig:valflags width=95%}

1. Open the tab **Flags** and press **Raise a flag**.
2. Choose the **Entrant** (or **The whole challenge**).
3. Choose the **Kind**: **Copied code**, **Broke a rule**, **Suspicious code**, **Results differ between runs**, **Wrong label** or **Other**.
4. Write the **Evidence**: what you saw, in which file, line or commit, and who it matches ("Only the teacher decides. Be specific."). An empty text is refused: "Describe what you saw (evidence)."
5. Press **Send flag**. All teachers get a notification.

The list has three tabs, **Open**, **Resolved** and **Dismissed**. Each flag shows its kind, the entrant, who raised it and
when, the commit, your text, and (once closed) the teacher's **Decision**. Only a teacher can resolve or dismiss.

Raise a flag only for a real reason. A copied model is also found by the board's tie-break (@sec:copies); raise a flag when
you see something the board cannot see, such as copied code with changed names, or code that reads files it should not.

## Mentor notes {#sec:notes}

In the tab **Notes** pick an entrant, write in **New note** (up to 4000 characters) and press **Send note**
(@fig:valnotes). The note is visible to the entrant and to their teammates: they get a notification ("*name* left a note
on your model.") and read it under **Mentor notes** on **My evals** (@sec:myevals). A note can name an eval or a commit.

![Mentor notes: pick an entrant, write a note, read earlier notes](../assets/screens/val-notes.png){#fig:valnotes width=95%}

Write notes that help: name the problem, give one idea for the next step, and be kind. Do not give out hidden images,
labels, or other students' code (@sec:valrules).

## The audit re-run {#sec:rerun}

An **audit re-run** runs one stored result again: the same model, the same images, in the sandbox. It answers one
question: does this model give the same answers twice? **The score never changes** (R-26).

1. Open the tab **Re-run**. The page lists every entrant with their last 8 evals.
2. Press **Re-run** on a card whose status is OK (only a counted eval can be re-run).
3. The card shows **Waiting** and **Running**, then **Same result** or **Differs**, plus the **IoU**, a number from 0 to 1 that says how much the boxes overlap (@fig:valrerun).

![Audit re-run: every entrant's recent evals with a Re-run button; the first one is finished with Same result and an IoU](../assets/screens/val-rerun.png){#fig:valrerun width=95%}

"Same result" means the mean overlap of the new and the stored boxes is at least 0.95 **and** at least 95 percent of the boxes
match. Anything less is "Differs". A model whose answers change between runs may use random numbers, read the clock, or
depend on files outside the repository. The hub then raises a flag of the kind **Results differ between runs** in your name, with
the numbers. If the run cannot start you see **Could not run**.

## Contributing photos {#sec:contribute}

Validators can send photos that may become ground truth for challenges (@fig:valcontribute). Only validators have this tab
(V-15); a teacher adds photos in the **Images** library.

![Contribute: consent, drop area, and your contributions with their states](../assets/screens/val-contribute.png){#fig:valcontribute width=95%}

1. Tick the consent box: "I took these photos myself (or may share them), and they show no private information." The drop area stays off until you tick it.
2. Optionally add a **Note for the teacher** (up to 300 characters).
3. Drop photos, or press **Choose**. JPEG, PNG, WebP and HEIC are accepted, up to 40 MB each and 200 per day (V-01).
4. To send labels, drop a YOLO `.txt` file with the **same name** as the photo (for example `kitchen1.jpg` and `kitchen1.txt`) at the same time. Labels are optional.
5. Watch the list: **Received**, or "Sent before" if the photo already exists (nothing is sent twice, V-05, V-13). If a label file has errors you see "*n* label problems".

Under **My contributions** you see each photo with its state: **Received**, **Accepted**, **Rejected** (with the teacher's reason) or
**Withdrawn**. You can **Withdraw** a photo only while it is still *Received* (V-14). The teacher reviews every photo and
may edit it. You never see which pool a photo goes to (V-06). Accepted photos go to the sample or live pool, never to the
final pool (V-09). If you later compete in a challenge, your photos are excluded from it (V-08). A privacy problem
puts the photo in quarantine (V-11). The notification "Your image contributions were reviewed." tells you when the teacher decided.

## Reading evals and the board as a validator {#sec:valboard}

You see the board like a student, with all entrants, and you may open every card (the eval page then shows the entrant's
name next to the eval number). You see scores, images, boxes and logs of live evals. After the teacher finalizes you see final
scores; the final images only appear if the teacher reveals them (F-19). The page for another entrant opens with
`?entrant=<id>` in the address; the board links do this for you.

## Rules for validators {#sec:valrules}

- Do not share images, labels or other students' code with students.
- If you know a student personally and doubt that you can be fair, tell the teacher.
- Never ask a student for their password or token. Never give out yours.
- Raise flags with evidence, not with guesses. The teacher decides.
- You cannot commit and cannot join a challenge you had validator access to (E-09, P-25).

# Tips, questions and messages {#sec:tips}

This chapter collects advice for getting a good score, answers to common questions, and every message a student can see.

## Before you press Commit {#sec:preflight}

- [ ] The class ids match the challenge's list, in the same order (**Kit** page or `data.yaml`).
- [ ] `local_check` runs without "BAD OUTPUT" and without warnings.
- [ ] Your p95 time on your PC is at most about half of the speed limit.
- [ ] `miner.py` has no import of `torch`, `ultralytics`, `requests` or any other package outside the sandbox list.
- [ ] The repository has only allowed files, and the `.onnx` has all weights inside one file.
- [ ] You pushed, pressed **Refresh** on **My model**, and **Check repo** says **Your repo passes**.
- [ ] You have a commit left today.

## Tips for a better score {#sec:scoretips}

1. **Tune the confidence threshold.** A higher `CONF_THRESHOLD` removes false alarms (better FP pillar) and may lose some hits. Try values between 0.2 and 0.5 with `local_check` and see both pillars.
2. **Fine-tune on the challenge's classes.** A stock COCO model is only a start. Train on the sample images and more of your own.
3. **Read the gallery.** Sort by **Worst first**. The worst images show the kind of mistake: a class you miss, a class you invent, or boxes that are too loose.
4. **Think about speed.** A smaller input size (for example 480 instead of 640) can double the speed. A slow model is excluded after three slow evals.
5. **Do not spend commits.** You have only a few per day. Use **Check repo** and `local_check` as often as you want.
6. **One change at a time.** Commit one change, wait for two or three evals, and compare. Eval scores move with the random images, so compare means, not single cards.
7. **Look at the first red card at once.** The reason and the traceback are in the eval page. Fix it before the next eval.
8. **Never copy.** The hub finds the original, and the copy is placed behind it.

## Frequently asked questions {#sec:faq}

Table: Questions and answers {#tbl:faq widths=34,66}

| Question | Answer |
|---|---|
| Why does my card show 0.00 although it is green? | Your raw score was not higher than θ (@sec:after). The empty-model trap is the most common reason (@sec:emptytrap) |
| Why does my official score show a dash? | You have fewer evals than the minimum, or your model is excluded for speed (@sec:official) |
| Why is my row below a grey line? | "Not ranked yet": fewer than the minimum counted evals (W-01). Grey evals do not count |
| My eval is grey. Is it my fault? | No. Grey is never your fault and is skipped. A red card is your fault (@sec:redgrey) |
| I committed but the board does not show my model | An eval uses the models that were active when it started. Your model joins the next eval (C-10) |
| Can I commit during an eval? | Yes. The running eval keeps the old model (C-11) |
| How many commits do I have? | **My model** shows "n / limit" for today. It resets at midnight of the school time zone (C-08) |
| My commit was refused. Did it use a commit of the day? | No. Refused and failed commits are not counted (C-33). After a failure wait 60 seconds |
| Can I go back to an older model? | Yes: **Re-activate** on a "Replaced" commit. It counts as a commit (C-07) |
| Why was my model excluded for speed, and how do I get back? | Three slow evals in a row on the same files. Commit a faster model; the same files do not help (T-01) |
| Do I have to be online? | Only on the school network. The hub works fully offline |
| Can I see other students' code? | No, unless the teacher publishes code after the final. Validators and the teacher can read it |
| Can I see the final images? | Only if the teacher reveals them after finalizing (F-19) |
| My Gogs verification does not work | Look at the hints under the red box (@tbl:verifyfix) and the messages in @tbl:msg-gogs |
| I forgot my password | Ask the teacher for a temporary password (@sec:forgot) |
| Do I need Windows or Linux? | The student kit works on Windows 10 and 11 and on Linux x86-64. Your training tools are your own choice |
| Why did the hub say "Not found"? | A page or item that you may not see answers "Not found", like a missing one. This protects other people's data (S-05) |
| Does the hub run my code on my teacher's computer? | Only inside the locked sandbox. The hub never imports your files on the host |
| Why does a group member see "Only the group leader can commit."? | In a group, only the leader commits (GR-12). Ask the leader or have the leader hand over the job |

## Every message you can see {#sec:messages}

The hub shows messages in a red or amber box, in a toast at the bottom of the page, or under a button. The tables
below give the exact text, what it means, and what to do. A word in *italics* is replaced by a real name or number. The
messages are grouped by area. A message that is not here is meant for the teacher, and the teacher's manual lists it.

### Account and general {#sec:msgaccount}

Table: Account, sign-in and general messages {#tbl:msg-account widths=36,32,32}

| Message | Meaning | What to do |
|---|---|---|
| Cannot reach the hub. Check the network and try again. | Your browser cannot reach the hub | Check the cable or Wi-Fi and the address. Reload |
| Something went wrong on the hub. Try again. | A hub error | Wait a moment and try again. Tell the teacher if it stays |
| The database is busy. Try again in a few seconds. | A short overload | Try again |
| You do not have access to this. | Your role or state does not allow it | Check your role. A pending account cannot do this |
| Not found. | The page or item does not exist, or you may not see it | Go back; check the address |
| That request was not valid. | The hub did not understand the request | Reload and try again |
| Too many tries. Wait a moment. | You pressed too fast | Wait a few seconds |
| Session check failed. Reload the page. | The page is out of date | Reload |
| Please sign in again. | Your session ended | Sign in |
| User name or password is wrong. | A wrong sign-in | Check both. Caps Lock |
| Too many tries. Wait 15 minutes and try again. | Five wrong tries on one account | Wait 15 minutes |
| This account is disabled. Ask the teacher. | The teacher disabled you | Ask the teacher |
| Your account is waiting for the teacher's approval. | You are not approved yet | Wait; link Gogs meanwhile |
| Choose a new password first. | A temporary password is active | Change the password |
| The password is wrong. | The current password you typed is wrong | Type it again |
| The password is too short (at least 8 characters). | Fewer than 8 characters | Use 8 or more |
| The password is too long (at most 200 characters). | Over 200 characters | Shorten it |
| This password is too easy to guess. Choose another one. | A common password | Choose another |
| The password must not contain your user name or nickname. | It contains your name | Choose another |
| The two passwords are different. | The repeat does not match | Type both again |
| User name: 3-32 letters, digits, dot, dash or underscore, starting with a letter or digit. | A bad user name | Fix it |
| This user name is reserved. Choose another one. | Reserved word | Choose another |
| This user name is already used. | Taken | Choose another |
| This nickname is not valid. | A bad nickname | Fix it (@tbl:signupfields) |
| Nickname: 2 to 20 characters. | Wrong length | Fix it |
| Nickname: letters, digits, dot, dash and underscore only (no spaces, @, # or emoji). | A forbidden character | Remove it |
| This alphabet is not available in the site fonts. Ask the teacher. | The hub fonts lack that script | Use Latin letters, or ask the teacher to add a font (P-11) |
| This nickname is reserved. Choose another one. | Reserved word | Choose another |
| This nickname is already used (or looks the same as another one). | Taken or too similar | Choose another |
| You can change your nickname once every 7 days. | Too soon | Wait |
| The name contains hidden or control characters. Type it again. | Invisible characters, often from copy and paste | Type it by hand |
| Name: 1 to 60 characters. | Wrong length | Fix it |
| The name is not valid. | A bad name | Fix it |
| The year is not valid. | A wrong year | Pick from the list |
| Choose a class from the list. | A wrong class | Pick from the list |
| This role is not valid. | A wrong role | Choose **Student** or **Validator** |
| Sign-up is closed. Ask the teacher. | The teacher closed sign-up | Ask the teacher |
| Too many sign-ups are waiting. Try again later. | 200 accounts are waiting | Try later |
| Too many sign-ups from this computer in the last hour. Wait an hour, or ask your teacher. | 20 sign-ups from one address in an hour | Wait or ask the teacher |
| You have re-applied 3 times. Please ask the teacher. | Re-apply limit | Ask the teacher |
| This is no longer waiting for a decision. | The teacher already decided | Reload |
| You had validator access to this challenge, so you cannot join it. | P-25 | Choose another challenge |
| Use a PNG, JPG, WebP or GIF picture. | A wrong picture type | Convert it |
| The picture is too large (max 5 MB, 25 megapixels). | Too big | Use a smaller picture |
| This picture could not be read. Try another file. | A broken picture | Use another |
| Please fill in: *fields*. | A required field is empty | Fill it |
| Unexpected fields: *fields*. | The page sent a wrong field | Reload; tell the teacher |
| This is not allowed. | Not allowed for you | Ask the teacher |
| These settings are not valid. | A wrong appearance value | Choose again |
| The hub is read-only until space is freed. (Disk is full) | The hub PC's disk is full | Tell the teacher |
| The disk is almost full (under 5 GB free). Uploads and evals are stopped until space is freed. | Low disk space | Tell the teacher |

### Gogs link and verification {#sec:msggogs}

Table: Gogs link and verification messages {#tbl:msg-gogs widths=36,32,32}

| Message | Meaning | What to do |
|---|---|---|
| Enter your Gogs address, for example `http://192.168.45.220:3000/yourname`. | The address is missing | Paste your profile address |
| Enter your Gogs address. | Empty | Same |
| This does not look like a Gogs address. | Not an address | Copy it from the browser |
| The address must start with http:// or https://. | A wrong start | Add `http://` |
| This is not the school Gogs server. | Another host | Use the school's Gogs address |
| Add your Gogs user name to the address. | The address has no user name | Add it |
| This Gogs name is not valid. | A bad name | Fix it |
| Never put a password in the address. | A password in the address | Remove it |
| There is no Gogs user "*name*". Check the spelling. | Unknown user (G-03) | Fix the spelling |
| That is an organization. Enter your own account. | Individual mode with an organization (G-04) | Use your own profile |
| That is a user account. Enter the group's organization. | Group mode with a user (GR-16) | Use the organization address |
| This Gogs account is linked to another hub account. Ask the teacher. | G-05 | The teacher can unlink the other account |
| This organization is already used by another group. | GR-19 | Ask the teacher |
| The teacher has not set up the Gogs connection yet. | Gogs is not connected to the hub | Tell the teacher |
| Gogs did not answer. Your active model is unchanged; try again later. | Gogs is down or slow (G-24) | Try again later |
| The hub's Gogs token was rejected. Ask the teacher. | The bot token no longer works (G-25) | Tell the teacher |
| Gogs refused the hub's bot account. Ask the teacher. | `challenge-bot` is blocked (G-26) | Tell the teacher |
| Link and verify your Gogs account first. | You are not verified | Do @sec:gogslink |
| The group's Gogs organization is not verified yet. | Group mode | The leader verifies it (@sec:org) |
| Ask for a verification code first. | You pressed **Verify now** without a code | Press **Get my code** |
| The code expired. Ask for a new code. | A code is valid 7 days (G-08) | Press **Get my code** again |
| Verified. | It worked | Nothing |
| Repo *owner*/*repo* not found: wrong name, deleted, or private without challenge-bot as a Read collaborator. | G-10 | Check the name; add `challenge-bot` as Read collaborator |
| That repo belongs to someone else. | The repository owner is not you (G-11) | Use a repository in your own account |
| The repo is empty. Push the .verify file first. | Nothing in `tv-verify` | Create the file |
| No .verify file found at the top of the repo on its default branch. | G-09 | Put `.verify` at the top level on the default branch |
| The .verify file is empty. Paste your code into it. | Empty file | Paste the code |
| The .verify file is too big. It should hold only the code. | Extra text | Keep only the code |
| No code found in .verify. Paste the code exactly. | A different text | Paste exactly |
| The .verify file holds a different code. Your current code is *code*. | G-07 | Paste the shown code |
| That code was replaced. Your current code is *code*. | A new code was issued | Paste the new code |
| Ask for a new verification code. | There is no active code | Press **Get my code** |
| Gogs did not answer. Try again in a minute. | Gogs problem | Wait a minute |
| The hub's Gogs token was rejected. Ask the teacher. | Same as above | Tell the teacher |
| Gogs refused the hub's bot account. Ask the teacher. | Same as above | Tell the teacher |
| Use your own account (individual) or the group's organization (group mode). | Wrong kind of owner | Use the right address |
| Please wait *n* seconds. | The check limit (G-12) | Wait |

### Challenges and groups {#sec:msgjoin}

Table: Challenge and group messages {#tbl:msg-join widths=36,32,32}

| Message | Meaning | What to do |
|---|---|---|
| Joined. / You left the challenge. | Confirmation | Nothing |
| Joining is closed. Ask the teacher. | E-03 | Ask the teacher |
| Joining is closed right now. | The same, on the challenge page | Ask the teacher |
| This challenge is for other years or classes. | E-02 | Ask the teacher |
| You already joined this challenge. | Double click | Nothing |
| You cannot join this challenge now. | The challenge is not joinable | Wait for the teacher |
| Join the challenge first. | You are not in the challenge | Press **Join** |
| You already committed a model. Ask the teacher to remove you. | E-06 | Ask the teacher |
| Only students can enter challenges. | A validator or teacher tried | Nothing |
| This is a group challenge. Join a group instead. | Group mode | Open **Group** |
| You are banned from this challenge. | E-11 | Ask the teacher |
| You were removed from this challenge. | Removed | Ask the teacher |
| This challenge is closed. / The challenge is not open. / The challenge has ended. | State rules | See @tbl:states |
| This challenge is not in group mode. | Group page in individual mode | Nothing |
| A group needs *min* to *max* members. | GR-03 | Add or remove members |
| This group name is already used. | Taken | Choose another |
| Group name: 2 to 20 characters. / Group name: letters, digits, dot, dash and underscore only. / This group name is reserved. / This group name is not valid. / This alphabet is not available in the site fonts. | The name rules (GR-09) | Fix the name |
| This student is already in a group in this challenge. | GR-02 | Choose another classmate |
| Validators cannot be group members. | GR-26 | Choose a student |
| This student's account is not active. | Invited person is disabled | Choose another |
| The leader must be a member of the group. | Hand-over error | Choose a member |
| Only the group leader can do this. / Only the group leader can commit. | GR-12 | Ask the leader |
| The group has no leader. Ask the teacher to pick one. | GR-11 | Ask the teacher |
| Student group proposals are switched off for this challenge. | GR-07 | Ask the teacher |
| This invitation expired. | 7 days passed | Ask for a new invitation |
| Ask the teacher to place you in a group. | GR-04 | Ask the teacher |
| Your group has no members left. | GR-14 | Ask the teacher |
| I do not know *name* yet. Check the spelling, or ask your teacher to add them. | An unknown nickname in your invitation | Fix the spelling |
| Proposal sent to your teacher. / Welcome to the group. / Leader changed. / Group picture updated | Confirmations | Nothing |

### Commits, checks and files {#sec:msgcommit}

Table: Commit, repository and check messages {#tbl:msg-commit widths=36,32,32}

| Message | Meaning | What to do |
|---|---|---|
| Choose a commit from the list (a full 40-character SHA). | A bad commit code | Use the buttons on **My model** |
| This is already your active model. | C-05 | Nothing |
| You used all *n* commits for today. The count resets at midnight. | C-08 | Wait for midnight. Next time use **Check repo** first |
| Please wait *n* seconds. | C-09 or the check cooldown | Wait |
| Too many failed commits today. Fix the problem with Check repo first. | 20 failures (C-09) | Use **Check repo** until it passes |
| A commit is already in progress. | C-04 | Wait |
| The challenge is paused. Commits are closed. | C-12 | Wait for the resume |
| The challenge ended before this commit finished its checks. Your previous model stays active. | C-14 | Nothing; the final uses your previous model |
| You are banned from this challenge, so this commit was stopped. | C-16 | Ask the teacher |
| Repo *repo* not found, or the bot has no access (add challenge-bot as a Read collaborator). | G-10, G-23 | Check the name; add the bot |
| The repo changed owner. Ask the teacher. | G-14, G-15 | Ask the teacher |
| The repo is empty. Push miner.py and your .onnx first. | G-17 | Push |
| Mirror repos cannot be used. | G-19 | Use a normal repository |
| This challenge is public: make your repo public in Gogs, then commit again. | G-21 | Make it public |
| This challenge needs a public repo. Make your repo public in Gogs. | Warning on **My model** | The same |
| Your repo is public, but this challenge is private. Others could read your code. | Warning | Make it private |
| Gogs did not answer. Your active model is unchanged; try again later. | G-24 | Try again |
| That commit was not found. | The SHA is not in the repository | Push first, then **Refresh** |
| Downloading the commit failed. Try again. | C-34 | Try again |
| The bot cannot read this repo. | Private repository without the bot | Add `challenge-bot` as Read collaborator |
| The repo history is too large to download. Ask the teacher. | G-29 | Ask the teacher |
| The repo changed owner during the download. | C-17 | Ask the teacher |
| The repo was deleted. / The repo was deleted and created again. Re-link it. | G-16 | Ask the teacher |
| That commit is no longer on any branch (force-push?). | C-02 | Push a new commit |
| miner.py must be at the top of the repo. | C-18 | Move it to the top level |
| All code must be in miner.py (*path* is not allowed). | C-20 | Merge the code into `miner.py` |
| Add at least one .onnx model file. | C-19 | Add one |
| Remove *path*: this file type is not allowed. Export your model to ONNX. | C-21 | Delete it |
| Remove __pycache__ and .pyc files. | C-21 | Delete them |
| Export the ONNX with all weights inside one file (no .onnx.data). | C-21 | Export again without external data |
| *path*: this file type is not allowed. | C-22 | Delete or rename |
| *path* is a symlink. Push the real file. / *path* is a submodule. Remove it. | C-23 | Fix |
| Git LFS isn't supported. Push the real file. | C-24 | Push the real file |
| *path*: this file name is not allowed. / *path*: two files have the same name (upper/lower case). | C-26 | Rename |
| Too many files (max 200). / Folders are nested too deep (max 4). / *path*: the path is too long. | C-25 | Reduce |
| *path* is too large. / The repo is larger than the limit. | C-25 (50 MB by default) | Use a smaller model |
| *path* is empty. | C-27 | Fill or delete it |
| miner.py is too large (max 256 KB). | C-28 | Shorten the code; keep data in the model |
| miner.py has a syntax error: *detail* | C-29 | Fix the line |
| miner.py is too complex to read. | C-29 | Simplify very deep nesting |
| Loading failed ... / *module* isn't available ... / Miner() raised an error ... | Load-test failures | See @tbl:loadtest |
| Not accepted (*code*). | An unknown reason code | Open **Check repo** and read the log |
| Repo check: Waiting for a free slot... / Running your model on the sample images... | The check is queued or running | Wait |
| Your repo passes / Check failed | The result | See @sec:check |
| The check could not run. Try again in a minute. | A hub problem | Try again |
| No check is running. | You opened the page without a check | Press **Check repo** on **My model** |
| Model re-activated. | C-07 | Nothing |
| Join the challenge first. You need to be in the challenge before you can commit a model. | **My model** before joining | Join |

### Evals and boards {#sec:msgeval}

Table: Eval and board messages {#tbl:msg-eval widths=36,32,32}

| Message | Meaning | What to do |
|---|---|---|
| Eval #*n* finished. Your score: *s*. | A notification | Open the eval |
| *n* evals finished. Latest score: *s*. | Several evals at once | Open **Evals** |
| Final results are in. | The final was published | Open the final eval |
| No evals for you yet. Commit a model: it joins the next eval. | Home, before your first eval | Commit |
| *n* evals left; *m* more needed to be ranked. | Late joiner banner | Keep your model running |
| *n* evals left; *m* more needed ... so the minimum is out of reach. You still get a final eval score. | Too late for a window rank | Aim for the final |
| No evals match. Clear the filter, or wait for the next eval. | Empty table | Clear the filter |
| Eval #*n* is not available | It does not exist, has no result for you, or is not shared | Go back |
| This challenge does not show the eval images. | The teacher turned images off | Nothing |
| Hidden until the final is published | Final results are hidden | Wait for the teacher |
| The final images stay hidden: your teacher has not revealed them. | F-19 | Nothing |
| Your final result appears when your teacher finalizes the challenge. | Before finalize | Wait |
| Not ranked yet · needs *n* evals | Below the minimum | Wait for more evals |
| No entrants yet. | An empty board | Wait |
| Final results appear here after the teacher finalizes. | Before finalize | Wait |
| No model at the end. / Not counted (server problem) / Final eval still running | Final table notes | See @sec:finalrank |
| This TV link does not work | A wrong or revoked TV link | Ask for a new link |
| *title* is open / paused / running again / ending / was extended / was re-opened / is final | Challenge state notifications | Nothing |
| Your commit *code* in *title* was invalidated by the teacher: *reason* | C-40 | Talk to the teacher |
| Your speed exclusion in *title* was cleared by the teacher. | T-12 | Commit a faster model soon |

### Chat and pictures {#sec:msgchat}

Table: Chat messages {#tbl:msg-chat widths=36,32,32}

| Message | Meaning | What to do |
|---|---|---|
| Write a message first. | An empty message | Type something |
| The message is too long (max 4000 characters). | H-04 | Shorten or split |
| Slow down a little. | Flood limit (H-05) | Wait a few seconds |
| You just sent the same message. | An identical repeat within 60 seconds | Do not repeat |
| Slow mode is on in this channel. | The teacher set slow mode | Wait the shown time |
| You are muted in this channel. | A teacher muted you | Ask the teacher |
| This channel is locked. | A teacher locked it | Wait |
| This channel is archived. | The challenge is finalized | Use another channel |
| You can read but not post here. | Read-only channel | Nothing |
| That message cannot be replied to. | The original is gone | Write a new message |
| Please send again. | A repeated send id | Press send again |
| Messages can be edited for 15 minutes. | H-09 | Write a new message |
| This message was deleted. | Edit of a deleted message | Nothing |
| At most 50 pinned messages. | Pin limit (teacher) | Unpin one |
| Type 2 to 100 characters to search (or pick a person or "Has photo"). | H-36 | Type more |
| Too many searches. Wait a few seconds. | 30 per minute (H-37) | Wait |
| This photo is larger than *n* MB. | 10 MB (H-28) | Use a smaller photo |
| At most *n* photos per message. | 4 (H-29) | Remove one |
| A photo is not available any more. Add it again. | The upload expired or was used | Add it again |
| This message already has *n* different reactions. | 20 (H-13) | Use an existing one |
| Unknown reaction. | Not a single emoji | Pick one |
| Use a JPG, PNG, WebP, GIF or HEIC picture. | A wrong type | Convert |
| This picture is damaged or incomplete. Try another file. | A broken file | Use another |
| This picture is too small. | Tiny picture | Use a bigger one |
| This phone picture format is not supported here. Use JPG or PNG. | HEIC in a place without support | Convert |
| This picture took too long to read. Try a smaller one. | A timeout | Use a smaller one |
| This picture could not be read. Try another file. | A decode failure | Use another |
| Too many uploads. Try again later. | 10 uploads per minute (H-30) | Wait |
| *name* is not a picture. / *name* is larger than *n* MB. / *name* could not be added: *why* | Messages of the photo tray | Remove it and add another |
| Teachers cannot be muted. | A mute attempt | Nothing |

# Quick reference card {#sec:card}

Print this page and keep it at your desk.

Table: The student's quick card {#tbl:card widths=34,66}

| Question | Answer |
|---|---|
| The contract | `class Miner` with `__init__(path)` and `predict_batch(batch_images, offset, n_keypoints)`. One BGR image in, one `TVFrameResult` with `frame_id` 0 out |
| Box | `BoundingBox(x1, y1, x2, y2, cls_id, conf)`: pixels, challenge class id, 0 to 1 |
| Class ids | Position in the challenge's class list, from 0 (**Kit** page, `data.yaml`) |
| Class mapping | `CLASS_MAP = {model id: challenge id}`; skip classes the challenge does not have |
| Allowed packages | `numpy`, `opencv`, `onnxruntime`, `pillow`, `pydantic`. No `torch`, no `ultralytics` |
| Files | `miner.py` (all code, at most 256 KB) and `.onnx` (all weights inside). Extras: `README`, `md`, `json`, `yaml`, `txt`, `labels`, `csv` |
| Never | Other `.py`, `.pt`, `__pycache__`, symlinks, LFS, more than 200 files |
| Test on your PC | `local_check.bat --sample <challenge>-sample.zip` |
| Test in the sandbox | **My model**, **Check repo** (never counted; one per minute) |
| Commit | **My model**, **Commit**; 3 commits per day by default; failed ones are free |
| Score | raw = 0.6 mAP + 0.4 FP (default); after = max(raw - θ, 0) with θ = 40 (default) |
| Empty model | raw 40, after 0.00 |
| Card colours | Green counted, gold best in eval, red your fault, grey not counted |
| Dots | Green fast, white, yellow, red = 1, 2, 3 slow in a row, red cross bad output, grey not measured |
| Excluded | Three slow evals in a row on the same files: commit a faster model |
| Official score | Needs the minimum evals (30 by default). Before that, a dash and a grey divider |
| Window | Mean of the last 30 counted evals (default); up to 2 zeros dropped |
| Copy | The original is whoever the hub saw first; the copy gets "same as #n" |
| Final | One eval on hidden images after the end; the teacher finalizes |
| Group | Only the leader commits; the daily limit is shared |
| Help | Your teacher. Never give anyone your password or token |

# Glossary {#sec:glossary}

Table: Terms used in this manual {#tbl:glossary widths=24,76}

| Term | Meaning |
|---|---|
| after | The score after θ and β: `β × max(max(raw − θ, 0), floor)`. The big number on a card |
| audit re-run | Running a stored result again to see if the model answers the same twice (validators) |
| BGR | The colour order of OpenCV images: blue, green, red. Models usually want RGB |
| Baseline | A stock model added by the teacher for comparison; it shows the chip **Baseline** |
| board | The leaderboard of a challenge |
| card | One eval of one model on the board; colours show the result |
| card colours | Green counted, gold best in that eval, red own fault, grey not counted |
| challenge | One competition (like an SN44 element) |
| challenge-bot | The normal Gogs account the hub uses to read repositories. Add it as a Read collaborator to a private repository |
| class id | The number of a class in the challenge's list, starting at 0. Your miner must output it |
| class mapping | Translating the class numbers of your model into the challenge's class ids (@sec:classmap) |
| commit | Choosing a Gogs commit (SHA) as the active model. The hub fetches, checks and test-starts it |
| conf | The confidence of a box, 0 to 1 |
| entrant | Who competes: one student (individual mode) or one group (group mode) |
| eval | One test round: the same live images for every active model |
| final eval | One run on the hidden final pool after the end |
| first-seen | The time the hub first saw a model in a repository; it decides who is the original |
| flag | A recorded worry with evidence that a validator raises for the teacher |
| FN, FP, TP | False negative (a miss), false positive (a false alarm), true positive (a hit) |
| FPPI | False positives per image |
| Gogs | The school's git server |
| ground truth (GT) | The teacher's correct boxes |
| group, leader | Group mode: the team, and the one member who commits |
| hub PC | The computer that runs the hub |
| image library | The teacher's **Images** tab |
| IoU | Intersection over union: the overlap of two boxes, 0 to 1 |
| latency, latency dot | Time per image; the corner dot of a card shows the speed result |
| load test | The start-up test of a commit: your miner starts and answers up to 2 sample images |
| local check | `local_check`: the offline score of your miner on the sample set |
| mAP | Mean average precision: one pillar of the score |
| miner | Your `miner.py` plus your `.onnx` model; the SN44 / TurboVision contract |
| NMS | Non-maximum suppression: removing overlapping boxes of the same class |
| official, provisional | The window score once the minimum evals are reached; the mean so far before |
| ONNX | A model file format that `onnxruntime` can run |
| pillar | One part of the raw score (mAP, FP) |
| pool | Where an image is used: **Sample** (public), **Live** (evals), **Final** (hidden) |
| preflight, Check repo | A sandbox run on the sample images that is never counted |
| raw | The weighted sum of the pillars, before θ |
| sandbox | The locked container where a miner runs |
| SHA | The long fingerprint of a git commit |
| SN44 | Bittensor subnet 44, TurboVision: the public competition this hub copies |
| streak | The count of slow evals in a row for the same files |
| θ (theta) | The bar that raw must clear. After θ is zero below it |
| tie-break | The rule that puts a copy behind its original |
| TV link | A read-only board link for the classroom screen |
| validator | A senior who audits and mentors; does not compete |
| window score | The mean of the last K counted evals |
