# SPEC-NNN Implementation Plan: <Title>

- Spec: [SPEC-NNN](../specs/SPEC-NNN-short-description.md)
- Status: Draft
- Author: <name>
- Created: 2026-12-05T19:08:00.000Z
- PR: #
- Approved by: <!-- <email> (chat) | <github-login> (GitHub PR #N) -->
- Approved at:

<!-- Status: Draft → In Review → Approved → Implemented (or Superseded).
     Same approval as a spec. See .claude/rules/dev-standards/implementation-plans.md. -->

## Overview
<How the spec is split into phases, and why in this order.>

## Phases

### SPEC-NNN-PHASE-01: <Name>
- Branch: `spec-nnn/phase-01-<slug>`
- Depends on: none
- User-visible result: <what a user can do once this phase is released>
<!-- The smallest user-visible, independently releasable piece of work. Too big to review in one PR? Split it. -->
- Delivers: REQ-NNN, REQ-NNN

#### SPEC-NNN-UC-001: <Use case title>
- As a <user>, I want <goal>, so that <benefit>.
- Requirements: REQ-NNN
- Acceptance criteria:

| # | Given | When | Then | Tests |
|---|---|---|---|---|
| 1 | <context> | <action> | <outcome> | `tests/acceptance/<area>/test_<behaviour>.py::test_<case>` |

- Tasks:

<!-- Tasks are commits on the phase branch (one or more each, subjects starting with the task ID), never PRs. -->
| Task | Summary | Depends on |
|---|---|---|
| SPEC-NNN-UC-001-T01 | <change> | none |
| SPEC-NNN-UC-001-T02 | <change> | T01 |

### SPEC-NNN-PHASE-02: <Name>
- Branch: `spec-nnn/phase-02-<slug>`
- Depends on: SPEC-NNN-PHASE-01 (blocked until it merges)
- User-visible result:
- Delivers:

## Coverage
<!-- Every acceptance criterion in the spec maps to at least one use case. -->
| Spec requirement | Use cases |
|---|---|
| REQ-NNN | SPEC-NNN-UC-001 |

## Status
<!-- One row per task. PR is the phase PR. States: Not started · Blocked · In progress · Done · Released · Deprecated -->
| Phase | Use case | Task | Phase PR | State |
|---|---|---|---|---|
| PHASE-01 | UC-001 | T01 | | Not started |
| PHASE-01 | UC-001 | T02 | | Not started |

## Risks and Open Questions

## Change Log
<!-- Newest first. ISO 8601 UTC. Every plan change after approval: what changed, why, PR, approval, use cases added / changed / deprecated. -->
| Date | Change | Reason | PR | Approved by | Use cases affected |
|---|---|---|---|---|---|
