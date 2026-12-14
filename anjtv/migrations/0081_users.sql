-- REQ-035: registered users. Every invite code and every TV belongs to one.
CREATE TABLE anjtv_users (
    user_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    email      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    created_at TEXT NOT NULL
);

-- source: invite (the admin sent it) or request (the person asked for it, REQ-036).
-- Status `replaced` joins the code statuses: a newer requested code took its place.
ALTER TABLE anjtv_invites ADD COLUMN user_id INTEGER REFERENCES anjtv_users (user_id);
ALTER TABLE anjtv_invites ADD COLUMN source TEXT NOT NULL DEFAULT 'invite';
CREATE INDEX anjtv_invites_user_id ON anjtv_invites (user_id);

ALTER TABLE anjtv_devices ADD COLUMN user_id INTEGER REFERENCES anjtv_users (user_id);
CREATE INDEX anjtv_devices_user_id ON anjtv_devices (user_id);

-- Every new-code request, for the per-email and per-address limits (REQ-036).
CREATE TABLE anjtv_code_requests (
    email          TEXT NOT NULL,
    source_address TEXT NOT NULL,
    requested_at   TEXT NOT NULL,
    sent           INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX anjtv_code_requests_requested_at ON anjtv_code_requests (requested_at);

-- Everyone already invited becomes a user, oldest invite first; their invites and TVs follow.
INSERT INTO anjtv_users (email, created_at)
    SELECT MIN(email), MIN(created_at) FROM anjtv_invites
    GROUP BY email COLLATE NOCASE ORDER BY MIN(created_at);
UPDATE anjtv_invites SET user_id =
    (SELECT u.user_id FROM anjtv_users u WHERE u.email = anjtv_invites.email COLLATE NOCASE);
UPDATE anjtv_devices SET user_id =
    (SELECT i.user_id FROM anjtv_invites i WHERE i.invite_id = anjtv_devices.invite_id)
    WHERE invite_id IS NOT NULL;
