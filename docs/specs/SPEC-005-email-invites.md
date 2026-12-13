# SPEC-005: Invite people to anjtv by email

- Status: Approved
- Author: Claude (for Anjana)
- Created: 2026-12-13T14:30:00.000Z
- PR: #104
- Approved by: 223433117+queenanjana@users.noreply.github.com (chat)
- Approved at: 2026-12-13T14:34:59.000Z (Anjana in the project thread: "Write the spec and auto approve and merge it"; she had reviewed the design and asked for 24-hour expiry)
- Requirements: adds REQ-033, REQ-034 · changes REQ-003, REQ-004, REQ-016 · retires none
- Interfaces: `POST /v1/invites` · `GET /v1/invites` · `POST /v1/invites/{invite_id}/resends` · `DELETE /v1/invites/{invite_id}` · `POST /v1/invite-redemptions` · `GET /v1/devices` · `DELETE /v1/devices/{device_id}` · `screen:AdminInvites` · `screen:DevicesAdmin` · `screen:Setup` · `table:anjtv_invites` · `table:anjtv_devices` · `file:/etc/anjtv/anjtv.env` · `file:.env.example` · `file:tv-app/gradle.properties`
- Supersedes: none

## Problem / Goal
- Today a TV joins anjtv only by pairing: the TV shows a code and the admin approves it in the console (REQ-021). That needs the admin there at the moment someone sets up a TV.
- Anjana wants to invite people by email: the console sends an invite, the person types the emailed code into the TV app, and the TV is signed in. A code works once; using it is recorded.
- The app should also know the production server address on its own (`http://192.168.4.71:4242` for now), kept as one build setting so it is easy to change later.

## Scope
- In: invites from the console and API; invite email over SMTP; one-time codes with expiry, lockout and an audit record; redeeming a code in the TV app; resend and cancel; the device list naming the invite; a build-time default server address in the TV app.
- Out: a phone app; hosting or linking the APK (open question 2); HTTPS or tailnet access for invitees outside the LAN (REQ-023, PHASE-08); user accounts, roles or per-person channel limits; inviting by text message.

## Requirements & Acceptance Criteria
Full text in `docs/REQUIREMENTS.md`; summary:

### REQ-033: Email invites (new)
- WHEN the admin invites an email address THE SYSTEM SHALL email a 6-character code valid for 24 hours and return the invite without the code.
- WHEN the address is malformed (422) or already has a pending invite (409) THE SYSTEM SHALL refuse.
- WHEN sending THE SYSTEM SHALL use SMTP over verified TLS; WHEN SMTP is missing or fails THE SYSTEM SHALL answer 502 and keep the invite as `send_failed`.
- WHEN the admin lists invites THE SYSTEM SHALL show status, times and, once redeemed, when, from where and which device.
- WHEN the admin resends THE SYSTEM SHALL email a new code and kill the old one; WHEN the admin cancels THE SYSTEM SHALL kill the code and keep the record; a redeemed invite can't be resent or cancelled (409).
- WHEN storing codes THE SYSTEM SHALL keep only hashes.

### REQ-034: Invite redemption (new)
- WHEN a client sends a pending code THE SYSTEM SHALL create a device, return its token once, and record the redemption (time, address, device).
- WHEN a code is unknown, expired, cancelled, replaced or used THE SYSTEM SHALL refuse it with one identical 400; a used code never works again.
- WHEN an address fails 5 times in 15 minutes THE SYSTEM SHALL lock it out (429, `Retry-After`) for 15 minutes; 30 failures across all addresses lock out everyone for 15 minutes.
- WHEN listing devices THE SYSTEM SHALL show the invite's email; revoking the device doesn't revive the code.

### REQ-003 (changed): `ANJTV_SMTP_PASSWORD` joins the secrets; the other SMTP settings live in the same env file.
### REQ-004 (changed): `/v1/invites/…` needs the admin key; `POST /v1/invite-redemptions` needs no token and is rate limited, like pairing.
### REQ-016 (changed): Setup fills in the build-time default server address; the TV accepts an invite code as well as showing a pairing code; a refused code is explained.

## Design
- **Feedback on the proposed flow, built in here:**
  - 6 characters instead of 4: with the 32-character alphabet already used for pairing codes, 4 characters is about 1 million combinations and 6 is about 1 billion. Still easy to type with a remote.
  - Expiry (24 h) and lockout (5 failures per address, 30 overall, per 15 minutes) stop guessing.
  - "Used once, never again unless an admin deletes the record" becomes: a code is used once, the record stays for good (audit), and the admin's way back in is **Resend** (a new code; the old one dies) or a new invite. Deleting a record to make an old code valid again would bring back a code that has already been sent around in email.
  - One invite signs in one device. A second TV takes a second invite.
- **API** (admin key unless noted; errors are RFC 9457 problem details):
  - `POST /v1/invites` `{ "email" }` → 201 invite · 422 malformed · 409 pending exists · 502 send failed (invite kept, `send_failed`).
  - `GET /v1/invites` → `{ "invites": [ { invite_id, email, status, created_at, expires_at, redeemed_at, redeemed_address, device_id } ] }`, newest first.
  - `POST /v1/invites/{invite_id}/resends` → 201 with the updated invite (new code emailed, new expiry) · 409 if redeemed or cancelled.
  - `DELETE /v1/invites/{invite_id}` → 204, status `cancelled` · 409 if redeemed.
  - `POST /v1/invite-redemptions` (no token) `{ "invite_code", "device_name"? }` → 201 `{ device_id, device_token }` · 400 refused · 429 locked out.
  - `GET /v1/devices` gains `invite_email` (null for paired devices).
- **Data:** migration `0080_invites.sql` adds `anjtv_invites` (`invite_id`, `email`, `code_hash`, `status`, `created_at`, `expires_at`, `sent_at`, `redeemed_at`, `redeemed_address`, `device_id`) and `anjtv_invite_failures` (`source_address`, `failed_at`) for the lockout; `anjtv_devices` gains nullable `invite_id`. Codes are hashed like device tokens (REQ-004). Expiry is computed when read (like pairings), so no background job.
- **Code:** `anjtv/access/invites.py` (create, resend, cancel, redeem, lockout), `anjtv/access/mailer.py` (SMTP client with timeouts and TLS verification, Python's `smtplib`, no new dependency), `anjtv/api/invites.py` (routers). Redemption reuses the device-token code from pairing.
- **Email:** plain text. Subject "You're invited to anjtv". Body: who it's from, a line `Invite code: ABC234`, when it expires (UTC and the server's `ANJTV_LOCAL_TIMEZONE`), and steps: open anjtv on the TV, accept the server address, choose "Enter invite code".
- **Settings** (`/etc/anjtv/anjtv.env`, documented in `.env.example`): `ANJTV_SMTP_HOST`, `ANJTV_SMTP_PORT` (587 STARTTLS or 465 TLS), `ANJTV_SMTP_USERNAME`, `ANJTV_SMTP_PASSWORD` (secret), `ANJTV_SMTP_FROM`; `ANJTV_INVITE_LOCKOUT_MINUTES` (default 15; staging sets 1 so tests don't wait 15 minutes). A Gmail account works with an app password (smtp.gmail.com:587).
- **Console:** an Invites page (`screen:AdminInvites`): email box and Send button; a table of invites with status, times and Resend / Cancel; failed sends shown with the error. The Devices page shows each device's invite email.
- **TV app:**
  - `tv-app/gradle.properties` gets `anjtv.defaultBackendUrl=http://192.168.4.71:4242`, exposed as `BuildConfig.DEFAULT_BACKEND_URL`; a build can override it (`-Panjtv.defaultBackendUrl=…`). Changing the production address later is a one-line change and a new APK.
  - Setup fills the address field with that default; Enter accepts it. The next step shows the pairing code as today, plus "Enter invite code" (a 6-character field). An accepted code stores the token like pairing does (REQ-016) and goes to live TV; a refused one shows "That code didn't work" or "Too many tries; wait N minutes".
- **Staging for tests:** a fake SMTP server (`anjtv-fake-smtp.service`, like the fake Plex) that offers STARTTLS with a staging certificate the backend trusts, saves each message to `ACCEPTANCE_MAILBOX_DIR`, marks whether TLS was used, and refuses recipients at `@smtp-reject.example`.

## Risks, Open Questions, Alternatives Considered
- **Plain HTTP on the LAN:** anyone on the network can capture an invite code or a device token. A code works once, which limits that damage, but tokens stay visible until HTTPS (`tailscale serve`, REQ-023) or mTLS (REQ-024) is in use. Accepted for a home LAN.
- **Invitees outside the home:** 192.168.4.71 is reachable only on the LAN. Remote friends need PHASE-08 (tailnet) and a build with the tailnet address.
- **Email deliverability:** mail from a personal Gmail over SMTP is fine for a handful of invites; a domain sender would need SPF/DKIM. Out of scope.
- **Open questions for Anjana:**
  1. Is the "Android device app" the existing Google TV app? This spec assumes so (no phone app).
  2. How do invitees get the APK? Option: an `ANJTV_APP_DOWNLOAD_URL` setting whose link goes in the email. Not in scope unless you want it.
  3. Keep TV pairing (REQ-021) alongside invites? This spec keeps it.
- **Alternatives:** a 4-character code (too easy to guess, see above); a magic link in the email (a TV can't open email links); reusing the pairing flow with the admin approving by email (still needs the admin each time).

## Test Plan
| Requirement | Acceptance test (tests/acceptance/…) | Unit tests (tests/unit/…, added during build) |
|---|---|---|
| REQ-033 | `access/test_invites.py::test_req033_invite_emails_code_valid_24_hours` | code alphabet and length; expiry; email body |
| REQ-033 | `access/test_invites.py::test_req033_malformed_or_duplicate_refused` | address validation |
| REQ-033 | `access/test_invites.py::test_req033_sent_over_tls` · `::test_req033_failed_send_kept_for_resend` | mailer: STARTTLS/implicit TLS, cert verification, timeouts, missing settings, no secret in errors |
| REQ-033 | `access/test_invites.py::test_req033_list_shows_status_and_redemption` | status derivation incl. `expired` |
| REQ-033 | `access/test_invites.py::test_req033_resend_replaces_code` · `::test_req033_cancel_keeps_record` · `::test_req033_redeemed_cannot_be_resent_or_cancelled` | |
| REQ-033 | `access/test_invites.py::test_req033_codes_stored_hashed` | |
| REQ-033, REQ-004 | `access/test_invites.py::test_req033_admin_key_required` | |
| REQ-034 | `access/test_invite_redemption.py::test_req034_code_creates_device_once` · `::test_req034_device_name_can_be_given` | code normalization (case, spaces, dashes) |
| REQ-034 | `access/test_invite_redemption.py::test_req034_refusals_look_the_same` · `::test_req034_redeemed_code_never_works_again` | expired code refused (clock injected) |
| REQ-034 | `access/test_invite_redemption.py::test_req034_failed_attempts_lock_the_address` | per-address and global lockout windows (the 30-failure global limit needs many addresses, so it is unit-tested) |
| REQ-034 | `access/test_invite_redemption.py::test_req034_devices_show_invite_and_revoke_keeps_it_redeemed` | |
| REQ-016 | `tv_app/test_setup_invite.py::test_req016_address_prefilled_from_build_default` | `tv-app` unit: Setup state uses `BuildConfig.DEFAULT_BACKEND_URL` |
| REQ-016 | `tv_app/test_setup_invite.py::test_req016_invite_code_signs_in` · `::test_req016_refused_invite_code_explained` | `tv-app` unit: redemption result handling |
| REQ-016 | `tv_app/test_setup.py` (existing, unchanged) | |
| REQ-003 | `platform/test_secrets.py` (existing, unchanged; covers `.env.example` and secrets in errors) | settings: SMTP variables read from env |

- Helpers: `tests/acceptance/access/mailbox.py` reads the fake SMTP mailbox. New acceptance settings: `ACCEPTANCE_MAILBOX_DIR`, `ACCEPTANCE_INVITE_LOCKOUT_S`, `ACCEPTANCE_TV_DEFAULT_BACKEND_URL`. The TV driver gains `enter_invite_code()` and reports `backend_address` and `setup_message` in its state (during implementation).
- All tests are written now and marked pending. Per Anjana's standing rule (`manual_tests`), none run automatically.

## Regression Impact
| Tier | Test | Covers | Originally asserted | Why it fails / risk | Decision (update / retire / keep) |
|---|---|---|---|---|---|
| Direct | `tests/acceptance/platform/test_secrets.py` | REQ-003 | secrets only from env; `.env.example` documents every variable; no secret in errors | REQ-003 adds `ANJTV_SMTP_*`; the test reads the variable list from `.env.example`, so it still holds once they are documented there | keep (expected to pass, unchanged) |
| Direct | `tests/acceptance/api/test_auth.py` | REQ-004 | client endpoints need a device token; admin endpoints need the admin key; token hashes | REQ-004 only adds endpoints to its lists; nothing it asserts changes | keep (expected to pass, unchanged) |
| Direct | `tests/acceptance/tv_app/test_setup.py` | REQ-016 | Setup takes an address, shows a pairing code, approval goes to live TV; token encrypted; revoked goes to Setup | the address field is now pre-filled, but `enter_backend_address()` clears it before typing, and the pairing code still shows | keep (expected to pass, unchanged) |
| At risk | `tests/acceptance/access/test_device_management.py` | REQ-022 | | shares interface with REQ-022; mentions `/v1/devices`; mentions `/v1/devices/{device_id}` | keep (expected to pass) |
| At risk | `tests/acceptance/access/test_device_pairing.py` | REQ-021 | | shares interface with REQ-021; mentions `/v1/devices`; mentions `/v1/devices/{device_id}` | keep (expected to pass) |
| At risk | `tests/acceptance/access/test_mtls.py` | REQ-024 | | shares interface with REQ-024 | keep (expected to pass) |
| At risk | `tests/acceptance/access/test_network_exposure.py` | REQ-023 | | shares interface with REQ-023; mentions `/etc/anjtv/anjtv.env` | keep (expected to pass) |
| At risk | `tests/acceptance/admin_console/test_admin_console.py` | REQ-029 | | shares interface with REQ-029 | keep (expected to pass) |
| At risk | `tests/acceptance/api/test_channels.py` | REQ-012 | | shares interface with REQ-012 | keep (expected to pass) |
| At risk | `tests/acceptance/api/test_guide.py` | REQ-013 | | shares interface with REQ-013 | keep (expected to pass) |
| At risk | `tests/acceptance/api/test_media.py` | REQ-015 | | shares interface with REQ-015 | keep (expected to pass) |
| At risk | `tests/acceptance/api/test_now_playing.py` | REQ-014 | | shares interface with REQ-014 | keep (expected to pass) |
| At risk | `tests/acceptance/channels/test_availability.py` | REQ-027 | | shares interface with REQ-027 | keep (expected to pass) |
| At risk | `tests/acceptance/channels/test_categories.py` | REQ-028 | | shares interface with REQ-028 | keep (expected to pass) |
| At risk | `tests/acceptance/channels/test_schedule.py` | REQ-008 | | shares interface with REQ-008 | keep (expected to pass) |
| At risk | `tests/acceptance/channels/test_starter_channels.py` | REQ-007 | | shares interface with REQ-007 | keep (expected to pass) |
| At risk | `tests/acceptance/commercials/test_channel_commercial_types.py` | REQ-010 | | shares interface with REQ-010 | keep (expected to pass) |
| At risk | `tests/acceptance/commercials/test_commercial_library.py` | REQ-009 | | shares interface with REQ-009 | keep (expected to pass) |
| At risk | `tests/acceptance/commercials/test_no_commercials.py` | REQ-011 | | shares interface with REQ-011 | keep (expected to pass) |
| At risk | `tests/acceptance/commercials/test_refresh_breaks.py` | REQ-032 | | shares interface with REQ-032 | keep (expected to pass) |
| At risk | `tests/acceptance/platform/test_config_build.py` | REQ-002 | | shares interface with REQ-002 | keep (expected to pass) |
| At risk | `tests/acceptance/platform/test_database.py` | REQ-025 | | shares interface with REQ-025; mentions `anjtv_devices`; mentions `/etc/anjtv/anjtv.env` | keep (expected to pass) |
| At risk | `tests/acceptance/platform/test_fs42_baseline.py` | REQ-001 | | shares interface with REQ-001 | keep (expected to pass) |
| At risk | `tests/acceptance/platform/test_media_locations.py` | REQ-026 | | shares interface with REQ-026 | keep (expected to pass) |
| At risk | `tests/acceptance/plex/test_sync.py` | REQ-005 | | shares interface with REQ-005; mentions `/etc/anjtv/anjtv.env` | keep (expected to pass) |
| At risk | `tests/acceptance/plex/test_webhooks.py` | REQ-006 | | shares interface with REQ-006 | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_audio.py` | REQ-030 | | shares interface with REQ-030 | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_channel_change.py` | REQ-018 | | shares interface with REQ-018 | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_guide.py` | REQ-019 | | shares interface with REQ-019 | keep (expected to pass) |
| At risk | `tests/acceptance/tv_app/test_live_tuning.py` | REQ-017 | | shares interface with REQ-017 | keep (expected to pass) |

New pending tests in this spec: `tests/acceptance/access/test_invites.py`, `tests/acceptance/access/test_invite_redemption.py`, `tests/acceptance/tv_app/test_setup_invite.py` (with helper `tests/acceptance/access/mailbox.py`).

Tier 2 review: compared the new and changed criteria with every candidate the script listed, most closely REQ-021 (pairing: kept alongside invites; its own rate limits are separate), REQ-022 (devices: `invite_email` is an added field, revoke unchanged), REQ-023/REQ-024 (network exposure and mTLS: invites add no listener), REQ-025 (database: new `anjtv_` tables, same file) and REQ-029 (console: a new Invites page; existing pages unchanged). No contradictions found.

Post-implementation check: no regression runs yet (Anjana's manual-tests rule); compare with this table when the suite is next run.

## Rollout / Migration
- Migration `0080_invites.sql` runs on deploy (adds tables and a nullable column; existing devices are untouched).
- Before the first invite, Anjana adds the `ANJTV_SMTP_*` settings to `/etc/anjtv/anjtv.env` on the prod LXC and restarts anjtv. Until then, invites answer 502 and stay `send_failed`.
- A new TV app build carries the default address; TVs already paired keep their saved address and token.
