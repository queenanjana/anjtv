# Requirements: anjtv

- Last updated: 2026-12-14T18:00:00.000Z

What the application does now. Every functionality or behaviour change updates this file in the same change.
See `.claude/rules/dev-standards/requirements-specs.md` for the workflow.

- IDs (`REQ-NNN`) are stable and never reused.
- Status: `Proposed` (in a spec that is under review or approved, not yet built; its spec's status says which) · `Implemented` · `Retired` (kept for history).
- Acceptance criteria use EARS style: `WHEN <trigger> THE SYSTEM SHALL <response>`.
- `Interfaces` is required: every endpoint (`METHOD /path`), `screen:`, `cli:`, `field:`, `table:`, `event:` or `file:` the requirement touches, each in backticks.

## Platform

### REQ-001: FieldStation42 fork baseline
- Status: Proposed
- Acceptance criteria:
  - WHEN the backend starts THE SYSTEM SHALL serve FS42's existing web console and API on port 4242.
  - WHEN upstream FS42 releases changes THE SYSTEM SHALL allow merging them from an `upstream` git remote, with anjtv code kept in its own `anjtv/` package and FS42's MPL-2.0 licence retained.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/platform/test_fs42_baseline.py` (acceptance, pending)
- Interfaces: `cli:station_42` · `GET /summary`

### REQ-002: Single channel config file
- Status: Proposed
- Acceptance criteria:
  - WHEN `anjtv-build` runs with a valid `config/anjtv.toml` THE SYSTEM SHALL generate one FS42 station config per channel and build its catalogue and schedule.
  - WHEN the config is invalid (missing field, duplicate channel number, unknown commercial type) THE SYSTEM SHALL exit non-zero with a message naming the channel and field, and change nothing.
  - WHEN the database has no channels THE SYSTEM SHALL seed the line-up from `config/anjtv.toml`; after that the database (edited via the admin console, REQ-029) is the source of truth.
  - WHEN `anjtv-build --import PATH` runs THE SYSTEM SHALL validate the file and replace the line-up; WHEN `anjtv-build --export PATH` runs THE SYSTEM SHALL write the current line-up in the same TOML format.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/platform/test_config_build.py` (acceptance, pending)
- Interfaces: `cli:anjtv-build` · `file:config/anjtv.toml` · `file:confs/*.json` · `table:anjtv_channels`

### REQ-003: Secrets stay out of the repo
- Status: Proposed (SPEC-001 not finished; SPEC-005's change released in `release-2026-12-14.1`)
- Acceptance criteria:
  - WHEN the backend or its CLIs need a secret THE SYSTEM SHALL read it only from environment variables: `ANJTV_PLEX_URL`, `ANJTV_PLEX_TOKEN`, `ANJTV_API_KEY` (admin key), `ANJTV_WEBHOOK_SECRET` and `ANJTV_SMTP_PASSWORD`. Non-secret deployment settings (REQ-025, REQ-026, REQ-023, and the invite email settings `ANJTV_SMTP_HOST`, `ANJTV_SMTP_PORT`, `ANJTV_SMTP_USERNAME`, `ANJTV_SMTP_FROM` of REQ-033, and `ANJTV_ADMIN_EMAIL` of REQ-035) live in the same file.
  - WHEN running as a service THE SYSTEM SHALL load them from `/etc/anjtv/anjtv.env` (owner `root`, group `anjtv`, mode 640) via systemd `EnvironmentFile=`, running as the non-root `anjtv` user; WHEN a CLI runs THE SYSTEM SHALL load the same file by default, or another file given with `--env-file`, or none with `--no-env-file`.
  - WHEN a required variable is missing THE SYSTEM SHALL exit non-zero with a message naming the missing variable.
  - WHEN logging or returning errors THE SYSTEM SHALL never include any secret value.
  - WHEN the repo is checked out THE SYSTEM SHALL document every variable in `.env.example` with empty values, and SHALL keep no secret values in tracked files (including FS42's `confs/main_config.json`, whose `api_key` is overridden by `ANJTV_API_KEY`).
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md) · [SPEC-005](specs/SPEC-005-email-invites.md)
- Tests: `tests/acceptance/platform/test_secrets.py` (acceptance, pending)
- Interfaces: `file:/etc/anjtv/anjtv.env` · `file:.env.example` · `cli:anjtv-sync` · `cli:anjtv-build` · `cli:station_42`

### REQ-004: API authentication
- Status: Proposed (SPEC-001 not finished; SPEC-005's change released in `release-2026-12-14.1`)
- Acceptance criteria:
  - WHEN a request to a client endpoint (`/v1/channels`, `/v1/guide`, `/v1/channels/…`, `/v1/media/…`) lacks a valid, unrevoked device token (`Authorization: Bearer`, REQ-021) THE SYSTEM SHALL respond 401 with `application/problem+json`. The device's own sign-up endpoints (`POST /v1/device-pairings`, `GET /v1/device-pairings/{pairing_id}`, `POST /v1/invite-redemptions`, `POST /v1/code-requests`) need no token and are rate limited instead (REQ-021, REQ-034, REQ-036). The account endpoints (`/v1/me…`, REQ-037) need a device token and act only for that device's user.
  - WHEN a request to an admin endpoint (`/v1/admin/…`, `/v1/devices`, `GET /v1/device-pairings`, `/v1/device-pairings/{pairing_id}/approval`, `/v1/invites/…`, `/v1/users/…`, `/v1/sync-runs/…`) or the web console lacks the admin key (`ANJTV_API_KEY`) THE SYSTEM SHALL respond 401 with problem details; a device token SHALL NOT grant admin access.
  - WHEN Plex calls the webhook THE SYSTEM SHALL accept the separate webhook secret (`ANJTV_WEBHOOK_SECRET`) in the URL query instead (Plex can't send custom headers).
  - WHEN storing device tokens THE SYSTEM SHALL keep only a hash of each token.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md) · [SPEC-005](specs/SPEC-005-email-invites.md)
- Tests: `tests/acceptance/api/test_auth.py` (acceptance, pending), `tests/acceptance/access/test_invites.py::test_req033_admin_key_required` (acceptance), `tests/unit/test_invites_api.py` (unit)
- Interfaces: `GET /v1/channels` · `GET /v1/guide` · `GET /v1/channels/{channel_number}/now-playing` · `GET /v1/media/{media_id}` · `POST /v1/plex/webhooks` · `GET /v1/devices` · `GET /v1/sync-runs/latest` · `table:anjtv_devices` · `GET /v1/invites` · `POST /v1/invites` · `POST /v1/invite-redemptions` · `GET /v1/users` · `POST /v1/users` · `POST /v1/code-requests` · `GET /v1/me`

## Plex sync

### REQ-005: Plex catalogue sync
- Status: Proposed
- Acceptance criteria:
  - WHEN `anjtv-sync` runs THE SYSTEM SHALL select items per channel using its rules: any combination of Plex library, collection, label, genre, year range, exact titles, title patterns, a folder under `ANJTV_MEDIA_DIRS`, or anjtv categories (REQ-028); an item matching any rule is included unless it matches an exclude rule, and add them to that channel's catalogue with title, show, season/episode, year, summary and duration.
  - WHEN a channel has `title_patterns` (case-insensitive, `*` wildcards, matched against show title for episodes and title for movies, e.g. `Star Trek*`) THE SYSTEM SHALL include every matching item; `exclude_title_patterns` SHALL remove matches.
  - WHEN a Plex file path starts with a prefix in `ANJTV_PLEX_PATH_MAP` THE SYSTEM SHALL use the mapped local path (REQ-026).
  - WHEN a selected item's file isn't readable locally THE SYSTEM SHALL skip it and report it in the sync summary.
  - WHEN items are removed from Plex or no longer match THE SYSTEM SHALL drop them from the catalogue on the next sync.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/plex/test_sync.py` (acceptance, pending)
- Interfaces: `cli:anjtv-sync` · `file:config/anjtv.toml` · `file:/etc/anjtv/anjtv.env` · `table:anjtv_media_items` · `table:file_meta`

### REQ-006: Automatic refresh
- Status: Proposed
- Acceptance criteria:
  - WHEN Plex sends a `library.new` webhook THE SYSTEM SHALL respond 204 and run a sync plus schedule rebuild within 10 minutes, batching webhooks that arrive close together.
  - WHEN any other webhook event arrives THE SYSTEM SHALL respond 204 and do nothing.
  - WHEN no webhook has arrived THE SYSTEM SHALL still run a sync nightly.
  - WHEN a client calls `GET /v1/sync-runs/latest` THE SYSTEM SHALL return the last sync's `started_at`, `trigger` (`webhook`, `nightly` or `manual`), total `run_count` and `next_scheduled_at`.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/plex/test_webhooks.py` (acceptance, pending)
- Interfaces: `POST /v1/plex/webhooks` · `GET /v1/sync-runs/latest` · `cli:anjtv-sync`

## Channels and scheduling

### REQ-007: Starter channels
- Status: Proposed
- Acceptance criteria:
  - WHEN the example config is used THE SYSTEM SHALL provide these initial channels (numbers and names editable; more can be added any time in the admin console):
    - 2 · Sitcom Gold (70s/80s/90s sitcoms) · 3 · Star Trek (any series) · 4 · Christmas Movies · 5 · Christmas Specials · 6 · Reality TV
  - WHEN a channel's rules match no Plex items THE SYSTEM SHALL keep the channel listed and show it as off-air rather than fail the build.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/channels/test_starter_channels.py` (acceptance, pending)
- Interfaces: `file:config/anjtv.toml` · `GET /v1/channels`

### REQ-008: Continuous schedule
- Status: Proposed
- Acceptance criteria:
  - WHEN a schedule is built THE SYSTEM SHALL cover every channel gaplessly for at least the next 7 days, and rebuild daily to keep 7 days ahead.
  - WHEN a channel uses episodic content THE SYSTEM SHALL start programs on 30-minute boundaries (or the channel's `slot_minutes`) and fill the remainder with commercials and bumps.
  - WHEN a channel uses movies THE SYSTEM SHALL start each movie on a 30-minute boundary and fill to the next boundary.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/channels/test_schedule.py` (acceptance, pending)
- Interfaces: `cli:anjtv-build` · `GET /v1/guide` · `GET /v1/channels/{channel_number}/now-playing`

## Commercials

### REQ-009: Commercial library by folder
- Status: Proposed
- Acceptance criteria:
  - WHEN `ANJTV_COMMERCIALS_DIR` is set THE SYSTEM SHALL treat each subfolder as a commercial type named after the folder (e.g. `80s`, `toys`, `christmas`).
  - WHEN video files are added to or removed from a type folder THE SYSTEM SHALL include or exclude them on the next build without any config change.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/commercials/test_commercial_library.py` (acceptance), `tests/unit/test_commercials.py` (unit)
- Interfaces: `file:/etc/anjtv/anjtv.env` · `cli:anjtv-build` · `file:commercials/**`

### REQ-010: Per-channel commercial types
- Status: Proposed
- Acceptance criteria:
  - WHEN a channel lists commercial types (a list, or a table of type → weight) THE SYSTEM SHALL fill its breaks only from those types, in proportion to the weights (equal if a list).
  - WHEN a channel sets `commercials = false` THE SYSTEM SHALL schedule it commercial-free.
  - WHEN a channel lists a type with no folder THE SYSTEM SHALL fail validation and list the available types.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/commercials/test_channel_commercial_types.py` (acceptance), `tests/unit/test_commercials.py`, `tests/unit/test_report.py` (unit)
- Interfaces: `file:config/anjtv.toml` · `cli:anjtv-build` · `GET /v1/channels/{channel_number}/now-playing`

### REQ-011: Works with no commercials yet
- Status: Proposed
- Acceptance criteria:
  - WHEN a channel's commercial types contain no files (or `ANJTV_COMMERCIALS_DIR` is unset) THE SYSTEM SHALL still build a gapless schedule, filling breaks with bumps or the channel's filler, and log a warning per channel.
  - WHEN a break is filled with filler THE SYSTEM SHALL show a "COMMERCIAL PLACEHOLDER" card (not static), so the viewer can see where commercials will play.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/commercials/test_no_commercials.py` (acceptance), `tests/unit/test_commercials.py`, `tests/unit/test_report.py` (unit)
- Interfaces: `cli:anjtv-build` · `file:/etc/anjtv/anjtv.env` · `GET /v1/guide` · `file:runtime/commercial_placeholder.mp4`

## Backend API

### REQ-012: Channel list
- Status: Proposed
- Acceptance criteria:
  - WHEN a client calls `GET /v1/channels` THE SYSTEM SHALL return every channel that isn't hidden (REQ-027) with `channel_number`, `name`, and `is_on_air`, sorted by channel number.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/api/test_channels.py` (acceptance, pending)
- Interfaces: `GET /v1/channels` · `field:availability` · `field:enabled`

### REQ-013: Guide data
- Status: Proposed
- Acceptance criteria:
  - WHEN a client calls `GET /v1/guide?start_time=<ISO UTC>&hours=<1..24>` THE SYSTEM SHALL return, per channel, the programs overlapping that window with `title`, `show_title`, `season_number`, `episode_number`, `year`, `summary`, `start_time`, `end_time` (commercial breaks folded into the program).
  - WHEN the daily schedule run keeps and extends the schedule (REQ-008) THE SYSTEM SHALL still return the Plex `title`, `show_title`, season, episode and `summary` for programs scheduled before that run.
  - WHEN `hours` is outside 1–24 or `start_time` lacks a zone marker THE SYSTEM SHALL respond 400 with problem details.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/api/test_guide.py` (acceptance, pending); `tests/acceptance/api/test_guide_extend.py` (acceptance), `tests/unit/test_content_ids.py` (unit)
- Interfaces: `GET /v1/guide` · `cli:anjtv-build` · `table:liquid_blocks` · `table:catalog_entries`

### REQ-014: Now playing / tune
- Status: Proposed
- Acceptance criteria:
  - WHEN a client calls `GET /v1/channels/{channel_number}/now-playing` THE SYSTEM SHALL return the segment airing now (program part, commercial or bump) with `media_url`, `offset_ms` into the file, `segment_end_time`, the current program, and the next 10 upcoming segments.
  - WHEN the channel number doesn't exist THE SYSTEM SHALL respond 404 with problem details.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/api/test_now_playing.py` (acceptance, pending)
- Interfaces: `GET /v1/channels/{channel_number}/now-playing`

### REQ-015: Media streaming
- Status: Proposed
- Acceptance criteria:
  - WHEN a client requests `GET /v1/media/{media_id}` for a catalogued file THE SYSTEM SHALL stream it with HTTP range support (206 for range requests).
  - WHEN the id isn't a catalogued file THE SYSTEM SHALL respond 404 and never read paths outside the catalogue or outside `ANJTV_MEDIA_DIRS` / `ANJTV_COMMERCIALS_DIR`.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/api/test_media.py` (acceptance, pending)
- Interfaces: `GET /v1/media/{media_id}` · `file:/etc/anjtv/anjtv.env`

## Google TV app

### REQ-016: First-run setup and pairing
- Status: Proposed (SPEC-001 not finished; SPEC-005's change released in `release-2026-12-14.1`)
- Acceptance criteria:
  - WHEN the app starts without a saved backend THE SYSTEM SHALL show a Setup screen with the backend address (LAN IP or tailnet name) filled in from the app's build-time default (`anjtv.defaultBackendUrl`, `http://192.168.4.71:4242` unless the build sets another), which the user can accept or change, then request pairing and show the pairing code on screen together with an invite sign-in: an email address and a code field (REQ-034).
  - WHEN the admin approves the code, or the user enters an email address and invite code the backend accepts, THE SYSTEM SHALL receive its device token, store it encrypted with an Android Keystore key, and tune live TV without further input.
  - WHEN the backend refuses the email and code THE SYSTEM SHALL show "That email and code don't match an invitation. Check them, or send yourself a new code." with a "Send me a new code" option, and let the user try again, showing how long to wait when it is rate limited.
  - WHEN the user enters an email address with no code and chooses "Send me a new code" THE SYSTEM SHALL request one (REQ-036) and say "If that email is registered, a code is on its way".
  - WHEN the token is rejected (revoked) THE SYSTEM SHALL return to the Setup screen.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md) · [SPEC-005](specs/SPEC-005-email-invites.md)
- Tests: `tests/acceptance/tv_app/test_setup.py` (acceptance, pending), `tests/acceptance/tv_app/test_setup_invite.py` (acceptance), `tv-app/app/src/test/java/app/anjtv/tv/ui/SetupInputTest.kt`, `tv-app/.../data/ApiClientTest.kt` (unit)
- Interfaces: `screen:Setup` · `POST /v1/device-pairings` · `GET /v1/device-pairings/{pairing_id}` · `POST /v1/invite-redemptions` · `POST /v1/code-requests` · `file:tv-app/gradle.properties`

### REQ-017: Live tuning
- Status: Proposed
- Acceptance criteria:
  - WHEN the app opens or a channel is tuned THE SYSTEM SHALL start playback at the live position (within 2 seconds of the schedule) and keep playing across segment boundaries without returning to a menu.
  - WHEN the app reopens THE SYSTEM SHALL tune the last watched channel.
  - WHEN segments the app has already queued change on the backend (breaks moved, a program re-cut) THE SYSTEM SHALL pick up the change within 30 seconds and before those segments play: queued segments that no longer match are replaced, and a change to the segment playing now retunes at the live position.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/tv_app/test_live_tuning.py` (acceptance, pending), `tv-app/app/src/test/java/app/anjtv/tv/live/LivePlaylistTest.kt` (unit)
- Interfaces: `screen:LiveTv` · `GET /v1/channels/{channel_number}/now-playing` · `GET /v1/media/{media_id}`

### REQ-018: Changing channels
- Status: Proposed
- Acceptance criteria:
  - WHEN the user presses CH+/CH− or D-pad up/down THE SYSTEM SHALL tune the next/previous channel; WHEN the user types digits THE SYSTEM SHALL tune that channel after a 2-second pause.
  - WHEN a channel is tuned THE SYSTEM SHALL show a banner for 5 seconds with channel number, name, program title and start–end time (in the TV's local time zone; the API stays UTC).
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/tv_app/test_channel_change.py` (acceptance, pending), `tv-app/app/src/test/java/app/anjtv/tv/live/TuneCursorTest.kt` (unit)
- Interfaces: `screen:LiveTv` · `screen:ChannelBanner` · `GET /v1/channels`

### REQ-019: Navigable Guide
- Status: Proposed
- Acceptance criteria:
  - WHEN the user opens the Guide (Guide/Menu button or OK on live TV) THE SYSTEM SHALL show a cable-box grid: channels as rows, 30-minute columns, 3 hours visible, current time marked, scrollable up to 24 hours ahead.
  - WHEN the user selects a program airing now THE SYSTEM SHALL tune that channel; WHEN it's a future program THE SYSTEM SHALL show its details.
  - WHEN the Guide shows a program in the grid THE SYSTEM SHALL label its box with the show title, or the program title when it has no show; the episode title and summary stay in its details.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/tv_app/test_guide.py` (acceptance, pending); `tests/acceptance/tv_app/test_guide_labels.py` (acceptance); `GuideCellLabelTest.kt` (unit)
- Interfaces: `screen:Guide` · `GET /v1/guide`

### REQ-020: No signal
- Status: Proposed
- Acceptance criteria:
  - WHEN the backend is unreachable or a stream fails THE SYSTEM SHALL show a retro "technical difficulties" screen and retry automatically every 10 seconds.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/tv_app/test_no_signal.py` (acceptance, pending)
- Interfaces: `screen:NoSignal`

## Client access control

### REQ-021: Device pairing
- Status: Proposed (SPEC-001 not finished; SPEC-005's change released in `release-2026-12-14.1`)
- Acceptance criteria:
  - WHEN a client calls `POST /v1/device-pairings` THE SYSTEM SHALL return a `pairing_id` and a 6-character `pairing_code` that expires after 10 minutes; at most 5 open pairings at once and 10 requests per minute per source address.
  - WHEN the admin calls `GET /v1/device-pairings` THE SYSTEM SHALL list open pairings with their codes and expiry.
  - WHEN the admin approves a code in the web console (`screen:DevicesAdmin`, `POST /v1/device-pairings/{pairing_id}/approval` with a `device_name`) THE SYSTEM SHALL create the device and make its token available once via `GET /v1/device-pairings/{pairing_id}`; the approval may name a `user_id` (the console offers a user list), and without one the device belongs to the admin user (REQ-035).
  - WHEN a code is expired, unknown or already used THE SYSTEM SHALL refuse approval with problem details.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md) · [SPEC-005](specs/SPEC-005-email-invites.md)
- Tests: `tests/acceptance/access/test_device_pairing.py` (acceptance, pending), `tests/acceptance/access/test_users.py::test_req021_approval_assigns_a_user` (acceptance), `tests/unit/test_users.py` (unit)
- Interfaces: `POST /v1/device-pairings` · `GET /v1/device-pairings` · `GET /v1/device-pairings/{pairing_id}` · `POST /v1/device-pairings/{pairing_id}/approval` · `screen:DevicesAdmin` · `table:anjtv_device_pairings` · `table:anjtv_devices` · `table:anjtv_users`

### REQ-022: Device management
- Status: Proposed (SPEC-001 not finished; SPEC-005's change released in `release-2026-12-14.1`)
- Acceptance criteria:
  - WHEN the admin calls `GET /v1/devices` THE SYSTEM SHALL list each device's `device_id`, `device_name`, `created_at`, `last_seen_at`, `last_seen_address`, `user_id` and `user_email`, newest first, at most 50 per page (`page`, from 1; the response gives `total`, `page` and `page_size`), and WHEN `user` is given THE SYSTEM SHALL list only devices whose user's email contains it (case-insensitive).
  - WHEN the admin opens the console's Devices page (`screen:DevicesAdmin`) THE SYSTEM SHALL show each device's user email, 50 devices per page with next/previous, and a search box that filters by user.
  - WHEN a device makes an authenticated request THE SYSTEM SHALL update its `last_seen_at` (at most once a minute).
  - WHEN the admin calls `DELETE /v1/devices/{device_id}` THE SYSTEM SHALL revoke it, and that device's next request SHALL get 401.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md) · [SPEC-005](specs/SPEC-005-email-invites.md)
- Tests: `tests/acceptance/access/test_device_management.py` (acceptance, pending), `tests/acceptance/access/test_device_list.py` (acceptance), `tests/unit/test_device_management.py`, `tests/unit/test_admin_console.py` (unit)
- Interfaces: `GET /v1/devices` · `DELETE /v1/devices/{device_id}` · `screen:DevicesAdmin` · `table:anjtv_devices` · `table:anjtv_users`

### REQ-023: Network exposure
- Status: Proposed
- Acceptance criteria:
  - WHEN the backend starts THE SYSTEM SHALL listen only on the addresses in `ANJTV_BIND_ADDRESSES` (e.g. the LAN IP and the container's tailnet IP), never on a router-forwarded port.
  - WHEN deployed with Tailscale THE SYSTEM SHALL be tagged `tag:anjtv-server` and documented ACLs SHALL allow only `tag:anjtv-client` devices and named friends' devices to reach it, on its service port only.
  - WHEN reached over the tailnet THE SYSTEM SHALL be served over HTTPS via `tailscale serve` (valid `*.ts.net` certificate).
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/access/test_network_exposure.py` (acceptance, pending)
- Interfaces: `file:/etc/anjtv/anjtv.env` · `cli:station_42`

### REQ-024: Optional mutual TLS for self-built boxes
- Status: Proposed
- Acceptance criteria:
  - WHEN `ANJTV_CLIENT_CA_FILE` is set THE SYSTEM SHALL serve an additional TLS listener (`ANJTV_MTLS_ADDRESS`) that requires a client certificate signed by that CA, in addition to the device token.
  - WHEN the admin runs `anjtv-device-cert issue <device_name>` THE SYSTEM SHALL create a client key and certificate signed by the anjtv CA; `anjtv-device-cert revoke <device_name>` SHALL make that certificate fail the handshake.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/access/test_mtls.py` (acceptance), `tests/unit/test_mtls.py`, `tests/unit/test_device_cert.py` (unit)
- Interfaces: `file:/etc/anjtv/anjtv.env` · `cli:anjtv-device-cert`

### REQ-033: Email invites
- Status: Implemented
- Acceptance criteria:
  - WHEN the admin invites an email address (console `screen:AdminInvites`, or `POST /v1/invites` with `email`) THE SYSTEM SHALL register that address as a user if it isn't one (REQ-035), tie the invite to that user, and email that address a 6-character invite code (letters and digits without 0/O and 1/I) valid for 24 hours, with how to enter it in the TV app, and return the invite (`invite_id`, `user_id`, `email`, `status` `pending`, `created_at`, `expires_at`) without the code.
  - WHEN the email address is malformed THE SYSTEM SHALL refuse with 422; WHEN that address already has a pending invite THE SYSTEM SHALL refuse with 409 (problem details).
  - WHEN sending the email THE SYSTEM SHALL use the SMTP server in `ANJTV_SMTP_HOST`/`ANJTV_SMTP_PORT` over TLS (STARTTLS, or implicit TLS on port 465) with certificate verification, signing in with `ANJTV_SMTP_USERNAME`/`ANJTV_SMTP_PASSWORD` and sending from `ANJTV_SMTP_FROM`; WHEN SMTP isn't configured or the send fails THE SYSTEM SHALL respond 502 with problem details that name the cause but no secret, and keep the invite with status `send_failed` so it can be resent.
  - WHEN the admin lists invites (`GET /v1/invites`) THE SYSTEM SHALL show each one's `user_id`, `email`, `source` (`invite` or `request`, REQ-036), `status` (`pending`, `send_failed`, `redeemed`, `expired`, `cancelled`, `replaced`), `created_at`, `expires_at`, and for a redeemed invite `redeemed_at`, `redeemed_address` and the `device_id` it created.
  - WHEN the admin resends an invite that isn't redeemed (`POST /v1/invites/{invite_id}/resends`) THE SYSTEM SHALL email a new code with a new 24-hour expiry and the old code SHALL stop working; WHEN the admin cancels one (`DELETE /v1/invites/{invite_id}`) THE SYSTEM SHALL stop its code working and keep the record as `cancelled`; WHEN the invite is already redeemed THE SYSTEM SHALL refuse both with 409.
  - WHEN storing invite codes THE SYSTEM SHALL keep only a hash of each code.
- Specs: [SPEC-005](specs/SPEC-005-email-invites.md)
- Tests: `tests/acceptance/access/test_invites.py` (acceptance), `tests/unit/test_invites.py`, `tests/unit/test_invites_api.py`, `tests/unit/test_mailer.py` (unit)
- Interfaces: `POST /v1/invites` · `GET /v1/invites` · `POST /v1/invites/{invite_id}/resends` · `DELETE /v1/invites/{invite_id}` · `screen:AdminInvites` · `table:anjtv_invites` · `file:/etc/anjtv/anjtv.env` · `file:.env.example`

### REQ-034: Invite redemption
- Status: Implemented
- Acceptance criteria:
  - WHEN a client sends an `email` and a pending, unexpired `invite_code` of that email's user to `POST /v1/invite-redemptions` (email case ignored; code case, spaces and dashes ignored) THE SYSTEM SHALL create a device belonging to that user, named after the email (or the `device_name` sent), return its `device_id` and `device_token` once, and mark the code `redeemed` with `redeemed_at`, `redeemed_address` and `device_id`.
  - WHEN the email isn't a registered user, or the code is unknown, another user's, expired, cancelled, replaced, or already redeemed, THE SYSTEM SHALL refuse it with the same 400 problem details in every case (title "Email and code don't match"), so the response doesn't say which; a redeemed code SHALL never be accepted again.
  - WHEN one source address has made 5 failed redemptions within 15 minutes THE SYSTEM SHALL refuse its redemptions with 429 and `Retry-After` until 15 minutes after its last failure; WHEN 30 redemptions from all addresses have failed within 15 minutes THE SYSTEM SHALL refuse every redemption with 429 for 15 minutes.
  - WHEN the admin lists devices (`GET /v1/devices`) THE SYSTEM SHALL show a device created from a code with its user's `user_id` and `user_email` (REQ-022); WHEN that device is revoked its token SHALL stop working and its code SHALL stay `redeemed`.
- Specs: [SPEC-005](specs/SPEC-005-email-invites.md)
- Tests: `tests/acceptance/access/test_invite_redemption.py` (acceptance), `tests/unit/test_invites.py`, `tests/unit/test_invites_api.py` (unit)
- Interfaces: `POST /v1/invite-redemptions` · `GET /v1/devices` · `DELETE /v1/devices/{device_id}` · `table:anjtv_invites` · `table:anjtv_devices` · `table:anjtv_users` · `screen:DevicesAdmin`

### REQ-035: Users
- Status: Implemented
- Acceptance criteria:
  - WHEN an email address is invited (REQ-033) or added by the admin (console `screen:AdminUsers`, or `POST /v1/users` with `email`) and no user has it (case-insensitive) THE SYSTEM SHALL register a user with the next `user_id` from a sequence and that `email`; `POST /v1/users` with an existing email SHALL return 409 and a malformed one 422.
  - WHEN the backend starts with `ANJTV_ADMIN_EMAIL` set THE SYSTEM SHALL register that address as a user if it isn't one (user #1 on a new database), and SHALL give every device that has no user (paired before users existed) to that user.
  - WHEN the admin lists users (`GET /v1/users`) THE SYSTEM SHALL show each user's `user_id`, `email`, `created_at` and number of active devices.
- Specs: [SPEC-005](specs/SPEC-005-email-invites.md)
- Tests: `tests/acceptance/access/test_users.py` (acceptance), `tests/unit/test_users.py`, `tests/unit/test_admin_console.py` (unit)
- Interfaces: `GET /v1/users` · `POST /v1/users` · `screen:AdminUsers` · `table:anjtv_users` · `table:anjtv_devices` · `file:/etc/anjtv/anjtv.env` · `file:.env.example`

### REQ-036: New codes by email
- Status: Implemented
- Acceptance criteria:
  - WHEN a client sends an `email` to `POST /v1/code-requests` (no token) THE SYSTEM SHALL answer 202 with the same body whether or not the email is a registered user, and for a registered user SHALL email a new 6-character code valid for 24 hours (REQ-033's email, alphabet and hashing), marking that user's earlier unused codes `replaced`.
  - WHEN the same email has been sent 3 codes by request in the last hour THE SYSTEM SHALL send no more for that hour, answering the same 202; WHEN one source address has made 10 code requests in the last hour THE SYSTEM SHALL refuse its requests with 429 and `Retry-After`.
  - WHEN a signed-in TV calls `POST /v1/me/code-requests` THE SYSTEM SHALL email a new code to that device's user under the same per-email limit, answering 202 with the address it was sent to, or 429 with `Retry-After` when the limit is reached.
- Specs: [SPEC-005](specs/SPEC-005-email-invites.md)
- Tests: `tests/acceptance/access/test_code_requests.py` (acceptance), `tests/unit/test_code_requests.py`, `tests/unit/test_me_api.py` (unit)
- Interfaces: `POST /v1/code-requests` · `POST /v1/me/code-requests` · `table:anjtv_invites` · `table:anjtv_users`

### REQ-037: Account menu in the TV app
- Status: Implemented
- Acceptance criteria:
  - WHEN a signed-in TV calls `GET /v1/me` THE SYSTEM SHALL return its user's `user_id` and `email`; WHEN it calls `GET /v1/me/devices` THE SYSTEM SHALL list that user's active devices (`device_id`, `device_name`, `created_at`, `last_seen_at`, `is_this_device`); WHEN it calls `DELETE /v1/me/devices/{device_id}` for one of them THE SYSTEM SHALL revoke it, and for any other device SHALL answer 404.
  - WHEN the viewer opens "My anjtv" (from the top of the Guide) THE SYSTEM SHALL show an Account section with the user's email and a Devices section listing the user's TVs with "Unpair" on each and "Send me a code for another TV".
  - WHEN the viewer unpairs a TV THE SYSTEM SHALL remove it from the list; WHEN it is the TV in use THE SYSTEM SHALL return it to the Setup screen.
  - WHEN the viewer chooses "Send me a code for another TV" THE SYSTEM SHALL request one (REQ-036) and show "A code is on its way to <email>", or how long to wait when the limit is reached.
- Specs: [SPEC-005](specs/SPEC-005-email-invites.md)
- Tests: `tests/acceptance/access/test_my_account.py`, `tests/acceptance/tv_app/test_account_menu.py` (acceptance), `tests/unit/test_me_api.py`, `tv-app/.../account/AccountControllerTest.kt`, `tv-app/.../data/ApiClientTest.kt` (unit)
- Interfaces: `GET /v1/me` · `GET /v1/me/devices` · `DELETE /v1/me/devices/{device_id}` · `POST /v1/me/code-requests` · `screen:AccountMenu` · `screen:Guide` · `table:anjtv_devices`

## Storage and media locations

### REQ-025: Local SQLite database
- Status: Proposed
- Acceptance criteria:
  - WHEN the backend starts THE SYSTEM SHALL use one SQLite file at `ANJTV_DB_PATH` (default `/var/lib/anjtv/anjtv.db`, owned by `anjtv`) for FS42's own tables (unchanged) and anjtv's tables prefixed `anjtv_` (channels, Plex media items, categories, sync runs, devices, pairings).
  - WHEN channels are seeded, imported or edited THE SYSTEM SHALL store them in `anjtv_channels` (the source of truth, REQ-002).
  - WHEN a sync runs THE SYSTEM SHALL store each item's Plex metadata (rating key, title, show, season, episode, year, summary, duration, local path) in `anjtv_media_items`.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/platform/test_database.py` (acceptance, pending)
- Interfaces: `file:/var/lib/anjtv/anjtv.db` · `table:anjtv_channels` · `table:anjtv_media_items` · `table:anjtv_sync_runs` · `cli:anjtv-build` · `cli:anjtv-sync`

### REQ-026: Media locations from the env file
- Status: Proposed
- Acceptance criteria:
  - WHEN the backend starts THE SYSTEM SHALL read media locations from `anjtv.env`: `ANJTV_MEDIA_DIRS` (colon-separated folders anjtv may read), `ANJTV_COMMERCIALS_DIR` and `ANJTV_PLEX_PATH_MAP` (`plex_prefix=local_prefix` pairs, `;`-separated).
  - WHEN a configured media folder doesn't exist or isn't readable THE SYSTEM SHALL log an error naming it and mark affected channels off-air instead of failing.
  - WHEN a Plex path maps outside `ANJTV_MEDIA_DIRS` THE SYSTEM SHALL skip the item and report it in the sync summary.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/platform/test_media_locations.py` (acceptance, pending)
- Interfaces: `file:/etc/anjtv/anjtv.env` · `cli:anjtv-sync` · `cli:anjtv-build` · `GET /v1/media/{media_id}`

## Channel availability, categories and admin console

### REQ-027: Channel on-air schedule (seasonality)
- Status: Proposed
- Acceptance criteria:
  - WHEN a channel is set `enabled = false` THE SYSTEM SHALL stop scheduling it.
  - WHEN a channel has `availability` windows (yearly calendar-date ranges such as `11-15` to `12-31`, may wrap the new year) THE SYSTEM SHALL schedule it only on dates inside a window, judged in `ANJTV_LOCAL_TIMEZONE` (IANA name; default `UTC`).
  - WHEN a channel is disabled or outside its windows THE SYSTEM SHALL either hide it from clients or show it as off-air, per its `when_inactive` setting (`hidden` or `off_air`, default `off_air`).
  - WHEN a channel has no `availability` THE SYSTEM SHALL run it year-round.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/channels/test_availability.py` (acceptance, pending)
- Interfaces: `field:availability` · `field:enabled` · `table:anjtv_channels` · `GET /v1/channels` · `GET /v1/guide` · `GET /v1/admin/channels` · `PATCH /v1/admin/channels/{channel_number}` · `file:/etc/anjtv/anjtv.env`

### REQ-028: Content categories
- Status: Proposed
- Acceptance criteria:
  - WHEN the admin creates a category and assigns media items to it (one or many at once) THE SYSTEM SHALL store the assignment in anjtv's database without changing Plex.
  - WHEN a channel selects by category THE SYSTEM SHALL include the items in that category on the next rebuild, alongside any Plex-rule matches, and SHALL exclude items in a category the channel lists under `exclude_categories`.
  - WHEN a category is deleted THE SYSTEM SHALL remove its assignments and report which channels used it.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/channels/test_categories.py` (acceptance), `tests/unit/test_categories.py`, `tests/unit/test_plex_rules.py` (unit)
- Interfaces: `table:anjtv_categories` · `table:anjtv_media_item_categories` · `GET /v1/admin/categories` · `POST /v1/admin/categories` · `DELETE /v1/admin/categories/{category_name}` · `POST /v1/admin/category-assignments` · `GET /v1/admin/media-items` · `cli:anjtv-build`

### REQ-029: Web admin console
- Status: Proposed
- Acceptance criteria:
  - WHEN an admin opens `/admin` in a desktop or phone browser (down to 360 px wide) THE SYSTEM SHALL show a responsive console after login with the admin key (session cookie, 12-hour expiry, `Secure`/`HttpOnly`/`SameSite=Strict` when served over HTTPS).
  - WHEN the admin adds, edits, renumbers, disables or deletes a channel (name, number, content rules, slot length, commercial types and weights, availability) THE SYSTEM SHALL validate it like REQ-002 and apply it on the next rebuild, which the admin can start from the console.
  - WHEN the admin browses content THE SYSTEM SHALL let them search and filter media items (by title, show, year, Plex collection/genre, category, channel) and assign or remove categories in bulk.
  - WHEN the admin opens the commercials, devices or sync pages THE SYSTEM SHALL show commercial types with file counts, devices with pairing approval and revoke (REQ-021, REQ-022), and recent sync/rebuild runs.
  - WHEN the console calls the backend THE SYSTEM SHALL use the admin endpoints (`/v1/admin/…`, `/v1/devices`, `/v1/device-pairings`), and a device token SHALL NOT open the console.
- Specs: [SPEC-001](specs/SPEC-001-plex-channels-guide-google-tv.md)
- Tests: `tests/acceptance/admin_console/test_admin_console.py` (acceptance), `tests/unit/test_admin_console.py`, `tests/unit/test_admin_channels.py`, `tests/unit/test_media_items_api.py`, `tests/unit/test_admin_commercials_sync.py` (unit)
- Interfaces: `screen:AdminConsole` · `screen:AdminChannels` · `screen:AdminContent` · `screen:DevicesAdmin` · `GET /v1/admin/channels` · `POST /v1/admin/channels` · `PATCH /v1/admin/channels/{channel_number}` · `DELETE /v1/admin/channels/{channel_number}` · `GET /v1/admin/media-items` · `POST /v1/admin/category-assignments` · `GET /v1/admin/commercial-types` · `POST /v1/admin/rebuilds` · `GET /v1/sync-runs` · `GET /v1/sync-runs/latest` · `table:anjtv_sync_runs` · `screen:AdminCategories` · `screen:AdminCommercials` · `screen:AdminSync` · `GET /v1/devices` · `DELETE /v1/devices/{device_id}`

## Playback

### REQ-030: Sound for every audio codec in the catalogue
- Status: Implemented
- Acceptance criteria:
  - WHEN a channel plays a segment whose file has an AC3, E-AC3, DTS, AAC or MP3 audio track THE SYSTEM SHALL play that audio, on boxes with or without a Dolby/DTS decoder of their own.
  - WHEN the box has its own decoder or audio passthrough for the track THE SYSTEM SHALL use it in preference to the software decoder.
  - WHEN a segment's audio track can't be decoded at all THE SYSTEM SHALL keep playing the video and record the unsupported audio format in the app's debug state, instead of failing silently.
- Specs: [SPEC-002](specs/SPEC-002-dolby-audio-fallback.md)
- Tests: `tests/acceptance/tv_app/test_audio.py` (acceptance) · `tests/integration/tv_app/test_ffmpeg_audio.py` (integration) · `tv-app/.../live/LivePlayerAudioTest.kt`, `LivePlayerAudioStateTest.kt` (unit)
- Interfaces: `screen:LiveTv` · `GET /v1/media/{media_id}`

### REQ-040: English audio track first
- Status: Implemented
- Acceptance criteria:
  - WHEN a channel plays a segment whose file has an English audio track (language `en` or `eng`) THE SYSTEM SHALL play that track, even when another track is marked as the default.
  - WHEN the file has no English audio track THE SYSTEM SHALL play the track the file marks as default, or the first one, as before.
  - WHEN a file has more than one English audio track THE SYSTEM SHALL prefer the one marked default, then the one the box can decode best (REQ-030 still applies).
  - WHEN a segment plays THE SYSTEM SHALL record the selected audio track's language (or `und`) in the app's debug state.
- Specs: [SPEC-006](specs/SPEC-006-english-audio-subtitles.md)
- Tests: `tests/acceptance/tv_app/test_audio_language.py` (acceptance); `tv-app/app/src/test/java/app/anjtv/tv/live/TrackPreferencesTest.kt` (unit)
- Interfaces: `screen:LiveTv` · `GET /v1/media/{media_id}`

### REQ-041: English subtitles
- Status: Implemented
- Acceptance criteria:
  - WHEN subtitles are on and the playing file has an English subtitle track inside it (text or image) THE SYSTEM SHALL show it.
  - WHEN subtitles are on and the file has no English subtitle track inside it but Plex lists an English external subtitle for that media item THE SYSTEM SHALL show the Plex subtitle, timed to the file, from the live position.
  - WHEN the Plex sync runs THE SYSTEM SHALL record, for each media item, the external subtitle streams Plex lists in English (language code `eng`/`en`) with a text format the app can show (SRT, WebVTT, ASS/SSA), and drop ones Plex no longer lists.
  - WHEN a client calls `GET /v1/channels/{channel_number}/now-playing` THE SYSTEM SHALL list, for each segment, its recorded English subtitles in `subtitles` (each with `language` `en`, `format` and `url`), or an empty list.
  - WHEN a client requests `GET /v1/subtitles/{subtitle_id}` with a device token THE SYSTEM SHALL fetch that subtitle from Plex and return it; WHEN the id isn't a recorded subtitle THE SYSTEM SHALL respond 404 with problem details; WHEN Plex can't be reached THE SYSTEM SHALL respond 502 with problem details, and the app keeps playing without subtitles.
  - WHEN subtitles are on and a segment has no English subtitles (a commercial, filler, or a show without them) THE SYSTEM SHALL show none and keep playing.
  - WHEN subtitles are off THE SYSTEM SHALL show no subtitles.
  - WHEN a segment plays THE SYSTEM SHALL record whether subtitles are on and the language of the subtitle track showing (or `none`) in the app's debug state.
- Specs: [SPEC-006](specs/SPEC-006-english-audio-subtitles.md)
- Tests: `tests/acceptance/tv_app/test_subtitles.py`, `tests/acceptance/api/test_subtitles.py` (acceptance); `tests/integration/plex/test_subtitle_streams.py` (integration, real Plex); `tests/unit/test_subtitle_streams.py`, `tests/unit/test_subtitles_api.py`, `tv-app/app/src/test/java/app/anjtv/tv/live/TrackPreferencesTest.kt`, `tv-app/app/src/test/java/app/anjtv/tv/live/LivePlayerSubtitleItemTest.kt` (unit)
- Interfaces: `screen:LiveTv` · `GET /v1/channels/{channel_number}/now-playing` · `GET /v1/subtitles/{subtitle_id}` · `field:segment.subtitles` · `table:anjtv_subtitle_streams` · `cli:anjtv-sync`

### REQ-042: Subtitles toggle in the Guide
- Status: Implemented
- Acceptance criteria:
  - WHEN the Guide is open THE SYSTEM SHALL show a "Subtitles: Off" / "Subtitles: On" button next to "My anjtv"; Up from the first row then Right focuses it, and OK switches it.
  - WHEN the toggle is switched THE SYSTEM SHALL apply it straight away to the channel playing behind the Guide and to every channel tuned after it.
  - WHEN the app restarts THE SYSTEM SHALL keep the last toggle setting; a newly set-up TV starts with subtitles off.
- Specs: [SPEC-006](specs/SPEC-006-english-audio-subtitles.md)
- Tests: `tests/acceptance/tv_app/test_subtitles.py` (acceptance); `tv-app/app/src/test/java/app/anjtv/tv/guide/GuideControllerTest.kt` (unit)
- Interfaces: `screen:Guide` · `screen:LiveTv` · `field:subtitles_enabled`

### REQ-032: Refresh breaks without rebuilding
- Status: Implemented
- Acceptance criteria:
  - WHEN the admin starts "Refresh breaks" (console, or `POST /v1/admin/rebuilds` with `"mode": "breaks"`) THE SYSTEM SHALL replace every scheduled filler clip (the channel's old filler and slot-leftover static) with the current filler, keeping each entry's start, offset and duration.
  - WHEN breaks are refreshed THE SYSTEM SHALL leave every program, its start and end time, and every break's start and end time unchanged.
  - WHEN a refresh runs THE SYSTEM SHALL record it in the sync/rebuild history (kind `rebuild`, `mode` `breaks`) and finish in under a minute for the current line-up.
- Specs: [SPEC-004](specs/SPEC-004-refresh-breaks.md)
- Tests: `tests/acceptance/commercials/test_refresh_breaks.py` (acceptance), `tests/unit/test_break_refresh.py`, `tests/unit/test_placeholder_clip.py`, `tests/unit/test_admin_channels.py`, `tests/unit/test_admin_console.py`, `tests/unit/test_build.py` (unit)
- Interfaces: `POST /v1/admin/rebuilds` · `screen:AdminSync` · `GET /v1/sync-runs/latest` · `table:anjtv_sync_runs` · `GET /v1/guide` · `GET /v1/channels/{channel_number}/now-playing` · `GET /v1/media/{media_id}` · `file:runtime/commercial_placeholder.mp4`

### REQ-031: Commercial breaks at natural cue points
- Status: Proposed
- Acceptance criteria:
  - WHEN a channel is created or changed (console Channels page, `POST`/`PATCH /v1/admin/channels` with `break_pattern`, or `break_pattern` in the line-up file) THE SYSTEM SHALL store its break pattern, `even` (the default) or `sitcom`; any other value SHALL get 422 with `application/problem+json` (or, on import, the REQ-002 error naming the channel and field). (Revision 4)
  - WHEN a schedule is built for a media item with cue points THE SYSTEM SHALL start every commercial break inside the episode at one of its cue points, and SHALL NOT break the episode anywhere else.
  - WHEN a media item on an `even` channel has more cue points than the slot has breaks THE SYSTEM SHALL use, for each break, the unused cue point closest in time to an even split of the episode (break k of n aims at k/(n+1) of its length).
  - WHEN a media item on an `even` channel has fewer cue points than the slot has breaks THE SYSTEM SHALL use every cue point and fill the slot's spare time with longer breaks, not extra breaks.
  - WHEN a media item has no cue points (`none` or `not_scanned`), on any channel, THE SYSTEM SHALL play the episode without a break and put all of the slot's spare time in one break after it ends. (Revision 4: its breaks were spaced evenly.)
  - WHEN a media item airs on a `sitcom` channel THE SYSTEM SHALL break the episode only at its fades (or at its admin-set cue times, REQ-039), and SHALL NOT use its chapter markers. (Revision 4)
  - WHEN a media item on a `sitcom` channel has fades between 60 s and 240 s THE SYSTEM SHALL put the opening break at the earliest of them. (Revision 4)
  - WHEN a media item on a `sitcom` channel has fades between 35 % and 65 % of its length THE SYSTEM SHALL put the act break at the one nearest half its length. (Revision 4)
  - WHEN a media item airs on a `sitcom` channel THE SYSTEM SHALL always put a break after the episode ends, and SHALL give each of the three breaks (opening, act, end) a third of the slot's spare time, as near as whole clips allow; a break whose window has no fade is left out and its third goes to the end break, so an item with no fades in either window plays without a break. (Revision 4)
  - WHEN the admin starts "Move breaks to cue points" (console Sync page, or `POST /v1/admin/rebuilds` with `"mode": "cues"`) THE SYSTEM SHALL, for every scheduled program that hasn't started yet, move its breaks by the rules above for its channel's pattern and its item's current cue points (which can split an end break into breaks inside the episode, or join breaks into one at the end), keeping the program's start and end time, which program airs, and the same commercials and filler in the same order; programs already on air stay as they are, and the run is recorded in the sync/rebuild history (kind `rebuild`, `mode` `cues`). (Revision 3; revision 4 adds the patterns and breaks at the end.)
  - WHEN a scan stores a media item's cue points (background scan or "Remove override and rescan"), or the admin saves an override, THE SYSTEM SHALL straight away move the breaks of that item's scheduled programs that haven't started, as "Move breaks to cue points" does; WHEN a channel's break pattern changes, or a build or schedule extension adds programs, THE SYSTEM SHALL do the same for that channel's programs that haven't started. (Revision 4)
- Specs: [SPEC-003](specs/SPEC-003-commercial-cue-points.md)
- Tests: `tests/acceptance/cue_points/test_break_placement.py` (acceptance), `tests/acceptance/cue_points/test_move_breaks.py` (acceptance), `tests/acceptance/cue_points/test_sitcom_breaks.py` (acceptance; `test_req031_unscanned_item_breaks_at_end` enabled, the rest pending: SPEC-003-PHASE-05), `tests/unit/test_cue_export.py`, `tests/unit/test_clip_break_points.py`, `tests/unit/test_move_breaks.py`, `tests/unit/test_build.py`, `tests/unit/test_admin_channels.py`, `tests/unit/test_admin_console.py` (unit)
- Interfaces: `cli:anjtv-build` · `cli:anjtv-cue-scan` · `table:anjtv_cue_points` · `table:liquid_blocks` · `table:anjtv_channels` · `POST /v1/admin/rebuilds` · `POST /v1/admin/channels` · `PATCH /v1/admin/channels/{channel_number}` · `PUT /v1/admin/media-items/{media_item_id}/cue-points` · `screen:AdminSync` · `screen:AdminChannels` · `table:anjtv_sync_runs` · `GET /v1/channels/{channel_number}/now-playing` · `GET /v1/guide`

### REQ-038: Cue-point scan and storage
- Status: Proposed
- Acceptance criteria:
  - WHEN a media item is scanned THE SYSTEM SHALL read the file's chapter markers and SHALL also find its fades, the moments where black frames and silence occur together (each at least 0.3 s), whether or not the file has chapters. Its cue points are the chapter markers when at least one chapter boundary is more than 60 s from either end, and otherwise the fades. (Revision 4: fades were looked for only in files without chapters.)
  - WHEN a black stretch has sound, or a silence has picture, THE SYSTEM SHALL NOT treat it as a cue point.
  - WHEN a scan finds cue points, fades or chapter markers THE SYSTEM SHALL drop any within 60 s of either end of the file and any that would leave a segment shorter than 60 s.
  - WHEN a scan finishes THE SYSTEM SHALL store, in `anjtv_cue_points`, the media item's cue times (milliseconds), their source (`chapters`, `black_silence` or `none`), its fade times and chapter times (revision 4), the file's size and modified time, and when it was scanned.
  - WHEN `anjtv-sync` finishes THE SYSTEM SHALL scan, in the background, every media item that is not scanned (no cue-point row, or a row from before revision 4 with no fade times) or whose file's size or modified time has changed since its last scan, and SHALL NOT scan any other item again.
  - WHEN a scan run picks files THE SYSTEM SHALL scan first the media items in the channels' built schedules for the next 7 days, soonest airing first, then every other item that needs a scan, most recently synced first.
  - WHEN a scan run reaches its time budget THE SYSTEM SHALL stop after the current file and leave the rest for the next run. The budget is the one the admin set in the console, else `ANJTV_CUE_SCAN_MAX_MINUTES`, else 240 minutes.
  - WHEN the admin views or sets the scan budget (console Sync page, or `GET`/`PUT /v1/admin/cue-scan-settings` with `max_minutes`, a whole number from 0 to 1440) THE SYSTEM SHALL store it, use it from the next run, and show how many items have each cue source; a value outside that range SHALL get 422 with `application/problem+json`.
  - WHEN the admin lists media items (`GET /v1/admin/media-items`) THE SYSTEM SHALL show each item's `cue_source` (`chapters`, `black_silence`, `manual`, `none` or `not_scanned`) and `scan_status` (`scanned` or `not_scanned`; an admin override counts as scanned), and SHALL filter by either (`cue_source=…`, `scan_status=…`), so the items with no cue points can be listed. (Revision 4 adds `scan_status`.)
  - WHEN a media item has not been scanned THE SYSTEM SHALL report no cue points, fades or chapter markers for it, and no build or move SHALL use any for it. (Revision 4)
- Specs: [SPEC-003](specs/SPEC-003-commercial-cue-points.md)
- Tests: `tests/acceptance/cue_points/test_cue_scan.py`, `tests/acceptance/cue_points/test_cue_order.py`, `tests/acceptance/cue_points/test_cue_settings.py` (acceptance), `tests/acceptance/cue_points/test_scan_status.py` (acceptance), `tests/unit/test_cue_store.py`, `tests/unit/test_cue_budget.py`, `tests/unit/test_cue_scan_order.py`, `tests/unit/test_cue_scan_settings_api.py`, `tests/unit/test_cue_detect.py`, `tests/unit/test_cue_scan_cli.py`, `tests/unit/test_cue_background.py`, `tests/unit/test_media_items_api.py`, `tests/unit/test_admin_console.py`, `tests/unit/test_plex_sync.py` (unit)
- Interfaces: `cli:anjtv-cue-scan` · `cli:anjtv-sync` · `table:anjtv_cue_points` · `table:anjtv_media_items` · `table:anjtv_settings` · `file:/etc/anjtv/anjtv.env` · `GET /v1/admin/media-items` · `GET /v1/admin/cue-scan-settings` · `PUT /v1/admin/cue-scan-settings` · `screen:AdminContent` · `screen:AdminSync` · `file:deploy/systemd/anjtv-cue-scan.service`

### REQ-039: View, override and rescan cue points in the console
- Status: Proposed
- Acceptance criteria:
  - WHEN the admin opens a media item's cue points (console, or `GET /v1/admin/media-items/{media_item_id}/cue-points`) THE SYSTEM SHALL show its scan status, its cue times, their source, whether they are an admin override, when it was scanned, whether the file has changed since then, and (revision 4) the fades and chapter markers the scan found; an item that hasn't been scanned SHALL show "Not scanned" and no times.
  - WHEN the admin saves cue times (`PUT /v1/admin/media-items/{media_item_id}/cue-points` with `cue_times_ms`) THE SYSTEM SHALL store them with source `manual` and `admin_override` set, and use them for schedules built from then on.
  - WHEN cue times are saved that are not strictly increasing or not inside the file (greater than 0 and less than its duration) THE SYSTEM SHALL reject them with 422 and `application/problem+json`, and keep the stored ones.
  - WHEN a media item has `admin_override` set THE SYSTEM SHALL keep its cue times on every later scan, even after its file is replaced, and SHALL show that the file has changed since the override.
  - WHEN the admin chooses "Remove override and rescan" (`POST /v1/admin/media-items/{media_item_id}/cue-scans`) THE SYSTEM SHALL clear `admin_override`, scan the file again straight away, and return the new cue points.
  - WHEN the admin views the content list THE SYSTEM SHALL show each item's scan status (Scanned or Unscanned) and cue source, and let the admin filter by scan status (All, Scanned, Unscanned) and to items with no cue points (whose breaks come at the end). (Revision 4 adds scan status and its filter.)
- Specs: [SPEC-003](specs/SPEC-003-commercial-cue-points.md)
- Tests: `tests/acceptance/cue_points/test_cue_admin.py`, `tests/acceptance/cue_points/test_scan_status.py` (acceptance), `tests/unit/test_cue_points_api.py`, `tests/unit/test_admin_console.py` (unit)
- Interfaces: `screen:AdminContent` · `screen:AdminCuePoints` · `GET /v1/admin/media-items/{media_item_id}/cue-points` · `PUT /v1/admin/media-items/{media_item_id}/cue-points` · `POST /v1/admin/media-items/{media_item_id}/cue-scans` · `table:anjtv_cue_points`

## Changelog
<!-- Newest first. ISO 8601 UTC. One line per change: what changed and why. -->
- 2026-12-15T05:00:00.000Z SPEC-003-PHASE-04: breaks at the end and automatic moves built (REQ-031 criteria 5, 10 and 11 for `even` channels): the move pools a program's break clips and deals them by target length, so an item with no cue points (or not scanned) plays without a break and all spare time follows it, and an end break is split when cue points arrive; the move runs after every build and `--extend`, after each stored scan or rescan, and after an override. `test_break_placement.py::test_req031_no_cue_points_breaks_at_end`, `test_move_breaks.py::test_req031_no_cue_points_stay_as_they_are` and `test_sitcom_breaks.py::test_req031_unscanned_item_breaks_at_end` enabled. Status stays Proposed until the spec's last phase is released.
- 2026-12-15T04:30:00.000Z SPEC-003-PHASE-04: fades found in every file and scan status built (REQ-038, REQ-039 revision 4): migration `0093_cue_fades.sql`, `scan_status` in `GET /v1/admin/media-items` and `GET …/cue-points` (with `fade_times_ms`, `chapter_times_ms`), the Content page's Scanned / Unscanned badge and Scan filter, and the Cue points page's fade and chapter lists or Not scanned with Scan now; `test_scan_status.py` and the `test_cue_admin.py` console test enabled. Status stays Proposed until the spec's last phase is released.
- 2026-12-15T04:08:54.000Z: No requirement change. SPEC-003 plan revision 4 approved by 223433117+queenanjana@users.noreply.github.com (chat).
- 2026-12-15T04:10:00.000Z: No requirement change. SPEC-003 plan revision 4 written (`docs/plans/SPEC-003-plan.md`): PHASE-04 (fades in every file, scan status, breaks at the end, moves after scans) and PHASE-05 (sitcom pattern); UC-006 deprecated.
- 2026-12-15T04:05:37.000Z: SPEC-003 revision 4 approved by 223433117+queenanjana@users.noreply.github.com (chat); REQ-031, REQ-038 and REQ-039 stay Proposed until built.
- 2026-12-15T04:00:00.000Z: SPEC-003 revision 4 written for review (Anjana): REQ-031 adds a per-channel break pattern (`even`, `sitcom`: opening and act breaks only at fades to black, chapters not used, plus an end break, a third of the spare time each), puts all break time after the episode for items with no cue points on every channel (was even spacing), and moves upcoming breaks after each scan, override, pattern change or build; REQ-038 finds fades in every file, stores fades and chapters, and adds `scan_status` (an unscanned item has no cue points); REQ-039 shows scan status, fades and chapters, and a Scanned / Unscanned filter. Regression tests updated with change history: `test_break_placement.py` (`test_req031_no_cue_points_breaks_at_end`), `test_move_breaks.py`, `test_cue_admin.py` (filter label); new pending tests `test_sitcom_breaks.py`, `test_scan_status.py`.
- 2026-12-15T01:55:00.000Z REQ-017 (bug fix): the TV app re-reads now-playing every 30 s and replaces queued segments that changed, retuning if the playing one did. Before, a refresh only appended segments with new start times, so breaks moved after the app had queued a program (19:30 CST Golden Girls on 2026-12-14) still played at their old places.
- 2026-12-15T01:08:44.000Z: REQ-040, REQ-041 and REQ-042 Implemented (SPEC-006, both phases released as `release-2026-12-14.10`, deployed to prod); SPEC-006 Implemented, plan rows Released.
- 2026-12-14T23:40:00.000Z SPEC-003-PHASE-03: view, override and rescan cue points built (REQ-039): `GET`/`PUT /v1/admin/media-items/{media_item_id}/cue-points`, `POST …/cue-scans`, the console's Cue points page linked from each Content item; `test_cue_admin.py` enabled (corrected to the built console: Content items are a list, the filter sits under Filters, its first option is Any; the list key is `media_items`) and linked. Status stays Proposed until the phase is released.
- 2026-12-14T21:55:00.000Z SPEC-003-PHASE-02: "Move breaks to cue points" built (REQ-031 revision 3): `anjtv-build --move-breaks`, `POST /v1/admin/rebuilds` `"mode": "cues"` and the Sync page button; `test_move_breaks.py` enabled and linked.
- 2026-12-14T21:50:00.000Z: REQ-032 bug fix (direct update): `GET /v1/sync-runs/latest` (and a waited `POST /v1/admin/rebuilds`) now include the run's `summary`, so the history shows a run's mode as REQ-032 says; it was left out of the latest run.
- 2026-12-14T21:45:00.000Z SPEC-003-PHASE-02: breaks placed at cue points (REQ-031): `anjtv-build` copies `anjtv_cue_points` into FS42's `chapter_points` before each build; the FS42 fork picks cue points by time and cuts a single break in at its cue point; `test_break_placement.py` enabled and linked. Status stays Proposed until the spec's last phase is released.
- 2026-12-14T21:39:40.000Z: SPEC-006-PHASE-02 built (PR #120): the Plex sync records English external subtitles (`anjtv_subtitle_streams`, migration `0092_subtitle_streams.sql`), now-playing lists them per segment in `subtitles`, `GET /v1/subtitles/{subtitle_id}` serves them, and the TV shows them when the file has no English track inside (REQ-041 criteria 2–5). Tests lines updated; REQ-040 to REQ-042 stay Proposed until phase 2 is released.
- 2026-12-14T21:30:01.000Z: SPEC-003 revision 3 and its plan revision approved by 223433117+queenanjana@users.noreply.github.com (chat).
- 2026-12-14T21:30:00.000Z SPEC-003-PHASE-01 (#112): revision 2 built: scheduled items scanned first, then newest; budget 240 min by default, set on the console's Sync page (`/v1/admin/cue-scan-settings`, `anjtv_settings`); `test_cue_order.py` and `test_cue_settings.py` enabled.
- 2026-12-14T21:29:00.000Z: SPEC-003 revision 3 (Anjana): REQ-031 gains "Move breaks to cue points", which moves breaks in the schedule already built (programs not yet started) without a rebuild.
- 2026-12-14T21:20:53.000Z: No requirement change. SPEC-006's migration renamed `0092_subtitle_streams.sql` (SPEC-003 #112 took 0090 and 0091); PR #117 merged with main after #112.
- 2026-12-14T20:53:12.000Z: SPEC-006-PHASE-01 built (PR #117): the TV app prefers English audio (REQ-040), shows English subtitles inside the file when on and none when off (REQ-041 criteria 1, 6–8), and the Guide has the Subtitles switch, saved on the TV as `subtitles_enabled` (REQ-042). Tests lines updated; REQ-040 to REQ-042 stay Proposed until phase 2 is released.
- 2026-12-14T20:50:27.000Z: SPEC-003 plan revision 2 (UC-010, UC-011 in phase 1) approved by 223433117+queenanjana@users.noreply.github.com (chat).
- 2026-12-14T20:37:04.000Z: No requirement change. SPEC-006 implementation plan approved by Anjana (chat).
- 2026-12-14T20:36:44.000Z: SPEC-003 revision 2 approved by 223433117+queenanjana@users.noreply.github.com (chat).
- 2026-12-14T20:30:00.000Z: SPEC-003 revision 2 (Anjana): REQ-038 scans scheduled episodes first, then newest items; default budget 4 hours, editable in the console (`/v1/admin/cue-scan-settings`, new `anjtv_settings` table). The production library is 34,682 items, not ~1,800.
- 2026-12-14T18:30:00.000Z SPEC-003-PHASE-01 (#112): cue-point scan and storage built (REQ-038) with the Content page's cue-source column and filter (REQ-039 criterion 6); `test_cue_scan.py` enabled and linked. Status stays Proposed until the spec's last phase is released.
- 2026-12-14T18:25:00.000Z: No requirement change. SPEC-006 implementation plan written (`docs/plans/SPEC-006-plan.md`): two phases (English audio, in-file subtitles and the Guide toggle; then Plex subtitles).
- 2026-12-14T18:00:00.000Z: REQ-033 to REQ-037 Implemented (SPEC-005, both phases released, PHASE-02 as `release-2026-12-14.1`); SPEC-005 Implemented, plan rows Released. REQ-003, REQ-004, REQ-016, REQ-021 and REQ-022 stay Proposed until SPEC-001 finishes.
- 2026-12-14T17:56:07.000Z: SPEC-006 approved by Anjana (chat); REQ-040, REQ-041 and REQ-042 stay Proposed until built.
- 2026-12-14T17:55:00.000Z: SPEC-006 revised in review (Anjana): REQ-041 English only, from inside the file and/or from Plex (external streams recorded at sync in `anjtv_subtitle_streams` and fetched through the Plex API), no folder scan; off means no subtitles.
- 2026-12-14T17:50:00.000Z: SPEC-006 written for review (Anjana): REQ-040 (English audio track first), REQ-041 (English subtitles, inside the file or beside it, served by `GET /v1/subtitles/{subtitle_id}`) and REQ-042 (Subtitles toggle in the Guide) proposed.
- 2026-12-14T17:35:00.000Z: No requirement change. SPEC-003 implementation plan written (`docs/plans/SPEC-003-plan.md`): three phases (cue scan and storage, break placement, console override and rescan).
- 2026-12-14T17:30:00.000Z: REQ-019 tweak (direct update, Anjana): Guide grid boxes show the show title instead of the episode title; the details view is unchanged.
- 2026-12-14T17:20:43.000Z: SPEC-003 approved by Anjana (chat); REQ-031, REQ-038 and REQ-039 stay Proposed until built.
- 2026-12-14T17:15:00.000Z: SPEC-003 written for review (Anjana): REQ-031 (breaks at natural cue points) rewritten, REQ-038 (cue-point scan and storage in `anjtv_cue_points`) and REQ-039 (view, override with `admin_override`, and rescan in the console) proposed.
- 2026-12-14T17:00:00.000Z: REQ-013 bug fix (direct update): the daily `anjtv-build --extend` run rebuilt FS42's catalogue under new IDs while keeping the schedule, so guide programs lost their Plex title, episode and summary. Kept blocks are now re-pointed to the renumbered catalogue entries by file path; criterion added.
- 2026-12-13T21:00:00.000Z SPEC-005-PHASE-02 (#107): users, sign-in with email and code, new codes on request, devices by user and the TV account menu built; revision 2 acceptance tests enabled and linked (REQ-016, REQ-021, REQ-022, REQ-035, REQ-036, REQ-037). Staging shortens the code-request window (`ANJTV_CODE_REQUEST_WINDOW_MINUTES`, default 60) so the tests can follow each other.
- 2026-12-13T20:45:00.000Z: SPEC-005 revised (Anjana): REQ-035 to REQ-037 proposed (users, new codes by email, the TV app's account menu); REQ-003, REQ-004, REQ-016, REQ-021, REQ-022, REQ-033 and REQ-034 changed: devices and codes belong to users, the TV signs in with email and code, the device list shows users with pages of 50 and a user search.
- 2026-12-13T14:45:00.000Z: REQ-033 and REQ-034 proposed and REQ-003, REQ-004, REQ-016 changed in SPEC-005 (Anjana): the admin invites people by email; the emailed one-time code signs a TV in; the app's server address defaults to a build-time setting.
- 2026-12-13T14:20:00.000Z: REQ-032 Implemented (SPEC-004-PHASE-01, released as `release-2026-12-13.6`): Refresh breaks.
- 2026-12-13T14:15:00.000Z: No requirement change. `uv.lock` committed and `pip-audit` added as a dev dependency (`[dependency-groups] dev`), so the phase-end check can audit dependencies and check the lockfile: tooling only.
- 2026-12-13T14:10:00.000Z: REQ-030 Implemented (SPEC-002): Dolby audio fallback released in release-2026-12-13.5; SPEC-002 Implemented, plan rows Released.
- 2026-12-13T14:00:00.000Z: REQ-032 proposed in SPEC-004 (Anjana): "Refresh breaks" swaps the filler in already-scheduled breaks (static to the placeholder card) without rebuilding or moving any program.
- 2026-12-13T13:50:00.000Z: Bug fix (REQ-011, REQ-015): breaks scheduled before the placeholder card name the old `filler/static.mp4` link, which `anjtv-build` now replaces; the media endpoint keeps serving that path from `runtime/static.mp4`, so an `--extend` run without a full rebuild can't turn them into No Signal.
- 2026-12-13T13:25:00.000Z: REQ-031 proposed in draft SPEC-003 (Anjana): commercial breaks at each episode's natural ad-break cue points; written down to revisit soon, not built.
- 2026-12-13T13:20:00.000Z: REQ-011 tweaked (Anjana): breaks with no commercials show a "COMMERCIAL PLACEHOLDER" card (`docs/commercial_placeholder.mp4`, installed to `runtime/` with a 2-minute version) instead of static, so it is clear where commercials will play; the filler folder holds only the current clip.
- 2026-12-13T13:15:00.000Z: No requirement change. `.claude/requirements-gate.json` (project override, kept across dev-standards re-installs) names Anjana's GitHub noreply address as the chat approver again; the re-install in #81 had restored the personal email that #61 removed, so the gate rejected approvals recorded under the noreply address (git user.email).
- 2026-12-13T13:05:00.000Z: Bug fix restoring REQ-017, REQ-018 and REQ-020 under fast channel flipping: each CH+/CH− press now steps from the last channel asked for (presses made while a tune was loading were lost); a superseded tune's late replies are dropped instead of queuing the old channel's clips or program on the new one; a cancelled tune no longer counts as a failure (it could flash or leave the No Signal screen).
- 2026-12-13T12:47:28.000Z: REQ-030 proposed (SPEC-002): sound on boxes without a Dolby decoder, through an FFmpeg audio decoder used only when the box has none.
- 2026-12-13T12:27:14.000Z: No requirement change. `.dev-standards.yml` sets `manual_tests: [unit, integration, acceptance]` (dev-standards REQ-060): tests are still written for new work, but no hook, CI job, merge or deploy runs them. Re-installed dev-standards, so the pre-push hook runs lint only and a re-install keeps it that way.
- 2026-12-13T12:10:00.000Z: No requirement change. Production deploys (`scripts/deploy.sh prod`) skip the channel rebuild and Plex sync unless `--build` is given, and run no tests; the `tests` and `tv-app` CI workflows run only by hand (Anjana: new work still adds unit, integration and acceptance tests, but nothing runs them automatically); test logs are written while tests run; the TV app test driver waits for a tune to finish. Tooling only.
- 2026-12-08T09:00:00.000Z: No requirement change. `scripts/test/acceptance.sh` now loads the acceptance settings and seeds staging through the shared `scripts/dev/acceptance-setup.sh`, like `scripts/dev/acceptance.sh`: tooling only.
- 2026-12-08T08:06:00.000Z: No requirement change. Lint cleanup of anjtv's own code (formatting, ruff fixes, type annotations) and `lint_exclude` for upstream FieldStation42 code.
- 2026-12-08T08:05:00.000Z: No requirement change. dev-standards `local` workflow installed (`.dev-standards.yml`, `scripts/test/`, `staging-up.sh`, `docs/dev-environment.md`) and lint configuration in `pyproject.toml`: tooling only.
- 2026-12-07T18:30:00.000Z: No requirement change. SPEC-001-PHASE-07 implements REQ-024 (`anjtv-device-cert`, mTLS listener, usable on the LAN) and enables its acceptance test. REQ-023 criteria 2–3 (tailnet) are left for the follow-up PHASE-08 (plan change in PR #80); their tests stay pending.
- 2026-12-06T16:48:23.000Z: REQ-029 interfaces gain `GET /v1/sync-runs` (recent syncs and rebuilds for the console's Sync page, admin key), approved by Anjana in chat (SPEC-001 plan change, PHASE-06); rebuilds started from the console are recorded in `anjtv_sync_runs` with `kind` = `rebuild`.
- 2026-12-06T11:57:41.380Z: REQ-018 clarified (SPEC-001, owner's decision in chat): the channel banner shows times in the TV's local time zone; the API stays UTC.
- 2026-12-06T11:50:00.000Z: No requirement change. SPEC-001 spec and plan approval records and the gate approver list now name Anjana by her GitHub noreply address instead of a personal email (repository made public).
- 2026-12-06T05:35:24.205Z: REQ-005 amended in review (SPEC-001): title patterns and exact titles as content rules, mixed with collections, genres/labels, folders and categories.
- 2026-12-06T05:31:33.815Z: REQ-027 to REQ-029 proposed and REQ-002, REQ-004, REQ-005, REQ-007, REQ-012, REQ-025 amended in review (SPEC-001): per-channel seasonality, content categories, web admin console; channel line-up stored in the database; Proxmox LXC production host.
- 2026-12-06T05:05:02.314Z: REQ-021 to REQ-026 proposed and REQ-003, REQ-004, REQ-005, REQ-009, REQ-011, REQ-015, REQ-016 amended in review (SPEC-001): device pairing and tokens, tailnet-only access, optional mTLS, SQLite location, media paths in anjtv.env.
- 2026-12-06T01:14:32.372Z: REQ-003 and REQ-004 amended in review (SPEC-001): all secrets incl. API key and webhook secret in /etc/anjtv/anjtv.env (root:anjtv, 640), loaded via systemd EnvironmentFile; `.env.example` documents them.
- 2026-12-05T23:30:00.000Z: REQ-001 to REQ-020 proposed (SPEC-001: FS42 fork, Plex sync, commercials, Guide API, Google TV app).
