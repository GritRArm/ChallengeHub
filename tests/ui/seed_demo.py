"""Real-backend demo for UI tests: the hub runs on a free port with a temp data dir and realistic seeded data.

No Docker and no Gogs: the sandbox is replaced by a fake that scores deterministic synthetic predictions
(same approach as tests/api/test_eval_cycle.py) and Gogs by `FakeGogs` (repos, branches, `.verify` file).

    with start_demo() as demo:          # seeded: teacher + 12 students, challenge "fruit-2026" with 16 evals
        demo.url                        # http://127.0.0.1:<port>
        demo.run_eval()                 # advance the fake clock one slot and finish one more eval
    with start_demo(seed=False) as demo:   # empty hub: demo.setup_code is the one-time first-teacher code

Run `python tests/ui/seed_demo.py` to keep a seeded hub running for manual looking (prints the URL).
"""
from __future__ import annotations

import contextlib
import json
import random
import shutil
import socket
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import uvicorn
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from hub import app_state, board, challenges, clock, commits, config, db, fetch, gogs, jobs, scheduler, security  # noqa: E402
from hub.app import create_app  # noqa: E402
from hub.sandbox import driver  # noqa: E402

SCENES = json.loads((ROOT / "web/src/lib/api/scenes.json").read_text())
CLASSES = SCENES["classes"]
W, H = SCENES["w"], SCENES["h"]
TEACHER = ("teacher1", "Correct-Horse-9")
STUDENTS = [  # nickname, quality (0..1), false-alarm rate, latency ms, start eval (1 = from the first slot)
    ("Aiko", 0.93, 0.05, 80, 1), ("Lucas", 0.9, 0.08, 95, 1), ("Minsu", 0.86, 0.1, 110, 1), ("Priya", 0.8, 0.12, 90, 1),
    ("Omar", 0.74, 0.18, 130, 1), ("Sofia", 0.7, 0.2, 100, 1), ("Kenji", 0.62, 0.25, 160, 1), ("Elena", 0.55, 0.3, 120, 1),
    ("Tariq2", 0.5, 0.3, 140, 1), ("Hana", 0.8, 0.1, 85, 8), ("Mateo", 0.7, 0.15, 105, 12), ("Yuna", 0.6, 0.2, 100, 15),
]
PASSWORD = "Good-Pass-123"


class FakeEngine:
    pass


class FakeGogs:
    """Just enough of hub.gogs.GogsClient for linking, repo status and the verify file."""

    def __init__(self):
        self.files: dict[tuple[str, str, str], bytes] = {}
        self.branches: dict[str, list[gogs.Branch]] = {}
        self.private = True

    def resolve_owner(self, name):
        kind = "org" if name.startswith("team-") else "user"
        return gogs.Owner(kind, 1000 + sum(map(ord, name)), name)

    def _info(self, owner, repo):
        return gogs.RepoInfo(id=2000 + sum(map(ord, owner)), name=repo, owner_id=1000 + sum(map(ord, owner)), owner_name=owner,
                             private=self.private, empty=False, fork=False, parent=None, mirror=False,
                             default_branch="main", size=10, can_pull=True, can_push=True, can_admin=False)

    def get_repo(self, owner, repo):
        if (owner, repo, ".verify") not in self.files and not self.branches.get(owner):
            pass
        return self._info(owner, repo)

    def heads(self, owner, repo, info=None):
        return self.branches.get(owner) or [gogs.Branch("main", "a" * 40, "Initial model")]

    def get_raw(self, owner, repo, ref, path, max_bytes=65536):
        try:
            return self.files[(owner, repo, path)]
        except KeyError:
            raise gogs.NotFound("no file")

    def list_dir(self, *a, **k):
        return []

    def whoami(self):
        return gogs.GogsUser(id=1, name="challenge-bot")


@dataclass
class Demo:
    url: str
    cfg: config.Config
    fake_clock: clock.FakeClock
    gogs: FakeGogs
    fetch: FakeFetch | None = None
    setup_code: str = ""
    cid: int = 0
    entrants: dict = field(default_factory=dict)       # nickname -> {"uid", "eid", "client", "username"}
    server: uvicorn.Server | None = None
    _beh: dict = field(default_factory=dict)

    # -------------------------------------------------------------------------------- http clients
    def client(self) -> httpx.Client:
        return httpx.Client(base_url=self.url, headers={"X-CHUB": "1"}, timeout=20)

    def login(self, username: str, password: str = PASSWORD) -> httpx.Client:
        c = self.client()
        r = c.post("/api/login", json={"username": username, "password": password})
        assert r.status_code == 200, r.text
        return c

    @property
    def teacher(self) -> httpx.Client:
        if not hasattr(self, "_teacher"):
            self._teacher = self.login(*TEACHER)
        return self._teacher

    # -------------------------------------------------------------------------------- time and evals
    def drain(self) -> None:
        for _ in range(500):
            j = jobs.lease(("eval", "check", "quick", "default"), "demo")
            if j is None:
                return
            jobs.run_one(j)

    def run_eval(self, slots: int = 1) -> None:
        """Move the fake clock to the next slot, open it and finish it (board snapshot rebuilt)."""
        for _ in range(slots):
            self.fake_clock.advance(15 * 60)
            scheduler.tick()
            self.drain()
            board.build(self.cid)

    def stop(self) -> None:
        if self.server:
            self.server.should_exit = True
        clock.reset()


class FakeFetch:
    """Replaces hub.fetch.fetch_snapshot: no Gogs, no git. `fail[sha] = code` makes that commit fail like a real
    transport/ownership error (fetch.FetchError); every other sha yields a valid snapshot that behaves like a decent model."""

    def __init__(self, gg: FakeGogs):
        self.fail: dict[str, str] = {}
        self.gogs = gg

    def __call__(self, client, owner, repo, sha, *, snapshots_dir, commit_id, **kw):
        if sha in self.fail:
            raise fetch.FetchError(self.fail[sha])
        d = Path(snapshots_dir) / str(commit_id)
        d.mkdir(parents=True, exist_ok=True)
        (d / "miner.py").write_text("# fake miner")
        (d / "behaviour.json").write_text(json.dumps({"name": f"new-{sha[:4]}", "q": 0.88, "fp": 0.08, "ms": 90}))
        msg = next((b.message for b in self.gogs.branches.get(owner, []) if b.sha == sha), "")
        res = fetch.SnapshotResult(ok=True, files=[{"path": "miner.py", "size": 12, "sha256": "0" * 64}], model_hash="mh-" + sha[:8],
                                   content_hash="ch-" + sha[:8], snapshot_dir=d, commit_sha=sha)
        res.message = msg
        return res


def _free_port(host: str = "127.0.0.1") -> int:
    with socket.socket() as s:
        s.bind((host, 0))
        return s.getsockname()[1]


def _fake_run_snapshot(engine, snapshot_dir, images, limits, *, run_label, n_keypoints=0, on_image=None):
    beh = json.loads((Path(snapshot_dir) / "behaviour.json").read_text())
    rnd = random.Random(f"{beh['name']}:{beh.get('tick', 0)}:{run_label}")
    outs = []
    for i, im in enumerate(images):
        boxes = []
        lv = db.scalar("SELECT max(version) FROM labels WHERE image_id=?", (int(im.ref),))
        for b in json.loads(db.scalar("SELECT boxes FROM labels WHERE image_id=? AND version=?", (int(im.ref), lv)) or "[]"):
            if rnd.random() < beh["q"]:
                x1, y1, x2, y2 = b["x1"] * W, b["y1"] * H, b["x2"] * W, b["y2"] * H
                j = (1 - beh["q"]) * 0.12 + 0.02
                boxes.append({"x1": x1 + rnd.uniform(-j, j) * (x2 - x1), "y1": y1 + rnd.uniform(-j, j) * (y2 - y1),
                              "x2": x2 + rnd.uniform(-j, j) * (x2 - x1), "y2": y2 + rnd.uniform(-j, j) * (y2 - y1),
                              "cls_id": CLASSES.index(b["k"]), "conf": round(rnd.uniform(0.5, 0.97), 3)})
        if rnd.random() < beh["fp"]:
            x, y = rnd.uniform(0, W - 100), rnd.uniform(0, H - 100)
            boxes.append({"x1": x, "y1": y, "x2": x + rnd.uniform(40, 100), "y2": y + rnd.uniform(40, 100),
                          "cls_id": rnd.randrange(len(CLASSES)), "conf": round(rnd.uniform(0.3, 0.6), 3)})
        outs.append(driver.ImageOut(ref=im.ref, frame={"frame_id": 0, "boxes": boxes},
                                    ms=beh["ms"] * rnd.uniform(0.85, 1.2), error=None))
    return driver.RunResult(outcome="ok", category=None, message="", failed_index=None, images=outs, init_ms=700.0,
                            echo_ms=0.4, log_tail=f"miner {beh['name']} ready\nwarm-up done\n", peak_mem_mb=180)


def _seed_images(demo: Demo, teacher_id: int) -> None:
    blobs = app_state.blobs()
    from io import BytesIO
    n = 0
    for split, picks in (("live", range(12)), ("sample", range(4)), ("final", range(4, 8))):
        for k in picks:
            sc = SCENES["scenes"][k]
            img = Image.open(ROOT / "web/public/mock" / sc["file"]).convert("RGB")
            boxes = [[b[0], b[1], b[2], b[3], b[4]] for b in sc["boxes"]]
            if split != "live":                                    # mirrored copies give different images
                img = img.transpose(Image.FLIP_LEFT_RIGHT)
                boxes = [[W - b[2], b[1], W - b[0], b[3], b[4]] for b in boxes]
            buf = BytesIO()
            img.save(buf, "JPEG", quality=85)
            sha = blobs.put_bytes(buf.getvalue())
            iid = db.insert("INSERT INTO images(sha, orig_sha, w, h, bytes, source, status, created_at) VALUES(?,?,?,?,?,?,?,?)",
                            (sha, sha, W, H, len(buf.getvalue()), "teacher", "accepted", clock.iso()))
            lab = [{"k": CLASSES[b[4]], "x1": b[0] / W, "y1": b[1] / H, "x2": b[2] / W, "y2": b[3] / H} for b in boxes]
            db.insert("INSERT INTO labels(image_id, version, boxes, status, author_id, created_at) VALUES(?,?,?,?,?,?)",
                      (iid, 1, json.dumps(lab), "reviewed", teacher_id, clock.iso()))
            db.insert("INSERT INTO challenge_images(challenge_id, image_id, split, added_at) VALUES(?,?,?,?)",
                      (demo.cid, iid, split, clock.iso()))
            n += 1


def _seed(demo: Demo) -> None:
    t = demo.teacher
    t.post("/api/classes", json={"cohort": 2026, "name": "10A"})
    t.post("/api/classes", json={"cohort": 2026, "name": "10B"})
    teacher_row = db.one("SELECT * FROM users WHERE username=?", (TEACHER[0],))
    ch = t.post("/api/challenges", json={"slug": "fruit-2026", "title": "Fruit Detect 2026"}).json()["challenge"]
    r = t.patch("/api/challenges/fruit-2026", json={
        "row_version": ch["row_version"], "classes": CLASSES, "end_at": "2026-12-12T18:00:00Z",
        "spec_md": "# Fruit Detect 2026\n\nDetect **apples, bananas and oranges** on a table.\n\n- Push `miner.py` and `model.onnx`.\n- Evals run every 15 minutes.\n- Your score is the mean of your last evals.",
        "settings": {"n_images": 8, "interval_min": 15, "min_evals": 8, "window_k": 8, "latency_ms": 150.0, "theta": 40.0,
                     "commits_per_day": 5, "group_proposals": True}})
    assert r.status_code == 200, r.text
    demo.cid = challenges.by_slug("fruit-2026")["id"]
    _seed_images(demo, teacher_row["id"])
    sandbox_ok = True
    db.set_setting("sandbox_ok", sandbox_ok)
    # validator
    v = demo.client()
    v.post("/api/signup", json={"username": "tariq", "password": PASSWORD, "name": "Tariq Aziz", "nickname": "Tariq",
                                "role": "validator", "gogs_url": "http://gogs.lan:3000/tariq"})
    t.post(f"/api/users/{db.scalar('SELECT id FROM users WHERE username=?', ('tariq',))}/approve", json={})
    # students
    for nick, q, fp, ms, start in STUDENTS:
        c = demo.client()
        un = nick.lower()
        r = c.post("/api/signup", json={"username": un, "password": PASSWORD, "name": f"{nick} Student", "nickname": nick,
                                        "role": "student", "gogs_url": f"http://gogs.lan:3000/{un}"})
        assert r.status_code == 201, r.text
        uid = r.json()["user"]["id"]
        t.post(f"/api/users/{uid}/approve", json={})
        db.run("UPDATE users SET gogs_state='verified', gogs_uid=?, gogs_user=? WHERE id=?", (1000 + sum(map(ord, un)), un, uid))
        demo.entrants[nick] = {"uid": uid, "username": un, "q": q, "fp": fp, "ms": ms, "start": start}
    db.run("UPDATE challenges SET state='open', start_at=? WHERE id=?", (clock.iso(), demo.cid))
    for nick, info in demo.entrants.items():
        if info["start"] == 1:
            _enroll(demo, nick)
    # a pending signup waiting for the teacher
    c = demo.client()
    c.post("/api/signup", json={"username": "rina", "password": PASSWORD, "name": "Rina Kato", "nickname": "Rina",
                                "role": "student", "gogs_url": "http://gogs.lan:3000/rina"})
    # history of evals; late joiners enrol when their slot comes
    for k in range(1, 17):
        for nick, info in demo.entrants.items():
            if info["start"] == k and "eid" not in info:
                _enroll(demo, nick)
        demo.run_eval()
    # chat, comments (sessions made hours ago on the fake clock have idled out: sign in again)
    demo.__dict__.pop("_teacher", None)
    t = demo.teacher
    s = {n: demo.login(i["username"]) for n, i in list(demo.entrants.items())[:4]}
    chans = {c["kind"]: c["id"] for c in t.get("/api/channels").json()["channels"]}       # creates the global channels
    t.post(f"/api/channels/{chans['announcements']}/messages", json={"body": "Welcome to **Fruit Detect 2026**. Evals run every 15 minutes."})
    s["Minsu"].post(f"/api/channels/{chans['general']}/messages", json={"body": "Anyone up for a study group on mAP?"})
    v = demo.login("tariq")
    mid_e = demo.entrants["Minsu"]["eid"]
    v.post(f"/api/challenges/fruit-2026/comments", json={"entrant_id": mid_e, "body": "Nice recall on banana. Your small-object misses come from the 416px input: try 640."})
    gen = db.one("SELECT id FROM channels WHERE kind<>'announcements' ORDER BY id LIMIT 1")
    if gen:
        for who, text in (("Aiko", "my FP score dropped after the last commit, anyone else?"),
                          ("Lucas", "Raise the confidence threshold a bit, that fixed it for me."),
                          ("Minsu", "Thanks! Banana AP is my weak class.")):
            s[who].post(f"/api/channels/{gen['id']}/messages", json={"body": text})
    demo.fake_clock.advance(60)
    # commit history for Minsu: an older rejected one
    mid = demo.entrants["Minsu"]["eid"]
    db.insert("INSERT INTO commits(challenge_id, entrant_id, sha, state, reason_code, reason_detail, requested_at, source) VALUES(?,?,?,?,?,?,?,?)",
              (demo.cid, mid, "b" * 40, "rejected", "file_too_large", "model.onnx: 61 MB", clock.iso(clock.ts() - 3 * 3600), "gogs"))
    board.build(demo.cid)
    _seed_groups(demo)


def _seed_groups(demo: Demo) -> None:
    """A second challenge in group mode: two approved groups (Minsu is a plain member of Falcon) and one open proposal."""
    t = demo.teacher
    ch = t.post("/api/challenges", json={"slug": "signs-groups", "title": "Street Signs (groups)"}).json()["challenge"]
    r = t.patch("/api/challenges/signs-groups", json={"row_version": ch["row_version"], "mode": "group", "classes": CLASSES,
                                                        "end_at": "2026-12-12T18:00:00Z", "spec_md": "Find signs. Work in a group.",
                                                        "settings": {"group_min": 2, "group_max": 3, "group_proposals": True}})
    assert r.status_code == 200, r.text
    db.run("UPDATE challenges SET state='open', start_at=? WHERE slug='signs-groups'", (clock.iso(),))
    uid = lambda n: demo.entrants[n]["uid"]  # noqa: E731
    g1 = t.post("/api/challenges/signs-groups/groups", json={"name": "Falcon", "members": [uid("Aiko"), uid("Minsu"), uid("Lucas")], "leader": uid("Aiko")})
    assert g1.status_code == 201, g1.text
    g2 = t.post("/api/challenges/signs-groups/groups", json={"name": "Orca", "members": [uid("Priya"), uid("Omar")], "leader": uid("Priya")})
    assert g2.status_code == 201, g2.text
    h = demo.login("hana")
    h.post("/api/challenges/signs-groups/groups/propose", json={"name": "Pixel", "invites": [uid("Mateo")]})


def _enroll(demo: Demo, nick: str) -> None:
    info = demo.entrants[nick]
    c = demo.login(info["username"])
    r = c.post("/api/challenges/fruit-2026/join", json={})
    assert r.status_code == 201, r.text
    eid = r.json()["entrant"]["id"]
    import hashlib
    sha = hashlib.sha1(nick.encode()).hexdigest()
    cmt = db.insert("INSERT INTO commits(challenge_id, entrant_id, sha, state, requested_at, activated_at, model_hash, content_hash,"
                    " source, message) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (demo.cid, eid, sha, "active", clock.iso(), clock.iso(), f"m-{nick}", f"c-{nick}", "gogs", "Train longer, 640px"))
    db.run("UPDATE commits SET counted=1 WHERE id=?", (cmt,))
    snap = demo.cfg.path("snapshots", str(cmt))
    snap.mkdir(parents=True, exist_ok=True)
    (snap / "miner.py").write_text("# fake miner")
    (snap / "behaviour.json").write_text(json.dumps({"name": nick, "q": info["q"], "fp": info["fp"], "ms": info["ms"]}))
    db.run("UPDATE entrants SET repo_owner_id=?, repo_owner_name=? WHERE id=?", (1000 + sum(map(ord, info["username"])), info["username"], eid))
    info.update(eid=eid, client=c)
    demo.gogs.branches[info["username"]] = [gogs.Branch("main", sha, "Train longer, 640px"),
                                            gogs.Branch("tiny-model", "c" * 40, "Try yolo11n at 416px"),
                                            gogs.Branch("broken", "d" * 40, "Add augmentation")]


@contextlib.contextmanager
def start_demo(seed: bool = True, data_dir: Path | None = None, host: str = "127.0.0.1"):
    """`host`: the address the hub listens on AND the one in demo.url. Use a LAN IP (not 127.0.0.1) to get a plain-HTTP origin
    that browsers do not treat as a secure context (S-14), the way the school opens the hub."""
    tmp = None
    if data_dir is None:
        tmp = tempfile.mkdtemp(prefix="chub-ui-")
        data_dir = Path(tmp) / "data"
    fc = clock.FakeClock(time.time() - 17 * 15 * 60)         # history ends near "now"
    clock.use(fc)
    cfg = config.load(data_dir)
    app = create_app(cfg, start_background=False)
    port = _free_port(host)
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="warning"))
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    url = f"http://{host}:{port}"
    for _ in range(100):
        with contextlib.suppress(Exception):
            if httpx.get(url + "/api/health", timeout=1).status_code == 200:
                break
        time.sleep(0.1)
    else:
        raise RuntimeError("hub did not start")
    fg = FakeGogs()
    ff = FakeFetch(fg)
    cfg.gogs_base_url, cfg.gogs_bot_token = "http://gogs.lan:3000", "demo-token"
    demo = Demo(url=url, cfg=cfg, fake_clock=fc, gogs=fg, fetch=ff, server=server)
    orig = (driver.run_snapshot, commits.client, fetch.fetch_snapshot)
    driver.run_snapshot = _fake_run_snapshot
    commits.client = lambda: fg
    fetch.fetch_snapshot = ff
    app_state.set_engine(FakeEngine())
    try:
        sp = security.setup_code_path(cfg.data_dir)
        demo.setup_code = sp.read_text().strip().splitlines()[-1].strip() if sp.exists() else ""
        if seed:
            r = httpx.post(url + "/api/setup", headers={"X-CHUB": "1"},
                           json={"code": demo.setup_code, "username": TEACHER[0], "password": TEACHER[1], "name": "Ms Reyes",
                                 "nickname": "MsReyes"})
            assert r.status_code == 200, r.text
            _seed(demo)
            fc.set(time.time())
            demo.__dict__.pop("_teacher", None)                      # sessions made in the past have idled out
            for info in demo.entrants.values():
                info.pop("client", None)
        yield demo
    finally:
        driver.run_snapshot, commits.client, fetch.fetch_snapshot = orig
        demo.stop()
        th.join(timeout=5)
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    with start_demo() as d:
        print("hub:", d.url, " teacher:", TEACHER, " student: minsu /", PASSWORD, flush=True)
        while True:
            time.sleep(60)
