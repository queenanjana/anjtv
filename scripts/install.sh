#!/usr/bin/env bash
# Prepare a release inside the anjtv container (REQ-001, REQ-003, REQ-025). Run as root by
# scripts/deploy.sh with the release folder; deploy.sh then switches /opt/anjtv/current to it.
#
# Usage: scripts/install.sh /opt/anjtv/releases/<sha>
#
# Idempotent. Never overwrites /etc/anjtv/anjtv.env or anything in /var/lib/anjtv.
set -euo pipefail

RELEASE=${1:?usage: install.sh RELEASE_DIR}
RELEASE=$(cd "$RELEASE" && pwd)
ENV_FILE=/etc/anjtv/anjtv.env
STATE=/var/lib/anjtv
PACKAGES=(python3 python3-venv ffmpeg sqlite3 curl ca-certificates openssl)

say() { printf '==> %s\n' "$*"; }
[[ $EUID -eq 0 ]] || { echo "install.sh: run as root" >&2; exit 1; }

say "Debian packages"
missing=()
for p in "${PACKAGES[@]}"; do dpkg -s "$p" >/dev/null 2>&1 || missing+=("$p"); done
if ((${#missing[@]})); then
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${missing[@]}" >/dev/null
fi

say "anjtv user and folders"
id anjtv >/dev/null 2>&1 || useradd --system --home-dir "$STATE" --shell /usr/sbin/nologin anjtv
install -d -o root -g anjtv -m 750 /etc/anjtv
install -d -o anjtv -g anjtv -m 750 "$STATE" "$STATE/confs" "$STATE/runtime" "$STATE/catalog" "$STATE/backups"

if [[ ! -f $ENV_FILE ]]; then
  say "Creating $ENV_FILE (fill in the Plex settings, then deploy again)"
  token() { python3 -c 'import secrets; print(secrets.token_urlsafe(32))'; }
  sed -e "s|^ANJTV_API_KEY=$|ANJTV_API_KEY=$(token)|" \
      -e "s|^ANJTV_WEBHOOK_SECRET=$|ANJTV_WEBHOOK_SECRET=$(token)|" \
      -e "s|^ANJTV_DB_PATH=$|ANJTV_DB_PATH=$STATE/anjtv.db|" \
      -e "s|^ANJTV_MEDIA_DIRS=$|ANJTV_MEDIA_DIRS=/media|" \
      -e "s|^ANJTV_COMMERCIALS_DIR=$|ANJTV_COMMERCIALS_DIR=/media/commercials|" \
      -e "s|^ANJTV_LOCAL_TIMEZONE=$|ANJTV_LOCAL_TIMEZONE=UTC|" \
      "$RELEASE/.env.example" > "$ENV_FILE"
fi
chown root:anjtv "$ENV_FILE"
chmod 640 "$ENV_FILE"

say "FS42 runtime files"
for f in static.mp4 standby.png brb.png off_air_pattern.mp4 signoff.mp4; do
  [[ -f $STATE/runtime/$f ]] || install -o anjtv -g anjtv -m 644 "$RELEASE/docs/$f" "$STATE/runtime/$f"
done
# Fills what's left of a slot after the last commercial that fits (anjtv/channels/stations.py).
if [[ ! -f $STATE/runtime/static_long.mp4 ]]; then
  # -nostdin: deploy.sh pipes these steps through stdin, which ffmpeg would otherwise read.
  runuser -u anjtv -- ffmpeg -nostdin -v error -stream_loop 11 -i "$STATE/runtime/static.mp4" -t 120 \
    -vf scale=360:-2 -c:v libx264 -preset veryfast -crf 38 -c:a aac -b:a 48k "$STATE/runtime/static_long.mp4"
fi
# Breaks show a "commercial placeholder" card until commercials are set up (REQ-011). It is
# replaced when the release's copy changes (SPEC-004: as long as static.mp4, so a refreshed break
# never runs past the end of its file), and the 2-minute version is made again from it.
if ! cmp -s "$RELEASE/docs/commercial_placeholder.mp4" "$STATE/runtime/commercial_placeholder.mp4"; then
  install -o anjtv -g anjtv -m 644 "$RELEASE/docs/commercial_placeholder.mp4" "$STATE/runtime/commercial_placeholder.mp4"
  rm -f "$STATE/runtime/commercial_placeholder_long.mp4"
fi
if [[ ! -f $STATE/runtime/commercial_placeholder_long.mp4 ]]; then
  runuser -u anjtv -- ffmpeg -nostdin -v error -stream_loop 11 -i "$STATE/runtime/commercial_placeholder.mp4" \
    -t 120 -c:v libx264 -preset veryfast -crf 30 -c:a aac -b:a 48k "$STATE/runtime/commercial_placeholder_long.mp4"
fi

say "Release $RELEASE"
# FS42 uses confs/, runtime/ and catalog/ relative to its working folder; all live in $STATE.
ln -sfn "$STATE/confs" "$RELEASE/confs"
ln -sfn "$STATE/runtime" "$RELEASE/runtime"
ln -sfn "$STATE/catalog" "$RELEASE/catalog"
python3 -m venv "$RELEASE/.venv"
"$RELEASE/.venv/bin/pip" install -q --upgrade pip
"$RELEASE/.venv/bin/pip" install -q -e "$RELEASE"
chown -R root:root "$RELEASE"

say "Command wrappers in /usr/local/bin (run as anjtv from /opt/anjtv/current)"
for cli in "$RELEASE"/.venv/bin/anjtv-*; do
  name=$(basename "$cli")
  cat > "/usr/local/bin/$name" <<WRAP
#!/bin/sh
# Installed by anjtv scripts/install.sh
cd /opt/anjtv/current || exit 1
if [ "\$(id -u)" -eq 0 ]; then exec runuser -u anjtv -- .venv/bin/$name "\$@"; fi
exec .venv/bin/$name "\$@"
WRAP
  chmod 755 "/usr/local/bin/$name"
done

say "systemd units"
install -m 644 "$RELEASE"/deploy/systemd/* /etc/systemd/system/
systemctl daemon-reload
systemctl enable anjtv.service >/dev/null
for timer in "$RELEASE"/deploy/systemd/*.timer; do
  [[ -e $timer ]] && systemctl enable --now "$(basename "$timer")" >/dev/null
done
say "Release ready: $RELEASE"
