# SPEC-005: Invite people to anjtv by email

- Status: Implemented
- Author: Claude (for Anjana)
- Created: 2026-12-13T14:30:00.000Z
- PR: #104 (first version) · revision 2: #108
- Approved by: 223433117+queenanjana@users.noreply.github.com (chat)
- Approved at: 2026-12-13T20:45:24.000Z
- Earlier approval: version 1 approved by 223433117+queenanjana@users.noreply.github.com (chat) at 2026-12-13T14:34:59.000Z; PHASE-01 (#106) was built from it. Revision 2 (users) approved separately, above.
- Requirements: adds REQ-033, REQ-034 (version 1), REQ-035, REQ-036, REQ-037 (revision 2) · changes REQ-003, REQ-004, REQ-016, REQ-021, REQ-022, REQ-033, REQ-034 (revision 2 changes the two merged in version 1) · retires none
- Interfaces: `POST /v1/invites` · `GET /v1/invites` · `POST /v1/invites/{invite_id}/resends` · `DELETE /v1/invites/{invite_id}` · `POST /v1/invite-redemptions` · `GET /v1/devices` · `DELETE /v1/devices/{device_id}` · `screen:AdminInvites` · `screen:DevicesAdmin` · `screen:Setup` · `table:anjtv_invites` · `table:anjtv_devices` · `file:/etc/anjtv/anjtv.env` · `file:.env.example` · `file:tv-app/gradle.properties` · `GET /v1/users` · `POST /v1/users` · `POST /v1/code-requests` · `GET /v1/me` · `GET /v1/me/devices` · `DELETE /v1/me/devices/{device_id}` · `POST /v1/me/code-requests` · `POST /v1/device-pairings/{pairing_id}/approval` · `screen:AdminUsers` · `screen:AccountMenu` · `screen:Guide` · `table:anjtv_users`
- Supersedes: none

## Problem / Goal
- Today a TV joins anjtv only by pairing: the TV shows a code and the admin approves it in the console (REQ-021). That needs the admin there at the moment someone sets up a TV.
- Anjana wants to invite people by email: the console sends an invite, the person types the emailed code into the TV app, and the TV is signed in. A code works once; using it is recorded.
- The app should also know the production server address on its own (`http://192.168.4.71:4242` for now), kept as one build setting so it is easy to change later.
- **Revision 2 (Anjana, 2026-12-13T20:27Z):** invited people become registered **users** (a sequence `user_id` and their email), and every code and every TV belongs to a user. A TV signs in with the email plus its code; someone registered can ask for a new code with just their email (for another TV, or after unpairing). The console shows which user each TV belongs to, 50 per page, searchable by user. The TV app gets a "My anjtv" menu: account (email) and the user's TVs (unpair, send a code for another TV).

## Scope
- In: users (registered by invite, by the admin, or from `ANJTV_ADMIN_EMAIL`); invites from the console and API; invite email over SMTP; one-time codes with expiry, lockout and an audit record; redeeming a code in the TV app; resend and cancel; the device list naming the invite; a build-time default server address in the TV app; sign-in with email and code; new codes on request (with limits); a paginated, searchable device list by user; the TV app's account menu.
- Out: a phone app; hosting or linking the APK (open question 2); HTTPS or tailnet access for invitees outside the LAN (REQ-023, PHASE-08); passwords, roles or per-person channel limits; deleting or disabling users (later); inviting by text message.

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

### REQ-035: Users (new, revision 2)
- WHEN an email is invited or added by the admin THE SYSTEM SHALL register it as a user once, with a sequence `user_id`; `ANJTV_ADMIN_EMAIL` is registered at startup and owns every device that has no user.
- WHEN the admin lists users THE SYSTEM SHALL show id, email, created time and device count.

### REQ-036: New codes by email (new, revision 2)
- WHEN anyone asks for a code for an email THE SYSTEM SHALL answer the same either way, and email a registered user a new code that replaces their unused one; at most 3 an hour per email (silently), 10 requests an hour per source address (429).
- WHEN a signed-in TV asks THE SYSTEM SHALL send its user a code under the same limit.

### REQ-037: Account menu in the TV app (new, revision 2)
- WHEN a TV asks THE SYSTEM SHALL tell it its user's email and list that user's TVs; it can unpair only those.
- WHEN the viewer opens "My anjtv" from the Guide THE SYSTEM SHALL show the email, the TVs with Unpair, and "Send me a code for another TV"; unpairing the TV in use returns it to Setup.

### REQ-003 (changed): `ANJTV_SMTP_PASSWORD` joins the secrets; the other SMTP settings and `ANJTV_ADMIN_EMAIL` live in the same env file.
### REQ-004 (changed): `/v1/invites/…` and `/v1/users/…` need the admin key; `POST /v1/invite-redemptions` and `POST /v1/code-requests` need no token and are rate limited; `/v1/me…` needs a device token and acts only for its user.
### REQ-016 (changed): Setup fills in the build-time default server address; the TV signs in with email and code as well as showing a pairing code; one neutral refusal message; "Send me a new code" with an email alone.
### REQ-021 (changed, revision 2): a console approval can name the user the TV belongs to; otherwise it belongs to the admin user.
### REQ-022 (changed, revision 2): the device list shows each device's user, 50 per page, filterable by user email, in the API and the console.
### REQ-033, REQ-034 (changed in review, revision 2): an invite registers or reuses the user; redemption needs the email with the code, and a code works only for its own user; devices show `user_email` instead of `invite_email`.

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

### Revision 2: users (agreed with Anjana in the project thread, 2026-12-13T20:37Z)
- **Choices she agreed to:** one neutral refusal ("That email and code don't match an invitation"), so the TV doesn't reveal which emails are registered; new-code requests always answer "If that email is registered, a code is on its way", with limits so they can't flood an inbox; user #1 comes from `ANJTV_ADMIN_EMAIL` in `anjtv.env` (her address stays out of the public repo); TVs paired the old way get a user (the approval form picks one; existing ones go to the admin user); everything goes in PR 107.
- **Data:** migration `0081_users.sql` adds `anjtv_users` (`user_id INTEGER PRIMARY KEY AUTOINCREMENT`, `email TEXT NOT NULL UNIQUE COLLATE NOCASE`, `created_at`), `anjtv_invites.user_id` and `.source` (`invite` | `request`), `anjtv_devices.user_id`, and `anjtv_code_requests` (`email`, `source_address`, `requested_at`) for the limits. It registers a user for each email already invited and links their invites and devices. Status `replaced` joins the code statuses.
- **API** (RFC 9457 errors as before):
  - `GET /v1/users` → `{ users: [ { user_id, email, created_at, device_count } ] }`; `POST /v1/users` `{ email }` → 201 user · 409 · 422 (admin key).
  - `POST /v1/invite-redemptions` `{ email, invite_code, device_name? }`: the code must be a pending code of that email's user.
  - `POST /v1/code-requests` `{ email }` (no token) → 202 `{ "detail": "If that email is registered, a code is on its way" }` · 429 per source address.
  - `GET /v1/me` → `{ user_id, email }`; `GET /v1/me/devices` → `{ devices: [ { device_id, device_name, created_at, last_seen_at, is_this_device } ] }`; `DELETE /v1/me/devices/{device_id}` → 204 · 404; `POST /v1/me/code-requests` → 202 `{ email }` · 429 (device token).
  - `GET /v1/devices?user=<text>&page=<n>` → `{ devices: [ { …, user_id, user_email } ], total, page, page_size: 50 }`.
  - `POST /v1/device-pairings/{pairing_id}/approval` takes an optional `user_id` (404 if unknown).
- **Code email:** the same email for invites and requests, with the address to type and the code ("Email: you@example.com / Code: ABC234").
- **Console:** a Users page (`screen:AdminUsers`: list, Add user); the Devices page shows a User column, a "Search by user" box and Previous/Next (50 a page); the pairing approval form has a user picker (admin user preselected); the Invites page shows whether each code came from an invite or a request.
- **TV app:** Setup's invite sign-in has an Email field and a Code field, "Sign in" and "Send me a new code"; messages as in REQ-016. The Guide gets a "My anjtv" button above the grid (D-pad up from the first row) that opens `screen:AccountMenu`: Account (email), My TVs (name, last seen, "This TV" marker, Unpair) and "Send me a code for another TV". Debug state adds `account_email`, `account_devices`, `account_message`.

## Risks, Open Questions, Alternatives Considered
- **Plain HTTP on the LAN:** anyone on the network can capture an invite code or a device token. A code works once, which limits that damage, but tokens stay visible until HTTPS (`tailscale serve`, REQ-023) or mTLS (REQ-024) is in use. Accepted for a home LAN.
- **Invitees outside the home:** 192.168.4.71 is reachable only on the LAN. Remote friends need PHASE-08 (tailnet) and a build with the tailnet address.
- **Email deliverability:** mail from a personal Gmail over SMTP is fine for a handful of invites; a domain sender would need SPF/DKIM. Out of scope.
- **Open questions for Anjana:**
  1. Is the "Android device app" the existing Google TV app? This spec assumes so (no phone app).
  2. How do invitees get the APK? Option: an `ANJTV_APP_DOWNLOAD_URL` setting whose link goes in the email. Not in scope unless you want it.
  3. Keep TV pairing (REQ-021) alongside invites? This spec keeps it (answered: yes).
- **Revision 2 risks:** the code-request endpoint is open to the LAN, so its limits matter (unit-tested at the boundaries); the account menu trusts the device token alone, so a stolen token can unpair that user's TVs (no worse than watching as them).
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
| REQ-034 (rev 2) | `access/test_invite_redemption.py` (updated: email with the code; another user's code and an unregistered email in the refusal test; `user_email`) · `access/test_invites.py` (updated: email with the code) | code belongs to the email's user |
| REQ-035 | `access/test_users.py::test_req035_invite_registers_a_user_once` · `::test_req035_admin_adds_users_in_order` · `::test_req035_admin_email_is_a_user` · `::test_req035_every_device_has_a_user` · `::test_req035_users_need_the_admin_key` | migration backfill; startup seeding; email uniqueness |
| REQ-021 (rev 2) | `access/test_users.py::test_req021_approval_assigns_a_user` | approval without `user_id` goes to the admin user |
| REQ-022 (rev 2) | `access/test_device_list.py::test_req022_devices_show_their_user_and_filter_by_it` · `::test_req022_pages_of_fifty` | paging bounds; search escaping |
| REQ-036 | `access/test_code_requests.py::test_req036_same_answer_registered_or_not` · `::test_req036_new_code_replaces_the_unused_one` · `::test_req036_three_codes_an_hour_per_email` · `::test_req036_ten_requests_an_hour_per_address` | limits at 3 and 10 with an injected clock |
| REQ-037 | `access/test_my_account.py::test_req037_me_and_my_devices` · `::test_req037_unpair_own_devices_only` · `::test_req037_request_a_code_for_another_tv` · `::test_req037_needs_a_device_token` | |
| REQ-037 | `tv_app/test_account_menu.py::test_req037_menu_shows_account_and_devices` · `::test_req037_send_code_for_another_tv` · `::test_req037_unpairing_this_tv_returns_to_setup` | `tv-app` unit: account state, unpair-self handling |
| REQ-016 (rev 2) | `tv_app/test_setup_invite.py` (updated: email and code; neutral message) · `::test_req016_email_alone_sends_a_new_code` | `tv-app` unit: messages, email validation |

- Helpers: `tests/acceptance/access/mailbox.py` reads the fake SMTP mailbox. New acceptance settings: `ACCEPTANCE_MAILBOX_DIR`, `ACCEPTANCE_INVITE_LOCKOUT_S`, `ACCEPTANCE_TV_DEFAULT_BACKEND_URL`. The TV driver gains `enter_invite_code(email, code)`, `request_new_code(email)`, `open_account_menu()` and `choose(item)` and reports `backend_address`, `setup_message` and the `account_*` keys in its state (during implementation). Staging sets `ANJTV_ADMIN_EMAIL`; tests read it as `ACCEPTANCE_ADMIN_EMAIL`. Run `test_req036_ten_requests_an_hour_per_address` last or alone (it limits the test machine's address for an hour).
- All tests are written now and marked pending. Per Anjana's standing rule (`manual_tests`), none run automatically.

## Regression Impact
| Tier | Test | Covers | Originally asserted | Why it fails / risk | Decision (update / retire / keep) |
|---|---|---|---|---|---|
| Direct | `tests/acceptance/platform/test_secrets.py` | REQ-003 | secrets only from env; `.env.example` documents every variable; no secret in errors | REQ-003 adds `ANJTV_SMTP_*`; the test reads the variable list from `.env.example`, so it still holds once they are documented there | keep (expected to pass, unchanged) |
| Direct | `tests/acceptance/api/test_auth.py` | REQ-004 | client endpoints need a device token; admin endpoints need the admin key; token hashes | REQ-004 only adds endpoints to its lists; nothing it asserts changes | keep (expected to pass, unchanged) |
| Direct | `tests/acceptance/access/test_invite_redemption.py` | REQ-034 | redemption with the code only; devices show `invite_email` | revision 2 needs the email with the code and shows `user_email` | update (change history added in this PR) |
| Direct | `tests/acceptance/access/test_invites.py` | REQ-033, REQ-034 | list/resend/cancel tests redeem with the code only | redemption needs the email | update (change history added in this PR) |
| Direct | `tests/acceptance/tv_app/test_setup_invite.py` | REQ-016 | (pending) code-only invite entry | Setup takes email and code | update (still pending; change history added) |
| Direct | `tests/acceptance/access/test_device_pairing.py` | REQ-021 | approval with `device_name` creates the device and token | `user_id` is optional, so approvals without it still work | keep (expected to pass, unchanged) |
| Direct | `tests/acceptance/access/test_device_management.py` | REQ-022 | list fields, last seen, revoke | the list gains fields and pages; the device a test pairs is newest, so it is on page 1 | keep (expected to pass, unchanged) |
| Direct | `tests/acceptance/tv_app/test_setup.py` | REQ-016 | Setup takes an address, shows a pairing code, approval goes to live TV; token encrypted; revoked goes to Setup | the address field is now pre-filled, but `enter_backend_address()` clears it before typing, and the pairing code still shows | keep (expected to pass, unchanged) |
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

New pending tests in this spec: `tests/acceptance/access/test_invites.py`, `tests/acceptance/access/test_invite_redemption.py`, `tests/acceptance/tv_app/test_setup_invite.py` (with helper `tests/acceptance/access/mailbox.py`); revision 2 adds `access/test_users.py`, `access/test_code_requests.py`, `access/test_device_list.py`, `access/test_my_account.py` and `tv_app/test_account_menu.py`. The first two were enabled by PHASE-01 and are updated here.

Tier 2 review: compared the new and changed criteria with every candidate the script listed, most closely REQ-021 (pairing: kept alongside invites; its own rate limits are separate), REQ-022 (devices: `invite_email` is an added field, revoke unchanged), REQ-023/REQ-024 (network exposure and mTLS: invites add no listener), REQ-025 (database: new `anjtv_` tables, same file) and REQ-029 (console: a new Invites page; existing pages unchanged). No contradictions found.

Tier 2 review, revision 2: REQ-021 (approval without `user_id` still valid: no conflict), REQ-022 (paging could hide a device older than 50 others from `test_device_management.py`; its tests look up the device they just paired, which is newest, so no conflict), REQ-019 (the Guide gains a "My anjtv" button above the grid; its criteria and focus rules for the grid are unchanged; `test_guide.py` starts focus on the grid), REQ-029 (a new Users page; existing pages unchanged), REQ-004 (new endpoints follow its rules). REQ-034's own enabled tests conflict (code-only redemption) and are updated above.

Post-implementation check: no regression runs yet (Anjana's manual-tests rule); compare with this table when the suite is next run.

## Rollout / Migration
- Migration `0080_invites.sql` runs on deploy (adds tables and a nullable column; existing devices are untouched).
- Before the first invite, Anjana adds the `ANJTV_SMTP_*` settings to `/etc/anjtv/anjtv.env` on the prod LXC and restarts anjtv. Until then, invites answer 502 and stay `send_failed`.
- A new TV app build carries the default address; TVs already paired keep their saved address and token.
- Revision 2: migration `0081_users.sql` registers users for existing invites. Set `ANJTV_ADMIN_EMAIL` in `/etc/anjtv/anjtv.env` before deploying: on startup it becomes a user (user #1 on prod if no one has been invited there yet; otherwise the next id) and owns the TVs already paired.
