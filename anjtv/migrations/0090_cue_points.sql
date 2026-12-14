-- REQ-038, REQ-039: each media item's natural ad-break cue points (SPEC-003).
-- No row means the item hasn't been scanned yet (`not_scanned`).
CREATE TABLE anjtv_cue_points (
    media_item_id  INTEGER PRIMARY KEY REFERENCES anjtv_media_items (media_item_id) ON DELETE CASCADE,
    source         TEXT    NOT NULL,              -- chapters, black_silence, manual, none
    cue_times_ms   TEXT    NOT NULL,              -- JSON list of ints, strictly increasing
    admin_override INTEGER NOT NULL DEFAULT 0,    -- 1: scans never replace cue_times_ms
    file_size      INTEGER NOT NULL,              -- at the last scan (or the override)
    file_mtime     TEXT    NOT NULL,              -- UTC, 2026-12-05T18:49:12.345Z
    scanned_at     TEXT,                          -- last scan; NULL for an override never scanned
    updated_at     TEXT    NOT NULL
);
CREATE INDEX anjtv_cue_points_source ON anjtv_cue_points (source);
