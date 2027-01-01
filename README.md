# Job Application Tracker

An educational, local-first application for organizing job opportunities, applications, recruitment stages, deadlines and follow-up tasks. It is designed for an individual job seeker who needs a reliable view of progress across multiple sources.

**Status:** core API, SQLite persistence, stage transitions and history API implemented; reminders and web UI are planned.

## Planned MVP
- Register and search opportunities and applications without duplicate applications for the same opportunity.
- Track recruitment stages with an auditable timeline.
- Show due and overdue follow-ups and a stage distribution.
- Provide a local web interface, filtering and automated tests.

## Design
Python 3.12, FastAPI, SQLite, HTML/CSS/JavaScript. The database is local, with no external services, and the initial scope is single-user, loopback-only. User-supplied job links are stored as data, never fetched by the application. Tests and demonstration use separate synthetic data only.

- [Requirements and acceptance criteria](docs/requirements.md)
- [Architecture and security](docs/architecture.md)
- [Development plan](docs/development-plan.md)

## Run the core API (Linux x86_64, CPython 3.12)
Install pinned wheels in a private virtual environment:
```bash
python3 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: --require-hashes -r requirements.lock
.venv/bin/python -m pip check
```
Initialize a **new, empty** database in the default private directory, then serve locally:
```bash
.venv/bin/python -m tracker init
.venv/bin/python -m tracker serve
```
The default path is `~/.local/share/job-application-tracker/tracker.sqlite3`; no sample records are inserted. For testing, pass `--db` before the subcommand with a separate path inside a directory owned by you with mode 0700. Do not reuse real-data databases for tests. No auto-deletion. The API listens at `http://127.0.0.1:18010`; stop with Ctrl+C. GET /health, GET /api/session, GET/POST /api/opportunities, GET/PATCH /api/opportunities/{id}, GET/POST /api/applications and GET/PATCH /api/applications/{id}. JSON writes require Origin `http://127.0.0.1:18010`, X-CSRF-Token from /api/session, and Content-Type application/json. Queries support q, work_mode, limit, offset and (applications) stage. No delete endpoint. Stage changes use the separate transition endpoint below.

## Recruitment timeline
Read an application using GET /api/applications/{id}. Its current stage and current_event_id form the required concurrency guard. Submit POST /api/applications/{id}/transitions with expected_stage, expected_event_id, to_stage and optional reason (1–1000 characters). Both state and history are updated in one transaction. A stale revision, same-stage change, invalid transition or attempted reopening of a terminal stage returns 409. No direct stage edits via PATCH. GET /api/applications/{id}/history returns chronological events (UTC timestamp and ID), with limit and offset. Dates are calendar dates in YYYY-MM-DD; past follow-up dates are valid; null clears the follow-up date. Metadata edits do not generate events. Terminal stages cannot be changed, but metadata may still be corrected. Follow-up classification and dashboard remain planned.

## Test
```bash
.venv/bin/python -m pip install --only-binary=:all: --require-hashes -r requirements-test.lock
.venv/bin/python -m unittest discover -s tests -v
```
Tests create only temporary synthetic databases. The HTTPX test client emits a deprecation warning from Starlette; the pinned version remains functional and the real HTTP loopback check is independent. UI demo and license will be documented when available. This private development repository is not a production service; public source release requires explicit owner approval and a license review. AI-assisted development and independent owner assessment are distinguished.
