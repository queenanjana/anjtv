-- REQ-038 (SPEC-003 revision 2): settings the admin edits in the console.
CREATE TABLE anjtv_settings (
    setting_key TEXT PRIMARY KEY,   -- cue_scan_max_minutes
    value       TEXT NOT NULL,      -- JSON
    updated_at  TEXT NOT NULL
);
