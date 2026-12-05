# SPEC-NNN: <Title>

- Status: Draft
- Author: <name>
- Created: 2026-12-05T19:08:00.000Z
- PR: #
- Approved by: <!-- <email> (chat) | <github-login> (GitHub PR #N) -->
- Approved at:
- Requirements: adds REQ-NNN · changes REQ-NNN · retires none
- Interfaces: `POST /v1/order-items` · `field:order_status` · `screen:OrderDetail`
- Supersedes: none

<!-- Status: Draft → In Review → Approved → Implemented (or Rejected / Superseded).
     Only a listed approver can approve. See .claude/rules/dev-standards/requirements-specs.md. -->

## Problem / Goal
<Why this change is needed and what outcome it delivers.>

## Scope
- In:
- Out:

## Requirements & Acceptance Criteria
### REQ-NNN: <Short title>
- WHEN <trigger> THE SYSTEM SHALL <response>.

## Design
- API changes: <endpoints (kebab-case paths), request/response fields (snake_case), errors (RFC 9457)>
- Data model / migrations:
- UI / flow:

## Risks, Open Questions, Alternatives Considered

## Test Plan
<!-- Every acceptance criterion maps to at least one black-box test, written (pending) in this spec's PR. -->
| Requirement | Acceptance test (tests/acceptance/…) | Unit tests (tests/unit/…, added during build) |
|---|---|---|
| REQ-NNN | `tests/acceptance/<area>/test_<behaviour>.py::test_<case>` | |

## Regression Impact
<!-- Generate candidates with: python3 .claude/dev-standards/bin/req_impact.py --spec <this file>
     Tiers: Direct (REQ changed/retired) · Conflict (criteria contradict; add REQ to changes/retires) · At risk (shared interface).
     Every changed/retired REQ needs a row ("no acceptance tests" if it has none). Write "None" if the spec changes/retires nothing. -->
| Tier | Test | Covers | Originally asserted | Why it fails / risk | Decision (update / retire / keep) |
|---|---|---|---|---|---|
| Direct | | REQ-NNN | | | |

Tier 2 review: <requirements compared for conflicting criteria, and the outcome>

Post-implementation check: <actual regression failures vs this table; any unpredicted failure → amend spec and re-approve>

## Rollout / Migration
