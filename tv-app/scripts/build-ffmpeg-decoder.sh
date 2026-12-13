#!/usr/bin/env bash
# Builds Media3's FFmpeg audio decoder extension (REQ-030, SPEC-002) and copies the .aar to
# tv-app/libs/. The extension isn't published to Maven, so it is built from the Media3 sources at
# the same version as the app's other Media3 modules (gradle/libs.versions.toml).
#
# Decoders: AC3, E-AC3 and DTS only; no GPL components, so FFmpeg stays LGPL 2.1+.
# Rerun after every Media3 upgrade with MEDIA3_VERSION set to the new version.
#
# Needs: git, make, cmake and ninja (brew install cmake ninja), the Android NDK version Media3 pins
# (r28c, 28.2.13676358, for 1.11.1), the Android SDK, and a JDK 17+ (Android Studio's JBR works).
#
# Usage: NDK_PATH=~/Library/Android/sdk/ndk/28.2.13676358 tv-app/scripts/build-ffmpeg-decoder.sh
#   MEDIA3_VERSION  Media3 release tag (default 1.11.1)
#   FFMPEG_BRANCH   FFmpeg branch Media3 recommends (default release/6.0)
#   ANDROID_HOME    Android SDK (default ~/Library/Android/sdk)
#   JAVA_HOME       JDK (default Android Studio's JBR)
#   WORK_DIR        where the sources are checked out (default tv-app/build/ffmpeg-decoder)
set -euo pipefail

TV_APP="$(cd "$(dirname "$0")/.." && pwd)"
MEDIA3_VERSION="${MEDIA3_VERSION:-1.11.1}"
FFMPEG_BRANCH="${FFMPEG_BRANCH:-release/6.0}"
ANDROID_HOME="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
JAVA_HOME="${JAVA_HOME:-/Applications/Android Studio.app/Contents/jbr/Contents/Home}"
WORK_DIR="${WORK_DIR:-$TV_APP/build/ffmpeg-decoder}"
ENABLED_DECODERS=(ac3 eac3 dca)
ANDROID_ABI=21 # API level FFmpeg is compiled against; must not exceed the app's minSdk (29)
OUT="$TV_APP/libs/media3-decoder-ffmpeg-$MEDIA3_VERSION.aar"

fail() { echo "build-ffmpeg-decoder: $*" >&2; exit 1; }
[[ -n "${NDK_PATH:-}" && -d "$NDK_PATH" ]] || fail "set NDK_PATH to the Android NDK folder Media3 pins (r28c, 28.2.13676358, for 1.11.1)"
[[ -d "$ANDROID_HOME" ]] || fail "Android SDK not found at $ANDROID_HOME (set ANDROID_HOME)"
[[ -x "$JAVA_HOME/bin/java" ]] || fail "no JDK at $JAVA_HOME (set JAVA_HOME)"
for tool in git make cmake ninja; do
    command -v "$tool" >/dev/null || fail "$tool is not installed (brew install cmake ninja)"
done
case "$(uname -s)" in
    Darwin) HOST_PLATFORM=darwin-x86_64 ;; # the NDK ships darwin-x86_64 binaries for both Mac CPUs
    Linux) HOST_PLATFORM=linux-x86_64 ;;
    *) fail "unsupported host $(uname -s)" ;;
esac

MEDIA3_DIR="$WORK_DIR/media-$MEDIA3_VERSION"
if [[ ! -d "$MEDIA3_DIR" ]]; then
    mkdir -p "$WORK_DIR"
    git clone --quiet --depth=1 --branch="$MEDIA3_VERSION" https://github.com/androidx/media.git "$MEDIA3_DIR"
fi
FFMPEG_MODULE_PATH="$MEDIA3_DIR/libraries/decoder_ffmpeg/src/main"
if [[ ! -d "$FFMPEG_MODULE_PATH/jni/ffmpeg" ]]; then
    git clone --quiet --depth=1 --branch="$FFMPEG_BRANCH" https://github.com/FFmpeg/FFmpeg.git \
        "$FFMPEG_MODULE_PATH/jni/ffmpeg"
fi

(cd "$FFMPEG_MODULE_PATH/jni" &&
    ./build_ffmpeg.sh "$FFMPEG_MODULE_PATH" "$NDK_PATH" "$HOST_PLATFORM" "$ANDROID_ABI" "${ENABLED_DECODERS[@]}")

# The JNI wrapper is built by Gradle with CMake; point it at the NDK and the Homebrew CMake.
cat >"$MEDIA3_DIR/local.properties" <<EOF
sdk.dir=$ANDROID_HOME
ndk.dir=$NDK_PATH
cmake.dir=$(dirname "$(dirname "$(command -v cmake)")")
EOF
(cd "$MEDIA3_DIR" && JAVA_HOME="$JAVA_HOME" ./gradlew --quiet :lib-decoder-ffmpeg:assembleRelease)

AAR="$(find "$MEDIA3_DIR/libraries/decoder_ffmpeg" -name '*release.aar' -path '*outputs/aar*' | head -1)"
[[ -f "$AAR" ]] || fail "Gradle finished but no release .aar was found"
mkdir -p "$TV_APP/libs"
cp "$AAR" "$OUT"
echo "build-ffmpeg-decoder: wrote $OUT"
