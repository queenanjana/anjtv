#!/usr/bin/env bash
# Run the fake SMTP server in the local/staging container for invite tests (REQ-033; SPEC-005).
# Called as root by scripts/deploy.sh local with the release folder. Never used for prod.
#
# Makes a throwaway CA and a localhost certificate, trusts the CA system-wide (so anjtv verifies
# the STARTTLS certificate as it would a real server's), and points the ANJTV_SMTP_* settings at
# the fake server only while they are empty, so real SMTP settings always win.
set -euo pipefail
RELEASE=${1:?usage: fake-smtp.sh RELEASE_DIR}
ENV_FILE=/etc/anjtv/anjtv.env
PKI=/etc/anjtv/fake-smtp
MAILBOX=/var/lib/anjtv-fake-smtp/mail
PORT=2525

mkdir -p "$PKI" "$MAILBOX"
if [[ ! -f $PKI/server.pem ]]; then
  openssl req -x509 -newkey rsa:2048 -nodes -days 3650 -subj "/CN=anjtv fake SMTP CA" \
    -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -keyout "$PKI/ca.key" -out "$PKI/ca.pem" 2>/dev/null
  openssl req -newkey rsa:2048 -nodes -subj "/CN=localhost" -keyout "$PKI/server.key" -out "$PKI/server.csr" 2>/dev/null
  printf 'subjectAltName=DNS:localhost,IP:127.0.0.1\n' > "$PKI/san.ext"
  openssl x509 -req -in "$PKI/server.csr" -CA "$PKI/ca.pem" -CAkey "$PKI/ca.key" -CAcreateserial \
    -days 3650 -extfile "$PKI/san.ext" -out "$PKI/server.pem" 2>/dev/null
  cp "$PKI/ca.pem" /usr/local/share/ca-certificates/anjtv-fake-smtp.crt
  update-ca-certificates >/dev/null
fi
chown -R anjtv:anjtv "$PKI" "$MAILBOX"; chmod 600 "$PKI"/*.key; chmod 755 "$MAILBOX"

set_if_empty() {  # NAME VALUE: fill an empty NAME= line, or add the line if it's missing
  if grep -q "^$1=$" "$ENV_FILE"; then sed -i "s|^$1=$|$1=$2|" "$ENV_FILE"
  elif ! grep -q "^$1=" "$ENV_FILE"; then echo "$1=$2" >> "$ENV_FILE"; fi
}
set_if_empty ANJTV_SMTP_HOST localhost
set_if_empty ANJTV_SMTP_PORT "$PORT"
set_if_empty ANJTV_SMTP_FROM "anjtv-staging@example.com"
set_if_empty ANJTV_INVITE_LOCKOUT_MINUTES 1  # tests wait out a lockout in a minute, not 15
set_if_empty ANJTV_CODE_REQUEST_WINDOW_MINUTES 1  # code-request limits reset in a minute, not an hour
set_if_empty ANJTV_ADMIN_EMAIL "anjtv-admin@example.com"  # staging admin user (REQ-035)

cat > /etc/systemd/system/anjtv-fake-smtp.service <<UNIT
# Fake SMTP for acceptance tests; local/staging container only (scripts/dev/fake-smtp.sh).
[Unit]
Description=anjtv fake SMTP server (acceptance tests)
[Service]
User=anjtv
WorkingDirectory=/opt/anjtv/current
ExecStart=/usr/bin/python3 tests/acceptance/fixtures/fake_smtp/server.py --port $PORT --mailbox $MAILBOX --cert $PKI/server.pem --key $PKI/server.key
Restart=on-failure
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable anjtv-fake-smtp.service >/dev/null
systemctl restart anjtv-fake-smtp.service
echo "==> fake SMTP on localhost:$PORT, mail in $MAILBOX ($RELEASE)"
