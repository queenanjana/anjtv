# SPEC-001: Plex-fed channels, commercials, Guide API and Google TV app (on a FieldStation42 fork)

- Status: In Review
- Author: Claude (for Anjana)
- Created: 2026-12-05T23:30:00.000Z
- PR: #1
- Approved by:
- Approved at:
- Requirements: adds REQ-001 to REQ-026 · changes none · retires none
- Interfaces: `cli:station_42` · `cli:anjtv-build` · `cli:anjtv-sync` · `file:config/anjtv.toml` · `file:/etc/anjtv/anjtv.env` · `file:.env.example` · `file:/var/lib/anjtv/anjtv.db` · `table:anjtv_channels` · `table:anjtv_media_items` · `table:anjtv_sync_runs` · `table:anjtv_devices` · `table:anjtv_device_pairings` · `POST /v1/device-pairings` · `GET /v1/device-pairings` · `GET /v1/device-pairings/{pairing_id}` · `POST /v1/device-pairings/{pairing_id}/approval` · `GET /v1/devices` · `DELETE /v1/devices/{device_id}` · `screen:DevicesAdmin` · `cli:anjtv-device-cert` · `file:confs/*.json` · `POST /v1/plex/webhooks` · `GET /v1/sync-runs/latest` · `GET /v1/channels` · `GET /v1/guide` · `GET /v1/channels/{channel_number}/now-playing` · `GET /v1/media/{media_id}` · `screen:Setup` · `screen:LiveTv` · `screen:ChannelBanner` · `screen:Guide` · `screen:NoSignal`
- Supersedes: none

## Problem / Goal
- Anjana wants a 90s-style cable TV service built from their Plex library, watched on Google TV.
- FieldStation42 (FS42, MPL-2.0) already does channel scheduling, commercial breaks and bumps from folders, but has no Plex support, no client for Google TV and only a passive guide.
- Outcome: 5 always-on channels fed by Plex, commercials that are trivially easy to configure, and a Google TV app with live-style tuning and a navigable cable-box Guide.

## Scope
- In:
  - Fork FS42 into this repo as the backend (keep upstream as a git remote).
  - One human-friendly config file (`config/anjtv.toml`) for channels, Plex rules and commercials; it generates FS42 station configs.
  - Plex sync (plexapi) with Plex Pass webhook refresh plus a nightly fallback.
  - Commercials by folder: one root, each subfolder is a "type", channels pick types.
  - JSON API for channels, Guide, now-playing and media streaming.
  - Google TV app (Kotlin, Compose for TV, Media3), sideloaded.
  - 5 starter channels; local dev on macOS (see `docs/dev/local-dev-mac.md`).
  - One SQLite database in the container for channels, Plex metadata, schedules and devices.
  - Media locations set in `anjtv.env`.
  - Client access control: device pairing with per-device tokens, tailnet-only remote access, optional mutual TLS for self-built boxes.
- Out (later specs):
  - LLM features (likely local model).
  - Transcoding (files must be playable by Google TV as-is; see Risks).
  - Play Store release, Chromecast/Pi/embedded clients, remote (outside home) access.
  - FS42's mpv/TV-output player stays available but isn't the target.

## Requirements & Acceptance Criteria

### Platform
#### REQ-001: FieldStation42 fork baseline
- WHEN the backend starts THE SYSTEM SHALL serve FS42's existing web console and API on port 4242.
- WHEN upstream FS42 releases changes THE SYSTEM SHALL allow merging them from an `upstream` git remote, with anjtv code kept in its own `anjtv/` package and FS42's MPL-2.0 licence retained.

#### REQ-002: Single channel config file
- WHEN `anjtv-build` runs with a valid `config/anjtv.toml` THE SYSTEM SHALL generate one FS42 station config per channel and build its catalogue and schedule.
- WHEN the config is invalid (missing field, duplicate channel number, unknown commercial type) THE SYSTEM SHALL exit non-zero with a message naming the channel and field, and change nothing.

#### REQ-003: Secrets stay out of the repo
- WHEN the backend or its CLIs need a secret THE SYSTEM SHALL read it only from environment variables: `ANJTV_PLEX_URL`, `ANJTV_PLEX_TOKEN`, `ANJTV_API_KEY` (admin key) and `ANJTV_WEBHOOK_SECRET`. Non-secret deployment settings (REQ-025, REQ-026, REQ-023) live in the same file.
- WHEN running as a service THE SYSTEM SHALL load them from `/etc/anjtv/anjtv.env` (owner `root`, group `anjtv`, mode 640) via systemd `EnvironmentFile=`, running as the non-root `anjtv` user; WHEN a CLI runs THE SYSTEM SHALL load the same file by default, or another file given with `--env-file`, or none with `--no-env-file`.
- WHEN a required variable is missing THE SYSTEM SHALL exit non-zero with a message naming the missing variable.
- WHEN logging or returning errors THE SYSTEM SHALL never include any secret value.
- WHEN the repo is checked out THE SYSTEM SHALL document every variable in `.env.example` with empty values, and SHALL keep no secret values in tracked files (including FS42's `confs/main_config.json`, whose `api_key` is overridden by `ANJTV_API_KEY`).

#### REQ-004: API authentication
- WHEN a request to a client endpoint (`/v1/channels`, `/v1/guide`, `/v1/channels/…`, `/v1/media/…`) lacks a valid, unrevoked device token (`Authorization: Bearer`, REQ-021) THE SYSTEM SHALL respond 401 with `application/problem+json`.
- WHEN a request to an admin endpoint (`/v1/devices`, `GET /v1/device-pairings`, `/v1/device-pairings/{pairing_id}/approval`, `/v1/sync-runs/…`) or the web console lacks the admin key (`ANJTV_API_KEY`) THE SYSTEM SHALL respond 401 with problem details; a device token SHALL NOT grant admin access.
- WHEN Plex calls the webhook THE SYSTEM SHALL accept the separate webhook secret (`ANJTV_WEBHOOK_SECRET`) in the URL query instead (Plex can't send custom headers).
- WHEN storing device tokens THE SYSTEM SHALL keep only a hash of each token.

### Plex sync
#### REQ-005: Plex catalogue sync
- WHEN `anjtv-sync` runs THE SYSTEM SHALL select Plex items per channel using its rules (library plus any of: collection, label, genre, year range, show titles) and add them to that channel's catalogue with title, show, season/episode, year, summary and duration.
- WHEN a Plex file path starts with a prefix in `ANJTV_PLEX_PATH_MAP` THE SYSTEM SHALL use the mapped local path (REQ-026).
- WHEN a selected item's file isn't readable locally THE SYSTEM SHALL skip it and report it in the sync summary.
- WHEN items are removed from Plex or no longer match THE SYSTEM SHALL drop them from the catalogue on the next sync.

#### REQ-006: Automatic refresh
- WHEN Plex sends a `library.new` webhook THE SYSTEM SHALL respond 204 and run a sync plus schedule rebuild within 10 minutes, batching webhooks that arrive close together.
- WHEN any other webhook event arrives THE SYSTEM SHALL respond 204 and do nothing.
- WHEN no webhook has arrived THE SYSTEM SHALL still run a sync nightly.
- WHEN a client calls `GET /v1/sync-runs/latest` THE SYSTEM SHALL return the last sync's `started_at`, `trigger` (`webhook`, `nightly` or `manual`), total `run_count` and `next_scheduled_at`.

### Channels and scheduling
#### REQ-007: Starter channels
- WHEN the example config is used THE SYSTEM SHALL provide these channels (numbers editable):
  - 2 · Sitcom Gold (70s/80s/90s sitcoms) · 3 · Star Trek (any series) · 4 · Christmas Movies · 5 · Christmas Specials · 6 · Reality TV
- WHEN a channel's rules match no Plex items THE SYSTEM SHALL keep the channel listed and show it as off-air rather than fail the build.

#### REQ-008: Continuous schedule
- WHEN a schedule is built THE SYSTEM SHALL cover every channel gaplessly for at least the next 7 days, and rebuild daily to keep 7 days ahead.
- WHEN a channel uses episodic content THE SYSTEM SHALL start programs on 30-minute boundaries (or the channel's `slot_minutes`) and fill the remainder with commercials and bumps.
- WHEN a channel uses movies THE SYSTEM SHALL start each movie on a 30-minute boundary and fill to the next boundary.

### Commercials
#### REQ-009: Commercial library by folder
- WHEN `ANJTV_COMMERCIALS_DIR` is set THE SYSTEM SHALL treat each subfolder as a commercial type named after the folder (e.g. `80s`, `toys`, `christmas`).
- WHEN video files are added to or removed from a type folder THE SYSTEM SHALL include or exclude them on the next build without any config change.

#### REQ-010: Per-channel commercial types
- WHEN a channel lists commercial types (a list, or a table of type → weight) THE SYSTEM SHALL fill its breaks only from those types, in proportion to the weights (equal if a list).
- WHEN a channel sets `commercials = false` THE SYSTEM SHALL schedule it commercial-free.
- WHEN a channel lists a type with no folder THE SYSTEM SHALL fail validation and list the available types.

#### REQ-011: Works with no commercials yet
- WHEN a channel's commercial types contain no files (or `ANJTV_COMMERCIALS_DIR` is unset) THE SYSTEM SHALL still build a gapless schedule, filling breaks with bumps or the channel's filler, and log a warning per channel.

### Backend API (JSON, snake_case, UTC timestamps with ms)
#### REQ-012: Channel list
- WHEN a client calls `GET /v1/channels` THE SYSTEM SHALL return every channel with `channel_number`, `name`, and `is_on_air`, sorted by channel number.

#### REQ-013: Guide data
- WHEN a client calls `GET /v1/guide?start_time=<ISO UTC>&hours=<1..24>` THE SYSTEM SHALL return, per channel, the programs overlapping that window with `title`, `show_title`, `season_number`, `episode_number`, `year`, `summary`, `start_time`, `end_time` (commercial breaks folded into the program).
- WHEN `hours` is outside 1–24 or `start_time` lacks a zone marker THE SYSTEM SHALL respond 400 with problem details.

#### REQ-014: Now playing / tune
- WHEN a client calls `GET /v1/channels/{channel_number}/now-playing` THE SYSTEM SHALL return the segment airing now (program part, commercial or bump) with `media_url`, `offset_ms` into the file, `segment_end_time`, the current program, and the next 10 upcoming segments.
- WHEN the channel number doesn't exist THE SYSTEM SHALL respond 404 with problem details.

#### REQ-015: Media streaming
- WHEN a client requests `GET /v1/media/{media_id}` for a catalogued file THE SYSTEM SHALL stream it with HTTP range support (206 for range requests).
- WHEN the id isn't a catalogued file THE SYSTEM SHALL respond 404 and never read paths outside the catalogue or outside `ANJTV_MEDIA_DIRS` / `ANJTV_COMMERCIALS_DIR`.

### Google TV app
#### REQ-016: First-run setup and pairing
- WHEN the app starts without a saved backend THE SYSTEM SHALL show a Setup screen to enter the backend address (LAN IP or tailnet name), then request pairing and show the pairing code on screen.
- WHEN the admin approves the code THE SYSTEM SHALL receive its device token, store it encrypted with an Android Keystore key, and tune live TV without further input.
- WHEN the token is rejected (revoked) THE SYSTEM SHALL return to the Setup screen.

#### REQ-017: Live tuning
- WHEN the app opens or a channel is tuned THE SYSTEM SHALL start playback at the live position (within 2 seconds of the schedule) and keep playing across segment boundaries without returning to a menu.
- WHEN the app reopens THE SYSTEM SHALL tune the last watched channel.

#### REQ-018: Changing channels
- WHEN the user presses CH+/CH− or D-pad up/down THE SYSTEM SHALL tune the next/previous channel; WHEN the user types digits THE SYSTEM SHALL tune that channel after a 2-second pause.
- WHEN a channel is tuned THE SYSTEM SHALL show a banner for 5 seconds with channel number, name, program title and start–end time.

#### REQ-019: Navigable Guide
- WHEN the user opens the Guide (Guide/Menu button or OK on live TV) THE SYSTEM SHALL show a cable-box grid: channels as rows, 30-minute columns, 3 hours visible, current time marked, scrollable up to 24 hours ahead.
- WHEN the user selects a program airing now THE SYSTEM SHALL tune that channel; WHEN it's a future program THE SYSTEM SHALL show its details.

#### REQ-020: No signal
- WHEN the backend is unreachable or a stream fails THE SYSTEM SHALL show a retro "technical difficulties" screen and retry automatically every 10 seconds.

### Client access control
#### REQ-021: Device pairing
- WHEN a client calls `POST /v1/device-pairings` THE SYSTEM SHALL return a `pairing_id` and a 6-character `pairing_code` that expires after 10 minutes; at most 5 open pairings at once and 10 requests per minute per source address.
- WHEN the admin calls `GET /v1/device-pairings` THE SYSTEM SHALL list open pairings with their codes and expiry.
- WHEN the admin approves a code in the web console (`screen:DevicesAdmin`, `POST /v1/device-pairings/{pairing_id}/approval` with a `device_name`) THE SYSTEM SHALL create the device and make its token available once via `GET /v1/device-pairings/{pairing_id}`.
- WHEN a code is expired, unknown or already used THE SYSTEM SHALL refuse approval with problem details.

#### REQ-022: Device management
- WHEN the admin calls `GET /v1/devices` THE SYSTEM SHALL list each device's `device_id`, `device_name`, `created_at`, `last_seen_at` and `last_seen_address`.
- WHEN a device makes an authenticated request THE SYSTEM SHALL update its `last_seen_at` (at most once a minute).
- WHEN the admin calls `DELETE /v1/devices/{device_id}` THE SYSTEM SHALL revoke it, and that device's next request SHALL get 401.

#### REQ-023: Network exposure
- WHEN the backend starts THE SYSTEM SHALL listen only on the addresses in `ANJTV_BIND_ADDRESSES` (e.g. the LAN IP and the container's tailnet IP), never on a router-forwarded port.
- WHEN deployed with Tailscale THE SYSTEM SHALL be tagged `tag:anjtv-server` and documented ACLs SHALL allow only `tag:anjtv-client` devices and named friends' devices to reach it, on its service port only.
- WHEN reached over the tailnet THE SYSTEM SHALL be served over HTTPS via `tailscale serve` (valid `*.ts.net` certificate).

#### REQ-024: Optional mutual TLS for self-built boxes
- WHEN `ANJTV_CLIENT_CA_FILE` is set THE SYSTEM SHALL serve an additional TLS listener (`ANJTV_MTLS_ADDRESS`) that requires a client certificate signed by that CA, in addition to the device token.
- WHEN the admin runs `anjtv-device-cert issue <device_name>` THE SYSTEM SHALL create a client key and certificate signed by the anjtv CA; `anjtv-device-cert revoke <device_name>` SHALL make that certificate fail the handshake.

### Storage and media locations
#### REQ-025: Local SQLite database
- WHEN the backend starts THE SYSTEM SHALL use one SQLite file at `ANJTV_DB_PATH` (default `/var/lib/anjtv/anjtv.db`, owned by `anjtv`) for FS42's own tables (unchanged) and anjtv's tables prefixed `anjtv_` (channels, Plex media items, sync runs, devices, pairings).
- WHEN `anjtv-build` succeeds THE SYSTEM SHALL write the channels from `config/anjtv.toml` to `anjtv_channels`, so the database always reflects the current channel line-up.
- WHEN a sync runs THE SYSTEM SHALL store each item's Plex metadata (rating key, title, show, season, episode, year, summary, duration, local path) in `anjtv_media_items`.

#### REQ-026: Media locations from the env file
- WHEN the backend starts THE SYSTEM SHALL read media locations from `anjtv.env`: `ANJTV_MEDIA_DIRS` (colon-separated folders anjtv may read), `ANJTV_COMMERCIALS_DIR` and `ANJTV_PLEX_PATH_MAP` (`plex_prefix=local_prefix` pairs, `;`-separated).
- WHEN a configured media folder doesn't exist or isn't readable THE SYSTEM SHALL log an error naming it and mark affected channels off-air instead of failing.
- WHEN a Plex path maps outside `ANJTV_MEDIA_DIRS` THE SYSTEM SHALL skip the item and report it in the sync summary.

## Design
- **Repo layout:** FS42 history merged into `main` (`git remote add upstream https://github.com/shane-mason/FieldStation42`). New code in `anjtv/` (Python) and `tv-app/` (Android). FS42 files edited only where needed, to keep upstream merges easy.
- **Plex → FS42 bridge:** `anjtv-sync` queries Plex and writes a per-channel catalogue folder of symlinks (`catalog/<channel>/<tag>/…` → `/media/...`) plus FS42 `.nfo` sidecars from Plex metadata. FS42's existing catalogue/scheduler then runs unchanged. Commercials use the same trick: a per-channel `commercial_dir` of symlinks built from the chosen types and weights.
- **Config (`config/anjtv.toml`, TOML so no new parser dependency):**
  ```toml
  # Plex URL/token, media folders, commercials folder and path map come from anjtv.env
  # (ANJTV_MEDIA_DIRS, ANJTV_COMMERCIALS_DIR, ANJTV_PLEX_PATH_MAP); this file is only channels.

  [[channels]]
  number = 2
  name = "Sitcom Gold"
  plex = { library = "TV Shows", collection = "anjtv: Sitcoms" }
  slot_minutes = 30
  commercials = ["70s", "80s", "90s"]

  [[channels]]
  number = 4
  name = "Christmas Movies"
  plex = { library = "Movies", collection = "anjtv: Christmas Movies" }
  commercials = { christmas = 3, "90s" = 1 }   # weights
  ```
  - Recommended way to pick content: a Plex Collection per channel (curated in the Plex UI). Genre/year/label/title rules also work.
- **Secrets:** one file, `/etc/anjtv/anjtv.env` (root:anjtv, 640), holds all four secrets; systemd units use `EnvironmentFile=/etc/anjtv/anjtv.env` and `User=anjtv`. The anjtv layer sets FS42's API key from `ANJTV_API_KEY` at startup, so `main_config.json` never holds it. `.env.example` at the repo root lists the variables with empty values (added with the implementation; the requirements gate treats it as an implementation file).
- **API:** FastAPI routes added to FS42's server under `/v1/`; RFC 9457 errors; client auth `Authorization: Bearer <device token>`; admin auth header `X-API-Key`; webhook at `POST /v1/plex/webhooks?key=<webhook_secret>`.
- **CLIs (scriptable, used by tests):**
  - `anjtv-build [--config PATH] [--out DIR] [--days N] [--list-channels] [--report] [--json]`: validate config, generate station configs, build catalogue and schedule; `--report` prints per-channel commercial plays by type and gap seconds.
  - `anjtv-sync [--json] [--no-env-file] [--exclude-title TITLE]`: Plex sync; `--json` prints per-channel items and skipped files; `--exclude-title` is a test-only override to simulate removal.
- **Data model:** one SQLite file (`ANJTV_DB_PATH`, default `/var/lib/anjtv/anjtv.db`). FS42 already uses SQLite (`catalog_entries`, `file_meta`, `break_points`, `chapter_points`, `liquid_blocks` schedules, sequences); its `db_path` setting is pointed at this file and its tables stay as FS42 defines them. anjtv adds `anjtv_channels`, `anjtv_media_items`, `anjtv_sync_runs`, `anjtv_devices` (token hash, name, last seen, revoked_at) and `anjtv_device_pairings`, created and migrated by anjtv's own versioned migrations. `media_id` is a stable hash of the catalogued path. `*.db` is git-ignored.
- **Media locations (`anjtv.env`):**
  ```
  ANJTV_MEDIA_DIRS=/mnt/media:/mnt/nas2
  ANJTV_COMMERCIALS_DIR=/mnt/media/commercials
  ANJTV_PLEX_PATH_MAP=/data/media=/mnt/media
  ```
  Media on another container or a NAS is mounted into the anjtv container read-only (Proxmox bind mount, NFS or SMB); anjtv never reaches into another container directly.
- **Client access, in layers:**
  1. Network: no router port forwarding. Remote access only over the existing tailnet; the anjtv container joins it as `tag:anjtv-server`; Tailscale ACLs (grants) allow `tag:anjtv-client` and invited friends' devices to reach only that port. HTTPS via `tailscale serve`.
  2. Device: pairing code shown on the TV, approved and named by the admin in the web console; per-device bearer token (Android Keystore on Google TV; root-only file, mode 600, on Linux boxes); revocable; last-seen tracking. MAC-address gating is deliberately not used (spoofable, and Android randomizes MACs).
  3. Optional mutual TLS for self-built Linux boxes (`anjtv-device-cert`).
  4. Admin: `ANJTV_API_KEY` only for the web console and admin endpoints.
- **Pairing flow:** `POST /v1/device-pairings` and `GET /v1/device-pairings/{pairing_id}` are the only unauthenticated client endpoints (rate-limited); approval returns 201; re-approval 409.
- **Joining the tailnet per client type:**
  - Google TV: the official Tailscale Android TV app (sign in by QR or code, then tag the device `tag:anjtv-client` in the admin console). The anjtv app doesn't embed Tailscale in v1 (see Alternatives).
  - Linux box / Pi: `tailscale up --auth-key=<tagged, single-use pre-auth key> --advertise-tags=tag:anjtv-client`; the key is used once and not stored.
  - ESP32: not a playback client (no capacity to decode TV-resolution video); no tailnet support planned.
- **TV app:** Kotlin, Compose for TV, Media3 ExoPlayer playlist built from `now-playing` (current + next segments), seek to `offset_ms`, refresh before the list runs out. Settings in DataStore. Sideloaded debug/release APK.
- **New dependencies (need approval with this spec):** `plexapi` (Python); Android: Compose for TV, Media3, Ktor or Retrofit client.

## Risks, Open Questions, Alternatives Considered
- Open questions for Anjana:
  - Is the production host Proxmox? (Affects bind-mount and install steps.)
  - Christmas channels: run year-round, or only Nov–Dec (off-air or alternate content otherwise)? Default: year-round.
  - Are Plex Collections OK as the channel selector? (Needs 5 collections created in Plex.)
  - Channel numbers 2–6 OK?
- Risks:
  - Codecs: Google TV can't play every file (e.g. some AVI/DivX, DTS audio). No transcoding in v1; the sync report will flag likely-unplayable files. Fallback later: Plex transcode URL proxied by the backend.
  - Clock accuracy: app and backend both need NTP; live offset tolerance 2 s.
  - FS42 internals may change upstream; keeping anjtv in its own package limits conflicts.
  - Prod is likely x86-64, dev is ARM64; acceptance tests run in both.
- Alternatives:
  - Start fresh instead of forking FS42: rejected (Anjana chose fork).
  - Embed Tailscale in the anjtv TV app (libtailscale / tsnet via gomobile): possible, since it runs in userspace without the VPN slot, but adds a Go toolchain, a much bigger APK and a second Tailscale client to maintain. Deferred; the official Android TV app does the same job.
  - MAC-address allow-list: rejected (spoofable; randomized on Android).
  - ESP32 on the tailnet via the unofficial MicroLink component: rejected for now (third-party, little adoption, and an ESP32 can't play the video anyway).
  - Stream through Plex directly from the app: rejected for v1 (puts Plex token on the device; more moving parts).
  - YAML config: rejected (extra dependency; TOML is in Python's standard library).

## Test Plan
Acceptance tests are black-box (HTTP API, CLI, generated files, TV app UI), pending until implemented. Base URL, keys and Plex test library come from env (`ACCEPTANCE_BASE_URL`, `ACCEPTANCE_DEVICE_TOKEN`, `ACCEPTANCE_ADMIN_KEY`, `ACCEPTANCE_WEBHOOK_SECRET`, `ACCEPTANCE_CONFIG_DIR`, `ACCEPTANCE_ANDROID_SERIAL`). A short generated test clip (`tests/acceptance/fixtures/commercial_30s.mp4`, ffmpeg test pattern) is added with the implementation. TV app tests will drive the app via adb (tool chosen at implementation: Maestro or UI Automator).

| Requirement | Acceptance test (tests/acceptance/…) | Unit tests (added during build) |
|---|---|---|
| REQ-001 | `platform/test_fs42_baseline.py` | |
| REQ-002 | `platform/test_config_build.py` | |
| REQ-003 | `platform/test_secrets.py` | |
| REQ-004 | `api/test_auth.py` | |
| REQ-005 | `plex/test_sync.py` | |
| REQ-006 | `plex/test_webhooks.py` | |
| REQ-007 | `channels/test_starter_channels.py` | |
| REQ-008 | `channels/test_schedule.py` | |
| REQ-009 | `commercials/test_commercial_library.py` | |
| REQ-010 | `commercials/test_channel_commercial_types.py` | |
| REQ-011 | `commercials/test_no_commercials.py` | |
| REQ-012 | `api/test_channels.py` | |
| REQ-013 | `api/test_guide.py` | |
| REQ-014 | `api/test_now_playing.py` | |
| REQ-015 | `api/test_media.py` | |
| REQ-016 | `tv_app/test_setup.py` | |
| REQ-017 | `tv_app/test_live_tuning.py` | |
| REQ-018 | `tv_app/test_channel_change.py` | |
| REQ-019 | `tv_app/test_guide.py` | |
| REQ-020 | `tv_app/test_no_signal.py` | |
| REQ-021 | `access/test_device_pairing.py` | |
| REQ-022 | `access/test_device_management.py` | |
| REQ-023 | `access/test_network_exposure.py` | |
| REQ-024 | `access/test_mtls.py` | |
| REQ-025 | `platform/test_database.py` | |
| REQ-026 | `platform/test_media_locations.py` | |

## Regression Impact
| Tier | Test | Covers | Originally asserted | Why it fails / risk | Decision (update / retire / keep) |
|---|---|---|---|---|---|
| — | None | — | — | First spec; no existing requirements or acceptance tests | — |

Tier 2 review: no existing requirements to compare (req_impact.py: "No candidates"). Its At-risk list contains only this spec's own new pending tests; `main` has no regression tests yet. FS42's own upstream tests (`test/`) are run as an extra check after the fork.

Post-implementation check: (after build)

## Rollout / Migration
1. Merge FS42 into `main` (separate PR after approval).
2. Build backend + sync; verify locally on the Mac (Lima + Incus).
3. Build TV app; test on emulator, then a real Google TV.
4. Create the production Debian LXC beside Plex, bind-mount media read-only, add `/etc/anjtv/anjtv.env`, enable systemd services, add the webhook URL in Plex.
