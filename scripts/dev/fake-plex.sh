#!/usr/bin/env bash
# Run the fake Plex server in the local/staging container for acceptance tests (REQ-005; SPEC-001).
# Called as root by scripts/deploy.sh local with the release folder. Never used for prod.
#
# Points ANJTV_PLEX_URL/TOKEN/PATH_MAP at the fake server only while they are empty, so a real
# Plex URL and token, once set in /etc/anjtv/anjtv.env, always win.
set -euo pipefail
RELEASE=${1:?usage: fake-plex.sh RELEASE_DIR}
ENV_FILE=/etc/anjtv/anjtv.env
TOKEN_FILE=/etc/anjtv/fake-plex.token
PORT=32499

if [[ ! -f $TOKEN_FILE ]]; then
  python3 -c 'import secrets; print(secrets.token_urlsafe(24))' > "$TOKEN_FILE"
fi
chown root:anjtv "$TOKEN_FILE"; chmod 640 "$TOKEN_FILE"

set_if_empty() {  # NAME VALUE: fill an empty NAME= line, or add the line if it's missing
  if grep -q "^$1=$" "$ENV_FILE"; then sed -i "s|^$1=$|$1=$2|" "$ENV_FILE"
  elif ! grep -q "^$1=" "$ENV_FILE"; then echo "$1=$2" >> "$ENV_FILE"; fi
}
set_if_empty ANJTV_PLEX_URL "http://127.0.0.1:$PORT"
set_if_empty ANJTV_PLEX_TOKEN "$(cat "$TOKEN_FILE")"
set_if_empty ANJTV_PLEX_PATH_MAP "/data/media=/media"

cat > /etc/systemd/system/anjtv-fake-plex.service <<UNIT
# Fake Plex for acceptance tests; local/staging container only (scripts/dev/fake-plex.sh).
[Unit]
Description=anjtv fake Plex server (acceptance tests)
[Service]
User=anjtv
WorkingDirectory=/opt/anjtv/current
ExecStart=/usr/bin/python3 tests/acceptance/fixtures/fake_plex/server.py --seed tests/acceptance/fixtures/fake_plex/seed.json --token-file $TOKEN_FILE --port $PORT
Restart=on-failure
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable anjtv-fake-plex.service >/dev/null
systemctl restart anjtv-fake-plex.service
echo "==> fake Plex on 127.0.0.1:$PORT ($RELEASE)"
