#!/usr/bin/env bash
# Create the production anjtv LXC on a Proxmox host (REQ-001). Run as root on the Proxmox host.
#
#   scripts/proxmox/create-lxc.sh --id 142 --media /tank/media [--media /tank/more ...]
#       [--storage local-lvm] [--bridge vmbr0] [--template local:vztmpl/debian-13-standard_13.1-1_amd64.tar.zst]
#
# Each --media folder is mounted read-only at /mnt/media, /mnt/media1, ... (set ANJTV_MEDIA_DIRS to
# match). The container is unprivileged; media must be readable by "other" (or map a group).
# Afterwards: add your SSH key to the container's root, then deploy from the Mac with
#   ANJTV_PROD_SSH=root@<container address> scripts/deploy.sh prod <tag>
# and join the tailnet with  ANJTV_PROD_SSH=... scripts/tailnet.sh prod
set -euo pipefail

ID=""; STORAGE=local-lvm; BRIDGE=vmbr0; TEMPLATE=""; MEDIA=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --id) ID=$2; shift 2 ;;
    --media) MEDIA+=("$2"); shift 2 ;;
    --storage) STORAGE=$2; shift 2 ;;
    --bridge) BRIDGE=$2; shift 2 ;;
    --template) TEMPLATE=$2; shift 2 ;;
    -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
    *) echo "create-lxc: unknown option $1" >&2; exit 2 ;;
  esac
done
[[ -n $ID && ${#MEDIA[@]} -gt 0 ]] || { sed -n '2,13p' "$0" >&2; exit 2; }
command -v pct >/dev/null || { echo "create-lxc: run this on the Proxmox host (pct not found)" >&2; exit 1; }

if [[ -z $TEMPLATE ]]; then
  pveam update >/dev/null
  name=$(pveam available --section system | awk '/debian-13-standard/ {print $2}' | sort | tail -1)
  [[ -n $name ]] || { echo "create-lxc: no Debian 13 template found; pass --template" >&2; exit 1; }
  pveam download local "$name" >/dev/null || true
  TEMPLATE="local:vztmpl/$name"
fi

pct create "$ID" "$TEMPLATE" --hostname anjtv --unprivileged 1 --features nesting=1 \
  --cores 2 --memory 2048 --swap 512 --rootfs "$STORAGE:16" \
  --net0 "name=eth0,bridge=$BRIDGE,ip=dhcp" --onboot 1 --start 0

for i in "${!MEDIA[@]}"; do
  target=/mnt/media; [[ $i -gt 0 ]] && target=/mnt/media$i
  pct set "$ID" "-mp$i" "${MEDIA[$i]},mp=$target,ro=1"
done

# Tailscale (REQ-023, scripts/tailnet.sh) needs the host's TUN device inside the container.
cat >> "/etc/pve/lxc/$ID.conf" <<'TUN'
lxc.cgroup2.devices.allow: c 10:200 rwm
lxc.mount.entry: /dev/net/tun dev/net/tun none bind,create=file
TUN

pct start "$ID"
pct exec "$ID" -- bash -c 'apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq openssh-server >/dev/null'
echo "Container $ID created. Address: $(pct exec "$ID" -- hostname -I)"
