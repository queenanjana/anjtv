# SPEC-005 Implementation Plan: Invite people to anjtv by email

- Spec: [SPEC-005](../specs/SPEC-005-email-invites.md)
- Status: Approved
- Author: Claude (for Anjana)
- Created: 2026-12-13T14:30:00.000Z
- PR: #105
- Approved by: 223433117+queenanjana@users.noreply.github.com (chat)
- Approved at: 2026-12-13T14:34:59.000Z (Anjana in the project thread: "start on the plan, auto approve and merge that, and then start building")

## Overview
Two phases. PHASE-01 is the backend and console: the admin can send, list, resend and cancel invites, the email goes out, and a code can be redeemed through the API. PHASE-02 is the TV app: Setup fills in the build's default server address and accepts an invite code. PHASE-02 needs the redemption endpoint from PHASE-01.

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

### SPEC-005-PHASE-02: Invite codes in the TV app
- Branch: `spec-005/phase-02-tv-invite-codes`
- Depends on: SPEC-005-PHASE-01 (blocked until it merges)
- User-visible result: a fresh install of the TV app shows `http://192.168.4.71:4242` already filled in; after Enter, the invitee can choose "Enter invite code", type the emailed code and go straight to live TV. A wrong code shows a message.
- Delivers: REQ-016

#### SPEC-005-UC-004: Set up a TV with an invite code
- As an invitee, I want the app to know the server and take my code, so that setup is just typing six characters.
- Requirements: REQ-016, REQ-034
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | a fresh install | the app opens | Setup shows the build's default address; Enter accepts it and the pairing code appears | `tests/acceptance/tv_app/test_setup_invite.py::test_req016_address_prefilled_from_build_default` |
| 2 | an emailed invite code | the user enters it on Setup | the TV reaches live TV and stays signed in after a restart | `tests/acceptance/tv_app/test_setup_invite.py::test_req016_invite_code_signs_in` |
| 3 | a wrong code | the user enters it | Setup shows a message and stays for another try | `tests/acceptance/tv_app/test_setup_invite.py::test_req016_refused_invite_code_explained` |
| 4 | the existing pairing flow | a TV pairs as before | unchanged | `tests/acceptance/tv_app/test_setup.py` |

- Tasks:

| Task | Summary | Depends on |
|---|---|---|
| SPEC-005-UC-004-T01 | `tv-app/gradle.properties` `anjtv.defaultBackendUrl`; `BuildConfig.DEFAULT_BACKEND_URL`; Setup pre-fills it; debug state reports `backend_address`; unit test | none |
| SPEC-005-UC-004-T02 | `AnjtvApi.redeemInvite()`; Setup "Enter invite code" field; success saves the pairing like REQ-016; 400 / 429 show a message (`setup_message` in debug state); unit tests | T01 |
| SPEC-005-UC-004-T03 | TV driver `enter_invite_code()`; remove pending markers from `test_setup_invite.py`; REQUIREMENTS test links | T02 |

## Coverage
| Spec requirement | Use cases |
|---|---|
| REQ-033 criteria 1, 3 (email, TLS, failures), 6 (hash) | SPEC-005-UC-001 |
| REQ-033 criterion 2 (malformed, duplicate) | SPEC-005-UC-001 |
| REQ-033 criteria 4, 5 (list, resend, cancel) | SPEC-005-UC-002 |
| REQ-034 criteria 1–4 | SPEC-005-UC-003 |
| REQ-003 (SMTP settings) | SPEC-005-UC-001 |
| REQ-004 (invite endpoints) | SPEC-005-UC-001, SPEC-005-UC-003 |
| REQ-016 (default address, invite codes) | SPEC-005-UC-004 |

## Status
| Phase | Use case | Task | Phase PR | State |
|---|---|---|---|---|
| PHASE-01 | UC-001 | T01 | #106 | Done |
| PHASE-01 | UC-001 | T02 | #106 | Done |
| PHASE-01 | UC-001 | T03 | #106 | Done |
| PHASE-01 | UC-002 | T01 | #106 | Done |
| PHASE-01 | UC-002 | T02 | #106 | Done |
| PHASE-01 | UC-003 | T01 | #106 | Done |
| PHASE-01 | UC-003 | T02 | #106 | Done |
| PHASE-02 | UC-004 | T01 | #107 | Done |
| PHASE-02 | UC-004 | T02 | #107 | Done |
| PHASE-02 | UC-004 | T03 | #107 | Done |

## Risks and Open Questions
- Tests are written but not run automatically (Anjana's manual-tests rule); she runs the suites by hand. The fake SMTP for staging is part of UC-003-T02.
- The workflow is `local`, but Anjana asked for the build to go ahead while she is away, so phases are built from the cloud session on their phase branches. Nothing is deployed to prod without her.
- The APK only builds in GitHub Actions (`tv-app.yml`, run by hand), so PHASE-02 is checked by the Kotlin unit tests and her run.

## Change Log
| Date | Change | Reason | PR | Approved by | Use cases affected |
|---|---|---|---|---|---|
| 2026-12-13T15:05:00.000Z | UC-002-T01 (resend, cancel) and UC-003-T01 (redeem, lockout) landed in UC-001-T03's commit | they share the invite service module and its unit tests; no criteria changed | #106 | not needed (no scope change; noted for the record) | none |
