#!/usr/bin/env bash
# Put an anjtv container on the tailnet and serve the backend over HTTPS (REQ-023). Run from the Mac.
#
#   scripts/tailnet.sh local|staging|prod [--hostname NAME]
#
# Needs a one-off, pre-approved Tailscale auth key tagged tag:anjtv-server (admin console >
# Settings > Keys). It is read from TS_AUTHKEY or prompted for, passed to the container on stdin and
# deleted after use; it is never written to the repo or the env file. Re-running is safe: an already
# joined container keeps its node and only the serve config is refreshed.
#
# Result: https://<hostname>.<tailnet>.ts.net (valid *.ts.net certificate) proxies to the backend on
# 127.0.0.1:4242, so keep 127.0.0.1 in ANJTV_BIND_ADDRESSES. Apply the access rules in
# deploy/tailscale/policy.hujson so only tag:anjtv-client devices and named friends get in.
set -euo pipefail

TARGET=${1:-}; shift || true
HOSTNAME_ARG=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --hostname) HOSTNAME_ARG=$2; shift 2 ;;
    *) sed -n '2,13p' "$0" >&2; exit 2 ;;
  esac
done
case "$TARGET" in
  local|staging) REMOTE=(limactl shell anjtv-host sudo incus exec anjtv --); NAME=${HOSTNAME_ARG:-anjtv-local} ;;
  prod) REMOTE=(ssh -o BatchMode=yes "${ANJTV_PROD_SSH:?set ANJTV_PROD_SSH=root@<container host>}"); NAME=${HOSTNAME_ARG:-anjtv} ;;
  *) sed -n '2,13p' "$0" >&2; exit 2 ;;
esac

if [[ $TARGET != prod ]]; then
  # The local container needs the VM's TUN device (Proxmox: scripts/proxmox/create-lxc.sh adds it).
  limactl shell anjtv-host sudo modprobe tun
  limactl shell anjtv-host sudo incus config device get anjtv tun path >/dev/null 2>&1 || {
    limactl shell anjtv-host sudo incus config device add anjtv tun unix-char \
      source=/dev/net/tun path=/dev/net/tun >/dev/null
  }
fi

KEY=${TS_AUTHKEY:-}
if ! "${REMOTE[@]}" sh -c 'command -v tailscale >/dev/null && tailscale status >/dev/null 2>&1'; then
  if [[ -z $KEY ]]; then
    read -r -s -p "Tailscale auth key (tag:anjtv-server): " KEY; echo
  fi
  [[ -n $KEY ]] || { echo "tailnet: no auth key given" >&2; exit 2; }
fi

# The key travels inside the script on stdin, never on a command line.
{ printf 'TS_KEY=%q\n' "$KEY"; cat <<'SETUP'
set -euo pipefail
name=$1
key_file=$(mktemp); chmod 600 "$key_file"; trap 'rm -f "$key_file"' EXIT
printf '%s\n' "$TS_KEY" > "$key_file"; unset TS_KEY
if ! command -v tailscale >/dev/null; then
  echo "==> Installing Tailscale"
  . /etc/os-release
  install -d -m 755 /usr/share/keyrings
  curl -fsSL "https://pkgs.tailscale.com/stable/debian/$VERSION_CODENAME.noarmor.gpg" \
    -o /usr/share/keyrings/tailscale-archive-keyring.gpg
  curl -fsSL "https://pkgs.tailscale.com/stable/debian/$VERSION_CODENAME.tailscale-keyring.list" \
    -o /etc/apt/sources.list.d/tailscale.list
  apt-get update -qq </dev/null
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq tailscale </dev/null >/dev/null
fi
systemctl enable --now tailscaled >/dev/null
if ! tailscale status >/dev/null 2>&1; then
  echo "==> Joining the tailnet as $name (tag:anjtv-server)"
  tailscale up --auth-key="file:$key_file" --advertise-tags=tag:anjtv-server --hostname="$name" </dev/null
fi
echo "==> HTTPS via tailscale serve -> http://127.0.0.1:4242"
tailscale serve --bg --https=443 http://127.0.0.1:4242 </dev/null >/dev/null
tailscale serve status
echo "==> Tailnet address: $(tailscale ip -4)  name: $(tailscale status --self --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')"
SETUP
} | "${REMOTE[@]}" bash -s -- "$NAME"
