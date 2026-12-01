"""Build the demo hub: a realistic class with many cases, produced by the REAL hub code.

Everything goes through the normal modules (sign-up, approvals, GT import, pools, commits, scheduler, evals,
scoring, finals, groups, channel, flags…). Only the sandbox and Gogs are simulated (hub/demo/sim.py).
A fake clock runs an 8-hour school day in a few minutes, so the boards have a real history; then the clock
switches back to real time and the scheduler keeps running new evals live.

Cases you can find in the demo (see the DEMO-GUIDE printed at the end):
  fruit-2026     open, individual, public: strong/medium/weak models, a model that outputs nothing, a slow
                 model (latency streak → excluded), a crashing model, a copier (same model → "same as" chip),
                 a late joiner (not ranked yet), a banned student, a baseline, a teacher test entry, commit
                 improvements (dotted lines in the chart), a rejected commit (load test failed), flags, comments.
  team-vision    open, group mode, private: 4 groups, a pending student proposal, a group without a leader.
  starter-round  finalized, group mode: final ranking, revealed final images, per-member grade adjustments.
  night-league   paused, individual, eval hours (weekday 08:00–18:00).
  spring-2027    draft: not ready to open (no images yet) — open-check shows why.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import random
import secrets
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw

from .. import app_state, audit, avatars, challenges, channel, clock, commits, db, entrants, groups, integrity, jobs, library
from .. import runslots, scheduler, users
from ..gt import contrib, store as gt_store
from . import sim
from .scenes import CLASSES, scene

PASSWORD_TEACHER = "Teacher-Demo-2026"
PASSWORD_ALL = "Demo-Pass-2026"
HOURS = 8
MINER_PY = '''"""Demo miner (simulated). In a real challenge this file loads model.onnx with onnxruntime."""
from pathlib import Path


class Miner:
    def __init__(self, path_hf_repo: Path) -> None:
        self.path = path_hf_repo

    def predict_batch(self, batch_images, offset, n_keypoints):
        raise NotImplementedError("the demo simulator answers instead of this file")
'''

STUDENTS = [  # nickname, real name, cohort, class index, behaviour
    ("Aiko", "Aiko Tanaka", 2025, 0, dict(skill=0.93, lat=95, model="aiko-v3")),
    ("Lucas", "Lucas Martin", 2025, 0, dict(skill=0.90, lat=120, model="lucas-v2")),
    ("Minsu", "Minsu Park", 2025, 1, dict(skill=0.86, lat=110, model="minsu-v2")),
    ("Priya", "Priya Shah", 2025, 1, dict(skill=0.80, lat=105, model="priya-v1")),
    ("Omar", "Omar Haddad", 2025, 0, dict(skill=0.76, lat=140, model="omar-v1")),
    ("Sofia", "Sofia Rossi", 2026, 2, dict(skill=0.74, lat=90, model="sofia-v1")),
    ("Noah", "Noah Johnson", 2026, 2, dict(skill=0.70, lat=150, model="noah-v1")),
    ("Elena", "Elena Petrova", 2025, 1, dict(skill=0.66, lat=120, model="elena-v1")),
    ("Kenji", "Kenji Sato", 2026, 2, dict(skill=0.62, lat=100, model="kenji-v1")),
    ("Amara", "Amara Okafor", 2025, 0, dict(skill=0.55, lat=130, model="amara-v1")),
    ("Leo", "Leo Weber", 2026, 2, dict(skill=0.45, lat=115, model="leo-v1")),
    ("Mia", "Mia Larsen", 2025, 1, dict(skill=0.35, lat=125, model="mia-v1")),
    ("Ivan", "Ivan Novak", 2026, 2, dict(skill=0.0, lat=60, empty=True, model="ivan-empty")),      # outputs nothing
    ("Zoe", "Zoe Clark", 2025, 0, dict(skill=0.84, lat=245, jit=20, model="zoe-big")),             # too slow
    ("Ravi", "Ravi Kumar", 2026, 2, dict(skill=0.78, lat=130, crash_rate=0.35, model="ravi-v1")),  # crashes
    ("Tom", "Tom Becker", 2025, 1, dict(skill=0.93, lat=95, model="aiko-v3")),                     # copier of Aiko
    ("Yuna", "Yuna Choi", 2026, 2, dict(skill=0.82, lat=100, model="yuna-v1")),                    # late joiner
    ("Max", "Max Fischer", 2025, 0, dict(skill=0.72, lat=110, model="max-v1")),                    # banned later
    ("Chloe", "Chloe Dubois", 2026, 2, dict(skill=0.68, lat=120, model="chloe-v1")),
    ("Hugo", "Hugo Silva", 2026, 2, dict(skill=0.58, lat=135, model="hugo-v1")),
    ("Nora", "Nora Ali", 2025, 1, dict(skill=0.61, lat=118, model="nora-v1")),
    ("Felix", "Felix Wagner", 2026, 2, dict(skill=0.52, lat=128, model="felix-v1")),
    ("Lina", "Lina Haddad", 2025, 0, dict(skill=0.64, lat=112, model="lina-v1")),
    ("Ben", "Ben Cohen", 2026, 2, dict(skill=0.49, lat=122, model="ben-v1")),
]
VALIDATORS = [("Hana", "Hana Mori"), ("David", "David Brown"), ("Sara", "Sara Lind")]


def _hash(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def write_snapshot(snapshots_dir: Path, commit_id: str, behaviour: dict):
    """A demo snapshot: miner.py + model.onnx placeholder + behaviour.json (read by the simulator)."""
    blobs = app_state.blobs()
    snap = Path(snapshots_dir) / commit_id
    snap.mkdir(parents=True, exist_ok=True)
    model = behaviour.get("model", "model")
    contents = {"miner.py": MINER_PY.encode(), "model.onnx": f"demo-onnx:{model}".encode(),
                "behaviour.json": json.dumps(behaviour, sort_keys=True).encode(),
                "classes.json": json.dumps(CLASSES).encode()}
    files = []
    for name, data in contents.items():
        digest = blobs.put_bytes(data)
        if not (snap / name).exists():
            blobs.link_into(digest, snap / name)
        files.append({"path": name, "size": len(data), "sha256": digest})
    model_hash = _hash(_hash(f"demo-onnx:{model}"))
    content_hash = _hash(files[0]["sha256"] + "\n" + model_hash)
    return snap, files, model_hash, content_hash


def _avatar(seed: int) -> bytes:
    rng = random.Random(seed)
    im = Image.new("RGB", (256, 256), tuple(rng.randrange(40, 200) for _ in range(3)))
    d = ImageDraw.Draw(im)
    for _ in range(3):
        c = tuple(rng.randrange(60, 255) for _ in range(3))
        x, y, r = rng.randrange(256), rng.randrange(256), rng.randrange(40, 120)
        d.ellipse([x - r, y - r, x + r, y + r], fill=c)
    out = io.BytesIO()
    im.save(out, "PNG")
    return avatars.process(out.getvalue())


def _jpeg(img) -> bytes:
    out = io.BytesIO()
    img.save(out, "JPEG", quality=88)
    return out.getvalue()


class Demo:
    def __init__(self, cfg, log=print):
        self.cfg, self.log = cfg, log
        self.rng = random.Random(2026)
        self.scene_i = 0
        self.users: dict[str, dict] = {}
        self.ents: dict[tuple[str, str], int] = {}

    # ------------------------------------------------------------------------------------------ helpers
    def u(self, nick: str) -> dict:
        return users.by_username(nick.lower())

    def drain(self, limit: int = 2000) -> None:
        for _ in range(limit):
            j = jobs.lease(("eval", "check", "quick", "default"), "demo")
            if j is None:
                return
            jobs.run_one(j)

    def advance(self, seconds: float, step: float = 60) -> None:
        fc = clock._clock
        left = seconds
        while left > 0:
            dt = min(step, left)
            fc.advance(dt)
            left -= dt
            scheduler.tick()
            self.drain()

    def say(self, nick: str, channel_id: int, text: str, reply_to: int | None = None) -> int:
        user = users.get(self.teacher["id"]) if nick == "MsRivera" else self.u(nick)
        msg, _ = channel.post_message(user, channel_id, text, reply_to=reply_to)
        clock._clock.advance(12)                                    # flood limits are per 10 s
        return msg["id"]

    # ------------------------------------------------------------------------------------------ people
    def people(self) -> None:
        self.teacher = users.create_teacher(username="msrivera", password=PASSWORD_TEACHER, name="Ms Rivera",
                                            nickname="MsRivera")
        users.create_teacher(username="mrlopez", password=PASSWORD_TEACHER, name="Mr Lopez", nickname="MrLopez",
                             actor=self.teacher)
        db.set_setting("site_name", "Challenge Hub · DEMO")
        for cohort, name in ((2025, "2-A"), (2025, "2-B"), (2026, "1-A")):
            db.insert("INSERT INTO school_classes(cohort, name) VALUES(?,?)", (cohort, name))
        classes = [r["id"] for r in db.all("SELECT id FROM school_classes ORDER BY id")]
        for i, (nick, name, cohort, ci, _) in enumerate(STUDENTS):
            uobj = users.signup({"username": nick.lower(), "password": PASSWORD_ALL, "name": name, "nickname": nick,
                                 "cohort": cohort, "class_id": classes[ci], "role": "student",
                                 "gogs_url": f"http://192.168.45.220:3000/{nick.lower()}"})
            users.approve(self.teacher, uobj["id"])
            db.run("UPDATE users SET gogs_state='verified', gogs_uid=?, gogs_user=? WHERE id=?",
                   (500000 + uobj["id"], nick.lower(), uobj["id"]))
            if i % 3 != 2:
                users.set_avatar(self.teacher, uobj["id"], app_state.blobs().put_bytes(_avatar(i)))
        for i, (nick, name) in enumerate(VALIDATORS):
            uobj = users.signup({"username": nick.lower(), "password": PASSWORD_ALL, "name": name, "nickname": nick,
                                 "cohort": 2023, "role": "validator",
                                 "gogs_url": f"http://192.168.45.220:3000/{nick.lower()}"})
            users.approve(self.teacher, uobj["id"], role="validator")
            users.set_avatar(self.teacher, uobj["id"], app_state.blobs().put_bytes(_avatar(100 + i)))
        # sign-ups waiting / rejected / disabled
        for nick, name in (("Jonas", "Jonas Berg"), ("Ayla", "Ayla Demir"), ("Pedro", "Pedro Costa")):
            users.signup({"username": nick.lower(), "password": PASSWORD_ALL, "name": name, "nickname": nick,
                          "cohort": 2026, "class_id": classes[2], "role": "student",
                          "gogs_url": f"http://192.168.45.220:3000/{nick.lower()}"})
        db.run("UPDATE users SET gogs_state='verified', gogs_uid=599001, gogs_user='jonas' WHERE username='jonas'")
        r = users.signup({"username": "xx_gamer", "password": PASSWORD_ALL, "name": "x", "nickname": "Gamer99",
                          "role": "student", "gogs_url": "http://192.168.45.220:3000/gamer"})
        users.reject(self.teacher, r["id"], "Please use your real name and pick your class.")
        users.set_disabled(self.teacher, self.u("Mia")["id"], True)
        users.set_disabled(self.teacher, self.u("Mia")["id"], False)
        self.log(f"people: 2 teachers, {len(STUDENTS)} students, {len(VALIDATORS)} validators, 4 sign-ups waiting")

    # ------------------------------------------------------------------------------------------ images
    def images(self, n: int, *, review: bool = True) -> list[int]:
        ids = []
        for _ in range(n):
            img, boxes = scene(self.scene_i)
            self.scene_i += 1
            res = gt_store.ingest_image(app_state.blobs(), _jpeg(img), source="teacher", actor_id=self.teacher["id"],
                                        orig_name=f"fruit-{self.scene_i:03d}.jpg", tmp_dir=self.cfg.path("tmp"))
            iid = res.image_id
            w, h = res.w or 640, res.h or 480
            norm = [{"k": CLASSES[c], "x1": x1 / w, "y1": y1 / h, "x2": x2 / w, "y2": y2 / h}
                    for x1, y1, x2, y2, c in boxes]
            lab = gt_store.save_labels(iid, norm, actor=self.teacher, base_version=None)
            if review:
                gt_store.review_labels(iid, lab["version"], actor=self.teacher)
            ids.append(iid)
        return ids

    def gt_extra(self) -> None:
        self.images(6, review=False)                                         # labeled, waiting for review
        for k in range(8):                                                   # validator contributions
            img, _ = scene(5000 + k)
            v = self.u(VALIDATORS[k % 3][0])
            contrib.submit(app_state.blobs(), v, _jpeg(img), name=f"phone-{k}.jpg", consent=True,
                           note="Photo from the school canteen", batch_id=f"demo{k // 3}", tmp_dir=self.cfg.path("tmp"))
        self.log("images: labeled + 6 waiting for review + 8 validator contributions in the inbox")

    def library_demo(self) -> None:
        """Image library demo (D-49...): two folders of photos plus some unsorted, unlabeled ones."""
        raw = []
        for _ in range(10):                                                  # photos with no labels at all
            img, _b = scene(self.scene_i)
            self.scene_i += 1
            res = gt_store.ingest_image(app_state.blobs(), _jpeg(img), source="teacher", actor_id=self.teacher["id"],
                                        orig_name=f"IMG_{2040 + self.scene_i}.jpg", tmp_dir=self.cfg.path("tmp"))
            raw.append(res.image_id)
        fruit, kitchen = (library.create_folder(n, self.teacher)["folder_id"] for n in ("Fruit photos", "Kitchen set"))
        library.add_to_folder(fruit, raw[:4] + self.images(4), self.teacher)
        library.add_to_folder(kitchen, raw[4:6] + self.images(2, review=False), self.teacher)
        self.log("library: 2 folders (Fruit photos, Kitchen set) and 4 unsorted photos")

    # ------------------------------------------------------------------------------------------ challenges
    def challenge(self, slug: str, title: str, settings: dict, *, mode="individual", visibility="private",
                  end_in_h: float = 48, spec: str = "") -> dict:
        ch = challenges.create(self.teacher, slug=slug, title=title)
        ch, _ = challenges.update(self.teacher, ch["id"], {
            "classes": CLASSES, "mode": mode, "visibility": visibility, "spec_md": spec,
            "end_at": clock.iso(clock.ts() + end_in_h * 3600), "settings": settings}, row_version=ch["row_version"])
        return ch

    def pools(self, ch: dict, sample: int, live: int, final: int) -> None:
        for split, n in (("sample", sample), ("live", live), ("final", final)):
            if n:
                gt_store.assign_pool(ch["id"], self.images(n), split, self.teacher)

    def branches(self, eid: int, nick: str, beh: dict, extra: list[tuple[str, dict]] = ()) -> list[dict]:
        out = []
        for i, (name, b) in enumerate([("master", beh), *extra]):
            sha = _hash(f"{eid}:{name}:{b.get('model')}:{b.get('skill')}")[:40]
            out.append({"name": name, "sha": sha, "message": {"master": "Train 80 epochs, export imgsz 640",
                                                               "improved": "More epochs + better NMS threshold",
                                                               "broken": "Try new export"}.get(name, "update"),
                        "behaviour": {**b, "seed": int(_hash(str(b.get("model")))[:6], 16), "name": b.get("model")}})
        allb = db.get_setting("demo.branches", {})
        allb[str(eid)] = out
        db.set_setting("demo.branches", allb)
        return out

    def commit(self, nick: str, ch: dict, branch: int = 0) -> dict:
        user = self.u(nick)
        e = entrants.for_user(ch["id"], user["id"])
        br = db.get_setting("demo.branches", {})[str(e["id"])][branch]
        c = commits.request_commit(user, ch, br["sha"], f"demo-{br['sha'][:8]}")
        self.drain()
        return dict(db.one("SELECT * FROM commits WHERE id=?", (c["id"],)))

    def join(self, nick: str, ch: dict, beh: dict, extra=()) -> int:
        user = self.u(nick)
        e = entrants.join(user, ch)
        db.run("UPDATE entrants SET repo_id=? WHERE id=?", (700000 + e["id"], e["id"]))
        self.branches(e["id"], nick, beh, extra)
        return e["id"]

    # ------------------------------------------------------------------------------------------ scenario
    def run(self) -> None:
        t0 = clock.ts()
        self.people()
        ann = channel.announcements_channel_id()
        gen = channel.general_channel_id()
        channel.post_system_or_user(self.teacher, ann, "Welcome to the YOLO challenge hub! Read the challenge page "
                                    "first, then link your Gogs account. @students")
        # ---------------- fruit-2026: the main individual challenge
        fruit = self.challenge("fruit-2026", "Fruit Detect 2026", {
            "interval_min": 10, "n_images": 24, "window_k": 20, "min_evals": 8, "latency_ms": 200.0,
            "commits_per_day": 6, "theta": 40.0}, visibility="public", end_in_h=48,
            spec=("## Task\nDetect **apples**, **bananas** and **oranges** in photos of tables, bowls and market stalls.\n\n"
                 "## Classes (model output ids)\n- 0 apple\n- 1 banana (a whole bunch counts as one box)\n- 2 orange\n\n"
                 "## Labeling rules\n- one tight box around the visible part of each fruit\n"
                 "- skip fruit in pictures, on packaging or cut in pieces\n- partly hidden fruit counts if at least a quarter shows\n\n"
                 "## Scoring\nSN44 style: 0.6 × mAP50 + 0.4 × FP score, then minus θ = 40. Speed limit 200 ms per image (p95).\n"))
        self.pools(fruit, 8, 72, 36)
        self.gt_extra()
        self.library_demo()
        challenges.open_now(self.teacher, fruit["id"])
        fruit = challenges.get(fruit["id"])
        roster = [s for s in STUDENTS if s[0] not in ("Yuna", "Tom", "Chloe", "Hugo", "Nora", "Felix", "Lina", "Ben")]
        for nick, _, _, _, beh in roster:
            extra = [("improved", {**beh, "skill": min(0.97, beh["skill"] + 0.07), "model": beh["model"] + "-b"})]
            if nick == "Kenji":
                extra.append(("broken", {**beh, "init_error": True, "model": "kenji-broken"}))
            self.ents[("fruit", nick)] = self.join(nick, fruit, beh, extra)
        # baseline + teacher test entry (zip uploads through the real file rules + load test)
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("miner.py", MINER_PY)
            zf.writestr("model.onnx", b"demo-onnx:yolo11n-baseline")
            zf.writestr("behaviour.json", json.dumps({"skill": 0.6, "lat": 130, "model": "yolo11n-baseline",
                                                      "seed": 11, "name": "yolo11n"}))
            zf.writestr("classes.json", json.dumps(CLASSES))
        integrity.register_baseline(self.teacher, fruit, "yolo11n (stock)", z.getvalue())
        db.run("UPDATE users SET gogs_state='verified', gogs_uid=599999, gogs_user='msrivera' WHERE id=?",
               (self.teacher["id"],))
        self.teacher = users.get(self.teacher["id"])
        tent = entrants.add_test_entry(self.teacher, fruit)
        commits.teacher_upload(self.teacher, fruit, tent, z.getvalue(), "teacher's own test")
        # commits spread over the first hour
        for i, (nick, *_rest) in enumerate(roster):
            self.advance(90)
            self.commit(nick, fruit)
        self.say("Aiko", gen, "Hi all! Is the sample set the same kind of photos as the hidden ones?")
        self.say("MsRivera", gen, "Yes @Aiko — same camera and tables. The final pool is never shown before the end.")
        self.say("Kenji", gen, "My commit was rejected: 'Miner() raised an error' 😅")
        self.commit("Kenji", fruit, 2)                                     # rejected by the load test
        self.advance(70)
        self.say("Hana", gen, "@Kenji open Check repo — the log shows model.onnx is missing in your export.")
        self.advance(60 * 60)
        # ---------------- starter-round: group mode, will be finalized
        starter = self.challenge("starter-round", "Starter Round (groups)", {
            "interval_min": 15, "n_images": 12, "window_k": 8, "min_evals": 4, "group_min": 2, "group_max": 4,
            "final_formula": "blend", "blend_alpha": 0.5}, mode="group", end_in_h=3,
            spec="## Warm-up round for teams\nSame fruit as Fruit Detect: 0 apple, 1 banana, 2 orange.\n\n"
                 "Teams of 2–4. **Only the leader commits** — everyone can check the repo and see the evals.\n"
                 "Your grade = team score (half window, half final) + the teacher's per-member adjustment.\n")
        self.pools(starter, 4, 30, 14)
        teams = [("Apples", ["Aiko", "Omar", "Leo"]), ("Bananas", ["Lucas", "Elena", "Mia"]),
                 ("Kiwis", ["Minsu", "Sofia", "Ivan"]), ("Mangos", ["Priya", "Noah", "Kenji"])]
        team_ids = {}
        for name, members in teams:
            g = groups.create(self.teacher, starter, name, [self.u(m)["id"] for m in members], self.u(members[0])["id"])
            db.run("UPDATE groups SET org_state='verified', org_uid=?, org_name=? WHERE id=?",
                   (610000 + g["id"], f"{name.lower()}-team", g["id"]))
            e = db.one("SELECT id FROM entrants WHERE group_id=?", (g["id"],))
            db.run("UPDATE entrants SET repo_owner_id=?, repo_owner_name=?, repo_id=? WHERE id=?",
                   (610000 + g["id"], f"{name.lower()}-team", 710000 + g["id"], e["id"]))
            skill = {"Apples": 0.88, "Bananas": 0.8, "Kiwis": 0.7, "Mangos": 0.74}[name]
            self.branches(e["id"], name, {"skill": skill, "lat": 120, "model": f"team-{name}"})
            team_ids[name] = g["id"]
        challenges.open_now(self.teacher, starter["id"])
        starter = challenges.get(starter["id"])
        for name, members in teams:
            self.commit(members[0], starter)
            self.advance(30)
        # ---------------- night-league: paused, eval hours
        night = self.challenge("night-league", "Night League", {
            "interval_min": 20, "n_images": 16, "window_k": 10, "min_evals": 3,
            "eval_hours": {"enabled": True, "days": [0, 1, 2, 3, 4], "start": "08:00", "end": "18:00"}}, end_in_h=72,
            spec="## Night League\nEvals run on school days from 08:00 to 18:00 only, so you can train at home in the "
                 "evening and see the scores the next morning.\n\nClasses: 0 apple, 1 banana, 2 orange.\n")
        self.pools(night, 4, 24, 8)
        # ---------------- spring-2027: draft (not ready)
        self.challenge("spring-2027", "Spring 2027 (draft)", {"n_images": 40}, end_in_h=24 * 120)
        # ---------------- the day goes on
        self.advance(40 * 60)
        self.commit("Minsu", fruit, 1)                                     # improvement → dotted line on the chart
        self.say("Minsu", channel.challenge_channel_id(fruit["id"]), "Pushed a better NMS threshold, fingers crossed")
        self.advance(30 * 60)
        # copier joins with Aiko's exact model
        tom = self.join("Tom", fruit, STUDENTS[15][4])
        self.commit("Tom", fruit)
        self.advance(30 * 60)
        # group-mode challenge that stays open
        team = self.challenge("team-vision", "Team Vision Cup", {
            "interval_min": 15, "n_images": 16, "window_k": 12, "min_evals": 4, "group_min": 2, "group_max": 4,
            "group_proposals": True}, mode="group", visibility="private", end_in_h=30,
            spec="## Team Vision Cup\nPrivate round: no tie-break, repos may stay private (add **challenge-bot** "
                 "as a Read collaborator).\n\nPropose your own team (2–4) in **My group**; the teacher approves it. "
                 "The leader links the team's Gogs organization and commits.\n\nClasses: 0 apple, 1 banana, 2 orange.\n")
        self.pools(team, 4, 36, 16)
        tv_teams = [("Owls", ["Chloe", "Hugo", "Nora"]), ("Foxes", ["Felix", "Lina", "Ben"]),
                    ("Hawks", ["Yuna", "Max", "Zoe"]), ("Otters", ["Ravi", "Amara"])]
        for name, members in tv_teams:
            g = groups.create(self.teacher, team, name, [self.u(m)["id"] for m in members], self.u(members[0])["id"])
            db.run("UPDATE groups SET org_state='verified', org_uid=?, org_name=? WHERE id=?",
                   (620000 + g["id"], f"{name.lower()}-org", g["id"]))
            e = db.one("SELECT id FROM entrants WHERE group_id=?", (g["id"],))
            db.run("UPDATE entrants SET repo_owner_id=?, repo_owner_name=?, repo_id=? WHERE id=?",
                   (620000 + g["id"], f"{name.lower()}-org", 720000 + g["id"], e["id"]))
            self.branches(e["id"], name, {"skill": {"Owls": 0.84, "Foxes": 0.71, "Hawks": 0.78, "Otters": 0.6}[name],
                                          "lat": 125, "model": f"tv-{name}"})
        challenges.open_now(self.teacher, team["id"])
        team = challenges.get(team["id"])
        for name, members in tv_teams[:3]:
            self.commit(members[0], team)
        otters = db.one("SELECT id FROM groups WHERE name='Otters' AND challenge_id=?", (team["id"],))
        groups.remove_member(self.teacher, otters["id"], self.u("Ravi")["id"], reason="moved to another class")
        # a pending student proposal (accepted invite → waits for the teacher)
        props = [("Aiko", "Pandas", ["Leo"])]
        for leader, gname, inv in props:
            g = groups.propose(self.u(leader), team, gname, [self.u(x)["id"] for x in inv])
            for x in inv:
                groups.respond_invite(self.u(x), g["id"], True)
        self.say("MsRivera", channel.challenge_channel_id(team["id"]),
                 "Team Vision Cup is open. Leaders: link your organization repo, then commit. @students")
        # Yuna joins fruit-2026 late
        self.advance(20 * 60)
        self.join("Yuna", fruit, STUDENTS[16][4])
        self.commit("Yuna", fruit)
        # settings change + announcement through the composer path
        fr = challenges.get(fruit["id"])
        challenges.update(self.teacher, fruit["id"], {"settings": {"n_images": 24, "latency_ms": 200.0,
                                                                   "drop_zeros": 2}}, row_version=fr["row_version"])
        items = audit.unannounced_settings(fruit["id"])
        channel.post_system_or_user(self.teacher, ann, "Fruit Detect 2026: latency limit stays 200 ms; up to 2 zero "
                                    "scores are dropped from your window. @students")
        audit.mark_announced([i["id"] for i in items])
        # validators at work
        hana, david = self.u("Hana"), self.u("David")
        integrity.raise_flag(hana, fr, tom, "copy", "Tom's outputs are identical to Aiko's on 8 of 8 recent evals "
                             "and the model file hash matches.")
        f2 = integrity.raise_flag(david, fr, self.ents[("fruit", "Ravi")], "suspicious_code",
                                  "miner.py catches every exception and returns empty boxes — please check.")
        integrity.resolve_flag(self.teacher, f2, "Talked to Ravi — it's fine, he will fix the crash instead.", True)
        integrity.add_comment(hana, fr, self.ents[("fruit", "Zoe")], "Your model is very accurate but too slow for "
                              "2 cores. Try a smaller model (n instead of m) or imgsz 512.")
        integrity.add_comment(david, fr, self.ents[("fruit", "Mia")], "Many false alarms on the wooden table — add "
                              "negative images of empty tables to training.")
        self.advance(60 * 60)
        # ban Max in fruit-2026 for sharing his account
        entrants.set_status(self.teacher, self.ents[("fruit", "Max")], "banned", "Shared his account with another team.")
        self.say("Sofia", channel.challenge_channel_id(fruit["id"]), "Eval just finished — banana is hard on the "
                 "checkered cloth 🍌")
        self.say("Omar", channel.challenge_channel_id(fruit["id"]), "@Sofia same, my banana AP dropped to 60")
        # pause night-league after opening (opens with real images, then paused)
        challenges.open_now(self.teacher, night["id"])
        for nick in ("Priya", "Noah", "Elena", "Kenji"):
            self.join(nick, challenges.get(night["id"]), {"skill": 0.7, "lat": 110, "model": f"night-{nick}"})
            self.commit(nick, challenges.get(night["id"]))
        self.advance(50 * 60)
        challenges.pause(self.teacher, night["id"])
        # run until the starter round ends and its final eval is done, then finalize with adjustments
        remaining = HOURS * 3600 - (clock.ts() - t0)
        self.advance(max(0, remaining - 40 * 60))
        hugo = self.join("Hugo", fruit, {"skill": 0.77, "lat": 115, "model": "hugo-v1"})   # joins 40 min before now
        self.commit("Hugo", fruit)
        st = challenges.get(starter["id"])
        if st["state"] == "final_review":
            for name, members in teams:
                db.run("INSERT INTO adjustments(challenge_id, group_id, user_id, points, note, actor_id, at) VALUES(?,?,?,?,?,?,?)",
                       (starter["id"], team_ids[name], self.u(members[-1])["id"], -5.0 if name == "Kiwis" else 3.0,
                        "Did most of the labeling" if name != "Kiwis" else "Missed two team meetings",
                        self.teacher["id"], clock.iso()))
            challenges.transition(starter["id"], "finalized", actor=self.teacher, extra={"finalized_at": clock.iso()})
            ids = [i for r in db.all("SELECT images FROM evals WHERE challenge_id=? AND kind='final'", (starter["id"],))
                   for i in json.loads(r["images"])]
            gt_store.reveal(ids)
            db.set_setting(f"code_public:{starter['id']}", True)
        self.advance(30 * 60)
        self.log("timeline done")


def choose_passwords(fixed: bool, keep: tuple[str, str] | None) -> tuple[str, str]:
    """(teacher, everyone else): kept from the previous build, the fixed test ones, or new random ones (the demo
    may be reachable from other computers, so never a well-known password by default)."""
    if keep:
        return keep
    if fixed:
        return "Teacher-Demo-2026", "Demo-Pass-2026"
    return "Teach-" + secrets.token_hex(4), "Demo-" + secrets.token_hex(4)


def read_kept_passwords(accounts_text: str) -> tuple[str, str] | None:
    """The passwords written in an old DEMO-ACCOUNTS.txt, so `demo --rebuild` keeps people's sign-ins working."""
    import re
    mt = re.search(r"msrivera / (\S+)", accounts_text)
    ma = re.search(r"Validators:.*?/ (\S+)", accounts_text)
    return (mt.group(1), ma.group(1)) if mt and ma else None


def build(cfg, log=print, fixed_passwords: bool = False, passwords: tuple[str, str] | None = None) -> dict:
    """Create a fresh demo in cfg.data_dir (which must be empty of a database).
    Passwords are random per build (the demo may be reachable from other computers) unless fixed_passwords."""
    global PASSWORD_TEACHER, PASSWORD_ALL
    PASSWORD_TEACHER, PASSWORD_ALL = choose_passwords(fixed_passwords, passwords)
    if cfg.db_path.exists():
        raise SystemExit(f"{cfg.db_path} already exists — use a new --data folder or --rebuild")
    real_now = clock.ts()
    fc = clock.FakeClock(real_now - HOURS * 3600)
    clock.use(fc)
    try:
        db.init(cfg.db_path)
        app_state.init(cfg)
        runslots.init(None)
        sim.install()
        d = Demo(cfg, log)
        d.run()
    finally:
        clock.reset()
    from .. import board
    for ch in db.all("SELECT id FROM challenges"):
        board.build(ch["id"])
    token = None
    fr = challenges.by_slug("fruit-2026")
    token = secrets.token_urlsafe(24)
    db.run("UPDATE challenges SET tv_token_hash=? WHERE id=?", (hashlib.sha256(token.encode()).hexdigest(), fr["id"]))
    info = {"teacher": ("msrivera", PASSWORD_TEACHER), "password_all": PASSWORD_ALL,
            "tv": f"/tv/fruit-2026?k={token}"}
    acc = cfg.data_dir / "DEMO-ACCOUNTS.txt"
    acc.write_text(guide(info), encoding="utf-8")
    try:
        os.chmod(acc, 0o600)                 # only the owner may read the passwords
    except OSError:
        pass
    return info


def guide(info: dict) -> str:
    tpw, apw = info["teacher"][1], info["password_all"]
    return f"""CHALLENGE HUB DEMO — accounts and what to look at
===============================================
Teacher:      msrivera / {tpw}      (second teacher: mrlopez, same password)
Validators:   hana, david, sara / {apw}
Students:     aiko, lucas, minsu, priya, omar, sofia, noah, elena, kenji, amara, leo, mia, ivan, zoe, ravi,
              tom, yuna, max, chloe, hugo, nora, felix, lina, ben / {apw}
Waiting:      jonas, ayla, pedro (sign-ups to approve; jonas already verified Gogs), xx_gamer (rejected)
TV board:     {info['tv']}

Fruit Detect 2026 (open, individual, public)
  aiko / lucas / minsu      strong models; minsu committed an improvement (dotted line in the Chart tab)
  ivan                      outputs nothing → raw 40 = θ → 0 points
  zoe                       accurate but too slow → latency dots 1, 2, 3 → excluded
  ravi                      sometimes crashes → red cards with "crash at image k"
  kenji                     one commit rejected by the load test (see his commit history), then fixed
  tom                       copied aiko's model → grey "same as #…" chip (first-seen rule), flag by validator hana
  yuna                      joined late → "not ranked yet" below the grey line
  max                       banned (teacher view only)
  baseline + teacher test entry visible to the teacher only
Team Vision Cup (open, group mode, private)     Owls/Foxes/Hawks committed; Otters lost their leader;
                                                 "Pandas" is a student proposal waiting for approval
Starter Round (finalized, group mode)           final ranking (blend), revealed final images, per-member
                                                 adjustments in the results CSV, code made public
Night League (paused, eval hours 08–18 weekdays)
Spring 2027 (draft)                             open-check lists what is missing
Data: 6 images waiting for review, 8 validator photos in the inbox.
Chat: #announcements, #general, per-challenge and per-group channels with mentions and reactions.
"""
