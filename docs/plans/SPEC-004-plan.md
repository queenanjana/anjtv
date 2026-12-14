# SPEC-004 Implementation Plan: Refresh breaks without rebuilding the schedule

- Spec: [SPEC-004](../specs/SPEC-004-refresh-breaks.md)
- Status: Implemented
- Author: Claude (for Anjana)
- Created: 2026-12-13T13:50:00.000Z
- PR: #99
- Approved by: 223433117+queenanjana@users.noreply.github.com (chat)
- Approved at: 2026-12-13T13:46:29.000Z

## Overview
One phase: the change is small, and nothing is user-visible until the console button and the API both work. The phase first makes the placeholder clip safe to swap in (same length as static), then adds the in-place rewrite, then exposes it as a rebuild mode in the API and console.

## Phases

### SPEC-004-PHASE-01: Refresh breaks
- Branch: `spec-004/phase-01-refresh-breaks`
- Depends on: none
- User-visible result: the admin presses "Refresh breaks" on the console's Sync page (or calls `POST /v1/admin/rebuilds` with `"mode": "breaks"`), and within a minute scheduled breaks show the placeholder card instead of static, with no program moved.
- Delivers: REQ-032

#### SPEC-004-UC-001: Swap filler in scheduled breaks without moving anything
- As the admin, I want breaks already on the schedule to switch to the current filler, so that I don't have to rebuild (and reshuffle) every channel.
- Requirements: REQ-032
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a schedule whose breaks use the old static filler | breaks are refreshed | those breaks serve the commercial placeholder | `tests/acceptance/commercials/test_refresh_breaks.py::test_req032_breaks_play_the_placeholder_after_refresh` |
| 2 | a built schedule | breaks are refreshed | every program and break keeps its start and end time | `tests/acceptance/commercials/test_refresh_breaks.py::test_req032_refresh_keeps_programs_and_break_times` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-004-UC-001-T01 | Remake `docs/commercial_placeholder.mp4` at 10.041 s (as long as `static.mp4`); `install.sh` replaces an older, shorter placeholder and its 2-minute version | none |
| SPEC-004-UC-001-T02 | `anjtv/channels/break_refresh.py`: under FS42's per-station build lock, load each station's blocks, re-point retired filler paths to the current clips keeping `skip` and `duration`, save them back; unit tests | T01 |
| SPEC-004-UC-001-T03 | `anjtv-build --refresh-breaks`: runs the refresh for the live line-up and prints a JSON summary (entries re-pointed per channel); unit tests | T02 |

#### SPEC-004-UC-002: Start it from the console or API, and see it in run history
- As the admin, I want a "Refresh breaks" button and API mode that are recorded like rebuilds, so that I can run it and confirm it worked.
- Requirements: REQ-032
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | the admin key | `POST /v1/admin/rebuilds` with `{"mode": "breaks", "wait": true}` | 200 within a minute; the latest run is kind `rebuild`, status `succeeded`, summary `mode` `breaks` | `tests/acceptance/commercials/test_refresh_breaks.py::test_req032_refresh_is_recorded_and_quick` |
| 2 | the admin key | `mode` `breaks` with `sync: true` | 422 problem details | `tests/acceptance/commercials/test_refresh_breaks.py::test_req032_breaks_mode_cannot_sync` |
| 3 | the console's Sync page | the admin presses "Refresh breaks" | the run starts and appears in recent runs | `tests/unit/test_admin_console.py` (button wiring; console UI is covered by REQ-029's Playwright tests) |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-004-UC-002-T01 | `RebuildRequest.mode` (`full` default, `breaks`); 422 problem details for `breaks` + `sync`; `rebuilds.run(mode=...)` runs `anjtv-build --refresh-breaks`, records `mode` in the summary, reloads stations; unit tests | UC-001-T03 |
| SPEC-004-UC-002-T02 | Console: "Refresh breaks" button beside "Rebuild" on the Sync page, with a one-line explanation; unit test | T01 |
| SPEC-004-UC-002-T03 | Remove the pending marker from `tests/acceptance/commercials/test_refresh_breaks.py`; REQUIREMENTS test links | T01, T02 |

## Coverage
| Spec requirement | Use cases |
|---|---|
| REQ-032 criterion 1 (re-point filler, keep timing) | SPEC-004-UC-001 |
| REQ-032 criterion 2 (programs and breaks unchanged) | SPEC-004-UC-001 |
| REQ-032 criterion 3 (recorded, under a minute) | SPEC-004-UC-002 |

## Status
| Phase | Use case | Task | Phase PR | State |
|---|---|---|---|---|
| PHASE-01 | UC-001 | T01 | #100 | Released |
| PHASE-01 | UC-001 | T02 | #100 | Released |
| PHASE-01 | UC-001 | T03 | #100 | Released |
| PHASE-01 | UC-002 | T01 | #100 | Released |
| PHASE-01 | UC-002 | T02 | #100 | Released |
| PHASE-01 | UC-002 | T03 | #100 | Released |

## Risks and Open Questions
- FS42's block storage is upstream code; T02 edits only the `plan_json` paths of `liquid_blocks` rows in one `BEGIN IMMEDIATE` transaction, so a failure leaves the schedule as it was (tested). See the Change Log.
- Tests are written but not run automatically (Anjana's manual-tests rule); she runs the suites by hand.

## Change Log
| Date | Change | Reason | PR | Approved by | Use cases affected |
|---|---|---|---|---|---|
| 2026-12-13T14:10:00.000Z | UC-001-T02 edits `liquid_blocks.plan_json` directly in one transaction instead of FS42's block load/save | FS42's `get_liquid_blocks` normalizes titles and drops entries whose catalogue rows are gone, so a round trip would change the schedule; anjtv already edits that table (`fs42_runner._drop_orphan_schedules`) | #100 | 223433117+queenanjana@users.noreply.github.com (chat, 2026-12-13T13:54:56.000Z) | UC-001 (no change to its criteria) |
