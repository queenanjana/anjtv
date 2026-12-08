#!/usr/bin/env bash
# Installed by dev-standards (https://github.com/queenanjana/dev-standards): scheduled test runs (cron, times in UTC).
#   scripts/test/schedule.sh add <suite> --target <name> [--tenant <id>] "<cron expression>"
#   scripts/test/schedule.sh list
#   scripts/test/schedule.sh remove <id>
# Only this repository's entries made by this script are listed or removed.
set -euo pipefail
exec python3 "$(dirname "$0")/lib/schedule.py" "$@"
