# tv-app/libs

## media3-decoder-ffmpeg-<version>.aar

Media3's FFmpeg audio decoder extension (REQ-030, [SPEC-002](../../docs/specs/SPEC-002-dolby-audio-fallback.md)).
It decodes AC3, E-AC3 and DTS on boxes that can't, such as the Android TV emulator. The player
uses it only after the box's own decoders (`EXTENSION_RENDERER_MODE_ON`), so boxes that decode
Dolby or pass it through to the TV or receiver keep doing that.

- Built from the Media3 sources at the version in `gradle/libs.versions.toml`, because Google
  doesn't publish this extension to Maven.
- Media3's script builds four ABIs. The app packages only `arm64-v8a` and `armeabi-v7a` (see
  `abiFilters` in `app/build.gradle.kts`).
- FFmpeg decoders enabled: `ac3`, `eac3`, `dca`. No GPL components.

Rebuild after every Media3 upgrade (set `MEDIA3_VERSION`), then commit the new `.aar` and delete
the old one:

```bash
brew install cmake ninja
NDK_PATH="$HOME/Library/Android/sdk/ndk/28.2.13676358" tv-app/scripts/build-ffmpeg-decoder.sh
```

The script needs the NDK version Media3 pins (`android.ndkVersion`): r28c (28.2.13676358) for Media3 1.11.1.

### Licence

FFmpeg is licensed under the GNU Lesser General Public License v2.1 or later
(https://ffmpeg.org/legal.html). This build enables no GPL or non-free components. The FFmpeg
source is the `release/6.0` branch of https://github.com/FFmpeg/FFmpeg, and
`scripts/build-ffmpeg-decoder.sh` rebuilds the library from it. The Media3 extension code is
Apache 2.0.
