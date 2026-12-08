# Development environment (anjtv)

anjtv-specific details for the dev-standards `local` workflow. The generic rules in dev-standards point here through `.dev-standards.yml` and `scripts/test/staging-up.sh`. Mac setup itself is in [dev/local-dev-mac.md](dev/local-dev-mac.md); deploys in [deployment.md](deployment.md).

## Staging
- Staging is the local Incus (LXC) container `anjtv` in the Lima VM `anjtv-host` on the developer's Mac. Incus runs with `sudo` inside Lima (`limactl shell anjtv-host sudo incus …`). Create it with `scripts/dev/create-lxc.sh`.
- Override the names with `ANJTV_LIMA_VM` and `ANJTV_STAGING_CONTAINER` in `~/.config/anjtv/acceptance-local.env` (outside the repo) or the environment. `scripts/deploy.sh` currently uses the defaults only, so parallel phases share this one container until it takes the names too.
- `scripts/test/staging-up.sh [--tv]`:
  1. Starts the Lima VM and the staging container if they are stopped.
  2. With `--tv` (TV phases), starts the Android TV emulator if none is running. Parallel phases share one emulator.
  3. Redeploys the current commit with `scripts/deploy.sh staging HEAD` (committed code only).
  4. Exits non-zero, with the output, if any step fails, and writes `services:` / `deploy:` to `tests/test-runs/.staging` for the run reports.

## Devices
- Acceptance tests for TV phases run on the Android emulator AVD `Television_1080p` (a Google TV image; `emulator -list-avds`). Set `ACCEPTANCE_ANDROID_AVD=Television_1080p` and `ACCEPTANCE_ANDROID_SERIAL=emulator-5554` in `~/.config/anjtv/acceptance-local.env`.
- The emulator reaches the Mac's backend at `http://10.0.2.2:4242`.

## Production
- Multi-tenant: integration tests may run in production only in the tenant named by `integration_production: tenant:<id>` in `.dev-standards.yml`, set by Anjana only.
- Production deploys (later) use Ansible, from `release` tags only.
