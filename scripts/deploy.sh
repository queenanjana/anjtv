#!/usr/bin/env bash
# Deploy a git ref to an anjtv container, or roll back (REQ-001, REQ-025).
#
#   scripts/deploy.sh local|staging [GIT_REF]     local Lima/Incus container (staging = local for now)
#   scripts/deploy.sh prod GIT_REF [--build]      production LXC over SSH; set ANJTV_PROD_SSH=root@<host>
#   scripts/deploy.sh <target> --rollback         back to the previous release and its database backup
#
# Ships `git archive GIT_REF` (default HEAD) to /opt/anjtv/releases/<sha>, backs up the database,
# runs scripts/install.sh, switches /opt/anjtv/current, rebuilds channels and restarts the service.
# Production skips the rebuild and Plex sync unless --build is given, so a deploy takes about a
# minute: the daily schedule timer and the admin console's Rebuild keep the channels current.
set -euo pipefail

TARGET=${1:-}; REF=${2:-HEAD}; BUILD=0
[[ ${3:-} == --build ]] && BUILD=1
case "$TARGET" in
  staging) TARGET=local; REMOTE=(limactl shell anjtv-host sudo incus exec anjtv --) ;;
  local) REMOTE=(limactl shell anjtv-host sudo incus exec anjtv --) ;;
  prod) [[ $REF == --build ]] && { sed -n '2,11p' "$0" >&2; exit 2; }
    REMOTE=(ssh -o BatchMode=yes "${ANJTV_PROD_SSH:?set ANJTV_PROD_SSH=root@<container host>}") ;;
  *) sed -n '2,11p' "$0" >&2; exit 2 ;;
esac
remote() { "${REMOTE[@]}" "$@"; }

if [[ $REF == --rollback ]]; then
  remote bash -s <<'ROLLBACK'
set -euo pipefail
cd /opt/anjtv
[[ -f previous ]] || { echo "deploy: no previous release to roll back to" >&2; exit 1; }
prev=$(cat previous); backup=$(cat current/.deploy-db-backup 2>/dev/null || true)
systemctl stop anjtv.service
if [[ -n $backup && -f $backup ]]; then
  install -o anjtv -g anjtv -m 640 "$backup" /var/lib/anjtv/anjtv.db
  echo "deploy: restored database from $backup"
fi
ln -sfn "$prev" current && rm -f previous
systemctl start anjtv.service
echo "deploy: rolled back to $prev"
ROLLBACK
  exit 0
fi

SHA=$(git rev-parse --short=12 "$REF^{commit}")
if [[ $TARGET == local ]]; then
  # Forward the mTLS listener (REQ-024) from the container; Lima forwards it on to the Mac's 127.0.0.1.
  limactl shell anjtv-host sudo incus config device get anjtv mtls listen >/dev/null 2>&1 ||
    limactl shell anjtv-host sudo incus config device add anjtv mtls proxy \
      listen=tcp:0.0.0.0:4443 connect=tcp:127.0.0.1:4443 >/dev/null
fi
RELEASE=/opt/anjtv/releases/$SHA
echo "==> Deploying $REF ($SHA) to $TARGET"
remote mkdir -p "$RELEASE"
git archive --format=tar "$SHA" | remote tar -x -C "$RELEASE"

[[ $TARGET == local ]] && BUILD=1  # staging tests need freshly built channels
remote bash -s -- "$RELEASE" "$SHA" "$TARGET" "$BUILD" <<'DEPLOY'
set -euo pipefail
release=$1; sha=$2; target=$3; build=$4; db=/var/lib/anjtv/anjtv.db
stamp() { date -u +%Y%m%d%H%M%S%3N; }
bash "$release/scripts/install.sh" "$release"
backup=""
if [[ -f $db ]]; then
  backup=/var/lib/anjtv/backups/anjtv-$(stamp)-$sha.db
  runuser -u anjtv -- sqlite3 "$db" ".backup '$backup'"
  echo "==> Database backed up to $backup"
fi
echo "$backup" > "$release/.deploy-db-backup"
current=$(readlink -f /opt/anjtv/current 2>/dev/null || true)
if [[ -n $current && $current != "$release" ]]; then echo "$current" > /opt/anjtv/previous; fi
ln -sfn "$release" /opt/anjtv/current
if [[ $target == local ]]; then
  bash "$release/scripts/dev/fake-plex.sh" "$release"
  bash "$release/scripts/dev/fake-smtp.sh" "$release"
  bash "$release/scripts/dev/local-mtls.sh"
fi
if [[ $build == 1 ]]; then
  echo "==> Building channels"
  anjtv-build || echo "deploy: anjtv-build failed; see above (the backend still starts)" >&2
else
  echo "==> Skipping the channel rebuild (pass --build, or use Rebuild in the admin console)"
fi
if [[ $build == 1 ]] && grep -q '^ANJTV_PLEX_URL=.' /etc/anjtv/anjtv.env; then
  echo "==> Syncing from Plex"
  anjtv-sync || echo "deploy: anjtv-sync failed; see above (the backend still starts)" >&2
fi
systemctl restart anjtv.service
for _ in $(seq 1 60); do
  if curl -fsS -o /dev/null http://127.0.0.1:4242/login; then echo "==> anjtv is up ($sha)"; exit 0; fi
  sleep 1
done
echo "deploy: backend did not answer on :4242 within 60 s; check: journalctl -u anjtv" >&2
exit 1
DEPLOY
