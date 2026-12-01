-- Schema v2: ground-truth backend (hub/images.py, hub/gt/*). Additive only.
-- Rules referenced by ID live in docs/edge-cases.md (D-xx, V-xx, I-xx).

-- thumbnails and ingest facts are stored next to the image (D-12, D-10)
ALTER TABLE images ADD COLUMN thumb_s TEXT;                                  -- sha256 of the 320 px WebP
ALTER TABLE images ADD COLUMN thumb_m TEXT;                                  -- sha256 of the 640 px WebP
ALTER TABLE images ADD COLUMN exif_orientation INTEGER NOT NULL DEFAULT 1;   -- orientation found in the upload (D-09/D-10)
ALTER TABLE images ADD COLUMN fmt TEXT NOT NULL DEFAULT '';                  -- format of the upload (magic bytes)
ALTER TABLE images ADD COLUMN quarantined_at TEXT;                           -- V-11: purged 30 days later

-- per-version QA warnings (D-43, D-44) and a free note ("revert of v3", D-37)
ALTER TABLE labels ADD COLUMN warnings TEXT NOT NULL DEFAULT '[]';
ALTER TABLE labels ADD COLUMN note TEXT NOT NULL DEFAULT '';

-- pools: one-way final -> live (D-34), audited validator-to-final override (V-09)
ALTER TABLE challenge_images ADD COLUMN demoted INTEGER NOT NULL DEFAULT 0;
ALTER TABLE challenge_images ADD COLUMN override_reason TEXT NOT NULL DEFAULT '';
ALTER TABLE challenge_images ADD COLUMN added_by INTEGER;

-- contributions: duplicates are merged and invisible to the contributor (V-05); provenance (V-02)
ALTER TABLE contributions ADD COLUMN merged INTEGER NOT NULL DEFAULT 0;
ALTER TABLE contributions ADD COLUMN orig_name TEXT NOT NULL DEFAULT '';
ALTER TABLE contributions ADD COLUMN label_errors TEXT NOT NULL DEFAULT '[]';
CREATE INDEX contributions_state ON contributions(state, merged, id);
CREATE INDEX contributions_image ON contributions(image_id);

-- two-phase YOLO zip import, idempotent by the zip's sha256 (D-29, D-30)
CREATE TABLE gt_imports (
  id INTEGER PRIMARY KEY, zip_sha TEXT NOT NULL UNIQUE, name TEXT NOT NULL DEFAULT '', size INTEGER NOT NULL DEFAULT 0,
  challenge_id INTEGER,
  status TEXT NOT NULL CHECK (status IN ('ready','refused','committing','done','failed','cancelled')),
  report TEXT NOT NULL DEFAULT '{}', mapping TEXT NOT NULL DEFAULT '{}', result TEXT NOT NULL DEFAULT '{}',
  progress INTEGER NOT NULL DEFAULT 0, total INTEGER NOT NULL DEFAULT 0, error TEXT NOT NULL DEFAULT '',
  zip_path TEXT NOT NULL DEFAULT '', created_by INTEGER, created_at TEXT NOT NULL, committed_at TEXT);

-- provenance is immutable (V-02)
CREATE TRIGGER contributions_immutable BEFORE UPDATE OF contributor_id, orig_sha, consent, created_at, batch_id,
  orig_name, note ON contributions BEGIN SELECT RAISE(ABORT, 'contribution provenance is immutable'); END;
CREATE TRIGGER images_provenance_immutable BEFORE UPDATE OF orig_sha, contributor_id, consent, source, created_at,
  orig_name ON images BEGIN SELECT RAISE(ABORT, 'image provenance is immutable'); END;
