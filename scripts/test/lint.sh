#!/usr/bin/env bash
# Installed by dev-standards (https://github.com/queenanjana/dev-standards): lint, format, types and secrets.
#   scripts/test/lint.sh               check everything (before every commit and every push)
#   scripts/test/lint.sh --fix         format and safe autofixes on the files changed on this branch, then check
#   scripts/test/lint.sh --fix --all   the same on every file (a repository-wide reformat: its own commit)
# The checks are in lib/lint.py (stack detected: Python, Perl, JS/TS, C/C++, shell; gitleaks always).
# Re-installs update this file and lib/lint.py. To keep your own version, edit them and add a line
# reading exactly "# dev-standards: custom" (without the quotes); marked files are never overwritten.
set -euo pipefail
exec python3 "$(dirname "$0")/lib/lint.py" "$@"
