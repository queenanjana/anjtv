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

## Setup and deployment

- Steps for the container, deploying, acceptance tests, backups and rollback: [deployment.md](../deployment.md).
- What the deployed service must do (secrets and the env file, media locations, database, network exposure): [REQUIREMENTS.md](../REQUIREMENTS.md), REQ-003 and REQ-023 to REQ-026. The variables are listed in `.env.example`.

## Mac-specific notes

- **Sample media:** keep a small sample in `~/anjtv-media` (a few episodes per channel, a few commercials), or mount the NAS share on the Mac and pass that folder through instead. Plex sync reaches the real Plex server over the LAN through the VM's NAT.
- **Secret values:** generate the API key and webhook secret with `python3 -c "import secrets; print(secrets.token_urlsafe(24))"`. For the Plex token, see Plex's support article "Finding an authentication token".
- **Lima file sharing:** shared folders use virtiofs, which doesn't support Incus ID-mapped mounts (`shift=true`). Media is mounted read-only without it, so files must be world-readable.

## Testing the Google TV app

- **Emulator:** Android Studio → Device Manager → a "Television" (Google TV) image. The emulator reaches the Mac at `10.0.2.2`, so the backend URL is `http://10.0.2.2:4242`.
- **Real Google TV:** enable Developer options and network debugging, run `adb connect <tv-ip>`, and install the debug build. The backend URL is `http://<mac-lan-ip>:4242`, which works because the VM forwards port 4242 on all of the Mac's addresses.
- **Acceptance tests (`tests/acceptance/tv_app`):** install the debug APK (`cd tv-app && ./gradlew installDebug`, or the `anjtv-tv-debug-apk` artifact from the `tv-app` CI job with `adb install -r`), then add to `~/.config/anjtv/acceptance-local.env`:
  - `ACCEPTANCE_ANDROID_SERIAL=emulator-5554` (from `adb devices`)
  - `ACCEPTANCE_TV_BACKEND_URL=http://10.0.2.2:4242` (emulator) or `http://<mac-lan-ip>:4242` (real TV)
  - The driver (`tests/acceptance/tv_app/driver.py`) sends key presses with `adb shell input` and reads the debug build's state from `adb shell dumpsys activity`; it pairs the TV itself when the app shows Setup. The No Signal test stops and starts `anjtv.service`, which needs root: set `ACCEPTANCE_SERVICE_CLI` to the `ACCEPTANCE_CLI` prefix without its `runuser -u anjtv --` part (it defaults to `ACCEPTANCE_CLI`).
