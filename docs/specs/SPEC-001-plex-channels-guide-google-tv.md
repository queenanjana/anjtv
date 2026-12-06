# SPEC-001: Plex-fed channels, commercials, Guide API and Google TV app (on a FieldStation42 fork)

- Status: In Review
- Author: Claude (for Anjana)
- Created: 2026-12-05T23:30:00.000Z
- PR: #1
- Approved by:
- Approved at:
- Requirements: adds REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007, REQ-008, REQ-009, REQ-010, REQ-011, REQ-012, REQ-013, REQ-014, REQ-015, REQ-016, REQ-017, REQ-018, REQ-019, REQ-020 · changes none · retires none
- Interfaces: `cli:station_42` · `cli:anjtv-build` · `cli:anjtv-sync` · `file:config/anjtv.toml` · `file:/etc/anjtv/anjtv.env` · `file:.env.example` · `file:confs/*.json` · `POST /v1/plex/webhooks` · `GET /v1/sync-runs/latest` · `GET /v1/channels` · `GET /v1/guide` · `GET /v1/channels/{channel_number}/now-playing` · `GET /v1/media/{media_id}` · `screen:Setup` · `screen:LiveTv` · `screen:ChannelBanner` · `screen:Guide` · `screen:NoSignal`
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
- WHEN the backend or its CLIs need a secret THE SYSTEM SHALL read it only from environment variables: `ANJTV_PLEX_URL`, `ANJTV_PLEX_TOKEN`, `ANJTV_API_KEY` and `ANJTV_WEBHOOK_SECRET`.
- WHEN running as a service THE SYSTEM SHALL load them from `/etc/anjtv/anjtv.env` (owner `root`, group `anjtv`, mode 640) via systemd `EnvironmentFile=`, running as the non-root `anjtv` user; WHEN a CLI runs THE SYSTEM SHALL load the same file by default, or another file given with `--env-file`, or none with `--no-env-file`.
- WHEN a required variable is missing THE SYSTEM SHALL exit non-zero with a message naming the missing variable.
- WHEN logging or returning errors THE SYSTEM SHALL never include any secret value.
- WHEN the repo is checked out THE SYSTEM SHALL document every variable in `.env.example` with empty values, and SHALL keep no secret values in tracked files (including FS42's `confs/main_config.json`, whose `api_key` is overridden by `ANJTV_API_KEY`).

#### REQ-004: API authentication
- WHEN a request to any `/v1/` endpoint lacks a valid API key (`ANJTV_API_KEY`) THE SYSTEM SHALL respond 401 with `application/problem+json`.
- WHEN Plex calls the webhook THE SYSTEM SHALL accept the separate webhook secret (`ANJTV_WEBHOOK_SECRET`) in the URL query instead (Plex can't send custom headers).

### Plex sync
#### REQ-005: Plex catalogue sync
- WHEN `anjtv-sync` runs THE SYSTEM SHALL select Plex items per channel using its rules (library plus any of: collection, label, genre, year range, show titles) and add them to that channel's catalogue with title, show, season/episode, year, summary and duration.
- WHEN a Plex file path matches a `path_map` entry THE SYSTEM SHALL use the mapped local path.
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
- WHEN `commercials.root` is set THE SYSTEM SHALL treat each subfolder as a commercial type named after the folder (e.g. `80s`, `toys`, `christmas`).
- WHEN video files are added to or removed from a type folder THE SYSTEM SHALL include or exclude them on the next build without any config change.

#### REQ-010: Per-channel commercial types
- WHEN a channel lists commercial types (a list, or a table of type → weight) THE SYSTEM SHALL fill its breaks only from those types, in proportion to the weights (equal if a list).
- WHEN a channel sets `commercials = false` THE SYSTEM SHALL schedule it commercial-free.
- WHEN a channel lists a type with no folder THE SYSTEM SHALL fail validation and list the available types.

#### REQ-011: Works with no commercials yet
- WHEN a channel's commercial types contain no files (or the root is unset) THE SYSTEM SHALL still build a gapless schedule, filling breaks with bumps or the channel's filler, and log a warning per channel.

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
- WHEN the id isn't a catalogued file THE SYSTEM SHALL respond 404 and never read paths outside the catalogue.

### Google TV app
#### REQ-016: First-run setup
- WHEN the app starts without a saved backend THE SYSTEM SHALL show a Setup screen to enter backend URL and API key, test the connection, and save them on the device only.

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

## Design
- **Repo layout:** FS42 history merged into `main` (`git remote add upstream https://github.com/shane-mason/FieldStation42`). New code in `anjtv/` (Python) and `tv-app/` (Android). FS42 files edited only where needed, to keep upstream merges easy.
- **Plex → FS42 bridge:** `anjtv-sync` queries Plex and writes a per-channel catalogue folder of symlinks (`catalog/<channel>/<tag>/…` → `/media/...`) plus FS42 `.nfo` sidecars from Plex metadata. FS42's existing catalogue/scheduler then runs unchanged. Commercials use the same trick: a per-channel `commercial_dir` of symlinks built from the chosen types and weights.
- **Config (`config/anjtv.toml`, TOML so no new parser dependency):**
  ```toml
  [plex]
  # URL and token come from ANJTV_PLEX_URL / ANJTV_PLEX_TOKEN, never this file
  path_map = [{ plex = "/data/media", local = "/media" }]

  [commercials]
  root = "/media/commercials"        # every subfolder is a commercial type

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
- **API:** FastAPI routes added to FS42's server under `/v1/`; RFC 9457 errors; API key header `X-API-Key`; webhook at `POST /v1/plex/webhooks?key=<webhook_secret>`.
- **CLIs (scriptable, used by tests):**
  - `anjtv-build [--config PATH] [--out DIR] [--days N] [--list-channels] [--report] [--json]`: validate config, generate station configs, build catalogue and schedule; `--report` prints per-channel commercial plays by type and gap seconds.
  - `anjtv-sync [--json] [--no-env-file] [--exclude-title TITLE]`: Plex sync; `--json` prints per-channel items and skipped files; `--exclude-title` is a test-only override to simulate removal.
- **Data model:** no new database; reuse FS42's SQLite catalogue and schedule files. `media_id` is a stable hash of the catalogued path.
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
  - Stream through Plex directly from the app: rejected for v1 (puts Plex token on the device; more moving parts).
  - YAML config: rejected (extra dependency; TOML is in Python's standard library).

## Test Plan
Acceptance tests are black-box (HTTP API, CLI, generated files, TV app UI), pending until implemented. Base URL, keys and Plex test library come from env (`ACCEPTANCE_BASE_URL`, `ACCEPTANCE_API_KEY`, `ACCEPTANCE_WEBHOOK_SECRET`, `ACCEPTANCE_CONFIG_DIR`, `ACCEPTANCE_ANDROID_SERIAL`). A short generated test clip (`tests/acceptance/fixtures/commercial_30s.mp4`, ffmpeg test pattern) is added with the implementation. TV app tests will drive the app via adb (tool chosen at implementation: Maestro or UI Automator).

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
