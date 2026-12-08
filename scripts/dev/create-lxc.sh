#!/usr/bin/env bash
# Create the local anjtv LXC on a Mac: Lima VM (Debian 13) -> Incus -> container "anjtv" (REQ-001).
# The container is also staging for now. Media is shared read-only; port 4242 is forwarded to the
# Mac on all addresses so a real Google TV can reach it. Ends with a "clean" snapshot.
#
# Usage: scripts/dev/create-lxc.sh [--media DIR]     (default media folder: ~/anjtv-media)
# Needs: brew install lima   (see docs/deployment.md)
set -euo pipefail

VM=anjtv-host
CT=anjtv
MEDIA="$HOME/anjtv-media"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --media) MEDIA="$2"; shift 2 ;;
    -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
    *) echo "create-lxc: unknown option $1" >&2; exit 2 ;;
  esac
done

say() { printf '\n==> %s\n' "$*"; }
in_vm() { limactl shell "$VM" "$@"; }

command -v limactl >/dev/null || { echo "create-lxc: limactl not found; run: brew install lima" >&2; exit 1; }
mkdir -p "$MEDIA"/{shows,movies,commercials}
chmod -R a+rX "$MEDIA"   # virtiofs can't ID-map, so the container reads media as "other"

if grep -qx "$VM" <<< "$(limactl list -q)"; then
  say "Lima VM $VM exists; starting it"
  limactl start "$VM" >/dev/null 2>&1 || true
else
  say "Creating Lima VM $VM (Debian 13, media shared read-only)"
  limactl start --name="$VM" --cpus=4 --memory=6 --disk=60 \
    --mount "$MEDIA" \
    --set '.portForwards += [{"guestPort": 4242, "hostIP": "0.0.0.0"}]' \
    --tty=false template:debian-13
fi

say "Installing Incus in the VM"
in_vm sudo apt-get update -qq
in_vm sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq incus >/dev/null
in_vm sudo incus admin init --minimal 2>/dev/null || true   # already initialized on re-runs

if in_vm sudo incus info "$CT" >/dev/null 2>&1; then
  say "Container $CT already exists; leaving it as it is"
else
  say "Launching container $CT (Debian 13)"
  in_vm sudo incus launch images:debian/13 "$CT"
  in_vm sudo incus config device add "$CT" media disk source="$MEDIA" path=/media readonly=true
  in_vm sudo incus config device add "$CT" api proxy listen=tcp:0.0.0.0:4242 connect=tcp:127.0.0.1:4242
  in_vm sudo incus config device add "$CT" mtls proxy listen=tcp:0.0.0.0:4443 connect=tcp:127.0.0.1:4443
  say "Waiting for the container's network"
  for _ in $(seq 1 30); do
    in_vm sudo incus exec "$CT" -- getent hosts deb.debian.org >/dev/null 2>&1 && break
    sleep 2
  done
  in_vm sudo incus snapshot create "$CT" clean
fi

say "Done. Next: scripts/deploy.sh local"
