# SPEC-003: Commercial breaks at each episode's natural cue points

- Status: Approved
- Author: Claude (for Anjana)
- Created: 2026-12-13T13:25:00.000Z
- Revised: 2026-12-14T17:15:00.000Z (design written; admin view, override and rescan added at Anjana's request)
- Revision 2: 2026-12-14T20:30:00.000Z (Anjana, after a test scan on production: the library is 34,682 items, not ~1,800; scan scheduled episodes first, 4-hour default budget, budget editable in the console)
- Revision 3: 2026-12-14T21:29:00.000Z (Anjana: move breaks to cue points in the schedule already built, without a rebuild)
- Revision 4: 2026-12-15T04:00:00.000Z (Anjana: a sitcom break pattern with breaks only at fades to black; breaks at the end for episodes with no cue points, on every channel; breaks moved automatically after each scan; scanned / unscanned status and filter in the console)
- PR: #91, revision 2: #116, revision 3: #119, revision 4: #124
- Approved by: 223433117+queenanjana@users.noreply.github.com (chat) for revision 1, revision 2, revision 3 and revision 4
- Approved at: 2026-12-14T17:20:43.000Z (revision 1); 2026-12-14T20:36:44.000Z (revision 2); 2026-12-14T21:30:01.000Z (revision 3); 2026-12-15T04:05:37.000Z (revision 4)
- Requirements: adds REQ-031, REQ-038, REQ-039 · changes REQ-031, REQ-038, REQ-039 (revision 4) · retires none
- Interfaces: `cli:anjtv-build` · `cli:anjtv-sync` · `cli:anjtv-cue-scan` · `table:anjtv_cue_points` · `table:anjtv_media_items` · `file:/etc/anjtv/anjtv.env` · `table:anjtv_settings` · `GET /v1/admin/cue-scan-settings` · `PUT /v1/admin/cue-scan-settings` · `screen:AdminSync` · `GET /v1/admin/media-items` · `GET /v1/admin/media-items/{media_item_id}/cue-points` · `PUT /v1/admin/media-items/{media_item_id}/cue-points` · `POST /v1/admin/media-items/{media_item_id}/cue-scans` · `screen:AdminContent` · `screen:AdminCuePoints` · `GET /v1/channels/{channel_number}/now-playing` · `GET /v1/guide` · `table:anjtv_channels` · `table:liquid_blocks` · `POST /v1/admin/channels` · `PATCH /v1/admin/channels/{channel_number}` · `screen:AdminChannels`
- Supersedes: none

## Problem / Goal
- Breaks should fall where a broadcast episode has its natural act breaks (between scenes), like real TV.
- FS42 can already place breaks at stored cue points, in this order of preference:
  1. chapter markers embedded in the file (FS42 table `chapter_points`);
  2. black frames found by an ffmpeg scan (FS42 table `break_points`);
  3. otherwise breaks spaced evenly: the episode length divided by the number of breaks (`fs42/reel_cutter.py`).
- In anjtv almost every episode ends up in case 3, because neither scan ever runs:
  - `anjtv-build` builds catalogues with `skip_chapter_scan=True` (`anjtv/fs42_runner.py`), so chapter markers are never read;
  - the black-frame scan runs only from FS42's manual `station_42.py --break_detect_dir`, which nothing calls.
- FS42's black-frame scan is also too eager: any black gap of 0.1 s counts (fades, dark scenes), and when there are more cue points than breaks it picks them by list position, not by time.
- Goal: find cue points for every synced media item, store them in anjtv's own table, place breaks at them, and let the admin see, correct and rescan them in the console.
- Revision 4 (Anjana, 2026-12-15, after watching breaks on Sitcom Gold): picking chapter markers nearest an even split gives broadcast-wrong breaks (227 S04E07 would break at 8:04, 11:10 and 16:37, three minutes apart). An 80s or 90s sitcom breaks after the opening credits, at the mid-episode fade to black, and after the closing credits, each break about 2 minutes. So:
  - a channel can use a **sitcom** break pattern: an opening break, an act break and an end break, and a mid-episode break only ever at a detected fade to black;
  - an episode with no cue points (not scanned, or scanned with nothing usable) plays without interruption and gets all its break time at the end, on every channel;
  - a finished scan moves that episode's upcoming breaks straight away, so scanning in airing order (revision 2) is enough to have every episode scanned and placed before it airs;
  - the console shows whether each episode has been scanned, and an unscanned episode has no cue points at all.

## Scope
- In:
  - scanning each media item for cue points (chapters first, then black frames together with silence), incrementally, in the background;
  - storing them in a new anjtv table, `anjtv_cue_points`, keyed by media item, with an `admin_override` flag;
  - handing them to FS42 at build time and choosing which cue points to use when there are more than the slot needs;
  - listing media items whose breaks fall back to even spacing;
  - viewing, overriding and rescanning one media item's cue points in the admin console;
  - (revision 4) a per-channel break pattern (`even` or `sitcom`), breaks at the end for items with no cue points, moving breaks after each scan, and scan status in the console.
- Out:
  - which commercials play in a break (REQ-009, REQ-010) and the placeholder card (REQ-011);
  - Plex intro/credits markers (they mark intros and credits, not act breaks);
  - comskip-style detection of commercials inside recordings (the library has no recorded broadcasts with ads in them);
  - files on folder-fed channels that are not Plex media items: they keep case 3;
  - choosing commercials to suit the show or its era (a later spec, once there is a commercial library); revision 4 keeps FS42's choice: the least-played clips that fit, ties at random, picked when a program is added to the schedule.
  - the Content page's layout (Anjana will redesign it later).

## Requirements & Acceptance Criteria
### REQ-038: Cue-point scan and storage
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

### REQ-031: Commercial breaks at natural cue points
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

### REQ-039: View, override and rescan cue points in the console
- WHEN the admin opens a media item's cue points (console, or `GET /v1/admin/media-items/{media_item_id}/cue-points`) THE SYSTEM SHALL show its scan status, its cue times, their source, whether they are an admin override, when it was scanned, whether the file has changed since then, and (revision 4) the fades and chapter markers the scan found; an item that hasn't been scanned SHALL show "Not scanned" and no times.
- WHEN the admin saves cue times (`PUT …/cue-points` with `cue_times_ms`) THE SYSTEM SHALL store them with source `manual` and `admin_override` set, and use them for schedules built from then on.
- WHEN cue times are saved that are not strictly increasing or not inside the file (greater than 0 and less than its duration) THE SYSTEM SHALL reject them with 422 and `application/problem+json`, and keep the stored ones.
- WHEN a media item has `admin_override` set THE SYSTEM SHALL keep its cue times on every later scan, even after its file is replaced, and SHALL show that the file has changed since the override.
- WHEN the admin chooses "Remove override and rescan" (`POST …/cue-scans`) THE SYSTEM SHALL clear `admin_override`, scan the file again straight away, and return the new cue points.
- WHEN the admin views the content list THE SYSTEM SHALL show each item's scan status (Scanned or Unscanned) and cue source, and let the admin filter by scan status (All, Scanned, Unscanned) and to items with no cue points (whose breaks come at the end). (Revision 4 adds scan status and its filter.)

## Design
### Data
- Migration `0090_cue_points.sql` adds `anjtv_cue_points`; revision 2 adds `anjtv_settings` in `0091_settings.sql`:

  ```sql
  CREATE TABLE anjtv_settings (                  -- console-editable settings (revision 2)
      setting_key TEXT PRIMARY KEY,              -- cue_scan_max_minutes
      value       TEXT NOT NULL,                 -- JSON
      updated_at  TEXT NOT NULL
  );
  CREATE TABLE anjtv_cue_points (
      media_item_id  INTEGER PRIMARY KEY REFERENCES anjtv_media_items(media_item_id) ON DELETE CASCADE,
      source         TEXT    NOT NULL,             -- chapters, black_silence, manual, none
      cue_times_ms   TEXT    NOT NULL,             -- JSON list of ints, strictly increasing
      admin_override INTEGER NOT NULL DEFAULT 0,   -- 1: scans never replace cue_times_ms
      file_size      INTEGER NOT NULL,             -- at the last scan (or the override)
      file_mtime     TEXT    NOT NULL,             -- UTC, 2026-12-05T18:49:12.345Z
      scanned_at     TEXT,                         -- last scan; NULL for an override never scanned
      updated_at     TEXT    NOT NULL
  );
  CREATE INDEX anjtv_cue_points_source ON anjtv_cue_points(source);
  ```

- A media item with no row is `not_scanned`. When a sync drops a media item, its row goes with it (cascade).
- `anjtv_cue_points` is the source of truth. FS42's `chapter_points` and `break_points` tables become a copy that `anjtv-build` writes (below).

### Scanning (`anjtv/cues/`, new module)
- `anjtv-cue-scan` CLI: `[--media-item-id N] [--all-changed] [--max-minutes M] [--json]`. It runs under `nice -n 10` and holds a lock file so two runs never overlap.
- Order per file:
  1. `ffprobe -show_chapters`: chapter starts, apart from 0, are the candidate cue points.
  2. If no chapter boundary survives the 60 s rules: one ffmpeg pass on a scaled-down picture (`scale=160:-2,fps=5`) with `blackdetect=d=0.3:pix_th=0.10` on the video and `silencedetect=n=-50dB:d=0.3` on the audio. A cue point is the midpoint of each overlap of a black stretch with a silence.
- Then the 60 s rules from REQ-038 (the same as FS42 applies to its own black-frame scan today).
- A row with `admin_override = 1` is never rewritten by a scan; the scan only reads the file's size and modified time to report "file changed".
- `anjtv-sync` (nightly, webhook and manual) starts `anjtv-cue-scan --all-changed` in the background when it finishes, after the build it already triggers, so a sync never waits on scanning.
- Order (revision 2): items in the next 7 days of built schedule (FS42's stored blocks, resolved to media items by file path), soonest airing first; then the other items that need a scan, newest `anjtv_media_items.updated_at` first, so new content (episodes or movies) goes ahead of the backlog.
- Budget: `anjtv_settings.cue_scan_max_minutes` if the admin set one, else `ANJTV_CUE_SCAN_MAX_MINUTES` (env file, documented in `.env.example`), else 240. `--max-minutes` on the command line overrides all three for that run.
- Movies are scanned like episodes. Their DVD chapters (scene selections) are usually several per hour, so REQ-031 picks the ones nearest an even split.

### Build
- Before building catalogues, `anjtv-build` writes each scheduled media item's cue points into FS42's `chapter_points` table (as FS42's segment JSON), and deletes FS42's `chapter_points`/`break_points` rows for items with none. FS42 keeps `skip_chapter_scan=True`, so it never scans on its own.
- `LiquidBlock.clip_break_points` (FS42 fork) changes from picking by list position to picking by time: for break k of n, the unused cue point nearest to k/(n+1) of the content length, keeping their order.
- Break count and lengths still come from FS42's existing rules (`break_duration`, the slot's spare time). Fewer cue points than breaks gives fewer, longer breaks, which is FS42's behaviour today.

### Move breaks in place (revision 3)
- `anjtv-build --move-breaks` (and `POST /v1/admin/rebuilds` with `"mode": "cues"`, which runs it in the background like `"mode": "breaks"`). Like Refresh breaks (REQ-032), it edits `liquid_blocks.plan_json` in one `BEGIN IMMEDIATE` transaction and never calls FS42's builder.
- For each block whose `start_time` is after now and whose plan plays one feature file in several pieces with breaks between them: the file's cue points come from `anjtv_cue_points` (by real path). The breaks between pieces are kept in order, each break being the run of non-feature entries between two pieces. With n breaks, cue points are picked by the same time rule as the build; with fewer cue points than breaks, neighbouring breaks are joined so there is one per cue point. The pieces are re-cut at the chosen cue points. Bumps before the first piece or after the last stay where they are.
- The block's entries are the same clips with the same total length, so the program's start and end and the next block don't move. Blocks with no cue points, or that play several files (clip blocks), are left alone.
- The run summary records `mode: cues` and the number of programs moved per station.

### API (admin key, `/v1/admin`)
- `GET /v1/admin/media-items`: each item gains `cue_source`; new filter `cue_source`.
- `GET /v1/admin/media-items/{media_item_id}/cue-points` → `200`:
  `{"media_item_id", "duration_ms", "source", "cue_times_ms", "admin_override", "scanned_at", "file_changed"}` (404 problem for an unknown item).
- `PUT /v1/admin/media-items/{media_item_id}/cue-points` with `{"cue_times_ms": [...]}` → `200` with the same body (source `manual`, `admin_override: true`); 422 problem for an invalid list.
- `POST /v1/admin/media-items/{media_item_id}/cue-scans` → clears the override, scans now (one file, up to a few minutes), `200` with the new cue points; 409 problem while a background scan holds that file.

### Scan settings API (revision 2)
- `GET /v1/admin/cue-scan-settings` → `200` `{"max_minutes", "max_minutes_source" ("console", "env" or "default"), "cue_sources": {"chapters": n, "black_silence": n, "manual": n, "none": n, "not_scanned": n}}`.
- `PUT /v1/admin/cue-scan-settings` with `{"max_minutes": 0-1440}` → `200` with the same body; 422 problem otherwise. `0` pauses background scans.

### Console
- Sync page (revision 3): a "Move breaks to cue points" button beside Refresh breaks, with a note that it keeps today's schedule and only moves breaks in programs that haven't started.
- Sync page: a "Cue-point scan" section with the nightly budget (minutes, Save) and the count of items by cue source, so the admin can watch the backlog shrink.
- Content page: a "Cue points" column (Chapters, Black + silence, Manual, None, Not scanned) and a "Cue points" filter, including "None or not scanned (even spacing)".
- A media item's page (`screen:AdminCuePoints`): a bar showing the episode's length with a mark at each cue point, and the list of times as `H:MM:SS.mmm`, editable (add, remove, change). "Save as override" stores them. An "Admin override" badge, with "File changed since override" when it applies, and a "Remove override and rescan" button.
- A note on the page: changes apply to schedules built from now on (the next extension, or a Rebuild for days already scheduled).

### Revision 4: break patterns, breaks at the end, scan status
**Data.** Migration `0093_cue_fades.sql`:

```sql
ALTER TABLE anjtv_cue_points ADD COLUMN fade_times_ms    TEXT;  -- JSON list of ints; NULL: scanned before revision 4
ALTER TABLE anjtv_cue_points ADD COLUMN chapter_times_ms TEXT;  -- JSON list of ints; NULL: scanned before revision 4
```

- A row with `fade_times_ms` NULL and no `admin_override` counts as **not scanned**: `cue_source` and `scan_status` say `not_scanned`, the API and console show no times for it, and it is not exported to FS42 or used by a move. The 60 s rules apply to all three lists.
- An admin override counts as scanned. On a `sitcom` channel its cue times are used as fades.
- A channel's definition (`anjtv_channels.definition`, REQ-002) gains `break_pattern`: `even` (default when missing, so existing channels and line-up files keep working) or `sitcom`.

**Scan.** Every scan runs `ffprobe -show_chapters` and the one ffmpeg black and silence pass, and stores both lists. `cue_times_ms` and `source` are chosen as before (chapters, else fades), so `even` channels place breaks exactly as revision 3 did. Measured on production on 2026-12-15 while channels played, the full pass took 15 s to 2 min per 22-minute episode. The order of revision 2 (next 7 days of schedule, soonest airing first) is unchanged. The schedule runs 8 days ahead, so every episode is scanned days before it airs.

**Placement.** All placement goes through the move of revision 3 (`anjtv/channels/move_breaks.py`), generalized. FS42 still builds programs as it does today, using cue points copied to `chapter_points` for `even` channels. After every build or `--extend`, after every scan that stores cue points, after an override, and after a channel's pattern changes, anjtv re-cuts the affected programs that haven't started (one `BEGIN IMMEDIATE` transaction each time). For a block that plays one feature file:
1. Its break clips (every non-feature entry between and after the pieces, in order) form one list. Bumps before the first piece stay where they are.
2. The cut points come from the channel's pattern:
   - `even`: as revision 3, with the block's current number of breaks;
   - `sitcom`: the opening and act fades by the windows above, and the end;
   - no cue points: none.
3. The pieces are re-cut at those points. The clips are dealt out in order: each break takes clips until it reaches its target length (a third of the spare time on `sitcom`, the same share as before on `even`), and the end break takes the rest.
4. The block's total length doesn't change, so the program's start and end and the next program don't move.

Blocks that play several files, and programs already on air, are left alone.

**Commercials.** Unchanged (Out of scope). The clips FS42 picked when the program was added are kept and only regrouped.

**API.**
- `GET /v1/admin/media-items`: each item gains `scan_status`; new filter `scan_status=scanned|not_scanned`.
- `GET …/cue-points`: gains `scan_status`, `fade_times_ms` and `chapter_times_ms`, which are empty lists when not scanned.
- `POST`/`PATCH /v1/admin/channels` and the channel list: `break_pattern`.

**Console.**
- Content page: a Scanned / Unscanned badge on each item. Under Filters, a "Scan" select with All, Scanned and Unscanned. The Cue points filter's last option reads "None or not scanned (breaks at end)".
- Cue points page: the scan status. For a scanned item, its fades and chapter markers as two read-only lists, with fades also marked on the bar. For an unscanned item, "Not scanned", no times, and a "Scan now" button (the same call as rescan).
- Channels page: a "Break pattern" select (Even, Sitcom) with a one-line note on each.

## Risks, Open Questions, Alternatives Considered
- **Scan cost (measured 2026-12-14 on production).** The library is 34,682 items (about 18,000 hours); 10,878 have usable chapters (0.1 s each) and 23,794 need the black-and-silence scan. With the LXC at 4 cores that scan runs about 57 times faster than real time using about 3 cores and 60 MB, so the backlog is about 7 weeks at 4 hours a night. Scheduled episodes go first, so what airs is covered within days. The library will grow (more shows and movies); new items go ahead of the backlog.
- **Accuracy.** Dark scenes are excluded by requiring silence too. Remaining mistakes are fixed with an admin override (REQ-039).
- **Upstream code.** `clip_break_points` is in our FS42 fork; the change is small and keeps its inputs and outputs.
- **Revision 4: missed fades.** Some episodes cut straight from the theme to a scene with no fade. They get no opening break and a longer end break. Fix one by hand with an override, which counts as fades on a `sitcom` channel.
- **Revision 4: scan cost.** Files with chapters now get the full black and silence pass too, about 15 s to 2 min per sitcom episode on production. Scheduled episodes still go first, and the schedule runs 8 days ahead, so an airing episode is normally scanned days before it airs.
- **Revision 4: no chapters on `sitcom` channels.** A tie-break that preferred fades with a chapter marker within 5 s was proposed and dropped in review (Anjana): it saved nothing, since every file gets the fade pass anyway, and wasn't backed by data. Chapters still set `even` channels' cue points and are shown on the Cue points page.
- **Alternatives.** Keeping cue points only in FS42's tables (keyed by path, with no tie to Plex items and no override) was rejected: Anjana wants them in anjtv's tables, editable. Plex markers and comskip are out of scope (above).

## Test Plan
Fixture: `tests/acceptance/cue_points/conftest.py` makes four 22-minute clips on the backend host with ffmpeg, in `ACCEPTANCE_CUE_MEDIA_DIR` (default `/media/shows/cuepoints`), which the staging fake Plex lists as the show "Acceptance Cue Points" (`seed.json`):
1. chapters at 264 s, 528 s, 792 s and 1056 s;
2. black and silence together at 400 s, 800 s and 1100 s, plus a black stretch with sound at 600 s;
3. no chapters, black or silence;
4. (revision 4) fades at 120, 200, 600, 700 and 1000 s and chapter markers at 200, 400, 600 and 1000 s: on a `sitcom` channel the opening break is at 120 s (the earliest fade in 60–240 s) and the act break at 700 s (the fade nearest 660 s); the chapter markers at 200 and 600 s don't change that.

Revision 4 also makes a never-scanned copy of clip 4 (`unscanned_item`), with background scans paused while it exists, and sets a channel's `break_pattern` through the channel API.

| Requirement | Acceptance test (tests/acceptance/…) | Unit tests (tests/unit/…, added during build) |
|---|---|---|
| REQ-038 | `cue_points/test_cue_scan.py::test_req038_chapters_are_cue_points` | chapter parsing; 60 s rules |
| REQ-038 | `cue_points/test_cue_scan.py::test_req038_black_with_silence_are_cue_points` | black/silence overlap |
| REQ-038 | `cue_points/test_cue_scan.py::test_req038_dark_scene_with_sound_is_not_a_cue_point` | |
| REQ-038 | `cue_points/test_cue_scan.py::test_req038_no_cue_points_listed_as_none` | |
| REQ-038 | `cue_points/test_cue_scan.py::test_req038_unchanged_file_not_rescanned` | changed-file detection |
| REQ-038 | `cue_points/test_cue_scan.py::test_req038_replaced_file_rescanned` | |
| REQ-038 | `cue_points/test_cue_scan.py::test_req038_scan_stops_at_time_budget` | budget handling |
| REQ-038 | `cue_points/test_cue_order.py::test_req038_scheduled_items_scanned_first` | scan order |
| REQ-038 | `cue_points/test_cue_settings.py::test_req038_budget_set_in_console` | settings precedence |
| REQ-038 | `cue_points/test_cue_settings.py::test_req038_invalid_budget_rejected` | |
| REQ-038 | `cue_points/test_cue_settings.py::test_req038_console_shows_budget_and_counts` | |
| REQ-031 | `cue_points/test_break_placement.py::test_req031_breaks_start_at_cue_points` | cue export to FS42 tables |
| REQ-031 | `cue_points/test_break_placement.py::test_req031_extra_cue_points_chosen_by_time` | `clip_break_points` by time |
| REQ-031 | `cue_points/test_break_placement.py::test_req031_no_cue_points_spaced_evenly` | |
| REQ-031 | `cue_points/test_move_breaks.py::test_req031_move_breaks_in_place` | re-cutting a block plan; joining breaks |
| REQ-031 | `cue_points/test_move_breaks.py::test_req031_no_cue_points_stay_as_they_are` | |
| REQ-031 | `cue_points/test_move_breaks.py::test_req031_move_breaks_in_the_console` | |
| REQ-039 | `cue_points/test_cue_admin.py::test_req039_view_cue_points` | |
| REQ-039 | `cue_points/test_cue_admin.py::test_req039_override_saved` | validation |
| REQ-039 | `cue_points/test_cue_admin.py::test_req039_invalid_override_rejected` | |
| REQ-039 | `cue_points/test_cue_admin.py::test_req039_override_survives_rescan_of_replaced_file` | |
| REQ-039 | `cue_points/test_cue_admin.py::test_req039_remove_override_and_rescan` | |
| REQ-039 | `cue_points/test_cue_admin.py::test_req039_console_shows_and_edits_cue_points` | |
| REQ-031 (rev 4) | `cue_points/test_sitcom_breaks.py::test_req031_break_pattern_set_on_channel` | channel schema `break_pattern` |
| REQ-031 (rev 4) | `cue_points/test_sitcom_breaks.py::test_req031_break_pattern_in_the_console` | |
| REQ-031 (rev 4) | `cue_points/test_sitcom_breaks.py::test_req031_sitcom_opening_and_act_breaks_at_fades` | window picks |
| REQ-031 (rev 4) | `cue_points/test_sitcom_breaks.py::test_req031_sitcom_chapters_without_fades_not_used` | |
| REQ-031 (rev 4) | `cue_points/test_sitcom_breaks.py::test_req031_sitcom_three_equal_breaks_with_one_at_the_end` | dealing clips into breaks |
| REQ-031 (rev 4) | `cue_points/test_sitcom_breaks.py::test_req031_sitcom_missing_window_time_goes_to_end` | |
| REQ-031 (rev 4) | `cue_points/test_sitcom_breaks.py::test_req031_unscanned_item_breaks_at_end`, `cue_points/test_break_placement.py::test_req031_no_cue_points_breaks_at_end` | breaks joined at the end |
| REQ-031 (rev 4) | `cue_points/test_move_breaks.py::test_req031_no_cue_points_stay_as_they_are` | splitting an end break |
| REQ-031 (rev 4) | `cue_points/test_sitcom_breaks.py::test_req031_scan_moves_upcoming_breaks`, `::test_req031_override_moves_upcoming_breaks`, `::test_req031_pattern_change_moves_upcoming_breaks` | move after build or extend |
| REQ-038 (rev 4) | `cue_points/test_scan_status.py::test_req038_fades_found_even_with_chapters` | both passes on every file |
| REQ-038 (rev 4) | `cue_points/test_scan_status.py::test_req038_scan_status_listed_and_filtered` | rows from before revision 4 count as not scanned (unit only: such a row can't be made through public interfaces) |
| REQ-038 (rev 4) | `cue_points/test_scan_status.py::test_req038_unscanned_item_has_no_cue_points` | no export for not-scanned rows |
| REQ-039 (rev 4) | `cue_points/test_scan_status.py::test_req039_cue_points_page_shows_fades_and_chapters`, `::test_req039_unscanned_item_shows_no_cue_points` | |
| REQ-039 (rev 4) | `cue_points/test_scan_status.py::test_req039_content_shows_scan_status_and_filter`, `cue_points/test_cue_admin.py::test_req039_console_shows_and_edits_cue_points` | |

The REQ-031 "fewer cue points than breaks" criterion is covered by `test_req031_breaks_start_at_cue_points` (clip 2 has three cue points, fewer than a 30-minute slot's breaks allow) and a unit test of the break count.

## Regression Impact
Revision 4 changes REQ-031, REQ-038 and REQ-039 (all three still Proposed, from this spec).

| Tier | Test | Covers | Originally asserted | Why it fails / risk | Decision (update / retire / keep) |
|---|---|---|---|---|---|
| Direct | `tests/acceptance/cue_points/test_break_placement.py` | REQ-031 | `test_req031_no_cue_points_spaced_evenly`: a file with no cue points gets evenly spaced breaks | revision 4 changes REQ-031: such a file plays straight through with one break at the end | update: renamed `test_req031_no_cue_points_breaks_at_end`, asserts no cut and one end break, pending until built; the other tests keep (expected to pass, `even` channels place as before) |
| Direct | `tests/acceptance/cue_points/test_move_breaks.py` | REQ-031 | `test_req031_no_cue_points_stay_as_they_are`: a move leaves an item with no cue points as built, which was evenly spaced | revision 4: built with all break time at the end, and a move keeps it there | update: asserts no cut before and after the move, pending until built; the other tests keep (expected to pass) |
| Direct | `tests/acceptance/cue_points/test_cue_admin.py` | REQ-031, REQ-039 | `test_req039_console_shows_and_edits_cue_points` picks the filter option "None or not scanned (even spacing)" | revision 4 renames it "None or not scanned (breaks at end)" | update: selects the new label, pending until built; the other tests keep (expected to pass) |
| Direct | `tests/acceptance/cue_points/test_cue_order.py` | REQ-038 | scheduled items are scanned first | unchanged by revision 4 | keep (expected to pass) |
| Direct | `tests/acceptance/cue_points/test_cue_scan.py` | REQ-038 | chapters, black + silence, dark scenes, rescans and budget | `cue_times_ms` and `source` are chosen as before; fades are stored as well | keep (expected to pass) |
| Direct | `tests/acceptance/cue_points/test_cue_settings.py` | REQ-038 | budget and counts by cue source | unchanged by revision 4 (counts by source keep the same keys) | keep (expected to pass) |
| Direct | `tests/acceptance/cue_points/test_scan_status.py` | REQ-038, REQ-039 | new in revision 4 | | new, pending |
| Direct | `tests/acceptance/cue_points/test_sitcom_breaks.py` | REQ-031 | new in revision 4 | | new, pending |
| At risk | `tests/acceptance/access/test_invite_redemption.py` | REQ-033, REQ-034 | | shares interface with REQ-033 | keep (expected to pass) |
| At risk | `tests/acceptance/access/test_invites.py` | REQ-004, REQ-033, REQ-034 | | shares interface with REQ-004; shares interface with REQ-033; mentions `/etc/anjtv/anjtv.env` | keep (expected to pass) |
| At risk | `tests/acceptance/access/test_mtls.py` | REQ-024 | | shares interface with REQ-024 | keep (expected to pass) |
| At risk | `tests/acceptance/access/test_my_account.py` | REQ-004, REQ-036, REQ-037 | | shares interface with REQ-004 | keep (expected to pass) |
| At risk | `tests/acceptance/access/test_network_exposure.py` | REQ-023 | | shares interface with REQ-023; mentions `/etc/anjtv/anjtv.env` | keep (expected to pass) |
| At risk | `tests/acceptance/access/test_users.py` | REQ-004, REQ-021, REQ-022, REQ-035 | | shares interface with REQ-004; shares interface with REQ-035 | keep (expected to pass) |
| At risk | `tests/acceptance/admin_console/test_admin_console.py` | REQ-029 | | shares interface with REQ-029; mentions `/v1/admin/media-items`; mentions `/v1/admin/channels` | keep (expected to pass) |
| At risk | `tests/acceptance/api/test_auth.py` | REQ-004 | | shares interface with REQ-004; mentions `/etc/anjtv/anjtv.env`; mentions `/v1/admin/media-items`; mentions `/v1/channels/{channel_number}/now-playing`; mentions `/v1/guide`; mentions `/v1/admin/channels` | keep (expected to pass) |
| At risk | `tests/acceptance/api/test_guide.py` | REQ-013 | | shares interface with REQ-013; mentions `/v1/guide` | keep (expected to pass) |
| At risk | `tests/acceptance/api/test_guide_extend.py` | REQ-008, REQ-013 | | shares interface with REQ-008; shares interface with REQ-013; mentions `anjtv-build`; mentions `/v1/guide` | keep (expected to pass) |
| At risk | `tests/acceptance/api/test_media.py` | REQ-015 | | shares interface with REQ-015; mentions `/v1/channels/{channel_number}/now-playing` | keep (expected to pass) |
| At risk | `tests/acceptance/api/test_now_playing.py` | REQ-014 | | shares interface with REQ-014; mentions `/v1/channels/{channel_number}/now-playing` | keep (expected to pass) |
| At risk | `tests/acceptance/api/test_subtitles.py` | REQ-041 | | shares interface with REQ-041; mentions `/v1/channels/{channel_number}/now-playing` | keep (expected to pass) |
| At risk | `tests/acceptance/channels/test_availability.py` | REQ-027 | | shares interface with REQ-027; mentions `anjtv-build`; mentions `/v1/admin/channels`; mentions `/v1/admin/channels/{channel_number}` | keep (expected to pass) |
| At risk | `tests/acceptance/channels/test_categories.py` | REQ-028 | | shares interface with REQ-028; mentions `/v1/admin/media-items`; mentions `/v1/channels/{channel_number}/now-playing`; mentions `/v1/admin/channels`; mentions `/v1/admin/channels/{channel_number}` | keep (expected to pass) |
| At risk | `tests/acceptance/channels/test_schedule.py` | REQ-008 | | shares interface with REQ-008; mentions `/v1/guide` | keep (expected to pass) |
| At risk | `tests/acceptance/channels/test_starter_channels.py` | REQ-007 | | mentions `anjtv-build` | keep (expected to pass) |
| At risk | `tests/acceptance/commercials/test_channel_commercial_types.py` | REQ-010 | | shares interface with REQ-010; mentions `anjtv-build` | keep (expected to pass) |
| At risk | `tests/acceptance/commercials/test_commercial_library.py` | REQ-009 | | shares interface with REQ-009; mentions `anjtv-build` | keep (expected to pass) |
| At risk | `tests/acceptance/commercials/test_no_commercials.py` | REQ-011 | | shares interface with REQ-011; mentions `anjtv-build` | keep (expected to pass) |
| At risk | `tests/acceptance/commercials/test_refresh_breaks.py` | REQ-032 | | shares interface with REQ-032; mentions `/v1/channels/{channel_number}/now-playing`; mentions `/v1/guide` | keep (expected to pass) |
| At risk | `tests/acceptance/platform/test_config_build.py` | REQ-002 | | shares interface with REQ-002; mentions `anjtv-build`; mentions `/v1/admin/channels` | keep (expected to pass) |
| At risk | `tests/acceptance/platform/test_database.py` | REQ-025 | | shares interface with REQ-025; mentions `anjtv-sync`; mentions `anjtv_media_items`; mentions `/etc/anjtv/anjtv.env`; mentions `anjtv_channels`; mentions `liquid_blocks`; mentions `/v1/admin/channels` | keep (expected to pass) |
| At risk | `tests/acceptance/platform/test_media_locations.py` | REQ-026 | | shares interface with REQ-026; mentions `anjtv-build`; mentions `anjtv-sync` | keep (expected to pass) |
| At risk | `tests/acceptance/platform/test_secrets.py` | REQ-003 | | shares interface with REQ-003; mentions `anjtv-build`; mentions `anjtv-sync`; mentions `/etc/anjtv/anjtv.env` | keep (expected to pass) |
| At risk | `tests/acceptance/plex/test_sync.py` | REQ-005 | | shares interface with REQ-005; mentions `anjtv-sync`; mentions `/etc/anjtv/anjtv.env`; mentions `/v1/guide`; mentions `/v1/admin/channels`; mentions `/v1/admin/channels/{channel_number}` | keep (expected to pass) |
| At risk | `tests/acceptance/plex/test_webhooks.py` | REQ-006 | | shares interface with REQ-006 | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_channel_change.py` | REQ-018 | | mentions `/v1/channels/{channel_number}/now-playing` | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_guide.py` | REQ-019 | | shares interface with REQ-019 | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_guide_labels.py` | REQ-019 | | shares interface with REQ-019; mentions `/v1/guide` | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_live_tuning.py` | REQ-017 | | shares interface with REQ-017; mentions `/v1/channels/{channel_number}/now-playing` | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_subtitles.py` | REQ-041, REQ-042 | | shares interface with REQ-041 | keep (expected to pass) |

Tier 2 review (revision 4): compared the new and changed criteria with every candidate the script listed. Within REQ-031, the old "no cue points → spaced evenly" criterion is replaced, which is why `test_break_placement.py` and `test_move_breaks.py` change. The other candidates don't contradict it:
- REQ-002: `break_pattern` is optional and defaults to `even`, so existing line-up files stay valid.
- REQ-008: programs still fill their slots with no gaps; only where the breaks fall inside a slot changes.
- REQ-011: breaks still play the current filler.
- REQ-032: Refresh breaks keeps every break's start and end, wherever they are.
- REQ-029: the content list gains a badge and a filter; its existing filters are unchanged.
- REQ-005 and REQ-006: a sync's own result is unchanged; the scan and the move come after it.
- REQ-025: two new columns on an `anjtv_` table in the same SQLite file.

Earlier revisions: revisions 1 to 3 added REQ-031, REQ-038 and REQ-039 and changed none, so they had no Direct tests. Tier 2 review (revision 3 adds REQ-031's move-breaks criterion; it is a separate mode from Refresh breaks, whose REQ-032 criteria still hold for `"mode": "breaks"`): compared the new criteria with every candidate the script listed, most closely REQ-008 (gapless schedules), REQ-011 (filler breaks show the placeholder card), REQ-025 (anjtv tables in one SQLite file), REQ-005 (Plex sync), REQ-029 (console content list) and REQ-032 (Refresh breaks). None contradict them: breaks still fill the slot and still play the current filler; only where the episode is cut changes. `anjtv_cue_points` is one more `anjtv_` table in the same file, as REQ-025 describes. The scan runs after a sync and doesn't change the sync's own result. The `cue_source` field and filter add to REQ-029's content list without changing its existing filters. Refresh breaks keeps every break's start and end, whatever placed them.

Post-implementation check: no regression runs yet (Anjana's manual-tests rule); compare with this table when the suite is next run.

## Rollout / Migration
- The migration adds an empty table; every item starts `not_scanned`, so nothing changes until scans run.
- After deploying, the next sync starts the first background scan. Breaks move to cue points as schedules are extended; a Rebuild applies them to days already scheduled.
- Phase order (for the plan): scan and storage with the `cue_source` list; then break placement; then the console view, override and rescan.
- Revision 4:
  - `0093_cue_fades.sql` adds two NULL columns. Every row scanned before revision 4 becomes "not scanned" until its file is scanned again. On production that was 266 items on 2026-12-15, scanned in airing order. Scheduled episodes are first in line for the next scan.
  - On the first build or move after deploying, every program that hasn't started is re-cut. An unscanned episode's breaks join into one at its end. A scanned one's breaks move to its cue points by its channel's pattern.
  - Sitcom Gold is switched to `sitcom` in the console after the deploy (Anjana's call). Star Trek stays `even`.
  - Proposed phases (for the plan revision):
    1. Scan both lists, scan status in the API and console, and breaks at the end for items with no cue points.
    2. The sitcom pattern, with moves after each scan, override, pattern change and build.
