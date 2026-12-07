# Remote access over the tailnet (SPEC-001-PHASE-08)

What PHASE-08 must do, what has to be set up in Tailscale first, and the access rules it proposes.
Plan: [SPEC-001-PHASE-08](plans/SPEC-001-plan.md). Requirement: REQ-023 criteria 2–3 in
[REQUIREMENTS.md](REQUIREMENTS.md).

Not needed while anjtv runs on the same LAN as Plex and the TVs: the backend already listens only on
`ANJTV_BIND_ADDRESSES` (REQ-023 criterion 1), and self-built boxes can use client certificates on the
LAN (PHASE-07, REQ-024).

## Requirements (REQ-023, criteria 2–3)
- WHEN deployed with Tailscale THE SYSTEM SHALL be tagged `tag:anjtv-server`, and documented access
  rules SHALL allow only `tag:anjtv-client` devices and named friends' devices to reach it, on its
  service port only.
- WHEN reached over the tailnet THE SYSTEM SHALL be served over HTTPS via `tailscale serve` (valid
  `*.ts.net` certificate).
- Never a router port forward. The auth key is never stored in the repo, the env file or the container.

## Prerequisites (Anjana, in the Tailscale admin console, before PHASE-08 starts)
1. **DNS page:** turn on MagicDNS and HTTPS certificates (needed for `https://<name>.<tailnet>.ts.net`).
2. **Access controls:** add the two tags to `tagOwners`, owned by tailnet admins:
   `"tag:anjtv-server": ["autogroup:admin"]`, `"tag:anjtv-client": ["autogroup:admin"]`.
3. **Settings > Keys:** create a **one-off, pre-approved** auth key tagged `tag:anjtv-server`. It's used
   once by `scripts/tailnet.sh` and then is worthless. The safest way is to run the script yourself in
   Terminal (it prompts for the key, so the key never leaves your Mac).
4. **Review the access rules below** before they're merged into the tailnet policy, since they replace
   the default allow-all rule.
5. **Viewing devices:** on each Google TV install the Tailscale Android TV app, sign in, and tag the
   device `tag:anjtv-client` in the admin console. A friend's own devices only need the friend's login
   in the rules.

## Proposed access rules (`deploy/tailscale/policy.hujson`, merged by Anjana into the tailnet policy)
```hujson
{
  "tagOwners": {
    "tag:anjtv-server": ["autogroup:admin"],
    "tag:anjtv-client": ["autogroup:admin"],
  },
  "grants": [
    // Replaces the default allow-all grant. Your own devices still reach each other; tagged devices
    // (anjtv's server and clients) aren't in autogroup:member, so this rule skips them.
    {"src": ["autogroup:member"], "dst": ["autogroup:member"], "ip": ["*"]},
    // Who may watch: tagged TVs and boxes, plus each invited friend by login.
    // 443 = tailscale serve (HTTPS); 4443 = the optional mTLS listener (PHASE-07).
    {"src": ["tag:anjtv-client", "friend1@example.com"], "dst": ["tag:anjtv-server"], "ip": ["tcp:443", "tcp:4443"]},
  ],
  "tests": [
    {"src": "tag:anjtv-client", "accept": ["tag:anjtv-server:443"], "deny": ["tag:anjtv-server:4242", "tag:anjtv-server:22"]},
  ],
}
```
- Effects to check before applying: tagged clients reach nothing but anjtv; your own untagged devices
  (laptop, phone) can't reach anjtv over the tailnet unless you add your login to `src` (use the LAN at
  home); any other tagged devices you already have lose the allow-all access and need their own grants.

## How it will work
- `scripts/tailnet.sh local|prod` (run from the Mac): installs Tailscale in the container, joins as
  `tag:anjtv-server` (`anjtv-local` locally, `anjtv` in production), and runs
  `tailscale serve --https=443` to the backend on `127.0.0.1:4242`. Keep `127.0.0.1` in
  `ANJTV_BIND_ADDRESSES`; the tailnet address isn't listed, so peers only see HTTPS on 443.
- Containers need `/dev/net/tun`: `scripts/proxmox/create-lxc.sh` adds it in production, and
  `tailnet.sh local` adds it to the local Incus container.
- Behind `tailscale serve`, every request comes from loopback, so the backend uses the forwarded
  tailnet address for a device's last-seen address and the pairing rate limit.
- TV app Setup screen: enter `https://<name>.<tailnet>.ts.net`, then pair as usual.
- The admin console sets its session cookie `Secure` when served over HTTPS (`X-Forwarded-Proto`).

## Acceptance tests (pending until PHASE-08)
- `access/test_network_exposure.py::test_req023_tailnet_https_and_tag`: the container's
  `tailscale status` shows `tag:anjtv-server`, and `tailscale serve status` shows HTTPS to port 4242.
- `access/test_network_exposure.py::test_req023_untagged_tailnet_peer_refused`: from an untagged
  tailnet device not listed in the rules (`ACCEPTANCE_UNTAGGED_RUNNER=1`, e.g. your Mac), connecting
  to the server's tailnet name on 443 fails. It passes only once the access rules are live.
