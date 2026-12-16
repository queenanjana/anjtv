-- REQ-038 (SPEC-003 revision 4): every scan stores the fades it found and the chapter markers.
-- NULL means the row is from before revision 4; such a row counts as not scanned.
ALTER TABLE anjtv_cue_points ADD COLUMN fade_times_ms TEXT;     -- JSON list of ints
ALTER TABLE anjtv_cue_points ADD COLUMN chapter_times_ms TEXT;  -- JSON list of ints
