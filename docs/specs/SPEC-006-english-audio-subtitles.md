# SPEC-006: English audio and subtitles

- Status: Implemented
- Author: Claude (for Anjana)
- Created: 2026-12-14T17:50:00.000Z
- Revised: 2026-12-14T17:55:00.000Z (Anjana: English only, in-file and/or Plex subtitles, no folder scan; off means none)
- Corrected: 2026-12-14T21:20:53.000Z (migration file renamed `0092_subtitle_streams.sql`: SPEC-003 took 0090 and 0091 in #112; no requirement or design change)
- PR: #113
- Approved by: 223433117+queenanjana@users.noreply.github.com (chat)
- Approved at: 2026-12-14T17:56:07.000Z
- Requirements: adds REQ-040, REQ-041, REQ-042 · changes none · retires none
- Interfaces: `screen:LiveTv` · `screen:Guide` · `GET /v1/channels/{channel_number}/now-playing` · `GET /v1/subtitles/{subtitle_id}` · `field:segment.subtitles` · `table:anjtv_subtitle_streams` · `cli:anjtv-sync`
- Supersedes: none

## Problem / Goal
- Some catalogue files have several audio tracks (for example a dub marked as the default track, with English second). The TV app sets no language preference, so Media3 plays the track the file marks as default, or the first one. Viewers get a non-English soundtrack.
- Some files carry subtitles inside the file (MKV/MP4 text or image tracks), and Plex knows about external ones: `.srt` files beside the media that it indexed, and subtitles its agents downloaded into its own metadata folders. The app never turns subtitles on. The player screen (`PlayerView`) can already draw them.
- Goal (Anjana, 2026-12-14):
  - Always play the English audio track when a file has one, even when it isn't the default track.
  - Make English subtitles available, from inside the file and/or from Plex, with one On/Off toggle on the Guide screen that applies to every channel until it is changed again. On means English subtitles when there are any; off means none. If there are no English subtitles, none show. Keep it simple: English only.
- FieldStation42 isn't involved: it only builds schedules. Playback is the TV app, which plays the original files unchanged (REQ-015), so no transcoding is needed.

## Scope
- In:
  - TV app: prefer English audio. Show English subtitles when the toggle is on. Add the Guide toggle, saved on the TV.
  - Server: during the Plex sync, record the English external subtitle streams Plex lists for each media item (indexed `.srt` files and agent-downloaded subtitles). Serve them to devices by fetching them from Plex with the existing token, and list them with each segment in now-playing.
  - Staging: the fake Plex lists an English external subtitle stream for one test show, and test clips with several audio tracks and embedded subtitles.
- Out:
  - Any subtitle language other than English, and choosing between several English tracks.
  - Scanning media folders for subtitle files ourselves: Plex already indexes them.
  - Subtitles for files Plex doesn't know (folder channels, commercials, filler): only subtitles inside those files can show.
  - Forced-only subtitles when the toggle is off (off means none), a per-user or per-show setting, and subtitle styling options. The player's default style, which follows the box's caption settings, is used.
  - Transcoding, burning subtitles into video, or changing the media files.

## Requirements & Acceptance Criteria
### REQ-040: English audio track first
- WHEN a channel plays a segment whose file has an English audio track (language `en` or `eng`) THE SYSTEM SHALL play that track, even when another track is marked as the default.
- WHEN the file has no English audio track THE SYSTEM SHALL play the track the file marks as default, or the first one, as before.
- WHEN a file has more than one English audio track THE SYSTEM SHALL prefer the one marked default, then the one the box can decode best (REQ-030 still applies).
- WHEN a segment plays THE SYSTEM SHALL record the selected audio track's language (or `und`) in the app's debug state.

### REQ-041: English subtitles
- WHEN subtitles are on and the playing file has an English subtitle track inside it (text or image) THE SYSTEM SHALL show it.
- WHEN subtitles are on and the file has no English subtitle track inside it but Plex lists an English external subtitle for that media item THE SYSTEM SHALL show the Plex subtitle, timed to the file, from the live position.
- WHEN the Plex sync runs THE SYSTEM SHALL record, for each media item, the external subtitle streams Plex lists in English (language code `eng`/`en`) with a text format the app can show (SRT, WebVTT, ASS/SSA), and drop ones Plex no longer lists.
- WHEN a client calls `GET /v1/channels/{channel_number}/now-playing` THE SYSTEM SHALL list, for each segment, its recorded English subtitles in `subtitles` (each with `language` `en`, `format` and `url`), or an empty list.
- WHEN a client requests `GET /v1/subtitles/{subtitle_id}` with a device token THE SYSTEM SHALL fetch that subtitle from Plex and return it; WHEN the id isn't a recorded subtitle THE SYSTEM SHALL respond 404 with problem details; WHEN Plex can't be reached THE SYSTEM SHALL respond 502 with problem details, and the app keeps playing without subtitles.
- WHEN subtitles are on and a segment has no English subtitles (a commercial, filler, or a show without them) THE SYSTEM SHALL show none and keep playing.
- WHEN subtitles are off THE SYSTEM SHALL show no subtitles.
- WHEN a segment plays THE SYSTEM SHALL record whether subtitles are on and the language of the subtitle track showing (or `none`) in the app's debug state.

### REQ-042: Subtitles toggle in the Guide
- WHEN the Guide is open THE SYSTEM SHALL show a "Subtitles: Off" / "Subtitles: On" button next to "My anjtv"; Up from the first row then Right focuses it, and OK switches it.
- WHEN the toggle is switched THE SYSTEM SHALL apply it straight away to the channel playing behind the Guide and to every channel tuned after it.
- WHEN the app restarts THE SYSTEM SHALL keep the last toggle setting; a newly set-up TV starts with subtitles off.

## Design
- API changes:
  - `GET /v1/channels/{channel_number}/now-playing`: each segment (current and upcoming) gains `subtitles`, a list of `{ "language": "en", "format": "srt" | "vtt" | "ass", "url": "/v1/subtitles/{subtitle_id}" }`. Additive: older apps ignore it (the app's JSON parser ignores unknown keys).
  - New `GET /v1/subtitles/{subtitle_id}` (device token, like `/v1/media`): looks up the recorded stream and fetches it from Plex (`GET {plex}/library/streams/{stream_id}` with `X-Plex-Token`, through the existing Plex client with its connect and read timeouts), then returns it with `Content-Type` `application/x-subrip`, `text/vtt` or `text/x-ssa` and `Cache-Control: private, max-age=3600`. The Plex token never reaches the device. Errors are RFC 9457 problem details (404 unknown id, 502 Plex unreachable or erroring).
- Data model / migrations: new table `anjtv_subtitle_streams` (`subtitle_id` INTEGER PRIMARY KEY, `media_item_id` FK to `anjtv_media_items` ON DELETE CASCADE, `plex_stream_id` TEXT, `format` TEXT, `language` TEXT, `updated_at` TEXT; unique on `media_item_id`, `plex_stream_id`). Migration `0092_subtitle_streams.sql`. The Plex sync already fetches each item's full metadata; it reads `Media[].Part[].Stream[]` with `streamType` 3 and a `key` (external), keeps English text formats, and replaces the item's rows. Subtitles that Plex downloads later arrive with the next sync (webhook or daily run).
- Matching segments to subtitles: now-playing maps a segment's file to its media item by `local_path` (as the Guide already does, REQ-013) and lists that item's rows.
- TV app:
  - `LivePlayer` sets `TrackSelectionParameters` on its `ExoPlayer`: `setPreferredAudioLanguage("en")`; when subtitles are on, `setPreferredTextLanguage("en")` with `setSelectUndeterminedTextLanguage(false)` and text tracks in other languages left unselected; when off, the text track type is disabled (`setTrackTypeDisabled(C.TRACK_TYPE_TEXT, true)`).
  - Each `MediaItem` gets the segment's Plex subtitles as `SubtitleConfiguration`s (URI, MIME type, language `en`). When the file also has an English track inside it, the in-file track is preferred (it is selected first; the Plex one is a fallback). The clipping configuration already on the item applies to the merged source, so cues stay in step with the live offset.
  - `Settings` stores `subtitles_enabled` (Boolean, default false) in the existing DataStore.
  - The Guide header gets a second button after "My anjtv". `GuideController` moves focus between the two header buttons with Left/Right; OK on it flips the setting, saves it and pushes new track parameters to the live player.
  - Debug state: `audio_language`, `subtitles_enabled`, `subtitle_language`, `guide_focus_subtitles`.
- UI / flow: the button matches "My anjtv" (blue, gold with a white border when focused). Subtitles draw with `PlayerView`'s built-in subtitle view.
- Staging: `scripts/dev/acceptance-setup.sh` makes three 5-minute ffmpeg clips and channels:
  - 96: MKV with French audio marked default, English audio second, English and French SRT tracks inside (folder channel).
  - 97: MP4 with English audio and no subtitle track inside, listed by the fake Plex as show "Acceptance Subtitles" with an English external SRT stream (the fake Plex serves `/library/streams/{id}`).
  - 98: MKV with only French audio and only a French subtitle track (no English anywhere; folder channel).

## Risks, Open Questions, Alternatives Considered
- **Alternative: let the server pick tracks (remux to one audio track).** Rejected for the same reasons as SPEC-002: CPU, broken byte-range seeking, and lost surround passthrough.
- **Alternative: per-user setting stored on the server.** Rejected for now: Anjana asked for one switch on the Guide, and a TV-local setting needs no API or migration. It can move to the user's account later.
- **Risk: untagged audio tracks.** Many older AVI rips have no language tag (`und`). They are never treated as English for audio, so such files keep today's behaviour.
- **Risk: image subtitles (PGS/VobSub)** in MKV are decoded by Media3 and should work, but some boxes render them slowly. Text subtitles are the common case.
- **Alternative: scan media folders for `.srt` files.** Dropped (Anjana, 2026-12-14): Plex already indexes those and also has the ones its agents downloaded, so the Plex API covers both with one source.
- **Risk: external subtitle timing with clipping.** Media3 merges side-loaded subtitles with the clipped source; acceptance tests check the cue showing at the live position.
- **Risk: Plex down.** The subtitle fetch fails with 502; Media3 treats a failed side-loaded subtitle as a load error for that source, so the app requests subtitles leniently (errors ignored) and keeps playing video and audio.
- **Untagged subtitles:** Plex subtitles with no language are not English and are ignored, so there's no guessing.

## Test Plan
| Requirement | Acceptance test (tests/acceptance/…) | Unit tests (added during build) |
|---|---|---|
| REQ-040 | `tests/acceptance/tv_app/test_audio_language.py::test_req040_english_audio_preferred_over_default` | `tv-app/.../live/TrackPreferencesTest.kt` |
| REQ-040 | `tests/acceptance/tv_app/test_audio_language.py::test_req040_no_english_audio_keeps_default` | |
| REQ-040 | `tests/acceptance/tv_app/test_audio_language.py::test_req040_english_audio_still_has_sound` | |
| REQ-041 | `tests/acceptance/tv_app/test_subtitles.py::test_req041_embedded_english_subtitles_show` | `tv-app/.../live/TrackPreferencesTest.kt` |
| REQ-041 | `tests/acceptance/tv_app/test_subtitles.py::test_req041_plex_english_subtitles_show` | |
| REQ-041 | `tests/acceptance/tv_app/test_subtitles.py::test_req041_no_english_subtitles_keeps_playing` | |
| REQ-041 | `tests/acceptance/tv_app/test_subtitles.py::test_req041_off_shows_no_subtitles` | |
| REQ-041 | `tests/acceptance/api/test_subtitles.py::test_req041_now_playing_lists_plex_subtitles` | `tests/unit/test_subtitle_streams.py` (Plex stream parsing, English filter, sync replace) |
| REQ-041 | `tests/acceptance/api/test_subtitles.py::test_req041_segment_without_subtitles_has_empty_list` | |
| REQ-041 | `tests/acceptance/api/test_subtitles.py::test_req041_subtitle_file_served` | |
| REQ-041 | `tests/acceptance/api/test_subtitles.py::test_req041_unknown_subtitle_404_problem` | |
| REQ-041 | `tests/acceptance/api/test_subtitles.py::test_req041_subtitles_need_device_token` | |
| REQ-041 | (integration, added during build) | `tests/integration/plex/test_subtitle_streams.py`: against the real Plex, the sync records English external streams and the fetch returns subtitle text |
| REQ-042 | `tests/acceptance/tv_app/test_subtitles.py::test_req042_guide_toggle_turns_subtitles_on_and_off` | `tv-app/.../guide/GuideControllerTest.kt` (header focus) |
| REQ-042 | `tests/acceptance/tv_app/test_subtitles.py::test_req042_toggle_applies_to_every_channel` | |
| REQ-042 | `tests/acceptance/tv_app/test_subtitles.py::test_req042_toggle_survives_restart` | |
| REQ-042 | `tests/acceptance/tv_app/test_subtitles.py::test_req042_new_tv_starts_with_subtitles_off` | |

The 502 path (Plex unreachable) is covered by unit tests with a mocked Plex client; stopping the staging fake Plex mid-run would disturb other tests.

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
| At risk | `tests/acceptance/api/test_media.py`, `test_auth.py` | REQ-015, REQ-004 | range streaming, device tokens | the subtitle endpoint copies their auth rules | keep (expected to pass) |
| At risk | `tests/acceptance/plex/test_sync.py` | REQ-005 | Plex items synced into the catalogue | the sync also records subtitle streams; the fake Plex seed gains a show | keep (expected to pass) |
| At risk | `tests/acceptance/access/test_invites.py`, `test_my_account.py`, `test_users.py`; `tests/acceptance/api/test_guide.py`, `test_guide_extend.py`, `test_channels.py`; `tests/acceptance/channels/test_categories.py`, `test_schedule.py`; `tests/acceptance/commercials/test_channel_commercial_types.py`, `test_refresh_breaks.py`; `tests/acceptance/cue_points/test_break_placement.py`; `tests/acceptance/platform/test_media_locations.py` | REQ-004, REQ-005, REQ-008, REQ-010, REQ-013, REQ-021, REQ-022, REQ-026, REQ-028, REQ-031, REQ-032, REQ-033 to REQ-037 | as written | listed by `req_impact.py` for a shared interface or a mention of now-playing or the Guide; none reads the new field or the Guide header | keep (expected to pass) |

Tier 2 review: compared REQ-004 (auth), REQ-005 (Plex sync), REQ-014 (now playing), REQ-015 (media streaming), REQ-017 (live tuning), REQ-019 (Guide), REQ-030 (audio codecs) and REQ-037 (account menu) with REQ-040 to REQ-042. REQ-005's sync keeps its behaviour and only records more; REQ-014's response only gains a field; REQ-030 is about codecs, not languages, and REQ-040 keeps its fallback; REQ-037's "Up from the first row focuses My anjtv" still holds because the new button is reached with Right from "My anjtv". No conflict.

Post-implementation check (2026-12-14T21:39:40.000Z): both phases built (PR #117, merged; PR #120). No regression test was changed or retired. The suites are manual and haven't been run yet, so actual failures can't be compared with the table above until Anjana runs them on staging; any failure not listed here means amending this spec.

## Rollout / Migration
- Server: deploy as usual; migration `0092_subtitle_streams.sql` runs on start. The next Plex sync fills `anjtv_subtitle_streams` (or start one from the console). Older apps ignore the new `subtitles` field.
- App: install the new APK on each box. Subtitles start off.
- Suggested phases (the plan decides): 1) English audio, in-file subtitles and the Guide toggle (app only); 2) Plex subtitles (server sync, endpoint, and app).
