-- REQ-028: anjtv's own content categories, kept out of Plex. Migrations 0060-0069 belong to PHASE-06
-- (0050-0059 PHASE-05, 0070-0079 PHASE-07).
-- Assignments are keyed by the Plex rating key, so they survive an item dropping out of a sync
-- (an unreadable file, say) and coming back.
CREATE TABLE anjtv_categories (
    category_name TEXT PRIMARY KEY,
    created_at    TEXT NOT NULL
);

CREATE TABLE anjtv_media_item_categories (
    plex_rating_key TEXT NOT NULL,
    category_name   TEXT NOT NULL REFERENCES anjtv_categories (category_name) ON DELETE CASCADE,
    created_at      TEXT NOT NULL,
    PRIMARY KEY (plex_rating_key, category_name)
);
CREATE INDEX anjtv_media_item_categories_by_category ON anjtv_media_item_categories (category_name);
