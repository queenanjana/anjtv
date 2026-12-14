# Shared setup for the acceptance suite (REQ-001), sourced by scripts/dev/acceptance.sh and
# scripts/test/acceptance.sh with `target` set (local|staging) and the repository root as the cwd.
# Loads ~/.config/anjtv/acceptance-<target>.env (outside the repo; see docs/deployment.md), adds the
# staging test channels (90-98), pairs a test device and resyncs the emulator's clock.
# shellcheck shell=bash
[[ $target == staging ]] && target=local
conf="$HOME/.config/anjtv/acceptance-$target.env"
[[ -f $conf ]] || { echo "acceptance: missing $conf (see docs/deployment.md)" >&2; exit 2; }
set -a
# shellcheck disable=SC1090  # settings file outside the repo
. "$conf"
set +a

# Scratch folders on the backend host, writable by the anjtv user the CLI runs as.
read -r -a cli <<< "${ACCEPTANCE_CLI:?}"
"${cli[@]}" mkdir -p "${ACCEPTANCE_CONFIG_DIR:?}" "${ACCEPTANCE_MEDIA_DIR:?}"

# Staging test channels 90-92 for the Plex tests (seed data): add them to the line-up if missing.
lineup="$ACCEPTANCE_CONFIG_DIR/lineup.toml"
"${cli[@]}" anjtv-build --export "$lineup"
if ! "${cli[@]}" grep -q '^number = 90$' "$lineup"; then
  "${cli[@]}" sh -c "cat >> '$lineup'" < tests/acceptance/fixtures/staging-channels.toml
  "${cli[@]}" anjtv-build --import "$lineup"
  "${cli[@]}" anjtv-sync >/dev/null
fi
# Staging channel 93 matches nothing (REQ-007); its own check so hosts seeded with 90-92 get it too.
if ! "${cli[@]}" grep -q '^number = 93$' "$lineup"; then
  "${cli[@]}" sh -c "cat >> '$lineup'" < tests/acceptance/fixtures/staging-empty-channel.toml
  "${cli[@]}" anjtv-build --import "$lineup"
  "${cli[@]}" anjtv-build
fi
# Staging channels 94 (AC3 in AVI) and 95 (E-AC3 in MKV) for the Dolby audio tests (REQ-030):
# 5-minute tone-over-test-pattern clips made with ffmpeg on the backend host.
if ! "${cli[@]}" grep -q '^number = 94$' "$lineup"; then
  dolby="${ACCEPTANCE_DOLBY_DIR:-$ACCEPTANCE_MEDIA_DIR}"  # must be inside ANJTV_MEDIA_DIRS
  "${cli[@]}" mkdir -p "$dolby/dolby-ac3" "$dolby/dolby-eac3"
  "${cli[@]}" ffmpeg -nostdin -loglevel error -y -f lavfi -i "testsrc=size=640x480:rate=24" \
    -f lavfi -i "sine=frequency=440:sample_rate=48000" -t 300 -c:v mpeg4 -vtag XVID -q:v 8 \
    -c:a ac3 -ac 6 -b:a 384k "$dolby/dolby-ac3/Acceptance AC3 - S01E01 - Tone.avi"
  "${cli[@]}" ffmpeg -nostdin -loglevel error -y -f lavfi -i "testsrc=size=640x480:rate=24" \
    -f lavfi -i "sine=frequency=660:sample_rate=48000" -t 300 -c:v mpeg4 -q:v 8 \
    -c:a eac3 -ac 2 -b:a 224k "$dolby/dolby-eac3/Acceptance E-AC3 - S01E01 - Tone.mkv"
  sed "s|@MEDIA_DIR@|$dolby|" tests/acceptance/fixtures/staging-dolby-channels.toml |
    "${cli[@]}" sh -c "cat >> '$lineup'"
  "${cli[@]}" anjtv-build --import "$lineup"
  "${cli[@]}" anjtv-build
fi
srt() {  # one cue every 10 seconds for 5 minutes
  local i
  for ((i = 0; i < 30; i++)); do
    printf '%d\n00:%02d:%02d,000 --> 00:%02d:%02d,000\n%s %d\n\n' \
      $((i + 1)) $((i / 6)) $((i % 6 * 10)) $((i / 6)) $((i % 6 * 10 + 9)) "$1" $((i + 1))
  done
}
# Staging channels 96 and 98 for the audio and subtitle language tests (REQ-040, REQ-041): 5-minute
# clips with language-tagged AAC tracks and SRT subtitles inside. On 96 the French tracks carry the
# default flag, so the app must pick English by language, not by the flag.
if ! "${cli[@]}" grep -q '^number = 96$' "$lineup"; then
  media="${ACCEPTANCE_DOLBY_DIR:-$ACCEPTANCE_MEDIA_DIR}"  # must be inside ANJTV_MEDIA_DIRS
  subs="$ACCEPTANCE_MEDIA_DIR/lang-subtitles"            # outside the channel folders
  "${cli[@]}" mkdir -p "$media/lang-two" "$media/lang-french" "$subs"
  srt "English subtitle" | "${cli[@]}" sh -c "cat > '$subs/en.srt'"
  srt "Sous-titre français" | "${cli[@]}" sh -c "cat > '$subs/fr.srt'"
  "${cli[@]}" ffmpeg -nostdin -loglevel error -y -f lavfi -i "testsrc=size=640x480:rate=24" \
    -f lavfi -i "sine=frequency=330:sample_rate=48000" -f lavfi -i "sine=frequency=550:sample_rate=48000" \
    -i "$subs/en.srt" -i "$subs/fr.srt" -t 300 -map 0:v -map 1:a -map 2:a -map 3:s -map 4:s \
    -c:v mpeg4 -q:v 8 -c:a aac -b:a 128k -c:s srt \
    -metadata:s:a:0 language=fre -metadata:s:a:1 language=eng \
    -metadata:s:s:0 language=eng -metadata:s:s:1 language=fre \
    -disposition:a:0 default -disposition:a:1 0 -disposition:s:0 0 -disposition:s:1 default \
    "$media/lang-two/Acceptance Two Languages - S01E01 - Bonjour.mkv"
  "${cli[@]}" ffmpeg -nostdin -loglevel error -y -f lavfi -i "testsrc=size=640x480:rate=24" \
    -f lavfi -i "sine=frequency=330:sample_rate=48000" -i "$subs/fr.srt" -t 300 -map 0:v -map 1:a -map 2:s \
    -c:v mpeg4 -q:v 8 -c:a aac -b:a 128k -c:s srt \
    -metadata:s:a:0 language=fre -metadata:s:s:0 language=fre -disposition:a:0 default -disposition:s:0 default \
    "$media/lang-french/Acceptance French Only - S01E01 - Bonjour.mkv"
  sed "s|@MEDIA_DIR@|$media|" tests/acceptance/fixtures/staging-language-channels.toml |
    "${cli[@]}" sh -c "cat >> '$lineup'"
  "${cli[@]}" anjtv-build --import "$lineup"
  "${cli[@]}" anjtv-build
fi
# Staging channel 97 for Plex subtitles (REQ-041): a 5-minute MP4 with English audio and no subtitle
# track inside, which the fake Plex lists as "Acceptance Subtitles" with English and French SRT files
# beside it (fixtures/fake_plex/seed.json; Plex sees /media under /data/media).
plex_subs=/media/shows/subtitles
plex_clip="$plex_subs/Acceptance Subtitles - S01E01 - Pilot.mp4"
if ! "${cli[@]}" test -s "$plex_clip"; then
  "${cli[@]}" mkdir -p "$plex_subs" "$plex_subs-srt"
  srt "English Plex subtitle" | "${cli[@]}" sh -c "cat > '$plex_subs-srt/pilot.en.srt'"
  srt "Sous-titre Plex" | "${cli[@]}" sh -c "cat > '$plex_subs-srt/pilot.fr.srt'"
  "${cli[@]}" ffmpeg -nostdin -loglevel error -y -f lavfi -i "testsrc=size=640x480:rate=24" \
    -f lavfi -i "sine=frequency=440:sample_rate=48000" -t 300 -c:v libx264 -preset ultrafast -crf 35 \
    -c:a aac -b:a 128k -metadata:s:a:0 language=eng "$plex_clip"
  "${cli[@]}" anjtv-sync >/dev/null
fi
if ! "${cli[@]}" grep -q '^number = 97$' "$lineup"; then
  "${cli[@]}" sh -c "cat >> '$lineup'" < tests/acceptance/fixtures/staging-plex-subtitles-channel.toml
  "${cli[@]}" anjtv-build --import "$lineup"
  "${cli[@]}" anjtv-sync >/dev/null
fi
export ACCEPTANCE_MTLS_URL=${ACCEPTANCE_MTLS_URL:-https://127.0.0.1:4443}   # scripts/dev/local-mtls.sh
export ACCEPTANCE_MAILBOX_DIR=${ACCEPTANCE_MAILBOX_DIR:-/var/lib/anjtv-fake-smtp/mail}  # scripts/dev/fake-smtp.sh
export ACCEPTANCE_ADMIN_EMAIL=${ACCEPTANCE_ADMIN_EMAIL:-anjtv-admin@example.com}  # ANJTV_ADMIN_EMAIL set by fake-smtp.sh
export ACCEPTANCE_PLEX_UNMOUNTED_TITLE=${ACCEPTANCE_PLEX_UNMOUNTED_TITLE:-Acceptance Unmounted Pilot}

if [[ -z ${ACCEPTANCE_DEVICE_TOKEN:-} ]]; then
  if token=$(scripts/dev/pair-test-device.sh); then
    export ACCEPTANCE_DEVICE_TOKEN=$token
  else
    echo "acceptance: no device pairing API yet; tests needing a device token will fail" >&2
  fi
fi
# An emulator's clock stops while the host sleeps and doesn't catch up; the TV app times segment
# ends against it (REQ-017), so resync it from network time before the tv_app tests.
if [[ -n ${ACCEPTANCE_ANDROID_SERIAL:-} ]]; then
  ${ACCEPTANCE_ADB:-adb} -s "$ACCEPTANCE_ANDROID_SERIAL" shell cmd network_time_update_service force_refresh \
    >/dev/null || echo "acceptance: could not resync the TV's clock" >&2
fi
