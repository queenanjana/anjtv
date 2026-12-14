# Deploying anjtv

How to create the containers, deploy, test, upgrade, back up and roll back. This is the single place
for these steps; [local-dev-mac.md](dev/local-dev-mac.md) explains the Mac setup choices, and
[REQUIREMENTS.md](REQUIREMENTS.md) says what the deployed service must do.

## Layout in a container
- Code: `/opt/anjtv/releases/<sha>/`, with `/opt/anjtv/current` pointing at the live release.
- Settings and secrets: `/etc/anjtv/anjtv.env` (`root:anjtv`, mode 640; variables in `.env.example`).
- Data: `/var/lib/anjtv/` holds `anjtv.db`, `confs/`, `runtime/`, `catalog/` and `backups/`.
- Services: `anjtv.service` (backend on port 4242) and `anjtv-schedule.timer` (daily at 04:00 UTC,
  keeps schedules 7 days ahead), `anjtv-sync.timer` (Plex sync nightly at 03:30 UTC) and
  `anjtv-fake-plex.service` and `anjtv-fake-smtp.service` (local container only).
- Plex webhook (Plex Pass): in Plex Web > Settings > Webhooks add
  `http://<anjtv address>:4242/v1/plex/webhooks?key=<ANJTV_WEBHOOK_SECRET>`. New items reach the channels
  within about 2 minutes plus the sync time; the nightly sync catches anything missed.
- Commands: `anjtv-build`, `anjtv-sync`, `anjtv-migrate` and `anjtv-server` are in `/usr/local/bin` and run as the `anjtv` user.

## Local container on the Mac (also staging, for now)
1. Once: `brew install lima uv`, then put a few sample files in `~/anjtv-media`. Each channel's
   `folders` in [config/anjtv.example.toml](../config/anjtv.example.toml) is under `/media`, which is
   `~/anjtv-media` in the container. For example, use `~/anjtv-media/shows/sitcoms/` for channel 2.
2. Once: `scripts/dev/create-lxc.sh` (or `--media DIR` for another folder). It creates the Lima VM
   `anjtv-host`, the Incus container `anjtv` and a `clean` snapshot.
3. Deploy: `scripts/deploy.sh local [GIT_REF]` (default `HEAD`; a branch, tag or commit). The first
   deploy creates `/etc/anjtv/anjtv.env` with a generated API key and webhook secret. Local deploys also run a
   fake Plex server for the acceptance tests (`anjtv-fake-plex.service`, `scripts/dev/fake-plex.sh`) and point
   `ANJTV_PLEX_URL`, `ANJTV_PLEX_TOKEN` and `ANJTV_PLEX_PATH_MAP` at it while they are empty; put your real Plex
   values there instead and they win. To edit the file:
   `limactl shell anjtv-host sudo incus exec anjtv -- nano /etc/anjtv/anjtv.env`, then deploy again.
   They also run a fake SMTP server for the invite tests (`anjtv-fake-smtp.service`,
   `scripts/dev/fake-smtp.sh`): it trusts its own throwaway CA, points the `ANJTV_SMTP_*` settings at
   `localhost:2525` while they are empty, sets `ANJTV_INVITE_LOCKOUT_MINUTES=1`,
   `ANJTV_CODE_REQUEST_WINDOW_MINUTES=1` and `ANJTV_ADMIN_EMAIL=anjtv-admin@example.com` (when empty), and saves each email in
   `/var/lib/anjtv-fake-smtp/mail/` (recipients at `@smtp-reject.example` are refused).
4. Open `http://127.0.0.1:4242` and log in with `ANJTV_API_KEY` from the env file:
   `limactl shell anjtv-host sudo incus exec anjtv -- grep ANJTV_API_KEY /etc/anjtv/anjtv.env`.
5. Reset: `limactl shell anjtv-host sudo incus snapshot restore anjtv clean`. Stop: `limactl stop anjtv-host`.
   Remove everything: `limactl delete anjtv-host`.

## Acceptance tests
- Once, create `~/.config/anjtv/acceptance-local.env` (`chmod 600`; it's outside the repo, so it's
  never committed):
  ```
  ACCEPTANCE_BASE_URL=http://127.0.0.1:4242
  ACCEPTANCE_CLI="limactl shell anjtv-host sudo incus exec anjtv -- runuser -u anjtv --"
  ACCEPTANCE_CONFIG_DIR=/var/tmp/anjtv-acceptance
  ACCEPTANCE_MEDIA_DIR=/var/tmp/anjtv-acceptance/media
  # ACCEPTANCE_DOLBY_DIR=          # optional: where the Dolby and language test clips go (REQ-030, REQ-040); inside
  #                               # ANJTV_MEDIA_DIRS. Default: ACCEPTANCE_MEDIA_DIR
  ACCEPTANCE_ADMIN_KEY=            # ANJTV_API_KEY from the container's env file
  ACCEPTANCE_WEBHOOK_SECRET=       # ANJTV_WEBHOOK_SECRET from the container's env file
  ```
- The schedule tests need channel 2 on air with episode-length videos (20–29 minutes, so one fills a
  30-minute slot) in `~/anjtv-media/shows/sitcoms/` (step 1 above), then deploy again. Shorter clips are
  packed several to a slot, so some start between slot boundaries.
- The Plex tests use the fake Plex server (see step 3 above). The script adds staging test channels 90–92
  ([staging-channels.toml](../tests/acceptance/fixtures/staging-channels.toml)) to the line-up when they're missing.
- Run: `make acceptance TARGET=local` (`TARGET=staging` is the same container for now). Pass pytest
  options through the script, e.g. `scripts/dev/acceptance.sh local -k REQ-002`.
- Run by hand when wanted; no step requires a green run first (see Production, step 4).

## Production (Proxmox LXC)
1. Once, as root on the Proxmox host: `scripts/proxmox/create-lxc.sh --id <ID> --media <host media folder>`.
   It creates an unprivileged Debian 13 container with the media folders mounted read-only at
   `/mnt/media`, `/mnt/media1` and so on, with SSH. Media must be readable by "other". Add your SSH key
   to the container's `root`.
2. First deploy: `ANJTV_PROD_SSH=root@<container address> scripts/deploy.sh prod <tag>`. Then set
   `ANJTV_MEDIA_DIRS` (e.g. `/mnt/media`) and `ANJTV_COMMERCIALS_DIR` in `/etc/anjtv/anjtv.env` and deploy again.
3. Release: tag the commit on `main` (`release-YYYY-MM-DD.N`), then
   `ANJTV_PROD_SSH=anjtv scripts/deploy.sh prod <tag>`. Production deploys run no tests and skip the
   channel rebuild and Plex sync, so they take under a minute; the daily schedule timer, the nightly
   sync and the admin console's Rebuild keep the channels current. Add `--build` to rebuild during
   the deploy (about 15 minutes for ~1,800 episodes on a 2-core container).
4. Tests: new work still adds unit, integration and acceptance tests, but nothing runs them
   automatically: not commits, pushes, PRs, merges, CI or deploys. Anjana runs them by hand
   (`scripts/test/*.sh`, or the `tests` and `tv-app` workflows' Run workflow button on GitHub).

## Invites by email
- The console's Invites page emails someone a 6-character code that signs in one TV (REQ-033, REQ-034).
  Set these in `/etc/anjtv/anjtv.env`, then restart `anjtv` (`systemctl restart anjtv`):
  ```
  ANJTV_SMTP_HOST=smtp.gmail.com
  ANJTV_SMTP_PORT=587                  # 587 STARTTLS (default) or 465 TLS; no plain SMTP
  ANJTV_SMTP_USERNAME=you@gmail.com
  ANJTV_SMTP_PASSWORD=                 # for Gmail, an app password (Google Account > Security > App passwords)
  ANJTV_SMTP_FROM=anjtv <you@gmail.com>
  ```
- Until they are set, Send answers "Invite email not sent" and keeps the invite as "Email failed";
  press Resend once they are in place.
- `ANJTV_INVITE_LOCKOUT_MINUTES` (default 15) is how long an address is locked out after 5 wrong codes.
- `ANJTV_CODE_REQUEST_WINDOW_MINUTES` (default 60) is the window for the new-code limits (3 codes per
  email, 10 requests per address); leave it unset outside staging.
- `ANJTV_CUE_SCAN_MAX_MINUTES` (default 240) caps each background cue-point scan (REQ-038); a budget
  saved on the console's Sync page wins over it. Every sync starts one for new or changed files,
  scheduled episodes first; the first pass over the whole library takes several weeks. Run `anjtv-cue-scan --all-changed` by hand to scan more at once.
- Set `ANJTV_ADMIN_EMAIL=<your own address>` before deploying users (REQ-035): at start-up anjtv
  registers it as a user (user #1 on a new database) and gives it every TV that has no user yet,
  such as TVs paired before users existed. A pairing approved without picking a user goes to it too.
- Everyone invited becomes a user. A TV signs in with the email and its code; someone registered can
  type just their email and choose "Send me a new code" (3 codes an hour per email). The console's
  Users page lists users; the Devices page shows each TV's user, 50 a page, with "Search by user".

## Self-built boxes: client certificates (optional mTLS)
- A Linux box can be made to need a client certificate as well as its device token (REQ-024). Set in
  `/etc/anjtv/anjtv.env`, then deploy again (or restart `anjtv`):
  `ANJTV_CLIENT_CA_FILE=/var/lib/anjtv/pki/ca.crt` and `ANJTV_MTLS_ADDRESS=<LAN IP>:4443`.
  The CA, its key and the listener's certificate are created in `/var/lib/anjtv/pki/` on first use.
- Issue: `anjtv-device-cert issue <device_name>` writes `<device_name>.crt`, `.key` and `ca.crt` to
  `/var/lib/anjtv/pki/issued/<device_name>/` (or `--out DIR`). Copy them to the box (key mode 600) and
  delete the copies left on the server. The box calls `https://<LAN IP>:4443/v1/...` with
  `--cert`, `--key`, `--cacert ca.crt` and its `Authorization: Bearer` device token.
- Revoke: `anjtv-device-cert revoke <device_name>`. The listener refuses that certificate from the
  next connection; no restart is needed.
- Local container: deploys turn it on at `https://127.0.0.1:4443` while those two settings are empty.

## Commercials
- Put videos in subfolders of `ANJTV_COMMERCIALS_DIR` (one subfolder per type, e.g. `80s/`, `toys/`,
  `christmas/`). Which types each channel uses is set per channel; see the comments at the top of
  `config/anjtv.example.toml`.
- New or removed files take effect at the next build (daily, or `anjtv-build` now).
- Check the mix: `anjtv-build --report` lists files per type, and per channel the commercial plays by
  type and any dead air over the next 7 days.

## Upgrade, backup and rollback
- Every deploy backs up `anjtv.db` with SQLite's `.backup` to
  `/var/lib/anjtv/backups/anjtv-<17-digit UTC time>-<sha>.db` before switching releases, then runs
  `anjtv-build` and restarts. The database schema is migrated when the backend starts.
- Rollback: `scripts/deploy.sh <target> --rollback`. It switches back to the previous release and restores
  the backup taken before the current one, so changes made since that deploy are lost.
- Logs: `journalctl -u anjtv -u anjtv-schedule` inside the container.
