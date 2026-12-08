#!/usr/bin/env bash
# Bring up anjtv's local staging and deploy the current commit (dev-standards testing rule).
# See docs/dev-environment.md.
#
#   scripts/test/staging-up.sh [--target <name>] [--tv]
#
#   --target   accepted for dev-standards; anjtv has one staging (the local container), so it must be
#              unset, "staging" or "local".
#   --tv       also start the Android TV emulator (TV phases). ANJTV_STAGING_TV=1 does the same.
#
# Names come from ~/.config/anjtv/acceptance-local.env (outside the repo) or the environment:
#   ANJTV_LIMA_VM            Lima VM that hosts Incus        (default anjtv-host, as in scripts/deploy.sh)
#   ANJTV_STAGING_CONTAINER  Incus container for staging     (default anjtv, as in scripts/deploy.sh)
#   ACCEPTANCE_ANDROID_AVD   emulator AVD for --tv           (see: emulator -list-avds)
#   ANDROID_SDK_ROOT         Android SDK                     (default ~/Library/Android/sdk)
set -euo pipefail
cd "$(dirname "$0")/../.."

target="" tv=${ANJTV_STAGING_TV:-0}
while [[ $# -gt 0 ]]; do
  case "$1" in
    --target) target=${2:-}; shift 2 ;;
    --tv) tv=1; shift ;;
    *) sed -n '4,9p' "$0" >&2; exit 2 ;;
  esac
done
case "$target" in
  "" | staging | local) ;;
  *) echo "staging-up: unknown target '$target' (anjtv has only the local staging)" >&2; exit 2 ;;
esac

conf="$HOME/.config/anjtv/acceptance-local.env"
# shellcheck disable=SC1090
if [[ -f $conf ]]; then set -a; . "$conf"; set +a; fi
vm=${ANJTV_LIMA_VM:-anjtv-host}
ct=${ANJTV_STAGING_CONTAINER:-anjtv}
sdk=${ANDROID_SDK_ROOT:-$HOME/Library/Android/sdk}
adb=${ACCEPTANCE_ADB:-$sdk/platform-tools/adb}

fail() { echo "staging-up: $*" >&2; exit 1; }
booted() { [[ $("$adb" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r') == 1 ]]; }

# 1. The Lima VM and the staging container (Incus needs sudo inside Lima).
vm_status=$(limactl list --format '{{.Status}}' "$vm" 2>/dev/null) || fail "no Lima VM '$vm' (limactl list)"
if [[ $vm_status != Running ]]; then
  echo "==> Starting Lima VM $vm"
  limactl start "$vm" || fail "could not start Lima VM $vm"
fi
ct_status=$(limactl shell "$vm" sudo incus list "$ct" -c s -f csv 2>/dev/null | head -n1) ||
  fail "could not query Incus in $vm"
[[ -n $ct_status ]] || fail "no Incus container '$ct' in $vm (see scripts/dev/create-lxc.sh)"
if [[ $ct_status != RUNNING ]]; then
  echo "==> Starting container $ct"
  limactl shell "$vm" sudo incus start "$ct" || fail "could not start container $ct"
fi

# 2. The Android TV emulator, for TV phases only. Parallel phases share one emulator.
services="lima:$vm incus:$ct"
if [[ $tv == 1 ]]; then
  avd=${ACCEPTANCE_ANDROID_AVD:?set ACCEPTANCE_ANDROID_AVD in $conf (emulator -list-avds)}
  if ! grep -q '^emulator-.*device$' <<< "$("$adb" devices)"; then
    echo "==> Starting emulator $avd"
    nohup "$sdk/emulator/emulator" -avd "$avd" -no-snapshot-save >/dev/null 2>&1 &
    "$adb" wait-for-device
    for _ in $(seq 1 120); do booted && break; sleep 2; done
    booted || fail "emulator $avd did not finish booting within 4 minutes"
  fi
  services="$services emulator:$avd"
fi

# 3. Deploy the current commit (deploy.sh ships committed code only).
git diff --quiet HEAD || echo "staging-up: uncommitted changes are not deployed" >&2
sha=$(git rev-parse --short=12 HEAD)
scripts/deploy.sh staging HEAD || fail "deploy of $sha failed"

mkdir -p tests/test-runs
printf 'services: %s\ndeploy: %s\n' "$services" "$sha" > tests/test-runs/.staging
echo "==> Staging is up ($sha)"
