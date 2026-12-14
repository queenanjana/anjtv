# SPEC-006: English audio and subtitles

- Status: In Review
- Author: Claude (for Anjana)
- Created: 2026-12-14T17:55:00.000Z
- PR: #113
- Approved by:
- Approved at:
- Requirements: adds REQ-040, REQ-041, REQ-042 · changes none · retires none
- Interfaces: `screen:LiveTv` · `screen:Guide` · `GET /v1/channels/{channel_number}/now-playing` · `GET /v1/subtitles/{subtitle_id}` · `field:segment.subtitles`
- Supersedes: none

## Problem / Goal
- Some catalogue files have several audio tracks (for example a dub marked as the default track, with English second). The TV app sets no language preference, so Media3 plays the track the file marks as default, or the first one. Viewers get a non-English soundtrack.
- Some files carry subtitles, inside the file (MKV/MP4 text or image tracks) or beside it (`.srt` files). The app never turns subtitles on. The player screen (`PlayerView`) can already draw them.
- Goal (Anjana, 2026-12-14):
  - Always play the English audio track when a file has one, even when it isn't the default track.
  - Make English subtitles available, with one On/Off toggle on the Guide screen that applies to every channel until it is changed again.
- FieldStation42 isn't involved: it only builds schedules. Playback is the TV app, which plays the original files unchanged (REQ-015), so no transcoding is needed.

## Scope
- In:
  - TV app: prefer English audio. Select English subtitles when the toggle is on. Add the Guide toggle, saved on the TV.
  - Server: find subtitle files that sit beside a catalogued file, serve them, and list them with each segment in now-playing.
  - Staging seed: test clips with several audio tracks, embedded subtitles and a sidecar `.srt`.
- Out:
  - Subtitles that Plex downloaded into its own metadata folders (OpenSubtitles agent). They aren't beside the file. A later spec could fetch them through the Plex API.
  - Languages other than English, and a per-user or per-show setting. The toggle is per TV.
  - Subtitle styling options (size, colour, background). The player's default style, which follows the box's caption settings, is used.
  - Transcoding, burning subtitles into video, or changing the media files.

## Requirements & Acceptance Criteria
### REQ-040: English audio track first
- WHEN a channel plays a segment whose file has an English audio track (language `en` or `eng`) THE SYSTEM SHALL play that track, even when another track is marked as the default.
- WHEN the file has no English audio track THE SYSTEM SHALL play the track the file marks as default, or the first one, as before.
- WHEN a file has more than one English audio track THE SYSTEM SHALL prefer the one marked default, then the one the box can decode best (REQ-030 still applies).
- WHEN a segment plays THE SYSTEM SHALL record the selected audio track's language (or `und`) in the app's debug state.

### REQ-041: English subtitles
- WHEN subtitles are on and the playing file has an English subtitle track inside it (text or image) THE SYSTEM SHALL show it.
- WHEN subtitles are on and the file has no English subtitle track inside it but a subtitle file beside it (`<name>.en.srt`, `<name>.eng.srt`, `<name>.english.srt`, `.vtt`/`.ass`/`.ssa` alike, or an untagged `<name>.srt`) THE SYSTEM SHALL show that subtitle file, timed to the file, from the live position.
- WHEN a client calls `GET /v1/channels/{channel_number}/now-playing` THE SYSTEM SHALL list, for each segment, the subtitle files found beside its media file in `subtitles` (each with `language`, `format` and `url`), or an empty list.
- WHEN a client requests `GET /v1/subtitles/{subtitle_id}` with a device token THE SYSTEM SHALL return that subtitle file; WHEN the id isn't a known subtitle file THE SYSTEM SHALL respond 404 with problem details and never read paths outside the catalogue's media folders.
- WHEN subtitles are on and a segment has no English subtitles (a commercial, filler, or a show without them) THE SYSTEM SHALL show none and keep playing.
- WHEN subtitles are off THE SYSTEM SHALL show only English subtitle tracks that the file marks as forced (for foreign-language lines).
- WHEN a segment plays THE SYSTEM SHALL record whether subtitles are on and the language of the subtitle track showing (or `none`) in the app's debug state.

### REQ-042: Subtitles toggle in the Guide
- WHEN the Guide is open THE SYSTEM SHALL show a "Subtitles: Off" / "Subtitles: On" button next to "My anjtv"; Up from the first row then Right focuses it, and OK switches it.
- WHEN the toggle is switched THE SYSTEM SHALL apply it straight away to the channel playing behind the Guide and to every channel tuned after it.
- WHEN the app restarts THE SYSTEM SHALL keep the last toggle setting; a newly set-up TV starts with subtitles off.

## Design
- API changes:
  - `GET /v1/channels/{channel_number}/now-playing`: each segment (current and upcoming) gains `subtitles`, a list of `{ "language": "en" | "und" | <ISO 639-1>, "format": "srt" | "vtt" | "ass", "url": "/v1/subtitles/{subtitle_id}" }`. Additive: older apps ignore it (the app's JSON parser ignores unknown keys).
  - New `GET /v1/subtitles/{subtitle_id}` (device token, like `/v1/media`): returns the file with `Content-Type` `application/x-subrip`, `text/vtt` or `text/x-ssa`. `subtitle_id` is derived from the path the same way as `media_id` (`anjtv/media_ids.py`), and is looked up only among subtitle files found beside catalogued media. Errors are RFC 9457 problem details.
- Data model / migrations: none. Sidecar files are found when now-playing is built (one directory listing per media file, cached with the catalogue lookup), so a subtitle added beside a file shows up without a rebuild.
- Language from the file name: the last dot-separated tag before the extension (`en`, `eng`, `english`, case-insensitive, mapped to `en`; other ISO 639 codes kept). An untagged `<name>.srt` is reported as `und`, and the app treats `und` sidecars as English (the library is English; see Open questions).
- TV app:
  - `LivePlayer` sets `TrackSelectionParameters` on its `ExoPlayer`: `setPreferredAudioLanguage("en")`, and when subtitles are on `setPreferredTextLanguage("en")` with text tracks enabled; when off, no preferred text language and `setIgnoredTextSelectionFlags(C.SELECTION_FLAG_DEFAULT)`, so a track merely marked default doesn't show and only forced tracks can.
  - Each `MediaItem` gets the segment's sidecar subtitles as `SubtitleConfiguration`s (URI, MIME type, language; `und` sidecars are given `en`). The clipping configuration already on the item applies to the merged source, so cues stay in step with the live offset.
  - `Settings` stores `subtitles_enabled` (Boolean, default false) in the existing DataStore.
  - The Guide header gets a second button after "My anjtv". `GuideController` moves focus between the two header buttons with Left/Right; OK on it flips the setting, saves it and pushes new track parameters to the live player.
  - Debug state: `audio_language`, `subtitles_enabled`, `subtitle_language`, `guide_focus_subtitles`.
- UI / flow: the button matches "My anjtv" (blue, gold with a white border when focused). Subtitles draw with `PlayerView`'s built-in subtitle view.
- Staging: `scripts/dev/acceptance-setup.sh` makes three 5-minute ffmpeg clips and channels:
  - 96: MKV with French audio marked default, English audio second, English and French SRT tracks inside.
  - 97: MP4 with English audio, no subtitle track inside, and `<name>.en.srt` beside it.
  - 98: MKV with only French audio and only a French subtitle track (no English anywhere).

## Risks, Open Questions, Alternatives Considered
- **Alternative: let the server pick tracks (remux to one audio track).** Rejected for the same reasons as SPEC-002: CPU, broken byte-range seeking, and lost surround passthrough.
- **Alternative: per-user setting stored on the server.** Rejected for now: Anjana asked for one switch on the Guide, and a TV-local setting needs no API or migration. It can move to the user's account later.
- **Risk: untagged audio tracks.** Many older AVI rips have no language tag (`und`). They are never treated as English for audio, so such files keep today's behaviour.
- **Risk: image subtitles (PGS/VobSub)** in MKV are decoded by Media3 and should work, but some boxes render them slowly. Text subtitles are the common case.
- **Risk: sidecar timing with clipping.** Media3 merges sidecar subtitles with the clipped source; acceptance tests check the cue showing at the live position.
- **Open question:** treat untagged `<name>.srt` files as English? Proposed yes, because the library is English. If some untagged files are in other languages, they'll show when the toggle is on.

## Test Plan
| Requirement | Acceptance test (tests/acceptance/…) | Unit tests (added during build) |
|---|---|---|
| REQ-040 | `tests/acceptance/tv_app/test_audio_language.py::test_req040_english_audio_preferred_over_default` | `tv-app/.../live/TrackPreferencesTest.kt` |
| REQ-040 | `tests/acceptance/tv_app/test_audio_language.py::test_req040_no_english_audio_keeps_default` | |
| REQ-040 | `tests/acceptance/tv_app/test_audio_language.py::test_req040_english_audio_still_has_sound` | |
| REQ-041 | `tests/acceptance/tv_app/test_subtitles.py::test_req041_embedded_english_subtitles_show` | `tv-app/.../live/TrackPreferencesTest.kt` |
| REQ-041 | `tests/acceptance/tv_app/test_subtitles.py::test_req041_sidecar_english_subtitles_show` | |
| REQ-041 | `tests/acceptance/tv_app/test_subtitles.py::test_req041_no_english_subtitles_keeps_playing` | |
| REQ-041 | `tests/acceptance/tv_app/test_subtitles.py::test_req041_off_shows_no_subtitles` | |
| REQ-041 | `tests/acceptance/api/test_subtitles.py::test_req041_now_playing_lists_sidecar_subtitles` | `tests/unit/test_subtitles.py` (file-name language parsing, lookup) |
| REQ-041 | `tests/acceptance/api/test_subtitles.py::test_req041_segment_without_subtitles_has_empty_list` | |
| REQ-041 | `tests/acceptance/api/test_subtitles.py::test_req041_subtitle_file_served` | |
| REQ-041 | `tests/acceptance/api/test_subtitles.py::test_req041_unknown_subtitle_404_problem` | |
| REQ-041 | `tests/acceptance/api/test_subtitles.py::test_req041_subtitles_need_device_token` | |
| REQ-042 | `tests/acceptance/tv_app/test_subtitles.py::test_req042_guide_toggle_turns_subtitles_on_and_off` | `tv-app/.../guide/GuideControllerTest.kt` (header focus) |
| REQ-042 | `tests/acceptance/tv_app/test_subtitles.py::test_req042_toggle_applies_to_every_channel` | |
| REQ-042 | `tests/acceptance/tv_app/test_subtitles.py::test_req042_toggle_survives_restart` | |
| REQ-042 | `tests/acceptance/tv_app/test_subtitles.py::test_req042_new_tv_starts_with_subtitles_off` | |

Forced subtitles (REQ-041, "subtitles off") are covered by unit tests on the track parameters only: generating a forced-flag track for staging adds little.

## Regression Impact
| Tier | Test | Covers | Originally asserted | Why it fails / risk | Decision (update / retire / keep) |
|---|---|---|---|---|---|
| Direct | none | none | | SPEC-006 changes or retires no requirement | |
| At risk | `tests/acceptance/api/test_now_playing.py` | REQ-014 | segment fields, offset, next 10, 404 | now-playing gains `subtitles`; existing fields unchanged | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_audio.py` | REQ-030 | sound for AC3/E-AC3/AAC, unsupported audio reported | `LivePlayer` gets track parameters; codec handling unchanged | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_live_tuning.py` | REQ-017 | live position within 2 s, continues across segments, reopens last channel | `MediaItem`s gain subtitle configurations | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_guide.py` | REQ-019 | grid, now marker, tune and details | Guide header gains a button | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_guide_labels.py` | REQ-019 | show titles in cells | shares `screen:Guide` | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_account_menu.py` | REQ-037 | Up from the first row focuses "My anjtv" | header focus gains a second button; Up must still land on "My anjtv" | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_channel_change.py`, `test_no_signal.py`, `test_setup.py`, `test_setup_invite.py` | REQ-016, REQ-018, REQ-020 | tuning, banner, No Signal, setup | share `screen:LiveTv` | keep (expected to pass) |
| At risk | `tests/acceptance/api/test_media.py`, `test_auth.py` | REQ-015, REQ-004 | range streaming, device tokens | the subtitle endpoint copies their path and auth rules | keep (expected to pass) |
| At risk | `tests/acceptance/access/test_invites.py`, `test_my_account.py`, `test_users.py`; `tests/acceptance/api/test_guide.py`, `test_guide_extend.py`, `test_channels.py`; `tests/acceptance/channels/test_categories.py`, `test_schedule.py`; `tests/acceptance/commercials/test_channel_commercial_types.py`, `test_refresh_breaks.py`; `tests/acceptance/cue_points/test_break_placement.py`; `tests/acceptance/platform/test_media_locations.py`; `tests/acceptance/plex/test_sync.py` | REQ-004, REQ-005, REQ-008, REQ-010, REQ-013, REQ-021, REQ-022, REQ-026, REQ-028, REQ-031, REQ-032, REQ-033 to REQ-037 | as written | listed by `req_impact.py` for a shared interface or a mention of now-playing or the Guide; none reads the new field or the Guide header | keep (expected to pass) |

Tier 2 review: compared REQ-004 (auth), REQ-014 (now playing), REQ-015 (media streaming), REQ-017 (live tuning), REQ-019 (Guide), REQ-030 (audio codecs) and REQ-037 (account menu) with REQ-040 to REQ-042. REQ-014's response only gains a field; REQ-030 is about codecs, not languages, and REQ-040 keeps its fallback; REQ-037's "Up from the first row focuses My anjtv" still holds because the new button is reached with Right from "My anjtv". No conflict.

Post-implementation check: to fill in after implementation.

## Rollout / Migration
- Server: deploy as usual; no migration. Older apps ignore the new `subtitles` field.
- App: install the new APK on each box. Subtitles start off.
- Suggested phases (the plan decides): 1) English audio, in-file subtitles and the Guide toggle (app only); 2) sidecar subtitle files (server and app).
