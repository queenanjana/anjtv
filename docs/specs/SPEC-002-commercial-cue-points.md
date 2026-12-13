# SPEC-002: Commercial breaks at each episode's natural cue points

- Status: Draft
- Author: Claude (for Anjana)
- Created: 2026-12-13T13:25:00.000Z
- PR: #
- Approved by:
- Approved at:
- Requirements: adds REQ-030 · changes none · retires none
- Interfaces: `cli:anjtv-build` · `table:anjtv_media_items` · `file:confs/*.json` · `GET /v1/channels/{channel_number}/now-playing` · `GET /v1/guide`
- Supersedes: none

<!-- Draft, written down at Anjana's request (2026-12-13) to be revisited soon. Before review it
     needs a design, pending acceptance tests and the impact analysis (requirements-specs.md). -->

## Problem / Goal
- Today FS42 slots breaks into an episode at positions it picks, so a break can cut into the middle of a scene.
- TV episodes made for broadcast have natural breaks between scenes, meant for commercials (act breaks).
- Goal: find those cue points for every video that is scheduled and put the commercial breaks there, like real broadcast TV.

## Scope
- In: detecting each episode's ad-break cue points; storing them; placing breaks at them when building schedules; a fallback for videos with none.
- Out: choosing which commercials play (REQ-009, REQ-010); the placeholder card shown until commercials exist (REQ-011).

## Requirements & Acceptance Criteria
### REQ-030: Commercial breaks at natural cue points
- WHEN an episode is scheduled THE SYSTEM SHALL place its commercial breaks at that episode's natural ad-break cue points, not at arbitrary positions.
- WHEN a video's cue points have not been found yet THE SYSTEM SHALL find them before (or while) it is first scheduled, and reuse them on later builds instead of analyzing the file again.
- WHEN no cue points can be found for a video THE SYSTEM SHALL fall back to the current break placement and report which videos fell back.

## Design
- To be written when revisited. Candidate cue-point sources, to compare:
  - chapter markers already in the file (`ffprobe -show_chapters`);
  - black frames together with silence (`ffmpeg` `blackdetect` + `silencedetect`), the classic broadcast act-break signature;
  - Plex markers (intro/credits are reliable; commercial markers exist only for DVR recordings);
  - comskip-style detectors.
- Storage: per media item (likely a new column or table beside `table:anjtv_media_items`), keyed by file and its size/mtime so a replaced file is analyzed again.
- Scheduling: FS42 splits content into segments itself; break placement at given offsets needs an FS42 change or a post-processing step on its schedules.

## Risks, Open Questions, Alternatives Considered
- Analysis cost: about 1,800 episodes on a 2-core LXC; run it incrementally (new files only) and off the request path.
- How many breaks per slot, and what happens when cue points don't line up with the slot length.
- Accuracy: false cue points (a dark scene) versus missed ones; a manual override in the admin console may be needed.

## Test Plan
| Requirement | Acceptance test (tests/acceptance/…) | Unit tests (tests/unit/…, added during build) |
|---|---|---|
| REQ-030 | To be written before review | |

## Regression Impact
None (draft: no REQs changed or retired yet; impact analysis runs before review).

## Rollout / Migration
- To be written when revisited.
