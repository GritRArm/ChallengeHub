# Student guide

## 1. Sign up

1. Open the hub's address and choose **Sign up**. Fill in your name, a nickname, your year and class, and your
   Gogs address (for example `http://192.168.45.220:3000/minsu`).
2. **Prove the Gogs account is yours.** The hub shows a code such as `CHUB-7KQ2-M9XA`.
   - In Gogs, make a repository named **tv-verify**.
   - Add a file named **`.verify`** with only the code inside, then commit and push.
   - Press **Check** on the hub.
3. Wait for the teacher's approval.

## 2. Your repository

Make the repository named on the challenge page (for example `tv-fruit-2026`). At the top of it put:

| File | What |
|---|---|
| `miner.py` | your code: `class Miner` with `predict_batch` — **all code in this one file** |
| `model.onnx` | your model, exported to ONNX (weights inside the file) |

You may also add `README.md`, `*.json`, `*.yaml`, `*.txt`. Do not add `.pt` files, other `.py` files or Git LFS.
Start from `student_kit/miner.py` — it already works with YOLO11 and YOLO26 ONNX exports.

**If the challenge is private:** in Gogs › your repo › Settings › Collaborators, add **challenge-bot** with
**Read** access. Without this the hub cannot see your work.

## 3. Check, then commit

1. **Check repo** runs your model in the real sandbox on the public sample images. It shows your boxes, the
   log and any problem. It is not counted. Use it often.
2. On your own PC: download the **sample set** and run `python local_check.py --sample <file>.zip`. It
   gives the same score the board would give on those images.
3. **Commit** picks a commit from your repo and makes it your active model. You can commit a few times a day
   (the limit is shown). If a commit is rejected, the reason is shown in your history.

## 4. Evals and your score

- Every few minutes an **eval** scores every active model on the same random images.
- **My evals** shows each eval: your score, rank, mAP, false alarms, speed, and every image with your boxes.
  Green = hit, red = false alarm, orange = missed, dashed = the correct box. On the **Board**, click one of
  your cards to open that eval (and other students' cards too, if your teacher allows it).
- Your **board score** is the average of your recent evals. You need a minimum number of evals to be ranked.
- **Too slow** three times in a row excludes that model until you commit a faster one.
- **Copying** another student's model does not help. The copy is placed under the original.
- If you joined late, **My evals** tells you how many evals are left and how many more you need to be ranked.
- At the end, one **final eval** on hidden images decides the ranking. After the teacher finalizes, **My evals**
  shows a "Final eval" card with your score (the final images only if your teacher reveals them).

- **The board:** move the mouse wheel over the cards (or drag them) to see older evals; click a card to open
  that eval with its images.

## 5. Chat

The **Chat** tab is a full page: channels on the left, messages in the middle. Press Enter to send and
Shift+Enter for a new line. Add photos (paste, drop or the clip button), react with any emoji, reply, and
@mention someone. **Ctrl+K** searches messages. You can edit your own message for 15 minutes or delete it.

## 6. Groups (group challenges)

The teacher makes groups, or you propose one (if allowed) and your teammates accept. Only the **leader** can
commit. The leader links the group's Gogs **organization** with the same `.verify` code steps, and can set the
group picture on **My group**.
