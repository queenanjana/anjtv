# Changelog

Newest first. One entry per released phase.

## SPEC-003-PHASE-04: Fades in every file, scan status, and breaks at the end (2026-12-15)
- Every cue-point scan now finds the file's fades (black with silence) and reads its chapter markers, even in files with chapters, and stores both (migration `0093_cue_fades.sql`). Cue points are still the chapters when usable, else the fades, so `even` channels pick the same times.
- Rows scanned before this release count as **not scanned**: they show no cue points and get no breaks inside the episode until the nightly scan (or Scan now) rescans them, soonest airing first.
- An episode with no cue points, or not scanned, on any channel, now plays without a break, and all its break time comes after it. When it gains cue points, that end break is split at them, with the same clips in order.
- Breaks now move by themselves after every build and `--extend`, after each scan or rescan, and after an override is saved. The console's Move breaks still runs it for everything.
- Console: each Content item shows **Scanned** or **Unscanned**, Filters gains **Scan** (All, Scanned, Unscanned), and the Cue points option reads "None or not scanned (breaks at end)". The Cue points page lists the **Fades** and **Chapters** found and marks fades on the bar; an unscanned item shows **Not scanned** with **Scan now**.
- API: `scan_status` in `GET /v1/admin/media-items` (filter `scan_status=scanned|not_scanned`) and in `GET …/cue-points`, which also gains `fade_times_ms` and `chapter_times_ms`.
- Deploy the server (the migration runs on start). Until the nightly scan catches up, older episodes play with their breaks at the end.

## Fix: the TV picks up moved breaks (2026-12-15)
- The TV app now checks the schedule every 30 seconds, and whenever its queue runs low. Queued segments that changed on the server (breaks moved to cue points, a program re-cut) are replaced before they play. If the segment playing now changed, the TV retunes at the live position.
- Before, a refresh only added segments with new start times. A program's breaks moved after the TV had queued it still played at the old places: a mid-scene break, then the new break as well.
- Install the new APK on each box. No server change.

## SPEC-003-PHASE-03: View, override and rescan cue points (2026-12-14)
- Each item on the Content page has a **Cue points** link. Its page shows the cue points on a timeline and as times (H:MM:SS.mmm), with the source, when it was last scanned, and badges for **Admin override** and **File changed since override** (or since scan).
- The admin can edit, add or remove times and **Save as override**: they're stored as source Manual and later scans keep them, even if the file is replaced. Times must be strictly increasing and inside the file, or the save is refused (422).
- **Remove override and rescan** (or **Rescan now** without an override) scans the file straight away and shows what it found; while the nightly scan is running it says to try later (409).
- API: `GET`/`PUT /v1/admin/media-items/{media_item_id}/cue-points` and `POST /v1/admin/media-items/{media_item_id}/cue-scans`.
## SPEC-006-PHASE-02: English subtitles from Plex (2026-12-14)
- With **Subtitles: On**, shows that have no English subtitles inside the file now show English subtitles from Plex: `.srt` files beside the media that Plex indexed, and subtitles Plex downloaded. A file's own English track still comes first; other languages never show.
- The Plex sync records each item's English external subtitles (SRT, WebVTT, ASS/SSA) in the new `anjtv_subtitle_streams` table (migration `0092_subtitle_streams.sql`). To find them it now reads full metadata for every episode too, which adds about one Plex request per 100 episodes to each sync. Subtitles Plex adds later arrive with the next sync.
- API: each now-playing segment gains `subtitles` (`language`, `format`, `url`); new `GET /v1/subtitles/{subtitle_id}` (device token) fetches the subtitle from Plex with the server's token: 404 problem details for unknown ids, 502 when Plex can't be reached. The TV keeps playing without subtitles when a fetch fails.
- Deploy the server (the migration runs on start), then start a Plex sync from the console so the table fills; install the new APK on each box.
- Staging: the fake Plex lists subtitle streams and serves them; channel 97 "Acceptance Plex Subtitles" plays the new fake Plex show "Acceptance Subtitles".
- Unit, integration and acceptance tests are written, but per the manual-tests rule they weren't run.

## SPEC-003-PHASE-02: Breaks at cue points (2026-12-14)
- Schedules built from now on put each commercial break at one of the episode's stored cue points: chapters, or black-and-silent moments. Before every build `anjtv-build` copies `anjtv_cue_points` into FS42's `chapter_points`, replacing FS42's own copies.
- When an episode has more cue points than its slot has breaks, break k of n goes at the cue point nearest k/(n+1) of the episode. With fewer, every cue point is used and the breaks get longer. A single break is cut in at its cue point instead of playing after the episode.
- Episodes not scanned yet, or with no cue points, keep evenly spaced breaks.
- **Move breaks to cue points** on the Sync page (or `anjtv-build --move-breaks`, `POST /v1/admin/rebuilds` with `"mode": "cues"`) applies cue points to the schedule already built: every program that hasn't started is re-cut at its cue points, with the same commercials, and keeps its start and end. Use it after scans have run; the daily extend uses cue points for new days anyway.
- Fixed: the latest run in the sync history (`GET /v1/sync-runs/latest`) now includes its summary, so a run's mode shows.
- Unit tests were run by hand for the files this phase touched; the unit, integration and acceptance suites weren't run (manual-tests rule).

## SPEC-006-PHASE-01: English audio, in-file subtitles and the Guide toggle (2026-12-14)
- Shows whose file has an English audio track now play it, even when another language is marked as the default. Files without English keep playing their default track.
- The Guide has a **Subtitles: Off / On** button right of **My anjtv** (Up from the first row, then Right; OK switches it). On shows English subtitles that are inside the file; other languages never show, even when marked default. Off shows none. It applies straight away and to every channel, and the TV remembers it; new TVs start with it off.
- English subtitles from Plex (`.srt` files beside the media, or downloaded by Plex) come in phase 2.
- The app's debug state reports `audio_language`, `subtitles_enabled`, `subtitle_language` and `guide_focus_subtitles`.
- Staging gains channels 96 (French audio marked default, English second, English and French subtitles inside) and 98 (French only), made by `scripts/dev/acceptance-setup.sh`.
- Unit and acceptance tests are written, but per the manual-tests rule they weren't run. Install the new APK on each box from Android Studio.

## SPEC-003-PHASE-01: Find and store cue points (2026-12-14)
- After every Plex sync, anjtv scans new and changed episodes in the background for their natural ad breaks: chapter markers first, otherwise moments that are both black and silent (a dark scene with sound doesn't count). Results go in the new `anjtv_cue_points` table (migration `0090_cue_points.sql`), one row per media item, with an `admin_override` column for phase 3.
- Each run takes episodes on the next 7 days of schedule first (soonest airing first), then the rest, newest first, so new shows and movies go ahead of the backlog.
- Each run stops at its budget and picks up where it left off next time: 4 hours by default, set on the console's Sync page (0 pauses scans), which also shows how many items have each kind of cue point. Migration `0091_settings.sql` adds `anjtv_settings` for it; `ANJTV_CUE_SCAN_MAX_MINUTES` still works when the console hasn't set one. With about 23,800 episodes lacking chapters, the first full pass takes about 7 weeks on the 4-core box.
- `anjtv-cue-scan --all-changed` scans more by hand; `anjtv-cue-scan --media-item-id N` scans one item now. The nightly sync starts the new `anjtv-cue-scan.service`.
- Console: the Content page shows each item's cue points (Chapters, Black + silence, None, Not scanned) and has a **Cue points** filter, including "None or not scanned (even spacing)". API: `GET /v1/admin/media-items` gains `cue_source` and a `cue_source` filter; `GET`/`PUT /v1/admin/cue-scan-settings` read and set the budget.
- Breaks don't move yet; that is phase 2.
- Unit tests were run by hand for the files this phase touched; the unit, integration and acceptance suites weren't run (manual-tests rule).

## SPEC-005-PHASE-02: Users, sign-in with email and code, and the TV account menu (2026-12-13)
- On first run, Setup fills in the anjtv server, `http://192.168.4.71:4242`; press OK to accept it, or change it. The address comes from `anjtv.defaultBackendUrl` in `tv-app/gradle.properties` (or `-Panjtv.defaultBackendUrl=...` at build time), so a new production address is a one-line change and a new APK.
- Everyone invited is now a **user** with a number and an email. Set `ANJTV_ADMIN_EMAIL` in `/etc/anjtv/anjtv.env` to your own address before deploying: it becomes a user (user #1 on a new database) and owns every TV paired before users existed.
- Beside the pairing code, Setup has **Or sign in with your invite**: type the email and its 6-character code, then Sign in. Every wrong email or code gets the same answer ("That email and code don't match an invitation…"). With just the email, **Send me a new code** emails one if that address is registered, and says the same either way (3 codes an hour per email, 10 requests an hour per address).
- The Guide has a **My anjtv** button above the grid (Up from the first row): it shows the account's email and its TVs, with Unpair on each (unpairing this TV goes back to Setup) and **Send me a code for another TV**.
- Console: a **Users** page (list, Add user); the Devices page shows each TV's user, 50 a page, with Search by user and Previous/Next, and the pairing approval picks the user (your own preselected); the Invites page shows whether a code was an invite or asked for on a TV.
- API: `GET`/`POST /v1/users`, `POST /v1/code-requests`, `/v1/me`, `/v1/me/devices`, `DELETE /v1/me/devices/{device_id}`, `POST /v1/me/code-requests`; `POST /v1/invite-redemptions` needs `email` with `invite_code`; `GET /v1/devices` gains `user_id`, `user_email`, `user` and `page` (replacing `invite_email`). Migration `0081_users.sql` turns everyone already invited into users.
- Unit tests (Python and Kotlin) and acceptance tests are written, but per the manual-tests rule they weren't run. The APK wasn't built here (the cloud session has no Android SDK); the `tv-app` workflow builds it.

## SPEC-005-PHASE-01: Email invites in the console (2026-12-13)
- The console has an **Invites** page. Type an email address and press Send: the person gets a 6-character code that signs in one TV. It works once and expires after 24 hours. The page lists every invite (Waiting, Email failed, Used, Expired, Cancelled) with Resend (a new code; the old one stops working) and Cancel.
- `POST /v1/invite-redemptions` turns a code into a device token. Every bad code gets the same answer. Five wrong codes from one address lock it out for 15 minutes (`ANJTV_INVITE_LOCKOUT_MINUTES`), and 30 overall lock out everyone.
- The Devices page shows which invite each TV came from; revoking it doesn't bring the code back.
- Email goes out over SMTP with TLS only. Set `ANJTV_SMTP_HOST`, `ANJTV_SMTP_PORT`, `ANJTV_SMTP_USERNAME`, `ANJTV_SMTP_PASSWORD` and `ANJTV_SMTP_FROM` in `/etc/anjtv/anjtv.env` (see docs/deployment.md, "Invites by email").
- Staging runs a fake SMTP server (`anjtv-fake-smtp.service`) for the invite acceptance tests.
- Unit and acceptance tests are written, but per the manual-tests rule they weren't run.

## SPEC-004-PHASE-01: Refresh breaks (2026-12-13)
- The console's Sync page has a **Refresh breaks** button (also `POST /v1/admin/rebuilds` with `"mode": "breaks"`, and `anjtv-build --refresh-breaks`). It keeps the schedule and swaps only the filler in its breaks, from static to the commercial placeholder card, so no show moves. It takes seconds instead of a full rebuild.
- The placeholder clip is now 10.042 s, as long as `static.mp4`, so a swapped break never runs past the end of its file. `install.sh` replaces an older placeholder on deploy.
- Unit and acceptance tests are written, but per the manual-tests rule they weren't run.

## SPEC-002-PHASE-01: Sound for Dolby episodes (2026-12-13)
- Episodes with AC3 or E-AC3 audio (about 56% of the catalogue) now have sound on boxes without a Dolby decoder, including the Android TV emulator. The TV app bundles Media3's FFmpeg audio decoder (AC3, E-AC3, DTS) and uses it only when the box has no decoder or passthrough of its own.
- The app's debug state reports `audio_format`, `audio_supported` and `ffmpeg_audio_decoders`, and the app logs a warning when a segment's audio can't be decoded.
- `tv-app/scripts/build-ffmpeg-decoder.sh` rebuilds the decoder `.aar` (NDK r28c) after a Media3 upgrade.
- Staging gets Dolby test channels 94 (AC3) and 95 (E-AC3).
- Checked on the emulator: Voyager (AC3 5.1, ch 3) plays a started 6-channel AudioTrack. Unit tests: 41 passed. The integration and acceptance tests are written, but per the manual-tests rule they weren't run.

## SPEC-001-PHASE-07: Client certificates for self-built boxes (2026-12-07)
- Optional mutual TLS, on the LAN with no Tailscale: set `ANJTV_CLIENT_CA_FILE` and `ANJTV_MTLS_ADDRESS` (`IP:PORT`, e.g. the LAN IP and 4443) and the backend also listens there, requiring a client certificate from the anjtv device CA as well as the device token.
- `anjtv-device-cert issue <name>` makes a key and certificate; `anjtv-device-cert revoke <name>` takes effect on the next connection, without a restart.
- Local deploys turn the listener on at `https://127.0.0.1:4443` for the acceptance tests.
- Remote access over the tailnet moves to a follow-up phase (PHASE-08, planned in PR #80).

## SPEC-001-PHASE-06: Manage channels and content in the web console (2026-12-06)
- Categories: your own tags for Plex items. `GET/POST /v1/admin/categories`, `DELETE /v1/admin/categories/{category_name}` (reports the channels that used it) and `POST /v1/admin/category-assignments` (bulk add/remove, all or nothing). Channels can include `categories` and leave out `exclude_categories`.
- Channels API (admin key): `GET/POST /v1/admin/channels`, `PATCH/DELETE /v1/admin/channels/{channel_number}`. Invalid definitions get 422 problem details with an `errors` list per field; duplicate numbers get 409. Changes apply at the next build.
- `POST /v1/admin/rebuilds` rebuilds schedules now (optionally after a Plex sync); `{"wait": true}` waits for the result. Console rebuilds are recorded as runs of kind `rebuild`.
- `GET /v1/admin/media-items`: search and filter Plex items (show, year, collection, genre, category, channel) with paging.
- `GET /v1/admin/commercial-types` and `GET /v1/sync-runs` (recent syncs and rebuilds).
- Admin console pages: Channels (add, edit, delete, rebuild), Content (search, filter, bulk category changes), Categories, Commercials and Sync (recent runs, sync or rebuild now).
- Verified on the local LXC: `make acceptance TARGET=local` 97 passed; the 2 failures were one racy console test, fixed and re-run (admin console tests 15 passed). Later-phase tests stay pending.

## SPEC-001-PHASE-05: Cable-box Guide on Google TV (2026-12-06)
- `GET /v1/guide?start_time=<ISO time with zone>&hours=<1..24>` (device token; defaults: now, 3 hours): per visible channel, the programs overlapping the window with title, show, season/episode, year, summary and UTC start/end. Commercial breaks are folded into their program; metadata comes from Plex, or from the file name (`S01E02`) for folder files. Bad `hours` or a zone-less time gets 400 problem details.
- TV app: Menu, OK (or the Guide key, where the TV passes it to apps) opens a full-screen Guide: channels as rows, 30-minute columns, 3 hours on screen, a red NOW tab with what has aired shaded, times in the TV's local time zone. Arrows move cell by cell and scroll up to 24 hours ahead, even past movies and off-air channels.
- OK on a program on now tunes it; on a future program it shows its details (show, episode, year, day and times, summary). Back or OK returns; Menu closes the Guide.
- Verified on the local LXC: 100 acceptance tests passed (later-phase tests pending), and the 4 Guide tests passed on the Google TV emulator.

## SPEC-001-PHASE-04: Watch live TV on Google TV (2026-12-06)
- `/v1` API on FS42's server: device tokens (stored hashed) for clients, `ANJTV_API_KEY` for admin endpoints, RFC 9457 problem details. `/v1/` and `/admin` bypass FS42's own login; everything else stays behind it.
- Device pairing: the TV asks `POST /v1/device-pairings` for a 6-character code; the admin approves it with a name; the TV collects its token once. Codes expire after 10 minutes (and approval gives the TV a fresh 10 minutes), at most 5 are open, and requests are rate-limited per address (behind `tailscale serve`, per forwarded tailnet address).
- Devices: `GET /v1/devices` lists paired TVs with last-seen time and address; `DELETE /v1/devices/{device_id}` revokes one, and its next request gets 401.
- Client API: `GET /v1/channels`, `GET /v1/channels/{n}/now-playing` (live segment, offset and the next 10), `GET /v1/media/{media_id}` (catalogued files only, with range support; ids, never paths).
- The backend listens only on `ANJTV_BIND_ADDRESSES`.
- Admin console at `/admin`: admin-key login with a 12-hour `HttpOnly`/`SameSite=Strict` session cookie, mobile first, and a Devices page to approve pairing codes and revoke TVs. Channel, content and sync pages come in later phases.
- Google TV app (`tv-app/`, Kotlin + Compose for TV + Media3; debug APK from the `tv-app` workflow): Setup and pairing screens (token in the Android Keystore), live playback at the live position (timed on the backend's clock, so a TV with a wrong clock stays on schedule), CH+/−, D-pad and digit tuning, a 5-second channel banner (times in the TV's local time zone), reopening on the last channel, and a No Signal screen that retries every 10 seconds.
- CI: `tv-app.yml` runs on PRs and pushes to `main` only, and cancels superseded runs.

## SPEC-001-PHASE-02: Commercials by folder (2026-12-06)
- Each subfolder of `ANJTV_COMMERCIALS_DIR` is a commercial type; added or removed files apply at the next build, with no config change.
- Per channel: `commercials` unset (every type), a list of types, a table of type = weight, or `false` (commercial-free). Unknown types fail validation and list the available ones. How-to at the top of `config/anjtv.example.toml`.
- Breaks are all commercials, weighted by type; with no commercial files, breaks use static filler and the build warns once per channel.
- No dead air: what's left of a slot after the last clip that fits plays static (`runtime/static_long.mp4`, made by `install.sh`).
- `anjtv-build --report [--json]`: files per type, and per channel commercial plays by type and dead air seconds.
- Verified on the local LXC: `make acceptance TARGET=local` passes (29 passed, 0 failed; later-phase tests pending).

## SPEC-001-PHASE-03: Plex-fed channels (2026-12-06)
- `anjtv-sync` reads every Plex show and movie library and fills channels by rules: library, collection, label, genre, year range, exact titles, title patterns and folders, with `exclude_title_patterns`. Plex paths map to local ones with `ANJTV_PLEX_PATH_MAP`; items outside `ANJTV_MEDIA_DIRS` or unreadable are skipped and reported. `--json` prints the summary.
- Plex metadata (title, show, season/episode, year, summary, duration, tags) is stored in `anjtv_media_items` and written as Kodi `.nfo` files next to each catalogued item, so FS42 shows it. `anjtv-build` keeps the Plex items between syncs.
- Plex webhook (Plex Pass): `POST /v1/plex/webhooks?key=<ANJTV_WEBHOOK_SECRET>`; `library.new` triggers one sync and rebuild about 2 minutes after a burst of additions. Other events are ignored.
- Nightly sync at 03:30 UTC (`anjtv-sync.timer`); `GET /v1/sync-runs/latest` (admin key) shows the last run and the next nightly one.
- Local deploys run a fake Plex server for the acceptance tests and use it only while the Plex settings are empty.
- Verified on the local LXC: `make acceptance TARGET=local` passes (42 passed; later-phase tests pending).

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
