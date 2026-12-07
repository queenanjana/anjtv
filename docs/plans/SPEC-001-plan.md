# SPEC-001 Implementation Plan: Plex-fed channels, commercials, Guide API and Google TV app

- Spec: [SPEC-001](../specs/SPEC-001-plex-channels-guide-google-tv.md)
- Status: Approved
- Author: Claude (for Anjana)
- Created: 2026-12-06T08:05:00.000Z
- PR: #2
- Approved by: 223433117+queenanjana@users.noreply.github.com (chat)
- Approved at: 2026-12-06T08:34:12.000Z

<!-- Status: Draft → In Review → Approved → Implemented (or Superseded).
     Same approval as a spec. See .claude/rules/dev-standards/implementation-plans.md. -->

## Overview
- Eight phases. Each one gives Anjana something she can use, and each can be released on its own.
- Order, and why:
  1. **PHASE-01: folder-fed channels on the FS42 fork.** Everything else builds on this: the fork, config, secrets, SQLite, scheduling and seasonality. You can already watch it on FS42's own console and player, with no Plex or TV app yet.
  2. **PHASE-02: commercials** and **PHASE-03: Plex** both depend only on PHASE-01, so they **can run in parallel**.
  3. **PHASE-04: watching live TV on Google TV.** This needs PHASE-01 only, so it can also start in parallel with 02/03. It includes the client API, device pairing and a minimal admin console (login + Devices page). Pairing has to be approved somewhere, and none of the API is visible without the app.
  4. **PHASE-05: the Guide** (API + TV grid) builds on the TV app.
  5. **PHASE-06: managing channels, content and categories in the web console.** Needs Plex media items (03) and the console shell (04).
  6. **PHASE-07: client certificates (optional mTLS)** for self-built boxes, on the LAN. No Tailscale needed.
  7. **PHASE-08: remote access over the tailnet** (Tailscale, `tailscale serve`, access rules). A follow-up: anjtv on the same LAN as Plex doesn't need it. Requirements and setup: [docs/tailnet-access.md](../tailnet-access.md).
- No feature flags are needed: every phase has a real user-visible split.
- New dependencies are the ones approved with the spec: `plexapi`, Compose for TV, Media3, and Retrofit (chosen over Ktor; see Risks). Test-only tools (Playwright, an adb driver) are added as dev dependencies when needed.
- **Every phase is tried locally first:** before a phase PR opens, `scripts/deploy.sh local <phase branch>` and `make acceptance TARGET=local` must pass. The local LXC is also staging for now. Then `scripts/deploy.sh prod <tag>` after the merge. Commands are in [`docs/deployment.md`](../deployment.md).
- Acceptance tests already exist (pending) from the spec PR. Each use case's tasks remove the pending markers for the tests listed in its criteria.

```
PHASE-01 ─┬─ PHASE-02
          ├─ PHASE-03 ─────────────┐
          └─ PHASE-04 ─┬─ PHASE-05 │
                       ├─ PHASE-06 ┘ (needs 03 and 04)
                       └─ PHASE-07 ── PHASE-08
```

## Phases

### SPEC-001-PHASE-01: Folder-fed channels on the FieldStation42 fork
- Branch: `spec-001/phase-01-folder-channels`
- Depends on: none
- User-visible result: on the dev LXC (and production), `anjtv-build` turns `config/anjtv.toml` into five channels fed from media folders. They have gapless 7-day schedules and per-channel seasonality, and you can watch them through FS42's existing web console and player. Secrets and media paths come from `/etc/anjtv/anjtv.env`, and everything is stored in one SQLite file.
- Delivers (incl. deployment, SPEC-001-UC-030): REQ-001, REQ-002, REQ-003, REQ-007, REQ-008, REQ-025 (criteria 1–2), REQ-026 (criteria 1–2), REQ-027

#### SPEC-001-UC-001: Run the FS42 fork as the anjtv backend
- As the admin, I want anjtv to be a fork of FieldStation42 that still runs FS42's console and API, so that I get its scheduler and can pull upstream fixes.
- Requirements: REQ-001
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | the dev LXC with anjtv installed | the backend starts | FS42's web console and API answer on port 4242 | `platform/test_fs42_baseline.py::test_req001_fs42_console_and_api_served` |
| 2 | the repo | it is inspected | an `upstream` remote can be merged, anjtv code is in `anjtv/`, and FS42's MPL-2.0 licence is kept | `platform/test_fs42_baseline.py::test_req001_licence_and_package_layout` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-001-T01 | Merge FS42 upstream history into the repo, add `upstream` remote notes, keep LICENSE | none | upstream code (size exception: a vendored merge can't be split) |
| SPEC-001-UC-001-T02 | `anjtv/` package skeleton, `pyproject.toml` entry points, pytest config (`testpaths`, exclude `tests/retired/`), CI job for unit + acceptance tests | T01 (stacked) | ~200 |

#### SPEC-001-UC-002: Keep secrets and settings in anjtv.env
- As the admin, I want all secrets and media paths in `/etc/anjtv/anjtv.env`, so that nothing sensitive is in the repo and the service runs as a non-root user.
- Requirements: REQ-003, REQ-026 (criterion 1)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a required variable is missing | any CLI or the service starts | it exits non-zero naming the variable | `platform/test_secrets.py::test_req003_missing_variable_named` (PHASE-03), `platform/test_secrets.py::test_req003_server_names_missing_api_key` |
| 2–3 | (env file permissions and the systemd service: see SPEC-001-UC-030) | | | |
| 4 | a CLI | it runs with `--env-file PATH` or `--no-env-file` | it loads that file, or none | `platform/test_secrets.py::test_req003_cli_env_file_option` (PHASE-03), `platform/test_secrets.py::test_req003_build_env_file_option` |
| 5 | secrets are set | logs and error responses are produced | no secret value appears | `platform/test_secrets.py::test_req003_secrets_never_printed` (PHASE-03), `platform/test_secrets.py::test_req003_build_errors_never_print_secrets` |
| 6 | the repo | tracked files are scanned | no secret values exist, and `.env.example` lists every variable empty | `platform/test_secrets.py::test_req003_repo_has_no_secrets_and_documents_them` |
| 7 | `ANJTV_MEDIA_DIRS`, `ANJTV_COMMERCIALS_DIR`, `ANJTV_PLEX_PATH_MAP` set | the backend starts | it uses those locations | `platform/test_media_locations.py::test_req026_media_settings_read_from_env` (PHASE-03), `platform/test_media_locations.py::test_req026_build_uses_media_dirs_from_env` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-002-T01 | Settings module: env-file loading (`--env-file`/`--no-env-file`), required-variable errors, secret redaction in logs/errors, `.env.example` | UC-001-T02 | ~250 |
| SPEC-001-UC-002-T02 | Override FS42's `api_key` from `ANJTV_API_KEY` at startup | T01 (stacked) | ~100 |

#### SPEC-001-UC-003: One SQLite database
- As the admin, I want FS42's and anjtv's data in one SQLite file at `ANJTV_DB_PATH`, so that backup is one file.
- Requirements: REQ-025 (criteria 1–2)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a fresh install | the backend starts | one file at `ANJTV_DB_PATH` holds FS42's tables and `anjtv_` tables | `platform/test_database.py::test_req025_single_db_with_fs42_and_anjtv_tables` |
| 2 | channels are seeded or imported | the database is read | they are in `anjtv_channels` | `platform/test_database.py::test_req025_channels_stored_in_db` (PHASE-06) |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-003-T01 | Versioned migrations for `anjtv_` tables; point FS42 `db_path` at `ANJTV_DB_PATH` | UC-002-T01 | ~300 |

#### SPEC-001-UC-004: Build channels from config
- As the admin, I want one TOML file to seed the channel line-up and `anjtv-build` to turn it into FS42 stations, so that adding a channel is a few lines of config.
- Requirements: REQ-002, REQ-007, REQ-026 (criterion 2)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a valid `config/anjtv.toml` | `anjtv-build` runs | one FS42 station config per channel is generated, with catalogue and schedule | `platform/test_config_build.py::test_req002_valid_config_generates_station` |
| 2 | an invalid config (missing field, duplicate number, unknown commercial type) | `anjtv-build` runs | it exits non-zero naming channel and field, and changes nothing | `platform/test_config_build.py::test_req002_invalid_config_names_field_and_changes_nothing` |
| 3 | channels in the database | `--export` then `--import` run | the line-up round-trips unchanged; an empty DB is seeded from the TOML | `platform/test_config_build.py::test_req002_export_import_round_trip` (PHASE-06) |
| 4 | an invalid import file | `--import` runs | nothing changes | `platform/test_config_build.py::test_req002_invalid_import_changes_nothing` (PHASE-06) |
| 5 | the example config | it is built | channels 2–6 exist with their starter names | `channels/test_starter_channels.py::test_req007_five_starter_channels` |
| 6 | a channel whose rules match nothing | it is built | it stays listed as off-air and the build succeeds | `channels/test_starter_channels.py::test_req007_empty_channel_listed_off_air` (PHASE-04) |
| 7 | a configured media folder is missing | the backend starts | an error names it and affected channels are off-air | `platform/test_media_locations.py::test_req026_missing_media_dir_marks_off_air` (PHASE-03), `platform/test_media_locations.py::test_req026_build_missing_media_dir_logged_off_air` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-004-T01 | Channel schema + validation (`tomllib`), errors naming channel and field | UC-003-T01 | ~300 |
| SPEC-001-UC-004-T02 | Seed `anjtv_channels` from TOML when empty; `--import` / `--export` | T01 (stacked) | ~200 |
| SPEC-001-UC-004-T03 | `anjtv-build` CLI: folder-rule symlink catalogues, FS42 station config generation, `--list-channels`, `--json`, off-air handling | T02 (stacked) | ~350 |
| SPEC-001-UC-004-T04 | Example `config/anjtv.toml` with the five starter channels (ch 2–6) | T03 (stacked) | ~150 |

#### SPEC-001-UC-005: Gapless 7-day schedule
- As a viewer, I want every channel to always have something on, with shows starting on the half hour, so that it feels like real cable.
- Requirements: REQ-008
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | built channels | the schedule is built (and rebuilt daily) | every channel is covered gaplessly for at least 7 days ahead | `channels/test_schedule.py::test_req008_gapless_seven_days` (PHASE-05), `channels/test_schedule.py::test_req008_station_schedule_gapless_seven_days` |
| 2 | episodic or movie channels | the schedule is built | programs start on 30-minute (or `slot_minutes`) boundaries, with the rest filled | `channels/test_schedule.py::test_req008_programs_start_on_slot_boundaries` (PHASE-05), `channels/test_schedule.py::test_req008_station_blocks_start_on_slot_boundaries` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-005-T01 | Map `slot_minutes` to FS42 schedule settings; 7-day build; daily rebuild systemd timer | UC-004-T03 | ~250 |

#### SPEC-001-UC-006: Seasonal channels
- As the admin, I want to set when a channel is on the air each year, so that the Christmas channels only appear in season.
- Requirements: REQ-027
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a channel with `enabled = false` | the schedule is built | it isn't scheduled | `channels/test_availability.py::test_req027_disabled_channel_not_scheduled` (PHASE-06), `channels/test_availability.py::test_req027_build_disabled_channel_off_air` |
| 2 | a date outside its windows and `when_inactive = "hidden"` | clients list channels | it is hidden (or off-air with `off_air`) | `channels/test_availability.py::test_req027_outside_window_hidden` (PHASE-06), `channels/test_availability.py::test_req027_build_outside_window_hidden` |
| 3 | a window that wraps the new year, judged in `ANJTV_LOCAL_TIMEZONE` | the schedule is built | it runs on both sides of 1 January | `channels/test_availability.py::test_req027_window_wrapping_new_year` (PHASE-06), `channels/test_availability.py::test_req027_build_window_wrapping_new_year` |
| 4 | no `availability` | the schedule is built | it runs year-round | `channels/test_availability.py::test_req027_no_availability_runs_year_round` (PHASE-06), `channels/test_availability.py::test_req027_build_no_availability_year_round` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-006-T01 | `enabled`, `availability` windows, `when_inactive` and `ANJTV_LOCAL_TIMEZONE` in the build and channel status | UC-005-T01 | ~250 |

#### SPEC-001-UC-030: Deploy to an LXC and run the tests there
- As the admin, I want one command to create a local LXC on my MacBook, one to deploy any branch to it (or to staging or production), and one to run the acceptance tests against it, so that every phase is tried locally before production.
- Requirements: REQ-003 (criteria 2–3), REQ-001 (criterion 1, on a deployed container)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a Mac with the tools below and no VM | `scripts/dev/create-lxc.sh` then `scripts/deploy.sh local` run | the backend answers on `http://127.0.0.1:4242` | `platform/test_fs42_baseline.py::test_req001_fs42_console_and_api_served` |
| 2 | a deployed container | `/etc/anjtv/anjtv.env` is checked | it is `root:anjtv` mode 640 | `platform/test_secrets.py::test_req003_env_file_permissions` |
| 3 | a deployed container | the service starts | it runs as `anjtv` with `EnvironmentFile=/etc/anjtv/anjtv.env` | `platform/test_secrets.py::test_req003_service_loads_env_file_as_anjtv_user` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-030-T01 | `scripts/dev/create-lxc.sh`: Lima VM + Incus container, media mount, port 4242 proxy, `clean` snapshot (steps in `docs/deployment.md`) | UC-001-T02 | ~150 |
| SPEC-001-UC-030-T02 | `scripts/install.sh` (runs inside the container): Debian packages, `anjtv` user, `/etc/anjtv` + `/var/lib/anjtv`, env file from `.env.example` if missing, venv, migrations, systemd units and timers, health check | UC-002-T01 | ~250 |
| SPEC-001-UC-030-T03 | `scripts/deploy.sh <local\|staging\|prod> [git-ref]`: ships `git archive` of the ref into `/opt/anjtv/releases/<sha>`, backs up `anjtv.db`, runs `install.sh`, switches `current`, restarts; `--rollback` | T02 (stacked) | ~200 |
| SPEC-001-UC-030-T04 | `make acceptance TARGET=<local\|staging>`: loads `~/.config/anjtv/acceptance-<target>.env`, pairs a test device (`scripts/dev/pair-test-device.sh`), runs `pytest tests/acceptance`; `tests/requirements.txt` | T03 (stacked) | ~150 |
| SPEC-001-UC-030-T05 | `scripts/proxmox/create-lxc.sh` (`pct create`, read-only media mount points, UID mapping) and `docs/deployment.md` (local, staging, production, upgrade, backup, rollback); update `docs/dev/local-dev-mac.md` to link to it | T03 | ~250 |

### SPEC-001-PHASE-02: Commercials by folder
- Branch: `spec-001/phase-02-commercials`
- Depends on: SPEC-001-PHASE-01 (blocked until it merges)
- User-visible result: drop videos into subfolders of the commercials folder, list the types per channel (with weights), and breaks fill from them. With no commercials yet, schedules stay gapless.
- Delivers: REQ-009, REQ-010, REQ-011

#### SPEC-001-UC-007: Commercial types from subfolders
- As the admin, I want each subfolder of the commercials folder to be a type, so that I organize commercials just by moving files.
- Requirements: REQ-009, REQ-010 (criterion 3)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | subfolders under `ANJTV_COMMERCIALS_DIR` | files are added or removed and a build runs | types are named after folders and files are picked up without config changes | `commercials/test_commercial_library.py::test_req009_subfolders_are_types_and_files_picked_up` |
| 2 | a channel lists a type with no folder | validation runs | it fails and lists the available types | `commercials/test_channel_commercial_types.py::test_req010_unknown_type_lists_available` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-007-T01 | Discover commercial types from subfolders; validation of channel types; generated test clip fixture (ffmpeg) | none | ~150 (+ fixture) |

#### SPEC-001-UC-008: Per-channel commercial types and weights
- As the admin, I want each channel to choose its commercial types and weights, so that Christmas channels get Christmas ads.
- Requirements: REQ-010 (criteria 1–2)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a channel listing types | breaks are scheduled | only those types are used | `commercials/test_channel_commercial_types.py::test_req010_breaks_use_only_listed_types` |
| 2 | a type → weight table | a week is scheduled | plays are in proportion to the weights (`anjtv-build --report`) | `commercials/test_channel_commercial_types.py::test_req010_weights_respected` |
| 3 | `commercials = false` | the channel is scheduled | it has no commercials | `commercials/test_channel_commercial_types.py::test_req010_commercial_free_channel` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-008-T01 | Weighted per-channel `commercial_dir` symlinks; `commercials = false` | UC-007-T01 | ~250 |
| SPEC-001-UC-008-T02 | `anjtv-build --report` (commercial plays by type, gap seconds) | T01 (stacked) | ~150 |

#### SPEC-001-UC-009: Works with no commercials yet
- As the admin, I want channels to work before I've collected any commercials, so that I can start watching now.
- Requirements: REQ-011
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | empty type folders or no `ANJTV_COMMERCIALS_DIR` | the schedule is built | it is gapless, breaks use bumps or filler, and a warning is logged per channel | `commercials/test_no_commercials.py::test_req011_gapless_without_commercials` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-009-T01 | Bump/filler fallback and per-channel warnings | UC-007-T01 (parallel with UC-008) | ~150 |

### SPEC-001-PHASE-03: Plex-fed channels
- Branch: `spec-001/phase-03-plex-sync`
- Depends on: SPEC-001-PHASE-01 (blocked until it merges)
- User-visible result: channels fill from Plex (collections, genres, labels, titles and title patterns). New items added in Plex reach the channels within 10 minutes via the webhook, with a nightly sync as a fallback.
- Delivers: REQ-005, REQ-006, REQ-025 (criterion 3), REQ-026 (criterion 3), REQ-004 (criterion 3)

#### SPEC-001-UC-010: Sync channel content from Plex rules
- As the admin, I want channels to pick their content from my Plex library by rules, so that new shows land on the right channel without copying files.
- Requirements: REQ-005, REQ-025 (criterion 3), REQ-026 (criterion 3)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | channel rules (library, collection, label, genre, year, titles, folder) | `anjtv-sync` runs | matching items (minus excludes) are catalogued with title, show, season/episode, year, summary, duration | `plex/test_sync.py::test_req005_rules_select_items_with_metadata` (PHASE-05), `plex/test_sync.py::test_req005_sync_reports_items_with_metadata` |
| 2 | `title_patterns` / `exclude_title_patterns` | sync runs | case-insensitive wildcard matches are included or removed | `plex/test_sync.py::test_req005_title_patterns_include_and_exclude` (PHASE-06), `plex/test_sync.py::test_req005_sync_title_patterns_include_and_exclude` |
| 3 | `ANJTV_PLEX_PATH_MAP` | sync runs | mapped local paths are used | `plex/test_sync.py::test_req005_path_map_applied` |
| 4 | an unreadable file | sync runs | it is skipped and reported | `plex/test_sync.py::test_req005_unreadable_files_skipped_and_reported` |
| 5 | an item removed from Plex or no longer matching | the next sync runs | it is dropped | `plex/test_sync.py::test_req005_removed_items_dropped` |
| 6 | a sync | the database is read | Plex metadata is in `anjtv_media_items` | `platform/test_database.py::test_req025_media_metadata_stored` |
| 7 | a Plex path that maps outside `ANJTV_MEDIA_DIRS` | sync runs | it is skipped and reported | `platform/test_media_locations.py::test_req026_paths_outside_media_dirs_skipped` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-010-T01 | Plex client module (Plex's JSON API over `requests`, connect/read timeouts, `jsonschema` response validation) and a fake Plex server for acceptance tests (see Risks) | none | ~300 |
| SPEC-001-UC-010-T02 | Rule engine: library/collection/label/genre/year/titles/title patterns/folder, include and exclude; migration adding the item's library, type and Plex tags to `anjtv_media_items` so `anjtv-build` can apply the rules without calling Plex | T01 (stacked) | ~300 |
| SPEC-001-UC-010-T03 | `anjtv-sync` CLI: path map, readability and media-dir checks, `anjtv_media_items` upsert/drop, symlink + `.nfo` catalogue (Plex items join the channel's folder files), then the `anjtv-build` rebuild; `--json`, `--exclude-title`; staging test channels 90 and 91 seeded by `scripts/dev/acceptance.sh` | T02 (stacked) | ~350 |

#### SPEC-001-UC-011: Refresh automatically
- As the admin, I want Plex additions to show up on their own, so that I never run a sync by hand.
- Requirements: REQ-006, REQ-004 (criterion 3)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | Plex sends `library.new` with the webhook secret | the webhook arrives | 204, and sync + rebuild run within 10 minutes | `plex/test_webhooks.py::test_req006_library_new_triggers_sync` |
| 2 | a burst of webhooks | they arrive close together | they are batched into one run | `plex/test_webhooks.py::test_req006_burst_of_webhooks_batched` |
| 3 | any other event | it arrives | 204 and nothing happens | `plex/test_webhooks.py::test_req006_other_events_ignored` |
| 4 | no webhooks | a night passes | a sync still runs; `GET /v1/sync-runs/latest` shows `started_at`, `trigger`, `run_count`, `next_scheduled_at` | `plex/test_webhooks.py::test_req006_nightly_sync_scheduled` |
| 5 | the webhook without, or with a wrong, secret | it arrives | 401 problem details; the admin key and device tokens aren't accepted there | `api/test_auth.py::test_req004_webhook_uses_its_own_secret` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-011-T01 | `POST /v1/plex/webhooks` with secret check and debounced sync + rebuild queue. Uses the `/v1` router, problem details and admin-key check from SPEC-001-UC-012-T01 (`anjtv/api/`, names agreed with PHASE-04); if PHASE-04 hasn't merged, this task adds the same modules and whichever phase merges second rebases | UC-010-T03 | ~250 |
| SPEC-001-UC-011-T02 | Nightly timer, `anjtv_sync_runs`, `GET /v1/sync-runs/latest` (admin key) | T01 (stacked) | ~200 |

### SPEC-001-PHASE-04: Watch live TV on Google TV
- Branch: `spec-001/phase-04-google-tv-live`
- Depends on: SPEC-001-PHASE-01 (blocked until it merges)
- User-visible result: install the APK on a Google TV, enter the backend address, and approve the pairing code in the web console's Devices page. The TV then tunes live channels (CH+/−, digits, banner), reopens on the last channel, and shows "technical difficulties" when the backend is down. Devices can be revoked.
- Delivers: REQ-004 (criteria 1, 2, 4), REQ-012, REQ-014, REQ-015, REQ-016, REQ-017, REQ-018, REQ-020, REQ-021, REQ-022, REQ-023 (criterion 1), REQ-029 (criteria 1, 5; Devices page)

#### SPEC-001-UC-012: Authenticate clients and the admin
- As the admin, I want every endpoint to need a device token or the admin key, so that only approved devices can watch.
- Requirements: REQ-004 (criteria 1, 2, 4)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | no or a revoked device token | a client endpoint is called | 401 `application/problem+json` | `api/test_auth.py::test_req004_client_endpoints_need_device_token` |
| 2 | no admin key, or only a device token | an admin endpoint is called | 401 problem details | `api/test_auth.py::test_req004_admin_endpoints_need_admin_key` |
| 3 | a paired device | the database is inspected | only a hash of its token is stored | `api/test_auth.py::test_req004_tokens_stored_hashed` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-012-T01 | `/v1` router, RFC 9457 error handler, bearer-token (hashed lookup) and `X-API-Key` dependencies, `anjtv_devices` table | none | ~250 |

#### SPEC-001-UC-013: Pair a TV
- As the admin, I want a TV to show a code that I approve, so that adding a device needs no typing of secrets on the TV.
- Requirements: REQ-021
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a new device | it requests pairing and the admin approves the code | it gets a token exactly once | `access/test_device_pairing.py::test_req021_pairing_issues_code_and_token_once` |
| 2 | a used or unknown code | approval is attempted | refused with problem details | `access/test_device_pairing.py::test_req021_reused_or_unknown_code_refused` |
| 3 | more than 10 requests a minute, or 5 open pairings | another pairing is requested | it is refused | `access/test_device_pairing.py::test_req021_rate_limited` |
| 4 | an open pairing | 10 minutes pass | the code expires | `access/test_device_pairing.py::test_req021_expiry_is_ten_minutes` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-013-T01 | `anjtv_device_pairings`; `POST/GET /v1/device-pairings`, `GET …/{pairing_id}`, `POST …/approval`; expiry, limits, one-time token | UC-012-T01 | ~350 |

#### SPEC-001-UC-014: Manage devices
- As the admin, I want to see and revoke devices, so that a lost or retired TV loses access.
- Requirements: REQ-022
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | paired devices that made requests | `GET /v1/devices` | each shows name, created and last-seen time and address | `access/test_device_management.py::test_req022_list_shows_last_seen` |
| 2 | a device | the admin deletes it | its next request gets 401 | `access/test_device_management.py::test_req022_revoke_blocks_next_request` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-014-T01 | `GET /v1/devices`, `DELETE /v1/devices/{device_id}`, throttled last-seen updates | UC-013-T01 | ~200 |

#### SPEC-001-UC-015: Admin console login and Devices page
- As the admin, I want to log into a phone-friendly console and approve or revoke TVs there, so that pairing a TV is easy from the couch.
- Requirements: REQ-029 (criteria 1, 5; Devices part of criterion 4)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a desktop or 375 px phone browser | `/admin` is opened | login with the admin key is required; secure session cookie; no horizontal scroll | `admin_console/test_admin_console.py::test_req029_login_required_and_no_horizontal_scroll` |
| 2 | only a device token | the console is opened | access is refused | `admin_console/test_admin_console.py::test_req029_device_token_cannot_open_console` |
| 3 | a pending pairing | the admin names and approves it, or revokes a device | it takes effect | `admin_console/test_admin_console.py::test_req029_other_pages` (Devices section) |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-015-T01 | Console shell at `/admin` (vanilla JS + PureCSS, mobile-first), login and 12-hour session cookie; Playwright dev setup | UC-012-T01 | ~300 |
| SPEC-001-UC-015-T02 | Devices page: pending pairings (approve and name), device list, revoke | T01 (stacked), UC-014-T01 | ~250 |

#### SPEC-001-UC-016: Client API for live TV
- As the TV app, I want to list channels, get what's airing now and stream the file, so that I can play the live position.
- Requirements: REQ-012, REQ-014, REQ-015
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | built channels | `GET /v1/channels` | visible channels with number, name, `is_on_air`, sorted | `api/test_channels.py::test_req012_channels_sorted_with_fields` |
| 2 | a channel on air | `GET /v1/channels/{n}/now-playing` | current segment with `media_url`, `offset_ms`, `segment_end_time`, program, and the next 10 segments | `api/test_now_playing.py::test_req014_current_segment_and_upcoming` |
| 3 | an unknown channel | now-playing is requested | 404 problem details | `api/test_now_playing.py::test_req014_unknown_channel_404_problem` |
| 4 | a catalogued file | `GET /v1/media/{id}` with a Range header | 206 with the range | `api/test_media.py::test_req015_streams_with_range_support` |
| 5 | an unknown id or a traversal attempt | media is requested | 404, and no file outside the catalogue or media dirs is read | `api/test_media.py::test_req015_unknown_or_traversal_is_404` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-016-T01 | `GET /v1/channels` | UC-012-T01 | ~150 |
| SPEC-001-UC-016-T02 | Now-playing: resolve the current segment and offset from FS42's schedule, plus the next 10 | T01 (stacked) | ~350 |
| SPEC-001-UC-016-T03 | `GET /v1/media/{media_id}` with range support and path confinement; stable `media_id` hash | UC-012-T01 (parallel) | ~200 |

#### SPEC-001-UC-017: Listen only on configured addresses
- As the admin, I want the backend bound only to the LAN and container addresses I choose, so that it is never exposed by accident.
- Requirements: REQ-023 (criterion 1)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | `ANJTV_BIND_ADDRESSES` | the backend starts | it listens only on those addresses | `access/test_network_exposure.py::test_req023_listens_only_on_configured_addresses` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-017-T01 | Bind uvicorn only to `ANJTV_BIND_ADDRESSES` | none | ~100 |

#### SPEC-001-UC-018: Set up and pair the TV app
- As a viewer, I want the app to guide me through first-run setup, so that it works after one approval.
- Requirements: REQ-016
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | no saved backend | the app starts, an address is entered, and the admin approves | the code is shown, the token is received, and live TV starts | `tv_app/test_setup.py::test_req016_pairing_flow` |
| 2 | a paired app | its storage is inspected | the token is encrypted with an Android Keystore key, never plain | `tv_app/test_setup.py::test_req016_token_in_keystore_not_plain` |
| 3 | the device is revoked | the app makes a request | it returns to Setup | `tv_app/test_setup.py::test_req016_revoked_returns_to_setup` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-018-T01 | `tv-app/` Gradle project (Kotlin, Compose for TV), debug APK build in CI | none | ~300 (Gradle wrapper excluded) |
| SPEC-001-UC-018-T02 | adb test driver for `tests/acceptance/tv_app` (Maestro or UI Automator; decided here), emulator/device setup via `ACCEPTANCE_ANDROID_SERIAL` | T01 (stacked) | ~200 |
| SPEC-001-UC-018-T03 | API client (Retrofit), Keystore-encrypted token store, DataStore settings | T01 (stacked) | ~300 |
| SPEC-001-UC-018-T04 | Setup and pairing screens; return to Setup on 401 | T03 (stacked), UC-013-T01 | ~300 |

#### SPEC-001-UC-019: Live tuning
- As a viewer, I want the TV to play what's on now and keep going, so that it feels like cable.
- Requirements: REQ-017
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a paired app | it opens or tunes a channel | playback starts within 2 s of the live position | `tv_app/test_live_tuning.py::test_req017_plays_at_live_position` |
| 2 | playback | a segment ends | the next one plays without a menu | `tv_app/test_live_tuning.py::test_req017_continues_across_segments` |
| 3 | a last-watched channel | the app reopens | that channel is tuned | `tv_app/test_live_tuning.py::test_req017_reopens_last_channel` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-019-T01 | Media3 playlist from now-playing, seek to `offset_ms`, refresh before it runs out | UC-018-T04, UC-016-T02 | ~350 |
| SPEC-001-UC-019-T02 | Remember and retune the last channel | T01 (stacked) | ~100 |

#### SPEC-001-UC-020: Change channels
- As a viewer, I want CH+/−, D-pad and digit entry with a banner, so that I can flip like a cable box.
- Requirements: REQ-018
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | live TV | CH+/CH− or D-pad up/down is pressed | the next/previous channel tunes | `tv_app/test_channel_change.py::test_req018_channel_keys` |
| 2 | live TV | digits are typed | that channel tunes after a 2-second pause | `tv_app/test_channel_change.py::test_req018_digit_entry` |
| 3 | a channel tunes | — | a banner shows number, name, title and times for 5 seconds | `tv_app/test_channel_change.py::test_req018_banner_shown_for_five_seconds` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-020-T01 | Key handling: CH+/−, D-pad, digit entry | UC-019-T01 | ~250 |
| SPEC-001-UC-020-T02 | Channel banner | T01 (stacked) | ~200 |

#### SPEC-001-UC-021: No signal screen
- As a viewer, I want a retro "technical difficulties" screen that recovers on its own, so that outages don't need me to do anything.
- Requirements: REQ-020
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | the backend is down or a stream fails | the app is playing | the screen shows and it retries every 10 s, resuming when back | `tv_app/test_no_signal.py::test_req020_backend_down_shows_no_signal_and_recovers` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-021-T01 | No-signal screen and 10-second retry loop | UC-019-T01 (parallel with UC-020) | ~200 |

### SPEC-001-PHASE-05: Cable-box Guide on Google TV
- Branch: `spec-001/phase-05-guide`
- Depends on: SPEC-001-PHASE-04 (blocked until it merges)
- User-visible result: press Guide/Menu or OK to get a navigable cable-box grid with 3 hours visible and up to 24 hours ahead. Selecting a show on now tunes it; selecting a future show shows its details.
- Delivers: REQ-013, REQ-019

#### SPEC-001-UC-022: Guide data API
- As the TV app, I want programs per channel for a time window, so that I can draw the grid.
- Requirements: REQ-013
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | schedules | `GET /v1/guide?start_time&hours` | programs overlapping the window with all listed fields | `api/test_guide.py::test_req013_programs_overlap_window` |
| 2 | programs with breaks | the guide is fetched | commercial breaks are folded into the program | `api/test_guide.py::test_req013_commercials_folded_into_programs` |
| 3 | `hours` outside 1–24 or no zone on `start_time` | the guide is fetched | 400 problem details | `api/test_guide.py::test_req013_bad_params_are_400_problem` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-022-T01 | `GET /v1/guide` with validation and break folding | none | ~300 |

#### SPEC-001-UC-023: Navigable Guide grid
- As a viewer, I want a cable-box style Guide, so that I can see what's on and jump to it.
- Requirements: REQ-019
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | live TV | the Guide opens | rows per channel, 30-minute columns, 3 hours visible, now marked | `tv_app/test_guide.py::test_req019_guide_grid_layout` |
| 2 | the Guide | the user scrolls right | it reaches 24 hours ahead | `tv_app/test_guide.py::test_req019_scrolls_24_hours` |
| 3 | the Guide | a current or future program is selected | it tunes, or shows details | `tv_app/test_guide.py::test_req019_select_now_tunes_future_shows_details` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-023-T01 | Guide grid layout (Compose for TV) fed by `/v1/guide` | UC-022-T01 | ~350 |
| SPEC-001-UC-023-T02 | 24-hour scrolling, now/future selection, details panel | T01 (stacked) | ~250 |

### SPEC-001-PHASE-06: Manage channels and content in the web console
- Branch: `spec-001/phase-06-admin-console`
- Depends on: SPEC-001-PHASE-03 and SPEC-001-PHASE-04 (blocked until both merge)
- User-visible result: from a PC or phone, add, edit, renumber, disable or delete channels (including on-air windows and commercial weights), and start a rebuild. You can also search Plex content, put items into categories in bulk, and see commercial types and sync history.
- Delivers: REQ-028, REQ-029 (criteria 2–4)

#### SPEC-001-UC-024: Content categories
- As the admin, I want my own categories that channels can include or exclude, so that I can fix Plex's tagging without touching Plex.
- Requirements: REQ-028
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | media items | a category is created and items are bulk added/removed | assignments are stored in anjtv only | `channels/test_categories.py::test_req028_bulk_assign_and_remove` |
| 2 | a channel with `categories` / `exclude_categories` | a rebuild runs | items are included or excluded alongside Plex rules | `channels/test_categories.py::test_req028_channel_selects_and_excludes_by_category` |
| 3 | a category used by channels | it is deleted | assignments go and the using channels are reported | `channels/test_categories.py::test_req028_delete_reports_channels_using_it` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-024-T01 | Category tables, `GET/POST /v1/admin/categories`, `DELETE …/{category_name}`, `POST /v1/admin/category-assignments` | none | ~300 |
| SPEC-001-UC-024-T02 | Category include/exclude rules in sync and build | T01 (stacked) | ~200 |

#### SPEC-001-UC-025: Edit channels in the console
- As the admin, I want to edit the line-up from my phone, so that I don't need SSH to add a channel.
- Requirements: REQ-029 (criterion 2)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | the Channels page | a channel is added, edited, renumbered, disabled or deleted and a rebuild is started | the change is validated and applied | `admin_console/test_admin_console.py::test_req029_add_edit_delete_channel` |
| 2 | an invalid channel | it is saved | the error names the field and nothing changes | `admin_console/test_admin_console.py::test_req029_invalid_channel_shows_error` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-025-T01 | `GET/POST /v1/admin/channels`, `PATCH/DELETE …/{channel_number}` reusing REQ-002 validation; `POST /v1/admin/rebuilds` (202) | none | ~350 |
| SPEC-001-UC-025-T02 | Channels page: list, add/edit form (rules, slot, commercials and weights, availability), rebuild button | T01 (stacked) | ~400 |

#### SPEC-001-UC-026: Browse content and categorize in bulk
- As the admin, I want to search my media and tag many items at once, so that curating channels is quick.
- Requirements: REQ-029 (criterion 3)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | synced media | the admin searches/filters and assigns or removes categories in bulk | results and assignments are correct | `admin_console/test_admin_console.py::test_req029_content_search_and_bulk_category` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-026-T01 | `GET /v1/admin/media-items` with search, filters and paging | UC-024-T01 | ~250 |
| SPEC-001-UC-026-T02 | Content and Categories pages with bulk selection | T01 (stacked) | ~400 |

#### SPEC-001-UC-027: Commercials and sync pages
- As the admin, I want to see commercial types and recent syncs, so that I know what's on disk and when things last ran.
- Requirements: REQ-029 (criterion 4)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | commercial folders and past runs | the Commercials, Devices and Sync pages open | types with file counts, devices, and recent sync/rebuild runs are shown | `admin_console/test_admin_console.py::test_req029_other_pages` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-027-T01 | `GET /v1/admin/commercial-types`, `GET /v1/sync-runs` (recent runs, admin key); Commercials and Sync pages | none (parallel) | ~300 |

### SPEC-001-PHASE-07: Client certificates for self-built boxes (optional mTLS)
- Branch: `spec-001/phase-07-remote-access`
- Depends on: SPEC-001-PHASE-04 (blocked until it merges)
- User-visible result: on the LAN, with no Tailscale, a self-built Linux box can be made to need a client certificate as well as its device token; `anjtv-device-cert` issues and revokes them.
- Delivers: REQ-024

#### SPEC-001-UC-029: Optional mutual TLS for self-built boxes
- As the admin, I want an extra client-certificate check for Linux boxes, so that a stolen token alone isn't enough.
- Requirements: REQ-024
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | `ANJTV_CLIENT_CA_FILE` set | a box connects to the mTLS listener with an issued cert, or after it is revoked | it is accepted, or the handshake fails | `access/test_mtls.py::test_req024_client_cert_required_and_revocable` |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-029-T01 | mTLS listener on `ANJTV_MTLS_ADDRESS` requiring CA-signed client certs (with CRL) | none | ~250 |
| SPEC-001-UC-029-T02 | `anjtv-device-cert issue/revoke` CLI | T01 (stacked) | ~300 |

### SPEC-001-PHASE-08: Remote access over the tailnet
- Branch: `spec-001/phase-08-tailnet-access`
- Depends on: SPEC-001-PHASE-07 (blocked until it merges; the access rules also open its mTLS port)
- User-visible result: tagged devices (yours and invited friends') watch over the tailnet with HTTPS at `https://<name>.<tailnet>.ts.net`. Nothing is port-forwarded. Not needed while anjtv runs on the same LAN as Plex.
- Delivers: REQ-023 (criteria 2–3)
- Before it starts, Anjana sets up the Tailscale side (see [docs/tailnet-access.md](../tailnet-access.md), *Prerequisites*): MagicDNS and HTTPS certificates on, the two tags in `tagOwners`, a one-off pre-approved auth key tagged `tag:anjtv-server`, and her review of the access rules.

#### SPEC-001-UC-028: Tailnet-only remote access
- As the admin, I want anjtv reachable remotely only by tagged tailnet devices over HTTPS, so that friends can watch without opening my router.
- Requirements: REQ-023 (criteria 2–3)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | the LXC on the tailnet as `tag:anjtv-server` | a `tag:anjtv-client` device connects | it is served over HTTPS with a valid `*.ts.net` certificate | `access/test_network_exposure.py::test_req023_tailnet_https_and_tag` |
| 2 | an untagged tailnet peer not listed in the access rules | it connects | it is refused by the access rules | `access/test_network_exposure.py::test_req023_untagged_tailnet_peer_refused` (runs on an untagged node with `ACCEPTANCE_UNTAGGED_RUNNER=1`) |

- Tasks:

| Task | Summary | Depends on | Est. lines |
|---|---|---|---|
| SPEC-001-UC-028-T01 | `scripts/tailnet.sh local\|prod`: install Tailscale in the container, join as `tag:anjtv-server` with a one-off auth key (prompted or `TS_AUTHKEY`, sent on stdin, never stored), `tailscale serve --https=443` to `127.0.0.1:4242`; `/dev/net/tun` for Proxmox (`create-lxc.sh`) and the local Incus container; a device's last-seen address is its tailnet address behind `tailscale serve`; `acceptance.sh` finds the tailnet name. Relands the code first written in #71 (merged to PHASE-07, then reverted there) | none | ~200 |
| SPEC-001-UC-028-T02 | Access rules `deploy/tailscale/policy.hujson` (tag owners; tagged clients and named friends to the server on 443 and 4443 only; replaces the default allow-all rule) and the remote-access steps in `docs/deployment.md`; enable the two tailnet tests | T01 (stacked) | ~100 |

## Local deployment (MacBook)
The tested commands are in [`docs/deployment.md`](../deployment.md) (UC-030-T05), the single source for creating the local LXC, deploying and running the acceptance tests. Background, sample media tips and Google TV emulator/adb testing are in [`docs/dev/local-dev-mac.md`](../dev/local-dev-mac.md).

## Production deployment (Proxmox)
- Once: `scripts/proxmox/create-lxc.sh`, run as root on the Proxmox host over SSH. It creates the Debian 13 LXC with `pct create`, adds read-only media mount points (`mp0: <host path>,mp=/mnt/media,ro=1`) and UID mapping. From PHASE-08 it also adds `/dev/net/tun`.
- Each release: tag the phase merge (`v0.1.0` for PHASE-01, and so on), then run `scripts/deploy.sh prod v0.1.0` from the Mac. It connects to the container over SSH on the LAN, backs up `anjtv.db`, installs the release and restarts the service.
- Rollback: `scripts/deploy.sh prod --rollback` switches back to the previous release and restores its database backup.

## Coverage
| Spec requirement | Use cases |
|---|---|
| REQ-001 | SPEC-001-UC-001, SPEC-001-UC-030 (criterion 1, deployed) |
| REQ-002 | SPEC-001-UC-004 |
| REQ-003 | SPEC-001-UC-002, SPEC-001-UC-030 (criteria 2–3) |
| REQ-004 | SPEC-001-UC-012 (criteria 1, 2, 4), SPEC-001-UC-011 (criterion 3) |
| REQ-005 | SPEC-001-UC-010 |
| REQ-006 | SPEC-001-UC-011 |
| REQ-007 | SPEC-001-UC-004 |
| REQ-008 | SPEC-001-UC-005 |
| REQ-009 | SPEC-001-UC-007 |
| REQ-010 | SPEC-001-UC-007 (criterion 3), SPEC-001-UC-008 (criteria 1–2) |
| REQ-011 | SPEC-001-UC-009 |
| REQ-012 | SPEC-001-UC-016 |
| REQ-013 | SPEC-001-UC-022 |
| REQ-014 | SPEC-001-UC-016 |
| REQ-015 | SPEC-001-UC-016 |
| REQ-016 | SPEC-001-UC-018 |
| REQ-017 | SPEC-001-UC-019 |
| REQ-018 | SPEC-001-UC-020 |
| REQ-019 | SPEC-001-UC-023 |
| REQ-020 | SPEC-001-UC-021 |
| REQ-021 | SPEC-001-UC-013 |
| REQ-022 | SPEC-001-UC-014 |
| REQ-023 | SPEC-001-UC-017 (criterion 1), SPEC-001-UC-028 (criteria 2–3) |
| REQ-024 | SPEC-001-UC-029 |
| REQ-025 | SPEC-001-UC-003 (criteria 1–2), SPEC-001-UC-010 (criterion 3) |
| REQ-026 | SPEC-001-UC-002 (criterion 1), SPEC-001-UC-004 (criterion 2), SPEC-001-UC-010 (criterion 3) |
| REQ-027 | SPEC-001-UC-006 |
| REQ-028 | SPEC-001-UC-024 |
| REQ-029 | SPEC-001-UC-015 (criteria 1, 5; Devices), SPEC-001-UC-025 (2), SPEC-001-UC-026 (3), SPEC-001-UC-027 (4) |

## Status
<!-- One row per task. States: Not started · Blocked · In progress · In review · Merged to phase · Released · Deprecated -->
| Phase | Use case | Task | PR | State |
|---|---|---|---|---|
| PHASE-01 | UC-001 | T01 | #3 | Released |
| PHASE-01 | UC-001 | T02 | #4 | Released |
| PHASE-01 | UC-002 | T01 | #5 | Released |
| PHASE-01 | UC-002 | T02 | #6 | Released |
| PHASE-01 | UC-003 | T01 | #8 | Released |
| PHASE-01 | UC-004 | T01 | #9 | Released |
| PHASE-01 | UC-004 | T02 | #11 | Released |
| PHASE-01 | UC-004 | T03 | #12 | Released |
| PHASE-01 | UC-004 | T04 | #14 | Released |
| PHASE-01 | UC-005 | T01 | #15 | Released |
| PHASE-01 | UC-006 | T01 | #16 | Released |
| PHASE-01 | UC-030 | T01 | #13 | Released |
| PHASE-01 | UC-030 | T02 | #17 | Released |
| PHASE-01 | UC-030 | T03 | #18 | Released |
| PHASE-01 | UC-030 | T04 | #19 | Released |
| PHASE-01 | UC-030 | T05 | #20 | Released |
| PHASE-02 | UC-007 | T01 | #34 | Released |
| PHASE-02 | UC-008 | T01 | #35 | Released |
| PHASE-02 | UC-008 | T02 | #37 | Released |
| PHASE-02 | UC-009 | T01 | #40, #56 | Released |
| PHASE-03 | UC-010 | T01 | #30 | Released |
| PHASE-03 | UC-010 | T02 | #31 | Released |
| PHASE-03 | UC-010 | T03 | #38 | Released |
| PHASE-03 | UC-011 | T01 | #41 | Released |
| PHASE-03 | UC-011 | T02 | #43 | Released |
| PHASE-04 | UC-012 | T01 | #25 | Released |
| PHASE-04 | UC-013 | T01 | #27 | Released |
| PHASE-04 | UC-014 | T01 | #28 | Released |
| PHASE-04 | UC-015 | T01 | #42 | Released |
| PHASE-04 | UC-015 | T02 | #45 | Released |
| PHASE-04 | UC-016 | T01 | #33 | Released |
| PHASE-04 | UC-016 | T02 | #36 | Released |
| PHASE-04 | UC-016 | T03 | #39 | Released |
| PHASE-04 | UC-017 | T01 | #29 | Released |
| PHASE-04 | UC-018 | T01 | #32 | Released |
| PHASE-04 | UC-018 | T02 | #44 | Released |
| PHASE-04 | UC-018 | T03 | #46 | Released |
| PHASE-04 | UC-018 | T04 | #47 | Released |
| PHASE-04 | UC-019 | T01 | #48 | Released |
| PHASE-04 | UC-019 | T02 | #49 | Released |
| PHASE-04 | UC-020 | T01 | #50 | Released |
| PHASE-04 | UC-020 | T02 | #51 | Released |
| PHASE-04 | UC-021 | T01 | #52 | Released |
| PHASE-05 | UC-022 | T01 | #64 | Released |
| PHASE-05 | UC-023 | T01 | #65 | Released |
| PHASE-05 | UC-023 | T02 | #72 | Released |
| PHASE-06 | UC-024 | T01 | #66 | Released |
| PHASE-06 | UC-024 | T02 | #67 | Released |
| PHASE-06 | UC-025 | T01 | #68 | Released |
| PHASE-06 | UC-025 | T02 | #73 | Released |
| PHASE-06 | UC-026 | T01 | #74 | Released |
| PHASE-06 | UC-026 | T02 | #75 | Released |
| PHASE-06 | UC-027 | T01 | #76 | Released |
| PHASE-07 | UC-029 | T01 | #69 | Released |
| PHASE-07 | UC-029 | T02 | #70 | Released |
| PHASE-08 | UC-028 | T01 | | Blocked |
| PHASE-08 | UC-028 | T02 | | Blocked |

## Risks and Open Questions
- **UC-001-T01 is over 500 lines.** It merges FS42's upstream history, which can't be split meaningfully. It is the one planned size exception, and its PR will say why.
- **PHASE-04 is large** (10 use cases, about 18 PRs). It can't be split into smaller user-visible phases, because neither the API nor pairing is visible without the app. The Android tasks (UC-018 onward) can run in parallel with the backend API tasks.
- **Plex in acceptance tests (decided in UC-010-T01):** a small fake Plex HTTP server (`tests/acceptance/fixtures/fake_plex/`, standard library only) serves a tiny test library from a JSON seed, using the episode-length clips already in the local media folder. `scripts/deploy.sh local` runs it in the container as `anjtv-fake-plex.service` and points `ANJTV_PLEX_URL`/`ANJTV_PLEX_TOKEN` at it only while they are empty, so a real Plex URL and token, once set, always win. A real Plex Media Server container was rejected: it needs a claim token, a Plex account and minutes of library scanning per run. Acceptance tests stay black-box; only the Plex side is a fixture.
- **Plex client without `plexapi`:** Plex's JSON API needs only `requests` (already a dependency), and its responses can be validated with `jsonschema` (also already a dependency), which `plexapi`'s XML objects don't allow. So no new dependency is added.
- **TV app test driver:** Maestro or UI Automator, decided in UC-018-T02 after a quick trial on an emulator.
- **HTTP client:** the plan uses Retrofit. The spec allowed Ktor or Retrofit; Retrofit is the more common choice on Android TV and needs no coroutine engine setup.
- **Staging (decided by Anjana, 2026-12-06):** the local LXC is staging for now. `TARGET=staging` is an alias for `local`. A separate Proxmox staging LXC can be added later with `scripts/proxmox/create-lxc.sh`.
- **Lima specifics:** the `--set` port-forward and `template:debian-13` syntax are for Lima 2.x. UC-030-T01 confirms every command on your Mac and corrects `docs/deployment.md` if needed.
- **ARM64 dev vs x86-64 prod:** run the full regression suite on the Proxmox LXC before each phase PR.
- **Major-change reviews** (Anjana reviews herself, or decides an agent review is enough): UC-003-T01 (database), UC-012-T01 (auth), UC-013-T01 (pairing), UC-024-T01 (category tables), and the first TV app screens (UC-018-T04, UC-019-T01).

## Change Log
<!-- Newest first. ISO 8601 UTC. Every plan change after approval: what changed, why, PR, approval, use cases added / changed / deprecated. -->
| Date | Change | Reason | PR | Approved by | Use cases affected |
|---|---|---|---|---|---|
| 2026-12-07 | New PHASE-08 (remote access over the tailnet) takes UC-028 (REQ-023 criteria 2–3) out of PHASE-07, which now delivers only optional mTLS (UC-029, REQ-024) and works on the LAN. UC-028 gets a second task (T02: access rules, docs, enabling the tests); T01 relands the code from #71, which was reverted from the PHASE-07 branch. Tailscale prerequisites and access rules documented in `docs/tailnet-access.md`. | Anjana: Tailscale isn't needed while anjtv runs on the same LAN as Plex; tailnet requirements go in their own phase, reviewed separately | #80 | Approved by Anjana (chat, 2026-12-07T18:32Z) | UC-028 moved to PHASE-08 (task T02 added); PHASE-07 scope changed |
| 2026-12-06 | PHASE-06: UC-027-T01 adds `GET /v1/sync-runs` (admin key, recent syncs and rebuilds) for the Sync page; console rebuilds are recorded in `anjtv_sync_runs` with a `kind` column. UC-024 criterion 2's test checks now-playing instead of `/v1/guide`, so PHASE-06 doesn't need PHASE-05. | REQ-029 asks the Sync page for recent runs, but the spec's API list had only `/latest`; PHASE-05 and PHASE-06 run in parallel | #76 | 223433117+queenanjana@users.noreply.github.com (chat, decision card, 2026-12-06T16:02:00.000Z) | UC-027 changed (task), UC-024 changed (test mapping) |
| 2026-12-06 | PHASE-03: UC-010 criteria 1 and 2 also map to `anjtv-sync --json` tests (`test_req005_sync_reports_items_with_metadata`, `test_req005_sync_title_patterns_include_and_exclude`); the `/v1/guide` and admin-API tests stay pending, marked PHASE-05 and PHASE-06. Plex fixture decided (fake Plex server); Plex client uses Plex's JSON API over `requests` instead of `plexapi`; UC-010-T02 adds a migration for Plex tags on `anjtv_media_items`; UC-011-T01 shares PHASE-04's `anjtv/api/` modules. | PHASE-03 needs criteria it can pass without the Guide or admin API; fewer dependencies; the Plex fixture decision was due in UC-010-T01 | #26 | 223433117+queenanjana@users.noreply.github.com (chat, 2026-12-06T09:50:28.000Z) | UC-010, UC-011 changed (test mapping and task notes) |
| 2026-12-06 | PHASE-01: status rows filled in. Criteria whose tests need a later phase's interface (`anjtv-sync`, `/v1/guide`, `/v1/channels`, the admin API) now also map to PHASE-01 tests through `anjtv-build` and FS42's API; the later-phase tests stay pending and are marked with that phase. *Local deployment* now points to `docs/deployment.md`. | PHASE-01 has no client or admin API yet, so its criteria needed tests it can pass; one source for deployment steps | #22 | 223433117+queenanjana@users.noreply.github.com (chat, 2026-12-06T09:23:41.000Z) | UC-002, UC-003, UC-004, UC-005, UC-006 changed (test mapping only) |
