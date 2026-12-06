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
  `anjtv-fake-plex.service` (local container only).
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
- Every phase: deploy its branch locally and get a green run before opening the phase PR.

## Production (Proxmox LXC)
1. Once, as root on the Proxmox host: `scripts/proxmox/create-lxc.sh --id <ID> --media <host media folder>`.
   It creates an unprivileged Debian 13 container with the media folders mounted read-only at
   `/mnt/media`, `/mnt/media1` and so on, with SSH. Media must be readable by "other". Add your SSH key
   to the container's `root`.
2. First deploy: `ANJTV_PROD_SSH=root@<container address> scripts/deploy.sh prod <tag>`. Then set
   `ANJTV_MEDIA_DIRS` (e.g. `/mnt/media`) and `ANJTV_COMMERCIALS_DIR` in `/etc/anjtv/anjtv.env` and deploy again.
3. Release: tag the phase's merge commit on `main` (`v0.1.0` for PHASE-01, and so on), then
   `scripts/deploy.sh prod v0.1.0`.

## Self-built boxes: client certificates (optional mTLS)
- A Linux box can be made to need a client certificate as well as its device token (REQ-024). Set in
  `/etc/anjtv/anjtv.env`, then deploy again (or restart `anjtv`):
  `ANJTV_CLIENT_CA_FILE=/var/lib/anjtv/pki/ca.crt` and `ANJTV_MTLS_ADDRESS=<tailnet IP>:4443`.
  The CA, its key and the listener's certificate are created in `/var/lib/anjtv/pki/` on first use.
- Issue: `anjtv-device-cert issue <device_name>` writes `<device_name>.crt`, `.key` and `ca.crt` to
  `/var/lib/anjtv/pki/issued/<device_name>/` (or `--out DIR`). Copy them to the box (key mode 600) and
  delete the copies left on the server. The box calls `https://<tailnet IP>:4443/v1/...` with
  `--cert`, `--key`, `--cacert ca.crt` and its `Authorization: Bearer` device token.
- Revoke: `anjtv-device-cert revoke <device_name>`. The listener refuses that certificate from the
  next connection; no restart is needed.
- Local container: deploys turn it on at `https://127.0.0.1:4443` while those two settings are empty.
## Remote access over the tailnet
anjtv is never port-forwarded on the router (REQ-023). Away from home, tagged devices reach it over
your tailnet with HTTPS from `tailscale serve`.
1. Once, in the Tailscale admin console: turn on MagicDNS and HTTPS certificates (DNS page), merge
   [deploy/tailscale/policy.hujson](../deploy/tailscale/policy.hujson) into your access rules
   (replace `friend1@example.com` with your friends' logins; read its comments first, since it
   replaces the default allow-all rule), and create a one-off, pre-approved auth key tagged
   `tag:anjtv-server` (Settings > Keys).
2. Join the container: `scripts/tailnet.sh local` (or `ANJTV_PROD_SSH=root@<host> scripts/tailnet.sh prod`).
   It asks for the key (or reads `TS_AUTHKEY`), installs Tailscale, joins as `anjtv-local` (prod:
   `anjtv`), and serves `https://<name>.<tailnet>.ts.net` to the backend on `127.0.0.1:4242`. Keep
   `127.0.0.1` in `ANJTV_BIND_ADDRESSES`; the tailnet address doesn't need to be listed. The key isn't stored.
   Production containers made with `scripts/proxmox/create-lxc.sh` already have `/dev/net/tun`.
3. Each viewing device: install Tailscale (the Android TV app on a Google TV, `tailscale up
   --auth-key=<one-off key> --advertise-tags=tag:anjtv-client` on a Linux box), then tag it
   `tag:anjtv-client` in the admin console. In the anjtv app's Setup screen enter
   `https://<name>.<tailnet>.ts.net` and pair it as usual. Friends' own devices only need their login
   listed in the policy.
4. Your own untagged devices (laptop, phone) can't reach anjtv over the tailnet with these rules; use
   it on the LAN, or add your login to the policy's `src` (the untagged-peer acceptance test then has
   to run from another untagged device).
- Acceptance tests: the tailnet tests read the name with `tailscale status`. The untagged-peer test
  runs only where you add `ACCEPTANCE_UNTAGGED_RUNNER=1` to `~/.config/anjtv/acceptance-local.env`,
  meaning the Mac running the tests is on the tailnet, untagged and not listed in the policy.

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
