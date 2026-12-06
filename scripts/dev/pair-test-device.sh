#!/usr/bin/env bash
# Pair a test device and print its token (REQ-021), for ACCEPTANCE_DEVICE_TOKEN.
# Needs ACCEPTANCE_BASE_URL and ACCEPTANCE_ADMIN_KEY. Exits 3 when the backend has no pairing
# API yet (before SPEC-001 PHASE-04), so callers can skip device-token tests.
set -euo pipefail
base=${ACCEPTANCE_BASE_URL:?}; key=${ACCEPTANCE_ADMIN_KEY:?}
json() { python3 -c "import json,sys; print(json.load(sys.stdin)$1)"; }

status=$(curl -s -o /tmp/anjtv-pairing.$$ -w '%{http_code}' -X POST "$base/v1/device-pairings" \
  -H 'Content-Type: application/json' -d '{}')
if [[ $status == 404 ]]; then rm -f /tmp/anjtv-pairing.$$; exit 3; fi
[[ $status == 201 ]] || { echo "pair-test-device: pairing request got HTTP $status" >&2; exit 1; }
id=$(json '["pairing_id"]' < /tmp/anjtv-pairing.$$); rm -f /tmp/anjtv-pairing.$$
curl -fsS -X POST "$base/v1/device-pairings/$id/approval" -H "X-API-Key: $key" \
  -H 'Content-Type: application/json' -d '{"device_name": "acceptance-tests"}' >/dev/null
curl -fsS "$base/v1/device-pairings/$id" | json '["device_token"]'
