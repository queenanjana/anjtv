-- REQ-005: what channel rules need from a Plex item, so anjtv-build can select items without
-- calling Plex. Migrations 0010-0019 belong to PHASE-03 (0002-0009 PHASE-04, 0020-0029 PHASE-02).
ALTER TABLE anjtv_media_items ADD COLUMN media_type TEXT NOT NULL DEFAULT 'episode';  -- episode, movie
ALTER TABLE anjtv_media_items ADD COLUMN library    TEXT NOT NULL DEFAULT '';
ALTER TABLE anjtv_media_items ADD COLUMN tags       TEXT NOT NULL DEFAULT '{}';       -- JSON: collections, labels, genres
