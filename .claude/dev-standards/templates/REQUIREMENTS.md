# Requirements: <Project Name>

- Last updated: 2026-12-05T19:08:00.000Z

What the application does now. Every functionality or behaviour change updates this file in the same change.
See `.claude/rules/dev-standards/requirements-specs.md` for the workflow.

- IDs (`REQ-NNN`) are stable and never reused.
- Status: `Proposed` (in a spec that is under review or approved, not yet built; its spec's status says which) · `Implemented` · `Retired` (kept for history).
- Acceptance criteria use EARS style: `WHEN <trigger> THE SYSTEM SHALL <response>`.
- `Interfaces` is required: every endpoint (`METHOD /path`), `screen:`, `cli:`, `field:`, `table:`, `event:` or `file:` the requirement touches, each in backticks.

## <Functional Area, e.g. Orders>

### REQ-001: <Short title>
- Status: Implemented
- Description: <One or two sentences on the behaviour.>
- Acceptance criteria:
  - WHEN <trigger> THE SYSTEM SHALL <response>.
- Specs: SPEC-001
- Tests: `tests/acceptance/orders/test_create_order.py` (acceptance) · `tests/unit/orders/test_pricing.py` (unit)
- Interfaces: `POST /v1/order-items` · `field:order_status` · `screen:OrderDetail`

## Changelog
<!-- Newest first. ISO 8601 UTC. One line per change: what changed and why. -->
- 2026-12-05T19:08:00.000Z: REQ-001 added (SPEC-001).
