#!/usr/bin/env bash
# Installed by dev-standards (https://github.com/queenanjana/dev-standards): phase-end checks before a phase
# PR is marked ready: dependency audit, committed and current lockfiles, and (with --phase) a CHANGELOG entry.
#   scripts/test/phase-check.sh --phase SPEC-001-PHASE-02
# The checks are in lib/phase_check.py. Re-installs update this file and lib/phase_check.py. To keep your
# own version, edit them and add a line reading exactly "# dev-standards: custom" (without the quotes).
set -euo pipefail
exec python3 "$(dirname "$0")/lib/phase_check.py" "$@"
