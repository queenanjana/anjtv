# Changelog

Newest first. One entry per released phase.

## SPEC-001-PHASE-02: Commercials by folder (2026-12-06)
- Each subfolder of `ANJTV_COMMERCIALS_DIR` is a commercial type; added or removed files apply at the next build, with no config change.
- Per channel: `commercials` unset (every type), a list of types, a table of type = weight, or `false` (commercial-free). Unknown types fail validation and list the available ones. How-to at the top of `config/anjtv.example.toml`.
- Breaks are all commercials, weighted by type; with no commercial files, breaks use static filler and the build warns once per channel.
- No dead air: what's left of a slot after the last clip that fits plays static (`runtime/static_long.mp4`, made by `install.sh`).
- `anjtv-build --report [--json]`: files per type, and per channel commercial plays by type and dead air seconds.
- Verified on the local LXC: `make acceptance TARGET=local` passes (29 passed, 0 failed; later-phase tests pending).

## SPEC-001-PHASE-01: Folder-fed channels on the FieldStation42 fork (2026-12-06)
- anjtv runs as a fork of FieldStation42 (upstream `c313f7d`, MPL-2.0 kept); see `docs/upstream.md`.
- Secrets and settings come from `/etc/anjtv/anjtv.env` (`root:anjtv` 640); secret values are redacted from logs and errors. `.env.example` lists every variable.
- One SQLite database at `ANJTV_DB_PATH` holds FS42's tables and versioned `anjtv_` tables.
- Channel line-up in the database, seeded from `config/anjtv.toml`; `anjtv-build` validates it (errors name the channel and field), builds folder catalogues, FS42 station configs and 7-day schedules, with `--import`, `--export`, `--list-channels` and `--json`.
- Five starter channels (2–6) in `config/anjtv.example.toml`. Channels with no content, a missing folder, or outside their season stay listed and show the off-air pattern, or are hidden.
- Seasonal channels: `enabled`, yearly `availability` windows (may wrap the new year) and `when_inactive`, judged in `ANJTV_LOCAL_TIMEZONE`.
- Daily systemd timer keeps schedules 7 days ahead.
- Deployment: `scripts/dev/create-lxc.sh` (local LXC on a Mac), `scripts/proxmox/create-lxc.sh`, `scripts/deploy.sh local|staging|prod` with database backup and `--rollback`, and `make acceptance TARGET=local`. Steps in `docs/deployment.md`.
- Verified on the local LXC: `make acceptance TARGET=local` passes (22 passed; later-phase tests pending).
- No commercials yet: stations are commercial-free until PHASE-02.
