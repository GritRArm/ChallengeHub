-- Schema v5: photos in chat messages (H-28…H-33) and emoji reactions (H-13). Additive only.

-- A photo is uploaded first (message_id NULL = "waiting in the composer"), then linked when the message is sent.
-- `blob` = the normalized JPEG (≤ 1920 px, no metadata) and `thumb_blob` = a 640 px WebP; both live in the blob store.
-- Rows are kept as long as the message is kept (never deleted with a teacher removal, H-10 / H-31).
CREATE TABLE message_attachments (
  id INTEGER PRIMARY KEY,
  channel_id INTEGER NOT NULL,
  uploader_id INTEGER NOT NULL,
  message_id INTEGER,
  blob TEXT NOT NULL,
  thumb_blob TEXT NOT NULL,
  w INTEGER NOT NULL,
  h INTEGER NOT NULL,
  bytes INTEGER NOT NULL,
  created_at TEXT NOT NULL);
CREATE INDEX attachments_message ON message_attachments(message_id);
CREATE INDEX attachments_pending ON message_attachments(uploader_id, message_id, created_at);

-- Reactions used to be eight fixed names; they are now real emoji. Old rows are renamed once.
UPDATE reactions SET kind = CASE kind
  WHEN 'thumbs_up' THEN '👍' WHEN 'heart' THEN '❤' WHEN 'laugh' THEN '😂' WHEN 'wow' THEN '😮'
  WHEN 'thanks' THEN '🙏' WHEN 'check' THEN '✅' WHEN 'eyes' THEN '👀' WHEN 'fire' THEN '🔥' ELSE kind END
  WHERE kind IN ('thumbs_up','heart','laugh','wow','thanks','check','eyes','fire');
