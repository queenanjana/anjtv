# Local development on a MacBook Pro (LXC-like)

Production runs anjtv in a Debian LXC container beside Plex. macOS can't run LXC directly (LXC needs a Linux kernel), so the local setup is:

```
macOS ── Lima VM (Debian 13) ── Incus ── LXC container "anjtv" (Debian 13)
```

## Recommendation: Lima + Incus

- **Lima** (free, CNCF): lightweight Debian VM on Apple's Virtualization framework; native ARM speed on Apple Silicon.
- **Incus** (LXD's community fork; packaged in Debian 13): runs real LXC system containers inside that VM.
- Why this over the alternatives:
  - Same container type as production, so mounts, users, systemd units and networking behave the same.
  - Fully scriptable; a container can be thrown away and rebuilt in a minute.
  - **OrbStack** "machines" are simpler (one command, nice file sharing) but they're OrbStack's own containers, not LXC. Good fallback if Incus gets in the way.
  - **UTM** / plain VM: heavier, and not a container.
- Known difference: the Mac is ARM64, production is probably x86-64. anjtv is Python and the TV app is Kotlin, so this shouldn't matter; ffmpeg/mpv come from Debian packages on both.

## One-time setup

> Commands are a starting point; we'll confirm each one on the Mac during setup and update this page.

1. Install Lima and create the VM, sharing the repo folder (writable) and a media folder (read-only):
   ```bash
   brew install lima
   limactl start --name=anjtv-host --cpus=4 --memory=6 --disk=60 \
     --mount ~/Anjana/programming/github-repos/queenanjana/anjtv:w \
     --mount ~/anjtv-media \
     template://debian-13
   limactl shell anjtv-host
   ```
2. Inside the VM, install Incus and create the container:
   ```bash
   sudo apt update && sudo apt install -y incus
   sudo adduser "$USER" incus-admin && newgrp incus-admin
   incus admin init --minimal
   incus launch images:debian/13 anjtv
   ```
3. Give the container the code, media and a reachable API port:
   ```bash
   incus config device add anjtv src   disk source=$HOME/Anjana/programming/github-repos/queenanjana/anjtv path=/opt/anjtv shift=true
   incus config device add anjtv media disk source=$HOME/anjtv-media path=/media readonly=true shift=true
   incus config device add anjtv api   proxy listen=tcp:0.0.0.0:4242 connect=tcp:127.0.0.1:4242
   ```
   - Lima forwards VM ports to the Mac's `127.0.0.1` automatically. For a real Google TV on the LAN to reach it, add a Lima `portForwards` rule with `hostIP: 0.0.0.0` (`limactl edit anjtv-host`).
   - If `shift=true` isn't supported on the Lima mount, fall back to `raw.idmap` or clone the repo inside the container and use VS Code Remote-SSH.
4. Inside the container (`incus exec anjtv -- bash`): install Python, ffmpeg and anjtv the same way production does (the install script comes with the implementation).
5. Snapshot the clean container so you can reset it: `incus snapshot create anjtv clean`.

## Secrets

- All secrets (`ANJTV_PLEX_URL`, `ANJTV_PLEX_TOKEN`, `ANJTV_API_KEY`, `ANJTV_WEBHOOK_SECRET`) and deployment settings (`ANJTV_DB_PATH`, `ANJTV_MEDIA_DIRS`, `ANJTV_COMMERCIALS_DIR`, `ANJTV_PLEX_PATH_MAP`, `ANJTV_BIND_ADDRESSES`) go in `/etc/anjtv/anjtv.env` **inside the container**, never in the repo. `.env.example` in the repo lists them.
- Owner `root`, group `anjtv` (the service user), mode 640:
  ```bash
  sudo install -m 640 -o root -g anjtv /dev/null /etc/anjtv/anjtv.env
  ```
- Services load it with systemd `EnvironmentFile=`; the CLIs load it by default (`--env-file` / `--no-env-file` to override).
- Generate the API key and webhook secret with `python3 -c "import secrets; print(secrets.token_urlsafe(24))"`.
- Get the token from Plex (Settings → "View XML" URL `X-Plex-Token`, or Plex's support article "Finding an authentication token").

## Media during development

- Plex sync talks to the real Plex server over the LAN (outbound from the container works through the VM's NAT).
- Files: either
  - copy a small sample (a few episodes per channel, a few commercials) into `~/anjtv-media`, or
  - mount the NAS/media share on the Mac and pass that folder through instead.
- Set in `anjtv.env` (same names in dev and prod):
  ```
  ANJTV_MEDIA_DIRS=/media
  ANJTV_COMMERCIALS_DIR=/media/commercials
  ANJTV_PLEX_PATH_MAP=/data/media=/media
  ```
  `ANJTV_PLEX_PATH_MAP` translates Plex's file paths (as Plex's container sees them) into this container's paths.
- Database: `ANJTV_DB_PATH=/var/lib/anjtv/anjtv.db` (SQLite; FS42 tables plus `anjtv_*` tables).

## Tailnet (remote access)

- The anjtv container joins the existing tailnet as `tag:anjtv-server`; no router port forwarding.
- Incus/Proxmox containers need `/dev/net/tun` for Tailscale (Incus: `incus config device add anjtv tun unix-char path=/dev/net/tun`), or run `tailscaled --tun=userspace-networking`.
- HTTPS: `tailscale serve --bg --https=443 http://127.0.0.1:4242`.
- ACL (grants) sketch: allow `tag:anjtv-client` and invited friends' devices to `tag:anjtv-server:443` only.
- Clients:
  - Google TV: install the official Tailscale Android TV app, sign in by QR/code, tag it `tag:anjtv-client` in the admin console.
  - Linux box: `tailscale up --auth-key=<single-use tagged key> --advertise-tags=tag:anjtv-client`.
  - ESP32: not a playback client; no tailnet setup planned.

## Testing the Google TV app

- **Emulator:** Android Studio → Device Manager → a "Television" (Google TV) image. The emulator reaches the Mac at `10.0.2.2`, so the backend URL is `http://10.0.2.2:4242`.
- **Real Google TV:** enable Developer options + USB/Wi-Fi debugging, `adb connect <tv-ip>`, install the debug build. Backend URL is `http://<mac-lan-ip>:4242` (needs the `hostIP: 0.0.0.0` port forward above).
- Acceptance tests run against `ACCEPTANCE_BASE_URL` (default for local dev: `http://127.0.0.1:4242`) with `ACCEPTANCE_API_KEY`.

## Mapping to production

| Local (Mac) | Production |
|---|---|
| Lima VM | The Proxmox host |
| `incus launch images:debian/13 anjtv` | `pct create` Debian 13 LXC beside Plex, administered over SSH |
| `incus config device add … disk` | Proxmox mount point, read-only (`mp0: <host path>,mp=/mnt/media,ro=1`) |
| `incus config device add … proxy` | Container gets its own LAN IP; API on `:4242` |
