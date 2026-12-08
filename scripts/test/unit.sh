#!/usr/bin/env bash
# Installed by dev-standards (https://github.com/queenanjana/dev-standards): runs the unit suite (tests/unit/)
# and writes a report to tests/test-runs/. The project owns this file: edit it freely.
# Usage: scripts/test/unit.sh [-k <filter>] [-- <runner command>]
# With no runner command, lib/report.py detects the stack (pytest, npm/Vitest, prove).
set -euo pipefail
exec python3 "$(dirname "$0")/lib/report.py" unit "$@"
