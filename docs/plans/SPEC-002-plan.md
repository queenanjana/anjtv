# SPEC-002 Implementation Plan: Sound on boxes without a Dolby decoder

- Spec: [SPEC-002](../specs/SPEC-002-dolby-audio-fallback.md)
- Status: Approved
- Author: Claude (for Anjana)
- Created: 2026-12-13T12:55:00.000Z
- PR: #90
- Approved by: 223433117+queenanjana@users.noreply.github.com (chat)
- Approved at: 2026-12-13T12:58:40.000Z

<!-- Status: Draft → In Review → Approved → Implemented (or Superseded).
     Same approval as a spec. See .claude/rules/dev-standards/implementation-plans.md. -->

## Overview
- One phase. The only user-visible result is "episodes have sound", and the two halves of the fix (the FFmpeg decoder and reporting unsupported audio) are each too small to be worth releasing separately.
- Testing (Anjana's standing rule): every unit, integration and acceptance test is written in the phase, but none runs automatically. Anjana runs the integration and acceptance suites by hand at phase end, and the pre-push hook's lint and unit run is the only automatic check.
- No auto-merge. The phase PR merges only on Anjana's explicit OK.

## Phases

### SPEC-002-PHASE-01: Sound for Dolby episodes
- Branch: `spec-002/phase-01-dolby-audio`
- Depends on: none
- User-visible result: AC3 and E-AC3 episodes have sound on the Android TV emulator and on any box without a Dolby decoder. Boxes that have one keep using it.
- Delivers: REQ-030

#### SPEC-002-UC-001: Dolby episodes play with sound
- As a viewer on a box without a Dolby decoder, I want AC3 and E-AC3 episodes to have sound, so that more than half the catalogue isn't silent.
- Requirements: REQ-030 (criteria 1 and 2)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a box without an AC3 decoder (the emulator) | a channel plays an AC3 segment | the app's audio reaches the device | `tests/acceptance/tv_app/test_audio.py::test_req030_dolby_ac3_has_sound` |
| 2 | a box without an E-AC3 decoder | a channel plays an E-AC3 segment | the app's audio reaches the device | `tests/acceptance/tv_app/test_audio.py::test_req030_dolby_eac3_has_sound` |
| 3 | any box | a channel plays an AAC segment | the box's own decoder plays it, as before | `tests/acceptance/tv_app/test_audio.py::test_req030_aac_still_has_sound`; unit `LivePlayerAudioTest` (platform renderer before FFmpeg) |
| 4 | the installed app | the FFmpeg extension loads | AC3, E-AC3 and DTS decoders are available | `tests/integration/tv_app/test_ffmpeg_audio.py::test_req030_ffmpeg_decoders_loaded` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-002-UC-001-T01 | `tv-app/scripts/build-ffmpeg-decoder.sh`: checks out Media3 1.11.1 and FFmpeg (release branch named in the script), builds `media3-decoder-ffmpeg` with the NDK for `arm64-v8a` and `armeabi-v7a`, with `ENABLED_DECODERS=(ac3 eac3 dca)` and no GPL components. Checks in `tv-app/libs/media3-decoder-ffmpeg-1.11.1.aar` and `tv-app/libs/README.md` (how to rebuild, FFmpeg LGPL 2.1+ notice). | none |
| SPEC-002-UC-001-T02 | Add the `.aar` to `app/build.gradle.kts` and note it in `gradle/libs.versions.toml`. `LivePlayer` builds `ExoPlayer` with `DefaultRenderersFactory(context).setExtensionRendererMode(EXTENSION_RENDERER_MODE_ON)`. Unit test `LivePlayerAudioTest` checks that the factory puts the MediaCodec audio renderer before the FFmpeg one. The debug state gains `ffmpeg_audio_decoders`. | T01 |
| SPEC-002-UC-001-T03 | Staging seed: `scripts/dev/acceptance-setup.sh` generates two 10-minute tone-over-test-pattern clips with ffmpeg (AC3 in AVI, E-AC3 in MKV) and adds staging channels 94 and 95 (`tests/acceptance/fixtures/staging-channels.toml`). Remove the pending markers from the three sound tests. | T02 |
| SPEC-002-UC-001-T04 | Integration test `tests/integration/tv_app/test_ffmpeg_audio.py`: on the staging device, the app's debug state reports `ffmpeg_audio_decoders` containing `ac3`, `eac3` and `dca`. | T02 |

#### SPEC-002-UC-002: Undecodable audio is reported, not silent
- As Anjana, I want the app to say when a segment's audio can't be decoded, so that silence is never a mystery again.
- Requirements: REQ-030 (criterion 3)
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a segment playing on any channel | its audio track is selected or turned off | the debug state shows `audio_format` (MIME type or `none`) and `audio_supported` (`true` or `false`) | `tests/acceptance/tv_app/test_audio.py::test_req030_unsupported_audio_reported` |
| 2 | a segment whose audio no renderer supports | it plays | the video keeps playing, `audio_supported=false`, and the app logs a warning naming the format | same test; unit `LivePlayerAudioStateTest` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-002-UC-002-T01 | `LivePlayer` listens to `onTracksChanged` and records `audio_format` and `audio_supported` in `DebugState` (a small pure function, so it can be unit tested), and logs a warning for unsupported audio. Unit test `LivePlayerAudioStateTest`. Remove the pending marker from `test_req030_unsupported_audio_reported`. | UC-001-T02 |

#### Phase end
- Update `docs/REQUIREMENTS.md` (REQ-030 tests line) and `CHANGELOG.md` (SPEC-002-PHASE-01), and set this plan's status rows.
- Anjana runs the phase-end suites by hand: `scripts/test/staging-up.sh`, `scripts/test/integration.sh -k tv_app`, `scripts/test/acceptance.sh -k tv_app`. I don't run them automatically.
- Mark the PR ready. It merges only on Anjana's explicit OK (no auto-merge).

## Coverage
| Spec requirement | Use cases |
|---|---|
| REQ-030 (criterion 1: sound for AC3, E-AC3, DTS, AAC, MP3) | SPEC-002-UC-001 |
| REQ-030 (criterion 2: the box's own decoder first) | SPEC-002-UC-001 |
| REQ-030 (criterion 3: undecodable audio reported) | SPEC-002-UC-002 |

## Status
| Phase | Use case | Task | Phase PR | State |
|---|---|---|---|---|
| PHASE-01 | UC-001 | T01 | #93 | Released |
| PHASE-01 | UC-001 | T02 | #93 | Released |
| PHASE-01 | UC-001 | T03 | #93 | Released |
| PHASE-01 | UC-001 | T04 | #93 | Released |
| PHASE-01 | UC-002 | T01 | #93 | Released |

## Risks and Open Questions
- The FFmpeg NDK build is the riskiest step (toolchain versions). If Media3 1.11.1's build script fails with the installed NDK, T01 pins the NDK version the script needs, and the plan is unchanged.
- The `.aar` is a binary in git (a few MB). It's rebuilt only on a Media3 upgrade.
- The emulator's music volume is 3 of 15. Turn it up when checking sound by ear. It doesn't affect the tests, which read the audio service, not loudness.

## Change Log
| Date | Change | Reason | PR | Approved by | Use cases affected |
|---|---|---|---|---|---|
