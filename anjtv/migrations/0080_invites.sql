-- REQ-033, REQ-034: email invites. Each holds the hash of its one-time code, never the code.
-- status: pending, send_failed, redeemed, cancelled (expired is worked out from expires_at when read).
CREATE TABLE anjtv_invites (
    invite_id        TEXT PRIMARY KEY,
    email            TEXT NOT NULL,
    code_hash        TEXT NOT NULL,
    status           TEXT NOT NULL,
    created_at       TEXT NOT NULL,
    expires_at       TEXT NOT NULL,
    sent_at          TEXT,
    send_error       TEXT,
    redeemed_at      TEXT,
    redeemed_address TEXT,
    device_id        TEXT REFERENCES anjtv_devices (device_id)
);
CREATE INDEX anjtv_invites_code_hash ON anjtv_invites (code_hash);
CREATE INDEX anjtv_invites_email ON anjtv_invites (email COLLATE NOCASE);

-- Failed redemptions, for the per-address and overall lockout (REQ-034).
CREATE TABLE anjtv_invite_failures (
    source_address TEXT NOT NULL,
    failed_at      TEXT NOT NULL
);
CREATE INDEX anjtv_invite_failures_failed_at ON anjtv_invite_failures (failed_at);

ALTER TABLE anjtv_devices ADD COLUMN invite_id TEXT REFERENCES anjtv_invites (invite_id);
