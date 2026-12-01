-- Schema v3: Discord-lite channel + notifications backend (hub/channel.py, hub/notify.py). Additive only.

-- per-message facts resolved at post time: mentions [{u,n,inactive}], broadcast, system {key, params} (H-06, H-08, H-22)
ALTER TABLE messages ADD COLUMN meta TEXT NOT NULL DEFAULT '{}';
CREATE INDEX messages_author ON messages(channel_id, author_id, id);       -- slow mode, flood repeat check
CREATE INDEX messages_author_all ON messages(author_id, id);
CREATE INDEX messages_pinned ON messages(channel_id) WHERE pinned=1;

-- mutes can be lifted without deleting the row (H-25, audit keeps the history)
ALTER TABLE mutes ADD COLUMN lifted_at TEXT;
ALTER TABLE mutes ADD COLUMN lifted_by INTEGER;
CREATE INDEX mutes_user ON mutes(user_id, channel_id);

-- one change log for the single poll endpoint (H-15): new / edit / delete / react / pin
CREATE TABLE channel_events (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, channel_id INTEGER NOT NULL, message_id INTEGER NOT NULL,
  kind TEXT NOT NULL);

-- mention badges and "who mentioned me" (poll)
CREATE INDEX mentions_user ON mentions(user_id, message_id);

-- the two global channels exist once
CREATE UNIQUE INDEX channels_global ON channels(kind) WHERE kind IN ('announcements','general');
CREATE INDEX channels_challenge ON channels(challenge_id);
CREATE INDEX channels_group ON channels(group_id);

CREATE INDEX notifications_unread ON notifications(user_id, read_at, id);
