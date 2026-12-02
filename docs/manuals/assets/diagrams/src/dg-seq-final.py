"""End of a challenge: final eval, review, finalize (hub/scheduler.py, hub/api/challenges.py, hub/api/evals.py)."""
from chubdg import Seq

s = Seq("dg-seq-final", [("sch", "Scheduler"), ("ev", "Evals +\nworkers"), ("t", "Teacher"), ("st", "Students")],
        width=7.6, lane_ratio=[1, 1, 1, 1])
s.msg("sch", "sch", "End time reached, or Stop now:\nstate ending; commits freeze")
s.note("sch", "st", "The scheduler waits for a running live or quick eval, and up to 2 minutes for commits already in flight.\nCommits that are still unfinished then are withdrawn. Late commits do not count (the older model stays).")
s.msg("sch", "ev", "Active commits become final;\ncreate the final eval", accent=True)
s.note("sch", "st", "The final eval runs every model once on the hidden final pool (seeded order), even outside\neval hours. Same latency gate with a re-time; a fail scores 0 (too slow).\nServer faults are retried twice.")
s.msg("ev", "sch", "Final eval finished", kind="ret")
s.msg("sch", "sch", "State final review")
s.frame_start("Final review (students see no final scores yet)")
s.msg("t", "ev", "Look at the results; re-score\nfrom stored predictions if a label was fixed")
s.msg("t", "ev", "Re-run server faults, or exclude\nan entrant (reason is required)")
s.msg("t", "ev", "Group mode: per-member\nadjustment (+/- points, note)")
s.frame_end()
s.msg("t", "ev", "Finalize (type the challenge name)", accent=True)
s.note("sch", "st", "Blocked while results are pending or a server fault is left. Finalize twice = no change.\nRanking: final score, ties by window score, then a shared rank. Copy groups as at the end time.", accent=True)
s.msg("ev", "st", "Final ranking is published;\nfinal images revealed if the\nsetting is on", kind="ret")
s.msg("t", "ev", "Optional: un-finalize (back to final\nreview) or re-open with a new end time")
s.render()
