# Job Application Tracker

An educational, local-first application for organizing job opportunities, applications, recruitment stages, deadlines and follow-up tasks. It is designed for an individual job seeker who needs a reliable view of progress across multiple sources.

**Status:** core API, SQLite persistence, stage transitions, history and local web UI implemented; dashboard and reminder classification are planned.

## MVP scope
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
The default path is `~/.local/share/job-application-tracker/tracker.sqlite3`; no sample records are inserted. For testing, pass `--db` before the subcommand with a separate path inside a directory owned by you with mode 0700. Do not reuse real-data databases for tests. No auto-deletion. Open `http://127.0.0.1:18010` in a browser; stop the server with Ctrl+C. GET /health, GET /api/session, GET/POST /api/opportunities, GET/PATCH /api/opportunities/{id}, GET/POST /api/applications and GET/PATCH /api/applications/{id}. JSON writes require Origin `http://127.0.0.1:18010`, X-CSRF-Token from /api/session, and Content-Type application/json. Queries support q, work_mode, limit, offset and (applications) stage. No delete endpoint. Stage changes use the separate transition endpoint below.

## Recruitment timeline
Read an application using GET /api/applications/{id}. Its current stage and current_event_id form the required concurrency guard. Submit POST /api/applications/{id}/transitions with expected_stage, expected_event_id, to_stage and optional reason (1–1000 characters). Both state and history are updated in one transaction. A stale revision, same-stage change, invalid transition or attempted reopening of a terminal stage returns 409. No direct stage edits via PATCH. GET /api/applications/{id}/history returns chronological events (UTC timestamp and ID), with limit and offset. Dates are calendar dates in YYYY-MM-DD; past follow-up dates are valid; null clears the follow-up date. Metadata edits do not generate events. Terminal stages cannot be changed, but metadata may still be corrected. Follow-up classification and dashboard remain planned.

## Web interface
The Opportunities view distinguishes saved roles from submitted applications. Save an opportunity, then choose Register application; an existing application is opened instead of duplicated. Switch to Applications to search by company or role, filter work mode and recruitment stage, edit application/follow-up dates, and record a permitted transition with an optional reason. Use Refresh to reload the selected record after a conflict (unsaved edits are discarded). Lists and history are paginated. All rendering and requests use local assets and same-origin JSON; source URLs are text fields, not clickable links or automatically fetched. The CSRF token stays in memory. The interface is single-user and metadata edits are last-write-wins; stale stage transitions are rejected using event revisions. No real examples are automatically created. Dashboard counts and due-state filtering are still planned.

## Test
```bash
.venv/bin/python -m pip install --only-binary=:all: --require-hashes -r requirements-test.lock
.venv/bin/python -m unittest discover -s tests -v
```
Tests create only temporary synthetic databases. The HTTPX test client emits a deprecation warning from Starlette; the pinned version remains functional and the real HTTP loopback check is independent. For real browser verification, install the browser-only pinned wheels with `-r requirements-browser.lock`, then run `.venv/bin/python -m playwright install --with-deps --only-shell chromium` and `.venv/bin/python tests/browser_smoke.py` in an isolated compatible Linux test environment. The smoke creates its own temporary database and blocks external page requests; normal usage requires no Playwright or browser downloads. License and final demo will be documented when approved. This private development repository is not a production service; public source release requires explicit owner approval and a license review. AI-assisted development and independent owner assessment are distinguished.
