"""One eval cycle (hub/scheduler.py, hub/evals.py, hub/jobs.py, hub/board.py)."""
from chubdg import Seq

s = Seq("dg-seq-eval", [("sch", "Scheduler"), ("ev", "Evals +\ndatabase"), ("w", "Job workers"),
                        ("sb", "Sandbox"), ("br", "Browsers")], width=7.6, lane_ratio=[1, 1, 1, 1, 1.05])
s.note("sch", "br", "Every 2 s the scheduler asks: is a slot due (start + k x X minutes)? Missed slots are never run later.")
s.msg("sch", "sch", "Checks: calibrated, sandbox ready, disk free,\ninside eval hours, no teacher skip, not busy.\nAny check fails = slot skipped (reason logged)")
s.msg("sch", "ev", "Create the eval", accent=True)
s.note("ev", "br", "One transaction freezes: the images and their order (seeded, least-used first), the label versions,\nthe seed, the roster (each entrant's active commit) and the score settings.\nIt adds one result row and one job per entrant.", accent=True)
s.msg("w", "ev", "Take a job (final before live before\nquick; each run owns whole cores)")
s.msg("w", "sb", "Run the snapshot on the\nfrozen images")
s.msg("sb", "w", "Boxes and timings per image", kind="ret")
s.msg("w", "w", "Latency p95 (borderline: timed again),\nparse, score, streak")
s.msg("w", "ev", "Write result, score, streak\n(short transactions only)")
s.msg("w", "ev", "Is every result final?")
s.note("sch", "br", "Yes: eval = done, partial or not counted. One image that broke every model, or half of the\ninit timeouts, make those results grey. Image use is counted; members are notified.")
s.msg("ev", "ev", "Rebuild the board snapshot")
s.msg("br", "ev", "Poll (every 3 s): the board\nversion changed")
s.msg("ev", "br", "New board: cards, ranks,\nlatency dots", kind="ret")
s.render()
