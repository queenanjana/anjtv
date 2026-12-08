#!/usr/bin/env bash
# Installed by dev-standards (https://github.com/queenanjana/dev-standards): unit, integration, then acceptance.
# The project owns this file. Options (--target, --tenant) go to integration and acceptance; -k to all three.
# Bring staging up first (scripts/test/staging-up.sh). Exits non-zero if any suite failed.
set -uo pipefail
here="$(dirname "$0")"
status=0
"$here/unit.sh" "$@" || status=1
"$here/integration.sh" "$@" || status=1
"$here/acceptance.sh" "$@" || status=1
exit "$status"
