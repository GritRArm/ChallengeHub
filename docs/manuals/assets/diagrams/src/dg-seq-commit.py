"""Commit: choose a Gogs commit, fetch, checks, load test, active (hub/commits.py, hub/fetch.py)."""
from chubdg import Seq

s = Seq("dg-seq-commit", [("st", "Student\n(browser)"), ("hub", "Hub web app"), ("w", "Job worker"),
                          ("gogs", "Gogs"), ("sb", "Sandbox")], width=7.6, lane_ratio=[1, 1.1, 1, 1, 1])
s.msg("st", "hub", "Check repo: show branches and\nlatest commits")
s.msg("hub", "gogs", "Branch heads, visibility\n(challenge-bot token)")
s.msg("hub", "st", "Pick a commit (SHA)", kind="ret")
s.msg("st", "hub", "Commit this SHA", accent=True)
s.note("st", "gogs", "Rules checked at once: student or leader, enrolled, Gogs verified, challenge open, SHA not already active,\ndaily limit (default 3), 60 s wait after a failure, Gogs reachable. Double clicks make one commit.")
s.note("st", "w", "Commit row = requested; one job is queued. The page answers at once.")
s.msg("hub", "st", "Status: requested (the page polls the job)", kind="ret")
s.frame_start("Job worker: every step has its own message when it fails; a failure is not counted")
s.msg("w", "gogs", "fetching: git fetch of this SHA;\nowner and repo ids checked before and after")
s.msg("gogs", "w", "Files of that commit", kind="ret")
s.note("hub", "sb", "checking: file rules (miner.py at most 256 KB, at least one .onnx, size cap, no other code or odd names)\nand hashes. Text is only parsed, .onnx is only hashed: nothing is imported or loaded.")
s.msg("w", "sb", "load test: start the miner, init,\nrun up to 2 sample images", accent=True)
s.msg("sb", "w", "ok, or a category", kind="ret")
s.frame_end()
s.note("hub", "sb", "active: the older active commit becomes superseded; group members get a notice;\nthe commit is a first-seen record; an optional quick check eval starts for this entrant.", accent=True)
s.msg("hub", "st", "Status: active (or rejected / fetch failed,\nwith the reason)", kind="ret")
s.render()
