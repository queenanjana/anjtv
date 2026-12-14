-- REQ-041 (SPEC-006): English external subtitles Plex lists for each media item, recorded at sync.
CREATE TABLE anjtv_subtitle_streams (
    subtitle_id    INTEGER PRIMARY KEY,
    media_item_id  INTEGER NOT NULL REFERENCES anjtv_media_items (media_item_id) ON DELETE CASCADE,
    plex_stream_id TEXT    NOT NULL,
    format         TEXT    NOT NULL,   -- srt, vtt, ass
    language       TEXT    NOT NULL,   -- en
    updated_at     TEXT    NOT NULL,
    UNIQUE (media_item_id, plex_stream_id)
);
