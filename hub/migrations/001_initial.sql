-- Challenge Hub schema v1. Times are UTC ISO strings ("…Z"). JSON columns hold compact JSON text.
-- Rules referenced by ID live in docs/edge-cases.md.

CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);          -- site settings (JSON values)

-- ------------------------------------------------------------------------------------------- people
CREATE TABLE school_classes (                                                -- teacher-defined lists (P-12)
  id INTEGER PRIMARY KEY, cohort INTEGER NOT NULL, name TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
  UNIQUE(cohort, name));

CREATE TABLE users (
  id INTEGER PRIMARY KEY,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE,                              -- P-08
  pw_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('student','validator','teacher')),
  status TEXT NOT NULL CHECK (status IN ('pending','active','rejected','disabled','removed')),
  must_change INTEGER NOT NULL DEFAULT 0,
  name TEXT NOT NULL,                                                        -- P-09
  nickname TEXT NOT NULL,                                                    -- P-10
  nickname_skel TEXT NOT NULL UNIQUE,                                        -- confusable skeleton
  cohort INTEGER, class_id INTEGER REFERENCES school_classes(id),
  requested_role TEXT NOT NULL DEFAULT 'student',
  avatar_blob TEXT,                                                          -- sha256 of 256px WebP
  gogs_url_given TEXT NOT NULL DEFAULT '',
  gogs_uid INTEGER UNIQUE,                                                   -- G-05 (only when verified)
  gogs_user TEXT NOT NULL DEFAULT '',
  gogs_state TEXT NOT NULL DEFAULT 'unlinked'
    CHECK (gogs_state IN ('unlinked','code_issued','expired','verified','broken')),
  gogs_full_name TEXT NOT NULL DEFAULT '',
  reapply_count INTEGER NOT NULL DEFAULT 0, reject_reason TEXT NOT NULL DEFAULT '',
  prefs TEXT NOT NULL DEFAULT '{}',                                          -- theme, accent, density, text size, motion
  created_at TEXT NOT NULL, approved_by INTEGER, approved_at TEXT,
  last_login TEXT, last_seen TEXT, nickname_changed_at TEXT, removed_at TEXT,
  validator_since TEXT                                                       -- P-25
);
CREATE INDEX users_status ON users(status, role);

CREATE TABLE sessions (
  token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL, last_seen TEXT NOT NULL, expires_at TEXT NOT NULL,
  remember INTEGER NOT NULL DEFAULT 0, limited INTEGER NOT NULL DEFAULT 0,   -- limited = pending user (P-18)
  ip TEXT NOT NULL DEFAULT '', agent TEXT NOT NULL DEFAULT '');
CREATE INDEX sessions_user ON sessions(user_id);

CREATE TABLE throttle (id INTEGER PRIMARY KEY, key TEXT NOT NULL, at REAL NOT NULL);  -- S-01, G-12, C-09
CREATE INDEX throttle_key ON throttle(key, at);

CREATE TABLE verify_codes (                                                  -- G-06…G-09
  id INTEGER PRIMARY KEY, subject_kind TEXT NOT NULL CHECK (subject_kind IN ('user','group')),
  subject_id INTEGER NOT NULL, gogs_id INTEGER NOT NULL, gogs_name TEXT NOT NULL, code TEXT NOT NULL,
  issued_at TEXT NOT NULL, expires_at TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('active','used','replaced','expired')));
CREATE INDEX verify_codes_subject ON verify_codes(subject_kind, subject_id, state);

-- ------------------------------------------------------------------------------------------- challenges
CREATE TABLE challenges (
  id INTEGER PRIMARY KEY, slug TEXT NOT NULL UNIQUE, title TEXT NOT NULL, spec_md TEXT NOT NULL DEFAULT '',
  classes TEXT NOT NULL DEFAULT '[]',                 -- ordered [{"key":"apple","name":"apple"}] (I-17 frozen at open)
  state TEXT NOT NULL DEFAULT 'draft' CHECK (state IN ('draft','scheduled','open','paused','ending','final_running',
                                                       'final_review','finalized','archived')),
  mode TEXT NOT NULL DEFAULT 'individual' CHECK (mode IN ('individual','group')),
  visibility TEXT NOT NULL DEFAULT 'private' CHECK (visibility IN ('private','public')),
  repo_name TEXT NOT NULL DEFAULT '', verify_repo TEXT NOT NULL DEFAULT '',
  settings TEXT NOT NULL DEFAULT '{}',                -- all §6a controls (JSON)
  score_config_version INTEGER NOT NULL DEFAULT 1,
  row_version INTEGER NOT NULL DEFAULT 1,             -- L-33 optimistic lock
  start_at TEXT, end_at TEXT, ended_at TEXT, paused_at TEXT, paused_total_s REAL NOT NULL DEFAULT 0,
  finalized_at TEXT, secret TEXT NOT NULL,            -- HMAC key for eval seeds (I-14)
  tv_token_hash TEXT, created_by INTEGER, created_at TEXT NOT NULL);

CREATE TABLE challenge_state_log (
  id INTEGER PRIMARY KEY, challenge_id INTEGER NOT NULL, from_state TEXT, to_state TEXT NOT NULL,
  actor_id INTEGER, reason TEXT NOT NULL DEFAULT '', at TEXT NOT NULL);

CREATE TABLE groups (                                                        -- §5a, GR-xx
  id INTEGER PRIMARY KEY, challenge_id INTEGER NOT NULL REFERENCES challenges(id),
  name TEXT NOT NULL, name_skel TEXT NOT NULL, avatar_blob TEXT,
  status TEXT NOT NULL CHECK (status IN ('proposed','pending','approved','rejected','frozen')),
  leader_user_id INTEGER REFERENCES users(id), proposed_by INTEGER, reject_reason TEXT NOT NULL DEFAULT '',
  org_uid INTEGER, org_name TEXT NOT NULL DEFAULT '',
  org_state TEXT NOT NULL DEFAULT 'unlinked'
    CHECK (org_state IN ('unlinked','code_issued','expired','verified','broken')),
  created_at TEXT NOT NULL, approved_at TEXT, approved_by INTEGER,
  UNIQUE(challenge_id, name_skel));
CREATE UNIQUE INDEX groups_org ON groups(challenge_id, org_uid) WHERE org_uid IS NOT NULL;   -- GR-19

CREATE TABLE group_members (
  id INTEGER PRIMARY KEY, group_id INTEGER NOT NULL REFERENCES groups(id),
  challenge_id INTEGER NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id),
  state TEXT NOT NULL CHECK (state IN ('invited','active','left','declined','expired')),
  invited_at TEXT, joined_at TEXT, left_at TEXT);
CREATE UNIQUE INDEX group_members_one ON group_members(challenge_id, user_id) WHERE state IN ('active','invited'); -- GR-02
CREATE INDEX group_members_group ON group_members(group_id, state);

CREATE TABLE entrants (                                                      -- a student or a group in a challenge
  id INTEGER PRIMARY KEY, challenge_id INTEGER NOT NULL REFERENCES challenges(id),
  kind TEXT NOT NULL CHECK (kind IN ('user','group','baseline')),
  user_id INTEGER REFERENCES users(id), group_id INTEGER REFERENCES groups(id), baseline_name TEXT,
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','withdrawn','banned','frozen','test')),
  joined_at TEXT NOT NULL, status_reason TEXT NOT NULL DEFAULT '',
  repo_owner_id INTEGER, repo_owner_name TEXT NOT NULL DEFAULT '', repo_id INTEGER, repo_name TEXT NOT NULL DEFAULT '',
  repo_state TEXT NOT NULL DEFAULT 'unknown'
    CHECK (repo_state IN ('unknown','ok','missing','no_access','broken','wrong_visibility')),
  repo_private INTEGER, default_branch TEXT NOT NULL DEFAULT '');
CREATE UNIQUE INDEX entrants_user ON entrants(challenge_id, user_id) WHERE kind='user';
CREATE UNIQUE INDEX entrants_group ON entrants(challenge_id, group_id) WHERE kind='group';

-- ------------------------------------------------------------------------------------------- images & labels
CREATE TABLE images (
  id INTEGER PRIMARY KEY, sha TEXT NOT NULL UNIQUE, orig_sha TEXT NOT NULL, phash INTEGER, cluster_id INTEGER,
  w INTEGER NOT NULL, h INTEGER NOT NULL, bytes INTEGER NOT NULL,
  source TEXT NOT NULL CHECK (source IN ('teacher','validator','import')),
  contributor_id INTEGER, consent INTEGER NOT NULL DEFAULT 0, orig_name TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL CHECK (status IN ('inbox','labeling','review','accepted','rejected','quarantine','retired','purged')),
  warnings TEXT NOT NULL DEFAULT '[]', tags TEXT NOT NULL DEFAULT '[]', note TEXT NOT NULL DEFAULT '',
  revealed_at TEXT, retired_at TEXT, created_at TEXT NOT NULL);
CREATE INDEX images_orig ON images(orig_sha);
CREATE INDEX images_cluster ON images(cluster_id);

CREATE TABLE labels (
  id INTEGER PRIMARY KEY, image_id INTEGER NOT NULL REFERENCES images(id), version INTEGER NOT NULL,
  base_version INTEGER, boxes TEXT NOT NULL DEFAULT '[]',            -- [{"k":"apple","x1":..,"y1":..,"x2":..,"y2":..}]
  status TEXT NOT NULL CHECK (status IN ('saved','reviewed','superseded','frozen')),
  author_id INTEGER, author_kind TEXT NOT NULL DEFAULT 'person' CHECK (author_kind IN ('person','model','import')),
  reviewer_id INTEGER, created_at TEXT NOT NULL, reviewed_at TEXT,
  UNIQUE(image_id, version));

CREATE TABLE challenge_images (
  challenge_id INTEGER NOT NULL REFERENCES challenges(id), image_id INTEGER NOT NULL REFERENCES images(id),
  split TEXT NOT NULL CHECK (split IN ('sample','live','final')),
  added_at TEXT NOT NULL, removed_at TEXT, uses INTEGER NOT NULL DEFAULT 0, ever_used INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (challenge_id, image_id));

CREATE TABLE contributions (                                                  -- V-xx
  id INTEGER PRIMARY KEY, image_id INTEGER NOT NULL REFERENCES images(id), contributor_id INTEGER NOT NULL,
  batch_id TEXT NOT NULL, orig_sha TEXT NOT NULL, suggested_challenge_id INTEGER, note TEXT NOT NULL DEFAULT '',
  consent INTEGER NOT NULL DEFAULT 0, label_version INTEGER,
  state TEXT NOT NULL CHECK (state IN ('pending','accepted','rejected','withdrawn','quarantine')),
  reason TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, decided_at TEXT, decided_by INTEGER,
  UNIQUE(contributor_id, orig_sha));

-- ------------------------------------------------------------------------------------------- repos & commits
CREATE TABLE watch_polls (id INTEGER PRIMARY KEY, started_at TEXT NOT NULL, finished_at TEXT,
  ok INTEGER, repos INTEGER NOT NULL DEFAULT 0, errors INTEGER NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '');

CREATE TABLE repo_heads (                                                    -- last seen head per repo branch
  repo_id INTEGER NOT NULL, branch TEXT NOT NULL, sha TEXT NOT NULL, seen_at TEXT NOT NULL,
  PRIMARY KEY (repo_id, branch));

CREATE TABLE model_first_seen (                                              -- C-35…C-37, B-08…B-12
  seq INTEGER PRIMARY KEY, model_hash TEXT NOT NULL, repo_id INTEGER NOT NULL, sha TEXT NOT NULL,
  branch TEXT NOT NULL DEFAULT '', poll_id INTEGER, seen_at TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'poll',
  gone_at TEXT, UNIQUE(model_hash, repo_id));
CREATE INDEX model_first_seen_hash ON model_first_seen(model_hash, seq);

CREATE TABLE commits (
  id INTEGER PRIMARY KEY,                                                    -- DB sequence = ordering
  challenge_id INTEGER NOT NULL REFERENCES challenges(id), entrant_id INTEGER NOT NULL REFERENCES entrants(id),
  repo_id INTEGER, sha TEXT NOT NULL, branch TEXT NOT NULL DEFAULT '', message TEXT NOT NULL DEFAULT '',
  files TEXT NOT NULL DEFAULT '[]',                                          -- [{"path","size","sha256"}]
  model_hash TEXT, content_hash TEXT,
  state TEXT NOT NULL CHECK (state IN ('requested','fetching','checking','load_test','active','superseded',
                                       'invalidated','withdrawn','final','rejected','fetch_failed')),
  reason_code TEXT NOT NULL DEFAULT '', reason_detail TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL DEFAULT 'gogs' CHECK (source IN ('gogs','teacher_upload','reactivation')),
  pressed_by INTEGER, requested_at TEXT NOT NULL, activated_at TEXT, ended_at TEXT,
  counted INTEGER NOT NULL DEFAULT 0, idem_key TEXT UNIQUE, local_day TEXT,  -- C-08
  invalid_policy TEXT);                                                       -- C-40: 'zero' | 'exclude'
CREATE UNIQUE INDEX commits_one_active ON commits(entrant_id) WHERE state='active';           -- C-41
CREATE UNIQUE INDEX commits_one_inflight ON commits(entrant_id)
  WHERE state IN ('requested','fetching','checking','load_test');                             -- C-04
CREATE INDEX commits_entrant ON commits(entrant_id, id);

CREATE TABLE baselines (
  id INTEGER PRIMARY KEY, challenge_id INTEGER NOT NULL, entrant_id INTEGER NOT NULL REFERENCES entrants(id),
  name TEXT NOT NULL, model_hash TEXT NOT NULL, created_at TEXT NOT NULL);

-- ------------------------------------------------------------------------------------------- evals
CREATE TABLE evals (
  id INTEGER PRIMARY KEY, challenge_id INTEGER NOT NULL REFERENCES challenges(id), number INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('live','final','quick')),
  slot_utc TEXT,
  state TEXT NOT NULL CHECK (state IN ('created','running','done','partial','not_counted','cancelled','deleted',
                                       'rescoring','superseded')),
  reason TEXT NOT NULL DEFAULT '',
  images TEXT NOT NULL DEFAULT '[]',              -- ordered image ids (I-13/I-15)
  label_versions TEXT NOT NULL DEFAULT '{}',      -- {image_id: version}
  seed TEXT NOT NULL DEFAULT '', roster TEXT NOT NULL DEFAULT '{}',   -- {entrant_id: commit_id}
  score_config_version INTEGER NOT NULL, n_target INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT, deadline_at TEXT, created_by TEXT NOT NULL DEFAULT 'system',
  UNIQUE(challenge_id, kind, number));
CREATE UNIQUE INDEX evals_slot ON evals(challenge_id, slot_utc) WHERE slot_utc IS NOT NULL;   -- L-27

CREATE TABLE eval_results (
  id INTEGER PRIMARY KEY, eval_id INTEGER NOT NULL REFERENCES evals(id), entrant_id INTEGER NOT NULL,
  commit_id INTEGER, state TEXT NOT NULL CHECK (state IN ('queued','running','ok','own_fail','grey')),
  category TEXT, message TEXT NOT NULL DEFAULT '', failed_index INTEGER,
  attempt INTEGER NOT NULL DEFAULT 0, excluded TEXT,                          -- reason flag, separate from outcome
  latency_state TEXT CHECK (latency_state IN ('pass','fail','retimed','not_measured')),
  p50_ms REAL, p95_ms REAL, max_ms REAL, init_ms REAL, echo_ms REAL, peak_mem_mb REAL,
  preds_blob TEXT, timings_blob TEXT, log_blob TEXT,
  created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT,
  UNIQUE(eval_id, entrant_id));
CREATE INDEX eval_results_entrant ON eval_results(entrant_id, eval_id);

CREATE TABLE eval_scores (                                                   -- re-score keeps old versions (A-05)
  id INTEGER PRIMARY KEY, result_id INTEGER NOT NULL REFERENCES eval_results(id),
  score_config_version INTEGER NOT NULL, pillars TEXT NOT NULL, raw REAL NOT NULL, after REAL NOT NULL,
  per_class TEXT NOT NULL DEFAULT '{}', counts TEXT NOT NULL DEFAULT '{}', ci_lo REAL, ci_hi REAL,
  current INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE UNIQUE INDEX eval_scores_current ON eval_scores(result_id) WHERE current=1;

CREATE TABLE streaks (                                                       -- T-01
  entrant_id INTEGER NOT NULL, content_hash TEXT NOT NULL, count INTEGER NOT NULL DEFAULT 0,
  settled INTEGER NOT NULL DEFAULT 0, last_eval_id INTEGER, updated_at TEXT NOT NULL,
  PRIMARY KEY (entrant_id, content_hash));

CREATE TABLE board_snapshots (challenge_id INTEGER PRIMARY KEY, version INTEGER NOT NULL, json TEXT NOT NULL,
  built_at TEXT NOT NULL);

-- ------------------------------------------------------------------------------------------- integrity
CREATE TABLE similarity (
  id INTEGER PRIMARY KEY, challenge_id INTEGER NOT NULL, a_entrant INTEGER NOT NULL, b_entrant INTEGER NOT NULL,
  a_hash TEXT NOT NULL, b_hash TEXT NOT NULL, verdict TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '{}',
  computed_at TEXT NOT NULL, UNIQUE(challenge_id, a_entrant, b_entrant));
CREATE TABLE tiebreak_overrides (
  id INTEGER PRIMARY KEY, challenge_id INTEGER NOT NULL, a_hash TEXT NOT NULL, b_hash TEXT NOT NULL,
  decision TEXT NOT NULL, actor_id INTEGER NOT NULL, reason TEXT NOT NULL, at TEXT NOT NULL,
  UNIQUE(challenge_id, a_hash, b_hash));
CREATE TABLE flags (
  id INTEGER PRIMARY KEY, challenge_id INTEGER, entrant_id INTEGER, commit_id INTEGER, kind TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '', raised_by INTEGER, state TEXT NOT NULL DEFAULT 'open'
    CHECK (state IN ('open','resolved','dismissed')),
  decision TEXT NOT NULL DEFAULT '', resolved_by INTEGER, created_at TEXT NOT NULL, resolved_at TEXT);
CREATE INDEX flags_open ON flags(state, challenge_id);
CREATE TABLE comments (
  id INTEGER PRIMARY KEY, challenge_id INTEGER NOT NULL, entrant_id INTEGER NOT NULL, commit_id INTEGER,
  eval_id INTEGER, author_id INTEGER NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL,
  edited_at TEXT, deleted_at TEXT);
CREATE TABLE adjustments (                                                   -- GR-25
  id INTEGER PRIMARY KEY, challenge_id INTEGER NOT NULL, group_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
  points REAL NOT NULL, note TEXT NOT NULL, actor_id INTEGER NOT NULL, at TEXT NOT NULL,
  UNIQUE(challenge_id, user_id));

-- ------------------------------------------------------------------------------------------- channel
CREATE TABLE channels (
  id INTEGER PRIMARY KEY, challenge_id INTEGER, group_id INTEGER,
  kind TEXT NOT NULL CHECK (kind IN ('announcements','general','challenge','group')),
  name TEXT NOT NULL, archived INTEGER NOT NULL DEFAULT 0, locked INTEGER NOT NULL DEFAULT 0,
  slow_mode_s INTEGER NOT NULL DEFAULT 0, validators_read INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE TABLE messages (
  id INTEGER PRIMARY KEY, channel_id INTEGER NOT NULL REFERENCES channels(id), author_id INTEGER,  -- NULL = system
  body TEXT NOT NULL, reply_to INTEGER, client_msg_id TEXT, created_at TEXT NOT NULL, edited_at TEXT,
  deleted_kind TEXT CHECK (deleted_kind IN ('author','teacher')), pinned INTEGER NOT NULL DEFAULT 0,
  UNIQUE(author_id, client_msg_id));
CREATE INDEX messages_channel ON messages(channel_id, id);
CREATE TABLE message_history (id INTEGER PRIMARY KEY, message_id INTEGER NOT NULL, body TEXT NOT NULL,
  changed_at TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'edit');
CREATE TABLE mentions (message_id INTEGER NOT NULL, user_id INTEGER NOT NULL, PRIMARY KEY (message_id, user_id));
CREATE TABLE reactions (message_id INTEGER NOT NULL, user_id INTEGER NOT NULL, kind TEXT NOT NULL,
  PRIMARY KEY (message_id, user_id, kind));
CREATE TABLE read_state (user_id INTEGER NOT NULL, channel_id INTEGER NOT NULL, last_read_id INTEGER NOT NULL,
  PRIMARY KEY (user_id, channel_id));
CREATE TABLE mutes (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, channel_id INTEGER, until TEXT,
  actor_id INTEGER NOT NULL, reason TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE notifications (
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL DEFAULT '{}',
  coalesce_key TEXT, created_at TEXT NOT NULL, read_at TEXT);
CREATE INDEX notifications_user ON notifications(user_id, id);

-- ------------------------------------------------------------------------------------------- system
CREATE TABLE audit (                                                         -- A-01…A-13, append-only
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, actor_id INTEGER, actor_name TEXT NOT NULL DEFAULT '',
  actor_role TEXT NOT NULL DEFAULT '', ip TEXT NOT NULL DEFAULT '', action TEXT NOT NULL,
  object_kind TEXT NOT NULL DEFAULT '', object_id TEXT NOT NULL DEFAULT '', challenge_id INTEGER,
  before TEXT, after TEXT, reason TEXT NOT NULL DEFAULT '', batch_id TEXT, request_id TEXT,
  revertable INTEGER NOT NULL DEFAULT 0, reverted_by INTEGER, announced INTEGER NOT NULL DEFAULT 0,
  prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
CREATE INDEX audit_challenge ON audit(challenge_id, id);
CREATE TRIGGER audit_no_update BEFORE UPDATE OF at, actor_id, action, object_kind, object_id, before, after,
  prev_hash, hash ON audit BEGIN SELECT RAISE(ABORT, 'audit is append-only'); END;
CREATE TRIGGER audit_no_delete BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT, 'audit is append-only'); END;

CREATE TABLE jobs (                                                          -- Appendix B "Job"
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, idem_key TEXT NOT NULL UNIQUE, payload TEXT NOT NULL DEFAULT '{}',
  state TEXT NOT NULL CHECK (state IN ('queued','leased','running','done','failed','cancelled')),
  lane TEXT NOT NULL DEFAULT 'default', priority INTEGER NOT NULL DEFAULT 50,
  attempt INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL DEFAULT 2,
  lease_until TEXT, heartbeat_at TEXT, worker TEXT, result TEXT, error TEXT,
  not_before TEXT, created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT);
CREATE INDEX jobs_queue ON jobs(state, lane, priority, id);
