#!/usr/bin/env bash
# Run the acceptance (regression) suite against a deployed backend (testing rule; REQ-001).
#
#   scripts/dev/acceptance.sh local|staging [pytest args...]      (also: make acceptance TARGET=local)
#
# Settings come from ~/.config/anjtv/acceptance-<target>.env (outside the repo; see
# docs/deployment.md). staging is the local container for now, so it uses the local file.
set -euo pipefail
cd "$(dirname "$0")/../.."
target=${1:-local}; shift || true
[[ $target == staging ]] && target=local
conf="$HOME/.config/anjtv/acceptance-$target.env"
[[ -f $conf ]] || { echo "acceptance: missing $conf (see docs/deployment.md)" >&2; exit 2; }
set -a; . "$conf"; set +a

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
export ACCEPTANCE_MTLS_URL=${ACCEPTANCE_MTLS_URL:-https://127.0.0.1:4443}   # scripts/dev/local-mtls.sh
# The tailnet name the untagged-peer test (REQ-023) dials, once scripts/tailnet.sh has run.
if [[ -z ${ACCEPTANCE_TAILNET_HOST:-} ]]; then
  ACCEPTANCE_TAILNET_HOST=$("${cli[@]}" tailscale status --self --json 2>/dev/null |
    python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)
  export ACCEPTANCE_TAILNET_HOST
fi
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
exec uv run --no-project --with-requirements tests/requirements.txt pytest tests/acceptance -p no:cacheprovider "$@"
