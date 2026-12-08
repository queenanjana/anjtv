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
# shellcheck source=scripts/dev/acceptance-setup.sh
. scripts/dev/acceptance-setup.sh
exec uv run --no-project --with-requirements tests/requirements.txt pytest tests/acceptance -p no:cacheprovider "$@"
