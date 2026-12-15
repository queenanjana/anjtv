# SPEC-006 Implementation Plan: English audio and subtitles

- Spec: [SPEC-006](../specs/SPEC-006-english-audio-subtitles.md)
- Status: Implemented
- Author: Claude (for Anjana)
- Created: 2026-12-14T18:25:00.000Z
- PR: #115
- Approved by: 223433117+queenanjana@users.noreply.github.com (chat)
- Approved at: 2026-12-14T20:37:04.000Z

<!-- Status: Draft → In Review → Approved → Implemented (or Superseded).
     Same approval as a spec. See .claude/rules/dev-standards/implementation-plans.md. -->

## Overview
- Two phases, each releasable on its own:
  1. **TV app only:** English audio first, English subtitles from inside the file, and the Guide toggle. No server change, so it ships with an APK install.
  2. **Plex subtitles:** the server records English external subtitles at Plex sync and serves them, and the app adds them to each segment. Phase 2 needs the toggle from phase 1, so it depends on it.
- Testing (Anjana's standing rule): every unit, integration and acceptance test is written in the phase, but none runs automatically. Anjana runs the suites by hand at phase end, and the pre-push hook's lint run is the only automatic check.
- No auto-merge. Each phase PR merges only on Anjana's explicit OK.

## Phases

### SPEC-006-PHASE-01: English audio, in-file subtitles and the Guide toggle
- Branch: `spec-006/phase-01-audio-subtitles-toggle`
- Depends on: none
- User-visible result: shows with a non-English default audio track play in English. The Guide has a "Subtitles: On/Off" button, and with it on, English subtitles inside the file show on every channel.
- Delivers: REQ-040, REQ-041 (criteria 1, 6, 7, 8), REQ-042

#### SPEC-006-UC-001: English audio plays first
- As a viewer, I want the English soundtrack when a file has one, so that dubbed defaults don't win.
- Requirements: REQ-040
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a file with French audio marked default and English second (staging ch 96) | the channel plays | the English track plays (`audio_language=en`) | `tests/acceptance/tv_app/test_audio_language.py::test_req040_english_audio_preferred_over_default` |
| 2 | a file with French audio only (ch 98) | the channel plays | the French track plays, with sound | `tests/acceptance/tv_app/test_audio_language.py::test_req040_no_english_audio_keeps_default` |
| 3 | the English track is chosen | it plays | audio reaches the device (REQ-030 unchanged) | `tests/acceptance/tv_app/test_audio_language.py::test_req040_english_audio_still_has_sound` |
| 4 | several English tracks | the channel plays | the default-flagged one, else the best-decodable one | unit `TrackPreferencesTest` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-006-UC-001-T01 | New pure helper `live/TrackPreferences.kt` that builds `TrackSelectionParameters` (`setPreferredAudioLanguage("en")`; text settings from a `subtitlesOn` flag, used in UC-002). `LivePlayer` applies it at build time. Debug state `audio_language` from the selected audio track (`und` when untagged). Unit test `TrackPreferencesTest`. | none |
| SPEC-006-UC-001-T02 | Staging seed: `scripts/dev/acceptance-setup.sh` generates the 5-minute ch 96 clip (MKV: French default audio, English second, English and French SRT inside) and ch 98 clip (MKV: French audio and French SRT only), with a fixture `tests/acceptance/fixtures/staging-language-channels.toml`. Remove the pending marker from `test_audio_language.py`. | T01 |

#### SPEC-006-UC-002: English subtitles inside the file, switched from the Guide
- As a viewer, I want one Subtitles switch in the Guide, so that English subtitles show on every channel when I want them and never when I don't.
- Requirements: REQ-041 (criteria 1, 6, 7, 8), REQ-042
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | the Guide is open | the viewer presses Up past the first row, then Right, then OK | "Subtitles" is focused and switches; it applies straight away to the channel behind the Guide | `tests/acceptance/tv_app/test_subtitles.py::test_req042_guide_toggle_turns_subtitles_on_and_off`; unit `GuideControllerTest` |
| 2 | subtitles on | the viewer changes channels | subtitles stay on on every channel | `test_subtitles.py::test_req042_toggle_applies_to_every_channel` |
| 3 | subtitles on, or off | the app restarts | the setting is kept; a new TV starts off | `test_subtitles.py::test_req042_toggle_survives_restart`, `::test_req042_new_tv_starts_with_subtitles_off` |
| 4 | subtitles on, a file with an English track inside (ch 96) | it plays | the English track shows (`subtitle_language=en`) | `test_subtitles.py::test_req041_embedded_english_subtitles_show` |
| 5 | subtitles on, a file with only French subtitles (ch 98) | it plays | none show and it keeps playing | `test_subtitles.py::test_req041_no_english_subtitles_keeps_playing` |
| 6 | subtitles off | any channel plays | none show | `test_subtitles.py::test_req041_off_shows_no_subtitles`; unit `TrackPreferencesTest` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-006-UC-002-T01 | `Settings` gains `subtitles_enabled` (DataStore Boolean, default false). `LivePlayer.setSubtitles(on)` re-applies `TrackPreferences` (on: preferred text `en`, undetermined not selected; off: `setTrackTypeDisabled(C.TRACK_TYPE_TEXT, true)`). Debug state `subtitles_enabled` and `subtitle_language`. Unit tests in `TrackPreferencesTest`. | UC-001-T01 |
| SPEC-006-UC-002-T02 | Guide header: "Subtitles: Off/On" button right of "My anjtv" in `GuideScreen`; `GuideController` moves focus between the header buttons with Left/Right, OK flips and saves the setting and tells the live player. Debug state `guide_focus_subtitles`. Unit test `GuideControllerTest` (Up still lands on "My anjtv"; Right moves to Subtitles). Remove the pending markers from the phase 1 tests in `test_subtitles.py` (all but `test_req041_plex_english_subtitles_show`). | T01 |

#### Phase end
- Update `docs/REQUIREMENTS.md` (tests lines) and `CHANGELOG.md` (SPEC-006-PHASE-01), and set this plan's status rows.
- Anjana runs the phase-end suites by hand: `scripts/test/staging-up.sh`, `scripts/test/acceptance.sh -k "tv_app"`. I don't run them.
- Mark the PR ready. It merges only on Anjana's explicit OK; then she installs the APK from Android Studio.

### SPEC-006-PHASE-02: English subtitles from Plex
- Branch: `spec-006/phase-02-plex-subtitles`
- Depends on: SPEC-006-PHASE-01 (blocked until it merges)
- User-visible result: with subtitles on, shows that have no subtitles inside the file but have English subtitles in Plex (`.srt` files Plex indexed, or ones it downloaded) show them.
- Delivers: REQ-041 (criteria 2, 3, 4, 5)

#### SPEC-006-UC-003: The server knows and serves Plex's English subtitles
- As the anjtv server, I want to record the English external subtitles Plex lists and hand them to TVs, so that the Plex token stays on the server.
- Requirements: REQ-041 (criteria 3, 4, 5)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a Plex item with an English external SRT stream (fake Plex show "Acceptance Subtitles", ch 97) | the Plex sync runs, then now-playing is called | its segments list `subtitles` with `language=en`, `format=srt` and a `/v1/subtitles/…` URL | `tests/acceptance/api/test_subtitles.py::test_req041_now_playing_lists_plex_subtitles`; unit `test_subtitle_streams.py` |
| 2 | a segment with no Plex subtitles (ch 98) | now-playing is called | `subtitles` is `[]` | `test_subtitles.py::test_req041_segment_without_subtitles_has_empty_list` |
| 3 | a listed subtitle URL | a device fetches it | the SRT text comes back from Plex as `application/x-subrip` | `test_subtitles.py::test_req041_subtitle_file_served` |
| 4 | an unknown id, or no or a bad token | a client fetches it | 404 or 401 problem details | `test_subtitles.py::test_req041_unknown_subtitle_404_problem`, `::test_req041_subtitles_need_device_token` |
| 5 | Plex unreachable | a device fetches a subtitle | 502 problem details | unit `test_subtitles_api.py` (mocked Plex client) |
| 6 | Plex drops or adds a subtitle | the next sync runs | the recorded rows follow it | unit `test_subtitle_streams.py`; integration `tests/integration/plex/test_subtitle_streams.py` (real Plex) |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-006-UC-003-T01 | Migration `0092_subtitle_streams.sql` (table `anjtv_subtitle_streams`). `anjtv/plex/subtitles.py`: pick English external text streams (`streamType` 3 with a `key`, language `eng`/`en`, codec srt/vtt/ass/ssa) from full metadata; the sync replaces each item's rows. Unit test `tests/unit/test_subtitle_streams.py`. | none |
| SPEC-006-UC-003-T02 | Plex client `fetch_stream(stream_id)` (timeouts, token header). `anjtv/api/subtitles.py`: `GET /v1/subtitles/{subtitle_id}` with device auth, 404/502 problem details, content types and cache header. `now_playing` adds `subtitles` per segment by `local_path`. Unit tests `tests/unit/test_subtitles_api.py`. | T01 |
| SPEC-006-UC-003-T03 | Staging: the fake Plex (`tests/acceptance/fixtures/fake_plex`) lists streams and serves `/library/streams/{id}`; seed adds show "Acceptance Subtitles" (the ch 97 MP4 plus an English SRT stream) and channel 97. Remove the pending marker from `tests/acceptance/api/test_subtitles.py`. Integration test `tests/integration/plex/test_subtitle_streams.py` against the real Plex. | T02 |

#### SPEC-006-UC-004: The TV shows Plex subtitles
- As a viewer with subtitles on, I want English subtitles from Plex when the file has none inside, so that more shows have subtitles.
- Requirements: REQ-041 (criterion 2)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | subtitles on, ch 97 (no track inside, English in Plex) | it plays from the live position | the Plex subtitle shows (`subtitle_language=en`) | `tests/acceptance/tv_app/test_subtitles.py::test_req041_plex_english_subtitles_show` |
| 2 | subtitles on, a file with an English track inside and in Plex | it plays | the in-file track is used | unit `TrackPreferencesTest` |
| 3 | the subtitle fetch fails | it plays | video and audio keep playing | unit `LivePlayerSubtitleItemTest` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-006-UC-004-T01 | `Segment` gains `subtitles` (default empty list). `LivePlayer.item()` adds `SubtitleConfiguration`s (URI with the device's auth, MIME type, language `en`), with the in-file English track preferred, and subtitle load errors ignored. Unit test `LivePlayerSubtitleItemTest`. Remove the pending markers from `test_req041_plex_english_subtitles_show`, `test_req041_off_shows_no_subtitles` and `test_req042_toggle_applies_to_every_channel` (the last two tune channel 97). | UC-003-T02 |

#### Phase end
- Update `docs/REQUIREMENTS.md` (REQ-040 to REQ-042 Implemented, tests lines), the spec's status and post-implementation check, `CHANGELOG.md` (SPEC-006-PHASE-02), and set this plan's status rows.
- Anjana runs the phase-end suites by hand: `scripts/test/staging-up.sh`, `scripts/test/integration.sh -k subtitle`, `scripts/test/acceptance.sh -k "subtitle or audio_language"`.
- Mark the PR ready. It merges only on Anjana's explicit OK. Deploy to prod only with her OK; then start a Plex sync so the table fills.

## Coverage
| Spec requirement | Use cases |
|---|---|
| REQ-040 (all criteria) | SPEC-006-UC-001 |
| REQ-041 criterion 1 (in-file English) | SPEC-006-UC-002 |
| REQ-041 criterion 2 (Plex English when none inside) | SPEC-006-UC-004 |
| REQ-041 criteria 3, 4, 5 (sync record, now-playing list, subtitle endpoint) | SPEC-006-UC-003 |
| REQ-041 criteria 6, 7, 8 (none available, off means none, debug state) | SPEC-006-UC-002 |
| REQ-042 (all criteria) | SPEC-006-UC-002 |

## Status
| Phase | Use case | Task | Phase PR | State |
|---|---|---|---|---|
| PHASE-01 | UC-001 | T01 | #117 | Released |
| PHASE-01 | UC-001 | T02 | #117 | Released |
| PHASE-01 | UC-002 | T01 | #117 | Released |
| PHASE-01 | UC-002 | T02 | #117 | Released |
| PHASE-02 | UC-003 | T01 | #120 | Released |
| PHASE-02 | UC-003 | T02 | #120 | Released |
| PHASE-02 | UC-003 | T03 | #120 | Released |
| PHASE-02 | UC-004 | T01 | #120 | Released |

## Risks and Open Questions
- Media3 side-loaded subtitles need the device token on the request. The app's OkHttp client already adds it for `/v1/media`; the subtitle URL goes through the same data source factory.
- How Plex marks agent-downloaded streams (`key` present, codec `srt`) is checked against the real Plex in UC-003-T03's integration test; if it differs, the parser changes, not the plan.
- The TV app builds in Android Studio on Anjana's Mac; the cloud session can't build the APK, so each phase's app code is compiled and installed there.

## Change Log
| Date | Change | Reason | PR | Approved by | Use cases affected |
|---|---|---|---|---|---|
| 2026-12-14 | `test_req041_off_shows_no_subtitles` and `test_req042_toggle_applies_to_every_channel` stay pending in phase 1 and are enabled by UC-004-T01 | both tune staging channel 97, which phase 2 adds; enabled in phase 1 they would fail for a missing channel. Their criteria (UC-002 #2, #6) are still covered in phase 1 by the unit tests and the other toggle tests | #117 | 223433117+queenanjana@users.noreply.github.com (chat, 2026-12-14T21:11:48.000Z) | SPEC-006-UC-002, SPEC-006-UC-004 |
| 2026-12-14 | UC-003-T01's migration is `0092_subtitle_streams.sql`, not `0090_…` | SPEC-003-PHASE-01 (#112, merged and in production) took `0090_cue_points.sql` and `0091_settings.sql`; a second 0090 would clash. No behaviour change | #117 | Claude (file name only; flagged to Anjana) | SPEC-006-UC-003 |
| 2026-12-14 | UC-003-T01: the Plex sync also fetches full metadata for every episode (batches of 100), not only for shows and movies | the spec assumed the sync already had each item's full metadata; it had it for movies and shows only, and Plex's episode lists carry no `Stream` entries. Roughly one extra Plex request per 100 episodes per sync | #120 | 223433117+queenanjana@users.noreply.github.com (chat, 2026-12-14T23:01:24.000Z) | SPEC-006-UC-003 |
