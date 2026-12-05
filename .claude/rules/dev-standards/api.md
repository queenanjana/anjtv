---
paths:
  - "**/api/**"
  - "**/apis/**"
  - "**/services/**"
  - "**/clients/**"
  - "**/routes/**"
  - "**/webhooks/**"
  - "**/views.py"
  - "**/views/**"
  - "**/urls.py"
  - "**/serializers.py"
  - "**/blueprints/**"
  - "**/openapi.{yaml,yml,json}"
  - "**/Service/**"
  - "**/Client/**"
---
# API Design & Integration

## Building APIs

### Contract
- The OpenAPI spec (or DRF schema) is the source of truth; update it in the same change as the code.
- Every endpoint documents its request schema, response schema, status codes, and auth requirement.

### Naming & Shape
- IMPORTANT: Path segments are kebab-case, plural nouns, lowercase: `/v1/order-items`, `/v1/order-items/{order_item_id}`.
  - Django: `path('order-items/<int:order_item_id>/', ...)` · Flask: `@bp.get('/order-items/<int:order_item_id>')`
- No verbs in paths; the HTTP method is the verb. For actions that don't fit CRUD, use a kebab-case sub-resource: `POST /v1/orders/{order_id}/cancel-requests`.
- Nest at most one level (`/customers/{customer_id}/orders`); beyond that, use filters.
- JSON field names and query parameters: `snake_case` (`created_at`, `?page_size=50&sort=-created_at`).
- Timestamps: ISO 8601 UTC with ms (`2026-12-05T18:49:12.345Z`); date-only fields: `YYYY-MM-DD`.
- IDs are returned as strings. Prefer non-sequential public IDs (UUIDs) over exposing database keys.
- Null vs. absent: include every documented field; use `null` for "no value", never omit it silently.
- Return explicit response schemas; never serialize ORM models or internal objects directly.

### HTTP Semantics
- `GET` reads only; `PUT`/`DELETE` are idempotent; `PATCH` for partial updates.
- Status codes:
  - `200` OK · `201` Created (+ `Location` header) · `202` Accepted (async) · `204` No Content
  - `400` malformed · `422` validation failed · `401` not authenticated · `403` not allowed · `404` not found · `409` conflict · `429` rate limited (+ `Retry-After`)
  - `5xx` only for server faults, never for bad input.

### Errors: RFC 9457
- Every error uses `Content-Type: application/problem+json`:
```json
{
  "type": "https://example.com/problems/validation-error",
  "title": "Validation failed",
  "status": 422,
  "detail": "One or more fields are invalid.",
  "instance": "/v1/order-items",
  "errors": [{ "field": "quantity", "message": "Must be greater than 0." }]
}
```
- Extension members (like `errors`) use `snake_case`.
- Never expose stack traces, SQL, internal paths, or exception messages; log them server-side with the request ID instead.
- Use one shared error handler/middleware; don't hand-build error bodies in individual views.

### Validation & Security
- Validate every request at the boundary (DRF serializers, pydantic, Zod). Allowlist accepted fields; reject unknown ones.
- Authentication is on by default; public endpoints are an explicit, commented opt-out.
- Check authorization per object (the caller may access *this* record), not just per endpoint.
- Apply rate limits to public and auth endpoints.

### Collections
- Every list endpoint is paginated, with a default and a maximum `page_size`. Prefer cursor pagination.
- Response envelope: `{ "data": [...], "next_cursor": "...", "has_more": true }`.
- Consistent filtering (`?status=active`) and sorting (`?sort=-created_at,name`).

### Versioning & Change
- Version in the path (`/v1/`).
- Adding endpoints, optional fields, or enum values is non-breaking. Removing or renaming fields, changing types, or tightening validation requires a new version.
- Mark deprecations with `Deprecation` / `Sunset` headers and in the spec.

### Idempotency & Concurrency
- `POST` endpoints with side effects (payments, orders, emails) accept an `Idempotency-Key` header and return the original result on replay.
- Use `ETag` + `If-Match` for updates where lost updates matter (`412` on mismatch).

### Observability
- Accept or generate an `X-Request-ID` per request, return it in the response, and include it in every log line and outbound call.

## Calling External APIs

### Client Modules
- One client module per external service; nothing outside it imports the vendor SDK or builds its URLs.
- Map vendor responses and errors to internal types/exceptions inside the client; vendor shapes never leak further.
- Validate every response against a schema before use; treat external data as untrusted.
- Base URLs, keys, and timeouts come from config/env, per environment. Pin the vendor's API version.

### Timeouts & Retries
- IMPORTANT: Always set connect and read timeouts (Python `requests` has none by default; LWP defaults to 180 s).
- Retry only idempotent requests or ones sent with an idempotency key.
- Retry only on network errors, `429`, `502`, `503`, `504`. Never retry other `4xx`.
- Exponential backoff with jitter, honour `Retry-After`, cap attempts (typically 3) and total time.
- Prefer the installed library's retry support (`urllib3.Retry`, `tenacity`, axios-retry) over hand-written loops.

### Security
- Never disable TLS verification, even temporarily.
- Never put secrets or personal data in URLs or query strings; send them in headers or bodies.
- Redact tokens, keys, and personal data from logs.

### Logging
- Log method, host + path (no query secrets), status, latency, attempt number, and request ID for every outbound call.

### Pagination & Rate Limits
- Follow the vendor's pagination to completion when the full set is needed; never assume one page is everything.
- Respect documented rate limits proactively; don't rely on `429`s to throttle.

### Webhooks (inbound)
- Verify the signature (constant-time compare) before parsing the body; reject stale timestamps.
- Deduplicate by event ID; handlers must be idempotent.
- Respond `2xx` quickly; do the work in a background job.

## Testing
- Never call real external APIs in unit tests. Mock at the client-module boundary:
  - React/TS: MSW · Python: `respx` / `responses` · Perl: `Test::LWP::UserAgent` / `Test::Mojo`
- Test both success and failure paths: timeouts, `429` with `Retry-After`, `5xx`, malformed payloads.
- For your own APIs, test status codes, problem+json bodies, auth/authorization failures, and pagination limits.
- Keep a small set of opt-in contract tests against vendor sandboxes, excluded from the default test run.
