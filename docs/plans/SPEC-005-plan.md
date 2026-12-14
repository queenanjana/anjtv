# SPEC-005 Implementation Plan: Invite people to anjtv by email

- Spec: [SPEC-005](../specs/SPEC-005-email-invites.md)
- Status: Approved
- Author: Claude (for Anjana)
- Created: 2026-12-13T14:30:00.000Z
- PR: #105 (first version) · revision 2: #108
- Approved by: 223433117+queenanjana@users.noreply.github.com (chat)
- Approved at: 2026-12-13T20:45:24.000Z
- Earlier approval: version 1 approved by 223433117+queenanjana@users.noreply.github.com (chat) at 2026-12-13T14:34:59.000Z. Revision 2 (users) approved separately, above.

## Overview
Two phases. Revision 2 (users) adds to PHASE-02, which stays one PR (#107) at Anjana's request. PHASE-01 is the backend and console: the admin can send, list, resend and cancel invites, the email goes out, and a code can be redeemed through the API. PHASE-02 is the TV app: Setup fills in the build's default server address and accepts an invite code. PHASE-02 needs the redemption endpoint from PHASE-01.

## Phases

### SPEC-005-PHASE-01: Email invites in the console
- Branch: `spec-005/phase-01-email-invites`
- Depends on: none
- User-visible result: on the console's Invites page the admin types an email address and presses Send. The person gets an email with a 6-character code that works once within 24 hours. The page shows each invite's status and has Resend and Cancel. The Devices page shows which invite each device came from.
- Delivers: REQ-033, REQ-034, REQ-003 (SMTP settings), REQ-004 (invite endpoints)

#### SPEC-005-UC-001: Send an invite by email
- As the admin, I want to invite someone by email address, so that they can set up anjtv without me being at their TV.
- Requirements: REQ-033, REQ-003, REQ-004
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | SMTP configured | the admin invites an address | an email with a 6-character code goes out over TLS; the invite is `pending`, expires in 24 h, and the response has no code | `tests/acceptance/access/test_invites.py::test_req033_invite_emails_code_valid_24_hours`, `::test_req033_sent_over_tls` |
| 2 | a malformed address, or one with a pending invite | the admin invites it | 422 / 409 problem details | `tests/acceptance/access/test_invites.py::test_req033_malformed_or_duplicate_refused` |
| 3 | the SMTP server refuses the message | the admin invites an address | 502 problem details with no secret; the invite is kept as `send_failed` | `tests/acceptance/access/test_invites.py::test_req033_failed_send_kept_for_resend` |
| 4 | an invite was created | the database is dumped | only the code's hash is there | `tests/acceptance/access/test_invites.py::test_req033_codes_stored_hashed` |
| 5 | no admin key, or a device token | invite endpoints are called | 401 | `tests/acceptance/access/test_invites.py::test_req033_admin_key_required` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-005-UC-001-T01 | Migration `0080_invites.sql` (`anjtv_invites`, `anjtv_invite_failures`, `anjtv_devices.invite_id`); `.env.example` documents `ANJTV_SMTP_*` and `ANJTV_INVITE_LOCKOUT_MINUTES` | none |
| SPEC-005-UC-001-T02 | `anjtv/access/mailer.py`: SMTP settings from env, STARTTLS (587) or implicit TLS (465) with a verified default SSL context, connect/read timeouts, errors that name the cause but no secret; unit tests with a fake SMTP class | none |
| SPEC-005-UC-001-T03 | `anjtv/access/invites.py`: create (code from the pairing alphabet, hash stored, 24-hour expiry, duplicate-pending check, `send_failed` on mail errors), email body; `anjtv/api/invites.py` `POST /v1/invites`, `GET /v1/invites` behind the admin key; register router; unit tests | T01, T02 |

#### SPEC-005-UC-002: Manage invites
- As the admin, I want to see, resend and cancel invites, so that I can help someone whose code expired or was lost.
- Requirements: REQ-033
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | invites in several states | the admin lists them | each shows status and times; a redeemed one shows when, from where and which device | `tests/acceptance/access/test_invites.py::test_req033_list_shows_status_and_redemption` |
| 2 | a pending invite | the admin resends it | a new code is emailed with a new expiry; the old code is refused | `tests/acceptance/access/test_invites.py::test_req033_resend_replaces_code` |
| 3 | a pending invite | the admin cancels it | its code is refused; it is listed as `cancelled` | `tests/acceptance/access/test_invites.py::test_req033_cancel_keeps_record` |
| 4 | a redeemed invite | the admin resends or cancels it | 409 | `tests/acceptance/access/test_invites.py::test_req033_redeemed_cannot_be_resent_or_cancelled` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-005-UC-002-T01 | Resend (`POST /v1/invites/{invite_id}/resends`) and cancel (`DELETE /v1/invites/{invite_id}`); status `expired` derived when read; unit tests | UC-001-T03 |
| SPEC-005-UC-002-T02 | Console Invites page (`invites.js`, nav link): send form, invite table with Resend / Cancel, send errors shown; unit test of the page route | T01 |

#### SPEC-005-UC-003: Redeem an invite code
- As an invitee, I want my emailed code to sign my TV in once, so that I can watch without waiting for the admin.
- Requirements: REQ-034, REQ-004
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a pending code | a client redeems it (any case, with a dash) | 201 with a working device token; the invite is `redeemed` with device and time | `tests/acceptance/access/test_invite_redemption.py::test_req034_code_creates_device_once`, `::test_req034_device_name_can_be_given` |
| 2 | unknown, cancelled, replaced or used codes | a client redeems them | the same 400 for each; a used code never works again | `tests/acceptance/access/test_invite_redemption.py::test_req034_refusals_look_the_same`, `::test_req034_redeemed_code_never_works_again` |
| 3 | 5 failures from one address | that address redeems again | 429 with `Retry-After` until the lockout ends | `tests/acceptance/access/test_invite_redemption.py::test_req034_failed_attempts_lock_the_address` |
| 4 | a device from an invite | the admin lists and revokes it | the list shows `invite_email`; the token stops working; the invite stays `redeemed` | `tests/acceptance/access/test_invite_redemption.py::test_req034_devices_show_invite_and_revoke_keeps_it_redeemed` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-005-UC-003-T01 | Redeem in `invites.py` (normalize code, single 400, per-address and global lockout with `ANJTV_INVITE_LOCKOUT_MINUTES`, device created with a fresh token, redemption recorded in one transaction); `POST /v1/invite-redemptions` (no token); unit tests incl. expiry and the global limit | UC-001-T03 |
| SPEC-005-UC-003-T02 | `GET /v1/devices` adds `invite_email`; console Devices page shows it; remove pending markers from the PHASE-01 acceptance tests; staging fake SMTP (`anjtv-fake-smtp`) and acceptance settings documented in `docs/dev-environment.md`; REQUIREMENTS test links | T01, UC-002-T02 |

### SPEC-005-PHASE-02: Users, sign-in with email and code, and the TV account menu
- Branch: `spec-005/phase-02-tv-invite-codes` (name kept from version 1; PR #107)
- Depends on: SPEC-005-PHASE-01 (merged)
- User-visible result: invited people are users. A fresh TV install shows `http://192.168.4.71:4242`; the person types their email and code, or their email alone to get a new code, and goes to live TV. "My anjtv" in the Guide shows their email and their TVs, with Unpair and "Send me a code for another TV". The console has a Users page and shows each TV's user, 50 a page, searchable by user.
- Delivers: REQ-016, REQ-021, REQ-022, REQ-034 (revision 2), REQ-035, REQ-036, REQ-037

#### SPEC-005-UC-004: Set up a TV with an email and code
- As an invitee, I want the app to know the server and take my email and code, so that setup is quick.
- Requirements: REQ-016, REQ-034, REQ-036
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a fresh install | the app opens | Setup shows the build's default address; Enter accepts it and the pairing code appears | `tests/acceptance/tv_app/test_setup_invite.py::test_req016_address_prefilled_from_build_default` |
| 2 | an invited email and its code | the user enters both on Setup | the TV reaches live TV and stays signed in after a restart | `tests/acceptance/tv_app/test_setup_invite.py::test_req016_invite_code_signs_in` |
| 3 | an email and code that don't match | the user enters them | Setup shows "That email and code don't match an invitation…" and stays for another try | `tests/acceptance/tv_app/test_setup_invite.py::test_req016_refused_invite_code_explained` |
| 4 | a registered email, no code | the user chooses "Send me a new code" | "If that email is registered, a code is on its way"; the emailed code signs the TV in | `tests/acceptance/tv_app/test_setup_invite.py::test_req016_email_alone_sends_a_new_code` |
| 5 | the existing pairing flow | a TV pairs as before | unchanged | `tests/acceptance/tv_app/test_setup.py` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-005-UC-004-T01 | `tv-app/gradle.properties` `anjtv.defaultBackendUrl`; `BuildConfig.DEFAULT_BACKEND_URL`; Setup pre-fills it; debug state reports `backend_address`; unit test | none |
| SPEC-005-UC-004-T02 | `AnjtvApi.redeemInvite()`; Setup "Enter invite code" field; success saves the pairing like REQ-016; 400 / 429 show a message (`setup_message` in debug state); unit tests | T01 |
| SPEC-005-UC-004-T03 | TV driver `enter_invite_code()`; remove pending markers from `test_setup_invite.py`; REQUIREMENTS test links | T02 |
| SPEC-005-UC-004-T04 | Setup: Email and Code fields, "Sign in" and "Send me a new code"; `redeemInvite(email, code)`, `requestCode(email)`; the REQ-016 messages; driver `enter_invite_code(email, code)`, `request_new_code(email)`; unit tests | UC-006-T01, UC-006-T02 |

#### SPEC-005-UC-005: Users
- As the admin, I want everyone invited to be a user with an id, so that I can see who owns which TV.
- Requirements: REQ-035, REQ-021, REQ-004
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a new email | it is invited, then invited again | one user with a sequence id | `tests/acceptance/access/test_users.py::test_req035_invite_registers_a_user_once` |
| 2 | the admin key | the admin adds users | ids increase; duplicates 409, malformed 422 | `tests/acceptance/access/test_users.py::test_req035_admin_adds_users_in_order` |
| 3 | `ANJTV_ADMIN_EMAIL` set | the backend starts | that email is a user and owns every device without one | `tests/acceptance/access/test_users.py::test_req035_admin_email_is_a_user`, `::test_req035_every_device_has_a_user` |
| 4 | a TV waiting to pair | the admin approves it for a user | the device belongs to that user | `tests/acceptance/access/test_users.py::test_req021_approval_assigns_a_user` |
| 5 | no admin key | user endpoints are called | 401 | `tests/acceptance/access/test_users.py::test_req035_users_need_the_admin_key` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-005-UC-005-T01 | Migration `0081_users.sql` (users, `user_id` and `source` on invites, `user_id` on devices, code-request log; backfill from invites); `anjtv/access/users.py`; `ANJTV_ADMIN_EMAIL` seeding at startup and device adoption; `.env.example`; unit tests | none |
| SPEC-005-UC-005-T02 | Invites register or reuse the user (`user_id` in responses); `GET`/`POST /v1/users`; pairing approval takes `user_id`; unit tests | T01 |
| SPEC-005-UC-005-T03 | Console: Users page (list, Add user); user picker in the pairing approval form; Invites page shows the code's source; unit test of the page script route | T02 |

#### SPEC-005-UC-006: Codes belong to users; new codes on request
- As an invitee, I want to sign in with my email and code, and get a new code with just my email, so that I can add another TV or come back after unpairing.
- Requirements: REQ-034, REQ-036
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | an invited email and its code | a client redeems both | a device for that user | `tests/acceptance/access/test_invite_redemption.py::test_req034_code_creates_device_once`, `::test_req034_device_name_can_be_given` |
| 2 | an unregistered email, or another user's code | a client redeems | the same 400 as every other refusal | `tests/acceptance/access/test_invite_redemption.py::test_req034_refusals_look_the_same` |
| 3 | a registered and an unknown email | each asks for a code | the same 202; only the registered one gets mail | `tests/acceptance/access/test_code_requests.py::test_req036_same_answer_registered_or_not` |
| 4 | a user with an unused code | they ask for another | the old code is `replaced`; the new one works | `tests/acceptance/access/test_code_requests.py::test_req036_new_code_replaces_the_unused_one` |
| 5 | 3 codes sent to one email this hour | a 4th is asked for | same 202, nothing sent | `tests/acceptance/access/test_code_requests.py::test_req036_three_codes_an_hour_per_email` |
| 6 | 10 requests from one address this hour | an 11th | 429 with `Retry-After` | `tests/acceptance/access/test_code_requests.py::test_req036_ten_requests_an_hour_per_address` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-005-UC-006-T01 | Redemption takes `email` and checks the code is that user's; device gets `user_id`; email body names the address; update unit tests | UC-005-T01 |
| SPEC-005-UC-006-T02 | `POST /v1/code-requests`: same 202 for anyone; new code replaces the user's unused ones; 3/hour per email (silent), 10/hour per address (429); unit tests with an injected clock | T01 |

#### SPEC-005-UC-007: Devices by user in the console
- As the admin, I want to see which user owns each TV, page through them and search by user, so that I can manage many TVs.
- Requirements: REQ-022, REQ-034
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a user's TV | the admin lists devices with `user=` part of the email | only that user's TVs, with `user_id` and `user_email` | `tests/acceptance/access/test_device_list.py::test_req022_devices_show_their_user_and_filter_by_it`, `tests/acceptance/access/test_invite_redemption.py::test_req034_devices_show_invite_and_revoke_keeps_it_redeemed` |
| 2 | 51 TVs | the admin lists pages 1 and 2 | 50 and 1, with `total` 51 | `tests/acceptance/access/test_device_list.py::test_req022_pages_of_fifty` |
| 3 | the console's Devices page | the admin searches by user and pages | a User column, search box and Previous/Next | `tests/unit/test_admin_console.py` (page script; console UI is covered by REQ-029's Playwright tests) |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-005-UC-007-T01 | `GET /v1/devices` gains `user_id`, `user_email`, `user` filter and paging (`total`, `page`, `page_size` 50); drop `invite_email`; unit tests | UC-005-T01 |
| SPEC-005-UC-007-T02 | Console Devices page: User column, "Search by user", Previous/Next; unit test | T01 |

#### SPEC-005-UC-008: Account endpoints for a signed-in TV
- As a viewer, I want my TV to know my account and my TVs, so that I can manage them from the couch.
- Requirements: REQ-037, REQ-036, REQ-004
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a user with two TVs, and another user | one TV asks for me and my devices | its email; only its user's TVs, itself marked | `tests/acceptance/access/test_my_account.py::test_req037_me_and_my_devices` |
| 2 | the same | it unpairs the other TV, a stranger's, then itself | 204, 404, 204; unpaired tokens get 401 | `tests/acceptance/access/test_my_account.py::test_req037_unpair_own_devices_only` |
| 3 | a signed-in TV | it asks for a code for another TV | 202 naming its email; that code signs in another TV | `tests/acceptance/access/test_my_account.py::test_req037_request_a_code_for_another_tv` |
| 4 | no device token | account endpoints are called | 401 | `tests/acceptance/access/test_my_account.py::test_req037_needs_a_device_token` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-005-UC-008-T01 | `anjtv/api/me.py`: `GET /v1/me`, `GET /v1/me/devices`, `DELETE /v1/me/devices/{device_id}`, `POST /v1/me/code-requests` (device token, own user only); unit tests | UC-006-T02 |

#### SPEC-005-UC-009: "My anjtv" menu in the TV app
- As a viewer, I want a menu on the TV showing my account and TVs, so that I can unpair one or get a code for another.
- Requirements: REQ-037
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a signed-in TV | the viewer opens "My anjtv" from the Guide | their email and their TVs, this one included | `tests/acceptance/tv_app/test_account_menu.py::test_req037_menu_shows_account_and_devices` |
| 2 | the menu | the viewer chooses "Send me a code for another TV" | "A code is on its way to <email>" | `tests/acceptance/tv_app/test_account_menu.py::test_req037_send_code_for_another_tv` |
| 3 | the menu | the viewer unpairs this TV | the TV returns to Setup | `tests/acceptance/tv_app/test_account_menu.py::test_req037_unpairing_this_tv_returns_to_setup` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-005-UC-009-T01 | `AnjtvApi` account calls; `AccountMenu` screen (Account, My TVs with Unpair, Send code) opened from a "My anjtv" button above the Guide grid; unpairing this TV goes to Setup; debug state `account_*`; unit tests | UC-008-T01 |
| SPEC-005-UC-009-T02 | TV driver `open_account_menu()`, `choose()`; remove pending markers from the revision 2 acceptance tests; staging sets `ANJTV_ADMIN_EMAIL`; REQUIREMENTS test links; plan status; CHANGELOG | T01, UC-004-T04, UC-005-T03, UC-007-T02 |

## Coverage
| Spec requirement | Use cases |
|---|---|
| REQ-033 criteria 1, 3 (email, TLS, failures), 6 (hash) | SPEC-005-UC-001 |
| REQ-033 criterion 2 (malformed, duplicate) | SPEC-005-UC-001 |
| REQ-033 criteria 4, 5 (list, resend, cancel) | SPEC-005-UC-002 |
| REQ-034 criteria 1–4 | SPEC-005-UC-003 |
| REQ-003 (SMTP settings) | SPEC-005-UC-001 |
| REQ-004 (invite endpoints) | SPEC-005-UC-001, SPEC-005-UC-003 |
| REQ-016 (default address, email and code, new code) | SPEC-005-UC-004 |
| REQ-035 (users) | SPEC-005-UC-005 |
| REQ-021 (approval names a user) | SPEC-005-UC-005 |
| REQ-034 (revision 2: email with the code; `user_email`) | SPEC-005-UC-006, SPEC-005-UC-007 |
| REQ-036 (new codes) | SPEC-005-UC-006, SPEC-005-UC-008 |
| REQ-022 (user, pages, search) | SPEC-005-UC-007 |
| REQ-037 (account endpoints and menu) | SPEC-005-UC-008, SPEC-005-UC-009 |
| REQ-003, REQ-004 (admin email; user, code-request and account endpoints) | SPEC-005-UC-005, SPEC-005-UC-006, SPEC-005-UC-008 |

## Status
| Phase | Use case | Task | Phase PR | State |
|---|---|---|---|---|
| PHASE-01 | UC-001 | T01 | #106 | Released |
| PHASE-01 | UC-001 | T02 | #106 | Released |
| PHASE-01 | UC-001 | T03 | #106 | Released |
| PHASE-01 | UC-002 | T01 | #106 | Released |
| PHASE-01 | UC-002 | T02 | #106 | Released |
| PHASE-01 | UC-003 | T01 | #106 | Released |
| PHASE-01 | UC-003 | T02 | #106 | Released |
| PHASE-02 | UC-004 | T01 | #107 | Released |
| PHASE-02 | UC-004 | T02 | #107 | Released |
| PHASE-02 | UC-004 | T03 | #107 | Released |
| PHASE-02 | UC-004 | T04 | #107 | Released |
| PHASE-02 | UC-005 | T01 | #107 | Released |
| PHASE-02 | UC-005 | T02 | #107 | Released |
| PHASE-02 | UC-005 | T03 | #107 | Released |
| PHASE-02 | UC-006 | T01 | #107 | Released |
| PHASE-02 | UC-006 | T02 | #107 | Released |
| PHASE-02 | UC-007 | T01 | #107 | Released |
| PHASE-02 | UC-007 | T02 | #107 | Released |
| PHASE-02 | UC-008 | T01 | #107 | Released |
| PHASE-02 | UC-009 | T01 | #107 | Released |
| PHASE-02 | UC-009 | T02 | #107 | Released |

## Risks and Open Questions
- Tests are written but not run automatically (Anjana's manual-tests rule); she runs the suites by hand. The fake SMTP for staging is part of UC-003-T02.
- The workflow is `local`, but Anjana asked for the build to go ahead while she is away, so phases are built from the cloud session on their phase branches. Nothing is deployed to prod without her.
- The APK only builds in GitHub Actions (`tv-app.yml`, run by hand), so PHASE-02 is checked by the Kotlin unit tests and her run.
- Revision 2 makes PHASE-02 a large PR (database, API, console and TV app), as Anjana chose; tasks stay separate commits so it can be reviewed commit by commit.

## Change Log
| Date | Change | Reason | PR | Approved by | Use cases affected |
|---|---|---|---|---|---|
| 2026-12-13T20:45:00.000Z | Revision 2: PHASE-02 grows to users, email-and-code sign-in, new codes on request, devices by user (50 a page, search) and the TV account menu; UC-004's criteria change (email with the code; new-code option) and it gains T04 | Anjana's user/device model (project thread, 2026-12-13T20:27Z); one PR (#107) at her request | #108 | 223433117+queenanjana@users.noreply.github.com (chat, 2026-12-13T20:45:24.000Z) | UC-004 changed; UC-005 to UC-009 added |
| 2026-12-13T15:05:00.000Z | UC-002-T01 (resend, cancel) and UC-003-T01 (redeem, lockout) landed in UC-001-T03's commit | they share the invite service module and its unit tests; no criteria changed | #106 | not needed (no scope change; noted for the record) | none |
