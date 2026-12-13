# SPEC-002: Sound on boxes without a Dolby decoder

- Status: Implemented
- Author: Claude (for Anjana)
- Created: 2026-12-13T12:47:28.000Z
- PR: #88
- Approved by: 223433117+queenanjana@users.noreply.github.com (chat)
- Approved at: 2026-12-13T12:51:27.000Z
- Requirements: adds REQ-030 · changes none · retires none
- Interfaces: `screen:LiveTv` · `GET /v1/media/{media_id}`
- Supersedes: none

## Problem / Goal
- On the Android TV emulator, episodes play with picture but no sound. Only the static filler (AAC audio) can be heard.
- Cause: the server sends media files as they are (REQ-015), and about 56% of catalogue episodes have Dolby audio. In a 2026-12-13 sample of 150 episodes on prod there were 39 AC3, 45 E-AC3, 53 AAC and 13 MP3. Many Xvid `.avi` files use AC3, and WEB-DL `.mkv` files use E-AC3. The emulator, like any box without a Dolby decoder, has no decoder for these. Media3 then turns the audio track off and plays the video silently, with no error.
- Confirmed on the device: for `Star Trek - Voyager - S01E01-02` (AC3 5.1, ch 3) and `The Fresh Prince of Bel-Air - S06E19` (E-AC3, ch 2), the app opened a video decoder and no audio decoder, and had no active AudioTrack. For `static.mp4` (AAC) it opened `c2.android.aac.decoder`.
- Goal: every channel has sound on every box, whatever audio codec the file has, with no change to the server or the media files.

## Scope
- In:
  - TV app: a software audio decoder for AC3, E-AC3 and DTS. Media3's FFmpeg decoder extension (`media3-decoder-ffmpeg`), built for Media3 1.11.1 with only those audio decoders enabled. The app uses it only when the box has no decoder of its own for the track, so a box that decodes or passes Dolby through to the TV or receiver keeps doing that.
  - Staging seed: one AC3 and one E-AC3 test clip on a staging channel, so acceptance tests cover Dolby audio.
  - Acceptance test driver: report whether the app is sending audio to the device.
- Out:
  - Transcoding on the server, or any change to `GET /v1/media/{media_id}` (rejected below).
  - Video codecs. The Xvid and H.264 video in the catalogue already decodes on the emulator.
  - Choosing between audio tracks or languages. The default track still plays, as now.

## Requirements & Acceptance Criteria
### REQ-030: Sound for every audio codec in the catalogue
- WHEN a channel plays a segment whose file has an AC3, E-AC3, DTS, AAC or MP3 audio track THE SYSTEM SHALL play that audio, on boxes with or without a Dolby/DTS decoder of their own.
- WHEN the box has its own decoder or audio passthrough for the track THE SYSTEM SHALL use it in preference to the software decoder.
- WHEN a segment's audio track can't be decoded at all THE SYSTEM SHALL keep playing the video and record the unsupported audio format in the app's debug state, instead of failing silently.

## Design
- API changes: none.
- Data model / migrations: none.
- TV app:
  - New dependency: `androidx.media3:media3-decoder-ffmpeg` at the same version as the other Media3 modules (1.11.1). Google doesn't publish it prebuilt, so it is built once from the Media3 1.11.1 sources with the Android NDK, following Media3's documented `decoder_ffmpeg` build script, with `ENABLED_DECODERS=(ac3 eac3 dca)`. The resulting `.aar` is checked into `tv-app/libs/` together with a build script, `tv-app/scripts/build-ffmpeg-decoder.sh`, that rebuilds it, so a Media3 upgrade can rebuild it too. FFmpeg is LGPL 2.1+ when built without GPL parts. The build script doesn't enable GPL components, and the licence goes in `tv-app/libs/README.md`.
  - `LivePlayer` builds its `ExoPlayer` with a `DefaultRenderersFactory` set to `EXTENSION_RENDERER_MODE_ON`. The FFmpeg audio renderer then comes after the platform's MediaCodec audio renderer: the box's own decoder or passthrough is tried first, and FFmpeg only when there is none.
  - The debug state gains `audio_format` (the selected audio track's MIME type, or `none`) and `audio_supported` (`true` or `false`), for REQ-030's third criterion and the acceptance tests.
  - APK size grows by roughly 2 to 4 MB (three audio decoders for two ABIs, `arm64-v8a` and `armeabi-v7a`).
- UI / flow: no visible change apart from the sound.
- Staging: `scripts/dev/acceptance-setup.sh` generates two short test clips with ffmpeg (a tone over a test pattern), one with AC3 audio in AVI and one with E-AC3 audio in MKV, and adds them to a staging test channel's content.

## Risks, Open Questions, Alternatives Considered
- **Alternative: AAC audio from the server.** `anjtv-build` (or a sync job) would add an AAC audio track to roughly 1,000 files, or `GET /v1/media/{media_id}` would remux on the fly. Rejected: re-encoding takes CPU and disk on the LXC, on-the-fly remuxing breaks the byte-range seeking that live tuning relies on (REQ-015, REQ-017), and boxes that can pass Dolby through would lose surround sound.
- **Alternative: a prebuilt third-party FFmpeg extension** (Jellyfin's `org.jellyfin.media3:media3-ffmpeg-decoder`). Rejected for now: the latest one on Maven Central is built for Media3 1.9.0, and the app uses 1.11.1. Building our own keeps the versions in step.
- **Risk:** the NDK build adds a one-time setup step. The build script and README cover it, and normal app builds use the checked-in `.aar`.
- **Risk:** software decoding of AC3/E-AC3 5.1 uses some CPU on low-end boxes. It is only used when the box has no decoder of its own, and audio decoding is cheap next to video.
- **Open question:** the emulator's music volume is at 3 of 15. That's unrelated to this bug, but it's worth turning up when testing sound.

## Test Plan
| Requirement | Acceptance test (tests/acceptance/…) | Unit tests (tests/unit/…, added during build) |
|---|---|---|
| REQ-030 | `tests/acceptance/tv_app/test_audio.py::test_req030_dolby_ac3_has_sound` | `tv-app/app/src/test/.../live/LivePlayerAudioTest.kt` (renderer order: platform first, FFmpeg fallback) |
| REQ-030 | `tests/acceptance/tv_app/test_audio.py::test_req030_dolby_eac3_has_sound` | |
| REQ-030 | `tests/acceptance/tv_app/test_audio.py::test_req030_aac_still_has_sound` | |
| REQ-030 | `tests/acceptance/tv_app/test_audio.py::test_req030_unsupported_audio_reported` | |

## Regression Impact
| Tier | Test | Covers | Originally asserted | Why it fails / risk | Decision (update / retire / keep) |
|---|---|---|---|---|---|
| Direct | none | none | | SPEC-002 changes or retires no requirement | |
| At risk | `tests/acceptance/tv_app/test_live_tuning.py` | REQ-017 | live position within 2 s, continues across segments, reopens last channel | `LivePlayer` gets a new renderers factory; clip transitions and seeking must still work | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_channel_change.py` | REQ-018 | CH+/CH−, digits, banner | shares `screen:LiveTv` | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_no_signal.py` | REQ-020 | No Signal on failure, retry every 10 s | an audio decoder failure must not count as a stream failure | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_guide.py` | REQ-019 | Guide grid and tuning from it | mentions `LiveTv` | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_setup.py` | REQ-016 | Setup, pairing, then live TV | mentions `LiveTv` | keep (expected to pass) |
| At risk | `tests/acceptance/api/test_media.py` | REQ-015 | range streaming of catalogued files, 404 otherwise | shares `GET /v1/media/{media_id}`; the server is unchanged | keep (expected to pass) |
| At risk | `tests/acceptance/api/test_auth.py` | REQ-004 | client endpoints need a device token | mentions `/v1/media/{media_id}`; unchanged | keep (expected to pass) |
| At risk | `tests/acceptance/platform/test_media_locations.py` | REQ-026 | media folders from `anjtv.env` | shares `GET /v1/media/{media_id}`; unchanged | keep (expected to pass) |

Tier 2 review: compared REQ-004 (API authentication), REQ-015 (media streaming), REQ-017 (live tuning), REQ-018 (changing channels), REQ-020 (no signal) and REQ-026 (media locations) with REQ-030. None of them says anything about audio, and REQ-030 doesn't change how media is served, authenticated or located, or how failures are handled, so there's no conflict.

Post-implementation check: to fill in after implementation.

## Rollout / Migration
- App only: install the new APK on each box. The server and media are unchanged, and there's no migration.
