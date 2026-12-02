"""The one poll with the leader tab (web/src/lib/poll.svelte.ts, hub/channel.py poll)."""
from chubdg import Seq

s = Seq("dg-seq-poll", [("a", "Tab A\n(leader)"), ("b", "Tab B"), ("c", "Tab C"), ("hub", "Challenge Hub")],
        width=7.6, lane_ratio=[1, 1, 1, 1.2])
s.note("a", "hub", "All tabs of one browser try to take a short lease kept in the browser's local storage (6 s, renewed every 2 s).\nThe first one becomes the leader. Only the leader talks to the hub.")
s.msg("a", "hub", "Poll request with the cursor", accent=True)
s.msg("hub", "a", "Nothing new\n(next poll in about 3 s)", kind="ret")
s.msg("a", "hub", "Poll again")
s.msg("hub", "a", "New: chat messages, unread counts, mentions,\nnotifications, board versions, new cursor", kind="ret")
s.msg("a", "b", "Share the answer\n(browser message channel)")
s.msg("a", "c", "Share the answer")
s.msg("b", "hub", "Board version changed: fetch\nthe board once ")
s.msg("c", "a", "Posted a message: ask the leader\nto poll right now")
s.note("a", "hub", "Tab hidden: the leader slows to 30 s, and a visible tab takes the lease and polls every 3 s.\nLeader closed or stalled: its lease runs out within 6 s and another tab takes over.")
s.note("a", "hub", "Many tabs on the hub: above 150 polls per 10 s the hub asks for longer waits (up to 60 s).\nEvery wait varies by +/- 20 % so that tabs do not poll together.")
s.render()
