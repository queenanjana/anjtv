#!/usr/bin/env bash
# Turn on the optional mTLS listener (REQ-024) in the local/staging container for acceptance tests.
# Called as root by scripts/deploy.sh local. Never used for prod, where the admin chooses.
#
# Fills ANJTV_MTLS_ADDRESS and ANJTV_CLIENT_CA_FILE only while they are empty, and creates the
# device CA as the anjtv user. The Mac reaches the listener at https://127.0.0.1:4443.
set -euo pipefail
ENV_FILE=/etc/anjtv/anjtv.env
CA_FILE=/var/lib/anjtv/pki/ca.crt

set_if_empty() {  # NAME VALUE: fill an empty NAME= line, or add the line if it's missing
  if grep -q "^$1=$" "$ENV_FILE"; then sed -i "s|^$1=$|$1=$2|" "$ENV_FILE"
  elif ! grep -q "^$1=" "$ENV_FILE"; then echo "$1=$2" >> "$ENV_FILE"; fi
}
set_if_empty ANJTV_MTLS_ADDRESS "127.0.0.1:4443"
set_if_empty ANJTV_CLIENT_CA_FILE "$CA_FILE"
echo "==> mTLS listener: $(grep '^ANJTV_MTLS_ADDRESS=' "$ENV_FILE" | cut -d= -f2) (CA $(grep '^ANJTV_CLIENT_CA_FILE=' "$ENV_FILE" | cut -d= -f2))"
