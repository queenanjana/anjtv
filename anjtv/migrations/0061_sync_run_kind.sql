-- REQ-029: console-started rebuilds are recorded next to Plex syncs, so the Sync page and
-- GET /v1/sync-runs/latest show both. kind is sync (Plex sync plus rebuild) or rebuild (rebuild only).
ALTER TABLE anjtv_sync_runs ADD COLUMN kind TEXT NOT NULL DEFAULT 'sync';
