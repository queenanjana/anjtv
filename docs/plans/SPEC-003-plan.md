# SPEC-003 Implementation Plan: Commercial breaks at each episode's natural cue points

- Spec: [SPEC-003](../specs/SPEC-003-commercial-cue-points.md)
- Status: Approved
- Author: Claude (for Anjana)
- Created: 2026-12-14T17:35:00.000Z
- PR: #111, revision 4: #125
- Approved by: 223433117+queenanjana@users.noreply.github.com (chat) for revision 1, revision 2, revision 3 and revision 4
- Approved at: 2026-12-14T17:42:10.000Z (revision 1); 2026-12-14T20:50:27.000Z (revision 2); 2026-12-14T21:30:01.000Z (revision 3); 2026-12-15T04:08:54.000Z (revision 4)

## Overview
Three phases. Phase 1 finds and stores cue points and shows each item's cue source in the console, so the admin can see how many episodes have cue points before anything about playback changes. Phase 2 places breaks at the stored cue points. Phase 3 adds the per-item cue-point page with override and rescan. Phases 2 and 3 both need phase 1 and nothing from each other, so they may run in parallel (they touch different files: the build and FS42 fork in phase 2, the admin API and console in phase 3).

Phase 1 adds a table (a data model change), so its phase PR asks for Anjana's review rather than an agent review alone.

Revision 4 (SPEC-003 revision 4) adds two more phases:
- Phase 4 scans every file for fades and shows scanned / unscanned. Episodes with no cue points get all their break time at the end, and breaks move by themselves after scans, overrides and builds.
- Phase 5 adds the sitcom break pattern.

Phase 5 needs phase 4. Phase 4 adds two columns (a data model change), so its PR asks for Anjana's review.

## Phases

### SPEC-003-PHASE-01: Find and store cue points
- Branch: `spec-003/phase-01-cue-scan`
- Depends on: none
- User-visible result: after a sync, each episode is scanned in the background. The console's Content page shows each item's cue source (Chapters, Black + silence, None, Not scanned) and can filter to the ones with none, and `anjtv-cue-scan` can be run by hand. Breaks don't move yet.
- Delivers: REQ-038 (with revision 2: scan order and the console budget); REQ-039 criterion 6 (content list column and filter)

#### SPEC-003-UC-001: Find a file's cue points
- As the admin, I want each episode's natural act breaks found from its chapters, or else from black frames with silence, so that breaks can be placed between scenes.
- Requirements: REQ-038
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | an episode with chapter markers | it is scanned | its cue points are the chapter starts, source `chapters` | `tests/acceptance/cue_points/test_cue_scan.py::test_req038_chapters_are_cue_points` |
| 2 | an episode with no chapters but black frames with silence | it is scanned | its cue points are those moments, source `black_silence` | `tests/acceptance/cue_points/test_cue_scan.py::test_req038_black_with_silence_are_cue_points` |
| 3 | an episode with a black stretch that has sound | it is scanned | that stretch is not a cue point | `tests/acceptance/cue_points/test_cue_scan.py::test_req038_dark_scene_with_sound_is_not_a_cue_point` |
| 4 | cue candidates within 60 s of either end, or less than 60 s apart | it is scanned | those are dropped | `tests/unit/test_cue_detect.py` (60 s rules) |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-003-UC-001-T01 | Migration `0090_cue_points.sql` (`anjtv_cue_points`, as in the spec); `anjtv/cues/store.py` to read and write rows (UTC timestamps, JSON cue list); unit tests | none |
| SPEC-003-UC-001-T02 | `anjtv/cues/detect.py`: chapters via `ffprobe -show_chapters`; else one ffmpeg pass (`scale=160:-2,fps=5`, `blackdetect`, `silencedetect`) and the overlap midpoints; the 60 s rules; ffmpeg calls with timeouts, errors logged and reported; unit tests on parsed ffmpeg output | none |
| SPEC-003-UC-001-T03 | `anjtv-cue-scan --media-item-id N [--json]` (lock file, `nice -n 10`), storing the result; never rewrites a row with `admin_override`; time the scan on 5 production-like episodes and record the per-file cost in the phase PR; unit tests | T01, T02 |

#### SPEC-003-UC-002: Scan new and changed files after each sync, within a time budget
- As the admin, I want new or replaced episodes scanned automatically without slowing syncs or the box, so that cue points stay current.
- Requirements: REQ-038
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a scanned file that hasn't changed | a changed-files scan runs | it is not scanned again | `tests/acceptance/cue_points/test_cue_scan.py::test_req038_unchanged_file_not_rescanned` |
| 2 | a scanned file whose modified time changed | a changed-files scan runs | it is scanned again | `tests/acceptance/cue_points/test_cue_scan.py::test_req038_replaced_file_rescanned` |
| 3 | files waiting to be scanned | a run has no time left | it stops, scans nothing more, and reports how many remain | `tests/acceptance/cue_points/test_cue_scan.py::test_req038_scan_stops_at_time_budget` |
| 4 | a sync that finishes | — | it starts `anjtv-cue-scan --all-changed` in the background and doesn't wait for it | `tests/unit/test_plex_sync.py` (scan started, not awaited) |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-003-UC-002-T01 | `--all-changed` and `--max-minutes` (default `ANJTV_CUE_SCAN_MAX_MINUTES`, 120): pick items with no row or a changed size/modified time, stop after the current file at the budget, JSON summary `scanned`/`remaining`/`failed`; setting in `anjtv/settings.py` and `.env.example`; unit tests | UC-001-T03 |
| SPEC-003-UC-002-T02 | `anjtv-sync` starts the scan as a detached background process when it finishes (nightly, webhook, manual); unit tests | T01 |

#### SPEC-003-UC-003: See which items have cue points
- As the admin, I want to see each item's cue source and list the ones with none, so that I know which episodes still get evenly spaced breaks.
- Requirements: REQ-038 (criterion 7), REQ-039 (criterion 6)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | scanned and unscanned items | the admin lists media items | each has `cue_source`, and `cue_source=none` lists only those with none | `tests/acceptance/cue_points/test_cue_scan.py::test_req038_no_cue_points_listed_as_none` |
| 2 | the console's Content page | the admin picks "None or not scanned (even spacing)" | only those items are shown, each with its cue source | `tests/unit/test_admin_console.py`; the Playwright check runs in `test_req039_console_shows_and_edits_cue_points` once phase 3 lands |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-003-UC-003-T01 | `GET /v1/admin/media-items`: `cue_source` per item (`not_scanned` with no row) and the `cue_source` filter in `media_search`; unit tests | UC-001-T01 |
| SPEC-003-UC-003-T02 | Console Content page: "Cue points" column and filter; unit test | T01 |
| SPEC-003-UC-003-T03 | Remove the pending marker from `tests/acceptance/cue_points/test_cue_scan.py`; REQUIREMENTS test links for REQ-038 | UC-001, UC-002, T01 |

#### SPEC-003-UC-010: Scan scheduled episodes first
- As the admin, I want what airs soon scanned before the 34,000-item backlog, so that breaks improve within days.
- Requirements: REQ-038 (revision 2)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | items needing a scan, some in the next 7 days of schedule | a changed-files run starts | scheduled items are scanned first, soonest airing first, then the rest newest first | `tests/acceptance/cue_points/test_cue_order.py::test_req038_scheduled_items_scanned_first`; `tests/unit/test_cue_scan_order.py` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-003-UC-010-T01 | `anjtv/cues/order.py`: media items in FS42's stored blocks for the next 7 days (by real file path), soonest first, then the rest by `updated_at` newest first; `--all-changed` uses it; unit tests | UC-002-T01 |

#### SPEC-003-UC-011: Set the scan budget in the console
- As the admin, I want to change the nightly scan budget and watch the backlog shrink, without editing the env file.
- Requirements: REQ-038 (revision 2)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | the admin key | `PUT /v1/admin/cue-scan-settings` with 0-1440 | stored, used from the next run, reported by `GET` with counts by cue source | `tests/acceptance/cue_points/test_cue_settings.py::test_req038_budget_set_in_console` |
| 2 | the admin key | a value outside 0-1440 or not a whole number | 422 problem details; nothing changes | `tests/acceptance/cue_points/test_cue_settings.py::test_req038_invalid_budget_rejected` |
| 3 | the console's Sync page | the admin saves a budget | it shows the budget and counts and saves the new value | `tests/acceptance/cue_points/test_cue_settings.py::test_req038_console_shows_budget_and_counts` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-003-UC-011-T01 | Migration `0091_settings.sql` (`anjtv_settings`); budget precedence console > env > 240 in `anjtv-cue-scan`; unit tests | UC-002-T01 |
| SPEC-003-UC-011-T02 | `GET`/`PUT /v1/admin/cue-scan-settings` with counts by cue source; unit tests | T01 |
| SPEC-003-UC-011-T03 | Sync page "Cue-point scan" section; remove the pending marker from `test_cue_settings.py`; REQUIREMENTS links | T02 |

### SPEC-003-PHASE-02: Place breaks at cue points
- Branch: `spec-003/phase-02-break-placement`
- Depends on: SPEC-003-PHASE-01
- User-visible result: schedules built after this phase put commercial breaks at each episode's cue points; episodes with none keep evenly spaced breaks. "Move breaks to cue points" on the Sync page does the same for the schedule already built (revision 3).
- Delivers: REQ-031

#### SPEC-003-UC-004: Breaks start at cue points
- As a viewer, I want breaks between scenes, not in the middle of one.
- Requirements: REQ-031
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | an episode with stored cue points | a schedule is built | every break starts at one of its cue points | `tests/acceptance/cue_points/test_break_placement.py::test_req031_breaks_start_at_cue_points` |
| 2 | fewer cue points than the slot's breaks | a schedule is built | every cue point is used and the spare time goes into longer breaks | `tests/acceptance/cue_points/test_break_placement.py::test_req031_breaks_start_at_cue_points`; `tests/unit/test_cue_export.py` (break count) |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-003-UC-004-T01 | `anjtv/cues/fs42_export.py`: before catalogues are built, write each scheduled item's cue points to FS42's `chapter_points` (FS42 segment JSON) and delete `chapter_points`/`break_points` rows for items with none; called from `fs42_runner` (FS42 keeps `skip_chapter_scan=True`); unit tests | none |

#### SPEC-003-UC-005: Pick cue points by time when there are more than breaks
- As a viewer, I want breaks spread through the episode, not bunched up.
- Requirements: REQ-031
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | more cue points than the slot's breaks | a schedule is built | break k of n uses the unused cue point nearest k/(n+1) of the episode | `tests/acceptance/cue_points/test_break_placement.py::test_req031_extra_cue_points_chosen_by_time` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-003-UC-005-T01 | FS42 fork: `LiquidBlock.clip_break_points` picks by time as above, same inputs and outputs; unit tests in `tests/unit/test_clip_break_points.py` | none |

#### SPEC-003-UC-006: Episodes without cue points keep even spacing
- **Deprecated** (plan revision 4): SPEC-003 revision 4 replaces even spacing with all break time at the end. Its merged work (no cue row, FS42 spaces evenly) is undone by SPEC-003-UC-015, and its test is now `test_req031_no_cue_points_breaks_at_end`.
- As a viewer, I still get breaks in episodes that have no cue points.
- Requirements: REQ-031
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | an episode with no cue points | a schedule is built | its breaks are evenly spaced | `tests/acceptance/cue_points/test_break_placement.py::test_req031_no_cue_points_spaced_evenly` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-003-UC-006-T01 | Unit test that an item with no cue row leaves FS42 with no points (even spacing); remove the pending marker from `test_break_placement.py`; REQUIREMENTS test links for REQ-031 | UC-004-T01, UC-005-T01 |

#### SPEC-003-UC-012: Move breaks to cue points without a rebuild
- As the admin, I want the schedule already built to use the cue points scanned so far, without changing which episode airs when.
- Requirements: REQ-031 (revision 3)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a built schedule and an episode with stored cue points | the admin moves breaks | programs not yet started are cut at cue points; every program's start and end are unchanged; the run is in the history as `mode: cues` | `tests/acceptance/cue_points/test_move_breaks.py::test_req031_move_breaks_in_place`; `tests/unit/test_move_breaks.py` |
| 2 | an episode with no cue points | the admin moves breaks | its breaks stay where they were | `tests/acceptance/cue_points/test_move_breaks.py::test_req031_no_cue_points_stay_as_they_are`; `tests/unit/test_move_breaks.py` |
| 3 | the console's Sync page | the admin presses Move breaks to cue points | the move runs and shows in the history | `tests/acceptance/cue_points/test_move_breaks.py::test_req031_move_breaks_in_the_console`; `tests/unit/test_admin_console.py` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-003-UC-012-T01 | `anjtv/channels/move_breaks.py` and `anjtv-build --move-breaks`: re-cut not-yet-started single-file blocks at cue points (same time rule; neighbouring breaks joined when there are fewer cue points), one transaction; unit tests | UC-005-T01 |
| SPEC-003-UC-012-T02 | `POST /v1/admin/rebuilds` `"mode": "cues"`; Sync page button and history name; remove the pending marker from `test_move_breaks.py`; REQUIREMENTS links | T01 |

### SPEC-003-PHASE-03: View, override and rescan cue points
- Branch: `spec-003/phase-03-cue-admin`
- Depends on: SPEC-003-PHASE-01
- User-visible result: from the Content page the admin opens an episode's cue points, edits and saves them as an override, and can remove the override and rescan.
- Delivers: REQ-039

#### SPEC-003-UC-007: View an item's cue points
- As the admin, I want to see an episode's cue points on a timeline, so that I can check them.
- Requirements: REQ-039
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a scanned item | the admin opens its cue points | times, source, override flag, scan time and "file changed" are shown; an unknown item is 404 | `tests/acceptance/cue_points/test_cue_admin.py::test_req039_view_cue_points` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-003-UC-007-T01 | `GET /v1/admin/media-items/{media_item_id}/cue-points` (`file_changed` from the file's current size and modified time); unit tests | none |
| SPEC-003-UC-007-T02 | Console page `screen:AdminCuePoints`: timeline bar, list of times (`H:MM:SS.mmm`), badges; "Cue points" link from each Content row; unit test | T01 |

#### SPEC-003-UC-008: Override cue times
- As the admin, I want to correct an episode's cue times and keep my correction, even if the file is replaced.
- Requirements: REQ-039
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | any item | the admin saves valid cue times | they are stored as source `manual` with `admin_override` | `tests/acceptance/cue_points/test_cue_admin.py::test_req039_override_saved` |
| 2 | any item | the admin saves unordered or out-of-file times | 422 problem details; stored times unchanged | `tests/acceptance/cue_points/test_cue_admin.py::test_req039_invalid_override_rejected` |
| 3 | an overridden item whose file changes | a scan runs | the override is kept and "file changed" shows | `tests/acceptance/cue_points/test_cue_admin.py::test_req039_override_survives_rescan_of_replaced_file` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-003-UC-008-T01 | `PUT …/cue-points` with validation (strictly increasing, 0 < t < duration) and 422 problem details; unit tests | UC-007-T01 |
| SPEC-003-UC-008-T02 | Console: edit times, "Save as override", "Admin override" and "File changed since override" badges; unit test | T01, UC-007-T02 |

#### SPEC-003-UC-009: Remove an override and rescan
- As the admin, I want to drop my override and let the scan find the cue points again.
- Requirements: REQ-039
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | an overridden item | the admin chooses "Remove override and rescan" | the override is cleared, the file is scanned now, and the new cue points are returned | `tests/acceptance/cue_points/test_cue_admin.py::test_req039_remove_override_and_rescan` |
| 2 | the console | the admin lists, filters, edits and removes an override | each step works in the browser | `tests/acceptance/cue_points/test_cue_admin.py::test_req039_console_shows_and_edits_cue_points` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-003-UC-009-T01 | `POST …/cue-scans`: clear the override, scan that file now (409 problem while a background scan holds it); unit tests | UC-007-T01 |
| SPEC-003-UC-009-T02 | Console "Remove override and rescan" button; remove the pending marker from `test_cue_admin.py`; REQUIREMENTS test links for REQ-039 | T01, UC-008-T02 |

### SPEC-003-PHASE-04: Fades in every file, scan status, and breaks at the end
- Branch: `spec-003/phase-04-scan-status`
- Depends on: SPEC-003-PHASE-01, SPEC-003-PHASE-02, SPEC-003-PHASE-03 (all merged)
- User-visible result: the Content page shows Scanned or Unscanned on each episode and filters by it. The Cue points page lists fades and chapters, or "Not scanned". An episode with no cue points plays straight through with its break time at the end. When a scan finishes, that episode's upcoming breaks move without pressing anything.
- Delivers: REQ-038 (revision 4 criteria); REQ-039 criteria 1 and 6 (revision 4); REQ-031 criterion 5 and, for `even` channels, criteria 10 and 11

#### SPEC-003-UC-013: Find fades in every file
- As the admin, I want every episode scanned for fades even when it has chapters, so that sitcom breaks can use them.
- Requirements: REQ-038
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | an episode with chapters and fades | it is scanned | both lists are stored; its cue points and source are still the chapters | `tests/acceptance/cue_points/test_scan_status.py::test_req038_fades_found_even_with_chapters` |
| 2 | a row stored before revision 4 (no fade list) | a changed-files scan runs | the item is scanned again | `tests/unit/test_cue_scan_cli.py` (needs scan) |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-003-UC-013-T01 | Migration `0093_cue_fades.sql` (`fade_times_ms`, `chapter_times_ms`); `store.py` reads and writes both, and a row with NULL fades and no override counts as not scanned; unit tests | none |
| SPEC-003-UC-013-T02 | `detect.py` always runs both passes and returns chapters, fades and the chosen cue points (60 s rules on each list); `scan.py` stores them and treats not-scanned rows as needing a scan; unit tests | T01 |

#### SPEC-003-UC-014: See whether each episode has been scanned
- As the admin, I want to see and filter scanned and unscanned episodes, and see no cue points for an unscanned one.
- Requirements: REQ-038 (criteria 9 and 10), REQ-039 (criteria 1 and 6)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | scanned and unscanned items | the admin lists media items | each has `scan_status`, and `scan_status=…` filters | `tests/acceptance/cue_points/test_scan_status.py::test_req038_scan_status_listed_and_filtered` |
| 2 | an unscanned item | its cue points are read, or a build or move runs | no cue points, fades or chapters are reported or used | `tests/acceptance/cue_points/test_scan_status.py::test_req038_unscanned_item_has_no_cue_points`; `tests/unit/test_cue_export.py` |
| 3 | the Content page | the admin uses the Scan filter | Scanned / Unscanned badges show, and All, Scanned, Unscanned filter | `tests/acceptance/cue_points/test_scan_status.py::test_req039_content_shows_scan_status_and_filter`; `tests/acceptance/cue_points/test_cue_admin.py::test_req039_console_shows_and_edits_cue_points` |
| 4 | a scanned or an unscanned item | the admin opens its Cue points page | fades and chapters are listed, or "Not scanned" with no times and a Scan now button | `tests/acceptance/cue_points/test_scan_status.py::test_req039_cue_points_page_shows_fades_and_chapters`, `::test_req039_unscanned_item_shows_no_cue_points` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-003-UC-014-T01 | `GET /v1/admin/media-items`: `scan_status` and its filter; `GET …/cue-points`: `scan_status`, `fade_times_ms`, `chapter_times_ms`, empty when not scanned; `fs42_export` skips not-scanned rows; unit tests | UC-013-T01 |
| SPEC-003-UC-014-T02 | Console: Content badge and Scan filter, the Cue points filter's "(breaks at end)" label, the Cue points page's fade and chapter lists and its Not scanned state with Scan now; remove pending markers from `test_scan_status.py` and the `test_cue_admin.py` console test; unit tests | T01 |

#### SPEC-003-UC-015: Breaks at the end for episodes with no cue points
- As a viewer, I want an episode with no cue points to play without interruption, with its break time after it.
- Requirements: REQ-031 (criteria 5 and 10)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | an episode with no cue points (scanned or not) | a schedule is built | no break inside it; one break after it | `tests/acceptance/cue_points/test_break_placement.py::test_req031_no_cue_points_breaks_at_end`, `tests/acceptance/cue_points/test_sitcom_breaks.py::test_req031_unscanned_item_breaks_at_end` |
| 2 | such an episode already scheduled | the admin moves breaks | it keeps one break at the end | `tests/acceptance/cue_points/test_move_breaks.py::test_req031_no_cue_points_stay_as_they_are` |
| 3 | an episode that gains cue points | breaks are moved | its end break is split at its cue points, with the same clips in order | `tests/unit/test_move_breaks.py` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-003-UC-015-T01 | Generalize `move_breaks.py`: pool the break clips in order (between and after the pieces), get the cut points (`even` rule, or none), re-cut, and deal the clips into breaks by target length with the rest at the end; blocks with one piece can now be split; unit tests | none |
| SPEC-003-UC-015-T02 | Remove the pending markers from `test_break_placement.py::test_req031_no_cue_points_breaks_at_end`, `test_move_breaks.py::test_req031_no_cue_points_stay_as_they_are` and `test_sitcom_breaks.py::test_req031_unscanned_item_breaks_at_end`; REQUIREMENTS links | T01, UC-016-T01 |

#### SPEC-003-UC-016: Breaks move by themselves
- As the admin, I don't want to press Move breaks after scans, overrides or builds.
- Requirements: REQ-031 (criterion 11)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a build or `--extend` | it finishes | the move runs over every program that hasn't started | `tests/unit/test_build.py` |
| 2 | a scan or a rescan that stores an item's cue points, or a saved override | it finishes | that item's programs that haven't started are moved | `tests/unit/test_cue_scan_cli.py`, `tests/unit/test_cue_points_api.py`; acceptance `test_sitcom_breaks.py::test_req031_scan_moves_upcoming_breaks` and `::test_req031_override_moves_upcoming_breaks`, enabled in phase 5 (they use a `sitcom` channel) |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-003-UC-016-T01 | `anjtv-build` runs the move after every build and `--extend`; `move_breaks` accepts a set of media items; `scan_one` and the override `PUT` call it for their item (same `BEGIN IMMEDIATE` transaction rule); unit tests | UC-015-T01 |

### SPEC-003-PHASE-05: Sitcom break pattern
- Branch: `spec-003/phase-05-sitcom-breaks`
- Depends on: SPEC-003-PHASE-04
- User-visible result: on the Channels page the admin sets Sitcom Gold to Sitcom. Its episodes then break after the opening credits and at the mid-episode fade, both at fades to black, and after the episode, each break about a third of the spare time.
- Delivers: REQ-031 criteria 1 and 6 to 9, and criteria 10 and 11 for `sitcom` channels

#### SPEC-003-UC-017: Choose a channel's break pattern
- As the admin, I want to set a channel to the sitcom pattern and have its upcoming breaks follow.
- Requirements: REQ-031 (criteria 1 and 11)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a channel | the admin sets `break_pattern` by API | it is stored; `even` is the default; other values get 422 | `tests/acceptance/cue_points/test_sitcom_breaks.py::test_req031_break_pattern_set_on_channel` |
| 2 | the Channels page | the admin picks Sitcom and saves | the channel is `sitcom` | `tests/acceptance/cue_points/test_sitcom_breaks.py::test_req031_break_pattern_in_the_console` |
| 3 | a built `even` channel | its pattern changes to `sitcom` | its programs that haven't started are moved; the guide is unchanged | `tests/acceptance/cue_points/test_sitcom_breaks.py::test_req031_pattern_change_moves_upcoming_breaks` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-003-UC-017-T01 | Channel schema `break_pattern` (`even` default; TOML import and export; REQ-002 error on a bad value); API body and listing; unit tests | none |
| SPEC-003-UC-017-T02 | Channels page "Break pattern" select; a pattern change runs the move for that channel; unit tests | T01, UC-018-T01 |

#### SPEC-003-UC-018: Sitcom breaks at fades
- As a viewer, I want sitcom breaks after the opening credits, at the act break and after the episode, never mid-scene.
- Requirements: REQ-031 (criteria 2 and 6 to 9)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | an episode with fades in both windows | it airs on a `sitcom` channel | opening break at the earliest fade in 1:00–4:00, act break at the fade nearest the middle within 35–65 % | `tests/acceptance/cue_points/test_sitcom_breaks.py::test_req031_sitcom_opening_and_act_breaks_at_fades` |
| 2 | an episode with chapters and no fades | it airs on a `sitcom` channel | no break inside it | `tests/acceptance/cue_points/test_sitcom_breaks.py::test_req031_sitcom_chapters_without_fades_not_used` |
| 3 | an episode with fades in both windows | it airs on a `sitcom` channel | three breaks, each about a third of the spare time, the last after the episode | `tests/acceptance/cue_points/test_sitcom_breaks.py::test_req031_sitcom_three_equal_breaks_with_one_at_the_end` |
| 4 | an episode with no fade in 1:00–4:00 | it airs on a `sitcom` channel | no opening break; its third goes to the end break | `tests/acceptance/cue_points/test_sitcom_breaks.py::test_req031_sitcom_missing_window_time_goes_to_end` |
| 5 | an item scanned, or given an override, on a `sitcom` channel | it finishes | its upcoming breaks move to its fades (an override's times count as fades) | `tests/acceptance/cue_points/test_sitcom_breaks.py::test_req031_scan_moves_upcoming_breaks`, `::test_req031_override_moves_upcoming_breaks` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-003-UC-018-T01 | `sitcom` cut points in `move_breaks.py`: the windows, fades only (or override times), the shares (a third each, missing ones to the end break); unit tests | UC-015-T01 |
| SPEC-003-UC-018-T02 | Remove the pending marker from `test_sitcom_breaks.py`; fixture clip 4 checked on staging; REQUIREMENTS links | T01, UC-017-T02 |

## Coverage
| Spec requirement | Use cases |
|---|---|
| REQ-038 criterion 1 (chapters, else black with silence) | SPEC-003-UC-001 |
| REQ-038 criterion 2 (no black without silence) | SPEC-003-UC-001 |
| REQ-038 criterion 3 (60 s rules) | SPEC-003-UC-001 |
| REQ-038 criterion 4 (what is stored) | SPEC-003-UC-001 |
| REQ-038 criterion 5 (background scan of new and changed files) | SPEC-003-UC-002 |
| REQ-038 criterion 6 (scan order, revision 2) | SPEC-003-UC-010 |
| REQ-038 criterion 7 (budget, 240 default) | SPEC-003-UC-002, SPEC-003-UC-011 |
| REQ-038 criterion 8 (budget in the console) | SPEC-003-UC-011 |
| REQ-038 criterion 9 (`cue_source` in the list) | SPEC-003-UC-003 |
| REQ-031 criterion 1 (breaks at cue points) | SPEC-003-UC-004 |
| REQ-031 criterion 2 (extra cue points by time) | SPEC-003-UC-005 |
| REQ-031 criterion 3 (fewer cue points, longer breaks) | SPEC-003-UC-004 |
| REQ-031 criterion 4 (none: even spacing; replaced in revision 4) | SPEC-003-UC-006 (deprecated) |
| REQ-031 criterion 5 (move breaks in place, revision 3) | SPEC-003-UC-012 |
| REQ-039 criterion 1 (view) | SPEC-003-UC-007 |
| REQ-039 criterion 2 (save override) | SPEC-003-UC-008 |
| REQ-039 criterion 3 (reject invalid times) | SPEC-003-UC-008 |
| REQ-039 criterion 4 (override survives rescan) | SPEC-003-UC-008 |
| REQ-039 criterion 5 (remove override and rescan) | SPEC-003-UC-009 |
| REQ-039 criterion 6 (content list column and filter) | SPEC-003-UC-003, SPEC-003-UC-009 |
| Revision 4 criteria (numbered as in the spec now) | |
| REQ-038 criteria 1, 3, 4, 5 (fades in every file, both lists stored, rows from before revision 4 rescanned) | SPEC-003-UC-013 |
| REQ-038 criteria 9, 10 (`scan_status`; unscanned has no cue points) | SPEC-003-UC-014 |
| REQ-039 criteria 1, 6 (scan status, fades and chapters, Scan filter) | SPEC-003-UC-014 |
| REQ-031 criterion 1 (break pattern on a channel) | SPEC-003-UC-017 |
| REQ-031 criterion 5 (no cue points: all at the end) | SPEC-003-UC-015 |
| REQ-031 criteria 6 to 9 (sitcom: fades only, windows, end break, thirds) | SPEC-003-UC-018 |
| REQ-031 criterion 10 (move by pattern, split or join) | SPEC-003-UC-015, SPEC-003-UC-018 |
| REQ-031 criterion 11 (moves after scan, override, pattern change, build) | SPEC-003-UC-016, SPEC-003-UC-017, SPEC-003-UC-018 |

## Status
| Phase | Use case | Task | Phase PR | State |
|---|---|---|---|---|
| PHASE-01 | UC-001 | T01 | #112 | Done |
| PHASE-01 | UC-001 | T02 | #112 | Done |
| PHASE-01 | UC-001 | T03 | #112 | Done |
| PHASE-01 | UC-002 | T01 | #112 | Done |
| PHASE-01 | UC-002 | T02 | #112 | Done |
| PHASE-01 | UC-003 | T01 | #112 | Done |
| PHASE-01 | UC-003 | T02 | #112 | Done |
| PHASE-01 | UC-003 | T03 | #112 | Done |
| PHASE-01 | UC-010 | T01 | #112 | Done |
| PHASE-01 | UC-011 | T01 | #112 | Done |
| PHASE-01 | UC-011 | T02 | #112 | Done |
| PHASE-01 | UC-011 | T03 | #112 | Done |
| PHASE-02 | UC-004 | T01 | | Done |
| PHASE-02 | UC-005 | T01 | | Done |
| PHASE-02 | UC-006 | T01 | | Deprecated |
| PHASE-02 | UC-012 | T01 | | Done |
| PHASE-02 | UC-012 | T02 | | Done |
| PHASE-03 | UC-007 | T01 | | Done |
| PHASE-03 | UC-007 | T02 | | Done |
| PHASE-03 | UC-008 | T01 | | Done |
| PHASE-03 | UC-008 | T02 | | Done |
| PHASE-03 | UC-009 | T01 | | Done |
| PHASE-03 | UC-009 | T02 | | Done |
| PHASE-04 | UC-013 | T01 | | Not started |
| PHASE-04 | UC-013 | T02 | | Not started |
| PHASE-04 | UC-014 | T01 | | Not started |
| PHASE-04 | UC-014 | T02 | | Not started |
| PHASE-04 | UC-015 | T01 | | Not started |
| PHASE-04 | UC-015 | T02 | | Not started |
| PHASE-04 | UC-016 | T01 | | Not started |
| PHASE-05 | UC-017 | T01 | | Blocked |
| PHASE-05 | UC-017 | T02 | | Blocked |
| PHASE-05 | UC-018 | T01 | | Blocked |
| PHASE-05 | UC-018 | T02 | | Blocked |

## Risks and Open Questions
- Scan cost: UC-001-T03 measures it on real episodes before the first full run; if a scan is slower than expected the nightly budget simply spreads the first pass over more nights.
- The staging fake Plex must list the generated clips (`seed.json` already has the "Acceptance Cue Points" show); `staging-up.sh` needs ffmpeg on the backend host, which it already has.
- Tests are written but not run automatically (Anjana's manual-tests rule); she runs the suites by hand.
- Phase 1 adds a table, so its PR asks for Anjana's review; phases 2 and 3 get an agent review unless she asks otherwise.
- Phase 4 adds two columns and changes where every unscanned episode's breaks fall, so its PR asks for Anjana's review. Phase 5 changes the viewing experience a lot on any channel set to `sitcom`, so it asks for her review too.
- Deploying phase 4 turns the 266 items scanned so far into "not scanned" until they are rescanned, which the next nightly scan does first, in airing order.

## Change Log
| Date | Change | Reason | PR | Approved by | Use cases affected |
|---|---|---|---|---|---|
| 2026-12-14T20:30:00.000Z | PHASE-01 gains UC-010 (scheduled episodes first) and UC-011 (budget in the console, default 4 hours) | SPEC-003 revision 2: the production library is 34,682 items, not ~1,800 | #116 | 223433117+queenanjana@users.noreply.github.com (chat, 2026-12-14T20:50:27.000Z) | UC-010, UC-011 added; UC-002 default budget 240 |
| 2026-12-14T21:29:00.000Z | PHASE-02 gains UC-012 (move breaks to cue points without a rebuild) | SPEC-003 revision 3 (Anjana) | #119 | 223433117+queenanjana@users.noreply.github.com (chat, 2026-12-14T21:30:01.000Z) | UC-012 added |
| 2026-12-15T04:10:00.000Z | Adds PHASE-04 (UC-013 to UC-016) and PHASE-05 (UC-017, UC-018); deprecates UC-006 | SPEC-003 revision 4 (Anjana): sitcom breaks at fades, breaks at the end with no cue points, moves after scans, scan status | #125 | 223433117+queenanjana@users.noreply.github.com (chat, 2026-12-15T04:08:54.000Z) | UC-006 deprecated; UC-013 to UC-018 added |
