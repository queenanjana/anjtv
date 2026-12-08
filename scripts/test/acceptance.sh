#!/usr/bin/env bash
# Installed by dev-standards (https://github.com/queenanjana/dev-standards): runs the acceptance suite (tests/acceptance/)
# and writes a report to tests/test-runs/. The project owns this file: edit it freely.
# Usage: scripts/test/acceptance.sh [-k <filter>] [--target <name>] [--tenant <id>] [-- <runner command>]
# anjtv: first loads the target's settings and seeds staging (scripts/dev/acceptance-setup.sh);
# the target is local unless --target names one (staging is the same local container).
set -euo pipefail
cd "$(dirname "$0")/../.."
target=local
args=("$@")
for i in "${!args[@]}"; do
  [[ ${args[$i]} == --target ]] && target=${args[$((i + 1))]:-local}
  [[ ${args[$i]} == -- ]] && break
done
# shellcheck source=scripts/dev/acceptance-setup.sh
. scripts/dev/acceptance-setup.sh
exec python3 scripts/test/lib/report.py acceptance "$@"
