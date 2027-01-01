# Architecture and security — proposed MVP

## Components
Browser (static HTML/CSS/JS) -> local FastAPI JSON API -> domain service -> parameterized SQLite repository.
Separate modules: domain (validation/stages/key normalization), database (schema/migrations and transactions), service (business rules), API (HTTP contracts and guards), static UI, tests. Python 3.12 virtual environment; SQLite chosen for single-user local-first persistence without a separate database server. Prefer a dependency lock with hashes, pinned CI actions, and vulnerability/license checks before publishing.

## Data model
- opportunities: integer ID, company, role, location, work mode (onsite, hybrid, remote, unspecified), employment type (internship, full-time, part-time, contract, other, unspecified), source URL optional, notes, normalized unique deduplication key, created/updated UTC.
- applications: integer ID, opportunity ID unique FK, stage, applied date, next follow-up date optional, notes, created/updated UTC.
- stage_events: integer ID, application FK, from_stage (null for initial event), to_stage, reason optional, occurred_at UTC; ordered by (occurred_at, ID); append-only via app.
- schema version managed explicitly; foreign keys enforced on every connection. CHECK/UNIQUE constraints complement validation. Transactional stage transition using immediate write transaction, check expected current stage and event revision and rollback on any failure. SQLite busy timeout bounded, return conflict or service-unavailable as appropriate.
- dates: ISO YYYY-MM-DD, timezone-aware UTC timestamps; reminders use configured local timezone and injected clock in tests. No automatic deletion or example records.

## API contract (dashboard planned)
- GET /health; GET/POST /api/opportunities; GET/PATCH /api/opportunities/{id}
- GET/POST /api/applications; GET/PATCH /api/applications/{id}
- POST /api/applications/{id}/transitions (expected_stage, expected_event_id, to_stage, optional reason)
- GET /api/applications/{id}/history; GET /api/dashboard
- JSON responses; 201 creation, 200 reads/updates, 404 unknown, 409 duplicates/concurrent or invalid stage transition, 422 malformed inputs. Consistent bounded request bodies and controlled error messages. No raw database exceptions exposed.
- Search/filter and pagination with parameterized SQL, stable ordering and explicit limits.

## Privacy and threat model
Single trusted OS user, no login system or public deployment; binding restricted to 127.0.0.1, validate Host, same-origin mutation checks with anti-CSRF design (strict Origin and request token), no CORS, no externally fetched source URLs. Validate URL as http(s) only, disallow credentials; display URL as text by default, never dereference in backend. Treat all strings as text in UI; no unsafe HTML. CSP, no-store responses, nosniff and frame restrictions. Log method/status only, suppress request data, notes and query values. Database outside repo by default under user-private data directory (0700 dir, 0600 DB and sidecars; fail closed on unexpected symlinks or permissions). Demo/test data distinct and explicit; CI never accesses personal files. Backups/deployment/authentication beyond the MVP; SQLite encryption at rest is not included, so filesystem access is the trust boundary.

## Validation sequence
Schema and domain tests; transactional API integration tests; static UI tests; CI; isolated Linux Mint demonstration and persistence; review source and history before any public release.

## Core implementation (stage 3)
Implemented API endpoints for opportunity and application creation, read, update and pagination; stage and work-mode filtering; literal normalized search. History creation is transactional; transition/history read endpoints are implemented in stage 4; due-state filters remain planned. The canonical key normalizes Unicode, whitespace and case for company/title; URL keys normalize scheme/host/default port/path and ignore fragments but preserve query. It is exact identity detection, not fuzzy matching: different URLs for the same job may still need manual reconciliation. URL strings are stored, not visited. The service checks schema version and private file modes, uses explicit initialization and does not migrate unknown schemas. Linux x86_64 CPython 3.12 is supported by the hashed wheels. No authentication or encryption at rest; same trusted OS-user boundary applies. Every process has a fresh random CSRF token retrieved by GET /api/session; mutating requests require exact loopback Host, Origin, token and application/json. Access logs are disabled, and payloads are not echoed in validation errors. Stage 5 implements the local frontend; Swagger remains intentionally disabled (no external scripts).


## Workflow implementation (stage 4)
The explicit transition matrix in domain.py follows RF03. A BEGIN IMMEDIATE transaction compares both expected_stage and expected_event_id with current state before updating the application and inserting a stage event. The event revision also detects stale clients after cycles such as Interview → Assessment → Interview. The application response includes current_event_id (derived from existing events, no schema migration). If the event insert fails, the stage update is rolled back. Timestamps use UTC and are clamped to the latest prior event/update timestamp on clock regression, with ID resolving ties; this preserves application-relative timeline order but is not an independent trusted timestamp. History is read-only through the API, scoped by application ID, paginated and sorted by timestamp/ID. Direct filesystem access remains outside the trust boundary; no tamper-proof audit claim. Follow-up dates may be past, today, future or null; reminders and due-state filters are stage 6. No new runtime dependencies or schema changes.


## Local web interface (stage 5)
Only three fixed asset paths are served (/, /app.css, /app.js); no arbitrary directories are mounted. GET /api/stages provides the server-authoritative transition matrix; opportunity reads include application_id (null if unapplied) from SQLite, no schema changes. A two-pane responsive list/detail layout supports opportunity and application editing, bounded pagination, stage/work-mode and text filters, and paginated history. Native form controls and live status text support keyboard operation; explicit save/transition buttons, no destructive operation. DOM nodes are created using textContent and form values, no HTML injection sinks. No external assets, credentials, browser storage or outbound URL fetching. The existing strict same-origin CSP/Host/CSRF checks protect the interface; note that a trusted local OS process can access local records, and metadata edits are last-write-wins. Conflicts require a refresh and manual review; no automatic mutation retries. Test browser dependencies are hash-pinned separately, and disposable browser smoke blocks external requests. Real browser and accessibility verification on the owner's machine remains required. Dashboard and due-state reminders remain stage 6.
