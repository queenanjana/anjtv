-- REQ-025: anjtv's tables, next to FS42's own tables in the same SQLite file.
-- Timestamps are UTC text: 2026-12-05T18:49:12.345Z.

CREATE TABLE anjtv_channels (
    channel_number INTEGER PRIMARY KEY,
    name           TEXT    NOT NULL,
    definition     TEXT    NOT NULL,           -- the channel's validated settings as JSON (REQ-002)
    created_at     TEXT    NOT NULL,
    updated_at     TEXT    NOT NULL
);

CREATE TABLE anjtv_media_items (
    media_item_id   INTEGER PRIMARY KEY,
    plex_rating_key TEXT    NOT NULL UNIQUE,
    title           TEXT    NOT NULL,
    show_title      TEXT,
    season_number   INTEGER,
    episode_number  INTEGER,
    year            INTEGER,
    summary         TEXT,
    duration_ms     INTEGER,
    local_path      TEXT    NOT NULL,
    updated_at      TEXT    NOT NULL
);

CREATE TABLE anjtv_sync_runs (
    sync_run_id  INTEGER PRIMARY KEY,
    trigger      TEXT    NOT NULL,              -- webhook, nightly, manual
    started_at   TEXT    NOT NULL,
    finished_at  TEXT,
    status       TEXT    NOT NULL,              -- running, succeeded, failed
    summary      TEXT                           -- JSON
);

CREATE TABLE anjtv_devices (
    device_id         TEXT PRIMARY KEY,
    name              TEXT NOT NULL,
    token_hash        TEXT NOT NULL UNIQUE,
    created_at        TEXT NOT NULL,
    last_seen_at      TEXT,
    last_seen_address TEXT,
    revoked_at        TEXT
);

CREATE TABLE anjtv_device_pairings (
    pairing_id  TEXT PRIMARY KEY,
    code        TEXT NOT NULL,
    status      TEXT NOT NULL,                  -- pending, approved, claimed, expired
    created_at  TEXT NOT NULL,
    expires_at  TEXT NOT NULL,
    approved_at TEXT,
    device_id   TEXT REFERENCES anjtv_devices (device_id)
);
