# SPEC-004: Refresh breaks without rebuilding the schedule

- Status: Implemented
- Author: Claude (for Anjana)
- Created: 2026-12-13T14:00:00.000Z
- PR: #98
- Approved by: 223433117+queenanjana@users.noreply.github.com (chat)
- Approved at: 2026-12-13T13:42:56.000Z
- Requirements: adds REQ-032 · changes none · retires none
- Interfaces: `POST /v1/admin/rebuilds` · `screen:AdminSync` · `GET /v1/sync-runs/latest` · `table:anjtv_sync_runs` · `GET /v1/guide` · `GET /v1/channels/{channel_number}/now-playing` · `GET /v1/media/{media_id}` · `file:runtime/commercial_placeholder.mp4`
- Supersedes: none

## Problem / Goal
- A console Rebuild throws away the whole schedule and builds it again (about 15 minutes), so every show moves.
- Anjana wants an "only fix commercial breaks" option: when the break filler changes (static → the "COMMERCIAL PLACEHOLDER" card, REQ-011), breaks already scheduled should switch to the new filler while every program keeps its time.

## Scope
- In: a "Refresh breaks" run from the console and the rebuild API; re-pointing filler entries already in the schedule to the current filler, with the same timing; recording the run like other rebuilds.
- Out: changing which commercials play when commercial folders exist (REQ-009, REQ-010), cue-point break placement (SPEC-003), extending the schedule.

## Requirements & Acceptance Criteria
### REQ-032: Refresh breaks without rebuilding
- WHEN the admin starts "Refresh breaks" (console, or `POST /v1/admin/rebuilds` with `"mode": "breaks"`) THE SYSTEM SHALL replace every scheduled filler clip (the channel's old filler and slot-leftover static) with the current filler, keeping each entry's start, offset and duration.
- WHEN breaks are refreshed THE SYSTEM SHALL leave every program, its start and end time, and every break's start and end time unchanged.
- WHEN a refresh runs THE SYSTEM SHALL record it in the sync/rebuild history (kind `rebuild`, `mode` `breaks`) and finish in under a minute for the current line-up.

## Design
- API: `POST /v1/admin/rebuilds` gains an optional `mode` field, `"full"` (default, today's behaviour) or `"breaks"`; `"breaks"` can't be combined with `sync: true` (422, RFC 9457 problem details). Response unchanged.
- Run: a new `anjtv-build --refresh-breaks` path that, under FS42's per-station build lock, walks each station's stored blocks and rewrites plan entries whose path is a retired filler (`chNNN/filler/static.mp4`, `runtime/static.mp4`, `runtime/static_long.mp4`) to the matching current clip (`chNNN/filler/commercial_placeholder.mp4`, `runtime/commercial_placeholder*.mp4`), keeping `skip` and `duration`. Then the backend reloads its stations, as after a rebuild.
- Media: the placeholder clips are remade to be at least as long as the clips they replace (`commercial_placeholder.mp4` 10.041 s like `static.mp4`; the long one 120 s), so no entry runs past the end of its file and break timing can't drift.
- Console: a "Refresh breaks" button beside "Rebuild" on the Sync page, with a one-line explanation; the run shows in recent runs.
- Data: `anjtv_sync_runs.summary` records `"mode": "breaks"` and the number of entries re-pointed per channel. No schema change.

## Risks, Open Questions, Alternatives Considered
- FS42's stored block format is upstream code; the rewrite must go through FS42's own load/save so it isn't tied to its storage details.
- Alternative: keep serving the old static path (PR 97) and let schedules roll over. That avoids No Signal but leaves snow until the old days run out; this spec makes the switch immediate.
- Alternative: a full Rebuild. That's correct, but slow, and it moves every show.

## Test Plan
| Requirement | Acceptance test (tests/acceptance/…) | Unit tests (tests/unit/…, added during build) |
|---|---|---|
| REQ-032 | `tests/acceptance/commercials/test_refresh_breaks.py::test_req032_refresh_keeps_programs_and_break_times` | entry rewrite keeps skip/duration; only retired filler paths change |
| REQ-032 | `tests/acceptance/commercials/test_refresh_breaks.py::test_req032_breaks_play_the_placeholder_after_refresh` | |
| REQ-032 | `tests/acceptance/commercials/test_refresh_breaks.py::test_req032_refresh_is_recorded_and_quick` | |
| REQ-032 | `tests/acceptance/commercials/test_refresh_breaks.py::test_req032_breaks_mode_cannot_sync` | |

## Regression Impact
None: REQ-032 is new; no requirement is changed or retired.

| Tier | Test | Covers | Originally asserted | Why it fails / risk | Decision (update / retire / keep) |
|---|---|---|---|---|---|
| At risk | `tests/acceptance/admin_console/test_admin_console.py` | REQ-029 | | shares interface with REQ-029 | keep (expected to pass) |
| At risk | `tests/acceptance/api/test_auth.py` | REQ-004 | | shares interface with REQ-004; mentions `/v1/sync-runs/latest`; mentions `/v1/guide`; mentions `/v1/channels/{channel_number}/now-playing`; mentions `/v1/media/{media_id}` | keep (expected to pass) |
| At risk | `tests/acceptance/api/test_guide.py` | REQ-013 | | shares interface with REQ-013; mentions `/v1/guide` | keep (expected to pass) |
| At risk | `tests/acceptance/api/test_media.py` | REQ-015 | | shares interface with REQ-015; mentions `/v1/channels/{channel_number}/now-playing`; mentions `/v1/media/{media_id}` | keep (expected to pass) |
| At risk | `tests/acceptance/api/test_now_playing.py` | REQ-014 | | shares interface with REQ-014; mentions `/v1/channels/{channel_number}/now-playing` | keep (expected to pass) |
| At risk | `tests/acceptance/channels/test_availability.py` | REQ-027 | | shares interface with REQ-027; mentions `/v1/admin/rebuilds` | keep (expected to pass) |
| At risk | `tests/acceptance/channels/test_categories.py` | REQ-028 | | mentions `/v1/admin/rebuilds`; mentions `/v1/channels/{channel_number}/now-playing` | keep (expected to pass) |
| At risk | `tests/acceptance/channels/test_schedule.py` | REQ-008 | | shares interface with REQ-008; mentions `/v1/guide` | keep (expected to pass) |
| At risk | `tests/acceptance/commercials/test_channel_commercial_types.py` | REQ-010 | | shares interface with REQ-010 | keep (expected to pass) |
| At risk | `tests/acceptance/commercials/test_no_commercials.py` | REQ-011 | | shares interface with REQ-011 | keep (expected to pass) |
| At risk | `tests/acceptance/platform/test_database.py` | REQ-025 | | shares interface with REQ-025; mentions `anjtv_sync_runs` | keep (expected to pass) |
| At risk | `tests/acceptance/platform/test_media_locations.py` | REQ-026 | | shares interface with REQ-026 | keep (expected to pass) |
| At risk | `tests/acceptance/plex/test_sync.py` | REQ-005 | | mentions `/v1/guide` | keep (expected to pass) |
| At risk | `tests/acceptance/plex/test_webhooks.py` | REQ-006 | | shares interface with REQ-006; mentions `/v1/sync-runs/latest` | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_audio.py` | REQ-030 | | shares interface with REQ-030 | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_channel_change.py` | REQ-018 | | mentions `/v1/channels/{channel_number}/now-playing` | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_guide.py` | REQ-019 | | shares interface with REQ-019 | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_live_tuning.py` | REQ-017 | | shares interface with REQ-017; mentions `/v1/channels/{channel_number}/now-playing` | keep (expected to pass) |

Tier 2 review: compared with every candidate the script listed, most closely REQ-008 (gapless schedules), REQ-011 (filler breaks), REQ-014 (now-playing), REQ-015 (media serving) and REQ-029 (console rebuilds). None of their criteria contradict REQ-032: a full rebuild stays the default, and REQ-032 only adds a mode.

Post-implementation check: no regression runs yet (Anjana's manual-tests rule); compare with this table when the suite is next run.

## Rollout / Migration
- Ship the remade placeholder clips with the change (install.sh replaces the older 10.000 s placeholder). After deploying, run "Refresh breaks" once to switch today's snow breaks to the card.
